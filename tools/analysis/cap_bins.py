import csv,sys,collections
def load(f):
    d={}
    for r in csv.reader(open(f)):
        if r and r[0].isdigit(): d.setdefault(int(r[0]),[]).append((float(r[3]),float(r[5])))
    return d
ok=load('backups/reltrace/20261116_210146_Piramide_sharp_OK.csv');fl=load('backups/reltrace/20261116_194550_Piramide_sharp_FAILED.csv')
def bins(rows,w=5):
    b=collections.defaultdict(list)
    for deg,dg in rows: b[int(deg//w)*w].append(dg)
    return {k:sum(v)/len(v) for k,v in b.items()}
for L in map(int,sys.argv[1:]):
    a=bins(ok[L]);f=bins(fl[L]) if L in fl else {}
    print("layer",L)
    print(" deg  OK   FAIL  diff")
    for k in sorted(a)[:12]+sorted(a)[12::4]:
        print(f" {k:3d} {a[k]:7.0f} {f.get(k,float('nan')):7.0f} {a[k]-f.get(k,float('nan')):7.0f}")
