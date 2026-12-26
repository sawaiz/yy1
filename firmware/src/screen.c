#include "screen.h"

#include <stddef.h>

#include "camera.h"
#include "hal.h"
#include "journal.h"
#include "machine.h"
#include "mailbox.h"
#include "proto.h"
#define SCREEN_MAP_DATA
#include "screen_map.h"

#define ANSWER_MS   150                         /* it usually takes under 20 */
#define SETTLE_MS   30
#define TRIES       4
#define SLOW_MS     180000u                     /* a Pi Zero W should be up well before this */

enum { ITEMS = SCREEN_LAMPS + SCREEN_TEXTS };
enum { P_FIND, P_SPEED, P_SWITCH, P_LIVE };

#define PIECE       240                         /* the display takes about this much at once */
#define LONGEST     90                          /* characters in one line of text */

static uint8_t out[PIECE + 8];
static uint8_t body[6 * LONGEST + 6];
static uint16_t body_n, body_at, body_address;
static volatile uint16_t out_n, out_at;
static uint8_t phase, tries;
static bool fast, trying, no_fast, waiting, shown;
static volatile bool acked, lent, off_tapped;
static uint32_t sent_at, pause_until, began;
static bool was_online;
static uint32_t sent[ITEMS];                    /* what the display has, as a value or a hash */
static bool known[ITEMS];
static int sending = -1;

/* ---- bytes ---- */

bool
screen_next(uint8_t *byte)
{
    if (out_at < out_n) {
        *byte = out[out_at++];
        return true;
    }
    return lent && mailbox_get(CH_SCREEN, byte);
}

void
screen_rx(uint8_t byte)
{
    static uint8_t frame[8], n, left;

    if (lent)
        mailbox_put(CH_SCREEN, byte);
    /* 5A A5 <length> 82 'O' 'K', or 83 <address> <words> <data> */
    if (n == 0) {
        n = byte == 0x5A;
        return;
    }
    if (n == 1) {
        n = byte == 0xA5 ? 2 : byte == 0x5A;
        return;
    }
    if (n == 2) {
        left = byte;
        n = byte ? 3 : 0;
        return;
    }
    if (n < 3 + sizeof frame)
        frame[n - 3] = byte;
    n++;
    if (--left)
        return;
    if (n >= 6 && frame[0] == 0x82 && frame[1] == 'O' && frame[2] == 'K')
        acked = true;
    if (n >= 9 && frame[0] == 0x83 && (frame[1] << 8 | frame[2]) == SCREEN_KEYS) {
        unsigned key = (unsigned)(frame[4] << 8 | frame[5]);
        if (key == SCREEN_KEY_STOP)
            proto_screen_stop();
        else if (key == SCREEN_KEY_OFF && !lent)
            off_tapped = true;
    }
    n = 0;
}

static void
put(uint8_t byte)
{
    if (out_n < sizeof out)
        out[out_n++] = byte;
}

static void
put16(unsigned v)
{
    put((uint8_t)(v >> 8));
    put((uint8_t)v);
}

/* One write to the display's memory. begin() leaves room for the length. */
static void
begin(unsigned address)
{
    out_at = out_n = 0;                         /* only called when nothing is left to send */
    put16(0x5AA5);
    put(0);
    put(0x82);
    put16(address);
}

static void
finish(void)
{
    out[2] = (uint8_t)(out_n - 3);
    acked = false;
    waiting = true;
    sent_at = hal_ms();
    hal_screen_send();
}

/* ---- what the page says ---- */

static char *
say(char *to, const char *words)
{
    while (*words)
        *to++ = *words++;
    *to = 0;
    return to;
}

static char *
number(char *to, uint32_t v, int digits)
{
    char d[10];
    int n = 0;

    do
        d[n++] = (char)('0' + v % 10);
    while ((v /= 10) || n < digits);
    while (n)
        *to++ = d[--n];
    *to = 0;
    return to;
}

/* The words for one place on the page, and the colour of the lamp beside them. */
static const char *
words(int item, uint8_t *lamp)
{
    static char made[LONGEST + 1];
    uint32_t t = hal_ms() - began;
    int stage = proto_host_stage();
    bool online = proto_host_online(), gone = proto_host_lost(), setup = stage == 2;
    bool late = t > SLOW_MS && !setup;

    *lamp = LAMP_GREEN;
    switch (item) {
    case SCREEN_HEADLINE:
        if (online)
            return "Connected";
        *lamp = gone || setup || late ? LAMP_AMBER : LAMP_GREY;
        return gone ? "Connection to the Pi lost" : setup ? "Setup isn't finished"
               : late ? "The controller isn't answering" : "Starting the controller";
    case SCREEN_ADVICE:
        return online ? "The job page opens in a moment."
               : gone && machine_homed ? "The YY1 finished its move and waits here for the Pi."
               : gone ? "The YY1 has stopped. Home it again once the Pi is back."
               : setup ? "The Pi is running, but the YY1's measurements aren't filled in yet."
               : late ? "Check the Raspberry Pi's power and its green light."
               : "This usually takes a minute or two. Nothing moves until it's ready.";
    case SCREEN_BOARD:
        if (hal_clock_good() && hal_reset_cause()[0] != 'w')
            return "Ready";
        *lamp = LAMP_AMBER;
        return hal_clock_good() ? "Restarted itself after a fault" : "Running slowly: no crystal";
    case SCREEN_NEEDLE:
        if (!hal_in(IN_NEEDLE))
            return "Up";
        *lamp = LAMP_AMBER;
        return "Down: don't move the head";
    case SCREEN_PART:
        *lamp = machine_part_held() ? LAMP_AMBER : LAMP_GREY;
        if (gone) {
            char *p = say(made, hal_in(IN_NO_PART1) ? "1 empty   " : "1 held   ");
            say(p, hal_in(IN_NO_PART2) ? "2 empty" : "2 held");
            return made;
        }
        return machine_part_held() ? "Held by vacuum" : "None held";
    case SCREEN_CAMERA:
        if (camera_heard(CAM_UP))
            return "Heard";
        *lamp = LAMP_GREY;
        return "Not heard yet";
    case SCREEN_CONTROLLER:
        if (gone && (machine_pump_on() || machine_valve_on(0) || machine_valve_on(1))) {
            uint32_t left = proto_off_seconds();
            *lamp = LAMP_AMBER;
            number(say(number(say(made, "Vacuum off in "), left / 60, 1), ":"), left % 60, 2);
            return made;
        }
        if (online)
            return "Connected";
        *lamp = gone || setup || late ? LAMP_AMBER : LAMP_GREY;
        return gone || late ? "No answer" : setup ? "Needs its settings file"
               : stage == 1 ? "Pi is on, starting its software" : "Waiting for the Pi";
    case SCREEN_TIME:
        number(say(number(made, t / 60000, 1), ":"), t / 1000 % 60, 2);
        return made;
    default:
        say(say(made, "Firmware " FW_VERSION ", last start: "), hal_reset_cause());
        return made;
    }
}

static uint32_t
hash(const char *s)
{
    uint32_t h = 2166136261u;

    while (*s)
        h = (h ^ (uint8_t)*s++) * 16777619u;
    return h;
}

static void
body16(unsigned v)
{
    body[body_n++] = (uint8_t)(v >> 8);
    body[body_n++] = (uint8_t)v;
}

static void
send_piece(void)
{
    begin(body_address + body_at / 2u);
    for (int i = 0; i < PIECE && body_at < body_n; i++)
        put(body[body_at++]);
    finish();
}

/* The same list of letter pictures as touchscreen.py makes. */
static void
set_text(int i, const char *s)
{
    const struct screen_text *t = &screen_text[i];
    const uint8_t *step = screen_width[t->large];
    unsigned width = 0, x, letters = 0;

    for (const char *c = s; *c; c++) {
        width += step[*c - ' '];
        letters += *c != ' ';
    }
    x = t->x + (t->right ? t->width - width : 0u);
    body_n = body_at = 0;
    body_address = t->address;
    body16((unsigned)t->file << 8 | 7);
    body16(letters);
    for (const char *c = s; *c; c++) {
        if (*c != ' ') {
            body16(x);
            body16(t->y);
            body16(t->first + (unsigned)(*c - '!'));
        }
        x += step[*c - ' '];
    }
    body16(0xFF00);
}

/* Sends one thing that is out of date, if there is one. */
static void
refresh(void)
{
    if (sending >= 0) {                         /* the rest of a long one */
        send_piece();
        return;
    }
    for (int i = 0; i < ITEMS; i++) {
        uint8_t lamp;
        const char *s = words(i < SCREEN_TEXTS ? i : i - SCREEN_TEXTS, &lamp);
        uint32_t want = i < SCREEN_TEXTS ? hash(s) : lamp;

        if (known[i] && sent[i] == want)
            continue;
        sending = i;
        sent[i] = want;
        known[i] = false;
        if (i < SCREEN_TEXTS) {
            set_text(i, s);
        } else {
            body_n = body_at = 0;
            body_address = screen_lamp[i - SCREEN_TEXTS];
            body16(lamp);
        }
        send_piece();
        return;
    }
    if (shown)
        return;
    sending = ITEMS;
    body_n = body_at = 0;
    body_address = 0x84;
    body16(0x5A01);
    body16(SCREEN_PAGE);
    send_piece();
}

static void
forget(void)
{
    for (int i = 0; i < ITEMS; i++)
        known[i] = false;
    shown = false;
}

static void
start_over(void)
{
    if (phase == P_LIVE)
        journal_note(EV_SCREEN_LOST, 0);
    phase = P_FIND;
    tries = 0;
    forget();
}

/* ---- the display's state ---- */

static void
send_library(void)
{
    begin(0xDE);
    put16(0x5A00);
    put16(SCREEN_LIBRARY);
    finish();
}

static void
answered(void)
{
    waiting = false;
    tries = 0;
    trying = false;
    if (phase == P_FIND) {
        phase = fast || no_fast ? P_LIVE : P_SPEED;
    } else if (phase == P_LIVE && sending >= 0) {
        if (body_at < body_n)
            return;                             /* more to come */
        if (sending < ITEMS)
            known[sending] = true;
        else
            shown = true;
    }
    sending = -1;
}

static void
unanswered(void)
{
    waiting = false;
    sending = -1;
    out_at = out_n = 0;
    if (phase == P_LIVE) {
        if (++tries >= TRIES)
            start_over();
        return;
    }
    if (++tries >= 2) {                         /* wrong speed? it stays fast when only this chip restarts */
        tries = 0;
        no_fast |= trying;
        trying = false;
        fast = !fast;
        hal_screen_speed(fast);
    }
}

void
screen_tick(void)
{
    uint32_t now = hal_ms();
    bool online = proto_host_online();

    if (online != was_online) {
        was_online = online;
        if (!online) {                          /* take the screen back and count from here */
            began = now;
            if (lent)
                screen_lend(false);
        }
    }
    if (proto_host_new_stage())
        began = now;
    if (lent || (int32_t)(now - pause_until) < 0) {
        if (lent && mailbox_waiting(CH_SCREEN))
            hal_screen_send();
        return;
    }
    if (waiting) {
        if (acked)
            answered();
        else if (now - sent_at > ANSWER_MS)
            unanswered();
        return;
    }
    if (out_at < out_n)
        return;
    switch (phase) {
    case P_FIND:
        send_library();
        break;
    case P_SPEED:                               /* 115200 to 806400, until the display loses power */
        begin(0x0C);
        put16(0x5A00);
        put16(4);
        finish();
        waiting = false;
        pause_until = now + SETTLE_MS;
        phase = P_SWITCH;
        break;
    case P_SWITCH:
        trying = true;                          /* back to slow for good if it did not follow */
        fast = true;
        hal_screen_speed(true);
        phase = P_FIND;
        break;
    default:
        refresh();
    }
}

bool
screen_ready(void)
{
    return phase == P_LIVE;
}

bool
screen_lent(void)
{
    return lent;
}

bool
screen_lend(bool to_pi)
{
    uint32_t lock = hal_lock();

    if (to_pi && phase != P_LIVE) {
        hal_unlock(lock);
        return false;
    }
    mailbox_drop(CH_SCREEN);
    waiting = false;
    sending = -1;
    out_at = out_n = 0;
    lent = to_pi;
    if (!to_pi) {                               /* let the display drop a message that was cut short */
        pause_until = hal_ms() + SETTLE_MS;
        tries = 0;
        forget();
    }
    hal_unlock(lock);
    return true;
}

bool
screen_take_off_tap(void)
{
    bool tapped = off_tapped;

    off_tapped = false;
    return tapped;
}
