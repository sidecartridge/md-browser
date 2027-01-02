/**
 * File: main.c
 * Author: Diego Parrilla Santamaría
 * Date: February 2025
 * Copyright: 2023-26 - GOODDATA LABS SL
 * Description: Main file for an app.
 */

#include "aconfig.h"
#include "constants.h"
#include "crash.h"
#include "debug.h"
#include "gconfig.h"
#include "mngr.h"
#include "reset.h"
#include "select.h"
#include "target_firmware.h"

// This is the main.c file for the app or microfirmware. It is the entry point
// for the application. It is the first file that is executed when the
// application is started. It is responsible for setting up the hardware and
// software environment for the application to run. It is also responsible for
// initializing the global configuration and application settings. If the
// settings are not initialized, it jumps to the booster app to initialize them.
// If the settings are initialized, it starts the application.
// A good practice is to keep the main.c file as simple as possible. It should
// not be necessary to modify this file when adding new features to the
// application. Instead, new features should be implemented in separate files
// and functions.
//
// The last line of the main function calls the emul_start function, which is
// the entry point for the application. This function is responsible for
// starting the application and running the main loop. This the function that
// should be modified when adding new features to the application.

int main() {
  // Set the clock frequency. Keep in mind that if you are managing remote
  // commands you should overclock the CPU to >=225MHz
  set_sys_clock_khz(RP2040_CLOCK_FREQ_KHZ, true);

  // Set the voltage. Be cautios with this. I don't think it's possible to
  // damage the hardware, but it's possible to make the hardware unstable.
  vreg_set_voltage(RP2040_VOLTAGE);

  // A note about outputting debug information through the UART. It's not
  // recommended to output debug information through the UART in a production
  // environment in the callback functions of the DMAs used to communicate with
  // the remote device. This is because the UART is not a real-time interface
  // and can introduce delays in the execution of the code. This can cause
  // problems when the code is time-sensitive.
#if defined(_DEBUG) && (_DEBUG != 0)
  // Initialize chosen serial port
  stdio_init_all();
  setvbuf(stdout, NULL, _IONBF,
          1);  // specify that the stream should be unbuffered

  // Only startup information to display
  // You should modify this to show the information you need
  DPRINTF("\n\nApp. %s (%s). %s mode.\n\n", RELEASE_VERSION, RELEASE_DATE,
          _DEBUG ? "DEBUG" : "RELEASE");

  // The fatfs-sdk hard fault handler captures crashes into noinit RAM and
  // resets the device. Print whatever the previous run left behind, so a
  // crash is diagnosable from the next boot's serial output.
  crash_handler_init();
  const crash_info_t *crashInfo = crash_handler_get_info();
  if (crashInfo != NULL) {
    char crashBuf[256];
    int next = 0;
    do {
      crashBuf[0] = '\0';
      next = dump_crash_info(crashInfo, next, crashBuf, sizeof(crashBuf));
      if (crashBuf[0] != '\0') {
        DPRINTF("PREVIOUS RUN: %s\n", crashBuf);
      }
    } while (next != 0);
  }

  // Show information about the frequency and voltage
  int currentClockFrequencyKhz = RP2040_CLOCK_FREQ_KHZ;
  const char *currentVoltage = VOLTAGE_VALUES[RP2040_VOLTAGE];
  DPRINTF("Clock frequency: %i KHz\n", currentClockFrequencyKhz);
  DPRINTF("Voltage: %s\n", currentVoltage);
  DPRINTF("PICO_FLASH_SIZE_BYTES: %i\n", PICO_FLASH_SIZE_BYTES);

  // Show information about the flash memory layout
  unsigned int flashLength = (unsigned int)(uintptr_t)&_booster_app_flash_start -
                             (unsigned int)(uintptr_t)&__flash_binary_start;
  unsigned int boosterFlashLength = (unsigned int)(uintptr_t)&_config_flash_start -
                                    (unsigned int)(uintptr_t)&_booster_app_flash_start;
  unsigned int configFlashLength = (unsigned int)(uintptr_t)&_global_lookup_flash_start -
                                   (unsigned int)(uintptr_t)&_config_flash_start;
  unsigned int globalLookupFlashLength = FLASH_SECTOR_SIZE;
  unsigned int globalConfigFlashLength = FLASH_SECTOR_SIZE;
  unsigned int romInRamLength = ROM_SIZE_BYTES * ROM_BANKS;
  unsigned int romTempLength = ROM_SIZE_BYTES * ROM_BANKS;

  DPRINTF("Flash start: 0x%X, length: %u bytes\n",
          (unsigned int)(uintptr_t)&__flash_binary_start, flashLength);
  DPRINTF("ROM Temp start: 0x%X, length: %u bytes\n",
          (unsigned int)(uintptr_t)&_rom_temp_start, romTempLength);
  DPRINTF("Booster Flash start: 0x%X, length: %u bytes\n",
          (unsigned int)(uintptr_t)&_booster_app_flash_start, boosterFlashLength);
  DPRINTF("Config Flash start: 0x%X, length: %u bytes\n",
          (unsigned int)(uintptr_t)&_config_flash_start, configFlashLength);
  DPRINTF("Global Lookup Flash start: 0x%X, length: %u bytes\n",
          (unsigned int)(uintptr_t)&_global_lookup_flash_start, globalLookupFlashLength);
  DPRINTF("Global Config Flash start: 0x%X, length: %u bytes\n",
          (unsigned int)(uintptr_t)&_global_config_flash_start, globalConfigFlashLength);
  DPRINTF("ROM in RAM start: 0x%X, length: %u bytes\n",
          (unsigned int)(uintptr_t)&__rom_in_ram_start__, romInRamLength);

#endif

  // SELECT held at power-on: straight to Booster, before any setting is read,
  // so this way out works whatever is wrong with the app or its settings.
  // Read a few times, so that noise on the pin doesn't count as a press.
  select_configure();
  sleep_ms(1);  // For the pull-down
  int selectReads = 0;
  while ((selectReads < 4) && select_detectPush()) {
    selectReads++;
    sleep_ms(SELECT_LOOP_DELAY);
  }
  if (selectReads == 4) {
    DPRINTF("SELECT held at power-on. Jump to Booster application\n");
    reset_jump_to_booster();
  }

  // Load the global configuration parameters
  int err = gconfig_init(CURRENT_APP_UUID_KEY);
  // If the global settings are not intialized, jump to the booster app to
  // initialize them
  if (err < 0) {
    DPRINTF("Settings not initialized. Jump to Booster application\n");
    reset_jump_to_booster();
  }

  // If we are here, it means the app uuid key is correct. So we can read or
  // initialize the app settings
  err = aconfig_init(CURRENT_APP_UUID_KEY);
  switch (err) {
    case ACONFIG_SUCCESS:
      DPRINTF("App settings found and already initialized\n");
      break;
    case ACONFIG_APPKEYLOOKUP_ERROR:
      // The app key is not found in the lookup table. Go to booster.
      DPRINTF("App key not found in the lookup table. Go to BOOSTER.\n");
      reset_jump_to_booster();
      // We should never reach this point
      break;
    case ACONFIG_INIT_ERROR:
      // No settings found. First time the app is executed? Then initialize the
      // settings
      DPRINTF("App settings not initialized. Initialize them first\n");
      err = settings_save(aconfig_getContext(), true);
      if (err < 0) {
        // Something went wrong saving the settings. Go to booster.
        DPRINTF("Error saving settings. Go to BOOSTER.\n");
        reset_jump_to_booster();
        // We should never reach this point
      }
      // Show the settings
      settings_print(aconfig_getContext(), NULL);
      break;
  }

  // As a rule of thumb, the remote device (the computer) driver code must
  // be copied to the RAM of the host device where the emulation will take
  // place.
  // The code is stored as an array in the target_firmware.h file
  //
  // Copy the terminal firmware to RAM
  COPY_FIRMWARE_TO_RAM((uint16_t *)target_firmware, target_firmware_length * 2);
  // Only on the device: EmuMD doesn't copy by DMA
  DPRINTF("The Atari program in RAM is %s\n",
          memcmp(&__rom_in_ram_start__, target_firmware,
                 target_firmware_length * 2) == 0
              ? "right"
              : "NOT the one in flash");

  // Initialize the terminal emulator PIO programs
  // The communication between the remote (target) computer and the RP2040
  // is done using a command protocol over the cartridge bus
  // term_dma_irq_handler_lookup is the implementation of the terminal
  // emulator using the command protocol. Hence, if you want to implement
  // your own app or microfirmware, you should implement your own command
  // handler using this protocol.
  init_romemul(NULL, mngr_dma_irq_handler_lookup, false);

  // Start the application
  mngr_init();
  mngr_loop();
}
