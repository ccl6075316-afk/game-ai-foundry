"""Fair the eight moving wrist sections, carrying each sucker in the same material frame."""
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "volume-r29"))
from rebuild import along, coefficients, fair as fair_axis, frame_field, local_coordinates


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1.e-10)


def fade(value):
    value = np.clip(value, 0., 1.)
    return value * value * (3. - 2. * value)


def wrist_frame(coef):
    """Recover the moving axis, material roll and positive transverse scales."""
    center = fair_axis(coef[:, :, 0], 80.)
    tangent = unit(np.gradient(center, axis=1))
    across, dorsal = frame_field(center, coef[:, :, 2])
    # Parallel transport gives a common no-twist frame. The residual angle comes
    # from the actual oral-side surface, with short longitudinal reversals removed.
    raw_across = coef[:, :, 2]
    angle = np.unwrap(np.arctan2((raw_across * dorsal).sum(-1),
                                 (raw_across * across).sum(-1)), axis=1)
    angle = gaussian_filter1d(angle, 3.8, axis=1, mode="nearest")
    cs, sn = np.cos(angle)[:, :, None], np.sin(angle)[:, :, None]
    across = cs * across + sn * dorsal
    dorsal = np.cross(tangent, across)
    mag = []
    for vector in (coef[:, :, 2], coef[:, :, 3]):
        radial = vector - (vector * tangent).sum(-1, keepdims=True) * tangent
        mag.append(np.linalg.norm(radial, axis=-1))
    # Keep the asset's published cross-section and the candidate's slow size
    # variation. Suppress isolated LBS pinches without averaging skin vertices.
    mag = np.asarray(mag)
    measured = np.median(mag, axis=1, keepdims=True)
    mag = np.clip(mag, measured * .82, measured * 1.22)
    mag = gaussian_filter1d(mag, 3., axis=-1, mode="nearest")
    return center, across * mag[0, :, :, None], dorsal * mag[1, :, :, None]


def closest_barycentric(points, triangles):
    """Closest point on each candidate triangle, including all three edges."""
    x = points[:, None]
    a, b, c = triangles[:, :, 0], triangles[:, :, 1], triangles[:, :, 2]
    ba, ca, xa = b - a, c - a, x - a
    dot = lambda v, w: (v * w).sum(-1)
    bb, cc, bc = dot(ba, ba), dot(ca, ca), dot(ba, ca)
    div = np.maximum(bb * cc - bc**2, 1.e-18)
    u = (dot(xa, ba) * cc - dot(xa, ca) * bc) / div
    v = (dot(xa, ca) * bb - dot(xa, ba) * bc) / div
    face = np.stack((1. - u - v, u, v), axis=-1)
    choices = [face]
    for j in range(3):
        edge = triangles[:, :, (j + 1) % 3] - triangles[:, :, j]
        t = np.clip(dot(x - triangles[:, :, j], edge) / np.maximum(dot(edge, edge), 1.e-18), 0., 1.)
        weights = np.zeros_like(face)
        weights[:, :, j] = 1. - t
        weights[:, :, (j + 1) % 3] = t
        choices.append(weights)
    weights = np.stack(choices, axis=2)
    offset = np.einsum("nqas,nqsd->nqad", weights, triangles) - x[:, :, None]
    distance = dot(offset, offset)
    distance[:, :, 0] = np.where(face.min(-1) >= 0., distance[:, :, 0], np.inf)
    n = len(points)
    best, kind = np.unravel_index(distance.reshape(n, -1).argmin(-1), distance.shape[1:])
    return best, weights[np.arange(n), best, kind]


def attach_cups(output, base, material):
    """Keep the centre of each 8-vertex base ring planted on its own skin triangle."""
    faces = base["skin_faces"]
    triangles = material["skin_rest"][faces].astype(float)
    rest = material["cup_rest"].reshape(-1, 24, 3)
    base_center = rest[:, :8].mean(1)
    face_arms = material["skin_weights"][faces].mean(1).argmax(1)
    cup_arms = material["cup_weights"][::24].argmax(1)
    posed = output["cups"].reshape(len(output["cups"]), -1, 24, 3)
    for arm in range(8):
        ci = np.flatnonzero(cup_arms == arm)
        fi = np.flatnonzero(face_arms == arm)
        near = cKDTree(triangles[fi].mean(1)).query(base_center[ci], k=32)[1]
        candidates = fi[near]
        best, weights = closest_barycentric(base_center[ci], triangles[candidates])
        ids = candidates[np.arange(len(ci)), best]
        tri = triangles[ids]
        normal = unit(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]))
        foot = np.einsum("isd,is->id", tri, weights)
        rest_radius = np.linalg.norm(rest[ci, 8:16] - rest[ci, 8:16].mean(1)[:, None], axis=-1).mean(1)
        inset = ((base_center[ci] - foot) * normal).sum(-1) / rest_radius
        tri = output["skin"][:, faces[ids]]
        foot = np.einsum("fisd,is->fid", tri, weights)
        normal = unit(np.cross(tri[:, :, 1] - tri[:, :, 0], tri[:, :, 2] - tri[:, :, 0]))
        exterior_ring = posed[:, ci, 8:16]
        radius = np.linalg.norm(exterior_ring - exterior_ring.mean(2, keepdims=True), axis=-1).mean(2)
        target = foot + normal * (radius * inset)[:, :, None]
        posed[:, ci] += (target - posed[:, ci, :8].mean(2))[:, :, None]


def soften_short_folds(posed, base, material):
    """Taubin pass on the actual connected skin, weighted by rest edge length."""
    rest = material["skin_rest"]
    owners = material["skin_weights"].argmax(1)
    influence = np.zeros(len(rest))
    for arm, rod in enumerate(material["rest_rods"]):
        ids = np.flatnonzero(owners == arm)
        u = local_coordinates(rest[ids], rod)[:, 0]
        influence[ids] = fade((u - .12) / .14) * fade((.99 - u) / .06)
    edges = base["skin_edges"]
    start, end = np.vstack((edges, edges[:, ::-1])).T
    weights = 1. / np.maximum(np.linalg.norm(rest[start] - rest[end], axis=1), .02)
    weights /= np.bincount(start, weights=weights, minlength=len(rest))[start]
    neighbors = csr_matrix((weights, (start, end)), shape=(len(rest), len(rest)))
    points = posed.transpose(1, 0, 2).reshape(len(rest), -1).copy()
    for step in (.52, -.54) * 5:
        points += step * influence[:, None] * (neighbors @ points - points)
    posed[:] = points.reshape(len(rest), -1, 3).transpose(1, 0, 2)


def fair(output, base, material, frames):
    """Update posed skin and cups in place after the collar and head corrections."""
    if len(output["skin"]) != len(frames):
        raise ValueError("Wrist surfaces and the animation need the same frame count")
    skin_owners = np.argmax(material["skin_weights"], axis=1)
    original = {key: output[key].copy() for key in ("skin", "cups")}
    for arm, rod in enumerate(material["rest_rods"]):
        ids = np.flatnonzero(skin_owners == arm)
        coords = local_coordinates(material["skin_rest"][ids], rod)
        kernel = coefficients(coords)
        coeff = np.einsum("skv,fvd->fskd", kernel, original["skin"][:, ids], optimize=True)
        center, across, dorsal = wrist_frame(coeff)
        for label, key in (("skin", "skin"), ("cups", "cup")):
            w = material[key + "_weights"][:, arm]
            ids = np.flatnonzero(w > .0001)
            u, x, y = local_coordinates(material[key + "_rest"][ids], rod).T
            influence = w[ids] * fade((u - .09) / .14) * fade((1. - u) / .044)
            placed = along(center, u) + along(across, u) * x[None, :, None] + along(dorsal, u) * y[None, :, None]
            output[label][:, ids] += (placed - original[label][:, ids]) * influence[None, :, None]
    soften_short_folds(output["skin"], base, material)
    attach_cups(output, base, material)
