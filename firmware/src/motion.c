#include "motion.h"

#include "hal.h"

#define DIR_SETUP_TICKS (TIMER_HZ / 50000)          /* 20 us from direction to first step */
#define MIN_TICKS       (TIMER_HZ / 120000)         /* 750 mm/s on X and Y */

#define CAM_RADIUS_MM   15.3f                       /* fits NeoDen's height table to 0.004 mm */
#define CAM_STEPS_REV   12800
#define CAM_MAX_STEPS   3946                        /* 111 degrees, 20.8 mm */
#define CAM_DEEP_STEPS  5205                        /* 146 degrees, 28.05 mm: nozzle holder only */
#define PI_F            3.14159265f

#define MAX_SKEW_STEPS  480                         /* 3 mm between the Y sides while homing */
#define GUARD_STEPS     640                         /* 4 mm: a home switch closes at 1 mm */
#define GUARD_LOOKS     16                          /* 0.1 mm of steps in a row, so that noise does not count */
#define MAX_COPIES      4
#define MAX_PIECES      (4 * MAX_COPIES)

volatile int32_t axis_steps[AXES];
volatile uint8_t motion_aborted;
bool motion_guard;

/* Cautious defaults; M203 and M204 change them until the next reset. */
struct limits axis_limits[AXES] = {
    [A_X] = { 160.0f * 10000 / 60, 160.0f * 1500, 160.0f * 5 },
    [A_Y] = { 160.0f * 4000 / 60, 160.0f * 800, 160.0f * 5 },
    [A_Z] = { 12500, 40000, 800 },
    [A_I] = { 12500, 40000, 800 },
    [A_J] = { 12500, 40000, 800 },
};

struct shaper axis_shaper[2];

/* A shaped move is a list of pieces with constant acceleration. */
static struct piece { float begin, from, speed, accel; } piece[MAX_PIECES];
static int pieces, piece_now;
static float last_step;                             /* seconds since the move began */

static struct {
    int32_t delta[AXES], error[AXES];
    int8_t sign[AXES];
    int32_t total, done;
    float start2, accel2, rate2;                    /* squared speeds, 2 x acceleration */
    int until, jog_motor;
    bool level, shaped, guard_x, guard_y;
    unsigned early;                                 /* looks in a row at a switch that closed too soon */
    unsigned held;                                  /* Y motors that reached their switch */
    int32_t skew;
    volatile bool hit, running;
} mv;

static const uint8_t motors_of[AXES] = {
    [A_X] = 1 << M_X, [A_Y] = 1 << M_YL | 1 << M_YR, [A_Z] = 1 << M_Z,
    [A_I] = 1 << M_H1, [A_J] = 1 << M_H2,
};

static float
root(float x)
{
#if defined(__arm__)
    __asm__("vsqrt.f32 %0, %1" : "=t"(x) : "t"(x));
    return x;
#else
    return __builtin_sqrtf(x);
#endif
}

void
motion_quiesce(void)
{
    hal_timer_stop();
    hal_step_end();
    mv.running = false;
    hal_out(OUT_PEEL_L, false);
    hal_out(OUT_PEEL_R, false);
    hal_out(OUT_VIBRATOR, false);
}

void
motion_abort(enum abort_cause cause)
{
    /* The flag goes first: a step interrupt that cuts in here sees it. */
    if (motion_aborted == ABORT_NONE)
        motion_aborted = (uint8_t)cause;
    motion_quiesce();
}

/* exp(-x) for the small x that damping gives. */
static float
decay(float x)
{
    float term = 1, sum = 1;

    for (int i = 1; i < 12; i++) {
        term *= -x / (float)i;
        sum += term;
    }
    return sum;
}

/*
 * Work out the pieces of a shaped move: the plain accelerate-cruise-brake
 * profile, copied once per impulse, added up and cut at every corner.
 */
static void
shape(float rate, float accel, float start, bool x, bool y)
{
    float weight[MAX_COPIES] = { 1 }, delay[MAX_COPIES] = { 0 };
    float corner[MAX_PIECES], length = (float)mv.total;
    float ramp, peak, up, cruise, from = 0;
    int copies = 1, corners = 0;

    for (int a = 0; a < 2; a++) {
        const struct shaper *s = &axis_shaper[a];
        float q, k, wait;

        if (s->hz <= 0 || !(a ? y : x))
            continue;
        q = root(1 - s->damping * s->damping);
        k = decay(s->damping * PI_F / q);
        wait = 0.5f / (s->hz * q);
        for (int i = 0; i < copies; i++) {
            weight[copies + i] = weight[i] * k / (1 + k);
            weight[i] /= 1 + k;
            delay[copies + i] = delay[i] + wait;
        }
        copies *= 2;
    }

    ramp = (rate * rate - start * start) / (2 * accel);
    peak = rate;
    if (2 * ramp > length) {
        ramp = length / 2;
        peak = root(start * start + accel * length);
    }
    up = (peak - start) / accel;
    cruise = (length - 2 * ramp) / peak;

    for (int i = 0; i < copies; i++) {
        const float at[4] = { 0, up, up + cruise, 2 * up + cruise };
        for (int j = 0; j < 4; j++) {
            float t = delay[i] + at[j];
            int n = corners++;
            for (; n > 0 && corner[n - 1] > t; n--)
                corner[n] = corner[n - 1];
            corner[n] = t;
        }
    }

    pieces = 0;
    for (int n = 0; n + 1 < corners; n++) {
        float width = corner[n + 1] - corner[n], middle = corner[n] + width / 2;
        struct piece *p = &piece[pieces];

        if (width < 1e-7f)
            continue;
        p->begin = corner[n];
        p->from = from;
        p->speed = p->accel = 0;
        for (int i = 0; i < copies; i++) {
            float t = middle - delay[i], back = corner[n] - delay[i];
            if (t < 0 || t > 2 * up + cruise)
                continue;
            if (t < up) {
                p->speed += weight[i] * (start + accel * back);
                p->accel += weight[i] * accel;
            } else if (t < up + cruise) {
                p->speed += weight[i] * peak;
            } else {
                p->speed += weight[i] * (peak - accel * (back - up - cruise));
                p->accel -= weight[i] * accel;
            }
        }
        from += width * (p->speed + p->accel * width / 2);
        pieces++;
    }
    piece_now = 0;
    last_step = 0;
}

/* Motor wires run beside the switch wires, so one odd reading proves nothing. */
static bool
steady(int input, bool level)
{
    static uint8_t looks[INPUTS];

    bool same = hal_in(input) == level;

    if (mv.done == 0 || !same)
        looks[input] = 0;
    if (same && looks[input] < SWITCH_LOOKS)
        looks[input]++;
    return looks[input] >= SWITCH_LOOKS;
}

/* When does the shaped move cross the middle of the next step? */
static uint32_t
shaped_ticks(void)
{
    float want = (float)mv.done + 0.5f, when, gone, v2, gap;
    const struct piece *p;

    while (piece_now + 1 < pieces && piece[piece_now + 1].from <= want)
        piece_now++;
    p = &piece[piece_now];
    gone = want - p->from;
    v2 = p->speed * p->speed + 2 * p->accel * gone;
    v2 = v2 > 0 ? root(v2) : 0;
    when = p->begin + (p->speed + v2 > 1 ? 2 * gone / (p->speed + v2) : 0);
    gap = when - last_step;
    last_step = when;
    if (!(gap * TIMER_HZ > (float)MIN_TICKS))
        return MIN_TICKS;
    return (uint32_t)(gap * TIMER_HZ);
}

static uint32_t
next_ticks(void)
{
    int32_t left = mv.total - mv.done;
    int32_t n = mv.done < left ? mv.done : left;
    float v2 = mv.start2 + mv.accel2 * (float)n;
    uint32_t ticks;

    if (mv.shaped)
        return shaped_ticks();
    if (v2 > mv.rate2)
        v2 = mv.rate2;
    ticks = (uint32_t)((float)TIMER_HZ / root(v2));
    return ticks < MIN_TICKS ? MIN_TICKS : ticks;
}

void
motion_isr(void)
{
    unsigned mask = 0;
    bool any = false;

    if (!mv.running || motion_aborted) {
        hal_timer_stop();
        mv.running = false;
        return;
    }
    /*
     * Going home with counts that say there is far to go: a closed switch
     * means that steps were lost on the way out, and the frame is near.
     */
    if (mv.guard_x || mv.guard_y) {
        if ((mv.guard_x && axis_steps[A_X] > GUARD_STEPS && hal_in(IN_HOME_X))
            || (mv.guard_y && axis_steps[A_Y] > GUARD_STEPS && (hal_in(IN_HOME_YL) || hal_in(IN_HOME_YR)))) {
            if (++mv.early >= GUARD_LOOKS) {
                motion_abort(ABORT_LOST);
                return;
            }
        } else {
            mv.early = 0;
        }
    }
    if (mv.until >= 0 && steady(mv.until, mv.level)) {
        hal_timer_stop();
        mv.hit = true;
        mv.running = false;
        return;
    }
    if (mv.until == UNTIL_ANY_Y) {              /* look at both every time, or the counts go wrong */
        bool left = steady(IN_HOME_YL, true), right = steady(IN_HOME_YR, true);
        any = left || right;
    }
    if (any) {
        hal_timer_stop();
        mv.hit = true;
        mv.running = false;
        return;
    }
    if (mv.until == UNTIL_BOTH_Y) {
        if (steady(IN_HOME_YL, true))
            mv.held |= 1u << M_YL;
        if (steady(IN_HOME_YR, true))
            mv.held |= 1u << M_YR;
        mv.hit = mv.held == motors_of[A_Y];
        if (mv.hit || (mv.held && ++mv.skew > MAX_SKEW_STEPS)) {
            hal_timer_stop();
            mv.running = false;
            return;
        }
    }
    if (mv.jog_motor >= 0) {
        mask = 1u << mv.jog_motor;
    } else {
        for (int a = 0; a < AXES; a++) {
            mv.error[a] += mv.delta[a];
            if (mv.error[a] >= mv.total) {
                mv.error[a] -= mv.total;
                mask |= motors_of[a];
                axis_steps[a] += mv.sign[a];
            }
        }
    }
    hal_step(mask & ~mv.held);
    if (++mv.done >= mv.total) {
        hal_timer_stop();
        mv.running = false;
    } else {
        hal_timer_next(next_ticks());               /* long enough to shape the pulse */
    }
    hal_step_end();
}

static void
set_direction(int axis, bool away)
{
    switch (axis) {
    case A_X: hal_dir(M_X, away); break;
    case A_Y: hal_dir(M_YL, away); hal_dir(M_YR, !away); break;     /* facing motors */
    case A_Z: hal_dir(M_Z, away); break;
    case A_I: hal_dir(M_H1, away); break;
    case A_J: hal_dir(M_H2, away); break;
    }
}

static bool
run(void)
{
    mv.done = 0;
    mv.hit = false;
    mv.held = 0;
    mv.skew = 0;
    if (motion_aborted)
        return false;
    if (mv.total == 0)
        return true;
    mv.running = true;
    hal_timer_start(DIR_SETUP_TICKS + (mv.shaped ? shaped_ticks() : 0));
    if (motion_aborted)                             /* landed just before the start */
        motion_quiesce();
    while (mv.running)
        hal_idle();
    return !motion_aborted;
}

bool
motion_run(const int32_t delta[AXES], float rate, int until, bool level)
{
    float accel = 1e9f, start = 1e9f;

    mv.total = 0;
    for (int a = 0; a < AXES; a++) {
        mv.sign[a] = delta[a] < 0 ? -1 : 1;
        mv.delta[a] = delta[a] < 0 ? -delta[a] : delta[a];
        if (mv.delta[a] > mv.total)
            mv.total = mv.delta[a];
    }
    for (int a = 0; a < AXES; a++) {
        const struct limits *l = &axis_limits[a];
        float scale;

        mv.error[a] = mv.total / 2;
        if (mv.delta[a] == 0)
            continue;
        set_direction(a, mv.sign[a] > 0);
        /* Speed of the busiest axis at which this one meets its limit. */
        scale = (float)mv.total / (float)mv.delta[a];
        if (l->rate * scale < rate)
            rate = l->rate * scale;
        if (l->accel * scale < accel)
            accel = l->accel * scale;
        if (l->start * scale < start)
            start = l->start * scale;
    }
    if (rate < 1)
        rate = 1;
    if (start > rate)
        start = rate;
    mv.rate2 = rate * rate;
    mv.start2 = start * start;
    mv.accel2 = 2 * accel;
    mv.until = until;
    mv.level = level;
    mv.jog_motor = -1;
    mv.early = 0;
    mv.guard_x = motion_guard && until < 0 && delta[A_X] < 0;
    mv.guard_y = motion_guard && until < 0 && delta[A_Y] < 0;
    mv.shaped = until == -1 && mv.total
        && ((mv.delta[A_X] && axis_shaper[A_X].hz > 0) || (mv.delta[A_Y] && axis_shaper[A_Y].hz > 0));
    if (mv.shaped)
        shape(rate, accel, start, mv.delta[A_X] != 0, mv.delta[A_Y] != 0);
    return run();
}

bool
motion_hit(void)
{
    return mv.hit;
}

bool
motion_skewed(void)
{
    return mv.skew > MAX_SKEW_STEPS;
}

bool
motion_jog(int motor, int32_t steps)
{
    hal_dir(motor, steps > 0);
    mv.total = steps < 0 ? -steps : steps;
    mv.rate2 = mv.start2 = 400.0f * 400.0f;
    mv.accel2 = 0;
    mv.until = -1;
    mv.jog_motor = motor;
    mv.guard_x = mv.guard_y = false;
    mv.shaped = false;
    return run();
}

bool
wait_ms(uint32_t ms)
{
    uint32_t begin = hal_ms();

    while (!motion_aborted && hal_ms() - begin < ms)
        hal_idle();
    return !motion_aborted;
}

/* Cosine on 0..pi, good to about 1e-6. */
static float
cosine(float x)
{
    float s = 1, x2;

    if (x > PI_F / 2) {
        x = PI_F - x;
        s = -1;
    }
    x2 = x * x;
    return s * (1 + x2 * (-1 / 2.0f + x2 * (1 / 24.0f + x2 * (-1 / 720.0f
        + x2 * (1 / 40320.0f - x2 / 3628800.0f)))));
}

float
cam_steps_to_mm(int32_t steps)
{
    int32_t n = steps < 0 ? -steps : steps;
    float mm = CAM_RADIUS_MM * (1 - cosine((float)n * (2 * PI_F / CAM_STEPS_REV)));

    return steps < 0 ? -mm : mm;
}

bool
cam_mm_to_steps(float mm, int32_t *steps, bool deep)
{
    float want = mm < 0 ? -mm : mm;
    int32_t low = 0, high = deep ? CAM_DEEP_STEPS : CAM_MAX_STEPS;

    if (!(want <= cam_steps_to_mm(high)))
        return false;
    while (low < high) {                            /* first step at or past the target */
        int32_t mid = (low + high) / 2;
        if (cam_steps_to_mm(mid) < want)
            low = mid + 1;
        else
            high = mid;
    }
    if (low > 0 && want - cam_steps_to_mm(low - 1) < cam_steps_to_mm(low) - want)
        low--;
    *steps = mm < 0 ? -low : low;
    return true;
}
