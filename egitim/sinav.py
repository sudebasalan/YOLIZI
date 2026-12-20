# kullanım: sinav.py <yeni.onnx> <çıktı.npy> ; eski ve yeni modeli aynı fotoğraflarda çalıştırır
import sys,glob,os,random,time,cv2,numpy as np,pathlib
R=str(pathlib.Path(__file__).resolve().parent.parent)   # depo kökü
S='.';sys.path[:0]=[R,S]   # 'ekran' modülü fotoğrafı ekrandan çekilmiş gibi bozar, depoda yoktur
from app import vision as V
from ekran import ekran
V.MODELS.update({'y0':{'dosya':os.path.abspath(sys.argv[1]),'siniflar':[0]}});V.MIN_CONF=V.SMALL_CONF=.1
for c in(1,2):V.MODELS[f'y{c}']={'dosya':os.path.abspath(sys.argv[1]),'siniflar':[c]}
son={}
def run(kind,blob):                      # yeni modelin üç türü aynı hesaptan çıkar
    a='yeni' if kind[0]=='y' else 'eski'
    if a=='yeni' and son.get('b') is not None and son['b'].shape==blob.shape and np.array_equal(son['b'],blob):return son['o']
    if a not in V._nets:V._nets[a]=cv2.dnn.readNetFromONNX(np.fromfile(V.C.MODEL_DIR/V.MODELS[kind]['dosya'],np.uint8))
    V._nets[a].setInput(blob);o=V._nets[a].forward()
    if a=='yeni':son.update(b=blob,o=o.copy())
    return o
V._run=run
def bak(im):
    o={'eski0':V.detect(im,'cukur')}
    for c in range(3):
        o[f'tam{c}']=V._full(im,f'y{c}')
    for c in range(3):
        o[f'kucuk{c}']=V._small(im,f'y{c}')
    return o
def kucult(i):
    k=min(1,960/max(i.shape));return cv2.resize(i,None,fx=k,fy=k,interpolation=3)
random.seed(3);I=[]
T=sorted(glob.glob('veri/set/images/test/*.jpg'));rdd=[f for f in T if 'cop_' not in os.path.basename(f)]
I+=[('rdd',f) for f in random.sample(rdd,min(700,len(rdd)))]+[('coptest',f) for f in T if 'cop_' in os.path.basename(f)]
for d in glob.glob(S+'/foto/*/'):
    g=os.path.basename(d.rstrip('/\\'))
    I+=[('w_'+g,f) for f in sorted(glob.glob(d+'*.jpg'))]
X=[];t=time.time()
for g,f in I:
    im=cv2.imread(f)
    if im is None:continue
    im=kucult(im);h,w=im.shape[:2];E=[]
    e=f.replace('images','labels')[:-4]+'.txt'
    if g in('rdd','coptest'):
        for l in open(e):
            c,a,b,x,y=map(float,l.split());E.append((int(c),[(a-x/2)*w,(b-y/2)*h,(a+x/2)*w,(b+y/2)*h]))
    X.append((g,f,E,bak(im)))
    if g in('w_cukur','w_yol','w_tasmis','w_cop','w_cop2','w_konteyner'):X.append((g+'_ekran',f,E,bak(ekran(im,.85))))
np.save(sys.argv[2],np.array(X,dtype=object),allow_pickle=True);print('bitti',len(X),round(time.time()-t),'sn')
