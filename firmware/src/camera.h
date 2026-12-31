#ifndef CAMERA_H
#define CAMERA_H
#include <stdbool.h>
#include <stdint.h>

enum cam_result { CAM_OK, CAM_NONE, CAM_GARBLED, CAM_RESTARTED, CAM_STOPPED };

/* One measurement by the stock up-camera, in its own counts. */
enum cam_result camera_measure(uint8_t threshold, bool wide, uint16_t answer[5]);
/* The same in two halves, so that the head can leave while the camera is still working it out. `hold` is how long to
 * stand still for the picture. An answer nobody collects is waited for and thrown away before the next request. */
bool camera_ask(uint8_t threshold, bool wide, uint32_t hold);    /* false if stopped */
bool camera_asked(void);
enum cam_result camera_answer(uint16_t answer[5]);
/* One board mark by the stock down-camera: X, Y and two numbers nobody understands yet. */
enum cam_result camera_mark(uint8_t kind, uint8_t threshold, uint8_t last, uint16_t answer[4]);
#define SHAPES 8
/* Every bright shape the down-camera sees: X, Y, width, height, angle and probably brightness for the first
 * SHAPES of them. `count` is how many it saw. The close view is its zoom. */
enum cam_result camera_shapes(uint8_t threshold, bool wide, bool lamp, uint16_t answer[SHAPES][6], unsigned *count);
/* The view and lamp for a person looking at the down-camera's own screen. False if stopped. */
bool camera_view(bool wide, bool lamp);
/* Close view, light off. False if stopped. */
bool camera_rest(void);
bool camera_heard(int camera);  /* it has said something since power-up */
#endif
