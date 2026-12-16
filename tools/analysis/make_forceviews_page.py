#!/usr/bin/env python3
"""Builds the printer-hosted Force views page: mods/customer/mod/www/forceviews.html  (run after every change of force_views.py).
  make_forceviews_page.py [OUT.html]
The charts, the trigger detector and the layer table are the template of force_views.py (one source); only the data preparation is ported to JavaScript
(buildData below = the Python part of force_views.py: baselines, peel / push / drift per layer, release trace), so the page loads a job's CSV and release trace
itself:   forceviews.html?job=<job log name>   (the dashboard's Print job history opens it in a new window), or pick / drop the files on a PC.
The JS port is checked against the Python output by tools/analysis/test_forceviews_port.js (node)."""
import os, sys
here = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "..", "mods", "customer", "mod", "www", "forceviews.html")
src = open(os.path.join(here, "force_views.py")).read()
i = src.index('HTML = r"""') + len('HTML = r"""')
j = src.index('</body></html>"""', i) + len('</body></html>')
tpl = src[i:j]
assert "const D=__DATA__;" in tpl and "addEventListener('resize',draw);draw();\n</script>" in tpl
tpl = tpl.replace("const D=__DATA__;", "window.__start=function(D){", 1)
tpl = tpl.replace("addEventListener('resize',draw);draw();\n</script>", "addEventListener('resize',draw);draw();};\n</script>\n__LOADER__", 1)
tpl = tpl.replace('<h1>Force views <span class="m" id="nm"></span></h1>', '''<h1>Force views <span class="m" id="nm"></span></h1>
<div class="ctl" id="loadbar"><span id="ldmsg" class="m">Loading &hellip;</span>
 <span id="pick" hidden>Job log <input type="file" id="fcsv" accept=".csv" style="width:210px"> release trace (optional) <input type="file" id="frt" accept=".csv" style="width:210px"> <button id="fgo">Open</button>
 <span class="m">or drop the files on this page</span></span></div>''', 1)
LOADER = r'''<script>
function buildData(jobText, rtText, txtText, name) {
  const PH = ["start", "calibrate", "probe", "level", "wait", "exposure", "rest", "lift", "drop", "settle"];
  const meta = {};
  (txtText || "").split(/\r?\n/).forEach(l => { for (const k of ["ref_calibrate", "k", "print_file"]) if (l.startsWith(k + "=")) meta[k] = l.slice(l.indexOf("=") + 1).split(" (")[0].trim(); });
  const lines = jobText.split(/\r?\n/), hdr = lines[0].split(","), ix = {};
  hdr.forEach((n, i) => { ix[n] = i; });
  const rows = [];
  for (let k = 2; k < lines.length; k++) {               // line 1 = the column descriptions
    if (!lines[k]) continue;
    const x = lines[k].split(","), t = parseFloat(x[ix.t_s]), g = parseFloat(x[ix.g]);
    if (isNaN(t) || isNaN(g)) continue;
    const fl = n => { const v = parseFloat(x[ix[n]]); return isNaN(v) ? g : v; }, ly = x[ix.layer];
    rows.push({t: t, ly: /^\d+$/.test(ly) ? parseInt(ly, 10) : -1, ph: PH.indexOf(x[ix.phase]), g: g, lo: fl("g_min"), hi: fl("g_max")});
  }
  if (!rows.length) throw new Error("no data rows in the job log");
  const by = {}, P = {};
  rows.forEach((w, i) => { if (w.ly >= 0) (by[w.ly] = by[w.ly] || []).push(i); });
  PH.forEach((n, i) => { P[n] = i; });
  const meanLast = (ixs, phase, n) => { const sel = ixs.filter(i => rows[i].ph === P[phase]).map(i => rows[i].g).slice(-(n || 3)); return sel.length ? sel.reduce((a, b) => a + b, 0) / sel.length : null; };
  const layers = [];
  Object.keys(by).map(Number).sort((a, b) => a - b).forEach(ly => {
    const ixs = by[ly], bw = meanLast(ixs, "wait"); let br = meanLast(ixs, "rest");
    const lift = ixs.filter(i => rows[i].ph === P.lift);
    if (br === null && lift.length) { const pre = ixs.filter(i => i < lift[0]).map(i => rows[i].g).slice(-2); br = pre.length ? pre.reduce((a, b) => a + b, 0) / pre.length : null; }
    const win = ixs.filter(i => [P.lift, P.drop, P.settle].includes(rows[i].ph));
    const d = {ly: ly, t0: rows[ixs[0]].t, t1: rows[ixs[ixs.length - 1]].t, bw: bw, br: br};
    if (win.length && br !== null) { d.peel = br - Math.min(...win.map(i => rows[i].lo)); d.push = Math.max(...win.map(i => rows[i].hi)) - br; }
    if (bw !== null && br !== null) d.drift = br - bw;
    layers.push(d);
  });
  let rt = null;
  if (rtText) {
    rt = {};
    const L = rtText.split(/\r?\n/), jx = {};
    L[0].split(",").forEach((n, i) => { jx[n] = i; });
    const r1 = v => Math.round(v * 10) / 10, r2 = v => Math.round(v * 100) / 100;
    const rb = {};            // library format of 2026-11-18 (no dg column, a phase column): the layer's "rest" row = the force before the release = the baseline
    for (let k = 2; k < L.length; k++) {
      if (!L[k]) continue;
      const x = L[k].split(","), ly = parseInt(x[jx.layer], 10), t = parseFloat(x[jx.t_rel_ms]), dg = parseFloat(x[jx.deg]), g = parseFloat(x[jx.g]), d2 = jx.dg === undefined ? 0 : parseFloat(x[jx.dg]);
      if ([ly, t, dg, g, d2].some(isNaN)) continue;
      if (jx.phase !== undefined && x[jx.phase] === "rest") { rb[ly] = g; continue; }
      const lo = x[jx.g_min] ? parseFloat(x[jx.g_min]) : g, hi = x[jx.g_max] ? parseFloat(x[jx.g_max]) : g;
      if (isNaN(lo) || isNaN(hi)) continue;
      const q = rt[ly] || (rt[ly] = {t: [], d: [], g: [], lo: [], hi: [], b: jx.dg === undefined ? (rb[ly] !== undefined ? rb[ly] : g) : g - d2});
      q.t.push(Math.round(t)); q.d.push(r2(dg)); q.g.push(r1(g)); q.lo.push(r1(lo)); q.hi.push(r1(hi));
    }
    layers.forEach(d => { const q = rt[d.ly]; if (q && q.g.length) { d.rpeel = q.b - q.lo.reduce((a, b) => Math.min(a, b), 1e99); d.mpeel = q.b - q.g.reduce((a, b) => Math.min(a, b), 1e99); } });
    Object.keys(rt).forEach(k => { rt[k].b = r1(rt[k].b); });
  }
  return {name: name, meta: meta, PH: PH, t: rows.map(w => w.t), ly: rows.map(w => w.ly), ph: rows.map(w => w.ph), g: rows.map(w => w.g), lo: rows.map(w => w.lo), hi: rows.map(w => w.hi), layers: layers, rt: rt};
}
(function () {
  const SGLOG = "/media/mmcblk0p2/sglog/", $ = i => document.getElementById(i), msg = t => { $("ldmsg").textContent = t; };
  let started = false;
  function go(D) { if (started) return; started = true; $("loadbar").hidden = true; document.title = "Force views · " + D.name; window.__start(D); }
  async function get(u) { const r = await fetch(u, {cache: "no-store"}); if (!r.ok) throw new Error(u + " -> " + r.status); return r.text(); }
  async function bootJob(name) {
    try {
      msg("Loading " + name + " …");
      const csv = await get(SGLOG + encodeURIComponent(name));
      let rt = null, txt = "";
      try { rt = await get(SGLOG + "reltrace/" + encodeURIComponent(name)); } catch (e) { /* no release trace for this job */ }
      try { txt = await get(SGLOG + encodeURIComponent(name.replace(/\.csv$/, ".txt"))); } catch (e) {}
      go(buildData(csv, rt, txt, name));
    } catch (e) { msg("Could not load: " + e.message); $("pick").hidden = false; }
  }
  const rd = f => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsText(f); });
  async function files(list) {
    try {
      let job = null, rt = null;
      for (const f of list) { if (/^(reltrace_|rt_)/.test(f.name)) rt = f; else if (!job && /\.csv$/.test(f.name)) job = f; }
      if (!job) return msg("Pick the job log CSV first.");
      go(buildData(await rd(job), rt ? await rd(rt) : null, "", job.name));
    } catch (e) { msg("Could not read the files: " + e.message); }
  }
  $("fgo").onclick = () => files([$("fcsv").files[0], $("frt").files[0]].filter(Boolean));
  addEventListener("dragover", e => e.preventDefault());
  addEventListener("drop", e => { e.preventDefault(); files([...e.dataTransfer.files]); });
  const job = new URLSearchParams(location.search).get("job");
  if (job) bootJob(job); else { msg("Choose a job log of the printer (sglog) and, if you have it, its release trace."); $("pick").hidden = false; }
})();
</script>'''
tpl = tpl.replace("__LOADER__", LOADER, 1)
tpl = tpl.replace("<title>Force views</title>", "<title>Force views</title>", 1)
open(out, "w").write(tpl)
print("wrote", os.path.normpath(out), len(tpl), "bytes")
