#ifndef CAMERA_H
#define CAMERA_H
#include <stdbool.h>
#include <stdint.h>

enum cam_result { CAM_OK, CAM_NONE, CAM_GARBLED, CAM_RESTARTED, CAM_STOPPED };

/* One measurement by the stock up-camera, in its own counts. */
enum cam_result camera_measure(uint8_t threshold, bool wide, uint16_t answer[5]);
/* One board mark by the stock down-camera: X, Y and two numbers nobody understands yet. */
enum cam_result camera_mark(uint8_t kind, uint8_t threshold, uint8_t last, uint16_t answer[4]);
/* Close view, light off. False if stopped. */
bool camera_rest(void);
bool camera_heard(int camera);  /* it has said something since power-up */
#endif
