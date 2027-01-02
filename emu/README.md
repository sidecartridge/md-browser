# The firmware on this computer (EmuMD)

[EmuMD](https://github.com/neilrackett/emumd), by [Neil Rackett](https://neilrackett.com/atarist),
builds this firmware's own C code for the computer you
work on and runs it in a fork of Hatari, with an emulated Multi-device on the cartridge port. The web
pages, the web calls, the microSD card (a folder) and downloads all work; no board is needed.

```sh
git submodule update --init emu/emumd pico-sdk pico-extras fatfs-sdk
git -C pico-sdk submodule update --init lib/lwip lib/mbedtls
tools/dev/build_hatari_fork.sh            # once, some minutes: CMake, SDL2, a C compiler
mkdir -p emu/tos                          # your own TOS images, or links to them:
#   tos104uk.img (ST), tos206uk.img (Mega STE), tos306uk.img (TT), tos404.img (Falcon)

tools/dev/mdfw.sh build                   # build/md-browser.mdfw
tools/dev/emu.py                          # http://127.0.0.1:8080 until Ctrl-C
tools/dev/mdfw.sh run                     # a window, with the ST and the QR screen
tools/dev/check.sh                        # every automatic check, about four minutes
```

`emu.py` uses `tools/dev/logs/emu/<run>/` for its card, flash and `log.txt` (the debug console);
`--sd DIR` chooses the card, and `KEY=VALUE` changes one of the app's settings. The scripts need
Python 3.8 or later, and the page tests Node 22 and Chrome.

`test_machines.py` runs the app on an ST, a Mega STE, a TT and a Falcon too (`Device(machine=...)`; `emu.py --machine tt`).
It can't show what the 68030's caches do to a real cartridge.

## Content

- `tools/dev/make_content.py` writes a made-up storage to `build/content`. The tests use it.
- `tools/dev/fetch_content.py` copies some real files, and the pages' CDN files, to `emu/content/`.
  Never commit them.
- `tools/dev/content_server.py --root build/content --port 9000` serves either. It can be slow or fail
  in chosen ways. The emulated device reaches this computer at `10.0.2.2`.

## What is different from the device

| Here | Why |
| --- | --- |
| The card is a folder, through EmuMD's own FatFs calls | Names, sizes and folders behave the same, but `f_stat("/")`, an error on the card, is fine here. The hidden mark, FAT's rules for names, a full card and card errors do not show. |
| No USB drive: `shim/usb_mass.h`, `standins.c`; `usb_mass.c` and `usb_descriptors.c` are not built | EmuMD has no USB, and TinyUSB drives the RP2040's registers. |
| `mngr_cable.c` builds `mngr.c` with the USB cable's pin read in `standins.c` | A file `usb-cable` in the run's folder is the cable, to see what the ST's screen says. |
| `mngr_cable.c` also copies what the ST reads from EmuMD's DMA channel 3 to channel 2 | `mngr.c` reads channel 2. Without it no command of the ST, such as ESC, arrives. |
| `shim/crash.h` always says there was no crash | fatfs-sdk's version is an ARM fault handler. A crash here stops Hatari. |
| `shim/malloc.h` reports zeros, `standins.c` has `__StackLimit` | Free memory means nothing here: **an out-of-memory fault never shows**. |
| `prefix.h` comes ahead of every file | It puts EmuMD's `reset.h` and the shims before the firmware's own headers of the same name. |
| `COPY_FIRMWARE_TO_RAM` uses `memcpy` (`memfunc.h`) | The original drives the RP2040's DMA registers. |
| Pointer casts that lose bits are errors (`mdfw.ini`, `cflags`) | This computer's addresses have 64 bits. |
| HTTPS uses the SDK's `altcp_tls_mbedtls.c` with the SDK's mbedTLS | lwIP's own copy does not have the SDK's changes, which the device build uses. |

Speed, free memory, radio, USB and the bus timing are only true on the device.
`tools/dev/flash.sh debug` builds, flashes and starts a board through the Debug Probe, `tools/dev/console.py`
shows its debug console, and `tools/dev/swd.py` restarts it or reads its memory.
