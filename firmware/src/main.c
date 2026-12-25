#include "proto.h"

/* Nothing moves at power-up: the first G28 has to be asked for. */
void
firmware_main(void)
{
    for (;;)
        proto_poll();
}
