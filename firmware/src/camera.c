/*
 * The stock up-camera. Commands are 55 <length> <command> <data>; an answer
 * is ten bytes with no header, length or checksum, so everything that can be
 * told from its shape is checked here and the host checks what it means.
 *
 * The camera acknowledges nothing. On the real one, an exposure command sent
 * 20 ms after a view command was lost, hence the waits.
 */
#include "camera.h"

#include "hal.h"
#include "motion.h"

#define VIEW_MS     200
#define EXPOSE_MS   200
#define LIGHT_MS    50
#define ANSWER_MS   1500                        /* the stock limit; 185 to 235 is usual */
#define QUIET_MS    20                          /* ten bytes take under 1 ms */

enum { VIEW_UNKNOWN, VIEW_CLOSE, VIEW_WIDE };

static volatile uint8_t got[16];
static volatile uint8_t count;                  /* sticks at 255 */
static volatile uint32_t last_byte;
static uint8_t view;
static bool lit;
static volatile bool heard;

void
camera_rx(uint8_t byte)
{
    if (count < sizeof got)
        got[count] = byte;
    if (count < 255)
        count++;
    last_byte = hal_ms();
    heard = true;
}

bool
camera_heard(void)
{
    return heard;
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
set_view(bool wide)
{
    view = VIEW_UNKNOWN;
    send(CAM_UP, 0x32, wide ? 0 : 1);
    if (!wait_ms(VIEW_MS))
        return false;
    send(CAM_UP, 0x37, wide ? 200 : 100);
    if (!wait_ms(EXPOSE_MS))
        return false;
    view = wide ? VIEW_WIDE : VIEW_CLOSE;
    return true;
}

/* It prints "camera start successfull" when it powers up. */
static bool
restarted(void)
{
    static const char text[] = "camera";

    for (int at = 0; at + 6 <= count && at + 6 <= (int)sizeof got; at++) {
        int i = 0;
        while (i < 6 && got[at + i] == (uint8_t)text[i])
            i++;
        if (i == 6)
            return true;
    }
    return false;
}

enum cam_result
camera_measure(uint8_t threshold, bool wide, uint16_t answer[5])
{
    uint32_t begin;

    if (count) {                                /* spoke unasked: settings may be gone */
        view = VIEW_UNKNOWN;
        lit = false;
    }
    if (!lit) {
        send(CAM_DOWN, 0x35, 0);                /* it shines beside nozzle 2; stock does this too */
        send(CAM_UP, 0x35, 1);
        if (!wait_ms(LIGHT_MS))
            return CAM_STOPPED;
        lit = true;
    }
    if (view != (wide ? VIEW_WIDE : VIEW_CLOSE) && !set_view(wide))
        return CAM_STOPPED;

    count = 0;
    send(CAM_UP, 0x02, threshold);
    begin = hal_ms();
    while (count == 0 && hal_ms() - begin < ANSWER_MS)
        if (!wait_ms(1))
            return CAM_STOPPED;
    if (count == 0)
        return CAM_NONE;
    while (hal_ms() - last_byte <= QUIET_MS && hal_ms() - begin < ANSWER_MS + 500)
        if (!wait_ms(1))
            return CAM_STOPPED;
    if (restarted()) {
        view = VIEW_UNKNOWN;
        lit = false;
        count = 0;
        return CAM_RESTARTED;
    }
    if (count != 10) {
        count = 0;
        return CAM_GARBLED;
    }
    for (int i = 0; i < 5; i++)
        answer[i] = (uint16_t)(got[2 * i] | got[2 * i + 1] << 8);
    count = 0;
    return CAM_OK;
}

bool
camera_rest(void)
{
    if (view != VIEW_CLOSE && !set_view(false))
        return false;
    send(CAM_UP, 0x35, 0);
    send(CAM_DOWN, 0x35, 1);
    lit = false;
    return true;
}
