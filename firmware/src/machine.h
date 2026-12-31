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

const char *machine_home(bool at_back);
void machine_make_safe(void);
/* Nozzle holder: head positions in mm with nozzle 1 and nozzle 2 over the gap between places 1 and 2. */
const char *machine_holder(const float x[2], const float y[2]);
/* Leave (`drop`) or fetch the nozzle of one head. `deepest` limits the depth for a rehearsal. */
const char *machine_swap(int head, int place, bool drop, float feed, float deepest);
const char *machine_holder_clear(void);
const char *machine_move(const struct move *m);
void machine_position(float out[AXES]);
#define VALVE_MS 250                            /* after a valve or peeler switches, unless the command says */
#define PUMP_MS  250                            /* after the pump switches */
const char *machine_output(int output, bool on, uint32_t ms);  /* ms: how long to wait or vibrate */
const char *machine_hold_rotation(bool on);
const char *machine_jog(int motor, int32_t steps);
void machine_motors_off(void);
/* Motor current in percent, per power group. False if out of range. 0 only asks. */
bool machine_current(int group, unsigned percent, unsigned *now);
void machine_all_off(void);             /* motors, pump, valves and the rest */
bool machine_anything_on(void);
bool machine_pump_on(void);
bool machine_valve_on(int nozzle);              /* 0 or 1 */
bool machine_turn_powered(void);
bool machine_part_held(void);
void machine_idle(uint32_t idle_ms);    /* time since the last command */
#endif
