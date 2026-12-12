/* Bounded native chain: shared HRTFs, independent state per effect instance. */
#include "chain.h"
#include "room.h"
#include <mysofa.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#if defined(__SSE2__)
#include <emmintrin.h>
#endif
#define STEPS 240
#define LEVELS 5
#define TAPS 1280
#define HISTORY 2048
#define RATES 2
#define POSITIONS 6
#define REV_LINES 8
#define REV_HISTORY 4096
_Static_assert(ATOMIC_INT_LOCK_FREE == 2, "RT controls require lock-free atomics");
static const unsigned rates[RATES] = {44100, 48000};
struct bank { float *ir; int taps; };
struct effect_state {
    struct effect_config config;
    float history[2][HISTORY * 2];
    unsigned cursor;
    float air[2];
    double phase, intensity, velocity;
    struct room room;
    float coefficients[2][2][TAPS];
    float delays[REV_LINES][REV_HISTORY], damped[REV_LINES];
    unsigned rev_cursor;
    float amount, decay, feedback[REV_LINES];
};
struct engine { struct chain_config config; struct effect_state stages[MAX_EFFECTS]; };
struct chain {
    struct bank banks[RATES];
    struct engine engines[2];
    int active, transitioning, started, shared_prefix;
    unsigned transition_frame;
    float gain, limiter;
    struct chain_config queue[CONFIG_QUEUE], pending;
    int have_pending;
    atomic_uint read, write;
    float target_gain;
};
static float *kernel(struct bank *b, unsigned level, unsigned step, unsigned source, unsigned ear) {
    return b->ir + (((level * STEPS + step % STEPS) * 2 + source) * 2 + ear) * TAPS;
}
static float *fixed_kernel(struct bank *b, unsigned position, unsigned source, unsigned ear) {
    return b->ir + ((LEVELS * STEPS + position - 1) * 4 + source * 2 + ear) * TAPS;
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
    b->ir = calloc((LEVELS * STEPS + POSITIONS) * 4 * TAPS, sizeof(float));
    float *left = calloc(n, sizeof(float)), *right = calloc(n, sizeof(float));
    if (!b->ir || !left || !right) { free(left); free(right); mysofa_close(sofa); return -1; }
    b->taps = 0;
    /* Moving path plus independent fixed-position listening checks. */
    for (unsigned point = 0; point < LEVELS * STEPS + POSITIONS; point++) {
        unsigned level = point / STEPS, s = point % STEPS;
        unsigned position = point >= LEVELS * STEPS ? point - LEVELS * STEPS + 1 : 0;
        double phase = 2 * M_PI * s / STEPS;
        double height = sin(phase);
        /* Smooth rise to +80 and dip to -40 degrees at full intensity.
         * Stay within the installed KEMAR elevation coverage. */
        double elevation = (60 * height + 20 * height * height) * level / (LEVELS - 1) * M_PI / 180;
        if (position) {
            static const double azimuths[POSITIONS] = {0, 180, 0, 0, 90, -90};
            static const double elevations[POSITIONS] = {0, 0, 80, -40, 0, 0};
            phase = azimuths[position - 1] * M_PI / 180;
            elevation = elevations[position - 1] * M_PI / 180;
        }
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
                float *ir = position ? fixed_kernel(b, position, source, ear) : kernel(b, level, s, source, ear);
                float *raw = ear == 0 ? left : right;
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

struct chain *chain_new(const char *dataset) {
    struct chain *c = calloc(1, sizeof(*c));
    if (!c) return NULL;
    atomic_init(&c->read, 0); atomic_init(&c->write, 0);
    c->gain = c->target_gain = c->limiter = 1;
    /* Touch both state banks before attaching the RT callback. */
    volatile unsigned char *pages = (volatile unsigned char *)c->engines;
    for (size_t i = 0; i < sizeof(c->engines); i += 4096) pages[i] = 0;
    for (unsigned i = 0; i < RATES; i++) if (load_bank(&c->banks[i], dataset, rates[i]) < 0) {
        chain_free(c); return NULL;
    }
    return c;
}
void chain_free(struct chain *c) {
    if (!c) return;
    for (unsigned i = 0; i < RATES; i++) free(c->banks[i].ir);
    free(c);
}
static int take_number(const char **text, double *v, double lo, double hi, int integer) {
    char *end;
    errno = 0;
    *v = strtod(*text, &end);
    if (end == *text || errno || !isfinite(*v) || *v < lo || *v > hi ||
        (integer && floor(*v) != *v) || (*end && *end != ' ')) return -1;
    *text = end;
    while (**text == ' ') (*text)++;
    return 0;
}
int chain_configure(struct chain *c, const char *text) {
    int positions = !strncmp(text, "chain2 ", 7);
    if (!positions && strncmp(text, "chain ", 6)) return -1;
    text += positions ? 7 : 6;
    struct chain_config cfg = {0};
    double v;
#define TAKE(field, lo, hi, integer) do { if (take_number(&text, &v, lo, hi, integer)) return -1; field = v; } while (0)
    TAKE(cfg.db, -60, 18, 0);
    TAKE(cfg.muted, 0, 1, 1);
    TAKE(cfg.count, 0, MAX_EFFECTS, 1);
    for (int i = 0; i < cfg.count; i++) {
        struct effect_config *e = &cfg.effects[i];
        TAKE(e->id, 1, 2147483647, 1);
        TAKE(e->kind, 1, 2, 1);
        TAKE(e->enabled, 0, 1, 1);
        TAKE(e->period, 3, 30, 0);
        TAKE(e->intensity, 0, 1, 0);
        TAKE(e->direction, -1, 1, 1);
        if (e->direction == 0) return -1;
        TAKE(e->room, 0, 1, 0);
        TAKE(e->preset, 0, 4, 1);
        TAKE(e->amount, 0, 1, 0);
        TAKE(e->decay, .1, 12, 0);
        if (positions) TAKE(e->position, 0, POSITIONS, 1);
        for (int j = 0; j < i; j++) if (cfg.effects[j].id == e->id) return -1;
    }
#undef TAKE
    if (*text) return -1;
    unsigned write = atomic_load_explicit(&c->write, memory_order_relaxed);
    unsigned next = (write + 1) % CONFIG_QUEUE;
    if (next == atomic_load_explicit(&c->read, memory_order_acquire)) return -1;
    c->queue[write] = cfg;
    atomic_store_explicit(&c->write, next, memory_order_release);
    return 0;
}
static int same_topology(const struct chain_config *a, const struct chain_config *b) {
    if (a->count != b->count) return 0;
    for (int i = 0; i < a->count; i++) {
        const struct effect_config *x = &a->effects[i], *y = &b->effects[i];
        if (x->id != y->id || x->kind != y->kind || x->enabled != y->enabled ||
            x->position != y->position || (x->kind == 2 && x->preset != y->preset)) return 0;
    }
    return 1;
}
static void setup_engine(struct engine *next, const struct engine *old, const struct chain_config *cfg) {
    next->config = *cfg;
    for (int i = 0; i < cfg->count; i++) {
        struct effect_state *s = &next->stages[i];
        const struct effect_config *e = &cfg->effects[i];
        int found = -1;
        for (int j = 0; j < old->config.count; j++) {
            const struct effect_config *o = &old->config.effects[j];
            if (e->id == o->id && e->kind == o->kind && e->enabled && o->enabled &&
                (e->kind != 2 || e->preset == o->preset)) found = j;
        }
        if (found >= 0) *s = old->stages[found];
        else {
            memset(s, 0, sizeof(*s));
            s->intensity = e->intensity;
            s->velocity = e->direction / e->period;
            s->amount = e->amount; s->decay = e->decay;
        }
        s->config = *e;
    }
}
static void interpolate(struct effect_state *s, struct bank *bank) {
    if (s->config.position) {
        for (unsigned source = 0; source < 2; source++) for (unsigned ear = 0; ear < 2; ear++)
            memcpy(s->coefficients[source][ear], fixed_kernel(bank, s->config.position, source, ear), bank->taps * sizeof(float));
        return;
    }
    double step = s->phase * STEPS;
    double strength = s->intensity * (LEVELS - 1);
    unsigned level = (unsigned)strength;
    if (level >= LEVELS) level = LEVELS - 1;
    unsigned next = level < LEVELS - 1 ? level + 1 : level;
    float blend = strength - level;
    unsigned index = (unsigned)step;
    float fraction = step - index;
    for (unsigned source = 0; source < 2; source++) for (unsigned ear = 0; ear < 2; ear++) {
        float *a = kernel(bank, level, index, source, ear), *b = kernel(bank, level, index + 1, source, ear);
        float *c = kernel(bank, next, index, source, ear), *d = kernel(bank, next, index + 1, source, ear);
        for (int t = 0; t < bank->taps; t++) {
            float low = a[t] + fraction * (b[t] - a[t]);
            float high = c[t] + fraction * (d[t] - c[t]);
            s->coefficients[source][ear][t] = low + blend * (high - low);
        }
    }
}
static void orbit(struct effect_state *s, struct bank *bank, float stereo[2], unsigned rate, unsigned frame) {
    if (frame % 32 == 0) interpolate(s, bank);
    s->cursor = (s->cursor + HISTORY - 1) % HISTORY;
    for (unsigned ch = 0; ch < 2; ch++) s->history[ch][s->cursor] = s->history[ch][s->cursor + HISTORY] = stereo[ch];
    float distance = s->config.position ? 1 : 1 - .2f * s->intensity * (1 - cos(2 * M_PI * s->phase));
    for (unsigned ear = 0; ear < 2; ear++) {
        float value = 0;
        for (unsigned source = 0; source < 2; source++) {
            float *history = s->history[source] + s->cursor, *ir = s->coefficients[source][ear];
            /* Explicit SIMD keeps the reduction fast without fast-math, so
             * NaN/Inf checks remain meaningful. Portable fallback below. */
            int t = 0;
#if defined(__SSE2__)
            __m128 a = _mm_setzero_ps(), b = a, c = a, d = a;
            for (; t + 15 < bank->taps; t += 16) {
                a = _mm_add_ps(a, _mm_mul_ps(_mm_loadu_ps(history+t), _mm_loadu_ps(ir+t)));
                b = _mm_add_ps(b, _mm_mul_ps(_mm_loadu_ps(history+t+4), _mm_loadu_ps(ir+t+4)));
                c = _mm_add_ps(c, _mm_mul_ps(_mm_loadu_ps(history+t+8), _mm_loadu_ps(ir+t+8)));
                d = _mm_add_ps(d, _mm_mul_ps(_mm_loadu_ps(history+t+12), _mm_loadu_ps(ir+t+12)));
            }
            float partial[4];
            _mm_storeu_ps(partial, _mm_add_ps(_mm_add_ps(a,b), _mm_add_ps(c,d)));
            value += (partial[0]+partial[1]) + (partial[2]+partial[3]);
#endif
            for (; t < bank->taps; t++) value += history[t] * ir[t];
        }
        s->air[ear] += .75f * (value - s->air[ear]);
        if (fabsf(s->air[ear]) < 1e-20f) s->air[ear] = 0;
        stereo[ear] = .32f * distance * (distance * value + (1 - distance) * s->air[ear]);
    }
    room_process(&s->room, stereo, rate, s->config.room);
    double smoothing = 1.0 / (.05 * rate);
    s->intensity += smoothing * (s->config.intensity - s->intensity);
    double target_velocity = s->config.direction / s->config.period;
    s->velocity += smoothing * (target_velocity - s->velocity);
    if (!s->config.position) s->phase += s->velocity / rate;
    if (s->phase >= 1) s->phase -= 1;
    if (s->phase < 0) s->phase += 1;
}
static void reverb(struct effect_state *s, float stereo[2], unsigned rate, unsigned frame) {
    /* Eight-line orthogonal feedback delay network; damped, diffuse stereo tails.
     * Every feedback coefficient is strictly below one, including 12s decay.
     * Presets approximate spaces; they are not measured room impulse responses. */
    static const float milliseconds[REV_LINES] = {23.3f, 29.7f, 31.1f, 37.1f, 41.9f, 43.7f, 47.9f, 53.3f};
    static const float sizes[5] = {.55f, .85f, 1.12f, 1.35f, 1.55f};
    static const float damping[5] = {.45f, .38f, .27f, .48f, .32f};
    unsigned lengths[REV_LINES];
    float delayed[REV_LINES], mixed[REV_LINES];
    float smoothing = 1 / (.05f * rate);
    s->amount += smoothing * (s->config.amount - s->amount);
    s->decay += smoothing * (s->config.decay - s->decay);
    for (int i = 0; i < REV_LINES; i++) {
        lengths[i] = (unsigned)(milliseconds[i] * sizes[s->config.preset] * rate / 1000);
        if (frame % 32 == 0) s->feedback[i] = powf(10, -3.0f * lengths[i] / (s->decay * rate));
        delayed[i] = s->delays[i][(s->rev_cursor + REV_HISTORY - lengths[i]) % REV_HISTORY];
        s->damped[i] += damping[s->config.preset] * (delayed[i] - s->damped[i]);
        if (fabsf(s->damped[i]) < 1e-20f) s->damped[i] = 0;
        mixed[i] = s->damped[i];
    }
    /* Normalized Hadamard transform has unity energy gain. */
    for (int width = 1; width < REV_LINES; width *= 2)
        for (int base = 0; base < REV_LINES; base += width * 2)
            for (int j = 0; j < width; j++) {
                float a = mixed[base + j], b = mixed[base + j + width];
                mixed[base + j] = a + b; mixed[base + j + width] = a - b;
            }
    float late[2] = {0};
    for (int i = 0; i < REV_LINES; i++) {
        float injection = .2f * ((i & 2 ? -1 : 1) * stereo[0] + (i & 1 ? -1 : 1) * stereo[1]);
        float value = injection + .35355339f * s->feedback[i] * mixed[i];
        if (fabsf(value) < 1e-20f) value = 0;
        s->delays[i][s->rev_cursor] = value;
        late[0] += (i & 2 ? -1 : 1) * delayed[i] * .35355339f;
        late[1] += (i & 1 ? -1 : 1) * delayed[i] * .35355339f;
    }
    s->rev_cursor = (s->rev_cursor + 1) % REV_HISTORY;
    for (int ch = 0; ch < 2; ch++) stereo[ch] = stereo[ch] * (1 - .35f * s->amount) + s->amount * late[ch];
}
static void render(struct engine *e, int start, int end, struct bank *bank, float stereo[2], unsigned rate, unsigned frame) {
    for (int i = start; i < end; i++) {
        struct effect_state *s = &e->stages[i];
        if (!s->config.enabled) continue;
        if (s->config.kind == 1) orbit(s, bank, stereo, rate, frame);
        else reverb(s, stereo, rate, frame);
    }
}
int chain_process(struct chain *c, float *input[2], float *output[2], unsigned count, unsigned rate) {
    int bi = -1;
    for (int i = 0; i < RATES; i++) if (rates[i] == rate) bi = i;
    if (bi < 0 || count > 16384) return -1;
    unsigned read = atomic_load_explicit(&c->read, memory_order_relaxed);
    unsigned write = atomic_load_explicit(&c->write, memory_order_acquire);
    while (read != write) {
        c->pending = c->queue[read]; c->have_pending = 1;
        read = (read + 1) % CONFIG_QUEUE;
    }
    atomic_store_explicit(&c->read, read, memory_order_release);
    if (c->have_pending) {
        c->target_gain = c->pending.muted ? 0 : powf(10, c->pending.db / 20);
        if (!c->transitioning) {
            struct engine *e = &c->engines[c->active];
            if (same_topology(&e->config, &c->pending)) {
                e->config = c->pending;
                for (int i = 0; i < e->config.count; i++) e->stages[i].config = e->config.effects[i];
            } else {
                setup_engine(&c->engines[1 - c->active], e, &c->pending);
                if (!c->started) {
                    /* Start directly in the chosen chain: never emit boosted
                     * dry audio while a saved spatial chain warms up. */
                    c->active = 1 - c->active;
                } else {
                    c->transitioning = 1; c->transition_frame = 0;
                    c->shared_prefix = 0;
                    while (c->shared_prefix < e->config.count && c->shared_prefix < c->pending.count &&
                        !memcmp(&e->config.effects[c->shared_prefix], &c->pending.effects[c->shared_prefix], sizeof(struct effect_config)))
                        c->shared_prefix++;
                }
            }
            c->have_pending = 0;
        }
    }
    if (!c->started) { c->gain = c->target_gain; c->started = 1; }
    for (unsigned frame = 0; frame < count; frame++) {
        float stereo[2] = { input[0] ? input[0][frame] : 0, input[1] ? input[1][frame] : 0 };
        if (!isfinite(stereo[0]) || !isfinite(stereo[1])) return -1;
        struct engine *old = &c->engines[c->active];
        if (c->transitioning) {
            struct engine *next = &c->engines[1 - c->active];
            /* An unchanged prefix is evaluated once, then feeds both suffixes. */
            render(old, 0, c->shared_prefix, &c->banks[bi], stereo, rate, frame);
            float other[2] = {stereo[0], stereo[1]};
            render(old, c->shared_prefix, old->config.count, &c->banks[bi], stereo, rate, frame);
            render(next, c->shared_prefix, next->config.count, &c->banks[bi], other, rate, frame);
            float blend = fminf(1, ++c->transition_frame / (.05f * rate));
            for (int ch = 0; ch < 2; ch++) stereo[ch] += blend * (other[ch] - stereo[ch]);
            if (blend >= 1) {
                for (int i = 0; i < c->shared_prefix; i++) next->stages[i] = old->stages[i];
                c->active = 1 - c->active; c->transitioning = 0;
            }
        } else render(old, 0, old->config.count, &c->banks[bi], stereo, rate, frame);
        c->gain += (c->target_gain - c->gain) / (.02f * rate);
        /* Settle mute exactly; no residual leak after its short smooth ramp. */
        if (c->target_gain == 0 && c->gain < 1e-7f) c->gain = 0;
        float peak = fmaxf(fabsf(stereo[0]), fabsf(stereo[1])) * c->gain;
        if (!isfinite(stereo[0]) || !isfinite(stereo[1]) || !isfinite(peak)) return -1;
        float ceiling = peak > .98f ? .98f / peak : 1;
        if (ceiling < c->limiter) c->limiter = ceiling;
        else c->limiter += (ceiling - c->limiter) / (.1f * rate);
        for (int ch = 0; ch < 2; ch++) output[ch][frame] = stereo[ch] * c->gain * c->limiter;
    }
    return 0;
}
