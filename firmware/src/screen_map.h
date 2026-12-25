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
static const uint16_t screen_lamp[SCREEN_LAMPS] = { 0x2220, 0x2222, 0x2224, 0x2226, 0x2228, 0x222A };
static const struct screen_text screen_text[SCREEN_TEXTS] = {
    { 0x3F54, 168, 98, 832, 0, 1, 20, 0 },
    { 0x40C4, 488, 215, 512, 0, 0, 19, 0 },
    { 0x4178, 488, 261, 512, 0, 0, 19, 0 },
    { 0x422C, 488, 307, 512, 0, 0, 19, 0 },
    { 0x42E0, 488, 353, 512, 0, 0, 19, 0 },
    { 0x4394, 488, 399, 512, 0, 0, 19, 0 },
    { 0x400C, 138, 154, 862, 0, 0, 20, 101 },
    { 0x3F20, 860, 22, 140, 1, 0, 19, 0 },
    { 0x4448, 138, 444, 862, 0, 0, 20, 101 },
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
      10, 10, 16, 20, 20, 36, 23, 10, 10, 10, 13, 22, 10, 14, 10, 13,
      20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 10, 10, 22, 22, 22, 20,
      29, 24, 25, 26, 26, 23, 21, 27, 26, 10, 19, 25, 21, 32, 26, 27,
      24, 27, 25, 23, 21, 26, 22, 34, 23, 23, 23, 11, 13, 11, 22, 18,
      9, 20, 22, 20, 22, 20, 11, 21, 21, 9, 9, 19, 9, 31, 21, 21,
      22, 22, 13, 19, 12, 21, 19, 28, 19, 19, 18, 11, 8, 11, 22,
    }
};
#endif
#endif
