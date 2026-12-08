#!/usr/bin/env python3
"""SOP v3.7 Dual-Track Dedicated Refurbisher for Batch F5 (4 Sharks + Whale Shark + Loggerhead + Skye Manta).

Strictly honors SOP v3.7 Section 1 #2 & Section 10:
  - ZERO bony-fish opercula, ZERO bony-fish scales, ZERO bony-fish lip domes, ZERO thin-fin MASK alpha!
  - Preserves exact accepted 3D silhouettes, thick fleshy fins, OPAQUE materials, bones, weights, Swim/FilterFeed/SlowCruise,
    AND whale_shark's 4 accepted suction-feeding shape keys (Edit-Mode bmesh sealing!).
  - Fixes ONLY audited SOP v3.7 gaps:
      1. Watertight manifold sealing -> open_edges == 0 (10-micron boundary weld + recessed internal eye/nostril caps).
      2. Species-authentic 2x-supersampled OpenGL Normal + matte cartilaginous/reptilian ORM:
         - 4 Sharks: image-driven 0px-aligned 5-gill-slit soft groove + matte dermal-denticle micro-grain + countershading suppression.
         - Whale Shark: bright white spot/stripe suppression + soft 5-gill-slit groove + matte dermal-denticle micro-grain.
         - Loggerhead Sea Turtle: sculptural carapace/plastron scute plate seams + armored flipper & head keratin scales.
         - Skye Manta Ray: black/white dorsal patch suppression + ventral 5-pair gill slits + velvety elasmobranch micro-grain.
      3. Adds standardized JawClosed / JawWide / JawOpen (dot >= 0.9999, downward +Y local rotation) to the 4 sharks.
      4. Deterministic Blender 5 cold-export SHA-256 EXACT_MATCH verification.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import deque
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fish_pbr_relief_core as core

ROOT = Path("/Users/czl/projects/game-ai-foundry")
SRC_BASE = ROOT / "projects/fishing-2d/assets/source/fish"
OUT_BASE = ROOT / "work/rework-80-20261130"

F5_CFG: dict[str, dict] = {
    "blacktip_reef_shark": {
        "kind": "shark", "budget": 8000, "jaw_deg": 26.0, "jaw_upper_deg": -5.0,
        "rough": 0.66, "metal": 0.0, "denticle_amp": 0.006, "nrm_strength": 2.35,
        "gill_x_frac": (0.14, 0.36), "heal_dorsal_albedo": True,
    },
    "great_hammerhead": {
        "kind": "shark", "budget": 10000, "jaw_deg": 28.0, "jaw_upper_deg": -5.0,
        "rough": 0.68, "metal": 0.0, "denticle_amp": 0.006, "nrm_strength": 2.35,
        "gill_x_frac": (0.11, 0.33),
    },
    "scalloped_hammerhead": {
        "kind": "shark", "budget": 8000, "jaw_deg": 26.0, "jaw_upper_deg": -5.0,
        "rough": 0.68, "metal": 0.0, "denticle_amp": 0.006, "nrm_strength": 2.45,
        "gill_x_frac": (0.11, 0.33),
    },
    "smooth_hammerhead": {
        "kind": "shark", "budget": 8000, "jaw_deg": 26.0, "jaw_upper_deg": -5.0,
        "rough": 0.68, "metal": 0.0, "denticle_amp": 0.006, "nrm_strength": 2.40,
        "gill_x_frac": (0.11, 0.33),
    },
    "whale_shark": {
        "kind": "whale_shark", "budget": 15000, "jaw_deg": 0.0,
        "rough": 0.70, "metal": 0.0, "denticle_amp": 0.032, "nrm_strength": 2.10,
    },
    "loggerhead": {
        "kind": "turtle", "budget": 10000, "jaw_deg": 24.0,
        "rough": 0.64, "metal": 0.0, "denticle_amp": 0.0, "nrm_strength": 2.35,
    },
    "skye_manta": {
        "kind": "manta", "budget": 10000, "jaw_deg": 0.0,
        "rough": 0.65, "metal": 0.0, "denticle_amp": 0.026, "nrm_strength": 2.20,
    },
}


def seal_watertight_preserve_skeys(mesh_obj) -> dict:
    """Seal open edges -> 0 using Edit-Mode bmesh when shape keys exist (preserves whale_shark suction keys 100%!)."""
    me = mesh_obj.data
    has_skeys = bool(me.shape_keys and len(me.shape_keys.key_blocks) > 1)

    if has_skeys:
        bpy.ops.object.select_all(action="DESELECT")
        mesh_obj.select_set(True)
        bpy.context.view_layer.objects.active = mesh_obj
        bpy.ops.object.mode_set(mode="EDIT")
        bm = bmesh.from_edit_mesh(me)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
    else:
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

    uv_lay = bm.loops.layers.uv.active
    def_lay = bm.verts.layers.deform.active
    open_before = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    xs_all = [v.co.x for v in bm.verts]
    L_mesh = max(0.1, max(xs_all) - min(xs_all))

    # 1) Weld coincident split-normal boundary vertices at 10 microns (safe only when no shape keys!)
    if not has_skeys:
        open_vs = list({v for e in bm.edges if len(e.link_faces) == 1 for v in e.verts})
        if open_vs:
            bmesh.ops.remove_doubles(bm, verts=open_vs, dist=1e-5)
            bm.verts.ensure_lookup_table()
            bm.edges.ensure_lookup_table()
            bm.faces.ensure_lookup_table()

    # 2) Seal any remaining small open boundary loops (e.g. eye/nostril back rims) with recessed manifold centroid fans
    for _ in range(3):
        open_e = [e for e in bm.edges if len(e.link_faces) == 1]
        if not open_e:
            break
        e_adj: dict[int, list[bmesh.types.BMEdge]] = {}
        for e in open_e:
            e_adj.setdefault(e.verts[0].index, []).append(e)
            e_adj.setdefault(e.verts[1].index, []).append(e)
        vis_e = set()
        new_faces = []
        for e0 in open_e:
            if e0.index in vis_e:
                continue
            st = [e0]
            loop_es = []
            while st:
                ce = st.pop()
                if ce.index in vis_e:
                    continue
                vis_e.add(ce.index)
                loop_es.append(ce)
                for v in ce.verts:
                    for ne in e_adj.get(v.index, []):
                        if ne.index not in vis_e:
                            st.append(ne)
            lvs = list({v for e in loop_es for v in e.verts})
            ctr = sum((v.co for v in lvs), Vector((0, 0, 0))) / max(1, len(lvs))
            if abs(ctr.y) > 0.015 * L_mesh:
                ctr.y -= (1.0 if ctr.y > 0.0 else -1.0) * (0.0025 * L_mesh)
            cv = bm.verts.new(ctr)
            if has_skeys:
                inv_n_sk = 1.0 / max(1, len(lvs))
                for sk_lay in bm.verts.layers.shape.values():
                    sk_ctr = sum((rv[sk_lay] for rv in lvs), Vector((0.0, 0.0, 0.0))) * inv_n_sk
                    if abs(sk_ctr.y) > 0.015 * L_mesh:
                        sk_ctr.y -= (1.0 if sk_ctr.y > 0.0 else -1.0) * (0.0025 * L_mesh)
                    cv[sk_lay] = sk_ctr
            if def_lay is not None and lvs:
                w_acc: dict[int, float] = {}
                for rv in lvs:
                    for kg, wg in rv[def_lay].items():
                        w_acc[kg] = w_acc.get(kg, 0.0) + wg
                inv_n = 1.0 / len(lvs)
                for kg, wg in w_acc.items():
                    if wg * inv_n > 1e-4:
                        cv[def_lay][kg] = wg * inv_n
            for e in loop_es:
                lf = e.link_faces[0]
                lv_seq = list(lf.verts)
                v0, v1 = e.verts[0], e.verts[1]
                i0 = lv_seq.index(v0)
                tri = (v1, v0, cv) if lv_seq[(i0 + 1) % len(lv_seq)] == v1 else (v0, v1, cv)
                try:
                    new_faces.append(bm.faces.new(tri))
                except ValueError:
                    pass
        if new_faces and uv_lay is not None:
            nf_set = set(new_faces)
            for nf in new_faces:
                if not nf.is_valid:
                    continue
                for lp in nf.loops:
                    adj_uvs = [olp[uv_lay].uv for olp in lp.vert.link_loops if olp.face not in nf_set]
                    if adj_uvs:
                        lp[uv_lay].uv = adj_uvs[0].copy()
                    else:
                        other_uvs = [olp[uv_lay].uv for olp in nf.loops if olp != lp]
                        if other_uvs:
                            lp[uv_lay].uv = sum(other_uvs, Vector((0.0, 0.0))) / len(other_uvs)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    open_after = sum(1 for e in bm.edges if len(e.link_faces) == 1)

    if has_skeys:
        bmesh.update_edit_mesh(me)
        bpy.ops.object.mode_set(mode="OBJECT")
    else:
        bm.to_mesh(me)
        bm.free()
        if me.has_custom_normals:
            bpy.context.view_layer.objects.active = mesh_obj
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
    for p in me.polygons:
        p.use_smooth = True
    me.validate(verbose=False)
    me.update()
    return {"open_before": open_before, "open_after": open_after, "tris": len(me.polygons)}


def bake_f5_pbr_maps(mesh_obj, cfg: dict, tex_dir: Path) -> dict:
    """Bake 2x-supersampled OpenGL Normal & matte cartilaginous/reptilian ORM directly aligned to each species' UV & albedo."""
    me = mesh_obj.data
    mat = me.materials[0]
    bsdf, alb_node, nrm_node, orm_node, nrm_map_node = core.find_material_images_by_links(mat)
    # Disconnect Alpha to guarantee OPAQUE for all cartilaginous / reptilian F5 species
    if bsdf is not None and bsdf.inputs["Alpha"].is_linked:
        for lnk in list(bsdf.inputs["Alpha"].links):
            mat.node_tree.links.remove(lnk)
        bsdf.inputs["Alpha"].default_value = 1.0

    alb_arr = core.read_blender_image(alb_node.image)  # (H, W, 4) bottom-to-top
    ah, aw, _ = alb_arr.shape
    out_w, out_h = 1024, 1024
    H, W = out_h * 2, out_w * 2  # 2048x2048 2x supersampling

    ys = np.clip((np.arange(H, dtype=np.float32) + 0.5) * (ah / H) - 0.5, 0, ah - 1.001)
    xs = np.clip((np.arange(W, dtype=np.float32) + 0.5) * (aw / W) - 0.5, 0, aw - 1.001)
    y0, x0 = np.floor(ys).astype(np.int32), np.floor(xs).astype(np.int32)
    ty, tx = (ys - y0)[:, None, None], (xs - x0)[None, :, None]
    alb_hi = (
        (alb_arr[y0[:, None], x0[None, :]] * (1 - tx) + alb_arr[y0[:, None], x0[None, :] + 1] * tx) * (1 - ty)
        + (alb_arr[y0[:, None] + 1, x0[None, :]] * (1 - tx) + alb_arr[y0[:, None] + 1, x0[None, :] + 1] * tx) * ty
    )

    # Rasterize UV -> 3D position + component ID for UV-island guard & component-specific materials (eyes / shell / flippers)
    me.calc_loop_triangles()
    uv_lay = me.uv_layers.active.data
    # Find connected components to distinguish shell vs flippers vs eyes cleanly
    adj = {i: set() for i in range(len(me.polygons))}
    e2p: dict[tuple[int, int], list[int]] = {}
    for p in me.polygons:
        for e in p.edge_keys:
            e2p.setdefault(e, []).append(p.index)
    for ps in e2p.values():
        if len(ps) > 1:
            for a in ps:
                for b in ps:
                    if a != b:
                        adj[a].add(b)
    vis = set()
    poly_cid = np.zeros(len(me.polygons), dtype=np.int16)
    comps_list = []
    for i in range(len(me.polygons)):
        if i in vis:
            continue
        q = deque([i])
        vis.add(i)
        c = []
        while q:
            cur = q.popleft()
            c.append(cur)
            for nb in adj[cur]:
                if nb not in vis:
                    vis.add(nb)
                    q.append(nb)
        comps_list.append(c)
    comps_list.sort(key=len, reverse=True)
    for ci, c in enumerate(comps_list):
        for pi in c:
            poly_cid[pi] = ci

    pos_map = np.zeros((H, W, 3), dtype=np.float32)
    vnrm_map = np.zeros((H, W, 3), dtype=np.float32)
    cid_map = np.full((H, W), -1, dtype=np.int16)
    valid = np.zeros((H, W), dtype=bool)
    for lt in me.loop_triangles:
        cid = int(poly_cid[lt.polygon_index])
        ls = lt.loops
        vids = lt.vertices
        u0, v0 = uv_lay[ls[0]].uv.x * W, uv_lay[ls[0]].uv.y * H
        u1, v1 = uv_lay[ls[1]].uv.x * W, uv_lay[ls[1]].uv.y * H
        u2, v2 = uv_lay[ls[2]].uv.x * W, uv_lay[ls[2]].uv.y * H
        xmin, xmax = max(0, int(math.floor(min(u0, u1, u2)))), min(W - 1, int(math.ceil(max(u0, u1, u2))))
        ymin, ymax = max(0, int(math.floor(min(v0, v1, v2)))), min(H - 1, int(math.ceil(max(v0, v1, v2))))
        if xmax < xmin or ymax < ymin:
            continue
        den = (v1 - v2) * (u0 - u2) + (u2 - u1) * (v0 - v2)
        if abs(den) < 1e-8:
            continue
        inv_d = 1.0 / den
        gx = np.arange(xmin, xmax + 1, dtype=np.float32)[None, :] + 0.5
        gy = np.arange(ymin, ymax + 1, dtype=np.float32)[:, None] + 0.5
        w0 = ((v1 - v2) * (gx - u2) + (u2 - u1) * (gy - v2)) * inv_d
        w1 = ((v2 - v0) * (gx - u2) + (u0 - u2) * (gy - v2)) * inv_d
        w2 = 1.0 - w0 - w1
        ins = (w0 >= -2e-3) & (w1 >= -2e-3) & (w2 >= -2e-3)
        if not ins.any():
            continue
        p0 = np.array(tuple(me.vertices[vids[0]].co), dtype=np.float32)
        p1 = np.array(tuple(me.vertices[vids[1]].co), dtype=np.float32)
        p2 = np.array(tuple(me.vertices[vids[2]].co), dtype=np.float32)
        n0 = np.array(tuple(me.vertices[vids[0]].normal), dtype=np.float32)
        n1 = np.array(tuple(me.vertices[vids[1]].normal), dtype=np.float32)
        n2 = np.array(tuple(me.vertices[vids[2]].normal), dtype=np.float32)
        sub_pos = pos_map[ymin:ymax + 1, xmin:xmax + 1]
        sub_pos[ins] = (w0[:, :, None] * p0 + w1[:, :, None] * p1 + w2[:, :, None] * p2)[ins]
        sub_nrm = vnrm_map[ymin:ymax + 1, xmin:xmax + 1]
        sub_nrm[ins] = (w0[:, :, None] * n0 + w1[:, :, None] * n1 + w2[:, :, None] * n2)[ins]
        cid_map[ymin:ymax + 1, xmin:xmax + 1][ins] = cid
        valid[ymin:ymax + 1, xmin:xmax + 1][ins] = True

    xs_v = [v.co.x for v in me.vertices]
    ys_v = [v.co.y for v in me.vertices]
    zs_v = [v.co.z for v in me.vertices]
    L = max(0.1, max(max(xs_v) - min(xs_v), max(ys_v) - min(ys_v)))

    # Strict UV-island seam guard: zero gradient wherever 3D position jumps across UV island boundaries!
    # Also nearest-pad RGB & vertex normals across island borders BEFORE filtering so dark gutters NEVER create fake seam valleys!
    pos_pad, vnrm_pad, rgb_pad = core.nearest_pad_2d(valid, [pos_map, vnrm_map, alb_hi[:, :, :3].copy()], passes=8)
    jump_x = np.linalg.norm(pos_pad[:, 1:] - pos_pad[:, :-1], axis=2)
    jump_y = np.linalg.norm(pos_pad[1:, :] - pos_pad[:-1, :], axis=2)
    seam = np.zeros((H, W), dtype=bool)
    thr_j = 0.024 * L
    seam[:, 1:] |= jump_x > thr_j
    seam[:, :-1] |= jump_x > thr_j
    seam[1:, :] |= jump_y > thr_j
    seam[:-1, :] |= jump_y > thr_j
    seam |= ~valid
    # Dilate seam guard by 1px (preserves high guard_frac even on multi-island UVs like scalloped_hammerhead!)
    seam = seam | np.roll(seam, 1, 0) | np.roll(seam, -1, 0) | np.roll(seam, 1, 1) | np.roll(seam, -1, 1)
    guard = (~seam).astype(np.float32)

    # Optional surgical dorsal albedo color-mismatch heal (specifically for blacktip_reef_shark:
    # removes the harsh dark-spine vs bright-tan step & pale cream pectoral/pelvic dorsal fin bases
    # while leaving side flanks, gills, eyes, white belly & white-bordered black fin tips 100% untouched!)
    alb_updated = False
    if cfg.get("heal_dorsal_albedo", False):
        NZ = vnrm_pad[:, :, 2] / np.maximum(1e-5, np.linalg.norm(vnrm_pad, axis=2))
        X0, Y0, Z0 = pos_pad[:, :, 0], pos_pad[:, :, 1], pos_pad[:, :, 2]
        # 1) Body dorsal roof (c0, facing upward along ENTIRE snout-to-tail ridge): smooth continuous warm olive-bronze!
        is_body = (cid_map == 0).astype(np.float32)
        # Use local upward normal NZ (follows the tapering rear tail peduncle too!) + keep well above ventral white belly
        body_dorsal_w = is_body * core.smoothstep(0.22, 0.65, NZ) * core.smoothstep(-0.018, 0.012, Z0)
        # Smooth lateral gradient: slightly richer bronze at midline (|Y|=0) -> warm golden-bronze upper flank (|Y|=0.065)
        lat_t = np.clip(np.abs(Y0) / 0.072, 0.0, 1.0)
        c_crown = np.array([0.44, 0.37, 0.30], dtype=np.float32)
        c_upper = np.array([0.52, 0.43, 0.35], dtype=np.float32)
        target_body = c_crown[None, None, :] * (1.0 - lat_t[:, :, None]) + c_upper[None, None, :] * lat_t[:, :, None]
        # Preserve subtle organic painted texture variation (high-pass detail) while removing the harsh macro step
        rgb_low = np.stack([core.gaussian_filter(rgb_pad[:, :, c], sigma=12.0) for c in range(3)], axis=2)
        detail = np.clip(rgb_pad - rgb_low, -0.055, 0.055)
        healed_body = np.clip(target_body + detail * 0.55, 0.0, 1.0)

        # 2) Pectoral (c3, c4) & Pelvic (c5, c6) dorsal upper surfaces: heal bright cream-white roots to match bronze back,
        # while STRICTLY protecting the black fin tips (lum < 0.24) and distal white sub-tip band!
        is_pec = ((cid_map == 3) | (cid_map == 4)).astype(np.float32)
        is_pel = ((cid_map == 5) | (cid_map == 6)).astype(np.float32)
        lum_cur = 0.2126 * rgb_pad[:, :, 0] + 0.7152 * rgb_pad[:, :, 1] + 0.0722 * rgb_pad[:, :, 2]
        not_black_tip = core.smoothstep(0.18, 0.30, lum_cur)
        pec_root_w = is_pec * core.smoothstep(0.15, 0.55, NZ) * (1.0 - core.smoothstep(0.115, 0.165, np.abs(Y0))) * not_black_tip
        pel_root_w = is_pel * core.smoothstep(0.15, 0.55, NZ) * (1.0 - core.smoothstep(0.048, 0.068, np.abs(Y0))) * not_black_tip
        fin_dorsal_w = np.clip(pec_root_w + pel_root_w, 0.0, 1.0)
        target_fin = np.array([0.46, 0.39, 0.32], dtype=np.float32)[None, None, :] + detail * 0.45

        # Composite at 2048 -> apply cleanly to native albedo resolution so untouched side/gill/eye/tip pixels are bit-exact!
        w_tot = np.clip(body_dorsal_w + fin_dorsal_w, 0.0, 1.0)
        target_hi = np.where(fin_dorsal_w[:, :, None] > body_dorsal_w[:, :, None], target_fin, healed_body)
        # Pad w_tot outward across UV island borders so the dorsal Y=0 UV seam has w=1.0 (zero 1px dark hairline!)
        w_tot = core.gaussian_filter(core.nearest_pad_2d(valid, [w_tot[:, :, None]], passes=8)[0][:, :, 0], sigma=2.5)
        rgb_pad = rgb_pad * (1.0 - w_tot[:, :, None]) + np.clip(target_hi, 0.0, 1.0) * w_tot[:, :, None]
        alb_healed_hi = np.concatenate([rgb_pad, np.ones((H, W, 1), dtype=np.float32)], axis=2)
        alb_healed_hi = core.nearest_pad_2d(valid, [alb_healed_hi], passes=10)[0]
        alb_healed_out = core.downsample_2x(alb_healed_hi, is_normal=False)
        w_out = core.downsample_2x(np.repeat(w_tot[:, :, None], 4, axis=2), is_normal=False)[:, :, 0]
        if alb_arr.shape[0] == alb_healed_out.shape[0] and alb_arr.shape[1] == alb_healed_out.shape[1]:
            alb_final = alb_arr.copy()
            alb_final[:, :, :3] = alb_arr[:, :, :3] * (1.0 - w_out[:, :, None]) + alb_healed_out[:, :, :3] * w_out[:, :, None]
        else:
            alb_final = alb_healed_out
        alb_updated = True

    rgb = rgb_pad
    lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]

    # Broad color-edge suppression (prevents countershading / black fin tips / manta black-white patches from carving trenches!)
    g_broad = np.zeros((H, W), dtype=np.float32)
    for ch in range(3):
        cs = core.gaussian_filter(rgb[:, :, ch], sigma=5.0)
        gy_c, gx_c = np.gradient(cs)
        g_broad += gx_c * gx_c + gy_c * gy_c
    not_broad_color = 1.0 - core.smoothstep(0.012, 0.042, np.sqrt(g_broad))

    kind = cfg["kind"]
    X, Y, Z = pos_pad[:, :, 0], pos_pad[:, :, 1], pos_pad[:, :, 2]
    x_min, x_max = float(min(xs_v)), float(max(xs_v))
    y_min, y_max = float(min(ys_v)), float(max(ys_v))
    z_min, z_max = float(min(zs_v)), float(max(zs_v))
    Lx = max(0.1, x_max - x_min)
    Lz = max(0.05, z_max - z_min)

    # Ultra-fine ISOTROPIC dermal micro-sheen (sharks use near-zero 0.006 for silky smooth taut skin; zero orange-peel pits!)
    d_amp = float(cfg.get("denticle_amp", 0.006))
    if d_amp > 0.0:
        rng = np.random.default_rng(20261203)
        raw_n = rng.standard_normal((H, W)).astype(np.float32)
        bp = core.gaussian_filter(raw_n, sigma=0.75) - core.gaussian_filter(raw_n, sigma=2.1)
        bp /= max(1e-5, float(bp.std()))
        micro = (bp * d_amp).astype(np.float32)
    else:
        micro = np.zeros((H, W), dtype=np.float32)

    # Identify eye pixels cleanly by geometry / UV so eyeballs are ALWAYS glass-smooth (rough=0.18, flat normal)!
    is_eye = np.zeros((H, W), dtype=np.float32)
    if kind == "turtle":
        # Loggerhead eyes sit at X in [-0.665, -0.580], |Y| > 0.070, Z in [0.055, 0.108]
        eye_cids = set()
        for ci, c in enumerate(comps_list):
            if 50 <= len(c) <= 350:
                cxs = [me.polygons[pi].center.x for pi in c]
                cys = [me.polygons[pi].center.y for pi in c]
                czs = [me.polygons[pi].center.z for pi in c]
                if min(cxs) > -0.67 and max(cxs) < -0.57 and abs(np.mean(cys)) > 0.07 and np.mean(czs) > 0.06:
                    eye_cids.add(ci)
        if eye_cids:
            is_eye = np.isin(cid_map, list(eye_cids)).astype(np.float32)
    elif kind == "manta":
        is_eye = np.where((cid_map == 3) | (cid_map == 4), 1.0, 0.0).astype(np.float32)
    elif kind == "whale_shark":
        is_eye = np.where((cid_map == 1) | (cid_map == 2), 1.0, 0.0).astype(np.float32)
    elif kind == "shark" and cfg.get("heal_dorsal_albedo", False):
        # Blacktip reef shark UV eyeball islands sit at u > 0.74, v in [0.38, 0.57] (bottom-to-top v in [0.43, 0.62])
        uu = (np.arange(W, dtype=np.float32)[None, :] + 0.5) / W
        vv = (np.arange(H, dtype=np.float32)[:, None] + 0.5) / H
        is_eye = ((uu > 0.74) & (vv > 0.42) & (vv < 0.60)).astype(np.float32)

    if kind == "shark":
        # Real shark skin is SILKY SMOOTH & taut satin-matte at viewing distance (0.1mm denticles show as matte roughness, NOT bumpy pits!)
        # Carve ONLY the crisp 0.00px-aligned 5 lateral gill slits; ZERO mottled body pits or orange-peel bumps!
        x_from_snout = (x_max - X) / Lx
        gx0, gx1 = cfg.get("gill_x_frac", (0.12, 0.35))
        z_norm = (Z - z_min) / Lz
        gill_x = core.smoothstep(gx0 - 0.025, gx0 + 0.015, x_from_snout) * (1.0 - core.smoothstep(gx1 - 0.015, gx1 + 0.03, x_from_snout))
        gill_z = core.smoothstep(0.18, 0.30, z_norm) * (1.0 - core.smoothstep(0.68, 0.80, z_norm))
        gill_zone = gill_x * gill_z

        l1 = core.gaussian_filter(lum, sigma=1.35)
        l2 = core.gaussian_filter(lum, sigma=4.8)
        valley = np.clip(l2 - l1, 0.0, 0.28)
        h_gill = -np.clip(valley * 6.4, 0.0, 0.92) * gill_zone * (0.45 + 0.55 * not_broad_color)
        height = (h_gill + micro) * (1.0 - is_eye)
        base_r = float(cfg["rough"])
        ao = np.clip(1.0 - 0.30 * np.clip(-h_gill, 0, 1), 0.58, 1.0)
        rough = np.clip(base_r + 0.09 * (1.0 - ao), 0.58, 0.80)
        metal = np.zeros((H, W), dtype=np.float32)

    elif kind == "whale_shark":
        # Whale Shark faces -X (snout X=0, tail X=8): dorsal white spots/bars are 100% flat pigment!
        # Carve ONLY the 5 large lateral gill slits + anterior head/mouth creases, leaving dorsal back silky smooth!
        x_from_snout = (X - x_min) / Lx
        z_norm = (Z - z_min) / Lz
        gill_x = core.smoothstep(0.11, 0.145, x_from_snout) * (1.0 - core.smoothstep(0.31, 0.35, x_from_snout))
        gill_z = core.smoothstep(0.28, 0.38, z_norm) * (1.0 - core.smoothstep(0.68, 0.77, z_norm))
        # Also allow subtle mouth/nostril rim crease right at snout tip
        snout_m = (1.0 - core.smoothstep(0.06, 0.10, x_from_snout)) * (1.0 - core.smoothstep(0.55, 0.65, z_norm))
        # Suppress bright white spots even near the gill slits
        l_bg = core.gaussian_filter(lum, sigma=10.0)
        is_white_spot = ((lum - l_bg) > 0.06).astype(np.float32)
        not_spot = 1.0 - core.smoothstep(0.04, 0.20, core.gaussian_filter(is_white_spot, sigma=3.8))
        l1 = core.gaussian_filter(lum, sigma=1.5)
        l2 = core.gaussian_filter(lum, sigma=5.6)
        valley = np.clip(l2 - l1, 0.0, 0.28) * not_spot * not_broad_color
        h_gill = -np.clip(valley * 5.2, 0.0, 0.82) * np.clip(gill_x * gill_z + 0.45 * snout_m, 0.0, 1.0)
        height = (h_gill + micro) * (1.0 - is_eye)
        base_r = float(cfg["rough"])
        ao = np.clip(1.0 - 0.28 * np.clip(-h_gill, 0, 1), 0.62, 1.0)
        rough = np.clip(base_r - 0.02 * micro + 0.08 * (1.0 - ao), 0.60, 0.82)
        metal = np.zeros((H, W), dtype=np.float32)

    elif kind == "turtle":
        # Loggerhead Sea Turtle: sculpted hexagonal carapace/plastron scute grooves + armored keratin flipper/head scales!
        is_shell = (cid_map == 1).astype(np.float32)
        l1 = core.gaussian_filter(lum, sigma=1.5)
        l2 = core.gaussian_filter(lum, sigma=6.5)
        l3 = core.gaussian_filter(lum, sigma=20.0)
        h_shell = np.clip((l1 - l2) * 4.2, -0.68, 0.68) * 0.72 + np.clip((l2 - l3) * 2.4, -0.58, 0.58) * 0.58
        l_f1 = core.gaussian_filter(lum, sigma=1.3)
        l_f2 = core.gaussian_filter(lum, sigma=5.0)
        h_flip = np.clip((l_f1 - l_f2) * 4.6, -0.66, 0.66) * 0.76 + np.clip((l_f2 - l3) * 1.9, -0.42, 0.42) * 0.38
        height = (h_shell * is_shell + h_flip * (1.0 - is_shell)) * (1.0 - is_eye)
        ao = np.clip(1.0 - 0.28 * np.clip(-height, 0, 1), 0.55, 1.0)
        rough_shell = np.clip(0.58 - 0.07 * height + 0.12 * (1.0 - ao), 0.48, 0.78)
        rough_flip = np.clip(0.70 - 0.06 * height + 0.10 * (1.0 - ao), 0.58, 0.84)
        rough = rough_shell * is_shell + rough_flip * (1.0 - is_shell)
        metal = np.zeros((H, W), dtype=np.float32)

    else:  # manta (skye_manta: head at -Y, tail at +Y, ventral belly Z < 0.025)
        # Carve ONLY the 5 pairs of ventral gill slits (Y in [-0.48, -0.14], |X| < 0.36, Z < 0.025)!
        # Zero dimples on the 3 dark posterior belly spots, zero trenches on black/white dorsal patches!
        is_ventral = 1.0 - core.smoothstep(-0.01, 0.035, Z)
        gill_y = core.smoothstep(-0.52, -0.45, Y) * (1.0 - core.smoothstep(-0.14, -0.07, Y))
        gill_x = 1.0 - core.smoothstep(0.30, 0.40, np.abs(X))
        gill_zone = is_ventral * gill_y * gill_x

        l1 = core.gaussian_filter(lum, sigma=1.4)
        l2 = core.gaussian_filter(lum, sigma=5.5)
        valley = np.clip(l2 - l1, 0.0, 0.32)
        h_gill = -np.clip(valley * 4.8, 0.0, 0.85) * gill_zone
        height = (h_gill + micro) * (1.0 - is_eye)
        base_r = float(cfg["rough"])
        ao = np.clip(1.0 - 0.28 * np.clip(-h_gill, 0, 1), 0.60, 1.0)
        rough = np.clip(base_r - 0.02 * micro + 0.08 * (1.0 - ao), 0.56, 0.80)
        metal = np.zeros((H, W), dtype=np.float32)

    nrm_hi = core.height_to_normal(height, strength=float(cfg["nrm_strength"]), guard=guard)
    flat_n = np.array([0.5, 0.5, 1.0, 1.0], dtype=np.float32)
    nrm_hi = np.where((is_eye > 0.5)[:, :, None], flat_n, nrm_hi)
    nrm_hi = core.nearest_pad_2d(valid, [nrm_hi], passes=10)[0]

    orm_hi = np.ones((H, W, 4), dtype=np.float32)
    orm_hi[:, :, 0] = np.where(is_eye > 0.5, 0.96, ao)
    orm_hi[:, :, 1] = np.where(is_eye > 0.5, 0.22, rough)
    orm_hi[:, :, 2] = np.where(is_eye > 0.5, 0.0, metal)
    orm_hi = core.nearest_pad_2d(valid, [orm_hi], passes=10)[0]

    nrm_out = core.downsample_2x(nrm_hi, is_normal=True)
    orm_out = core.downsample_2x(orm_hi, is_normal=False)

    def make_packed(name: str, arr: np.ndarray, fname: str, colorspace: str = "Non-Color"):
        im = bpy.data.images.new(name, width=arr.shape[1], height=arr.shape[0], alpha=False, float_buffer=False)
        im.colorspace_settings.name = colorspace
        im.alpha_mode = "NONE"
        im.pixels.foreach_set(np.clip(arr, 0.0, 1.0).astype(np.float32).ravel())
        im.update()
        p = tex_dir / fname
        p.parent.mkdir(parents=True, exist_ok=True)
        im.filepath_raw = str(p)
        im.file_format = "PNG"
        im.save()
        im.pack()
        return im

    tag = mat.name.replace("_PBR", "")
    if alb_updated:
        img_alb = make_packed(f"{tag}_f5_Albedo", alb_final, "fish_albedo.png", colorspace="sRGB")
        alb_node.image = img_alb
    img_nrm = make_packed(f"{tag}_f5_Normal", nrm_out, "fish_normal.png", colorspace="Non-Color")
    img_orm = make_packed(f"{tag}_f5_ORM", orm_out, "fish_orm.png", colorspace="Non-Color")
    if nrm_node is not None:
        nrm_node.image = img_nrm
    if nrm_map_node is not None:
        nrm_map_node.inputs["Strength"].default_value = 0.95
    if orm_node is not None:
        orm_node.image = img_orm

    used = {alb_node.image.name, img_nrm.name, img_orm.name}
    for im in list(bpy.data.images):
        if im.name not in used and im.users == 0:
            bpy.data.images.remove(im)

    return {
        "nrm_std": round(float(nrm_out[:, :, :2].std() * 255.0), 2),
        "rough_med": round(float(np.median(orm_out[:, :, 1])), 3),
        "guard_frac": round(float(guard[valid].mean()) if valid.any() else 0.0, 3),
        "nrm_linked": nrm_node is not None,
        "orm_linked": orm_node is not None,
    }


def add_shark_jaw_actions(arm_obj, jaw_deg: float, jaw_upper_deg: float = -5.0) -> list[str]:
    """Add standardized JawClosed, JawWide, and JawOpen (0 -> open -> 0, dot = 1.0000) for sharks with jaw_lower/jaw_upper."""
    if arm_obj is None or jaw_deg <= 0.0 or "jaw_lower" not in arm_obj.data.bones:
        return sorted(a.name for a in bpy.data.actions)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    has_upper = "jaw_upper" in arm_obj.data.bones
    pb_l = arm_obj.pose.bones["jaw_lower"]
    pb_l.rotation_mode = "QUATERNION"
    pb_u = arm_obj.pose.bones["jaw_upper"] if has_upper else None
    if pb_u is not None:
        pb_u.rotation_mode = "QUATERNION"

    # Verified bone local axes: X=(1,0,0), Y=(0,1,0), Z=(0,0,1) -> +Y rotation swings +X snout DOWNWARD (-Z)!
    q_id = Quaternion((1.0, 0.0, 0.0, 0.0))
    q_open_l = Quaternion((0.0, 1.0, 0.0), math.radians(float(jaw_deg)))
    q_open_u = Quaternion((0.0, 1.0, 0.0), math.radians(float(jaw_upper_deg)))

    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    orig_action = arm_obj.animation_data.action

    def make_pose_action(name: str, ql: Quaternion, qu: Quaternion):
        if name in bpy.data.actions:
            bpy.data.actions.remove(bpy.data.actions[name])
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        arm_obj.animation_data.action = act
        for fr in (1, 10):
            pb_l.rotation_quaternion = ql.copy()
            pb_l.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            if pb_u is not None:
                pb_u.rotation_quaternion = qu.copy()
                pb_u.keyframe_insert(data_path="rotation_quaternion", frame=fr)

    make_pose_action("JawClosed", q_id, q_id)
    make_pose_action("JawWide", q_open_l, q_open_u)

    if "JawOpen" in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions["JawOpen"])
    act_o = bpy.data.actions.new("JawOpen")
    act_o.use_fake_user = True
    arm_obj.animation_data.action = act_o
    for fr, ql, qu in ((1, q_id, q_id), (19, q_open_l, q_open_u), (37, q_id, q_id)):
        pb_l.rotation_quaternion = ql.copy()
        pb_l.keyframe_insert(data_path="rotation_quaternion", frame=fr)
        if pb_u is not None:
            pb_u.rotation_quaternion = qu.copy()
            pb_u.keyframe_insert(data_path="rotation_quaternion", frame=fr)

    pb_l.rotation_quaternion = q_id.copy()
    if pb_u is not None:
        pb_u.rotation_quaternion = q_id.copy()
    arm_obj.animation_data.action = orig_action
    bpy.ops.object.mode_set(mode="OBJECT")
    return sorted(a.name for a in bpy.data.actions)


def rig_loggerhead_jaw(mesh_obj, arm_obj, jaw_deg: float = 24.0) -> list[str]:
    """Rig loggerhead sea turtle's existing watertight lower jaw (c2) & oral cavity (c9) with a JawLower bone + JawClosed/JawWide/JawOpen!"""
    if arm_obj is None or jaw_deg <= 0.0 or "Head" not in arm_obj.data.bones:
        return sorted(a.name for a in bpy.data.actions)

    me = mesh_obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    vis = set()
    comps = []
    for f in bm.faces:
        if f.index in vis:
            continue
        st = [f]
        c = []
        vis.add(f.index)
        while st:
            cf = st.pop()
            c.append(cf)
            for e in cf.edges:
                for nf in e.link_faces:
                    if nf.index not in vis:
                        vis.add(nf.index)
                        st.append(nf)
        comps.append(c)

    # Identify lower jaw (c2: closed shell at X < -0.68, Z_min < -0.02, ~316 faces)
    # and dark reddish-pink oral mucosa (c9: closed slab at X < -0.68, Z in [0.01, 0.05], ~156 faces)
    jaw_vids, inner_vids = set(), set()
    for c in comps:
        xs = [v.co.x for f in c for v in f.verts]
        zs = [v.co.z for f in c for v in f.verts]
        nf = len(c)
        if 200 <= nf <= 500 and min(xs) < -0.68 and min(zs) < -0.02 and max(zs) < 0.06:
            jaw_vids.update(v.index for f in c for v in f.verts)
        elif 100 <= nf <= 220 and min(xs) < -0.68 and min(zs) > 0.01 and max(zs) < 0.05:
            inner_vids.update(v.index for f in c for v in f.verts)
    bm.free()

    assert jaw_vids, "Failed to find loggerhead lower jaw component!"

    # 1) Add jaw_lower bone as child of Head in Armature Edit Mode
    hinge = Vector((-0.555, 0.0, 0.032))
    tip = Vector((-0.695, 0.0, 0.024))
    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb_head = arm_obj.data.edit_bones["Head"]
    if "jaw_lower" in arm_obj.data.edit_bones:
        arm_obj.data.edit_bones.remove(arm_obj.data.edit_bones["jaw_lower"])
    eb_j = arm_obj.data.edit_bones.new("jaw_lower")
    eb_j.parent = eb_head
    eb_j.use_connect = False
    eb_j.head = hinge
    eb_j.tail = tip
    eb_j.roll = 0.0
    bpy.ops.object.mode_set(mode="OBJECT")

    # 2) Assign clean smooth vertex weights on lower jaw + stretchable oral cavity mucosa (roof=Head, tongue/floor=jaw_lower)
    if "jaw_lower" in mesh_obj.vertex_groups:
        mesh_obj.vertex_groups.remove(mesh_obj.vertex_groups["jaw_lower"])
    vg_jaw = mesh_obj.vertex_groups.new(name="jaw_lower")

    def set_jaw_blend(vi: int, w_jaw: float):
        w_jaw = float(max(0.0, min(1.0, w_jaw)))
        if w_jaw <= 1e-4:
            return
        v = me.vertices[vi]
        old = [(g.group, g.weight) for g in v.groups if g.group != vg_jaw.index]
        tot_old = sum(w for _, w in old)
        if tot_old > 1e-6:
            scale = (1.0 - w_jaw) / tot_old
            for gi, gw in old:
                mesh_obj.vertex_groups[gi].add([vi], gw * scale, "REPLACE")
        elif "Head" in mesh_obj.vertex_groups and (1.0 - w_jaw) > 1e-4:
            mesh_obj.vertex_groups["Head"].add([vi], 1.0 - w_jaw, "REPLACE")
        vg_jaw.add([vi], w_jaw, "REPLACE")

    for vi in jaw_vids:
        x = me.vertices[vi].co.x
        if x <= -0.570:
            w = 1.0
        elif x < -0.495:
            t = (x - (-0.570)) / 0.075
            w = 0.5 * (1.0 + math.cos(math.pi * t))
        else:
            w = 0.0
        set_jaw_blend(vi, w)

    for vi in inner_vids:
        # Tuck front lip of pink tongue 4mm cleanly inside the keratin lower beak rim so zero pink pokes out at front!
        if me.vertices[vi].co.x < -0.64:
            me.vertices[vi].co.x += 0.005 * ((-0.64 - me.vertices[vi].co.x) / 0.055)
            me.vertices[vi].co.z -= 0.002 * ((-0.64 - me.vertices[vi].co.x) / 0.055)
        co = me.vertices[vi].co
        # Front/mid oral slab (X < -0.605) rides 100% with jaw_lower as the fleshy pink TONGUE inside the open mouth!
        # Only the back throat wall (X >= -0.605) splits roof->Head / floor->jaw_lower to seal the rear pharynx with ZERO front curtain!
        if co.x <= -0.605:
            set_jaw_blend(vi, 1.0)
        else:
            back_t = min(1.0, (co.x - (-0.605)) / 0.035)  # 0 at -0.605 -> 1 at -0.570
            wz_back = 0.0 if co.z >= 0.033 else (1.0 if co.z <= 0.025 else (0.033 - co.z) / 0.008)
            w_fin = (1.0 - back_t) * 1.0 + back_t * wz_back
            set_jaw_blend(vi, w_fin)

    # 3) Compute exact armature-space downward rotation (-jaw_deg around +Y swings -X beak DOWNWARD toward -Z!)
    R_arm = Matrix.Rotation(math.radians(-float(jaw_deg)), 3, "Y")
    # Mathematical sanity assertion: lower beak tip MUST move strictly downward (dZ < -0.04m)!
    p_beak = Vector((-0.694, 0.0, 0.020))
    d_beak = (hinge + R_arm @ (p_beak - hinge)) - p_beak
    assert d_beak.z < -0.04, f"Loggerhead jaw moved wrong way! d_beak={d_beak}"

    bone_j = arm_obj.data.bones["jaw_lower"]
    M_b = bone_j.matrix_local.to_3x3()
    q_open = (M_b.transposed() @ R_arm @ M_b).to_quaternion()
    q_id = Quaternion((1.0, 0.0, 0.0, 0.0))

    # 4) Keyframe JawClosed, JawWide, and JawOpen (0 -> 24° -> 0, dot = 1.0000) while preserving Loggerhead_Swim!
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    pb_l = arm_obj.pose.bones["jaw_lower"]
    pb_l.rotation_mode = "QUATERNION"
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    orig_action = arm_obj.animation_data.action

    def make_pose(name: str, q: Quaternion):
        if name in bpy.data.actions:
            bpy.data.actions.remove(bpy.data.actions[name])
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        arm_obj.animation_data.action = act
        for fr in (1, 10):
            pb_l.rotation_quaternion = q.copy()
            pb_l.keyframe_insert(data_path="rotation_quaternion", frame=fr)

    make_pose("JawClosed", q_id)
    make_pose("JawWide", q_open)

    if "JawOpen" in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions["JawOpen"])
    act_o = bpy.data.actions.new("JawOpen")
    act_o.use_fake_user = True
    arm_obj.animation_data.action = act_o
    for fr, q in ((1, q_id), (19, q_open), (37, q_id)):
        pb_l.rotation_quaternion = q.copy()
        pb_l.keyframe_insert(data_path="rotation_quaternion", frame=fr)

    pb_l.rotation_quaternion = q_id.copy()
    arm_obj.animation_data.action = orig_action
    bpy.ops.object.mode_set(mode="OBJECT")
    print(f"LOGGERHEAD_JAW_OK jaw_verts={len(jaw_vids)} inner_verts={len(inner_vids)} beak_dZ={d_beak.z:.4f}")
    return sorted(a.name for a in bpy.data.actions)


def upgrade_f5_species(sp: str) -> dict:
    cfg = F5_CFG[sp]
    src_blend = SRC_BASE / sp / "fish.blend"
    out_dir = OUT_BASE / f"formal_{sp}"
    out_blend = out_dir / "fish.blend"
    out_glb = out_dir / f"{sp}.glb"
    cold_glb = out_dir / "cold.glb"
    tex_dir = out_dir / "tex"

    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    mesh_obj, arm_obj = core.find_primary_mesh_and_armature()

    # 1) Watertight sealing (preserving whale_shark shape keys in Edit Mode!)
    seal_info = seal_watertight_preserve_skeys(mesh_obj)

    # 2) Species-authentic SOP v3.7 Normal + ORM baking (OPAQUE, zero bony-fish artifacts!)
    pbr_info = bake_f5_pbr_maps(mesh_obj, cfg, tex_dir)

    # 3) Articulated jaw actions (4 sharks + loggerhead turtle beak; whale_shark keeps Suction shape keys + SlowCruise; manta keeps native)
    if cfg["kind"] == "turtle" and cfg.get("jaw_deg", 0.0) > 0.0:
        acts = rig_loggerhead_jaw(mesh_obj, arm_obj, cfg["jaw_deg"])
    else:
        acts = add_shark_jaw_actions(arm_obj, cfg.get("jaw_deg", 0.0), cfg.get("jaw_upper_deg", -5.0))

    # Verify whale_shark shape keys intact & report moved vertex counts
    skeys = [kb.name for kb in mesh_obj.data.shape_keys.key_blocks] if mesh_obj.data.shape_keys else []
    skey_moved = {}
    if mesh_obj.data.shape_keys and len(mesh_obj.data.shape_keys.key_blocks) > 1:
        kb0 = mesh_obj.data.shape_keys.key_blocks[0]
        for kb in mesh_obj.data.shape_keys.key_blocks[1:]:
            skey_moved[kb.name] = sum(1 for a, b in zip(kb0.data, kb.data) if (a.co - b.co).length > 1e-5)

    exp_cfg = dict(
        export_format="GLB",
        use_selection=True,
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
    bpy.context.scene["glTF2ExportSettings"] = exp_cfg
    out_dir.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

    def _export_selected(dest: Path):
        bpy.ops.object.select_all(action="DESELECT")
        mesh_obj.select_set(True)
        if arm_obj is not None:
            arm_obj.select_set(True)
            bpy.context.view_layer.objects.active = arm_obj
        else:
            bpy.context.view_layer.objects.active = mesh_obj
        bpy.ops.export_scene.gltf(filepath=str(dest), **exp_cfg)

    _export_selected(out_glb)
    sha1 = hashlib.sha256(out_glb.read_bytes()).hexdigest()

    # Cold reopen + re-export SHA-256 verification
    bpy.ops.wm.open_mainfile(filepath=str(out_blend))
    mesh_obj, arm_obj = core.find_primary_mesh_and_armature()
    _export_selected(cold_glb)
    sha2 = hashlib.sha256(cold_glb.read_bytes()).hexdigest()
    cold_glb.unlink(missing_ok=True)

    res = {
        "species": sp,
        "tris": seal_info["tris"],
        "budget": cfg["budget"],
        "open_edges": seal_info["open_after"],
        "nrm_std": pbr_info["nrm_std"],
        "rough_med": pbr_info["rough_med"],
        "guard_frac": pbr_info["guard_frac"],
        "nrm_linked": pbr_info["nrm_linked"],
        "orm_linked": pbr_info["orm_linked"],
        "acts": acts,
        "skeys": skeys,
        "skey_moved": skey_moved,
        "sha_match": (sha1 == sha2),
        "glb_bytes": out_glb.stat().st_size,
    }
    (out_dir / "refurbish_spec.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FORMAL_F5_OK", json.dumps(res, ensure_ascii=False))
    return res


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    sps = argv if argv else list(F5_CFG.keys())
    for sp in sps:
        upgrade_f5_species(sp)


if __name__ == "__main__":
    main()
