"""Transfer the moving bend in the Seedance shot to fixed material sections on the project rig."""
from pathlib import Path
import argparse
import shutil
import sys

import numpy as np
from scipy.interpolate import CubicSpline, make_lsq_spline
from scipy.ndimage import gaussian_filter, gaussian_filter1d

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "swim-follow-23-42"
sys.path.insert(0, str(OLD))
from pose import CAM, CENTER, FRAMES, PIXELS, ease, project, turn_vectors, unit
from rebuild import STATIONS as U, along, coefficients, local_coordinates
from free_wrist_depth import resolve
from surface import refine, seat_cups
from flow_depth import separate


def spline(samples, values, interior, axis, at):
    knots = np.r_[[samples[0]] * 4, interior, [samples[-1]] * 4]
    return make_lsq_spline(samples, values, knots, axis=axis)(at)


def bind_stations(center, reference):
    """Fixed material-to-image correspondence at source frame 80. Never rematch each pose."""
    poly = np.diff(reference, axis=0)
    off = center[:, None] - reference[None, :-1]
    fraction = np.clip((off * poly).sum(-1) / np.maximum((poly * poly).sum(-1), 1.e-8), 0., 1.)
    residual = off - fraction[:, :, None] * poly
    closest = np.argmin((residual * residual).sum(-1), axis=1)
    q = (closest + fraction[np.arange(len(U)), closest]) / len(poly)
    q = np.maximum.accumulate(q)
    tail = ease((U - .81) / .19)
    q += (1. - q[-1]) * tail
    q = spline(U, q, [.25, .50, .74], 0, U)
    return np.clip(q, 0., 1.)


def target_curves(reference, old_curves):
    frames = reference["frames"].astype(float)
    s = reference["stations"]
    planar = reference["side"]
    # Texture flow distinguishes a moving material cross-section from a fraction
    # of the projected path. A partial correction limits drift at occlusions.
    material_s = s + .60 * (reference["material_fraction"] - s)
    registered = np.empty_like(planar)
    for f in range(len(frames)):
        for a in range(8):
            registered[f, a] = np.column_stack([np.interp(material_s[f, a], s, v) for v in planar[f, a].T])
    parts = []
    for a in range(8):
        fixed = bind_stations(project(CubicSpline(FRAMES, old_curves[:, a], axis=0)(80.)), planar[25, a])
        path = registered[:, a]
        # Fit an entire space-time sheet, not individual bones at isolated poses.
        # Relative motion is fitted before restoring the path's translating base.
        anchor = path[:, :1]
        relative = spline(frames, path - anchor, np.arange(59., 101., 4.), 0, FRAMES)
        curve = spline(s, relative, np.arange(.09, .99, .10), 1, fixed)
        xy = curve + spline(frames, anchor, np.arange(59., 101., 4.), 0, FRAMES)
        before = old_curves[:, a]
        # In the opening the two outer edges are already better registered in
        # the donor. Preserve their tangent on the visible middle third only.
        if a in (2, 7):
            center = .54 if a == 2 else .67
            window = np.exp(-.5 * ((fixed - center) / .145) ** 2)
            weight = (1. - ease((FRAMES - 60.) / 7.))[:, None] * window
            xy += weight[..., None] * (project(before) - xy)
        depth = ((before - CENTER) @ CAM)[..., 2]
        depth = spline(FRAMES, depth, np.arange(60., 100., 5.), 0, FRAMES)
        depth = spline(U, depth, np.arange(.15, .95, .11), 1, U)
        parts.append(CENTER + np.dstack(((xy - 180.) / PIXELS, depth)) @ CAM.T)
    return np.stack(parts, axis=1)


def steer(name, old, material, centers, targets):
    """Carry transverse tissue around the new tangent, including the shared bases."""
    weights = material[name + "_weights"]
    original = old.copy()
    for a, rod in enumerate(material["rest_rods"]):
        ids = np.flatnonzero(weights[:, a] > .0001)
        u = local_coordinates(material[name + "_rest"][ids], rod)[:, 0]
        w = weights[ids, a] * ease((u + .052) / .20)
        c, d = centers[:, a], targets[:, a]
        old_axis = unit(np.gradient(gaussian_filter1d(c, 1.25, axis=1), axis=1))
        new_axis = unit(np.gradient(d, axis=1))
        tangent_rot = turn_vectors(unit(along(old_axis, u)), unit(along(new_axis, u)))
        cross_section = original[:, ids] - along(c, u)
        moved = along(d, u) + (tangent_rot @ cross_section[..., None])[..., 0]
        old[:, ids] += (moved - original[:, ids]) * w[None, :, None]
    return old


def fit_width(output, reference, material, curves):
    """Match persistent visible widths, using open-water banks from the source clip."""
    measured = reference["halfwidth"]
    u_src = reference["stations"]
    mesh = output["skin"]
    rest = material["skin_rest"]
    weights = material["skin_weights"]
    source = reference["material_fraction"]
    drift = u_src + .60 * (source - u_src)
    for a in (0, 1, 2, 6, 7):
        ids = np.flatnonzero(weights.argmax(1) == a)
        coords = local_coordinates(rest[ids], material["rest_rods"][a])
        c = coefficients(coords)[:, 0][None] @ mesh[:, ids]
        projected = project(c)
        normal = unit(np.gradient(projected, axis=1))[..., [1, 0]] * [-1., 1.]
        actual = project(mesh[:, ids])
        radius = np.zeros(projected.shape[:2])
        for j, s in enumerate(U):
            points = actual[:, abs(coords[:, 0] - s) < .026]
            widths = abs(((points - projected[:, j:j+1]) * normal[:, j:j+1]).sum(-1))
            radius[:, j] = np.percentile(widths, 93, axis=1)
        fixed = bind_stations(project(curves[31, a]), reference["side"][25, a])
        log_ratio = np.zeros_like(radius)
        valid = np.zeros_like(radius)
        for f, fr in enumerate(FRAMES):
            k = min(round(fr) - 55, 46)
            mapped = np.interp(fixed, u_src, drift[k, a])
            j = np.clip(np.rint(mapped * (len(u_src)-1)).astype(int), 0, len(u_src)-1)
            width = measured[k, a, j]
            mask = np.isfinite(width) & (reference["edge_confidence"][k, a, j] > 1.)
            log_ratio[f, mask] = np.log(np.maximum(width[mask], .3) / np.maximum(radius[f, mask], .3))
            valid[f, mask] = 1.
        # Broad temporal pooling keeps the girth stable as adjacent arms overlap.
        weight = gaussian_filter(valid, (8., 4.))
        ratio = np.exp(gaussian_filter(log_ratio, (8., 4.)) / np.maximum(weight, .10))
        factor = np.clip(ratio, .67, 1.35) - 1.
        vi = np.flatnonzero(weights[:, a] > .0001)
        u = local_coordinates(rest[vi], material["rest_rods"][a])[:, 0]
        offset = mesh[:, vi] - along(c, u)
        tangent = unit(along(unit(np.gradient(c, axis=1)), u))
        radial = offset - tangent * (offset*tangent).sum(-1)[..., None]
        influence = weights[vi, a] * ease((u - .06) / .18)
        mesh[:, vi] += radial * along(factor[..., None], u) * influence[None, :, None]


def curl_tips(output, reference, material):
    """Fit the distal skin itself where the source tip curls back through its own path."""
    trace = np.load(HERE / "distal-hooks.npz")
    traced_frames = trace["frames"]
    along_hook = np.arange(trace["xy"].shape[2])
    skin = output["skin"]
    for h, tag in enumerate(trace["tags"]):
        a = list(reference["tags"]).index(tag)
        ids = np.flatnonzero(material["skin_weights"].argmax(1) == a)
        coord = local_coordinates(material["skin_rest"][ids], material["rest_rods"][a])
        ids, coord = ids[coord[:, 0] > .76], coord[coord[:, 0] > .76]
        u = coord[:, 0]
        s = np.linspace(.77, u.max(), 155)
        kernels = []
        for station in s:
            delta = u - station
            w = np.exp(-.5 * (delta / .009) ** 2)
            design = np.column_stack((np.ones(len(u)), delta, coord[:, 1:]))
            kernels.append(np.linalg.solve(design.T @ (w[:, None] * design) + 1.e-9*np.eye(4),
                                           design.T * w)[0])
        center = np.array(kernels)[None] @ skin[:, ids]
        before = project(center)
        speed = np.linalg.norm(np.gradient(before, s, axis=1), axis=-1)
        native_per_u = np.clip(np.median(speed[:, (s>.85)&(s<.95)], axis=1) * 960./360., 390., 780.)
        distance = (s[-1]-s[None]) * native_per_u[:, None]
        data = trace["xy"][:, h]
        seen = np.isfinite(data).all(-1)
        filled = np.zeros_like(data)
        for j in along_hook:
            ok = seen[:, j]
            if ok.any():
                for k in range(2):
                    filled[:, j, k] = np.interp(traced_frames, traced_frames[ok], data[ok, j, k])
        tracked = CubicSpline(traced_frames, filled, axis=0)(np.clip(FRAMES, traced_frames[0], traced_frames[-1]))
        confidence = np.stack([np.interp(FRAMES, traced_frames, row.astype(float), left=0., right=0.)
                               for row in seen.T], axis=1)
        confidence = gaussian_filter1d(confidence, 1., axis=0, mode="nearest")
        after = before.copy()
        for f, d in enumerate(distance):
            strength = np.interp(d, along_hook, confidence[f], right=0.)
            strength *= 1. - ease((d - 19.) / 16.)
            strength *= ease((FRAMES[f] - traced_frames[0]) / 3.)
            if traced_frames[-1] < FRAMES[-1]:
                strength *= ease((traced_frames[-1] - FRAMES[f]) / 3.)
            xy = np.column_stack([np.interp(d, along_hook, v) for v in tracked[f].T])
            after[f] += strength[:, None] * (xy - before[f])
        target = center + ((after - before) / PIXELS) @ CAM[:, :2].T
        old_axis = unit(np.gradient(center, s, axis=1))
        new_axis = unit(np.gradient(target, s, axis=1))
        def eval_at(values):
            return CubicSpline(s, values, axis=1)(np.clip(u, s[0], s[-1]))
        turn = turn_vectors(eval_at(old_axis), eval_at(new_axis))
        cross_section = skin[:, ids] - eval_at(center)
        # The hook has a thin return stroke. Taper both transverse directions
        # together while retaining the original cap and its longitudinal offset.
        taper = .30 * (1. - ease((distance-4.)/17.)) * confidence[:, :1]
        curled = ease((FRAMES-62.)/4.) * ease((83.-FRAMES)/4.)
        curled += .85 * ease((FRAMES-88.)/5.) * ease((101.-FRAMES)/3.)
        taper *= curled[:, None]
        axis = unit(eval_at(old_axis))
        radial = cross_section - axis * (cross_section*axis).sum(-1, keepdims=True)
        tissue = cross_section - eval_at(taper[..., None]) * radial
        skin[:, ids] += eval_at(target-center) + (turn @ tissue[..., None])[..., 0] - cross_section


def fit_exterior(output, material):
    keys = np.load(HERE / "outline-keys.npz")
    skin, rest = output["skin"], material["skin_rest"]
    weights = material["skin_weights"]
    t = np.clip(FRAMES, keys["source_frames"][0], keys["source_frames"][-1])
    for h, a in enumerate(keys["arms"]):
        ids = np.flatnonzero(weights.argmax(1) == a)
        u = local_coordinates(rest[ids], material["rest_rods"][a])
        center = coefficients(u)[:, 0][None] @ skin[:, ids]
        guides = CubicSpline(keys["source_frames"], keys["guides"][:, h], axis=0)(t)
        shifts = CubicSpline(keys["source_frames"], keys["delta"][:, h], axis=0)(t)
        # Use the physical shaft, not the deformed skin nearest the next arm.
        # All vertices in one material ring receive one continuous correction.
        xy = project(center)
        offsets = np.empty_like(xy)
        for f, guide in enumerate(guides):
            vec = np.diff(guide, axis=0)
            off = xy[f, :, None] - guide[None, :-1]
            frac = np.clip((off * vec).sum(-1) / np.maximum((vec*vec).sum(-1), 1.e-6), 0., 1.)
            j = ((off - frac[..., None]*vec)**2).sum(-1).argmin(1)
            station = j + frac[np.arange(len(U)), j]
            gain = ease((station-10.)/2.) * ease((28.-station)/2.)
            offsets[f] = gain[:, None] * np.column_stack([np.interp(station, np.arange(33), v)
                                                          for v in shifts[f].T])
        offsets = gaussian_filter(offsets, (.65, 1., 0.))
        vi = np.flatnonzero(weights[:, a] > .0001)
        pos = local_coordinates(rest[vi], material["rest_rods"][a])[:, 0]
        delta = along(offsets, pos) * weights[vi, a][None, :, None]
        skin[:, vi] += (delta / PIXELS) @ CAM[:, :2].T


def hide_far_tips(output, material):
    # Two permanently occluded tips travel behind long visible arms. Match
    # the distal directions of the posed 3D arms in the crossing's side view.
    skin, rest = output["skin"], material["skin_rest"]
    owners = material["skin_weights"].argmax(1)
    curves = []
    for a, rod in enumerate(material["rest_rods"]):
        ids = np.flatnonzero(owners == a)
        k = coefficients(local_coordinates(rest[ids], rod))[:, 0]
        curves.append(project(k[None] @ skin[:, ids]))
    for a, front0, front1 in ((4,2,1), (5,1,0)):
        back = curves[a]
        targets = []
        for index in (front0, front1):
            front = curves[index][:, 8:]
            gap = back[:, :, None] - front[:, None]
            station = np.linalg.norm(gap, axis=-1).argmin(-1).astype(float)
            station = gaussian_filter(station, (1.3, 2.2))
            targets.append(np.stack([np.column_stack([np.interp(j, np.arange(len(row)), v)
                                                     for v in row.T]) for j, row in zip(station, front)]))
        blend = ease((FRAMES-78.) / 8.)[:, None, None]
        delta = targets[0]*(1.-blend) + targets[1]*blend - back
        delta *= np.minimum(1., 7./np.maximum(np.linalg.norm(delta, axis=-1, keepdims=True), .001))
        ids = np.flatnonzero(owners == a)
        s = local_coordinates(rest[ids], material["rest_rods"][a])[:, 0]
        skin[:, ids] += (along(delta, s) / PIXELS) @ CAM[:, :2].T * ease((s-.58)/.25)[None, :, None]


def build(previous, work):
    work.mkdir(parents=True, exist_ok=True)
    base = np.load(previous / "base.npz")
    material = np.load(HERE.parent / "glide-r30/material.npz")
    old_skin = np.load(previous / "skin-target.npy", mmap_mode="r")
    axes = []
    for a, rod in enumerate(material["rest_rods"]):
        ids = np.flatnonzero(material["skin_weights"].argmax(1) == a)
        kernel = coefficients(local_coordinates(material["skin_rest"][ids], rod))[:, 0]
        axes.append(kernel[None] @ old_skin[:, ids])
    centers = np.stack(axes, axis=1)
    reference = np.load(HERE / "reference-flow.npz")
    targets = target_curves(reference, centers)
    output = {}
    for name, key in (("skin", "skin"), ("cups", "cup")):
        old = np.load(previous / (name + "-target.npy")).astype(float)
        output[name] = steer(key, old, material, centers, targets)
    resolve(output, base, material, CAM)
    refine(output, base, material, FRAMES, np.load(previous / "skin-target.npy", mmap_mode="r"))
    fit_width(output, reference, material, centers)
    fit_exterior(output, material)
    hide_far_tips(output, material)
    curl_tips(output, reference, material)
    separate(output, base, material, CAM)
    seat_cups(output, base, material)
    rotations = []
    axes = []
    original_root = np.load(previous / "skeleton.npz")["root"]
    for a, rod in enumerate(material["rest_rods"]):
        ids = np.flatnonzero(material["skin_weights"].argmax(1) == a)
        coords = local_coordinates(material["skin_rest"][ids], rod)
        kernel = coefficients(coords)[:, 0]
        initial = kernel @ base["skin"][ids]
        current = kernel[None] @ output["skin"][:, ids]
        axes.append(current)
        tangent = np.gradient(gaussian_filter1d(current, 1.6, axis=1, mode="nearest"), axis=1)
        neutral = np.gradient(gaussian_filter1d(initial, 1.6, axis=0, mode="nearest"), axis=0)
        rotations.append(turn_vectors(neutral, tangent))
    bone_u = np.clip(np.arange(64) / 64., U[0], 1.)
    rotation = np.stack([CubicSpline(U, angle, axis=1)(bone_u) for angle in rotations], axis=1)
    np.savez(work / "skeleton.npz", root=original_root, rotation=rotation, source_frames=FRAMES)
    np.save(work / "curves.npy", np.stack(axes, axis=1))
    for name, value in output.items():
        np.save(work / (name + "-target.npy"), value.astype("float32"))
    for source in previous.glob("*-target.npy"):
        if source.stem.removesuffix("-target") not in output:
            shutil.copyfile(source, work / source.name)
    shutil.copyfile(previous / "base.npz", work / "base.npz")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    build(args.previous, args.work)
