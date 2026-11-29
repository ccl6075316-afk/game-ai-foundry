"""Fair the joined wrist bases and carry a stable material section along each moving arm."""
from pathlib import Path
import sys

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import splu

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "swim-follow-23-42"))
from fair_wrist import attach_cups, fade, unit
from rebuild import STATIONS, along, coefficients, frame_field, local_coordinates


def connected_fair(skin, base, material, influence, distance2=.0012, restore=True):
    """Remove small sharp folds using distances on the bound material surface."""
    faces = base["skin_faces"]
    bind = material["skin_rest"]
    p = bind[faces]
    double_area = np.linalg.norm(np.cross(p[:, 1]-p[:, 0], p[:, 2]-p[:, 0]), axis=1)
    rows, cols, values = [], [], []
    for k in range(3):
        c, d = (k+1) % 3, (k+2) % 3
        cot = ((p[:, c]-p[:, k]) * (p[:, d]-p[:, k])).sum(1) / np.maximum(double_area, 1.e-12)
        rows.extend((faces[:, c], faces[:, d]))
        cols.extend((faces[:, d], faces[:, c]))
        values.extend((cot / 2., cot / 2.))
    graph = coo_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(cols))),
                       shape=(len(bind), len(bind))).tocsr()
    graph.data = np.maximum(graph.data, 0.)
    laplacian = diags(np.asarray(graph.sum(1)).ravel()) - graph
    mass = np.bincount(faces.ravel(), weights=np.repeat(double_area / 6., 3), minlength=len(bind))
    factor = splu((diags(mass) + distance2 * diags(influence) @ laplacian).tocsc())
    def smooth(vertices):
        for _ in range(3):
            vertices = factor.solve(mass[:, None] * vertices)
        return vertices
    first = smooth(skin.transpose(1, 0, 2).reshape(len(bind), -1))
    # A second pass estimates the lost low-frequency width. Restore it before
    # fitting material sections, including across the continuous inter-arm web.
    restored = 2. * first - smooth(first) if restore else first
    return restored.reshape(len(bind), -1, 3).transpose(1, 0, 2)


def tube_frame(coeff):
    c = coeff[:, :, 0]
    tangent = unit(np.gradient(c, STATIONS, axis=1))
    side, dorsal = frame_field(c, coeff[:, :, 2])
    radial = coeff[:, :, 2:]
    radial = radial - (radial * tangent[:, :, None]).sum(-1)[..., None] * tangent[:, :, None]
    sizes = np.linalg.norm(radial, axis=-1)
    raw_roll = np.arctan2((radial[:, :, 0] * dorsal).sum(-1), (radial[:, :, 0] * side).sum(-1))
    roll = np.unwrap(np.unwrap(raw_roll, axis=1), axis=0)
    return c, tangent, side, dorsal, sizes, roll


def rotate_basis(tangent, side, dorsal, angle):
    v = np.cos(angle)[..., None] * side + np.sin(angle)[..., None] * dorsal
    return tangent, v, np.cross(tangent, v)


def carry_cup_rings(cups):
    """Keep the three rings of a sucker together as its patch bends and turns."""
    posed = cups.reshape(len(cups), -1, 24, 3)
    centers = posed[:, :, :8].mean(2, keepdims=True)
    local = posed - centers
    rim = local[:, :, 8:16]
    radius = np.linalg.norm(rim - rim.mean(2, keepdims=True), axis=-1).mean(2)
    median_radius = np.median(radius, axis=0)
    sample = np.abs(radius - median_radius).argmin(axis=0)
    neutral = local[sample, np.arange(len(sample))]
    # Fit a rotation to all three authored rings. Independently moving their
    # vertices at an arm crossing shears an initially round aperture.
    cross = np.einsum("cvi,fcvj->fcij", neutral, local, optimize=True)
    left, _, right = np.linalg.svd(cross)
    left[..., -1] *= np.sign(np.linalg.det(left @ right))[..., None]
    rotation = left @ right
    size = gaussian_filter1d(radius, 2., axis=0, mode="nearest")
    size = np.clip(size / radius[sample, np.arange(len(sample))], .94, 1.06)
    posed[:] = centers + (neutral[None] @ rotation) * size[:, :, None, None]


def seat_cups(output, base, material):
    """Place stable apertures on the final skin after wrist width and depth edits."""
    carry_cup_rings(output["cups"])
    attach_cups(output, base, material)


def refine(output, base, material, frames, previous_skin=None):
    """Fair moving skin in place, leaving suction cup seating to the final pass."""
    if len(output["skin"]) != len(frames):
        raise ValueError("Expected one complete tissue pose per sample")
    original = output["skin"].copy()
    rods = material["rest_rods"]
    coords = [local_coordinates(material["skin_rest"], rod) for rod in rods]
    weights = material["skin_weights"]
    influence = np.zeros(len(weights))
    for a, coord in enumerate(coords):
        u = coord[:, 0]
        influence += weights[:, a] * (1. - fade((u - .28) / .20))
    if previous_skin is not None:
        # Diffuse the new displacement across the connected web. Independent
        # motions on adjacent wrist bases otherwise fold shared triangles.
        original = previous_skin + connected_fair(original-previous_skin, base, material, influence,
                                                   distance2=.007, restore=False)
    fair = connected_fair(original, base, material, influence)
    result = fair.copy()
    for a, coord in enumerate(coords):
        ids = np.flatnonzero(weights.argmax(1) == a)
        kernel = coefficients(coord[ids])
        src = np.einsum("skv,fvd->fskd", kernel, original[:, ids], optimize=True)
        fit = np.einsum("skv,fvd->fskd", kernel, fair[:, ids], optimize=True)
        c, t, side, dorsal, sizes, roll = tube_frame(fit)
        old_center, _, _, _, old_sizes, _ = tube_frame(src)
        raw_basis = rotate_basis(t, side, dorsal, roll)
        # Retain the underlying bend. Cross-section roll and shape can lag by
        # a fraction of the beat without accelerating the whole centerline.
        new_roll = gaussian_filter1d(gaussian_filter1d(roll, 3.5, axis=1, mode="nearest"),
                                     2.0, axis=0, mode="nearest")
        new_basis = rotate_basis(t, side, dorsal, new_roll)
        target_size = gaussian_filter1d(old_sizes, 3.0, axis=0, mode="nearest")
        ratio = np.clip(target_size / np.maximum(sizes, .05), .88, 1.26)
        vi = np.flatnonzero(weights[:, a] > .0001)
        u = coord[vi, 0]
        blend = weights[vi, a] * fade((u-.19)/.16) * fade((.99-u)/.055)
        delta = fair[:, vi] - along(c, u)
        placed = along(c + (old_center - c) * fade((STATIONS-.17)/.16)[None, :, None], u)
        for k, (old, new) in enumerate(zip(raw_basis, new_basis)):
            component = (delta * unit(along(old, u))).sum(-1)
            component = gaussian_filter1d(component, 2.0, axis=0, mode="nearest")
            if k:
                component *= along(ratio[:, :, k-1:k], u)[:, :, 0]
            placed += component[:, :, None] * unit(along(new, u))
        result[:, vi] += (placed - fair[:, vi]) * blend[None, :, None]
    output["skin"][:] = result
