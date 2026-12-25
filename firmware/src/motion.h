#ifndef MOTION_H
#define MOTION_H
#include <stdbool.h>
#include <stdint.h>

enum { A_X, A_Y, A_Z, A_I, A_J, AXES };

/* Position of an axis in motor steps, counted away from its home switch. */
struct limits { float rate, accel, start; };        /* steps/s, steps/s^2, steps/s */

enum abort_cause { ABORT_NONE, ABORT_STOP, ABORT_TIMEOUT };

extern volatile int32_t axis_steps[AXES];
extern volatile uint8_t motion_aborted;             /* enum abort_cause, cleared by the protocol */
extern struct limits axis_limits[AXES];

void motion_abort(enum abort_cause cause);          /* any context */
void motion_quiesce(void);                          /* any context: end pulses, peel, vibrator */

/*
 * Straight move by delta[] steps on all axes together. `rate` limits the
 * axis with the most steps. With until >= 0 the move ends as soon as that
 * input reads `level`. Returns false if it was aborted.
 */
bool motion_run(const int32_t delta[AXES], float rate, int until, bool level);
bool motion_hit(void);                              /* did `until` end the last move? */
bool motion_jog(int motor, int32_t steps);          /* one motor alone, for wiring checks */
bool wait_ms(uint32_t ms);                          /* false if aborted */

/* Cam: millimetres of nozzle travel <-> signed cam steps. */
bool cam_mm_to_steps(float mm, int32_t *steps);
float cam_steps_to_mm(int32_t steps);
#endif
