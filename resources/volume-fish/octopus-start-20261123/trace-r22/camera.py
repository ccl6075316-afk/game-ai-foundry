"""The fixed Godot reference camera in Blender space and its 280px tracing plane."""
import numpy as np
yaw,pitch=.82,.24
back=np.array([np.sin(yaw)*np.cos(pitch),-np.cos(yaw)*np.cos(pitch),np.sin(pitch)])
right=np.array([np.cos(yaw),np.sin(yaw),0])
up=np.cross(back,right)
camera=np.array([.12,1.10,2.98])+10*back
focal=np.array([280*720/760,280])/.615

def project(xyz):
    v=xyz-camera
    z=v@-back
    uv=140+(v@np.stack((right,-up)).T)*focal/z[...,None]
    return uv,z

def lift(uv,z):
    q=(uv-140)/focal
    return camera+z[...,None]*(-back+q[...,0,None]*right-q[...,1,None]*up)
