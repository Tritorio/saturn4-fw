"""Plot a Z step test log (ztest_*.csv): top = whole record (0.5 s means, raw force with its drift + Z offset), bottom = the RISES only, detrended (10 s pre-window linear fit
extrapolated), aligned at the start of the move. Usage: ztest_plot.py CSV OUT.png"""
import csv, sys
import numpy as np, matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
K = 100.252
R = list(csv.DictReader(open(sys.argv[1])))
t = np.array([float(x["t_s"]) for x in R if x["kind"] == "r"]); g = np.array([int(x["raw"]) / K for x in R if x["kind"] == "r"]); g -= g[:500].mean()
ev = [(float(x["t_s"]), x["phase"], x["note"], float(x["z_mm"])) for x in R if x["kind"] == "e"]
def bin_(w):
    e = np.arange(t[0], t[-1], w); i = np.digitize(t, e) - 1
    return e + w / 2, np.array([g[i == k].mean() if (i == k).any() else np.nan for k in range(len(e))])
fig, (a, b, c) = plt.subplots(3, 1, figsize=(12, 10), gridspec_kw={"height_ratios": [2.2, 1, 2]})
a.plot(t, g, color="#9bb", lw=.4, label="every reading"); tb, gb = bin_(0.5); a.plot(tb, gb, color="#1d6fa5", lw=1.1, label="0.5 s mean")
a.set_ylabel("force (g, + = down)"); a.set_title("Z step test, plate in air at 50 mm: whole record (gauge drift is the warm-up after the power cycle)"); a.grid(alpha=.25); a.legend(loc="upper right")
zt = [(e[0], e[3]) for e in ev]; zz = [(0, ev[0][3])]
for te, ph, n, z in ev:
    if n.startswith("move"): zz += [(te, z)]
    if n == "arrived": zz += [(te, z)]
b.step([p[0] for p in zz], [p[1] - ev[0][3] for p in zz], where="post", color="#d62828"); b.set_ylabel("Z - 50 (mm)"); b.set_xlabel("s"); b.set_xlim(a.get_xlim()); b.grid(alpha=.25)
for te, ph, n, z in ev:
    if n.startswith("move") and ph == "up": a.axvspan(te, te + 1.3, color="#d62828", alpha=.25)
col = {0.1: "#2a9d8f", 0.2: "#d62828"}
for i, (te, ph, n, z) in enumerate(ev):
    if ph != "up" or not n.startswith("move"): continue
    m = (t > te - 10) & (t < te - 0.2); cf = np.polyfit(t[m], g[m], 1); dz = round(float(n.split()[2]) - z, 1)
    arr = next(e for e in ev[i + 1:] if e[2] == "arrived")[0] - te
    w = (t > te - 3) & (t < te + 8); u = t[w] - te; d = g[w] - np.polyval(cf, t[w])
    c.plot(u, d, color=col[dz], lw=.3, alpha=.35)
    k = np.arange(-3, 8, 0.5); mm = [d[(u >= x) & (u < x + 0.5)].mean() for x in k]; c.plot(k + .25, mm, color=col[dz], lw=1.6, label=f"+{dz} mm" if (te, dz) == next((q for q in [(e[0], round(float(e[2].split()[2]) - e[3], 1)) for e in ev if e[1] == 'up' and e[2].startswith('move')] if q[1] == dz)) else None)
    c.axvline(arr, color=col[dz], ls=":", lw=.8)
c.axvline(0, color="k", lw=.8); c.axhline(0, color="k", lw=.4); c.set_xlabel("s after the start of the rise (dotted = arrival; thin = readings, thick = 0.5 s means)")
c.set_ylabel("force change vs standing still (g)"); c.set_title("The 4 rises, drift removed"); c.set_ylim(-4, 4); c.legend(); c.grid(alpha=.25)
plt.tight_layout(); plt.savefig(sys.argv[2], dpi=105)
