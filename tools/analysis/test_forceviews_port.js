// node test: the JavaScript data preparation of forceviews.html (buildData) against the Python one (force_views.py)
//   node tools/analysis/test_forceviews_port.js JOB.csv RELTRACE.csv PYTHON_PAGE.html
const fs = require("fs");
const [job, rtf, pypage] = process.argv.slice(2);
const html = fs.readFileSync(__dirname + "/../../mods/customer/mod/www/forceviews.html", "utf8");
const i = html.indexOf("function buildData"), j = html.indexOf("(function () {", i);
const buildData = new Function(html.slice(i, j) + "\nreturn buildData;")();
const py = fs.readFileSync(pypage, "utf8");
const a = py.indexOf("const D=") + 8, b = py.indexOf(";\nconst COL", a);
const P = JSON.parse(py.slice(a, b));
const txt = job.replace(/\.csv$/, ".txt");
const J = buildData(fs.readFileSync(job, "utf8"), fs.readFileSync(rtf, "utf8"), fs.existsSync(txt) ? fs.readFileSync(txt, "utf8") : "", P.name);
let bad = 0;
const near = (x, y, tol) => (x == null && y == null) || (x != null && y != null && Math.abs(x - y) <= tol);
const chk = (what, ok, extra) => { if (!ok) { bad++; console.log("DIFF", what, extra || ""); } };
for (const k of ["t", "ly", "ph", "g", "lo", "hi"]) chk(k + " length", J[k].length === P[k].length, J[k].length + " vs " + P[k].length);
for (const k of ["t", "ly", "ph", "g", "lo", "hi"]) { let n = 0; for (let m = 0; m < P[k].length; m++) if (!near(J[k][m], P[k][m], 1e-9)) n++; chk(k + " values", n === 0, n + " differ"); }
chk("meta", JSON.stringify(J.meta) === JSON.stringify(P.meta), JSON.stringify(J.meta) + " vs " + JSON.stringify(P.meta));
chk("layers count", J.layers.length === P.layers.length);
let nl = 0;
for (let m = 0; m < P.layers.length; m++) for (const k of ["ly", "t0", "t1", "bw", "br", "peel", "push", "drift", "rpeel", "mpeel"]) {
  const x = J.layers[m][k], y = P.layers[m][k];
  if (!near(x === undefined ? null : x, y === undefined ? null : y, 1e-6)) { nl++; if (nl < 6) console.log("layer", P.layers[m].ly, k, x, y); }
}
chk("layer fields", nl === 0, nl + " differ");
const lk = Object.keys(P.rt).length; chk("rt layers", Object.keys(J.rt).length === lk, Object.keys(J.rt).length + " vs " + lk);
let nr = 0, rows = 0;
for (const L of Object.keys(P.rt)) { const p = P.rt[L], q = J.rt[L]; if (!q) { nr++; continue; }
  chk("rt " + L + " n", q.g.length === p.g.length);
  for (const k of ["t", "d", "g", "lo", "hi"]) for (let m = 0; m < p[k].length; m++) { rows++; if (!near(q[k][m], p[k][m], 0.0101)) nr++; }
  if (!near(q.b, p.b, 0.0101)) nr++; }
chk("rt values", nr === 0, nr + " differ of " + rows);
console.log(bad ? "FAILED " + bad : "OK: " + J.t.length + " rows, " + J.layers.length + " layers, " + lk + " release traces identical to the Python version");
process.exit(bad ? 1 : 0);
