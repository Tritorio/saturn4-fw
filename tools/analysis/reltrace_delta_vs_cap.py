"""Compare the Delta column (g(prev) - g) of a reltrace CSV with the Dynamic Tilt Travel trigger (sgdl.c cap_det_feed: depth = -min dg >= MINPEAK and dg - min >= RECOV x depth
and t - t_min <= WINDOW) per layer. Usage: reltrace_delta_vs_cap.py CSV [MINPEAK=30 RECOV=0.35 WINDOW=350 MARGIN=5 MINANG=50 MAXANG=100]"""
import csv, sys
import numpy as np
a = sys.argv
mp = float(a[2]) if len(a) > 2 else 30; rc = float(a[3]) if len(a) > 3 else .35; wn = float(a[4]) if len(a) > 4 else 350; mg = float(a[5]) if len(a) > 5 else 5
mina = float(a[6]) if len(a) > 6 else 50; maxa = float(a[7]) if len(a) > 7 else 100
R = [r for r in csv.DictReader(open(a[1])) if r["layer"].lstrip("-").isdigit()]
L = {}
for r in R: L.setdefault(int(r["layer"]), []).append(r)
print(f"cap rule: peak >= {mp} g, recovery {rc*100:.0f} % within {wn:.0f} ms, stop = max({mina}, trigger + {mg}), limit {maxa}")
print("layer | peak g | at deg | Delta<=0 at deg | TRIGGER deg (t after peak ms) | trigger - peak deg | dg recovered at trigger | Delta at trigger | stop would be | actual end deg | rows")
rows = []
for ly in sorted(L):
    x = L[ly]; t = np.array([float(r["t_rel_ms"]) for r in x]); deg = np.array([float(r["deg"]) for r in x]); dg = np.array([float(r["dg"]) for r in x]); D = np.array([float(r["Delta"]) if r["Delta"] != "" else 0 for r in x])
    m = 0; tm = 0; am = 0; trig = None; n = 0
    for i in range(len(x)):
        if n == 0 or dg[i] < m: m, tm, am, im = dg[i], t[i], deg[i], i
        n += 1
        if trig is None and -m >= mp and dg[i] - m >= rc * -m and t[i] - tm <= wn: trig = i
    pk = int(dg.argmin()); j = next((k for k in range(pk - 0, len(D)) if D[k] <= 0 and k >= 1 and dg[k] > -1e9 and k > int(np.nanargmax(D))), None)
    stop = None if trig is None else min(maxa, max(mina, deg[trig] + mg))
    rows.append((ly, -m, am, deg[j] if j else np.nan, deg[trig] if trig is not None else np.nan, deg[trig] - am if trig is not None else np.nan))
    print(f"{ly:5d} | {-m:7.0f} | {am:6.2f} | {('%.2f' % deg[j]) if j else '-':>6} | {('%.2f (%.0f)' % (deg[trig], t[trig] - tm)) if trig is not None else 'none':>13} | {(deg[trig]-am) if trig is not None else float('nan'):6.2f} | {((dg[trig]-m)/-m*100) if trig is not None else float('nan'):5.0f} % | {D[trig] if trig is not None else float('nan'):7.1f} | {('%.1f' % stop) if stop else '-':>5} | {deg[-1]:6.1f} | {len(x)}")
r = np.array(rows)
print(f"\nlayers with a trigger: {int(np.sum(~np.isnan(r[:,4])))} of {len(r)}; trigger angle - peak angle: median {np.nanmedian(r[:,5]):.2f} deg, range {np.nanmin(r[:,5]):.2f}..{np.nanmax(r[:,5]):.2f}")
