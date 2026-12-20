"""Öğretmen: büyük genel model (OWLv2) çöp fotoğraflarına kutu çizer. Emin olunmayan fotoğraf eğitime girmez."""
import glob,json,os,sys
os.environ['HF_HOME']=r'gecici\hf'
import cv2,numpy as np,torch
from transformers import Owlv2ForObjectDetection
M='google/owlv2-base-patch16-ensemble';D='cuda'
sys.path.insert(0,sys.argv[1])
from app import genel as G
net=Owlv2ForObjectDetection.from_pretrained(M,torch_dtype=torch.float16).to(D).eval()
ids=np.zeros((len(G.PROMPTS),16),np.int64)
for n,(_,t) in enumerate(G.PROMPTS):ids[n,:len(t)]=t
ids=torch.tensor(ids,device=D);att=(ids>0).long()
def puan(img):
    h,w=img.shape[:2];s=max(h,w);k=np.full((s,s,3),128,np.uint8);k[:h,:w]=img
    x=cv2.resize(k,(960,960),interpolation=cv2.INTER_AREA)[:,:,::-1]/255.;x=((x-G.MEAN)/G.STD).astype(np.float32).transpose(2,0,1)[None]
    with torch.no_grad():o=net(input_ids=ids,attention_mask=att,pixel_values=torch.tensor(x,device=D).half())
    b=o.pred_boxes[0].float().cpu().numpy()*s;p=torch.sigmoid(o.logits[0].float()).cpu().numpy()
    c=np.stack([b[:,0]-b[:,2]/2,b[:,1]-b[:,3]/2,b[:,0]+b[:,2]/2,b[:,1]+b[:,3]/2],1);return p,np.clip(c,0,[w,h,w,h])
O={}
for n,f in enumerate(sorted(glob.glob('veri/cop/*.jpg'))):
    im=cv2.imread(f)
    if im is None:continue
    p,b=puan(im);t=np.maximum(p[:,G.BAG],p[:,G.PILE]);k=np.where(t-p[:,G.BIN]>.05,t,0)
    O[os.path.basename(f)]=[(round(c,3),[round(v,1) for v in x]) for c,x in G.pick(np.where(k>=.2,k,0),b,8)]
    if n%200==0:print(n,flush=True)
json.dump(O,open('cop_kutu.json','w'))
T=[max([c for c,_ in v],default=0) for v in O.values()];print(len(T),[(e,sum(x>=e for x in T)) for e in(.2,.3,.35,.4,.5)])
