#ifndef MOTION_H
#define MOTION_H
#include <stdbool.h>
#include <stdint.h>

enum { A_X, A_Y, A_Z, A_I, A_J, AXES };

/* Position of an axis in motor steps, counted away from its home switch. */
struct limits { float rate, accel, start; };        /* steps/s, steps/s^2, steps/s */

enum abort_cause { ABORT_NONE, ABORT_STOP, ABORT_TIMEOUT, ABORT_LOST };

extern volatile int32_t axis_steps[AXES];
extern volatile uint8_t motion_aborted;             /* enum abort_cause, cleared by the protocol */
extern struct limits axis_limits[AXES];
extern bool motion_guard;                          /* stop if a home switch closes where none should be */

/*
 * Input shaping: each X/Y move is split into delayed copies whose vibrations
 * cancel (zero-vibration shaper). Both shapers run along the whole path, so a
 * diagonal stays straight. 0 Hz turns an axis off.
 */
struct shaper { float hz, damping; };
extern struct shaper axis_shaper[2];                /* A_X, A_Y */

/* `until` value: both Y sides run until each has reached its own switch. */
#define UNTIL_BOTH_Y (-2)
#define UNTIL_ANY_Y  (-3)                           /* the move ends at the first of them */

void motion_abort(enum abort_cause cause);          /* any context */
void motion_quiesce(void);                          /* any context: end pulses, peel, vibrator */

/*
 * Straight move by delta[] steps on all axes together. `rate` limits the
 * axis with the most steps. With until >= 0 the move ends as soon as that
 * input reads `level`. Returns false if it was aborted.
 */
/* A switch is believed after this many looks in a row, one step apart. Homing takes the extra steps back out. */
#define SWITCH_LOOKS    3
#define SWITCH_EXTRA    (SWITCH_LOOKS - 1)

bool motion_run(const int32_t delta[AXES], float rate, int until, bool level);
bool motion_hit(void);                              /* did `until` end the last move? */
bool motion_skewed(void);                           /* did the Y sides disagree too far? */
bool motion_jog(int motor, int32_t steps);          /* one motor alone, for wiring checks */
bool wait_ms(uint32_t ms);                          /* false if aborted */

/* Cam: millimetres of nozzle travel <-> signed cam steps. `deep` is for the nozzle holder only. */
bool cam_mm_to_steps(float mm, int32_t *steps, bool deep);
float cam_steps_to_mm(int32_t steps);
#endif
