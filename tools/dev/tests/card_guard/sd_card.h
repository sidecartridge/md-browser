/* What cardguard.c uses of the card library's sd_card.h, sd_card_constants.h,
 * sd_timeouts.h and pico/time.h. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef uint8_t DSTATUS;
enum { STA_NOINIT = 1, STA_NODISK = 2 };
typedef enum {
  SD_BLOCK_DEVICE_ERROR_NONE = 0,
  SD_BLOCK_DEVICE_ERROR_NO_INIT = 8,
  SD_BLOCK_DEVICE_ERROR_NO_RESPONSE = 128,
  SD_BLOCK_DEVICE_ERROR_WRITE = 1024
} block_dev_err_t;
typedef uint8_t CID_t[16];
typedef struct { bool ongoing_mlt_blk_wrt; uint32_t cont_sector_wrt; } sd_spi_if_state_t;
typedef struct { sd_spi_if_state_t state; } sd_spi_if_t;
typedef struct sd_card_t sd_card_t;
struct sd_card_t {
  sd_spi_if_t *spi_if_p;
  struct { DSTATUS m_Status; CID_t CID; uint32_t sectors; } state;
  DSTATUS (*init)(sd_card_t *);
  void (*deinit)(sd_card_t *);
  block_dev_err_t (*write_blocks)(sd_card_t *, const uint8_t *, uint32_t, uint32_t);
  block_dev_err_t (*read_blocks)(sd_card_t *, uint8_t *, uint32_t, uint32_t);
  block_dev_err_t (*sync)(sd_card_t *);
  uint32_t (*get_num_sectors)(sd_card_t *);
};
sd_card_t *sd_get_by_num(size_t num);
typedef struct { uint32_t sd_command; } sd_timeouts_t;
extern sd_timeouts_t sd_timeouts;
uint32_t time_us_32(void);
