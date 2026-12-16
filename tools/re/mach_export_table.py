#!/usr/bin/env python3
"""Extract the machine-settings table from the app's gcode export function (chitu V1.5.9, func 0x6877c):
for every 'M5000 I.. X%..' format string: the printf type and the instruction that loads the value (base register, offset, width).
Usage: mach_export_table.py CHITU [OUT.json]"""
import sys, re, json, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
B = sys.argv[1]; img = open(B, 'rb').read(); BASE = 0x10000
md = Cs(CS_ARCH_ARM, CS_MODE_ARM); md.detail = False
START, END = 0x6877c, 0x6b300
ins = list(md.disasm(img[START-BASE:END-BASE], START))
def cstr(a):
    o = a - BASE; e = img.find(b'\0', o, o + 400)
    return img[o:e].decode('utf8', 'replace')
regs = {}
base5 = {}      # register -> offset from r5 (the machine struct 0x39fa30) set by 'add rX, r5, #imm'
out = []
last = []        # recent instructions
for i in ins:
    mm = re.match(r'(r\d+), r5, #(0x[0-9a-f]+|\d+)$', i.op_str) if i.mnemonic == 'add' else None
    if mm: base5[mm.group(1)] = int(mm.group(2), 0)
    elif i.mnemonic in ('movw', 'movt', 'ldr', 'mov', 'add', 'sub') and i.op_str.split(',')[0].strip() in base5: base5.pop(i.op_str.split(',')[0].strip(), None)
    # track movw/movt pairs
    if i.mnemonic == 'movw': regs[i.op_str.split(',')[0].strip()] = int(i.op_str.split('#')[1], 0)
    elif i.mnemonic == 'movt':
        r = i.op_str.split(',')[0].strip(); v = int(i.op_str.split('#')[1], 0)
        if r in regs: regs[r] = (regs[r] & 0xffff) | (v << 16)
        if r == 'r2' and regs[r] < 0x400000 and cstr(regs[r]).startswith('M5000 '):
            fmt = cstr(regs[r]); m = re.match(r'M5000 (I\d+) ((?:A\d+ )?[A-Z])', fmt)
            if not m:
                continue
            # the value load: scan back up to 14 instructions for ldr/ldrb/ldrsb/ldrh/vldr/ldrd with a memory operand
            ld = None
            for p in reversed(last[-14:]):
                if p.mnemonic.startswith(('ldr', 'vldr')) and '[' in p.op_str:
                    ld = p; break
            out.append({'fmt': fmt.split(';')[0].rstrip(), 'I': m.group(1), 'L': m.group(2), 'at': hex(i.address),
                        'load': (ld.mnemonic + ' ' + ld.op_str) if ld else None, 'base5': dict(base5)})
    last.append(i)
json.dump(out, open(sys.argv[2], 'w') if len(sys.argv) > 2 else sys.stdout, indent=0)
print(len(out), 'entries', file=sys.stderr)
