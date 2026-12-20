import json,cv2,numpy as np,random
C=json.load(open('cop_kutu.json'))
def kamyon(im):
    b=im[:,:260].astype(int);kirmizi=((b[:,:,2]>170)&(b[:,:,1]<70)&(b[:,:,0]<70))[240:].mean()
    g=im[15:70,15:420];return kirmizi>.006 and kirmizi<.2
def sayfa(L,ad,kutu=True):
    T=[]
    for n,k in enumerate(L):
        im=cv2.imread('veri/cop/'+k)
        for c,b in C[k] if kutu else []:
            if c>=.27:cv2.rectangle(im,tuple(map(int,b[:2])),tuple(map(int,b[2:])),(0,0,255),7)
        im=cv2.resize(im,(170,170));cv2.rectangle(im,(0,0),(44,20),(0,0,0),-1);cv2.putText(im,str(n+sayfa.b),(2,16),0,.55,(0,255,255),2);T.append(im)
    while len(T)%11:T.append(np.zeros((170,170,3),np.uint8))
    cv2.imwrite(f'gecici/{ad}.jpg',np.vstack([np.hstack(T[i:i+11]) for i in range(0,len(T),11)]),[1,88])
U=[k for k in sorted(C) if max([c for c,_ in C[k]],default=0)>=.35 and not kamyon(cv2.imread('veri/cop/'+k))]
json.dump(U,open('aday.json','w'));print(len(U))
for s in range(0,len(U),88):sayfa.b=s;sayfa(U[s:s+88],f's{s//88}')
random.seed(5);Z=[k for k in sorted(C) if not C[k] and not kamyon(cv2.imread('veri/cop/'+k))];print(len(Z));Z=random.sample(Z,min(len(Z),176));json.dump(Z,open('bos.json','w'))
for s in range(0,len(Z),88):sayfa.b=s;sayfa(Z[s:s+88],f'b{s//88}')
