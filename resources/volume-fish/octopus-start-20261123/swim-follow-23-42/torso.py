"""Fit the mantle and joined wrist bases in the fixed opposite camera.

warp_body maps the frame-80 Blender world pose to an arbitrary source-frame
time. The skin, siphon, eyes, mantle and proximal skeleton share this map.
Distances along and across the crown use the camera's 360-square pixel scale.
"""
from functools import lru_cache
from pathlib import Path
import json

import numpy as np

HERE = Path(__file__).resolve().parent
MEASUREMENTS = HERE / "torso-fit.json"
RIGHT = np.array([0.285658, -0.958332, 0.0])
RIGHT /= np.linalg.norm(RIGHT)
DOWN = np.array([0.0, 0.0, -1.0])
SCALE = 54.5
ANGLE = np.deg2rad(32.0)
ALONG = np.array([np.cos(ANGLE), np.sin(ANGLE)])
ACROSS = np.array([-np.sin(ANGLE), np.cos(ANGLE)])
RAMP_START = 13.0
RAMP_END = 70.0
GRID = np.arange(RAMP_START, RAMP_END + 0.25, 0.25)
X = (GRID - RAMP_START) / (RAMP_END - RAMP_START)
RAMP = X * X * (3.0 - 2.0 * X)


def bent_plane(q, a, b):
    """Rotate the mantle about the eye, then smoothly bend the wrist crown.

    q is a set of projected material positions relative to the frame-80 eye.
    The two angles in radians are mantle and free-crown rotation respectively.
    A scalar arc-length coordinate drives both sides of the joined web.
    """
    s, h = q @ ALONG, q @ ACROSS
    theta = ANGLE + a + (b - a) * RAMP
    tangent = np.column_stack((np.cos(theta), np.sin(theta)))
    centers = np.empty_like(tangent)
    centers[0] = RAMP_START * tangent[0]
    centers[1:] = centers[0] + np.cumsum((tangent[1:] + tangent[:-1]) * 0.125, axis=0)
    at = np.column_stack([np.interp(s, GRID, centers[:, k]) for k in range(2)])
    at += np.minimum(0.0, s - RAMP_START)[:, None] * tangent[0]
    at += np.maximum(0.0, s - RAMP_END)[:, None] * tangent[-1]
    t = np.interp(s, GRID, theta)
    return at + h[:, None] * np.column_stack((-np.sin(t), np.cos(t)))


@lru_cache(maxsize=1)
def _measurement_rows():
    return np.array(json.loads(MEASUREMENTS.read_text(encoding="utf8"))["rows"], dtype=float)


def warp_body(points, frames, base, tracks=None):
    """Return F×N×3 world-space positions, including all frame translation."""
    rows = _measurement_rows()
    times = np.asarray(frames, dtype=float).reshape(-1)
    if np.any((times < rows[0, 0]) | (times > rows[-1, 0])):
        raise ValueError("requested frame falls outside the measured take")
    xyz = np.asarray(points)
    origin = np.asarray(base["Eye_slit_-1"]).mean(axis=0)
    local = xyz - origin
    plane = np.column_stack((local @ RIGHT, local @ DOWN)) * SCALE
    values = np.column_stack([np.interp(times, rows[:, 0], col) for col in rows[:, 1:5].T])
    anchor = rows[rows[:, 0] == 80, 1:3][0]
    out = np.empty((len(times), len(xyz), 3))
    for f, (x, y, mantle, crown) in enumerate(values):
        moved = bent_plane(plane, mantle, crown) + ([x, y] - anchor)
        delta = (moved - plane) / SCALE
        out[f] = xyz + delta[:, :1] * RIGHT + delta[:, 1:2] * DOWN
    return out


def _ease(value):
    u = np.clip(value, 0.0, 1.0)
    return u*u*(3.0-2.0*u)


def _project_head(vertices):
    center = np.array([.116895, .896777, 4.297634])
    local = vertices-center
    return 180.0 + SCALE*np.column_stack((local@RIGHT, local@DOWN))


def _head_profile(points, edges, cols):
    """Upper and lower silhouette of the actual triangle edges at each column."""
    p0 = points[edges[:, 0]]
    span = points[edges[:, 1]] - p0
    valid = np.abs(span[:, 0]) > 1e-6
    p0, span = p0[valid], span[valid]
    upper, lower = [], []
    for col in cols:
        t = (col-p0[:, 0])/span[:, 0]
        inside = (t >= 0) & (t <= 1)
        y = p0[inside, 1]+span[inside, 1]*t[inside]
        upper.append(y.min() if len(y) else np.nan)
        lower.append(y.max() if len(y) else np.nan)
    return np.array(upper), np.array(lower)


def _skin_depth(origin, direction, vertices, faces):
    """Frontmost local skin intersection along the outward eye axis."""
    v0, v1, v2 = vertices[faces].transpose(1, 0, 2)
    e1, e2 = v1-v0, v2-v0
    h = np.cross(direction, e2)
    det = np.einsum("ij,ij->i", e1, h)
    inv = np.divide(1.0, det, out=np.zeros(len(det)), where=abs(det)>1e-10)
    s = origin-v0
    u = inv*np.einsum("ij,ij->i", s, h)
    q = np.cross(s, e1)
    v = inv*(q@direction)
    t = inv*np.einsum("ij,ij->i", q, e2)
    match = (abs(det)>1e-10)&(u>=0)&(v>=0)&(u+v<=1)&(abs(t)<.28)
    return t[match].max() if match.any() else None


def _swing(before, after):
    """Shortest proper rotation taking one unit vector into another."""
    from scipy.spatial.transform import Rotation
    old = before/np.linalg.norm(before)
    new = after/np.linalg.norm(after)
    axis = np.cross(old,new)
    length = np.linalg.norm(axis)
    return Rotation.from_rotvec(axis*np.arctan2(length,old@new)/max(length,1e-12)).as_matrix()


def _aim_siphon(tube, skin, faces, eye_position):
    """Turn the existing tapered open tube about its attached basal ring."""
    rings = tube.reshape(6,12,3)
    root = rings[0].mean(axis=0)
    old_tip = rings[2].mean(axis=0)
    reach = np.linalg.norm(old_tip-root)
    ray = np.cross(RIGHT,-DOWN)
    eye_xy = _project_head(eye_position[None])[0]
    aim = eye_xy + [0.5,13.0]
    root_xy = _project_head(root[None])[0]
    local_faces = faces[np.linalg.norm(skin[faces].mean(1)-root,axis=1)<.80]
    # Sample the real 3D surface beneath the candidate rim. A center point
    # alone would let several lip vertices disappear into the sloping cheek.
    from scipy.ndimage import map_coordinates
    lo = aim - [10.0,9.0]
    depth_map = np.full((41,45),np.nan)
    for row,col in np.ndindex(depth_map.shape):
        xy = lo + .5*np.array([col,row])
        x,y = (xy-root_xy)/SCALE
        p = root+x*RIGHT+y*DOWN+.31*ray
        depth = _skin_depth(p,ray,skin,local_faces)
        if depth is not None:
            depth_map[row,col] = depth+.31
    def surface(xy):
        at = ((np.atleast_2d(xy)-lo)*2).T[::-1]
        return map_coordinates(depth_map,at,order=1,mode="constant",cval=np.nan)
    def unit(vector):
        return vector/np.linalg.norm(vector)
    old_centers = rings[:3].mean(axis=1)
    radial = rings[2]-old_tip
    old_axis = unit(np.cross(radial,np.roll(radial,-1,axis=0)).mean(0))
    if old_axis@(old_tip-root)<0.0:
        old_axis *= -1
    best = None
    for dx in np.arange(-4.,4.01,.4):
        for dy in np.arange(-3.,3.01,.4):
            xy = aim+[dx,dy]
            samples = surface(xy+np.array([[0,0],[-.6,0],[.6,0],[0,-.6],[0,.6]]))
            if not np.isfinite(samples).all():
                continue
            z, left, right, top, bottom = samples
            outward = unit(ray-(right-left)*SCALE/1.2*RIGHT-(bottom-top)*SCALE/1.2*DOWN)
            tip_axis = unit(.80*outward+.20*ray)
            ring_rotation = _swing(old_axis,tip_axis)
            x,y = (xy-root_xy)/SCALE
            for gap in [1.0,2.0,3.0,4.0]:
                tip = root+x*RIGHT+y*DOWN+(z+gap/SCALE)*ray
                ratio = np.linalg.norm(tip-root)/reach
                if ratio<.94 or ratio>1.16:
                    continue
                rim = tip+radial@ring_rotation.T
                under = surface(_project_head(rim))
                if not np.isfinite(under).all():
                    continue
                clearance = ((rim-root)@ray-under)*SCALE
                # Require a rim in front of actual tissue, including its lower edge.
                score = dx*dx+dy*dy+150*(ratio-1.)**2+.35*(gap-2.0)**2
                score += 4*np.square(np.minimum(clearance-.10,0)).sum()
                if best is None or score<best[0]:
                    best = score,tip,ring_rotation
    if best is None:
        raise RuntimeError("the attached native siphon cannot reach the reference cheek")
    _,tip,rim_rot = best
    bend = _swing(old_tip-root,tip-root)
    stretch = np.linalg.norm(tip-root)/reach
    placed = np.empty_like(rings)
    for j in range(3):
        # The basal ring center remains attached. Keep each ring circular and
        # apply the small length adjustment only along the direction of the tube.
        new_center = root+stretch*(bend@(old_centers[j]-root))
        rotation = rim_rot if j==2 else bend
        for i in (j,j+3):
            placed[i] = new_center+(rings[i]-old_centers[j])@rotation.T
    return placed.reshape(-1,3)

def fix_surface(output, base, frames, work):
    """Fair the existing watertight neck, fit its outline and seat both eyes.

    This operates on the frame-80 material mesh and transports its local
    correction through the same shoulder bend as the rest of the body.
    No topology is changed. Distal arm and cup targets keep their input values.
    """
    import cv2
    from scipy.ndimage import gaussian_filter1d
    from scipy.sparse import coo_matrix, diags
    work = Path(work)
    if "skin_edges" in base and "skin_faces" in base:
        edges, faces = base["skin_edges"], base["skin_faces"]
    else:
        with np.load(work/"head-topology.npz") as topology:
            edges, faces = topology["edges"], topology["faces"]
    with np.load(HERE.parent/"glide-r30/material.npz") as material:
        body_weight = material["skin_weights"][:, 8]
    skin = np.asarray(base["skin"], dtype=float)
    eye = _project_head(base["Eye_slit_-1"]).mean(axis=0)
    def region(points):
        dx, dy = (_project_head(points)-eye).T
        return _ease((1.0-(dx/63.0)**2-(dy/51.0)**2)/.5)
    weight = region(skin)*_ease(body_weight/.33)
    links = np.concatenate((edges, edges[:, ::-1]))
    adjacency = coo_matrix((np.ones(len(links)), links.T), shape=(len(skin),len(skin))).tocsr()
    average = diags(1.0/np.asarray(adjacency.sum(axis=1)).ravel())@adjacency
    corrected = skin.copy()
    for _ in range(24):
        corrected += .60*weight[:,None]*(average@corrected-corrected)
    cap = cv2.VideoCapture(str(HERE.parent/"glide-r30/references/opposite.mp4"))
    cap.set(cv2.CAP_PROP_POS_FRAMES, 80)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise ValueError("cannot read mantle reference at frame 80")
    foreground = cv2.resize(frame, (720, 720), interpolation=cv2.INTER_AREA)[:,:,2] > 90
    ref_xmin = np.where(foreground)[1].min()/2.0
    smooth_xy = _project_head(corrected)
    local_xmin = smooth_xy[:,0].min()
    shift = np.clip(ref_xmin-local_xmin,-4.0,4.0)
    stretch = _ease((eye[0]-smooth_xy[:,0]-5.0)/23.0)
    corrected += (weight*stretch*shift/SCALE)[:,None]*RIGHT
    cols = np.arange(np.ceil(ref_xmin)+1, eye[0]+51.0)
    upper, lower = _head_profile(_project_head(corrected), edges, cols)
    ref_edges = [np.flatnonzero(foreground[:,int(round(2*c))])/2.0 for c in cols]
    target_upper = np.array([row[0] for row in ref_edges])
    target_lower = np.array([row[-1] for row in ref_edges])
    good = np.isfinite(upper)
    upper = np.interp(cols,cols[good],upper[good])
    lower = np.interp(cols,cols[good],lower[good])
    delta_upper = gaussian_filter1d(np.clip(target_upper-upper,-5.0,15.0),2.2)
    delta_lower = gaussian_filter1d(np.clip(target_lower-lower,-5.0,10.0),2.2)
    def fit_outline(points, mask):
        xy = _project_head(points)
        u, v = xy.T
        top = np.interp(u, cols, upper)
        bottom = np.interp(u, cols, lower)
        t = _ease((v-top)/np.maximum(3.0,bottom-top))
        dv = (1.-t)*np.interp(u,cols,delta_upper)+t*np.interp(u,cols,delta_lower)
        pupil = np.exp(-.5*((u-eye[0])/6.5)**2-.5*((v-eye[1])/4.0)**2)
        dv *= mask*(1.-pupil)*(1.-_ease((u-eye[0]-28.0)/21.0))
        return points + (dv/SCALE)[:,None]*DOWN
    corrected = fit_outline(corrected,weight)
    # Raise the local lower lid into the exposed undercut of the old free globe.
    # The far side has its own mound and its own outward axis.
    for side in ("-1","1"):
        center = base["Eye_"+side].mean(0)
        axis = base["Eye_slit_"+side].mean(0)-center
        axis /= np.linalg.norm(axis)
        dx,dy = (_project_head(corrected)-_project_head(center[None])).T
        local = _ease((.39-np.linalg.norm(corrected-center,axis=1))/.18)
        mound = np.exp(-.5*(dx/5.0)**2-.5*((dy-2.1)/2.9)**2)
        corrected += (local*mound*(2.9/SCALE))[:,None]*axis
    active = np.flatnonzero(weight>0)
    correction = warp_body(corrected[active],frames,base)-warp_body(skin[active],frames,base)
    output["skin"][:,active] += correction

    # Keep each eye/slit pair rigid. The pupil's exposure is measured along
    # its own ocular axis, so the far eye is seated on its actual far side.
    for side in ("-1","1"):
        eye_name, slit = "Eye_"+side,"Eye_slit_"+side
        center = base[eye_name].mean(axis=0)
        pupil = base[slit].mean(axis=0)
        axis = pupil-center
        axis = axis/np.linalg.norm(axis)
        new_axis = axis - DOWN*((axis@DOWN)+.23)
        new_axis /= np.linalg.norm(new_axis)
        rot = _swing(axis,new_axis)
        moved_center = fit_outline(center[None],region(center[None]))[0]
        if side == "-1":
            moved_center = pupil - rot@(pupil-center)
        else:
            moved_center = center + np.clip((moved_center-center)@DOWN,-.055,.055)*DOWN
        depth = _skin_depth(moved_center,new_axis,corrected,faces)
        if depth is not None:
            pupil_height = (pupil-center)@axis
            moved_center += np.clip(depth+.013-pupil_height,-.12,.04)*new_axis
        for name in (eye_name,slit):
            original = base[name]
            placed = (original-center)@rot.T+moved_center
            output[name] += warp_body(placed,frames,base)-warp_body(original,frames,base)
    # Each remaining attachment follows the local material patch under it.
    for leader, labels in (("Open_siphon",("Open_siphon",)),("Oral_mound",("Oral_mound","Oral_aperture"))):
        anchor = base[leader].mean(axis=0)
        close = np.argsort(np.linalg.norm(skin-anchor,axis=1))[:24]
        movement = (corrected[close]-skin[close]).mean(axis=0)
        for name in labels:
            original = base[name]
            placed = original+movement
            if name == "Open_siphon":
                placed = _aim_siphon(placed,corrected,faces,base["Eye_slit_-1"].mean(0))
            output[name] += warp_body(placed,frames,base)-warp_body(original,frames,base)
    return output


def measure():
    """Track the real input eye and surface detail, then fit the two bend angles."""
    import cv2
    from scipy.ndimage import gaussian_filter1d
    from scipy.optimize import least_squares

    source = HERE.parent / "glide-r30/references/opposite.mp4"
    cap = cv2.VideoCapture(str(source))
    frames = np.arange(54, 103)
    images = {}
    for i in frames:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, image = cap.read()
        if not ok:
            raise ValueError(f"cannot read reference frame {i}")
        images[i] = cv2.resize(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), (720, 720))
    cap.release()
    # Register the same dark pupil patch at twice the camera calibration size.
    template = images[80][218:231, 283:302]
    eyes, scores = {}, {}
    for f, gray in images.items():
        yy, xx = np.where(gray > 95)
        origin = np.array([xx.min() + 46, yy.min() + 3])
        x, y = origin
        match = cv2.matchTemplate(gray[y:y+44, x:x+58], template, cv2.TM_CCOEFF_NORMED)
        _, score, _, (cx, cy) = cv2.minMaxLoc(match)
        def subpixel(left, mid, right):
            denom = 2.0 * (left - 2.0 * mid + right)
            return np.clip((left - right) / denom, -0.5, 0.5) if denom < -1e-5 else 0.0
        dx = subpixel(*match[cy, cx-1:cx+2]) if 0 < cx < match.shape[1]-1 else 0.0
        dy = subpixel(*match[cy-1:cy+2, cx]) if 0 < cy < match.shape[0]-1 else 0.0
        eyes[f] = (origin + [cx+9+dx, cy+6+dy]) / 2.0
        scores[f] = score
    # The independent overhead clip is not involved in this fit.
    y, x = np.indices(images[80].shape)
    q = np.stack((x/2-eyes[80][0], y/2-eyes[80][1]), axis=-1)
    station = q @ ALONG
    mask = ((station > -43) & (station < 95) & (abs(q @ ACROSS) < 36) &
            (images[80] > 87)).astype("uint8")
    initial = cv2.goodFeaturesToTrack(images[80], 650, 0.0015, 5, mask=mask)
    initial = initial.reshape(-1, 2)
    initial_plane = initial/2.0 - eyes[80]
    positions = {80: initial}
    valid = {80: np.ones(len(initial), dtype=bool)}
    lk = dict(winSize=(19, 19), maxLevel=3,
              criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 25, 0.01))
    for seq in [range(79, 53, -1), range(81, 103)]:
        prev = 80
        for f in seq:
            pts, st1, _ = cv2.calcOpticalFlowPyrLK(images[prev], images[f], positions[prev], None, **lk)
            back, st2, _ = cv2.calcOpticalFlowPyrLK(images[f], images[prev], pts, None, **lk)
            ok = valid[prev] & st1.ravel().astype(bool) & st2.ravel().astype(bool)
            valid[f] = ok & (np.linalg.norm(back - positions[prev], axis=1) < 1.35)
            positions[f] = pts
            prev = f
    rows = []
    outline = {}
    columns = np.arange(720)
    for f, gray in images.items():
        y, x = np.where(gray > 90)
        top = np.full(720, 720.0)
        np.minimum.at(top, x, y)
        outline[f] = top / 2.0
    dx = np.arange(20.0, 82.0)
    edge80 = np.column_stack((dx, np.interp((eyes[80][0]+dx)*2, columns, outline[80])-eyes[80][1]))
    for f in frames:
        ok = valid[f]
        src = initial_plane[ok]
        dst = positions[f][ok]/2.0 - eyes[f]
        # Fit the lobe's pitch from its own surface, independently of the arms.
        # The anterior eye collar and the articulated arm fabric move differently.
        mantle = (src @ ALONG) < -4
        crown = (src @ ALONG) > 18
        def fit_mantle(p):
            return (bent_plane(src[mantle], p[0], 0.0) - dst[mantle]).ravel()
        a = least_squares(fit_mantle, [0.0], loss="soft_l1", f_scale=0.7,
                          bounds=(-0.45, 0.45)).x[0]
        def outline_error(b):
            predicted = bent_plane(edge80, a, b) + eyes[f]
            return predicted[:, 1] - np.interp(predicted[:, 0]*2, columns, outline[f])
        def fit_crown(p):
            # The upper edge is directly visible throughout the shot. Make it
            # the main cue as interior suckers pass behind one another.
            features = (bent_plane(src[crown], a, p[0]) - dst[crown]).ravel()
            return np.r_[outline_error(p[0]), .3 * features]
        b = least_squares(fit_crown, [0.0], loss="soft_l1", f_scale=1.3,
                          bounds=(-0.9, 0.9)).x[0]
        residual = np.linalg.norm(bent_plane(src, a, b)-dst, axis=1)
        rows.append([f, *eyes[f], a, b, int(mantle.sum()), int(crown.sum()),
                     np.median(residual), scores[f], np.abs(outline_error(b)).mean()])
    rows = np.array(rows)
    pivot = 80 - frames[0]
    for col in range(1, 5):
        old = rows[pivot, col]
        rows[:, col] = gaussian_filter1d(rows[:, col], 1.15 if col == 4 else 0.7, mode="nearest")
        rows[:, col] += old - rows[pivot, col]
    rows[pivot, 3:5] = 0
    output = {
        "source": "../glide-r30/references/opposite.mp4",
        "camera_pixels": 360, "fps": 24, "identity_frame": 80,
        "columns": ["source_frame", "near_pupil_x", "near_pupil_y", "mantle_pitch_rad",
                    "proximal_crown_bend_rad", "tracked_mantle_features", "tracked_crown_features",
                    "median_feature_residual_px_before_smoothing", "eye_template_ncc",
                    "mean_upper_crown_edge_residual_px_before_smoothing"],
        "rows": np.round(rows, 6).tolist(),
    }
    MEASUREMENTS.write_text(json.dumps(output, indent=2, ensure_ascii=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    measure()
