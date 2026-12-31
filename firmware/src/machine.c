/*
 * Homing, limits and actuators. Pin meanings, travel, step sizes and homing
 * order come from the community YY1 firmware (see README.md).
 */
#include "machine.h"

#include <stddef.h>

#include "hal.h"

#define STEPS_PER_MM    160
#define X_MAX_MM        364
#define Y_MAX_MM        368
#define SEARCH_MM       385                     /* full travel plus a little */
#define H_STEPS_REV     12800
#define DEFAULT_FEED    3000.0f
#define Z_STEPS_PER_MM  133.2f                  /* steepest part of the cam */
#define Z_CLEAR_STEPS   1297                    /* 3 mm: sideways moves need Z above this */
#define NEEDLE_DRAG_MM  13

#define SEEK_RATE       7500.0f
#define BACKOFF_RATE    3750.0f
#define SLOW_RATE       750.0f
#define Z_HOME_RATE     1875.0f

#define HOLD_IDLE_MS    60000u                  /* rotation drivers after a command */
#define FORCE_IDLE_MS   300000u                 /* after M800 E1 */

volatile bool machine_homed;

/* Why the nozzle rotation drivers are on. Left on they overheat the head. */
enum { HOLD_VAC1 = 1, HOLD_VAC2 = 2, HOLD_MOVED = 4, HOLD_FORCED = 8 };
static unsigned holds;
static bool powered, jogged, pump, valve[2];
static bool z_known;                            /* axis_steps[A_Z] can be trusted, even after a stop */

/*
 * Where the nozzle holder is, and whether a nozzle may be inside it. While it
 * may, lifting or homing by itself could tear something off, so only a person
 * can say that it is free again.
 */
static struct { bool known, occupied; float x[2], y[2]; } holder;
static const char *const IN_HOLDER = "nozzle may be in the holder; free it, level both nozzles, then M832";

static const char *const ABORTED = "stopped";   /* the protocol names the real cause */

/*
 * Motor current, in percent of the pin's full voltage. It starts at the most
 * NeoDen's firmware uses for moves (its fastest setting, stock 0x800b910).
 * 100 % would be 1.8 times that for the nozzle motors, which sit in the head.
 * M906 may go there for tests; nothing here can feel how hot a motor gets.
 */
static uint8_t current[POWER_GROUPS] = { [PWR_X] = 85, [PWR_Y] = 90, [PWR_Z] = 85, [PWR_H] = 55 };
static bool group_on[POWER_GROUPS];

bool
machine_current(int group, unsigned percent, unsigned *now)
{
    if (percent && (percent < 30 || percent > 100))
        return false;
    if (percent) {
        current[group] = (uint8_t)percent;
        if (group_on[group])
            hal_vref(group, percent);
    }
    *now = current[group];
    return true;
}

static void
group_power(int group, bool on)
{
    group_on[group] = on;
    hal_vref(group, on ? current[group] : 0);
    wait_ms(10);
    hal_enable(group, on);
    wait_ms(10);
}

static void
hold(unsigned set, unsigned clear)
{
    unsigned before = holds;

    holds = (holds | set) & ~clear;
    if (!before != !holds)
        group_power(PWR_H, holds != 0);
}

static bool
travel(int axis, int32_t steps, float rate, int until, bool level)
{
    int32_t delta[AXES] = { 0 };

    delta[axis] = steps;
    return motion_run(delta, rate, until, level);
}

static const char *needle(bool on);

/*
 * Y has a switch and a motor on each side. Run at the switches together, back
 * off, then creep until each side has reached its own, which squares the
 * gantry. NeoDen's firmware does the same, but without a limit on the skew.
 */
static const char *
home_y(void)
{
    static const char *const missing = "Y home switch not reached";
    bool closed = hal_in(IN_HOME_YL) || hal_in(IN_HOME_YR);

    if (!closed) {
        if (!travel(A_Y, -SEARCH_MM * STEPS_PER_MM, SEEK_RATE, UNTIL_ANY_Y, true))
            return ABORTED;
        if (!motion_hit())
            return missing;
    }
    if (!travel(A_Y, 10 * STEPS_PER_MM, BACKOFF_RATE, -1, false))
        return ABORTED;
    if (hal_in(IN_HOME_YL) || hal_in(IN_HOME_YR))
        return "Y home switch stuck";
    if (!travel(A_Y, -20 * STEPS_PER_MM, SLOW_RATE, UNTIL_BOTH_Y, true))
        return ABORTED;
    if (!motion_hit())
        return motion_skewed() ? "Y sides disagree by over 3 mm" : missing;
    if (!travel(A_Y, SWITCH_EXTRA - STEPS_PER_MM, SLOW_RATE, -1, false))
        return ABORTED;
    axis_steps[A_Y] = 0;
    return NULL;
}

/* ---- homing ---- */

static const char *
home_linear(int axis, int sw, const char *missing, const char *stuck)
{
    int32_t far = SEARCH_MM * STEPS_PER_MM;

    if (!hal_in(sw) && !travel(axis, -far, SEEK_RATE, sw, true))
        return ABORTED;
    if (!hal_in(sw))
        return missing;
    if (!travel(axis, 10 * STEPS_PER_MM, BACKOFF_RATE, -1, false))
        return ABORTED;
    if (hal_in(sw))
        return stuck;
    if (!travel(axis, -20 * STEPS_PER_MM, SLOW_RATE, sw, true))
        return ABORTED;
    if (!hal_in(sw))
        return missing;
    if (!travel(axis, SWITCH_EXTRA - STEPS_PER_MM, SLOW_RATE, -1, false))
        return ABORTED;
    axis_steps[axis] = 0;
    return NULL;
}

static const char *
home_z(void)
{
    /*
     * The switch is at mid travel and does not say which side we are on. After
     * a stop we still know, and must use it: searching both ways would push a
     * lowered nozzle further into the board.
     */
    if (!hal_in(IN_HOME_Z) && z_known) {
        int32_t back = -axis_steps[A_Z];
        if (!travel(A_Z, back + (back < 0 ? -400 : 400), Z_HOME_RATE, IN_HOME_Z, true))
            return ABORTED;
    }
    if (!hal_in(IN_HOME_Z)) {
        int32_t sweep = 100;
        int i;

        for (i = 0; i < 40; i++, sweep += 200) {
            if (!travel(A_Z, i & 1 ? -sweep : sweep, Z_HOME_RATE, IN_HOME_Z, true))
                return ABORTED;
            if (hal_in(IN_HOME_Z))
                break;
        }
        if (i == 40)
            return "Z home switch not found";
    }
    /* Always finish from the same side, so that zero does not wander. */
    if (!travel(A_Z, 2000, Z_HOME_RATE, IN_HOME_Z, false))
        return ABORTED;
    if (hal_in(IN_HOME_Z))
        return "Z home switch stuck";
    if (!travel(A_Z, 100, Z_HOME_RATE, -1, false)
        || !travel(A_Z, -400, Z_HOME_RATE, IN_HOME_Z, true))
        return ABORTED;
    if (!hal_in(IN_HOME_Z))
        return "Z home switch not found";
    if (!travel(A_Z, SWITCH_EXTRA - 50, Z_HOME_RATE, -1, false))
        return ABORTED;
    axis_steps[A_Z] = 0;
    z_known = true;
    return NULL;
}

static const char *
home_all(bool at_back)
{
    int32_t delta[AXES] = { 0 };
    const char *error;

    if (hal_in(IN_NEEDLE)) {                    /* a stop can leave it in the tape */
        error = needle(false);
        if (error)
            return error;
    }
    if (!powered) {
        group_power(PWR_X, true);
        group_power(PWR_Y, true);
        group_power(PWR_Z, true);
        powered = true;
    }
    error = home_z();                           /* nozzles level before anything slides */
    if (error)
        return error;

    hold(HOLD_MOVED, 0);
    delta[A_I] = -axis_steps[A_I];
    delta[A_J] = -axis_steps[A_J];
    if (!motion_run(delta, 12500, -1, false))
        return ABORTED;
    hold(0, HOLD_MOVED);

    error = home_y();
    if (error)
        return error;
    error = home_linear(A_X, IN_HOME_X, "X home switch not reached", "X home switch stuck");
    if (error)
        return error;

    /* Y = 0 is the front, away from the switch at the back. Only hosts that count on it need the head there. */
    if (!at_back && !travel(A_Y, Y_MAX_MM * STEPS_PER_MM, SEEK_RATE, -1, false))
        return ABORTED;
    return NULL;
}

const char *
machine_home(bool at_back)
{
    const char *error;
    uint32_t lock;

    machine_homed = false;
    if (holder.occupied)
        return IN_HOLDER;
    error = home_all(at_back);
    lock = hal_lock();                          /* a stop must not be overtaken */
    machine_homed = error == NULL && !motion_aborted;
    hal_unlock(lock);
    return error;
}

/* ---- moves ---- */

static int32_t
nearest(float value)
{
    return (int32_t)(value < 0 ? value - 0.5f : value + 0.5f);
}

static float
root_of(float x)
{
    float r = x > 1 ? x : 1;

    if (x <= 0)
        return 0;
    for (int i = 0; i < 24; i++)
        r = 0.5f * (r + x / r);
    return r;
}

const char *
machine_move(const struct move *m)
{
    static const char *const range[AXES] = {
        "X out of range", "Y out of range", "Z out of range", "I out of range", "J out of range" };
    int32_t delta[AXES] = { 0 }, z = 0, most = 0;
    float feed = m->feed > 0 ? m->feed : DEFAULT_FEED;
    float rate = 1e9f;                          /* turning alone: the motor's own limit */
    bool arrived;
    float dx, dy, length;

    if (!machine_homed)
        return "machine not homed";

    /* Check everything before anything moves. */
    if (m->set[A_X]) {
        if (!(m->to[A_X] >= 0 && m->to[A_X] <= X_MAX_MM))
            return range[A_X];
        delta[A_X] = nearest(m->to[A_X] * STEPS_PER_MM) - axis_steps[A_X];
    }
    if (m->set[A_Y]) {
        if (!(m->to[A_Y] >= 0 && m->to[A_Y] <= Y_MAX_MM))
            return range[A_Y];
        delta[A_Y] = Y_MAX_MM * STEPS_PER_MM - nearest(m->to[A_Y] * STEPS_PER_MM)
            - axis_steps[A_Y];
    }
    for (int a = A_I; a <= A_J; a++) {
        if (!m->set[a])
            continue;
        if (!(m->to[a] >= -180 && m->to[a] <= 180))
            return range[a];
        delta[a] = -nearest(m->to[a] * (H_STEPS_REV / 360.0f)) - axis_steps[a];
    }
    if (m->set[A_Z]) {
        if (!cam_mm_to_steps(m->to[A_Z], &z, false))
            return range[A_Z];
        z -= axis_steps[A_Z];
    }

    dx = (float)delta[A_X] / STEPS_PER_MM;
    dy = (float)delta[A_Y] / STEPS_PER_MM;
    length = root_of(dx * dx + dy * dy);
    if (length > 0) {
        if (!m->contact && (axis_steps[A_Z] > Z_CLEAR_STEPS || axis_steps[A_Z] < -Z_CLEAR_STEPS))
            return "nozzle is down; raise Z or use G1";
        if (length > NEEDLE_DRAG_MM && hal_in(IN_NEEDLE))
            return "needle is down";
    }

    for (int a = 0; a < AXES; a++) {
        int32_t n = delta[a] < 0 ? -delta[a] : delta[a];
        if (n > most)
            most = n;
    }
    if (length > 0)                             /* F is the speed along the X/Y line */
        rate = (float)most * feed / 60.0f / length;
    if (m->set[A_I] || m->set[A_J])
        hold(HOLD_MOVED, 0);
    motion_guard = true;
    arrived = motion_run(delta, rate, -1, false);
    motion_guard = false;
    if (!arrived) {
        if (motion_aborted == ABORT_LOST)
            machine_homed = false;
        return ABORTED;
    }
    /* Z last, once the head has arrived. */
    if (z && !travel(A_Z, z, feed / 60.0f * Z_STEPS_PER_MM, -1, false))
        return ABORTED;
    return NULL;
}

/* ---- nozzle holder ---- */

const char *
machine_holder(const float x[2], const float y[2])
{
    for (int i = 0; i < 2; i++)
        if (!(x[i] >= 0 && x[i] <= X_MAX_MM && y[i] >= 0 && y[i] <= Y_MAX_MM))
            return "holder out of range";
    for (int i = 0; i < 2; i++) {
        holder.x[i] = x[i];
        holder.y[i] = y[i];
    }
    holder.known = true;
    return NULL;
}

/* Only after both nozzles are level: homing swings around the present height to find its switch. */
const char *
machine_holder_clear(void)
{
    machine_homed = false;                      /* it was pushed about by hand */
    holder.occupied = false;
    return NULL;
}

/*
 * NeoDen's path (docs/NOZZLE_CHANGE.md). The nozzle always goes down and up
 * beside or above a place, and slides 15 mm between the two:
 * leave: down in the open, slide in, up. Fetch: down on the nozzle, slide out, up.
 */
const char *
machine_swap(int head, int place, bool drop, float feed, float deepest)
{
    static const float open_at[4] = { 0, 0, 0, 47.5f }, held_at[4] = { 0, -15, 15, 32.5f };
    struct move there = { .set = { [A_X] = true, [A_Y] = true } };
    int32_t depth, slide;
    float from, to, mm = drop ? 27 : 28;

    if (!machine_homed)
        return "machine not homed";
    if (!holder.known)
        return "holder position not set";
    if (head != 1 && head != 2)
        return "head must be 1 or 2";
    if (place < 1 || place > 3)
        return "place must be 1 to 3";
    if (!(feed >= 60 && feed <= 3840))
        return "F must be 60 to 3840";
    if (!(deepest >= 0 && deepest <= 28))
        return "Z must be 0 to 28";
    if (axis_steps[A_Z] != 0)
        return "raise the nozzles first";
    if (hal_in(IN_NEEDLE))
        return "needle is down";
    if (holds & (HOLD_VAC1 | HOLD_VAC2))
        return "vacuum is on";
    from = holder.x[head - 1] + (drop ? open_at[place] : held_at[place]);
    to = holder.x[head - 1] + (drop ? held_at[place] : open_at[place]);
    if (!(from >= 0 && from <= X_MAX_MM && to >= 0 && to <= X_MAX_MM))
        return "holder place out of reach";
    if (mm > deepest)
        mm = deepest;
    if (!cam_mm_to_steps(head == 1 ? -mm : mm, &depth, true))
        return "Z out of range";

    there.to[A_X] = from;
    there.to[A_Y] = holder.y[head - 1];
    if (machine_move(&there) != NULL)
        return ABORTED;                         /* everything else was checked above */
    slide = nearest(to * STEPS_PER_MM) - axis_steps[A_X];

    if (depth) {
        holder.occupied = true;
        if (!travel(A_Z, depth, feed / 60 * Z_STEPS_PER_MM, -1, false))
            return ABORTED;
    }
    if (!travel(A_X, slide, feed / 60 * STEPS_PER_MM, -1, false))
        return ABORTED;
    if (depth && !travel(A_Z, -depth, feed / 60 * Z_STEPS_PER_MM, -1, false))
        return ABORTED;
    holder.occupied = false;
    return NULL;
}

void
machine_position(float out[AXES])
{
    out[A_X] = (float)axis_steps[A_X] / STEPS_PER_MM;
    out[A_Y] = (float)(Y_MAX_MM * STEPS_PER_MM - axis_steps[A_Y]) / STEPS_PER_MM;
    out[A_Z] = cam_steps_to_mm(axis_steps[A_Z]);
    out[A_I] = (float)-axis_steps[A_I] * (360.0f / H_STEPS_REV);
    out[A_J] = (float)-axis_steps[A_J] * (360.0f / H_STEPS_REV);
}

/* ---- actuators ---- */

static const char *
needle(bool on)
{
    uint32_t begin;

    if (hal_in(IN_NEEDLE) == on)
        return on ? "needle already set" : "needle already cleared";
    hal_out(OUT_NEEDLE, on);
    if (!wait_ms(150))
        return ABORTED;
    begin = hal_ms();
    while (hal_in(IN_NEEDLE) != on) {
        if (hal_ms() - begin > 1000) {
            hal_out(OUT_NEEDLE, false);
            return on ? "needle did not go down" : "needle is stuck down";
        }
        if (!wait_ms(5))
            return ABORTED;
    }
    return NULL;
}

/*
 * Outputs that a stop switches off are only switched on while nothing has
 * been stopped, with interrupts held so that a stop cannot be overtaken.
 */
static bool
switch_output(int output, bool on)
{
    uint32_t lock = hal_lock();
    bool allowed = !motion_aborted;

    if (allowed) {
        hal_out(output, on);
        if (output == OUT_PUMP)
            pump = on;
        if (output == OUT_VAC1 || output == OUT_VAC2)
            valve[output == OUT_VAC2] = on;
    }
    hal_unlock(lock);
    return allowed;
}

const char *
machine_output(int output, bool on, uint32_t ms)
{
    if (output == OUT_NEEDLE)
        return motion_aborted ? ABORTED : needle(on);
    if (output == OUT_VAC1 || output == OUT_VAC2) {
        unsigned bit = output == OUT_VAC1 ? HOLD_VAC1 : HOLD_VAC2;
        if (on)
            hold(bit, 0);                       /* hold the angle before gripping */
        if (!switch_output(output, on))
            return ABORTED;
        wait_ms(ms);                            /* the nozzle must not lift before the part grips or lets go */
        if (!on)
            hold(0, bit);                       /* even if stopped: nothing is held now */
        return motion_aborted ? ABORTED : NULL;
    }
    if (!switch_output(output, on))
        return ABORTED;
    if (output == OUT_VIBRATOR) {
        if (on && ms) {
            bool ok = wait_ms(ms);
            hal_out(output, false);
            return ok ? NULL : ABORTED;
        }
        return NULL;
    }
    if (output == OUT_PUMP || on)               /* a peeler: time to take up the film's slack */
        return wait_ms(output == OUT_PUMP ? PUMP_MS : ms) ? NULL : ABORTED;
    return NULL;
}

/*
 * The drivers forget a part-step when they lose power, so turn the nozzles
 * back to zero before letting go.
 */
static bool
release_rotation(unsigned reasons)
{
    int32_t delta[AXES] = { 0 };

    if ((holds & ~reasons) == 0 && holds && machine_homed && axis_steps[A_Z] == 0) {
        delta[A_I] = -axis_steps[A_I];
        delta[A_J] = -axis_steps[A_J];
        if (!motion_run(delta, 12500, -1, false))
            return false;
    }
    hold(0, reasons);
    return true;
}

const char *
machine_hold_rotation(bool on)
{
    if (on) {
        hold(HOLD_FORCED, 0);
        return NULL;
    }
    return release_rotation(HOLD_FORCED | HOLD_MOVED) ? NULL : ABORTED;
}

void
machine_idle(uint32_t idle_ms)
{
    unsigned lapsed = 0;

    if (idle_ms > HOLD_IDLE_MS)
        lapsed |= holds & HOLD_MOVED;
    if (idle_ms > FORCE_IDLE_MS)
        lapsed |= holds;                        /* cooling beats keeping an abandoned part's angle */
    if (lapsed)
        hold(0, lapsed);                        /* no surprise move: just let go */
}

/* The host went quiet between moves: lift off, let go of the tape, keep the rest. */
void
machine_make_safe(void)
{
    motion_quiesce();
    if (machine_homed && axis_steps[A_Z] != 0
        && !travel(A_Z, -axis_steps[A_Z], Z_HOME_RATE, -1, false))
        return;
    if (hal_in(IN_NEEDLE))
        needle(false);
}

/* Wiring check: at most one millimetre, one motor, position forgotten. */
const char *
machine_jog(int motor, int32_t steps)
{
    static const uint8_t group[MOTORS] = { PWR_X, PWR_Y, PWR_Y, PWR_Z, PWR_H, PWR_H };

    if (motor < 0 || motor >= MOTORS)
        return "motor must be 0 to 5";
    if (steps < -160 || steps > 160)
        return "at most 160 steps";
    machine_homed = false;
    jogged = true;
    if (motor == M_Z)
        z_known = false;
    group_power(group[motor], true);
    if (group[motor] == PWR_H)
        holds |= HOLD_MOVED;
    return motion_jog(motor, steps) ? NULL : ABORTED;
}

void
machine_motors_off(void)
{
    machine_homed = false;
    for (int g = 0; g < POWER_GROUPS; g++) {
        group_on[g] = false;
        hal_enable(g, false);
        hal_vref(g, 0);
    }
    holds = 0;
    powered = jogged = z_known = false;
}

void
machine_all_off(void)
{
    machine_motors_off();
    for (int i = 0; i < OUTPUTS; i++)
        hal_out(i, false);
    pump = valve[0] = valve[1] = false;
}

bool
machine_part_held(void)
{
    return !hal_in(IN_NO_PART1) || !hal_in(IN_NO_PART2);
}

bool
machine_anything_on(void)
{
    return machine_homed || powered || jogged || holds || pump || valve[0] || valve[1];
}

bool machine_pump_on(void) { return pump; }
bool machine_valve_on(int nozzle) { return valve[nozzle]; }
bool machine_turn_powered(void) { return holds != 0; }
