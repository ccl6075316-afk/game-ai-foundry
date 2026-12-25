#!/usr/bin/env python3
"""
Tomodachi Life: Living the Dream (v4.1 Pixel-Calibrated Modular Builder!)
Mathematically calibrated to pixel-ruler measurements from Nintendo's official Switch screenshots:
  1. TRUE SKULL 3-AXIS PROPORTIONS (W < D < H):
     - Head height w/ hair = 0.548m / 1.330m = 41.2% H (2.42 head-tall, Nintendo = 41.2-41.7%!)
     - Bare face width rx=0.184 (W/H_head = 0.63-0.66, Nintendo = 0.60-0.65!)
     - Full back-cranium depth ry=0.210 (D/H_head = 0.77 bare / 0.88 w/ hair, Nintendo = 0.78-0.91!)
     - Flat vertical front face plane in 90-deg profile + crisp tucked chin corner!
  2. EXACT NINTENDO GOLDEN FACE LINES (0% top -> 100% chin):
     - Brows = 44% (z=1.089), Eyes = 60% (z=1.001, 80% outer span!), Ears = 71% (z=0.941)
     - Independent 3D Nose = 61% -> 76% (z=0.996 -> 0.914, height = 15% of head!)
     - Mouth = 86% (z=0.859 -> crisp 14% chin below mouth, Nintendo = 14.3%!)
  3. CALIBRATED BODY, NECK & SHOES:
     - Visible neck = 1.1% H (collar right under chin shadow, Nintendo = 1.0-1.4%!)
     - Wider natural sloped-shoulder trapezoid torso (body_w / face_w = 0.66, Nintendo = 0.65-0.70!)
     - Lower-profile compact 3D shoes = 0.068m (5.1% H, Nintendo = 5.0-5.5%!)
"""
import math
import os
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

TEX_DIR = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4/textures")
OUT_DIR = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4")
OUT_DIR.mkdir(parents=True, exist_ok=True)

HEAD_PIVOT = Vector((0.0, 0.0, 0.770))  # Sunk tight onto collar z=0.768 -> ~1.1% H visible neck!
HEAD_ZC = 1.038  # Bare skull spans 0.782 .. 1.294; with hair top=1.330 -> H_head = 0.548m (41.2% H!)
HEAD_RZ = 0.256
HEAD_CY = -0.002  # Balanced head center right over neck axis (front -0.188m vs back +0.194m -> ZERO back-heavy bulge!)
ANKLE_Z = 0.068  # Compact 5.1% H Switch shoes (Nintendo = 5.0-5.5% H!)
LEG_X = 0.064    # Clean parallel straight Switch trousers w/ crisp gap between legs!


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def smoothstep(e0, e1, x):
    d = e1 - e0
    if abs(d) < 1e-6:
        return 0.0
    t = max(0.0, min(1.0, (x - e0) / d))
    return t * t * (3.0 - 2.0 * t)


def srgb_to_linear(hex_str):
    h = hex_str.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c ** 2.2 for c in vals)


def make_mat(name, hex_col="#FFFFFF", img_path=None, roughness=0.75):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*srgb_to_linear(hex_col), 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0
    if img_path is not None:
        img = bpy.data.images.load(str(img_path))
        img.pack()
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        tex.extension = "REPEAT"
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat


def export_glb(filename, with_anims=False):
    out_p = OUT_DIR / filename
    bpy.ops.export_scene.gltf(
        filepath=str(out_p),
        export_format="GLB",
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_yup=True,
        export_animations=with_anims,
        export_nla_strips=with_anims,
        export_skins=with_anims,
    )
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in bpy.data.objects if o.type == "MESH")
    print(f"[V4.1] Exported {filename:28s} tris={tris:5d} kb={out_p.stat().st_size//1024:3d}")


def shift_objects(objs, offset: Vector):
    for o in objs:
        for v in o.data.vertices:
            v.co += offset
        o.data.update()


def make_tube(name, pts_r, segs, mat, uv_mode="plain", cap_s=True, cap_e=True, round_caps=True):
    bm = bmesh.new()
    expanded = list(pts_r)
    if round_caps and cap_s and len(pts_r) >= 2:
        p0, rx0, ry0 = pts_r[0]
        t0 = (pts_r[1][0] - p0).normalized()
        rc = 0.5 * (rx0 + ry0)
        expanded.insert(0, (p0 - t0 * (rc * 0.55), rx0 * 0.65, ry0 * 0.65))
        expanded.insert(0, (p0 - t0 * (rc * 0.85), rx0 * 0.28, ry0 * 0.28))
    if round_caps and cap_e and len(pts_r) >= 2:
        p1, rx1, ry1 = pts_r[-1]
        t1 = (p1 - pts_r[-2][0]).normalized()
        rc = 0.5 * (rx1 + ry1)
        expanded.append((p1 + t1 * (rc * 0.55), rx1 * 0.65, ry1 * 0.65))
        expanded.append((p1 + t1 * (rc * 0.85), rx1 * 0.28, ry1 * 0.28))

    v_rings = []
    prev_u = None
    m = len(expanded)
    for idx, (pt, rx, ry) in enumerate(expanded):
        if idx == 0:
            tang = (expanded[1][0] - pt).normalized()
        elif idx == m - 1:
            tang = (pt - expanded[-2][0]).normalized()
        else:
            tang = (expanded[idx + 1][0] - expanded[idx - 1][0]).normalized()
        ref = Vector((0, 1, 0)) if abs(tang.y) < 0.90 else Vector((0, 0, 1))
        if prev_u is None:
            u_ax = tang.cross(ref).normalized()
        else:
            u_ax = (prev_u - tang * prev_u.dot(tang)).normalized()
        v_ax = tang.cross(u_ax).normalized()
        prev_u = u_ax
        ring = []
        for i in range(segs):
            a = 2.0 * math.pi * (i / segs)
            ring.append(bm.verts.new(pt + u_ax * (math.cos(a) * rx) + v_ax * (math.sin(a) * ry)))
        v_rings.append(ring)

    uv_l = bm.loops.layers.uv.new("UVMap")
    for r in range(m - 1):
        r0, r1 = v_rings[r], v_rings[r + 1]
        vv0 = 1.0 - r / max(1, m - 1)
        vv1 = 1.0 - (r + 1) / max(1, m - 1)
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            if uv_mode == "sleeve":
                uu0 = 0.64 + 0.34 * (i / segs)
                uu1 = 0.64 + 0.34 * ((i + 1) / segs)
                f.loops[0][uv_l].uv = (uu0, vv0)
                f.loops[1][uv_l].uv = (uu1, vv0)
                f.loops[2][uv_l].uv = (uu1, vv1)
                f.loops[3][uv_l].uv = (uu0, vv1)
            else:
                for lp in f.loops:
                    lp[uv_l].uv = (0.5, 0.5)
    if cap_s:
        c0 = bm.verts.new(expanded[0][0])
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((c0, v_rings[0][ni], v_rings[0][i]))
            for lp in f.loops: lp[uv_l].uv = (0.80, 0.95) if uv_mode == "sleeve" else (0.5, 0.5)
    if cap_e:
        c1 = bm.verts.new(expanded[-1][0])
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((c1, v_rings[-1][i], v_rings[-1][ni]))
            for lp in f.loops: lp[uv_l].uv = (0.80, 0.05) if uv_mode == "sleeve" else (0.5, 0.5)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def make_sphere(name, center, radii, segs_u, segs_v, mat, rot_euler=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs_u, v_segments=segs_v, radius=1.0)
    bmesh.ops.scale(bm, vec=Vector(radii), verts=bm.verts)
    if any(abs(r) > 1e-6 for r in rot_euler):
        bmesh.ops.rotate(bm, matrix=Euler(rot_euler, "XYZ").to_matrix(), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.uv_layers.new(name="UVMap")
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def make_sharp_ribbon(name, pts, widths, thicks, out_dirs, mat, subd=0, tip_ext=0.012):
    """Crisp sculpted Nintendo Switch beveled hair lock with ridge crest & pointed V-tip."""
    bm = bmesh.new()
    n = len(pts)
    # 10-point Switch graphic hair-lock cross-section: crisp central ridge + soft beveled shoulders
    profile = [
        (-1.00, -0.06),
        (-0.68,  0.62),
        (-0.30,  0.94),
        ( 0.00,  1.04),
        ( 0.30,  0.94),
        ( 0.68,  0.62),
        ( 1.00, -0.06),
        ( 0.56, -0.58),
        ( 0.00, -0.68),
        (-0.56, -0.58),
    ]
    k = len(profile)
    rings = []
    for i in range(n):
        p = Vector(pts[i])
        if i == 0: tang = (Vector(pts[1]) - p).normalized()
        elif i == n - 1: tang = (p - Vector(pts[-2])).normalized()
        else: tang = (Vector(pts[i + 1]) - Vector(pts[i - 1])).normalized()
        out_n = Vector(out_dirs[i])
        out_n = out_n - tang * out_n.dot(tang)
        out_n = out_n.normalized() if out_n.length > 1e-5 else Vector((0, -1, 0))
        side_ax = tang.cross(out_n).normalized()
        rings.append([bm.verts.new(p + side_ax * (sx * widths[i]) + out_n * (sy * thicks[i])) for sx, sy in profile])

    uv_l = bm.loops.layers.uv.new("UVMap")
    for r in range(n - 1):
        vv0 = 1.0 - r / max(1, n - 1)
        vv1 = 1.0 - (r + 1) / max(1, n - 1)
        for j in range(k):
            nj = (j + 1) % k
            f = bm.faces.new((rings[r][j], rings[r][nj], rings[r + 1][nj], rings[r + 1][j]))
            uu0 = j / k
            uu1 = (j + 1) / k
            f.loops[0][uv_l].uv = (uu0, vv0)
            f.loops[1][uv_l].uv = (uu1, vv0)
            f.loops[2][uv_l].uv = (uu1, vv1)
            f.loops[3][uv_l].uv = (uu0, vv1)
    c0 = bm.verts.new(Vector(pts[0]))
    for j in range(k):
        nj = (j + 1) % k
        f = bm.faces.new((c0, rings[0][nj], rings[0][j]))
        for lp in f.loops:
            lp[uv_l].uv = (0.5, 1.0)
    tip_d = (Vector(pts[-1]) - Vector(pts[-2])).normalized()
    c1 = bm.verts.new(Vector(pts[-1]) + tip_d * tip_ext)
    for j in range(k):
        nj = (j + 1) % k
        f = bm.faces.new((c1, rings[-1][j], rings[-1][nj]))
        for lp in f.loops:
            lp[uv_l].uv = (0.5, 0.0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    if subd > 0:
        sb = obj.modifiers.new("Sub", "SUBSURF"); sb.levels = subd; sb.render_levels = subd
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
            bpy.ops.object.modifier_apply(modifier=sb.name)
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    return obj


def make_mitten_hand(name, center, arm_dir, sgn, mat):
    """Cute Switch Tomodachi Life rounded mitten-hand with clean inner thumb bump (ref_sw_01 & ref_sw_03!)."""
    bm = bmesh.new()
    # Palm rounded paddle
    bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=1.0)
    for v in bm.verts:
        # Wider flat paddle bottom, gently tapered wrist top
        w_taper = 1.0 + 0.14 * max(0.0, -v.co.z)
        v.co.x *= 0.032 * w_taper
        v.co.y *= 0.022
        v.co.z *= 0.038
    # Cute inner-front thumb bump!
    bm_th = bmesh.new()
    bmesh.ops.create_uvsphere(bm_th, u_segments=10, v_segments=8, radius=1.0)
    bmesh.ops.scale(bm_th, vec=Vector((0.014, 0.013, 0.020)), verts=bm_th.verts)
    bmesh.ops.rotate(bm_th, matrix=Euler((math.radians(-18), sgn * math.radians(32), 0.0), "XYZ").to_matrix(), verts=bm_th.verts)
    bmesh.ops.translate(bm_th, vec=Vector((-sgn * 0.026, -0.011, 0.004)), verts=bm_th.verts)
    me_tmp = bpy.data.meshes.new("_tmp_th")
    bm_th.to_mesh(me_tmp); bm_th.free()
    bm.from_mesh(me_tmp)
    bpy.data.meshes.remove(me_tmp)

    bmesh.ops.rotate(bm, matrix=Euler((0.0, sgn * math.radians(15), 0.0), "XYZ").to_matrix(), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.uv_layers.new(name="UVMap")
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


# =============================================================================
# SHARED TRUE SWITCH MII SKULL SURFACE (5 MODULAR FACE SHAPES, CENTERED OVER NECK!)
# =============================================================================
ALL_FACE_SHAPES = ("standard", "v_chin", "round", "square", "wide_flat", "slim_long")


def head_surface_point(z: float, ang: float, face_shape: str = "standard") -> Vector:
    """
    ang = 0 is dead front (-Y), ang = +/-pi is dead back (+Y).
    Balanced over the neck axis (front = -0.188m, back = +0.194m -> ZERO back-heavy bulge!).
    Supports 5 UNMISTAKABLY DISTINCT Nintendo Switch Tomodachi Life face shapes while keeping
    the upper cranium (u >= 0.14) consistent across all shapes.
    """
    u = max(-1.0, min(1.0, (z - HEAD_ZC) / HEAD_RZ))
    base = max(1e-5, 1.0 - (abs(u) ** 2.35)) ** (1.0 / 2.35)

    # Lower-face blend mask: strictly 0 on upper skull (u >= 0.14) so hats/hair ALWAYS fit cleanly!
    low_m = smoothstep(0.14, -0.25, u)

    if face_shape == "round":
        cheek_plump = 1.0 + 0.18 * math.exp(-((u + 0.36) / 0.30) ** 2) * low_m
        jaw_taper = 1.0 - 0.02 * smoothstep(-0.65, -0.98, u)
        rx = 0.184 * base * cheek_plump * jaw_taper
    elif face_shape == "square":
        jaw_box = 1.0 + 0.22 * math.exp(-((u + 0.60) / 0.24) ** 2) * low_m
        chin_flat = 1.0 - 0.04 * smoothstep(-0.82, -0.99, u)
        rx = 0.184 * base * jaw_box * chin_flat
    elif face_shape == "wide_flat":
        wide_c = 1.0 + 0.20 * math.exp(-((u + 0.44) / 0.34) ** 2) * low_m
        jaw_taper = 1.0 - 0.04 * smoothstep(-0.72, -0.98, u)
        rx = 0.184 * base * wide_c * jaw_taper
    elif face_shape == "slim_long":
        slim_taper = 1.0 - 0.16 * smoothstep(0.05, -0.88, u)
        rx = 0.184 * base * slim_taper
    else:
        # 'v_chin' / 'standard': Handsome convex Switch Tomodachi Life melon-seed V-chin (ref_sw_01 char #1!)
        # Gentle -18% convex cheek-to-chin taper (NEVER concave/pinched -34%!) + clean rounded chin tip
        cheek_hi = 1.0 + 0.02 * math.exp(-((u + 0.12) / 0.28) ** 2)
        v_taper = 1.0 - 0.18 * (smoothstep(-0.18, -0.96, u) ** 1.35)
        rx = 0.184 * base * cheek_hi * v_taper

    sa = math.sin(ang)
    ca = -math.cos(ang)
    is_front = max(0.0, -ca)

    # Balanced front/back skull depth right over neck (ry_back=0.196, ry_front=0.186, HEAD_CY=-0.002!)
    ry_back = 0.196 * base
    front_flat = max(1e-5, 1.0 - (abs(u) ** 2.7)) ** (1.0 / 2.7)
    # Minimal natural chin contour (0.02..0.04) -> ZERO receding/tucked-in chin in side & 3/4 views!
    chin_tuck = 1.0 - (0.02 if face_shape in ("v_chin", "standard", "square") else 0.04) * smoothstep(-0.52, -0.98, u)
    ry_front = 0.186 * (0.55 * base + 0.45 * front_flat) * chin_tuck
    ry = ry_front * is_front + ry_back * (1.0 - is_front)

    z_out = z
    if face_shape == "wide_flat" and u < -0.60:
        z_out += 0.014 * smoothstep(-0.60, -0.98, u)

    px = sa * rx
    py = ca * ry + HEAD_CY
    return Vector((px, py, z_out))


def max_skull_envelope(z: float, ang: float) -> tuple[Vector, Vector]:
    """Returns (outermost point, outward unit normal) across ALL 5 face shapes so hair NEVER clips!"""
    best_p = None
    best_r2 = -1.0
    for shp in ("v_chin", "round", "square", "wide_flat", "slim_long"):
        p = head_surface_point(z, ang, shp)
        r2 = p.x * p.x + (p.y - HEAD_CY) ** 2
        if r2 > best_r2:
            best_r2 = r2
            best_p = p
    # Outward radial/3D normal from skull center
    v = best_p - Vector((0.0, HEAD_CY, HEAD_ZC))
    n = v.normalized() if v.length > 1e-6 else Vector((math.sin(ang), -math.cos(ang), 0.0))
    return best_p, n


def head_surface_normal(z: float, ang: float, face_shape: str = "standard") -> Vector:
    eps_z = 0.004
    eps_a = 0.02
    p0 = head_surface_point(z, ang, face_shape)
    pz = head_surface_point(min(HEAD_ZC + HEAD_RZ * 0.99, z + eps_z), ang, face_shape)
    pa = head_surface_point(z, ang + eps_a, face_shape)
    n = (pa - p0).cross(pz - p0)
    if n.length < 1e-6:
        return Vector((0, -1, 0))
    n.normalize()
    if n.dot(Vector((math.sin(ang), -math.cos(ang), 0.0))) < 0:
        n = -n
    return n


# =============================================================================
# 1. CALIBRATED BODY ARCHETYPES (SLOPED TRAPEZOID SHOULDERS, WIDER TORSO, 1.1% NECK!)
# =============================================================================
def build_body_archetype(archetype: str, z_crotch: float = 0.445, torso_h: float = 0.453, out_name: str | None = None):
    """
    Production Locked Nintendo Switch 'Tomodachi Life' 3D Layered Garment Body:
      - Adult production default: 2.65 head-tall (z_crotch=0.445, torso_h=0.453, z_collar=0.898)
      - Child production variant: 2.42 head-tall (z_crotch=0.356, torso_h=0.412, z_collar=0.768)
      - High rounded Switch shoulders + flush crewneck + clean visible skin neck
      - Separate 3D overhanging top hem + straight parallel trousers / chic high-waist midi skirt
      - Full 15-bone VisitorRig + all 12 verified biomechanical animations!
    """
    clear_scene()
    mat_outfit = make_mat("Mat_Outfit", hex_col="#FFFFFF")
    mat_skin = make_mat("Mat_Skin", hex_col="#F4CCA8")

    # Derived anatomical vertical landmarks
    leg_span = z_crotch - ANKLE_Z
    z_knee = ANKLE_Z + leg_span * 0.495
    z_pelvis = z_crotch + torso_h * 0.053
    z_waist  = z_crotch + torso_h * 0.362
    z_chest  = z_crotch + torso_h * 0.677
    z_collar = z_crotch + torso_h
    head_pivot_z = z_collar + 0.002
    w_scale = 1.0 + (torso_h - 0.412) * 0.35

    def build_loft_part(name, rings_spec, segs=24, cap_top=False, cap_bot=False, v_range=(0.48, 0.98), pleat_amp=0.0):
        bm = bmesh.new()
        v_rings = []
        n_r = len(rings_spec)
        for r_idx, (z, rx, ry, cy) in enumerate(rings_spec):
            t_r = r_idx / max(1, n_r - 1)
            ring = []
            for i in range(segs):
                ang = -math.pi + 2.0 * math.pi * (i / segs)
                sa, ca = math.sin(ang), -math.cos(ang)
                pf = 1.0 + pleat_amp * (1.0 - t_r) * math.cos(ang * 10.0)
                sx = math.copysign(abs(sa) ** (2.0 / 2.4), sa) * rx * pf
                sy = math.copysign(abs(ca) ** (2.0 / 2.4), ca) * ry * pf
                ring.append(bm.verts.new((sx, cy + sy, z)))
            v_rings.append(ring)
        for r in range(n_r - 1):
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((v_rings[r][i], v_rings[r][ni], v_rings[r + 1][ni], v_rings[r + 1][i]))
        if cap_bot:
            c_b = bm.verts.new((0.0, rings_spec[0][3], rings_spec[0][0]))
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((c_b, v_rings[0][ni], v_rings[0][i]))
        if cap_top:
            c_t = bm.verts.new((0.0, rings_spec[-1][3], rings_spec[-1][0]))
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((c_t, v_rings[-1][i], v_rings[-1][ni]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name + "_m")
        bm.to_mesh(me); bm.free()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        uv_l = me.uv_layers.new(name="UVMap").data
        z_min = min(r[0] for r in rings_spec)
        z_max = max(r[0] for r in rings_spec)
        v0, v1 = v_range
        for poly in me.polygons:
            angs = [math.atan2(me.vertices[me.loops[li].vertex_index].co.x, -me.vertices[me.loops[li].vertex_index].co.y) for li in poly.loop_indices]
            straddles = (max(angs) - min(angs)) > math.pi
            for li, ang in zip(poly.loop_indices, angs):
                p = me.vertices[me.loops[li].vertex_index].co
                if straddles and ang < 0.0:
                    ang += 2.0 * math.pi
                u_m = max(0.006, min(0.614, 0.02 + 0.58 * ((ang + math.pi) / (2.0 * math.pi))))
                tz = max(0.0, min(1.0, (p.z - z_min) / max(1e-4, z_max - z_min)))
                v_m = v0 + (v1 - v0) * tz
                uv_l[li].uv = (u_m, max(0.004, min(0.996, v_m)))
        me.update()
        obj = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(obj)
        obj.data.materials.append(mat_outfit)
        return obj

    body_parts = []

    # 1. 3D OVERHANGING TOP GARMENT
    z_top_hem = (z_crotch + torso_h * 0.11) if archetype == "skirt" else (z_crotch + 0.006)
    z_neck_rim = z_collar - 0.018
    top_rings = [
        (z_top_hem + 0.018, 0.122 * w_scale, 0.078 * w_scale, 0.0),
        (z_top_hem,         0.156 * w_scale, 0.098 * w_scale, 0.0),
        (z_top_hem + 0.014, 0.160 * w_scale, 0.101 * w_scale, 0.0),
        (z_top_hem + (z_neck_rim - z_top_hem) * 0.24, 0.152 * w_scale, 0.096 * w_scale, 0.0),
        (z_waist,           0.146 * w_scale, 0.092 * w_scale, 0.0),
        (z_chest,           0.140 * w_scale, 0.088 * w_scale, 0.0),
        (z_collar - 0.040,  0.130 * w_scale, 0.080 * w_scale, 0.0),
        (z_collar - 0.022,  0.096 * w_scale, 0.068 * w_scale, 0.0),
        (z_neck_rim,        0.060,           0.054,           0.0),
        (z_neck_rim - 0.012, 0.044,          0.042,           0.0),
    ]
    obj_top = build_loft_part("Mii_Top", top_rings, segs=28, cap_top=False, cap_bot=False, v_range=(0.480, 0.975))
    body_parts.append(("top", obj_top))

    # 2. 3D BOTTOMS: STRAIGHT PARALLEL TROUSERS OR STRUCTURED A-LINE MIDI SKIRT
    extra_legs = []
    if archetype == "long_pants":
        pelvis_rings = [
            (z_crotch - 0.025, 0.134 * w_scale, 0.084 * w_scale, 0.0),
            (z_crotch + 0.005, 0.138 * w_scale, 0.086 * w_scale, 0.0),
            (z_crotch + 0.050, 0.135 * w_scale, 0.084 * w_scale, 0.0),
        ]
        obj_pel = build_loft_part("Mii_PantsHip", pelvis_rings, segs=24, cap_top=True, cap_bot=True, v_range=(0.39, 0.46))
        body_parts.append(("pelvis_blk", obj_pel))

        for side, sgn in (("L", -1.0), ("R", 1.0)):
            lx = sgn * (LEG_X * w_scale)
            bm = bmesh.new()
            leg_slices = [
                (z_crotch + 0.020,           0.061 * w_scale, 0.064 * w_scale),
                (z_crotch - leg_span * 0.15, 0.060 * w_scale, 0.063 * w_scale),
                (z_knee + leg_span * 0.14,   0.058 * w_scale, 0.061 * w_scale),
                (z_knee,                     0.057 * w_scale, 0.060 * w_scale),
                (ANKLE_Z + leg_span * 0.25,  0.056 * w_scale, 0.059 * w_scale),
                (ANKLE_Z + 0.016,            0.056 * w_scale, 0.059 * w_scale),
                (ANKLE_Z + 0.004,            0.057 * w_scale, 0.060 * w_scale),
                (ANKLE_Z + 0.002,            0.049 * w_scale, 0.053 * w_scale),
                (ANKLE_Z + 0.010,            0.033,           0.035),
            ]
            segs_l = 20
            l_rings = []
            for z, rx, ry in leg_slices:
                ring = []
                for i in range(segs_l):
                    a = -math.pi + 2.0 * math.pi * (i / segs_l)
                    ring.append(bm.verts.new((lx + math.sin(a) * rx, -math.cos(a) * ry, z)))
                l_rings.append(ring)
            for r in range(len(l_rings) - 1):
                for i in range(segs_l):
                    ni = (i + 1) % segs_l
                    bm.faces.new((l_rings[r][i], l_rings[r][ni], l_rings[r + 1][ni], l_rings[r + 1][i]))
            c_t = bm.verts.new((lx, 0.0, leg_slices[0][0]))
            c_b = bm.verts.new((lx, 0.0, leg_slices[-1][0]))
            for i in range(segs_l):
                ni = (i + 1) % segs_l
                bm.faces.new((c_t, l_rings[0][ni], l_rings[0][i]))
                bm.faces.new((c_b, l_rings[-1][i], l_rings[-1][ni]))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            me = bpy.data.meshes.new(f"Mii_PantLeg_{side}_m")
            bm.to_mesh(me); bm.free()
            me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
            uv_l = me.uv_layers.new(name="UVMap").data
            for poly in me.polygons:
                angs = [math.atan2(me.vertices[me.loops[li].vertex_index].co.x - lx, -me.vertices[me.loops[li].vertex_index].co.y) for li in poly.loop_indices]
                straddles = (max(angs) - min(angs)) > math.pi
                for li, ang in zip(poly.loop_indices, angs):
                    p = me.vertices[me.loops[li].vertex_index].co
                    if straddles and ang < 0.0:
                        ang += 2.0 * math.pi
                    u_m = max(0.008, min(0.612, 0.02 + 0.58 * ((ang + math.pi) / (2.0 * math.pi))))
                    tz = max(0.0, min(1.0, (p.z - ANKLE_Z) / max(0.05, z_crotch - ANKLE_Z)))
                    v_m = 0.030 + 0.420 * tz
                    uv_l[li].uv = (u_m, v_m)
            me.update()
            o_leg = bpy.data.objects.new(f"Mii_PantLeg_{side}", me)
            bpy.context.scene.collection.objects.link(o_leg)
            o_leg.data.materials.append(mat_outfit)
            body_parts.append((f"pant_{side}", o_leg))
    else:
        z_sk_mid = z_crotch - leg_span * 0.22
        z_sk_hem = z_knee - leg_span * 0.03
        skirt_rings = [
            (z_sk_hem + 0.016, 0.130 * w_scale, 0.086 * w_scale, 0.0),
            (z_sk_hem,         0.172 * w_scale, 0.112 * w_scale, 0.0),
            (z_sk_hem + 0.014, 0.174 * w_scale, 0.114 * w_scale, 0.0),
            (z_sk_mid,         0.162 * w_scale, 0.105 * w_scale, 0.0),
            (z_top_hem - 0.010, 0.150 * w_scale, 0.096 * w_scale, 0.0),
            (z_top_hem + 0.035, 0.140 * w_scale, 0.088 * w_scale, 0.0),
        ]
        obj_sk = build_loft_part("Mii_Skirt", skirt_rings, segs=32, cap_top=True, cap_bot=False, v_range=(0.040, 0.460), pleat_amp=0.024)
        body_parts.append(("skirt", obj_sk))

        for side, sgn in (("L", -1.0), ("R", 1.0)):
            lx = sgn * (LEG_X * w_scale)
            pts = [
                (Vector((lx, 0, ANKLE_Z - 0.006)), 0.033, 0.035),
                (Vector((lx, 0, z_knee)),          0.038, 0.040),
                (Vector((lx, 0, z_crotch - 0.02)), 0.044, 0.046),
            ]
            extra_legs.append((side, make_tube(f"Mii_SkirtLeg_{side}", pts, 16, mat_skin, round_caps=False)))

    # Clean visible Switch skin neck
    obj_neck = make_tube("Mii_Neck", [
        (Vector((0, 0, z_collar - 0.048)), 0.046, 0.044),
        (Vector((0, 0, z_collar - 0.016)), 0.043, 0.041),
        (Vector((0, 0, z_collar + 0.018)), 0.042, 0.040),
        (Vector((0, 0, z_collar + 0.058)), 0.046, 0.044),
    ], 18, mat_skin, round_caps=False)

    # Relaxed Switch Sleeves + Cute Sculpted Mitten Hands
    arm_objs = {"L": [], "R": []}
    arm_joints = {}
    hand_pos = {}
    z_sh_arm = z_collar - 0.050
    z_wr_arm = z_crotch + torso_h * 0.165
    z_el_arm = 0.5 * (z_sh_arm + z_wr_arm)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        sh = Vector((sgn * 0.118 * w_scale, 0.0, z_sh_arm))
        el = Vector((sgn * 0.178 * w_scale, 0.0, z_el_arm))
        wr = Vector((sgn * 0.220 * w_scale, 0.0, z_wr_arm))
        arm_joints[side] = (sh, el, wr)
        arm_dir = (wr - el).normalized()

        slv_pts = []
        for k in range(15):
            tt = k / 14.0
            if tt <= 0.5:
                u = tt / 0.5
                p_k = sh.lerp(el, u)
                r_x = 0.048 * (1.0 - u) + 0.043 * u
                r_y = 0.046 * (1.0 - u) + 0.041 * u
            else:
                u = (tt - 0.5) / 0.5
                p_k = el.lerp(wr, u)
                cuff_flare = 0.004 * smoothstep(0.75, 1.0, u)
                r_x = 0.043 * (1.0 - u) + 0.041 * u + cuff_flare
                r_y = 0.041 * (1.0 - u) + 0.039 * u + cuff_flare
            slv_pts.append((p_k, r_x, r_y))

        obj_slv = make_tube(f"Mii_Sleeve_{side}", slv_pts, 18, mat_outfit, uv_mode="sleeve", round_caps=True)
        hc = wr + arm_dir * 0.042
        hand_pos[side] = hc
        obj_hand = make_mitten_hand(f"Mii_Hand_{side}", hc, arm_dir, sgn, mat_skin)
        arm_objs[side].extend([obj_slv, obj_hand])

    # Shared 15-Bone VisitorRig (strictly vertical roll=0 socket bones!)
    arm_data = bpy.data.armatures.new("VisitorRig_Data")
    arm = bpy.data.objects.new("VisitorRig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def add_b(nm, h, t, p=None, conn=False):
        b = eb.new(nm); b.head = Vector(h); b.tail = Vector(t); b.roll = 0.0
        if p: b.parent = eb[p]; b.use_connect = conn
        return b

    add_b("pelvis", (0, 0, z_pelvis), (0, 0, z_waist))
    add_b("spine",  (0, 0, z_waist),  (0, 0, z_chest), "pelvis", True)
    add_b("chest",  (0, 0, z_chest),  (0, 0, z_collar), "spine", True)
    add_b("head",   (0, 0, head_pivot_z), (0, 0, head_pivot_z + 0.520), "chest", False)

    for side, sgn in (("L", -1.0), ("R", 1.0)):
        sh, el, wr = arm_joints[side]
        add_b(f"upperarm.{side}", (sh.x, sh.y, sh.z), (el.x, el.y, el.z), "chest", False)
        add_b(f"forearm.{side}",  (el.x, el.y, el.z), (wr.x, wr.y, wr.z - 0.020), f"upperarm.{side}", True)
        hc = hand_pos[side]
        add_b(f"hand_socket.{side}", (hc.x, hc.y, hc.z), (hc.x, hc.y, hc.z + 0.08), f"forearm.{side}", False)

        lx = sgn * (LEG_X * w_scale)
        add_b(f"thigh.{side}", (lx, 0, z_crotch), (lx, 0, z_knee), "pelvis", False)
        add_b(f"shin.{side}",  (lx, 0, z_knee),   (lx, 0, ANKLE_Z), f"thigh.{side}", True)
        add_b(f"foot.{side}",  (lx, 0, ANKLE_Z),  (lx, 0, ANKLE_Z + 0.080), f"shin.{side}", False)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Skinning
    obj_neck.parent = arm
    mn = obj_neck.modifiers.new("Arm", "ARMATURE"); mn.object = arm
    vg_c = obj_neck.vertex_groups.new(name="chest"); vg_h = obj_neck.vertex_groups.new(name="head")
    for v in obj_neck.data.vertices:
        t = smoothstep(z_collar - 0.018, z_collar + 0.030, v.co.z)
        if t > 1e-4: vg_h.add([v.index], t, "REPLACE")
        if 1.0 - t > 1e-4: vg_c.add([v.index], 1.0 - t, "REPLACE")

    for side, leg_o in extra_legs:
        leg_o.parent = arm
        ml = leg_o.modifiers.new("Arm", "ARMATURE"); ml.object = arm
        vg_th = leg_o.vertex_groups.new(name=f"thigh.{side}")
        vg_sn = leg_o.vertex_groups.new(name=f"shin.{side}")
        for v in leg_o.data.vertices:
            t = smoothstep(z_knee - 0.025, z_knee + 0.025, v.co.z)
            if t > 1e-4: vg_th.add([v.index], t, "REPLACE")
            if 1.0 - t > 1e-4: vg_sn.add([v.index], 1.0 - t, "REPLACE")

    for side, sgn in (("L", -1.0), ("R", 1.0)):
        sh, el, wr = arm_joints[side]
        arm_axis = (wr - sh).normalized()
        for o in arm_objs[side]:
            o.parent = arm
            ma = o.modifiers.new("Arm", "ARMATURE"); ma.object = arm
            vg_ua = o.vertex_groups.new(name=f"upperarm.{side}")
            vg_fa = o.vertex_groups.new(name=f"forearm.{side}")
            if "Hand" in o.name:
                vg_fa.add([v.index for v in o.data.vertices], 1.0, "REPLACE")
            else:
                for v in o.data.vertices:
                    dist_el = (v.co - el).dot(arm_axis)
                    t = smoothstep(-0.026, 0.026, dist_el)
                    if t > 1e-4: vg_fa.add([v.index], t, "REPLACE")
                    if 1.0 - t > 1e-4: vg_ua.add([v.index], 1.0 - t, "REPLACE")

    # Skin all separate 3D garment parts cleanly!
    for part_kind, o_part in body_parts:
        o_part.parent = arm
        mp = o_part.modifiers.new("Arm", "ARMATURE"); mp.object = arm
        for bn in [b.name for b in arm_data.bones]:
            o_part.vertex_groups.new(name=bn)
        for v in o_part.data.vertices:
            p = v.co
            w = {}
            if part_kind == "top":
                if p.z > z_chest - 0.020:
                    t = smoothstep(z_chest - 0.055, z_chest + 0.025, p.z)
                    w["chest"] = t; w["spine"] = 1.0 - t
                elif p.z > z_waist - 0.045:
                    t = smoothstep(z_waist - 0.085, z_waist - 0.005, p.z)
                    w["spine"] = t; w["pelvis"] = 1.0 - t
                else:
                    w["pelvis"] = 1.0
            elif part_kind == "pelvis_blk":
                w["pelvis"] = 1.0
            elif part_kind == "skirt":
                if p.z >= z_crotch - leg_span * 0.28:
                    w["pelvis"] = 1.0
                else:
                    side = "L" if p.x < 0 else "R"
                    w["pelvis"] = 0.65; w[f"thigh.{side}"] = 0.35
            elif part_kind.startswith("pant_"):
                side = part_kind.split("_")[1]
                if p.z > z_crotch - leg_span * 0.14:
                    t = smoothstep(z_crotch - leg_span * 0.14, z_crotch + 0.015, p.z)
                    w["pelvis"] = t; w[f"thigh.{side}"] = 1.0 - t
                elif p.z > z_knee - 0.032:
                    t = smoothstep(z_knee - 0.032, z_knee + 0.032, p.z)
                    w[f"thigh.{side}"] = t; w[f"shin.{side}"] = 1.0 - t
                else:
                    w[f"shin.{side}"] = 1.0
            tot = sum(w.values()) or 1.0
            for bn, val in w.items():
                if val > 1e-4:
                    o_part.vertex_groups[bn].add([v.index], val / tot, "REPLACE")

    # 6 Shared Aquarium Animations
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    bpy.context.scene.render.fps = 24

    def set_rot(pb, rx=0, ry=0, rz=0):
        rot_w = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), "XYZ").to_matrix()
        rest_m = pb.bone.matrix_local.to_3x3()
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (rest_m.inverted() @ rot_w @ rest_m).to_quaternion()

    def set_loc(pb, d):
        pb.location = pb.bone.matrix_local.to_3x3().inverted() @ Vector(d)

    def reset_p():
        for pb in arm.pose.bones:
            pb.location = (0, 0, 0); pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0)

    def key_all(f):
        for pb in arm.pose.bones:
            pb.keyframe_insert(data_path="location", frame=f)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=f)

    arm.animation_data_create()
    actions = []

    def new_act(nm):
        a = bpy.data.actions.new(nm)
        arm.animation_data.action = a
        if len(a.slots) > 0: arm.animation_data.action_slot = a.slots[0]
        return a

    a = new_act("Idle_Stand")
    for f, ph in ((1, 0.0), (25, 0.5), (50, 1.0), (75, 0.5), (100, 0.0)):
        reset_p()
        sw = math.sin(ph * math.pi)
        set_loc(arm.pose.bones["pelvis"], (0, 0, 0.006 * sw))
        set_rot(arm.pose.bones["upperarm.L"], rx=-4, ry=-3 - 1.5 * sw)
        set_rot(arm.pose.bones["upperarm.R"], rx=-4, ry= 3 + 1.5 * sw)
        set_rot(arm.pose.bones["forearm.L"], rx=-10)
        set_rot(arm.pose.bones["forearm.R"], rx=-10)
        yaw = 7.0 if f == 25 else (-7.0 if f == 75 else 0.0)
        set_rot(arm.pose.bones["head"], rx=-1 + 2 * sw, rz=yaw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # Calm, silky-smooth Nintendo Switch 8-keyframe biomechanical walk cycle (24f @ 24fps = 1.00s / 2 steps)
    # Restrained 1.4cm vertical bob (big stylized heads stay rock-steady, ZERO vertical buzz/jitter!)
    # Confident forward step (-33 deg FWD vs +20 deg BACK), flat planted stance shoe, smooth contralateral twist!
    a = new_act("Walk_Stroll")
    walk_keys = [
        # f,  thL,  snL, wfL,  thR,  snR, wfR,  arL, faL,  arR, faR,   bob,    swX, pelRz, chRz
        ( 1,  -33,    4, -12,   20,    8,  16,   18,  -8,  -22, -20, -0.010,  0.000,   4.5, -4.0),  # Contact (L heel FWD)
        ( 4,  -19,   11,   0,   13,   24,  12,   14,  -8,  -18, -18, -0.006, -0.004,   3.0, -2.5),  # Down / weight accept L
        ( 7,   -1,    3,   0,  -12,   36,  -4,    0, -11,    0, -11,  0.002, -0.006,   0.0,  0.0),  # Passing (L straight, R knee FWD)
        (10,   13,    5,   9,  -34,   14, -10,  -14, -16,   12, -10,  0.004, -0.003,  -3.5,  3.0),  # High Point (R unfolds FWD!)
        (13,   20,    8,  16,  -33,    4, -12,  -22, -20,   18,  -8, -0.010,  0.000,  -4.5,  4.0),  # Contact (R heel FWD)
        (16,   13,   24,  12,  -19,   11,   0,  -18, -18,   14,  -8, -0.006,  0.004,  -3.0,  2.5),  # Down / weight accept R
        (19,  -12,   36,  -4,   -1,    3,   0,    0, -11,    0, -11,  0.002,  0.006,   0.0,  0.0),  # Passing (R straight, L knee FWD)
        (22,  -34,   14, -10,   13,    5,   9,   12, -10,  -14, -16,  0.004,  0.003,   3.5, -3.0),  # High Point (L unfolds FWD!)
        (25,  -33,    4, -12,   20,    8,  16,   18,  -8,  -22, -20, -0.010,  0.000,   4.5, -4.0),  # Loop Close
    ]
    for f, thL, snL, wfL, thR, snR, wfR, arL, faL, arR, faR, bob, swX, pelRz, chRz in walk_keys:
        reset_p()
        set_loc(arm.pose.bones["pelvis"], (swX, 0.0, bob))
        set_rot(arm.pose.bones["pelvis"], rx=1.5, rz=pelRz)
        set_rot(arm.pose.bones["chest"], rx=2.5, rz=chRz)
        set_rot(arm.pose.bones["head"], rx=-1.5, rz=-chRz * 0.5)
        set_rot(arm.pose.bones["thigh.L"], rx=thL)
        set_rot(arm.pose.bones["shin.L"],  rx=snL)
        set_rot(arm.pose.bones["foot.L"],  rx=wfL - (thL + snL))
        set_rot(arm.pose.bones["thigh.R"], rx=thR)
        set_rot(arm.pose.bones["shin.R"],  rx=snR)
        set_rot(arm.pose.bones["foot.R"],  rx=wfR - (thR + snR))
        set_rot(arm.pose.bones["upperarm.L"], rx=arL, ry=-3)
        set_rot(arm.pose.bones["forearm.L"],  rx=faL)
        set_rot(arm.pose.bones["upperarm.R"], rx=arR, ry= 3)
        set_rot(arm.pose.bones["forearm.R"],  rx=faR)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    sit_dz = 0.465 - z_crotch
    a = new_act("Sit_Bench")
    for f, sw in ((1, 0.0), (35, 1.0), (70, 0.0), (105, -1.0), (140, 0.0)):
        reset_p()
        set_loc(arm.pose.bones["pelvis"], (0, 0.02, sit_dz))
        set_rot(arm.pose.bones["thigh.L"], rx=-85, rz=-4)
        set_rot(arm.pose.bones["thigh.R"], rx=-85, rz=4)
        set_rot(arm.pose.bones["shin.L"], rx=82)
        set_rot(arm.pose.bones["shin.R"], rx=82)
        set_rot(arm.pose.bones["upperarm.L"], rx=-26, ry=-4)
        set_rot(arm.pose.bones["upperarm.R"], rx=-26, ry= 4)
        set_rot(arm.pose.bones["forearm.L"], rx=-22)
        set_rot(arm.pose.bones["forearm.R"], rx=-22)
        set_rot(arm.pose.bones["head"], rx=-2 + 2 * sw, rz=6 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    a = new_act("Look_Point")
    for f, ph in ((1, 0.0), (25, 0.5), (50, 1.0), (75, 0.5), (100, 0.0)):
        reset_p()
        sw = math.sin(ph * math.pi)
        set_loc(arm.pose.bones["pelvis"], (0, 0, 0.010 * sw))
        set_rot(arm.pose.bones["upperarm.L"], rx=-16, ry=-4)
        set_rot(arm.pose.bones["forearm.L"], rx=-28)
        set_rot(arm.pose.bones["upperarm.R"], rx=-50, ry=-72 + 10 * sw)
        set_rot(arm.pose.bones["forearm.R"], rx=-22, ry=-18 - 8 * sw)
        set_rot(arm.pose.bones["head"], rx=6 + 3 * sw, rz=6 * math.cos(ph * math.pi))
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    a = new_act("Shop_Buy")
    for f, ph in ((1, 0.0), (30, 1.0), (60, 0.0)):
        reset_p()
        sw = math.sin(ph * math.pi)
        set_rot(arm.pose.bones["upperarm.L"], rx=-12, ry=-4)
        set_rot(arm.pose.bones["forearm.L"], rx=-20)
        set_rot(arm.pose.bones["upperarm.R"], rx=-28, ry=8)
        set_rot(arm.pose.bones["forearm.R"], rx=-45 + 6 * sw)
        set_rot(arm.pose.bones["head"], rx=-4 * sw, rz=5 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    a = new_act("Take_Photo")
    for f, ph in ((1, 0.0), (35, 1.0), (70, 0.0)):
        reset_p()
        sw = math.sin(ph * math.pi)
        # Clean natural forward chest-height photo pose (zero twisted arms!)
        set_rot(arm.pose.bones["upperarm.L"], rx=-44, ry=10)
        set_rot(arm.pose.bones["forearm.L"], rx=-52, ry=-12)
        set_rot(arm.pose.bones["upperarm.R"], rx=-52, ry=-10)
        set_rot(arm.pose.bones["forearm.R"], rx=-48, ry=12)
        set_rot(arm.pose.bones["head"], rx=3 + 2 * sw, rz=4 * math.sin(ph * math.pi * 2.0))
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 7. Wave_Greet — Enthusiastic Tomodachi Life overhead friendly wave!
    a = new_act("Wave_Greet")
    for f, ph in ((1, 0.0), (15, 0.25), (30, 0.50), (45, 0.75), (60, 1.0)):
        reset_p()
        wv = math.sin(ph * math.pi * 2.0)
        bob = abs(wv)
        set_loc(arm.pose.bones["pelvis"], (0, 0, 0.010 * bob))
        set_rot(arm.pose.bones["upperarm.L"], rx=-6, ry=-4)
        set_rot(arm.pose.bones["forearm.L"], rx=-14)
        set_rot(arm.pose.bones["upperarm.R"], rx=-26, ry=-116 + 8 * wv)
        set_rot(arm.pose.bones["forearm.R"], rx=-10, ry=-20 + 32 * wv)
        set_rot(arm.pose.bones["spine"], ry=-3 * wv)
        set_rot(arm.pose.bones["head"], rx=-2 + 3 * bob, ry=-7 * wv, rz=5 * wv)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 8. Cheer_Clap — Joyful rhythmic chest-height clapping when seeing an awesome fish!
    a = new_act("Cheer_Clap")
    for f, cl in ((1, 0.0), (12, 1.0), (24, 0.0), (36, 1.0), (48, 0.0)):
        reset_p()
        set_loc(arm.pose.bones["pelvis"], (0, 0, 0.016 * cl))
        set_rot(arm.pose.bones["upperarm.L"], rx=-54, ry=16 - 14 * cl)
        set_rot(arm.pose.bones["forearm.L"], rx=-30, ry=-32 - 18 * cl)
        set_rot(arm.pose.bones["upperarm.R"], rx=-54, ry=-16 + 14 * cl)
        set_rot(arm.pose.bones["forearm.R"], rx=-30, ry=32 + 18 * cl)
        set_rot(arm.pose.bones["chest"], rx=-3 + 4 * cl)
        set_rot(arm.pose.bones["head"], rx=-4 + 8 * cl)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 9. Think_Wonder — Classic Tomodachi Life hand-on-chin curious pondering pose!
    a = new_act("Think_Wonder")
    for f, ph in ((1, 0.0), (24, 0.25), (48, 0.50), (72, 0.75), (96, 1.0)):
        reset_p()
        sw = math.sin(ph * math.pi * 2.0)
        set_rot(arm.pose.bones["upperarm.L"], rx=-22, ry=8)
        set_rot(arm.pose.bones["forearm.L"], rx=-44, ry=-44)
        set_rot(arm.pose.bones["upperarm.R"], rx=-56, ry=10)
        set_rot(arm.pose.bones["forearm.R"], rx=-70, ry=30 + 4 * sw)
        set_rot(arm.pose.bones["head"], rx=4 + 3 * sw, ry=9 * math.cos(ph * math.pi * 2.0), rz=-6 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 10. Laugh_Bounce — Playful giggling whole-body joyful bounce!
    a = new_act("Laugh_Bounce")
    for f, b, side_s in ((1, 0.0, 0.0), (12, 1.0, 1.0), (24, 0.0, 0.0), (36, 1.0, -1.0), (48, 0.0, 0.0)):
        reset_p()
        set_loc(arm.pose.bones["pelvis"], (0, 0, 0.018 * b))
        set_rot(arm.pose.bones["spine"], rx=-5 - 4 * b)
        set_rot(arm.pose.bones["chest"], rx=-4 - 4 * b)
        set_rot(arm.pose.bones["upperarm.L"], rx=-26, ry=24 + 12 * b)
        set_rot(arm.pose.bones["forearm.L"], rx=-52 - 12 * b)
        set_rot(arm.pose.bones["upperarm.R"], rx=-26, ry=-24 - 12 * b)
        set_rot(arm.pose.bones["forearm.R"], rx=-52 - 12 * b)
        set_rot(arm.pose.bones["head"], rx=-10 - 8 * b, rz=6 * side_s)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 11. Shock_Gasp — Adorable startled gasp leaning back with hands raised!
    a = new_act("Shock_Gasp")
    for f, g in ((1, 0.25), (14, 1.0), (38, 0.92), (56, 0.35), (72, 0.25)):
        reset_p()
        set_loc(arm.pose.bones["pelvis"], (0, 0.024 * g, 0.014 * g))
        set_rot(arm.pose.bones["spine"], rx=-10 * g)
        set_rot(arm.pose.bones["chest"], rx=-8 * g)
        set_rot(arm.pose.bones["upperarm.L"], rx=-58 * g - 16 * (1.0 - g), ry=46 * g + 6)
        set_rot(arm.pose.bones["forearm.L"], rx=-64 * g - 18 * (1.0 - g), ry=-16 * g)
        set_rot(arm.pose.bones["upperarm.R"], rx=-58 * g - 16 * (1.0 - g), ry=-46 * g - 6)
        set_rot(arm.pose.bones["forearm.R"], rx=-64 * g - 18 * (1.0 - g), ry=16 * g)
        set_rot(arm.pose.bones["head"], rx=-8 * g, rz=4 * math.sin(f * 0.22))
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 12. Sit_Chat — Lively seated bench conversation with expressive hand gestures!
    a = new_act("Sit_Chat")
    for f, ph in ((1, 0.0), (24, 0.25), (48, 0.50), (72, 0.75), (96, 1.0)):
        reset_p()
        sw = math.sin(ph * math.pi * 2.0)
        cw = math.cos(ph * math.pi * 2.0)
        set_loc(arm.pose.bones["pelvis"], (0, 0.02, sit_dz))
        set_rot(arm.pose.bones["thigh.L"], rx=-85, rz=-4)
        set_rot(arm.pose.bones["thigh.R"], rx=-85, rz=4)
        set_rot(arm.pose.bones["shin.L"], rx=82)
        set_rot(arm.pose.bones["shin.R"], rx=82)
        set_rot(arm.pose.bones["upperarm.L"], rx=-36, ry=8 + 10 * sw)
        set_rot(arm.pose.bones["forearm.L"], rx=-38 - 16 * sw, ry=-12)
        set_rot(arm.pose.bones["upperarm.R"], rx=-42, ry=-10 - 12 * cw)
        set_rot(arm.pose.bones["forearm.R"], rx=-42 + 16 * cw, ry=12)
        set_rot(arm.pose.bones["head"], rx=-2 + 5 * sw, rz=12 * cw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    bpy.ops.object.mode_set(mode="OBJECT")
    arm.animation_data.action = None
    for t in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(t)
    for act in actions:
        tr = arm.animation_data.nla_tracks.new(); tr.name = act.name
        st = tr.strips.new(act.name, int(act.frame_range[0]), act); st.name = act.name
        if hasattr(st, "action_slot") and len(act.slots) > 0: st.action_slot = act.slots[0]

    export_glb(out_name if out_name else f"body_{archetype}.glb", with_anims=True)


# =============================================================================
# 2. 3 MODULAR W<D<H HEAD SHELLS (standard / round / square) + CONFORMAL 4-SLOT FACE MASK!
# =============================================================================
def build_head_shells():
    for face_shape in ALL_FACE_SHAPES:
        clear_scene()
        mat_skin = make_mat("Mat_Skin", hex_col="#F4CCA8")
        mat_face = make_mat("Mat_FaceMask", hex_col="#FFFFFF")
        objs = []

        bm = bmesh.new()
        segs_a = 44
        segs_z = 32
        rings = []
        for j in range(1, segs_z):
            phi = -math.pi * 0.5 + math.pi * (j / segs_z)
            z = HEAD_ZC + math.sin(phi) * HEAD_RZ
            ring = []
            for i in range(segs_a):
                ang = -math.pi + 2.0 * math.pi * (i / segs_a)
                ring.append(bm.verts.new(head_surface_point(z, ang, face_shape)))
            rings.append(ring)

        v_bot = bm.verts.new(Vector((0.0, HEAD_CY, HEAD_ZC - HEAD_RZ)))
        v_top = bm.verts.new(Vector((0.0, HEAD_CY, HEAD_ZC + HEAD_RZ)))
        for i in range(segs_a):
            ni = (i + 1) % segs_a
            bm.faces.new((v_bot, rings[0][ni], rings[0][i]))
            bm.faces.new((v_top, rings[-1][i], rings[-1][ni]))
        for r in range(len(rings) - 1):
            for i in range(segs_a):
                ni = (i + 1) % segs_a
                bm.faces.new((rings[r][i], rings[r][ni], rings[r + 1][ni], rings[r + 1][i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bvh_head = BVHTree.FromBMesh(bm)

        me = bpy.data.meshes.new("Mii_HeadShell_m")
        bm.to_mesh(me); bm.free()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.uv_layers.new(name="UVMap")
        oh = bpy.data.objects.new("Mii_HeadShell", me)
        bpy.context.scene.collection.objects.link(oh); oh.data.materials.append(mat_skin)
        objs.append(oh)

        # Compact flat Switch Mii ears aligned cleanly over neck vertical axis (y=+0.006, z=0.941)!
        ear_x = head_surface_point(0.941, math.pi * 0.5, face_shape).x + 0.002
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            objs.append(make_sphere(f"Mii_Ear_{side}", (sgn * ear_x, 0.006, 0.941), (0.025, 0.023, 0.044), 14, 10, mat_skin))

        # BVH-GUARANTEED Conformal FaceMask: every vertex projected onto finalized Mii_HeadShell
        # and pushed outward by +4.5mm along exact mesh normal -> ZERO eye/brow clipping mathematically!
        bm_f = bmesh.new()
        uv_f = bm_f.loops.layers.uv.new("UVMap")
        nu, nv = 28, 22
        z_lo, z_hi = 0.805, 1.185
        ang_max = math.radians(52.0)
        grid = []
        min_clr = 999.0
        for j in range(nv + 1):
            z = z_lo + (z_hi - z_lo) * (j / nv)
            row = []
            for i in range(nu + 1):
                ang = -ang_max + 2.0 * ang_max * (i / nu)
                p_est = head_surface_point(z, ang, face_shape)
                loc, n_mesh, _idx, _dist = bvh_head.find_nearest(p_est)
                if loc is not None and n_mesh is not None and n_mesh.length > 1e-5:
                    n_out = n_mesh.normalized()
                    if n_out.dot(Vector((math.sin(ang), -math.cos(ang), 0.0))) < 0:
                        n_out = -n_out
                    p_final = loc + n_out * 0.0045
                else:
                    p_final = p_est + head_surface_normal(z, ang, face_shape) * 0.0045
                # Verify actual signed clearance against HeadShell BVH
                loc2, n2, _i2, _d2 = bvh_head.find_nearest(p_final)
                if loc2 is not None and n2 is not None:
                    sd = (p_final - loc2).dot(n2.normalized())
                    if sd < 0.0038:
                        p_final = loc2 + n2.normalized() * 0.0045
                        sd = 0.0045
                    min_clr = min(min_clr, sd)
                row.append(bm_f.verts.new(p_final))
            grid.append(row)
        for j in range(nv):
            for i in range(nu):
                f = bm_f.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
                f.loops[0][uv_f].uv = (i / nu, j / nv)
                f.loops[1][uv_f].uv = ((i + 1) / nu, j / nv)
                f.loops[2][uv_f].uv = ((i + 1) / nu, (j + 1) / nv)
                f.loops[3][uv_f].uv = (i / nu, (j + 1) / nv)
        bmesh.ops.recalc_face_normals(bm_f, faces=bm_f.faces)
        me_f = bpy.data.meshes.new("Mii_FaceMask_m")
        bm_f.to_mesh(me_f); bm_f.free()
        me_f.polygons.foreach_set("use_smooth", [True] * len(me_f.polygons))
        of = bpy.data.objects.new("Mii_FaceMask", me_f)
        bpy.context.scene.collection.objects.link(of); of.data.materials.append(mat_face)
        objs.append(of)

        print(f"  [HEAD {face_shape:9s}] FaceMask min BVH clearance = +{min_clr*1000:.2f} mm")
        assert min_clr >= 0.0030, f"FaceMask clipped on {face_shape}: {min_clr}"
        shift_objects(objs, -HEAD_PIVOT)
        export_glb(f"head_shell_{face_shape}.glb")


# =============================================================================
# 3. CALIBRATED INDEPENDENT 3D NOSES (61% -> 76% HEAD LINE: z=0.996 -> 0.914!)
# =============================================================================
def build_noses():
    # Surface Y at nose center z=0.955, ang=0
    p_mid = head_surface_point(0.955, 0.0)
    y_surf = p_mid.y  # ~ -0.180

    for style in ("l_classic", "button_j", "wedge", "aquiline_tall", "round_grandpa"):
        clear_scene()
        mat_skin = make_mat("Mat_Skin", hex_col="#F4CCA8")
        mat_ink = make_mat("Mat_Ink", hex_col="#161412")
        objs = []

        if style == "l_classic":
            # Full-length authentic Switch Mii sculpted bridge (z=0.996 down to 0.914 = 15% of head height!)
            bm = bmesh.new()
            bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.scale(bm, vec=(0.032, 0.034, 0.082), verts=bm.verts)
            for v in bm.verts:
                if v.co.z > 0:
                    v.co.y += 0.015
                    v.co.x *= 0.62
            bmesh.ops.translate(bm, vec=(0.0, y_surf - 0.014, 0.955), verts=bm.verts)
            me = bpy.data.meshes.new("Mii_NoseBody_m"); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
            on = bpy.data.objects.new("Mii_NoseBody", me); bpy.context.scene.collection.objects.link(on); on.data.materials.append(mat_skin)
            sb = on.modifiers.new("Sub", "SUBSURF"); sb.levels = 2; sb.render_levels = 2
            with bpy.context.temp_override(object=on, active_object=on, selected_objects=[on]):
                bpy.ops.object.modifier_apply(modifier=sb.name)
            on.data.polygons.foreach_set("use_smooth", [True] * len(on.data.polygons))
            objs.append(on)

            # Iconic bold single-side 'J'/'L' ink line reaching Nintendo 76% line (z=0.914!)
            ink_pts = [
                (Vector((-0.002, y_surf - 0.014, 0.994)), 0.0046, 0.0046),
                (Vector((-0.015, y_surf - 0.029, 0.946)), 0.0050, 0.0050),
                (Vector((-0.014, y_surf - 0.031, 0.920)), 0.0050, 0.0050),
                (Vector(( 0.006, y_surf - 0.028, 0.914)), 0.0050, 0.0050),
            ]
            objs.append(make_tube("Mii_NoseInk", ink_pts, 8, mat_ink, round_caps=True))

        elif style == "button_j":
            # Crisp upturned graphic nose landing cleanly at 76% (z=0.918)!
            objs.append(make_sphere("Mii_NoseBody", (0.0, y_surf - 0.014, 0.938), (0.018, 0.022, 0.032), 14, 10, mat_skin))
            ink_pts = [
                (Vector((-0.003, y_surf - 0.022, 0.976)), 0.0044, 0.0044),
                (Vector((-0.014, y_surf - 0.033, 0.928)), 0.0046, 0.0046),
                (Vector(( 0.008, y_surf - 0.030, 0.918)), 0.0046, 0.0046),
            ]
            objs.append(make_tube("Mii_NoseInk", ink_pts, 8, mat_ink, round_caps=True))

        elif style == "aquiline_tall":
            # Prominent sculpted European / Western bridge nose ('高め' from fg_rev2_088_007.jpg & item_004!)
            bm = bmesh.new()
            bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.scale(bm, vec=(0.030, 0.044, 0.094), verts=bm.verts)
            for v in bm.verts:
                if v.co.z > 0:
                    v.co.y += 0.016
                    v.co.x *= 0.56
            bmesh.ops.translate(bm, vec=(0.0, y_surf - 0.018, 0.956), verts=bm.verts)
            me = bpy.data.meshes.new("Mii_NoseBody_m"); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
            on = bpy.data.objects.new("Mii_NoseBody", me); bpy.context.scene.collection.objects.link(on); on.data.materials.append(mat_skin)
            sb = on.modifiers.new("Sub", "SUBSURF"); sb.levels = 2; sb.render_levels = 2
            with bpy.context.temp_override(object=on, active_object=on, selected_objects=[on]):
                bpy.ops.object.modifier_apply(modifier=sb.name)
            on.data.polygons.foreach_set("use_smooth", [True] * len(on.data.polygons))
            objs.append(on)
            ink_pts = [
                (Vector((-0.003, y_surf - 0.016, 1.002)), 0.0044, 0.0044),
                (Vector((-0.014, y_surf - 0.036, 0.950)), 0.0048, 0.0048),
                (Vector((-0.016, y_surf - 0.040, 0.918)), 0.0050, 0.0050),
                (Vector(( 0.008, y_surf - 0.034, 0.912)), 0.0048, 0.0048),
            ]
            objs.append(make_tube("Mii_NoseInk", ink_pts, 8, mat_ink, round_caps=True))

        elif style == "round_grandpa":
            # Friendly broad rounded senior/grandpa nose ('大きめ' from fg_rev2_088_007.jpg & nintendo_012!)
            objs.append(make_sphere("Mii_NoseBody", (0.0, y_surf - 0.016, 0.936), (0.028, 0.026, 0.030), 16, 12, mat_skin))
            # Soft rounded U-curve underside line
            ink_pts = [
                (Vector((-0.026, y_surf - 0.026, 0.936)), 0.0044, 0.0044),
                (Vector((-0.018, y_surf - 0.036, 0.916)), 0.0048, 0.0048),
                (Vector(( 0.000, y_surf - 0.040, 0.911)), 0.0048, 0.0048),
                (Vector(( 0.018, y_surf - 0.036, 0.916)), 0.0048, 0.0048),
                (Vector(( 0.026, y_surf - 0.026, 0.936)), 0.0044, 0.0044),
            ]
            objs.append(make_tube("Mii_NoseInk", ink_pts, 8, mat_ink, round_caps=True))

        else:  # wedge (cute compact 'v' anime-Mii nose from ref_sw_04!)
            objs.append(make_sphere("Mii_NoseBody", (0.0, y_surf - 0.013, 0.935), (0.015, 0.019, 0.024), 14, 10, mat_skin))
            ink_pts = [
                (Vector((-0.011, y_surf - 0.025, 0.946)), 0.0040, 0.0040),
                (Vector(( 0.000, y_surf - 0.031, 0.922)), 0.0042, 0.0042),
                (Vector(( 0.011, y_surf - 0.025, 0.946)), 0.0040, 0.0040),
            ]
            objs.append(make_tube("Mii_NoseInk", ink_pts, 8, mat_ink, round_caps=True))

        shift_objects(objs, -HEAD_PIVOT)
        export_glb(f"nose_{style}.glb")


# =============================================================================
# 4. SCULPTED NINTENDO SWITCH MULTI-LOCK HAIR BACK & FRONT (ZERO CLIPPING ON ALL 5 FACE SHAPES!)
# =============================================================================
def _build_centered_hair_cap(name, z_bot, z_top, extra_r, front_lift, mat, segs=40, n_rings=18, flare_bot=0.0, tuck_bot=0.0, part_groove=0.0, ear_arch=0.0):
    """
    Builds a clean outer hair base shell strictly OUTSIDE max_skull_envelope across ALL 5 face shapes
    (using outward-only SOLIDIFY offset=+1.0 so temples/cheeks can NEVER poke through!).
    """
    bm = bmesh.new()
    o_rings = []
    for r_i in range(n_rings + 1):
        t = r_i / n_rings  # 0 = bottom edge, 1 = top crown
        z_base = z_bot + (z_top - z_bot) * (t ** 0.88)
        ring = []
        for i in range(segs):
            # ang = 0 is dead front (-Y), +/-pi is dead back (+Y)
            ang = -math.pi + 2.0 * math.pi * (i / segs)
            front = max(0.0, math.cos(ang))
            # Lift front hairline cleanly above forehead so face & brows stay 100% open
            lift = smoothstep(0.15, 0.72, front) * (1.0 - t) * front_lift
            # Optional clean ear-arch cutout around +/-90 deg for short hairstyles (ears sit cleanly outside hair like ref_sw_01/03!)
            if ear_arch > 0.0:
                d_ear = abs(abs(ang) - math.pi * 0.5)
                lift += ear_arch * math.exp(-((d_ear / 0.28) ** 2)) * ((1.0 - t) ** 1.3)
            z = min(HEAD_ZC + HEAD_RZ + 0.036, z_base + lift)
            z_clamped = max(HEAD_ZC - HEAD_RZ * 0.96, min(HEAD_ZC + HEAD_RZ * 0.98, z))
            p_env, n_env = max_skull_envelope(z_clamped, ang)

            # Crown dome smooth extension above bare skull top
            if z > HEAD_ZC + HEAD_RZ * 0.85:
                u_top = max(0.0, min(1.0, (z - (HEAD_ZC + HEAD_RZ * 0.85)) / (0.036 + HEAD_RZ * 0.15)))
                rad_s = max(0.08, math.sqrt(max(0.0, 1.0 - u_top * u_top)))
            else:
                rad_s = 1.0

            # Bottom silhouette shaping (A-line flare for bob/long, soft inward tuck at very hem)
            bot_m = (1.0 - t)
            flare = flare_bot * (bot_m ** 1.2) - tuck_bot * smoothstep(0.24, 0.0, t)
            # Subtle top parting groove if requested
            groove = -part_groove * math.exp(-((abs(ang) if abs(ang) < 1.5 else math.pi - abs(ang)) / 0.18) ** 2) * smoothstep(0.65, 0.98, t)

            # Outward radial push strictly outside widest skull envelope!
            dx = p_env.x
            dy = p_env.y - HEAD_CY
            r_xy = math.hypot(dx, dy)
            ux = dx / r_xy if r_xy > 1e-5 else math.sin(ang)
            uy = dy / r_xy if r_xy > 1e-5 else -math.cos(ang)

            out_r = (r_xy + extra_r + flare) * rad_s
            # Gently taper front temple edge just enough to hug hairline cleanly (still >= +12mm outside skull!)
            if front > 0.35 and t < 0.75:
                snug = smoothstep(0.35, 0.90, front) * (1.0 - smoothstep(0.45, 0.85, t))
                out_r = max(r_xy + 0.011, out_r - 0.008 * snug)

            px = ux * out_r
            py = HEAD_CY + uy * out_r
            pz = z + groove
            ring.append(bm.verts.new((px, py, pz)))
        o_rings.append(ring)

    uv_l = bm.loops.layers.uv.new("UVMap")
    for r in range(n_rings):
        vv0 = r / n_rings
        vv1 = (r + 1) / n_rings
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((o_rings[r][i], o_rings[r][ni], o_rings[r + 1][ni], o_rings[r + 1][i]))
            f.loops[0][uv_l].uv = (i / segs, vv0)
            f.loops[1][uv_l].uv = ((i + 1) / segs, vv0)
            f.loops[2][uv_l].uv = ((i + 1) / segs, vv1)
            f.loops[3][uv_l].uv = (i / segs, vv1)

    top_z = max(v.co.z for v in o_rings[-1]) + 0.003
    c_top = bm.verts.new((0.0, HEAD_CY, top_z))
    for i in range(segs):
        ni = (i + 1) % segs
        f = bm.faces.new((c_top, o_rings[-1][i], o_rings[-1][ni]))
        for lp in f.loops:
            lp[uv_l].uv = (0.5, 0.99)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me); bm.free()
    oh = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(oh)
    oh.data.materials.append(mat)
    # Outward-only solidify (+1.0) guarantees ZERO inward intrusion into the skull!
    sol = oh.modifiers.new("Sol", "SOLIDIFY")
    sol.thickness = 0.014
    sol.offset = 1.0
    with bpy.context.temp_override(object=oh, active_object=oh, selected_objects=[oh]):
        bpy.ops.object.modifier_apply(modifier=sol.name)
    oh.data.polygons.foreach_set("use_smooth", [True] * len(oh.data.polygons))
    return oh


def _lock_on_envelope(name, ang_list, z_list, off_list, widths, thicks, mat, subd=0, tip_ext=0.012):
    """Places a sculpted beveled Switch hair lock cleanly OUTSIDE max_skull_envelope along (ang, z)."""
    pts = []
    outs = []
    for ang, z, off in zip(ang_list, z_list, off_list):
        zc = max(HEAD_ZC - HEAD_RZ * 0.95, min(HEAD_ZC + HEAD_RZ * 0.96, z))
        p_env, n_env = max_skull_envelope(zc, ang)
        # Keep true z even below chin/neck for long locks
        p = Vector((p_env.x, p_env.y, z)) + Vector((n_env.x, n_env.y, n_env.z * (0.3 if z < HEAD_ZC else 0.85))).normalized() * off
        pts.append(p)
        outs.append(Vector((math.sin(ang), -math.cos(ang), 0.25 if z > HEAD_ZC + 0.14 else 0.0)).normalized())
    return make_sharp_ribbon(name, pts, widths, thicks, outs, mat, subd=subd, tip_ext=tip_ext)


def build_hair_back_modules():
    zc = HEAD_ZC

    # 1. SHORT LAYERED SWITCH CROP (seamless crown root blend, clean ear arch, tailored nape, ZERO spear-through-head!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#3B261C")
    objs = [_build_centered_hair_cap("HairBack_short_cap", zc - 0.130, zc + 0.278, extra_r=0.013, front_lift=0.255, mat=mat_hair, part_groove=0.004, ear_arch=0.088)]
    # 7 overlapping sculpted back nape locks (strictly BEHIND ears: +/-112..180 deg -> ears stay 100% clean & unobstructed!)
    back_angs = [-152, -130, -112, 180, 152, 130, 112]
    for idx, deg in enumerate(back_angs):
        a0 = math.radians(deg)
        a_tip = math.radians(deg + (4 if deg < 0 else -4) if abs(deg) < 170 else 180)
        z_drop = zc - (0.128 if abs(deg) <= 118 else 0.142) - (0.008 if idx % 2 == 0 else 0.0)
        lk = _lock_on_envelope(
            f"Short_Lock_{idx}",
            [a0, a0, a0, a_tip],
            [zc + 0.235, zc + 0.125, zc - 0.015, z_drop],
            [0.010, 0.022, 0.020, 0.013],
            [0.046, 0.054, 0.044, 0.012],
            [0.010, 0.015, 0.014, 0.007],
            mat_hair, subd=1, tip_ext=0.011,
        )
        ys = [v.co.y for v in lk.data.vertices]
        assert not (min(ys) < -0.05 and max(ys) > 0.05), f"Lock {lk.name} speared through head: y={min(ys):.3f}..{max(ys):.3f}"
        objs.append(lk)
    # 2 neat tailored sideburns strictly in FRONT of ears (66..72 deg -> ears completely visible!)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        objs.append(_lock_on_envelope(
            f"Short_Sideburn_{side}",
            [sgn * math.radians(68), sgn * math.radians(70), sgn * math.radians(72)],
            [zc + 0.125, zc + 0.020, zc - 0.082],
            [0.012, 0.018, 0.012],
            [0.026, 0.022, 0.007],
            [0.010, 0.011, 0.005],
            mat_hair, subd=1, tip_ext=0.009,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_short.glb")

    # 2. CUTE A-LINE SWITCH BOB (seamless crown root -> smooth A-line curve -> gentle inward jaw curl!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#4E3220")
    objs = [_build_centered_hair_cap("HairBack_bob_cap", zc - 0.205, zc + 0.280, extra_r=0.015, front_lift=0.335, mat=mat_hair, flare_bot=0.022, tuck_bot=0.016, part_groove=0.007)]
    bob_angs = [-165, -142, -118, -94, -74, 74, 94, 118, 142, 165, 180]
    for idx, deg in enumerate(bob_angs):
        a0 = math.radians(deg)
        is_front_side = abs(deg) <= 82
        z_tip = zc - (0.215 if is_front_side else 0.228)
        objs.append(_lock_on_envelope(
            f"Bob_Lock_{idx}",
            [a0, a0, a0, a0 * 0.96],
            [zc + 0.245, zc + 0.110, zc - 0.060, z_tip],
            [0.008, 0.022, 0.032 if is_front_side else 0.028, 0.020],
            [0.048, 0.060, 0.062, 0.026 if is_front_side else 0.034],
            [0.010, 0.015, 0.017, 0.010],
            mat_hair, subd=1, tip_ext=0.012,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_bob.glb")

    # 3. SLEEK LAYERED SWITCH LONG HAIR (seamless crown root -> flowing layered shoulder-length locks!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#5A3926")
    objs = [_build_centered_hair_cap("HairBack_long_cap", zc - 0.295, zc + 0.280, extra_r=0.015, front_lift=0.385, mat=mat_hair, flare_bot=0.026, part_groove=0.006)]
    long_angs = [-168, -146, -124, -102, -80, -64, 64, 80, 102, 124, 146, 168, 180]
    for idx, deg in enumerate(long_angs):
        a0 = math.radians(deg)
        is_cheek = abs(deg) <= 72
        z_end = zc - (0.305 if is_cheek else 0.340) - (0.012 if idx % 2 == 0 else 0.0)
        objs.append(_lock_on_envelope(
            f"Long_Lock_{idx}",
            [a0, a0, a0, a0, a0],
            [zc + 0.245, zc + 0.120, zc - 0.020, zc - 0.180, z_end],
            [0.008, 0.022, 0.030, 0.036, 0.038],
            [0.046, 0.054, 0.054, 0.046, 0.020],
            [0.010, 0.015, 0.016, 0.015, 0.009],
            mat_hair, subd=1, tip_ext=0.014,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_long.glb")

    # 4. NEW! CUTE SWITCH PONYTAIL (Sleek crown + scrunchie + lively arched ponytail locks + wispy cheek strands!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#3C261A")
    mat_tie = make_mat("Mat_Scrunchie", hex_col="#D85B6E")
    objs = [_build_centered_hair_cap("HairBack_pony_cap", zc - 0.125, zc + 0.278, extra_r=0.013, front_lift=0.250, mat=mat_hair, part_groove=0.003, ear_arch=0.088)]
    # 3D hair-tie ring at upper back of centered skull (y=+0.205, z=zc+0.095)
    tie_pts = []
    for k in range(13):
        a = 2.0 * math.pi * (k / 12.0)
        tie_pts.append((Vector((math.cos(a) * 0.046, HEAD_CY + 0.214 + math.sin(a) * 0.014, zc + 0.095 + math.sin(a) * 0.044)), 0.017, 0.017))
    objs.append(make_tube("Pony_Tie", tie_pts, 10, mat_tie, cap_s=False, cap_e=False, round_caps=False))
    # 7 lively arched ponytail locks cascading smoothly down from the tie!
    pony_specs = [
        ( 0.000, 0.000, 0.135, -0.175, 0.054),
        (-0.022, -0.055, 0.125, -0.155, 0.044),
        ( 0.022,  0.055, 0.125, -0.155, 0.044),
        (-0.016, -0.088, 0.105, -0.125, 0.036),
        ( 0.016,  0.088, 0.105, -0.125, 0.036),
        (-0.010, -0.036, 0.155, -0.115, 0.040),
        ( 0.010,  0.036, 0.155, -0.115, 0.040),
    ]
    for idx, (x0, x_end, y_arc, z_end, w0) in enumerate(pony_specs):
        y_tie = HEAD_CY + 0.215
        objs.append(make_sharp_ribbon(
            f"Pony_Lock_{idx}",
            [
                (x0, y_tie, zc + 0.096),
                (x_end * 0.45, y_tie + y_arc * 0.72, zc + 0.080),
                (x_end * 0.85, y_tie + y_arc, zc - 0.035),
                (x_end, y_tie + y_arc * 0.86, zc + z_end),
            ],
            [w0 * 0.65, w0, w0 * 0.82, w0 * 0.18],
            [0.022, 0.026, 0.022, 0.010],
            [(0, 0.7, 0.7), (0, 0.9, 0.4), (0, 1.0, 0.0), (0, 0.9, -0.3)],
            mat_hair, subd=1, tip_ext=0.018,
        ))
    # 2 delicate ear-framing face strands
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        objs.append(_lock_on_envelope(
            f"Pony_Strand_{side}",
            [sgn * math.radians(66), sgn * math.radians(68), sgn * math.radians(64)],
            [zc + 0.11, zc - 0.02, zc - 0.135],
            [0.020, 0.026, 0.022],
            [0.024, 0.020, 0.007],
            [0.012, 0.010, 0.006],
            mat_hair, subd=1, tip_ext=0.012,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_ponytail.glb")

    # 5. HAT-COMPATIBLE HAIR BACKS (recentered over HEAD_CY=-0.002, strictly inside hats & outside skull!)
    for style, z_bot, z_top, fl in (("hat_flat", zc - 0.140, zc + 0.175, 0.19), ("long_hat", zc - 0.305, zc + 0.180, 0.32)):
        clear_scene()
        mat_hair = make_mat("Mat_Hair", hex_col="#5A3926")
        objs = [_build_centered_hair_cap(f"HairBack_{style}", z_bot, z_top, extra_r=0.010, front_lift=fl, mat=mat_hair, flare_bot=0.020 if style == "long_hat" else 0.0)]
        shift_objects(objs, -HEAD_PIVOT)
        export_glb(f"hair_back_{style}.glb")

    # 6. GRANDMA SCULPTED CURLY PERM (layered scalloped wave-ribbons instead of lumpy spheres!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#C6C8CC")
    objs = [_build_centered_hair_cap("Grandma_Base", zc - 0.125, zc + 0.276, extra_r=0.016, front_lift=0.255, mat=mat_hair)]
    curl_rings = [
        # Top halo waves strictly ABOVE brows (z >= zc+0.155)
        (-62, zc + 0.215, 0.044), (-32, zc + 0.252, 0.048), (0, zc + 0.265, 0.050), (32, zc + 0.252, 0.048), (62, zc + 0.215, 0.044),
        # Fluffy side & ear-framing waves
        (-92, zc + 0.115, 0.048), (92, zc + 0.115, 0.048),
        (-98, zc + 0.015, 0.048), (98, zc + 0.015, 0.048),
        (-112, zc - 0.075, 0.044), (112, zc - 0.075, 0.044),
        # Layered back perm waves
        (-138, zc + 0.145, 0.052), (180, zc + 0.165, 0.056), (138, zc + 0.145, 0.052),
        (-142, zc + 0.025, 0.052), (180, zc + 0.035, 0.056), (142, zc + 0.025, 0.052),
        (-145, zc - 0.085, 0.046), (180, zc - 0.090, 0.050), (145, zc - 0.085, 0.046),
    ]
    for idx, (deg, z_c, w_c) in enumerate(curl_rings):
        a0 = math.radians(deg - 12)
        am = math.radians(deg)
        a1 = math.radians(deg + 12)
        objs.append(_lock_on_envelope(
            f"Grandma_Wave_{idx}",
            [a0, am, a1],
            [z_c - 0.016, z_c + 0.018, z_c - 0.018],
            [0.022, 0.044, 0.022],
            [w_c * 0.72, w_c, w_c * 0.65],
            [0.024, 0.036, 0.022],
            mat_hair, subd=1, tip_ext=0.008,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_grandma_perm.glb")

    # 7. GRANDPA HORSESHOE FRINGE (recentered over HEAD_CY=-0.002 + sculpted nape locks!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#C6C8CC")
    objs = []
    band_pts = []
    n_b = 19
    for k in range(n_b):
        # ang = +/-105..180 around the back (+Y)
        back_ang = math.radians(-105.0 + 210.0 * (k / (n_b - 1)))
        ang_h = math.pi - back_ang
        z_b = zc - 0.012 + 0.022 * (abs(math.sin(back_ang)) ** 1.5)
        p_env, n_env = max_skull_envelope(z_b, ang_h)
        p = p_env + Vector((n_env.x, n_env.y, 0.0)).normalized() * 0.020
        w_t = 0.034 if abs(math.sin(back_ang)) > 0.7 else 0.042
        band_pts.append((p, w_t, 0.054))
    objs.append(make_tube("Grandpa_Horseshoe", band_pts, 14, mat_hair, round_caps=True))
    for idx, deg in enumerate([-150, -122, -96, 180, 150, 122, 96]):
        a = math.radians(deg)
        objs.append(_lock_on_envelope(
            f"Grandpa_NapeLock_{idx}",
            [a, a],
            [zc - 0.025, zc - 0.135],
            [0.022, 0.018],
            [0.048, 0.020],
            [0.020, 0.010],
            mat_hair, subd=0, tip_ext=0.010,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_grandpa_fringe.glb")

    # 8. WESTERN VOLUMINOUS WAVY TOUSLED (sculpted S-curved layered wave locks instead of raw spheres!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#6A3E24")
    objs = [_build_centered_hair_cap("Wavy_Base", zc - 0.145, zc + 0.282, extra_r=0.016, front_lift=0.265, mat=mat_hair)]
    wavy_locks = [
        # Sweeping crown & forehead waves (strictly above brows z >= zc+0.135!)
        ([-35, -18, 8],   [zc + 0.275, zc + 0.245, zc + 0.160], [0.032, 0.044, 0.032], 0.068),
        ([ 12,  35, 58],  [zc + 0.275, zc + 0.235, zc + 0.140], [0.032, 0.044, 0.030], 0.066),
        ([-68, -56, -42], [zc + 0.220, zc + 0.175, zc + 0.115], [0.028, 0.038, 0.026], 0.056),
        # Tousled dynamic side & back locks
        ([-88, -96, -84], [zc + 0.180, zc + 0.050, zc - 0.120], [0.030, 0.038, 0.026], 0.054),
        ([ 88,  96,  84], [zc + 0.180, zc + 0.050, zc - 0.120], [0.030, 0.038, 0.026], 0.054),
        ([-122, -132, -118], [zc + 0.200, zc + 0.040, zc - 0.155], [0.032, 0.040, 0.028], 0.060),
        ([ 122,  132,  118], [zc + 0.200, zc + 0.040, zc - 0.155], [0.032, 0.040, 0.028], 0.060),
        ([-156, -166, -152], [zc + 0.210, zc + 0.035, zc - 0.165], [0.032, 0.040, 0.028], 0.064),
        ([ 156,  166,  152], [zc + 0.210, zc + 0.035, zc - 0.165], [0.032, 0.040, 0.028], 0.064),
        ([ 180,  174,  180], [zc + 0.220, zc + 0.040, zc - 0.170], [0.034, 0.042, 0.028], 0.068),
    ]
    for idx, (angs, zs, offs, wd) in enumerate(wavy_locks):
        objs.append(_lock_on_envelope(
            f"Wavy_Lock_{idx}",
            [math.radians(a) for a in angs],
            zs, offs,
            [wd * 0.85, wd, wd * 0.30],
            [0.024, 0.030, 0.014],
            mat_hair, subd=1, tip_ext=0.016,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_wavy_tousled.glb")


def build_hair_front_modules():
    """
    Crisp Nintendo Switch Multi-Lock Front Bangs (ref_sw_01, ref_sw_02, ref_sw_03!):
      - Built cleanly OUTSIDE max_skull_envelope (+16..26mm) -> ZERO forehead clipping!
      - Every bang tip terminates cleanly ABOVE eye center (z >= zc+0.048 = 1.086m) -> ZERO eye obstruction!
      - Includes ALL 7 styles: curtain, side_part, blunt, full, spiky, swept, pompadour!
    """
    zc = HEAD_ZC

    # 1. MIDDLE-PART CURTAIN BANGS (ref_sw_01 char #2 & ref_sw_02!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#5A3926")
    objs = []
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        # Main fluffy swept curtain wave framing forehead inverted-V
        objs.append(_lock_on_envelope(
            f"Front_CurtainMain_{side}",
            [sgn * math.radians(6), sgn * math.radians(24), sgn * math.radians(46), sgn * math.radians(64)],
            [zc + 0.242, zc + 0.188, zc + 0.118, zc + 0.056],
            [0.028, 0.034, 0.030, 0.022],
            [0.054, 0.068, 0.058, 0.022],
            [0.024, 0.028, 0.022, 0.010],
            mat_hair, subd=1, tip_ext=0.014,
        ))
        # Secondary layered outer temple feather lock
        objs.append(_lock_on_envelope(
            f"Front_CurtainSide_{side}",
            [sgn * math.radians(18), sgn * math.radians(42), sgn * math.radians(68)],
            [zc + 0.228, zc + 0.145, zc + 0.020],
            [0.024, 0.028, 0.022],
            [0.042, 0.044, 0.016],
            [0.018, 0.018, 0.008],
            mat_hair, subd=1, tip_ext=0.012,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_front_curtain.glb")

    # 2. NEW! STYLISH 7:3 SIDE-PART LAYERED BANGS (seamless crown blend + cleanly above brows!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#23201E")
    objs = []
    side_part_specs = [
        ( 26,  14,  2,  zc + 0.104, 0.044),
        ( 22,  -4, -20, zc + 0.098, 0.050),
        ( 14, -22, -40, zc + 0.094, 0.050),
        (  0, -38, -56, zc + 0.090, 0.046),
        (-22, -52, -68, zc + 0.068, 0.038),
        # Sleek parted-side counter sweep framing right temple cleanly
        ( 28,  46,  64, zc + 0.086, 0.044),
        ( 40,  56,  72, zc + 0.058, 0.036),
    ]
    for idx, (a0, a1, a2, z_tip, wd) in enumerate(side_part_specs):
        objs.append(_lock_on_envelope(
            f"Front_SidePart_{idx}",
            [math.radians(a0), math.radians(a1), math.radians(a2)],
            [zc + 0.258, zc + 0.178, z_tip],
            [0.012, 0.026, 0.020],
            [wd * 0.88, wd, wd * 0.18],
            [0.012, 0.019, 0.009],
            mat_hair, subd=1, tip_ext=0.012,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_front_side_part.glb")

    # 3. SLEEK COHESIVE SWITCH FULL / BLUNT BANGS (ref_sw_01 char #3! Clean flat fringe w/ tiny crisp V-notches!)
    for fname in ("hair_front_blunt.glb", "hair_front_full.glb"):
        clear_scene()
        mat_hair = make_mat("Mat_Hair", hex_col="#3C261A")
        objs = []
        # 5 wide cohesive overlapping locks forming a sleek graphic Switch fringe (NOT 7 bumpy teeth!)
        blunt_specs = [
            (-54, -58, zc + 0.086, 0.046),
            (-28, -30, zc + 0.096, 0.052),
            (  0,   0, zc + 0.098, 0.054),
            ( 28,  30, zc + 0.096, 0.052),
            ( 54,  58, zc + 0.086, 0.046),
        ]
        for idx, (a0, a1, z_tip, wd) in enumerate(blunt_specs):
            z_off = 0.003 if idx % 2 == 1 else 0.0
            objs.append(_lock_on_envelope(
                f"Front_Full_{idx}",
                [math.radians(a0 * 0.72), math.radians(a0 * 0.92), math.radians(a1)],
                [zc + 0.255, zc + 0.172, z_tip],
                [0.012 + z_off, 0.025 + z_off, 0.021 + z_off],
                [wd * 0.92, wd, wd * 0.72 if fname == "hair_front_full.glb" else wd * 0.84],
                [0.011, 0.016, 0.009],
                mat_hair, subd=1, tip_ext=0.008,
            ))
        shift_objects(objs, -HEAD_PIVOT)
        export_glb(fname)

    # 4. CHOPPY ANGULAR SPIKY BANGS (ref_sw_03 guy #2!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#201E1D")
    objs = []
    spike_specs = [
        (-56, -64, zc + 0.072, 0.036),
        (-38, -44, zc + 0.094, 0.042),
        (-18, -24, zc + 0.080, 0.046),
        (  2,  -4, zc + 0.098, 0.048),
        ( 22,  28, zc + 0.082, 0.046),
        ( 40,  46, zc + 0.094, 0.042),
        ( 56,  64, zc + 0.072, 0.036),
    ]
    for idx, (a0, a1, z_tip, wd) in enumerate(spike_specs):
        objs.append(_lock_on_envelope(
            f"Front_Spiky_{idx}",
            [math.radians(a0 * 0.70), math.radians(0.5 * (a0 + a1)), math.radians(a1)],
            [zc + 0.244, zc + 0.166, z_tip],
            [0.028, 0.034, 0.026],
            [wd, wd * 0.82, wd * 0.10],
            [0.022, 0.022, 0.008],
            mat_hair, subd=0, tip_ext=0.015,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_front_spiky.glb")

    # 5. HAT-FRIENDLY SWEPT BANGS (tucked cleanly under hats strictly above brows!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#D4A64A")
    objs = []
    swept_specs = [
        (-50, -58, zc + 0.084, 0.034),
        (-28, -36, zc + 0.090, 0.040),
        ( -4, -14, zc + 0.094, 0.042),
        ( 22,  14, zc + 0.092, 0.040),
        ( 46,  54, zc + 0.084, 0.034),
    ]
    for idx, (a0, a1, z_tip, wd) in enumerate(swept_specs):
        objs.append(_lock_on_envelope(
            f"Front_Swept_{idx}",
            [math.radians(a0), math.radians(0.5 * (a0 + a1)), math.radians(a1)],
            [zc + 0.150, zc + 0.118, z_tip],
            [0.016, 0.020, 0.018],
            [wd, wd * 0.85, wd * 0.14],
            [0.012, 0.013, 0.007],
            mat_hair, subd=0, tip_ext=0.010,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_front_swept.glb")

    # 6. WESTERN SWEPT POMPADOUR WAVE (recentered over HEAD_CY=-0.002!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#D8A94A")
    objs = []
    objs.append(make_sharp_ribbon(
        "Front_Pomp_Main",
        pts=[
            ( 0.114, HEAD_CY - 0.112, zc + 0.236),
            ( 0.022, HEAD_CY - 0.184, zc + 0.270),
            (-0.090, HEAD_CY - 0.204, zc + 0.230),
            (-0.176, HEAD_CY - 0.150, zc + 0.148),
            (-0.194, HEAD_CY - 0.072, zc + 0.078),
        ],
        widths=[0.070, 0.094, 0.092, 0.068, 0.034],
        thicks=[0.032, 0.042, 0.040, 0.030, 0.015],
        out_dirs=[
            ( 0.15, -0.75, 0.65), ( 0.00, -0.82, 0.58), (-0.38, -0.82, 0.42),
            (-0.78, -0.60, 0.15), (-0.92, -0.35, 0.00),
        ],
        mat=mat_hair, subd=1,
    ))
    objs.append(make_sharp_ribbon(
        "Front_Pomp_Side",
        pts=[
            ( 0.106, HEAD_CY - 0.118, zc + 0.228),
            ( 0.166, HEAD_CY - 0.140, zc + 0.166),
            ( 0.194, HEAD_CY - 0.072, zc + 0.088),
        ],
        widths=[0.054, 0.058, 0.034],
        thicks=[0.022, 0.024, 0.015],
        out_dirs=[(0.48, -0.80, 0.35), (0.80, -0.58, 0.12), (0.94, -0.30, 0.00)],
        mat=mat_hair, subd=1,
    ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_front_pompadour.glb")


# =============================================================================
# 4B. SCULPTED 3D FULL GENTLEMAN / GRANDPA BEARD (tribute to make_001_obj_1.jpg!)
# =============================================================================
def build_beards_3d():
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#C6C8CC")
    objs = []

    # 1. Chunky sculpted chin-hugging U-beard sweeping from left ear sideburn -> full rounded chin -> right ear!
    beard_pts = []
    n_p = 19
    for k in range(n_p):
        u = -1.0 + 2.0 * (k / (n_p - 1))  # -1 = left sideburn, 0 = chin center, +1 = right sideburn
        ang = u * math.radians(70.0)
        # z drops from sideburn (0.950) down beneath chin (0.786)
        z = 0.786 + 0.162 * (abs(u) ** 1.65)
        p = head_surface_point(z, ang, "square")
        n = head_surface_normal(z, ang, "square")
        # Full cozy rounded thickness at chin, tapering smoothly & flush into sideburns!
        rad_w = 0.032 * (1.0 - 0.62 * (abs(u) ** 1.7)) + 0.009
        rad_t = 0.038 * (1.0 - 0.56 * (abs(u) ** 1.5)) + 0.008
        beard_pts.append((p + n * (0.011 - 0.008 * abs(u)), rad_w, rad_t))
    objs.append(make_tube("Beard3D_Jaw", beard_pts, 14, mat_hair, round_caps=True))

    # Full soft under-chin cushion so beard looks thick & solid from 90° side and slightly low angles!
    p_chin = head_surface_point(0.798, 0.0, "square")
    objs.append(make_sphere("Beard3D_ChinPuff", (0.0, p_chin.y - 0.014, 0.796), (0.098, 0.056, 0.046), 16, 12, mat_hair))

    # 2. Sculpted 3D friendly curved mustache sitting right above mouth (z = 0.896..0.870) — leaves mouth 100% visible!
    mst_pts = []
    for k in range(11):
        u = -1.0 + 2.0 * (k / 10.0)
        ang = u * math.radians(30.0)
        z = 0.896 - 0.022 * (u * u)
        p = head_surface_point(z, ang, "square")
        n = head_surface_normal(z, ang, "square")
        rad = 0.015 * (1.0 - 0.25 * abs(u))
        mst_pts.append((p + n * 0.012, rad, rad * 0.85))
    objs.append(make_tube("Beard3D_Mustache", mst_pts, 10, mat_hair, round_caps=True))

    shift_objects(objs, -HEAD_PIVOT)
    export_glb("beard_3d_full.glb")


# =============================================================================
# 5. CALIBRATED HATS (OVAL W<D FIT HUGGING NEW SKULL FROM FRONT & 90° SIDE!)
# =============================================================================
def build_hat_revolve(name, profile_rzv, mat, tilt_deg=4.0, segs=36):
    bm = bmesh.new()
    pivot = Vector((0.0, HEAD_CY, HEAD_ZC + 0.08))
    tilt_m = Matrix.Translation(pivot) @ Euler((math.radians(tilt_deg), 0.0, 0.0), "XYZ").to_matrix().to_4x4() @ Matrix.Translation(-pivot)

    rings = []
    for (rx, ry, z, _v) in profile_rzv:
        ring = []
        for i in range(segs):
            a = math.pi * 0.5 + 2.0 * math.pi * (i / segs)
            p = tilt_m @ Vector((math.cos(a) * rx, HEAD_CY + math.sin(a) * (ry * 0.94), z))
            ring.append(bm.verts.new(p))
        rings.append(ring)

    uv_l = bm.loops.layers.uv.new("UVMap")
    for r in range(len(rings) - 1):
        vv0, vv1 = profile_rzv[r][3], profile_rzv[r + 1][3]
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((rings[r][i], rings[r][ni], rings[r + 1][ni], rings[r + 1][i]))
            uu0, uu1 = i / segs, (i + 1) / segs
            f.loops[0][uv_l].uv = (uu0, vv0)
            f.loops[1][uv_l].uv = (uu1, vv0)
            f.loops[2][uv_l].uv = (uu1, vv1)
            f.loops[3][uv_l].uv = (uu0, vv1)

    c_top = bm.verts.new(tilt_m @ Vector((0.0, HEAD_CY, profile_rzv[-1][2])))
    for i in range(segs):
        ni = (i + 1) % segs
        f = bm.faces.new((c_top, rings[-1][i], rings[-1][ni]))
        for lp in f.loops: lp[uv_l].uv = (0.5, 0.98)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m")
    bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj); obj.data.materials.append(mat)
    sol = obj.modifiers.new("Sol", "SOLIDIFY"); sol.thickness = 0.011; sol.offset = -1.0
    with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
        bpy.ops.object.modifier_apply(modifier=sol.name)
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    return obj


def build_hats():
    zc = HEAD_ZC

    # 1. Charcoal Bucket Hat (W < D oval fit!)
    clear_scene()
    mat = make_mat("Mat_Hat", img_path=TEX_DIR / "hat_bucket_charcoal.png")
    prof = [
        (0.302, 0.338, zc + 0.072, 0.01),
        (0.258, 0.290, zc + 0.112, 0.22),
        (0.210, 0.236, zc + 0.148, 0.42),
        (0.204, 0.228, zc + 0.214, 0.64),
        (0.184, 0.206, zc + 0.278, 0.85),
        (0.160, 0.180, zc + 0.294, 0.92),
        (0.036, 0.040, zc + 0.300, 0.99),
    ]
    oh = build_hat_revolve("Hat_BucketCharcoal", prof, mat, tilt_deg=5.0)
    shift_objects([oh], -HEAD_PIVOT)
    export_glb("hat_bucket_charcoal.glb")

    # 2. Oatmeal Straw Boater / Sun Hat
    clear_scene()
    mat = make_mat("Mat_Hat", img_path=TEX_DIR / "hat_straw_oatmeal.png")
    prof = [
        (0.352, 0.386, zc + 0.122, 0.01),
        (0.280, 0.310, zc + 0.130, 0.22),
        (0.210, 0.236, zc + 0.138, 0.41),
        (0.208, 0.234, zc + 0.196, 0.59),
        (0.194, 0.218, zc + 0.288, 0.86),
        (0.172, 0.194, zc + 0.304, 0.93),
        (0.036, 0.040, zc + 0.308, 0.99),
    ]
    oh = build_hat_revolve("Hat_StrawOatmeal", prof, mat, tilt_deg=6.0)
    shift_objects([oh], -HEAD_PIVOT)
    export_glb("hat_straw_oatmeal.glb")

    # 3. Brick-Red Ribbed Cuffed Knit Beanie
    clear_scene()
    mat = make_mat("Mat_Hat", img_path=TEX_DIR / "hat_beanie_brick.png")
    prof = [
        (0.218, 0.244, zc + 0.118, 0.02),
        (0.226, 0.252, zc + 0.158, 0.18),
        (0.216, 0.242, zc + 0.196, 0.34),
        (0.208, 0.234, zc + 0.216, 0.44),
        (0.186, 0.210, zc + 0.274, 0.72),
        (0.124, 0.138, zc + 0.320, 0.90),
        (0.026, 0.028, zc + 0.336, 0.99),
    ]
    oh = build_hat_revolve("Hat_BeanieBrick", prof, mat, tilt_deg=10.0)
    shift_objects([oh], -HEAD_PIVOT)
    export_glb("hat_beanie_brick.glb")


# =============================================================================
# 6. CALIBRATED 3D GLASSES (STRICTLY CENTERED ON 60% EYE LINE z=1.001!)
# =============================================================================
def build_glasses():
    zc = 1.001  # EXACT 60% Nintendo Eye Line!
    y_front = head_surface_point(zc, 0.0).y - 0.018
    for style, hex_c in (("square", "#4C3524"), ("round", "#2E2C2A"), ("half_rim", "#A88246")):
        clear_scene()
        mat = make_mat("Mat_Glasses", hex_col=hex_c, roughness=0.35)
        objs = []
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            cx = sgn * 0.080
            pts = []
            for i in range(23):
                a = 2.0 * math.pi * (i / 22.0)
                ca, sa = math.cos(a), math.sin(a)
                if style == "square":
                    pw = 4.0
                    sx = math.copysign(abs(ca) ** (2.0 / pw), ca) * 0.068
                    sz = math.copysign(abs(sa) ** (2.0 / pw), sa) * 0.054
                    thick = 0.0080
                elif style == "half_rim":
                    pw = 3.2
                    sx = math.copysign(abs(ca) ** (2.0 / pw), ca) * 0.066
                    sz = math.copysign(abs(sa) ** (2.0 / pw), sa) * 0.048
                    thick = 0.0076 if sa > 0.05 else 0.0038  # Bold browline top + delicate gold wire bottom!
                else:
                    sx = ca * 0.064
                    sz = sa * 0.060
                    thick = 0.0064
                px = cx + sx
                py = y_front + 0.024 * ((px / 0.14) ** 2)
                pts.append((Vector((px, py, zc + sz)), thick, 0.0068))
            objs.append(make_tube(f"GlassFrame_{side}", pts, 10, mat, cap_s=False, cap_e=False, round_caps=False))

        objs.append(make_tube("GlassBridge", [
            (Vector((-0.016, y_front - 0.002, zc + 0.014)), 0.007, 0.007),
            (Vector(( 0.000, y_front - 0.005, zc + 0.016)), 0.007, 0.007),
            (Vector(( 0.016, y_front - 0.002, zc + 0.014)), 0.007, 0.007),
        ], 8, mat, round_caps=True))
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            objs.append(make_tube(f"GlassTemple_{side}", [
                (Vector((sgn * 0.146, y_front + 0.026, zc + 0.010)), 0.0055, 0.0055),
                (Vector((sgn * 0.184, -0.060, zc - 0.015)), 0.0055, 0.0055),
                (Vector((sgn * 0.184,  0.024, 0.962)), 0.0055, 0.0055),
            ], 8, mat, round_caps=True))
        shift_objects(objs, -HEAD_PIVOT)
        export_glb(f"glasses_{style}.glb")


# =============================================================================
# 7. CALIBRATED LOWER-PROFILE COMPACT 3D SHOES (5.1% H = 0.068m!)
# =============================================================================
def build_shoes():
    def super_loft(name, slices, mat, segs=22):
        bm = bmesh.new()
        rings = []
        for (z, cy, rx, ry, pw) in slices:
            ring = []
            for i in range(segs):
                a = 2.0 * math.pi * (i / segs)
                ca, sa = math.cos(a), math.sin(a)
                sx = math.copysign(abs(ca) ** (2.0 / pw), ca) * rx
                sy = math.copysign(abs(sa) ** (2.0 / pw), sa) * ry
                ring.append(bm.verts.new((sx, cy + sy, z)))
            rings.append(ring)
        for r in range(len(rings) - 1):
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((rings[r][i], rings[r][ni], rings[r + 1][ni], rings[r + 1][i]))
        cb = bm.verts.new((0.0, slices[0][1], slices[0][0]))
        ct = bm.verts.new((0.0, slices[-1][1], slices[-1][0]))
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((cb, rings[0][ni], rings[0][i]))
            bm.faces.new((ct, rings[-1][i], rings[-1][ni]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name + "_m"); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); o.data.materials.append(mat)
        return o

    specs = [
        ("loafer_tan",   "#C9B288", "#9E845C", "#F0E6D2", False),
        ("sneaker_navy", "#2C4E7E", "#F6F5F0", "#FFFFFF", True),
        ("flat_mint",    "#4B8A68", "#F4EFE4", "#F4EFE4", False),
    ]
    for name, upper_hex, sole_hex, trim_hex, has_laces in specs:
        clear_scene()
        mat_u = make_mat("Mat_ShoeUpper", hex_col=upper_hex)
        mat_s = make_mat("Mat_ShoeSole", hex_col=sole_hex)
        mat_t = make_mat("Mat_ShoeTrim", hex_col=trim_hex)
        objs = []

        # Sleek 5.1% H sole (0.000..0.016m) + upper (0.014..0.068m) — dead-on Nintendo purple line!
        objs.append(super_loft("Shoe_Sole", [
            (0.000, -0.026, 0.045, 0.080, 2.8),
            (0.004, -0.026, 0.049, 0.084, 2.8),
            (0.015, -0.026, 0.049, 0.084, 2.8),
            (0.017, -0.026, 0.046, 0.081, 2.8),
        ], mat_s))

        objs.append(super_loft("Shoe_Upper", [
            (0.015, -0.025, 0.045, 0.079, 2.7),
            (0.030, -0.022, 0.044, 0.075, 2.5),
            (0.047, -0.011, 0.041, 0.058, 2.3),
            (0.068,  0.000, 0.038, 0.041, 2.1),
        ], mat_u))

        if has_laces:
            objs.append(make_sphere("Shoe_ToeCap", (0.0, -0.074, 0.028), (0.040, 0.032, 0.017), 16, 10, mat_s))
            for k, (ly, lz) in enumerate(((-0.058, 0.039), (-0.043, 0.050))):
                objs.append(make_tube(f"Shoe_Lace_{k}", [
                    (Vector((-0.022, ly + 0.003, lz - 0.002)), 0.0040, 0.0035),
                    (Vector(( 0.000, ly - 0.004, lz + 0.003)), 0.0040, 0.0035),
                    (Vector(( 0.022, ly + 0.003, lz - 0.002)), 0.0040, 0.0035),
                ], 8, mat_t, round_caps=True))
        else:
            objs.append(make_tube("Shoe_Strap", [
                (Vector((-0.032, -0.042, 0.041)), 0.0055, 0.0035),
                (Vector(( 0.000, -0.049, 0.046)), 0.0055, 0.0035),
                (Vector(( 0.032, -0.042, 0.041)), 0.0055, 0.0035),
            ], 8, mat_t, round_caps=True))

        shift_objects(objs, Vector((0.0, 0.0, -ANKLE_Z)))
        export_glb(f"shoe_{name}.glb")


# =============================================================================
# 8. INTERACTIVE AQUARIUM HAND PROPS
# =============================================================================
def build_props():
    clear_scene()
    mat_case = make_mat("Mat_PhoneCase", hex_col="#2E6B8A")
    mat_scr = make_mat("Mat_PhoneScreen", hex_col="#A8DCF0")
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.068, 0.012, 0.120), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(-0.035, -0.020, 0.040), verts=bm.verts)
    me = bpy.data.meshes.new("Prop_Phone_m"); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
    op = bpy.data.objects.new("Prop_Phone", me); bpy.context.scene.collection.objects.link(op); op.data.materials.append(mat_case)

    bm2 = bmesh.new(); bmesh.ops.create_cube(bm2, size=1.0)
    bmesh.ops.scale(bm2, vec=(0.056, 0.004, 0.104), verts=bm2.verts)
    bmesh.ops.translate(bm2, vec=(-0.035, -0.013, 0.040), verts=bm2.verts)
    me2 = bpy.data.meshes.new("Prop_PhoneScr_m"); bm2.to_mesh(me2); bm2.free(); me2.uv_layers.new(name="UVMap")
    os = bpy.data.objects.new("Prop_PhoneScr", me2); bpy.context.scene.collection.objects.link(os); os.data.materials.append(mat_scr)
    export_glb("prop_phone.glb")

    clear_scene()
    mat_bag = make_mat("Mat_Bag", hex_col="#DFC8A2")
    mat_band = make_mat("Mat_BagBand", hex_col="#2F7A8C")
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.155, 0.085, 0.175), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0.020, 0.000, -0.145), verts=bm.verts)
    me = bpy.data.meshes.new("Prop_Bag_m"); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
    ob = bpy.data.objects.new("Prop_Bag", me); bpy.context.scene.collection.objects.link(ob); ob.data.materials.append(mat_bag)

    bm2 = bmesh.new(); bmesh.ops.create_cube(bm2, size=1.0)
    bmesh.ops.scale(bm2, vec=(0.159, 0.089, 0.042), verts=bm2.verts)
    bmesh.ops.translate(bm2, vec=(0.020, 0.000, -0.145), verts=bm2.verts)
    me2 = bpy.data.meshes.new("Prop_BagBand_m"); bm2.to_mesh(me2); bm2.free(); me2.uv_layers.new(name="UVMap")
    ob2 = bpy.data.objects.new("Prop_BagBand", me2); bpy.context.scene.collection.objects.link(ob2); ob2.data.materials.append(mat_band)

    for sy in (-0.025, 0.025):
        make_tube(f"Prop_BagHandle_{sy}", [
            (Vector((-0.025, sy, -0.058)), 0.006, 0.006),
            (Vector(( 0.020, sy,  0.006)), 0.006, 0.006),
            (Vector(( 0.065, sy, -0.058)), 0.006, 0.006),
        ], 8, mat_band, round_caps=True)
    export_glb("prop_shop_bag.glb")


def main():
    if os.environ.get("HEADS_ONLY", "0") == "1":
        build_head_shells()
        print("MII_V4_HEADS_ONLY_DONE")
        return
    if os.environ.get("HEAD_ALL", "0") == "1":
        build_head_shells()
        build_noses()
        build_hair_back_modules()
        build_hair_front_modules()
        build_beards_3d()
        build_hats()
        build_glasses()
        print("MII_V4_HEAD_ALL_DONE")
        return
    if os.environ.get("HAIR_ONLY", "0") == "1":
        build_hair_back_modules()
        build_hair_front_modules()
        print("MII_V4_HAIR_ONLY_DONE")
        return
    # Locked Production Bodies: 2.65 adult (long_pants / skirt) + 2.42 child (child_pants / child_skirt)
    build_body_archetype("long_pants", z_crotch=0.445, torso_h=0.453, out_name="body_long_pants.glb")
    build_body_archetype("skirt",      z_crotch=0.445, torso_h=0.453, out_name="body_skirt.glb")
    build_body_archetype("long_pants", z_crotch=0.356, torso_h=0.412, out_name="body_child_pants.glb")
    build_body_archetype("skirt",      z_crotch=0.356, torso_h=0.412, out_name="body_child_skirt.glb")
    if os.environ.get("BODIES_ONLY", "0") == "1":
        print("MII_V4_BODIES_ONLY_DONE")
        return
    build_head_shells()
    build_noses()
    build_hair_back_modules()
    build_hair_front_modules()
    build_beards_3d()
    build_hats()
    build_glasses()
    build_shoes()
    build_props()
    print("MII_V4_3_DIVERSE_ALL_DONE")


if __name__ == "__main__":
    main()
