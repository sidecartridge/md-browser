/* File: standins.c
 * Description: what the firmware needs, in the EmuMD build, from the files
 * mdfw.ini leaves out. Hardware only: nothing here stands in for the
 * firmware's own logic.
 */
#include "usb_mass.h"

/* usb_mass.c and usb_descriptors.c drive the RP2040's USB through TinyUSB.
 * EmuMD has no USB, and its VBUS pin always reads low, so mngr.c never gets
 * here; the linker still wants the function. */
bool usb_mass_init(void) { return false; }

/* The linker script's end of the heap, which unzip.c compares with sbrk() to
 * report free memory in debug builds. The number means nothing here. */
char __StackLimit;
