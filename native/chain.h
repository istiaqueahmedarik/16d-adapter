#ifndef SIXTEEND_CHAIN_H
#define SIXTEEND_CHAIN_H
#include <stdatomic.h>
#define MAX_EFFECTS 8
#define CONFIG_QUEUE 64
struct effect_config {
    int id, kind, enabled, direction, preset, position;
    float period, intensity, room, amount, decay;
};
struct chain_config {
    float db;
    int muted, count;
    struct effect_config effects[MAX_EFFECTS];
};
struct chain;
struct chain *chain_new(const char *dataset);
void chain_free(struct chain *chain);
/* Main-loop producer; RT consumer. No shared mutable DSP state. */
int chain_configure(struct chain *chain, const char *line);
/* Stereo interleaved frame operation, called from the native audio callback. */
int chain_process(struct chain *chain, float *input[2], float *output[2], unsigned count, unsigned rate);
#endif
