/*
 * The two stock cameras. Commands are 55 <length> <command> <data>; an answer
 * is ten bytes from the up-camera or eight from the down-camera, with no
 * header, length or checksum, so everything that can be told from its shape is
 * checked here and the host checks what it means.
 *
 * The cameras acknowledge nothing. On the real ones, an exposure command sent
 * 20 ms after a view command was lost, hence the waits.
 */
#include "camera.h"

#include "hal.h"
#include "motion.h"

#define VIEW_MS     200
#define EXPOSE_MS   200
#define LIGHT_MS    50
#define ANSWER_MS   1500                        /* the stock limit; 185 to 235 is usual */
#define MARK_MS     800                         /* stock allows 500 in a job, 800 when setting up */
#define QUIET_MS    20                          /* ten bytes take under 1 ms */

enum { VIEW_UNKNOWN, VIEW_CLOSE, VIEW_WIDE };
enum { LIGHT_UNKNOWN, LIGHT_UP, LIGHT_DOWN, LIGHT_NONE };   /* never both: the head's shines beside nozzle 2 */

static struct port {
    volatile uint8_t got[1 + 12 * SHAPES];
    volatile uint8_t count;                     /* sticks at 255 */
    volatile uint32_t last_byte;
    volatile bool heard;
    uint8_t view;
} port[2];
static uint8_t light;
static bool asked;                              /* the up-camera still owes an answer, asked for at asked_at */
static uint32_t asked_at;

void
camera_rx(int camera, uint8_t byte)
{
    struct port *p = &port[camera];

    if (p->count < sizeof p->got)
        p->got[p->count] = byte;
    if (p->count < 255)
        p->count++;
    p->last_byte = hal_ms();
    p->heard = true;
}

bool
camera_heard(int camera)
{
    return port[camera].heard;
}

static void
send(int camera, uint8_t command, uint8_t value)
{
    hal_cam_tx(camera, 0x55);
    hal_cam_tx(camera, command == 0x37 ? 3 : 2);
    hal_cam_tx(camera, command);
    hal_cam_tx(camera, value);
    if (command == 0x37)
        hal_cam_tx(camera, 0);
}

static bool
set_light(uint8_t which)
{
    if (light == which)
        return true;
    light = LIGHT_UNKNOWN;
    if (which != LIGHT_UP)
        send(CAM_UP, 0x35, 0);
    if (which != LIGHT_DOWN)
        send(CAM_DOWN, 0x35, 0);
    if (which != LIGHT_NONE)
        send(which == LIGHT_UP ? CAM_UP : CAM_DOWN, 0x35, 1);
    if (!wait_ms(LIGHT_MS))
        return false;
    light = which;
    return true;
}

static bool
set_view(int camera, bool wide)
{
    struct port *p = &port[camera];

    if (p->view == (wide ? VIEW_WIDE : VIEW_CLOSE))
        return true;
    p->view = VIEW_UNKNOWN;
    /* Twice: the real up-camera sometimes misses it. We would then read the close view as the wide one, everything doubled. */
    for (int i = 0; i < 2; i++) {
        send(camera, 0x32, wide ? 0 : 1);
        if (!wait_ms(VIEW_MS))
            return false;
    }
    send(camera, 0x37, wide ? 200 : 100);
    if (!wait_ms(EXPOSE_MS))
        return false;
    p->view = wide ? VIEW_WIDE : VIEW_CLOSE;
    return true;
}

/* It prints "camera start successfull" when it powers up. */
static bool
restarted(const struct port *p)
{
    static const char text[] = "camera";

    for (int at = 0; at + 6 <= p->count && at + 6 <= (int)sizeof p->got; at++) {
        int i = 0;
        while (i < 6 && p->got[at + i] == (uint8_t)text[i])
            i++;
        if (i == 6)
            return true;
    }
    return false;
}

static void
forget(int camera)
{
    port[camera].count = 0;
    port[camera].view = VIEW_UNKNOWN;
    light = LIGHT_UNKNOWN;
}

static enum cam_result listen(int camera, uint32_t patience);

/* An old answer must never pass for the next part's. */
static bool
drain(void)
{
    uint32_t gone = hal_ms() - asked_at;

    if (!asked)
        return true;
    if (listen(CAM_UP, gone < ANSWER_MS ? ANSWER_MS - gone : 0) == CAM_STOPPED)
        return false;
    asked = false;
    port[CAM_UP].count = 0;
    return true;
}

/* Light and view as wanted, and nothing left over from before. */
static bool
prepare(int camera, bool wide, uint8_t wanted)
{
    if (!drain())
        return false;
    if (port[camera].count)                     /* spoke unasked: its settings may be gone */
        forget(camera);
    if (!set_light(wanted) || !set_view(camera, wide))
        return false;
    port[camera].count = 0;
    return true;
}

/* Wait for an answer and for the quiet after it. What came is in port.got. */
static enum cam_result
listen(int camera, uint32_t patience)
{
    struct port *p = &port[camera];
    uint32_t begin = hal_ms();

    while (p->count == 0 && hal_ms() - begin < patience)
        if (!wait_ms(1))
            return CAM_STOPPED;
    if (p->count == 0)
        return CAM_NONE;
    while (hal_ms() - p->last_byte <= QUIET_MS && hal_ms() - begin < patience + 500)
        if (!wait_ms(1))
            return CAM_STOPPED;
    if (restarted(p)) {
        forget(camera);
        return CAM_RESTARTED;
    }
    return CAM_OK;
}

static uint16_t
word(const struct port *p, unsigned at)
{
    return (uint16_t)(p->got[at] | p->got[at + 1] << 8);
}

/* Wait for exactly `words` 16-bit numbers. */
static enum cam_result
collect(int camera, uint16_t *answer, int words, uint32_t patience)
{
    struct port *p = &port[camera];
    enum cam_result result = listen(camera, patience);
    bool right;

    if (result != CAM_OK)
        return result;
    right = p->count == 2 * words;
    for (int i = 0; right && i < words; i++)
        answer[i] = word(p, 2u * (unsigned)i);
    p->count = 0;
    return right ? CAM_OK : CAM_GARBLED;
}

enum cam_result
camera_measure(uint8_t threshold, bool wide, uint16_t answer[5])
{
    if (!prepare(CAM_UP, wide, LIGHT_UP))
        return CAM_STOPPED;
    send(CAM_UP, 0x02, threshold);
    return collect(CAM_UP, answer, 5, ANSWER_MS);
}

bool
camera_ask(uint8_t threshold, bool wide, uint32_t hold)
{
    if (!prepare(CAM_UP, wide, LIGHT_UP))
        return false;
    send(CAM_UP, 0x02, threshold);
    asked = true;
    asked_at = hal_ms();
    return wait_ms(hold);
}

bool
camera_asked(void)
{
    return asked;
}

enum cam_result
camera_answer(uint16_t answer[5])
{
    uint32_t gone = hal_ms() - asked_at;
    enum cam_result result = collect(CAM_UP, answer, 5, gone < ANSWER_MS ? ANSWER_MS - gone : 0);

    if (result != CAM_STOPPED)
        asked = false;
    return result;
}

enum cam_result
camera_mark(uint8_t kind, uint8_t threshold, uint8_t last, uint16_t answer[4])
{
    const uint8_t ask[8] = { 0x55, 6, 1, 0, kind, threshold, last, 0 };

    if (!prepare(CAM_DOWN, false, LIGHT_DOWN))
        return CAM_STOPPED;
    for (unsigned i = 0; i < sizeof ask; i++)
        hal_cam_tx(CAM_DOWN, ask[i]);
    return collect(CAM_DOWN, answer, 4, MARK_MS);
}

enum cam_result
camera_shapes(uint8_t threshold, bool wide, bool lamp, uint16_t answer[SHAPES][6], unsigned *count)
{
    struct port *p = &port[CAM_DOWN];
    enum cam_result result;
    unsigned expected;

    if (!prepare(CAM_DOWN, wide, lamp ? LIGHT_DOWN : LIGHT_NONE))
        return CAM_STOPPED;
    send(CAM_DOWN, 0x03, threshold);
    result = listen(CAM_DOWN, ANSWER_MS);
    if (result != CAM_OK)
        return result;
    *count = p->got[0];
    expected = 1 + 12 * *count;
    if (p->count != (expected < 255 ? expected : 255))      /* port.count sticks at 255 */
        result = CAM_GARBLED;
    for (unsigned i = 0; result == CAM_OK && i < *count && i < SHAPES; i++)
        for (unsigned k = 0; k < 6; k++)
            answer[i][k] = word(p, 1 + 12 * i + 2 * k);
    p->count = 0;
    return result;
}

bool
camera_view(bool wide, bool lamp)
{
    return prepare(CAM_DOWN, wide, lamp ? LIGHT_DOWN : LIGHT_NONE);
}

bool
camera_rest(void)
{
    return drain() && set_view(CAM_UP, false) && set_light(LIGHT_DOWN);
}
