"""Reconstruct free arms in material coordinates, keeping one oriented section for skin and suckers."""
from pathlib import Path
import sys
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.interpolate import CubicSpline
from scipy.linalg import solve as linear_solve

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'bend-r25'))
from bend import project, lift, unit, ease, transport
from camera import camera
from scipy.interpolate import PchipInterpolator

STATIONS = np.linspace(.065,1.,80)
FRAMES = np.arange(32,81)
TEMPORAL = ease((FRAMES-32)/10.) * ease((80-FRAMES)/10.)

# Visible outside and inside arcs on the left of the generated lateral view,
# sampled in its 720 px square. Identity across independent takes is an inference.
LATERAL = {
    7: {
        44:[(239,291),(188,306),(137,321),(114,349),(115,377),(130,396),(163,416),(195,431),(207,452)],
        56:[(244,292),(191,306),(135,308),(100,324),(85,347),(89,374),(107,396),(147,412),(177,428)],
        68:[(261,297),(212,308),(159,315),(115,311),(87,321),(71,345),(73,370),(88,392),(117,406)]},
    6: {
        44:[(250,296),(208,310),(177,331),(157,353),(153,382),(162,412),(184,437),(207,456),(211,483)],
        56:[(263,296),(217,311),(179,329),(153,354),(139,389),(139,423),(155,447),(183,460),(209,477)],
        68:[(272,298),(225,317),(186,338),(153,368),(132,400),(122,431),(130,456),(149,471),(177,478)]}}

def lateral_depth(arm, xy, depth):
    if arm not in LATERAL:
        return depth
    yaw,pitch=1.86,.07
    back=np.array([np.sin(yaw)*np.cos(pitch),-np.cos(yaw)*np.cos(pitch),np.sin(pitch)])
    right=np.array([np.cos(yaw),np.sin(yaw),0.])
    eye=np.array([.12,1.10,2.98])+1.35*np.array([-.285658,.958332,0.])+10.*back
    focal=720./.84
    root=lift(xy[:,0],depth[:,0])-eye
    root_x=360.+focal*(root@right)/(root@-back)
    curves=[]
    knots=[44,56,68]
    for f in knots:
        pts=np.array(LATERAL[arm][f])
        arc=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(pts,axis=0),axis=1))]
        u=(STATIONS-STATIONS[0])/(STATIONS[-1]-STATIONS[0])
        curves.append(PchipInterpolator(arc/arc[-1],pts[:,0]-pts[0,0])(u))
    image_x=root_x[:,None]+PchipInterpolator(knots,curves,axis=0)(np.clip(FRAMES,44,68))
    q=(image_x-360.)/focal
    ray=lift(xy,np.ones_like(depth))-camera
    offset=camera-eye
    new=(q*(offset@-back)-offset@right)/(ray@right-q*(ray@-back))
    mix=.91*ease((STATIONS-.085)/.26)
    return depth+(fair(new[:,:,None],45.)[:,:,0]-depth)*mix[None,:]

def local_coordinates(points, rod):
    direction = rod[-1]-rod[0]
    relative = points-rod[0]
    return np.column_stack((relative@direction/(direction@direction),
                            relative@unit(np.cross([0.,0.,1.],direction)), relative[:,2]))

def coefficients(coords):
    # Fit the material axis and its two basis vectors while accounting for the longitudinal slope.
    # Nonuniform sampling of an elliptical ring must not pull its estimated centre sideways.
    rows = []
    for s in STATIONS:
        u,x,y = coords.T
        w = np.exp(-.5*((u-s)/.025)**2)
        xmat = np.column_stack((np.ones(len(u)),u-s,x,y))
        rows.append(np.linalg.solve(xmat.T@(w[:,None]*xmat)+1.e-9*np.eye(4),xmat.T*w))
    return np.array(rows)

def fair(curve, strength):
    # Penalize changes of tangent, with natural end conditions.
    n=len(STATIONS)
    diff = np.diff(np.eye(n),n=2,axis=0)
    weights=np.ones(n)
    weights[[0,-1]]=4.
    mat=np.diag(weights)+strength*(diff.T@diff)
    values=(curve*weights[None,:,None]).transpose(1,0,2)
    return linear_solve(mat,values.reshape(n,-1),assume_a='pos').reshape(values.shape).transpose(1,0,2)

def along(samples, u):
    return CubicSpline(STATIONS,samples,axis=1)(np.clip(u,STATIONS[0],STATIONS[-1]))

def frame_field(center, observed_side):
    tangent = unit(np.gradient(center,STATIONS,axis=1))
    j=10
    side=np.empty_like(tangent)
    side[:,j]=unit(observed_side[:,j]-tangent[:,j]*np.sum(observed_side[:,j]*tangent[:,j],axis=1,keepdims=True))
    for step,stop in ((1,len(STATIONS)),(-1,-1)):
        for k in range(j+step,stop,step):
            side[:,k]=unit(transport(side[:,k-step],tangent[:,k-step],tangent[:,k]))
    return side, np.cross(tangent,side)

def deform(work, old):
    mat=np.load(old/'material.npz')
    model=np.load(work/'r28.npz')
    skin=model['skin'][FRAMES]
    original={'skin':skin,'cups':model['cups'][FRAMES]}
    result={name:v.copy() for name,v in original.items()}
    owners={name:mat[key].argmax(1) for name,key in [('skin','skin_weights'),('cups','cup_weights')]}
    for a,rod in enumerate(mat['rest_rods']):
        idx=np.flatnonzero(owners['skin']==a)
        coords=local_coordinates(mat['skin_rest'][idx],rod)
        fits=np.einsum('skv,fvd->fskd',coefficients(coords),skin[:,idx],optimize=True)
        center=fits[:,:,0]; xy,z=project(center)
        # Maintain the original camera trace. Spread the unobserved depth change across
        # the whole arm instead of turning sharply into one of eight constant-depth planes.
        xy_fair=fair(xy,13.)
        depth=fair(z[:,:,None],43000.)
        # Suppress the flat distal depth shelf by carrying some proximal slope into the tip.
        straight=z[:,[0]]+(z[:,[-1]]-z[:,[0]])*(STATIONS[None,:]-STATIONS[0])/(STATIONS[-1]-STATIONS[0])
        depth=.69*depth[:,:,0]+.31*straight
        depth=lateral_depth(a,xy_fair,depth)
        target=lift(xy_fair,depth)
        target=gaussian_filter1d(target,.68,axis=0,mode='nearest')
        across,dorsal=frame_field(target,gaussian_filter1d(fits[:,:,2],1.8,axis=0,mode='nearest'))
        tangent=unit(np.gradient(center,axis=1))
        scale=[]
        for basis in (fits[:,:,2],fits[:,:,3]):
            radial=basis-tangent*np.sum(tangent*basis,axis=2,keepdims=True)
            scale.append(gaussian_filter1d(np.clip(np.linalg.norm(radial,axis=2),.70,1.68),3.7,axis=1))
        # Both transverse directions share part of their scale; this limits flattened sections.
        radius=np.sqrt(scale[0]*scale[1])
        ax=across*(.7*radius+.3*scale[0])[:,:,None]
        ay=dorsal*(.7*radius+.3*scale[1])[:,:,None]
        for name,key in [('skin','skin_rest'),('cups','cup_rest')]:
            chosen=np.flatnonzero(owners[name]==a)
            u,x,y=local_coordinates(mat[key][chosen],rod).T
            place=along(target,u)+along(ax,u)*x[None,:,None]+along(ay,u)*y[None,:,None]
            weight=ease((u-.215)/.18)
            if a in (1,3,4,5):
                weight*=.38
            if name=='skin':
                weight*=1-ease((mat['skin_weights'][chosen,8]-.01)/.34)
            amount=TEMPORAL[:,None]*weight[None,:]
            result[name][:,chosen]+=amount[:,:,None]*(place-original[name][:,chosen])
    for name,mesh in result.items():
        if not np.isfinite(mesh).all(): raise ValueError(name)
        np.save(work/(name+'-delta.npy'),mesh-original[name])

if __name__=='__main__':
    deform(*map(Path,sys.argv[1:]))
