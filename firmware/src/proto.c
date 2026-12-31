/*
 * Line protocol, 115200 8N1. Every line is answered with COMPLETE or
 * `error: ...`. Two bytes act at once, wherever they arrive:
 *   0x18  stop        0x05  heartbeat, which also turns the host watchdog on
 */
#include <stddef.h>

#include "camera.h"
#include "hal.h"
#include "journal.h"
#include "machine.h"
#include "proto.h"
#include "screen.h"

#define LINE_MAX_LEN    250
#define QUEUE           4

uint32_t proto_host_timeout_ms = 1000;
int32_t proto_abandoned_ms = 900000;             /* 15 minutes without a word: switch off */

static char queue[QUEUE][LINE_MAX_LEN + 1];
static volatile uint8_t q_head, q_tail;         /* head: being written by proto_rx */
static uint16_t fill;
static bool too_long;
static bool only_asked;                         /* a question, not a use of the machine */
static volatile bool overrun, busy, watchdog;
static volatile bool deserted;                  /* host went quiet: pause, but stay homed */
static volatile uint32_t last_heard;
static volatile bool lost, screen_stop, new_stage;
static volatile uint8_t stage;

/* ---- interrupt side ---- */

static void
halt(enum abort_cause cause)
{
    machine_homed = false;
    /* Only a command that exists can answer for it. */
    if (busy || q_head != q_tail || fill)
        motion_abort(cause);
    else
        motion_quiesce();
}

void
proto_rx(uint8_t byte)
{
    last_heard = hal_ms();
    if (byte == 0x18) {
        if (busy || machine_homed)              /* the host repeats it; once is enough here */
            journal_note(EV_STOP, 0);
        halt(ABORT_STOP);
        return;
    }
    if (byte == 0x05) {
        if (!watchdog && lost)
            journal_note(EV_HOST_BACK, 0);
        lost = false;
        watchdog = true;
        return;
    }
    if (byte == '\r')
        return;
    if (byte != '\n') {
        if (fill < LINE_MAX_LEN)
            queue[q_head][fill++] = (char)byte;
        else
            too_long = true;
        return;
    }
    if (too_long || (uint8_t)((q_head + 1) % QUEUE) == q_tail) {
        overrun = true;
    } else {
        queue[q_head][fill] = 0;
        q_head = (uint8_t)((q_head + 1) % QUEUE);
    }
    fill = 0;
    too_long = false;
}

void
proto_tick(void)
{
    screen_tick();
    if (screen_stop) {
        screen_stop = false;
        journal_note(EV_STOP, 1);
        halt(ABORT_STOP);
    }
    if (watchdog && hal_ms() - last_heard > proto_host_timeout_ms) {
        watchdog = false;                       /* until the host is back */
        lost = true;
        stage = 0;
        fill = 0;                               /* half a line would spoil the next one */
        too_long = false;
        journal_note(EV_HOST_LOST, machine_homed);
        if (machine_homed)
            deserted = true;                    /* let the move in hand finish */
        else
            halt(ABORT_TIMEOUT);
    }
}

void proto_screen_stop(void) { screen_stop = true; }
uint32_t proto_off_seconds(void)
{
    uint32_t elapsed = hal_ms() - last_heard;
    uint32_t limit = (uint32_t)proto_abandoned_ms;
    return elapsed >= limit ? 0 : (limit - elapsed + 999u) / 1000u;
}

bool proto_host_online(void) { return watchdog; }
bool proto_host_lost(void) { return lost; }
int proto_host_stage(void) { return stage; }

bool
proto_host_new_stage(void)
{
    bool is = new_stage;

    new_stage = false;
    return is;
}

/* ---- output ---- */

static void
put(const char *s)
{
    while (*s)
        hal_tx(*s++);
}

static void
put_int(int32_t v)
{
    char text[12];
    int n = 0;
    uint32_t u = v < 0 ? 0u - (uint32_t)v : (uint32_t)v;

    if (v < 0)
        hal_tx('-');
    do
        text[n++] = (char)('0' + u % 10);
    while (u /= 10);
    while (n)
        hal_tx(text[--n]);
}

static void
put_fixed(float v)                              /* four decimals */
{
    int32_t scaled = (int32_t)(v * 10000.0f + (v < 0 ? -0.5f : 0.5f));
    int32_t whole = scaled / 10000, part = scaled % 10000;

    if (scaled < 0) {
        hal_tx('-');
        whole = -whole;
        part = -part;
    }
    put_int(whole);
    hal_tx('.');
    for (int32_t d = 1000; d; d /= 10)
        hal_tx((char)('0' + part / d % 10));
}

/* ---- commands ---- */

struct words {
    uint32_t seen;                              /* bit per letter */
    float value[26];
};

static bool
has(const struct words *w, char c)
{
    return w->seen >> (c - 'A') & 1;
}

static float
get(const struct words *w, char c)
{
    return w->value[c - 'A'];
}

static const char *
parse(const char *s, struct words *w, char *code, int *number)
{
    bool first = true;

    w->seen = 0;
    *code = 0;
    for (;;) {
        float value = 0, scale = 1;
        bool minus = false, dot = false;
        int digits = 0;
        char letter;

        while (*s == ' ' || *s == '\t')
            s++;
        if (*s == 0 || *s == ';')
            return NULL;
        letter = *s++;
        if (letter < 'A' || letter > 'Z')
            return "bad gcode";
        if (*s == '-' || *s == '+')
            minus = *s++ == '-';
        for (; (*s >= '0' && *s <= '9') || (*s == '.' && !dot); s++) {
            if (*s == '.') {
                dot = true;
                continue;
            }
            if (++digits > 12)
                return "bad gcode";
            value = value * 10 + (float)(*s - '0');
            if (dot)
                scale *= 10;
        }
        if (!digits)
            return "bad gcode";
        value /= scale;
        if (value > 1e7f)
            return "bad gcode";
        if (minus)
            value = -value;
        if (first) {
            if (value < 0 || value > 999 || value != (float)(int)value)
                return "bad gcode";
            *code = letter;
            *number = (int)value;
            first = false;
            continue;
        }
        if (has(w, letter))
            return "bad gcode";
        w->seen |= 1u << (letter - 'A');
        w->value[letter - 'A'] = value;
    }
}

static bool
only(const struct words *w, const char *allowed)
{
    uint32_t mask = 0;

    while (*allowed)
        mask |= 1u << (*allowed++ - 'A');
    return (w->seen & ~mask) == 0;
}

static const char AXIS[] = "XYZIJ";

static const char *
do_move(const struct words *w, bool contact)
{
    struct move m = { .contact = contact };

    if (!only(w, "XYZIJF"))
        return "bad gcode";
    for (int a = 0; a < AXES; a++) {
        m.set[a] = has(w, AXIS[a]);
        m.to[a] = m.set[a] ? get(w, AXIS[a]) : 0;
    }
    m.feed = has(w, 'F') ? get(w, 'F') : 0;
    return machine_move(&m);
}

static const char *
do_actuate(const struct words *w)
{
    static const struct { char letter; uint8_t output; } map[] = {
        { 'P', OUT_PUMP }, { 'V', OUT_VAC1 }, { 'W', OUT_VAC2 }, { 'D', OUT_NEEDLE },
        { 'L', OUT_PEEL_L }, { 'R', OUT_PEEL_R }, { 'S', OUT_VIBRATOR } };
    uint32_t ms = 0;

    /* T and B (camera lights in the community fork) would drive what are
     * probably the stock cameras' serial lines, so they are refused. */
    if (!only(w, "PVWDLRSEQ"))
        return "bad gcode";
    for (int i = 0; i < 26; i++)
        if (i != 'Q' - 'A' && w->seen >> i & 1 && w->value[i] != 0 && w->value[i] != 1)
            return "actuators take 0 or 1";
    if (has(w, 'Q')) {
        if (get(w, 'Q') < 0 || get(w, 'Q') > 10000)
            return "Q must be 0 to 10000 ms";
        ms = (uint32_t)get(w, 'Q');
    }
    for (unsigned i = 0; i < sizeof map / sizeof map[0]; i++) {
        const char *error;
        if (!has(w, map[i].letter))
            continue;
        bool shakes = map[i].output == OUT_VIBRATOR;    /* without a time it runs until it is switched off */
        error = machine_output(map[i].output, get(w, map[i].letter) != 0, !shakes && !has(w, 'Q') ? VALVE_MS : ms);
        if (error)
            return error;
    }
    return has(w, 'E') ? machine_hold_rotation(get(w, 'E') != 0) : NULL;
}

static const char *
do_sensor(const struct words *w)
{
    int n = has(w, 'N') ? (int)get(w, 'N') : 0;

    if (n != 1 && n != 2)
        return "unknown sensor";
    put(n == 1 ? "ok V:" : "ok W:");
    put_int(!hal_in(n == 1 ? IN_NO_PART1 : IN_NO_PART2));
    put("\n");
    return NULL;
}

static void
do_position(void)
{
    float p[AXES];

    machine_position(p);
    put("ok");
    for (int a = 0; a < AXES; a++) {
        hal_tx(' ');
        hal_tx(AXIS[a]);
        hal_tx(':');
        put_fixed(p[a]);
    }
    put("\n");
}

static void
do_inputs(void)
{
    static const char *const names[INPUTS] = { "X", "YL", "YR", "Z", "NEEDLE", "S1", "S2" };

    put("ok");
    for (int i = 0; i < INPUTS; i++) {
        hal_tx(' ');
        put(names[i]);
        hal_tx(':');
        put_int(hal_in(i));
    }
    put("\n");
}

/* M203: top speed, M204: acceleration. X/Y in mm, Z/I/J in degrees. */
static const char *
do_tune(const struct words *w, bool accel)
{
    static const float unit[AXES] = { 160, 160, 12800 / 360.0f, 12800 / 360.0f, 12800 / 360.0f };
    static const float top_rate[AXES] = { 45000, 45000, 168000, 168000, 168000 };
    static const float top_accel[AXES] = { 30000, 30000, 60000, 60000, 60000 };

    if (!only(w, "XYZIJ"))
        return "bad gcode";
    for (int a = 0; a < AXES; a++)
        if (has(w, AXIS[a]) && !(get(w, AXIS[a]) >= 10
            && get(w, AXIS[a]) <= (accel ? top_accel[a] : top_rate[a])))
            return "limit out of range";
    put("ok");
    for (int a = 0; a < AXES; a++) {
        float per = accel ? unit[a] : unit[a] / 60;
        float *slot = accel ? &axis_limits[a].accel : &axis_limits[a].rate;
        if (has(w, AXIS[a]))
            *slot = get(w, AXIS[a]) * per;
        hal_tx(' ');
        hal_tx(AXIS[a]);
        hal_tx(':');
        put_fixed(*slot / per);
    }
    put("\n");
    return NULL;
}

/* M593: input shaping. X and Y in Hz, 0 = off. D is the damping ratio. */
static const char *
do_shaper(const struct words *w)
{
    if (!only(w, "XYD"))
        return "bad gcode";
    if (has(w, 'D') && !(get(w, 'D') >= 0 && get(w, 'D') <= 0.5f))
        return "D must be 0 to 0.5";
    for (int a = 0; a < 2; a++)
        if (has(w, AXIS[a]) && get(w, AXIS[a]) != 0
            && !(get(w, AXIS[a]) >= 5 && get(w, AXIS[a]) <= 200))
            return "frequency must be 5 to 200 Hz, or 0";
    put("ok");
    for (int a = 0; a < 2; a++) {
        if (has(w, AXIS[a]))
            axis_shaper[a].hz = get(w, AXIS[a]);
        if (has(w, 'D'))
            axis_shaper[a].damping = get(w, 'D');
        hal_tx(' ');
        hal_tx(AXIS[a]);
        hal_tx(':');
        put_fixed(axis_shaper[a].hz);
    }
    put(" D:");
    put_fixed(axis_shaper[0].damping);
    put("\n");
    return NULL;
}

/* M906: motor current in percent, E for both nozzle motors. Checked before anything changes. */
static const char *
do_current(const struct words *w)
{
    static const char name[] = "XYZE";
    static const uint8_t group[] = { PWR_X, PWR_Y, PWR_Z, PWR_H };
    unsigned now, was[4];

    if (!only(w, name))
        return "bad gcode";
    for (int i = 0; i < 4; i++)
        machine_current(group[i], 0, &was[i]);
    for (int i = 0; i < 4; i++)
        if (has(w, name[i]) && !(get(w, name[i]) >= 1 && get(w, name[i]) <= 100
            && machine_current(group[i], (unsigned)get(w, name[i]), &now))) {
            while (i--)
                machine_current(group[i], was[i], &now);
            return "current must be 30 to 100";
        }
    put("ok");
    for (int i = 0; i < 4; i++) {
        machine_current(group[i], 0, &now);
        hal_tx(' ');
        hal_tx(name[i]);
        hal_tx(':');
        put_fixed((float)now);
    }
    put("\n");
    return NULL;
}

static const char *
say_look(enum cam_result result, const uint16_t *answer, const char *field)
{
    switch (result) {
    case CAM_STOPPED: return "stopped";
    case CAM_NONE: put("ok NONE\n"); break;
    case CAM_GARBLED: put("ok GARBLED\n"); break;
    case CAM_RESTARTED: put("ok RESTARTED\n"); break;
    case CAM_OK:
        put("ok");
        for (int i = 0; field[i]; i++) {
            hal_tx(' ');
            hal_tx(field[i]);
            hal_tx(':');
            put_int(answer[i]);
        }
        put("\n");
    }
    return NULL;
}

/* M820 S<threshold> W<1 wide, 0 close>: one look by the up-camera, in its own counts. */
static const char *
do_look(const struct words *w)
{
    uint16_t answer[5];
    float s = get(w, 'S');

    if (!only(w, "SWQ") || !has(w, 'S') || !has(w, 'W'))
        return "bad gcode";
    if (!(s >= 1 && s <= 255))
        return "S must be 1 to 255";
    if (has(w, 'Q')) {
        if (!(get(w, 'Q') >= 0 && get(w, 'Q') <= 500))
            return "Q must be 0 to 500";
        return camera_ask((uint8_t)s, get(w, 'W') != 0, (uint32_t)get(w, 'Q')) ? NULL : "stopped";
    }
    return say_look(camera_measure((uint8_t)s, get(w, 'W') != 0, answer), answer, "XYWHA");
}

/* M825: the answer to M820 with Q, which only stands still for Q ms and can be driven away from. */
static const char *
do_answer(const struct words *w)
{
    uint16_t answer[5];

    if (!only(w, ""))
        return "bad gcode";
    if (!camera_asked())
        return "nothing was asked";
    return say_look(camera_answer(answer), answer, "XYWHA");
}

/* M822 S<threshold> K<kind> L<last>: look for one board mark with the down-camera. K and L are passed on as
 * NeoDen sends them (8, 10, 17 or 23, and 69); what they mean is unknown. */
static const char *
do_mark(const struct words *w)
{
    static const char name[] = "SKL";
    uint8_t value[3];
    uint16_t answer[4];

    if (!only(w, name))
        return "bad gcode";
    for (int i = 0; i < 3; i++) {
        if (!has(w, name[i]))
            return "bad gcode";
        if (!(get(w, name[i]) >= 1 && get(w, name[i]) <= 255))
            return "S, K and L must be 1 to 255";
        value[i] = (uint8_t)get(w, name[i]);
    }
    return say_look(camera_mark(value[1], value[0], value[2], answer), answer, "XYPQ");
}

/* M823 S<threshold> W<1 wide, 0 close> [L0 lamp off]: every bright shape the down-camera sees, one line each, then how many. */
static const char *
do_shapes(const struct words *w)
{
    static const char name[] = "XYWHAB";
    uint16_t answer[SHAPES][6];
    unsigned count = 0;
    enum cam_result result;
    float s = get(w, 'S');

    if (!only(w, "SWL") || !has(w, 'S') || !has(w, 'W'))
        return "bad gcode";
    if (!(s >= 1 && s <= 255))
        return "S must be 1 to 255";
    result = camera_shapes((uint8_t)s, get(w, 'W') != 0, !has(w, 'L') || get(w, 'L') != 0, answer, &count);
    if (result != CAM_OK)
        return say_look(result, NULL, "");
    for (unsigned i = 0; i < count && i < SHAPES; i++) {
        put("SHAPE");
        for (int k = 0; k < 6; k++) {
            hal_tx(' ');
            hal_tx(name[k]);
            hal_tx(':');
            put_int(answer[i][k]);
        }
        put("\n");
    }
    put("ok N:");
    put_int((int)count);
    put("\n");
    return NULL;
}

/* M830 X Y U V: head position with nozzle 1 (X, Y) and nozzle 2 (U, V) over the holder's gap. */
static const char *
do_holder(const struct words *w)
{
    if (!only(w, "XYUV") || !has(w, 'X') || !has(w, 'Y') || !has(w, 'U') || !has(w, 'V'))
        return "bad gcode";
    return machine_holder((float[2]) { get(w, 'X'), get(w, 'U') }, (float[2]) { get(w, 'Y'), get(w, 'V') });
}

/* M831 H<head> S<place> D<1 leave, 0 fetch> F<mm/min> Z<deepest>: one half of a nozzle change. */
static const char *
do_swap(const struct words *w)
{
    if (!only(w, "HSDFZ") || !has(w, 'H') || !has(w, 'S') || !has(w, 'D'))
        return "bad gcode";
    if (get(w, 'H') != (float)(int)get(w, 'H') || get(w, 'S') != (float)(int)get(w, 'S')
        || (get(w, 'D') != 0 && get(w, 'D') != 1))
        return "bad gcode";
    return machine_swap((int)get(w, 'H'), (int)get(w, 'S'), get(w, 'D') != 0,
                        has(w, 'F') ? get(w, 'F') : 960, has(w, 'Z') ? get(w, 'Z') : 28);
}

/* M122: how this chip is doing, then what happened lately, which outlives a crash. */
static void
do_health(void)
{
    const struct entry *e;

    put("ok UP:");
    put_int((int32_t)(hal_ms() / 1000));
    put(" RESET:");
    put(hal_reset_cause());
    put(" STARTS:");
    put_int((int32_t)journal_starts());
    put(" CLOCK:");
    put_int(hal_clock_good());
    put(" HOMED:");
    put_int(machine_homed);
    put(" SCREEN:");
    put(screen_lent() ? "lent" : screen_ready() ? "ready" : "none");
    put(" UPCAM:");
    put_int(camera_heard(CAM_UP));
    put(" DOWNCAM:");
    put_int(camera_heard(CAM_DOWN));
    put(" PUMP:");
    put_int(machine_pump_on());
    put(" VAC1:");
    put_int(machine_valve_on(0));
    put(" VAC2:");
    put_int(machine_valve_on(1));
    put(" TURN:");
    put_int(machine_turn_powered());
    put("\n");
    for (unsigned i = 0; (e = journal_entry(i)) != NULL; i++) {
        put("log ");
        put_int((int32_t)e->start);
        put(" ");
        put_int((int32_t)e->ms);
        put(" ");
        put(journal_name(e->what));
        put(" ");
        if (e->what == EV_HUNG) {
            hal_tx((char)(e->detail >> 16));
            put_int((int32_t)(e->detail & 0xFFFF));
        } else if (e->what == EV_FAULT) {
            put("0x");
            for (int shift = 28; shift >= 0; shift -= 4)
                hal_tx("0123456789abcdef"[e->detail >> shift & 15]);
        } else if (e->what == EV_START) {
            hal_tx((char)e->detail);
        } else {
            put_int((int32_t)e->detail);
        }
        put("\n");
    }
}

/* A line may end in *HH, the exclusive-or of everything before it. */
static bool
intact(char *line)
{
    static const char hex[] = "0123456789ABCDEF";
    uint8_t sum = 0;

    for (; *line && *line != '*'; line++)
        sum ^= (uint8_t)*line;
    if (!*line)
        return true;
    if (line[1] != hex[sum >> 4] || line[2] != hex[sum & 15] || line[3])
        return false;
    *line = 0;
    return true;
}

static const char *
execute(char *line)
{
    struct words w;
    const char *error;
    char code;
    int n = 0;

    if (!intact(line))
        return "bad checksum";
    error = parse(line, &w, &code, &n);
    if (error)
        return error;
    if (code == 0)
        return NULL;                            /* blank line or comment */
    journal_doing(code, n);
    only_asked = code == 'M' && (n == 105 || n == 114 || n == 115 || n == 119 || n == 122 || n == 836 || n == 850 || n == 851);
    if (code == 'G' && (n == 0 || n == 1))
        return do_move(&w, n == 1);
    if (code == 'G' && n == 28)
        return w.seen & ~(1u << ('B' - 'A')) ? "bad gcode" : machine_home(has(&w, 'B') && get(&w, 'B') == 1);
    if (code == 'M') {
        switch (n) {
        case 18: machine_motors_off(); return NULL;
        case 105: return do_sensor(&w);
        case 114: do_position(); return NULL;
        case 115:
            put("ok FIRMWARE:yy1fw-" FW_VERSION " CAPS:stop,watchdog,shaper,upcam,downcam,shapes,view,holder,checksum,health,screen,back,guard,valve,ask,peel RESET:");
            put(hal_reset_cause());
            put("\n");
            return NULL;
        case 119: do_inputs(); return NULL;
        case 836:                               /* longest step interrupt so far */
            put("ok NS:");
            put_int((int32_t)hal_step_ns());
            put("\n");
            return NULL;
        case 122: do_health(); return NULL;
        case 203: return do_tune(&w, false);
        case 204: return do_tune(&w, true);
        case 593: return do_shaper(&w);
        case 906: return do_current(&w);
        case 800: return do_actuate(&w);
        case 820: return do_look(&w);
        case 825: return do_answer(&w);
        case 821: return camera_rest() ? NULL : "stopped";
        case 822: return do_mark(&w);
        case 823: return do_shapes(&w);
        case 824:                               /* W<1 wide, 0 close> L<lamp>: for the camera's own screen */
            if (!only(&w, "WL") || !has(&w, 'W') || !has(&w, 'L'))
                return "bad gcode";
            return camera_view(get(&w, 'W') != 0, get(&w, 'L') != 0) ? NULL : "stopped";
        case 830: return do_holder(&w);
        case 831: return do_swap(&w);
        case 832: return w.seen ? "bad gcode" : machine_holder_clear();
        case 850:                               /* lend the touchscreen to the Pi, or take it back */
            if (!only(&w, "S") || !has(&w, 'S'))
                return "bad gcode";
            return screen_lend(get(&w, 'S') != 0) ? NULL : "display not answering";
        case 851:                               /* 1 starting its software, 2 needs its settings */
            if (!only(&w, "S") || !(get(&w, 'S') == 1 || get(&w, 'S') == 2))
                return "bad gcode";
            new_stage = lost || stage != (uint8_t)get(&w, 'S');
            stage = (uint8_t)get(&w, 'S');
            lost = false;
            return NULL;
        case 810:
            if (!only(&w, "AS") || !has(&w, 'A') || !has(&w, 'S'))
                return "bad gcode";
            return machine_jog((int)get(&w, 'A'), (int32_t)get(&w, 'S'));
        }
    }
    return "unknown command";
}

/*
 * The host has been silent for too long while the machine was homed. The
 * command in hand has finished. Lift the nozzle, then refuse whatever was
 * still waiting: the host that sent it is gone.
 */
static void
pause_for_host(void)
{
    uint32_t lock;

    busy = true;                                /* so that a stop aborts this too */
    machine_make_safe();
    lock = hal_lock();
    while (q_tail != q_head) {
        q_tail = (uint8_t)((q_tail + 1) % QUEUE);
        put("error: host timeout\n");
    }
    deserted = false;
    busy = false;
    motion_aborted = ABORT_NONE;
    hal_unlock(lock);
}

/* Handle one queued line, if there is one. */
void
proto_poll(void)
{
    static uint32_t last_command;
    const char *error;
    uint8_t cause;
    uint32_t lock;

    if (overrun) {
        overrun = false;
        put("error: line lost\n");
    }
    if (deserted)
        pause_for_host();
    lock = hal_lock();
    busy = q_head != q_tail;
    hal_unlock(lock);
    if (!busy) {
        machine_idle(hal_ms() - last_command);
        if (screen_take_off_tap()
            || (!watchdog && (int32_t)(hal_ms() - last_heard) > proto_abandoned_ms && machine_anything_on())) {
            journal_note(EV_ALL_OFF, 0);
            machine_all_off();
        }
        hal_idle();
        return;
    }
    only_asked = false;
    error = motion_aborted ? "stopped" : execute(queue[q_tail]);
    journal_doing(0, 0);

    lock = hal_lock();
    q_tail = (uint8_t)((q_tail + 1) % QUEUE);
    busy = false;
    cause = motion_aborted;
    if (q_head == q_tail && !fill)              /* otherwise the next line reports it too */
        motion_aborted = ABORT_NONE;
    hal_unlock(lock);

    if (cause == ABORT_LOST)
        journal_note(EV_STOP, 2);
    if (cause)
        error = cause == ABORT_TIMEOUT ? "host timeout"
            : cause == ABORT_LOST ? "home switch closed too early: steps were lost" : "stopped";
    if (error) {
        put("error: ");
        put(error);
        put("\n");
    } else {
        put("COMPLETE\n");
    }
    if (!only_asked)                            /* or asking for health would keep the nozzle motors hot */
        last_command = hal_ms();
}
