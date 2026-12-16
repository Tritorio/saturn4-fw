"""Read-only: record the gauge at rest via the printer's live.json (port 3030, no login) and report noise vs averaging window.
Usage: idle_baseline.py OUT.csv [SECONDS=150] [HOST]
CSV: seq,t_unix,raw,g  (g = (raw - mean of the first 10 s) / K, K = live.json k). Report: per-reading rms, rms of non-overlapping block means
(0.5 / 1 / 2 / 5 / 10 s), Allan deviation, linear drift over the record."""
import json, math, statistics, sys, time, urllib.request
out = sys.argv[1]; secs = float(sys.argv[2]) if len(sys.argv) > 2 else 150; host = sys.argv[3] if len(sys.argv) > 3 else "192.168.0.44"
url = f"http://{host}:3030/tmp/sgweb/live.json"
def get():
    with urllib.request.urlopen(url, timeout=5) as r: return json.loads(r.read().decode("utf-8", "replace"))
seen = {}; t0 = time.time(); k = 100.252
while time.time() - t0 < secs:
    try:
        d = get(); k = d.get("k", k)
        for r in d.get("r") or []:
            if isinstance(r, list) and len(r) >= 3: seen[r[0]] = r
    except Exception as e: print("poll error", e, file=sys.stderr)
    time.sleep(0.25)
rows = [seen[s] for s in sorted(seen)]
t = [r[1] for r in rows]; raw = [r[2] for r in rows]
base = statistics.mean([v for tt, v in zip(t, raw) if tt - t[0] < 10])
g = [(v - base) / k for v in raw]
with open(out, "w") as f:
    f.write("seq,t_unix,raw,g\n")
    for r, gg in zip(rows, g): f.write(f"{r[0]},{r[1]:.3f},{r[2]},{gg:.4f}\n")
span = t[-1] - t[0]; n = len(rows)
print(f"{n} readings over {span:.1f} s = {(n-1)/span:.1f}/s, missing {rows[-1][0]-rows[0][0]+1-n}, K {k}")
# slope
tm = statistics.mean(t); gm = statistics.mean(g)
sl = sum((a - tm) * (b - gm) for a, b in zip(t, g)) / sum((a - tm) ** 2 for a in t)
print(f"mean {gm:+.3f} g (vs first 10 s), linear drift {sl*60:+.3f} g/min, per-reading rms {statistics.pstdev(g):.3f} g")
def blocks(w):
    out = []; i = 0
    while i < n:
        j = i
        while j < n and t[j] - t[i] < w: j += 1
        if t[min(j, n - 1)] - t[i] >= w * 0.98 and j > i: out.append(statistics.mean(g[i:j]))
        i = j
    return out
print("window | blocks | rms of block means | Allan dev (g)")
for w in (0.05, 0.5, 1, 2, 5, 10, 20):
    b = blocks(w)
    if len(b) < 3: continue
    adev = math.sqrt(sum((y - x) ** 2 for x, y in zip(b, b[1:])) / (2 * (len(b) - 1)))
    print(f"{w:5g}s | {len(b):4d} | {statistics.pstdev(b):.3f} | {adev:.3f}")
