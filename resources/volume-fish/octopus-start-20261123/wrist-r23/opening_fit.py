"""Calibrate the broad opening against fixed-camera render rows, without fitting individual edges."""
from pathlib import Path
import sys,cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d

out=Path(__file__).resolve().parent
base=out.parent/'trace-r22'
def mask(im):
    b,g,r=cv2.split(im.astype('float32'))
    return (r>85)&(r>.67*b)&(b+g+r>270)
def edges(m):
    data=np.full((280,2),np.nan)
    for i,row in enumerate(m):
        xx=np.flatnonzero(row)
        if len(xx)>3:data[i]=[xx[0]/2.,xx[-1]/2.]
    sel=np.isfinite(data[:,0])
    return np.stack([np.interp(np.arange(280),np.flatnonzero(sel),v[sel]) for v in data.T],1)
def run(folder):
    marks=np.load(base/'heading-fit.npz')['marks']
    cap=cv2.VideoCapture(str(out.parent/'model-swim-i2v/swim-endpoints.mp4'))
    rows=[]
    for f in range(145):
        ok,raw=cap.read();assert ok
        native=cv2.imread(str(folder/f'oblique-{f:03}.png'))
        e,a=[edges(mask(cv2.resize(im,(560,560),interpolation=cv2.INTER_AREA))[1::2]) for im in [raw,native]]
        mw=a[:,1]-a[:,0]
        gain=(e[:,1]-e[:,0])/np.maximum(6,mw)
        eye_y=marks[f,0,1]
        y=np.arange(280)-eye_y
        gate=np.clip((y-11)/13,0,1)*np.clip((120-y)/30,0,1)
        center=a.mean(1)
        delta=np.clip(e.mean(1)-center,-10,10)
        strength=.94
        params=np.column_stack([center,1+strength*gate*(np.clip(gain,.78,1.48)-1),strength*gate*delta])
        rows.append(gaussian_filter1d(params,3,axis=0,mode='nearest'))
    values=gaussian_filter1d(rows,1.4,axis=0,mode='nearest')
    values[0,:,1:]=[1,0]
    np.save(out/'opening-fit.npy',values.astype('float32'))
if __name__=='__main__':run(Path(sys.argv[1]))
