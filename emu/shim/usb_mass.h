/* The firmware's usb_mass.h (same include guard) without TinyUSB: EmuMD has
 * no USB. */
#ifndef USB_MASS_H
#define USB_MASS_H
#include <stdbool.h>

bool usb_mass_init(void);
static inline void usb_mass_poll(void) {}
static inline void usb_mass_stop(void) {}
static inline bool usb_mass_card_changed(void) { return false; }
static inline void tud_task(void) {}

#endif
