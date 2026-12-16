"""Replay of a Delta-based Dynamic Lift separation trigger on an annotated reltrace (reltrace_restfirst.py output) against the current detector (sgdl.c dl_det_feed: depth >= 100 g
and 2 consecutive rising readings by > 2 g; no-peel switch at 20 deg).
Delta rule: ARM = Delta > ARMG (the force falls fast), then DIP = the first Delta < 0, then TRIGGER = the first Delta > 0 after the dip. Usage: reltrace_dl_delta.py CSV [ARMG=10]"""
import csv, sys
import numpy as np
ARM = float(sys.argv[2]) if len(sys.argv) > 2 else 10
R = [r for r in csv.DictReader(open(sys.argv[1])) if r["layer"].lstrip("-").isdigit() and r["phase"] == "release"]
L = {}
for r in R: L.setdefault(int(r["layer"]), []).append(r)
out = []
for ly in sorted(L):
    x = L[ly]; deg = np.array([float(r["deg"]) for r in x]); dg = np.array([float(r["dg"]) for r in x]); D = np.array([float(r["Delta"]) for r in x]); g = np.array([float(r["g"]) for r in x])
    st = 0; tr = None
    for i in range(1, len(D)):
        if st == 0 and D[i] > ARM: st = 1
        elif st == 1 and D[i] < 0: st = 2
        elif st == 2 and D[i] > 0: tr = i; break
    # current detector
    pk = 0; prev = None; rising = 0; cur = None; n = 0
    for i in range(len(x)):
        if n == 0 or dg[i] < pk: pk = dg[i]; rising = 0
        elif dg[i] > prev + 2: rising += 1
        else: rising = 0
        prev = dg[i]; n += 1
        if cur is None and -pk >= 100 and rising >= 2: cur = i
    if cur is None:
        j = np.argmax(deg >= 20) if (deg >= 20).any() else None
        cur_deg, cur_kind = (deg[j] if j is not None else np.nan), "nopeel"
    else: cur_deg, cur_kind = deg[cur], "sep"
    pm = int(dg.argmin())
    out.append((ly, D[1:].max(), deg[tr] if tr else np.nan, cur_deg, cur_kind, deg[pm], st))
r = np.array([(a, b, c, d, f, s) for a, b, c, d, e, f, s in out])
print(f"ARM Delta > {ARM:g} g | layers {len(r)} | Delta trigger on {int((~np.isnan(r[:,2])).sum())} | current detector: separation seen on {sum(1 for o in out if o[4]=='sep')}, no-peel switch on {sum(1 for o in out if o[4]=='nopeel')}")
ok = ~np.isnan(r[:, 2]) & ~np.isnan(r[:, 3]); d = r[ok, 2] - r[ok, 3]
print(f"Delta trigger angle: median {np.nanmedian(r[:,2]):.1f} deg (range {np.nanmin(r[:,2]):.1f}..{np.nanmax(r[:,2]):.1f}); current detector switch angle: median {np.nanmedian(r[:,3]):.1f} (range {np.nanmin(r[:,3]):.1f}..{np.nanmax(r[:,3]):.1f})")
print(f"Delta trigger - current switch: median {np.median(d):+.1f} deg, range {d.min():+.1f}..{d.max():+.1f}; Delta earlier in {int((d<0).sum())} layers, later in {int((d>0).sum())}")
pre = r[~np.isnan(r[:, 2]) & (r[:, 2] < r[:, 4])]; print(f"Delta trigger BEFORE the force minimum (premature, force still falling): {len(pre)} layers: {[int(q[0]) for q in pre][:20]}")
nt = [int(q[0]) for q in r if np.isnan(q[2])]; print(f"no Delta trigger (peak Delta never > {ARM:g} or no dip/return): {len(nt)} layers {nt[:30]}")
print("layer | peak Delta | Delta trigger deg | current switch deg (kind) | force minimum deg")
for o in out[::max(1, len(out)//18)]: print(f"{o[0]:5d} | {o[1]:8.1f} | {('%.1f' % o[2]) if not np.isnan(o[2]) else 'none':>7} | {('%.1f' % o[3]) if not np.isnan(o[3]) else 'none':>6} ({o[4]}) | {o[5]:.1f}")
