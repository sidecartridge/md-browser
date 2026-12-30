/* The firmware's cardguard.c with a card that gets stuck. As the real library:
 * a read of several sectors whose stop command the card never ends takes 2 s
 * and says that all is well, and from then on each use of the card takes 12 s
 * and fails, until init() after deinit(). */
#include <stdio.h>
#include <string.h>

#include "cardguard_copy.c"

enum { MS = 1000, SECTORS = 1000 };
static uint32_t now;
static bool stuck, dead, stick_at_stop, stick_in_write, refuses;
static uint8_t cid = 7;
static int inits, reads;
static sd_spi_if_t spi;
sd_timeouts_t sd_timeouts = {2000};
uint32_t time_us_32(void) { return now; }

static block_dev_err_t wait(uint32_t ms) { now += ms * MS; return SD_BLOCK_DEVICE_ERROR_NO_RESPONSE; }
static DSTATUS init(sd_card_t *c) {
  if (!(c->state.m_Status & STA_NOINIT)) return c->state.m_Status;
  inits++;
  now += (dead ? 1000 : 5) * MS;
  if (dead) return c->state.m_Status;
  stuck = false;
  memset(c->state.CID, cid, sizeof(c->state.CID));
  c->state.sectors = SECTORS;
  c->state.m_Status &= ~STA_NOINIT;
  return c->state.m_Status;
}
static void deinit(sd_card_t *c) { c->state.m_Status |= STA_NOINIT; }
static block_dev_err_t end_write(void) {
  if (!spi.state.ongoing_mlt_blk_wrt) return SD_BLOCK_DEVICE_ERROR_NONE;
  spi.state.ongoing_mlt_blk_wrt = false;
  if (refuses) { refuses = false; return SD_BLOCK_DEVICE_ERROR_WRITE; }
  return stuck ? wait(4000) : SD_BLOCK_DEVICE_ERROR_NONE;
}
static block_dev_err_t read_blocks(sd_card_t *c, uint8_t *b, uint32_t at, uint32_t n) {
  reads++;
  if (c->state.m_Status) return SD_BLOCK_DEVICE_ERROR_NO_INIT;
  if (end_write()) return SD_BLOCK_DEVICE_ERROR_NO_RESPONSE;
  if (stuck) return wait(12000);
  now += MS;
  *b = at;
  if (n > 1 && stick_at_stop) { stick_at_stop = false; stuck = true; now += 1999 * MS - MS; }
  return SD_BLOCK_DEVICE_ERROR_NONE;
}
static block_dev_err_t write_blocks(sd_card_t *c, const uint8_t *b, uint32_t at, uint32_t n) {
  if (c->state.m_Status) return SD_BLOCK_DEVICE_ERROR_NO_INIT;
  if ((n == 1 || spi.state.cont_sector_wrt != at) && end_write()) return SD_BLOCK_DEVICE_ERROR_NO_RESPONSE;
  if (stick_in_write) { stick_in_write = false; stuck = true; }
  if (stuck) { spi.state.ongoing_mlt_blk_wrt = false; wait(12000); return SD_BLOCK_DEVICE_ERROR_WRITE; }
  now += MS;
  spi.state.ongoing_mlt_blk_wrt = n > 1;
  spi.state.cont_sector_wrt = at + n;
  return SD_BLOCK_DEVICE_ERROR_NONE;
}
static block_dev_err_t sync(sd_card_t *c) { return end_write(); }
static uint32_t sectors(sd_card_t *c) { if (stuck) { wait(2000); return 0; } return c->state.sectors; }
static sd_card_t card;
sd_card_t *sd_get_by_num(size_t n) { return &card; }

static int wrong;
#define CHECK(what) do { if (!(what)) wrong += printf("line %d: %s\n", __LINE__, #what) > 0; } while (0)
static uint8_t b[8192];
static void start(void) {
  card = (sd_card_t){&spi, {STA_NOINIT}, init, deinit, write_blocks, read_blocks, sync, sectors};
  spi.state.ongoing_mlt_blk_wrt = false;
  stuck = dead = stick_at_stop = stick_in_write = refuses = known = failed = false;
  cid = 7;
  cardguard_install();
  cardguard_install();  // once is enough
  CHECK(card.init(&card) == 0);
  inits = reads = 0;
}
static bool ok(block_dev_err_t e) { return e == SD_BLOCK_DEVICE_ERROR_NONE; }

int main(void) {
  // A good card is left alone
  start();
  CHECK(ok(card.read_blocks(&card, b, 3, 8)) && b[0] == 3 && ok(card.write_blocks(&card, b, 3, 8)));
  CHECK(ok(card.write_blocks(&card, b, 11, 8)) && spi.state.ongoing_mlt_blk_wrt);  // the same write goes on
  CHECK(ok(card.sync(&card)) && card.get_num_sectors(&card) == SECTORS && inits == 0);

  // Stuck at the end of a read: the data is good, and the next use finds the card well
  start();
  stick_at_stop = true;
  CHECK(ok(card.read_blocks(&card, b, 3, 8)) && inits == 1 && reads == 1);
  uint32_t t = now;
  CHECK(ok(card.read_blocks(&card, b, 5, 1)) && b[0] == 5 && now - t < 10 * MS);

  // Found stuck by a read: asked again
  start();
  stuck = true;
  CHECK(ok(card.read_blocks(&card, b, 9, 1)) && b[0] == 9 && inits == 1);
  start();
  stuck = true;
  CHECK(card.get_num_sectors(&card) == SECTORS && inits == 1);

  // In a write: that write fails, and the next one goes well
  start();
  stick_in_write = true;
  CHECK(!ok(card.write_blocks(&card, b, 20, 8)) && inits == 1);
  CHECK(ok(card.write_blocks(&card, b, 20, 8)));

  // With a write open, whoever comes next is told that it is lost, once
  for (int who = 0; who < 5; who++) {
    start();
    CHECK(ok(card.write_blocks(&card, b, 20, 8)));
    stuck = true;
    CHECK(!ok(who == 0 ? card.read_blocks(&card, b, 9, 1) : who == 1 ? card.write_blocks(&card, b, 50, 8)
              : who == 2 ? card.write_blocks(&card, b, 28, 1) : who == 3 ? card.sync(&card) : card.get_num_sectors(&card) == 0));
    CHECK(inits == 1 && ok(card.read_blocks(&card, b, 9, 1)));
    // A card that refuses the write, and is not stuck: told too, and no restart
    start();
    CHECK(ok(card.write_blocks(&card, b, 20, 8)));
    refuses = true;
    CHECK(!ok(who == 0 ? card.read_blocks(&card, b, 9, 1) : who == 1 ? card.write_blocks(&card, b, 50, 8)
              : who == 2 ? card.write_blocks(&card, b, 28, 1) : who == 3 ? card.sync(&card) : card.get_num_sectors(&card) == 0));
    CHECK(inits == 0 && ok(card.read_blocks(&card, b, 9, 1)));
  }

  // A card that doesn't come back: errors at once, not 12 s each, and tried again later
  start();
  stuck = dead = true;
  CHECK(!ok(card.read_blocks(&card, b, 9, 1)));
  t = now;
  for (int i = 0; i < 100; i++) CHECK(!ok(card.read_blocks(&card, b, 9, 1)) && !ok(card.write_blocks(&card, b, 9, 1)));
  CHECK(now == t && inits == 1 && card.init(&card) != 0);
  now += 5000 * MS;
  dead = false;
  CHECK(ok(card.read_blocks(&card, b, 9, 1)) && b[0] == 9);

  // Another card in its place is not used; the first one is, when it is back
  start();
  stuck = true;
  cid = 8;
  CHECK(!ok(card.read_blocks(&card, b, 9, 1)));
  now += 5000 * MS;
  CHECK(!ok(card.write_blocks(&card, b, 9, 1)));
  now += 5000 * MS;
  cid = 7;
  CHECK(ok(card.write_blocks(&card, b, 9, 1)));
  return wrong != 0;
}
