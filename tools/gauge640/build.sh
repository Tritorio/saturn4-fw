#!/bin/sh
# assemble + link gauge640.S at $ADDR (default 0x080077a8 = right after the stock image) -> gauge640.bin + gauge640.sym (symbol addresses)
set -e
cd "$(dirname "$0")"
OUT=${1:-.}
arm-linux-gnueabihf-as -mthumb -mcpu=cortex-m0plus --defsym CFG_BYTE=${CFG_BYTE:-0x2c} --defsym SHIFT=${SHIFT:-5} gauge640.S -o $OUT/gauge640.o
arm-linux-gnueabihf-ld -Ttext=${ADDR:-0x080077a8} -e newinit --no-warn-rwx-segments $OUT/gauge640.o -o $OUT/gauge640.elf
arm-linux-gnueabihf-objcopy -O binary -j .text $OUT/gauge640.elf $OUT/gauge640.bin
arm-linux-gnueabihf-nm $OUT/gauge640.elf | grep -i " [tT] " > $OUT/gauge640.sym
ls -l $OUT/gauge640.bin; cat $OUT/gauge640.sym
