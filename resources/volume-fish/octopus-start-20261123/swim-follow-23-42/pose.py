"""Fit the photographed projection and transport the specimen's own wrist sections in 3D."""
from pathlib import Path
import json
import sys

import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "volume-r29"))
from rebuild import STATIONS as U, coefficients, local_coordinates
from torso import warp_body

RIGHT = np.array([.285658, -.958332, 0.])
RIGHT /= np.linalg.norm(RIGHT)
CAM = np.column_stack((RIGHT, [0., 0., 1.], np.cross(RIGHT, [0., 0., 1.])))
CENTER = np.array([.116895, .896777, 4.297634])
PIXELS = np.array([54.5, -54.5])
FRAMES = 55.2 + .8 * np.arange(58)

def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1.e-10)

def ease(t):
    t = np.clip(t, 0., 1.)
    return t * t * (3. - 2. * t)

def project(p):
    return ((p - CENTER) @ CAM)[..., :2] * PIXELS + 180.

def turn_vectors(start, end):
    a, b = unit(start), unit(end)
    v = np.cross(a, b)
    s = np.linalg.norm(v, axis=-1)
    angle = np.arctan2(s, (a*b).sum(-1))
    rotation = v * (angle / np.maximum(s, 1.e-9))[..., None]
    return Rotation.from_rotvec(rotation.reshape(-1, 3)).as_matrix().reshape(end.shape[:-1] + (3, 3))

def run(work):
    base = np.load(work / "base.npz")
    material = np.load(HERE.parent / "glide-r30/material.npz")
    tracks = json.loads((HERE / "reference_tracks.json").read_text(encoding="utf8"))
    side = np.asarray(tracks["side"])
    # One map for the continuous web. Drive its midline with the visible
    # proximal bundle in the source, so neighboring cuffs cannot kink apart.
    mean_guide = side[:, [0,1,2,6,7], :15].mean(axis=1)
    mean_guide = gaussian_filter1d(mean_guide, .85, axis=0, mode="nearest")
    guide = PchipInterpolator(np.arange(55,102), mean_guide, axis=0)(FRAMES)
    old_guide = mean_guide[25]
    direction = unit(old_guide[-1] - old_guide[0])
    station = (old_guide - old_guide[0]) @ direction
    def body(points):
        posed = warp_body(points, FRAMES, base, tracks)
        xy = project(points)
        distance = (xy - old_guide[0]) @ direction
        off = xy - np.column_stack([np.interp(distance,station,x) for x in old_guide.T])
        along_old = np.column_stack([np.interp(distance,station,x) for x in unit(np.gradient(old_guide,axis=0)).T])
        for f, midline in enumerate(guide):
            along_new = np.column_stack([np.interp(distance,station,x) for x in unit(np.gradient(midline,axis=0)).T])
            theta = np.arctan2(along_old[:,0]*along_new[:,1]-along_old[:,1]*along_new[:,0], (along_old*along_new).sum(1))
            x, y = off.T
            rotated = np.column_stack((np.cos(theta)*x-np.sin(theta)*y,np.sin(theta)*x+np.cos(theta)*y))
            projected = np.column_stack([np.interp(distance,station,x) for x in midline.T]) + rotated
            delta = (projected-project(posed[f])) * ease((distance-4.)/24.)[:,None] / PIXELS
            posed[f] += delta @ CAM[:,:2].T
        return posed
    names = ["Eye_-1", "Eye_slit_-1", "Eye_1", "Eye_slit_1",
             "Open_siphon", "Oral_mound", "Oral_aperture"]
    output = {name: body(base[name]) for name in names}
    from carry import surfaces, align_free_sections
    output.update(surfaces(work, base, material, FRAMES, tracks, body, project, CAM, PIXELS))
    from torso import fix_surface
    fix_surface(output, base, FRAMES, work)
    from crown_outline import fit
    fit(output, material, FRAMES, tracks, project, CAM, PIXELS)
    from fair_wrist import fair, attach_cups
    fair(output, base, material, FRAMES)
    align_free_sections(output, material, FRAMES, tracks, project, CAM, PIXELS)
    from free_wrist_depth import resolve
    resolve(output, base, material, CAM)
    from web_surface import relax
    relax(output, base, material, project)
    attach_cups(output, base, material)
    for label, mesh in output.items():
        np.save(work / (label + "-target.npy"), mesh.astype("float32"))
    # Drive connected native bones with the same section orientations. Correctives
    # handle the skin at the shared web and its existing pose-to-bone offsets.
    rotations, axes = [], []
    for a, rod in enumerate(material["rest_rods"]):
        ids = np.flatnonzero(material["skin_weights"].argmax(1) == a)
        local = local_coordinates(material["skin_rest"][ids], rod)
        kernel = coefficients(local)[:, 0]
        axis = kernel @ base["skin"][ids]
        moved = kernel[None] @ output["skin"][:, ids]
        axes.append(moved)
        tangent = np.gradient(gaussian_filter1d(moved, 1.6, axis=1, mode="nearest"), axis=1)
        initial = np.gradient(gaussian_filter1d(axis, 1.6, axis=0, mode="nearest"), axis=0)
        rotations.append(turn_vectors(initial, tangent))
    np.save(work / "curves.npy", np.stack(axes, axis=1))
    bone_u = np.linspace(0., 1., 65)[:-1]
    r = np.stack([CubicSpline(U, t, axis=1)(np.clip(bone_u, U[0], 1.)) for t in rotations], axis=1)
    o = base["root"][:3, 3]
    probe = body(np.vstack((o, o + .01*np.eye(3))))
    rot = (probe[:, 1:] - probe[:, :1]).transpose(0, 2, 1) / .01
    u, _, v = np.linalg.svd(rot)
    root_r = u @ v
    root = np.broadcast_to(np.eye(4), (len(FRAMES), 4, 4)).copy()
    root[:, :3, :3] = root_r @ base["root"][:3, :3]
    root[:, :3, 3] = probe[:, 0]
    np.savez(work / "skeleton.npz", root=root, rotation=r, source_frames=FRAMES)

if __name__ == "__main__":
    run(Path(sys.argv[1]))
