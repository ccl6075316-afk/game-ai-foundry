"""Fit the visible loaded arcs from fixed-camera strokes to R24 material sections."""
from pathlib import Path
import sys
import cv2
import numpy as np
from scipy.interpolate import CubicSpline,PchipInterpolator
from scipy.ndimage import gaussian_filter, gaussian_filter1d
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import factorized

out=Path(__file__).resolve().parent
parent=out.parent
sys.path[:0]=[str(parent/'flow-r24'),str(parent/'trace-r22'),str(parent/'wrist-r23')]
from camera import project,lift,back
from distal import unit,ease
from opening_fit import mask
from solve import AttachedCups,carry_surface
from trajectory import design

grid=np.linspace(.15,.995,60)

def sections(rest,weights,rods,skin):
    result=[]
    for arm,rod in enumerate(rods):
        vec=rod[-1]-rod[0]
        u=(rest-rod[0])@vec/(vec@vec)
        idx=np.flatnonzero(weights.argmax(1)==arm)
        kernel=np.exp(-.5*((u[idx,None]-grid)/.015)**2)
        kernel[u[idx]<.10]=0
        kernel/=np.maximum(kernel.sum(0),1.e-15)
        center=np.einsum('vs,fvc->fsc',kernel,skin[:,idx],optimize=True)
        result.append((idx,u[idx],kernel,center))
    return result

def material_sample(values,u):
    step=np.interp(u,grid,np.arange(len(grid)))
    j=np.minimum(step.astype(int),len(grid)-2)
    blend=(step-j).reshape((1,len(j))+(1,)*(values.ndim-2))
    return values[:,j]*(1-blend)+values[:,j+1]*blend

def arclength(x):
    return np.r_[0,np.cumsum(np.linalg.norm(np.diff(x,axis=0),axis=1))]

def read_strokes(original):
    anchors={}
    for line in (out/'bend-traces.txt').read_text().splitlines():
        if not line or line.startswith('#'):continue
        if ',' not in line:
            frame=int(line)
            anchors[frame]=[]
            continue
        pts=np.array([list(map(float,node.split(','))) for node in line.split()])/2+[23,69.5]
        length=arclength(pts)
        curve=CubicSpline(length,pts,bc_type='natural')(np.linspace(0,length[-1],300))
        length=arclength(curve)
        raw=arclength(original[frame,len(anchors[frame])])
        parameter=.70*raw/raw[-1]+.30*np.linspace(0,1,len(raw))
        anchors[frame].append(np.stack([np.interp(parameter,length/length[-1],v) for v in curve.T],axis=-1))
    return {f:np.stack(curves) for f,curves in anchors.items()}

def tangent_timing(anchors,arm,original):
    poses={f:points[arm] for f,points in anchors.items()}
    if arm==5:
        for row in (out/'hook-timing.txt').read_text().splitlines():
            if not row or row.startswith('#'):continue
            if ',' not in row:
                f=int(row)
                continue
            pts=np.array([list(map(float,p.split(','))) for p in row.split()])/2+[23,69.5]
            lengths=arclength(pts)
            curve=CubicSpline(lengths,pts,bc_type='natural')(np.linspace(0,lengths[-1],300))
            lengths=arclength(curve)
            orig=arclength(original[f,arm])
            u=.70*orig/orig[-1]+.30*np.linspace(0,1,len(orig))
            poses[f]=np.stack([np.interp(u,lengths/lengths[-1],v) for v in curve.T],axis=-1)
    keys=sorted(poses)
    poses=np.stack([poses[f] for f in keys])
    segments=np.diff(poses,axis=1)
    angles=np.unwrap(np.unwrap(np.arctan2(segments[:,:,1],segments[:,:,0]),axis=1),axis=0)
    times=np.arange(keys[0],keys[-1]+1)
    interpolate=lambda values:PchipInterpolator(keys,values,axis=0)(times)
    theta=interpolate(angles)
    pieces=interpolate(np.linalg.norm(segments,axis=-1))[:,:,None]*np.stack((np.cos(theta),np.sin(theta)),axis=-1)
    root=interpolate(poses[:,0])
    shape=root[:,None]+np.concatenate((np.zeros((len(times),1,2)),np.cumsum(pieces,axis=1)),axis=1)
    residual=interpolate(poses[:,-1])-shape[:,-1]
    return times,shape+np.linspace(0,1,len(grid))[None,:,None]*residual[:,None]

def reference_curves(original):
    anchors=read_strokes(original)
    cap=cv2.VideoCapture(str(parent/'model-swim-i2v/swim-endpoints.mp4'))
    gray=[];distance=[]
    for _ in range(145):
        ok,frame=cap.read()
        if not ok:raise ValueError('reference timebase')
        im=cv2.resize(frame,(560,560),interpolation=cv2.INTER_AREA)
        fg=mask(im).astype('uint8')
        distance.append((cv2.distanceTransform(fg,cv2.DIST_L2,5)-cv2.distanceTransform(1-fg,cv2.DIST_L2,5))/2)
        gray.append(cv2.cvtColor(cv2.resize(im,(280,280),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY))
    solver=cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    solver.setFinestScale(0)
    def advect(points,a,b):
        flow=solver.calc(gray[a],gray[b],None)
        return points+cv2.remap(flow,points.astype('float32'),None,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    anchors[17]=original[17];anchors[106]=original[106]
    target=original.copy()
    keys=sorted(anchors)
    for a,b in zip(keys,keys[1:]):
        front=[anchors[a]];rear=[anchors[b]]
        for j in range(a,b):front.append(advect(front[-1],j,j+1))
        for j in range(b,a,-1):rear.append(advect(rear[-1],j,j-1))
        for f,left,right in zip(range(a,b+1),front,reversed(rear)):
            mix=ease((f-a)/(b-a))
            target[f]=(1-mix)*left+mix*right
    target=gaussian_filter(target,(1.15,0,.80,0))
    for arm in range(8):
        times,controlled=tangent_timing(anchors,arm,original)
        mix=ease((times-25)/11)*(1-ease((times-88)/12))*(.98 if arm==5 else .76)
        target[times,arm]+=mix[:,None,None]*(controlled-target[times,arm])
    tangent=unit(np.gradient(target,axis=2))
    side=np.stack((-tangent[:,:,:,1],tangent[:,:,:,0]),axis=-1)
    radius=[];offset=[]
    cuts=np.linspace(-5,5,21)
    for f,xy in enumerate(target):
        pts=xy[:,:,None]+side[f,:,:,None]*cuts[None,None,:,None]
        d=cv2.remap(distance[f],(2*pts+.5).reshape(-1,21,2).astype('float32'),None,cv2.INTER_LINEAR).reshape(8,60,-1)
        score=np.minimum(d,6)-.14*cuts**2
        w=np.exp(2*(score-score.max(2,keepdims=True)))
        w/=w.sum(2,keepdims=True)
        offset.append(w@cuts)
        radius.append((w*d).sum(2))
    target+=.45*gaussian_filter(offset,(1.6,0,1.4))[:,:,:,None]*side
    # Around the widest sweep the R24 skin and temporal basis round the turn.
    # Correct just its outside apex, keeping both long flanks at their traced positions.
    for frame in range(50,76):
        curve=target[frame,5]
        lengths=arclength(curve)
        apex=np.argmax(curve[12:46,0])+12
        local=np.exp(-.5*((lengths-lengths[apex])/7.5)**2)
        curve[:,0]+=.98*np.exp(-.5*((frame-64)/4.5)**2)*local
    return target,gaussian_filter(radius,(1.8,0,1.8))

def transport(offset,a,b):
    cross=np.cross(a,b)
    return offset+np.cross(cross,offset)+np.cross(cross,np.cross(cross,offset))/np.maximum(.01,1+(a*b).sum(-1,keepdims=True))

def muscle_sections(rest,rod,idx,u,kernel,dst,depth,radius,offset):
    """Retain the bind-pose circumference while matching visible muscle width."""
    v=unit(rod[-1]-rod[0])
    across=unit(np.cross([0,0,1.],v))
    ring=rest[idx]-material_sample((kernel.T@rest[idx])[None],u)[0]
    material=np.column_stack((ring@across,ring[:,2]))
    # Recover the rotation around the arm from the same material in the old take.
    tangent=unit(np.gradient(dst,axis=1))
    side=unit(np.cross(back,tangent))
    normal=np.cross(tangent,side)
    side_v=unit(material_sample(side,u))
    normal_v=unit(material_sample(normal,u))
    x=(offset*side_v).sum(-1)
    y=(offset*normal_v).sum(-1)
    real=(x*material[:,0]+y*material[:,1])@kernel
    imag=(y*material[:,0]-x*material[:,1])@kernel
    roll=unit(gaussian_filter(np.stack((real,imag),axis=-1),(2.4,2.0,0)))
    co,si=material_sample(roll,u).transpose(2,0,1)
    radius_rest=np.sqrt((material**2).sum(1)@kernel)
    # The measured outline can widen at a crossing. Use neighbouring tissue
    # to bound the gain and preserve the physical taper right at the tip.
    want=np.minimum(np.maximum(radius,.6)*depth/449.,radius_rest[None,:]*2.10)
    want*=1-.60*ease((grid-.945)/.056)
    k=material_sample((want/np.maximum(radius_rest,.004))[:,:,None],u)
    cross_section=side_v*(co*material[:,0]-si*material[:,1])[:,:,None]+normal_v*(si*material[:,0]+co*material[:,1])[:,:,None]
    return material_sample(dst,u)+k*cross_section

def repair(skin,cups,material):
    parts=sections(material['skin_rest'],material['skin_weights'],material['rest_rods'],skin)
    centers=np.stack([part[-1] for part in parts],axis=1)
    original,depth=project(centers)
    target,radius=reference_curves(original)
    fit=out/'radius-fit.npz'
    if fit.exists() and '--before-radius' not in sys.argv:
        radius*=np.load(fit)['gain']
    # Dark tissue and occluded centerlines make individual crosscuts unreliable.
    # Fit a taper per arm using the visible middle third and retain only broad
    # variations in girth. A brief eclipse must not pinch a muscle to a thread.
    taper=.22+5.9*((1-grid)/.85)**.70
    mid=(grid>.28)&(grid<.69)
    measured=np.median(radius[:,:,mid]/taper[mid],axis=2)
    broad=taper[None,None]*np.clip(gaussian_filter1d(measured,4,axis=0),.84,1.23)[:,:,None]
    radius=.76*broad+.24*gaussian_filter(np.clip(radius,.80*broad,1.25*broad),(2,0,3))
    stage=ease((np.arange(145)-26)/15)*(1-ease((np.arange(145)-68)/13))
    motion=np.zeros_like(skin)
    stiffness=np.zeros(skin.shape[1])
    # The three hooks on camera-right carry this correction. Preserve the
    # cross sections of the neighbouring arms through the crossover.
    stroke_weight=material['skin_weights'][:,:8]@np.array([.12,.12,.12,.94,.85,1.,.12,.12])
    for arm,(idx,u,kernel,line) in enumerate(parts):
        # Give the front and rear arms separate depth through the shared crown.
        lane={6:-.19,7:.21,3:.14,4:.05,5:-.08}.get(arm,0.)
        z=depth[:,arm]
        chord=z[:,:1]+np.linspace(0,1,len(grid))*(z[:,-1:]-z[:,:1])
        z=chord+gaussian_filter(z-chord,(2.4,4.5))
        dst=lift(target[:,arm],z+lane*stage[:,None]*ease((grid-.05)/.22))
        tangent=unit(np.gradient(line,axis=1))
        axis=unit(np.gradient(dst,axis=1))
        center=material_sample(line,u)
        offset=skin[:,idx]-center
        off=transport(offset,unit(material_sample(tangent,u)),unit(material_sample(axis,u)))
        dest=material_sample(dst,u)
        uv,_=project(dest+off)
        xy,_=project(dest)
        tang=unit(np.gradient(target[:,arm],axis=1))
        side=np.stack((-tang[:,:,1],tang[:,:,0]),axis=-1)
        width=np.abs(((uv-xy)*material_sample(side,u)).sum(-1))@kernel
        gain=np.clip((radius[:,arm]-.12)/np.maximum(.6,1.55*width),.87,1.72)
        gain=gaussian_filter(gain,(1.6,2))
        axis_v=unit(material_sample(axis,u))
        radial=off-axis_v*(off*axis_v).sum(-1,keepdims=True)
        posed=dest+off+radial*(material_sample(gain[:,:,None],u)-1)
        tube=muscle_sections(material['skin_rest'],material['rest_rods'][arm],idx,u,kernel,dst,depth[:,arm],radius[:,arm],off)
        tube_mix=.54*ease((u-.145)/.17)*(1-.70*ease((u-.93)/.065))
        posed+=tube_mix[None,:,None]*(tube-posed)
        onset=ease((u-.02)/.18)
        motion[:,idx]=stage[:,None,None]*onset[None,:,None]*(posed-skin[:,idx])
        proximal=u<grid[0]
        t=np.clip(u[proximal]/grid[0],0,1)
        pull=dst-line
        slope=(pull[:,3]-pull[:,0])*grid[0]/(grid[3]-grid[0])
        shift=ease(t)[None,:,None]*pull[:,0,None]+(t**3-t**2)[None,:,None]*slope[:,None]
        motion[:,idx[proximal]]=stage[:,None,None]*shift
        stiffness[idx]=1-ease((u-.13)/.26)
    # Spread the displacement across shared web vertices at the attachments.
    faces=material['skin_faces']
    edges=np.unique(np.sort(np.concatenate((faces[:,[0,1]],faces[:,[1,2]],faces[:,[0,2]])),axis=1),axis=0)
    i,j=edges.T
    graph=coo_matrix((np.ones(2*len(i)),(np.r_[i,j],np.r_[j,i])),shape=(len(stiffness),len(stiffness))).tocsr()
    average=diags(1/np.maximum(1,np.asarray(graph.sum(1)).ravel()))@graph
    rest=material['skin_rest']
    radial=np.linalg.norm(rest[:,:2],axis=1)
    edge_dist=np.full(len(rest),1.)
    for arm,rod in enumerate(material['rest_rods']):
        idx=parts[arm][0]
        tangent=unit((rod[-1]-rod[0])[:2])
        edge_dist[idx]=np.abs((rest[idx,:2]-rod[0,:2])@np.array([-tangent[1],tangent[0]]))
    core=(1-ease((edge_dist-.09)/.08))*ease((radial-.62)/.50)
    head=(1-ease((radial-.30)/.25))
    fidelity=.001+1.7*core+15*ease((radial-1.05)/.37)+10*head
    degree=np.asarray(graph.sum(1)).ravel()
    lap=diags(degree)-graph
    # Relax the web between anatomically attached arm margins and the head.
    # Pin outer arm sections to their fitted muscle cross sections.
    weight=fidelity*degree
    solve=factorized((lap+diags(weight)).tocsc())
    attach=AttachedCups(material)
    for f in np.flatnonzero(stage):
        delta=motion[f]
        for _ in range(16):delta+=.55*stiffness[:,None]*(average@delta-delta)
        old=skin[f].copy()
        posed=old+delta
        curvature=(lap@old)*(.10+.90*np.maximum(core,head))[:,None]
        carried=solve(weight[:,None]*posed+curvature)
        surface=posed+stage[f]*(carried-posed)
        safe=carry_surface(old,surface)
        joint=1-ease((radial-.68)/.72)
        corrected=surface+joint[:,None]*(safe-surface)
        skin[f]=old+stroke_weight[:,None]*(corrected-old)
        changed=attach.pose(skin[f])-attach.pose(old)
        cups[f]+=changed
    return target

if __name__=='__main__':
    scratch=Path(sys.argv[1])
    baseline=np.load(scratch/'r24.npz')
    skin=baseline['skin'];cups=baseline['cups']
    target=repair(skin,cups,np.load(scratch/'material.npz'))
    np.save(scratch/'target.npy',target)
    np.save(scratch/'skin-goal.npy',skin)
    np.save(scratch/'cups-goal.npy',cups)
    np.save(scratch/'time-basis.npy',design())
