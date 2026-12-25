#ifndef CAMERA_H
#define CAMERA_H
#include <stdbool.h>
#include <stdint.h>

enum cam_result { CAM_OK, CAM_NONE, CAM_GARBLED, CAM_RESTARTED, CAM_STOPPED };

/* One measurement by the stock up-camera, in its own counts. */
enum cam_result camera_measure(uint8_t threshold, bool wide, uint16_t answer[5]);
/* Close view, light off. False if stopped. */
bool camera_rest(void);
bool camera_heard(void);    /* the up-camera has said something since power-up */
#endif
