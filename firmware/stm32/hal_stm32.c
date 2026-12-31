/*
 * STM32F407VET6 on the YY1 main board (TY309 v1.4). Registers are written
 * out here because no vendor headers are used; numbers are from RM0090.
 */
#include "../src/hal.h"
#include "../src/journal.h"
#include "../src/mailbox.h"

#include <stddef.h>

#define REG(address) (*(volatile uint32_t *)(address))

#define RCC(o)    REG(0x40023800u + (o))
#define RCC_CR      0x00
#define RCC_PLLCFGR 0x04
#define RCC_CFGR    0x08
#define RCC_AHB1ENR 0x30
#define RCC_APB1ENR 0x40
#define RCC_APB2ENR 0x44
#define RCC_CSR     0x74
#define FLASH_ACR REG(0x40023C00u)
#define GPIO(p,o) REG(0x40020000u + 0x400u * (p) + (o))
#define MODER 0x00
#define PUPDR 0x0C
#define IDR   0x10
#define BSRR  0x18
#define AFRL  0x20
#define AFRH  0x24
#define USART1(o) REG(0x40011000u + (o))        /* SR 0, DR 4, BRR 8, CR1 C */
#define USART2(o) REG(0x40004400u + (o))        /* down-camera */
#define USART3(o) REG(0x40004800u + (o))        /* up-camera */
#define TIM2(o)   REG(0x40000000u + (o))        /* CR1 0 DIER C SR 10 EGR 14 CNT 24 PSC 28 ARR 2C */
#define TIM4(o)   REG(0x40000800u + (o))        /* CR1 0 EGR 14 CCMR1 18 CCMR2 1C CCER 20 PSC 28 ARR 2C CCR1 34 */
#define TIM11(o)  REG(0x40014800u + (o))        /* CCMR1 18 CCER 20 CCR1 34 OR 50 */
#define IWDG(o)   REG(0x40003000u + (o))        /* KR 0 PR 4 RLR 8 */
#define SYST(o)   REG(0xE000E010u + (o))        /* CTRL 0 LOAD 4 VAL 8 */
#define NVIC_ISER(n) REG(0xE000E100u + 4u * (n))
#define NVIC_ICPR(n) REG(0xE000E280u + 4u * (n))
#define NVIC_IPR(i)  (*(volatile uint8_t *)(0xE000E400u + (i)))
#define SCB_VTOR  REG(0xE000ED08u)
#define SCB_SHPR3 REG(0xE000ED20u)
#define SCB_CPACR REG(0xE000ED88u)

#define TIM2_IRQ   28
#define USART1_IRQ 37
#define USART2_IRQ 38
#define USART3_IRQ 39

enum { A, B, C, D, E };
struct pin { uint8_t port, bit; };

/* Pin map from the community firmware, src/gpio.c in Quis03/neodenyy1. */
static const struct pin step_pin[MOTORS] = {
    [M_X] = { B, 8 }, [M_YL] = { B, 6 }, [M_YR] = { B, 7 },
    [M_Z] = { A, 7 }, [M_H1] = { A, 6 }, [M_H2] = { B, 14 } };
static const struct pin dir_pin[MOTORS] = {
    [M_X] = { E, 5 }, [M_YL] = { C, 9 }, [M_YR] = { C, 13 },
    [M_Z] = { E, 3 }, [M_H1] = { D, 1 }, [M_H2] = { D, 0 } };
static const struct pin enable_pin[MOTORS] = {
    [M_X] = { E, 6 }, [M_YL] = { A, 8 }, [M_YR] = { C, 0 },
    [M_Z] = { E, 4 }, [M_H1] = { D, 3 }, [M_H2] = { A, 15 } };
static const uint8_t group_of[MOTORS] = { PWR_X, PWR_Y, PWR_Y, PWR_Z, PWR_H, PWR_H };
static const struct pin vref_pin[POWER_GROUPS] = {
    [PWR_X] = { D, 14 }, [PWR_Y] = { D, 15 }, [PWR_Z] = { D, 13 }, [PWR_H] = { D, 12 } };
static const struct pin work_led = { A, 12 };   /* L-WORK; from the stock blink, not traced on the board */
static const struct pin out_pin[OUTPUTS] = {
    [OUT_PUMP] = { B, 13 }, [OUT_VAC1] = { E, 2 }, [OUT_VAC2] = { E, 1 }, [OUT_NEEDLE] = { E, 0 },
    [OUT_PEEL_L] = { B, 12 }, [OUT_PEEL_R] = { B, 11 }, [OUT_VIBRATOR] = { A, 3 } };
static const struct pin in_pin[INPUTS] = {
    [IN_HOME_X] = { C, 6 }, [IN_HOME_YL] = { C, 7 }, [IN_HOME_YR] = { C, 1 }, [IN_HOME_Z] = { B, 4 },
    [IN_NEEDLE] = { B, 5 }, [IN_NO_PART1] = { B, 3 }, [IN_NO_PART2] = { D, 4 } };

#define STEP_PINS_A (1u << 6 | 1u << 7)
#define STEP_PINS_B (1u << 6 | 1u << 7 | 1u << 8 | 1u << 14)

static volatile uint32_t milliseconds;
static uint32_t sysclk = 16000000, apb1 = 16000000, apb2 = 16000000;
static const char *cause = "power";
static bool crystal_good;

void firmware_main(void);
void reset_handler(void);
extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;

/* ---- pins ---- */

static void
write_pin(struct pin p, bool on)
{
    GPIO(p.port, BSRR) = 1u << (p.bit + (on ? 0 : 16));
}

static void
pin_mode(struct pin p, uint32_t mode, uint32_t pull)
{
    GPIO(p.port, PUPDR) = (GPIO(p.port, PUPDR) & ~(3u << 2 * p.bit)) | pull << 2 * p.bit;
    GPIO(p.port, MODER) = (GPIO(p.port, MODER) & ~(3u << 2 * p.bit)) | mode << 2 * p.bit;
}

static void
make_output(struct pin p)
{
    write_pin(p, false);                        /* low before it starts driving */
    pin_mode(p, 1, 2);
}

void
hal_step(unsigned mask)
{
    uint32_t a = 0, b = 0;

    if (mask & 1u << M_X) b |= 1u << 8;
    if (mask & 1u << M_YL) b |= 1u << 6;
    if (mask & 1u << M_YR) b |= 1u << 7;
    if (mask & 1u << M_H2) b |= 1u << 14;
    if (mask & 1u << M_Z) a |= 1u << 7;
    if (mask & 1u << M_H1) a |= 1u << 6;
    GPIO(B, BSRR) = b;
    GPIO(A, BSRR) = a;
}

void
hal_step_end(void)
{
    /* The LV8729 wants at least 0.5 us; this is about 1 us at 168 MHz. */
    for (int i = 0; i < 42; i++)
        __asm__ volatile("nop");
    GPIO(B, BSRR) = STEP_PINS_B << 16;
    GPIO(A, BSRR) = STEP_PINS_A << 16;
}

void
hal_dir(int motor, bool level)
{
    write_pin(dir_pin[motor], level);
}

void
hal_vref(int group, unsigned percent)
{
    TIM4(0x34 + 4 * (vref_pin[group].bit - 12)) = percent;   /* PD12 to 15: channels 1 to 4 */
}

void
hal_enable(int group, bool on)
{
    for (int m = 0; m < MOTORS; m++)
        if (group_of[m] == group)
            write_pin(enable_pin[m], on);
}

void
hal_out(int output, bool on)
{
    write_pin(out_pin[output], on);
}

bool
hal_in(int input)
{
    return GPIO(in_pin[input].port, IDR) >> in_pin[input].bit & 1;
}

/* ---- step timer: TIM2, 32 bits at 84 MHz ---- */

#ifdef EMULATOR
/* QEMU 11 adds the current time to every TIM2 alarm, so later ones never
 * come. For long moves in the emulator the millisecond tick steps instead. */
static volatile bool emulated_timer;
void hal_timer_start(uint32_t ticks) { (void)ticks; emulated_timer = true; }
void hal_timer_next(uint32_t ticks) { (void)ticks; }
void hal_timer_stop(void) { emulated_timer = false; }
#else

void
hal_timer_start(uint32_t ticks)
{
    TIM2(0x00) = 0;
    TIM2(0x24) = 0;
    TIM2(0x2C) = ticks - 1;
    TIM2(0x10) = 0;
    NVIC_ICPR(TIM2_IRQ / 32) = 1u << TIM2_IRQ % 32;
    TIM2(0x0C) = 1;
    TIM2(0x00) = 1;
}

void
hal_timer_next(uint32_t ticks)
{
    TIM2(0x2C) = ticks - 1;
    if (TIM2(0x24) >= ticks - 1)                /* already past: step now, do not wrap */
        TIM2(0x14) = 1;
}

void
hal_timer_stop(void)
{
    TIM2(0x00) = 0;
    TIM2(0x0C) = 0;
    TIM2(0x10) = 0;
}
#endif

static volatile uint32_t step_cycles;

static void
tim2_handler(void)
{
    if (!(TIM2(0x10) & 1))
        return;
    TIM2(0x10) = 0;
    uint32_t begin = REG(0xE0001004u);              /* the core's cycle counter */
    motion_isr();
    begin = REG(0xE0001004u) - begin;
    if (begin > step_cycles)
        step_cycles = begin;
}

unsigned hal_step_ns(void) { return (unsigned)(step_cycles * 125 / 21); }        /* 168 MHz */

/* ---- time, serial, the rest ---- */

static void
systick_handler(void)
{
    uint8_t byte;

    milliseconds++;
#ifdef EMULATOR
    for (int i = 0; i < 50 && emulated_timer; i++)
        motion_isr();
#endif
    while (mailbox_get(CH_COMMANDS, &byte))
        proto_rx(byte);
    proto_tick();
}

static void
usart2_handler(void)
{
    if (USART2(0x00) & (1u << 5 | 1u << 3))
        camera_rx(CAM_DOWN, (uint8_t)USART2(0x04));
}

static void
usart3_handler(void)
{
    if (USART3(0x00) & (1u << 5 | 1u << 3))
        camera_rx(CAM_UP, (uint8_t)USART3(0x04));
}

/* The display's line. With SERIAL_HOST it carries the commands instead, for the emulator. */
static void
usart1_handler(void)
{
    uint32_t status = USART1(0x00);

    if (status & (1u << 5 | 1u << 3)) {         /* data or overrun; the read clears both */
        uint8_t got = (uint8_t)USART1(0x04);
#ifdef SERIAL_HOST
        proto_rx(got);
#else
        screen_rx(got);
#endif
    }
    if (status & 1u << 7 && USART1(0x0C) & 1u << 7) {
        uint8_t next;
        if (screen_next(&next))
            USART1(0x04) = next;
        else
            USART1(0x0C) &= ~(1u << 7);
    }
}

void
hal_screen_send(void)
{
#ifndef SERIAL_HOST
    USART1(0x0C) |= 1u << 7;                    /* interrupt when ready for a byte */
#endif
}

void
hal_screen_speed(bool fast)
{
#ifdef SERIAL_HOST
    (void)fast;
#else
    uint32_t baud = fast ? 806400 : 115200;

    USART1(0x08) = (apb2 + baud / 2) / baud;
#endif
}

uint32_t
hal_ms(void)
{
    return milliseconds;
}

void
hal_idle(void)
{
    IWDG(0) = 0xAAAA;
    write_pin(work_led, milliseconds % 1000 < 100);     /* a short flash each second; NeoDen's is half on, half off */
    __asm__ volatile("wfi");
}

void
hal_tx(char c)
{
#ifndef SERIAL_HOST
    static bool unread;                         /* nobody is reading: wait once, not for every letter */

    for (uint32_t begin = milliseconds; !mailbox_put(CH_COMMANDS, (uint8_t)c);)
        if (unread || milliseconds - begin > 20) {
            unread = true;
            return;
        }
    unread = false;
    return;
#endif
    while (!(USART1(0x00) & 1u << 7))
        ;
    USART1(0x04) = (uint8_t)c;
}

void
hal_cam_tx(int camera, uint8_t byte)
{
    if (camera == CAM_DOWN) {
        while (!(USART2(0x00) & 1u << 7))
            ;
        USART2(0x04) = byte;
        return;
    }
    while (!(USART3(0x00) & 1u << 7))
        ;
    USART3(0x04) = byte;
}

uint32_t
hal_lock(void)
{
    uint32_t state;

    __asm__ volatile("mrs %0, primask\n cpsid i" : "=r"(state) :: "memory");
    return state;
}

void
hal_unlock(uint32_t state)
{
    __asm__ volatile("msr primask, %0" :: "r"(state) : "memory");
}

bool
hal_clock_good(void)
{
    return crystal_good;
}

const char *
hal_reset_cause(void)
{
    return cause;
}

/* ---- start-up ---- */

static bool
wait_bit(volatile uint32_t *reg, uint32_t mask, uint32_t value)
{
    for (int i = 0; i < 400000; i++)
        if ((*reg & mask) == value)
            return true;
    return false;
}

/*
 * Crystal frequency in MHz, measured against the internal 16 MHz clock with
 * TIM11, or 0. The community code implies 16 MHz but nobody states it, and a
 * wrong guess would halve the baud rate and every speed.
 */
static uint32_t
measure_crystal(void)
{
    static const uint8_t known[] = { 8, 12, 16, 25 };
    uint32_t first, ticks;

    RCC(RCC_CR) |= 1u << 16;
    if (!wait_bit(&RCC(RCC_CR), 1u << 17, 1u << 17))
        return 0;
    RCC(RCC_CFGR) = (RCC(RCC_CFGR) & ~(31u << 16)) | 31u << 16;     /* HSE/31 to TIM11 */
    RCC(RCC_APB2ENR) |= 1u << 18;
    (void)RCC(RCC_APB2ENR);
    TIM11(0x50) = 2;
    TIM11(0x18) = 1 | 3u << 2;                  /* capture every 8th edge */
    TIM11(0x20) = 1;
    TIM11(0x00) = 1;
    for (int i = 0; i < 2; i++) {               /* the first capture can be stale */
        TIM11(0x10) = 0;
        if (!wait_bit(&TIM11(0x10), 2, 2))
            return 0;
        first = TIM11(0x34);
    }
    if (!wait_bit(&TIM11(0x10), 2, 2))
        return 0;
    ticks = (TIM11(0x34) - first) & 0xFFFF;
    TIM11(0x00) = 0;
    RCC(RCC_APB2ENR) &= ~(1u << 18);
    for (unsigned i = 0; i < sizeof known; i++) {
        uint32_t expect = 16u * 8 * 31 / known[i];
        if (ticks > expect - expect / 10 && ticks < expect + expect / 10)
            return known[i];
    }
    return 0;
}

static void
start_clocks(void)
{
    uint32_t crystal = measure_crystal();
    uint32_t input = crystal ? crystal : 16;

    FLASH_ACR = 5 | 7u << 8;                    /* 5 wait states, prefetch and caches */
    RCC(RCC_PLLCFGR) = input | 336u << 6 | 7u << 24 | (crystal ? 1u << 22 : 0);
    RCC(RCC_CR) |= 1u << 24;
    if (!wait_bit(&RCC(RCC_CR), 1u << 25, 1u << 25))
        return;                                 /* stay at 16 MHz: slow but talking */
    /* AHB 168, APB1 42 (timers 84), APB2 84 MHz */
    RCC(RCC_CFGR) = (RCC(RCC_CFGR) & ~(3u | 7u << 10 | 7u << 13)) | 5u << 10 | 4u << 13;
    RCC(RCC_CFGR) |= 2;
    if (wait_bit(&RCC(RCC_CFGR), 3u << 2, 2u << 2)) {
        sysclk = 168000000;
        apb1 = 42000000;
        apb2 = 84000000;
        crystal_good = crystal != 0;
    }
}

static void
hal_init(void)
{
    uint32_t reset = RCC(RCC_CSR);

    if (reset & (1u << 29 | 1u << 30))
        cause = "watchdog";
    else if (reset & 1u << 28)
        cause = "software";
    else if (!(reset & (1u << 27 | 1u << 25)) && reset & 1u << 26)
        cause = "pin";
    RCC(RCC_CSR) |= 1u << 24;

    /* Everything off first, clocks second. PA13/PA14 stay SWD throughout. */
    RCC(RCC_AHB1ENR) |= 0x1F | 1u << 21;        /* ports, and DMA1: without a DMA clock the debug pads read rubbish while the core sleeps */
    (void)RCC(RCC_AHB1ENR);
    for (int i = 0; i < OUTPUTS; i++)
        make_output(out_pin[i]);
    for (int i = 0; i < POWER_GROUPS; i++)
        make_output(vref_pin[i]);
    for (int i = 0; i < MOTORS; i++) {
        make_output(enable_pin[i]);
        make_output(dir_pin[i]);
        make_output(step_pin[i]);
    }
    for (int i = 0; i < INPUTS; i++)
        pin_mode(in_pin[i], 0, 2);

    start_clocks();
    RCC(RCC_APB1ENR) |= 1 | 1u << 2 | 1u << 17 | 1u << 18; /* TIM2, TIM4, USART2, USART3 */
    RCC(RCC_APB2ENR) |= 1u << 4;                /* USART1 */
    (void)RCC(RCC_APB2ENR);

    GPIO(A, AFRH) = (GPIO(A, AFRH) & ~(0xFFu << 4)) | 0x77u << 4;
    pin_mode((struct pin){ A, 9 }, 2, 1);
    pin_mode((struct pin){ A, 10 }, 2, 1);
    USART1(0x08) = (apb2 + 57600) / 115200;
    USART1(0x0C) = 1u << 13 | 1u << 5 | 1u << 3 | 1u << 2;

    GPIO(C, AFRH) = (GPIO(C, AFRH) & ~(0xFFu << 8)) | 0x77u << 8;
    pin_mode((struct pin){ C, 10 }, 2, 1);
    pin_mode((struct pin){ C, 11 }, 2, 1);
    GPIO(D, AFRL) = (GPIO(D, AFRL) & ~(0xFFu << 20)) | 0x77u << 20;
    pin_mode((struct pin){ D, 5 }, 2, 1);
    pin_mode((struct pin){ D, 6 }, 2, 1);
    USART2(0x08) = (apb1 + 57600) / 115200;
    USART2(0x0C) = 1u << 13 | 1u << 5 | 1u << 3 | 1u << 2;
    USART3(0x08) = (apb1 + 57600) / 115200;
    USART3(0x0C) = 1u << 13 | 1u << 5 | 1u << 3 | 1u << 2;

    /* Motor current: 40 kHz, 0 to 100, as the stock firmware. All 0 before the pins are handed over. */
    TIM4(0x28) = 20;
    TIM4(0x2C) = 99;
    TIM4(0x18) = 0x6868;
    TIM4(0x1C) = 0x6868;
    TIM4(0x20) = 0x1111;
    TIM4(0x14) = 1;
    TIM4(0x00) = 0x81;
    GPIO(D, AFRH) = (GPIO(D, AFRH) & 0xFFFFu) | 0x22220000u;
    for (int i = 0; i < POWER_GROUPS; i++)
        pin_mode(vref_pin[i], 2, 2);
    make_output(work_led);

    TIM2(0x28) = 0;
    TIM2(0x14) = 1;                             /* load the prescaler */
    TIM2(0x10) = 0;

    REG(0xE000EDFCu) |= 1u << 24;               /* cycle counter on */
    REG(0xE0001000u) |= 1;
    NVIC_IPR(TIM2_IRQ) = 0x10;
    NVIC_IPR(USART1_IRQ) = 0x20;
    NVIC_IPR(USART2_IRQ) = 0x20;
    NVIC_IPR(USART3_IRQ) = 0x20;
    SCB_SHPR3 = (SCB_SHPR3 & 0x00FFFFFF) | 0x30u << 24;
    NVIC_ISER(TIM2_IRQ / 32) = 1u << TIM2_IRQ % 32;
    NVIC_ISER(USART1_IRQ / 32) = 1u << USART1_IRQ % 32;
    NVIC_ISER(USART2_IRQ / 32) = 1u << USART2_IRQ % 32;
    NVIC_ISER(USART3_IRQ / 32) = 1u << USART3_IRQ % 32;
    SYST(4) = sysclk / 1000 - 1;
    SYST(8) = 0;
    SYST(0) = 7;

    IWDG(0) = 0x5555;                           /* reset if the main loop hangs for ~2 s */
    IWDG(4) = 4;
    IWDG(8) = 1000;
    IWDG(0) = 0xCCCC;
    __asm__ volatile("cpsie i");
}

/* All outputs low, motors free, then wait for the watchdog to reset us. */
__attribute__((used, noreturn)) static void
fault(const uint32_t *frame)
{
    uintptr_t at = (uintptr_t)frame;

    __asm__ volatile("cpsid i");
    TIM2(0x00) = 0;
    for (int i = 0; i < OUTPUTS; i++)
        write_pin(out_pin[i], false);
    for (int g = 0; g < POWER_GROUPS; g++) {
        hal_enable(g, false);
        hal_vref(g, 0);
    }
    journal_note(EV_FAULT, at >= 0x20000000u && at < 0x2001FFE0u ? frame[6] : 0);   /* where it was */
    for (;;)
        ;
}

__attribute__((naked)) static void
fault_handler(void)
{
    __asm__ volatile("mrs r0, msp\n b fault");
}

static void (*const vectors[16 + 82])(void);

__attribute__((noreturn)) void
reset_handler(void)
{
    uint32_t *from = &_sidata;

    __asm__ volatile("cpsid i");
    SCB_CPACR |= 0xFu << 20;                    /* FPU on before any float */
    __asm__ volatile("dsb\n isb");
    for (uint32_t *to = &_sdata; to < &_edata;)
        *to++ = *from++;
    for (uint32_t *to = &_sbss; to < &_ebss;)
        *to++ = 0;
    SCB_VTOR = (uint32_t)vectors;
    hal_init();
    firmware_main();
    for (;;)
        ;
}

#define F4(h)  h, h, h, h
#define F16(h) F4(h), F4(h), F4(h), F4(h)
#define EXTERNAL 16
#pragma GCC diagnostic ignored "-Woverride-init"
__attribute__((section(".vectors"), used)) static void (*const vectors[16 + 82])(void) = {
    F16(fault_handler), F16(fault_handler), F16(fault_handler), F16(fault_handler),
    F16(fault_handler), F16(fault_handler), fault_handler, fault_handler,
    [0] = (void (*)(void))&_estack,
    [1] = reset_handler,
    [15] = systick_handler,
    [EXTERNAL + TIM2_IRQ] = tim2_handler,
    [EXTERNAL + USART1_IRQ] = usart1_handler,
    [EXTERNAL + USART2_IRQ] = usart2_handler,
    [EXTERNAL + USART3_IRQ] = usart3_handler,
};

/* The compiler may call these even without a C library. */
void *memset(void *, int, size_t);
void *memcpy(void *, const void *, size_t);

__attribute__((optimize("no-tree-loop-distribute-patterns"))) void *
memset(void *to, int value, size_t n)
{
    for (uint8_t *p = to; n--;)
        *p++ = (uint8_t)value;
    return to;
}

__attribute__((optimize("no-tree-loop-distribute-patterns"))) void *
memcpy(void *to, const void *from, size_t n)
{
    const uint8_t *s = from;

    for (uint8_t *p = to; n--;)
        *p++ = *s++;
    return to;
}
