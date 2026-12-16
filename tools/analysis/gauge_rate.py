"""Read-only: poll the printer's live.json (port 3030, no login) and report the gauge reading rate.
Usage: gauge_rate.py [HOST] [SECONDS]
Reports: readings per second (live.json 'r' rows = what the app received), the reading spacing, and how
many readings repeat the previous value (runs of equal values = the board answered with a cached sample)."""
import json
import statistics
import sys
import time
import urllib.request

host = sys.argv[1] if len(sys.argv) > 1 else "192.168.0.44"
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 10
url = f"http://{host}:3030/tmp/sgweb/live.json"


def get():
    with urllib.request.urlopen(url, timeout=5) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


seen = {}
t0 = time.time()
while time.time() - t0 < secs:
    for row in get().get("r") or []:
        if isinstance(row, list) and len(row) >= 3:
            seen[row[0]] = row
    time.sleep(0.25)

if not seen:
    sys.exit("no readings in live.json 'r'")
seqs = sorted(seen)
rows = [seen[s] for s in seqs]
ts = [r[1] for r in rows]
vals = [r[2] for r in rows]
span = ts[-1] - ts[0]
print(f"readings: {len(rows)}, seq {seqs[0]}..{seqs[-1]} (missing {seqs[-1] - seqs[0] + 1 - len(rows)})")
print(f"rate: {(len(rows) - 1) / span:.2f} readings/s over {span:.1f} s")
d = [b - a for a, b in zip(ts, ts[1:])]
print(f"spacing: median {statistics.median(d) * 1000:.1f} ms, min {min(d) * 1000:.1f}, max {max(d) * 1000:.1f}")
runs, n = [], 1
for a, b in zip(vals, vals[1:]):
    if b == a:
        n += 1
    else:
        runs.append(n)
        n = 1
runs.append(n)
new = len(runs)
print(f"new values: {new} ({new / span:.2f}/s); repeats of the previous value: {len(vals) - new}")
hist = {}
for r in runs:
    hist[r] = hist.get(r, 0) + 1
print("run lengths (equal consecutive values):", dict(sorted(hist.items())))
print("first 40 values:", vals[:40])
