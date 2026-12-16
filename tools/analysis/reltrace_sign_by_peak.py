"""Positive > negative > positive pattern of Delta on an annotated reltrace (reltrace_restfirst.py output), per layer, against the layer's peak positive Delta.
Usage: reltrace_sign_by_peak.py CSV [LIMIT=8]. Pattern (raw sign, no thresholds, release rows only, the first release row skipped): Delta > 0, then < 0, then > 0 again = trigger row.
Also the cap rule (peak depth >= 30 g from dg, 35 % recovery within 350 ms) for comparison."""
import csv, sys
import numpy as np
LIM = float(sys.argv[2]) if len(sys.argv) > 2 else 8
R = [r for r in csv.DictReader(open(sys.argv[1])) if r["layer"].lstrip("-").isdigit() and r["phase"] == "release"]
L = {}
for r in R: L.setdefault(int(r["layer"]), []).append(r)
rows = []
for ly in sorted(L):
    x = L[ly]; t = np.array([float(r["t_rel_ms"]) for r in x]); deg = np.array([float(r["deg"]) for r in x]); dg = np.array([float(r["dg"]) for r in x]); D = np.array([float(r["Delta"]) for r in x])
    pk = D[1:].max(); st = 0; f = None; up = dn = None
    for i in range(1, len(D)):
        if st == 0 and D[i] > 0: st = 1; up = i
        elif st == 1 and D[i] < 0: st = 2; dn = i
        elif st == 2 and D[i] > 0: f = i; break
    m = 0; tm = 0; n = 0; c = None
    for i in range(len(x)):
        if n == 0 or dg[i] < m: m, tm = dg[i], t[i]
        n += 1
        if c is None and -m >= 30 and dg[i] - m >= .35 * -m and t[i] - tm <= 350: c = i
    pm = int(dg.argmin())
    rows.append((ly, pk, -dg.min(), deg[pm], deg[f] if f else np.nan, deg[c] if c is not None else np.nan, st, len(x)))
r = np.array(rows)
print(f"layers {len(r)}; peak positive Delta: min {r[:,1].min():.1f} max {r[:,1].max():.1f} g/reading; pattern (+,-,+) found in {int((r[:,6]==2).sum() + (~np.isnan(r[:,4])).sum() - (r[:,6]==2).sum())} layers")
hi = r[:, 1] > LIM; lo = ~hi
for name, m in ((f"peak Delta > {LIM:g} g", hi), (f"peak Delta <= {LIM:g} g", lo)):
    k = m.sum()
    if k: print(f"{name}: {k} layers, pattern present {(~np.isnan(r[m,4])).sum()} ({100*(~np.isnan(r[m,4])).sum()/k:.0f} %), cap rule triggers {(~np.isnan(r[m,5])).sum()}, layers {int(r[m,0].min())}..{int(r[m,0].max())}")
print("\nlayer | peak Delta | peak depth g | min at deg | pattern trigger deg | cap trigger deg | stage reached | rows")
for q in r[::max(1, len(r)//30)]:
    print(f"{int(q[0]):5d} | {q[1]:8.1f} | {q[2]:8.0f} | {q[3]:6.1f} | {('%.1f' % q[4]) if not np.isnan(q[4]) else 'none':>7} | {('%.1f' % q[5]) if not np.isnan(q[5]) else 'none':>7} | {int(q[6])} | {int(q[7])}")
nz = r[r[:, 1] <= LIM]
print("\nlayers at or below the limit:", [int(q[0]) for q in nz][:40])
