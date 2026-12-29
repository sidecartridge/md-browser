/* The firmware's usb_mass.h (same include guard) without TinyUSB: EmuMD has
 * no USB. The interrupt and reset names are the RP2040's, for mngr.c's code
 * that detaches the drive. */
#ifndef USB_MASS_H
#define USB_MASS_H
#include <stdbool.h>

#include "hardware/irq.h"
#include "hardware/resets.h"

#ifndef USBCTRL_IRQ
#define USBCTRL_IRQ 5
#endif
#define RESETS_RESET_USBCTRL_BITS 0x01000000u

bool usb_mass_init(void);
static inline void usb_mass_poll(void) {}
static inline void tud_disconnect(void) {}
static inline void tud_task(void) {}

#endif
