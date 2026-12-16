"""Analysis of the 'Delta' column (G) of an annotated release trace (reltrace CSV with an extra column Delta = g(previous row) - g(this row), blank on the first row of a
layer): per layer the peak of Delta (steepest drop between two readings, g per reading and g/s), where it happens (t_rel_ms, deg), where the drop ends (first Delta <= 0 after the peak
= the deepest g) and its depth. Usage: reltrace_delta_col.py CSV [OUT.png]"""
import csv, sys
import numpy as np
R = list(csv.DictReader(open(sys.argv[1])))
rows = [r for r in R if r["layer"].lstrip("-").isdigit()]
L = {}
for r in rows: L.setdefault(int(r["layer"]), []).append(r)
bad = 0
for ly, a in L.items():
    for p, q in zip(a, a[1:]):
        if q["Delta"] != "" and abs(float(p["g"]) - float(q["g"]) - float(q["Delta"])) > 0.15: bad += 1
print(f"check Delta = g(prev) - g(this): {bad} rows differ by > 0.15 g")
print("layer | peak Delta g/reading | g/s | at ms | at deg | g at that row | first Delta<=0 (deepest g) at deg | deepest g | rows")
out = []
for ly in sorted(L):
    a = L[ly]; d = np.array([float(x["Delta"]) if x["Delta"] != "" else np.nan for x in a]); t = np.array([float(x["t_rel_ms"]) for x in a]); deg = np.array([float(x["deg"]) for x in a]); g = np.array([float(x["g"]) for x in a])
    i = int(np.nanargmax(d)); dt = (t[i] - t[i - 1]) / 1000
    j = next((k for k in range(i + 1, len(d)) if d[k] <= 0), None)
    out.append((ly, d[i], d[i] / dt, deg[i], deg[j] if j else np.nan, g[j] if j else np.nan))
    print(f"{ly:5d} | {d[i]:7.1f} | {d[i]/dt:7.0f} | {t[i]:6.0f} | {deg[i]:6.2f} | {g[i]:8.1f} | {('%.2f' % deg[j]) if j else '-':>7} | {('%.1f' % g[j]) if j else '-':>8} | {len(a)}")
if len(sys.argv) > 2:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(16, 4.6))
    a0 = L[0]; ax[0].plot([float(x["deg"]) for x in a0[1:]], [float(x["Delta"]) for x in a0[1:]], ".-", color="#d62828", lw=1, ms=3); ax[0].axhline(0, color="k", lw=.5)
    ax[0].set_xlabel("tilt angle (deg)"); ax[0].set_ylabel("Delta = g(prev) - g (g per reading)"); ax[0].set_title("Layer 0: Delta per row"); ax[0].grid(alpha=.25)
    o = np.array(out); ax[1].plot(o[:, 0], o[:, 1], ".-", color="#1d6fa5"); ax[1].set_xlabel("layer"); ax[1].set_ylabel("peak Delta (g per reading)"); ax[1].set_title("Steepest drop per layer"); ax[1].grid(alpha=.25)
    ax[2].plot(o[:, 0], o[:, 3], ".", color="#d62828", label="angle of the peak Delta"); ax[2].plot(o[:, 0], o[:, 4], ".", color="#2a9d8f", label="angle where the drop ends (Delta <= 0)")
    ax[2].set_xlabel("layer"); ax[2].set_ylabel("tilt angle (deg)"); ax[2].set_ylim(0, 30); ax[2].legend(); ax[2].set_title("Where it happens"); ax[2].grid(alpha=.25)
    plt.tight_layout(); plt.savefig(sys.argv[2], dpi=105)
