/*
 * The firmware core on a desktop, with a simple model of the YY1's mechanics
 * behind the pins. It talks on a pseudo-terminal whose path it prints.
 *
 *   yy1host [--speed N] [--trace FILE] [--start X,Y,Z] [--fault NAME]
 *
 * --start is where the machine really is at power-up, in steps from home.
 * --start takes a fourth number for the right Y side; left out, it equals the left.
 * --fault: x-dead, y-dead (left side), y-none (both sides), z-dead, x-stuck, needle-stuck, needle-dead,
 * noise (now and then a home switch reads wrong for one look)
 * --camera: good, silent, short, extra, restart, deaf (misses every other change of view). A stand-in for the stock up-camera, which like
 * the real one ignores an exposure command that comes too soon after a view command.
 * --marks "X,Y;X,Y": where board marks really are, in mm. The stand-in for the down-camera reports the one in view,
 * but only to search kind 10, so that the caller has to try more than one. It misbehaves as --camera says too.
 * --screen FILE: a stand-in for the touchscreen. FILE holds its memory (128 KB) and then control words, shared
 * with the test: 0 powered, 1 a key to press, 2 speed (0 = 115200, 1 = 806400). The Pi's end of the screen
 * stream is a second pseudo-terminal, printed on the second line.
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
#include <sys/mman.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

#include "../src/hal.h"
#include "../src/mailbox.h"
#include "../src/proto.h"
#include "../src/screen_map.h"

enum { T_STEP, T_DIR, T_OUT, T_VREF, T_ENABLE };

static uint64_t now, next_ms = TIMER_HZ / 1000, step_at;
static uint32_t ms;
static bool timer_on, level[MOTORS], out[OUTPUTS], vref[POWER_GROUPS], enabled[POWER_GROUPS];
static int32_t at[MOTORS];                      /* true position, steps from home */
static uint32_t needle_changed;
static double speed = 1;
static double real_start;
static const char *fault = "", *camera = "good";
static FILE *trace;
static int wire, pi_screen = -1;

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

static uint64_t stepped[MOTORS], stall_gap;    /* --stall MOTOR,LEVEL,STEPS_PER_S */
static int stall_motor = -1, stall_level;
unsigned hal_step_ns(void) { return 3000; }

void
hal_step(unsigned mask)
{
    note(T_STEP, (int)mask, 0);
    for (int m = 0; m < MOTORS; m++) {
        bool away = m == M_YR ? !level[m] : level[m];
        if (mask >> m & 1) {
            uint64_t gap = now - stepped[m];
            stepped[m] = now;
            if (m == stall_motor && level[m] == stall_level && gap < stall_gap)
                continue;                       /* too fast: the motor does not follow */
        }
        if (mask >> m & 1 && vref[group(m)] && enabled[group(m)])
            at[m] += away ? 1 : -1;
    }
}

void hal_step_end(void) {}
void hal_dir(int m, bool l) { note(T_DIR, m, l); level[m] = l; }
void hal_vref(int g, unsigned percent) { note(T_VREF, g, (int)percent); vref[g] = percent != 0; }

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

static bool switch_at(int input);

bool
hal_in(int input)
{
    static unsigned looks;

    if (is_fault("noise") && input <= IN_HOME_Z && ++looks % 1013 == 0)
        return !switch_at(input);
    return switch_at(input);
}

static bool
switch_at(int input)
{
    switch (input) {                            /* switches close 1 mm before zero */
    case IN_NO_PART1: return !is_fault("held1");
    case IN_NO_PART2: return !is_fault("held2");
    case IN_HOME_X: return is_fault("x-stuck") || (!is_fault("x-dead") && at[M_X] <= 160 && at[M_YL] < 640);   /* out of reach further forward */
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

static void camera_tick(void);
static void display_tick(void);
static int terminal(void);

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
    camera_tick();
    display_tick();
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

/* ---- touchscreen ---- */

#define SCREEN_BYTES 0x20000
static uint8_t *display;                        /* its memory, then the control words */
static bool our_fast;
static uint8_t dframe[260], dreply[270];
static unsigned dfill, dlength;
static uint32_t dreply_at;

void hal_screen_send(void) {}
void hal_screen_speed(bool fast) { our_fast = fast; }
bool hal_clock_good(void) { return true; }

static void
display_take(uint8_t byte)
{
    if (dfill == 0 && byte != 0x5A)
        return;
    if (dfill == 1 && byte != 0xA5) {
        dfill = 0;
        return;
    }
    dframe[dfill++] = byte;
    if (dfill < 4 || dfill < 3u + dframe[2])
        return;
    dfill = 0;
    unsigned where = 2u * (unsigned)(dframe[4] << 8 | dframe[5]), n = dframe[2];
    memcpy(dreply, "\x5A\xA5\x03\x82OK", 6);
    dlength = 6;
    dreply_at = ms + 3;
    if (dframe[3] == 0x82) {
        memcpy(display + where, dframe + 6, n - 3);
        if (where == 0x154 && n == 15 && dframe[7] == 1 && dframe[8] == 59) {
            memcpy(display + 0x18000, "YY1:0.10", 8);
            display[where] = 0;
        }
        if (where == 0x18)                         /* register 0C: speed */
            display[SCREEN_BYTES + 2] = dframe[9] == 4;
    } else if (dframe[3] == 0x83) {
        n = dframe[6];
        dreply[2] = (uint8_t)(4 + 2 * n);
        memcpy(dreply + 3, dframe + 3, 4);
        memcpy(dreply + 7, display + where, 2 * n);
        dlength = 7 + 2 * n;
    }
}

static void
display_tick(void)
{
    static bool was_on;
    uint8_t *control, byte;
    bool heard;

    if (!display)
        return;
    if (pi_screen >= 0) {                       /* as OpenOCD would move it */
        unsigned char c;
        struct pollfd p = { .fd = pi_screen, .events = POLLIN };
        while (poll(&p, 1, 0) > 0 && p.revents & POLLIN && mailbox_offer(CH_SCREEN, NULL)
               && read(pi_screen, &c, 1) == 1)
            mailbox_offer(CH_SCREEN, &c);
        while (mailbox_take(CH_SCREEN, &c))
            (void)!write(pi_screen, &c, 1);
    }
    control = display + SCREEN_BYTES;
    if (!control[0]) {
        was_on = false;
    } else if (!was_on) {                       /* loses its memory and its speed with the power */
        memset(display, 0, SCREEN_BYTES);
        control[2] = 0;
        dfill = dlength = 0;
        was_on = true;
    }
    heard = control[0] && control[2] == our_fast;
    for (int i = 0; i < (our_fast ? 80 : 11) && screen_next(&byte); i++)
        if (heard)
            display_take(byte);
    if (control[1] && heard) {
        const uint8_t key[] = { 0x5A, 0xA5, 6, 0x83, SCREEN_KEYS >> 8, SCREEN_KEYS & 255, 1, 0, control[1] };
        control[1] = 0;
        for (unsigned i = 0; i < sizeof key; i++)
            screen_rx(key[i]);
    }
    if (dlength && ms >= dreply_at) {
        for (unsigned i = 0; heard && i < dlength; i++)
            screen_rx(dreply[i]);
        dlength = 0;
    }
}

/* ---- up-camera ---- */

static uint8_t cam_frame[8], cam_reply[40];
static unsigned cam_fill, cam_length, cam_exposure;
static uint32_t cam_due, cam_view_at;
static bool cam_wide, cam_lit, head_light = true;

/* ---- down-camera ---- */

static float mark[8][2];
static int marks;
static uint8_t head_frame[8], head_reply[256];
static unsigned head_fill, head_length, head_exposure;
static uint32_t head_due, head_view_at;
static bool head_wide = true;

static void
head_tx(uint8_t byte)
{
    head_frame[head_fill++] = byte;
    if (head_frame[0] != 0x55) {
        head_fill = 0;
        return;
    }
    if (head_fill < 2 || head_fill < 2u + head_frame[1])
        return;
    head_fill = 0;
    switch (head_frame[2]) {
    case 0x35: head_light = head_frame[3]; break;
    case 0x32: head_wide = !head_frame[3]; head_view_at = ms; break;
    case 0x37:
        if (ms - head_view_at >= 100)
            head_exposure = head_frame[3];
        break;
    case 0x01:
        if (!head_light || cam_lit || head_wide || head_exposure != 100 || head_frame[4] != 10 || !strcmp(camera, "silent"))
            break;
        for (int i = 0; i < marks; i++) {
            double x = mark[i][0] - at[M_X] / 160.0, y = mark[i][1] - (368 - at[M_YL] / 160.0);
            unsigned v[4] = { 0, 0, 700, 700 };
            if (x < -4.7 || x > 4.7 || y < -4.7 || y > 4.7)
                continue;
            v[0] = (unsigned)(12000.5 + x * 2500);
            v[1] = (unsigned)(12000.5 - y * 2500);
            for (int k = 0; k < 4; k++) {
                head_reply[2 * k] = (uint8_t)v[k];
                head_reply[2 * k + 1] = (uint8_t)(v[k] >> 8);
            }
            head_length = !strcmp(camera, "short") ? 7 : !strcmp(camera, "extra") ? 9 : 8;
            if (!strcmp(camera, "restart")) {
                head_length = 26;
                memcpy(head_reply, "camera start successfull\r\n", 26);
                camera = "good";
                head_exposure = 0;
            }
            head_due = ms + 200;
            break;
        }
        break;
    case 0x03: {                                /* a count, then twelve bytes for each shape in view */
        double scale = head_wide ? 1250 : 2500, reach = head_wide ? 9.4 : 4.7;
        unsigned n = 0;
        if (!head_light || cam_lit || head_exposure != (head_wide ? 200u : 100u) || !strcmp(camera, "silent"))
            break;
        for (int i = 0; i < marks; i++) {
            double x = mark[i][0] - at[M_X] / 160.0, y = mark[i][1] - (368 - at[M_YL] / 160.0);
            unsigned v[6] = { (unsigned)(12000.5 + x * scale), (unsigned)(12000.5 - y * scale), (unsigned)scale, (unsigned)scale, 0, 127 };
            if (x < -reach || x > reach || y < -reach || y > reach)
                continue;
            for (int k = 0; k < 6; k++) {
                head_reply[1 + 12 * n + 2 * k] = (uint8_t)v[k];
                head_reply[2 + 12 * n + 2 * k] = (uint8_t)(v[k] >> 8);
            }
            n++;
        }
        head_reply[0] = (uint8_t)n;
        head_length = 1 + 12 * n - !strcmp(camera, "short") + !strcmp(camera, "extra");
        head_due = ms + 200;
    }
    }
}

void
hal_cam_tx(int which, uint8_t byte)
{
    if (which == CAM_DOWN) {
        head_tx(byte);
        return;
    }
    cam_frame[cam_fill++] = byte;
    if (cam_frame[0] != 0x55) {
        cam_fill = 0;
        return;
    }
    if (cam_fill < 2 || cam_fill < 2u + cam_frame[1])
        return;
    cam_fill = 0;
    switch (cam_frame[2]) {
    case 0x35: cam_lit = cam_frame[3]; break;
    case 0x32: {
        static bool missed;
        missed = !missed && !strcmp(camera, "deaf");
        if (!missed)
            cam_wide = !cam_frame[3];
        cam_view_at = ms;
        break;
    }
    case 0x37:
        if (ms - cam_view_at >= 100)
            cam_exposure = cam_frame[3];
        break;
    case 0x02: {
        /* 12.1 x 11.1 mm, 0.2 mm right and 0.1 mm back of centre, turned 2 degrees */
        unsigned f = cam_wide ? 2 : 1;
        unsigned v[5] = { 12000 - 560 / f, 12000 - 280 / f, 33880 / f, 31080 / f, 35 };
        if (!cam_lit || head_light || (cam_exposure != (cam_wide ? 200u : 100u) && strcmp(camera, "deaf")) || !strcmp(camera, "silent"))
            break;
        for (int i = 0; i < 5; i++) {
            cam_reply[2 * i] = (uint8_t)v[i];
            cam_reply[2 * i + 1] = (uint8_t)(v[i] >> 8);
        }
        cam_length = !strcmp(camera, "short") ? 9 : !strcmp(camera, "extra") ? 11 : 10;
        if (!strcmp(camera, "restart")) {
            cam_length = 26;
            memcpy(cam_reply, "camera start successfull\r\n", 26);
            camera = "good";                    /* once */
            cam_exposure = 0;
            cam_lit = false;
        }
        cam_due = ms + 200;
        break;
    }
    }
}

static void
camera_tick(void)
{
    if (cam_length && ms >= cam_due) {
        for (unsigned i = 0; i < cam_length; i++)
            camera_rx(CAM_UP, cam_reply[i]);
        cam_length = 0;
    }
    if (head_length && ms >= head_due) {
        for (unsigned i = 0; i < head_length; i++)
            camera_rx(CAM_DOWN, head_reply[i]);
        head_length = 0;
    }
}

static int
terminal(void)
{
    struct termios raw;
    int slave, master = posix_openpt(O_RDWR | O_NOCTTY);

    if (master < 0 || grantpt(master) || unlockpt(master))
        exit(1);
    slave = open(ptsname(master), O_RDWR | O_NOCTTY);   /* keeps the line up between clients */
    if (slave < 0 || tcgetattr(slave, &raw))
        exit(1);
    cfmakeraw(&raw);
    tcsetattr(slave, TCSANOW, &raw);
    puts(ptsname(master));
    return master;
}

int
main(int argc, char **argv)
{
    const char *shared = NULL;

    at[M_X] = 8000;
    at[M_YL] = at[M_YR] = 8000;
    for (int i = 1; i + 1 < argc; i += 2) {
        if (!strcmp(argv[i], "--speed")) {
            speed = atof(argv[i + 1]);
        } else if (!strcmp(argv[i], "--trace")) {
            trace = fopen(argv[i + 1], "wb");
        } else if (!strcmp(argv[i], "--fault")) {
            fault = argv[i + 1];
        } else if (!strcmp(argv[i], "--stall")) {
            double most;
            if (sscanf(argv[i + 1], "%d,%d,%lf", &stall_motor, &stall_level, &most) != 3)
                return 2;
            stall_gap = (uint64_t)(TIMER_HZ / most);
        } else if (!strcmp(argv[i], "--camera")) {
            camera = argv[i + 1];
        } else if (!strcmp(argv[i], "--marks")) {
            for (char *s = argv[i + 1]; s && marks < 8; s = strchr(s, ';') ? strchr(s, ';') + 1 : NULL)
                if (sscanf(s, "%f,%f", &mark[marks][0], &mark[marks][1]) == 2)
                    marks++;
        } else if (!strcmp(argv[i], "--abandon")) {      /* ms, instead of 15 minutes */
            proto_abandoned_ms = atoi(argv[i + 1]);
        } else if (!strcmp(argv[i], "--screen")) {
            shared = argv[i + 1];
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
    wire = terminal();
    if (shared) {
        int file = open(shared, O_RDWR);
        if (file < 0)
            return 1;
        display = mmap(NULL, SCREEN_BYTES + 64, PROT_READ | PROT_WRITE, MAP_SHARED, file, 0);
        if (display == MAP_FAILED)
            return 1;
        pi_screen = terminal();
    }
    fflush(stdout);
    real_start = seconds();
    firmware_main();
}
