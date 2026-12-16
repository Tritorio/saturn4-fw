"""Release trace analysis with a FIXED baseline: d = BASE - g for every row (default BASE = 331.2 g = the resting force before the release of layer 0).
Usage: reltrace_delta.py RELTRACE.csv [BASE=331.2] [OUT.png]. d > 0 = the force dropped below the baseline (pull on the plate).
Prints layer 0 row by row (t_rel_ms, deg, g, d) and a per-layer table: own resting force (first g of the release), peak of d (deepest g) and its angle, peak of dg (own baseline)."""
import csv, sys
import numpy as np
f = sys.argv[1]; B = float(sys.argv[2]) if len(sys.argv) > 2 else 331.2
rows = [(int(r["layer"]), float(r["t_rel_ms"]), float(r["deg"]), float(r["g"]), float(r["dg"])) for r in csv.DictReader(open(f)) if r["layer"].lstrip("-").isdigit()]
L = {}
for r in rows: L.setdefault(r[0], []).append(r)
print("layer 0, every row: t_rel_ms deg g d=%.1f-g" % B)
for ly, t, d, g, dg in L[0]: print(f"  {t:7.0f} {d:7.2f} {g:9.1f} {B - g:9.1f}")
print("\nper layer: layer | rest g (first row) | rest - %.1f | deepest g | peak d=%.1f-g | at deg | peak -dg (own baseline) | rows" % (B, B))
out = []
for ly in sorted(L):
    a = L[ly]; g = np.array([x[3] for x in a]); dg = np.array([x[4] for x in a]); deg = np.array([x[2] for x in a])
    i = int(g.argmin()); out.append((ly, g[0], g[i], deg[i], -dg.min()))
    print(f"{ly:5d} | {g[0]:8.1f} | {g[0]-B:+8.1f} | {g[i]:9.1f} | {B-g[i]:8.1f} | {deg[i]:6.1f} | {-dg.min():8.1f} | {len(a)}")
if len(sys.argv) > 3:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(13, 4.8))
    x0 = np.array([r[2] for r in L[0]]); ax[0].plot(x0, [B - r[3] for r in L[0]], color="#d62828", lw=1.4, marker=".", ms=3)
    ax[0].set_xlabel("tilt angle (deg)"); ax[0].set_ylabel(f"{B} - g (g)"); ax[0].set_title("Layer 0: drop below the 331.2 g baseline, every row"); ax[0].grid(alpha=.25)
    o = np.array(out); ax[1].plot(o[:, 0], B - o[:, 2], ".-", color="#d62828", label=f"fixed baseline {B} - deepest g"); ax[1].plot(o[:, 0], o[:, 4], ".-", color="#2a9d8f", label="own baseline (-min dg)")
    ax[1].set_xlabel("layer"); ax[1].set_ylabel("peak pull (g)"); ax[1].set_title("Peak pull per layer"); ax[1].legend(); ax[1].grid(alpha=.25)
    plt.tight_layout(); plt.savefig(sys.argv[3], dpi=105)
