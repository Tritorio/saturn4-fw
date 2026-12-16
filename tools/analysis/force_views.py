#!/usr/bin/env python3
"""Two views of the force log of one print -> one self-contained HTML page (offline, no libraries).
  force_views.py JOB.csv OUT.html [--txt JOB.txt] [--tag TEXT] [--rt RELTRACE.csv]
JOB.csv = sglog job file (0.5 s rows: t_s, layer, phase, g, g_min, g_max ...); JOB.txt next to it holds ref_calibrate / k.

A  ABSOLUTE force: g exactly as logged = (raw - ref_calibrate) / k, i.e. zero = the calibration at the start of the
   session, NO per-layer tare. Shows resin displacement (plate sinking in the vat), the part weight growing, slow drift.
B  VARIATION: g minus a per-layer baseline, whatever the tare was. Baseline (choose in the page):
     rest  = mean of the last 3 rows (1.5 s) of the hold after the exposure, before the lift (default; falls back to the
             last 2 rows before the lift when the file has no 'rest' rows)
     wait  = mean of the last 3 rows of the wait after the retract, before the exposure of the same layer
   Both baselines are also tabulated per layer and plotted as trend C (absolute plateau per layer = buoyancy + part weight).
Per-layer table: plateau wait / rest (absolute g), exposure drift (rest - wait), peel (baseline - lowest g_min from lift to
settle), push (highest g_max - baseline).
Phases are taken from the 'phase' column (start calibrate probe level wait exposure rest lift drop settle), so the 2 s holds
after exposure / after retract show as 'rest' / 'wait' / 'settle' plateaus. Rows are 0.5 s: a hold of 2 s = 4 rows.
D  RELEASE (optional, needs the reltrace CSV of the same job: --rt, or auto-found as reltrace/<stem>.csv, rt_<stem>.csv, <stem>_reltrace.csv
   next to the job CSV): force vs tilt angle (or time) of chosen layers, raw peak-hold min/max band, relative to the reading just before the
   release or absolute. The layer table gets "raw peel" (baseline - lowest raw g_min) and "mean peel" (baseline - lowest g).
Python 3 stdlib only.
"""
import csv, json, os, sys

args = sys.argv[1:]
txt = tag = rtf = None
for opt in ("--txt", "--tag", "--rt"):
    if opt in args:
        i = args.index(opt); v = args[i + 1]; del args[i:i + 2]
        if opt == "--txt": txt = v
        elif opt == "--rt": rtf = v
        else: tag = v
if len(args) != 2:
    sys.exit(__doc__)
job, out = args
txt = txt or os.path.splitext(job)[0] + ".txt"
meta = {}
if os.path.exists(txt):
    for l in open(txt, errors="replace"):
        for k in ("ref_calibrate", "k", "print_file"):
            if l.startswith(k + "="):
                meta[k] = l.split("=", 1)[1].split(" (")[0].strip()

PH = ["start", "calibrate", "probe", "level", "wait", "exposure", "rest", "lift", "drop", "settle"]
rows = []
with open(job, newline="", errors="replace") as f:
    r = csv.reader(f)
    hdr = next(r)
    ix = {n: i for i, n in enumerate(hdr)}
    next(r)                                  # description row
    for x in r:
        try:
            t = float(x[ix["t_s"]]); g = float(x[ix["g"]])
        except (ValueError, IndexError):
            continue
        def fl(n):
            try: return float(x[ix[n]])
            except (ValueError, IndexError, KeyError): return g
        ph = x[ix["phase"]]
        ly = x[ix["layer"]]
        rows.append(dict(t=t, ly=int(ly) if ly.isdigit() else -1, ph=PH.index(ph) if ph in PH else -1,
                         g=g, lo=fl("g_min"), hi=fl("g_max")))
if not rows:
    sys.exit("no data rows in " + job)

# ---- per layer
by = {}
for i, w in enumerate(rows):
    if w["ly"] >= 0:
        by.setdefault(w["ly"], []).append(i)
P = {n: PH.index(n) for n in PH}

def mean_last(ix, phase, n=3):
    sel = [rows[i]["g"] for i in ix if rows[i]["ph"] == P[phase]][-n:]
    return sum(sel) / len(sel) if sel else None

layers = []
for ly in sorted(by):
    ix = by[ly]
    b_wait = mean_last(ix, "wait")
    b_rest = mean_last(ix, "rest")
    lift = [i for i in ix if rows[i]["ph"] == P["lift"]]
    if b_rest is None and lift:                        # no hold: rows just before the lift
        pre = [rows[i]["g"] for i in ix if i < lift[0]][-2:]
        b_rest = sum(pre) / len(pre) if pre else None
    win = [i for i in ix if rows[i]["ph"] in (P["lift"], P["drop"], P["settle"])]
    d = dict(ly=ly, t0=rows[ix[0]]["t"], t1=rows[ix[-1]]["t"], bw=b_wait, br=b_rest)
    if win and b_rest is not None:
        d["peel"] = b_rest - min(rows[i]["lo"] for i in win)
        d["push"] = max(rows[i]["hi"] for i in win) - b_rest
    if b_wait is not None and b_rest is not None:
        d["drift"] = b_rest - b_wait
    layers.append(d)

rt = None
if not rtf:
    stem = os.path.splitext(job)[0]; d_, b_ = os.path.split(stem)
    for c in (os.path.join(d_, "reltrace", b_ + ".csv"), os.path.join(d_, "rt_" + b_ + ".csv"), stem + "_reltrace.csv"):
        if os.path.exists(c):
            rtf = c; break
if rtf and os.path.exists(rtf):
    rt = {}
    with open(rtf, newline="", errors="replace") as f:
        r = csv.reader(f); hh = next(r); jx = {n: k for k, n in enumerate(hh)}; next(r)
        rb = {}      # library format of (no dg column, phase column): the layer's "rest" row = the force before the release = the baseline
        for x in r:
            try:
                ly = int(x[jx["layer"]]); t = float(x[jx["t_rel_ms"]]); dg_ = float(x[jx["deg"]]); g = float(x[jx["g"]])
                d2 = float(x[jx["dg"]]) if "dg" in jx else None
                if "phase" in jx and x[jx["phase"]] == "rest":
                    rb[ly] = g
                    continue
                lo = float(x[jx["g_min"]]) if x[jx["g_min"]] else g; hi = float(x[jx["g_max"]]) if x[jx["g_max"]] else g
            except (ValueError, IndexError, KeyError):
                continue
            q = rt.setdefault(ly, dict(t=[], d=[], g=[], lo=[], hi=[], b=(g - d2) if d2 is not None else rb.get(ly, g)))
            q["t"].append(round(t)); q["d"].append(round(dg_, 2)); q["g"].append(round(g, 1)); q["lo"].append(round(lo, 1)); q["hi"].append(round(hi, 1))
    for d in layers:
        q = rt.get(d["ly"])
        if q and q["g"]:
            d["rpeel"] = q["b"] - min(q["lo"]); d["mpeel"] = q["b"] - min(q["g"])
    for q in rt.values():
        q["b"] = round(q["b"], 1)

counts = {}
for w in rows:
    counts[w["ph"]] = counts.get(w["ph"], 0) + 1
name = tag or os.path.basename(job)
data = dict(name=name, meta=meta, PH=PH,
            t=[w["t"] for w in rows], ly=[w["ly"] for w in rows], ph=[w["ph"] for w in rows],
            g=[w["g"] for w in rows], lo=[w["lo"] for w in rows], hi=[w["hi"] for w in rows],
            layers=layers, rt=rt)

HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Force views</title><style>
:root{--bg:#fff;--fg:#222;--mut:#666;--grid:#e3e3e3;--card:#f6f6f6}
@media (prefers-color-scheme:dark){:root{--bg:#161616;--fg:#e8e8e8;--mut:#999;--grid:#333;--card:#222}}
body{font:14px system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0;padding:12px 16px}
h1{font-size:18px;margin:0 0 2px}h2{font-size:15px;margin:18px 0 4px}.m{color:var(--mut);font-size:12px}
.ctl{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:8px 0}
input,select{background:var(--card);color:var(--fg);border:1px solid var(--grid);border-radius:4px;padding:2px 4px}input{width:80px}.ys{margin:2px 0}
canvas{width:100%;display:block;background:var(--bg);border:1px solid var(--grid);border-radius:4px}
.leg span{display:inline-block;margin-right:12px;font-size:12px}.leg i{display:inline-block;width:18px;height:3px;vertical-align:middle;margin-right:4px}
table{border-collapse:collapse;font-size:12px}td,th{border-bottom:1px solid var(--grid);padding:2px 8px;text-align:right}
#tb{max-height:340px;overflow:auto;display:inline-block;background:var(--bg)}table{color:var(--fg)}th{position:sticky;top:0;background:var(--card)}
</style></head><body>
<h1>Force views <span class="m" id="nm"></span></h1>
<div class="m" id="meta"></div>
<div class="ctl">Layers <input id="l0" type="number"> to <input id="l1" type="number"> <button id="all">all</button>
 baseline for B <select id="bs"><option value="br">rest (before lift)</option><option value="bw">wait (before exposure)</option></select>
 chart height <input id="ch" type="number" value="300" step="50" style="width:60px"> px <span class="m">drag in a chart to zoom the time axis, double-click = reset</span></div>
<div class="leg" id="leg"></div>
<h2>A &nbsp;Absolute force, g (zero = calibration at the start, no tare)</h2>
<div class="ctl ys">Y min <input id="Amin" type="number" step="any"> max <input id="Amax" type="number" step="any"> <button data-a="A">auto</button> <button data-a="A" data-z="1">clip to ±500</button></div><canvas id="A"></canvas>
<h2>B &nbsp;Variation, g (force minus the layer baseline)</h2>
<div class="ctl ys">Y min <input id="Bmin" type="number" step="any"> max <input id="Bmax" type="number" step="any"> <button data-a="B">auto</button> <button data-a="B" data-z="1">clip to ±500</button></div><canvas id="B"></canvas>
<h2>C &nbsp;Plateau per layer, absolute g (wait = before exposure, rest = before lift)</h2>
<div class="ctl ys">Y min <input id="Cmin" type="number" step="any"> max <input id="Cmax" type="number" step="any"> <button data-a="C">auto</button></div><canvas id="C"></canvas>
<div id="dsec" hidden>
<h2>D &nbsp;Release (reltrace): force vs tilt angle</h2>
<div class="ctl ys">Layers <input id="dl" type="text" style="width:150px" value="20, 60, 100, 140"> x <select id="dx"><option value="d">tilt angle &deg;</option><option value="t">time ms</option></select>
 <select id="dm"><option value="r">relative to the reading before the release</option><option value="a">absolute</option></select>
 <label><input id="db" type="checkbox" checked style="width:auto"> raw min/max band</label>
 Y min <input id="Dmin" type="number" step="any"> max <input id="Dmax" type="number" step="any"> <button data-a="D">auto</button> <button data-a="D" data-z="1">clip to &plusmn;500</button></div>
<div class="ctl ys">Trigger: min force threshold <input id="tp" type="number" value="10" step="1"> g per reading
 <label><input id="tt" type="checkbox" checked style="width:auto"> show trigger</label> <span class="m">dot + dotted line = trigger: Delta = previous reading &minus; this reading (g); a pull counts once a Delta is above the threshold, then the first negative Delta (the separation), then the first positive Delta = trigger; dashed line = the lowest force until then</span></div>
<div class="leg" id="dleg"></div><canvas id="D"></canvas>
</div>
<h2>Per layer</h2><div id="tb"></div>
<script>
const D=__DATA__;
const COL=["#999","#999","#999","#999","#2e7d32","#d81b60","#1e88e5","#fb8c00","#8e24aa","#00897b"];
const cs=getComputedStyle(document.documentElement);
document.getElementById('nm').textContent=D.name;
document.getElementById('meta').textContent=Object.entries(D.meta).map(e=>e[0]+' = '+e[1]).join('   ')+'   rows '+D.t.length+'   layers '+D.layers.length;
document.getElementById('leg').innerHTML=D.PH.map((p,i)=>'<span><i style="background:'+COL[i]+'"></i>'+p+'</span>').join('');
const LY={};D.layers.forEach(l=>LY[l.ly]=l);
const l0=document.getElementById('l0'),l1=document.getElementById('l1'),bs=document.getElementById('bs');
const lmin=D.layers.length?D.layers[0].ly:0,lmax=D.layers.length?D.layers[D.layers.length-1].ly:0;
l0.value=lmin;l1.value=lmax;
let zoom=null;const CH=()=>Math.max(100,+document.getElementById('ch').value||300);
function range(){ // time window from layer range, or zoom
  if(zoom)return zoom;
  const a=LY[+l0.value],b=LY[+l1.value];
  if(a&&b)return[a.t0-0.5,b.t1+0.5];
  return[D.t[0],D.t[D.t.length-1]];}
function plot(cv,series,opt){
  const dpr=devicePixelRatio||1,W=cv.clientWidth,H=opt.h;
  cv.style.height=H+'px';cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);const c=cv.getContext('2d');c.scale(dpr,dpr);
  const fg=cs.getPropertyValue('--fg'),gr=cs.getPropertyValue('--grid'),mu=cs.getPropertyValue('--mut');
  const L=56,R=26,T=8,B=22;let[x0,x1]=opt.x;
  let y0=1e99,y1=-1e99;
  series.forEach(s=>{for(let i=0;i<s.x.length;i++){if(s.x[i]<x0||s.x[i]>x1)continue;
    for(const v of[s.y[i],s.lo?s.lo[i]:null,s.hi?s.hi[i]:null]){if(v==null||!isFinite(v))continue;y0=Math.min(y0,v);y1=Math.max(y1,v);}}});
  if(!(y1>y0)){y0=-1;y1=1;}const p=(y1-y0)*.05;y0-=p;y1+=p;
  const ym=document.getElementById(opt.id+'min'),yM=document.getElementById(opt.id+'max');
  const uy0=ym.value===''?null:+ym.value,uy1=yM.value===''?null:+yM.value;
  if(uy0!=null)y0=uy0;if(uy1!=null)y1=uy1;if(!(y1>y0))y1=y0+1;
  ym.placeholder=+y0.toFixed(1);yM.placeholder=+y1.toFixed(1);
  const X=v=>L+(v-x0)/(x1-x0)*(W-L-R),Y=v=>T+(1-(v-y0)/(y1-y0))*(H-T-B);
  c.font='11px system-ui';c.fillStyle=mu;c.strokeStyle=gr;c.lineWidth=1;
  const nice=(a,b,n)=>{const s=(b-a)/n,m=Math.pow(10,Math.floor(Math.log10(s))),f=s/m,k=f<1.5?1:f<3?2:f<7?5:10;return k*m;};
  const sy=nice(y0,y1,6);for(let v=Math.ceil(y0/sy)*sy;v<=y1;v+=sy){c.beginPath();c.moveTo(L,Y(v));c.lineTo(W-R,Y(v));c.stroke();c.fillText(+v.toFixed(2),4,Y(v)+4);}
  const ends=opt.ends||[x0,x1],ex=[X(ends[0]),X(ends[1])],fx=v=>(Math.abs(v-Math.round(v))<1e-9?String(Math.round(v)):v.toFixed(1))+(opt.xl||'');
  c.textAlign='center';
  const sx=nice(x0,x1,8);for(let v=Math.ceil(x0/sx)*sx;v<=x1;v+=sx){c.beginPath();c.moveTo(X(v),T);c.lineTo(X(v),H-B);c.stroke();
    if(Math.abs(X(v)-ex[0])>34&&Math.abs(X(v)-ex[1])>34)c.fillText(fx(v),X(v),H-6);}
  c.fillStyle=fg;c.fillText(fx(ends[0]),ex[0],H-6);c.fillText(fx(ends[1]),ex[1],H-6);c.fillStyle=mu;c.textAlign='left';   // the first and the LAST value of the axis are always shown
  if(y0<0&&y1>0){c.strokeStyle=mu;c.beginPath();c.moveTo(L,Y(0));c.lineTo(W-R,Y(0));c.stroke();}
  c.save();c.beginPath();c.rect(L,T,W-L-R,H-T-B);c.clip();
  series.forEach(s=>{
    if(s.pts){c.fillStyle=s.col;for(let i=0;i<s.x.length;i++){if(s.y[i]==null)continue;c.fillRect(X(s.x[i])-2,Y(s.y[i])-2,4,4);}return;}
    if(s.lo){c.lineWidth=1;for(let i=0;i<s.x.length;i++){if(s.x[i]<x0||s.x[i]>x1)continue;c.strokeStyle=s.cols?s.cols[i]+'66':s.col+'66';c.beginPath();c.moveTo(X(s.x[i]),Y(s.lo[i]));c.lineTo(X(s.x[i]),Y(s.hi[i]));c.stroke();}}
    c.lineWidth=1.6;let pc=null;
    for(let i=1;i<s.x.length;i++){if(s.x[i]<x0||s.x[i-1]>x1)continue;const col=s.cols?s.cols[i]:s.col;
      c.strokeStyle=col;c.beginPath();c.moveTo(X(s.x[i-1]),Y(s.y[i-1]));c.lineTo(X(s.x[i]),Y(s.y[i]));c.stroke();}
  });
  (opt.v||[]).forEach(v=>{c.strokeStyle=v.col;c.setLineDash(v.dash||[]);c.lineWidth=1.4;c.beginPath();c.moveTo(X(v.x),T);c.lineTo(X(v.x),H-B);c.stroke();c.setLineDash([]);});
  (opt.m||[]).forEach(m=>{c.fillStyle=m.col;c.strokeStyle=fg;c.lineWidth=1.5;c.beginPath();c.arc(X(m.x),Y(m.y),5,0,7);c.fill();c.stroke();
    if(m.txt){c.fillStyle=fg;c.font='bold 11px system-ui';c.textAlign=X(m.x)>W-L-60?'right':'left';c.fillText(m.txt,X(m.x)+(X(m.x)>W-L-60?-9:9),Y(m.y)-8);c.textAlign='left';c.font='11px system-ui';}});
  c.restore();
  cv._m={L,R,x0,x1,W};}
function trig(q,arm){   // the rule of the printer's Dynamic Tilt Travel / Peel Force Moderator (2026-11-18): Delta = previous g - g (g relative to the force before the release, the first previous = 0); ARMED by a Delta above ARM, DIP = the first Delta < 0, TRIGGER = the first Delta > 0 after the dip
  let m=1e9,pi=-1,prev=0,st=0;
  for(let i=0;i<q.g.length;i++){const g=q.g[i]-q.b,dl=prev-g;prev=g;if(g<m){m=g;pi=i;}
    if(st==0){if(dl>arm)st=1;}else if(st==1){if(dl<0)st=2;}else if(dl>0)return{i:i,pi:pi,peak:-m};}
  return null;}
function draw(){
  const x=range(),cols=D.ph.map(p=>COL[p<0?0:p]);
  const b=bs.value,gv=D.g.map((v,i)=>{const l=LY[D.ly[i]];return l&&l[b]!=null?v-l[b]:null;});
  const lov=D.lo.map((v,i)=>{const l=LY[D.ly[i]];return l&&l[b]!=null?v-l[b]:null;});
  const hiv=D.hi.map((v,i)=>{const l=LY[D.ly[i]];return l&&l[b]!=null?v-l[b]:null;});
  plot(document.getElementById('A'),[{x:D.t,y:D.g,lo:D.lo,hi:D.hi,cols}],{x,xl:'s',id:'A',h:CH()});
  plot(document.getElementById('B'),[{x:D.t,y:gv,lo:lov,hi:hiv,cols}],{x,xl:'s',id:'B',h:CH()});
  const ls=D.layers.filter(l=>l.ly>=+l0.value&&l.ly<=+l1.value);
  plot(document.getElementById('C'),[{x:ls.map(l=>l.ly),y:ls.map(l=>l.bw),pts:1,col:COL[4]},{x:ls.map(l=>l.ly),y:ls.map(l=>l.br),pts:1,col:COL[6]}],{x:[+l0.value-.5,+l1.value+.5],ends:[+l0.value,+l1.value],id:'C',h:Math.round(CH()*.67)});
  document.getElementById('dsec').hidden=!D.rt;
  if(D.rt){const PAL=['#1e88e5','#d81b60','#2e7d32','#fb8c00','#8e24aa','#00897b'];
    const sel=document.getElementById('dl').value.split(/[ ,;]+/).map(Number).filter(n=>D.rt[n]).slice(0,6);
    const xd=document.getElementById('dx').value,rel=document.getElementById('dm').value=='r',bd=document.getElementById('db').checked;
    const mp=+document.getElementById('tp').value,st=document.getElementById('tt').checked;
    const VL=[],MK=[];
    let xa=1e99,xb=-1e99;const ser=sel.map((n,k)=>{const q=D.rt[n],b=rel?q.b:0,xs=xd=='d'?q.d:q.t;xs.forEach(v=>{xa=Math.min(xa,v);xb=Math.max(xb,v);});
      const o={x:xs,y:q.g.map(v=>v-b),col:PAL[k]};if(bd){o.lo=q.lo.map(v=>v-b);o.hi=q.hi.map(v=>v-b);}
      const tg=st?trig(q,mp):null;
      if(tg){VL.push({x:xs[tg.i],col:PAL[k],dash:[2,3]},{x:xs[tg.pi],col:PAL[k],dash:[8,4]});MK.push({x:xs[tg.i],y:o.y[tg.i],col:PAL[k],txt:(xd=='d'?q.d[tg.i].toFixed(1)+'\u00b0':q.t[tg.i]+' ms')});}
      return o;});
    document.getElementById('dleg').innerHTML=sel.map((n,k)=>'<span><i style="background:'+PAL[k]+'"></i>layer '+n+(st&&!trig(D.rt[n],mp)?' (no trigger)':'')+'</span>').join('');
    plot(document.getElementById('D'),ser,{x:[isFinite(xa)?xa:0,isFinite(xb)?xb:1],xl:xd=='d'?'\u00b0':' ms',id:'D',h:CH(),v:VL,m:MK});}
  const f=v=>v==null?'':v.toFixed(1);
  const tmp=+document.getElementById('tp').value;
  const tg=l=>{const q=D.rt&&D.rt[l.ly];return q?trig(q,tmp):null;};
  document.getElementById('tb').innerHTML='<table><tr><th>layer</th><th>t s</th><th>wait g</th><th>rest g</th><th>drift</th><th>peel</th><th>push</th>'+(D.rt?'<th>raw peel</th><th>mean peel</th><th>trigger \u00b0</th><th>peak \u00b0</th><th>peak g</th>':'')+'</tr>'+
   ls.map(l=>'<tr><td>'+l.ly+'</td><td>'+l.t0.toFixed(1)+'</td><td>'+f(l.bw)+'</td><td>'+f(l.br)+'</td><td>'+f(l.drift)+'</td><td>'+f(l.peel)+'</td><td>'+f(l.push)+'</td>'+(D.rt?'<td>'+f(l.rpeel)+'</td><td>'+f(l.mpeel)+'</td>'+(()=>{const t=tg(l);return t?'<td>'+D.rt[l.ly].d[t.i].toFixed(1)+'</td><td>'+D.rt[l.ly].d[t.pi].toFixed(1)+'</td><td>'+t.peak.toFixed(0)+'</td>':'<td></td><td></td><td></td>';})():'')+'</tr>').join('')+'</table>';}
document.getElementById('ch').oninput=draw;['dl','dx','dm','db','tp','tt'].forEach(i=>{const e=document.getElementById(i);e.oninput=draw;e.onchange=draw;});
[l0,l1,bs].forEach(e=>e.onchange=()=>{zoom=null;draw();});
document.getElementById('all').onclick=()=>{l0.value=lmin;l1.value=lmax;zoom=null;draw();};
['A','B'].forEach(id=>{const cv=document.getElementById(id);let d0=null;
  const tx=e=>{const m=cv._m,r=cv.getBoundingClientRect();return m.x0+(e.clientX-r.left-m.L)/(m.W-m.L-m.R)*(m.x1-m.x0);};
  cv.onmousedown=e=>{d0=tx(e);};cv.onmouseup=e=>{if(d0==null)return;const a=d0,b=tx(e);d0=null;if(Math.abs(b-a)>0.5){zoom=[Math.min(a,b),Math.max(a,b)];draw();}};
  cv.ondblclick=()=>{zoom=null;draw();};});
document.querySelectorAll('.ys input').forEach(e=>e.oninput=draw);
document.querySelectorAll('.ys button').forEach(b=>b.onclick=()=>{const a=b.dataset.a;
  document.getElementById(a+'min').value=b.dataset.z?-500:'';document.getElementById(a+'max').value=b.dataset.z?500:'';draw();});
addEventListener('resize',draw);draw();
</script></body></html>"""

with open(out, "w") as f:
    f.write(HTML.replace("__DATA__", json.dumps(data, separators=(",", ":"))))
print("%s: %d rows, %d layers; phases: %s" % (
    out, len(rows), len(layers), ", ".join("%s %d" % (PH[k] if k >= 0 else "-", v) for k, v in sorted(counts.items()))))
