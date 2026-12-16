#!/usr/bin/env python3
"""Patch the strain-gauge board firmware for 640 Hz conversions + rolling mean + min/max peak-hold (docs/strain_gauge_640hz.txt).

  CS1237 at 640 Hz (config 0x2c, written once at start-up), every conversion is read (sampler throttle 0, 27-clock read),
  chitu's cached value = rolling mean of the last 32 conversions (50 ms window: removes the ~19 Hz tone, no aliasing),
  min / max / count of the raw conversions since the last latch on new request codes 4 (latch + return min), 5 (max), 6 (count).
  The request frame is the stock one with byte 1 = 4 / 5 / 6 (CRC over the 2 bytes as usual); the reply keeps the stock layout.

New code = tools/gauge640/gauge640.S, APPENDED after the stock image (linked at 0x080077a8; header size field and MD5 updated).
The stock image has no free space (the first attempt overwrote what looked like a dead function and was HAL_GPIO_Init: the board never started).
Refuses anything but the exact stock file; every patch site is checked against its stock bytes.
Usage: patch_gauge_640hz.py STOCK.bin OUT.bin --version A.B.C --date YYYY-MM-DD [--no-min-max]
Build the code first: tools/gauge640/build.sh <dir>   (default dir = tools/gauge640/build)
"""
import argparse
import hashlib
import os
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from patch_gauge_40hz import STOCK_MD5, HDR, BASE, SIZE, READ, WRITECFG, INITGPIO, off, bl, b16, h  # noqa: E402

CODE_AT = BASE + SIZE                              # 0x080077a8: first byte after the stock image


def symbols(symfile):
    s = {}
    for l in open(symfile):
        v, _, n = l.split()
        s[n] = int(v, 16)
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stock")
    ap.add_argument("out")
    ap.add_argument("--version", required=True)
    ap.add_argument("--date", required=True)
    ap.add_argument("--rate", type=int, choices=(40, 640), default=640,
                    help="640: CS1237 640 Hz, mean of 32, throttle 0.  40: CS1237 40 Hz, no averaging, throttle 19 (= the working 40 Hz timing) "
                         "+ the new request codes only (first hardware test of the code)")
    ap.add_argument("--build-dir", default=os.path.join(HERE, "gauge640", "build"))
    a = ap.parse_args()

    os.makedirs(a.build_dir, exist_ok=True)
    env = dict(os.environ, CFG_BYTE="0x2c" if a.rate == 640 else "0x1c", SHIFT="5" if a.rate == 640 else "0")
    subprocess.check_call([os.path.join(HERE, "gauge640", "build.sh"), a.build_dir], stdout=subprocess.DEVNULL, env=env)
    code = open(os.path.join(a.build_dir, "gauge640.bin"), "rb").read()
    sym = symbols(os.path.join(a.build_dir, "gauge640.sym"))
    code_at = CODE_AT             # objcopy -O binary starts at the .text VMA (= -Ttext)
    if min(sym[k] for k in ("readsafe", "newinit", "update", "hook1", "hook2")) & ~1 != code_at:
        sys.exit("new code is not linked at the end of the image")

    data = bytearray(open(a.stock, "rb").read())
    if hashlib.md5(data).hexdigest() != STOCK_MD5:
        sys.exit("input is not the stock gauge firmware (md5 mismatch)")
    if len(data) != HDR + SIZE or struct.unpack_from("<I", data, 0x0C)[0] != SIZE:
        sys.exit("unexpected size / header")
    if hashlib.md5(data[HDR:]).digest() != bytes(data[0x10:0x20]):
        sys.exit("stock header MD5 field does not match the image")

    patches = [
        # ReadSample: no config write; read, rolling update, store the mean
        (0x08004AB8,
         h(0xB510, 0x0004, 0x200C) + bl(0x08004ABE, WRITECFG) + bl(0x08004AC2, READ) + h(0x6020, 0xBD10),
         h(0xB510, 0x0004) + bl(0x08004ABC, sym["readsafe"] & ~1) + bl(0x08004AC0, sym["update"] & ~1) + h(0x6020, 0xBD10),
         "ReadSample: readsafe (DRDY spin + stock Read), median of 3, rolling mean (640: 32, 40: 1) -> value for chitu"),
        # init wrapper: calls newinit (GPIO init + config 640 Hz + state) instead of the GPIO init
        (0x08004AD8, h(0xB510) + bl(0x08004ADA, INITGPIO) + h(0xBD10),
         h(0xB510) + bl(0x08004ADA, sym["newinit"] & ~1) + h(0xBD10),
         "init wrapper -> newinit (GPIO init, CS1237 config, state)"),
        # UART handler: accept request codes 3..6
        (0x08004602, h(0x2B03, 0xD156), bl(0x08004602, sym["hook1"] & ~1),
         "UART handler: 'cmp r3,#3 / bne' -> bl hook1 (codes 3..6)"),
        # UART handler: value to send
        (0x08004666, bl(0x08004666, 0x08004ACC), bl(0x08004666, sym["hook2"] & ~1),
         "UART handler: value = hook2 (3 mean, 4 min + latch, 5 max, 6 count)"),
        # sampler: read whenever the tick changed (every conversion)
        (0x08004AF2, h(0x2863), h(0x2800 | (0 if a.rate == 640 else 19)), f"sampler throttle 99 -> {0 if a.rate == 640 else 19} ms"),
        # 27-clock read (as in build 57)
        (0x0800492E, h(0x2B14), h(0x2B01), "read: 27 clocks"),
    ]
    for addr, old, new, what in patches:
        o = off(addr)
        if len(old) != len(new) and not (len(new) <= len(old)):
            sys.exit(f"internal: {what}: new code longer than old")
        if bytes(data[o:o + len(old)]) != old:
            sys.exit(f"stock bytes differ at {addr:#x} ({what}): {data[o:o+len(old)].hex()} != {old.hex()}")
        new = new + h(0x46C0) * ((len(old) - len(new)) // 2)       # pad with nops
        data[o:o + len(new)] = new
        print(f"{addr:#010x} (file {o:#06x}) {old.hex()} -> {new.hex()}  {what}")
    pad = (-len(code)) % 8                                   # the bootloader programs 8-byte double words
    data += code + bytes(pad)
    newsize = SIZE + len(code) + pad
    struct.pack_into("<I", data, 0x0C, newsize)
    print(f"{code_at:#010x} (file {off(code_at):#06x}) new code {len(code)} bytes appended, image size {SIZE:#x} -> {newsize:#x}")

    v = [int(x) for x in a.version.split(".")]
    if len(v) != 3 or not all(0 <= x <= 255 for x in v):
        sys.exit("--version must be A.B.C with 0..255")
    data[4:7] = bytes(v)
    if data[0:4] != bytes([0x14, 0x18, 0x01, 0x1A]) and False:
        sys.exit("date bytes")
    y, m, d = (int(x) for x in a.date.split("-"))
    data[0:4] = bytes([y // 100, y % 100, m, d])
    print(f"header version {a.version}, date {a.date} (bytes {data[0:4].hex()})")

    data[0x10:0x20] = hashlib.md5(data[HDR:]).digest()
    print("header MD5 (image):", data[0x10:0x20].hex())
    open(a.out, "wb").write(data)
    print("written", a.out, len(data), "bytes, file md5", hashlib.md5(data).hexdigest())


if __name__ == "__main__":
    main()
