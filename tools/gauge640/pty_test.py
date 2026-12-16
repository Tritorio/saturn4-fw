#!/usr/bin/env python3
"""Host test of libsgtap's peak-hold exchange against the emulated board firmware over a pty.
  pty_test.py PATCHED.bin      (run with .venv/bin/python; needs gcc)
Extracts crc_kermit() (sglog.c) and gpk_req() (sgsys.c) VERBATIM, compiles them natively with stubs, and lets the Unicorn board answer."""
import os, pty, re, subprocess, sys, tty, threading, struct, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import emu_test as E

def extract(path, name):
    s = open(path).read()
    m = re.search(r"^static [^\n]*\b" + name + r"\(.*?\n}\n", s, re.S | re.M)
    return m.group(0)

src = '''#include <stdint.h>
#include <stdio.h>
#include <poll.h>
#include <unistd.h>
#include <fcntl.h>
#include <time.h>
#include <sys/types.h>
#include <errno.h>
#include <string.h>
static unsigned long gpk_why[3]; static unsigned char gpk_rx[16]; static int gpk_rxn, gpk_lasterr, gpk_lastcode; static unsigned gpk_lastwait;
static uint64_t now_us(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000u+t.tv_nsec/1000u;}
#define real_read read
#define real_write write
''' + extract(ROOT + "/mods/src/sgtap/sglog.c", "crc_kermit") + extract(ROOT + "/mods/src/sgtap/sgsys.c", "gpk_req") + '''
int main(int c, char **v){
  int fd=open(v[1],O_RDWR|O_NOCTTY); int32_t mn=0,mx=0,n=0, bad=0;
  uint64_t t0=now_us();
  int a=gpk_req(fd,4,&mn,t0+200000), b=gpk_req(fd,5,&mx,t0+400000), d=gpk_req(fd,6,&n,t0+600000);
  int e=gpk_req(fd,9,&n,now_us()+30000);       /* unknown code: the board must not answer */
  printf("%d %d %d %d %d %d %d\\n",a,b,d,e,mn,mx,n); return 0; }
'''
d = tempfile.mkdtemp()
open(d + "/t.c", "w").write(src)
subprocess.check_call(["gcc", "-O1", "-Wall", "-o", d + "/t", d + "/t.c"])

board = E.Board(sys.argv[1])
board.call(E.INITWRAP)
board.samples = [-336000, -340000, -300000, -420000, -331000]
for _ in range(5):
    board.call(E.READSAMPLE, 0x200000BC)
m, s = pty.openpty()
tty.setraw(m); tty.setraw(s)
name = os.ttyname(s)

def serve():
    buf = b""
    while True:
        try:
            buf += os.read(m, 64)
        except OSError:
            return
        while len(buf) >= 4:
            code = buf[1]
            reply, _ = board.request(code)
            buf = buf[4:]
            if reply:
                os.write(m, reply)
threading.Thread(target=serve, daemon=True).start()
out = subprocess.check_output([d + "/t", name], timeout=20).decode().split()
ok_, ok2, ok3, bad_code, mn, mx, n = (int(x) for x in out)
print("exchange 4/5/6 ok:", ok_, ok2, ok3, "| unknown code answered:", bad_code, "| min", mn, "max", mx, "count", n)
good = (ok_, ok2, ok3, bad_code, mn, mx, n) == (1, 1, 1, 0, -340000, -331000, 5)
print("PASS" if good else "FAIL")
sys.exit(0 if good else 1)
