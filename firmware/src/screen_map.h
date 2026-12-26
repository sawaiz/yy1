/* Made by tools/screens/build.py from the page design. Don't edit. */
#ifndef SCREEN_MAP_H
#define SCREEN_MAP_H
#include <stdint.h>
#define SCREEN_PAGE     47
#define SCREEN_LIBRARY  57
#define SCREEN_KEYS     0x2F00
#define SCREEN_KEY_STOP 1
#define SCREEN_KEY_OFF  34
/* The first SCREEN_LAMPS texts have a lamp beside them. */
enum { SCREEN_HEADLINE, SCREEN_BOARD, SCREEN_NEEDLE, SCREEN_PART, SCREEN_CAMERA, SCREEN_CONTROLLER, SCREEN_ADVICE, SCREEN_TIME, SCREEN_VERSION, SCREEN_TEXTS };
#define SCREEN_LAMPS    6
enum { LAMP_GREY, LAMP_GREEN, LAMP_AMBER };
struct screen_text { uint16_t address, x, y, width; uint8_t right, large, file; uint16_t first; };
#ifdef SCREEN_MAP_DATA
static const uint16_t screen_lamp[SCREEN_LAMPS] = { 0x212C, 0x212E, 0x2130, 0x2132, 0x2134, 0x2136 };
static const struct screen_text screen_text[SCREEN_TEXTS] = {
    { 0x5316, 68, 106, 924, 0, 1, 20, 101 },
    { 0x5486, 392, 218, 600, 0, 0, 19, 0 },
    { 0x553E, 392, 264, 600, 0, 0, 19, 0 },
    { 0x55F6, 392, 310, 600, 0, 0, 19, 0 },
    { 0x56AE, 392, 356, 600, 0, 0, 19, 0 },
    { 0x5766, 392, 402, 600, 0, 0, 19, 0 },
    { 0x53CE, 32, 158, 960, 0, 0, 20, 0 },
    { 0x52E2, 664, 28, 140, 1, 0, 20, 0 },
    { 0x581E, 32, 452, 960, 0, 0, 20, 0 },
};
static const uint8_t screen_width[2][95] = {    /* 24 and 36 px letters, space to ~ */
    {
      6, 6, 10, 13, 13, 23, 14, 6, 6, 6, 8, 14, 6, 9, 6, 8,
      13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 6, 6, 14, 14, 14, 13,
      18, 15, 16, 17, 16, 14, 13, 17, 17, 6, 12, 15, 13, 20, 17, 17,
      15, 17, 16, 15, 13, 17, 14, 21, 14, 15, 14, 6, 8, 6, 14, 12,
      5, 12, 14, 12, 14, 12, 7, 13, 13, 5, 5, 12, 5, 20, 13, 13,
      14, 14, 8, 12, 7, 13, 12, 17, 12, 12, 11, 8, 5, 8, 14,
    }, {
      10, 9, 13, 20, 20, 32, 22, 10, 9, 9, 13, 22, 10, 13, 10, 12,
      20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 10, 10, 22, 22, 22, 19,
      29, 23, 24, 25, 25, 21, 19, 27, 25, 8, 18, 23, 19, 30, 25, 27,
      23, 27, 24, 23, 20, 25, 21, 33, 21, 22, 21, 9, 12, 9, 22, 18,
      7, 19, 21, 19, 21, 19, 9, 20, 19, 7, 7, 18, 7, 30, 19, 20,
      21, 21, 11, 17, 11, 19, 17, 27, 17, 17, 17, 12, 8, 12, 22,
    }
};
#endif
#endif
