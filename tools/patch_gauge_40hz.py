#!/usr/bin/env python3
"""Patch the strain-gauge board firmware (upgrade_cbd_app_lcd_strain_gauge_1.1.0.bin) for ~40 Hz sampling.

Background: docs/strain_gauge_board_fw.txt (stock analysis) and docs/strain_gauge_40hz.txt (this patch).

Stock behaviour: ReadSample (0x08004ab8) writes the CS1237 config 0x0C (10 Hz) before EVERY read, which
restarts the conversion (~190 ms per sample), and the sampler throttle is 'elapsed > 99 ms'.  -> ~5.1 Hz.

Patch ("option C", same file size, 22 bytes changed in the image + the 16-byte header MD5):
  1. ReadSample: no config write any more, only the read:   push {r4,lr}; movs r4,r0; bl Read; str r0,[r4]; pop {r4,pc}
  2. The 8 bytes freed at 0x08004ac4 hold a helper:          movs r0,#0x1c; bl WriteConfig; pop {r4,pc}
  3. The gauge init wrapper 0x08004ad8 (called once from main) ends with 'b 0x08004ac4' instead of 'pop {r4,pc}':
     after the GPIO init the chip is configured ONCE: 0x1C = 40 Hz, PGA 128, channel A.
  4. Sampler throttle: 'cmp r0,#0x63' (99) -> 'cmp r0,#THROTTLE' (default 19): a read starts when > 19 ms have passed
     and then waits for DRDY, so the loop follows the chip's 25 ms conversion period.
  If the one-time config times out (DRDY not seen within 300 ms) the chip keeps its power-up default (10 Hz) and the
  board still works, at ~10 Hz without the restart penalty.

The script refuses to run unless the input is the exact stock file and every patch site holds the expected bytes.
Usage: patch_gauge_40hz.py STOCK.bin OUT.bin [--throttle MS] [--version A.B.C]
Writes nothing else; never touches mods/ or out/.
"""
import argparse
import hashlib
import struct
import sys

STOCK_MD5 = "b6979fd45a811fac2e7a1e74742c9ef9"
HDR = 0x800                 # header size; the image follows
BASE = 0x08004000           # link address of the image
SIZE = 0x37A8               # image size (header bytes 0x0c-0x0f)

READ = 0x080048B4           # CS1237 read (waits DRDY <= 300 ms, 24 bits + 22 clocks)
WRITECFG = 0x08004994       # CS1237 write config (arg = config byte)
INITGPIO = 0x08004AA0       # gauge GPIO init


def off(addr):
    return HDR + addr - BASE


def bl(src, dst):
    """Thumb BL (T1) from src to dst, as the 4 bytes stored in flash."""
    o = dst - (src + 4)
    if not -(1 << 24) <= o < (1 << 24) or o & 1:
        raise ValueError("bl out of range")
    s = 1 if o < 0 else 0
    o &= (1 << 25) - 1
    i1, i2 = (o >> 23) & 1, (o >> 22) & 1
    j1, j2 = (1 - i1) ^ s, (1 - i2) ^ s
    hi = 0xF000 | (s << 10) | ((o >> 12) & 0x3FF)
    lo = 0xD000 | (j1 << 13) | (j2 << 11) | ((o >> 1) & 0x7FF)
    return struct.pack("<HH", hi, lo)


def b16(src, dst):
    """Thumb 16-bit unconditional B (T2)."""
    o = (dst - (src + 4)) >> 1
    if not -1024 <= o < 1024:
        raise ValueError("b out of range")
    return struct.pack("<H", 0xE000 | (o & 0x7FF))


def h(*vals):
    return b"".join(struct.pack("<H", v) for v in vals)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stock")
    ap.add_argument("out")
    ap.add_argument("--throttle", type=int, default=19, help="sampler throttle in ms (read when elapsed > N), 0..255")
    ap.add_argument("--version", help="optional new header version A.B.C (stock 1.1.5); default: unchanged")
    ap.add_argument("--date", help="optional new header date YYYY-MM-DD (stock 2024-01-26 = bytes 14 18 01 1a); default: unchanged")
    ap.add_argument("--read27", action="store_true",
                    help="CS1237 read with 27 clocks (24 data + 2 status + 1) instead of 46: no command phase after each read "
                         "(hypothesis: the 46-clock read restarts the conversion -> one sample per 2 periods)")
    ap.add_argument("--header-only", action="store_true",
                    help="no code patch: STOCK code with the new --version / --date (to go back to stock after a newer header was accepted)")
    a = ap.parse_args()

    data = bytearray(open(a.stock, "rb").read())
    if hashlib.md5(data).hexdigest() != STOCK_MD5:
        sys.exit("input is not the stock gauge firmware (md5 mismatch)")
    if len(data) != HDR + SIZE or struct.unpack_from("<I", data, 0x0C)[0] != SIZE:
        sys.exit("unexpected size / header")
    if hashlib.md5(data[HDR:]).digest() != bytes(data[0x10:0x20]):
        sys.exit("stock header MD5 field does not match the image: layout assumption wrong")
    if not 0 <= a.throttle <= 255:
        sys.exit("throttle must be 0..255")

    # (address, expected stock bytes, new bytes, description)
    patches = [
        (0x08004AB8,
         h(0xB510, 0x0004, 0x200C) + bl(0x08004ABE, WRITECFG) + bl(0x08004AC2, READ) + h(0x6020, 0xBD10, 0x0000),
         h(0xB510, 0x0004) + bl(0x08004ABC, READ) + h(0x6020, 0xBD10) + h(0x201C) + bl(0x08004AC6, WRITECFG) + h(0xBD10),
         "ReadSample without config write + one-time config helper at 0x08004ac4"),
        (0x08004ADE, h(0xBD10), b16(0x08004ADE, 0x08004AC4),
         "gauge init wrapper: tail-branch to the helper (config 0x1C once)"),
        (0x08004AF2, h(0x2863), h(0x2800 | a.throttle),
         f"sampler throttle 99 -> {a.throttle} ms"),
    ]
    if a.read27:
        # Read 0x080048b4: after the 24 data bits a loop clocks while r3 <= 0x14 (21 clocks), then 1 final clock = 46.
        # 'cmp r3,#1' -> 2 clocks + the final one = 27 clocks in total.
        patches.append((0x0800492E, h(0x2B14), h(0x2B01), "read: 21 -> 2 extra clocks (27-clock CS1237 read)"))
    # sanity: the wrapper really calls the GPIO init right before the patched pop
    if bytes(data[off(0x08004ADA):off(0x08004ADE)]) != bl(0x08004ADA, INITGPIO):
        sys.exit("init wrapper not where expected")

    if a.header_only:
        if not (a.version or a.date):
            sys.exit("--header-only needs --version and/or --date")
        patches = []
        print("header only: stock code kept")
    for addr, old, new, what in patches:
        o = off(addr)
        if len(old) != len(new):
            sys.exit(f"internal: size mismatch at {addr:#x}")
        if bytes(data[o:o + len(old)]) != old:
            sys.exit(f"stock bytes differ at {addr:#x} ({what}): {data[o:o+len(old)].hex()} != {old.hex()}")
        data[o:o + len(new)] = new
        print(f"{addr:#010x} (file {o:#06x}) {old.hex()} -> {new.hex()}  {what}")

    if a.version:
        v = [int(x) for x in a.version.split(".")]
        if len(v) != 3 or not all(0 <= x <= 255 for x in v):
            sys.exit("--version must be A.B.C with 0..255")
        print(f"header version {data[4]}.{data[5]}.{data[6]} -> {a.version}")
        data[4:7] = bytes(v)

    if a.date:
        # header bytes 0-3 read as century, year, month, day: stock 14 18 01 1a = 20 24 01 26 (hypothesis)
        if data[0:4] != bytes([0x14, 0x18, 0x01, 0x1A]):
            sys.exit("stock date bytes not found")
        y, m, d = (int(x) for x in a.date.split("-"))
        if not (2000 <= y <= 2099 and 1 <= m <= 12 and 1 <= d <= 31):
            sys.exit("--date must be YYYY-MM-DD")
        data[0:4] = bytes([y // 100, y % 100, m, d])
        print(f"header date 2024-01-26 -> {a.date} (bytes {data[0:4].hex()})")

    data[0x10:0x20] = hashlib.md5(data[HDR:]).digest()
    print("header MD5 (image):", data[0x10:0x20].hex())
    open(a.out, "wb").write(data)
    print("written", a.out, len(data), "bytes, file md5", hashlib.md5(data).hexdigest())


if __name__ == "__main__":
    main()
