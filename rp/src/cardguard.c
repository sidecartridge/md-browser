/**
 * File: cardguard.c
 * Description: Starts the microSD card again when it stops answering.
 *
 * A card can stay busy for good after the stop command (CMD12) that ends a read
 * of several sectors. The library never starts it again, and waits 12 seconds in
 * each use of it, with the pages and the USB drive stopped meanwhile. The guard
 * takes the place of the library's functions, which sd_card_t calls by pointer.
 *
 *   A read is asked again after the restart.
 *   A write is not: it ends as an error. What the card says at the end of a
 *   write that the library kept open goes to the next use of the card, stuck or
 *   not: the library would lose it.
 *   Another card in the slot is not used: open files, and a computer on the
 *   cable, would write the first one's data on it.
 */

#include "cardguard.h"

#include <string.h>

#include "hw_config.h"
#include "pico/time.h"
#include "sd_card.h"
#include "sd_card_constants.h"
#include "sd_timeouts.h"

// After a restart that failed, how long until the next one
#define CARDGUARD_RETRY_US 3000000
// The library counts its wait in whole milliseconds: this much less is a wait
// that ran out too
#define CARDGUARD_MARGIN_MS 100

// The library's own
static DSTATUS (*lib_init)(sd_card_t *);
static block_dev_err_t (*lib_read)(sd_card_t *, uint8_t *, uint32_t, uint32_t);
static block_dev_err_t (*lib_write)(sd_card_t *, const uint8_t *, uint32_t,
                                    uint32_t);
static block_dev_err_t (*lib_sync)(sd_card_t *);
static uint32_t (*lib_sectors)(sd_card_t *);

static bool known = false;  // the card has started once: these are its data
static CID_t known_cid;
static uint32_t known_sectors;
static bool failed = false;  // the last start failed, and when
static uint32_t failed_at;

static bool card_off(const sd_card_t *card) {
  return card->state.m_Status & (STA_NOINIT | STA_NODISK);
}

static DSTATUS guard_init(sd_card_t *card) {
  if (!card_off(card)) return card->state.m_Status;
  if (failed && time_us_32() - failed_at < CARDGUARD_RETRY_US) {
    return card->state.m_Status;
  }
  card->spi_if_p->state.ongoing_mlt_blk_wrt = false;
  (void)lib_init(card);
  if (!card_off(card)) {
    if (!known) {
      known = true;
      memcpy(&known_cid, &card->state.CID, sizeof(known_cid));
      known_sectors = card->state.sectors;
    } else if (memcmp(&known_cid, &card->state.CID, sizeof(known_cid)) != 0 ||
               known_sectors != card->state.sectors) {
      card->deinit(card);
    }
  }
  failed = card_off(card);
  failed_at = time_us_32();
  return card->state.m_Status;
}

static bool guard_ready(sd_card_t *card) {
  return !card_off(card) || !(guard_init(card) & (STA_NOINIT | STA_NODISK));
}

static bool guard_restart(sd_card_t *card) {
  card->deinit(card);
  failed = false;
  return !(guard_init(card) & (STA_NOINIT | STA_NODISK));
}

// The library has waited for the card to its limit, whatever it then answers:
// after a stop command that the card never ends, it says that all is well
static bool stuck_since(uint32_t start) {
  return time_us_32() - start >=
         (sd_timeouts.sd_command - CARDGUARD_MARGIN_MS) * 1000;
}

static block_dev_err_t guard_sync(sd_card_t *card) {
  if (card_off(card)) return SD_BLOCK_DEVICE_ERROR_NO_INIT;
  uint32_t start = time_us_32();
  block_dev_err_t err = lib_sync(card);
  if (err != SD_BLOCK_DEVICE_ERROR_NONE && stuck_since(start)) {
    guard_restart(card);
  }
  return err;
}

static block_dev_err_t guard_read(sd_card_t *card, uint8_t *buffer,
                                  uint32_t sector, uint32_t count) {
  if (!guard_ready(card)) return SD_BLOCK_DEVICE_ERROR_NO_INIT;
  if (card->spi_if_p->state.ongoing_mlt_blk_wrt) {
    block_dev_err_t err = guard_sync(card);
    if (err != SD_BLOCK_DEVICE_ERROR_NONE) return err;
  }
  uint32_t start = time_us_32();
  block_dev_err_t err = lib_read(card, buffer, sector, count);
  if (!stuck_since(start)) return err;
  if (!guard_restart(card) || err == SD_BLOCK_DEVICE_ERROR_NONE) return err;
  return lib_read(card, buffer, sector, count);
}

static block_dev_err_t guard_write(sd_card_t *card, const uint8_t *buffer,
                                   uint32_t sector, uint32_t count) {
  if (!guard_ready(card)) return SD_BLOCK_DEVICE_ERROR_NO_INIT;
  if (card->spi_if_p->state.ongoing_mlt_blk_wrt &&
      (count == 1 || card->spi_if_p->state.cont_sector_wrt != sector)) {
    block_dev_err_t err = guard_sync(card);
    if (err != SD_BLOCK_DEVICE_ERROR_NONE) return err;
  }
  uint32_t start = time_us_32();
  block_dev_err_t err = lib_write(card, buffer, sector, count);
  if (err != SD_BLOCK_DEVICE_ERROR_NONE && stuck_since(start)) {
    guard_restart(card);
  }
  return err;
}

static uint32_t guard_sectors(sd_card_t *card) {
  if (!guard_ready(card)) return 0;
  if (guard_sync(card) != SD_BLOCK_DEVICE_ERROR_NONE) return 0;
  uint32_t start = time_us_32();
  uint32_t sectors = lib_sectors(card);
  if (sectors != 0 || !stuck_since(start)) return sectors;
  return guard_restart(card) ? lib_sectors(card) : 0;
}

void cardguard_install(void) {
  sd_card_t *card = sd_get_by_num(0);
  if (card == NULL || card->read_blocks == guard_read) return;
  lib_init = card->init;
  lib_read = card->read_blocks;
  lib_write = card->write_blocks;
  lib_sync = card->sync;
  lib_sectors = card->get_num_sectors;
  card->init = guard_init;
  card->read_blocks = guard_read;
  card->write_blocks = guard_write;
  card->sync = guard_sync;
  card->get_num_sectors = guard_sectors;
}
