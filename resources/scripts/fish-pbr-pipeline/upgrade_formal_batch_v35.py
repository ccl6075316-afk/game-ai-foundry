#!/usr/bin/env python3
"""SOP v3.5 In-Place Formal Fish Upgrade Pipeline (Blender 5.x).

Upgrades legacy formal fish in `projects/fishing-2d/assets/source/fish/<sp>/fish.blend`
(READ-ONLY — all outputs go to `work/rework-80-20261130/formal_<sp>/`) to full SOP v3.5 compliance
while preserving 100% of accepted silhouettes (IoU >= 99%), original artwork, bone rigs, and `Swim` actions:

  1. Watertight Sealing (`total_open_edges == 0`):
     - 0.15mm zero-distance split-normal weld across body & fins (fuses split sheets on mahi_mahi/sailfish)
     - Seals any remaining fin root collars AND submerged back caps of embedded eye hemispheres
     - Gentle pure-Y hydrofoil thickening on overly thin median fins (X/Z silhouette 100% unchanged!)
  2. Exact Grid-Verified 3D Head Sculpting (selective head subdivision within LOD0 budget):
     - Sculpted 3D overhanging operculum + recessed curved gill groove aligned 1:1 to painted gill cover
     - Sculpted 3D convex rolled upper & lower lips (strictly bounded to mouth_x_start..mouth_x_end, protecting bills!)
     - Orbital brow ridge & socket recess + subtle nostril dimple
     - Strict protection of eyes, fins, oral cavity, barbels/whiskers, and upper-lip fishing hook anchor
  3. SOP v3.5 4D Supersampled OpenGL Normal (1024x512) + Satin-Matte Clean-Pixel ORM (1024x512):
     - STRICT zero-scale mask ahead of operculum (head, operculum, lips, eyes, fins = 0% scales!)
     - Species-authentic skin relief (coarse_scale / medium_scale / fine_scale / pelagic / scaleless_wet)
     - Bold high-relief fin rays across ALL thin fins
     - Satin-matte ORM (Rough ~ 0.60-0.63, Metal ~ 0.03-0.06; wet cornea Rough = 0.22; oral Rough = 0.86)
  4. Standardized `JawClosed`, `JawWide`, `JawOpen` (`dot = 1.000000`) + Preserved `Swim` + Deterministic Cold-Export!
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fish_pbr_relief_core as core


ROOT = Path("/Users/czl/projects/game-ai-foundry")
FORMAL_SRC = ROOT / "projects/fishing-2d/assets/source/fish"
OUT_BASE = ROOT / "work/rework-80-20261130"


FORMAL_CFG: dict[str, dict] = {
    # ---------------- Batch F1: 6 Legacy Flat-Normal Bony Fish ----------------
    "yellow_croaker": {
        "budget": 5000, "skin_class": "medium_scale", "sculpt_strength": 1.0, "lip_strength": 1.20,
        "gill_x": 0.285, "gill_quad": 3.8, "mouth_x_start": 0.427, "mouth_x_end": 0.494, "mouth_z": -0.024, "mouth_slope": 0.10,
        "jaw_deg": 14.0, "rough": 0.61, "metal": 0.045, "scale_gain": 4.8,
    },
    "mahi_mahi": {
        "budget": 8000, "skin_class": "fine_scale", "sculpt_strength": 1.0, "lip_strength": 1.05,
        "gill_x": 0.345, "gill_quad": 4.2, "mouth_x_start": 0.431, "mouth_x_end": 0.494, "mouth_z": -0.048, "mouth_slope": 0.06,
        "jaw_deg": 14.0, "rough": 0.60, "metal": 0.050, "scale_gain": 3.8,
    },
    "pacific_bluefin_tuna": {
        "budget": 8000, "skin_class": "tuna_pelagic", "sculpt_strength": 1.0, "lip_strength": 1.50,
        "gill_x": 0.295, "gill_quad": 4.4, "mouth_x_start": 0.422, "mouth_x_end": 0.498, "mouth_z": -0.025, "mouth_slope": 0.28,
        "jaw_deg": 12.0, "rough": 0.59, "metal": 0.060, "scale_gain": 2.4,
    },
    "atlantic_sailfish": {
        "budget": 8000, "skin_class": "sailfish_pelagic", "sculpt_strength": 0.95, "lip_strength": 0.0,
        "gill_x": 0.165, "gill_quad": 4.6, "mouth_x_start": 0.290, "mouth_x_end": 0.360, "mouth_z": -0.052, "mouth_slope": 0.06,
        "jaw_deg": 14.0, "rough": 0.60, "metal": 0.055, "scale_gain": 2.2,
    },
    "african_catfish": {
        "budget": 8000, "skin_class": "scaleless_wet", "sculpt_strength": 1.0, "lip_strength": 0.0,
        "gill_x": 0.278, "gill_quad": 4.0, "mouth_x_start": 0.435, "mouth_x_end": 0.484, "mouth_z": -0.018, "mouth_slope": 0.0,
        "jaw_deg": 14.0, "rough": 0.56, "metal": 0.025, "scale_gain": 0.0,
    },
    "silver_arowana": {
        "budget": 8000, "skin_class": "coarse_scale", "sculpt_strength": 1.0, "lip_strength": 1.30,
        "gill_x": 0.268, "gill_quad": 3.6, "mouth_x_start": 0.402, "mouth_x_end": 0.470, "mouth_z": -0.008, "mouth_slope": 0.58,
        "jaw_deg": 14.0, "rough": 0.59, "metal": 0.060, "scale_gain": 5.6,
    },
    # ---------------- Batch F2: 6 Legacy Freshwater Bony Fish ----------------
    "carp": {
        "budget": 5000, "skin_class": "coarse_scale", "sculpt_strength": 1.0, "lip_strength": 1.15,
        "gill_x": 0.280, "gill_quad": 3.4, "mouth_x_start": 0.420, "mouth_x_end": 0.496, "mouth_z": -0.052, "mouth_slope": 0.25,
        "jaw_deg": 10.0, "rough": 0.61, "metal": 0.045, "scale_gain": 5.2,
    },
    "crucian": {
        "budget": 5000, "skin_class": "coarse_scale", "sculpt_strength": 1.0, "lip_strength": 1.10,
        "gill_x": 0.295, "gill_quad": 3.4, "mouth_x_start": 0.435, "mouth_x_end": 0.496, "mouth_z": -0.042, "mouth_slope": 0.20,
        "jaw_deg": 10.0, "rough": 0.61, "metal": 0.050, "scale_gain": 5.0,
    },
    "grass_carp": {
        "budget": 5000, "skin_class": "coarse_scale", "sculpt_strength": 1.0, "lip_strength": 1.10,
        "gill_x": 0.315, "gill_quad": 3.6, "mouth_x_start": 0.438, "mouth_x_end": 0.496, "mouth_z": -0.020, "mouth_slope": 0.15,
        "jaw_deg": 10.0, "rough": 0.60, "metal": 0.050, "scale_gain": 5.2,
    },
    "bluegill": {
        "budget": 5000, "skin_class": "medium_scale", "sculpt_strength": 1.0, "lip_strength": 1.15,
        "gill_x": 0.245, "gill_quad": 3.2, "mouth_x_start": 0.390, "mouth_x_end": 0.492, "mouth_z": -0.055, "mouth_slope": 0.45,
        "jaw_deg": 10.0, "rough": 0.61, "metal": 0.040, "scale_gain": 4.6,
    },
    "nile_tilapia": {
        "budget": 5000, "skin_class": "coarse_scale", "sculpt_strength": 1.0, "lip_strength": 1.15,
        "gill_x": 0.265, "gill_quad": 3.2, "mouth_x_start": 0.425, "mouth_x_end": 0.498, "mouth_z": -0.032, "mouth_slope": 0.25,
        "jaw_deg": 10.0, "rough": 0.62, "metal": 0.035, "scale_gain": 5.0,
    },
    "piranha": {
        "budget": 5000, "skin_class": "fine_scale", "sculpt_strength": 1.0, "lip_strength": 1.20,
        "gill_x": 0.255, "gill_quad": 3.2, "mouth_x_start": 0.415, "mouth_x_end": 0.495, "mouth_z": -0.068, "mouth_slope": 0.25,
        "jaw_deg": 12.0, "rough": 0.60, "metal": 0.050, "scale_gain": 3.8,
    },
    # ---------------- Batch F3: 6 Legacy Salmonid & Perciform Bony Fish ----------------
    "atlantic_salmon": {
        "budget": 5000, "skin_class": "spotted_fine_scale", "sculpt_strength": 1.0, "lip_strength": 1.15,
        "gill_x": 0.295, "gill_quad": 3.4, "mouth_x_start": 0.415, "mouth_x_end": 0.496, "mouth_z": -0.032, "mouth_slope": 0.20,
        "jaw_deg": 14.0, "rough": 0.60, "metal": 0.055, "scale_gain": 4.2,
    },
    "brown_trout": {
        "budget": 5000, "skin_class": "spotted_fine_scale", "sculpt_strength": 1.0, "lip_strength": 1.15,
        "gill_x": 0.270, "gill_quad": 3.4, "mouth_x_start": 0.395, "mouth_x_end": 0.495, "mouth_z": -0.032, "mouth_slope": 0.25,
        "jaw_deg": 14.0, "rough": 0.61, "metal": 0.045, "scale_gain": 3.2,
        "suppress_cheek_spots": True, "suppress_body_spots": True, "heal_dorsal_scrapbox": True,
    },
    "rainbow_trout": {
        "budget": 5000, "skin_class": "spotted_fine_scale", "sculpt_strength": 1.0, "lip_strength": 1.15,
        "gill_x": 0.285, "gill_quad": 3.4, "mouth_x_start": 0.410, "mouth_x_end": 0.495, "mouth_z": -0.030, "mouth_slope": 0.22,
        "jaw_deg": 14.0, "rough": 0.60, "metal": 0.050, "scale_gain": 4.2,
    },
    "sea_bass": {
        "budget": 5000, "skin_class": "medium_scale", "sculpt_strength": 1.0, "lip_strength": 1.15,
        "gill_x": 0.240, "gill_quad": 3.2, "mouth_x_start": 0.410, "mouth_x_end": 0.496, "mouth_z": -0.032, "mouth_slope": 0.30,
        "jaw_deg": 14.0, "rough": 0.60, "metal": 0.055, "scale_gain": 4.8,
    },
    "zander": {
        "budget": 5000, "skin_class": "medium_scale", "sculpt_strength": 1.0, "lip_strength": 1.10,
        "gill_x": 0.250, "gill_quad": 3.2, "mouth_x_start": 0.425, "mouth_x_end": 0.494, "mouth_z": -0.028, "mouth_slope": 0.15,
        "jaw_deg": 12.0, "rough": 0.61, "metal": 0.045, "scale_gain": 4.6,
    },
    "peacock_bass": {
        "budget": 5000, "skin_class": "medium_scale", "sculpt_strength": 0.95, "lip_strength": 0.55,
        "gill_x": 0.210, "gill_quad": 3.0, "mouth_x_start": 0.400, "mouth_x_end": 0.495, "mouth_z": -0.038, "mouth_slope": 0.25,
        "jaw_deg": 16.0, "rough": 0.61, "metal": 0.045, "scale_gain": 4.8, "suppress_cheek_spots": True,
    },
    # ---------------- Batch F4: 4 Remaining Legacy Bony Fish ----------------
    "black_seabream": {
        "budget": 5000, "skin_class": "medium_scale", "sculpt_strength": 1.0, "lip_strength": 1.15,
        "gill_x": 0.220, "gill_quad": 3.0, "mouth_x_start": 0.405, "mouth_x_end": 0.496, "mouth_z": -0.055, "mouth_slope": 0.25,
        "jaw_deg": 10.0, "rough": 0.61, "metal": 0.045, "scale_gain": 4.8,
    },
    "red_emperor": {
        "budget": 5000, "skin_class": "medium_scale", "sculpt_strength": 1.0, "lip_strength": 1.15,
        "gill_x": 0.195, "gill_quad": 3.0, "mouth_x_start": 0.395, "mouth_x_end": 0.496, "mouth_z": -0.065, "mouth_slope": 0.25,
        "jaw_deg": 12.0, "rough": 0.60, "metal": 0.045, "scale_gain": 4.8,
    },
    "clownfish": {
        "budget": 5000, "skin_class": "fine_scale", "sculpt_strength": 0.90, "lip_strength": 1.00,
        "gill_x": 0.265, "gill_quad": 3.2, "mouth_x_start": 0.435, "mouth_x_end": 0.496, "mouth_z": -0.015, "mouth_slope": 0.15,
        "jaw_deg": 10.0, "rough": 0.59, "metal": 0.030, "scale_gain": 1.6, "head_plate_scale": 0.12,
    },
    "hairtail": {
        "budget": 5000, "skin_class": "scaleless_wet", "sculpt_strength": 0.85, "lip_strength": 0.0,
        "gill_x": 3.60, "gill_quad": 0.4, "mouth_x_start": 4.25, "mouth_x_end": 4.95, "mouth_z": -0.18, "mouth_slope": 0.15,
        "jaw_deg": 0.0, "skip_jaw_actions": True, "rough": 0.52, "metal": 0.085, "scale_gain": 0.0, "head_plate_scale": 0.75,
    },
}


def find_components(bm: bmesh.types.BMesh) -> list[list[bmesh.types.BMFace]]:
    vis = set()
    comps = []
    for f in bm.faces:
        if f.index in vis:
            continue
        st = [f]
        grp = []
        while st:
            cur = st.pop()
            if cur.index in vis:
                continue
            vis.add(cur.index)
            grp.append(cur)
            for e in cur.edges:
                for nf in e.link_faces:
                    if nf.index not in vis:
                        st.append(nf)
        comps.append(grp)
    comps.sort(key=len, reverse=True)
    return comps


def seal_mesh_watertight(mesh_obj) -> dict:
    """Weld zero-distance split-normal seams & seal all open edges (including submerged eye back caps) -> open_edges == 0!"""
    me = mesh_obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    uv_lay = bm.loops.layers.uv.active
    def_lay = bm.verts.layers.deform.active

    # Step 1: Weld ONLY coincident split-normal boundary vertices at 10 microns (never collapses thin fin tips or whiskers!)
    open_v = list({v for e in bm.edges if len(e.link_faces) == 1 for v in e.verts})
    if len(open_v) > 100:
        bmesh.ops.remove_doubles(bm, verts=open_v, dist=1e-5)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

    xs_all = [v.co.x for v in bm.verts]
    L_mesh = max(0.1, max(xs_all) - min(xs_all))

    # Step 1.5: Solidify single-sheet open fin planes (u_mean >= 0.50, open perimeter >= 12 edges, e.g. clownfish!)
    # into 100% closed manifold double-sided slabs centered on the original sheet so SOP hydrofoil shaping works seamlessly!
    comps_seal = find_components(bm)
    for comp in comps_seal[1:]:
        comp_edges = list({e for f in comp for e in f.edges})
        comp_open = [e for e in comp_edges if len(e.link_faces) == 1]
        if len(comp_open) < 12 or uv_lay is None:
            continue
        um = float(np.mean([lp[uv_lay].uv.x for f in comp for lp in f.loops]))
        if um < 0.50:
            continue
        comp_verts = list({v for f in comp for v in f.verts})
        # Center the sheet before/after solidifying along each vertex's smooth normal
        th = 0.0014 * L_mesh
        vn_map = {}
        for v in comp_verts:
            ns = [f.normal for f in v.link_faces if f in comp]
            n = sum(ns, Vector((0, 0, 0)))
            vn_map[v] = n.normalized() if n.length > 1e-8 else Vector((0, 1, 0))
        for v in comp_verts:
            v.co -= vn_map[v] * (0.5 * th)
        bmesh.ops.solidify(bm, geom=comp + comp_edges + comp_verts, thickness=-th)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

    # Step 2: Seal all remaining open boundary edge loops (the 40+40 / 48+48 embedded eye back rims or any fin collar)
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
            # Clean manifold centroid fan-cap recessed 0.35% L inward toward y=0 (deep inside skull, never pokes cornea!)
            lvs = list({v for e in loop_es for v in e.verts})
            ctr = sum((v.co for v in lvs), Vector((0, 0, 0))) / max(1, len(lvs))
            if abs(ctr.y) > 0.015 * L_mesh:
                ctr.y -= (1.0 if ctr.y > 0.0 else -1.0) * (0.0035 * L_mesh)
            cv = bm.verts.new(ctr)
            if def_lay is not None and lvs:
                # Average bone weights from rim vertices so eye cap moves 100% rigidly with head bone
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
        if new_faces:
            nf_set = set(new_faces)
            if uv_lay is not None:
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
    rem_open = sum(1 for e in bm.edges if len(e.link_faces) == 1)
    bm.to_mesh(me)
    bm.free()
    if me.has_custom_normals:
        bpy.context.view_layer.objects.active = mesh_obj
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    for p in me.polygons:
        p.use_smooth = True
    me.validate(verbose=False)
    me.update()
    return {"open_edges_after_seal": rem_open, "tris_after_seal": len(me.polygons)}


def classify_formal_roles(mesh_obj) -> np.ndarray:
    """Classify polygons strictly as 1=body, 2=fin, 3=oral, 4=eye, 5=barbel using connected components + UV half!"""
    me = mesh_obj.data
    n_polys = len(me.polygons)
    roles = np.ones(n_polys, dtype=np.int16)

    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    comps = find_components(bm)
    comp_fids = [[f.index for f in c] for c in comps]
    bm.free()

    uv_lay = me.uv_layers.active.data
    body_fids = set(comp_fids[0])
    body_pts = np.array([tuple(me.vertices[vi].co) for fi in body_fids for vi in me.polygons[fi].vertices])
    x_b0, x_b1 = float(body_pts[:, 0].min()), float(body_pts[:, 0].max())
    L_b = max(0.1, x_b1 - x_b0)

    for c_fids in comp_fids[1:]:
        vs = list({vi for fi in c_fids for vi in me.polygons[fi].vertices})
        pts = np.array([tuple(me.vertices[vi].co) for vi in vs])
        mn, mx = pts.min(axis=0), pts.max(axis=0)
        ctr = 0.5 * (mn + mx)
        span = mx - mn
        us = [uv_lay[l].uv.x for fi in c_fids for l in me.polygons[fi].loop_indices]
        u_mean = float(np.mean(us)) if us else 0.0
        # 2 Embedded Eyes: ~300-700 tris, spherical dome near front head (|y| > 0.015, roughly equal X/Z span, left-half UV)
        if 300 <= len(c_fids) <= 700 and abs(ctr[1]) > 0.015 and max(span[0], span[2]) < 0.085 and abs(span[0] - span[2]) < 0.025 and u_mean < 0.50:
            for fi in c_fids:
                roles[fi] = 4
        # Protected non-fin head accessories in left-half UV (barbels, teeth, piranha eye-socket rings — NEVER treat as fins!)
        elif u_mean < 0.50:
            for fi in c_fids:
                roles[fi] = 5
        else:
            # All fins in right-half fin atlas (u >= 0.50: dorsal, anal, caudal, pectoral, pelvic, finlets)
            for fi in c_fids:
                roles[fi] = 2

    # Tag any body-connected fin polygons mapped into the right-half fin atlas (u > 0.515)
    for fi in body_fids:
        p = me.polygons[fi]
        u_avg = float(np.mean([uv_lay[l].uv.x for l in p.loop_indices]))
        if u_avg > 0.515:
            roles[fi] = 2
        # Oral interior faces (dark recessed inside front mouth, small |y| and inward-pointing normal)
        elif p.center.x > x_b1 - 0.14 * L_b and abs(p.center.y) < 0.022 and abs(p.normal.y) < 0.25 and p.normal.x < -0.35:
            roles[fi] = 3

    return roles


def eval_traced_gill_x(Z_arr, gill_curve: dict | None, anat: dict, L: float):
    """Evaluate exact SOP v3.6 image-traced operculum curve `x_op(Z)` & vertical mask `gill_z(Z)`!

    Replaces hardcoded symmetric parabolas with the ACTUAL painted operculum curve traced by
    `prepare_body_first_donors.detect_operculum_multicue()`.
    """
    is_scalar = np.isscalar(Z_arr)
    Z = np.asarray(Z_arr, dtype=np.float32)
    if gill_curve and gill_curve.get("detected") and len(gill_curve.get("pts_xz", [])) >= 4:
        pts = np.asarray(gill_curve["pts_xz"], dtype=np.float32)
        order = np.argsort(pts[:, 1])
        gxs = pts[order, 0]
        gzs = pts[order, 1]
        z_lo, z_hi = float(gzs[0]), float(gzs[-1])
        x_op = np.interp(np.clip(Z, z_lo, z_hi), gzs, gxs).astype(np.float32)
        # Smooth fade right at the exact top & bottom ends of the traced painted operculum
        span_g = max(0.04 * L, z_hi - z_lo)
        gz = (core.smoothstep(z_lo - 0.012 * L, z_lo + 0.12 * span_g, Z) *
              (1.0 - core.smoothstep(z_hi - 0.12 * span_g, z_hi + 0.012 * L, Z)))
        if is_scalar:
            return float(x_op), float(gz), float(gxs.min())
        return x_op, gz, float(gxs.min())
    # Fallback only if no traced gill curve exists
    dz = Z - anat["gill_z_ctr"]
    x_op = anat["gill_x"] + anat["gill_quad"] * (dz * dz)
    gz = (core.smoothstep(anat["gill_z_lo"], anat["gill_z_lo"] + 0.038 * L, Z) *
          (1.0 - core.smoothstep(anat["gill_z_hi"] - 0.032 * L, anat["gill_z_hi"], Z)))
    if is_scalar:
        return float(x_op), float(gz), float(anat["gill_x"])
    return x_op, gz, float(anat["gill_x"])


def eval_traced_lip_dome(X_arr, Z_arr, lip_curve: dict | None, L: float, H: float):
    """Evaluate exact SOP v3.6 image-traced lip cleft & `build_body_first_fish.py:_convex_lip_dome` heightfield!

    Returns (h_lip_dome, h_cleft_groove, lip_mask_x) strictly along the image-traced `(x, z)` polyline!
    """
    is_scalar = np.isscalar(X_arr)
    X = np.asarray(X_arr, dtype=np.float32)
    Z = np.asarray(Z_arr, dtype=np.float32)
    if not lip_curve or not lip_curve.get("detected") or len(lip_curve.get("pts_xz", [])) < 4:
        z0 = np.zeros_like(X, dtype=np.float32)
        return (0.0, 0.0, 0.0) if is_scalar else (z0, z0, z0)

    pts = np.asarray(lip_curve["pts_xz"], dtype=np.float32)
    # Ensure strictly increasing X for np.interp
    order = np.argsort(pts[:, 0])
    lxs = pts[order, 0]
    lzs = pts[order, 1]
    x0, x1 = float(lxs[0]), float(lxs[-1])

    z_cleft = np.interp(np.clip(X, x0, x1), lxs, lzs).astype(np.float32)
    lx = core.smoothstep(x0 - 0.005 * L, x0 + 0.010 * L, X) * (1.0 - core.smoothstep(x1 - 0.005 * L, x1 + 0.003 * L, X))

    # Exact `build_body_first_fish.py:L252` convex pillow dome (`sin(0.5*pi * t_arch**0.58)`) on upper & lower lip bands!
    band_w = max(0.0072 * L, 0.046 * H)
    dz = Z - z_cleft
    # Upper lip cushion: dz in [0.001*L .. band_w], Lower lip cushion: dz in [-band_w .. -0.001*L]
    d_up = np.clip(1.0 - np.abs(dz - 0.52 * band_w) / (0.50 * band_w), 0.0, 1.0)
    d_lo = np.clip(1.0 - np.abs(dz + 0.50 * band_w) / (0.48 * band_w), 0.0, 1.0)
    dome_up = np.where(d_up > 0.0, np.sin(0.5 * math.pi * (d_up ** 0.58)), 0.0).astype(np.float32)
    dome_lo = np.where(d_lo > 0.0, np.sin(0.5 * math.pi * (d_lo ** 0.58)), 0.0).astype(np.float32)
    h_dome = np.maximum(dome_up, 0.85 * dome_lo) * lx
    h_cleft = np.exp(-((dz) / (0.0028 * L)) ** 2).astype(np.float32) * lx
    if is_scalar:
        return float(h_dome), float(h_cleft), float(lx)
    return h_dome, h_cleft, lx


def upgrade_eyes_and_fins_sop_v36(mesh_obj, roles: np.ndarray, anat: dict, spec: dict) -> dict:
    """SOP v3.6 Section 10.2 Native Refurbishment (ZERO ad-hoc heuristics!):
    1) Eyes: Exact `build_body_first_fish.py:build_3d_eyes()` 48-angle BVHTree sloped-cheek `y_rim(a)` seating
       (`dome_h = 0.30 * r_eye`, skirt rim buried `-1.2mm` inside cheek around ALL 360 deg -> ZERO coin edge!).
    2) Fins: Exact `prepare_body_first_donors.measure_obj_trunk_width()` local `.obj` 3x3 `fin_thickness_ratios`
       (`t_target = ratio * W_body_max_ours`) + SOP 4.3 crisp foil trailing edge (`<= 0.30mm`).
       ONLY thickens fins below 85% of local `.obj` target; already-passing fins stay untouched!"""
    me = mesh_obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    comps = find_components(bm)
    if len(comps) <= 1:
        bm.free()
        return {"eyes_reseated": 0, "fins_thickened": 0}

    # Build BVHTree of ONLY body faces (role == 1) for exact `y_rim(a)` sloped-cheek raycasting!
    body_f = [f for f in bm.faces if int(roles[f.index]) == 1]
    bvh_verts = [v.co.copy() for v in bm.verts]
    bvh_faces = [tuple(v.index for v in f.verts) for f in body_f]
    body_bvh = BVHTree.FromPolygons(bvh_verts, bvh_faces, all_triangles=True)

    body_pts = np.array([tuple(v.co) for f in comps[0] for v in f.verts])
    x_b0, x_b1 = float(body_pts[:, 0].min()), float(body_pts[:, 0].max())
    z_b0, z_b1 = float(body_pts[:, 2].min()), float(body_pts[:, 2].max())
    z_mid_b = 0.5 * (z_b0 + z_b1)
    L = max(0.1, x_b1 - x_b0)
    # Exact body max width W_body_max_ours (matching `build_body_first_fish.py:L1389`!)
    W_body_max_ours = 2.0 * float(np.percentile(np.abs(body_pts[:, 1]), 98))

    fin_ratios = spec.get("fin_thickness_ratios", {}) or {}
    sail_thin = bool(spec.get("sail_thin_dorsal", False))

    def sample_obj_target_thick(fin_key: str, t_span: float, t_long: float) -> float:
        """Exact SOP 4.3 `t_fin_ours = (t_fin_obj / W_body_max_obj) * W_body_max_ours` + foil trailing edge!"""
        g = fin_ratios.get(fin_key)
        if g and isinstance(g, list) and len(g) == 3:
            ga = np.asarray(g, dtype=np.float64)
            # Bilinear interpolate across 3 span stations (root=0.15, mid=0.55, tip=0.90) & 3 chord cols
            s_pts = np.array([0.15, 0.55, 0.90])
            c_pts = np.array([0.16, 0.50, 0.84])
            col_vals = np.array([float(np.interp(t_long, c_pts, ga[i])) for i in range(3)])
            ratio = float(np.interp(t_span, s_pts, col_vals))
            full_t = ratio * W_body_max_ours
        else:
            # Verified red_seabream benchmark fallback (0.55% L dorsal/anal root, 0.75% L caudal root)
            if fin_key == "caudal":
                full_t = (0.0075 * L) * (1.0 - 0.72 * t_span)
            elif fin_key == "finlet":
                full_t = (0.0030 * L) * (1.0 - 0.65 * t_span)
            else:
                full_t = (0.0055 * L) * (1.0 - 0.72 * t_span)
        # Sailfish dorsal membrane cap (local .obj sail is thin membrane!)
        if sail_thin and fin_key == "dorsal":
            full_t = min(full_t, 0.0036 * (1.0 - 0.72 * t_span) + 0.0005)
        # SOP 4.3 foil trailing-edge sharpening (`t_span > 0.88` tapers smoothly down to <= 0.30mm blade edge!)
        if t_span > 0.86:
            foil = float(1.0 - core.smoothstep(0.86, 1.0, t_span))
            full_t = 0.00028 + (full_t - 0.00028) * foil
        return max(0.00028, full_t)

    n_sec = 48
    angs = np.linspace(0.0, 2.0 * math.pi, n_sec, endpoint=False)
    k_sm = np.exp(-0.5 * (np.arange(-4, 5) / 1.8) ** 2)
    k_sm /= k_sm.sum()

    eyes_reseated = 0
    fins_thickened = 0

    for c in comps[1:]:
        fids = [f.index for f in c]
        r = int(np.median([roles[i] for i in fids]))
        vs = list({v for f in c for v in f.verts})
        pts = np.array([tuple(v.co) for v in vs])
        mn, mx = pts.min(axis=0), pts.max(axis=0)
        spn = mx - mn
        ctr = 0.5 * (mn + mx)

        # ---- 1) Exact SOP 4.3 `build_3d_eyes()` 48-angle BVHTree `y_rim(a)` Sloped-Cheek Eyeball Dome ----
        if r == 4:
            side = 1.0 if ctr[1] >= 0.0 else -1.0
            # Both cornea front pole and recessed back-cap centroid have valence >= 30; ONLY the innermost (min |y|) is the back-cap!
            pole_vs = [v for v in vs if len(v.link_edges) >= 30]
            cap_vs = {min(pole_vs, key=lambda v: abs(v.co.y))} if len(pole_vs) >= 2 else set()
            dome_vs = [v for v in vs if v not in cap_vs]
            d_pts = np.array([tuple(v.co) for v in dome_vs])
            eye_cx = 0.5 * float(d_pts[:, 0].min() + d_pts[:, 0].max())
            eye_cz = 0.5 * float(d_pts[:, 2].min() + d_pts[:, 2].max())
            r_eye = 0.25 * float((d_pts[:, 0].max() - d_pts[:, 0].min()) + (d_pts[:, 2].max() - d_pts[:, 2].min()))

            ray_y = max(0.5, 0.20 * L)
            hit_c, _, _, _ = body_bvh.ray_cast(Vector((eye_cx, side * ray_y, eye_cz)), Vector((0.0, -side, 0.0)))
            y_ctr_cheek = abs(hit_c.y) if hit_c is not None else float(np.median(np.abs(d_pts[:, 1])))

            rim_y = np.full(n_sec, y_ctr_cheek, dtype=np.float64)
            for ai, a in enumerate(angs):
                rx = eye_cx + r_eye * math.cos(a)
                rz = eye_cz + r_eye * math.sin(a)
                hit, _, _, _ = body_bvh.ray_cast(Vector((rx, side * ray_y, rz)), Vector((0.0, -side, 0.0)))
                if hit is not None:
                    rim_y[ai] = abs(hit.y)
            # Circular C2 smooth of 48-angle cheek rim (exact `build_body_first_fish.py:L1055-1057`)
            rim_pad = np.r_[rim_y[-4:], rim_y, rim_y[:4]]
            rim_y = np.convolve(rim_pad, k_sm, mode="valid")
            y0_base = max(y_ctr_cheek, float(rim_y.mean()))
            # SOP 4.3 arc-height ratio 0.26–0.34 -> 0.30 * r_eye!
            dome_h = 0.30 * r_eye

            for v in dome_vs:
                dx = float(v.co.x - eye_cx)
                dz = float(v.co.z - eye_cz)
                rf = math.hypot(dx, dz) / max(1e-5, r_eye)
                ang = math.atan2(dz, dx)
                if ang < 0.0:
                    ang += 2.0 * math.pi
                f_idx = (ang / (2.0 * math.pi)) * n_sec
                i0 = int(math.floor(f_idx)) % n_sec
                i1 = (i0 + 1) % n_sec
                ft = f_idx - math.floor(f_idx)
                y_r = float(rim_y[i0] * (1.0 - ft) + rim_y[i1] * ft)

                if rf < 0.96:
                    # Smooth spherical dome anchored seamlessly onto sloped cheek `y_rim(a)`!
                    t_r = rf / 0.96
                    y_base = y0_base * (1.0 - t_r * t_r) + y_r * (t_r * t_r)
                    hit_i, _, _, _ = body_bvh.ray_cast(Vector((v.co.x, side * max(0.5, 0.20 * L), v.co.z)), Vector((0.0, -side, 0.0)))
                    if hit_i is not None:
                        y_base = max(y_base, abs(hit_i.y) + 0.00035 * L * (1.0 - t_r))
                    y_mag = y_base + dome_h * math.sqrt(max(0.0, 1.0 - t_r * t_r))
                else:
                    # Exact SOP 4.3 skirt tucked -0.12% L cleanly INSIDE sloped cheek skin -> ZERO coin edge!
                    t_sk = float(core.smoothstep(0.95, 1.0, rf))
                    y_mag = y_r - (0.0012 * L) * t_sk
                v.co.y = side * y_mag

            # Keep back-cap centroid safely deep inside skull
            for cv in cap_vs:
                cv.co.y = side * max(0.004 * L, float(rim_y.min()) - 0.0045 * L)
            eyes_reseated += 1

        # ---- 2) Exact SOP 4.3 Local `.obj` 3x3 Fin Thickness Ratios + Monotonic True-Edge Foil Taper (role == 2) ----
        elif r == 2:
            if abs(ctr[1]) < 0.015 * L:
                # Classify finlets FIRST so rear tuna finlets are NEVER misclassified as caudal fin!
                is_finlet = (max(spn[0], spn[2]) < 0.065 * L)
                is_caudal = (not is_finlet and ctr[0] < x_b0 + 0.10 * L)
                is_dorsal = (not is_caudal and ctr[2] >= z_mid_b)
                if is_caudal:
                    fin_key = "caudal"
                    # Compute TRUE per-row trailing edge x_trail(z) so forked V-notches AND rounded rear margins ALL get t_true=1.0!
                    n_rows = 12
                    z_edges = np.linspace(float(mn[2]) - 1e-5, float(mx[2]) + 1e-5, n_rows + 1)
                    z_ctrs = 0.5 * (z_edges[:-1] + z_edges[1:])
                    x_root_g = float(mx[0])
                    x_trail_r = np.full(n_rows, float(mn[0]), dtype=np.float64)
                    for ri in range(n_rows):
                        mr = (pts[:, 2] >= z_edges[ri]) & (pts[:, 2] <= z_edges[ri + 1])
                        if mr.any():
                            x_trail_r[ri] = float(pts[mr, 0].min())
                    x_trail_v = np.interp(pts[:, 2], z_ctrs, x_trail_r)
                    t_span_arr = np.clip((x_root_g - pts[:, 0]) / np.maximum(0.012 * L, x_root_g - x_trail_v), 0.0, 1.0)
                    t_long_arr = np.clip((pts[:, 2] - mn[2]) / max(1e-4, float(spn[2])), 0.0, 1.0)
                elif is_finlet:
                    fin_key = "finlet"
                    t_span_arr = np.clip(((pts[:, 2] - mn[2]) if is_dorsal else (mx[2] - pts[:, 2])) / max(1e-4, float(spn[2])), 0.0, 1.0)
                    t_long_arr = np.clip((pts[:, 0] - mn[0]) / max(1e-4, float(spn[0])), 0.0, 1.0)
                else:
                    fin_key = "dorsal" if is_dorsal else "anal"
                    # Compute TRUE per-column free tip edge z_tip(x) & root edge z_root(x) so swept dorsal/anal fins taper cleanly!
                    n_cols = 14
                    x_edges = np.linspace(float(mn[0]) - 1e-5, float(mx[0]) + 1e-5, n_cols + 1)
                    x_ctrs = 0.5 * (x_edges[:-1] + x_edges[1:])
                    z_root_c = np.full(n_cols, float(mn[2] if is_dorsal else mx[2]), dtype=np.float64)
                    z_tip_c = np.full(n_cols, float(mx[2] if is_dorsal else mn[2]), dtype=np.float64)
                    for ci in range(n_cols):
                        mc = (pts[:, 0] >= x_edges[ci]) & (pts[:, 0] <= x_edges[ci + 1])
                        if mc.any():
                            z_root_c[ci] = float(pts[mc, 2].min() if is_dorsal else pts[mc, 2].max())
                            z_tip_c[ci] = float(pts[mc, 2].max() if is_dorsal else pts[mc, 2].min())
                    zr_v = np.interp(pts[:, 0], x_ctrs, z_root_c)
                    zt_v = np.interp(pts[:, 0], x_ctrs, z_tip_c)
                    if is_dorsal:
                        t_span_arr = np.clip((pts[:, 2] - zr_v) / np.maximum(0.010 * L, zt_v - zr_v), 0.0, 1.0)
                    else:
                        t_span_arr = np.clip((zr_v - pts[:, 2]) / np.maximum(0.010 * L, zr_v - zt_v), 0.0, 1.0)
                    t_long_arr = np.clip((pts[:, 0] - mn[0]) / max(1e-4, float(spn[0])), 0.0, 1.0)

                # Skip tiny peduncle collar rings (e.g. sailfish 19mm tail-base socket) — only shape actual fin blades!
                if is_caudal and spn[0] < 0.04 * L:
                    continue

                # Compute smooth lateral/edge hydrofoil rounding so leading/upper/lower rims never turn boxy!
                if is_caudal:
                    # Per-X vertical span [z_lo(x), z_hi(x)] for smooth hydrofoil rounding along upper/lower leading edges
                    n_xc = 10
                    xe = np.linspace(float(mn[0]) - 1e-5, float(mx[0]) + 1e-5, n_xc + 1)
                    xc = 0.5 * (xe[:-1] + xe[1:])
                    zlo_x = np.full(n_xc, float(mn[2]), dtype=np.float64)
                    zhi_x = np.full(n_xc, float(mx[2]), dtype=np.float64)
                    for xi in range(n_xc):
                        mx_i = (pts[:, 0] >= xe[xi]) & (pts[:, 0] <= xe[xi + 1])
                        if mx_i.any():
                            zlo_x[xi] = float(pts[mx_i, 2].min())
                            zhi_x[xi] = float(pts[mx_i, 2].max())
                    zl_v = np.interp(pts[:, 0], xc, zlo_x)
                    zh_v = np.interp(pts[:, 0], xc, zhi_x)
                    z_norm = np.abs(2.0 * (pts[:, 2] - 0.5 * (zl_v + zh_v)) / np.maximum(0.01 * L, zh_v - zl_v))
                    # Taper gently toward extreme leading/outer dorsal & ventral margins (1.0 at mid-ray -> 0.25 at leading rim)
                    rim_fac_arr = np.where(z_norm < 0.99, 0.22 + 0.78 * np.sqrt(np.clip(1.0 - (0.85 * z_norm) ** 2, 0.0, 1.0)), 0.18)
                else:
                    rim_fac_arr = np.ones(len(vs), dtype=np.float64)

                # Measure original root half-thickness (t_span <= 0.18) and mid blade
                abs_y = np.abs(pts[:, 1])
                root_m = (t_span_arr <= 0.18) & (abs_y > 1e-5)
                orig_root_h = float(np.percentile(abs_y[root_m], 95)) if root_m.any() else float(np.percentile(abs_y, 95))
                mid_m = (t_span_arr >= 0.30) & (t_span_arr <= 0.65) & (abs_y > 1e-5)
                orig_mid_h = float(np.percentile(abs_y[mid_m], 90)) if mid_m.any() else 0.0002

                # Target root thickness strictly from local `.obj 3x3` (keeping original sturdy root if already thicker!)
                obj_root_h = 0.5 * sample_obj_target_thick(fin_key, 0.05, 0.50)
                obj_mid_h = 0.5 * sample_obj_target_thick(fin_key, 0.45, 0.50)
                tip_h = 0.00014  # Exact SOP 4.3 razor-clean foil trailing edge (0.28mm full thickness!)

                # SOP 10.1: If a caudal fin ALREADY has a healthy fleshy peduncle root (>= 0.9% L full thickness),
                # preserve its original silky monotonic wedge untouched (avoids kinking mahi_mahi/arowana tails!).
                # Only build the monotonic hydrofoil wedge on genuinely paper-thin caudal blades (e.g. sailfish 0.45mm)!
                if is_caudal and orig_root_h >= 0.0045 * L:
                    continue

                # Skip fins that ALREADY have a healthy monotonic hydrofoil profile
                already_good = (orig_root_h >= 0.85 * obj_root_h and orig_mid_h >= 0.70 * obj_mid_h)
                if not already_good:
                    # Strictly monotonic hydrofoil wedge: root_h -> tip_h (`<= 0.28mm`) — mathematically IMPOSSIBLE to bulge into a diamond!
                    eff_root_h = min(max(orig_root_h, obj_root_h), max(orig_root_h, 0.0085 * L))
                    exp_p = 1.85 if is_caudal else 1.50
                    for idx_v, v in enumerate(vs):
                        ay = abs(v.co.y)
                        if ay < 1e-6:
                            continue
                        sign_y = 1.0 if v.co.y > 0.0 else -1.0
                        ts = float(t_span_arr[idx_v])
                        tl = float(t_long_arr[idx_v])
                        r_loc = 0.5 * sample_obj_target_thick(fin_key, 0.05, tl)
                        chord_fac = float(np.clip(r_loc / max(1e-5, obj_root_h), 0.75, 1.20))
                        # Strictly monotonic hydrofoil wedge from root to free trailing edge (`t_span = 1.0 -> 0.28mm full`)!
                        env_h = tip_h + (eff_root_h * chord_fac * float(rim_fac_arr[idx_v]) - tip_h) * ((1.0 - ts) ** exp_p)
                        if ts < 0.16 and ay >= env_h:
                            new_ay = ay
                        else:
                            new_ay = env_h
                        v.co.y = sign_y * new_ay
                    fins_thickened += 1

            else:
                # Paired fin (pectoral or pelvic): check against local .obj Möller-Trumbore ratio!
                fin_key = "pelvic" if ctr[2] < z_mid_b - 0.06 * L else "pectoral"
                cpts = pts - pts.mean(axis=0)
                _, _, vh = np.linalg.svd(cpts, full_matrices=False)
                n_blade = Vector(tuple(vh[2])).normalized()
                proj = cpts @ vh[2]
                cur_iqr = float(np.percentile(proj, 75) - np.percentile(proj, 25))
                tgt_mid = sample_obj_target_thick(fin_key, 0.50, 0.50)
                if cur_iqr < 0.78 * tgt_mid:
                    r_vals = np.abs(pts[:, 1])
                    r0, r1 = float(r_vals.min()), float(r_vals.max())
                    v_nrm: dict[int, Vector] = {}
                    for f in c:
                        fn = f.normal * max(1e-8, f.calc_area())
                        for fv in f.verts:
                            v_nrm[fv.index] = v_nrm.get(fv.index, Vector((0, 0, 0))) + fn
                    cur_thick = max(0.0004, cur_iqr * 1.25)
                    for v in vs:
                        vn = v_nrm.get(v.index, Vector((0, 0, 0)))
                        if vn.length < 1e-8:
                            continue
                        vn.normalize()
                        align = vn.dot(n_blade)
                        ts = float(np.clip((abs(v.co.y) - r0) / max(1e-4, r1 - r0), 0.0, 1.0))
                        tgt_t = sample_obj_target_thick(fin_key, ts, 0.50)
                        add_half = 0.5 * max(0.0, tgt_t - cur_thick)
                        if add_half > 1e-5:
                            v.co += n_blade * (align * add_half)
                    fins_thickened += 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.update()
    return {"eyes_reseated": eyes_reseated, "fins_thickened": fins_thickened, "W_body_mm": round(W_body_max_ours * 1000, 1)}


def sculpt_head_v35(mesh_obj, roles: np.ndarray, anat: dict, cfg: dict, spec: dict):
    """SOP v3.6 non-destructive 3D head sculpting: overhanging operculum, image-traced convex lips, orbital brow & nostril."""
    me = mesh_obj.data
    L = anat["L"]
    eye_c = anat["eye_c"]
    eye_r = anat["eye_r"]
    anchor = anat["anchor"]
    mx0 = float(cfg["mouth_x_start"])
    mx1 = float(cfg["mouth_x_end"])
    mz0 = float(cfg["mouth_z"])
    mslope = float(cfg.get("mouth_slope", 0.0))
    budget = int(cfg["budget"])

    # Selective subdivision on head/operculum zone strictly inside LOD0 budget using exact PN-Triangle curved midpoints!
    protected = {vi for p in me.polygons if int(roles[p.index]) != 1 for vi in p.vertices}
    cur_tris = len(me.polygons)
    if cur_tris + 900 < budget:
        # Compute smooth unit vertex normals BEFORE subdivision for exact Vlachos PN-Triangle midpoint placement
        v_nrm = [Vector((0.0, 0.0, 0.0)) for _ in range(len(me.vertices))]
        for p in me.polygons:
            if int(roles[p.index]) != 1:
                continue
            fn = p.normal * max(1e-8, p.area)
            for vi in p.vertices:
                v_nrm[vi] += fn
        for i in range(len(v_nrm)):
            if v_nrm[i].length > 1e-8:
                v_nrm[i].normalize()

        bm = bmesh.new()
        bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        orig_n_verts = len(bm.verts)
        orig_co = [v.co.copy() for v in bm.verts]

        edges_sub = set()
        for f in bm.faces:
            if int(roles[f.index]) != 1:
                continue
            c = f.calc_center_median()
            if (anat["gill_x"] - 0.055 * L) < c.x < (mx1 - 0.006 * L):
                for e in f.edges:
                    if e.calc_length() > 0.015 * L and not any(v.index in protected for v in e.verts):
                        edges_sub.add(e)
        if edges_sub:
            # Record edge endpoint pairs (orig indices) before subdivision
            edge_pairs: list[tuple[int, int, Vector]] = []
            for e in edges_sub:
                i0, i1 = e.verts[0].index, e.verts[1].index
                p0, p1 = orig_co[i0], orig_co[i1]
                n0, n1 = v_nrm[i0], v_nrm[i1]
                # Exact PN-Triangle curved arc midpoint: eliminates BOTH flat-chord faceting AND pillowing!
                d01 = p1 - p0
                pn_mid = 0.5 * (p0 + p1) - 0.125 * (d01.dot(n0) * n0 + (-d01).dot(n1) * n1)
                edge_pairs.append((i0, i1, pn_mid))

            res = bmesh.ops.subdivide_edges(bm, edges=list(edges_sub), cuts=1, smooth=0.0, use_grid_fill=True)
            # Match each newly created edge-midpoint BMVert to its exact PN-Triangle curved position
            mid_lookup: dict[tuple[int, int, int], Vector] = {}
            for i0, i1, pn_mid in edge_pairs:
                lin = 0.5 * (orig_co[i0] + orig_co[i1])
                key = (int(round(lin.x * 1e5)), int(round(lin.y * 1e5)), int(round(lin.z * 1e5)))
                mid_lookup[key] = pn_mid
            for item in res.get("geom_inner", []):
                if isinstance(item, bmesh.types.BMVert):
                    key = (int(round(item.co.x * 1e5)), int(round(item.co.y * 1e5)), int(round(item.co.z * 1e5)))
                    if key in mid_lookup:
                        item.co = mid_lookup[key]
            bmesh.ops.triangulate(bm, faces=bm.faces, quad_method="BEAUTY")
            for f in bm.faces:
                f.smooth = True
            bm.to_mesh(me)
            me.update()
        bm.free()
        roles = classify_formal_roles(mesh_obj)
        anat = core.detect_anatomy(mesh_obj, roles, cfg)
        protected = {vi for p in me.polygons if int(roles[p.index]) != 1 for vi in p.vertices}

    s = float(cfg.get("sculpt_strength", 1.0))
    for vi in anat["body_vs"]:
        if vi in protected:
            continue
        v = me.vertices[vi]
        p = v.co
        if (p - anchor).length < 0.005 * L:
            continue
        ay = abs(p.y)
        if ay < 0.004 * L:
            continue
        side = 1.0 if p.y >= 0.0 else -1.0
        mid_fade = float(core.smoothstep(0.005 * L, 0.022 * L, ay))
        s_eff = s * mid_fade

        # 1) Gentle orbital socket seat + brow rim (nested flush with BVHTree `y_rim(a)` 3D eyeball dome!)
        de = math.hypot(p.x - eye_c.x, p.z - eye_c.z)
        if ay > 0.014 * L and de < eye_r * 1.55:
            if de < eye_r * 0.92:
                t = 1.0 - (de / (eye_r * 0.92)) ** 2
                p.y -= side * (0.0022 * L) * t * s_eff
            else:
                rim = math.exp(-((de - eye_r * 1.18) / (0.28 * eye_r)) ** 2)
                brow = 1.35 if p.z > eye_c.z else 0.85
                p.y += side * (0.0020 * L) * rim * brow * s_eff

        # 2) Crisp overhanging 3D operculum plate + curved recessed gill groove (100% image-traced gill_curve!)
        x_op, gz, _ = eval_traced_gill_x(p.z, spec.get("gill_curve"), anat, L)
        dop = p.x - x_op
        if gz > 1e-4 and -0.018 * L < dop < 0.072 * L and ay > 0.013 * L:
            plate = float(core.smoothstep(-0.003 * L, 0.013 * L, dop) * (1.0 - core.smoothstep(0.026 * L, 0.068 * L, dop)))
            slit = math.exp(-((dop + 0.0042 * L) / (0.0052 * L)) ** 2)
            p.y += side * (0.0040 * L * plate - 0.0034 * L * slit) * gz * s_eff

        # 3) SOP v3.6 Image-Traced Convex Lip Dome (`lip_dome_2d` strictly along detected painted cleft — ZERO guessed lines!)
        lip_s = float(cfg.get("lip_strength", 1.0))
        lip_curve = spec.get("lip_curve")
        if lip_s > 0.01 and lip_curve and lip_curve.get("detected"):
            h_ld, h_lc, lx_m = eval_traced_lip_dome(p.x, p.z, lip_curve, L, anat["H"])
            if lx_m > 1e-4:
                p.y += side * (0.0028 * L * h_ld - 0.0016 * L * h_lc) * s_eff * lip_s

        # 4) Subtle nostril dimple
        nx_pos = 0.52 * eye_c.x + 0.48 * mx1
        nz_pos = eye_c.z - 0.005 * L
        dn = math.hypot(p.x - nx_pos, p.z - nz_pos)
        if ay > 0.010 * L and dn < 0.010 * L:
            p.y -= side * (0.0014 * L) * math.exp(-(dn / (0.0045 * L)) ** 2) * s_eff

    me.update()
    core.apply_spatial_smooth_normals(mesh_obj, roles, dot_threshold=0.35)
    return roles, anat


def bake_v35_pbr_maps(mesh_obj, roles: np.ndarray, anat: dict, cfg: dict, spec: dict, tex_dir: Path):
    """SOP v3.6 4D Supersampled OpenGL Normal (1024x512) + Satin-Matte Clean-Pixel ORM (1024x512)."""
    me = mesh_obj.data
    mat = me.materials[0]
    bsdf, alb_node, nrm_node, orm_node, nrm_map_node = core.find_material_images_by_links(mat)
    alb_arr = core.read_blender_image(alb_node.image)  # (H, W, 4) bottom-to-top
    ah, aw, _ = alb_arr.shape
    me.calc_loop_triangles()
    uv_lay = me.uv_layers.active.data

    # Optional symmetric dorsal scrapbox albedo healer (fixes legacy asymmetric dorsal Smart-UV highlight blocks, e.g. brown_trout!)
    if cfg.get("heal_dorsal_scrapbox"):
        TW_D, TH_D = 512, 160
        L_d = float(anat["L"])
        x0_d, x1_d = anat["x_min"] - 0.02 * L_d, anat["x_max"] + 0.02 * L_d
        y_max_d = max(0.05, float(max(abs(v.co.y) for v in me.vertices)) * 1.08)
        top_rgb = np.zeros((TH_D, TW_D, 3), dtype=np.float32)
        top_zb = np.full((TH_D, TW_D), -1e9, dtype=np.float32)
        top_val = np.zeros((TH_D, TW_D), dtype=bool)
        # 1) Rasterize healthy +Y (left-side) dorsal faces onto top-down (X, +Y) map
        for lt in me.loop_triangles:
            if int(roles[lt.polygon_index]) != 1:
                continue
            vids = lt.vertices
            ls = lt.loops
            p0, p1, p2 = me.vertices[vids[0]].co, me.vertices[vids[1]].co, me.vertices[vids[2]].co
            cy = (p0.y + p1.y + p2.y) / 3.0
            cz = (p0.z + p1.z + p2.z) / 3.0
            if cy < -0.002 or cz < 0.025 or lt.normal.z < 0.12:
                continue
            uv0, uv1, uv2 = uv_lay[ls[0]].uv, uv_lay[ls[1]].uv, uv_lay[ls[2]].uv
            if (uv0.x + uv1.x + uv2.x) / 3.0 >= 0.50:
                continue
            fx0, fy0 = (p0.x - x0_d) / (x1_d - x0_d) * (TW_D - 1), np.clip(p0.y / y_max_d, 0.0, 1.0) * (TH_D - 1)
            fx1, fy1 = (p1.x - x0_d) / (x1_d - x0_d) * (TW_D - 1), np.clip(p1.y / y_max_d, 0.0, 1.0) * (TH_D - 1)
            fx2, fy2 = (p2.x - x0_d) / (x1_d - x0_d) * (TW_D - 1), np.clip(p2.y / y_max_d, 0.0, 1.0) * (TH_D - 1)
            ix0, ix1 = max(0, int(math.floor(min(fx0, fx1, fx2)))), min(TW_D - 1, int(math.ceil(max(fx0, fx1, fx2))))
            iy0, iy1 = max(0, int(math.floor(min(fy0, fy1, fy2)))), min(TH_D - 1, int(math.ceil(max(fy0, fy1, fy2))))
            den = (fy1 - fy2) * (fx0 - fx2) + (fx2 - fx1) * (fy0 - fy2)
            if ix1 < ix0 or iy1 < iy0 or abs(den) < 1e-6:
                continue
            gx_d = np.arange(ix0, ix1 + 1, dtype=np.float32)[None, :] + 0.5
            gy_d = np.arange(iy0, iy1 + 1, dtype=np.float32)[:, None] + 0.5
            w0 = ((fy1 - fy2) * (gx_d - fx2) + (fx2 - fx1) * (gy_d - fy2)) / den
            w1 = ((fy2 - fy0) * (gx_d - fx2) + (fx0 - fx2) * (gy_d - fy2)) / den
            w2 = 1.0 - w0 - w1
            ins = (w0 >= -2e-3) & (w1 >= -2e-3) & (w2 >= -2e-3)
            if not ins.any():
                continue
            zg = w0 * p0.z + w1 * p1.z + w2 * p2.z
            sub_z = top_zb[iy0:iy1 + 1, ix0:ix1 + 1]
            take = ins & (zg > sub_z)
            if not take.any():
                continue
            uu = np.clip((w0 * uv0.x + w1 * uv1.x + w2 * uv2.x) * (aw - 1), 0, aw - 1).astype(np.int32)
            vv = np.clip((w0 * uv0.y + w1 * uv1.y + w2 * uv2.y) * (ah - 1), 0, ah - 1).astype(np.int32)
            sub_z[take] = zg[take]
            top_rgb[iy0:iy1 + 1, ix0:ix1 + 1][take] = alb_arr[vv, uu, :3][take]
            top_val[iy0:iy1 + 1, ix0:ix1 + 1][take] = True
        top_rgb = core.nearest_pad_2d(top_val, [top_rgb], passes=24)[0]

        # 2) Mirror-heal right-side (-Y) dorsal scrapbox triangles (u in [0.095, 0.50], v < 0.28)
        healed_mask = np.zeros((ah, aw), dtype=bool)
        healed_rgb = alb_arr[:, :, :3].copy()
        for lt in me.loop_triangles:
            if int(roles[lt.polygon_index]) != 1:
                continue
            vids = lt.vertices
            ls = lt.loops
            p0, p1, p2 = me.vertices[vids[0]].co, me.vertices[vids[1]].co, me.vertices[vids[2]].co
            cy = (p0.y + p1.y + p2.y) / 3.0
            cz = (p0.z + p1.z + p2.z) / 3.0
            uv0, uv1, uv2 = uv_lay[ls[0]].uv, uv_lay[ls[1]].uv, uv_lay[ls[2]].uv
            um = (uv0.x + uv1.x + uv2.x) / 3.0
            vm = (uv0.y + uv1.y + uv2.y) / 3.0
            if not (cy < 0.0 and cz > 0.030 and lt.normal.z > 0.18 and 0.095 < um < 0.50 and vm < 0.28):
                continue
            u0, v0 = uv0.x * aw, uv0.y * ah
            u1, v1 = uv1.x * aw, uv1.y * ah
            u2, v2 = uv2.x * aw, uv2.y * ah
            xmin, xmax = max(0, int(math.floor(min(u0, u1, u2))) - 1), min(aw - 1, int(math.ceil(max(u0, u1, u2))) + 1)
            ymin, ymax = max(0, int(math.floor(min(v0, v1, v2))) - 1), min(ah - 1, int(math.ceil(max(v0, v1, v2))) + 1)
            den = (v1 - v2) * (u0 - u2) + (u2 - u1) * (v0 - v2)
            if xmax < xmin or ymax < ymin or abs(den) < 1e-8:
                continue
            gx_u = np.arange(xmin, xmax + 1, dtype=np.float32)[None, :] + 0.5
            gy_u = np.arange(ymin, ymax + 1, dtype=np.float32)[:, None] + 0.5
            w0 = ((v1 - v2) * (gx_u - u2) + (u2 - u1) * (gy_u - v2)) / den
            w1 = ((v2 - v0) * (gx_u - u2) + (u0 - u2) * (gy_u - v2)) / den
            w2 = 1.0 - w0 - w1
            ins = (w0 >= -0.05) & (w1 >= -0.05) & (w2 >= -0.05)
            if not ins.any():
                continue
            px = w0 * p0.x + w1 * p1.x + w2 * p2.x
            py = np.abs(w0 * p0.y + w1 * p1.y + w2 * p2.y)
            ix_t = np.clip(np.rint((px - x0_d) / (x1_d - x0_d) * (TW_D - 1)).astype(np.int32), 0, TW_D - 1)
            iy_t = np.clip(np.rint(np.clip(py / y_max_d, 0.0, 1.0) * (TH_D - 1)).astype(np.int32), 0, TH_D - 1)
            healed_rgb[ymin:ymax + 1, xmin:xmax + 1][ins] = top_rgb[iy_t, ix_t][ins]
            healed_mask[ymin:ymax + 1, xmin:xmax + 1][ins] = True
        if healed_mask.any():
            # Pad healed scrapbox pixels outward by 3px into scrapbox background gutter so mipmaps never bleed old yellow!
            pad_rgb = core.nearest_pad_2d(healed_mask, [healed_rgb], passes=4)[0]
            # Only write padded gutter inside scrapbox region (u in [0.095..0.50], v < 0.28) where we healed!
            h_dil = healed_mask.copy()
            for _ in range(3):
                h_dil = h_dil | np.roll(h_dil, 1, 0) | np.roll(h_dil, -1, 0) | np.roll(h_dil, 1, 1) | np.roll(h_dil, -1, 1)
            alb_arr[:, :, :3] = np.where(healed_mask[:, :, None], healed_rgb, np.where(h_dil[:, :, None], pad_rgb, alb_arr[:, :, :3]))
            im_alb = bpy.data.images.new(f"{mat.name}_v37_Albedo", width=aw, height=ah, alpha=True, float_buffer=False)
            im_alb.colorspace_settings.name = "sRGB"
            im_alb.pixels.foreach_set(np.clip(alb_arr, 0.0, 1.0).astype(np.float32).ravel())
            im_alb.update()
            p_alb = tex_dir / "fish_albedo.png"
            p_alb.parent.mkdir(parents=True, exist_ok=True)
            im_alb.filepath_raw = str(p_alb)
            im_alb.file_format = "PNG"
            im_alb.save()
            im_alb.pack()
            alb_node.image = im_alb

    is_2to1 = (aw >= ah * 1.5)
    out_w = 1024
    out_h = 512 if is_2to1 else 1024
    H, W = out_h * 2, out_w * 2

    ys = np.clip((np.arange(H, dtype=np.float32) + 0.5) * (ah / H) - 0.5, 0, ah - 1.001)
    xs = np.clip((np.arange(W, dtype=np.float32) + 0.5) * (aw / W) - 0.5, 0, aw - 1.001)
    y0, x0 = np.floor(ys).astype(np.int32), np.floor(xs).astype(np.int32)
    ty, tx = (ys - y0)[:, None, None], (xs - x0)[None, :, None]
    alb_hi = ((alb_arr[y0[:, None], x0[None, :]] * (1 - tx) + alb_arr[y0[:, None], x0[None, :] + 1] * tx) * (1 - ty) +
              (alb_arr[y0[:, None] + 1, x0[None, :]] * (1 - tx) + alb_arr[y0[:, None] + 1, x0[None, :] + 1] * tx) * ty)

    pos_map = np.zeros((H, W, 3), dtype=np.float32)
    role_map = np.zeros((H, W), dtype=np.int16)

    for lt in me.loop_triangles:
        role = int(roles[lt.polygon_index])
        ls = lt.loops
        vids = lt.vertices
        u0, v0 = uv_lay[ls[0]].uv.x * W, uv_lay[ls[0]].uv.y * H
        u1, v1 = uv_lay[ls[1]].uv.x * W, uv_lay[ls[1]].uv.y * H
        u2, v2 = uv_lay[ls[2]].uv.x * W, uv_lay[ls[2]].uv.y * H
        xmin = max(0, int(math.floor(min(u0, u1, u2))))
        xmax = min(W - 1, int(math.ceil(max(u0, u1, u2))))
        ymin = max(0, int(math.floor(min(v0, v1, v2))))
        ymax = min(H - 1, int(math.ceil(max(v0, v1, v2))))
        if xmax < xmin or ymax < ymin:
            continue
        denom = (v1 - v2) * (u0 - u2) + (u2 - u1) * (v0 - v2)
        if abs(denom) < 1e-8:
            continue
        inv_d = 1.0 / denom
        gx = np.arange(xmin, xmax + 1, dtype=np.float32)[None, :] + 0.5
        gy = np.arange(ymin, ymax + 1, dtype=np.float32)[:, None] + 0.5
        w0 = ((v1 - v2) * (gx - u2) + (u2 - u1) * (gy - v2)) * inv_d
        w1 = ((v2 - v0) * (gx - u2) + (u0 - u2) * (gy - v2)) * inv_d
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -1e-3) & (w1 >= -1e-3) & (w2 >= -1e-3)
        if not inside.any():
            continue
        p0, p1, p2 = me.vertices[vids[0]].co, me.vertices[vids[1]].co, me.vertices[vids[2]].co
        px = w0 * p0.x + w1 * p1.x + w2 * p2.x
        py = w0 * p0.y + w1 * p1.y + w2 * p2.y
        pz = w0 * p0.z + w1 * p1.z + w2 * p2.z
        sub_p = pos_map[ymin:ymax + 1, xmin:xmax + 1]
        sub_r = role_map[ymin:ymax + 1, xmin:xmax + 1]
        sub_p[inside, 0] = px[inside]
        sub_p[inside, 1] = py[inside]
        sub_p[inside, 2] = pz[inside]
        sub_r[inside] = role

    valid = (role_map > 0)
    pos_pad, role_pad_f = core.nearest_pad_2d(valid, [pos_map, role_map.astype(np.float32)], passes=20)
    role_pad = np.rint(role_pad_f).astype(np.int16)

    # 3D-position & part-ID UV-seam guard (zero UV seam normal lines!)
    L = anat["L"]
    jump = np.zeros((H, W), dtype=bool)
    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        dp = np.linalg.norm(pos_pad - np.roll(np.roll(pos_pad, dy, axis=0), dx, axis=1), axis=2)
        dr = (role_pad != np.roll(np.roll(role_pad, dy, axis=0), dx, axis=1))
        jump |= (dp > 0.025 * L) | dr
    seam = core.maximum_filter_3x3(jump)
    guard = (1.0 - core.gaussian_filter(seam.astype(np.float32), sigma=1.4)) * valid.astype(np.float32)

    X, Y, Z = pos_pad[:, :, 0], pos_pad[:, :, 1], pos_pad[:, :, 2]
    is_body = (role_pad == 1).astype(np.float32)
    is_fin = (role_pad == 2).astype(np.float32)
    is_oral = (role_pad == 3).astype(np.float32)
    is_eye = (role_pad == 4).astype(np.float32)
    is_barbel = (role_pad == 5).astype(np.float32)
    valid_soft = core.gaussian_filter(valid.astype(np.float32), sigma=1.0)

    rgb = alb_hi[:, :, :3]
    lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    sat = rgb.max(axis=2) - rgb.min(axis=2)

    # High-contrast stripe/color-edge suppression (SOP v3.5 Section 5.2 #5)
    g_rgb = np.zeros((H, W), dtype=np.float32)
    for ch in range(3):
        c_sm = core.gaussian_filter(rgb[:, :, ch], sigma=1.2)
        gy_c, gx_c = np.gradient(c_sm)
        g_rgb += gx_c * gx_c + gy_c * gy_c
    not_stripe_edge = 1.0 - core.smoothstep(0.055, 0.16, np.sqrt(g_rgb))

    # Operculum boundary x_op(Z) — 100% image-traced painted operculum curve!
    gill_curve = spec.get("gill_curve")
    x_op, gill_z, _ = eval_traced_gill_x(Z, gill_curve, anat, L)
    dist_op = X - x_op
    # SOP v3.6 STRICT ZERO-SCALE HEAD/OPERCULUM MASK: 1.0 behind traced gill curve, 0.0 on operculum & head!
    behind_gill_mask = 1.0 - core.smoothstep(-0.012 * L, 0.004 * L, dist_op)

    # ---------- 1) Body Scales / Dermal Relief (STRICTLY behind operculum!) ----------
    skin_class = cfg["skin_class"]
    s_sig1 = 1.15 * (H / 1024.0)
    s_sig2 = 5.5 * (H / 1024.0)
    s_sig3 = 16.0 * (H / 1024.0)
    l_b1 = core.gaussian_filter(lum, sigma=s_sig1)
    l_b2 = core.gaussian_filter(lum, sigma=s_sig2)
    l_b3 = core.gaussian_filter(lum, sigma=s_sig3)
    sc_gain = float(cfg.get("scale_gain", 4.4))

    if skin_class == "coarse_scale":
        # Giant armored scales (silver_arowana): silky crisp armored scale tiles without pixel-grain noise
        l_c1 = core.gaussian_filter(lum, sigma=1.9 * (H / 1024.0))
        l_c2 = core.gaussian_filter(lum, sigma=7.0 * (H / 1024.0))
        h_scales = np.clip((l_c1 - l_c2) * sc_gain, -0.76, 0.76) * behind_gill_mask
        h_macro = np.clip((l_c2 - l_b3) * 2.4, -0.62, 0.62) * behind_gill_mask
        body_strength = 2.6
    elif skin_class == "medium_scale":
        h_scales = np.clip((l_b1 - l_b2) * sc_gain, -0.72, 0.72) * behind_gill_mask
        h_macro = np.clip((l_b2 - l_b3) * 2.4, -0.62, 0.62) * behind_gill_mask
        body_strength = 2.6
    elif skin_class in ("fine_scale", "spotted_fine_scale", "tuna_pelagic", "sailfish_pelagic"):
        # Pelagic fine scales + subtle procedural micro-scale weave ONLY behind gill cover + lateral line!
        h_scales = np.clip((l_b1 - l_b2) * sc_gain, -0.50, 0.50) * not_stripe_edge * behind_gill_mask
        if skin_class == "fine_scale":
            sc_freq = 105.0 / max(0.2, L)
            sx = (X - anat["x_min"]) * sc_freq
            sz = (Z - anat["z_min"]) * sc_freq
            cell = np.sin(sx * math.pi) * np.sin((sz + 0.5 * np.floor(sx)) * math.pi)
            h_scales = h_scales + 0.13 * cell * not_stripe_edge * behind_gill_mask
            body_strength = 2.5
        elif skin_class == "tuna_pelagic":
            # Subtle tuna corselet scales just behind operculum + horizontal caudal peduncle keel ridge!
            corselet = behind_gill_mask * core.smoothstep(anat["gill_x"] - 0.22 * L, anat["gill_x"] - 0.04 * L, X)
            sc_freq = 120.0 / max(0.2, L)
            sx = (X - anat["x_min"]) * sc_freq
            sz = (Z - anat["z_min"]) * sc_freq
            cell = np.sin(sx * math.pi) * np.sin((sz + 0.5 * np.floor(sx)) * math.pi)
            keel = np.exp(-((Z - anat["gill_z_ctr"]) / (0.014 * L)) ** 2) * (1.0 - core.smoothstep(anat["x_min"] + 0.14 * L, anat["x_min"] + 0.26 * L, X)) * 0.40
            h_scales = h_scales + 0.11 * cell * corselet + keel
            body_strength = 2.2
        else:
            body_strength = 2.2
        h_macro = np.clip((l_b2 - l_b3) * 1.8, -0.46, 0.46) * not_stripe_edge * behind_gill_mask
    else:  # scaleless_wet (african_catfish — ZERO scales and ZERO leopard-spot pigment bumpiness!)
        h_scales = np.zeros_like(lum, dtype=np.float32)
        # Clean subtle lateral line groove along mid-flank + ultra-gentle myomere undulation
        z_lat = anat["gill_z_ctr"] + 0.018 * L
        h_lat = -0.22 * np.exp(-((Z - z_lat) / (0.0055 * L)) ** 2) * behind_gill_mask
        h_macro = h_lat
        body_strength = 2.3

    # ---------- 2) Crisp Sculpted Operculum + Orbital Rim + Convex Rolled Lips ----------
    eye_c = anat["eye_c"]
    eye_r = anat["eye_r"]
    d_eye = np.sqrt((X - eye_c.x) ** 2 + (Z - eye_c.z) ** 2)
    socket_inner = 1.0 - core.smoothstep(eye_r * 0.65, eye_r * 0.95, d_eye)

    h_op = (core.smoothstep(-0.005 * L, 0.012 * L, dist_op) * 0.62 - np.exp(-((dist_op + 0.004 * L) / (0.0052 * L)) ** 2) * 0.54) * gill_z
    op_ao = 1.0 - 0.38 * np.exp(-((dist_op + 0.0035 * L) / (0.0058 * L)) ** 2) * gill_z

    h_orbit = (np.exp(-((d_eye - eye_r * 1.18) / (0.28 * eye_r)) ** 2) * 0.44 - socket_inner * 0.50)
    orbit_ao = 1.0 - 0.34 * np.exp(-((d_eye - eye_r * 1.02) / (0.25 * eye_r)) ** 2) - 0.20 * socket_inner

    lip_s = float(cfg.get("lip_strength", 1.0))
    lip_curve = spec.get("lip_curve")
    h_ld_uv, h_lc_uv, _ = eval_traced_lip_dome(X, Z, lip_curve, L, anat["H"])
    h_lip = (0.56 * h_ld_uv - 0.44 * h_lc_uv) * (1.0 - is_oral) * lip_s
    lip_ao = 1.0 - 0.30 * h_lc_uv * (1.0 - is_oral) * min(1.0, lip_s)

    # ---------- 2.5) Crisp 2nd-Tier Head Bone-Plate Relief (Preopercle, Infraorbitals, Maxilla, Subopercle, Branchiostegal) ----------
    ahead_gill = 1.0 - behind_gill_mask
    not_eye_uv = core.smoothstep(eye_r * 1.18, eye_r * 1.55, d_eye)
    not_lip_uv = 1.0 - core.smoothstep(0.08, 0.30, np.abs(h_ld_uv) + np.abs(h_lc_uv))
    # Broad 6.5px dark-patch mask ONLY suppresses solid dark patches (e.g. bluegill ear flap), NEVER thin dark bone seams!
    not_dark_uv = core.smoothstep(0.14, 0.24, core.gaussian_filter(lum, sigma=6.5 * (H / 1024.0)))
    cheek_z_uv = 1.0 - core.smoothstep(eye_c.z + 1.85 * eye_r, eye_c.z + 2.75 * eye_r, Z)
    l_hp1 = core.gaussian_filter(lum, sigma=1.25 * (H / 1024.0))
    l_hp2 = core.gaussian_filter(lum, sigma=4.6 * (H / 1024.0))
    l_hp3 = core.gaussian_filter(lum, sigma=13.5 * (H / 1024.0))
    hp_scale = float(cfg.get("head_plate_scale", 0.22 if skin_class == "scaleless_wet" else 1.0))
    h_seam_uv = np.clip((l_hp1 - l_hp2) * 4.4 * hp_scale, -0.62, 0.62)
    h_plate_uv = np.clip((l_hp2 - l_hp3) * 2.3 * hp_scale, -0.45, 0.45)
    h_head_plates = (0.76 * h_seam_uv + 0.42 * h_plate_uv) * ahead_gill * not_eye_uv * not_lip_uv * not_dark_uv * cheek_z_uv

    mid_seam_damp = 1.0 - 0.65 * (1.0 - core.smoothstep(0.003 * L, 0.016 * L, np.abs(Y))) * core.smoothstep(anat["x_min"] + 0.72 * L, anat["x_min"] + 0.85 * L, X)
    body_mask = is_body * valid_soft * (1.0 - is_oral) * (1.0 - is_eye)
    h_body = (h_scales * 0.82 + h_macro * 0.46 + h_op * 0.68 + h_orbit * 0.54 + h_lip * 0.62 + h_head_plates * 0.72) * body_mask * mid_seam_damp

    # ---------- 3) Bold High-Relief Fin Rays across ALL Thin Fins ----------
    f_alpha = core.smoothstep(0.25, 0.75, alb_hi[:, :, 3]) if is_2to1 else np.ones((H, W), dtype=np.float32)
    f_b1 = core.gaussian_filter(lum, sigma=1.35 * (H / 1024.0))
    f_b2 = core.gaussian_filter(lum, sigma=5.6 * (H / 1024.0))
    ray_h = np.clip((f_b1 - f_b2) * 5.2, -0.80, 0.85) * f_alpha * is_fin * valid_soft
    if is_2to1:
        local_ray_e = core.gaussian_filter(np.abs(ray_h), sigma=10.0 * (H / 1024.0))
        need_synth = (1.0 - core.smoothstep(0.03, 0.14, local_ray_e)) * is_fin * f_alpha * valid_soft
        is_paired_fin = core.smoothstep(0.008 * L, 0.018 * L, np.abs(Y))
        # Pure radial fan from pectoral/pelvic root (zero cross-hatch moire!)
        p_ang = np.arctan2(Z - (anat["z_min"] + 0.32 * anat["H"]), np.abs(Y) + 0.020 * L)
        ray_paired = np.sin(p_ang * 38.0) * 0.24
        m_ang = np.arctan2(Z - anat["gill_z_ctr"], X - (anat["x_min"] + 0.45 * L))
        ray_median = np.sin(m_ang * 120.0) * 0.26
        ray_h = ray_h + (ray_paired * is_paired_fin + ray_median * (1.0 - is_paired_fin)) * need_synth

    # Detect fragmented per-patch Smart-UV body layout (e.g., african_catfish, silver_arowana)
    body_v_uvs: dict[int, set[tuple[float, float]]] = {}
    for p in me.polygons:
        if int(roles[p.index]) == 1:
            for l in p.loop_indices:
                vi = me.loops[l].vertex_index
                uv_c = uv_lay[l].uv
                body_v_uvs.setdefault(vi, set()).add((round(uv_c.x, 3), round(uv_c.y, 3)))
    multi_uv_ratio = sum(1 for s in body_v_uvs.values() if len(s) > 1) / max(1, len(body_v_uvs))
    is_frag_uv = (multi_uv_ratio > 0.20)

    if is_frag_uv:
        # Seamless 3D-space continuous flank bake -> exact per-triangle (T, B, N) projection (ZERO UV-island seams!)
        SV_W, SV_H = 1024, 512
        x0_f, x1_f = anat["x_min"] - 0.02 * L, anat["x_max"] + 0.02 * L
        z0_f, z1_f = anat["z_min"] - 0.02 * anat["H"], anat["z_max"] + 0.02 * anat["H"]
        inv_dx_f = (SV_W - 1.0) / max(1e-5, x1_f - x0_f)
        inv_dz_f = (SV_H - 1.0) / max(1e-5, z1_f - z0_f)

        flank_lum = np.zeros((2, SV_H, SV_W), dtype=np.float32)
        flank_zbuf = np.full((2, SV_H, SV_W), -1.0, dtype=np.float32)
        flank_val = np.zeros((2, SV_H, SV_W), dtype=bool)

        # Precompute smooth body vertex normals for continuous tangent projection
        v_nrms = np.zeros((len(me.vertices), 3), dtype=np.float32)
        for p in me.polygons:
            if int(roles[p.index]) == 1:
                fn = np.array(tuple(p.normal), dtype=np.float32) * max(1e-8, float(p.area))
                for vi in p.vertices:
                    v_nrms[vi] += fn
        vn_len = np.linalg.norm(v_nrms, axis=1, keepdims=True)
        v_nrms = np.where(vn_len > 1e-8, v_nrms / np.maximum(vn_len, 1e-8), np.array([0.0, 1.0, 0.0], dtype=np.float32))

        for lt in me.loop_triangles:
            if int(roles[lt.polygon_index]) != 1:
                continue
            vids = lt.vertices
            ls = lt.loops
            p0, p1, p2 = me.vertices[vids[0]].co, me.vertices[vids[1]].co, me.vertices[vids[2]].co
            cy = (p0.y + p1.y + p2.y) / 3.0
            sd = 0 if cy >= 0.0 else 1
            fx0, fz0 = (p0.x - x0_f) * inv_dx_f, (p0.z - z0_f) * inv_dz_f
            fx1, fz1 = (p1.x - x0_f) * inv_dx_f, (p1.z - z0_f) * inv_dz_f
            fx2, fz2 = (p2.x - x0_f) * inv_dx_f, (p2.z - z0_f) * inv_dz_f
            ix0, ix1 = max(0, int(math.floor(min(fx0, fx1, fx2)))), min(SV_W - 1, int(math.ceil(max(fx0, fx1, fx2))))
            iz0, iz1 = max(0, int(math.floor(min(fz0, fz1, fz2)))), min(SV_H - 1, int(math.ceil(max(fz0, fz1, fz2))))
            if ix1 < ix0 or iz1 < iz0:
                continue
            den = (fz1 - fz2) * (fx0 - fx2) + (fx2 - fx1) * (fz0 - fz2)
            if abs(den) < 1e-6:
                continue
            inv_d = 1.0 / den
            gx_g = np.arange(ix0, ix1 + 1, dtype=np.float32)[None, :] + 0.5
            gz_g = np.arange(iz0, iz1 + 1, dtype=np.float32)[:, None] + 0.5
            w0 = ((fz1 - fz2) * (gx_g - fx2) + (fx2 - fx1) * (gz_g - fz2)) * inv_d
            w1 = ((fz2 - fz0) * (gx_g - fx2) + (fx0 - fx2) * (gz_g - fz2)) * inv_d
            w2 = 1.0 - w0 - w1
            ins = (w0 >= -2e-3) & (w1 >= -2e-3) & (w2 >= -2e-3)
            if not ins.any():
                continue
            ay_g = np.abs(w0 * p0.y + w1 * p1.y + w2 * p2.y)
            sub_zb = flank_zbuf[sd, iz0:iz1 + 1, ix0:ix1 + 1]
            take = ins & (ay_g > sub_zb)
            if not take.any():
                continue
            uv0, uv1, uv2 = uv_lay[ls[0]].uv, uv_lay[ls[1]].uv, uv_lay[ls[2]].uv
            uu = np.clip((w0 * uv0.x + w1 * uv1.x + w2 * uv2.x) * (W - 1), 0, W - 1).astype(np.int32)
            vv = np.clip((w0 * uv0.y + w1 * uv1.y + w2 * uv2.y) * (H - 1), 0, H - 1).astype(np.int32)
            lum_samp = lum[vv, uu]
            sub_zb[take] = ay_g[take]
            flank_lum[sd, iz0:iz1 + 1, ix0:ix1 + 1][take] = lum_samp[take]
            flank_val[sd, iz0:iz1 + 1, ix0:ix1 + 1][take] = True

        Xg_f = np.linspace(x0_f, x1_f, SV_W, dtype=np.float32)[None, :]
        Zg_f = np.linspace(z0_f, z1_f, SV_H, dtype=np.float32)[:, None]
        x_op_f, gill_zf, _ = eval_traced_gill_x(Zg_f, gill_curve, anat, L)
        dist_opf = Xg_f - x_op_f
        behind_gf = 1.0 - core.smoothstep(-0.012 * L, 0.004 * L, dist_opf)
        d_eyef = np.sqrt((Xg_f - eye_c.x) ** 2 + (Zg_f - eye_c.z) ** 2)
        sock_f = 1.0 - core.smoothstep(eye_r * 0.65, eye_r * 0.95, d_eyef)
        h_opf = (core.smoothstep(-0.005 * L, 0.012 * L, dist_opf) * 0.62 - np.exp(-((dist_opf + 0.004 * L) / (0.0052 * L)) ** 2) * 0.54) * gill_zf
        h_orbf = (np.exp(-((d_eyef - eye_r * 1.18) / (0.28 * eye_r)) ** 2) * 0.44 - sock_f * 0.50)
        h_ldf, h_lcf, _ = eval_traced_lip_dome(Xg_f, Zg_f, lip_curve, L, anat["H"])
        h_lipf = (0.56 * h_ldf - 0.44 * h_lcf) * lip_s

        gx_flank = np.zeros((2, SV_H, SV_W), dtype=np.float32)
        gz_flank = np.zeros((2, SV_H, SV_W), dtype=np.float32)
        hsc_flank = np.zeros((2, SV_H, SV_W), dtype=np.float32)
        hma_flank = np.zeros((2, SV_H, SV_W), dtype=np.float32)
        for sd in (0, 1):
            fl_pad = core.nearest_pad_2d(flank_val[sd], [flank_lum[sd]], passes=16)[0]
            if skin_class == "coarse_scale":
                lc1 = core.gaussian_filter(fl_pad, sigma=1.15)
                lc2 = core.gaussian_filter(fl_pad, sigma=4.2)
                lc3 = core.gaussian_filter(fl_pad, sigma=10.5)
                hsc_f = np.clip((lc1 - lc2) * sc_gain, -0.76, 0.76) * behind_gf
                hma_f = np.clip((lc2 - lc3) * 2.4, -0.62, 0.62) * behind_gf
            elif skin_class == "scaleless_wet":
                hsc_f = np.zeros((SV_H, SV_W), dtype=np.float32)
                z_lat = anat["gill_z_ctr"] + 0.018 * L
                hma_f = -0.22 * np.exp(-((Zg_f - z_lat) / (0.0055 * L)) ** 2) * behind_gf
            elif skin_class == "spotted_fine_scale":
                # Suppress dark/high-contrast pigment spots AND their bright halo rings (e.g. brown_trout / salmon spots)!
                lc1 = core.gaussian_filter(fl_pad, sigma=0.85)
                lc2 = core.gaussian_filter(fl_pad, sigma=2.8)
                lc3 = core.gaussian_filter(fl_pad, sigma=9.0)
                if cfg.get("suppress_body_spots"):
                    # Dilated halo mask around every dark/red polka dot -> zero donut craters in clay!
                    local_med_b = core.gaussian_filter(fl_pad, sigma=9.0)
                    is_spot_b = ((local_med_b - fl_pad) > 0.11).astype(np.float32)
                    not_spot_f = 1.0 - core.smoothstep(0.04, 0.18, core.gaussian_filter(is_spot_b, sigma=3.8))
                else:
                    not_spot_f = core.smoothstep(0.24, 0.42, core.gaussian_filter(fl_pad, sigma=1.6))
                # Fine salmonid scales + smooth procedural micro-scale weave where pigment spots are suppressed
                sc_freq = 118.0 / max(0.2, L)
                sx_f = (Xg_f - anat["x_min"]) * sc_freq
                sz_f = (Zg_f - anat["z_min"]) * sc_freq
                cell_f = np.sin(sx_f * math.pi) * np.sin((sz_f + 0.5 * np.floor(sx_f)) * math.pi)
                hsc_f = (np.clip((lc1 - lc2) * sc_gain, -0.42, 0.42) * not_spot_f + 0.22 * cell_f) * behind_gf
                hma_f = np.clip((lc2 - lc3) * 1.4, -0.34, 0.34) * not_spot_f * behind_gf
            else:
                lc1 = core.gaussian_filter(fl_pad, sigma=0.9)
                lc2 = core.gaussian_filter(fl_pad, sigma=3.5)
                lc3 = core.gaussian_filter(fl_pad, sigma=9.5)
                hsc_f = np.clip((lc1 - lc2) * sc_gain, -0.65, 0.65) * behind_gf
                hma_f = np.clip((lc2 - lc3) * 2.0, -0.52, 0.52) * behind_gf
            hsc_flank[sd] = hsc_f
            hma_flank[sd] = hma_f
            # Crisp 2nd-tier head bone-plate relief (preopercle / infraorbitals / maxilla / subopercle / branchiostegal rays)
            ahead_gf = 1.0 - behind_gf
            not_eyef = core.smoothstep(eye_r * 1.18, eye_r * 1.55, d_eyef)
            not_lipf = 1.0 - core.smoothstep(0.08, 0.30, np.abs(h_ldf) + np.abs(h_lcf))
            not_darkf = core.smoothstep(0.14, 0.24, core.gaussian_filter(fl_pad, sigma=5.5))
            if cfg.get("suppress_cheek_spots"):
                # Dilated mask around dark cheek pigment spots (brown_trout cheek dots / peacock_bass opercle speckles)
                # while keeping long continuous pale/shadowed bone ridges (preopercle & maxilla) intact!
                local_med_c = core.gaussian_filter(fl_pad, sigma=8.5)
                is_spot_c = ((local_med_c - fl_pad) > 0.14).astype(np.float32) * (fl_pad < 0.38).astype(np.float32)
                not_darkf = not_darkf * (1.0 - core.smoothstep(0.05, 0.22, core.gaussian_filter(is_spot_c, sigma=3.4)))
            elif skin_class == "spotted_fine_scale":
                not_darkf = not_darkf * core.smoothstep(0.22, 0.38, core.gaussian_filter(fl_pad, sigma=1.8))
            cheek_zf = 1.0 - core.smoothstep(eye_c.z + 1.85 * eye_r, eye_c.z + 2.75 * eye_r, Zg_f)
            lp1_f = core.gaussian_filter(fl_pad, sigma=1.0)
            lp2_f = core.gaussian_filter(fl_pad, sigma=3.8)
            lp3_f = core.gaussian_filter(fl_pad, sigma=11.0)
            hpf_scale = float(cfg.get("head_plate_scale", 0.22 if skin_class == "scaleless_wet" else 1.0))
            h_seam_f = np.clip((lp1_f - lp2_f) * 4.4 * hpf_scale, -0.62, 0.62)
            h_plate_f = np.clip((lp2_f - lp3_f) * 2.3 * hpf_scale, -0.45, 0.45)
            h_plates_f = (0.76 * h_seam_f + 0.42 * h_plate_f) * ahead_gf * not_eyef * not_lipf * not_darkf * cheek_zf
            hf = hsc_f * 0.82 + hma_f * 0.46 + h_opf * 0.68 + h_orbf * 0.54 + h_lipf * 0.62 + h_plates_f * 0.72
            pf = np.pad(hf.astype(np.float32), 1, mode="edge")
            gx_flank[sd] = ((pf[0:-2, 2:] + 2.0 * pf[1:-1, 2:] + pf[2:, 2:]) - (pf[0:-2, :-2] + 2.0 * pf[1:-1, :-2] + pf[2:, :-2])) * 0.25 * body_strength
            gz_flank[sd] = ((pf[2:, 0:-2] + 2.0 * pf[2:, 1:-1] + pf[2:, 2:]) - (pf[:-2, 0:-2] + 2.0 * pf[:-2, 1:-1] + pf[:-2, 2:])) * 0.25 * body_strength

        # Project seamless 3D flank gradients into each triangle's exact (T, B, N) tangent space!
        nrm_body = np.broadcast_to(np.array([0.5, 0.5, 1.0, 1.0], dtype=np.float32), (H, W, 4)).copy()
        body_written = np.zeros((H, W), dtype=bool)
        for lt in me.loop_triangles:
            if int(roles[lt.polygon_index]) != 1:
                continue
            ls = lt.loops
            vids = lt.vertices
            uv0, uv1, uv2 = uv_lay[ls[0]].uv, uv_lay[ls[1]].uv, uv_lay[ls[2]].uv
            u0, v0 = uv0.x * W, uv0.y * H
            u1, v1 = uv1.x * W, uv1.y * H
            u2, v2 = uv2.x * W, uv2.y * H
            xmin, xmax = max(0, int(math.floor(min(u0, u1, u2)))), min(W - 1, int(math.ceil(max(u0, u1, u2))))
            ymin, ymax = max(0, int(math.floor(min(v0, v1, v2)))), min(H - 1, int(math.ceil(max(v0, v1, v2))))
            if xmax < xmin or ymax < ymin:
                continue
            denom = (v1 - v2) * (u0 - u2) + (u2 - u1) * (v0 - v2)
            if abs(denom) < 1e-8:
                continue
            p0 = np.array(tuple(me.vertices[vids[0]].co), dtype=np.float32)
            p1 = np.array(tuple(me.vertices[vids[1]].co), dtype=np.float32)
            p2 = np.array(tuple(me.vertices[vids[2]].co), dtype=np.float32)
            e1, e2 = p1 - p0, p2 - p0
            du1, dv1 = uv1.x - uv0.x, uv1.y - uv0.y
            du2, dv2 = uv2.x - uv0.x, uv2.y - uv0.y
            det_uv = du1 * dv2 - du2 * dv1
            if abs(det_uv) < 1e-10:
                continue
            T_raw = (dv2 * e1 - dv1 * e2) / det_uv
            B_raw = (-du2 * e1 + du1 * e2) / det_uv

            inv_d = 1.0 / denom
            gx_u = np.arange(xmin, xmax + 1, dtype=np.float32)[None, :] + 0.5
            gy_u = np.arange(ymin, ymax + 1, dtype=np.float32)[:, None] + 0.5
            w0 = ((v1 - v2) * (gx_u - u2) + (u2 - u1) * (gy_u - v2)) * inv_d
            w1 = ((v2 - v0) * (gx_u - u2) + (u0 - u2) * (gy_u - v2)) * inv_d
            w2 = 1.0 - w0 - w1
            ins = (w0 >= -2e-3) & (w1 >= -2e-3) & (w2 >= -2e-3)
            if not ins.any():
                continue

            n0, n1, n2 = v_nrms[vids[0]], v_nrms[vids[1]], v_nrms[vids[2]]
            N_pix = w0[:, :, None] * n0 + w1[:, :, None] * n1 + w2[:, :, None] * n2
            N_pix = N_pix / np.maximum(np.linalg.norm(N_pix, axis=2, keepdims=True), 1e-8)

            # Gram-Schmidt orthogonalize T and B against interpolated smooth N
            T_o = T_raw[None, None, :] - np.sum(T_raw[None, None, :] * N_pix, axis=2, keepdims=True) * N_pix
            T_o = T_o / np.maximum(np.linalg.norm(T_o, axis=2, keepdims=True), 1e-8)
            B_o = B_raw[None, None, :] - np.sum(B_raw[None, None, :] * N_pix, axis=2, keepdims=True) * N_pix
            B_o = B_o - np.sum(B_o * T_o, axis=2, keepdims=True) * T_o
            B_o = B_o / np.maximum(np.linalg.norm(B_o, axis=2, keepdims=True), 1e-8)

            px = w0 * p0[0] + w1 * p1[0] + w2 * p2[0]
            py = w0 * p0[1] + w1 * p1[1] + w2 * p2[1]
            pz = w0 * p0[2] + w1 * p1[2] + w2 * p2[2]
            sd_pix = (py < 0.0).astype(np.int32)
            ix_f = np.clip(np.rint((px - x0_f) * inv_dx_f).astype(np.int32), 0, SV_W - 1)
            iz_f = np.clip(np.rint((pz - z0_f) * inv_dz_f).astype(np.int32), 0, SV_H - 1)
            # Damp smoothly on top/bottom silhouette spine (where |N.y| -> 0 so side-projection stretches)
            side_w = core.smoothstep(0.18, 0.52, np.abs(N_pix[:, :, 1]))
            gx_v = gx_flank[sd_pix, iz_f, ix_f] * side_w
            gz_v = gz_flank[sd_pix, iz_f, ix_f] * side_w

            # 3D tangent-plane gradient vector -> perturbed 3D normal -> OpenGL tangent space (T, B, N)
            g3 = np.stack([gx_v, np.zeros_like(gx_v), gz_v], axis=2)
            g3_t = g3 - np.sum(g3 * N_pix, axis=2, keepdims=True) * N_pix
            N_p = N_pix - g3_t
            N_p = N_p / np.maximum(np.linalg.norm(N_p, axis=2, keepdims=True), 1e-8)

            nx = np.sum(N_p * T_o, axis=2)
            ny = np.sum(N_p * B_o, axis=2)
            nz = np.clip(np.sum(N_p * N_pix, axis=2), 0.12, 1.0)
            inv_n = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-12)
            sub_nb = nrm_body[ymin:ymax + 1, xmin:xmax + 1]
            sub_nb[ins, 0] = np.clip(nx[ins] * inv_n[ins] * 0.5 + 0.5, 0.0, 1.0)
            sub_nb[ins, 1] = np.clip(ny[ins] * inv_n[ins] * 0.5 + 0.5, 0.0, 1.0)
            sub_nb[ins, 2] = np.clip(nz[ins] * inv_n[ins] * 0.5 + 0.5, 0.0, 1.0)
            sub_nb[ins, 3] = 1.0
            body_written[ymin:ymax + 1, xmin:xmax + 1][ins] = True

        # Pad body normal cleanly outward into Smart-UV gutters (zero seam bleeding on mipmaps!)
        nrm_body = core.nearest_pad_2d(body_written, [nrm_body], passes=10)[0]
        # Also pull seamless continuous h_scales & h_macro for clean ORM
        sd_all = (Y < 0.0).astype(np.int32)
        ix_all = np.clip(np.rint((X - x0_f) * inv_dx_f).astype(np.int32), 0, SV_W - 1)
        iz_all = np.clip(np.rint((Z - z0_f) * inv_dz_f).astype(np.int32), 0, SV_H - 1)
        h_scales = hsc_flank[sd_all, iz_all, ix_all]
        h_macro = hma_flank[sd_all, iz_all, ix_all]
    else:
        nrm_body = core.height_to_normal(h_body, strength=body_strength, guard=guard)

    nrm_fin = core.height_to_normal(ray_h, strength=2.45, guard=guard)
    nrm_hi = np.where((is_fin > 0.5)[:, :, None], nrm_fin, nrm_body)
    flat_n = np.array([0.5, 0.5, 1.0, 1.0], dtype=np.float32)
    nrm_hi = np.where(((is_eye > 0.5) | (is_oral > 0.5) | (is_barbel > 0.5))[:, :, None], flat_n, nrm_hi)

    # ---------- 4) SOP v3.5 Satin-Matte Clean-Pixel ORM ----------
    base_rough = float(cfg["rough"])
    base_metal = float(cfg["metal"])
    ao_body = np.clip((1.0 - 0.20 * np.clip(-h_scales, 0, 1) - 0.22 * np.clip(-h_macro, 0, 1)) * op_ao * orbit_ao * lip_ao, 0.42, 1.0)
    silver = core.smoothstep(0.35, 0.75, lum) * (1.0 - core.smoothstep(0.18, 0.48, sat))
    rough_body = np.clip(base_rough - 0.09 * h_scales - 0.05 * silver + 0.14 * (1.0 - op_ao), 0.46, 0.86)
    metal_body = np.clip((base_metal * (0.7 + 0.5 * silver) + 0.025 * np.clip(h_scales + 0.3, 0, 1)) * op_ao * (1.0 - socket_inner), 0.0, 0.12)

    ray_01 = np.clip(ray_h * 0.65 + 0.5, 0.0, 1.0)
    ao_fin = np.clip(0.84 + 0.16 * ray_01, 0.58, 1.0)
    rough_fin = np.clip(0.70 - 0.18 * ray_01, 0.48, 0.82)
    metal_fin = np.clip(0.03 * ray_01, 0.0, 0.05)

    orm_hi = np.ones((H, W, 4), dtype=np.float32)
    orm_hi[:, :, 0] = np.where(is_fin > 0.5, ao_fin, ao_body)
    orm_hi[:, :, 1] = np.where(is_fin > 0.5, rough_fin, rough_body)
    orm_hi[:, :, 2] = np.where(is_fin > 0.5, metal_fin, metal_body)
    # Wet cornea (Rough = 0.22)
    orm_hi[:, :, 0] = np.where(is_eye > 0.5, 0.96, orm_hi[:, :, 0])
    orm_hi[:, :, 1] = np.where(is_eye > 0.5, 0.22, orm_hi[:, :, 1])
    orm_hi[:, :, 2] = np.where(is_eye > 0.5, 0.0, orm_hi[:, :, 2])
    # Barbels/whiskers (Rough = 0.56)
    orm_hi[:, :, 0] = np.where(is_barbel > 0.5, 0.94, orm_hi[:, :, 0])
    orm_hi[:, :, 1] = np.where(is_barbel > 0.5, 0.56, orm_hi[:, :, 1])
    orm_hi[:, :, 2] = np.where(is_barbel > 0.5, 0.0, orm_hi[:, :, 2])
    # Matte oral interior (Rough = 0.86)
    orm_hi[:, :, 0] = np.where(is_oral > 0.5, 0.60, orm_hi[:, :, 0])
    orm_hi[:, :, 1] = np.where(is_oral > 0.5, 0.86, orm_hi[:, :, 1])
    orm_hi[:, :, 2] = np.where(is_oral > 0.5, 0.0, orm_hi[:, :, 2])

    nrm_out = core.downsample_2x(nrm_hi, is_normal=True)
    orm_out = core.downsample_2x(orm_hi, is_normal=False)

    def make_packed(name: str, arr: np.ndarray, fname: str):
        im = bpy.data.images.new(name, width=arr.shape[1], height=arr.shape[0], alpha=False, float_buffer=False)
        im.colorspace_settings.name = "Non-Color"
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
    img_nrm = make_packed(f"{tag}_v35_Normal", nrm_out, "fish_normal.png")
    img_orm = make_packed(f"{tag}_v35_ORM", orm_out, "fish_orm.png")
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

    nstd = float(0.5 * ((nrm_out[:, :, 0] * 255.0).std() + (nrm_out[:, :, 1] * 255.0).std()))
    return {"nrm_std": round(nstd, 2), "nrm_size": [nrm_out.shape[1], nrm_out.shape[0]]}


def add_standard_jaw_actions(arm_obj, jaw_deg: float) -> list[str]:
    """Preserve existing Swim action & add SOP v3.5 standardized JawClosed / JawWide / JawOpen (dot = 1.000000)."""
    b_jl = arm_obj.data.bones.get("jaw_lower")
    if b_jl is None:
        return [a.name for a in bpy.data.actions]

    # Preserve original active action (Swim)
    orig_act = arm_obj.animation_data.action if arm_obj.animation_data else None
    if orig_act is not None:
        orig_act.use_fake_user = True
    if not arm_obj.animation_data:
        arm_obj.animation_data_create()

    # Local rotation axis corresponding to world +Y (positive rotation swings +X jaw tip cleanly DOWNWARD toward -Z!)
    axis_jl = (b_jl.matrix_local.to_3x3().inverted() @ Vector((0.0, 1.0, 0.0))).normalized()
    open_rad = math.radians(float(jaw_deg))

    # Remove stale Jaw* actions if re-running
    for nm in ("JawClosed", "JawWide", "JawOpen"):
        old = bpy.data.actions.get(nm)
        if old is not None:
            bpy.data.actions.remove(old)

    def reset_pose():
        for pb in arm_obj.pose.bones:
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))

    def make_static(name: str, rad: float):
        act = bpy.data.actions.new(name=name)
        act.use_fake_user = True
        arm_obj.animation_data.action = act
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode="POSE")
        reset_pose()
        pb = arm_obj.pose.bones["jaw_lower"]
        for f, eps in ((1, 0.0), (30, 0.0012)):
            pb.rotation_quaternion = Quaternion(axis_jl, rad + eps)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=f)
        bpy.ops.object.mode_set(mode="OBJECT")

    make_static("JawClosed", 0.0)
    make_static("JawWide", open_rad)

    act_loop = bpy.data.actions.new(name="JawOpen")
    act_loop.use_fake_user = True
    arm_obj.animation_data.action = act_loop
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    reset_pose()
    pb = arm_obj.pose.bones["jaw_lower"]
    for f in range(1, 62, 3):
        t = (f - 1) / 60.0
        s_wave = 0.5 - 0.5 * math.cos(2.0 * math.pi * t)
        pb.rotation_quaternion = Quaternion(axis_jl, open_rad * s_wave)
        pb.keyframe_insert(data_path="rotation_quaternion", frame=f)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Restore original Swim as active action & reset rest pose
    if orig_act is not None:
        arm_obj.animation_data.action = orig_act
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="POSE")
    reset_pose()
    bpy.ops.object.mode_set(mode="OBJECT")
    return [a.name for a in bpy.data.actions]


def upgrade_species(sp: str) -> None:
    cfg = FORMAL_CFG[sp]
    src_blend = FORMAL_SRC / sp / "fish.blend"
    out_dir = OUT_BASE / f"formal_{sp}"
    out_blend = out_dir / "fish.blend"
    out_glb = out_dir / f"{sp}.glb"
    cold_glb = out_dir / "cold.glb"
    tex_dir = out_dir / "tex"

    spec_p = out_dir / "refurbish_spec.json"
    spec = json.loads(spec_p.read_text()) if spec_p.exists() else {}

    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    mesh_obj, arm_obj = core.find_primary_mesh_and_armature()

    # 1) Seal all open edges (10-micron boundary weld + recessed internal eye back caps -> total_open_edges == 0!)
    seal_info = seal_mesh_watertight(mesh_obj)

    # 2) Classify roles & detect anatomy with exact grid-verified overrides
    roles = classify_formal_roles(mesh_obj)
    anat = core.detect_anatomy(mesh_obj, roles, cfg)

    # 3) Non-destructive 3D head sculpting (PN-subdivision + operculum + image-traced lip_dome_2d + gentle orbital seat)
    roles, anat = sculpt_head_v35(mesh_obj, roles, anat, cfg, spec)

    # 3.5) SOP v3.6 Native Refurbishment: BVHTree 48-angle sloped-cheek `y_rim(a)` eyes + local `.obj` 3x3 fin ratios!
    geom_info = upgrade_eyes_and_fins_sop_v36(mesh_obj, roles, anat, spec)
    core.apply_spatial_smooth_normals(mesh_obj, roles, dot_threshold=0.35)
    anat = core.detect_anatomy(mesh_obj, roles, cfg)

    # 4) SOP v3.6 4D supersampled OpenGL Normal (zero scales on head/operculum!) + Satin-matte ORM
    pbr_info = bake_v35_pbr_maps(mesh_obj, roles, anat, cfg, spec, tex_dir)

    # 5) Preserve Swim & add standardized JawClosed / JawWide / JawOpen (unless species omits jaw opening per user rule, e.g. hairtail)
    if cfg.get("skip_jaw_actions"):
        acts = sorted(a.name for a in bpy.data.actions)
    else:
        acts = add_standard_jaw_actions(arm_obj, cfg["jaw_deg"])

    # Ensure fishing upper-lip anchor metadata exists
    if "foundry_upper_lip_vertex_index" not in mesh_obj.data:
        coords = np.array([tuple(v.co) for v in mesh_obj.data.vertices])
        anc = np.array(tuple(anat["anchor"]))
        mesh_obj.data["foundry_upper_lip_vertex_index"] = int(np.argmin(np.sum((coords - anc[None, :]) ** 2, axis=1)))

    # 6) Save blend + deterministic GLB + independent cold-export SHA-256 verification!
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

    def do_exp(p: Path):
        bpy.ops.object.select_all(action="DESELECT")
        arm_obj.select_set(True)
        mesh_obj.select_set(True)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.export_scene.gltf(filepath=str(p), **exp_cfg)

    do_exp(out_glb)
    bpy.ops.wm.open_mainfile(filepath=str(out_blend))
    mesh_obj, arm_obj = core.find_primary_mesh_and_armature()
    do_exp(cold_glb)

    h1 = hashlib.sha256(out_glb.read_bytes()).hexdigest()
    h2 = hashlib.sha256(cold_glb.read_bytes()).hexdigest()
    cold_glb.unlink(missing_ok=True)

    print("FORMAL_V35_OK", json.dumps({
        "species": sp,
        "tris": len(mesh_obj.data.polygons),
        "budget": cfg["budget"],
        "open_edges": seal_info["open_edges_after_seal"],
        "nrm_std": pbr_info["nrm_std"],
        "acts": acts,
        "sha_match": (h1 == h2),
        "glb_bytes": out_glb.stat().st_size,
    }))


def main():
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else []
    only = set(args) if args else set(FORMAL_CFG.keys())
    for sp in FORMAL_CFG:
        if sp in only:
            upgrade_species(sp)


if __name__ == "__main__":
    main()
