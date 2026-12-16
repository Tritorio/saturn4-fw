#!/usr/bin/env python3
"""Where would a "sudden drop" peel detector trigger?  ->  one self-contained HTML page (offline, no libraries).
  peel_trigger.py OUT.html RELTRACE.csv [REF_RELTRACE.csv] [--tag TEXT] [--ref-tag TEXT]
RELTRACE.csv = sglog/reltrace/<job>.csv (force + tilt angle per gauge reading of every release, 640 Hz board file).
REF_RELTRACE.csv (optional) = a second run (e.g. the same job with UV off): its triggers are drawn as grey points, so the
triggers that are only resin flow (no part, no separation) are visible.
Detector (user model 2026-11-17, corrected): zero = the force just before the release (the plateau after the exposure). The pull builds
to a maximum NEGATIVE PEAK (the total peak, measured from that zero); the separation is the SUDDEN fall of the pull from that peak
(the force jumps back up). The slow long resistance of the resin displacement is ignored because it never recovers suddenly.
  running peak m = lowest force of the release so far (time tm, angle am); depth = -m
  TRIGGER = first reading with  depth >= MIN PEAK  and  g - m >= RECOVERY % of depth  and  t - tm <= WINDOW ms
  (the recovery must come within WINDOW ms of the peak: a slow decay never triggers).
Layers that never trigger use the fixed cap angle. THRESHOLDS are editable in the page. Panels: 1 trigger angle + angle of the peak per
layer, 2 total peak depth per layer, 3 force (relative to the plateau) vs angle of chosen layers with the trigger / peak marked.
Python 3 stdlib only.
"""
import csv, json, os, sys

args = sys.argv[1:]
tag = rtag = None
for opt in ("--tag", "--ref-tag"):
    if opt in args:
        i = args.index(opt); v = args[i + 1]; del args[i:i + 2]
        if opt == "--tag": tag = v
        else: rtag = v
if len(args) < 2 or len(args) > 3:
    sys.exit(__doc__)
out, main_f = args[0], args[1]
ref_f = args[2] if len(args) == 3 else None


def load(f):
    d = {}
    with open(f, newline="", errors="replace") as fh:
        r = csv.reader(fh); h = next(r); ix = {n: k for k, n in enumerate(h)}; next(r)
        for x in r:
            try:
                ly = int(x[ix["layer"]]); t = float(x[ix["t_rel_ms"]]); dg = float(x[ix["deg"]]); g = float(x[ix["g"]]); d2 = float(x[ix["dg"]])
            except (ValueError, IndexError, KeyError):
                continue
            q = d.setdefault(ly, dict(t=[], d=[], g=[], b=None))
            if q["b"] is None:
                q["b"] = g - d2                      # force before the release (mean of the 3 readings before it)
            q["t"].append(round(t)); q["d"].append(round(dg, 2)); q["g"].append(round(g - q["b"], 1))
    for q in d.values():
        q["b"] = round(q["b"], 1)
    return d


data = dict(name=tag or os.path.basename(main_f), rname=(rtag or os.path.basename(ref_f)) if ref_f else None,
            main=load(main_f), ref=load(ref_f) if ref_f else None)

HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Peel trigger</title><style>
:root{--bg:#fff;--fg:#222;--mut:#666;--grid:#e3e3e3;--card:#f6f6f6}
@media (prefers-color-scheme:dark){:root{--bg:#161616;--fg:#e8e8e8;--mut:#999;--grid:#333;--card:#222}}
body{font:14px system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0;padding:12px 16px}
h1{font-size:18px;margin:0 0 2px}h2{font-size:15px;margin:18px 0 4px}.m{color:var(--mut);font-size:12px}
.ctl{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:8px 0}
input,select,button{background:var(--card);color:var(--fg);border:1px solid var(--grid);border-radius:4px;padding:2px 4px}input{width:70px}
canvas{width:100%;display:block;background:var(--bg);border:1px solid var(--grid);border-radius:4px}
.leg span{display:inline-block;margin-right:14px;font-size:12px}.leg svg{vertical-align:middle;margin-right:4px}.leg i{display:inline-block;width:10px;height:10px;border-radius:50%;vertical-align:middle;margin-right:4px}
</style></head><body>
<h1>Peel trigger <span class="m" id="nm"></span></h1>
<div class="m">Zero = force before the lift. Peak = lowest force so far (total peak). Trigger = the pull falls back from that peak by RECOVERY % within WINDOW ms (sudden recovery = separation); slow decay never triggers.</div>
<div class="ctl">Min peak <input id="th" type="number" value="20" step="1"> g &nbsp; Recovery <input id="rc" type="number" value="30" step="5"> % of peak &nbsp; Window <input id="wn" type="number" value="300" step="10"> ms after the peak &nbsp; Angle limit <input id="lim" type="number" value="20" step="1"> &deg;
 &nbsp; chart height <input id="ch" type="number" value="280" step="20"> px &nbsp; Layers <input id="l0" type="number" value="0"> to <input id="l1" type="number" value="149"></div>
<div class="leg" id="leg"></div>
<h2>1 &nbsp;Angle of the trigger (recovery) and of the peak per layer</h2>
<div class="ctl ys">Y max <input id="Amax" type="number" placeholder="auto"> &deg;</div><canvas id="A"></canvas>
<h2>2 &nbsp;Total peak (depth below the force before the release) per layer, g</h2>
<div class="ctl ys">Y min <input id="Bmin" type="number" step="any"> max <input id="Bmax" type="number" step="any"> <button id="Blog">log / linear</button></div><canvas id="B"></canvas>
<h2>3 &nbsp;Force vs tilt angle (relative to the force before the release), trigger and peak marked</h2>
<div class="ctl ys">Layers <input id="dl" type="text" style="width:150px" value="10, 28, 46, 100, 120"> Y min <input id="Cmin" type="number" value="-300"> max <input id="Cmax" type="number" value="60"> x max <input id="Cx" type="number" value="60"> &deg; <span class="m">solid = this run, dotted vertical = trigger, dashed = peak</span></div>
<div class="leg" id="dleg"></div><canvas id="C"></canvas>
<div class="m" id="sum" style="margin-top:12px"></div>
<script>
const D=__DATA__;
document.getElementById('nm').textContent=D.name+(D.rname?'   (grey: '+D.rname+')':'');
const $=id=>document.getElementById(id),cs=getComputedStyle(document.documentElement);
let blog=false;
const LN=(col,dash)=>'<svg width="26" height="8"><line x1="0" y1="4" x2="26" y2="4" stroke="'+col+'" stroke-width="2" stroke-dasharray="'+dash+'"/></svg>';
const VL=(col,dash)=>'<svg width="8" height="14"><line x1="4" y1="0" x2="4" y2="14" stroke="'+col+'" stroke-width="2" stroke-dasharray="'+dash+'"/></svg>';
function detect(q,th,wn,rc){const n=q.t.length;let m=1e9,tm=0,am=0,trig=null,pd=null;
  for(let i=0;i<n;i++){const g=q.g[i];if(g<m){m=g;tm=q.t[i];am=q.d[i];}
    if(trig==null&&-m>=th&&g-m>=rc*(-m)&&q.t[i]-tm<=wn){trig=i;pd=[-m,am];}}
  if(trig==null){let mm=1e9,aa=0;for(let i=0;i<n;i++)if(q.d[i]<=(+$('lim').value||20)&&q.g[i]<mm){mm=q.g[i];aa=q.d[i];}pd=[-mm,aa];}
  return{trig,tdeg:trig==null?null:q.d[trig],size:pd[0],edeg:pd[1]};}
function plot(cv,o){const dpr=devicePixelRatio||1,W=cv.clientWidth,H=Math.max(120,+$('ch').value||280);
  cv.style.height=H+'px';cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr);const c=cv.getContext('2d');c.scale(dpr,dpr);
  const fg=cs.getPropertyValue('--fg'),gr=cs.getPropertyValue('--grid'),mu=cs.getPropertyValue('--mut');
  const L=56,R=8,T=8,B=22;let[x0,x1]=o.x,[y0,y1]=o.y;
  const X=v=>L+(v-x0)/(x1-x0)*(W-L-R),Y=o.log?(v=>{const a=Math.log10(Math.max(v,y0)),lo=Math.log10(y0),hi=Math.log10(y1);return T+(1-(a-lo)/(hi-lo))*(H-T-B);}):(v=>T+(1-(v-y0)/(y1-y0))*(H-T-B));
  c.font='11px system-ui';c.fillStyle=mu;c.strokeStyle=gr;c.lineWidth=1;
  const nice=(a,b,n)=>{const s=(b-a)/n,m=Math.pow(10,Math.floor(Math.log10(s))),f=s/m,k=f<1.5?1:f<3?2:f<7?5:10;return k*m;};
  if(o.log){for(let v=y0;v<=y1*1.001;v*=10){c.beginPath();c.moveTo(L,Y(v));c.lineTo(W-R,Y(v));c.stroke();c.fillText(+v.toPrecision(3),4,Y(v)+4);}}
  else{const sy=nice(y0,y1,6);for(let v=Math.ceil(y0/sy)*sy;v<=y1;v+=sy){c.beginPath();c.moveTo(L,Y(v));c.lineTo(W-R,Y(v));c.stroke();c.fillText(+v.toFixed(2),4,Y(v)+4);}}
  const sx=nice(x0,x1,8);for(let v=Math.ceil(x0/sx)*sx;v<=x1;v+=sx){c.beginPath();c.moveTo(X(v),T);c.lineTo(X(v),H-B);c.stroke();c.fillText(+v.toFixed(1)+(o.xl||''),X(v)-8,H-6);}
  c.save();c.beginPath();c.rect(L,T,W-L-R,H-T-B);c.clip();
  (o.h||[]).forEach(h=>{c.strokeStyle=h.col;c.setLineDash(h.dash||[]);c.lineWidth=1.3;c.beginPath();c.moveTo(L,Y(h.y));c.lineTo(W-R,Y(h.y));c.stroke();c.setLineDash([]);});
  (o.v||[]).forEach(v=>{c.strokeStyle=v.col;c.setLineDash(v.dash||[]);c.lineWidth=1.3;c.beginPath();c.moveTo(X(v.x),T);c.lineTo(X(v.x),H-B);c.stroke();c.setLineDash([]);});
  (o.s||[]).forEach(s=>{if(s.pts){c.fillStyle=s.col;s.x.forEach((x,i)=>{if(s.y[i]==null)return;c.beginPath();c.arc(X(x),Y(s.y[i]),s.r||3,0,7);c.fill();});}
    else{c.strokeStyle=s.col;c.lineWidth=1.6;c.beginPath();s.x.forEach((x,i)=>i?c.lineTo(X(x),Y(s.y[i])):c.moveTo(X(x),Y(s.y[i])));c.stroke();}});
  c.restore();}
function draw(){
  const th=+$('th').value,wn=+$('wn').value,rc=(+$('rc').value||0)/100,lim=+$('lim').value,a=+$('l0').value,b=+$('l1').value;
  const ks=Object.keys(D.main).map(Number).filter(k=>k>=a&&k<=b).sort((x,y)=>x-y);
  const M={},Rr={};ks.forEach(k=>{M[k]=detect(D.main[k],th,wn,rc);if(D.ref&&D.ref[k])Rr[k]=detect(D.ref[k],th,wn,rc);});
  const COL={t:'#1e88e5',e:'#fb8c00',r:'#999'};
  $('leg').innerHTML='<b>Charts 1-2:</b> <span><i style="background:'+COL.t+'"></i>trigger angle (panel 2: total peak of this run)</span><span><i style="background:'+COL.e+'"></i>angle of the max negative peak</span>'+(D.ref?'<span><i style="background:'+COL.r+'"></i>reference run (trigger / peak)</span>':'')+'<span>'+LN('#d81b60','5 4')+'chart 1: angle limit &middot; chart 2: min peak</span>';
  const amax=$('Amax').value!==''?+$('Amax').value:Math.max(lim*2,30);
  const trg=ks.map(k=>M[k].tdeg),end=ks.map(k=>M[k].edeg);
  const ser=[];if(D.ref)ser.push({pts:1,x:ks,y:ks.map(k=>Rr[k]?Rr[k].tdeg:null),col:COL.r,r:2.5});
  ser.push({pts:1,x:ks,y:end,col:COL.e,r:2.5},{pts:1,x:ks,y:trg,col:COL.t,r:3});
  plot($('A'),{x:[a-1,b+1],y:[0,amax],s:ser,h:[{y:lim,col:'#d81b60',dash:[5,4]}],xl:''});
  const bl=$('Blog').dataset.log==='1';const bmin=$('Bmin').value!==''?+$('Bmin').value:(bl?1:0),bmax=$('Bmax').value!==''?+$('Bmax').value:Math.max(10,...ks.map(k=>M[k].size))*1.05;
  const s2=[];if(D.ref)s2.push({pts:1,x:ks,y:ks.map(k=>Rr[k]?Rr[k].size:null),col:COL.r,r:2.5});s2.push({pts:1,x:ks,y:ks.map(k=>M[k].size),col:COL.t,r:3});
  plot($('B'),{x:[a-1,b+1],y:[bmin,bmax],log:bl,s:s2,h:[{y:th,col:'#d81b60',dash:[5,4]}]});
  const PAL=['#1e88e5','#d81b60','#2e7d32','#fb8c00','#8e24aa','#00897b'];
  const sel=$('dl').value.split(/[ ,;]+/).map(Number).filter(n=>D.main[n]).slice(0,6);
  const sc=[],vs=[];sel.forEach((n,k)=>{const q=D.main[n],m=detect(q,th,wn,rc);sc.push({x:q.d,y:q.g,col:PAL[k]});
    if(m.tdeg!=null)vs.push({x:m.tdeg,col:PAL[k],dash:[2,3]});if(m.edeg!=null)vs.push({x:m.edeg,col:PAL[k],dash:[8,4]});});
  vs.push({x:lim,col:'#d81b60'});
  $('dleg').innerHTML=sel.map((n,k)=>'<span><i style="background:'+PAL[k]+'"></i>layer '+n+' (force, g)</span>').join('')+'<br><span>'+VL('#888','2 3')+'dotted = trigger (recovery seen)</span><span>'+VL('#888','8 4')+'dashed = max negative peak</span><span>'+VL('#d81b60','')+'solid red = angle limit</span><span class="m">line colour = layer colour</span>';
  plot($('C'),{x:[0,+$('Cx').value||60],y:[+$('Cmin').value,+$('Cmax').value],s:sc,v:vs,xl:'°'});
  const T=ks.filter(k=>M[k].tdeg!=null),inl=T.filter(k=>M[k].tdeg<=lim),late=T.filter(k=>M[k].tdeg>lim),none=ks.filter(k=>M[k].tdeg==null);
  const mean=v=>v.length?(v.reduce((x,y)=>x+y,0)/v.length).toFixed(1):'-';
  $('sum').innerHTML='Layers '+ks.length+': triggered within '+lim+'&deg; <b>'+inl.length+'</b> (mean trigger '+mean(inl.map(k=>M[k].tdeg))+'&deg;, mean peak at '+mean(inl.map(k=>M[k].edeg))+'&deg;), triggered later (flagged, fixed cap applies) <b>'+late.length+'</b>, no trigger (fixed cap angle) <b>'+none.length+'</b>.';}
['th','rc','wn','lim','ch','l0','l1','Amax','Bmin','Bmax','dl','Cmin','Cmax','Cx'].forEach(i=>{$(i).oninput=draw;});
$('Blog').onclick=()=>{const e=$('Blog');e.dataset.log=e.dataset.log==='1'?'0':'1';draw();};
addEventListener('resize',draw);draw();
</script></body></html>"""

with open(out, "w") as f:
    f.write(HTML.replace("__DATA__", json.dumps(data, separators=(",", ":"))))
print("wrote", out, os.path.getsize(out), "bytes")
