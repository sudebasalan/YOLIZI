import os,sys
os.environ['YOLO_CONFIG_DIR']=r'gecici'
from ultralytics import YOLO
if __name__=='__main__':
    son=r'sonuc\yolizi3\weights\last.pt'
    if '--devam' in sys.argv:YOLO(son).train(resume=True)
    else:YOLO('yolov8s.pt').train(data='set.yaml',imgsz=640,batch=8,epochs=60,time=float(sys.argv[1]),patience=12,workers=3,project=r'sonuc',name='yolizi3',exist_ok=True,
        degrees=6,perspective=.0005,scale=.6,hsv_v=.5,hsv_s=.6,mixup=.05,close_mosaic=6,cos_lr=True,seed=1,plots=True,verbose=True)
