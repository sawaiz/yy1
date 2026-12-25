/*
 * The touchscreen while the Pi is not there. This chip shows the start-up page
 * itself, lends the screen to the Pi when asked, and takes it back when the Pi
 * goes quiet. Stop on the screen always works here, whoever is drawing.
 */
#ifndef SCREEN_H
#define SCREEN_H
#include <stdbool.h>
#include <stdint.h>

void screen_tick(void);                         /* every millisecond */
bool screen_lend(bool to_pi);                   /* false: the display does not answer */
bool screen_lent(void);
bool screen_ready(void);
bool screen_take_off_tap(void);                 /* "switch everything off" was tapped */
#endif
