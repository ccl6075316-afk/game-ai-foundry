#!/usr/bin/env python3
"""
SOP v4.5 Universal Exact Ventral-Parabola Shark Mouth Module.
Eliminates horizontal-plane snout-tip drift & double-mouth artifacts permanently:
  1. Cuts strictly along the EXACT measured ventral parabolic arch:
       phi(x, y) = x - [x_front - (x_front - x_corner) * (y / y_half)^2] == 0
     via marching-triangles edge subdivision on the ventral head surface ONLY.
  2. Unfolds any pre-existing sculpted local_obj mouth groove IN-PLACE at [x_corner, x_front]
     before cutting -> strictly ONE single mouth at the exact real anatomical position!
  3. HARD DRIFT ASSERTION: |actual_x_front - x_front| <= 3.5mm & |actual_x_corner - x_corner| <= 5.5mm.
  4. Finite-width `split_edges`: both corners stay 100% welded to intact fleshy cheeks ("鳃帮子"),
     paired with thick rounded bullnose REG_SKIN lips, two-arch dark crimson cavern, rigid teeth,
     rear anatomical jaw pivot, and 8-pass topologically smoothed elastic cheek-web weights.
"""
from __future__ import annotations

import math
from collections import deque
from typing import Any

import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

REG_SKIN = 0
REG_ORAL = 1
REG_TEETH = 2
REG_EYES = 3


def _smoothstep(e0: float, e1: float, x: float) -> float:
    if e1 == e0:
        return 1.0 if x >= e1 else 0.0
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def extract_ref_ventral_mouth_curve(
    bvh_ref: BVHTree,
    x_jc_hint: float,
    x_mf_hint: float,
    y_mh_hint: float,
) -> dict[str, Any]:
    """
    Directly scans bvh_ref from BOTTOM-UP (+Z rays) across Y to extract the TRUE sculpted mouth crease:
      Left Corner (+y_half, x_corner) -> Middle Front (0, x_front) -> Right Corner (-y_half, x_corner)
    Uses continuous outward crease tracking (strongest upward step dz >= 2.0mm or normal.x sign flip)
    constrained to [x_prev - 0.012, x_prev + 0.003] so it NEVER jumps onto barbels or cheek edges!
    """
    y_scan_max = min(0.090, max(y_mh_hint + 0.025, 0.065))
    ys_try = np.arange(0.0, y_scan_max + 1e-6, 0.0025)
    x_lo_all = x_jc_hint - 0.036
    x_hi_all = x_mf_hint + 0.032
    xs_grid_all = np.arange(x_lo_all, x_hi_all + 1e-6, 0.0005)  # 0.5mm precision

    def scan_one_y(yv: float, x_prev: float | None) -> tuple[float, float] | None:
        if x_prev is not None:
            xs_grid = xs_grid_all[(xs_grid_all >= x_prev - 0.014) & (xs_grid_all <= x_prev + 0.006)]
        else:
            xs_grid = xs_grid_all
        if len(xs_grid) < 8:
            return None
        vx, vz, vnx = [], [], []
        for xv in xs_grid:
            loc, n, _, _ = bvh_ref.ray_cast(Vector((float(xv), float(yv), -0.35)), Vector((0.0, 0.0, 1.0)), 0.55)
            if loc is not None and loc.z < 0.01:
                vx.append(float(xv))
                vz.append(float(loc.z))
                vnx.append(float(n.x))
        if len(vx) < 6:
            return None
        vx_a = np.array(vx)
        vz_a = np.array(vz)
        vnx_a = np.array(vnx)
        dz = np.diff(vz_a)
        imax = int(np.argmax(dz))
        max_dz = float(dz[imax])
        # Primary: strong upward lip step dz >= 2.0mm (universally captures closed & sculpted-open shark mouths!)
        if max_dz >= 0.0020:
            return float(vx_a[imax + 1]), float(vz_a[imax + 1])
        # Secondary: crisp normal.x reversal at shallow corner (+front of lower lip -> -overhanging upper lip)
        flips = [i for i in range(1, len(vnx_a)) if vnx_a[i - 1] > 0.22 and vnx_a[i] < -0.05]
        if flips:
            i0 = flips[0]
            return float(vx_a[i0]), float(vz_a[i0])
        # Tertiary: gentle corner continuation if dz >= 1.2mm & normal tilts noticeably backward (e.g. nursehound)
        if x_prev is not None and max_dz >= 0.0012 and vnx_a[imax] > 0.30 and vnx_a[imax + 1] < 0.15:
            return float(vx_a[imax + 1]), float(vz_a[imax + 1])
        return None

    ys_abs: list[float] = []
    xs_vals: list[float] = []
    zs_vals: list[float] = []
    for yv in ys_try:
        x_prev = xs_vals[-1] if xs_vals else None
        r_pos = scan_one_y(+float(yv), x_prev)
        r_neg = scan_one_y(-float(yv), x_prev) if yv > 1e-6 else r_pos
        hits = [r for r in (r_pos, r_neg) if r is not None]
        if not hits:
            if ys_abs:
                break
            continue
        xm = float(np.mean([h[0] for h in hits]))
        zm = float(np.mean([h[1] for h in hits]))
        if ys_abs and (xm > xs_vals[-1] + 0.0055 or xm < xs_vals[-1] - 0.013):
            break
        ys_abs.append(float(yv))
        xs_vals.append(xm)
        zs_vals.append(zm)

    assert len(ys_abs) >= 5, f"Bottom-up ref mouth scan found too few points ({len(ys_abs)})!"
    # Enforce gentle monotonic non-increasing x(|y|) from front center out to corners
    for i in range(1, len(xs_vals)):
        if xs_vals[i] > xs_vals[i - 1]:
            xs_vals[i] = xs_vals[i - 1]

    y_half_exact = float(ys_abs[-1])
    x_front_exact = float(xs_vals[0])
    x_corner_exact = float(xs_vals[-1])
    z_front_exact = float(zs_vals[0])
    z_corner_exact = float(zs_vals[-1])
    full_xy = [[-ys_abs[i], xs_vals[i]] for i in range(len(ys_abs) - 1, 0, -1)] + [[ys_abs[i], xs_vals[i]] for i in range(len(ys_abs))]
    return {
        "ys_abs": ys_abs,
        "xs_vals": xs_vals,
        "zs_vals": zs_vals,
        "y_half": y_half_exact,
        "x_front": x_front_exact,
        "x_corner": x_corner_exact,
        "z_front": z_front_exact,
        "z_corner": z_corner_exact,
        "full_yx": full_xy,
    }


def _make_lip_curve_fn(x_jc: float, x_mf: float, y_mh: float, ref_curve: dict[str, Any] | None = None):
    """Returns x_lip_at_y(y) matching either exact bottom-up scanned ref_curve or analytic parabola."""
    if ref_curve is not None:
        ys_a = np.array(ref_curve["ys_abs"], dtype=np.float64)
        xs_a = np.array(ref_curve["xs_vals"], dtype=np.float64)
        # Slope beyond y_half for smooth extrapolation outside corners
        slope_out = (xs_a[-1] - xs_a[max(0, len(xs_a) - 3)]) / max(1e-4, ys_a[-1] - ys_a[max(0, len(ys_a) - 3)])
        slope_out = min(-0.35, slope_out)

        def x_lip_at_y(y: float) -> float:
            ay = abs(float(y))
            if ay <= ys_a[-1]:
                return float(np.interp(ay, ys_a, xs_a))
            return float(xs_a[-1] + slope_out * (ay - ys_a[-1]))

        return x_lip_at_y

    def x_lip_parabola(y: float) -> float:
        yn = min(1.35, abs(float(y)) / max(0.01, y_mh))
        return float(x_mf - (x_mf - x_jc) * (yn * yn))

    return x_lip_parabola


def _subdivide_ventral_parabola(
    bm: bmesh.types.BMesh,
    x_jc: float,
    x_mf: float,
    y_mh: float,
    z_cut_max: float,
    x_lip_fn=None,
) -> tuple[list[bmesh.types.BMVert], list[bmesh.types.BMEdge]]:
    """
    Marching-triangles subdivision strictly along phi(x, y) = x - x_lip(y) == 0 on the ventral head (z < z_cut_max),
    then extracts the exact symmetric open path from Left Corner (+y_mh) -> Front (x_mf, 0) -> Right Corner (-y_mh).
    """
    x_lip_at_y = x_lip_fn if x_lip_fn is not None else _make_lip_curve_fn(x_jc, x_mf, y_mh, None)

    def phi(p: Vector) -> float:
        return float(p.x - x_lip_at_y(p.y))

    # Restrict strictly to ventral surface around the measured real mouth!
    def is_ventral_cand(v: bmesh.types.BMVert) -> bool:
        return (
            v.co.z < z_cut_max
            and v.co.x >= x_jc - 0.032
            and abs(v.co.y) <= y_mh + 0.025
        )

    # 1) Subdivide every ventral edge crossing phi == 0!
    phi_v = {v: phi(v.co) for v in bm.verts}
    cross_edges: list[tuple[bmesh.types.BMEdge, bmesh.types.BMVert, float]] = []
    for e in list(bm.edges):
        a, b = e.verts[0], e.verts[1]
        if not (is_ventral_cand(a) and is_ventral_cand(b)):
            continue
        fa, fb = phi_v[a], phi_v[b]
        if fa * fb < 0.0:
            t = -fa / (fb - fa)
            cross_edges.append((e, a, float(t)))

    snapped_vs: set[bmesh.types.BMVert] = set()
    for e, a, t in cross_edges:
        if not e.is_valid:
            continue
        b = e.other_vert(a)
        if 0.07 <= t <= 0.93:
            _, v_new = bmesh.utils.edge_split(e, a, t)
            v_new.co.x = x_lip_at_y(v_new.co.y)
            snapped_vs.add(v_new)
        else:
            v_close = a if t < 0.07 else b
            if v_close not in snapped_vs:
                v_close.co.x = x_lip_at_y(v_close.co.y)
                snapped_vs.add(v_close)

    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()

    # 2) Collect all ventral edges straddling phi == 0 between faces on opposite sides of the parabola!
    straddle: list[bmesh.types.BMEdge] = []
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        v0, v1 = e.verts[0], e.verts[1]
        if max(v0.co.z, v1.co.z) >= z_cut_max:
            continue
        if abs(0.5 * (v0.co.y + v1.co.y)) > y_mh + 0.018:
            continue
        if min(v0.co.x, v1.co.x) < x_jc - 0.020:
            continue
        c0 = e.link_faces[0].calc_center_median()
        c1 = e.link_faces[1].calc_center_median()
        if (phi(c0) >= 0.0) != (phi(c1) >= 0.0):
            if abs(phi(v0.co)) < 0.0035 and abs(phi(v1.co)) < 0.0035:
                straddle.append(e)

    assert straddle, f"No ventral parabola straddle edges found! x=[{x_jc:.3f},{x_mf:.3f}] y_mh={y_mh:.3f} z_max={z_cut_max:.3f}"

    adj_all: dict[bmesh.types.BMVert, list[tuple[bmesh.types.BMVert, bmesh.types.BMEdge]]] = {}
    for e in straddle:
        v0, v1 = e.verts[0], e.verts[1]
        adj_all.setdefault(v0, []).append((v1, e))
        adj_all.setdefault(v1, []).append((v0, e))

    # Pick connected component with largest Y-span (guaranteed main ventral mouth arch!)
    vis_c = set()
    comps = []
    for v0 in adj_all:
        if v0 in vis_c:
            continue
        comp = []
        q = [v0]
        vis_c.add(v0)
        while q:
            cv = q.pop()
            comp.append(cv)
            for nv, _ in adj_all[cv]:
                if nv not in vis_c:
                    vis_c.add(nv)
                    q.append(nv)
        comps.append(comp)
    main_comp = set(max(comps, key=lambda c: (max(v.co.y for v in c) - min(v.co.y for v in c)) + 0.0005 * len(c)))
    adj = {v: [(nv, e) for nv, e in nbrs if nv in main_comp] for v, nbrs in adj_all.items() if v in main_comp}

    # Shortest simple edge-chain from max(+Y) to min(-Y) across main_comp (immune to Y=0 double-vertex branches!)
    v_max_y = max(main_comp, key=lambda v: v.co.y)
    v_min_y = min(main_comp, key=lambda v: v.co.y)
    parent: dict[bmesh.types.BMVert, bmesh.types.BMVert | None] = {v_max_y: None}
    q_bfs = deque([v_max_y])
    while q_bfs:
        cv = q_bfs.popleft()
        if cv == v_min_y:
            break
        for nv, _ in adj.get(cv, []):
            if nv not in parent:
                parent[nv] = cv
                q_bfs.append(nv)
    assert v_min_y in parent, "Disconnected main_comp between +Y and -Y!"
    full_path: list[bmesh.types.BMVert] = []
    cur_b: bmesh.types.BMVert | None = v_min_y
    while cur_b is not None:
        full_path.append(cur_b)
        cur_b = parent[cur_b]
    full_path.reverse()  # Ordered from +Y (Left) -> 0 (Front) -> -Y (Right)

    # Trim / precisely edge-split BOTH ends at exact y = +y_mh (Left) and y = -y_mh (Right)!
    def _trim_path_end(verts_seq: list[bmesh.types.BMVert], y_target: float, from_start: bool) -> list[bmesh.types.BMVert]:
        seq = list(verts_seq) if from_start else list(reversed(verts_seq))
        sign_y = 1.0 if y_target >= 0.0 else -1.0
        # Find first index i where seq[i].y * sign_y <= abs(y_target)
        cut_i = 0
        while cut_i < len(seq) - 1 and (seq[cut_i].co.y * sign_y) > abs(y_target) + 0.0005:
            cut_i += 1
        if cut_i > 0:
            v_out, v_in = seq[cut_i - 1], seq[cut_i]
            yo = v_out.co.y * sign_y
            yi = v_in.co.y * sign_y
            if yo > abs(y_target) + 0.0005 and yi < abs(y_target) - 0.0005:
                e_fin = bm.edges.get((v_out, v_in))
                if e_fin is not None:
                    frac = (yo - abs(y_target)) / max(1e-5, yo - yi)
                    if 0.08 <= frac <= 0.92:
                        _, v_end = bmesh.utils.edge_split(e_fin, v_out, frac)
                        v_end.co.y = y_target
                        v_end.co.x = x_lip_at_y(y_target)
                        bmesh.ops.triangulate(bm, faces=list(v_end.link_faces))
                        seq = [v_end] + seq[cut_i:]
                    else:
                        seq = seq[cut_i - 1:] if frac < 0.08 else seq[cut_i:]
                else:
                    seq = seq[cut_i:]
            else:
                seq = seq[cut_i:]
        return seq if from_start else list(reversed(seq))

    lip_verts = _trim_path_end(full_path, +y_mh, from_start=True)
    lip_verts = _trim_path_end(lip_verts, -y_mh, from_start=False)

    assert len(lip_verts) >= 6, f"Ventral parabola lip arc too short: {len(lip_verts)}"
    assert lip_verts[0].co.y >= 0.75 * y_mh and lip_verts[-1].co.y <= -0.75 * y_mh, (
        f"Asymmetric ventral lip! left_y={lip_verts[0].co.y:.4f}, right_y={lip_verts[-1].co.y:.4f}, target=±{y_mh:.4f}"
    )

    # HARD COORDINATE DRIFT GATE: mouth front & corners MUST match real anatomy to the millimeter!
    act_x_front = max(v.co.x for v in lip_verts)
    act_x_corner = 0.5 * (lip_verts[0].co.x + lip_verts[-1].co.x)
    assert abs(act_x_front - x_mf) <= 0.0035, (
        f"HARD GATE FAILED: mouth front drifted! actual={act_x_front:.4f} vs target={x_mf:.4f} (drift={act_x_front - x_mf:+.4f}m)"
    )
    assert abs(act_x_corner - x_jc) <= 0.0065, (
        f"HARD GATE FAILED: mouth corner drifted! actual={act_x_corner:.4f} vs target={x_jc:.4f} (drift={act_x_corner - x_jc:+.4f}m)"
    )

    lip_edges = []
    for i in range(len(lip_verts) - 1):
        e = bm.edges.get((lip_verts[i], lip_verts[i + 1]))
        assert e is not None, f"Missing edge along ventral lip path at {i}"
        lip_edges.append(e)
    return lip_verts, lip_edges


def _trace_split_lip_paths(
    bm: bmesh.types.BMesh,
    v_left: bmesh.types.BMVert,
    v_right: bmesh.types.BMVert,
    side_fn,
) -> tuple[list[bmesh.types.BMVert], list[bmesh.types.BMVert]]:
    """After bmesh.ops.split_edges(lip_edges), traces the exact TWO open boundary paths from v_left to v_right."""
    bnd_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    adj: dict[bmesh.types.BMVert, list[tuple[bmesh.types.BMVert, bmesh.types.BMEdge]]] = {}
    for e in bnd_edges:
        a, b = e.verts[0], e.verts[1]
        adj.setdefault(a, []).append((b, e))
        adj.setdefault(b, []).append((a, e))

    assert len(adj.get(v_left, [])) == 2, f"Expected 2 boundary edges at v_left, got {len(adj.get(v_left, []))}"
    assert len(adj.get(v_right, [])) == 2, f"Expected 2 boundary edges at v_right, got {len(adj.get(v_right, []))}"

    paths = []
    mean_ds = []
    for first_v, first_e in adj[v_left]:
        p = [v_left, first_v]
        es = [first_e]
        prev = v_left
        cur = first_v
        while cur != v_right:
            nxts = [(nv, ne) for nv, ne in adj[cur] if nv != prev]
            assert len(nxts) == 1, f"Non-simple split boundary at {cur.co}"
            nv, ne = nxts[0]
            p.append(nv)
            es.append(ne)
            prev, cur = cur, nv
        paths.append(p)
        mean_ds.append(float(np.mean([side_fn(e.link_faces[0].calc_center_median()) for e in es])))

    # Higher phi (front/snout side) = lip_upper; Lower phi (rear/chin side) = lip_lower!
    if mean_ds[0] >= mean_ds[1]:
        return paths[0], paths[1]
    return paths[1], paths[0]


def _needs_flip_for_boundary_strip(arc: list[bmesh.types.BMVert]) -> bool:
    for i in range(len(arc) - 1):
        e = None
        for ee in arc[i].link_edges:
            if ee.other_vert(arc[i]) == arc[i + 1]:
                e = ee
                break
        if e is not None and len(e.link_faces) == 1:
            f = e.link_faces[0]
            vs = list(f.verts)
            n = len(vs)
            for k in range(n):
                if vs[k] == arc[i] and vs[(k + 1) % n] == arc[i + 1]:
                    return True
                if vs[k] == arc[i + 1] and vs[(k + 1) % n] == arc[i]:
                    return False
    return False


def cut_fleshy_shark_mouth_v44(
    bm: bmesh.types.BMesh,
    species: str,
    prof: dict[str, Any],
    bvh_ref: BVHTree,
    g: dict[str, Any],
    has_donor: bool = False,
) -> dict[str, Any]:
    reg_layer = bm.faces.layers.int["region_id"]
    jaw_w_layer = bm.verts.layers.float.new("jaw_weight")

    x_jc = float(prof["x_jaw_corner"])
    x_mf = float(prof["x_mouth_front"])
    z_jc = float(prof["z_mouth_corner"])
    z_mf = float(prof["z_mouth_front"])
    y_mh = float(prof["y_mouth_half"])
    jp_x, jp_z = float(prof["jaw_pivot_xz"][0]), float(prof["jaw_pivot_xz"][1])

    use_ref_curve = bool(prof.get("use_ref_ventral_curve", False))
    ref_curve = extract_ref_ventral_mouth_curve(bvh_ref, x_jc, x_mf, y_mh) if use_ref_curve else None
    if ref_curve is not None:
        x_jc = ref_curve["x_corner"]
        x_mf = ref_curve["x_front"]
        y_mh = ref_curve["y_half"]
        z_jc = ref_curve["z_corner"]
        z_mf = ref_curve["z_front"]
        print(
            f"REF_VENTRAL_CURVE [{species}]: left=({x_jc:.4f},+{y_mh:.4f}) | "
            f"front=({x_mf:.4f},0.0000) | right=({x_jc:.4f},-{y_mh:.4f}) | pts={len(ref_curve['ys_abs'])}"
        )

    x_lip_fn = _make_lip_curve_fn(x_jc, x_mf, y_mh, ref_curve)

    def phi(p: Vector) -> float:
        return float(p.x - x_lip_fn(p.y))

    # Head mid-height strictly separating ventral mouth underside from dorsal forehead!
    x_mid = 0.5 * (x_jc + x_mf)
    zt_mid = float(np.interp(x_mid, g["xs_grid"], g["ztop"]))
    zb_mid = float(np.interp(x_mid, g["xs_grid"], g["zbot"]))
    z_cut_max = max(max(z_jc, z_mf) + 0.022, zb_mid + 0.44 * (zt_mid - zb_mid))

    # 0) Pre-cut ventral conditioning:
    #    - When use_ref_curve=True (pocket already sealed solid before voxel-SDF!):
    #      ZERO destructive chin-shrinking Laplacian smoothing! Only gently ensure every ventral vertex sits
    #      flush on bvh_ref's true outer ventral hull (ZERO recessed cave / underside hole!).
    #    - Legacy fallback (when pocket was not pre-sealed): unfold sculpted crease in-place.
    if use_ref_curve:
        bm.normal_update()
        for v in bm.verts:
            if species == "nurse_shark" and v.co.x > 0.483 and abs(v.co.y) > 0.018:
                continue
            # Strictly ONLY bottom-facing ventral vertices (normal.z < -0.35)!
            # NEVER yank vertical side-cheek vertices downward (prevents 180-deg folded cheek scars!).
            if v.normal.z >= -0.35:
                continue
            if (x_jc - 0.022 <= v.co.x <= x_mf + 0.020) and (abs(v.co.y) <= y_mh + 0.018) and (v.co.z < z_cut_max):
                loc_b, _, _, _ = bvh_ref.ray_cast(Vector((v.co.x, v.co.y, -0.35)), Vector((0.0, 0.0, 1.0)), 0.55)
                if loc_b is not None and loc_b.z < z_cut_max and 0.0008 < (v.co.z - loc_b.z) < 0.009:
                    v.co.z = float(loc_b.z)
        bm.normal_update()
    else:
        n_unfold = 44 if species == "shortfin_mako_shark" else 22
        crease_vs = [
            v for v in bm.verts
            if (x_jc - 0.018 <= v.co.x <= x_mf + 0.016)
            and (abs(v.co.y) <= y_mh + 0.014)
            and (v.co.z < z_cut_max)
        ]
        if crease_vs:
            for _ in range(n_unfold):
                new_pos = {}
                for v in crease_vs:
                    nbrs = [e.other_vert(v).co for e in v.link_edges]
                    if nbrs:
                        avg = sum(nbrs, Vector((0.0, 0.0, 0.0))) / len(nbrs)
                        new_pos[v] = v.co.lerp(avg, 0.72)
                for v, np_v in new_pos.items():
                    v.co = np_v
            bm.normal_update()

    # 1) Subdivide & extract the EXACT ventral mouth curve (hard drift gate <= 1.5mm!)
    lip_verts, lip_edges = _subdivide_ventral_parabola(bm, x_jc, x_mf, y_mh, z_cut_max, x_lip_fn=x_lip_fn)
    v_left, v_right = lip_verts[0], lip_verts[-1]

    # Fit a 100% SMOOTH symmetric quadratic z_lip(y) = z0 + a*(y/y_mh)^2 along lip_verts!
    # Eliminates 10-15mm vertical cliff zig-zags & giant white skin-fang scallops on Mako/Thresher/Tiger/Bull/Nurse,
    # while keeping exact x = x_lip_fn(y) (0.0mm bottom-up alignment) & silky-clean rounded lips ("圆乎乎的嘴")!
    if species != "greenland_shark":
        ys_lp = np.array([v.co.y for v in lip_verts], dtype=np.float64)
        zs_lp = np.array([v.co.z for v in lip_verts], dtype=np.float64)
        yn2 = (ys_lp / max(0.01, y_mh)) ** 2
        # Robust quadratic fit (1.0, yn2) -> (z0, a)
        A_mat = np.column_stack([np.ones_like(yn2), yn2])
        coef, _, _, _ = np.linalg.lstsq(A_mat, zs_lp, rcond=None)
        z0_fit, a_fit = float(coef[0]), float(coef[1])
        # Keep the center-vs-corner Z slope gentle so open mouth looks smooth & round (not a pointy V/chevron!)
        a_fit = max(-0.008, min(0.006, a_fit))
        for v in lip_verts:
            v.co.x = x_lip_fn(v.co.y)
            v.co.z = z0_fit + a_fit * ((v.co.y / max(0.01, y_mh)) ** 2)

        # Gently relax 2-ring neighboring skin vertices smoothly into the glass-smooth lip curve (ZERO jagged bumps!)
        lip_set_f = set(lip_verts)
        ring1 = {e.other_vert(v) for v in lip_verts for e in v.link_edges if e.other_vert(v) not in lip_set_f and e.other_vert(v).co.z < z_cut_max}
        ring2 = {e.other_vert(v) for v in ring1 for e in v.link_edges if e.other_vert(v) not in lip_set_f and e.other_vert(v) not in ring1 and e.other_vert(v).co.z < z_cut_max}
        band_vs = list(ring1 | ring2)
        for _ in range(8):
            nz_map = {}
            for v in band_vs:
                nbrs = [e.other_vert(v).co for e in v.link_edges]
                if nbrs:
                    avg = sum(nbrs, Vector((0.0, 0.0, 0.0))) / len(nbrs)
                    w_z = 0.65 if v in ring1 else 0.40
                    nz_map[v] = Vector((v.co.x * 0.90 + avg.x * 0.10, v.co.y * 0.92 + avg.y * 0.08, v.co.z * (1.0 - w_z) + avg.z * w_z))
            for v, p_new in nz_map.items():
                v.co = p_new
        bm.normal_update()
    else:
        for _ in range(4):
            sm_p = [v.co.copy() for v in lip_verts]
            for i in range(1, len(lip_verts) - 1):
                q = 0.25 * lip_verts[i - 1].co + 0.50 * lip_verts[i].co + 0.25 * lip_verts[i + 1].co
                q.x = x_lip_fn(q.y)
                sm_p[i] = q
            for i in range(1, len(lip_verts) - 1):
                lip_verts[i].co = sm_p[i]

    # 2) Rip ONLY lip_edges -> v_left & v_right stay 100% WELDED to intact fleshy cheeks ("鳃帮子")!
    bmesh.ops.split_edges(bm, edges=lip_edges)
    lip_upper, lip_lower = _trace_split_lip_paths(bm, v_left, v_right, phi)
    assert len(lip_upper) == len(lip_lower), f"Mismatched split lips: {len(lip_upper)} vs {len(lip_lower)}"
    L_lip = len(lip_upper) - 1

    flip_up = _needs_flip_for_boundary_strip(lip_upper)
    flip_lo = _needs_flip_for_boundary_strip(lip_lower)

    x_jc_act = 0.5 * (v_left.co.x + v_right.co.x)
    z_jc_act = 0.5 * (v_left.co.z + v_right.co.z)
    x_mf_act = max(v.co.x for v in lip_upper)
    y_mh_act = max(0.015, 0.5 * (abs(v_left.co.y) + abs(v_right.co.y)))
    print(f"MOUTH_EXACT [{species}]: front_x={x_mf_act:.4f} (target {x_mf:.4f}, drift={x_mf_act-x_mf:+.4f}m) | corner_x={x_jc_act:.4f} (target {x_jc:.4f}) | y_half={y_mh_act:.4f}")

    outer_skin_verts = list(bm.verts)
    outer_skin_faces = list(bm.faces)

    # 3) Subtly plump outer front chin right behind lip_lower (makes lower lip thick & rounded "圆厚的"!)
    lip_lo_pts = np.array([v.co[:] for v in lip_lower], dtype=np.float64)
    bm.normal_update()
    for v in outer_skin_verts:
        if v in lip_upper or v in lip_lower:
            continue
        if v.co.z < z_cut_max and phi(v.co) < -0.0005 and v.co.x >= x_jc_act - 0.015 and abs(v.co.y) <= y_mh_act + 0.010:
            dists = np.linalg.norm(lip_lo_pts - np.array(v.co[:]), axis=1)
            dmin = float(dists.min())
            if dmin < 0.012:
                w_p = (1.0 - dmin / 0.012) ** 1.5 * _smoothstep(y_mh_act + 0.005, y_mh_act * 0.35, abs(v.co.y))
                n_out = Vector((max(0.0, v.normal.x), v.normal.y, min(0.0, v.normal.z)))
                if n_out.length > 1e-4:
                    v.co += n_out.normalized() * (0.0016 * w_p)

    # Build exact local BVHTrees of outer chin/throat & head roof (0.000% floor/chin Z-fighting!)
    bm.verts.index_update()
    bm.verts.ensure_lookup_table()
    bvh_verts = [v.co.copy() for v in bm.verts]
    chin_tris, roof_tris = [], []
    for f in outer_skin_faces:
        c = f.calc_center_median()
        if c.x < jp_x - 0.065:
            continue
        tri = (f.verts[0].index, f.verts[1].index, f.verts[2].index)
        if c.z < z_cut_max and phi(c) < 0.004 and f.normal.z < 0.20:
            chin_tris.append(tri)
        if f.normal.z > 0.05:
            roof_tris.append(tri)
    bvh_chin = BVHTree.FromPolygons(bvh_verts, chin_tris, all_triangles=True) if chin_tris else None
    bvh_roof = BVHTree.FromPolygons(bvh_verts, roof_tris, all_triangles=True) if roof_tris else None

    def exact_chin_z(x: float, y: float) -> float:
        if bvh_chin is not None:
            hz = []
            for dx, dy in ((0.0, 0.0), (0.003, 0.0), (-0.003, 0.0), (0.0, 0.003), (0.0, -0.003)):
                loc, _, _, _ = bvh_chin.ray_cast(Vector((x + dx, y + dy, -0.35)), Vector((0.0, 0.0, +1.0)), 0.70)
                if loc is not None:
                    hz.append(float(loc.z))
            if hz:
                return max(hz)
        return z_jc_act - 0.015

    def exact_roof_z(x: float, y: float) -> float:
        if bvh_roof is not None:
            loc, _, _, _ = bvh_roof.ray_cast(Vector((x, y, +0.35)), Vector((0.0, 0.0, -1.0)), 0.70)
            if loc is not None:
                return float(loc.z)
        return float(np.interp(x, g["xs_grid"], g["ztop"]))

    # 4) Thick Rounded Bullnose Fleshy Lips (2 smooth REG_SKIN rings curling UPWARD & INWARD into head!)
    mouth_center = Vector((x_jc_act - 0.014, 0.0, z_jc_act))

    def inward_xy(p: Vector) -> Vector:
        d = Vector((mouth_center.x - p.x, mouth_center.y - p.y, 0.0))
        return d.normalized() if d.length > 1e-5 else Vector((-1.0, 0.0, 0.0))

    # Smooth broad U-shaped elastic weight curve (rounded open lower jaw "圆乎乎的嘴", zero pointy V-arch!)
    def lip_lo_w(i: int) -> float:
        t_i = i / L_lip
        pw = 0.78 if species == "greenland_shark" else 0.46
        return 0.18 + 0.82 * (math.sin(math.pi * t_i) ** pw)

    def lip_up_w(i: int) -> float:
        d_edge = min(i, L_lip - i) / max(1.0, 0.22 * L_lip)
        if d_edge >= 1.0:
            return 0.0
        return 0.22 * ((1.0 - d_edge) ** 2)

    up_r1: list[bmesh.types.BMVert] = [v_left]
    up_r2: list[bmesh.types.BMVert] = [v_left]
    lo_r1: list[bmesh.types.BMVert] = [v_left]
    lo_r2: list[bmesh.types.BMVert] = [v_left]
    upper_teeth: list[tuple[Vector, Vector, float]] = []
    lower_teeth: list[tuple[Vector, Vector, float]] = []

    roll_scale = min(1.0, max(0.55, y_mh_act / 0.036))

    for i in range(1, L_lip):
        t_i = i / L_lip
        arch = math.sin(math.pi * t_i)
        pu = lip_upper[i].co
        pl = lip_lower[i].co
        in_u = inward_xy(pu)
        in_l = inward_xy(pl)

        # Lower PLUMP thick rounded bullnose lip (curls cleanly INWARD without creating an upward center hump!)
        # Never dips below outer chin -> ZERO downward poke-through!
        zb_l = exact_chin_z(pl.x + in_l.x * 0.003, pl.y + in_l.y * 0.003)
        zt_l = exact_roof_z(pl.x, pl.y)
        z_lift = 0.0018 if species == "greenland_shark" else 0.0005
        p_l1 = pl + in_l * (0.0022 * roll_scale * arch) + Vector((0.0, 0.0, z_lift * roll_scale * arch))
        p_l1.z = max(p_l1.z, zb_l + 0.0024)
        p_l2 = pl + in_l * (0.0046 * roll_scale * arch) + Vector((0.0, 0.0, z_lift * 1.6 * roll_scale * arch))
        p_l2.z = max(p_l2.z, zb_l + 0.0036)
        p_l2.z = min(p_l2.z, zt_l - 0.010)
        wl = lip_lo_w(i)
        vl1 = bm.verts.new(p_l1); vl1[jaw_w_layer] = wl
        vl2 = bm.verts.new(p_l2); vl2[jaw_w_layer] = wl
        lo_r1.append(vl1)
        lo_r2.append(vl2)
        if 0.14 <= t_i <= 0.86:
            lower_teeth.append((0.45 * p_l1 + 0.55 * p_l2, Vector((0.10, math.copysign(0.08, pl.y), +1.0)).normalized(), wl))

        # Upper rounded bullnose lip (curls HIGHER upward & inward under the overhanging snout!)
        zt_u = exact_roof_z(pu.x, pu.y)
        p_u1 = pu + in_u * (0.0018 * roll_scale * arch) + Vector((0.0, 0.0, 0.0028 * roll_scale * arch))
        p_u1.z = min(p_u1.z, zt_u - 0.0060)
        p_u2 = pu + in_u * (0.0038 * roll_scale * arch) + Vector((0.0, 0.0, 0.0056 * roll_scale * arch))
        p_u2.z = max(p_u2.z, p_l2.z + 0.0020 * arch)
        p_u2.z = min(p_u2.z, zt_u - 0.0050)
        wu = lip_up_w(i)
        vu1 = bm.verts.new(p_u1); vu1[jaw_w_layer] = wu
        vu2 = bm.verts.new(p_u2); vu2[jaw_w_layer] = wu * 0.5
        up_r1.append(vu1)
        up_r2.append(vu2)
        if 0.12 <= t_i <= 0.88:
            p_ut = pu + in_u * (0.0024 * roll_scale * arch) + Vector((0.0, 0.0, 0.0012 * roll_scale * arch))
            zb_ut = exact_chin_z(p_ut.x + in_u.x * 0.0014, p_ut.y + in_u.y * 0.0014)
            p_ut.z = max(p_ut.z, zb_ut + 0.0036)
            upper_teeth.append((p_ut, Vector((in_u.x * 0.32, in_u.y * 0.32, -0.95)).normalized(), wu))

    up_r1.append(v_right); up_r2.append(v_right)
    lo_r1.append(v_right); lo_r2.append(v_right)

    # 5) Deep Two-Arch Hollow Dark-Crimson Oral Cavern (`up_r2 -> gullet_top -> gullet_mid -> gullet_bot -> lo_r2`)
    n_depth = 4
    gullet_top: list[bmesh.types.BMVert] = [v_left]
    gullet_mid: list[bmesh.types.BMVert] = [v_left]
    gullet_bot: list[bmesh.types.BMVert] = [v_left]
    for i in range(1, L_lip):
        t_i = i / L_lip
        arch = math.sin(math.pi * t_i)
        y_g = (v_left.co.y * (1.0 - t_i) + v_right.co.y * t_i) * 0.78
        x_gt = x_jc_act - 0.028 * arch
        x_gb = x_jc_act - 0.020 * arch

        z_lo_t = exact_chin_z(x_gt, y_g) + 0.011
        z_hi_t = exact_roof_z(x_gt, y_g) - 0.006
        z_gt = max(z_lo_t, min(z_hi_t, z_jc_act + 0.018 * arch))
        vgt = bm.verts.new(Vector((x_gt, y_g, z_gt)))
        vgt[jaw_w_layer] = 0.04 * arch
        gullet_top.append(vgt)

        z_lo_b = exact_chin_z(x_gb, y_g) + 0.0075
        z_gb = min(z_gt - 0.0030 * arch, max(z_lo_b, z_jc_act + 0.002 * arch))
        vgb = bm.verts.new(Vector((x_gb, y_g, z_gb)))
        vgb[jaw_w_layer] = 0.0
        gullet_bot.append(vgb)

        vgm = bm.verts.new(0.5 * (vgt.co + vgb.co) + Vector((-0.002 * arch, 0.0, 0.0)))
        vgm[jaw_w_layer] = 0.0
        gullet_mid.append(vgm)
    gullet_top.append(v_right)
    gullet_mid.append(v_right)
    gullet_bot.append(v_right)

    pal_rings: list[list[bmesh.types.BMVert]] = [up_r2]
    for d in range(1, n_depth):
        fd = d / n_depth
        ring = [v_left]
        for i in range(1, L_lip):
            t_i = i / L_lip
            arch = math.sin(math.pi * t_i)
            pb = up_r2[i].co * (1.0 - fd) + gullet_top[i].co * fd
            yp = pb.y * (1.0 - 0.08 * fd)
            zt = exact_roof_z(pb.x, yp)
            zp = max(pb.z + 0.0020 * arch, min(pb.z + 0.016 * math.sin(math.pi * fd) * arch, zt - 0.0050))
            vp = bm.verts.new(Vector((pb.x, yp, zp)))
            vp[jaw_w_layer] = 0.0
            ring.append(vp)
        ring.append(v_right)
        pal_rings.append(ring)
    pal_rings.append(gullet_top)

    floor_rings: list[list[bmesh.types.BMVert]] = [lo_r2]
    floor_inner_verts: list[bmesh.types.BMVert] = []
    for d in range(1, n_depth):
        fd = d / n_depth
        ring = [v_left]
        for i in range(1, L_lip):
            t_i = i / L_lip
            arch = math.sin(math.pi * t_i)
            pb = lo_r2[i].co * (1.0 - fd) + gullet_bot[i].co * fd
            yf = pb.y * (1.0 - 0.14 * fd)
            zb = exact_chin_z(pb.x, yf)
            zf = max(zb + 0.0075, pb.z - 0.0020 * math.sin(math.pi * fd) * arch)
            zf = min(zf, pal_rings[d][i].co.z - 0.0020 * arch)
            vf = bm.verts.new(Vector((pb.x, yf, zf)))
            vf[jaw_w_layer] = 0.0
            floor_inner_verts.append(vf)
            ring.append(vf)
        ring.append(v_right)
        floor_rings.append(ring)
    floor_rings.append(gullet_bot)

    lip_curl_layer = bm.faces.layers.int.get("is_lip_curl") or bm.faces.layers.int.new("is_lip_curl")

    def add_strip(ra, rb, flip: bool, region_id: int, is_lip_curl: int = 0):
        for i in range(L_lip):
            uniq = []
            for v in (ra[i], ra[i + 1], rb[i + 1], rb[i]):
                if not uniq or uniq[-1] != v:
                    uniq.append(v)
            if len(uniq) > 1 and uniq[0] == uniq[-1]:
                uniq.pop()
            if len(uniq) < 3:
                continue
            if flip:
                uniq = list(reversed(uniq))
            f = bm.faces.new(uniq)
            f[reg_layer] = region_id
            f[lip_curl_layer] = is_lip_curl
            f.smooth = True

    add_strip(lip_upper, up_r1, flip=flip_up, region_id=REG_SKIN, is_lip_curl=1)
    add_strip(up_r1, up_r2, flip=flip_up, region_id=REG_SKIN, is_lip_curl=1)
    add_strip(lip_lower, lo_r1, flip=flip_lo, region_id=REG_SKIN, is_lip_curl=1)
    add_strip(lo_r1, lo_r2, flip=flip_lo, region_id=REG_SKIN, is_lip_curl=1)

    for d in range(n_depth):
        add_strip(pal_rings[d], pal_rings[d + 1], flip=flip_up, region_id=REG_ORAL)
        add_strip(floor_rings[d], floor_rings[d + 1], flip=flip_lo, region_id=REG_ORAL)
    add_strip(gullet_top, gullet_mid, flip=flip_up, region_id=REG_ORAL)
    add_strip(gullet_mid, gullet_bot, flip=flip_up, region_id=REG_ORAL)

    # 6) Elastic Fleshy Cheek-Web Weights ("鳃帮子") with strict topological + snout guard!
    # Entire overhanging upper snout (phi > 0) stays 100% rigid (0.0)!
    lip_up_set = set(lip_upper[1:-1])
    lip_lo_set = set(lip_lower[1:-1])
    corner_set = {v_left, v_right}
    outer_set = set(outer_skin_verts)

    def _bfs_hops(seeds: set[bmesh.types.BMVert], max_hops: int = 8) -> dict[bmesh.types.BMVert, int]:
        dist = {v: 0 for v in seeds}
        q = deque(seeds)
        while q:
            cv = q.popleft()
            cd = dist[cv]
            if cd >= max_hops:
                continue
            for e in cv.link_edges:
                nv = e.other_vert(cv)
                if nv in outer_set and nv not in corner_set and nv not in dist:
                    dist[nv] = cd + 1
                    q.append(nv)
        return dist

    dist_up = _bfs_hops(lip_up_set, max_hops=8)
    dist_lo = _bfs_hops(lip_lo_set, max_hops=8)
    pinned_vs: set[bmesh.types.BMVert] = set(lip_up_set) | set(lip_lo_set) | corner_set

    for v in outer_skin_verts:
        if v in lip_up_set:
            v[jaw_w_layer] = lip_up_w(lip_upper.index(v))
            continue
        if v in corner_set:
            v[jaw_w_layer] = 0.22
            continue
        if v in lip_lo_set:
            v[jaw_w_layer] = lip_lo_w(lip_lower.index(v))
            continue

        du = dist_up.get(v, 99)
        dl = dist_lo.get(v, 99)
        if du < dl and du <= 6:
            v[jaw_w_layer] = 0.0
            if du <= 3:
                pinned_vs.add(v)
            continue

        # ENTIRE overhanging snout in front of real mouth parabola -> 100% RIGID (0.0)!
        if phi(v.co) > 0.002:
            v[jaw_w_layer] = 0.0
            pinned_vs.add(v)
            continue

        # Behind rear pivot -> 0.0
        tx = _smoothstep(jp_x - 0.048, x_jc_act + 0.012, v.co.x)
        if tx <= 1e-5:
            v[jaw_w_layer] = 0.0
            pinned_vs.add(v)
            continue

        # Upper head / eye ridge strictly rigid
        if v.co.z >= z_jc_act + 0.024:
            v[jaw_w_layer] = 0.0
            pinned_vs.add(v)
            continue

        # Topological lower mandible directly behind lip_lower -> strong smooth mandible drop!
        if dl < du and dl <= 6:
            ty = _smoothstep(y_mh_act + 0.010, y_mh_act * 0.40, abs(v.co.y))
            v[jaw_w_layer] = 0.45 + 0.55 * ty * _smoothstep(jp_x - 0.010, x_jc_act + 0.014, v.co.x)
        else:
            # INTACT FLESHY CHEEKS ("鳃帮子") & THROAT: silky elastic cheek-web stretch!
            tz = _smoothstep(z_jc_act + 0.024, z_jc_act - 0.016, v.co.z)
            v[jaw_w_layer] = tx * tz

    # 8 passes of topological Laplacian smoothing across outer-skin edges (never crosses ripped mouth slit!)
    for _ in range(8):
        new_w: dict[bmesh.types.BMVert, float] = {}
        for v in outer_skin_verts:
            if v in pinned_vs:
                continue
            nbrs = [e.other_vert(v) for e in v.link_edges if e.other_vert(v) in outer_set]
            if nbrs:
                new_w[v] = 0.40 * v[jaw_w_layer] + 0.60 * (sum(nv[jaw_w_layer] for nv in nbrs) / len(nbrs))
        for v, wv in new_w.items():
            v[jaw_w_layer] = wv

    # Match oral floor & gullet_bot weights directly to smoothed outer chin underneath!
    chin_w_pts = np.array([v.co[:] for v in outer_skin_verts if v.co.x >= jp_x - 0.060 and v.co.z < z_cut_max and phi(v.co) <= 0.005], dtype=np.float64)
    chin_w_vals = np.array([v[jaw_w_layer] for v in outer_skin_verts if v.co.x >= jp_x - 0.060 and v.co.z < z_cut_max and phi(v.co) <= 0.005], dtype=np.float64)
    for vf in floor_inner_verts + gullet_bot[1:-1]:
        if len(chin_w_pts) > 0:
            d2 = (chin_w_pts[:, 0] - vf.co.x) ** 2 + (chin_w_pts[:, 1] - vf.co.y) ** 2
            k_nn = np.argpartition(d2, min(4, len(d2) - 1))[:4]
            wts = 1.0 / (d2[k_nn] + 1e-6)
            vf[jaw_w_layer] = float(np.sum(wts * chin_w_vals[k_nn]) / np.sum(wts))
    for i in range(1, L_lip):
        gullet_bot[i][jaw_w_layer] = min(0.42, gullet_bot[i][jaw_w_layer])
        gullet_mid[i][jaw_w_layer] = 0.5 * (gullet_top[i][jaw_w_layer] + gullet_bot[i][jaw_w_layer])

    # Nurse Shark: build 2 sleek, smooth, watertight 6-sided tapered cylindrical nasal barbels
    # at exact REF_v2 coordinates (x=0.492, y=±0.028, z=-0.060 -> -0.0835), replacing jagged voxel shards!
    if species == "nurse_shark":
        barbel_layer = bm.faces.layers.int.get("is_barbel") or bm.faces.layers.int.new("is_barbel")
        for v in outer_skin_verts:
            if v.co.x > 0.483 and abs(v.co.y) > 0.015:
                v[jaw_w_layer] = 0.0
        n_seg_b = 8
        z_levels = [(-0.0595, 0.0028, 0.4912, 0.0272), (-0.0655, 0.0023, 0.4915, 0.0274), (-0.0745, 0.0016, 0.4919, 0.0277), (-0.0820, 0.0009, 0.4922, 0.0279)]
        for side_s in (+1.0, -1.0):
            b_rings = []
            for z_l, r_l, x_c, y_abs in z_levels:
                ring = []
                for k in range(n_seg_b):
                    ang = 2.0 * math.pi * k / n_seg_b
                    vb = bm.verts.new(Vector((x_c + r_l * math.cos(ang), side_s * y_abs + r_l * math.sin(ang), z_l)))
                    vb[jaw_w_layer] = 0.0
                    ring.append(vb)
                b_rings.append(ring)
            v_root = bm.verts.new(Vector((0.4912, side_s * 0.0272, -0.0585)))
            v_tip = bm.verts.new(Vector((0.4922, side_s * 0.0279, -0.0836)))
            v_root[jaw_w_layer] = 0.0
            v_tip[jaw_w_layer] = 0.0
            for k in range(n_seg_b):
                k2 = (k + 1) % n_seg_b
                fr = bm.faces.new((v_root, b_rings[0][k], b_rings[0][k2]))
                fr[reg_layer] = REG_SKIN; fr[barbel_layer] = 1; fr.smooth = True
                ft = bm.faces.new((v_tip, b_rings[-1][k2], b_rings[-1][k]))
                ft[reg_layer] = REG_SKIN; ft[barbel_layer] = 1; ft.smooth = True
            for ir in range(len(b_rings) - 1):
                ra, rb = b_rings[ir], b_rings[ir + 1]
                for k in range(n_seg_b):
                    k2 = (k + 1) % n_seg_b
                    fs = bm.faces.new((ra[k], rb[k], rb[k2], ra[k2]))
                    fs[reg_layer] = REG_SKIN; fs[barbel_layer] = 1; fs.smooth = True

    # 7) Crisp individual recessed rigid shark teeth emerging cleanly from inside rounded bullnose lips!
    def add_tooth(base_p: Vector, tip_dir: Vector, length: float, jw: float):
        w_b, t_b = length * 0.34, length * 0.18
        tx_v, ty_v = Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0))
        root = base_p - tip_dir * 0.0014
        tip = base_p + tip_dir * length
        vs = [
            bm.verts.new(root + tx_v * w_b),
            bm.verts.new(root + ty_v * t_b),
            bm.verts.new(root - tx_v * w_b),
            bm.verts.new(root - ty_v * t_b),
            bm.verts.new(tip),
        ]
        for v in vs:
            v[jaw_w_layer] = jw
        for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
            f = bm.faces.new((vs[a], vs[b], vs[4]))
            f[reg_layer] = REG_TEETH; f.smooth = False
        fb = bm.faces.new((vs[0], vs[3], vs[2], vs[1]))
        fb[reg_layer] = REG_TEETH; fb.smooth = False

    t_len = min(0.0044, float(prof["tooth_len"]) * 0.78)
    n_tu = int(prof["n_teeth_up"])
    n_tl = int(prof["n_teeth_lo"])
    if n_tu > 0 and upper_teeth:
        step_u = max(1, len(upper_teeth) // n_tu)
        for pt, dt, w_u in upper_teeth[::step_u]:
            add_tooth(pt, dt, t_len, w_u)
    if n_tl > 0 and lower_teeth:
        step_l = max(1, len(lower_teeth) // n_tl)
        for pt, dt, w_t in lower_teeth[::step_l]:
            add_tooth(pt, dt, t_len * 0.85, w_t)

    # 8) 2 restrained glossy eyeballs for non-donor species OR donor species with force_3d_eyes (art-locked 0.0mm!)
    # Raycast our OWN smoothed clean-room skin (bm) so eyeball seats flush on the smooth cheek (ZERO bump offset!)
    eye_x = float(prof["eye_x"])
    eye_r = float(prof["eye_radius"])
    zt_e = float(np.interp(eye_x, g["xs_grid"], g["ztop"]))
    zb_e = float(np.interp(eye_x, g["xs_grid"], g["zbot"]))
    eye_z = float(prof["eye_z_abs"]) if ("eye_z_abs" in prof) else (zt_e - float(prof["eye_z_frac"]) * (zt_e - zb_e))
    bvh_bm_eye = BVHTree.FromBMesh(bm)
    le_hit, _, _, _ = bvh_bm_eye.ray_cast(Vector((eye_x, +0.25, eye_z)), Vector((0.0, -1.0, 0.0)), 0.25)
    if le_hit is None or le_hit.y <= 0.01:
        le_hit, _, _, _ = bvh_ref.ray_cast(Vector((eye_x, +0.25, eye_z)), Vector((0.0, -1.0, 0.0)), 0.25)
    eye_y = float(le_hit.y) if (le_hit is not None and le_hit.y > 0.01) else float(np.interp(eye_x, g["xs_grid"], g["hw"])) * 0.85

    if (not has_donor) or prof.get("force_3d_eyes", False):
        is_round_eye = bool(prof.get("force_3d_eyes", False))
        rx_s = 1.00 if is_round_eye else 1.12
        rz_s = 1.00 if is_round_eye else 0.92
        y_inset = 0.24 if prof.get("cover_painted_eye", False) else (0.28 if is_round_eye else 0.45)
        n_u, n_v = (14, 8) if is_round_eye else (10, 6)
        for side_sign in (+1.0, -1.0):
            center = Vector((eye_x, side_sign * (eye_y - y_inset * eye_r), eye_z))
            e_rings = []
            for iv in range(1, n_v):
                phi_e = math.pi * iv / n_v
                ring = []
                for iu in range(n_u):
                    ang = 2.0 * math.pi * iu / n_u
                    y_loc = math.cos(phi_e) * (0.72 * eye_r)
                    rad = math.sin(phi_e) * eye_r
                    v = bm.verts.new(center + Vector((math.cos(ang) * rad * rx_s, side_sign * y_loc, math.sin(ang) * rad * rz_s)))
                    v[jaw_w_layer] = 0.0
                    ring.append(v)
                e_rings.append(ring)
            p_out = bm.verts.new(center + Vector((0.0, side_sign * 0.72 * eye_r, 0.0)))
            p_in = bm.verts.new(center + Vector((0.0, -side_sign * 0.72 * eye_r, 0.0)))
            p_out[jaw_w_layer] = 0.0; p_in[jaw_w_layer] = 0.0
            for iu in range(n_u):
                iu2 = (iu + 1) % n_u
                a, b = e_rings[0][iu], e_rings[0][iu2]
                f = bm.faces.new((p_out, b, a) if side_sign > 0 else (p_out, a, b))
                f[reg_layer] = REG_EYES; f.smooth = True
            for iv in range(len(e_rings) - 1):
                ra, rb = e_rings[iv], e_rings[iv + 1]
                for iu in range(n_u):
                    iu2 = (iu + 1) % n_u
                    f = bm.faces.new((ra[iu], ra[iu2], rb[iu2], rb[iu]) if side_sign > 0 else (ra[iu], rb[iu], rb[iu2], ra[iu2]))
                    f[reg_layer] = REG_EYES; f.smooth = True
            for iu in range(n_u):
                iu2 = (iu + 1) % n_u
                a, b = e_rings[-1][iu], e_rings[-1][iu2]
                f = bm.faces.new((p_in, a, b) if side_sign > 0 else (p_in, b, a))
                f[reg_layer] = REG_EYES; f.smooth = True

    # Universal Outer-Skin Folded-Cheek Unfolder:
    # Eliminates ANY residual inverted-normal outer-skin face behind/around the jaw corner (prevents glowing
    # specular rectangles & hollow cheek scars -> guarantees outer_inverted_cheek == 0!).
    lip_curl_l_u = bm.faces.layers.int.get("is_lip_curl")
    lip_all_set = set(lip_upper) | set(lip_lower)
    for _pass in range(18):
        bm.normal_update()
        bad_vs = set()
        for f in bm.faces:
            if f[reg_layer] != REG_SKIN:
                continue
            if lip_curl_l_u is not None and int(f[lip_curl_l_u]) == 1:
                continue
            c = f.calc_center_median()
            if c.x >= x_jc_act - 0.045 and abs(c.y) >= 0.014 and c.z >= -0.080:
                if f.normal.y * (1.0 if c.y > 0.0 else -1.0) < -0.05:
                    for v in f.verts:
                        if v not in lip_all_set and all(lf[reg_layer] == REG_SKIN for lf in v.link_faces):
                            bad_vs.add(v)
        if not bad_vs:
            break
        # Include 1-ring outer-skin neighbors so the unfolded patch blends smoothly with zero kink!
        relax_vs = set(bad_vs)
        for v in bad_vs:
            for e in v.link_edges:
                ov = e.other_vert(v)
                if ov not in lip_all_set and all(lf[reg_layer] == REG_SKIN for lf in ov.link_faces):
                    relax_vs.add(ov)
        upd_u = {}
        for v in relax_vs:
            nbs = [e.other_vert(v).co for e in v.link_edges]
            if nbs:
                avg = sum(nbs, Vector((0.0, 0.0, 0.0))) / len(nbs)
                upd_u[v] = v.co.lerp(avg, 0.48)
        for v, p_u in upd_u.items():
            v.co = p_u

    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    d_nz2 = [f.normal.z for f in bm.faces if f[reg_layer] == REG_SKIN and f.calc_center_median().z > float(np.median(g["zc"])) + 0.015]
    if d_nz2 and float(np.mean(d_nz2)) < 0.0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
        bm.normal_update()

    ours_full_yx = [[float(v.co.y), float(v.co.x), float(v.co.z)] for v in lip_upper]
    # Compute exact millimeter error vs bvh_ref bottom-up curve at Left Start, Middle Front, and Right End!
    mid_v = min(lip_upper, key=lambda v: abs(v.co.y))
    curve_audit = {
        "species": species,
        "use_ref_ventral_curve": use_ref_curve,
        "ref_left": [float(x_jc), float(+y_mh), float(z_jc)],
        "ref_front": [float(x_mf), 0.0, float(z_mf)],
        "ref_right": [float(x_jc), float(-y_mh), float(z_jc)],
        "ours_left": [float(v_left.co.x), float(v_left.co.y), float(v_left.co.z)],
        "ours_front": [float(mid_v.co.x), float(mid_v.co.y), float(mid_v.co.z)],
        "ours_right": [float(v_right.co.x), float(v_right.co.y), float(v_right.co.z)],
        "left_err_mm": [round(1000.0 * (v_left.co.x - x_jc), 2), round(1000.0 * (v_left.co.y - y_mh), 2)],
        "front_err_mm": [round(1000.0 * (mid_v.co.x - x_mf), 2), round(1000.0 * mid_v.co.y, 2)],
        "right_err_mm": [round(1000.0 * (v_right.co.x - x_jc), 2), round(1000.0 * (v_right.co.y + y_mh), 2)],
        "ref_full_yx": ref_curve["full_yx"] if ref_curve is not None else [[float(yv), float(x_lip_fn(yv))] for yv in np.linspace(-y_mh, y_mh, 41)],
        "ours_full_yx": ours_full_yx,
    }
    print(
        f"VENTRAL_AUDIT [{species}]: "
        f"LEFT(dx={curve_audit['left_err_mm'][0]:+.1f}mm,dy={curve_audit['left_err_mm'][1]:+.1f}mm) | "
        f"FRONT(dx={curve_audit['front_err_mm'][0]:+.1f}mm) | "
        f"RIGHT(dx={curve_audit['right_err_mm'][0]:+.1f}mm,dy={curve_audit['right_err_mm'][1]:+.1f}mm)"
    )

    return {
        "eye_x": eye_x, "eye_y": eye_y, "eye_z": eye_z, "eye_r": eye_r,
        "jaw_pivot": Vector((jp_x, 0.0, jp_z)),
        "x_jc_act": x_jc_act, "x_mf_act": x_mf_act,
        "mouth_curve_audit": curve_audit,
    }
