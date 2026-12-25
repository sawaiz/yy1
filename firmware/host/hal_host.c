/*
 * The firmware core on a desktop, with a simple model of the YY1's mechanics
 * behind the pins. It talks on a pseudo-terminal whose path it prints.
 *
 *   yy1host [--speed N] [--trace FILE] [--start X,Y,Z] [--fault NAME]
 *
 * --start is where the machine really is at power-up, in steps from home.
 * --start takes a fourth number for the right Y side; left out, it equals the left.
 * --fault: x-dead, y-dead (left side), y-none (both sides), z-dead, x-stuck, needle-stuck, needle-dead
 * The trace holds 16-byte records: ticks (u64), kind, a, b (u8), padding.
 */
#define _DARWIN_C_SOURCE
#define _DEFAULT_SOURCE
#define _XOPEN_SOURCE 600
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

#include "../src/hal.h"
#include "../src/proto.h"

enum { T_STEP, T_DIR, T_OUT, T_VREF, T_ENABLE };

static uint64_t now, next_ms = TIMER_HZ / 1000, step_at;
static uint32_t ms;
static bool timer_on, level[MOTORS], out[OUTPUTS], vref[POWER_GROUPS], enabled[POWER_GROUPS];
static int32_t at[MOTORS];                      /* true position, steps from home */
static uint32_t needle_changed;
static double speed = 1;
static double real_start;
static const char *fault = "";
static FILE *trace;
static int wire;

void firmware_main(void);

static double
seconds(void)
{
    struct timespec t;

    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec / 1e9;
}

static void
note(int kind, int a, int b)
{
    struct { uint64_t t; uint8_t kind, a, b, pad[5]; } r = { now, (uint8_t)kind, (uint8_t)a,
                                                             (uint8_t)b, { 0 } };
    if (trace)
        fwrite(&r, sizeof r, 1, trace);
}

static int
group(int motor)
{
    static const int g[MOTORS] = { PWR_X, PWR_Y, PWR_Y, PWR_Z, PWR_H, PWR_H };
    return g[motor];
}

void
hal_step(unsigned mask)
{
    note(T_STEP, (int)mask, 0);
    for (int m = 0; m < MOTORS; m++) {
        bool away = m == M_YR ? !level[m] : level[m];
        if (mask >> m & 1 && vref[group(m)] && enabled[group(m)])
            at[m] += away ? 1 : -1;
    }
}

void hal_step_end(void) {}
void hal_dir(int m, bool l) { note(T_DIR, m, l); level[m] = l; }
void hal_vref(int g, bool on) { note(T_VREF, g, on); vref[g] = on; }

void
hal_enable(int g, bool on)
{
    note(T_ENABLE, g, on);
    enabled[g] = on;
    if (trace)
        fflush(trace);
}


void
hal_out(int o, bool on)
{
    note(T_OUT, o, on);
    if (o == OUT_NEEDLE && out[o] != on)
        needle_changed = ms;
    out[o] = on;
}

static bool
is_fault(const char *name)
{
    return strcmp(fault, name) == 0;
}

bool
hal_in(int input)
{
    switch (input) {                            /* switches close 1 mm before zero */
    case IN_HOME_X: return is_fault("x-stuck") || (!is_fault("x-dead") && at[M_X] <= 160);
    case IN_HOME_YL: return !is_fault("y-dead") && !is_fault("y-none") && at[M_YL] <= 160;
    case IN_HOME_YR: return !is_fault("y-none") && at[M_YR] <= 160;
    case IN_HOME_Z: return !is_fault("z-dead") && at[M_Z] >= -150 && at[M_Z] <= 50;
    case IN_NEEDLE:
        if (is_fault("needle-dead"))
            return false;
        if (is_fault("needle-stuck") && needle_changed)
            return true;
        return ms - needle_changed > 40 ? out[OUT_NEEDLE] : !out[OUT_NEEDLE] && needle_changed;
    default: return true;                       /* no part on either nozzle */
    }
}

void hal_timer_start(uint32_t ticks) { timer_on = true; step_at = now + ticks; }
void hal_timer_next(uint32_t ticks) { step_at = now + ticks; }
void hal_timer_stop(void) { timer_on = false; }
uint32_t hal_ms(void) { return ms; }
uint32_t hal_lock(void) { return 0; }
void hal_unlock(uint32_t s) { (void)s; }
const char *hal_reset_cause(void) { return "host"; }

static void
listen_and_pace(void)
{
    struct pollfd p = { .fd = wire, .events = POLLIN };
    double ahead = (double)now / TIMER_HZ / speed - (seconds() - real_start);
    unsigned char buffer[256];
    ssize_t n;

    if (poll(&p, 1, ahead > 0.001 ? (int)(ahead * 1000) : 0) > 0 && p.revents & POLLIN) {
        n = read(wire, buffer, sizeof buffer);
        for (ssize_t i = 0; i < n; i++)
            proto_rx(buffer[i]);
    }
    if (getppid() == 1)                         /* do not outlive the test run */
        exit(0);
}

void
hal_idle(void)
{
    if (timer_on && step_at <= next_ms) {
        now = step_at;
        step_at = now + (1u << 31);
        motion_isr();
        return;
    }
    now = next_ms;
    next_ms += TIMER_HZ / 1000;
    ms++;
    proto_tick();
    listen_and_pace();
}

void
hal_tx(char c)
{
    if (c == '\n' && trace)
        fflush(trace);
    while (write(wire, &c, 1) < 0 && (errno == EAGAIN || errno == EINTR))
        ;
}

int
main(int argc, char **argv)
{
    struct termios raw;
    int slave;

    at[M_X] = 8000;
    at[M_YL] = at[M_YR] = 8000;
    for (int i = 1; i + 1 < argc; i += 2) {
        if (!strcmp(argv[i], "--speed")) {
            speed = atof(argv[i + 1]);
        } else if (!strcmp(argv[i], "--trace")) {
            trace = fopen(argv[i + 1], "wb");
        } else if (!strcmp(argv[i], "--fault")) {
            fault = argv[i + 1];
        } else if (!strcmp(argv[i], "--start")) {
            int n = sscanf(argv[i + 1], "%d,%d,%d,%d", &at[M_X], &at[M_YL], &at[M_Z], &at[M_YR]);
            if (n < 3)
                return 2;
            if (n == 3)
                at[M_YR] = at[M_YL];
        } else {
            return 2;
        }
    }
    if (speed > 1)                              /* the host's heartbeat runs in real time */
        proto_host_timeout_ms = (uint32_t)(1000 * speed);
    wire = posix_openpt(O_RDWR | O_NOCTTY);
    if (wire < 0 || grantpt(wire) || unlockpt(wire))
        return 1;
    slave = open(ptsname(wire), O_RDWR | O_NOCTTY);     /* keeps the line up between clients */
    if (slave < 0 || tcgetattr(slave, &raw))
        return 1;
    cfmakeraw(&raw);
    tcsetattr(slave, TCSANOW, &raw);
    puts(ptsname(wire));
    fflush(stdout);
    real_start = seconds();
    firmware_main();
}
