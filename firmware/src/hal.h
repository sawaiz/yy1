/* What the core needs from the hardware. Implemented in stm32/ and host/. */
#ifndef HAL_H
#define HAL_H
#include <stdbool.h>
#include <stdint.h>

#define TIMER_HZ 84000000u      /* step timer ticks per second */
unsigned hal_step_ns(void);             /* longest step interrupt since start, in nanoseconds */

enum { M_X, M_YL, M_YR, M_Z, M_H1, M_H2, MOTORS };
enum { OUT_PUMP, OUT_VAC1, OUT_VAC2, OUT_NEEDLE, OUT_PEEL_L, OUT_PEEL_R, OUT_VIBRATOR, OUTPUTS };
enum { IN_HOME_X, IN_HOME_YL, IN_HOME_YR, IN_HOME_Z, IN_NEEDLE, IN_NO_PART1, IN_NO_PART2, INPUTS };
enum { CAM_UP, CAM_DOWN };
enum { PWR_X, PWR_Y, PWR_Z, PWR_H, POWER_GROUPS };

void hal_step(unsigned motor_mask);         /* raise step pins */
void hal_step_end(void);                    /* lower them all */
void hal_dir(int motor, bool level);        /* level of the driver's FR pin */
void hal_vref(int group, unsigned percent);  /* motor current, 0 = off */
void hal_enable(int group, bool on);        /* driver ST pins */
void hal_out(int output, bool on);
bool hal_in(int input);

void hal_timer_start(uint32_t ticks);       /* calls motion_isr() every period */
void hal_timer_next(uint32_t ticks);        /* from motion_isr(): the period now starting */
void hal_timer_stop(void);

uint32_t hal_ms(void);
void hal_idle(void);                        /* wait for an interrupt, feed the MCU watchdog */
void hal_tx(char c);
void hal_cam_tx(int camera, uint8_t byte);
uint32_t hal_lock(void);
void hal_unlock(uint32_t state);
const char *hal_reset_cause(void);
bool hal_clock_good(void);                  /* running from a crystal that was measured */
void hal_screen_send(void);                 /* there is something for screen_next() */
void hal_screen_speed(bool fast);           /* 115200 or 806400 baud, once the last byte is out */

/* Called by the hardware layer. Step timer above UART above millisecond tick. */
void motion_isr(void);
void proto_rx(uint8_t byte);
void camera_rx(int camera, uint8_t byte);
void screen_rx(uint8_t byte);
bool screen_next(uint8_t *byte);           /* next byte for the display */
void proto_tick(void);
#endif
