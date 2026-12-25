#include "journal.h"

#include <stdbool.h>
#include <stddef.h>

#include "hal.h"

#define MAGIC   0x79793135u
#define KEEP    16u

#ifdef __arm__
#define SURVIVES __attribute__((section(".noinit")))
#else
#define SURVIVES
#endif

SURVIVES static struct {
    uint32_t magic, starts, count, doing;
    struct entry entry[KEEP];
} book;

void
journal_begin(const char *cause)
{
    uint32_t doing;

    if (book.magic != MAGIC || (cause[0] == 'p' && cause[1] == 'o')) {    /* "power" */
        book.magic = MAGIC;
        book.starts = book.count = book.doing = 0;
    }
    doing = book.doing;
    book.doing = 0;
    if (cause[0] == 'w' && doing)               /* the watchdog bit during a command */
        journal_note(EV_HUNG, doing);
    book.starts++;
    journal_note(EV_START, (uint32_t)(unsigned char)cause[0]);
}

void
journal_note(enum event what, uint32_t detail)
{
    uint32_t lock = hal_lock();

    book.entry[book.count % KEEP] = (struct entry){ book.starts, hal_ms(), detail, (uint8_t)what };
    book.count++;
    hal_unlock(lock);
}

void
journal_doing(char code, int number)
{
    book.doing = (uint32_t)(unsigned char)code << 16 | (uint32_t)number;
}

uint32_t
journal_starts(void)
{
    return book.starts;
}

const char *
journal_name(uint8_t what)
{
    static const char *const name[EVENTS] = { "start", "fault", "hung", "stop", "host-lost", "host-back",
                                              "screen-lost", "all-off" };
    return what < EVENTS ? name[what] : "?";
}

const struct entry *
journal_entry(unsigned i)
{
    uint32_t first = book.count > KEEP ? book.count - KEEP : 0;

    return first + i < book.count ? &book.entry[(first + i) % KEEP] : NULL;
}
