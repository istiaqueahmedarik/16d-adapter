#ifndef SIXTEEND_ROOM_H
#define SIXTEEND_ROOM_H

/* 71ms maximum at 48kHz fits this bounded, startup-allocated stereo history. */
#define ROOM_HISTORY 4096
struct room {
    float history[2][ROOM_HISTORY];
    float air[2], amount;
    unsigned cursor;
};
void room_process(struct room *room, float stereo[2], unsigned rate, float amount);
#endif
