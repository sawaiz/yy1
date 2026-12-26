#ifndef PROTO_H
#define PROTO_H
#define FW_VERSION "0.10"
#include <stdbool.h>
#include <stdint.h>
extern uint32_t proto_host_timeout_ms;
extern int32_t proto_abandoned_ms;
uint32_t proto_off_seconds(void);
void proto_poll(void);
void proto_screen_stop(void);   /* Stop was touched; may be called from any interrupt */
bool proto_host_online(void);   /* the Pi's heartbeat is there */
bool proto_host_lost(void);     /* it was there and went away */
int proto_host_stage(void);     /* what the Pi last said about its own start-up, M851 */
bool proto_host_new_stage(void);
#endif
