#!/usr/bin/env python3
"""Hybrid Volumetric Shark Rebuilder ("兼收并蓄") — Great White Shark V6 (Blender 5.0.1).

Preserves ALL 3D structural strengths of the volumetric shark baseline (work/expansion-80-body-first/great_white_shark/fish.blend):
  - Full 7,966-tri thick muscular torpedo shark body & local .obj cross-section proportions
  - Thick 3D airfoil cartilaginous fins (FirstDorsal, SecondDorsal, Pectoral wings, Pelvic, Anal, Caudal)
  - Full 22-bone armature + TRUE articulated underslung shark jaw (jaw_lower, oral_floor)

Fixes ALL V5 user review items cleanly:
  1. ZERO white center inside open mouth: maps all `oral` (roof + floor + inner lip border) & `tooth` faces
     from `qa/source-domains.json` to dedicated solid UV swatches (dark crimson-slate oral cavity + ivory 3D teeth).
  2. ZERO upper-snout / nose upward lift during `Predation`: locks `jaw_upper` & `feeding_head` rotation in `Predation`
     to identity so ONLY the lower jaw drops open while the nose stays steady.
  3. Crisp 3D sculpted eyeballs + orbital eyelids visible in BOTH PBR AND Pure Gray Clay (`纯灰模`):
     displaces `cornea` socket vertices into a true +2.6mm spherical cornea dome with -0.7mm eyelid sulcus,
     and preserves the crisp painted shark iris/pupil texture on the cornea UV island.
  4. Seamless caudal-to-peduncle color transition: evaluates the exact same 3D peduncle color field at the caudal root
     (`t_caud = 0` at `x_c_root`) and blends smoothly along the tail lobes -> ZERO color seam at tail root!
  5. Broad, intact, un-chopped Pelvic & Anal fins: transforms ordered 14-vertex airfoil rings rigidly/smoothly per ring
     (NEVER collapsing chord `u_x` into slivers!).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector


def smoothstep(a, b, x):
    denom = b - a
    denom = np.where(np.abs(denom) < 1e-8, 1e-8, denom)
    t = np.clip((x - a) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def load_image_rgba(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    arr = np.empty((h, w, 4), dtype=np.float32)
    img.pixels.foreach_get(arr.ravel())
    bpy.data.images.remove(img)
    return arr[::-1].copy()


def read_blender_image_rgba(img) -> np.ndarray:
    w, h = img.size
    arr = np.empty((h, w, 4), dtype=np.float32)
    img.pixels.foreach_get(arr.ravel())
    return arr[::-1].copy()


def gaussian_blur_2d(arr: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0.1:
        return arr.copy()
    r = max(1, int(math.ceil(3.0 * sigma)))
    xs = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-0.5 * (xs / sigma) ** 2)
    k /= k.sum()

    def conv1d(a, axis):
        pad_width = [(0, 0)] * a.ndim
        pad_width[axis] = (r, r)
        ap = np.pad(a, pad_width, mode="edge")
        out = np.zeros_like(a)
        for i, w in enumerate(k):
            sl = [slice(None)] * a.ndim
            sl[axis] = slice(i, i + a.shape[axis])
            out += w * ap[tuple(sl)]
        return out

    return conv1d(conv1d(arr, 0), 1)


def nearest_pad(data: np.ndarray, valid_mask: np.ndarray, iters: int = 24) -> np.ndarray:
    out = data.copy()
    mask = valid_mask.copy()
    for _ in range(iters):
        if mask.all():
            break
        acc = np.zeros_like(out)
        cnt = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sm = np.roll(mask, (dy, dx), axis=(0, 1))
            sd = np.roll(out, (dy, dx), axis=(0, 1))
            if dy == -1:
                sm[-1, :] = False
            elif dy == 1:
                sm[0, :] = False
            if dx == -1:
                sm[:, -1] = False
            elif dx == 1:
                sm[:, 0] = False
            acc += sd * sm[..., None] if out.ndim == 3 else sd * sm
            cnt += sm.astype(np.float32)
        fill = (~mask) & (cnt > 0)
        if not np.any(fill):
            break
        if out.ndim == 3:
            out[fill] = acc[fill] / cnt[fill, None]
        else:
            out[fill] = acc[fill] / cnt[fill]
        mask[fill] = True
    return out


def sample_bilinear(img: np.ndarray, px: np.ndarray, py: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    px = np.clip(px, 0.0, w - 1.001)
    py = np.clip(py, 0.0, h - 1.001)
    x0 = np.floor(px).astype(np.int32)
    y0 = np.floor(py).astype(np.int32)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx = (px - x0)[..., None]
    fy = (py - y0)[..., None]
    return ((img[y0, x0] * (1 - fx) + img[y0, x1] * fx) * (1 - fy) +
            (img[y1, x0] * (1 - fx) + img[y1, x1] * fx) * fy)


def get_vgroup_weights(obj, mesh):
    idx_to_name = {vg.index: vg.name for vg in obj.vertex_groups}
    out = [{} for _ in range(len(mesh.vertices))]
    for v in mesh.vertices:
        d = {}
        for g in v.groups:
            if g.weight > 1e-4:
                d[idx_to_name[g.group]] = g.weight
        out[v.index] = d
    return out


def iter_action_fcurves(act):
    if hasattr(act, "fcurves"):
        for fc in act.fcurves:
            yield fc
    if hasattr(act, "layers"):
        for lay in act.layers:
            for st in lay.strips:
                for cb in getattr(st, "channelbags", []):
                    for fc in cb.fcurves:
                        yield fc


def main():
    argv = sys.argv
    if "--" not in argv:
        raise SystemExit("Usage: blender -b --python rework_shark_hybrid.py -- --src-blend <p> --donors <dir> --out-blend <p> --out-glb <p>")
    args = argv[argv.index("--") + 1:]

    def get_arg(flag, default=None):
        return args[args.index(flag) + 1] if flag in args else default

    src_blend = Path(get_arg("--src-blend")).resolve()
    donors_dir = Path(get_arg("--donors")).resolve()
    out_blend = Path(get_arg("--out-blend")).resolve()
    out_glb = Path(get_arg("--out-glb")).resolve()
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    out_glb.parent.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    meta = json.loads((donors_dir / "donors_meta.json").read_text())

    domains_path = src_blend.parent / "qa" / "source-domains.json"
    sd = json.loads(domains_path.read_text())
    tags = sd["tags"]
    oral_vset = set(tags.get("oral", []))
    tooth_vset = set(tags.get("tooth", []))
    cornea_vset = set(tags.get("cornea", []))

    mesh_obj = next(o for o in bpy.data.objects if o.type == "MESH")
    arm_obj = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    mesh = mesh_obj.data

    # Capture original packed albedo before replacing images (contains crisp painted shark iris/pupil on cornea island!)
    orig_alb_img = bpy.data.images.get("great_white_shark_albedo")
    orig_alb_rgba = read_blender_image_rgba(orig_alb_img) if orig_alb_img is not None else None

    # Ensure rest pose before editing
    bpy.context.view_layer.objects.active = arm_obj
    for pb in arm_obj.pose.bones:
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.location = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)

    # FIX #2: Lock jaw_upper & feeding_head steady in Predation so the upper snout/nose NEVER lifts upward when opening mouth!
    for act in bpy.data.actions:
        if act.name in ("Predation", "JawOpen", "Bite", "MouthOpen"):
            for fc in iter_action_fcurves(act):
                if ('pose.bones["jaw_upper"]' in fc.data_path or 'pose.bones["feeding_head"]' in fc.data_path):
                    if "rotation_quaternion" in fc.data_path:
                        target_v = 1.0 if fc.array_index == 0 else 0.0
                        for kp in fc.keyframe_points:
                            kp.co[1] = target_v
                            kp.handle_left[1] = target_v
                            kp.handle_right[1] = target_v
                    elif "rotation_euler" in fc.data_path or "location" in fc.data_path:
                        for kp in fc.keyframe_points:
                            kp.co[1] = 0.0
                            kp.handle_left[1] = 0.0
                            kp.handle_right[1] = 0.0

    vg_w = get_vgroup_weights(mesh_obj, mesh)
    coords = np.array([tuple(v.co) for v in mesh.vertices], dtype=np.float64)
    x_min, x_max = float(coords[:, 0].min()), float(coords[:, 0].max())
    L_mesh = max(0.1, x_max - x_min)

    sx0, sy0, sx1, sy1 = [float(v) for v in meta["side_bbox"]]
    L_art = max(1.0, sx1 - sx0)
    body_top_pts = np.asarray(meta["body_top_pts"], dtype=np.float64)
    body_bot_pts = np.asarray(meta["body_bot_pts"], dtype=np.float64)
    bx0, bx1 = float(meta["body_x_span"][0]), float(meta["body_x_span"][1])

    torso_idxs = [i for i, d in enumerate(vg_w) if not any(k in d and d[k] > 0.35 for k in (
        "FirstDorsal", "SecondDorsal", "Anal", "Pectoral_left", "Pectoral_right",
        "Pelvic_left", "Pelvic_right", "CaudalUpper", "CaudalLower"
    ))]
    mid_px = 0.5 * (bx0 + bx1)
    art_mid_y = 0.5 * (float(np.interp(mid_px, body_top_pts[:, 0], body_top_pts[:, 1])) +
                       float(np.interp(mid_px, body_bot_pts[:, 0], body_bot_pts[:, 1])))
    mid_x_m = x_min + (mid_px - sx0) / L_art * L_mesh
    mid_sel = [i for i in torso_idxs if abs(coords[i, 0] - mid_x_m) < 0.06 * L_mesh]
    mesh_mid_z = 0.5 * (float(coords[mid_sel, 2].max()) + float(coords[mid_sel, 2].min())) if mid_sel else 0.0
    scale_m = L_mesh / L_art

    def art_px_to_mesh_xz(px_a, py_a):
        return x_min + (px_a - sx0) * scale_m, mesh_mid_z + (art_mid_y - py_a) * scale_m

    def mesh_xz_to_art_px(xm, zm):
        return sx0 + (xm - x_min) / scale_m, art_mid_y - (zm - mesh_mid_z) / scale_m

    adj = [set() for _ in range(len(mesh.vertices))]
    for poly in mesh.polygons:
        vs = list(poly.vertices)
        for a, b in zip(vs, vs[1:] + vs[:1]):
            adj[a].add(b)
            adj[b].add(a)

    # 1) Align FirstDorsal tip height cleanly to art/side.png
    d1_idxs = tags.get("fin:FirstDorsal:root", []) + tags.get("fin:FirstDorsal:free", [])
    if d1_idxs and "dorsal" in meta["fins"]:
        d_bbox = meta["fins"]["dorsal"]["bbox"]
        _, z_d_top_art = art_px_to_mesh_xz(0.5 * (d_bbox[0] + d_bbox[2]), float(d_bbox[1]) + 5.0)
        z_d_cur_top = float(coords[d1_idxs, 2].max())
        z_d_base = float(np.percentile(coords[d1_idxs, 2], 8))
        cur_h = max(0.02, z_d_cur_top - z_d_base)
        tgt_h = max(0.02, z_d_top_art - z_d_base)
        ratio_d = float(np.clip(tgt_h / cur_h, 0.72, 1.15))
        if abs(ratio_d - 1.0) > 0.03:
            for i in d1_idxs:
                w_d = vg_w[i].get("FirstDorsal", 0.0)
                if coords[i, 2] > z_d_base:
                    coords[i, 2] = z_d_base + (coords[i, 2] - z_d_base) * (1.0 + (ratio_d - 1.0) * w_d)

    # Tuck BOTH old catalog-proportioned Anal AND sideways-diamond Pelvic_left/right flush onto their ring-0 belly weld collars
    # so we can replace BOTH with 100% pixel-exact 3D volumetric airfoil fins cut directly from approved art/side.png
    # (strictly excluding the far-side shadow tip behind the near-side triangular pelvic fin!)
    an_all = tags.get("fin:Anal:root", []) + tags.get("fin:Anal:free", [])
    if len(an_all) == 56:
        ring0 = an_all[0:14]
        for ri in range(1, 4):
            ring = an_all[ri * 14:(ri + 1) * 14]
            f_r = ri / 3.0
            for k_i, vi in enumerate(ring):
                v0 = ring0[k_i]
                coords[vi, 0] = coords[v0, 0]
                coords[vi, 1] = coords[v0, 1] * (1.0 - 0.85 * f_r)
                coords[vi, 2] = coords[v0, 2] + 0.0012 * f_r * L_mesh

    for p_side in ("Pelvic_left", "Pelvic_right"):
        p_all = tags.get(f"fin:{p_side}:root", []) + tags.get(f"fin:{p_side}:free", [])
        if len(p_all) == 98:
            ring0_p = p_all[0:14]
            cx0_p = float(coords[ring0_p, 0].mean())
            cy0_p = float(coords[ring0_p, 1].mean())
            cz0_p = float(coords[ring0_p, 2].mean())
            for ri in range(1, 7):
                ring = p_all[ri * 14:(ri + 1) * 14]
                f_r = ri / 6.0
                for k_i, vi in enumerate(ring):
                    v0 = ring0_p[k_i]
                    coords[vi, 0] = coords[v0, 0] * (1.0 - 0.65 * f_r) + cx0_p * (0.65 * f_r)
                    coords[vi, 1] = coords[v0, 1] * (1.0 - 0.65 * f_r) + cy0_p * (0.65 * f_r) * 0.92
                    coords[vi, 2] = coords[v0, 2] * (1.0 - 0.65 * f_r) + (cz0_p + 0.0020 * L_mesh) * (0.65 * f_r)

    # 2c) Match Caudal crescent sweep gently to art/side.png
    caud_idxs = (
        tags.get("fin:CaudalUpper:root", []) + tags.get("fin:CaudalUpper:free", [])
        + tags.get("fin:CaudalLower:root", []) + tags.get("fin:CaudalLower:free", [])
    )
    x_c_root = -0.335
    if caud_idxs:
        x_c_root = float(np.percentile(coords[caud_idxs, 0], 96))
        x_c_min = float(coords[caud_idxs, 0].min())
        c_span = max(0.04, x_c_root - x_c_min)
        for i in caud_idxs:
            w_c = min(1.0, vg_w[i].get("CaudalUpper", 0.0) + vg_w[i].get("CaudalLower", 0.0))
            t_c = float(np.clip((x_c_root - coords[i, 0]) / c_span, 0.0, 1.0))
            coords[i, 0] -= 0.022 * L_mesh * (t_c ** 1.35) * w_c

    # 3) Clean front conical snout smoothness (strictly on upper snout skin, excluding cornea/teeth/oral)
    snout_x_thr = x_min + 0.80 * L_mesh
    protected_v = oral_vset | tooth_vset | cornea_vset
    for _ in range(2):
        new_c = coords.copy()
        for i in range(len(coords)):
            if i in protected_v:
                continue
            d = vg_w[i]
            if coords[i, 0] > snout_x_thr and d.get("jaw_lower", 0.0) < 0.05 and d.get("oral_floor", 0.0) < 0.05:
                if coords[i, 2] > mesh_mid_z - 0.015 * L_mesh and abs(coords[i, 1]) < 0.032 * L_mesh and adj[i]:
                    nbrs = coords[list(adj[i])]
                    avg = nbrs.mean(axis=0)
                    new_c[i, 1] = coords[i, 1] * 0.72 + avg[1] * 0.28
                    new_c[i, 2] = coords[i, 2] * 0.72 + avg[2] * 0.28
        coords = new_c

    # 4) FIX #3: Sculpt true 3D spherical cornea dome (+2.6mm) + recessed orbital eyelid sulcus (-0.75mm)
    # on both shark eyes so eyes are 100% crisp and unmistakable in Pure Gray Clay (`纯灰模`)!
    eye_sockets_3d = []
    for ed in sd.get("socket_topology", {}).get("eyes", []):
        evs = [vi for vi in ed.get("vertices", []) if vi < len(coords)]
        bvs = set(ed.get("boundary_vertices", []))
        if len(evs) < 10:
            continue
        n_eye = np.asarray(ed.get("normal_blender", [0.0, 1.0, 0.0]), dtype=np.float64)
        n_eye /= max(np.linalg.norm(n_eye), 1e-8)
        pts_e = coords[evs]
        # Build tangent frame around socket center
        ref_ax = np.array([1.0, 0.0, 0.0]) if abs(n_eye[0]) < 0.8 else np.array([0.0, 0.0, 1.0])
        t1 = np.cross(n_eye, ref_ax); t1 /= max(np.linalg.norm(t1), 1e-8)
        t2 = np.cross(n_eye, t1); t2 /= max(np.linalg.norm(t2), 1e-8)
        c_eye = pts_e[list(range(len(evs)))].mean(axis=0)
        if bvs:
            b_list = [vi for vi in bvs if vi < len(coords)]
            if b_list:
                c_eye = coords[b_list].mean(axis=0)
        rel = pts_e - c_eye[None, :]
        r_planar = np.hypot(rel @ t1, rel @ t2)
        r_sock = max(float(np.percentile(r_planar, 97)), 0.004)
        eye_sockets_3d.append((c_eye.copy(), float(r_sock), float(np.sign(n_eye[1]))))

        for idx_local, vi in enumerate(evs):
            if vi in bvs:
                continue  # keep outer socket weld 100% watertight!
            rn = float(np.clip(r_planar[idx_local] / r_sock, 0.0, 1.0))
            # Crisp protruding spherical eyeball dome inside rn < 0.82 + recessed shark eyelid crease at rn in [0.80..0.97]!
            globe_dome = 0.0028 * math.sqrt(max(0.0, 1.0 - min(1.0, rn / 0.82) ** 2)) if rn < 0.82 else 0.0
            lid_sulcus = -0.00085 * math.exp(-((rn - 0.88) / 0.065) ** 2) * (1.0 - smoothstep(0.94, 1.0, rn))
            disp = globe_dome + lid_sulcus
            coords[vi] += n_eye * disp

    for i, v in enumerate(mesh.vertices):
        v.co = Vector((float(coords[i, 0]), float(coords[i, 1]), float(coords[i, 2])))
    mesh.update()

    # ---- EXTRACT PIXEL-EXACT ANAL FIN CUTOUT FROM art/side.png & APPEND SOLID 3D VOLUMETRIC AIRFOIL FIN ----
    side_ref_full = load_image_rgba(donors_dir / "side_ref.png")[:, :, :3]
    sr_h, sr_w = side_ref_full.shape[:2]
    bg_sr = np.median(np.vstack([side_ref_full[:20, :20].reshape(-1, 3), side_ref_full[:20, -20:].reshape(-1, 3)]), axis=0)
    fg_sr = np.linalg.norm(side_ref_full - bg_sr[None, None, :], axis=2) > (18.0 / 255.0)
    y_bot_sr = np.array([np.where(fg_sr[:, x])[0].max() if fg_sr[:, x].any() else 0 for x in range(sr_w)], dtype=np.float32)
    x_anc = np.r_[np.arange(340, 376), np.arange(447, 485)]
    belly_poly = np.polyfit(x_anc, y_bot_sr[x_anc], deg=2)
    yy_sr, xx_sr = np.mgrid[:sr_h, :sr_w]
    y_belly_curve = np.polyval(belly_poly, xx_sr[0])[None, :]

    pure_anal_mask = fg_sr & (xx_sr >= 376) & (xx_sr <= 446) & (yy_sr > y_belly_curve - 0.5)
    root_anal_plug = fg_sr & (xx_sr >= 380) & (xx_sr <= 444) & (yy_sr >= y_belly_curve - 9.0) & (yy_sr <= y_belly_curve + 1.0)
    full_anal_mask = pure_anal_mask | root_anal_plug

    ays, axs = np.where(full_anal_mask)
    ax0, ax1 = max(0, int(axs.min()) - 4), min(sr_w, int(axs.max()) + 5)
    ay0, ay1 = max(0, int(ays.min()) - 4), min(sr_h, int(ays.max()) + 5)
    anal_rgb_crop = side_ref_full[ay0:ay1, ax0:ax1].copy()
    anal_a_crop = full_anal_mask[ay0:ay1, ax0:ax1].astype(np.float32)
    anal_rgb_crop = nearest_pad(anal_rgb_crop, anal_a_crop > 0.5, iters=24)
    anal_a_blur = gaussian_blur_2d(anal_a_crop, 0.55)
    anal_a_crop = np.where(root_anal_plug[ay0:ay1, ax0:ax1], 1.0, np.clip((anal_a_blur - 0.15) / 0.70, 0.0, 1.0)).astype(np.float32)
    anal_rgba = np.dstack([anal_rgb_crop, anal_a_crop])

    anal_tile = (0.902, 0.006, 0.092, 0.072)  # guaranteed 100% empty UV slot on 2048x2048 atlas (right of tooth_uv_box)!
    af_h, af_w = anal_rgba.shape[:2]
    inside_an = anal_a_crop > 0.48
    dist_an = np.where(inside_an, 999.0, 0.0).astype(np.float32)
    for yi in range(1, af_h):
        dist_an[yi, :] = np.minimum(dist_an[yi, :], dist_an[yi - 1, :] + 1.0)
    for yi in range(af_h - 2, -1, -1):
        dist_an[yi, :] = np.minimum(dist_an[yi, :], dist_an[yi + 1, :] + 1.0)
    for xi in range(1, af_w):
        dist_an[:, xi] = np.minimum(dist_an[:, xi], dist_an[:, xi - 1] + 1.0)
    for xi in range(af_w - 2, -1, -1):
        dist_an[:, xi] = np.minimum(dist_an[:, xi], dist_an[:, xi + 1] + 1.0)
    dist_an = gaussian_blur_2d(np.minimum(dist_an, 24.0), 1.1)
    pinch_an_px = max(6.5, min(af_h, af_w) * 0.18)

    nx_a, ny_a = 16, 12
    us_a = np.linspace(0.0, 1.0, nx_a + 1)
    vs_a = np.linspace(0.0, 1.0, ny_a + 1)
    active_an = set()
    for iy in range(ny_a):
        for ix in range(nx_a):
            p0x, p1x = int(us_a[ix] * (af_w - 1)), min(af_w, int(us_a[ix + 1] * (af_w - 1)) + 2)
            p0y, p1y = int(vs_a[iy] * (af_h - 1)), min(af_h, int(vs_a[iy + 1] * (af_h - 1)) + 2)
            if anal_a_crop[p0y:p1y, p0x:p1x].max() > 0.16:
                active_an.add((ix, iy))

    # Measure actual 3D shark ventral belly Z vs art belly Z at the Anal station so the cutout seats at exact 1:1 exposed height!
    x_an_mid_m, z_an_belly_art = art_px_to_mesh_xz(412.0, float(np.polyval(belly_poly, 412.0)))
    belly_m_pts = [coords[i, 2] for i in torso_idxs if abs(coords[i, 0] - x_an_mid_m) < 0.035 * L_mesh]
    z_an_belly_m = float(np.percentile(belly_m_pts, 5)) if belly_m_pts else z_an_belly_art
    dz_anal_seat = z_an_belly_m - z_an_belly_art + 0.0025 * L_mesh

    tx0_a, ty0_a, tw_a, th_a = anal_tile
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    uv_bm = bm.loops.layers.uv.active
    dvert_lay = bm.verts.layers.deform.verify()
    vg_anal_idx = mesh_obj.vertex_groups["Anal"].index
    vg_body_idx = mesh_obj.vertex_groups["body_06"].index

    an_pair_cache = {}
    def get_anal_pair(ix: int, iy: int):
        key = (ix, iy)
        if key in an_pair_cache:
            return an_pair_cache[key]
        u = float(us_a[ix])
        v = float(vs_a[iy])
        px_a = ax0 + u * (ax1 - ax0)
        py_a = ay0 + v * (ay1 - ay0)
        xm, zm = art_px_to_mesh_xz(px_a, py_a)
        zm += dz_anal_seat
        uv_pt = (tx0_a + (0.03 + 0.94 * u) * tw_a, ty0_a + (0.03 + 0.94 * (1.0 - v)) * th_a)
        # Thick cartilaginous shark anal root + leading edge tapering cleanly to welded sharp trailing edge!
        t_tip = float(np.clip(v, 0.0, 1.0))
        lead_b = 1.0 + 0.30 * (u ** 1.2)
        ht = (0.0004 + (0.0036 - 0.0004) * ((1.0 - t_tip) ** 1.35)) * lead_b * L_mesh
        fu_i = int(np.clip(round(u * (af_w - 1)), 0, af_w - 1))
        fv_i = int(np.clip(round(v * (af_h - 1)), 0, af_h - 1))
        d_edge = float(dist_an[fv_i, fu_i])
        is_submerged_root = (v < 0.22) and (d_edge >= 3.5)
        pinch = 1.0 if is_submerged_root else float(smoothstep(3.5, pinch_an_px, d_edge))
        ht_eff = max(ht * pinch, 1.5e-5)

        vp = bm.verts.new((xm, +ht_eff, zm))
        vm = bm.verts.new((xm, -ht_eff, zm))
        w_an = float(np.clip(0.20 + 0.80 * t_tip, 0.0, 1.0))
        for bv in (vp, vm):
            bv[dvert_lay][vg_anal_idx] = w_an
            bv[dvert_lay][vg_body_idx] = 1.0 - w_an
        an_pair_cache[key] = (vp, vm, uv_pt)
        return vp, vm, uv_pt

    new_anal_face_count = 0
    def add_bm_tri(va, vb, vc, uva, uvb, uvc):
        nonlocal new_anal_face_count
        if va == vb or vb == vc or va == vc:
            return
        try:
            f = bm.faces.new((va, vb, vc))
            f.smooth = True
            f.loops[0][uv_bm].uv = uva
            f.loops[1][uv_bm].uv = uvb
            f.loops[2][uv_bm].uv = uvc
            new_anal_face_count += 1
        except ValueError:
            pass

    # Check orientation: as u increases (+X) and v increases (-Z), (c10 - c00) x (c01 - c00) = (+dx,0,0) x (0,0,-dz) = (0, +dx*dz, 0) (+Y!)
    for ix, iy in sorted(active_an):
        p00, m00, uv00 = get_anal_pair(ix, iy)
        p10, m10, uv10 = get_anal_pair(ix + 1, iy)
        p11, m11, uv11 = get_anal_pair(ix + 1, iy + 1)
        p01, m01, uv01 = get_anal_pair(ix, iy + 1)
        add_bm_tri(p00, p10, p11, uv00, uv10, uv11)
        add_bm_tri(p00, p11, p01, uv00, uv11, uv01)
        add_bm_tri(m00, m11, m10, uv00, uv11, uv10)
        add_bm_tri(m00, m01, m11, uv00, uv01, uv11)
        for nbr, (pa, pb, ma, mb, ua, ub) in [
            ((ix, iy - 1), (p00, p10, m00, m10, uv00, uv10)),
            ((ix + 1, iy), (p10, p11, m10, m11, uv10, uv11)),
            ((ix, iy + 1), (p11, p01, m11, m01, uv11, uv01)),
            ((ix - 1, iy), (p01, p00, m01, m00, uv01, uv00)),
        ]:
            if nbr not in active_an:
                add_bm_tri(pa, ma, mb, ua, ua, ub)
                add_bm_tri(pa, mb, pb, ua, ub, ub)

    orig_poly_count = len(mesh.polygons)

    # ---- ALSO EXTRACT PIXEL-EXACT NEAR-SIDE TRIANGULAR PELVIC FIN FROM art/side.png (EXCLUDING FAR-SIDE SHADOW TIP!) ----
    x_anc_p = np.r_[np.arange(475, 522), np.arange(652, 695)]
    pel_belly_poly = np.polyfit(x_anc_p, y_bot_sr[x_anc_p], deg=2)
    y_pel_belly = np.polyval(pel_belly_poly, xx_sr[0])[None, :]
    # Separate near-side bright white slightly-concave triangle from far-side grey shadow triangle at x < x_rear_cut!
    x_rear_cut = np.where(yy_sr <= 343, 550.5 + (yy_sr - 326.0) * (10.5 / 14.0), 545.0)
    pure_pel_mask = fg_sr & (xx_sr >= 550) & (xx_sr <= 642) & (yy_sr > y_pel_belly - 0.5) & (xx_sr >= x_rear_cut)
    root_pel_plug = fg_sr & (xx_sr >= 556) & (xx_sr <= 640) & (yy_sr >= y_pel_belly - 10.0) & (yy_sr <= y_pel_belly + 1.0)
    full_pel_mask = pure_pel_mask | root_pel_plug

    pys, pxs = np.where(full_pel_mask)
    px0_p, px1_p = max(0, int(pxs.min()) - 4), min(sr_w, int(pxs.max()) + 5)
    py0_p, py1_p = max(0, int(pys.min()) - 4), min(sr_h, int(pys.max()) + 5)
    pel_rgb_crop = side_ref_full[py0_p:py1_p, px0_p:px1_p].copy()
    pel_a_crop = full_pel_mask[py0_p:py1_p, px0_p:px1_p].astype(np.float32)
    # Clean any dark edge pixel on near-side white pelvic triangle so both surfaces are crisp shark white-slate!
    pel_rgb_crop = nearest_pad(pel_rgb_crop, (pel_a_crop > 0.5) & (pel_rgb_crop.mean(axis=2) > 0.45), iters=24)
    pel_a_blur = gaussian_blur_2d(pel_a_crop, 0.55)
    pel_a_crop = np.where(root_pel_plug[py0_p:py1_p, px0_p:px1_p], 1.0, np.clip((pel_a_blur - 0.15) / 0.70, 0.0, 1.0)).astype(np.float32)
    pel_rgba = np.dstack([pel_rgb_crop, pel_a_crop])

    pelvic_tile = (0.742, 0.082, 0.068, 0.145)  # guaranteed 100% empty UV slot between caudal & cornea!
    pf_h, pf_w = pel_rgba.shape[:2]
    inside_pl = pel_a_crop > 0.48
    dist_pl = np.where(inside_pl, 999.0, 0.0).astype(np.float32)
    for yi in range(1, pf_h):
        dist_pl[yi, :] = np.minimum(dist_pl[yi, :], dist_pl[yi - 1, :] + 1.0)
    for yi in range(pf_h - 2, -1, -1):
        dist_pl[yi, :] = np.minimum(dist_pl[yi, :], dist_pl[yi + 1, :] + 1.0)
    for xi in range(1, pf_w):
        dist_pl[:, xi] = np.minimum(dist_pl[:, xi], dist_pl[:, xi - 1] + 1.0)
    for xi in range(pf_w - 2, -1, -1):
        dist_pl[:, xi] = np.minimum(dist_pl[:, xi], dist_pl[:, xi + 1] + 1.0)
    dist_pl = gaussian_blur_2d(np.minimum(dist_pl, 28.0), 1.1)
    pinch_pl_px = max(7.0, min(pf_h, pf_w) * 0.18)

    nx_p, ny_p = 16, 14
    us_p = np.linspace(0.0, 1.0, nx_p + 1)
    vs_p = np.linspace(0.0, 1.0, ny_p + 1)
    active_pl = set()
    for iy in range(ny_p):
        for ix in range(nx_p):
            q0x, q1x = int(us_p[ix] * (pf_w - 1)), min(pf_w, int(us_p[ix + 1] * (pf_w - 1)) + 2)
            q0y, q1y = int(vs_p[iy] * (pf_h - 1)), min(pf_h, int(vs_p[iy + 1] * (pf_h - 1)) + 2)
            if pel_a_crop[q0y:q1y, q0x:q1x].max() > 0.16:
                active_pl.add((ix, iy))

    x_pel_mid_m, z_pel_belly_art = art_px_to_mesh_xz(600.0, float(np.polyval(pel_belly_poly, 600.0)))
    belly_pel_pts = [coords[i, 2] for i in torso_idxs if abs(coords[i, 0] - x_pel_mid_m) < 0.04 * L_mesh]
    hw_pel_pts = [abs(coords[i, 1]) for i in torso_idxs if abs(coords[i, 0] - x_pel_mid_m) < 0.04 * L_mesh and coords[i, 2] < mesh_mid_z - 0.02 * L_mesh]
    z_pel_belly_m = float(np.percentile(belly_pel_pts, 5)) if belly_pel_pts else z_pel_belly_art
    y_pel_root_base = float(np.percentile(hw_pel_pts, 55)) * 0.58 if hw_pel_pts else 0.026 * L_mesh
    dz_pel_seat = z_pel_belly_m - z_pel_belly_art + 0.0040 * L_mesh

    tx0_p, ty0_p, tw_p, th_p = pelvic_tile
    vg_pel_l = mesh_obj.vertex_groups["Pelvic_left"].index
    vg_pel_r = mesh_obj.vertex_groups["Pelvic_right"].index
    vg_body5 = mesh_obj.vertex_groups["body_05"].index
    ang_pel_rad = math.radians(22.0)

    anal_end_poly_count = orig_poly_count + new_anal_face_count
    for side_sgn, vg_p_idx in ((+1.0, vg_pel_l), (-1.0, vg_pel_r)):
        pl_cache = {}
        n_blade = Vector((0.0, side_sgn * math.cos(ang_pel_rad), math.sin(ang_pel_rad))).normalized()

        def get_pel_pair(ix: int, iy: int):
            key = (ix, iy)
            if key in pl_cache:
                return pl_cache[key]
            u = float(us_p[ix])
            v = float(vs_p[iy])
            px_a = px0_p + u * (px1_p - px0_p)
            py_a = py0_p + v * (py1_p - py0_p)
            xm, zm = art_px_to_mesh_xz(px_a, py_a)
            zm += dz_pel_seat
            dz_down = max(0.0, (z_pel_belly_m + 0.004 * L_mesh) - zm)
            ym = side_sgn * (y_pel_root_base + dz_down * math.tan(ang_pel_rad))
            ctr_p = Vector((xm, ym, zm))
            uv_pt = (tx0_p + (0.03 + 0.94 * u) * tw_p, ty0_p + (0.03 + 0.94 * (1.0 - v)) * th_p)

            t_tip = float(np.clip(v, 0.0, 1.0))
            lead_b = 1.0 + 0.32 * (u ** 1.2)
            ht = (0.0004 + (0.0038 - 0.0004) * ((1.0 - t_tip) ** 1.35)) * lead_b * L_mesh
            fu_i = int(np.clip(round(u * (pf_w - 1)), 0, pf_w - 1))
            fv_i = int(np.clip(round(v * (pf_h - 1)), 0, pf_h - 1))
            d_edge = float(dist_pl[fv_i, fu_i])
            is_submerged_root = (v < 0.20) and (d_edge >= 3.5)
            pinch = 1.0 if is_submerged_root else float(smoothstep(3.5, pinch_pl_px, d_edge))
            ht_eff = max(ht * pinch, 1.5e-5)

            vp = bm.verts.new(ctr_p + n_blade * ht_eff)
            vm = bm.verts.new(ctr_p - n_blade * ht_eff)
            w_pl = float(np.clip(0.20 + 0.80 * t_tip, 0.0, 1.0))
            for bv in (vp, vm):
                bv[dvert_lay][vg_p_idx] = w_pl
                bv[dvert_lay][vg_body5] = 1.0 - w_pl
            pl_cache[key] = (vp, vm, uv_pt)
            return vp, vm, uv_pt

        # Determine outward winding relative to n_blade!
        ix0_p, iy0_p = next(iter(active_pl))
        vp00, _, _ = get_pel_pair(ix0_p, iy0_p)
        vp10, _, _ = get_pel_pair(ix0_p + 1, iy0_p)
        vp01, _, _ = get_pel_pair(ix0_p, iy0_p + 1)
        flip_pl = ((vp10.co - vp00.co).cross(vp01.co - vp00.co)).dot(n_blade) < 0.0

        for ix, iy in sorted(active_pl):
            p00, m00, uv00 = get_pel_pair(ix, iy)
            p10, m10, uv10 = get_pel_pair(ix + 1, iy)
            p11, m11, uv11 = get_pel_pair(ix + 1, iy + 1)
            p01, m01, uv01 = get_pel_pair(ix, iy + 1)
            if not flip_pl:
                add_bm_tri(p00, p10, p11, uv00, uv10, uv11)
                add_bm_tri(p00, p11, p01, uv00, uv11, uv01)
                add_bm_tri(m00, m11, m10, uv00, uv11, uv10)
                add_bm_tri(m00, m01, m11, uv00, uv01, uv11)
            else:
                add_bm_tri(p00, p11, p10, uv00, uv11, uv10)
                add_bm_tri(p00, p01, p11, uv00, uv01, uv11)
                add_bm_tri(m00, m10, m11, uv00, uv10, uv11)
                add_bm_tri(m00, m11, m01, uv00, uv11, uv01)
            for nbr, (pa, pb, ma, mb, ua, ub) in [
                ((ix, iy - 1), (p00, p10, m00, m10, uv00, uv10)),
                ((ix + 1, iy), (p10, p11, m10, m11, uv10, uv11)),
                ((ix, iy + 1), (p11, p01, m11, m01, uv11, uv01)),
                ((ix - 1, iy), (p01, p00, m01, m00, uv01, uv00)),
            ]:
                if nbr not in active_pl:
                    if not flip_pl:
                        add_bm_tri(pa, ma, mb, ua, ua, ub)
                        add_bm_tri(pa, mb, pb, ua, ub, ub)
                    else:
                        add_bm_tri(pa, mb, ma, ua, ub, ua)
                        add_bm_tri(pa, pb, mb, ua, ub, ub)

    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    coords = np.array([tuple(v.co) for v in mesh.vertices], dtype=np.float64)

    # ---- FIX #1: ASSIGN DEDICATED NON-DEGENERATE UV PATCHES TO `oral` AND `tooth` FACES ----
    # Previously all `oral` faces were collapsed at pinprick (0.835, 0.038) and skipped by rasterization,
    # causing `nearest_pad` to flood the inside of the open mouth with `white_belly_col`!
    uv_layer = mesh.uv_layers.active.data
    # Classify every polygon using exact authored vertex tags from source-domains.json:
    # role: 0=body/head skin, 1=oral cavity, 2=caudal, 3=pectoral, 4=pelvic/anal, 5=dorsal1/2, 6=tooth, 7=cornea
    caud_vset = set(caud_idxs)
    pec_vset = set(
        tags.get("fin:Pectoral_left:root", []) + tags.get("fin:Pectoral_left:free", [])
        + tags.get("fin:Pectoral_right:root", []) + tags.get("fin:Pectoral_right:free", [])
    )
    pel_an_vset = set(
        tags.get("fin:Pelvic_left:root", []) + tags.get("fin:Pelvic_left:free", [])
        + tags.get("fin:Pelvic_right:root", []) + tags.get("fin:Pelvic_right:free", [])
    )
    old_anal_vset = set(tags.get("fin:Anal:root", []) + tags.get("fin:Anal:free", []))
    dors_vset = set(
        tags.get("fin:FirstDorsal:root", []) + tags.get("fin:FirstDorsal:free", [])
        + tags.get("fin:SecondDorsal:root", []) + tags.get("fin:SecondDorsal:free", [])
    )

    poly_role = np.zeros(len(mesh.polygons), dtype=np.int32)
    oral_uv_box = (0.812, 0.016, 0.846, 0.052)
    tooth_uv_box = (0.860, 0.016, 0.894, 0.052)

    for poly in mesh.polygons:
        if poly.index >= orig_poly_count:
            poly_role[poly.index] = 8  # new side.png cutout Anal fin (stamped directly into anal_tile!)
            continue
        vs = list(poly.vertices)
        loops = list(poly.loop_indices)
        nrm = poly.normal
        if all(vi in old_anal_vset for vi in vs) or all(vi in pel_an_vset for vi in vs):
            poly_role[poly.index] = 4  # tucked ventral weld collar -> pure creamy-white belly!
        elif all(vi in tooth_vset for vi in vs):
            poly_role[poly.index] = 6
            # Spread triangle cleanly across solid ivory tooth UV swatch
            quad_uvs = [(0.864, 0.020), (0.890, 0.020), (0.890, 0.048), (0.864, 0.048)]
            for k_l, li in enumerate(loops):
                uv_layer[li].uv = quad_uvs[k_l % 4]
        elif any(vi in oral_vset for vi in vs):
            poly_role[poly.index] = 1
            # Spread triangle cleanly across solid dark crimson-slate oral UV swatch (catches roof, floor & inner lip border!)
            quad_uvs = [(0.816, 0.020), (0.842, 0.020), (0.842, 0.048), (0.816, 0.048)]
            for k_l, li in enumerate(loops):
                uv_layer[li].uv = quad_uvs[k_l % 4]
        elif all(vi in cornea_vset for vi in vs):
            poly_role[poly.index] = 7
        elif any(vi in pel_an_vset for vi in vs) and (
            all(vi in pel_an_vset for vi in vs) or poly.center.z < mesh_mid_z - 0.032 * L_mesh
        ):
            poly_role[poly.index] = 4
        elif any(vi in pec_vset for vi in vs) and (
            all(vi in pec_vset for vi in vs) or nrm.z > 0.12 or abs(poly.center.y) > 0.088 * L_mesh
        ):
            poly_role[poly.index] = 3
        elif all(vi in dors_vset for vi in vs):
            poly_role[poly.index] = 5
        elif all(vi in caud_vset for vi in vs):
            poly_role[poly.index] = 2
        else:
            poly_role[poly.index] = 0

    # ---- RE-BAKE SPOTLESS 2048x2048 SHARK PBR ALBEDO + NORMAL + ORM ----
    W, H = 2048, 2048
    bare_img = load_image_rgba(donors_dir / "clean_finless_side_padded.png")[:, :, :3]
    # Completely erase the 2D painted eye on bare_img via smooth horizontal row-bridging across r * 1.85
    # (previous nearest_pad iters=28 stopped 8px short of the 36px circle center, leaving a second dark eye ahead of cornea!)
    eye_m = meta["eye"]
    bh_s, bw_s = bare_img.shape[:2]
    by_g, bx_g = np.mgrid[:bh_s, :bw_s]
    er_wipe = float(eye_m["r"]) * 1.85
    eye_2d_mask = np.hypot(bx_g - float(eye_m["cx"]), by_g - float(eye_m["cy"])) <= er_wipe
    for yr in np.where(eye_2d_mask.any(axis=1))[0]:
        xs_m = np.where(eye_2d_mask[yr])[0]
        xl = max(0, int(xs_m[0]) - 3)
        xr = min(bw_s - 1, int(xs_m[-1]) + 3)
        c_left = bare_img[yr, max(0, xl - 3):xl + 1].mean(axis=0)
        c_right = bare_img[yr, xr:min(bw_s, xr + 4)].mean(axis=0)
        t_row = np.linspace(0.0, 1.0, len(xs_m), dtype=np.float32)[:, None]
        bare_img[yr, xs_m] = c_left[None, :] * (1.0 - t_row) + c_right[None, :] * t_row

    dorsal_strip_path = donors_dir / "clean_dorsal_top_strip.png"
    dorsal_strip = load_image_rgba(dorsal_strip_path)[:, :, :3] if dorsal_strip_path.exists() else None

    mx_b = int(0.5 * (bx0 + bx1))
    yt_m = int(np.interp(mx_b, body_top_pts[:, 0], body_top_pts[:, 1]))
    yb_m = int(np.interp(mx_b, body_bot_pts[:, 0], body_bot_pts[:, 1]))
    slate_dorsal_col = np.median(bare_img[yt_m + 18:yt_m + 52, mx_b - 60:mx_b + 60].reshape(-1, 3), axis=0)
    white_belly_col = np.median(bare_img[yb_m - 36:yb_m - 10, mx_b - 60:mx_b + 60].reshape(-1, 3), axis=0)
    dark_tip_col = np.array([0.14, 0.16, 0.19], dtype=np.float32)
    oral_crimson_col = np.array([0.21, 0.082, 0.092], dtype=np.float32)
    tooth_ivory_col = np.array([0.90, 0.88, 0.82], dtype=np.float32)

    if dorsal_strip is not None:
        d_med = np.median(dorsal_strip[64:192, 200:800].reshape(-1, 3), axis=0)
        dorsal_strip = np.clip(dorsal_strip * (slate_dorsal_col / np.maximum(d_med, 1e-4))[None, None, :], 0.0, 1.0)
        for c_i in range(3):
            dorsal_strip[:, :, c_i] = gaussian_blur_2d(dorsal_strip[:, :, c_i], 2.2)

    ex_chk, ez_chk = art_px_to_mesh_xz(float(eye_m["cx"]), float(eye_m["cy"]))
    er_chk = float(eye_m["r"]) * scale_m

    def eval_tail_peduncle_field(p3: np.ndarray) -> np.ndarray:
        """Pure (X, Z)-only Great White peduncle-to-caudal color field (100% immune to mirrored UV islands & bx0 padding smears!)."""
        tex_px = np.clip(mx_b + ((p3[:, 0] - x_min) / (0.28 * L_mesh) - 0.5) * 80.0, mx_b - 55.0, mx_b + 55.0)
        tex_py = np.clip(yt_m + 20.0 + np.abs(p3[:, 2] - mesh_mid_z) / (0.18 * L_mesh) * 12.0, yt_m + 16.0, yt_m + 34.0)
        base_slate = sample_bilinear(bare_img, tex_px, tex_py) * 0.96
        lobe_r = np.hypot((p3[:, 0] - (x_min + 0.14 * L_mesh)) / (0.14 * L_mesh), (p3[:, 2] - mesh_mid_z) / (0.15 * L_mesh))
        t_tip = smoothstep(0.62, 1.18, lobe_r) * (1.0 - smoothstep(x_c_root - 0.02 * L_mesh, x_c_root + 0.04 * L_mesh, p3[:, 0]))
        col = base_slate * (1.0 - 0.22 * t_tip[:, None]) + dark_tip_col[None, :] * (0.22 * t_tip[:, None])
        # Continuous ventral white line matching Great White peduncle underside & tapering cleanly onto lower caudal base!
        z_line = mesh_mid_z - 0.010 * L_mesh - 0.012 * L_mesh * (1.0 - smoothstep(x_min + 0.10 * L_mesh, x_min + 0.26 * L_mesh, p3[:, 0]))
        w_belly = (
            smoothstep(z_line + 0.006 * L_mesh, z_line - 0.012 * L_mesh, p3[:, 2])
            * smoothstep(x_min + 0.085 * L_mesh, x_min + 0.155 * L_mesh, p3[:, 0])
            * (1.0 - smoothstep(mesh_mid_z - 0.068 * L_mesh, mesh_mid_z - 0.105 * L_mesh, p3[:, 2]))
        )[:, None]
        return col * (1.0 - 0.88 * w_belly) + white_belly_col[None, :] * (0.88 * w_belly)

    def eval_body_skin_color(p3: np.ndarray, n3: np.ndarray) -> np.ndarray:
        """Continuous 3D shark skin color field that transitions seamlessly into `eval_tail_peduncle_field` BEFORE the caudal root!"""
        s_px, s_py = mesh_xz_to_art_px(p3[:, 0], p3[:, 2])
        s_px = np.maximum(s_px, bx0 + 36.0)
        yt_l = np.interp(s_px, body_top_pts[:, 0], body_top_pts[:, 1])
        yb_l = np.interp(s_px, body_bot_pts[:, 0], body_bot_pts[:, 1])
        s_py_c = np.clip(s_py, yt_l + 4.5, yb_l - 4.5)
        col = sample_bilinear(bare_img, s_px, s_py_c)
        if dorsal_strip is not None:
            dh_s, dw_s = dorsal_strip.shape[:2]
            x_body_start = x_min + (bx0 - sx0) * scale_m
            u_top_s = np.clip((p3[:, 0] - x_body_start) / max(0.1, x_max - x_body_start), 0.0, 1.0) * (dw_s - 1.0)
            v_top_s = np.clip(0.5 + p3[:, 1] / (0.18 * L_mesh), 0.02, 0.98) * (dh_s - 1.0)
            dorsal_col = sample_bilinear(dorsal_strip, u_top_s, v_top_s)
            not_eye_top = smoothstep(1.25, 1.75, np.hypot((p3[:, 0] - ex_chk) / max(er_chk, 1e-4), (p3[:, 2] - ez_chk) / max(er_chk, 1e-4)))
            top_w_b = (smoothstep(0.24, 0.66, n3[:, 2]) * not_eye_top)[:, None]
            col = col * (1.0 - top_w_b) + dorsal_col * top_w_b
        in_mouth_zone = (p3[:, 0] > x_min + 0.80 * L_mesh) & (p3[:, 2] > mesh_mid_z - 0.046 * L_mesh) & (p3[:, 2] < mesh_mid_z - 0.006 * L_mesh) & (np.abs(p3[:, 1]) < 0.048 * L_mesh)
        under_w = (smoothstep(0.38, 0.78, -n3[:, 2]) * (~in_mouth_zone).astype(np.float32))[:, None]
        col = col * (1.0 - 0.72 * under_w) + white_belly_col[None, :] * (0.72 * under_w)
        # Smoothly converge onto `eval_tail_peduncle_field(p3)` across the rear peduncle BEFORE reaching x_c_root!
        t_ped = smoothstep(x_c_root + 0.095 * L_mesh, x_c_root + 0.012 * L_mesh, p3[:, 0])[:, None]
        ped_clean = eval_tail_peduncle_field(p3)
        return col * (1.0 - t_ped) + ped_clean * t_ped

    albedo = np.zeros((H, W, 4), dtype=np.float32)
    pos_map = np.zeros((H, W, 3), dtype=np.float32)
    nrm_geo_map = np.zeros((H, W, 3), dtype=np.float32)
    role_map = np.zeros((H, W), dtype=np.int32)
    valid_map = np.zeros((H, W), dtype=bool)

    pec_idxs = list(pec_vset)
    pec_y_max = float(np.max(np.abs(coords[pec_idxs, 1]))) if pec_idxs else 0.20 * L_mesh

    for poly in mesh.polygons:
        all_loops = list(poly.loop_indices)
        if len(all_loops) < 3:
            continue
        role = int(poly_role[poly.index])
        if role == 8:
            continue  # stamped directly from anal_rgba cutout below!
        for ti in range(1, len(all_loops) - 1):
            loops = [all_loops[0], all_loops[ti], all_loops[ti + 1]]
            tri_uv = np.array([[uv_layer[l].uv.x, 1.0 - uv_layer[l].uv.y] for l in loops], dtype=np.float32)
            tri_xyz = np.array([tuple(mesh.vertices[mesh.loops[l].vertex_index].co) for l in loops], dtype=np.float64)
            tri_nrm = np.array([tuple(mesh.vertices[mesh.loops[l].vertex_index].normal) for l in loops], dtype=np.float64)

            xy = tri_uv * np.array([W, H], dtype=np.float32) - 0.5
            lo = np.maximum(0, np.floor(xy.min(axis=0)).astype(np.int32))
            hi = np.minimum([W - 1, H - 1], np.ceil(xy.max(axis=0)).astype(np.int32))
            if hi[0] < lo[0] or hi[1] < lo[1]:
                continue
            yy, xx = np.mgrid[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]
            mat = (xy[1:] - xy[0]).T
            if abs(np.linalg.det(mat)) < 1e-8:
                continue
            inv_mat = np.linalg.inv(mat).T
            bc = (np.stack((xx, yy), axis=-1) - xy[0]) @ inv_mat
            b0 = 1.0 - bc[:, :, 0] - bc[:, :, 1]
            valid = (b0 >= -1e-4) & (bc[:, :, 0] >= -1e-4) & (bc[:, :, 1] >= -1e-4)
            if not np.any(valid):
                continue
            vy, vx = yy[valid], xx[valid]
            weights = np.clip(np.stack((b0[valid], bc[:, :, 0][valid], bc[:, :, 1][valid]), axis=-1), 0.0, 1.0).astype(np.float64)
            p3 = (weights @ tri_xyz).astype(np.float32)
            n3 = (weights @ tri_nrm).astype(np.float32)
            n3 /= np.maximum(np.linalg.norm(n3, axis=1, keepdims=True), 1e-8)

            pos_map[vy, vx] = p3
            nrm_geo_map[vy, vx] = n3
            role_map[vy, vx] = role + 1
            valid_map[vy, vx] = True

            if role == 1:
                albedo[vy, vx, :3] = oral_crimson_col
            elif role == 6:
                albedo[vy, vx, :3] = tooth_ivory_col
            elif role == 7:
                # Cornea: sample crisp dark glossy shark eye directly from original packed ArtAtlas (or deep obsidian iris)!
                if orig_alb_rgba is not None:
                    oh, ow = orig_alb_rgba.shape[:2]
                    ox = (vx.astype(np.float32) + 0.5) / W * (ow - 1.0)
                    oy = (vy.astype(np.float32) + 0.5) / H * (oh - 1.0)
                    albedo[vy, vx, :3] = sample_bilinear(orig_alb_rgba[:, :, :3], ox, oy)
                else:
                    albedo[vy, vx, :3] = np.array([0.05, 0.055, 0.065], dtype=np.float32)
            elif role == 0:
                albedo[vy, vx, :3] = eval_body_skin_color(p3, n3)
            elif role == 2:
                # 100.0% continuous with rear peduncle (`t_ped == 1.0` at `x_c_root`) and immune to UV mirroring!
                albedo[vy, vx, :3] = eval_tail_peduncle_field(p3)
            elif role == 5:
                tex_px = np.clip(mx_b + ((p3[:, 0] - mid_x_m) / (0.30 * L_mesh)) * 55.0, mx_b - 55.0, mx_b + 55.0)
                tex_py = np.clip(yt_m + 16.0 + np.clip((p3[:, 2] - mesh_mid_z) / (0.20 * L_mesh), 0.0, 1.0) * 16.0, yt_m + 14.0, yt_m + 34.0)
                albedo[vy, vx, :3] = sample_bilinear(bare_img, tex_px, tex_py) * 0.95
            elif role == 3:
                # Pectoral top & bottom share mirrored UV island in fish.blend -> use pure (X, |Y|) slate + dark tip (ZERO UV overwrite bands!)
                tex_px = np.clip(mx_b + ((p3[:, 0] - mid_x_m) / (0.25 * L_mesh)) * 50.0, mx_b - 55.0, mx_b + 55.0)
                tex_py = np.clip(yt_m + 16.0 + np.clip(np.abs(p3[:, 1]) / max(pec_y_max, 1e-4), 0.0, 1.0) * 16.0, yt_m + 14.0, yt_m + 34.0)
                top_col = sample_bilinear(bare_img, tex_px, tex_py) * 0.95
                tip_t = smoothstep(0.65 * pec_y_max, 0.98 * pec_y_max, np.abs(p3[:, 1]))[:, None]
                albedo[vy, vx, :3] = top_col * (1.0 - 0.34 * tip_t) + dark_tip_col[None, :] * (0.34 * tip_t)
            else:
                # Pelvic & Anal also share mirrored UVs -> shade smoothly by vertical height Z (pure creamy white fin with subtle slate base!)
                base_w = smoothstep(mesh_mid_z - 0.068 * L_mesh, mesh_mid_z - 0.032 * L_mesh, p3[:, 2])[:, None]
                albedo[vy, vx, :3] = white_belly_col[None, :] * (1.0 - 0.30 * base_w) + slate_dorsal_col[None, :] * (0.30 * base_w)
            albedo[vy, vx, 3] = 1.0

    # Stamp guaranteed solid 70x70 pixel UV blocks for oral & tooth swatches so zero bleed/pad can ever turn them white!
    ou_x0, ou_x1 = int(oral_uv_box[0] * W), int(oral_uv_box[2] * W)
    ou_y0, ou_y1 = int((1.0 - oral_uv_box[3]) * H), int((1.0 - oral_uv_box[1]) * H)
    albedo[ou_y0:ou_y1, ou_x0:ou_x1, :3] = oral_crimson_col
    albedo[ou_y0:ou_y1, ou_x0:ou_x1, 3] = 1.0
    role_map[ou_y0:ou_y1, ou_x0:ou_x1] = 2
    valid_map[ou_y0:ou_y1, ou_x0:ou_x1] = True

    tu_x0, tu_x1 = int(tooth_uv_box[0] * W), int(tooth_uv_box[2] * W)
    tu_y0, tu_y1 = int((1.0 - tooth_uv_box[3]) * H), int((1.0 - tooth_uv_box[1]) * H)
    albedo[tu_y0:tu_y1, tu_x0:tu_x1, :3] = tooth_ivory_col
    albedo[tu_y0:tu_y1, tu_x0:tu_x1, 3] = 1.0
    role_map[tu_y0:tu_y1, tu_x0:tu_x1] = 7
    valid_map[tu_y0:tu_y1, tu_x0:tu_x1] = True

    albedo[:, :, :3] = nearest_pad(albedo[:, :, :3], valid_map, iters=32)
    albedo[:, :, 3] = 1.0

    # Stamp 100% pixel-exact art/side.png Anal fin RGBA cutout into `anal_tile`!
    apx0 = int(round((tx0_a + 0.03 * tw_a) * W))
    apx1 = int(round((tx0_a + 0.97 * tw_a) * W))
    apy0 = int(round((1.0 - (ty0_a + 0.97 * th_a)) * H))
    apy1 = int(round((1.0 - (ty0_a + 0.03 * th_a)) * H))
    afy_g, afx_g = np.mgrid[apy0:apy1, apx0:apx1]
    asu = (afx_g - apx0 + 0.5) / max(1, apx1 - apx0) * (af_w - 1)
    asv = (afy_g - apy0 + 0.5) / max(1, apy1 - apy0) * (af_h - 1)
    an_sampled = sample_bilinear(anal_rgba, asu, asv)
    # Verify zero overlap with any body/caudal/cornea UV island before stamping alpha=0 border!
    bpx0, bpx1 = int(round(tx0_a * W)), int(round((tx0_a + tw_a) * W))
    bpy0, bpy1 = int(round((1.0 - (ty0_a + th_a)) * H)), int(round((1.0 - ty0_a) * H))
    assert not np.any(valid_map[bpy0:bpy1, bpx0:bpx1]), "anal_tile overlaps existing shark UV island!"
    albedo[bpy0:bpy1, bpx0:bpx1, :3] = an_sampled[0, 0, :3]
    albedo[bpy0:bpy1, bpx0:bpx1, 3] = 0.0
    albedo[apy0:apy1, apx0:apx1] = an_sampled
    role_map[apy0:apy1, apx0:apx1] = np.where(an_sampled[:, :, 3] > 0.25, 5, role_map[apy0:apy1, apx0:apx1])

    # Stamp 100% pixel-exact near-side triangular Pelvic fin RGBA cutout into `pelvic_tile`!
    ppx0 = int(round((tx0_p + 0.03 * tw_p) * W))
    ppx1 = int(round((tx0_p + 0.97 * tw_p) * W))
    ppy0 = int(round((1.0 - (ty0_p + 0.97 * th_p)) * H))
    ppy1 = int(round((1.0 - (ty0_p + 0.03 * th_p)) * H))
    pfy_g, pfx_g = np.mgrid[ppy0:ppy1, ppx0:ppx1]
    psu = (pfx_g - ppx0 + 0.5) / max(1, ppx1 - ppx0) * (pf_w - 1)
    psv = (pfy_g - ppy0 + 0.5) / max(1, ppy1 - ppy0) * (pf_h - 1)
    pel_sampled = sample_bilinear(pel_rgba, psu, psv)
    pbpx0, pbpx1 = int(round(tx0_p * W)), int(round((tx0_p + tw_p) * W))
    pbpy0, pbpy1 = int(round((1.0 - (ty0_p + th_p)) * H)), int(round((1.0 - ty0_p) * H))
    assert not np.any(valid_map[pbpy0:pbpy1, pbpx0:pbpx1]), "pelvic_tile overlaps existing shark UV island!"
    albedo[pbpy0:pbpy1, pbpx0:pbpx1, :3] = pel_sampled[0, 0, :3]
    albedo[pbpy0:pbpy1, pbpx0:pbpx1, 3] = 0.0
    albedo[ppy0:ppy1, ppx0:ppx1] = pel_sampled
    role_map[ppy0:ppy1, ppx0:ppx1] = np.where(pel_sampled[:, :, 3] > 0.25, 5, role_map[ppy0:ppy1, ppx0:ppx1])

    # ---- CRISP 2048x2048 SHARK NORMAL + ORM (VELVETY DERMAL DENTICLES + 5 GILL SLITS + 3D EYE SOCKET RIM!) ----
    pos_pad = nearest_pad(pos_map, valid_map, iters=12)
    X, Y, Z = pos_pad[:, :, 0], pos_pad[:, :, 1], pos_pad[:, :, 2]
    is_body = (role_map == 1)
    is_oral = (role_map == 2)
    is_fin = np.isin(role_map, [3, 4, 5, 6])
    is_tooth = (role_map == 7)
    is_cornea = (role_map == 8)

    L = albedo[:, :, 0] * 0.213 + albedo[:, :, 1] * 0.715 + albedo[:, :, 2] * 0.072
    L_blur = gaussian_blur_2d(L, 2.5)
    micro = np.clip(L - L_blur, -0.18, 0.18)

    u_d = (X - x_min) / L_mesh * 260.0
    v_d = (Z - mesh_mid_z) / L_mesh * 260.0
    denticles = (np.sin(u_d) * np.sin(v_d) * 0.5 + 0.5) * 0.022 * is_body.astype(np.float32)

    gill_x0 = x_min + 0.675 * L_mesh
    gill_spacing = 0.0155 * L_mesh
    gill_z_mask = smoothstep(mesh_mid_z - 0.085 * L_mesh, mesh_mid_z - 0.045 * L_mesh, Z) * (1.0 - smoothstep(mesh_mid_z + 0.015 * L_mesh, mesh_mid_z + 0.055 * L_mesh, Z))
    gill_side_mask = smoothstep(0.035 * L_mesh, 0.055 * L_mesh, np.abs(Y))
    gills = np.zeros_like(X)
    for gi in range(5):
        gx_i = gill_x0 + gi * gill_spacing + 0.008 * L_mesh * ((Z - mesh_mid_z) / (0.06 * L_mesh)) ** 2
        dg = (X - gx_i) / L_mesh
        gills += is_body.astype(np.float32) * gill_z_mask * gill_side_mask * (
            -0.135 * np.exp(-((dg) / 0.0026) ** 2)
            + 0.055 * np.exp(-((dg - 0.0038) / 0.0030) ** 2)
        )

    # Crisp 3D orbital eyelid fold locked to ACTUAL 3D shark eye socket centers `eye_sockets_3d`!
    orb_rim = np.zeros_like(X)
    for c_e3, r_s3, _ in eye_sockets_3d:
        d_e3 = np.sqrt((X - c_e3[0]) ** 2 + (Y - c_e3[1]) ** 2 + (Z - c_e3[2]) ** 2) / max(r_s3, 1e-4)
        orb_rim += is_body.astype(np.float32) * (
            -0.105 * np.exp(-((d_e3 - 1.04) / 0.12) ** 2)
            + 0.085 * np.exp(-((d_e3 - 1.24) / 0.18) ** 2)
        )

    nrm_pad = nearest_pad(nrm_geo_map, valid_map, iters=12)
    lat_micro_w = 1.0 - 0.80 * smoothstep(0.32, 0.72, np.abs(nrm_pad[:, :, 2]))
    height = denticles + 0.35 * micro * lat_micro_w * is_body.astype(np.float32) + gills + orb_rim + 0.16 * micro * is_fin.astype(np.float32)

    dy_h, dx_h = np.gradient(height)
    seam = np.zeros((H, W), dtype=bool)
    for ax in (0, 1):
        seam |= (np.linalg.norm(pos_pad - np.roll(pos_pad, 1, axis=ax), axis=2) > 0.025 * L_mesh)
        seam |= (role_map != np.roll(role_map, 1, axis=ax))
    guard = (1.0 - smoothstep(0.02, 0.25, gaussian_blur_2d(seam.astype(np.float32), 1.8))) * (~seam).astype(np.float32)

    slope = 13.5 * guard
    n_vec = np.dstack((-dx_h * slope, -dy_h * slope, np.ones((H, W), dtype=np.float32)))
    n_vec[is_oral | is_tooth | is_cornea] = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    n_vec /= np.maximum(np.linalg.norm(n_vec, axis=2, keepdims=True), 1e-8)
    nrm_out = np.clip(n_vec * 0.5 + 0.5, 0.0, 1.0)

    ao = np.clip(1.0 - 0.18 * np.abs(height) - 0.18 * np.clip(-gills * 6.0, 0.0, 1.0) - 0.15 * np.clip(-orb_rim * 5.0, 0.0, 1.0), 0.70, 1.0)
    rough = np.clip(0.46 - 0.10 * micro, 0.34, 0.68)
    rough = np.where(is_oral, 0.82, rough)
    rough = np.where(is_tooth, 0.28, rough)
    rough = np.where(is_cornea, 0.12, rough)
    metal = np.where(is_body | is_fin, 0.04, 0.0)
    orm = np.stack((ao, rough, metal), axis=2)

    def replace_or_new_img(name: str, arr_topdown: np.ndarray, is_srgb: bool):
        h_o, w_o = arr_topdown.shape[:2]
        rgba = np.concatenate([arr_topdown, np.ones((h_o, w_o, 1), dtype=np.float32)], axis=2) if arr_topdown.shape[2] == 3 else arr_topdown
        if name in bpy.data.images:
            bpy.data.images.remove(bpy.data.images[name])
        img = bpy.data.images.new(name, width=w_o, height=h_o, alpha=(arr_topdown.shape[2] == 4))
        img.colorspace_settings.name = "sRGB" if is_srgb else "Non-Color"
        img.pixels.foreach_set(np.ascontiguousarray(rgba[::-1], dtype=np.float32).ravel())
        img.filepath_raw = str(donors_dir / f"{name}.png")
        img.file_format = "PNG"
        img.save()
        img.pack()
        return img

    img_alb = replace_or_new_img("GreatWhiteShark_Hybrid_Albedo", np.clip(albedo, 0.0, 1.0), True)
    img_nrm = replace_or_new_img("GreatWhiteShark_Hybrid_Normal", nrm_out, False)
    img_orm = replace_or_new_img("GreatWhiteShark_Hybrid_ORM", np.clip(orm, 0.0, 1.0), False)

    mat = mesh.materials[0] if mesh.materials else bpy.data.materials.new("GreatWhiteShark_PBR")
    mat.name = "GreatWhiteShark_PBR"
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    nt.nodes.clear()

    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    math_gt = nt.nodes.new("ShaderNodeMath")
    math_gt.operation = "GREATER_THAN"
    math_gt.inputs[1].default_value = 0.5
    nt.links.new(tex_alb.outputs["Alpha"], math_gt.inputs[0])
    nt.links.new(math_gt.outputs["Value"], bsdf.inputs["Alpha"])

    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.image = img_nrm
    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.inputs["Strength"].default_value = 1.0
    nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = img_orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    gltf_out = nt.nodes.new("ShaderNodeGroup")
    ao_tree = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    ao_tree.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gltf_out.node_tree = ao_tree
    nt.links.new(sep.outputs["Red"], gltf_out.inputs["Occlusion"])

    for im in list(bpy.data.images):
        if im.users == 0:
            bpy.data.images.remove(im)

    exp_cfg = dict(
        export_format="GLB",
        use_selection=False,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_skins=True,
        export_all_influences=False,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_nla_strips=False,
        export_yup=True,
        export_optimize_animation_keep_anim_armature=False,
        export_optimize_animation_keep_anim_object=False,
    )
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.scene["glTF2ExportSettings"] = exp_cfg
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    mesh_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.gltf(filepath=str(out_glb), **exp_cfg)

    print("SHARK_HYBRID_OK", json.dumps({
        "triangles": len(mesh.polygons),
        "vertices": len(mesh.vertices),
        "bones": len(arm_obj.data.bones),
        "actions": [a.name for a in bpy.data.actions],
        "glb_bytes": out_glb.stat().st_size,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
