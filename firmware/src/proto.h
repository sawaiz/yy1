#ifndef PROTO_H
#define PROTO_H
#define FW_VERSION "0.2"
#include <stdint.h>
extern uint32_t proto_host_timeout_ms;
void proto_poll(void);
#endif
