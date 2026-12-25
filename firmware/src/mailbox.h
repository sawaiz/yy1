/*
 * Two byte streams each way between the Pi and this chip, kept in RAM and moved
 * over the debug pads (D C G). The layout is SEGGER's RTT, so OpenOCD can pass
 * both streams to network ports. Neither side ever waits for the other.
 */
#ifndef MAILBOX_H
#define MAILBOX_H
#include <stdbool.h>
#include <stdint.h>

enum { CH_COMMANDS, CH_SCREEN, CHANNELS };

void mailbox_init(void);
bool mailbox_put(int channel, uint8_t byte);    /* to the Pi; false = full, byte dropped */
bool mailbox_get(int channel, uint8_t *byte);   /* from the Pi */
bool mailbox_waiting(int channel);
void mailbox_drop(int channel);                 /* forget what the Pi sent and we did not read */

#ifndef __arm__                                 /* the Pi's side, for the desktop build */
bool mailbox_offer(int channel, const uint8_t *byte);   /* NULL: is there room? */
bool mailbox_take(int channel, uint8_t *byte);
#endif
#endif
