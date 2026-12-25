#ifndef MACHINE_H
#define MACHINE_H
#include <stdbool.h>
#include <stdint.h>

#include "motion.h"

/* Every function returns NULL on success or the text after "error: ". */
struct move {
    bool set[AXES];
    float to[AXES];             /* mm or degrees */
    float feed;                 /* mm/min, 0 = default */
    bool contact;               /* G1: allow sliding with a nozzle down */
};

extern volatile bool machine_homed;

const char *machine_home(void);
void machine_make_safe(void);
const char *machine_move(const struct move *m);
void machine_position(float out[AXES]);
const char *machine_output(int output, bool on, uint32_t ms);
const char *machine_hold_rotation(bool on);
const char *machine_jog(int motor, int32_t steps);
void machine_motors_off(void);
void machine_idle(uint32_t idle_ms);    /* time since the last command */
#endif
