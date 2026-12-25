#include "hal.h"
#include "journal.h"
#include "mailbox.h"
#include "proto.h"

/* Nothing moves at power-up: the first G28 has to be asked for. */
void
firmware_main(void)
{
    mailbox_init();
    journal_begin(hal_reset_cause());
    for (;;)
        proto_poll();
}
