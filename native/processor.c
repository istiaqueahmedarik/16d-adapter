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
#include "chain.h"

struct renderer {
    struct pw_main_loop *loop;
    struct pw_filter *filter;
    void *in[2], *out[2];
    struct chain *chain;
    unsigned rate;
    atomic_int fault;
    char control[2048];
    unsigned used;
};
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
    if (r->rate && r->rate != rate) atomic_store(&r->fault, 1);
    r->rate = rate;
    if (position->clock.rate.num != 1 || (rate != 44100 && rate != 48000)) atomic_store(&r->fault, 1);
    if (!atomic_load(&r->fault) && chain_process(r->chain, input, output, count, rate) < 0)
        atomic_store(&r->fault, 1);
    if (atomic_load(&r->fault)) {
        memset(output[0], 0, count * sizeof(float));
        memset(output[1], 0, count * sizeof(float));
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
            if (chain_configure(r->chain, r->control) < 0) atomic_store(&r->fault, 1);
            r->used = 0;
        } else if (r->used < sizeof(r->control) - 1) r->control[r->used++] = buffer[i];
        else atomic_store(&r->fault, 1);
    }
}
int main(int argc, char **argv) {
    if (argc != 4) return 2;
    struct renderer *r = calloc(1, sizeof(*r));
    if (!r) return 1;
    atomic_init(&r->fault, 0);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    if (getppid() == 1) return 1;
    r->chain = chain_new(argv[3]);
    if (!r->chain) { free(r); return 1; }
    if (chain_configure(r->chain, argv[2]) < 0) { chain_free(r->chain); free(r); return 2; }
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
    chain_free(r->chain);
    int result = atomic_load(&r->fault) ? 1 : 0; free(r); return result;
}
