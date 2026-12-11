#include "room.h"

/* Early reflections only: four nonrecursive, damped taps, no feedback/reverb
 * network. The reflection weights sum to .145 at maximum Room. Stereo channels
 * have separate histories and different same/cross-ear reflection paths. */
void room_process(struct room *room, float stereo[2], unsigned rate, float amount) {
    static const unsigned milliseconds[4] = {23, 37, 53, 71};
    static const float gain[4] = {.055f, .040f, .030f, .020f};
    room->amount += (amount - room->amount) / (.02f * rate);
    for (unsigned c = 0; c < 2; c++) {
        /* Damping avoids sharp, competing consonant copies. */
        room->air[c] += .25f * (stereo[c] - room->air[c]);
        if (room->air[c] < 1e-20f && room->air[c] > -1e-20f) room->air[c] = 0;
        room->history[c][room->cursor] = room->air[c];
    }
    for (unsigned c = 0; c < 2; c++) {
        float reflection = 0;
        for (unsigned tap = 0; tap < 4; tap++) {
            unsigned delay = (rate * milliseconds[tap]) / 1000;
            unsigned index = (room->cursor + ROOM_HISTORY - delay) % ROOM_HISTORY;
            unsigned channel = tap % 2 ? 1 - c : c;
            reflection += gain[tap] * room->history[channel][index];
        }
        stereo[c] += room->amount * reflection;
    }
    room->cursor = (room->cursor + 1) % ROOM_HISTORY;
}
