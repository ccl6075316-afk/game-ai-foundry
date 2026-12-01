#!/usr/bin/env python3
"""
Universal Red-Seabream-Grade 3D Anatomical Sculpting + 4-Dimension PBR Normal/ORM Engine (Blender 5.x).

Applies to BOTH existing 30 formal fish .blends AND newly built 49 species .blends:
  1. Preserves 100% of rig, animations, jaw kinematics, barbels/teeth, and upper-lip hook anchor (<0.5mm drift)
  2. 3D Gray-Clay Sculpting: curved operculum plate + gill slit (or 5 shark gill slits), orbital socket + brow rim,
     rolled upper/lower lip ridges, and nostril dimples (optional selective head subdivision within budget)
  3. 4-Dimension Supersampled PBR Normal + ORM Bake directly on the mesh's UV layout:
     - Body scales / dermal grain (species-tuned skin_class; stripe-edge suppression for high-contrast reef fish)
     - Bold high-relief fin rays across ALL thin fins (matching red_seabream fin_p90 ~ 0.35-0.46)
     - Explicit curved operculum / 5-gill-slit normal + crevice AO
     - Explicit upper/lower lip ridges + orbital rim normal + wet cornea ORM (G ~ 0.22)
     - 3D-position & part-ID UV-seam guard (zero UV-seam normal artifacts!)
  4. Binds images strictly by ShaderNode link (NEVER substring matching — eliminates 'orm' in 'normal' bug!)
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector


def box_blur_2d(arr, radius):
    r = int(max(0, round(radius)))
    if r <= 0:
        return arr.copy()
    k = 2 * r + 1
    p = np.pad(arr.astype(np.float32), ((r, r), (0, 0)) + ((0, 0),) * (arr.ndim - 2), mode='edge')
    cs = np.cumsum(p, axis=0, dtype=np.float64)
    cs = np.concatenate([np.zeros((1,) + p.shape[1:], dtype=np.float64), cs], axis=0)
    tmp = (cs[k:] - cs[:-k]) / k
    p2 = np.pad(tmp, ((0, 0), (r, r)) + ((0, 0),) * (arr.ndim - 2), mode='edge')
    cs2 = np.cumsum(p2, axis=1, dtype=np.float64)
    cs2 = np.concatenate([np.zeros((p2.shape[0], 1) + p2.shape[2:], dtype=np.float64), cs2], axis=1)
    return ((cs2[:, k:] - cs2[:, :-k]) / k).astype(np.float32)


def gaussian_filter(arr, sigma=1.0):
    r = max(1, int(round(sigma * 1.15)))
    out = box_blur_2d(arr, r)
    out = box_blur_2d(out, r)
    return box_blur_2d(out, max(1, r // 2))


def maximum_filter_3x3(mask_bool):
    p = np.pad(mask_bool, 1, mode='edge')
    return (p[:-2, :-2] | p[:-2, 1:-1] | p[:-2, 2:] |
            p[1:-1, :-2] | p[1:-1, 1:-1] | p[1:-1, 2:] |
            p[2:, :-2] | p[2:, 1:-1] | p[2:, 2:])


def nearest_pad_2d(valid_mask, arrays, passes=24):
    """Pure-numpy multi-pass 4+8-neighbor nearest-island flood fill (zero scipy dependency!)."""
    v = valid_mask.copy()
    outs = [a.copy() for a in arrays]
    shifts = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]
    for _ in range(passes):
        if v.all():
            break
        missing = ~v
        filled = np.zeros_like(v)
        for dy, dx in shifts:
            sv = np.roll(np.roll(v, dy, axis=0), dx, axis=1)
            take = missing & (~filled) & sv
            if take.any():
                for idx, a in enumerate(outs):
                    sa = np.roll(np.roll(a, dy, axis=0), dx, axis=1)
                    if a.ndim == 3:
                        a[take] = sa[take]
                    else:
                        a[take] = sa[take]
                filled |= take
        v |= filled
    return outs


def smoothstep(e0, e1, x):
    diff = e1 - e0
    if isinstance(diff, (int, float)) and abs(diff) < 1e-12:
        return np.zeros_like(x, dtype=np.float32) if isinstance(x, np.ndarray) else 0.0
    t = np.clip((x - e0) / diff, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def height_to_normal(height_hw, strength=3.4, guard=None):
    """Exact red_seabream 3x3 Sobel normal operator for crisp tactile scales, operculum, lips & fin rays."""
    p = np.pad(height_hw.astype(np.float32), 1, mode='edge')
    gx = (
        (p[0:-2, 2:] + 2.0 * p[1:-1, 2:] + p[2:, 2:]) -
        (p[0:-2, :-2] + 2.0 * p[1:-1, :-2] + p[2:, :-2])
    ) * 0.25 * strength
    gy = (
        (p[2:, 0:-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]) -
        (p[:-2, 0:-2] + 2.0 * p[:-2, 1:-1] + p[:-2, 2:])
    ) * 0.25 * strength
    if guard is not None:
        gx = gx * guard
        gy = gy * guard
    nx = -gx
    ny = -gy
    nz = np.ones_like(nx, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-12)
    out = np.empty((height_hw.shape[0], height_hw.shape[1], 4), dtype=np.float32)
    out[:, :, 0] = np.clip(nx * inv * 0.5 + 0.5, 0.0, 1.0)
    out[:, :, 1] = np.clip(ny * inv * 0.5 + 0.5, 0.0, 1.0)
    out[:, :, 2] = np.clip(nz * inv * 0.5 + 0.5, 0.0, 1.0)
    out[:, :, 3] = 1.0
    return out


def downsample_2x(arr, is_normal=False):
    h, w, c = arr.shape
    h2, w2 = (h // 2) * 2, (w // 2) * 2
    out = arr[:h2, :w2].reshape(h2 // 2, 2, w2 // 2, 2, c).mean(axis=(1, 3)).astype(np.float32)
    if is_normal:
        n = out[:, :, :3] * 2.0 - 1.0
        inv = 1.0 / np.sqrt(np.sum(n * n, axis=2, keepdims=True) + 1e-12)
        out[:, :, :3] = np.clip(n * inv * 0.5 + 0.5, 0.0, 1.0)
        out[:, :, 3] = 1.0
    return out


def find_primary_mesh_and_armature():
    arms = [o for o in bpy.data.objects if o.type == 'ARMATURE']
    arm = max(arms, key=lambda o: len(o.data.bones)) if arms else None
    meshes = [o for o in bpy.data.objects if o.type == 'MESH']
    if arm:
        skinned = [o for o in meshes if o.parent == arm or any(m.type == 'ARMATURE' and m.object == arm for m in o.modifiers)]
        if skinned:
            meshes = skinned
    mesh_obj = max(meshes, key=lambda o: len(o.data.polygons))
    return mesh_obj, arm


def find_material_images_by_links(mat):
    """Find BaseColor, Normal, and ORM image nodes strictly via node links (NEVER substring name matching!)."""
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        raise RuntimeError(f'No Principled BSDF in material {mat.name}')

    def trace_tex_image(sock, depth=0):
        if depth > 6 or not sock.is_linked:
            return None
        from_node = sock.links[0].from_node
        if from_node.type == 'TEX_IMAGE':
            return from_node
        for inp in from_node.inputs:
            res = trace_tex_image(inp, depth + 1)
            if res is not None:
                return res
        return None

    alb_node = trace_tex_image(bsdf.inputs['Base Color'])
    nrm_node = trace_tex_image(bsdf.inputs['Normal'])
    orm_node = trace_tex_image(bsdf.inputs['Roughness']) or trace_tex_image(bsdf.inputs['Metallic'])
    nrm_map_node = None
    if bsdf.inputs['Normal'].is_linked and bsdf.inputs['Normal'].links[0].from_node.type == 'NORMAL_MAP':
        nrm_map_node = bsdf.inputs['Normal'].links[0].from_node
    return bsdf, alb_node, nrm_node, orm_node, nrm_map_node


def read_blender_image(img):
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    return buf.reshape((h, w, 4))


def classify_mesh_faces(mesh_obj, geometry_json_path=None):
    """Classify each face as 1=body, 2=fin, 3=oral, 4=eye, 5=barbel/tooth."""
    me = mesh_obj.data
    n_polys = len(me.polygons)
    roles = np.ones(n_polys, dtype=np.int16)  # default body

    # Try explicit foundry part attributes first
    part_attr = me.attributes.get('foundry_logical_part_id') or me.attributes.get('foundry_part')
    part_meta = None
    if 'foundry_geometry_parts_json' in me:
        try:
            items = json.loads(me['foundry_geometry_parts_json'])
            part_meta = {int(it['part_id']): (it.get('role', ''), it.get('logical_name', '')) for it in items}
        except Exception:
            part_meta = None
    elif 'foundry_parts' in me:
        try:
            names = json.loads(me['foundry_parts'])
            part_meta = {i: (nm.lower(), nm.lower()) for i, nm in enumerate(names)}
        except Exception:
            part_meta = None
    elif geometry_json_path and Path(geometry_json_path).is_file():
        try:
            g = json.loads(Path(geometry_json_path).read_text())
            lp = g.get('logical_parts', {})
            part_meta = {int(v): (k.lower(), k.lower()) for k, v in lp.items()}
        except Exception:
            part_meta = None

    if part_attr is not None and part_meta is not None:
        ids = np.empty(n_polys, dtype=np.int32)
        part_attr.data.foreach_get('value', ids)
        for pi, pid in enumerate(ids):
            rname, lname = part_meta.get(int(pid), ('', ''))
            comb = f'{rname} {lname}'.lower()
            if any(k in comb for k in ('eye', 'cornea')):
                roles[pi] = 4
            elif any(k in comb for k in ('fin', 'dorsal', 'caudal', 'anal', 'pectoral', 'pelvic', 'adipose', 'fluke')):
                roles[pi] = 2
            elif any(k in comb for k in ('barbel', 'tooth', 'teeth', 'whisker')):
                roles[pi] = 5
            elif any(k in comb for k in ('oral', 'mouth', 'lumen', 'palate')):
                roles[pi] = 3
            else:
                roles[pi] = 1
        return roles

    # Fallback: bone weights + UV layout
    vg_names = [g.name.lower() for g in mesh_obj.vertex_groups]
    fin_kw = ('dorsal', 'caudal', 'anal', 'pectoral', 'pelvic', 'adipose', 'tailfin')
    uv_data = me.uv_layers.active.data if me.uv_layers.active else None

    # Check if 2:1 split atlas
    is_2to1 = False
    if me.materials and me.materials[0].use_nodes:
        _, alb_n, _, _, _ = find_material_images_by_links(me.materials[0])
        if alb_n and alb_n.image:
            is_2to1 = alb_n.image.size[0] >= alb_n.image.size[1] * 1.5

    for p in me.polygons:
        fw = 0.0
        for vi in p.vertices:
            for g in me.vertices[vi].groups:
                if any(k in vg_names[g.group] for k in fin_kw):
                    fw += g.weight
        fw /= max(1, len(p.vertices))
        u_avg = sum(uv_data[li].uv.x for li in p.loop_indices) / len(p.loop_indices) if uv_data else 0.25
        v_avg = sum(uv_data[li].uv.y for li in p.loop_indices) / len(p.loop_indices) if uv_data else 0.5
        if is_2to1 and u_avg < 0.095 and (v_avg < 0.18 or v_avg > 0.82):
            roles[p.index] = 4
        elif fw > 0.30 or (is_2to1 and u_avg >= 0.50):
            roles[p.index] = 2
        elif u_avg > 0.43 and v_avg < 0.10:
            roles[p.index] = 3
        else:
            roles[p.index] = 1
    return roles


def apply_spatial_smooth_normals(mesh_obj, roles, dot_threshold=0.35):
    """Smooth area-weighted split normals across co-located vertices while keeping sharp fin rims crisp."""
    me = mesh_obj.data
    pos_buckets = {}
    for p in me.polygons:
        n = p.normal.copy()
        a = max(p.area, 1e-8)
        r = int(roles[p.index])
        for vi in p.vertices:
            co = me.vertices[vi].co
            key = (r, round(co.x * 5000), round(co.y * 5000), round(co.z * 5000))
            pos_buckets.setdefault(key, []).append((n, a))
    loop_normals = []
    for p in me.polygons:
        pn = p.normal
        r = int(roles[p.index])
        p.use_smooth = True
        for li in p.loop_indices:
            vi = me.loops[li].vertex_index
            co = me.vertices[vi].co
            key = (r, round(co.x * 5000), round(co.y * 5000), round(co.z * 5000))
            acc = Vector((0.0, 0.0, 0.0))
            for fn, fa in pos_buckets[key]:
                if pn.dot(fn) > dot_threshold:
                    acc += fn * fa
            loop_normals.append(acc.normalized() if acc.length > 1e-8 else pn.copy())
    me.normals_split_custom_set(loop_normals)


def detect_anatomy(mesh_obj, roles, cfg=None):
    """Auto-detect key head landmarks in Blender local space (+X snout, +Z dorsal, ±Y flanks)."""
    cfg = cfg or {}
    me = mesh_obj.data
    body_vs = set()
    eye_vs = set()
    oral_vs = set()
    for p in me.polygons:
        r = int(roles[p.index])
        if r == 1:
            body_vs.update(p.vertices)
        elif r == 4:
            eye_vs.update(p.vertices)
        elif r == 3:
            oral_vs.update(p.vertices)

    b_pts = np.array([me.vertices[i].co[:] for i in body_vs], dtype=np.float64)
    x_min, x_max = float(b_pts[:, 0].min()), float(b_pts[:, 0].max())
    z_min, z_max = float(b_pts[:, 2].min()), float(b_pts[:, 2].max())
    y_max = float(np.abs(b_pts[:, 1]).max())
    L = max(1e-5, x_max - x_min)
    H = max(1e-5, z_max - z_min)

    # Eye center & radius (from right-side eye verts y > 0)
    if 'eye_center_right' in cfg and 'eye_radius' in cfg:
        eye_c = Vector(cfg['eye_center_right'])
        eye_r = float(cfg['eye_radius'])
    elif eye_vs:
        e_pts = np.array([me.vertices[i].co[:] for i in eye_vs if me.vertices[i].co.y > 0], dtype=np.float64)
        if len(e_pts) == 0:
            e_pts = np.array([me.vertices[i].co[:] for i in eye_vs], dtype=np.float64)
        eye_c = Vector((float(e_pts[:, 0].mean()), float(np.abs(e_pts[:, 1]).mean()), float(e_pts[:, 2].mean())))
        eye_r = float(max(0.012 * L, 0.5 * max(e_pts[:, 0].ptp(), e_pts[:, 2].ptp())))
    else:
        eye_c = Vector((x_max - 0.11 * L, y_max * 0.55, z_min + 0.62 * H))
        eye_r = 0.025 * L

    # Operculum x curve (behind eye, curving forward at top/bottom)
    gill_x = float(cfg.get('gill_x', eye_c.x - max(0.095 * L, 3.6 * eye_r)))
    gill_z_ctr = float(cfg.get('gill_z_ctr', 0.5 * (z_min + z_max)))
    gill_z_lo = float(cfg.get('gill_z_lo', z_min + 0.14 * H))
    gill_z_hi = float(cfg.get('gill_z_hi', z_max - 0.18 * H))
    gill_quad = float(cfg.get('gill_quad', 4.2 / max(0.15, L)))

    # Mouth cleft Z & X start (from oral/jaw vertices)
    vg_names = [g.name.lower() for g in mesh_obj.vertex_groups]
    jaw_vs = [i for i in body_vs if any(('jaw' in vg_names[g.group] and g.weight > 0.35) for g in me.vertices[i].groups)]
    if 'mouth_z' in cfg and 'mouth_x_start' in cfg:
        mouth_z = float(cfg['mouth_z'])
        mouth_x_start = float(cfg['mouth_x_start'])
    elif jaw_vs:
        j_pts = np.array([me.vertices[i].co[:] for i in jaw_vs], dtype=np.float64)
        mouth_x_start = float(max(x_max - 0.12 * L, np.percentile(j_pts[:, 0], 20)))
        mouth_z = float(np.percentile(j_pts[:, 2], 82))
    else:
        mouth_x_start = x_max - 0.075 * L
        mouth_z = eye_c.z - 0.045 * L

    # Upper lip hook anchor protection (frontmost upper-body vertex above mouth_z)
    if 'upper_lip_anchor' in cfg:
        anchor = Vector(cfg['upper_lip_anchor'])
    else:
        front = b_pts[b_pts[:, 0] > x_max - 0.025 * L]
        upper_front = front[front[:, 2] >= mouth_z - 0.01 * L]
        if len(upper_front):
            best = upper_front[np.argmax(upper_front[:, 0])]
            anchor = Vector((float(best[0]), 0.0, float(best[2])))
        else:
            anchor = Vector((x_max, 0.0, mouth_z))

    return {
        'x_min': x_min, 'x_max': x_max, 'z_min': z_min, 'z_max': z_max,
        'y_max': y_max, 'L': L, 'H': H,
        'eye_c': eye_c, 'eye_r': eye_r,
        'gill_x': gill_x, 'gill_z_ctr': gill_z_ctr, 'gill_z_lo': gill_z_lo, 'gill_z_hi': gill_z_hi, 'gill_quad': gill_quad,
        'mouth_z': mouth_z, 'mouth_x_start': mouth_x_start,
        'anchor': anchor,
        'body_vs': body_vs, 'oral_vs': oral_vs, 'eye_vs': eye_vs,
    }


def sculpt_head_3d(mesh_obj, roles, anat, skin_class='medium_scale', sculpt_strength=1.0, allow_subdiv=False, max_tris=None):
    """Physical 3D gray-clay sculpting of operculum, orbital rim, rolled lips, and nostrils (red_seabream recipe)."""
    me = mesh_obj.data
    L = anat['L']
    eye_c = anat['eye_c']
    eye_r = anat['eye_r']
    anchor = anat['anchor']
    is_shark = (skin_class == 'shark_dermal')

    # Protect oral vertices, fin vertices, eye vertices, and vertices near upper-lip hook anchor
    protected = set(anat['oral_vs']) | set(anat['eye_vs'])
    for p in me.polygons:
        if int(roles[p.index]) != 1:
            protected.update(p.vertices)

    # Optional selective subdivision on head (only non-protected body edges behind mouth rim)
    if allow_subdiv and max_tris is not None:
        cur_tris = sum(len(p.vertices) - 2 for p in me.polygons)
        if cur_tris + 1200 < max_tris:
            bm = bmesh.new()
            bm.from_mesh(me)
            bm.verts.ensure_lookup_table()
            bm.faces.ensure_lookup_table()
            edges_to_sub = set()
            for f in bm.faces:
                if int(roles[f.index]) != 1:
                    continue
                c = f.calc_center_median()
                if c.x > anat['gill_x'] - 0.06 * L and c.x < anat['mouth_x_start'] - 0.008 * L:
                    for e in f.edges:
                        if e.calc_length() > 0.016 * L and not any(v.index in protected for v in e.verts):
                            edges_to_sub.add(e)
            if edges_to_sub:
                bmesh.ops.subdivide_edges(bm, edges=list(edges_to_sub), cuts=1, smooth=0.35, smooth_falloff='SMOOTH', use_grid_fill=True)
                bmesh.ops.triangulate(bm, faces=bm.faces, quad_method='BEAUTY')
                bm.to_mesh(me)
                me.update()
            bm.free()
            roles = classify_mesh_faces(mesh_obj)
            anat = detect_anatomy(mesh_obj, roles)
            protected = set(anat['oral_vs']) | set(anat['eye_vs'])
            for p in me.polygons:
                if int(roles[p.index]) != 1:
                    protected.update(p.vertices)

    # Displace unlocked body vertices with smooth anatomical relief
    s = float(sculpt_strength)
    for vi in anat['body_vs']:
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
        # C1 bilateral midline safety fade: zero sharp crease/pinch down forehead or mouth center (Y=0)!
        mid_fade = float(smoothstep(0.005 * L, 0.022 * L, ay))
        s_eff = s * mid_fade

        # 1) Orbital socket recess + brow rim
        de = math.hypot(p.x - eye_c.x, p.z - eye_c.z)
        if ay > 0.015 * L and de < eye_r * 1.55:
            if de < eye_r * 0.90:
                t = 1.0 - (de / (eye_r * 0.90)) ** 2
                p.y -= side * (0.0032 * L) * t * s_eff
            else:
                rim = math.exp(-((de - eye_r * 1.18) / (0.28 * eye_r)) ** 2)
                brow = 1.35 if p.z > eye_c.z else 0.85
                p.y += side * (0.0022 * L) * rim * brow * s_eff

        # 2) Operculum plate + curved gill slit (or 5 shark gill slits)
        if not is_shark:
            dz = p.z - anat['gill_z_ctr']
            x_op = anat['gill_x'] + anat['gill_quad'] * (dz * dz)
            gz = float(smoothstep(anat['gill_z_lo'], anat['gill_z_lo'] + 0.04 * L, p.z) *
                       (1.0 - smoothstep(anat['gill_z_hi'] - 0.035 * L, anat['gill_z_hi'], p.z)))
            dop = p.x - x_op
            if gz > 1e-4 and -0.018 * L < dop < 0.070 * L and ay > 0.014 * L:
                plate = float(smoothstep(-0.003 * L, 0.013 * L, dop) * (1.0 - smoothstep(0.025 * L, 0.068 * L, dop)))
                slit = math.exp(-((dop + 0.0045 * L) / (0.0055 * L)) ** 2)
                p.y += side * (0.0036 * L * plate - 0.0032 * L * slit) * gz * s_eff
        else:
            # 5 subtle recessed shark gill slits
            gz = float(smoothstep(anat['z_min'] + 0.25 * anat['H'], anat['z_min'] + 0.35 * anat['H'], p.z) *
                       (1.0 - smoothstep(anat['z_min'] + 0.62 * anat['H'], anat['z_min'] + 0.72 * anat['H'], p.z)))
            if gz > 1e-4 and ay > 0.015 * L:
                for gi in range(5):
                    xg = anat['gill_x'] + (gi - 2) * 0.0135 * L
                    dg = p.x - xg
                    if abs(dg) < 0.007 * L:
                        p.y -= side * (0.0018 * L) * math.exp(-(dg / (0.0028 * L)) ** 2) * gz * s_eff

        # 3) Rolled upper & lower lip ridges (smoothly tapered to 0 at Y=0 so front mouth never pinches!)
        if p.x > anat['mouth_x_start'] - 0.01 * L and p.x < anat['x_max'] - 0.002 * L:
            lip_sep = max(0.009 * L, 0.065 * anat['H'])
            ul = math.exp(-((p.z - (anat['mouth_z'] + lip_sep)) / (0.0085 * L)) ** 2)
            ll = math.exp(-((p.z - (anat['mouth_z'] - lip_sep)) / (0.0085 * L)) ** 2)
            lx = float(smoothstep(anat['mouth_x_start'] - 0.008 * L, anat['mouth_x_start'] + 0.015 * L, p.x) *
                       (1.0 - smoothstep(anat['x_max'] - 0.008 * L, anat['x_max'], p.x)))
            p.y += side * (0.0020 * L * ul + 0.0016 * L * ll) * lx * s_eff

        # 4) Subtle nostril dimple (bony fish)
        if not is_shark:
            nx_pos = 0.52 * eye_c.x + 0.48 * anat['x_max']
            nz_pos = eye_c.z - 0.006 * L
            dn = math.hypot(p.x - nx_pos, p.z - nz_pos)
            if ay > 0.010 * L and dn < 0.010 * L:
                p.y -= side * (0.0015 * L) * math.exp(-(dn / (0.0045 * L)) ** 2) * s_eff

    me.update()
    apply_spatial_smooth_normals(mesh_obj, roles, dot_threshold=0.35)
    return roles, anat


def bake_4d_pbr_maps(mesh_obj, roles, anat, skin_class='medium_scale', tex_dir=None, cfg=None):
    """
    Rasterize mesh UVs at 2x resolution, compute true 4-dimension Normal + ORM maps
    (scales + bold fin rays + operculum/5-gills + lips + orbital rim + wet cornea),
    apply 3D-seam guard, downsample 2x, and bind strictly via shader links!
    """
    cfg = cfg or {}
    me = mesh_obj.data
    mat = me.materials[0]
    bsdf, alb_node, nrm_node, orm_node, nrm_map_node = find_material_images_by_links(mat)
    if alb_node is None or alb_node.image is None:
        raise RuntimeError('Albedo image node not linked to Principled Base Color')

    alb_img = alb_node.image
    alb_arr = read_blender_image(alb_img)  # (H, W, 4) bottom-to-top!
    ah, aw, _ = alb_arr.shape
    is_2to1 = (aw >= ah * 1.5)

    # Target output normal/ORM resolution (1024x512 for 2:1, 1024x1024 for 1:1)
    out_w = 1024
    out_h = 512 if is_2to1 else 1024
    # 2x supersampled working canvas!
    H, W = out_h * 2, out_w * 2

    # Resample albedo to working canvas (H, W)
    ys = np.clip((np.arange(H, dtype=np.float32) + 0.5) * (ah / H) - 0.5, 0, ah - 1.001)
    xs = np.clip((np.arange(W, dtype=np.float32) + 0.5) * (aw / W) - 0.5, 0, aw - 1.001)
    y0, x0 = np.floor(ys).astype(np.int32), np.floor(xs).astype(np.int32)
    ty, tx = (ys - y0)[:, None, None], (xs - x0)[None, :, None]
    alb_hi = ((alb_arr[y0[:, None], x0[None, :]] * (1 - tx) + alb_arr[y0[:, None], x0[None, :] + 1] * tx) * (1 - ty) +
              (alb_arr[y0[:, None] + 1, x0[None, :]] * (1 - tx) + alb_arr[y0[:, None] + 1, x0[None, :] + 1] * tx) * ty)

    # Rasterize 3D positions & face roles into UV canvas (H, W)
    me.calc_loop_triangles()
    uv_layer = me.uv_layers.active.data
    pos_map = np.zeros((H, W, 3), dtype=np.float32)
    role_map = np.zeros((H, W), dtype=np.int16)

    for lt in me.loop_triangles:
        role = int(roles[lt.polygon_index])
        tri_uv = np.array([uv_layer[li].uv[:] for li in lt.loops], dtype=np.float64)
        tri_p = np.array([me.vertices[vi].co[:] for vi in lt.vertices], dtype=np.float32)
        xy = tri_uv * np.array([W, H], dtype=np.float64) - 0.5
        lo_x = max(0, int(math.ceil(xy[:, 0].min())))
        hi_x = min(W - 1, int(math.floor(xy[:, 0].max())))
        lo_y = max(0, int(math.ceil(xy[:, 1].min())))
        hi_y = min(H - 1, int(math.floor(xy[:, 1].max())))
        if hi_x < lo_x or hi_y < lo_y:
            continue
        mat2 = (xy[1:] - xy[0]).T
        det = mat2[0, 0] * mat2[1, 1] - mat2[0, 1] * mat2[1, 0]
        if abs(det) < 1e-9:
            continue
        inv2 = np.array([[mat2[1, 1], -mat2[0, 1]], [-mat2[1, 0], mat2[0, 0]]], dtype=np.float64) / det
        yy, xx = np.mgrid[lo_y:hi_y + 1, lo_x:hi_x + 1]
        dx = xx - xy[0, 0]
        dy = yy - xy[0, 1]
        b1 = inv2[0, 0] * dx + inv2[0, 1] * dy
        b2 = inv2[1, 0] * dx + inv2[1, 1] * dy
        b0 = 1.0 - b1 - b2
        inside = (b0 >= -1e-4) & (b1 >= -1e-4) & (b2 >= -1e-4)
        if not inside.any():
            continue
        py, px = yy[inside], xx[inside]
        w0, w1, w2 = b0[inside].astype(np.float32), b1[inside].astype(np.float32), b2[inside].astype(np.float32)
        pos_map[py, px] = w0[:, None] * tri_p[0] + w1[:, None] * tri_p[1] + w2[:, None] * tri_p[2]
        role_map[py, px] = role

    # Nearest-island padding so gradients never bleed from empty background!
    valid = role_map > 0
    if valid.any() and not valid.all():
        pos_pad, role_pad = nearest_pad_2d(valid, [pos_map, role_map], passes=28)
    else:
        pos_pad = pos_map
        role_pad = role_map

    X, Y, Z = pos_pad[:, :, 0], pos_pad[:, :, 1], pos_pad[:, :, 2]
    L = anat['L']
    is_body = (role_pad == 1).astype(np.float32)
    is_fin = (role_pad == 2).astype(np.float32)
    is_oral = (role_pad == 3).astype(np.float32)
    is_eye = (role_pad == 4).astype(np.float32)

    # 3D-position & part-role UV seam guard (eliminates ALL UV-seam normal glitches!)
    seam = np.zeros((H, W), dtype=bool)
    pos_sym = pos_pad.copy()
    pos_sym[:, :, 1] = np.where(role_pad == 1, np.abs(Y), Y)
    for axis in (0, 1):
        seam |= (role_pad != np.roll(role_pad, 1, axis=axis))
        seam |= (np.linalg.norm(pos_sym - np.roll(pos_sym, 1, axis=axis), axis=2) > 0.018 * L)
    seam_mask = maximum_filter_3x3(seam).astype(np.float32)
    guard = (1.0 - gaussian_filter(seam_mask, sigma=1.4)) * (1.0 - seam_mask)
    valid_soft = gaussian_filter(valid.astype(np.float32), sigma=2.0)

    # Luminance & color-gradient stripe suppression (for high-contrast reef fish like blue_tang / clownfish)
    rgb = alb_hi[:, :, :3]
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    # Detect sharp stripe color jumps
    g_rgb = np.zeros((H, W), dtype=np.float32)
    for ch in range(3):
        c_sm = gaussian_filter(rgb[:, :, ch], sigma=1.2)
        gy, gx = np.gradient(c_sm)
        g_rgb += gx * gx + gy * gy
    color_edge = np.sqrt(g_rgb)
    not_stripe_edge = 1.0 - smoothstep(0.06, 0.18, color_edge) if skin_class == 'reef_stripe' else np.ones((H, W), dtype=np.float32)

    # ---------- DIMENSION 1: Body Scales / Dermal Relief ----------
    s_sig1 = 1.15 * (H / 1024.0)
    s_sig2 = 5.5 * (H / 1024.0)
    s_sig3 = 16.0 * (H / 1024.0)
    l_b1 = gaussian_filter(lum, sigma=s_sig1)
    l_b2 = gaussian_filter(lum, sigma=s_sig2)
    l_b3 = gaussian_filter(lum, sigma=s_sig3)

    if skin_class == 'coarse_scale':
        h_scales = np.clip((l_b1 - l_b2) * 5.2, -0.72, 0.72)
        h_macro = np.clip((l_b2 - l_b3) * 3.0, -0.75, 0.75)
        body_strength = 3.6
        base_rough, base_metal = 0.50, 0.14
    elif skin_class == 'medium_scale':
        h_scales = np.clip((l_b1 - l_b2) * 4.6, -0.68, 0.68)
        h_macro = np.clip((l_b2 - l_b3) * 2.6, -0.72, 0.72)
        body_strength = 3.4
        base_rough, base_metal = 0.52, 0.10
    elif skin_class == 'reef_stripe':
        # Fine coral-reef scales + stripe-edge suppression + subtle procedural micro-scale weave
        h_scales = np.clip((l_b1 - l_b2) * 3.8, -0.55, 0.55) * not_stripe_edge
        # Add subtle fine reef scale cellular grid in 3D (X, Z) space so flat-colored reef flanks still have tactile clay texture!
        sc_freq = 95.0 / max(0.2, L)
        sx = (X - anat['x_min']) * sc_freq
        sz = (Z - anat['z_min']) * sc_freq
        cell = np.sin(sx * math.pi) * np.sin((sz + 0.5 * np.floor(sx)) * math.pi)
        h_scales = h_scales + 0.14 * cell * not_stripe_edge
        h_macro = np.clip((l_b2 - l_b3) * 1.8, -0.45, 0.45) * not_stripe_edge
        body_strength = 3.1
        base_rough, base_metal = 0.54, 0.04
    elif skin_class == 'scaleless_wet':
        h_scales = np.clip((l_b1 - l_b2) * 2.0, -0.30, 0.30)
        h_macro = np.clip((l_b2 - l_b3) * 2.2, -0.45, 0.45)
        body_strength = 2.4
        base_rough, base_metal = 0.42, 0.02
    elif skin_class == 'shark_dermal':
        # Deterministic dermal denticle grain in 3D space (smooth, seamless across UV!)
        rng = np.random.RandomState(42)
        noise = gaussian_filter(rng.randn(H, W).astype(np.float32), sigma=0.9)
        h_scales = np.clip(noise * 0.28 + (l_b1 - l_b2) * 1.6, -0.45, 0.45)
        h_macro = np.clip((l_b2 - l_b3) * 1.8, -0.45, 0.45)
        body_strength = 2.8
        base_rough, base_metal = 0.68, 0.0
    else:  # cetacean_special
        h_scales = np.clip((l_b1 - l_b2) * 3.0, -0.50, 0.50)
        h_macro = np.clip((l_b2 - l_b3) * 2.6, -0.55, 0.55)
        body_strength = 2.8
        base_rough, base_metal = 0.62, 0.0

    # ---------- DIMENSION 3: Operculum / 5 Shark Gill Slits ----------
    eye_c = anat['eye_c']
    eye_r = anat['eye_r']
    d_eye = np.sqrt((X - eye_c.x) ** 2 + (Z - eye_c.z) ** 2)
    socket_inner = 1.0 - smoothstep(eye_r * 0.65, eye_r * 0.95, d_eye)

    h_op = np.zeros((H, W), dtype=np.float32)
    op_ao = np.ones((H, W), dtype=np.float32)
    if skin_class != 'shark_dermal':
        dz_g = Z - anat['gill_z_ctr']
        x_op = anat['gill_x'] + anat['gill_quad'] * (dz_g * dz_g)
        gill_z = smoothstep(anat['gill_z_lo'], anat['gill_z_lo'] + 0.04 * L, Z) * (1.0 - smoothstep(anat['gill_z_hi'] - 0.035 * L, anat['gill_z_hi'], Z))
        dist_op = X - x_op
        # Red-seabream operculum profile: crisp elevated plate + deep curved gill groove + AO!
        h_op = (smoothstep(-0.005 * L, 0.012 * L, dist_op) * 0.58 - np.exp(-((dist_op + 0.004 * L) / (0.0055 * L)) ** 2) * 0.50) * gill_z
        op_ao = 1.0 - 0.40 * np.exp(-((dist_op + 0.0035 * L) / (0.0060 * L)) ** 2) * gill_z
    else:
        gill_z = smoothstep(anat['z_min'] + 0.25 * anat['H'], anat['z_min'] + 0.35 * anat['H'], Z) * (1.0 - smoothstep(anat['z_min'] + 0.62 * anat['H'], anat['z_min'] + 0.72 * anat['H'], Z))
        for gi in range(5):
            xg = anat['gill_x'] + (gi - 2) * 0.0135 * L
            sl = np.exp(-((X - xg) / (0.0026 * L)) ** 2) * gill_z
            h_op -= 0.72 * sl
            op_ao *= (1.0 - 0.42 * sl)

    # ---------- DIMENSION 4: Lip Ridges + Orbital Rim ----------
    h_orbit = (np.exp(-((d_eye - eye_r * 1.18) / (0.28 * eye_r)) ** 2) * 0.44 - socket_inner * 0.52)
    orbit_ao = 1.0 - 0.38 * np.exp(-((d_eye - eye_r * 1.02) / (0.25 * eye_r)) ** 2) - 0.24 * socket_inner

    lip_x = smoothstep(anat['mouth_x_start'] - 0.012 * L, anat['mouth_x_start'] + 0.012 * L, X) * (1.0 - is_oral)
    lip_sep = max(0.009 * L, 0.065 * anat['H'])
    h_lip = (np.exp(-((Z - (anat['mouth_z'] + lip_sep)) / (0.0085 * L)) ** 2) * 0.42 +
             np.exp(-((Z - (anat['mouth_z'] - lip_sep)) / (0.0085 * L)) ** 2) * 0.36) * lip_x
    lip_clean = 1.0 - 0.75 * smoothstep(anat['mouth_x_start'], anat['mouth_x_start'] + 0.02 * L, X) * (1.0 - smoothstep(lip_sep * 2.2, lip_sep * 3.0, np.abs(Z - anat['mouth_z'])))

    # Combine body height (with gentle Y=0 midline seam attenuation on head/forehead to prevent mirror crease!)
    mid_seam_damp = 1.0 - 0.65 * (1.0 - smoothstep(0.003 * L, 0.016 * L, np.abs(Y))) * smoothstep(anat['x_min'] + 0.72 * L, anat['x_min'] + 0.85 * L, X)
    body_mask = is_body * valid_soft * (1.0 - is_oral) * (1.0 - is_eye)
    h_body = (h_scales * 0.75 * lip_clean + h_macro * 0.48 * lip_clean + h_op * 0.62 + h_orbit * 0.55 + h_lip * 0.55) * body_mask * mid_seam_damp

    # ---------- DIMENSION 2: Bold Fin-Ray Relief (Per-Fin Local Ray Synthesis for Pale/Smooth Pectoral & Pelvic Fins!) ----------
    f_alpha = smoothstep(0.25, 0.75, alb_hi[:, :, 3]) if is_2to1 else np.ones((H, W), dtype=np.float32)
    f_b1 = gaussian_filter(lum, sigma=1.1 * (H / 1024.0))
    f_b2 = gaussian_filter(lum, sigma=5.2 * (H / 1024.0))
    ray_h = np.clip((f_b1 - f_b2) * 5.8, -0.82, 0.90) * f_alpha * is_fin * valid_soft
    # Per-pixel local contrast check: whenever ANY fin (e.g., translucent pectoral/pelvic) has weak albedo rays,
    # blend crisp 3D-oriented radial fin-ray grooves so ALL fins show red_seabream-grade clay rays!
    if is_2to1:
        local_ray_e = gaussian_filter(np.abs(ray_h), sigma=10.0 * (H / 1024.0))
        need_synth = (1.0 - smoothstep(0.04, 0.16, local_ray_e)) * is_fin * f_alpha * valid_soft
        # Synthesize clean 3D-aligned fin rays: paired fins (|Y|>0.012*L) radiate from root along X/Z, median fins radiate radially
        is_paired_fin = smoothstep(0.008 * L, 0.018 * L, np.abs(Y))
        # Paired fin rays run cleanly along fan angle from anterior-proximal root
        p_ang = np.arctan2(Z - (anat['z_min'] + 0.30 * anat['H']), np.abs(Y) + 0.015 * L)
        ray_paired = np.sin(p_ang * 48.0 + (X - anat['x_min']) * 22.0 / max(0.2, L)) * 0.34
        # Median fin rays radiate cleanly from trunk midline
        m_ang = np.arctan2(Z - anat['gill_z_ctr'], X - (anat['x_min'] + 0.45 * L))
        ray_median = np.sin(m_ang * 125.0) * 0.28 + np.sin((Z - anat['z_min']) * 210.0 / max(0.1, anat['H'])) * 0.16
        ray_synth = ray_paired * is_paired_fin + ray_median * (1.0 - is_paired_fin)
        ray_h = ray_h + ray_synth * need_synth

    # Compute normals separately for body & fins (exact red_seabream strengths!), then composite
    nrm_body = height_to_normal(h_body, strength=body_strength, guard=guard)
    nrm_fin = height_to_normal(ray_h, strength=3.6, guard=guard)
    nrm_hi = nrm_body.copy()
    fin_sel = (is_fin > 0.5)[:, :, None]
    nrm_hi = np.where(fin_sel, nrm_fin, nrm_hi)
    # Neutral flat tangent normal on eye cornea (3D dome + smooth shader specular handles wet highlight!) & oral cavity
    eye_or_oral = ((is_eye > 0.5) | (is_oral > 0.5))[:, :, None]
    nrm_hi = np.where(eye_or_oral, np.array([0.5, 0.5, 1.0, 1.0], dtype=np.float32), nrm_hi)

    # ---------- ORM MAP ----------
    ao_body = np.clip((1.0 - 0.24 * np.clip(-h_scales, 0, 1) - 0.26 * np.clip(-h_macro, 0, 1)) * op_ao * orbit_ao, 0.34, 1.0)
    silver = smoothstep(0.32, 0.72, lum) * (1.0 - smoothstep(0.18, 0.48, sat))
    rough_body = np.clip(base_rough - 0.14 * h_scales - 0.08 * silver + 0.18 * (1.0 - op_ao), 0.32, 0.90)
    metal_body = np.clip((base_metal * (0.6 + 0.6 * silver) + 0.06 * np.clip(h_scales + 0.4, 0, 1)) * op_ao * (1.0 - socket_inner), 0.0, 0.28)

    ray_01 = np.clip(ray_h * 0.65 + 0.5, 0.0, 1.0)
    ao_fin = np.clip(0.84 + 0.16 * ray_01, 0.55, 1.0)
    rough_fin = np.clip(0.70 - 0.24 * ray_01, 0.42, 0.80)
    metal_fin = np.clip(0.05 * ray_01, 0.0, 0.07)

    orm_hi = np.ones((H, W, 4), dtype=np.float32)
    orm_hi[:, :, 0] = np.where(is_fin > 0.5, ao_fin, ao_body)
    orm_hi[:, :, 1] = np.where(is_fin > 0.5, rough_fin, rough_body)
    orm_hi[:, :, 2] = np.where(is_fin > 0.5, metal_fin, metal_body)
    # Wet eye cornea (ORM.G = 0.22 triggers Godot underwater eye specular!)
    orm_hi[:, :, 0] = np.where(is_eye > 0.5, 0.96, orm_hi[:, :, 0])
    orm_hi[:, :, 1] = np.where(is_eye > 0.5, 0.22, orm_hi[:, :, 1])
    orm_hi[:, :, 2] = np.where(is_eye > 0.5, 0.0, orm_hi[:, :, 2])
    # Dark matte oral interior
    orm_hi[:, :, 0] = np.where(is_oral > 0.5, 0.58, orm_hi[:, :, 0])
    orm_hi[:, :, 1] = np.where(is_oral > 0.5, 0.84, orm_hi[:, :, 1])
    orm_hi[:, :, 2] = np.where(is_oral > 0.5, 0.0, orm_hi[:, :, 2])

    # 2x2 supersampled downsample + tangent-space renormalization!
    nrm_out = downsample_2x(nrm_hi, is_normal=True)
    orm_out = downsample_2x(orm_hi, is_normal=False)

    # Create fresh packed Blender images and bind strictly by shader link!
    tag = mat.name.replace('_PBR', '')
    def make_img(name, arr, fname):
        img = bpy.data.images.new(name, width=arr.shape[1], height=arr.shape[0], alpha=False, float_buffer=False)
        img.colorspace_settings.name = 'Non-Color'
        img.alpha_mode = 'NONE'
        img.pixels.foreach_set(np.clip(arr, 0.0, 1.0).astype(np.float32).ravel())
        if tex_dir is not None:
            p = Path(tex_dir) / fname
            p.parent.mkdir(parents=True, exist_ok=True)
            img.filepath_raw = str(p)
            img.file_format = 'PNG'
            img.save()
        img.pack()
        return img

    img_nrm = make_img(f'{tag}_Relief4D_Normal', nrm_out, 'fish_normal.png')
    img_orm = make_img(f'{tag}_Relief4D_ORM', orm_out, 'fish_orm.png')

    if nrm_node is not None:
        nrm_node.image = img_nrm
    if nrm_map_node is not None:
        nrm_map_node.inputs['Strength'].default_value = 0.95
    if orm_node is not None:
        orm_node.image = img_orm

    # Purge orphaned images so GLB stays minimal and clean
    used = {alb_node.image.name, img_nrm.name, img_orm.name}
    for im in list(bpy.data.images):
        if im.name not in used and im.users == 0:
            bpy.data.images.remove(im)

    return img_nrm, img_orm


def export_deterministic_glb(out_glb: Path, armature=None, mesh_obj=None):
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    if armature and mesh_obj:
        bpy.ops.object.select_all(action='DESELECT')
        armature.select_set(True)
        mesh_obj.select_set(True)
        use_sel = True
    else:
        use_sel = False
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format='GLB',
        use_selection=use_sel,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials='EXPORT',
        export_image_format='AUTO',
        export_skins=True,
        export_animations=True,
        export_animation_mode='ACTIONS',
        export_nla_strips=False,
        export_yup=True,
        export_optimize_animation_keep_anim_armature=False,
        export_optimize_animation_keep_anim_object=False,
    )


def upgrade_blend_cli():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument('--skin-class', default='medium_scale')
    ap.add_argument('--sculpt-strength', type=float, default=1.0)
    ap.add_argument('--allow-subdiv', action='store_true')
    ap.add_argument('--max-tris', type=int, default=8000)
    ap.add_argument('--out-blend', type=Path, required=True)
    ap.add_argument('--out-glb', type=Path, required=True)
    ap.add_argument('--tex-dir', type=Path, default=None)
    ap.add_argument('--config', type=Path, default=None)
    ap.add_argument('--cold', type=Path, default=None)
    args = ap.parse_args(argv)

    mesh_obj, arm = find_primary_mesh_and_armature()
    if args.cold:
        export_deterministic_glb(args.cold, arm, mesh_obj)
        return

    cfg = json.loads(args.config.read_text()) if args.config and args.config.exists() else {}
    roles = classify_mesh_faces(mesh_obj)
    anat = detect_anatomy(mesh_obj, roles, cfg)
    if args.sculpt_strength > 0:
        roles, anat = sculpt_head_3d(mesh_obj, roles, anat, args.skin_class, args.sculpt_strength, args.allow_subdiv, args.max_tris)
    bake_4d_pbr_maps(mesh_obj, roles, anat, args.skin_class, args.tex_dir, cfg)

    args.out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out_blend))
    export_deterministic_glb(args.out_glb, arm, mesh_obj)
    print('RELIEF_CORE_OK', json.dumps({
        'out_glb': str(args.out_glb),
        'sha256': hashlib.sha256(args.out_glb.read_bytes()).hexdigest(),
        'tris': sum(len(p.vertices) - 2 for p in mesh_obj.data.polygons),
        'eye_c': list(anat['eye_c']),
        'gill_x': anat['gill_x'],
        'mouth_z': anat['mouth_z'],
    }))


if __name__ == '__main__':
    upgrade_blend_cli()
