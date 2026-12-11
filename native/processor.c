/* Native PipeWire stereo scene renderer. No audio crosses the Python boundary. */
#include <pipewire/pipewire.h>
#include <pipewire/filter.h>
#include <spa/utils/result.h>
#include <mysofa.h>
#include <stdatomic.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/prctl.h>
#include "room.h"

#define STEPS 240
#define LEVELS 5
#define TAPS 1280
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "RT controls require lock-free int atomics");
#define HISTORY 2048
#define RATES 2
static const unsigned rates[RATES] = {44100, 48000};
struct bank { float *ir; int taps; };
struct renderer {
    struct pw_main_loop *loop;
    struct pw_filter *filter;
    void *in[2], *out[2];
    struct bank banks[RATES];
    float history[2][HISTORY * 2];
    unsigned cursor;
    unsigned rate;
    float air[2];
    double phase;
    atomic_int mode, fault;
    atomic_int period_ms, intensity_milli, direction;
    double intensity, velocity;
    float wet;
    _Atomic float room_amount;
    struct room room;
    char control[128];
    unsigned used;
};
static float *kernel(struct bank *b, unsigned level, unsigned step, unsigned source, unsigned ear) {
    return b->ir + (((level * STEPS + step % STEPS) * 2 + source) * 2 + ear) * TAPS;
}
/* SOFA axes: +x front, +y left, +z above. Both stereo sources orbit together. */
static int load_bank(struct bank *b, const char *path, unsigned rate) {
    int n = 0, error = 0;
    struct MYSOFA_EASY *sofa = mysofa_open(path, rate, &n, &error);
    if (!sofa || n < 1 || n > TAPS - 128) {
        fprintf(stderr, "Cannot load HRTF at %u Hz (error %d, taps %d)\n", rate, error, n);
        if (sofa) mysofa_close(sofa);
        return -1;
    }
    b->ir = calloc(LEVELS * STEPS * 4 * TAPS, sizeof(float));
    float *left = calloc(n, sizeof(float)), *right = calloc(n, sizeof(float));
    if (!b->ir || !left || !right) { free(left); free(right); mysofa_close(sofa); return -1; }
    b->taps = 0;
    for (unsigned level = 0; level < LEVELS; level++)
    for (unsigned s = 0; s < STEPS; s++) {
        double phase = 2 * M_PI * s / STEPS;
        double elevation = (35.0 * level / (LEVELS - 1) * M_PI / 180) * sin(2 * phase);
        /* Fixed measured radius; distance impression is gain/air absorption below. */
        for (unsigned source = 0; source < 2; source++) {
            double azimuth = phase + (source == 0 ? 20 : -20) * M_PI / 180;
            float delays[2];
            mysofa_getfilter_float(sofa, 1.4 * cos(elevation) * cos(azimuth),
                                  1.4 * cos(elevation) * sin(azimuth),
                                  1.4 * sin(elevation), left, right, &delays[0], &delays[1]);
            for (unsigned ear = 0; ear < 2; ear++) {
                double delay = delays[ear] * rate;
                if (!isfinite(delay) || delay < 0 || delay > 126) goto fail;
                unsigned offset = (unsigned)floor(delay);
                float fraction = delay - offset;
                float *ir = kernel(b, level, s, source, ear), *raw = ear == 0 ? left : right;
                for (int tap = 0; tap < n; tap++) {
                    if (!isfinite(raw[tap])) goto fail;
                    ir[offset + tap] += raw[tap] * (1 - fraction);
                    ir[offset + tap + 1] += raw[tap] * fraction;
                }
                if ((int)(offset + n + 1) > b->taps) b->taps = offset + n + 1;
            }
        }
    }
    free(left); free(right); mysofa_close(sofa); return 0;
fail:
    fprintf(stderr, "Invalid HRTF coefficients/delays\n");
    free(left); free(right); mysofa_close(sofa); return -1;
}
static void process(void *userdata, struct spa_io_position *position) {
    struct renderer *r = userdata;
    /* Reject invalid frame counts before narrowing or accessing mapped buffers. */
    if (position->clock.duration > 16384) { atomic_store(&r->fault, 1); return; }
    unsigned count = (unsigned)position->clock.duration;
    float *input[2], *output[2];
    for (unsigned c = 0; c < 2; c++) {
        input[c] = pw_filter_get_dsp_buffer(r->in[c], count);
        output[c] = pw_filter_get_dsp_buffer(r->out[c], count);
    }
    if (!output[0] || !output[1]) {
        for (unsigned c = 0; c < 2; c++) if (output[c]) memset(output[c], 0, count * sizeof(float));
        return;
    }
    unsigned rate = position->clock.rate.denom;
    int bindex = -1;
    for (int i = 0; i < RATES; i++) if (rates[i] == rate) bindex = i;
    if (r->rate && r->rate != rate) atomic_store(&r->fault, 1);
    r->rate = rate;
    if (bindex < 0 || position->clock.rate.num != 1) atomic_store(&r->fault, 1);
    if (atomic_load(&r->fault)) {
        memset(output[0], 0, count * sizeof(float)); memset(output[1], 0, count * sizeof(float)); return;
    }
    struct bank *bank = &r->banks[bindex];
    int mode = atomic_load(&r->mode);
    float room_amount = atomic_load(&r->room_amount);
    /* One interpolated FIR per source/ear per small subblock, no allocations/locks/I/O. */
    float coefficients[2][2][TAPS];
    for (unsigned frame = 0; frame < count; frame++) {
        if (frame % 32 == 0 && (mode || r->wet > 0)) {
            double step = r->phase * STEPS;
            double strength = r->intensity * (LEVELS - 1);
            unsigned level = (unsigned)strength;
            unsigned next = level < LEVELS - 1 ? level + 1 : level;
            float blend = strength - level;
            unsigned s = (unsigned)step;
            float fraction = step - s;
            for (unsigned source = 0; source < 2; source++)
                for (unsigned ear = 0; ear < 2; ear++) {
                    float *a = kernel(bank, level, s, source, ear), *b = kernel(bank, level, s + 1, source, ear);
                    float *c = kernel(bank, next, s, source, ear), *d = kernel(bank, next, s + 1, source, ear);
                    for (int t = 0; t < bank->taps; t++) {
                        float low = a[t] + fraction * (b[t] - a[t]);
                        float high = c[t] + fraction * (d[t] - c[t]);
                        coefficients[source][ear][t] = low + blend * (high - low);
                    }
                }
        }
        float dry[2] = {input[0] ? input[0][frame] : 0, input[1] ? input[1][frame] : 0};
        if (!isfinite(dry[0]) || !isfinite(dry[1])) atomic_store(&r->fault, 1);
        r->cursor = (r->cursor + HISTORY - 1) % HISTORY;
        for (unsigned c = 0; c < 2; c++) r->history[c][r->cursor] = r->history[c][r->cursor + HISTORY] = isfinite(dry[c]) ? dry[c] : 0;
        float result[2] = {dry[0], dry[1]};
        if (mode || r->wet > 0) {
            float distance = 1 - .2f * r->intensity * (1 - cos(2 * M_PI * r->phase));
            for (unsigned ear = 0; ear < 2; ear++) {
                float value = 0;
                for (unsigned source = 0; source < 2; source++) {
                    float *history = r->history[source] + r->cursor;
                    float *ir = coefficients[source][ear];
                    for (int t = 0; t < bank->taps; t++) value += history[t] * ir[t];
                }
                /* Conservative headroom; mild distance-related high-frequency loss. */
                r->air[ear] += .75f * (value - r->air[ear]);
                result[ear] = .32f * distance * (distance * value + (1 - distance) * r->air[ear]);
            }
        }
        float reflected[2] = {(mode || r->wet > 0) ? result[0] : 0, (mode || r->wet > 0) ? result[1] : 0};
        room_process(&r->room, reflected, rate, room_amount);
        /* Linear 50 ms dry/wet ramp, reversible without resetting DSP history.
         * Pure Bypass is an exact corresponding-channel copy once settled. */
        float increment = 1.0f / (.05f * rate);
        r->wet = mode ? fminf(1, r->wet + increment) : fmaxf(0, r->wet - increment);
        for (unsigned c = 0; c < 2; c++)
            result[c] = dry[c] + r->wet * (reflected[c] - dry[c]);
        for (unsigned c = 0; c < 2; c++) {
            if (!isfinite(result[c])) atomic_store(&r->fault, 1);
            output[c][frame] = atomic_load(&r->fault) ? 0 : result[c];
        }
        /* 50 ms parameter smoothing, continuous phase even on direction reversal. */
        double smoothing = 1.0 / (.05 * rate);
        r->intensity += smoothing * (atomic_load(&r->intensity_milli) / 1000.0 - r->intensity);
        double target_velocity = atomic_load(&r->direction) * 1000.0 / atomic_load(&r->period_ms);
        r->velocity += smoothing * (target_velocity - r->velocity);
        r->phase += r->velocity / rate;
        if (r->phase >= 1) r->phase -= 1;
        if (r->phase < 0) r->phase += 1;
    }
}
static void state_changed(void *data, enum pw_filter_state old, enum pw_filter_state state, const char *error) {
    (void)old;
    struct renderer *r = data;
    if (state == PW_FILTER_STATE_ERROR) { fprintf(stderr, "PipeWire processor: %s\n", error ? error : "error"); atomic_store(&r->fault, 1); }
}
static const struct pw_filter_events events = { PW_VERSION_FILTER_EVENTS, .state_changed = state_changed, .process = process };
static void quit_signal(void *data, int signal) { (void)signal; pw_main_loop_quit(((struct renderer*)data)->loop); }
static void check_fault(void *data, uint64_t expirations) {
    (void)expirations;
    struct renderer *r = data;
    if (atomic_load(&r->fault)) { fprintf(stderr, "Processing failed; forwarding silenced (only 44.1/48 kHz graphs are supported; graph rate changed or signal invalid).\n"); pw_main_loop_quit(r->loop); }
}
static void control(void *data, int fd, uint32_t mask) {
    (void)mask;
    struct renderer *r = data;
    char buffer[128];
    ssize_t n = read(fd, buffer, sizeof(buffer));
    if (n <= 0) { pw_main_loop_quit(r->loop); return; }
    for (ssize_t i = 0; i < n; i++) {
        if (buffer[i] == '\n') {
            r->control[r->used] = 0;
            if (!strcmp(r->control, "mode 0")) atomic_store(&r->mode, 0);
            else if (!strcmp(r->control, "mode 1")) atomic_store(&r->mode, 1);
            else if (!strncmp(r->control, "room ", 5)) {
                char *end;
                float amount = strtof(r->control + 5, &end);
                if (end == r->control + 5 || *end || !isfinite(amount) || amount < 0 || amount > 1)
                    atomic_store(&r->fault, 1);
                else atomic_store(&r->room_amount, amount);
            }
            else {
                double value; char trailing;
                if (sscanf(r->control, "period %lf %c", &value, &trailing) == 1 && isfinite(value) && value >= 3 && value <= 30)
                    atomic_store(&r->period_ms, (int)lround(value * 1000));
                else if (sscanf(r->control, "intensity %lf %c", &value, &trailing) == 1 && isfinite(value) && value >= 0 && value <= 1)
                    atomic_store(&r->intensity_milli, (int)lround(value * 1000));
                else if (sscanf(r->control, "direction %lf %c", &value, &trailing) == 1 && (value == -1 || value == 1))
                    atomic_store(&r->direction, (int)value);
                else atomic_store(&r->fault, 1);
            }
            r->used = 0;
        } else if (r->used < sizeof(r->control) - 1) r->control[r->used++] = buffer[i];
        else atomic_store(&r->fault, 1);
    }
}
int main(int argc, char **argv) {
    if (argc != 4 || (strcmp(argv[2], "0") && strcmp(argv[2], "1"))) return 2;
    struct renderer *r = calloc(1, sizeof(*r));
    if (!r) return 1;
    atomic_init(&r->mode, atoi(argv[2])); atomic_init(&r->fault, 0);
    atomic_init(&r->period_ms, 12000); atomic_init(&r->intensity_milli, 600); atomic_init(&r->direction, -1);
    r->wet = atoi(argv[2]);
    r->intensity = .6; r->velocity = -1.0 / 12;
    atomic_init(&r->room_amount, .2f);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (getppid() == 1) return 1;
    for (unsigned i = 0; i < RATES; i++) if (load_bank(&r->banks[i], argv[3], rates[i]) < 0) return 1;
    pw_init(&argc, &argv);
    r->loop = pw_main_loop_new(NULL);
    struct pw_loop *loop = pw_main_loop_get_loop(r->loop);
    r->filter = pw_filter_new_simple(loop, "16d native processor",
        pw_properties_new(PW_KEY_NODE_NAME, argv[1], PW_KEY_MEDIA_TYPE, "Audio",
                          PW_KEY_MEDIA_CATEGORY, "Filter", PW_KEY_MEDIA_ROLE, "DSP",
                          PW_KEY_NODE_AUTOCONNECT, "false", "node.dont-reconnect", "true", NULL), &events, r);
    for (unsigned c = 0; c < 2; c++) {
        const char *channel = c == 0 ? "FL" : "FR";
        r->in[c] = pw_filter_add_port(r->filter, PW_DIRECTION_INPUT, PW_FILTER_PORT_FLAG_MAP_BUFFERS, 1,
            pw_properties_new(PW_KEY_FORMAT_DSP, "32 bit float mono audio", PW_KEY_PORT_NAME,
                              c == 0 ? "input_FL" : "input_FR", PW_KEY_AUDIO_CHANNEL, channel, NULL), NULL, 0);
        r->out[c] = pw_filter_add_port(r->filter, PW_DIRECTION_OUTPUT, PW_FILTER_PORT_FLAG_MAP_BUFFERS, 1,
            pw_properties_new(PW_KEY_FORMAT_DSP, "32 bit float mono audio", PW_KEY_PORT_NAME,
                              c == 0 ? "output_FL" : "output_FR", PW_KEY_AUDIO_CHANNEL, channel, NULL), NULL, 0);
        if (!r->in[c] || !r->out[c]) return 1;
    }
    pw_loop_add_signal(loop, SIGTERM, quit_signal, r);
    pw_loop_add_signal(loop, SIGINT, quit_signal, r);
    pw_loop_add_io(loop, STDIN_FILENO, SPA_IO_IN | SPA_IO_HUP | SPA_IO_ERR, false, control, r);
    struct spa_source *timer = pw_loop_add_timer(loop, check_fault, r);
    struct timespec interval = { .tv_nsec = 100000000 };
    pw_loop_update_timer(loop, timer, &interval, &interval, false);
    if (pw_filter_connect(r->filter, PW_FILTER_FLAG_RT_PROCESS, NULL, 0) < 0) return 1;
    pw_main_loop_run(r->loop);
    pw_filter_destroy(r->filter); pw_main_loop_destroy(r->loop); pw_deinit();
    for (unsigned i = 0; i < RATES; i++) free(r->banks[i].ir);
    int result = atomic_load(&r->fault) ? 1 : 0; free(r); return result;
}
