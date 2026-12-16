/* Colour palettes of the dashboard: every CSS variable of the theme is generated from a short definition, so a palette is ~10 colours.
 * Palettes: 9 Coolors palettes (hex codes from the user) + Stellar Admin Pro (bootstrapdash.com, exact). Every palette works in BOTH modes (bright / dark):
 * the sun / moon button switches the mode inside the palette; the page and card backgrounds are a light tint / dark shade of the palette's base colour.
 * Roles the palette does not contain (purple, warn, bad, orange, ...) are generic colours chosen to fit; they are marked (g). */
(function () {
  const hex = h => { h = h.replace("#", ""); if (h.length === 3) h = h.split("").map(c => c + c).join(""); return [0, 2, 4].map(i => parseInt(h.substr(i, 2), 16)); };
  const toh = a => "#" + a.map(v => Math.max(0, Math.min(255, Math.round(v))).toString(16).padStart(2, "0")).join("");
  const mix = (a, b, t) => { const x = hex(a), y = hex(b); return toh(x.map((v, i) => v + (y[i] - v) * t)); };
  const alpha = (a, t) => a + Math.round(t * 255).toString(16).padStart(2, "0");
  const lum = h => { const c = hex(h).map(v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); }); return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]; };
  const cr = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
  const ensure = (fg, bg, min, toward) => { let c = fg; for (let i = 0; i < 24 && cr(c, bg) < min; i++) c = mix(c, toward, .12); return c; };
  const onTxt = c => cr(c, "#ffffff") >= cr(c, "#0b0b0b") ? "#ffffff" : "#0b0b0b";   // the better of white / black on this colour
  // p: mode, bg (page), card, ink (text), accent (the "green" role: switches, ON, charts), accent2 (the "blue" role), purple, warn (yellow role), bad (red role), orange
  // background of a mode: an exact one from the source (p.light / p.dark = {bg, card, ink}), else a light TINT of the palette's base colour for the bright theme
  // and a dark SHADE of it for the dark theme
  function surfaces(p, mode) {
    const o = p[mode];
    if (o) return o;
    const base = p.base || p.accent;
    if (mode === "dark") { const bg = mix("#000000", base, .13), card = mix(bg, "#ffffff", .06); return {bg: bg, card: card, ink: mix("#ffffff", base, .07)}; }
    return {bg: mix("#ffffff", base, .1), card: mix("#ffffff", base, .02), ink: mix("#0a0d14", base, .16)};
  }
  function vars(p, mode) {
    mode = mode || "dark";
    const sf = surfaces(p, mode), dark = mode === "dark", ink = sf.ink, card = sf.card, bg = sf.bg, toward = ink;
    const card2 = mix(card, ink, .05), line = mix(card, ink, .12), muted = ensure(mix(ink, card, .45), card, 4.5, ink), ink2 = mix(ink, card, .28), ink3 = mix(ink, card, .12);
    const acc = p.accent, acct = ensure(acc, card, 4.5, toward), acc2 = p.accent2, acc2t = ensure(acc2, card, 4.5, toward), pu = ensure(p.purple, card, 4.5, toward);
    const wr = p.warn, wrt = ensure(wr, card, 3, toward), bad = p.bad, errtxt = ensure(bad, card, 4.5, toward), org = ensure(p.orange, card, 3, toward);
    const warnbg = mix(card, wr, .16), cbg = mix(card, wr, .22), lotag = mix(card, acc2, .2), hitag = mix(card, p.orange, .22), dangerbg = mix(card, bad, .18);
    return {
      "--bg": bg, "--card": card, "--card2": card2, "--line": line, "--ink": ink, "--ink2": ink2, "--muted": muted, "--green": acc, "--green-deep": mix(acc, "#000000", .25),
      "--blue": acc2t, "--grey": mix(card, ink, .2), "--warn": wrt, "--bad": bad, "--gfill": acc, "--gtxt": acct, "--swon": acc, "--swoff": mix(card, ink, .3),
      "--knob": dark ? ink2 : "#ffffff", "--knobon": onTxt(acc), "--onacc": onTxt(acc), "--warnfill": wr, "--bgimg": "none", "--thumbbg": card2, "--thumbbg2": card2, "--cardbd": line,
      "--fill1": mix(card, ink, .08), "--btnbg": mix(card, ink, .1), "--btnhov": mix(card, ink, .16), "--pilltxt": muted, "--pillbd": alpha(muted, .4),
      "--onbg": mix(card, acc, .2), "--onbg2": mix(card, acc, .18), "--onbg3": mix(card, acc, .22), "--gtxt2": ensure(acc, mix(card, acc, .22), 4.5, toward), "--gbd": alpha(acct, .4),
      "--selsub": mix(acct, ink, .35), "--seltag": acct, "--pu": pu, "--pubg": mix(card, pu, .18), "--cblue": acc2t, "--bluebg": mix(card, acc2, .15),
      "--lobg": mix(card, acc2, .12), "--dlo": mix(card, acc2, .25), "--dhi": mix(card, p.orange, .22), "--dpu": mix(card, pu, .25), "--hibg": mix(card, p.orange, .15),
      "--lotag": lotag, "--lotagtxt": ensure(acc2, lotag, 4.5, toward), "--hitag": hitag, "--hitagtxt": ensure(p.orange, hitag, 4.5, toward), "--errtxt": errtxt,
      "--dangerbg": dangerbg, "--errbg": mix(card, bad, .12), "--orange": org, "--cyellow": wrt, "--yline": alpha(wrt, .55), "--yline2": alpha(wrt, .53),
      "--warnbgb": warnbg, "--warnbg": warnbg, "--cbg": cbg, "--cbg2": cbg, "--mbg": warnbg, "--exbantxt": ensure(wr, cbg, 4.5, toward), "--mnotetxt": ensure(wr, warnbg, 4.5, toward),
      "--cgreen": ensure(acc, card, 3, toward), "--ringtrack": alpha(acc, .13), "--muted2": muted, "--ink3": ink3, "--axis": mix(card, ink, .38), "--grid": mix(card, ink, .1),
      "--axis2": mix(card, ink, .45), "--bd2": mix(card, ink, .17), "--bd3": mix(card, ink, .24), "--input": dark ? mix(bg, card, .5) : bg, "--input2": bg,
      "--tipbg": alpha(card, .93), "--backdrop": dark ? "#000000aa" : "#00000066", "--st0": acc2t, "--st1": ensure(mix(acc, acc2, .5), card, 3, toward), "--st2": muted, "--st3": pu, "--st4": wrt
    };
  }
  const G = {purple: "#8a63d2", warn: "#e0a100", bad: "#e5484d", orange: "#ee7a2f"};   // (g) generic fallbacks for roles a palette has no colour for
  const pal = (k, n, base, o) => Object.assign({k: k, n: n, base: base}, G, o);
  const P = [
    // Coolors palettes (user's list); accent = the "green" role (switches, ON, charts), accent2 = the "blue" role
    pal("oceanbreeze", "Ocean Breeze", "#0077b6", {accent: "#00b4d8", accent2: "#0077b6"}),
    pal("sunsetbliss", "Sunset Bliss", "#8f2d56", {accent: "#218380", accent2: "#73d2de", purple: "#8f2d56", warn: "#ffbc42", bad: "#d81159"}),
    pal("cherryblossom", "Cherry Blossom", "#6d7275", {accent: "#c20114", accent2: "#6d7275", bad: "#e0561b"}),
    pal("vintagehues", "Vintage Hues", "#2d728f", {accent: "#3b8ea5", accent2: "#2d728f", warn: "#f5ee9e", orange: "#f49e4c", bad: "#ab3428"}),
    pal("watermelon", "Watermelon Sorbet", "#073b4c", {accent: "#06d6a0", accent2: "#118ab2", warn: "#ffd166", bad: "#ef476f"}),
    pal("oceansunset", "Ocean Sunset", "#355070", {accent: "#b56576", accent2: "#355070", purple: "#6d597a", warn: "#eaac8b", orange: "#e56b6f", bad: "#d64550"}),
    pal("vibranttones", "Vibrant Tones", "#4d908e", {accent: "#43aa8b", accent2: "#277da1", purple: "#577590", warn: "#f9c74f", bad: "#f94144", orange: "#f8961e"}),
    pal("autumnglow", "Warm Autumn Glow", "#003049", {accent: "#f77f00", accent2: "#2b7a9b", warn: "#fcbf49", bad: "#d62828", orange: "#f77f00"}),
    pal("blackgold", "Black & Gold Elegance", "#14213d", {accent: "#fca311", accent2: "#4a6fb5", warn: "#fca311", dark: {bg: "#000000", card: "#14213d", ink: "#e5e5e5"}, light: {bg: "#e5e5e5", card: "#ffffff", ink: "#14213d"}}),
    // exact hex codes from bootstrapdash.com (one mode exact, the other derived)
    pal("stellar", "Stellar Admin Pro", "#222233", {accent: "#38ce3c", accent2: "#8e32e9", purple: "#8e32e9", warn: "#ffde73", bad: "#ff4d6b", orange: "#ff9b6a", dark: {bg: "#181824", card: "#222233", ink: "#eeeef5"}}),
  ];
  const root = () => document.documentElement;
  let cur = "default", applied = [];
  const curMode = () => root().dataset.theme === "light" ? "light" : "dark";
  // apply(k, mode): mode "light" | "dark", default = the page's current one; "default" removes the palette
  function apply(k, mode) {
    const r = root();
    for (const v of applied) r.style.removeProperty(v);
    applied = [];
    const p = P.find(x => x.k === k);
    if (!p) { cur = "default"; try { localStorage.setItem("sgpalette", "default"); } catch (e) {} return; }
    mode = mode || curMode();
    const v = vars(p, mode);
    for (const n in v) { r.style.setProperty(n, v[n]); applied.push(n); }
    if (mode === "light") r.dataset.theme = "light"; else delete r.dataset.theme;
    cur = k;
    try { localStorage.setItem("sgpalette", k); } catch (e) {}
  }
  window.SGPAL = {list: P, apply: apply, vars: vars, cr: cr, get cur() { return cur; }};
  try { const k = localStorage.getItem("sgpalette"); if (k && k !== "default") apply(k); } catch (e) {}
})();
