"""Measure visible wrist borders and tracked surface detail in the native side take.

The output is indexed by source frame, review-channel label and wrist station.
XY coordinates and half-width use the original uncropped 360-pixel review square.
side is equidistant along the current projected silhouette. material_fraction
locates frame 80's stations on the current silhouette. material_side samples
side at those fractions. Monocular texture transport includes perspective and
generated texture drift. Use feature_support and wrist-length constraints when
transferring it. Three hidden channels have prior-only positions and zero support.
"""

import json
from pathlib import Path

import cv2
import numpy as np
from scipy import sparse
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d
from scipy.sparse.linalg import spsolve

HERE = Path(__file__).resolve().parent
STATIONS = np.linspace(0.0, 1.0, 65)
FRAMES = np.arange(55, 102)
SCALE = 960.0 / 360.0
VISIBLE = (0, 1, 2, 6, 7)


def normalized(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1.0e-8)


def regularize(values, confidence, spatial=18.0, temporal=8.0):
    """A single space-time fit retains long bends and their continuous travel."""
    nt, ns, dim = values.shape
    ds = sparse.csr_matrix(np.diff(np.eye(ns), n=3, axis=0))
    dt = sparse.csr_matrix(np.diff(np.eye(nt), n=3, axis=0))
    ds2 = sparse.csr_matrix(np.diff(np.eye(ns), n=2, axis=0))
    matrix = (
        sparse.diags(confidence.ravel())
        + spatial * sparse.kron(sparse.eye(nt), ds.T @ ds)
        + 0.20 * spatial * sparse.kron(sparse.eye(nt), ds2.T @ ds2)
        + temporal * sparse.kron(dt.T @ dt, sparse.eye(ns))
    ).tocsc()
    rhs = (values * confidence[..., None]).reshape(-1, dim)
    return spsolve(matrix, rhs).reshape(nt, ns, dim)


def arclength_path(path, confidence, width):
    arc = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    query = STATIONS * arc[-1]
    position = np.column_stack([np.interp(query, arc, x) for x in path.T])
    # Edge evidence is discrete. Leave unmeasured runs without a width.
    nearest = np.abs(query[:, None] - arc[None, :]).argmin(axis=1)
    return position, confidence[nearest], width[nearest]


def measure_edges(im, paths, frame, visibility):
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    animal = (im[:, :, 2].astype(float) > 84) & (im[:, :, 2] > 0.84 * im[:, :, 0])
    animal = cv2.morphologyEx(
        animal.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)
    )
    values = paths.copy()
    confidence = np.full(paths.shape[:2], 0.17)
    halfwidth = np.full(paths.shape[:2], np.nan)
    offsets = np.linspace(-46.0, 46.0, 185)
    for arm in VISIBLE:
        curve = paths[arm]
        tangent = normalized(
            gaussian_filter1d(curve, 1.1, axis=0, order=1, mode="nearest")
        )
        normal = np.column_stack((-tangent[:, 1], tangent[:, 0]))
        rays = (curve[:, None] + offsets[None, :, None] * normal[:, None]).astype(
            "float32"
        )
        marks = cv2.remap(
            animal.astype("float32"), rays[:, :, 0], rays[:, :, 1], cv2.INTER_LINEAR
        )
        for j, scan in enumerate(marks):
            if arm == 6 and "occluded" in visibility[arm] and j >= 53:
                continue
            # An isolated, bright strip bracketed by water has measurable width.
            # Reject merged strips, holes within a sucker row and remote branches.
            ids = np.flatnonzero(scan > 0.48)
            if not len(ids):
                continue
            runs = np.split(ids, np.flatnonzero(np.diff(ids) != 1) + 1)
            run = min(runs, key=lambda v: np.abs(offsets[v]).min())
            first, last = run[0], run[-1]
            if first < 7 or last > len(offsets) - 8:
                continue
            lo, hi = offsets[[first, last]]
            width = hi - lo + 0.5
            maximum = 6.0 + 33.0 * (1.0 - STATIONS[j]) ** 0.72
            shift = (lo + hi) * 0.5
            if width < 1.5 or width > maximum or abs(shift) > min(13.0, width * 0.60):
                continue
            margin = min(
                1.0 - scan[first - 7 : first - 2].mean(),
                1.0 - scan[last + 3 : last + 8].mean(),
            )
            if margin < 0.7:
                continue
            values[arm, j] += normal[j] * shift
            confidence[arm, j] = 1.0 + 2.0 * margin
            halfwidth[arm, j] = width * 0.5
        confidence[arm, 0] = 0.8
        confidence[arm, -1] = 6.0 if "occluded" not in visibility[arm] else 0.35
        values[arm, [0, -1]] = curve[[0, -1]]
    return gray, animal, values, confidence, halfwidth


def coordinates(points, curve):
    """Closest point on the continuous edge-refined polyline, in arc fractions."""
    tangent = np.diff(curve, axis=0)
    seg2 = np.maximum((tangent * tangent).sum(1), 1.0e-8)
    q = points[:, None, :] - curve[:-1]
    t = np.clip(np.einsum("pki,ki->pk", q, tangent) / seg2, 0.0, 1.0)
    residual = q - t[:, :, None] * tangent
    d2 = (residual * residual).sum(-1)
    k = d2.argmin(1)
    arc = np.r_[0.0, np.cumsum(np.sqrt(seg2))]
    idx = np.arange(len(points))
    return ((arc[k] + t[idx, k] * np.sqrt(seg2[k])) / arc[-1], np.sqrt(d2[idx, k]))


def material_flow(grays, features, curve, confidence, widths):
    """Match resolvable surface features at adjacent native times, imposing a monotone material map."""
    nt, na, ns = curve.shape[:3]
    native = np.broadcast_to(STATIONS, (nt, na, ns)).copy()
    support = np.zeros((nt - 1, na, ns), dtype="float32")
    motion = np.zeros_like(support)
    for f in range(nt - 1):
        pts = features[f]
        params = {
            "winSize": (17, 17),
            "maxLevel": 3,
            "criteria": (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 30, 0.008),
        }
        second, valid, _ = cv2.calcOpticalFlowPyrLK(
            grays[f], grays[f + 1], pts, None, **params
        )
        back, reverse, _ = cv2.calcOpticalFlowPyrLK(
            grays[f + 1], grays[f], second, None, **params
        )
        ok = (
            (valid.ravel() > 0)
            & (reverse.ravel() > 0)
            & (np.linalg.norm(back - pts, axis=2).ravel() < 0.65)
        )
        p, q = pts[ok, 0, :], second[ok, 0, :]
        for a in VISIBLE:
            u, r = coordinates(p, curve[f, a])
            v, d = coordinates(q, curve[f + 1, a])
            ww = np.where(np.isfinite(widths[f, a]), widths[f, a], 7.0)
            local_width = np.interp(u, STATIONS, ww)
            use = (
                (r < np.minimum(17.0, local_width + 1.7))
                & (d < np.minimum(18.0, local_width + 2.5))
                & (abs(v - u) < 0.035)
                & (u > 0.12)
                & (u < 0.97)
            )
            if a == 6 and f < 14:
                use &= u < 0.75
            # Features on a neighboring overlapping wrist are ambiguous. Give
            # priority to the silhouette's own textured band at resolved stations.
            w = np.clip(np.interp(u, STATIONS, confidence[f, a]) / 2.0, 0.04, 1.0) * use
            if np.count_nonzero(w > 0) < 4:
                continue
            weights = np.exp(-0.5 * ((STATIONS[:, None] - u) / 0.075) ** 2) * w
            order = np.argsort(v - u)
            total = weights.sum(1)
            inds = np.argmax(
                np.cumsum(weights[:, order], axis=1) >= total[:, None] * 0.5, axis=1
            )
            delta = (v - u)[order[inds]]
            support[f, a] = total
            motion[f, a] = (
                delta
                * np.clip(total / 4.0, 0.0, 1.0)
                * np.sin(np.pi * STATIONS) ** 0.65
            )
    for a in VISIBLE:
        rate = gaussian_filter1d(
            gaussian_filter1d(motion[:, a], 1.1, axis=0), 1.7, axis=1
        )
        rate[:, [0, -1]] = 0.0
        for f in range(26, nt):
            native[f, a] = native[f - 1, a] + np.interp(
                native[f - 1, a], STATIONS, rate[f - 1]
            )
        for f in range(24, -1, -1):
            native[f, a] = np.interp(native[f + 1, a], STATIONS + rate[f], STATIONS)
    return native, support


def main():
    source = HERE.parent / "glide-r30/references/opposite.mp4"
    tr = json.loads(
        (HERE.parent / "swim-follow-23-42/reference_tracks.json").read_text(
            encoding="utf8"
        )
    )
    prior = (
        CubicSpline(np.linspace(0, 1, 33), np.asarray(tr["side"]), axis=2)(STATIONS)
        * SCALE
    )
    cap = cv2.VideoCapture(str(source))
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(FRAMES[0]))
    grays = []
    features = []
    obs = []
    conf = []
    widths = []
    for t, f in enumerate(FRAMES):
        ok, im = cap.read()
        if not ok or im.shape[:2] != (960, 960):
            raise ValueError(f"Expected native source frame {f}")
        g, animal, line, c, w = measure_edges(im, prior[t], f, tr["visibility"][t])
        pts = cv2.goodFeaturesToTrack(g, 1500, 0.0018, 3.0, mask=animal, blockSize=5)
        grays.append(g)
        features.append(pts)
        obs.append(line)
        conf.append(c)
        widths.append(w)
    cap.release()
    conf = np.asarray(conf)
    widths = np.asarray(widths)
    obs = np.asarray(obs)
    fitted = np.stack([regularize(obs[:, a], conf[:, a]) for a in range(8)], axis=1)
    for t in range(len(FRAMES)):
        for a in range(8):
            fitted[t, a], conf[t, a], widths[t, a] = arclength_path(
                fitted[t, a], conf[t, a], widths[t, a]
            )
    mapped, support = material_flow(grays, features, fitted, conf, widths)
    material = np.stack(
        [
            [
                np.column_stack(
                    [np.interp(mapped[t, a], STATIONS, v) for v in fitted[t, a].T]
                )
                for a in range(8)
            ]
            for t in range(len(FRAMES))
        ]
    )
    destination = HERE / "reference-flow.npz"
    temporary = destination.with_suffix(".tmp.npz")
    np.savez_compressed(
        temporary,
        frames=FRAMES,
        tags=tr["tags"],
        stations=STATIONS,
        side=(fitted / SCALE).astype("f4"),
        material_fraction=mapped.astype("f4"),
        material_side=(material / SCALE).astype("f4"),
        edge_confidence=conf.astype("f4"),
        halfwidth=(widths / SCALE).astype("f4"),
        feature_support=support,
    )
    temporary.replace(destination)
    print("Resolved edge samples", np.sum(conf > 1.0, axis=(0, 2)))
    print(
        "Frame-55 material reparameterization range",
        np.round(np.max(abs(mapped[0] - STATIONS), axis=1), 3),
    )


if __name__ == "__main__":
    main()
