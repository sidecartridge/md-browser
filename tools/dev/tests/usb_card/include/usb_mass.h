/* What usb_mass.c uses, without TinyUSB, the SDK and the card driver. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define DPRINTF(...) ((void)0)
#define __not_in_flash_func(x) x
#define RELEASE_VERSION "v0"
#define FF_MAX_SS 512
#define FF_MIN_SS 512
#define CFG_TUD_MSC_EP_BUFSIZE 16384
#define CFG_TUD_MAX_SPEED 0
#define BOARD_TUD_RHPORT 0
#define USBDRIVE_READ_ONLY 0

typedef uint32_t DWORD;
typedef uint8_t BYTE;
typedef unsigned UINT;
typedef uint64_t LBA_t;
typedef enum { RES_OK, RES_ERROR } DRESULT;
enum { CTRL_SYNC, GET_SECTOR_COUNT, GET_SECTOR_SIZE };
enum { SCSI_SENSE_NOT_READY = 2, SCSI_SENSE_MEDIUM_ERROR = 3, SCSI_SENSE_ILLEGAL_REQUEST = 5 };
enum { SCSI_CMD_PREVENT_ALLOW_MEDIUM_REMOVAL = 0x1E };

typedef int block_dev_err_t;
enum { SD_BLOCK_DEVICE_ERROR_NONE = 0 };
typedef struct sd_card_t {
  block_dev_err_t (*sync)(struct sd_card_t *);
} sd_card_t;

sd_card_t *sd_get_by_num(size_t num);
DRESULT disk_read(BYTE drive, BYTE *data, LBA_t sector, UINT count);
DRESULT disk_write(BYTE drive, const BYTE *data, LBA_t sector, UINT count);
DRESULT disk_ioctl(BYTE drive, BYTE command, void *data);
uint32_t time_us_32(void);
bool tud_init(uint8_t port);
bool tud_deinit(uint8_t port);
void tud_msc_set_sense(uint8_t lun, uint8_t key, uint8_t code, uint8_t more);

bool usb_mass_start(void);
void usb_mass_poll(void);
