#!/usr/bin/env python3
"""Run a gauge-board image from the reset vector in Unicorn with stubbed peripherals; report where it ends up.
  boot_test.py IMAGE.bin [--max N] [--trace]   (.venv/bin/python)"""
import struct, sys, collections
from unicorn import *
from unicorn.arm_const import *

HDR, BASE = 0x800, 0x08004000
img = open(sys.argv[1], "rb").read()[HDR:]
uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
uc.mem_map(0x08000000, 0x20000)
uc.mem_write(BASE, img)
uc.mem_map(0x20000000, 0x4000)
uc.mem_map(0x40000000, 0x100000)
uc.mem_map(0x50000000, 0x10000)
uc.mem_map(0xE0000000, 0x100000)
sp, rst = struct.unpack_from("<II", img, 0)
maxn = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 3000000
tick = [0]
calls = collections.Counter()
last = []

def f(a): return a
HAL_GETTICK, HAL_GPIO_READ, HAL_GPIO_WRITE = 0x08005A40, 0x08005810, 0x0800581C
pins = {}
def hook(uc, addr, size, _):
    global n
    n += 1
    last.append(addr)
    if len(last) > 4000: last.pop(0)
    if addr in skip:
        uc.reg_write(UC_ARM_REG_R0, 0)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    elif addr == HAL_GETTICK:
        tick[0] += 1
        uc.reg_write(UC_ARM_REG_R0, tick[0] // 40)         # 1 ms ~ 40 calls
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    elif addr == HAL_GPIO_READ:
        port, pin = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1)
        calls[("read", hex(port), hex(pin))] += 1
        v = 0 if pin == 0x40 else pins.get((port, pin), 0)   # PA6 = DRDY low = ready
        uc.reg_write(UC_ARM_REG_R0, v)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    elif addr == HAL_GPIO_WRITE:
        port, pin, st = uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R2)
        pins[(port, pin)] = st
        calls[("write", hex(port), hex(pin))] += 1
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    if addr in watch:
        hits[addr] += 1
skip = set(int(x,16) for x in sys.argv[sys.argv.index('--skip')+1].split(',')) if '--skip' in sys.argv else set()
hits = collections.Counter()
n = 0
watch = {0x08004520: 'main', 0x080045A4: 'handler', 0x08004AE0: 'sampler', 0x08004AD8: 'init wrapper', 0x08004AB8: 'ReadSample', 0x080077A8: 'newinit', 0x080048B4: 'Read', 0x08004994: 'WriteConfig'}
uc.hook_add(UC_HOOK_CODE, hook)
fn = collections.Counter()
def mem(uc, access, addr, size, value, _):
    if access == UC_MEM_WRITE and addr < 0x20000000 + 0x4000: pass
def memread(uc, access, addr, size, value, _):
    if addr in (0x4001381C, 0x4000441C, 0x4000481C):        # USART ISR: TXE | TC ready, nothing received
        uc.mem_write(addr, struct.pack('<I', 0xC0))
    elif addr in (0x40021000,):                            # RCC_CR: all ready flags
        uc.mem_write(addr, struct.pack('<I', 0xFFFFFFFF))
uc.hook_add(UC_HOOK_MEM_READ, memread, begin=0x40000000, end=0x40100000)
uc.reg_write(UC_ARM_REG_SP, sp)
try:
    uc.emu_start(rst | 1, 0, count=maxn)
except UcError as e:
    print("UcError", e, "pc", hex(uc.reg_read(UC_ARM_REG_PC)), "sp", hex(uc.reg_read(UC_ARM_REG_SP)), "lr", hex(uc.reg_read(UC_ARM_REG_LR)))
print("instructions", n, "pc", hex(uc.reg_read(UC_ARM_REG_PC)), "ticks", tick[0] // 40)
seen=[]
for a in last:
    if not seen or seen[-1]!=a: seen.append(a)
print("path (deduped, last 60):", [hex(a) for a in seen[-60:]])
print("gpio calls", dict(calls))
print("hits", {watch[a]: c for a, c in hits.items()})
base=uc.mem_read(0x20001000,16) if False else None
