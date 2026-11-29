"""Separate overlapping free wrist sections along the unobserved camera depth axis."""
from pathlib import Path
import sys
import numpy as np
from scipy.ndimage import gaussian_filter1d

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "volume-r29"))
from rebuild import STATIONS, coefficients, local_coordinates

def resolve(output, base, material, camera):
    centers, radii = [], []
    ownership = material["skin_weights"].argmax(1)
    for a, rod in enumerate(material["rest_rods"]):
        ids = np.flatnonzero(ownership == a)
        coords = local_coordinates(material["skin_rest"][ids], rod)
        kernel = coefficients(coords)[:,0]
        center = kernel[None] @ output["skin"][:,ids]
        centers.append(gaussian_filter1d(center,1.,axis=1) @ camera)
        axis = kernel @ base["skin"][ids]
        tangent = np.gradient(axis,axis=0)
        tangent /= np.maximum(np.linalg.norm(tangent,axis=1,keepdims=True),1.e-8)
        radius = []
        for j,u in enumerate(STATIONS):
            points = base["skin"][ids[abs(coords[:,0]-u)<.026]] - axis[j]
            points -= (points @ tangent[j])[:,None] * tangent[j]
            radius.append(np.percentile(np.linalg.norm(points,axis=1),93))
        radii.append(gaussian_filter1d(radius,1.,mode="nearest"))
    centers = np.stack(centers,axis=1)
    original = centers[...,2].copy()
    z = original.copy()
    # The same crossing keeps its original front/back order; both skins move
    # in depth. The lateral projection and the attached cups move together.
    free = np.clip((STATIONS-.15)/.17,0.,1.)
    free = free*free*(3.-2.*free)
    pairs = []
    for a in range(1,8):
        for b in range(a):
            sep = centers[:,a,:,None,:2] - centers[:,b,None,:,:2]
            dist2 = (sep*sep).sum(-1)
            target = (radii[a][:,None]+radii[b][None,:]+.020)**2
            f,i,j = np.where((dist2 < target) & (free[:,None]>.01) & (free[None,:]>.01))
            sign = np.sign(original[f,a,i] - original[f,b,j])
            # At the L_II/L_III crossing, adjacent samples on the two broad
            # skins can suggest opposite depth orders. Keep the authored
            # near L_III in front across the entire overlapping middle section.
            if (a,b)==(2,1):
                crossing = (STATIONS[i]>.26)&(STATIONS[i]<.60)&(STATIONS[j]>.26)&(STATIONS[j]<.60)
                sign[crossing] = -1.
            gap = np.sqrt(target[i,j] - dist2[f,i,j])
            if (a,b)==(2,1):
                gap[crossing] += .047
            pairs.append((a,b,f,i,j,sign,gap))
    for _ in range(28):
        upper = np.zeros_like(z)
        lower = np.zeros_like(z)
        for a,b,f,i,j,sign,gap in pairs:
            miss = np.maximum(0.,gap - sign*(z[f,a,i]-z[f,b,j]))
            move = np.clip(.57*miss,0.,.085)*sign
            np.maximum.at(upper[:,a], (f,i), move)
            np.minimum.at(lower[:,a], (f,i), move)
            np.maximum.at(upper[:,b], (f,j), -move)
            np.minimum.at(lower[:,b], (f,j), -move)
        correction = gaussian_filter1d(upper+lower,2.,axis=2)
        z += gaussian_filter1d(correction,.8,axis=0) * free
    offsets = gaussian_filter1d(z-original,1.7,axis=2)
    for a,rod in enumerate(material["rest_rods"]):
        for name,key in [("skin","skin"),("cups","cup")]:
            w = material[key+"_weights"][:,a]
            ids = np.flatnonzero(w>.0001)
            u = local_coordinates(material[key+"_rest"][ids],rod)[:,0]
            delta = np.stack([np.interp(u,STATIONS,row) for row in offsets[:,a]]) * w[ids]
            output[name][:,ids] += delta[:,:,None] * camera[:,2]
