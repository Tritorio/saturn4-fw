#!/usr/bin/env python3
"""Compare the board's peak-hold values (g_min / g_max, 640 Hz board file + GPEAK 1) with the mean reading g in a release trace.
  peak_vs_mean.py RELTRACE.csv [--layers A-B]
Per layer: lowest g (mean of 32 conversions, the reading chitu sees), lowest g_min (lowest raw conversion), difference, the angle of both,
and how much deeper the raw trough is (a short peak the mean smooths away). Rows without peak data (n empty) are skipped for the min / max columns.
Python 3 stdlib only."""
import csv, sys

path = sys.argv[1]
lay = None
if "--layers" in sys.argv:
    a, b = sys.argv[sys.argv.index("--layers") + 1].split("-")
    lay = (int(a), int(b))
rows = {}
for r in csv.reader(open(path)):
    if not r or not r[0].isdigit():
        continue
    L = int(r[0])
    if lay and not lay[0] <= L <= lay[1]:
        continue
    rows.setdefault(L, []).append(r)
print("layer rows withpk | min g (deg) | min g_min (deg) | deeper by | max g_max - max g | n median")
for L, rs in sorted(rows.items()):
    g = [(float(r[4]), float(r[3])) for r in rs if r[4] != ""]
    pk = [(float(r[7]), float(r[3]), int(r[9])) for r in rs if len(r) > 9 and r[7] != ""]
    if not g:
        continue
    gm = min(g)
    if pk:
        pm = min(pk)
        mx = max(float(r[8]) for r in rs if len(r) > 9 and r[8] != "")
        ns = sorted(p[2] for p in pk)
        print(f"{L:4d} {len(rs):4d} {len(pk):4d} | {gm[0]:8.1f} ({gm[1]:5.1f}) | {pm[0]:8.1f} ({pm[1]:5.1f}) | {pm[0]-gm[0]:7.1f} | {mx-max(x[0] for x in g):7.1f} | {ns[len(ns)//2]}")
    else:
        print(f"{L:4d} {len(rs):4d}    0 | {gm[0]:8.1f} ({gm[1]:5.1f}) | no peak data")
