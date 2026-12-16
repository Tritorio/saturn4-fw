"""Shape trigger on the Delta column (g(prev) - g, g per reading) of a reltrace CSV: (1) Delta rises above +UP (the force falls fast: the pull builds), (2) goes below -DOWN
(the force recovers fast: the separation), (3) is back at >= BACK (the recovery is over) = TRIGGER. Delta is smoothed with a moving mean of SM rows (centred on past rows only,
causal). Usage: reltrace_delta_shape.py CSV [UP=50 DOWN=50 BACK=0 SM=3]. Prints per layer the trigger angle vs the cap rule (peak>=30 g, 35 % recovery in 350 ms)."""
import csv, sys
import numpy as np
a = sys.argv; UP = float(a[2]) if len(a) > 2 else 50; DN = float(a[3]) if len(a) > 3 else 50; BK = float(a[4]) if len(a) > 4 else 0; SM = int(a[5]) if len(a) > 5 else 3
R = [r for r in csv.DictReader(open(a[1])) if r["layer"].lstrip("-").isdigit()]
L = {}
for r in R: L.setdefault(int(r["layer"]), []).append(r)
def cap(x, t, dg, deg):
    m = 0; tm = 0; n = 0
    for i in range(len(x)):
        if n == 0 or dg[i] < m: m, tm = dg[i], t[i]
        n += 1
        if -m >= 30 and dg[i] - m >= .35 * -m and t[i] - tm <= 350: return i
    return None
print(f"shape: Delta > +{UP}, then < -{DN}, then >= {BK} (mean of {SM} rows)   |  layer | shape trigger deg (ms) | up at deg | down at deg | cap trigger deg | shape - cap deg | rows")
res = []
for ly in sorted(L):
    x = L[ly]; t = np.array([float(r["t_rel_ms"]) for r in x]); deg = np.array([float(r["deg"]) for r in x]); dg = np.array([float(r["dg"]) for r in x]); D = np.array([float(r["Delta"]) if r["Delta"] else 0 for r in x]); D[0] = 0
    S = np.array([D[max(0, i - SM + 1):i + 1].mean() for i in range(len(D))])
    st = 0; iu = idn = it = None
    for i in range(len(S)):
        if st == 0 and S[i] > UP: st, iu = 1, i
        elif st == 1 and S[i] < -DN: st, idn = 2, i
        elif st == 2 and S[i] >= BK: it = i; break
    c = cap(x, t, dg, deg)
    res.append((ly, deg[it] if it is not None else np.nan, deg[c] if c is not None else np.nan))
    print(f"{ly:5d} | {('%.2f (%.0f)' % (deg[it], t[it])) if it is not None else 'none':>12} | {deg[iu] if iu is not None else float('nan'):5.1f} | {deg[idn] if idn is not None else float('nan'):5.1f} | {('%.2f' % deg[c]) if c is not None else 'none':>6} | {(deg[it]-deg[c]) if (it is not None and c is not None) else float('nan'):6.2f} | {len(x)}")
r = np.array(res); ok = ~np.isnan(r[:, 1]); both = ok & ~np.isnan(r[:, 2])
print(f"\nshape trigger on {ok.sum()} of {len(r)} layers (cap rule {(~np.isnan(r[:,2])).sum()}); layers 80-83: " + ", ".join(f"{int(q[0])}: " + ('none' if np.isnan(q[1]) else '%.1f deg' % q[1]) for q in r if q[0] >= 80))
print(f"shape - cap angle where both trigger: median {np.median(r[both,1]-r[both,2]):.2f} deg, range {np.min(r[both,1]-r[both,2]):.2f}..{np.max(r[both,1]-r[both,2]):.2f}")
print(f"shape trigger angle overall: median {np.nanmedian(r[:,1]):.1f}, range {np.nanmin(r[:,1]):.1f}..{np.nanmax(r[:,1]):.1f} deg")
