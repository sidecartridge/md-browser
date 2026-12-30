#!/usr/bin/env python3
"""The debug console of a board (UART, debug builds only), with the time of each line.

    tools/dev/console.py [SECONDS] [--port /dev/cu.usbmodemXXXX]    # until Ctrl-C without SECONDS

A debug build prints the Wi-Fi network and its password: here they show as <hidden>, also when they
come again in another line.
"""
import argparse
import glob
import os
import re
import select
import sys
import termios
import time

# The lines of gconfig.c and network.c that name them
SECRETS = [re.compile(p) for p in (
    r"WIFI_(?:PASSWORD|SSID) \(\w+\): (.+)", r"The password is: (.+)", r"\bPassword: (.+)", r"\bSSID: (.+)",
    r"SSID=(.*), password=", r"password=(.*), auth=")]


class Console:
    def __init__(self):
        self.secrets = set()
        self.rest = None

    def lines(self, data):
        """The whole lines so far. What comes before the first line end is left out: half a line may
        be a password without its name."""
        if self.rest is None:
            if b"\n" not in data:
                return []
            data, self.rest = data.split(b"\n", 1)[1], b""
        *lines, self.rest = (self.rest + data).split(b"\n")
        return [self.clean(line.decode("latin1").rstrip()) for line in lines]

    def clean(self, line):
        for pattern in SECRETS:
            if (m := pattern.search(line)) and m[1].strip() and m[1].strip() != "<null>":
                self.secrets.add(m[1].strip())
        for secret in sorted(self.secrets, key=len, reverse=True):
            line = line.replace(secret, "<hidden>")
        return line


def open_port(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
    a = termios.tcgetattr(fd)
    a[0] = a[1] = a[3] = 0
    a[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
    a[4] = a[5] = termios.B115200
    termios.tcsetattr(fd, termios.TCSANOW, a)
    return fd


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("seconds", type=float, nargs="?", default=float("inf"))
    p.add_argument("--port")
    args = p.parse_args()
    ports = [args.port] if args.port else glob.glob("/dev/cu.usbmodem*") + glob.glob("/dev/ttyACM*")
    if len(ports) != 1:
        sys.exit("choose one with --port: " + " ".join(ports) if ports else "no serial port found: is the probe connected?")
    end, console, fd = time.time() + args.seconds, Console(), open_port(ports[0])
    while time.time() < end:
        if not select.select([fd], [], [], 0.3)[0]:
            continue
        for line in console.lines(os.read(fd, 4096)):
            print(f"{time.time():.2f} {line}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
