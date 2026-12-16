"""Z step test report (sglog/ztest/ztest_*.csv from the lib's "ztest start"): analyses ONLY the Z rises (phase 'up'), the returns are ignored.
Usage: ztest_report.py CSV [OUT.png]
Per rise: the force (g, + = pressing down, (raw - baseline)/K) in a window around the move: pre-move mean (5 s before the move start (plate standing still; a slope above 0.05 g/s flags DRIFTING)), the transient during
and after the rise (extreme value, its time after the move start, its time after arrival), the plateau 6..max s after arrival, the settle time (the first
time after arrival from which the 0.5 s mean stays within 0.15 g of the plateau), the step = plateau - pre. Rises of equal size are also averaged.
Baseline noise for comparison: tools/analysis/idle_baseline.py. K = 100.252 (app units)."""
import csv, math, statistics, sys
K = 100.252
rows = list(csv.DictReader(open(sys.argv[1])))
rd = [(float(r["t_s"]), int(r["raw"]), r["phase"], int(r["step"]), float(r["z_mm"])) for r in rows if r["kind"] == "r"]
ev = [(float(r["t_s"]), r["phase"], int(r["step"]), r["note"], float(r["z_mm"])) for r in rows if r["kind"] == "e"]
base = statistics.mean(v for t, v, p, s, z in rd if p == "base")
g = [(t, (v - base) / K) for t, v, p, s, z in rd]
def win(a, b): return [x for t, x in g if a <= t < b]
def mean_(a, b):
    w = win(a, b); return statistics.mean(w) if w else float("nan")
res = []
for i, (t, ph, st, note, z) in enumerate(ev):
    if not note.startswith("move to") or ph != "up": continue
    arr = next((e for e in ev[i + 1:] if e[3] == "arrived"), None)
    nxt = next((e for e in ev[i + 1:] if e[3].startswith("move to")), None)
    if not arr: continue
    z0 = next((e[4] for e in reversed(ev[:i + 1]) if e[3].startswith("start")), ev[0][4])
    end = nxt[0] if nxt else arr[0] + 12
    pw = [(tt, x) for tt, x in g if t - 10 <= tt < t - 0.2]          # the plate standing still: the 10 s before the rise
    tf = [a for a, b in pw]; mt = statistics.mean(tf); mg = statistics.mean(b for a, b in pw)
    dr = sum((a - mt) * (b - mg) for a, b in pw) / sum((a - mt) ** 2 for a, b in pw)   # drift g/s (warm-up of the gauge board after a power cycle can be 0.05 g/s)
    fit = lambda tt: mg + dr * (tt - mt)                              # linear drift extrapolated through the rise
    pre = 0.0
    pw = [(tt, x - fit(tt)) for tt, x in pw]
    pre_sl = dr
    seg = [(tt, x - fit(tt)) for tt, x in g if t <= tt < end]
    if not seg: continue
    # the transient = the 0.5 s mean of the rise window (start .. arrival + 3 s) with the largest deviation (a single reading is 0.66 g rms)
    cand = [(tt, statistics.mean(x for t2, x in seg if tt <= t2 < tt + 0.5)) for tt, _ in seg if tt < arr[0] + 3 and tt + 0.5 <= end]
    ex = max(cand, key=lambda p: abs(p[1]))
    pl = statistics.mean(x for tt, x in seg if tt >= arr[0] + 6) if any(tt >= arr[0] + 6 for tt, x in seg) else float('nan')
    plat = pl - pre
    settle = None
    for tt, _ in seg:
        if tt < arr[0]: continue
        if all(abs(statistics.mean(x for tt2, x in seg if u <= tt2 < u + 0.5) - pl) < 0.15 for u in [tt + 0.5 * k for k in range(0, 6) if tt + 0.5 * k + 0.5 < end]):
            settle = tt - arr[0]; break
    dz = float(note.split()[2]) - z    # the size of the rise: target - the position at the move start (also when the pattern is mirrored: down first)
    res.append(dict(pre_sl=pre_sl, step=st, dz=dz, t0=t, dur=arr[0] - t, pre=pre, ext=ex[1], t_ext=ex[0] - t, plat=plat, settle=settle, seg=[(tt - t, x) for tt, x in seg]))
print(f"baseline (plate still, {sum(1 for r in rd if r[2]=='base')} readings): mean {base:.0f} raw, rms {statistics.pstdev([x for tt,x in g if tt < ev[1][0]]):.3f} g")
print("rise | dz mm | move s | still g (drift g/s) | largest 0.5 s mean g (t after start s) | plateau step g | settle s")
for r in res:
    print(f"{r['step']:4d} | {r['dz']:.3f} | {r['dur']:.2f} | {r['pre']:+.2f} ({r['pre_sl']:+.3f}){' DRIFTING' if abs(r['pre_sl']) > 0.05 else ''} | {r['ext']:+.2f} ({r['t_ext']:.2f}) | {r['plat']:+.2f} | {'-' if r['settle'] is None else format(r['settle'],'.1f')}")
for d in sorted(set(round(r["dz"], 2) for r in res)):
    s = [r for r in res if round(r["dz"], 2) == d]
    print(f"dz {d}: n={len(s)}, extreme {statistics.mean(r['ext'] for r in s):+.2f} g, plateau step {statistics.mean(r['plat'] for r in s):+.2f} g")
if len(sys.argv) > 2:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(11, 5)); cm = {0.1: "#2a9d8f", 0.2: "#d62828"}
    for r in res:
        ax.plot([a for a, b in r["seg"]], [b for a, b in r["seg"]], lw=.8, color=cm.get(round(r["dz"], 1), "gray"), alpha=.8, label=f"+{r['dz']:.1f} mm" if r is next(q for q in res if round(q['dz'],1)==round(r['dz'],1)) else None)
        ax.axvline(r["dur"], color=cm.get(round(r["dz"], 1), "gray"), ls=":", lw=.8)
    ax.axhline(0, color="k", lw=.5); ax.set_xlabel("s after the start of the rise (dotted = arrival)"); ax.set_ylabel("force change vs the plate standing still (5 s before) (g, + = down)")
    ax.set_title("Z rise at the Dynamic Lift speed: gauge response (returns ignored)"); ax.legend(); ax.grid(alpha=.25); plt.tight_layout(); plt.savefig(sys.argv[2], dpi=110)
