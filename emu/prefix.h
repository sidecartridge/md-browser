/* File: prefix.h
 * Description: included ahead of every source in the EmuMD build (mdfw.ini,
 * cflags -include).
 */
/* Before the first libc header, which settles what glibc gives. */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
/* Names newlib's headers give the RP2040 build and the host's do not. */
#include <stdint.h>
#include <strings.h>
#include <sys/types.h>
/* EmuMD's reset.h and this folder's usb_mass.h, first: the firmware includes
 * its own from beside the including file, where no include path can replace
 * them, and the include guards then skip those. The firmware's reset.h has
 * ARM assembly, and its usb_mass.h needs TinyUSB. */
#include "emumd_template.h"
#include "reset.h"
#include "usb_mass.h"
