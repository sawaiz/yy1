#include "motion.h"

#include "hal.h"

#define DIR_SETUP_TICKS (TIMER_HZ / 50000)          /* 20 us from direction to first step */
#define MIN_TICKS       (TIMER_HZ / 60000)

#define CAM_RADIUS_MM   15.0f
#define CAM_STEPS_REV   12800
#define CAM_MAX_STEPS   3946                        /* 111 degrees */
#define PI_F            3.14159265f

volatile int32_t axis_steps[AXES];
volatile uint8_t motion_aborted;

/* Cautious defaults; M203 and M204 change them until the next reset. */
struct limits axis_limits[AXES] = {
    [A_X] = { 160.0f * 10000 / 60, 160.0f * 1500, 160.0f * 5 },
    [A_Y] = { 160.0f * 4000 / 60, 160.0f * 800, 160.0f * 5 },
    [A_Z] = { 12500, 40000, 800 },
    [A_I] = { 12500, 40000, 800 },
    [A_J] = { 12500, 40000, 800 },
};

static struct {
    int32_t delta[AXES], error[AXES];
    int8_t sign[AXES];
    int32_t total, done;
    float start2, accel2, rate2;                    /* squared speeds, 2 x acceleration */
    int until, jog_motor;
    bool level;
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

static uint32_t
next_ticks(void)
{
    int32_t left = mv.total - mv.done;
    int32_t n = mv.done < left ? mv.done : left;
    float v2 = mv.start2 + mv.accel2 * (float)n;
    uint32_t ticks;

    if (v2 > mv.rate2)
        v2 = mv.rate2;
    ticks = (uint32_t)((float)TIMER_HZ / root(v2));
    return ticks < MIN_TICKS ? MIN_TICKS : ticks;
}

void
motion_isr(void)
{
    unsigned mask = 0;

    if (!mv.running || motion_aborted) {
        hal_timer_stop();
        mv.running = false;
        return;
    }
    if (mv.until >= 0 && hal_in(mv.until) == mv.level) {
        hal_timer_stop();
        mv.hit = true;
        mv.running = false;
        return;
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
    hal_step(mask);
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
    if (motion_aborted)
        return false;
    if (mv.total == 0)
        return true;
    mv.running = true;
    hal_timer_start(DIR_SETUP_TICKS);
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
    return run();
}

bool
motion_hit(void)
{
    return mv.hit;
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
cam_mm_to_steps(float mm, int32_t *steps)
{
    float want = mm < 0 ? -mm : mm;
    int32_t low = 0, high = CAM_MAX_STEPS;

    if (want > cam_steps_to_mm(CAM_MAX_STEPS))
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
