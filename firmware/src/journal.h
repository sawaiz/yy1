/*
 * What happened lately, kept in RAM that start-up does not clear, so that it is
 * still there after a crash or a watchdog reset. Lost when the power goes.
 */
#ifndef JOURNAL_H
#define JOURNAL_H
#include <stdint.h>

enum event { EV_START, EV_FAULT, EV_HUNG, EV_STOP, EV_HOST_LOST, EV_HOST_BACK, EV_SCREEN_LOST, EV_ALL_OFF, EVENTS };

struct entry {
    uint32_t start, ms, detail;                 /* which start-up, time since it, and more */
    uint8_t what;
};

void journal_begin(const char *cause);          /* once, at start-up */
void journal_note(enum event what, uint32_t detail);
void journal_doing(char code, int number);      /* 0, 0 when idle */
uint32_t journal_starts(void);
const char *journal_name(uint8_t what);
const struct entry *journal_entry(unsigned i);  /* 0 = oldest; 0 = no more */
#endif
