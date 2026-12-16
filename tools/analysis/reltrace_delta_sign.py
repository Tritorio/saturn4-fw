"""Sign trigger on the RAW Delta column (g(prev) - g): Delta > 0 for K rows (the force falls), then Delta < 0 for K rows (it recovers), then Delta > 0 for K rows = TRIGGER (the first row
of the last run). No thresholds, no smoothing. The first row of a layer is skipped (its Delta is the previous layer's last g minus this one). Usage: reltrace_delta_sign.py CSV [K=1].
Compared with the cap rule (peak>=30 g, 35 % recovery within 350 ms) and with the force minimum."""
import csv, sys
import numpy as np
K = int(sys.argv[2]) if len(sys.argv) > 2 else 1
R = [r for r in csv.DictReader(open(sys.argv[1])) if r["layer"].lstrip("-").isdigit()]
L = {}
for r in R: L.setdefault(int(r["layer"]), []).append(r)
def cap(t, dg):
    m = 0; tm = 0; n = 0
    for i in range(len(t)):
        if n == 0 or dg[i] < m: m, tm = dg[i], t[i]
        n += 1
        if -m >= 30 and dg[i] - m >= .35 * -m and t[i] - tm <= 350: return i
def sign_trig(D, k):
    st = 0; run = 0; start = None
    for i in range(1, len(D)):
        s = 1 if D[i] > 0 else -1 if D[i] < 0 else 0
        want = 1 if st in (0, 2) else -1
        if s == want:
            run += 1
            if run == 1: start = i
            if run >= k:
                if st == 2: return start, st
                st += 1; run = 0
        else:
            run = 0
    return None, st
res = []; print(f"K={K} rows | layer | sign trigger deg (ms) | force minimum deg | cap trigger deg | sign - minimum deg | rows | note")
for ly in sorted(L):
    x = L[ly]; t = np.array([float(r["t_rel_ms"]) for r in x]); deg = np.array([float(r["deg"]) for r in x]); dg = np.array([float(r["dg"]) for r in x]); D = np.array([float(r["Delta"]) if r["Delta"] else 0 for r in x])
    i, st = sign_trig(D, K); c = cap(t, dg); pk = int(dg.argmin())
    res.append((ly, deg[i] if i else np.nan, deg[pk], deg[c] if c is not None else np.nan))
    print(f"{ly:5d} | {('%.2f (%.0f)' % (deg[i], t[i])) if i else 'none':>12} | {deg[pk]:6.2f} | {('%.2f' % deg[c]) if c is not None else 'none':>6} | {(deg[i]-deg[pk]) if i else float('nan'):6.2f} | {len(x)} | {'' if i else 'stage reached %d' % st}")
r = np.array(res); ok = ~np.isnan(r[:, 1])
print(f"\nK={K}: sign trigger on {ok.sum()} of {len(r)} layers; angle median {np.nanmedian(r[:,1]):.1f} deg (range {np.nanmin(r[:,1]):.1f}..{np.nanmax(r[:,1]):.1f}); relative to the force minimum: median {np.nanmedian(r[:,1]-r[:,2]):.1f} deg, range {np.nanmin(r[:,1]-r[:,2]):.1f}..{np.nanmax(r[:,1]-r[:,2]):.1f}")
print("layers 80-83: " + ", ".join(f"{int(q[0])}: " + ('none' if np.isnan(q[1]) else '%.1f deg' % q[1]) for q in r if q[0] >= 80))
