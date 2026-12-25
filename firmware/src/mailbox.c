#include "mailbox.h"

#include <stddef.h>

struct ring {
    const char *name;
    uint8_t *buffer;
    uint32_t size;
    volatile uint32_t write, read;
    uint32_t flags;
};

struct block {
    volatile char id[16];
    int32_t ups, downs;
    struct ring up[CHANNELS], down[CHANNELS];
};

struct block mailbox;                           /* tools find it by this name or by its id */
static uint8_t up0[2048], up1[512], down0[512], down1[2048];

void
mailbox_init(void)
{
    static const char reversed[] = "TTR REGGES";    /* or a search could find this copy */
    static const char *const names[CHANNELS] = { "commands", "screen" };
    uint8_t *const ups[CHANNELS] = { up0, up1 }, *const downs[CHANNELS] = { down0, down1 };
    static const uint16_t up_size[CHANNELS] = { sizeof up0, sizeof up1 };
    static const uint16_t down_size[CHANNELS] = { sizeof down0, sizeof down1 };

    mailbox.ups = mailbox.downs = CHANNELS;
    for (int i = 0; i < CHANNELS; i++) {
        mailbox.up[i] = (struct ring){ .name = names[i], .buffer = ups[i], .size = up_size[i] };
        mailbox.down[i] = (struct ring){ .name = names[i], .buffer = downs[i], .size = down_size[i] };
    }
    for (unsigned i = 0; i < sizeof reversed - 1; i++)      /* last: now it is valid */
        mailbox.id[i] = reversed[sizeof reversed - 2 - i];
}

bool
mailbox_put(int channel, uint8_t byte)
{
    struct ring *r = &mailbox.up[channel];
    uint32_t at = r->write, next = at + 1 == r->size ? 0 : at + 1;

    if (next == r->read)
        return false;
    r->buffer[at] = byte;
    __asm__ volatile("" ::: "memory");          /* the byte before the index */
    r->write = next;
    return true;
}

bool
mailbox_waiting(int channel)
{
    return mailbox.down[channel].read != mailbox.down[channel].write;
}

bool
mailbox_get(int channel, uint8_t *byte)
{
    struct ring *r = &mailbox.down[channel];
    uint32_t at = r->read;

    if (at == r->write || r->write >= r->size)  /* a bad index from outside must not lead us astray */
        return false;
    *byte = r->buffer[at];
    __asm__ volatile("" ::: "memory");
    r->read = at + 1 == r->size ? 0 : at + 1;
    return true;
}

void
mailbox_drop(int channel)
{
    mailbox.down[channel].read = mailbox.down[channel].write;
}

#ifndef __arm__
bool
mailbox_offer(int channel, const uint8_t *byte)
{
    struct ring *r = &mailbox.down[channel];
    uint32_t next = r->write + 1 == r->size ? 0 : r->write + 1;

    if (!r->size || next == r->read)
        return false;
    if (byte) {
        r->buffer[r->write] = *byte;
        r->write = next;
    }
    return true;
}

bool
mailbox_take(int channel, uint8_t *byte)
{
    struct ring *r = &mailbox.up[channel];

    if (r->read == r->write)
        return false;
    *byte = r->buffer[r->read];
    r->read = r->read + 1 == r->size ? 0 : r->read + 1;
    return true;
}
#endif
