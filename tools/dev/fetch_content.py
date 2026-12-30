#!/usr/bin/env python3
"""Copy a few real files of the public storage into emu/content/, for the bench.

    tools/dev/fetch_content.py            the catalogue, every index, and all
                                          the files of a few chosen games
    tools/dev/fetch_content.py --cdn      only the files the pages load from
                                          public CDNs (emu/content/cdn/), for
                                          the browser tests

Both fetch the CDN files, so the browser tests work without internet. emu/content/ is gitignored: these are
real games, never commit them. Run it again to follow a new publication.
"""
import struct
import sys
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "http://ataristdb.sidecartridge.com/"
OUT = Path(__file__).resolve().parents[2] / "emu" / "content"
LETTERS = "0ABCDEFGHIJKLMNOPQRSTUVWXYZ"
CDN = {
    "cdn.jsdelivr.net/npm/purecss@3.0.0/build/pure-min.css": "pure-min.css",
    "cdn.jsdelivr.net/npm/purecss@3.0.0/build/grids-responsive-min.css": "grids-responsive-min.css",
    "cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0-beta3/css/all.min.css": "all.min.css",
    "cdnjs.cloudflare.com/ajax/libs/font-awesome/6.0.0-beta3/webfonts/fa-solid-900.woff2": "fa-solid-900.woff2",
    "cdn.jsdelivr.net/npm/alpinejs@3.14.8/dist/cdn.min.js": "alpine.min.js",
}


def fetch(url):
    # The host refuses Python's own User-Agent.
    request = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return answer.read()


def fetch_cdn():
    (OUT / "cdn").mkdir(parents=True, exist_ok=True)
    for url, name in CDN.items():
        (OUT / "cdn" / name).write_bytes(fetch("https://" + url))


def main():
    fetch_cdn()
    if "--cdn" in sys.argv[1:]:
        return

    def console(path, check=None):
        data = fetch(BASE + "v2/console/" + path)
        if check is not None and zlib.crc32(data) != check:
            sys.exit(f"{path}: not the published CRC-32")
        file = OUT / "v2" / "console" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return data

    catalog = console("CATALOG.BIN")
    serial = struct.unpack_from("<I", catalog, 8)[0]
    checks = [struct.unpack_from("<I", catalog, 24 + 12 * i)[0] for i in range(27)]
    with ThreadPoolExecutor(6) as pool:
        indexes = list(pool.map(lambda a: console(f"INDEX/{a[0]}.IDX", a[1]), zip(LETTERS, checks)))
        # The first games of letter A, and the first set found of each size.
        records = [idx[o:o + 128] for idx in indexes for o in range(16, len(idx), 128)]
        chosen = [idx for idx in (indexes[1][16 + 128 * i:144 + 128 * i] for i in range(24))]
        sizes = {}
        for r in records:
            sizes.setdefault(r[90], r)
        jobs = {}
        for r in chosen + list(sizes.values()):
            gid, sid, flags = *struct.unpack_from("<I", r), struct.unpack_from("<I", r, 100)[0], r[91]
            pic, ply, _, txt = struct.unpack_from("<IIII", r, 104)
            for bit, ext, check in ((8, "PIC", pic), (16, "PLY", ply), (192, "TXT", txt)):
                if flags & bit:
                    jobs[f"GAME/{gid >> 24:02X}/{gid:08X}.{ext}"] = check
        for r in list(sizes.values()) + chosen[:2]:
            sid, check = struct.unpack_from("<I", r, 100)[0], struct.unpack_from("<I", r, 124)[0]
            disk = f"DISK/{sid >> 24:02X}/{sid:08X}"
            data = console(disk + ".SET", check)
            for n in range(data[6]):
                jobs[f"{disk}.D{n + 1:02d}"] = struct.unpack_from("<I", data, 20 + 32 * n)[0]
        list(pool.map(lambda j: console(*j), jobs.items()))
    print(f"serial {serial}: {len(records)} games listed, {len(jobs)} of their files, in {OUT}")


if __name__ == "__main__":
    main()
