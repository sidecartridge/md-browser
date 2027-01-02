# Changelog

## v3.0.1 (2027-01-02)

The start screen and its QR code are now clear on a TT and a Falcon, and the desktop then looks as it always does.
If the app ever fails to start, hold SELECT for two seconds while you switch on to go straight to Booster.

### New features
- Hold SELECT while you switch on to go straight to Booster, even if the app does not start.

### Fixes
- The screen with the QR code can be read on a TT and a Falcon, also on a TT's large mono monitor. Before, it was several squashed copies. The computer's own screen mode, and a keyboard setting of TOS that the app changes, come back when you go on to the desktop. Based on Neil Rackett's work for the Booster.
- A Mega STE with a TOS patched to start at 16 MHz, or with the cache on, has them again when you go on to the desktop. Nothing changes with Atari's own TOS, which starts at 8 MHz without the cache.
- On a TT, the internal speaker is off while the app's screen is shown, and comes back as it was.
- Going back to Booster no longer risks a freeze when the network sends something at that moment.

---

## v3.0.0 (2026-12-30) - A new Floppy DB

The Floppy DB is now a list of games instead of a list of disks. It reads the same collection as the Games Console: more than 2,700 games, tested on an ST and an STE, nearly all with pictures.

### New features
- Browse the games by letter, with a picture of each, or search them by title, publisher or disk ("Automation 453").
- Choose a crew (Automation, D-Bug, Medway Boys...) or homebrew to see only its games, by collection number, by letter or in a search. It replaces the crews' tags of earlier versions.
- Open a game to see its screens, its crew and collection number, its description when it has one, whether it works on an ST and an STE, how to start it from the crackers' menu, its disks, and the other games on them.
- Download all the disks of a game at once, into the folder you choose, while you look at other games.
- **New** lists the latest homebrew.
- **Contribute** opens a window that says how to send your own disk: with a form on GitHub, or by email.

### Changes
- **The list has changed.** The disks are no longer the old database's. About 240 of its 1,421 disks are not in the new collection, nearly all because their games are on another disk that works better. The disks you have on your card stay as they are.
- Disks are saved as `.st.rw`, so that games can save on them in the Drives Emulator.
- A file that is already on the card is never replaced without asking in the Floppy DB, because it may hold your saved games.
- Replacing a file, by upload or download, needs room on the card for the old and the new one until it ends.

### Fixes
- A download that fails no longer deletes or damages a file with the same name on the card, and a download cut half way is no longer reported as complete.
- An upload that fails or is cancelled no longer costs you the file with the same name on the card, and a cancelled one leaves no half file. Cancel now ends the file being uploaded, not the first of the list.
- When the microSD card stops answering, the app starts it again by itself. Before, the pages and the USB drive stopped until a restart.
- A folder that can't be read says so, instead of looking empty.
- The USB drive no longer disconnects when the Wi-Fi is busy.
- The USB drive comes back when the cable is unplugged and plugged in again. Before, it needed a restart.
- After a computer changes the card over USB, and you eject it or unplug the cable, the pages read it again. Before, on a card with few files in its root folder, they could write the old folder back over the new one, and lose the computer's files.
- The Wi-Fi power setting now works. Before, power saving was always on, and the first answer after a quiet moment could take 1 to 3 seconds.
- The pages open faster: the browser waited about two seconds for files it already had.
- A pause of more than two seconds in the Wi-Fi no longer ends an upload: the Multi-device now waits up to 20 seconds.
- On the ST's screen, the USB message no longer covers the top of the address.
- Blank images and conversions between `.MSA` and `.ST` work in the root folder of the card too.
- The windows that ask for a folder list the folders by name, as the File Manager does.
- File names that are too long are refused, instead of being cut to a name that another file may have.
- A download no longer stops half way for lack of memory when the Wi-Fi loses a packet.
- A failed download says why.
- Every disk of the Floppy DB is checked after it arrives, and is only saved if it is right.
- HTTPS downloads work with more sites, GitHub's release files among them.
- The details window of the File Manager no longer causes errors in the browser's console.
- Fixed writes and reads outside the app's own memory when it starts and when it saves its settings.

---

## v2.1.1 (2026-07-30) - Upload stability fix

This patch release fixes a serious regression introduced in v2.1.0: uploading several files in one go stopped the device after roughly 2 MB, and only a board reset brought it back. Uploads are also noticeably faster.

### Changes
- Uploads to the microSD card are about 40% faster (measured 99 KB/s to 136 KB/s on a 2 MB file), by sending larger chunks and so spending far less time on per-chunk network overhead.

### Fixes
- Uploading a large batch of files to the microSD card no longer halts the device after about 2 MB. Every upload chunk left a finished network connection parked for two minutes, so after a few hundred chunks they used up all the free memory. Uploads now complete at any size without needing a reset.
- The device now copes with running low on memory instead of stopping dead: it frees what it can and carries on, where previously a single failed allocation halted the board.
- A failed upload chunk is now reported instead of being silently ignored: previously a write error part-way through an upload was skipped over, leaving an incomplete file on the card presented as a successful upload.
- Fixed a memory and directory-handle leak when a folder listing was too large to fit in the response buffer.

---

## v2.1.0 (2026-07-18) - Downloads, archives & disk tools

This release makes downloading behave like a real web browser — following redirects, supporting HTTPS, and naming files correctly — and adds new disk tools to the File Manager: extract `.zip` archives, convert `.STX` (Pasti) images to `.st`, and a paste-to-download shortcut.

### New features
- Extract `.zip` archives from the File Manager: pick a `.zip`, choose **Extract**, and its contents are unpacked into the current folder with a live progress display.
- Convert `.STX` (Pasti) disk images to `.st` (**experimental**). Before converting, a colour-coded preflight tells you what to expect — **LOSSLESS** (a perfect copy), **ACCEPTABLE** (all data kept, only copy-protection metadata lost), or **CAREFUL** (some sectors can't be recovered) — so you decide with the outcome known.
- HTTPS downloads: the File & Download Manager can now download from `https://` URLs, not just `http://`.
- Download links that redirect (301/302/303/307/308) are now followed automatically, including `http`-to-`https` redirects.
- Paste a link: copy an `http`/`https` URL and paste it anywhere in the File Manager to open **Upload from URL** already filled in — just click Start Download.
- Browse A–Z: browse the Floppy Database by first letter or number (plus a **New** group for recent arrivals) and download straight to the microSD card, alongside the existing Search by title.

### Changes
- Downloaded files are named the way a browser would name them (using the server's `Content-Disposition` header, otherwise the final URL after redirects).
- Download URLs may now include an explicit port (e.g. `http://host:8080/file`).
- After a download finishes, the file list refreshes on its own — the new file appears without reloading the page.
- Clearer, consistent action icons throughout the File Manager.
- The web UI now shows the SidecarTridge app icon in the browser tab.

### Fixes
- With no microSD card inserted, the app now starts and shows a clear on-screen message ("No microSD card — insert one and power off/on") instead of failing to start.
- Creating a blank ST image no longer forces the volume name to include an extension — any label of up to 11 characters now works (`GAMES`, `MYGAMES2024`, `DISK.001`).
- A failed or redirected download no longer saves the error page or redirect stub to the microSD as if it were the file; failures now show a clear message.
- Fixed a memory leak when importing files into a floppy image, memory leaks on failed downloads, and an incorrect total-size reading on large microSD cards.
- Hardened the build and release pipeline so a failed build can no longer be published, and release artifacts are built in the intended mode.

---

## v2.0.0 (2026-03-26) - Major release

This release turns md-browser into a much more capable disk manager, with full Atari ST image workflows, a redesigned Floppy DB experience, and a stronger runtime for the RP2040.

### Changes
- Full restyle of the Floppy DB page and shared browser/file manager header navigation.
- Added flash usage reporting and web asset minification to the RP build.
- Reduced ROM emulation RAM usage to 64KB to recover memory for new features.

### New features
- Create blank Atari ST disk images in 360KB (DS), 720KB (DD), 1.44MB (HD), and 2.88MB (ED) formats.
- Support both `.st` and `.st.rw` image creation modes.
- Convert floppy images between `.MSA` and `.ST`.
- Copy and move files and folders on the microSD card with progress reporting.
- Browse FAT filesystems inside `.ST` and `.st.rw` images directly from the web file manager.
- Copy files and folders from ST images to the microSD card.
- Import files and folders from the microSD card into writable `.st.rw` images, with automatic Microsoft-style 8.3 name conversion when needed.
- Rename and delete files and folders inside writable `.st.rw` images.
- Return to Booster directly from the browser and file manager menus.
- Replaced the old download page with an in-page download polling flow.

### Fixes
- Fixed folder listing failures caused by JSON payload truncation on large directories.
- Reduced stack and memory pressure across HTTP, copy/move, floppy conversion, and image import/export paths.
- Improved select button handling and core 1 stability.
- Adopted newer Booster network stack improvements, including safer runtime reset, cleaner STA reconnect handling, better DNS parsing, and improved mDNS lifecycle management.
- Replaced remaining native browser dialogs with modal-based UI flows for a more consistent experience.

---

## v1.1.0 (2025-12-17) - Stable release

This is the first stable release of the File and Download manager app. It includes several new features and bug fixes based on feedback from the beta release.

### Changes
- Bump pico SDK and pico extras to version 2.2.0.
- 'What is new' enabled by default.

### New features
- New mDNS support for easier device discovery on local networks. The user can open it with "http://sidecart.local" in their web browser.
- Link to the 'Contribute' floppy disk tutorial.
- Added AGENTS.md for agentic development.

### Fixes
- Fixed buffer overflow when copying the firmware to the ROM in RAM area.
- Optimized memory usage in network stack.
- Fixed renaming failure

---

## v1.0.0beta (2025-07-28) - Beta release

This is a beta release. It's ready for public testing, but may still contain bugs and issues. Please report any problems you encounter.

### Changes
- First public beta release of the File and Download manager app.

### New features
- First public beta release of the File and Download manager app.

### Fixes
- First public beta release of the File and Download manager app.

Note: This release does not include:
- Support for HTTPS connections.

---
