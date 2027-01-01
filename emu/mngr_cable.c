/* File: mngr_cable.c
 * Description: the firmware's own mngr.c, whose look at the USB cable goes to
 * standins.c. EmuMD's own function, always "no cable", keeps its name.
 * And its handler of the ST's commands, which reads DMA channel 2: EmuMD says
 * what the ST read in a channel of its own.
 */
#include "cyw43.h"
int emu_gpio_get(cyw43_t *self, int gpio, bool *val);
#define cyw43_gpio_get emu_gpio_get
#define mngr_dma_irq_handler_lookup handle_lookup
#include "../rp/src/mngr.c"
#undef mngr_dma_irq_handler_lookup

int romemul_getLookupDataRomDmaChannel(void);

void mngr_dma_irq_handler_lookup(void) {
  dma_hw->ch[2].al3_read_addr_trig =
      dma_hw->ch[romemul_getLookupDataRomDmaChannel()].al3_read_addr_trig;
  handle_lookup();
}
