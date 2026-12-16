"""Build an annotated release-trace CSV: per layer a first row with the plate at rest after the exposure (the last 'rest' row of the job log before the release was armed; if the
layer has no rest row, the last exposure row), then the release rows; adds the column Delta = g(previous row) - g (blank on each layer's first row) after g/dg and the column phase (rest / release) at the end.
Usage: reltrace_restfirst.py RELTRACE.csv JOBLOG.csv OUT.csv   (old library format: needs the job log)
       reltrace_restfirst.py RELTRACE.csv - OUT.csv   (new library format, which already has Delta and the rest rows: only adds dg = g - rest g for the analysis tools)   (JOBLOG = sglog/<job>.csv, RELTRACE = sglog/reltrace/<job>.csv, both from the printer)"""
import csv, sys
rt = list(csv.reader(open(sys.argv[1], newline="")))
if "phase" in rt[0]:       # new library format: layer,t_s,t_rel_ms,deg,g,Delta,raw,g_min,g_max,n,phase: add dg = g - g of the layer's rest row after g, so the analysis tools work
    h, d = rt[0], rt[1]; ig = h.index("g"); ip = h.index("phase")
    h.insert(ig + 1, "dg"); d.insert(ig + 1, "Force relative to the rest row of the layer, g")
    out = [h, d]; rest = {}
    for r in rt[2:]:
        if r and r[0].lstrip("-").isdigit() and r[ip] == "rest": rest[r[0]] = float(r[ig])
    for r in rt[2:]:
        if r and r[0].lstrip("-").isdigit(): r.insert(ig + 1, "%.1f" % (float(r[ig]) - rest.get(r[0], float(r[ig]))))
        out.append(r)
    csv.writer(open(sys.argv[3], "w", newline="")).writerows(out)
    print(f"new format: dg added, {len(out)} lines")
    sys.exit(0)
J = [] if sys.argv[2] == "-" else [r for r in csv.DictReader(open(sys.argv[2])) if r["layer"].isdigit() and r["t_s"].replace(".", "", 1).isdigit()]
h, d = rt[0], rt[1]
ix = {k: i for i, k in enumerate(h)}
if "Delta" in ix: sys.exit("input already has a Delta column: use the raw reltrace file")
dpos = ix["dg"] + 1
h.insert(dpos, "Delta"); d.insert(dpos, "Force drop between two consecutive rows, g: g of the previous row minus g of this row (positive = the force fell). Blank on the first row of each layer; on the first release row the previous row is the rest row")
h.append("phase"); d.append("Row source: rest = job-log row with the plate at rest after the exposure (Z not moving, before the lift; g = that 0.5 s row, g_min / g_max of the row, no raw / n), release = reltrace row of the lift")
ix = {k: i for i, k in enumerate(h)}
byl = {}
for r in J: byl.setdefault(int(r["layer"]), []).append(r)
groups = {}
for r in rt[2:]:
    if r and r[0].lstrip("-").isdigit(): groups.setdefault(int(r[0]), []).append(r)
out = [h, d]; nrest = 0; nexp = 0; miss = []
for ly, g in groups.items():
    for r in g: r.insert(dpos, "")
    f = g[0]; arm = float(f[ix["t_s"]]) - float(f[ix["t_rel_ms"]]) / 1000
    c = [r for r in byl.get(ly, []) if r["phase"] == "rest" and float(r["t_s"]) < arm]; ph = "rest"
    if not c: c = [r for r in byl.get(ly, []) if r["phase"] == "exposure" and float(r["t_s"]) < arm]; ph = "exposure(no rest row)"
    rest = max(c, key=lambda r: float(r["t_s"])) if c else None
    rows = list(g)
    if rest:
        base = float(f[ix["g"]]) - float(f[ix["dg"]])
        n = [""] * len(h); n[ix["layer"]] = str(ly); n[ix["t_s"]] = rest["t_s"]; n[ix["t_rel_ms"]] = "%.0f" % ((float(rest["t_s"]) - arm) * 1000); n[ix["deg"]] = "0"
        n[ix["g"]] = rest["g"]; n[ix["dg"]] = "%.1f" % (float(rest["g"]) - base); n[ix["g_min"]] = rest["g_min"]; n[ix["g_max"]] = rest["g_max"]; n[ix["phase"] - 0] = ""
        rows.insert(0, n); nrest += ph == "rest"; nexp += ph != "rest"
    else: miss.append(ly)
    for i, r in enumerate(rows):
        if len(r) < len(h): r.append("release")
        if i == 0 and rest: r[-1] = ph
        elif i > 0: r[dpos] = "%.1f" % (float(rows[i - 1][ix["g"]]) - float(r[ix["g"]]))
        out.append(r)
csv.writer(open(sys.argv[3], "w", newline="")).writerows(out)
print(f"layers {len(groups)}, rest rows {nrest}, exposure rows used instead {nexp}, no row {miss}, lines {len(out)}")
