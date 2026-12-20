"""Dört kaynağı tek YOLO setine çevirir: 0 çukur, 1 çöp, 2 çizgi. Sınav (test) bölümü eğitimde hiç kullanılmaz."""
import collections,glob,json,os,random,shutil,cv2
random.seed(7);K='veri/set'
if os.path.exists(K):shutil.rmtree(K)
say=collections.Counter()
def yaz(b,ad,kaynak,E):
    for t in('images','labels'):os.makedirs(f'{K}/{t}/{b}',exist_ok=True)
    os.link(kaynak,f'{K}/images/{b}/{ad}.jpg')
    open(f'{K}/labels/{b}/{ad}.txt','w').write('\n'.join(' '.join([str(c)]+[f'{v:.5f}' for v in x]) for c,x in E))
    say[b,'foto']+=1;say[b,'bos']+=not E
    for c,_ in E:say[b,('cukur','cop','cizgi')[c]]+=1
ES={'Japan':{'3':0,'4':2,'5':2},'India':{'6':0,'7':2,'8':2}}
for u,m in ES.items():
    for b in('train','val','test'):
        for f in glob.glob(f'veri/rdd/{u}/images/{b}/*.jpg'):
            E=[(m[l.split()[0]],[float(v) for v in l.split()[1:5]]) for l in open(f.replace('images','labels')[:-4]+'.txt') if l.strip() and l.split()[0] in m]
            yaz(b,os.path.basename(f)[:-4],f,E)
C=json.load(open('cop_kutu.json'));Q=json.load(open('cop_secim.json'));iyi=set(Q['iyi']);bos=set(Q['bos'])
def iz(f):
    g=cv2.resize(cv2.imread(f,0),(17,16),interpolation=cv2.INTER_AREA).astype(int);return (g[:,1:]>g[:,:-1]).ravel()
# sınav fotoğraflarımızın (Wikimedia) aynısı ya da kırpılmamış kopyası eğitime girmesin
S='sinav-foto';SINAV=[iz(f) for f in glob.glob(S+'/*/*.jpg') if cv2.imread(f,0) is not None]
def ikiz(f):
    x=iz(f);return min((x!=y).sum() for y in SINAV)<=26
A=sorted(C)
# ard arda gelen kareler aynı sahneden olabilir; 50'lik bloklarla bölünür ki sınav fotoğrafı eğitimdekinin ikizi olmasın
for n,ad in enumerate(A):
    f=f'veri/cop/{ad}'
    if ad not in iyi and ad not in bos:continue
    if ikiz(f):say['ikiz','cop']+=1;continue
    b={8:'val',9:'test'}.get((n//50)%10,'train');h,w=cv2.imread(f).shape[:2]
    yaz(b,'cop_'+ad[:-4],f,[] if ad in bos else [(1,[(x0+x1)/2/w,(y0+y1)/2/h,(x1-x0)/w,(y1-y0)/h]) for c,(x0,y0,x1,y1) in C[ad] if c>=.27])
for f in glob.glob('veri/yakin/images/*/*'):
    e=os.path.splitext(f.replace('images','labels'))[0]+'.txt'
    if not os.path.exists(e) or cv2.imread(f,0) is None:say['atla','yakin']+=1;continue
    if ikiz(f):say['ikiz','yakin']+=1;continue
    im=cv2.imread(f);s=min(1,960/max(im.shape));g='gecici/y_'+os.path.splitext(os.path.basename(f))[0]+'.jpg';cv2.imwrite(g,cv2.resize(im,None,fx=s,fy=s,interpolation=3),[1,92])
    E=[]
    for l in open(e):
        v=[float(x) for x in l.split()[1:]]
        if len(v)>4:X,Y=v[::2],v[1::2];v=[(min(X)+max(X))/2,(min(Y)+max(Y))/2,max(X)-min(X),max(Y)-min(Y)]
        if len(v)==4:E.append((0,v))
    yaz('val' if 'val' in f.split(os.sep)[-2] else 'train','yakin_'+os.path.splitext(os.path.basename(f))[0],g,E)
open('set.yaml','w').write('path: veri/set\ntrain: images/train\nval: images/val\ntest: images/test\nnames: {0: cukur, 1: cop, 2: cizgi}\n')
for k in sorted(say):print(k,say[k])
