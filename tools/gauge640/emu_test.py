#!/usr/bin/env python3
"""Unicorn test of the patched gauge-board image (tools/patch_gauge_640hz.py output) against a Python model.
  emu_test.py PATCHED.bin [STOCK.bin]
Checks: newinit (config 0x2c, state), ReadSample (rolling mean of 32 with first-sample fill, min / max / count),
the UART command handler for request codes 3 (mean), 4 (latch + min), 5 (max), 6 (count), a bad code (rejected),
and (STOCK.bin) that the stock image answers code 3 the same way.  Run with .venv/bin/python."""
import random
import struct
import sys

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3

HDR, BASE = 0x800, 0x08004000
READ, WRITECFG, INITGPIO, PA6IN = 0x080048B4, 0x08004994, 0x08004AA0, 0x08004834
READSAMPLE, INITWRAP, HANDLER, CRC, SEND, GETTER = 0x08004AB8, 0x08004AD8, 0x080045A4, 0x08004B44, 0x080047F8, 0x08004ACC
SBASE = 0x20001000
RET = 0x08007F00


class Board:
    def __init__(self, path):
        img = open(path, "rb").read()[HDR:]
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.uc.mem_map(0x08000000, 0x10000)
        self.uc.mem_write(BASE, img)
        self.uc.mem_map(0x20000000, 0x4000)
        self.uc.mem_map(0x50000000, 0x1000)                  # GPIOA: IDR reads 0 = DRDY low
        self.samples = []
        self.cfg = []
        self.sent = []
        self.hooks = {READ: self.h_read, WRITECFG: self.h_cfg, INITGPIO: self.h_nop, PA6IN: self.h_nop, SEND: self.h_send}
        self.uc.hook_add(UC_HOOK_CODE, self.code_hook)

    def code_hook(self, uc, addr, size, _):
        f = self.hooks.get(addr)
        if f:
            f(uc)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def h_read(self, uc):
        v = self.samples.pop(0)
        uc.reg_write(UC_ARM_REG_R0, v & 0xFFFFFFFF)

    def h_cfg(self, uc):
        self.cfg.append(uc.reg_read(UC_ARM_REG_R0) & 0xFF)

    def h_nop(self, uc):
        pass

    def h_send(self, uc):
        a, n = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1) & 0xFFFF
        self.sent.append(bytes(uc.mem_read(a, n)))

    def call(self, addr, r0=0, r1=0, r2=0):
        uc = self.uc
        uc.reg_write(UC_ARM_REG_SP, 0x20003000)
        uc.reg_write(UC_ARM_REG_LR, RET | 1)
        uc.reg_write(UC_ARM_REG_R0, r0)
        uc.reg_write(UC_ARM_REG_R1, r1)
        uc.reg_write(UC_ARM_REG_R2, r2)
        uc.emu_start(addr | 1, RET, count=200000)
        return uc.reg_read(UC_ARM_REG_R0)

    def w32(self, a, v):
        self.uc.mem_write(a, struct.pack("<I", v & 0xFFFFFFFF))

    def r32(self, a, signed=True):
        v = struct.unpack("<i" if signed else "<I", bytes(self.uc.mem_read(a, 4)))[0]
        return v

    def crc(self, data):
        self.uc.mem_write(0x20000F00, data)
        return self.call(CRC, 0x20000F00, len(data)) & 0xFFFF

    def request(self, code):
        """put a request frame into the UART ring and run the command handler once; return the reply bytes or None"""
        # ring struct at 0x20000500, buffer at 0x20000600 (256 bytes, element size 1), pointer at 0x200000ac, 'rx flag' at 0x200000b0
        ring, buf = 0x20000500, 0x20000600
        c = self.crc(bytes([1, code]))
        frame = bytes([1, code, c & 0xFF, c >> 8])
        self.uc.mem_write(buf, frame + bytes(252))
        for off, v in ((0, buf), (4, 256), (8, 1), (12, 4), (16, 0)):
            self.w32(ring + off, v)
        self.w32(0x200000AC, ring)
        self.uc.mem_write(0x200000B0, b"\x01")
        self.sent.clear()
        self.call(HANDLER)
        return self.sent[0] if self.sent else None, self.r32(ring + 16, False)


def model_frame(board, value):
    payload = bytes([1, 3, 4]) + struct.pack("<i", value)
    c = board.crc(payload)
    return payload + bytes([c >> 8, c & 0xFF])      # replies carry the CRC high byte first (requests: low byte first)


def main():
    rate = 40 if "--rate" in sys.argv and sys.argv[sys.argv.index("--rate") + 1] == "40" else 640
    N, CFG = (1, 0x1C) if rate == 40 else (32, 0x2C)
    patched = Board(sys.argv[1])
    b = patched
    ok = True

    def check(name, cond, info=""):
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + name + (" " + info if info else ""))
        ok = ok and cond

    # newinit via the init wrapper
    b.call(INITWRAP)
    check(f"config byte written once = {CFG:#x} ({rate} Hz)", b.cfg == [CFG], str(b.cfg))
    check("state: min/max sentinels, first flag", b.r32(SBASE + 8) == 0x7FFFFFFF and b.r32(SBASE + 12, False) == 0x80000000 and b.r32(SBASE + 0x20) == 1)

    # ReadSample vs model
    random.seed(1)
    out = 0x200000BC
    raw = [-336764 + random.randint(-3000, 3000) for _ in range(100)] + [-300000, -420000, 8388607, -8388608]
    b.samples = list(raw)
    ring, mn, mx, cnt = [], 2 ** 31 - 1, -2 ** 31, 0
    bad = 0
    s1 = s2 = None
    for i, s in enumerate(raw):
        if i == 0:
            s1 = s2 = s
        med = sorted([s, s1, s2])[1]                       # median of 3 (this and the two before)
        s2, s1 = s1, s
        if i == 0:
            ring = [med] * N
        else:
            ring = (ring + [med])[-N:]
        b.call(READSAMPLE, out)
        exp = sum(ring) // N                                   # asrs = floor
        if b.r32(out) != exp:
            bad += 1
        mn, mx, cnt = min(mn, med), max(mx, med), cnt + 1
    check(f"median of 3 + rolling mean of {N} over 104 samples (incl. +-24-bit extremes)", bad == 0, f"{bad} mismatches")
    check("live min / max / count", (b.r32(SBASE + 8), b.r32(SBASE + 12), b.r32(SBASE + 0x10)) == (mn, mx, cnt),
          f"{b.r32(SBASE+8)} {b.r32(SBASE+12)} {b.r32(SBASE+0x10)} vs {mn} {mx} {cnt}")
    mean_now = b.r32(out)

    # an isolated glitch (full scale, any size) in a quiet stream must not reach the mean / min / max
    g = Board(sys.argv[1]); g.call(INITWRAP)
    quiet = [-378000 + (i % 7) * 20 for i in range(60)]
    stream = quiet[:40] + [8000000] + quiet[40:50] + [-8388608] + quiet[50:]
    g.samples = list(stream)
    means = []
    for _ in stream:
        g.call(READSAMPLE, out); means.append(g.r32(out))
    check("isolated glitches (+8.0M and full-scale negative) rejected: mean stays within 200 counts", max(abs(m + 378000) for m in means) < 200,
          f"max dev {max(abs(m + 378000) for m in means)}")
    check("glitches never reach the min / max", g.r32(SBASE + 8) > -380000 and g.r32(SBASE + 12) < -377000, f"{g.r32(SBASE+8)} {g.r32(SBASE+12)}")
    # UART handler
    reply, rd = b.request(3)
    check("code 3 -> stock-layout reply with the mean (cached value 0x200000d0)", reply is not None)
    b.w32(0x200000D0, mean_now)                      # the sampler copies the out value there; emulate that copy
    reply, rd = b.request(3)
    check("code 3 reply = 01 03 04 <mean> <crc>, frame consumed (rd=4)", reply == model_frame(b, mean_now) and rd == 4, reply.hex() if reply else "None")
    reply, rd = b.request(4)
    check("code 4 reply = min", reply == model_frame(b, mn), reply.hex() if reply else "None")
    check("code 4 reset the live min / max / count", (b.r32(SBASE + 8), b.r32(SBASE + 12, False), b.r32(SBASE + 0x10)) == (0x7FFFFFFF, 0x80000000, 0))
    reply, rd = b.request(5)
    check("code 5 reply = latched max", reply == model_frame(b, mx), reply.hex() if reply else "None")
    reply, rd = b.request(6)
    check("code 6 reply = latched count", reply == model_frame(b, cnt), reply.hex() if reply else "None")
    # new samples after a latch go to the live values; the latch stays
    b.samples = [-1000, 5000]
    b.call(READSAMPLE, out)
    b.call(READSAMPLE, out)
    reply, rd = b.request(5)
    check("latch is stable while new samples arrive", reply == model_frame(b, mx))
    reply, rd = b.request(4)
    check("second latch = min of the new samples", reply == model_frame(b, -1000))
    reply, rd = b.request(6)
    check("second latch count = 2", reply == model_frame(b, 2))
    reply, rd = b.request(2)
    check("bad code (2) rejected: no reply", reply is None, f"rd={rd}")
    reply, rd = b.request(7)
    check("bad code (7) rejected: no reply", reply is None, f"rd={rd}")

    if len(sys.argv) > 2 and not sys.argv[2].startswith('--'):
        s = Board(sys.argv[2])
        s.w32(0x200000D0, mean_now)
        reply, rd = s.request(3)
        check("stock image: code 3 reply identical to the patched one", reply == model_frame(s, mean_now), reply.hex() if reply else "None")
        reply, rd = s.request(4)
        check("stock image rejects code 4 (no reply)", reply is None)
    print("ALL PASS" if ok else "FAILURES")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
