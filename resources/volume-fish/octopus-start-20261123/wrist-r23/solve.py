"""Sweep material sections along smooth traced arm paths and relax the inter-arm skin."""
from pathlib import Path
import sys
import numpy as np
from scipy.ndimage import gaussian_filter1d, gaussian_filter, map_coordinates
from scipy.sparse import coo_matrix,diags
from scipy.sparse.linalg import factorized
from scipy.spatial import cKDTree
from scipy.interpolate import CubicSpline

out=Path(__file__).resolve().parent
study=out.parent/'trace-r22'
sys.path.insert(0,str(study))
from camera import project,lift
from mantle import deform as mantle_shape

def ease(x):
    x=np.clip(x,0,1)
    return x*x*(3-2*x)

def unit(v):
    return v/np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1.e-9)

def angular_weights(rest,skin_weights,rods):
    angle=np.arctan2(rest[:,1],rest[:,0])
    a=np.arctan2(rods[:,0,1],rods[:,0,0])
    delta=np.abs((angle[:,None]-a+np.pi)%(2*np.pi)-np.pi)
    pair=np.argsort(delta,axis=1)[:,:2]
    da,db=np.take_along_axis(delta,pair,axis=1).T
    u=da/(da+db)
    r=np.linalg.norm(rest[:,:2],axis=1)
    # An arm retains its complete circumference. Interpolate across the web
    # only after leaving the arm's material strip in the open bind mesh.
    half_width=np.minimum(.29,.115/np.maximum(.12,r)/(da+db))
    part=.5*ease((u-half_width)/(.5-half_width))
    weights=np.zeros((len(rest),8))
    rr=np.arange(len(rest))
    weights[rr,pair[:,0]]=1-part
    weights[rr,pair[:,1]]=part
    # Bent distal tips can cross a radial sector in the open bind pose.
    distal=ease((r-1.32)/.48)
    specific=skin_weights[:,:8]
    specific=specific/np.maximum(specific.sum(1,keepdims=True),1.e-8)
    return (1-distal[:,None])*weights+distal[:,None]*specific

def frames(rod):
    tangent=unit(np.gradient(rod,axis=0))
    # A rotation-minimizing frame initialized on the anatomical root section.
    normal=np.empty_like(rod)
    ref=np.array([1.,0.,0.])
    normal[0]=unit(ref-tangent[0]*(ref@tangent[0]))
    for j in range(1,len(rod)):
        a,b=tangent[j-1:j+1]
        v=np.cross(a,b)
        normal[j]=normal[j-1]+np.cross(v,normal[j-1])+np.cross(v,np.cross(v,normal[j-1]))/(1+a@b+1.e-8)
    return np.stack((normal,unit(np.cross(tangent,normal)),tangent),axis=2)

class Material:
    def __init__(self,xyz,rest,weights,base,rest_rods):
        self.xyz=xyz
        self.weights=angular_weights(rest,weights,rest_rods)
        self.h=base[:,0,2].mean()-xyz[:,2]
        self.arm=ease((self.h+.37)/.41)
        self.sections=[]
        for i,rod in enumerate(base):
            idx=np.flatnonzero(self.weights[:,i]>.00001)
            near=xyz[idx]
            e=np.diff(rod,axis=0)
            d=near[:,None]-rod[None,:-1]
            frac=np.clip((d*e).sum(2)/(e*e).sum(1),0,1)
            diff=d-frac[:,:,None]*e
            j=np.argmin((diff*diff).sum(2),axis=1)
            q=frac[np.arange(len(j)),j]
            offset=near-(rod[j]*(1-q[:,None])+rod[j+1]*q[:,None])
            axes=frames(rod)
            local=np.einsum('nij,ni->nj',axes[j]*(1-q[:,None,None])+axes[j+1]*q[:,None,None],offset)
            self.sections.append((idx,j,q,local))
    def map(self,rods,base,translation,f):
        moving=ease(f/12.)
        opening=ease(f/19.)*(1-.66*ease((f-72)/54))
        target=np.zeros_like(self.xyz)
        for i,(idx,j,q,offset) in enumerate(self.sections):
            weight=self.weights[idx,i]
            # The scallop rises between opening arms; its attached margins
            # travel with the arms. No independent free-edge control point.
            between=np.clip((1-weight)*2,0,1)
            t=(j+q)*(1-.34*opening*between**1.4*(1-ease((self.h[idx]-.85)/.57)))
            j=t.astype(int).clip(0,63);q=(t-j)[:,None]
            line=rods[i]
            axes=frames(line)
            phase=t/64.
            # Enlarge the muscle belly, tapering through the tip and into the head.
            gain=1+moving*(.42+.30*opening)*np.exp(-((phase-.24)/.37)**2)*self.arm[idx]
            local=offset.copy()
            local[:,:2]*=gain[:,None]
            xyz=line[j]*(1-q)+line[j+1]*q+np.einsum('nij,nj->ni',axes[j]*(1-q[:,:,None])+axes[j+1]*q[:,:,None],local)
            target[idx]+=weight[:,None]*xyz
        return self.xyz+translation+self.arm[:,None]*(target-self.xyz-translation)

class OpenSections:
    """Re-open the measured tube sections and interpolate the thin web in its bind material."""
    def __init__(self,rest,base,weights,neutral_rods,rest_rods):
        self.weights=angular_weights(rest,weights,rest_rods)
        self.coords=[]
        centers=np.zeros_like(rest)
        open_width=np.zeros_like(rest)
        open_normal=np.zeros_like(rest)
        open_tangent=np.zeros_like(rest)
        self.angles=np.arctan2(rest_rods[:,0,1],rest_rods[:,0,0])
        self.h=neutral_rods[:,0,2].mean()-base[:,2]
        self.blend=ease((self.h+.34)/.42)
        self.radius=np.linalg.norm(rest[:,:2],axis=1)
        for i,path in enumerate(rest_rods):
            idx=np.flatnonzero(self.weights[:,i]>1.e-5)
            e=np.diff(path,axis=0)
            d=rest[idx,None]-path[None,:-1]
            q=np.clip((d*e).sum(2)/(e*e).sum(1),0,1)
            dist=d-q[:,:,None]*e
            j=np.argmin((dist*dist).sum(2),axis=1)
            q=q[np.arange(len(j)),j,None]
            w=self.weights[idx,i,None]
            tangent=unit(e[j])
            side=unit(np.cross([0.,0.,1.],tangent))
            normal=np.cross(tangent,side)
            centers[idx]+=w*(path[j]+q*e[j])
            open_width[idx]+=w*side
            open_normal[idx]+=w*normal
            open_tangent[idx]+=w*tangent
            self.coords.append((idx,j+q[:,0],w))
        off=rest-centers
        self.offset=np.column_stack([(off*unit(axis)).sum(1) for axis in (open_width,open_normal,open_tangent)])
    def posed(self,paths,f):
        open_up=ease(f/20)
        centers=np.zeros_like(self.offset)
        dirs=np.zeros((len(centers),3,3))
        for i,(idx,progress,w) in enumerate(self.coords):
            line=paths[i]
            tan=unit(np.gradient(line,axis=0))
            # Carry the dorsal surface to the outside of each arm as it bends.
            a=self.angles[i]
            circum=np.array([-np.sin(a),np.cos(a),0.])
            old=np.broadcast_to([0.,0.,-1.],tan.shape)
            v=np.cross(old,tan)
            side=unit(circum+np.cross(v,circum)+np.cross(v,np.cross(v,circum))/(1+(old*tan).sum(1)[:,None]+1.e-8))
            axes=np.stack((side,unit(np.cross(tan,side)),tan),axis=2)
            valley=(1-np.max(self.weights[idx],axis=1))*2
            retreat=.72*open_up*ease(valley)*(1-ease((self.radius[idx]-1.3)/.6))
            t=progress*(1-retreat)
            j=t.astype(int).clip(0,63)
            q=(t-j)[:,None]
            centers[idx]+=w*(line[j]*(1-q)+line[j+1]*q)
            dirs[idx]+=w[:,:,None]*(axes[j]*(1-q[:,:,None])+axes[j+1]*q[:,:,None])
        # Inter-arm area comes from material spread; only arm flesh receives a
        # radial gain, tapered to zero at the last sections.
        muscle=1-ease((1-self.weights.max(1))/.46)
        belly=np.exp(-((self.radius-1.25)/1.32)**2)
        expand=(.40+.22*(1-ease((f-62)/38)))*muscle*belly
        off=self.offset.copy()
        off[:,:2]*=(1+expand[:,None]*open_up)
        return centers+np.einsum('nij,nj->ni',dirs,off)

class Relax:
    def __init__(self,rest,faces,h):
        edge=np.concatenate([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]])
        ed=np.unique(np.sort(edge,axis=1),axis=0)
        i,j=ed.T
        # The triangulation varies greatly in density. Use inverse edge length
        # and normalize the positional fidelity by the local sum of weights.
        w=1/np.maximum(np.linalg.norm(rest[i]-rest[j],axis=1),.016)
        a=coo_matrix((np.r_[w,w],(np.r_[i,j],np.r_[j,i])),shape=(len(rest),len(rest))).tocsr()
        degree=np.asarray(a.sum(axis=1)).ravel()
        L=diags(degree)-a
        fidelity=.06+.36*ease((h-1.45)/1.25)+8*(1-ease((h+.25)/.32))
        self.pin=fidelity*degree
        self.solver=factorized((L+diags(self.pin)).tocsc())
        self.rest=rest
        self.average=diags(1/degree)@a
        self.region=ease((h+.26)/.38)*(1-ease((h-1.65)/1.0))
    def apply(self,target):
        # Retain slow changes in width and bend, while smoothing displacement
        # gradients between adjacent material regions at the attachment.
        delta=target-self.rest
        for _ in range(3):
            delta=self.solver(self.pin[:,None]*delta)
        posed=self.rest+delta
        smooth=posed.copy()
        for _ in range(16):
            smooth+=.53*(self.average@smooth-smooth)
            smooth-=.50*(self.average@smooth-smooth)
        return posed+self.region[:,None]*(smooth-posed)

class AttachedCups:
    """Carry each sucker on its own local patch of tissue."""
    def __init__(self,data):
        faces=data['cup_faces']
        assert not np.ptp(faces//24,axis=1).any()
        self.rest=data['cup_neutral'].reshape(-1,24,3)
        centers=data['cup_rest'].reshape(-1,24,3).mean(axis=1)
        dist,self.near=cKDTree(data['skin_rest']).query(centers,k=14)
        weights=1/np.maximum(dist,.012)**2
        self.w=weights/weights.sum(axis=1,keepdims=True)
        patch=data['skin_neutral'][self.near]
        self.center=np.sum(self.w[:,:,None]*patch,axis=1)
        self.offset=patch-self.center[:,None]

    def pose(self,skin):
        patch=skin[self.near]
        center=np.sum(self.w[:,:,None]*patch,axis=1)
        covariance=np.einsum('bki,bk,bkj->bij',self.offset,self.w,patch-center[:,None])
        u,_,vh=np.linalg.svd(covariance)
        u[:,:,-1]*=np.linalg.det(u@vh)[:,None]
        return ((self.rest-self.center[:,None])@(u@vh)+center[:,None]).reshape(-1,3)

def fit_opening(xyz,rows):
    uv,depth=project(xyz)
    flat=uv.reshape(-1,2)
    center,gain,shift=[np.interp(flat[:,1],np.arange(len(rows)),v) for v in rows.T]
    flat[:,0]=center+gain*(flat[:,0]-center)+shift
    return lift(uv,depth)

def fit_contours(xyz, field):
    uv,depth=project(xyz)
    for _ in range(6):
        points=(uv.reshape(-1,2)-1.5)/4.
        duv=np.stack([map_coordinates(c,points[:,::-1].T,order=1,mode='nearest')
                      for c in field.transpose(2,0,1)],axis=-1)
        uv+=.14*duv.reshape(uv.shape)
    return lift(uv,depth)

def carry_surface(original, target):
    """Move close layers together through a smooth field in posed 3D space."""
    pos=original.astype(float).copy()
    for radius,amount in [(.22,.65),(.19,.62),(.16,.58),(.14,.5),(.12,.45),
                          (.11,.42),(.10,.4),(.10,.38),(.09,.34)]:
        cell=radius/2.
        grid=(pos-pos.min(0))/cell+3.
        voxel=grid.round().astype(int)
        shape=tuple(voxel.max(0)+4)
        address=np.ravel_multi_index(voxel.T,shape)
        count=int(np.prod(shape))
        den=gaussian_filter(np.bincount(address,minlength=count).reshape(shape).astype(float),2.)
        delta=target-pos
        flow=[]
        for j in range(3):
            totals=np.bincount(address,weights=delta[:,j],minlength=count).reshape(shape)
            field=gaussian_filter(totals,2.)/np.maximum(den,1.e-8)
            flow.append(map_coordinates(field,grid.T,order=1))
        shift=np.stack(flow,axis=1)
        pos+=shift*np.minimum(amount,radius*.57/np.maximum(np.linalg.norm(shift,axis=1),1.e-7))[:,None]
    return pos

def shape_paths(base,tracks,trans):
    uv0,z0=project(base)
    u=np.linspace(0,1,65)
    keys=np.array([0,5,10,16,23,31,40,48,55,60,64])
    raw=gaussian_filter1d(tracks,1.25,axis=0,mode='nearest')
    smooth=gaussian_filter1d(raw,1.9,axis=2,mode='nearest')
    smooth[:,:,0]=raw[:,:,0]
    smooth[:,:,-1]=raw[:,:,-1]
    rods=[]
    for f,frame in enumerate(smooth):
        uv,depth=project(base+trans[f])
        start=ease(f/12)
        opening=ease(f/26.)*(1-ease((f-54)/40.))
        trail=ease((f-41)/54.)
        offsets=(z0[:,0]-z0[:,0].mean())[:,None]
        z=depth + opening*3.45*offsets*np.sin(np.pi*u) - trail*(2.55+depth-depth[:,:1])*ease(u)
        z+=trail*offsets*1.3*np.sin(np.pi*u*.82)
        target=CubicSpline(keys,frame[:,keys],axis=1,bc_type='natural')(np.arange(65))
        # Directly observed wrist crown moves slightly relative to the face.
        # Preserve its first tangent instead of pinning a length of straight arm.
        target+=((uv0-smooth[0])*(1-start))
        new=lift(target,z)
        if not f:new=base.copy()
        rods.append(new)
    return np.array(rods)

def run(scratch):
    data=np.load(scratch/'material.npz')
    neutral=np.load(study/'neutral.npy')
    trans=np.load(study/'heading-fit.npz')['translation'][:,2:]
    traces=np.load(study/'trace.npz')['uv']
    rods=shape_paths(neutral,traces,trans)
    fit=np.load(out/'opening-fit.npy') if '--uncalibrated' not in sys.argv else None
    controls=rods.copy() if fit is None else np.stack([fit_opening(r,v) for r,v in zip(rods,fit)])
    contour=None
    if fit is not None and '--before-contours' not in sys.argv:
        contour=np.load(out/'contour-fit.npz')['flow'].astype(float)/128
        contour=gaussian_filter(contour,(.65,1.2,1.2,0.))
    np.save(scratch/'paths.npy',controls)
    skin=Material(data['skin_neutral'],data['skin_rest'],data['skin_weights'],neutral,data['rest_rods'])
    cups=AttachedCups(data)
    skin_open=OpenSections(data['skin_rest'],skin.xyz,data['skin_weights'],neutral,data['rest_rods'])
    relax=Relax(data['skin_neutral'],data['skin_faces'],skin.h)
    cap=np.load(study/'mantle-neutral.npz')
    pulse=np.load(study/'mantle-motion.npy')
    for f in range(0,145,3):
        raw=skin.map(rods[f],neutral,trans[f],f)
        open_weight=ease(f/16.)
        raw+=open_weight*skin_open.blend[:,None]*(skin_open.posed(rods[f],f)-raw)
        new=relax.apply(raw)
        gain=ease(f/9)
        new=raw+gain*(new-raw)
        if fit is not None:
            new=fit_opening(new,fit[f])
        head=mantle_shape(skin.xyz,cap['weight'],cap['axis'],cap['hinge'],*pulse[f])+trans[f]
        pin=1-ease((skin.h+.27)/.30)
        new+=pin[:,None]*(head-new)
        if f:
            parent=np.load(scratch/f'parent-{f:03}.npy')
            # Start from the continuous previous shell and keep close layers
            # together when the single view leaves their ordering uncertain.
            new=carry_surface(parent,new)
            # Round short ridges while retaining the broader muscle envelope.
            for _ in range(24):
                new+=.63*relax.region[:,None]*(relax.average@new-new)
                new-=.30*relax.region[:,None]*(relax.average@new-new)
            new+=pin[:,None]*(head-new)
            if contour is not None:
                new=fit_contours(new,contour[f//3])
        if not f:new=skin.xyz.copy()
        cup=cups.pose(new)
        np.savez(scratch/f'pose-{f:03}.npz',skin=new.astype('float32'),cups=cup.astype('float32'))
if __name__=='__main__':
    run(Path(sys.argv[1]))
