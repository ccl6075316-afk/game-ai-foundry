"""Maintain clearance between posed wrist surfaces along the review camera's depth axis."""

import numpy as np
from numba import njit
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.optimize import LinearConstraint, minimize


@njit
def spans(vertices, triangles, owners, scale):
    """Rasterize the actual front and rear surfaces, with barycentric depth interpolation."""
    points = vertices.copy()
    for axis in range(2):
        points[:, axis] = (points[:, axis] - points[:, axis].min()) * scale + 1.0
    width = int(points[:, 0].max()) + 3
    height = int(points[:, 1].max()) + 3
    front = np.full((8, height, width), -np.inf, np.float32)
    back = np.full((8, height, width), np.inf, np.float32)
    for i, triangle in enumerate(triangles):
        p, q, r = points[triangle[0]], points[triangle[1]], points[triangle[2]]
        qx, qy = q[0] - p[0], q[1] - p[1]
        rx, ry = r[0] - p[0], r[1] - p[1]
        det = qx * ry - qy * rx
        if abs(det) < 1e-8:
            continue
        arm = owners[i]
        for y in range(
            int(np.ceil(min(p[1], q[1], r[1]))), int(max(p[1], q[1], r[1])) + 1
        ):
            for x in range(
                int(np.ceil(min(p[0], q[0], r[0]))), int(max(p[0], q[0], r[0])) + 1
            ):
                u = ((x - p[0]) * ry - (y - p[1]) * rx) / det
                v = (qx * (y - p[1]) - qy * (x - p[0])) / det
                if min(u, v) < 0 or u + v > 1:
                    continue
                z = p[2] + u * (q[2] - p[2]) + v * (r[2] - p[2])
                back[arm, y, x] = min(back[arm, y, x], z)
                front[arm, y, x] = max(front[arm, y, x], z)
    return front, back


def stations(vertices, rods, owners):
    position = np.zeros(len(vertices))
    for arm, rod in enumerate(rods):
        axis = rod[-1] - rod[0]
        owned = owners == arm
        position[owned] = (vertices[owned] - rod[0]) @ axis / (axis @ axis)
    return position


def separate(output, base, material, camera):
    faces = base["skin_faces"]
    owners = material["skin_weights"][faces].mean(1).argmax(1)
    position = stations(
        material["skin_rest"][faces].mean(1), material["rest_rods"], owners
    )
    free = position > 0.232
    triangles = np.ascontiguousarray(faces[free])
    owners = np.ascontiguousarray(owners[free])
    pairs = [(a, b) for a in range(8) for b in range(a)]
    times = len(output["skin"])
    required = np.full((times, len(pairs), 2), -4.0)
    for t, frame in enumerate(output["skin"]):
        front, back = spans(
            np.ascontiguousarray(frame @ camera), triangles, owners, 78.0
        )
        for k, (a, b) in enumerate(pairs):
            mask = np.isfinite(front[a]) & np.isfinite(front[b])
            if not mask.any():
                continue
            af, ab = front[a][mask], back[a][mask]
            bf, bb = front[b][mask], back[b][mask]
            difference = (af + ab - bf - bb) * 0.5
            # The centre of the overlap in the authored take establishes local
            # occlusion order. Keep the same side across nested tube surfaces.
            a_first = difference > 0
            if a in (2, 3) and b == a - 1:
                a_first[:] = False
            for direction, side, gap in ((0, a_first, bf - ab), (1, ~a_first, af - bb)):
                if side.any():
                    required[t, k, direction] = np.max(gap[side]) + 0.038
    # Consider neighboring samples before smoothing, so interpolation at 60 Hz
    # and the filtered trajectory retain the clearance at short-lived crossings.
    required = gaussian_filter1d(
        maximum_filter1d(required, 5, axis=0, mode="nearest"),
        1.25,
        axis=0,
        mode="nearest",
    )
    matrix = np.zeros((len(pairs), 8))
    for k, (a, b) in enumerate(pairs):
        matrix[k, a], matrix[k, b] = 1.0, -1.0
    matrix = np.concatenate((matrix, -matrix))
    shifts = np.zeros((times, 8))
    for t, row in enumerate(required):
        limits = row.T.reshape(-1)
        active = limits > -1.5
        result = minimize(
            lambda x: 0.5 * (x @ x),
            np.zeros(8),
            jac=lambda x: x,
            method="SLSQP",
            constraints=LinearConstraint(matrix[active], limits[active], np.inf),
            options={"ftol": 1.0e-9, "maxiter": 100},
        )
        if not result.success:
            raise ValueError(
                f"Wrist clearance infeasible at sample {t}: {result.message}"
            )
        shifts[t] = result.x
    shifts = gaussian_filter1d(shifts, 1.3, axis=0, mode="nearest")
    for name, key in (("skin", "skin"), ("cups", "cup")):
        weights = material[key + "_weights"]
        vertices = material[key + "_rest"]
        for a, rod in enumerate(material["rest_rods"]):
            ids = np.flatnonzero(weights[:, a] > 1.0e-5)
            axis = rod[-1] - rod[0]
            u = (vertices[ids] - rod[0]) @ axis / (axis @ axis)
            w = np.clip((u - 0.055) / 0.173, 0, 1)
            # The measured crossings end before the last quarter. Restore the
            # original tip depth continuously beyond the affected sections.
            tip = np.clip((1.0 - u) / 0.23, 0.0, 1.0)
            blend = w * w * (3.0 - 2.0 * w) * tip * tip * (3.0 - 2.0 * tip) * weights[ids, a]
            output[name][:, ids] += (
                shifts[:, a, None, None] * blend[None, :, None] * camera[:, 2]
            )
    return shifts
