"""Carry distal arm sections along the visible moving centerlines."""
from pathlib import Path
import numpy as np
import cv2
from scipy.ndimage import gaussian_filter1d, gaussian_filter
import sys
out=Path(__file__).resolve().parent
sys.path.insert(0,str(out.parent/'trace-r22'))
from camera import project,lift,back
sys.path.insert(0,str(out.parent/'wrist-r23'))
from solve import AttachedCups,fit_contours
from opening_fit import mask

def ease(t):
    t=np.clip(t,0,1)
    return t*t*(3-2*t)
def unit(a):
    return a/np.maximum(1e-8,np.linalg.norm(a,axis=-1,keepdims=True))
def basis(path):
    axis=unit(np.gradient(path,axis=-2))
    side=np.zeros_like(axis)
    side[:,16]=unit(np.cross(back,axis[:,16]))
    # Parallel transport from a well observed section; a tip pointing through
    # the camera must not flip the whole ring when its projected tangent reverses.
    for start,stop,step in [(16,64,1),(16,0,-1)]:
        for old in range(start,stop,step):
            j=old+step
            a,b=axis[:,old],axis[:,j]
            v=np.cross(a,b)
            n=side[:,old]
            side[:,j]=unit(n+np.cross(v,n)+np.cross(v,np.cross(v,n))/np.maximum(1.e-6,1+(a*b).sum(1))[:,None])
    return np.stack((side,np.cross(axis,side),axis),axis=-1)
def at(array,node):
    j=np.floor(node).astype(int).clip(0,63)
    fraction=(node-j).reshape((1,len(j))+(1,)*(array.ndim-2))
    return array[:,j]+fraction*(array[:,j+1]-array[:,j])

def read_sections(trace):
    # Sample a crosscut perpendicular to each traced arm. At overlap retain the
    # neighboring path and limit the width inferred from the merged silhouette.
    source=cv2.VideoCapture(str(out.parent/'model-swim-i2v/swim-endpoints.mp4'))
    offsets=np.linspace(-7,7,29)
    shifts=[]
    radii=[]
    for paths in trace:
        ok,frame=source.read()
        if not ok:raise ValueError('incomplete reference')
        region=mask(cv2.resize(frame,(560,560),interpolation=cv2.INTER_AREA)).astype('uint8')
        distance=(cv2.distanceTransform(region,cv2.DIST_L2,5)-cv2.distanceTransform(1-region,cv2.DIST_L2,5))/2
        tangent=unit(np.gradient(paths,axis=1))
        side=np.stack((-tangent[:,:,1],tangent[:,:,0]),axis=-1)
        coords=paths[:,:,None,:]+side[:,:,None,:]*offsets[None,None,:,None]
        values=cv2.remap(distance,(coords.reshape(-1,29,2)*2+.5).astype('float32'),None,cv2.INTER_LINEAR).reshape(8,65,29)
        score=np.minimum(values,5.5)-.075*offsets**2
        w=np.exp(2*(score-score.max(2,keepdims=True)))
        w/=w.sum(2,keepdims=True)
        shifts.append((w@offsets)[:,:,None]*side)
        radii.append((w*values).sum(2))
    return gaussian_filter(shifts,(2,0,2,0)),gaussian_filter(radii,(2,0,2))

def clear_distal_crossings(skin,material):
    """Give crossing distal sections clearance along the unobserved camera depth."""
    centers=[];radii=[];members=[]
    progress=np.linspace(.24,.995,49)
    for i,rod in enumerate(material['rest_rods']):
        v=rod[-1]-rod[0]
        u=(material['skin_rest']-rod[0])@v/(v@v)
        idx=np.flatnonzero((material['skin_weights'].argmax(1)==i)&(u>.20))
        kernel=np.exp(-.5*((u[idx,None]-progress)/.012)**2)
        kernel/=kernel.sum(0)
        center=np.einsum('vk,fvc->fkc',kernel,skin[:,idx],optimize=True)
        j=np.abs(u[idx,None]-progress).argmin(1)
        tangent=unit(np.gradient(center,axis=1))
        off=skin[:,idx]-center[:,j]
        radius=np.linalg.norm(np.cross(off,tangent[:,j]),axis=-1)@kernel
        centers.append(center);radii.append(radius);members.append((idx,u[idx]))
    uv,z=project(np.array(centers))
    radii=np.clip(np.array(radii)*1.12+.012,.026,.21)
    delta=np.zeros_like(z)
    for _ in range(8):
        response=np.zeros_like(z)
        for i in range(8):
            for j in range(i):
                a=(z+delta)[i,:,:,None];b=(z+delta)[j,:,None,:]
                lateral=(uv[i,:,:,None]-uv[j,:,None,:])*((a+b)/2)[:,:,:,None]*.615/280.
                need=np.sqrt(np.maximum(0.,(radii[i,:,:,None]+radii[j,:,None,:])**2-(lateral*lateral).sum(-1)))
                gap=a-b
                demand=np.maximum(0.,need-np.abs(gap))*np.sign(gap)
                response[i]+=np.max(demand,axis=2)+np.min(demand,axis=2)
                response[j]-=np.max(demand,axis=1)+np.min(demand,axis=1)
        response=gaussian_filter(response,(0,2.4,1.6))
        delta+=.38*response*ease((progress-.24)/.13)
    delta=np.clip(delta,-.32,.32)
    for i,(idx,u) in enumerate(members):
        xy,depth=project(skin[:,idx])
        displacement=np.stack([np.interp(u,progress,row,left=0) for row in delta[i]])
        # Resolve the two repeatedly occluded pairs in depth after the recoil.
        # Signs and amounts use the side-view contact sweep.
        lane={6:.44,7:-.44,1:-.40,2:.40}.get(i,0.)
        stage=ease((np.arange(145)-58)/20)[:,None]
        skin[:,idx]=lift(xy,depth+displacement*ease(np.arange(145)/12)[:,None]+lane*stage*ease((u-.2)/.35))

def distal(skin,cups,material):
    trace=np.load(out.parent/'trace-r22/trace.npz')['uv']
    trace=gaussian_filter1d(gaussian_filter1d(trace,1.35,axis=0,mode='nearest'),1.,axis=2,mode='nearest')
    shifts,radii=read_sections(trace)
    rest=material['skin_rest']
    weights=material['skin_weights']
    original=material['skin_neutral']
    phases=np.arange(145)
    for arm,rod in enumerate(material['rest_rods']):
        axis=rod[-1]-rod[0]
        rod_progress=(rod-rod[0])@axis/(axis@axis)
        s=(rest-rod[0])@axis/(axis@axis)
        idx=np.flatnonzero((weights.argmax(1)==arm)&(s>.16))
        node=np.interp(s[idx],rod_progress,np.arange(65))
        # Section centers are measured from the continuous surface, not a single vertex.
        dist=node[:,None]-np.arange(65)
        kernel=np.exp(-.5*(dist/1.05)**2)
        kernel/=np.maximum(kernel.sum(0),1e-20)
        curve=kernel.T@original[idx]
        center=np.einsum('vs,fvc->fsc',kernel,skin[:,idx],optimize=True)
        uv0,z0=project(curve)
        _,depth=project(center)
        depth=gaussian_filter1d(gaussian_filter1d(depth,2.0,axis=0,mode='nearest'),1.35,axis=1,mode='nearest')
        desired=trace[:,arm]+shifts[:,arm]
        # The lower opening in the previous fit arrived several frames late.
        # Advance only the moving distal sections around the first broad opening.
        for j in range(16,65):
            advance=3.4*ease((j-16)/17)*ease((phases-20)/17)*(1-ease((phases-50)/16))
            desired[:,j]=np.stack([np.interp(phases+advance,phases,v) for v in desired[:,j].T],axis=-1)
        desired+=np.exp(-phases/8)[:,None,None]*(uv0-trace[0,arm])
        path=lift(desired,depth)
        base_axes=basis(curve[None])
        base_center=at(curve[None],node)[0]
        offset=np.einsum('vji,vj->vi',at(base_axes,node)[0],original[idx]-base_center)
        frame_axes=at(basis(path),node)
        perpendicular=np.einsum('fvij,vj->fvi',frame_axes[:,:,:,:2],offset[:,:2])
        # Quantify radius in the projection of this specific section. The
        # inherited neutral pose narrows some arms even after they separate.
        radius=(kernel.T@np.abs(offset[:,0]))*1.55
        px=np.maximum(.7,radius[None,:]*(280/.615)/depth)
        scale=np.clip(radii[:,arm]/px,1.,1.52)
        scale=1+ease(phases/16)[:,None]*(scale-1)
        segment=np.linalg.norm(np.gradient(path,axis=1),axis=-1)
        rest_length=np.linalg.norm(np.gradient(curve,axis=0),axis=-1)
        stretch=np.clip(segment/np.maximum(rest_length,.003),.18,1.6)
        bend=np.linalg.norm(np.gradient(unit(np.gradient(path,axis=1)),axis=1),axis=-1)
        safe_radius=.75*segment/np.maximum(bend,.025)
        taper=ease((np.arange(65)-39)/14)
        scale*=1+taper*(np.clip(safe_radius/np.maximum(radius,1.e-4),.55,1)-1)
        new=at(path,node)+at(scale[:,:,None],node)*perpendicular+frame_axes[:,:,:,2]*offset[:,2,None]*at(stretch[:,:,None],node)
        weight=ease((s[idx]-.25)/.39)[None,:]*ease(phases/12)[:,None]
        skin[:,idx]+=weight[:,:,None]*(new-skin[:,idx])
    clear_distal_crossings(skin,material)
    if '--before-contours' not in sys.argv:
        fields=np.load(out/'contour-fit.npz')['flow'].astype(float)/128
        fields=gaussian_filter(fields,(1.15,1.05,1.05,0))
        for f in range(145):
            j=f//3;mix=(f%3)/3
            field=(1-mix)*fields[j]+mix*fields[min(j+1,48)]
            skin[f]=fit_contours(skin[f],field*.86)
    # Bind the cup center and its rim to the same moving surface.
    attach=AttachedCups(material)
    for f in range(145):
        cups[f]=attach.pose(skin[f])
