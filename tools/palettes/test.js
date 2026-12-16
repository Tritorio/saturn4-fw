// coverage + contrast of the generated palettes against the page's own variable set
const fs = require("fs");
const html = fs.readFileSync(__dirname + "/../../mods/customer/mod/www/index.html", "utf8");
const dark = html.slice(html.indexOf(":root {") , html.indexOf(':root[data-theme="light"]'));
const names = [...new Set([...dark.matchAll(/(--[a-z0-9-]+):/g)].map(m => m[1]))];
global.window = global; global.document = {documentElement: {style: {setProperty() {}, removeProperty() {}}, dataset: {}}}; global.localStorage = {getItem() { return null; }, setItem() {}};
require("./palettes.js");
const S = global.SGPAL; let bad = 0;
console.log("page variables:", names.length);
const pairs = [["--ink", "--bg", 7], ["--ink", "--card", 7], ["--ink2", "--card", 4.5], ["--muted", "--card", 4.5], ["--gtxt", "--card", 4.5], ["--cblue", "--card", 4.5], ["--warn", "--card", 3], ["--errtxt", "--card", 4.5], ["--pu", "--card", 4.5],
  ["--orange", "--card", 3], ["--gtxt2", "--onbg", 4.5], ["--lotagtxt", "--lotag", 4.5], ["--hitagtxt", "--hitag", 4.5], ["--exbantxt", "--cbg", 4.5], ["--mnotetxt", "--warnbg", 4.5], ["--knobon", "--swon", 3]];
for (const p of S.list) for (const mode of ["light", "dark"]) {
  const v = S.vars(p, mode), miss = names.filter(n => !(n in v)), extra = Object.keys(v).filter(n => !names.includes(n));
  const low = pairs.map(([a, b, m]) => [a, b, m, S.cr(v[a].slice(0, 7), v[b].slice(0, 7))]).filter(x => x[3] < x[2]);
  console.log((p.k + " " + mode).padEnd(18), "missing", miss.length ? miss.join(",") : "none", "| extra", extra.length ? extra.join(",") : "none", "| low contrast:", low.length ? low.map(x => x[0] + " on " + x[1] + " " + x[3].toFixed(1) + " (<" + x[2] + ")").join("; ") : "none");
  bad += miss.length;
}
process.exit(bad ? 1 : 0);
