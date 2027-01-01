#!/usr/bin/env python3
"""The firmware running in EmuMD's Hatari, for scripts and for hands.

    tools/dev/emu.py [--port 8080] [--sd DIR]     run it until Ctrl-C

    from emu import Device
    with Device() as dev:             # built, booted, on Wi-Fi, card in dev.sd
        dev.get("ls.cgi", folder="/")

Each Device has a folder of its own under tools/dev/logs/emu/ with the
microSD card (sd/), the flash and log.txt. The emulated device reaches this
computer at 10.0.2.2. Build first with tools/dev/mdfw.sh build.
"""
import argparse
import itertools
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

DEV = Path(__file__).resolve().parent
ROOT = DEV.parent.parent
sys.path.insert(0, str(DEV))
import md_settings  # noqa: E402

FIRMWARE = ROOT / "build" / "md-browser.mdfw"
RUNS = Path(os.environ.get("EMU_RUNS") or DEV / "logs" / "emu")
TOS = ROOT / "emu" / "tos"
# Hatari's machine, its TOS, the options it needs, and for a Falcon the video
# mode it starts in: 640x480 and 640x400, both in 16 colours
MACHINES = {
    "st": ("st", "tos104uk.img", [], None),
    "st-mono": ("st", "tos104uk.img", ["--monitor", "mono"], None),
    "megaste": ("megaste", "tos206uk.img", [], None),
    "tt": ("tt", "tos306uk.img", ["--memsize", "4", "--addr24", "off"], None),
    "tt-mono": ("tt", "tos306uk.img", ["--memsize", "4", "--addr24", "off", "--monitor", "mono"], None),
    "falcon-vga": ("falcon", "tos404.img", ["--memsize", "4", "--monitor", "vga", "--dsp", "dummy"], 0x001A),
    "falcon-rgb": ("falcon", "tos404.img", ["--memsize", "14", "--monitor", "rgb", "--dsp", "dummy"], 0x012A),
}
HOST_SEEN_BY_DEVICE = "10.0.2.2"
_count = itertools.count()


def hatari():
    """The Hatari that mdfw would run: EMUMD_CACHE's, or this project's."""
    cache = Path(os.environ.get("EMUMD_CACHE") or DEV / "builds" / "emumd-cache")
    src = cache / "hatari-fork" / "build" / "src"
    for path in (src / "Hatari.app/Contents/MacOS/Hatari", src / "hatari"):
        if path.is_file():
            return path
    sys.exit("emu.py: no EmuMD Hatari: run tools/dev/build_hatari_fork.sh")


LIMITED = """import os, resource, signal, sys
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (int(sys.argv[1]),) * 2)
os.execv(sys.argv[2], sys.argv[2:])"""


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def nvram(mode):
    """A Falcon's settings memory, as Hatari keeps it: English, and the video mode."""
    data = bytearray(50)
    data[8:17] = bytes((17, 46, 32, 1, 255, 0, mode >> 8, mode & 0xFF, 135))
    total = sum(data[:48]) & 0xFF
    data[48:] = bytes((~total & 0xFF, total))
    return bytes(data)


def bmp_rows(data):
    start, width, height = (int.from_bytes(data[at:at + 4], "little") for at in (10, 18, 22))
    size = int.from_bytes(data[28:30], "little") // 8
    line = (width * size + 3) // 4 * 4
    zoom = width // 320
    return ["".join("#" if data[start + (height - 1 - y * zoom) * line + x * zoom * size] < 128 else "."
                    for x in range(320)) for y in range(height // zoom)]


class Device:
    def __init__(self, port=0, sd=None, settings=None, name="run", flash=None, firmware=FIRMWARE,
                 file_limit=None, machine="st", fast_boot=True, at_start=()):
        self.port = port or free_port()
        self.settings = settings or {}
        self.flash = flash          # a flash image to start from, instead of a blank one
        self.firmware = firmware
        self.machine = machine      # a name of MACHINES
        self.fast_boot = fast_boot  # False: TOS tests the memory, as after a power on
        self.at_start = at_start    # debugger commands for when the ST starts the cartridge's code
        self.file_limit = file_limit  # bytes: writing more to one file fails, as on a full card
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.dir = RUNS / f"{stamp}-{os.getpid()}-{next(_count)}-{name}"
        self.sd = Path(sd).resolve() if sd else self.dir / "sd"
        self.url = f"http://127.0.0.1:{self.port}"
        self.proc = None
        self.guards = []

    def _hatari(self, flash, *extra, machine="st"):
        kind, tos, options, mode = MACHINES[machine]
        for path in (self.firmware, TOS / tos):
            if not path.exists():
                sys.exit(f"emu.py: no {path.relative_to(ROOT)} (see emu/README.md)")
        # A home of its own: Hatari reads and writes its settings memory there
        for folder in (".config/hatari", "Library/Application Support/Hatari"):
            home = self.dir / "home" / folder
            home.mkdir(parents=True, exist_ok=True)
            if mode is not None:
                (home / "hatari.nvram").write_bytes(nvram(mode))
        env = dict(os.environ, HOME=str(self.dir / "home"), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
        env.pop("XDG_CONFIG_HOME", None)
        # Hatari itself, not mdfw run: it ignores SIGTERM, and a leftover would
        # keep the port and answer the next test with the old firmware.
        with open(self.dir / "log.txt", "a") as log:
            limit = [sys.executable, "-c", LIMITED, str(self.file_limit)] if self.file_limit else []
            proc = subprocess.Popen(
                [*limit, str(hatari()), "--configfile", os.devnull, "--tos", str(TOS / tos), "--machine", kind, *options,
                 "--harddrive", "none", "--md-sd", str(self.sd), "--md-option", f"flash={flash}",
                 "--cmd-fifo", "commands", "--screenshot-dir", ".", "--screenshot-format", "bmp",
                 "--borders", "off", "--statusbar", "off", "--crop", "on",
                 "--md-verbose", "on", "--sound", "off", "--fast-boot", "on" if self.fast_boot else "off", "--fast-forward", "on",
                 *extra, "--md-firmware", str(self.firmware)],
                stdout=log, stderr=subprocess.STDOUT, cwd=self.dir, env=env)
        # If this script is killed, its end of the pipe closes and the shell
        # takes Hatari down with it.
        self.guards.append(subprocess.Popen(["/bin/sh", "-c", 'read _; kill -9 "$1" 2>/dev/null', "guard", str(proc.pid)],
                                            stdin=subprocess.PIPE, start_new_session=True))
        return proc

    def start(self):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", self.port)) == 0:
                sys.exit(f"emu.py: port {self.port} is taken")
        self.sd.mkdir(parents=True, exist_ok=True)
        self.dir.mkdir(parents=True, exist_ok=True)
        # A blank flash gets the Booster's set-up on its first boot, with Wi-Fi
        # off (WIFI_MODE 0): boot once, turn it on, boot again. The first is
        # always an ST, the fastest: the flash doesn't know the machine.
        seed, flash = self.dir / "seed.bin", self.dir / "flash.bin"
        if self.flash:
            shutil.copyfile(self.flash, seed)
        else:
            first = self._hatari(seed, "--run-vbls", "150")
            try:
                first.wait(30)
            finally:
                first.kill()
                first.wait()
        image = md_settings.set_values(seed.read_bytes(), {"WIFI_MODE": "1"}, md_settings.GLOBAL)
        flash.write_bytes(md_settings.set_values(image, self.settings) if self.settings else image)
        seed.unlink()
        extra = []
        if self.at_start:
            (self.dir / "start.ini").write_text("\n".join(self.at_start) + "\n")
            (self.dir / "points.ini").write_text("b pc & $ffff00 = $fa0000 :once :trace :file start.ini\n")
            extra = ["--parse", "points.ini"]
        self.proc = self._hatari(flash, *extra, "--md-option", f"wifi_forward=tcp:{self.port}:80",
                                 "--run-vbls", "100000000", machine=self.machine)
        end = time.monotonic() + 60  # a busy computer takes its time
        while True:
            try:
                self.get("download_status.cgi", timeout=2)
                return self
            except OSError as err:
                if self.proc.poll() is not None or time.monotonic() > end:
                    self.stop()
                    raise RuntimeError(f"the device did not answer: {err}; see {self.dir}/log.txt")
                time.sleep(0.1)

    def stop(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            self.proc = None
        for guard in self.guards:
            guard.kill()  # first, so it can't reach a process id used again
            guard.stdin.close()
            guard.wait()
        self.guards = []

    __enter__ = start

    def __exit__(self, *_):
        self.stop()

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def log(self):
        return (self.dir / "log.txt").read_text(errors="replace")

    def raw(self, page, data=None, timeout=10, **query):
        """The bytes a page or web call answers with. Raises when the firmware crashed."""
        url = f"{self.url}/{page}" + ("?" + urllib.parse.urlencode(query) if query else "")
        try:
            with urllib.request.urlopen(url, data=data, timeout=timeout) as answer:
                return answer.read()
        except OSError:
            if self.proc.poll() is not None:
                raise RuntimeError(f"the firmware stopped; see {self.dir}/log.txt") from None
            raise

    def get(self, page, timeout=10, **query):
        return json.loads(self.raw(page, timeout=timeout, **query))

    def _command(self, text):
        with open(self.dir / "commands", "w") as fifo:
            fifo.write(text + "\n")

    def press(self, scancode):
        """A key of the ST's keyboard, held for a moment."""
        self._command(f"hatari-event keydown {scancode:#04x}")
        time.sleep(0.3)
        self._command(f"hatari-event keyup {scancode:#04x}")

    def debugger(self, command):
        """What Hatari's debugger answers to a command, such as "m $44c-$44d"."""
        start = len(self.log())
        self._command(f"hatari-debug {command}")
        end = time.monotonic() + 10
        text = ""
        while time.monotonic() < end:
            time.sleep(0.1)
            before, text = text, self.log()[start:]
            if text == before and text.count("\n") > 1:  # the command itself, and its answer
                return text
        raise TimeoutError(f"no answer to {command}: {text}")

    def screen(self):
        """The ST's screen: strings of 320 characters, '#' where it is black.
        200 of them, or 240 in the modes of a TT or a Falcon with 480 lines."""
        old = set(self.dir.glob("*.bmp"))
        self._command("hatari-shortcut screenshot")
        end = time.monotonic() + 10
        while time.monotonic() < end:
            for path in set(self.dir.glob("*.bmp")) - old:
                data = path.read_bytes()
                # Its size is the last thing that Hatari writes, 0 until then
                if len(data) > 54 and len(data) == int.from_bytes(data[2:6], "little"):
                    return bmp_rows(data)
            time.sleep(0.1)
        raise TimeoutError("no picture of the screen")

    def wait_download(self, limit=30):
        """Poll download_status.cgi as the pages do; the last answer."""
        end = time.monotonic() + limit
        while True:
            status = self.get("download_status.cgi")
            if status.get("error") or status["status"] in ("idle", "completed", "failed"):
                return status
            if time.monotonic() > end:
                raise TimeoutError(f"download still {status['status']} after {limit} s")
            time.sleep(0.1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--sd", help="folder standing in for the microSD card (default: a new one)")
    ap.add_argument("--machine", choices=MACHINES, default="st")
    ap.add_argument("--cold", action="store_true", help="with TOS's memory test, as after a power on; "
                    "Hatari skips it with more than 4 MB")
    ap.add_argument("settings", nargs="*", metavar="KEY=VALUE", help="the app's settings to change")
    args = ap.parse_args()
    changes = dict(s.split("=", 1) for s in args.settings)
    with Device(port=args.port, sd=args.sd, settings=changes, machine=args.machine,
                fast_boot=not args.cold) as dev:
        print(f"{dev.url}\ncard: {dev.sd}\nlog:  {dev.dir}/log.txt\nCtrl-C stops it", flush=True)
        # Until Ctrl-C, or until whoever started this is gone
        parent = os.getppid()
        try:
            while dev.alive() and os.getppid() == parent:
                time.sleep(0.3)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
