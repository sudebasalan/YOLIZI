# Güzergâh çevresindeki gerçek bina ve yolları metre cinsinden küçük bir dosyaya çıkarır
import json,math,glob,sys,hashlib
S,out=sys.argv[1:3]; R=json.load(open('yolizi/data/hatlar.json',encoding='utf-8'))['hatlar'][0]['noktalar']
LA,LO=40.7595,30.369;K=111320*math.cos(math.radians(LA)); xy=lambda a,b:((b-LO)*K,-(a-LA)*111320)
r=[xy(*p) for p in R]; N,W={},{}
for f in glob.glob(S+'/t[0-9].json'):
    for e in json.load(open(f,encoding='utf-8'))['elements']:
        if e['type']=='node':N[e['id']]=xy(e['lat'],e['lon'])
        elif e['type']=='way':W[e['id']]=e
d=[r[0]]
for a,b in zip(r,r[1:]):
    n=max(1,int(math.dist(a,b)/30)); d+=[(a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n) for i in range(1,n+1)]
grid={}
for p in d:
    for i in range(-5,6):
        for j in range(-5,6):grid.setdefault((int(p[0]//60)+i,int(p[1]//60)+j),[]).append(p)
def near(p,m):
    return min((math.dist(p,q) for q in grid.get((int(p[0]//60),int(p[1]//60)),[])),default=9e9)<m
B,Y,G=[],[],[];wd={'motorway':16,'trunk':15,'primary':13,'secondary':11,'tertiary':9}
for i,e in W.items():
    t=e.get('tags',{});p=[N[n] for n in e['nodes'] if n in N]
    if len(p)<2:continue
    c=(sum(q[0] for q in p)/len(p),sum(q[1] for q in p)/len(p))
    if 'building' in t and len(p)>3 and near(c,230):
        try:h=float(t['building:levels'].split(';')[0])*3.1
        except Exception:h=7+int(hashlib.md5(str(i).encode()).hexdigest(),16)%12
        B.append([round(h,1)]+[round(v,1) for q in p[:-1] for v in q])
    h=t.get('highway','').replace('_link','')
    if h in wd or h in('residential','unclassified','living_street'):
        seg=[]
        for q in p:
            if near(q,290):seg.append(q)
            else:
                if len(seg)>1:Y.append([wd.get(h,6)]+[round(v,1) for z in seg for v in z])
                seg=[]
        if len(seg)>1:Y.append([wd.get(h,6)]+[round(v,1) for z in seg for v in z])
    if (t.get('landuse') in('forest','grass') or t.get('natural')=='wood' or t.get('leisure')=='park') and len(p)>3 and near(c,400):G.append([round(v,1) for q in p[:-1] for v in q])
json.dump({'yol':[round(v,1) for p in r for v in p],'bina':B,'sokak':Y,'yesil':G},open(out,'w'),separators=(',',':'));print(len(B),len(Y),len(G))
# Haritada binası olmayan sokaklara temsili evler
import random
random.seed(7); occ={}; bus={}
def put(g,p):g.setdefault((int(p[0]//20),int(p[1]//20)),[]).append(p)
def hit(g,p,m):return any(math.dist(p,q)<m for i in(-1,0,1) for j in(-1,0,1) for q in g.get((int(p[0]//20)+i,int(p[1]//20)+j),[]))
def samp(pts,s):
    for a,b in zip(pts,pts[1:]):
        L=math.dist(a,b);n=max(1,int(L/s))
        for i in range(n):yield (a[0]+(b[0]-a[0])*i/n,a[1]+(b[1]-a[1])*i/n),math.atan2(b[1]-a[1],b[0]-a[0])
lines=[(y[0],list(zip(y[1::2],y[2::2]))) for y in Y]+[(16,r)]
for w,p in lines:
    for q,_ in samp(p,6):put(bus,q)
for b in B:
    P=list(zip(b[1::2],b[2::2]));put(occ,(sum(q[0] for q in P)/len(P),sum(q[1] for q in P)/len(P)))
    for q,_ in samp(P+P[:1],8):put(occ,q)
H=[];A=[]
for w,p in lines:
    for q,a in samp(p,19):
        for s in(-1,1):
            o=w/2+10+random.random()*3;c=(q[0]-math.sin(a)*o*s,q[1]+math.cos(a)*o*s)
            if not near(c,200):continue
            if hit(bus,c,10.5) or hit(occ,c,15):
                continue
            if random.random()<.16:A.append([round(c[0],1),round(c[1],1)]);continue
            put(occ,c);H.append([round(c[0],1),round(c[1],1),round(-a,2),round(10+random.random()*4,1),round(9+random.random()*3,1),round(6+3.1*random.choice([0,0,1,1,2,3]),1)])
for g in G:
    P=list(zip(g[::2],g[1::2]));x0,x1=min(q[0] for q in P),max(q[0] for q in P);z0,z1=min(q[1] for q in P),max(q[1] for q in P)
    for _ in range(min(220,int((x1-x0)*(z1-z0)/260))):
        c=(random.uniform(x0,x1),random.uniform(z0,z1))
        ins=False
        for (a,b),(e,f) in zip(P,P[1:]+P[:1]):
            if (b>c[1])!=(f>c[1]) and c[0]<(e-a)*(c[1]-b)/(f-b)+a:ins=not ins
        if ins and not hit(bus,c,9) and near(c,290):A.append([round(c[0],1),round(c[1],1)])
D=json.load(open(out));D['ev']=H;D['agac']=A;json.dump(D,open(out,'w'),separators=(',',':'));print('ev',len(H),'agac',len(A))
