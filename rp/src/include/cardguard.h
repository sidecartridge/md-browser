/**
 * File: cardguard.h
 * Description: Starts the microSD card again when it stops answering.
 */

#ifndef CARDGUARD_H
#define CARDGUARD_H

// After sd_init_driver(), and once: every later use of the card, by FatFs or by
// the USB drive, goes through the guard.
void cardguard_install(void);

#endif  // CARDGUARD_H
