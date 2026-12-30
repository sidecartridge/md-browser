/* The firmware's usb_mass.c with a card that takes the data and then says that
 * it could not store it. As the real driver: that answer comes once, when the
 * open write is ended, and disk_ioctl(CTRL_SYNC) drops it. */
#include "usb_mass_copy.c"

static uint32_t now;
static bool writing, refuses;
static LBA_t next;

static int end_write(void) {
  bool failed = writing && refuses;
  writing = false;
  if (failed) refuses = false;
  return failed;
}
static block_dev_err_t card_sync(sd_card_t *card) { return end_write(); }
static sd_card_t card = {card_sync};
sd_card_t *sd_get_by_num(size_t num) { return &card; }

DRESULT disk_read(BYTE drive, BYTE *data, LBA_t sector, UINT count) {
  return end_write() ? RES_ERROR : RES_OK;
}
DRESULT disk_write(BYTE drive, const BYTE *data, LBA_t sector, UINT count) {
  if (writing && sector != next && end_write()) return RES_ERROR;
  writing = true;
  next = sector + count;
  return RES_OK;
}
DRESULT disk_ioctl(BYTE drive, BYTE command, void *data) {
  if (command == CTRL_SYNC) end_write();
  if (command == GET_SECTOR_COUNT) *(LBA_t *)data = 100000;
  return RES_OK;
}
uint32_t time_us_32(void) { return now; }
bool tud_init(uint8_t port) { return true; }
bool tud_deinit(uint8_t port) { return true; }
void tud_msc_set_sense(uint8_t lun, uint8_t key, uint8_t code, uint8_t more) {}

static uint32_t blocks;
static uint16_t size;
static uint8_t data[16384];
static void idle(void) { now += 300000; usb_mass_poll(); }
static void ask_size(void) { tud_msc_capacity_cb(0, &blocks, &size); }
static void read_other(void) { tud_msc_read10_cb(0, 9000, 0, data, sizeof(data)); }
static void nothing(void) {}
static bool sync_ok(void) {
  uint8_t command[16] = {USB_MASS_SCSI_SYNCHRONIZE_CACHE};
  return tud_msc_scsi_cb(0, command, data, 0) >= 0;
}
static bool eject_ok(void) { return tud_msc_start_stop_cb(0, 0, false, true); }
static bool write_ok(void) { return tud_msc_write10_cb(0, 7000, 0, data, 512) >= 0; }

int main(void) {
  struct { const char *name; void (*between)(void); bool (*last)(void); } cases[] = {
      {"sync", nothing, sync_ok},          {"eject", nothing, eject_ok},
      {"idle, sync", idle, sync_ok},       {"idle, write", idle, write_ok},
      {"size, eject", ask_size, eject_ok}, {"read, sync", read_other, sync_ok},
  };
  int wrong = 0;
  for (int bad = 0; bad < 2; bad++) {
    for (size_t k = 0; k < sizeof(cases) / sizeof(cases[0]); k++) {
      writing = refuses = false;
      usb_mass_start();
      tud_mount_cb();
      ask_size();
      tud_msc_write10_cb(0, 500, 0, data, sizeof(data));
      usb_mass_poll();
      refuses = bad;
      cases[k].between();
      if (cases[k].last() == bad) {
        printf("%s card, %s: the computer is told the opposite\n", bad ? "bad" : "good", cases[k].name);
        wrong++;
      }
    }
  }
  return wrong != 0;
}
