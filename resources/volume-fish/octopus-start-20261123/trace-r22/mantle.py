"""Fit local mantle lift to the observed top and upper sides, independent of face heading."""
from pathlib import Path
import numpy as np
from camera import project
out=Path(__file__).resolve().parent

def deform(points,weight,axis,hinge,angle,stretch):
    rel=points-hinge
    rel=rel+weight[:,None]*stretch*np.outer(rel@axis,axis)
    t=weight*angle
    y=rel[:,1]*np.cos(t)-rel[:,2]*np.sin(t)
    z=rel[:,1]*np.sin(t)+rel[:,2]*np.cos(t)
    return np.column_stack((rel[:,0],y,z))+hinge

if __name__=='__main__':
    import cv2
    from scipy.optimize import least_squares
    from scipy.ndimage import gaussian_filter1d
    data=np.load(out/'mantle-neutral.npz')
    pts=data['points'];w=data['weight'];u=data['axis'];hinge=data['hinge']
    take=(w>.001)|(pts[:,2]>4.39)
    pts=pts[take];w=w[take]
    states=np.load(out/'heading-fit.npz')
    marks=states['marks'];shifts=states['translation'][:,2:]
    cap=cv2.VideoCapture(str(out.parent/'model-swim-i2v/swim-endpoints.mp4'))
    angles=np.radians([-155,-140,-125,-110,-95,-80,-65,-50,-35,-20,0])
    dirs=np.stack([np.cos(angles),np.sin(angles)])
    last=np.zeros(2);params=[];gaps=[]
    def shape_support(p,eye):
        keep=(p[:,1]<eye[1]+.7)&(abs(p[:,0]-eye[0])<54)
        return (p[keep]@dirs).max(0)
    for f,shift in enumerate(shifts):
        ok,im=cap.read();assert ok
        small=cv2.resize(im,(560,560),interpolation=cv2.INTER_AREA)
        b,g,r=cv2.split(small.astype(float))
        yy,xx=np.where((r>85)&(r>.67*b)&(b+g+r>270))
        eye=marks[f,0]
        obs=shape_support(np.stack([xx,yy],1)/2,eye)
        def prediction(p):
            q,_=project(deform(pts,w,u,hinge,*p)+shift)
            return shape_support(q,eye)
        if f==0:offset=obs-prediction(last)
        def residual(p):
            return np.r_[prediction(p)+offset-obs,(p-last)*4,p*[.6,1.3]]
        last=least_squares(residual,last,bounds=([-.82,-.24],[.82,.32]),max_nfev=24,loss='soft_l1',f_scale=1.).x
        params.append(last.copy());gaps.append([np.mean(abs(prediction(np.zeros(2))+offset-obs)),np.mean(abs(prediction(last)+offset-obs))])
    params=gaussian_filter1d(params,1.4,axis=0,mode='nearest');params[0]=0
    np.save(out/'mantle-motion.npy',params)
    print('pitch degrees and axial stretch',np.round(np.column_stack([np.rad2deg(params[:,0]),params[:,1]])[::12],2))
    print('mean static and moving support error',np.mean(gaps,axis=0))
