import csv,sys,collections
def load(f):
    d={}
    for r in csv.reader(open(f)):
        if r and r[0].isdigit() and int(r[2])>=0: d.setdefault(int(r[0]),[]).append((float(r[3]),float(r[5])))
    return d
ok=load('backups/reltrace/20261116_210146_Piramide_sharp_OK.csv');fl=load('backups/reltrace/20261116_194550_Piramide_sharp_FAILED.csv')
def bins(rows,w=5):
    b=collections.defaultdict(list)
    for deg,dg in rows: b[int(deg//w)*w].append(dg)
    return {k:sum(v)/len(v) for k,v in b.items()}
def truth(L):
    a=bins(ok[L]);f=bins(fl[L]);ks=sorted(k for k in a if k in f)
    diff={k:a[k]-f[k] for k in ks}
    pk=min(diff.values())
    if pk>-8: return None
    thr=max(6,0.15*abs(pk)); end=0
    for k in ks:
        if k<=40 and abs(diff[k])>thr: end=k+5
    return end
def cap(rows,N=4,fixed=20.0,win=6.0,hyst=0.15,margin=5.0):
    buf=[];hist=[]
    for deg,dg in rows:
        buf.append(dg); s=sum(buf[-N:])/len(buf[-N:]); hist.append((deg,s))
        if deg<fixed: continue
        recent=[v for d,v in hist if d>=deg-win]
        mn=min(recent)
        if s<=mn+1e-9 and len(recent)>2: # still falling at/after fixed -> peel running: extend
            state='run'
        else: state='ok'
        if state=='ok':
            # first time we reach fixed (or after extension) and not falling: stop
            return max(deg,fixed) if deg-fixed<4 else deg+margin
    return 140.0
res=[]
for L in ok:
    if L not in fl: continue
    st=cap(ok[L]); t=truth(L); res.append((L,st,t))
    if L%6==0 or (t is not None and st<t) : print(L,"stop",round(st,1),"truth_end",t)
bad=[r for r in res if r[2] is not None and r[1]<r[2]]
print("layers",len(res),"stop<truth:",len(bad),"mean stop",sum(r[1] for r in res)/len(res),"full-140:",sum(1 for r in res if r[1]>=140))
