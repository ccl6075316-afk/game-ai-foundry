#!/usr/bin/env python3
"""
Production V6.2 Nintendo Switch 'Tomodachi Life: Living the Dream' Full Modular Visitor Library Builder
Promotes the user-approved V6.2 benchmark standard across EVERY modular visitor asset:
  - 4 Locked-Proportion V6.2 Bodies (2.65 adult pants/skirt + 2.42 child pants/skirt)
    * Short snug neck, soft narrow A-line sloped shoulders, relaxed 18-deg A-pose arms, chubby dumpling hands
    * Full 15-bone VisitorRig + ALL 12 grounded biomechanical animations (feet planted at y=0.000m!)
  - 6 Upright V6.2 Head Shells (standard/v_chin/round/square/wide_flat/slim_long) w/ full 54.5-deg bold FaceMask
  - 5 Delicate V6.2 Switch Noses (2.4-2.8mm graphic line + soft compact bridge)
  - 9 Smooth-Crown Volumetric HairBacks + 8 Seamlessly-Tucked HairFronts (ZERO crown bumps, ZERO spears!)
  - 3 Hats (including V6.2 chunky bucket hat w/ woven tag), 3 Glasses, 3D Full Beard, 3 UV-mapped Flat Shoes, 2 Hand Props
Outputs directly to: projects/fishing-2d/game/assets/visitors-tomodachi-v4/
"""
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

OUT_DIR = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4")
TEX_DIR = OUT_DIR / "textures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

HEAD_RZ = 0.234
HEAD_ZC = 0.242   # Chin sits at z_local=+0.008 (kisses collar rim!), crown at +0.476
HEAD_CY = -0.002
ANKLE_Z = 0.060   # Low-profile flat everyday Switch shoes
LEG_X = 0.064
ALL_FACE_SHAPES = ("standard", "v_chin", "round", "square", "wide_flat", "slim_long")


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
    return tuple((int(h[i:i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4))


def make_mat(name, hex_col="#FFFFFF", img_path=None, roughness=0.80):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*srgb_to_linear(hex_col), 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = 0.0
    if img_path is not None and Path(img_path).exists():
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
    print(f"[V6.2 PROD] Exported {filename:28s} tris={tris:5d} kb={out_p.stat().st_size // 1024:3d}")


def make_tube(name, pts_r, segs, mat, uv_mode="plain", cap_s=True, cap_e=True, round_caps=True):
    bm = bmesh.new()
    expanded = list(pts_r)
    if round_caps and cap_s and len(pts_r) >= 2:
        p0, rx0, ry0 = pts_r[0]
        t0 = (pts_r[1][0] - p0).normalized()
        rc = 0.5 * (rx0 + ry0)
        expanded.insert(0, (p0 - t0 * (rc * 0.50), rx0 * 0.68, ry0 * 0.68))
        expanded.insert(0, (p0 - t0 * (rc * 0.80), rx0 * 0.30, ry0 * 0.30))
    if round_caps and cap_e and len(pts_r) >= 2:
        p1, rx1, ry1 = pts_r[-1]
        t1 = (p1 - pts_r[-2][0]).normalized()
        rc = 0.5 * (rx1 + ry1)
        expanded.append((p1 + t1 * (rc * 0.50), rx1 * 0.68, ry1 * 0.68))
        expanded.append((p1 + t1 * (rc * 0.80), rx1 * 0.30, ry1 * 0.30))

    v_rings = []
    prev_u = None
    m = len(expanded)
    for idx, (pt, rx, ry) in enumerate(expanded):
        if idx == 0: tang = (expanded[1][0] - pt).normalized()
        elif idx == m - 1: tang = (pt - expanded[-2][0]).normalized()
        else: tang = (expanded[idx + 1][0] - expanded[idx - 1][0]).normalized()
        ref = Vector((0, 1, 0)) if abs(tang.y) < 0.90 else Vector((0, 0, 1))
        u_ax = tang.cross(ref).normalized() if prev_u is None else (prev_u - tang * prev_u.dot(tang)).normalized()
        v_ax = tang.cross(u_ax).normalized()
        prev_u = u_ax
        v_rings.append([bm.verts.new(pt + u_ax * (math.cos(2.0 * math.pi * (i / segs)) * rx) +
                                     v_ax * (math.sin(2.0 * math.pi * (i / segs)) * ry)) for i in range(segs)])

    uv_l = bm.loops.layers.uv.new("UVMap")
    for r in range(m - 1):
        r0, r1 = v_rings[r], v_rings[r + 1]
        vv0 = 1.0 - r / max(1, m - 1)
        vv1 = 1.0 - (r + 1) / max(1, m - 1)
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            if uv_mode == "sleeve":
                uu0, uu1 = 0.64 + 0.34 * (i / segs), 0.64 + 0.34 * ((i + 1) / segs)
                f.loops[0][uv_l].uv = (uu0, vv0); f.loops[1][uv_l].uv = (uu1, vv0)
                f.loops[2][uv_l].uv = (uu1, vv1); f.loops[3][uv_l].uv = (uu0, vv1)
            else:
                for lp in f.loops: lp[uv_l].uv = (0.5, 0.5)
    if cap_s:
        c0 = bm.verts.new(expanded[0][0])
        for i in range(segs):
            f = bm.faces.new((c0, v_rings[0][(i + 1) % segs], v_rings[0][i]))
            for lp in f.loops: lp[uv_l].uv = (0.80, 0.95) if uv_mode == "sleeve" else (0.5, 0.5)
    if cap_e:
        c1 = bm.verts.new(expanded[-1][0])
        for i in range(segs):
            f = bm.faces.new((c1, v_rings[-1][i], v_rings[-1][(i + 1) % segs]))
            for lp in f.loops: lp[uv_l].uv = (0.80, 0.05) if uv_mode == "sleeve" else (0.5, 0.5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m"); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj); obj.data.materials.append(mat)
    return obj


def make_sphere(name, center, radii, segs_u, segs_v, mat, rot_euler=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs_u, v_segments=segs_v, radius=1.0)
    bmesh.ops.scale(bm, vec=Vector(radii), verts=bm.verts)
    if any(abs(r) > 1e-6 for r in rot_euler):
        bmesh.ops.rotate(bm, matrix=Euler(rot_euler, "XYZ").to_matrix(), verts=bm.verts)
    bmesh.ops.translate(bm, vec=Vector(center), verts=bm.verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m"); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.uv_layers.new(name="UVMap")
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj); obj.data.materials.append(mat)
    return obj


def make_chunky_lock(name, pts, widths, thicks, out_dirs, mat, subd=1, tip_ext=0.015, v_range=(0.0, 1.0)):
    bm = bmesh.new()
    n = len(pts)
    profile = [
        (-1.00, -0.05), (-0.74, 0.65), (-0.34, 0.96), (0.00, 1.05),
        ( 0.34,  0.96), ( 0.74, 0.65), ( 1.00, -0.05), (0.62, -0.58), (0.00, -0.68), (-0.62, -0.58),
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
    v_lo, v_hi = v_range
    for r in range(n - 1):
        vv0 = v_hi - (v_hi - v_lo) * (r / max(1, n - 1))
        vv1 = v_hi - (v_hi - v_lo) * ((r + 1) / max(1, n - 1))
        for j in range(k):
            nj = (j + 1) % k
            f = bm.faces.new((rings[r][j], rings[r][nj], rings[r + 1][nj], rings[r + 1][j]))
            f.loops[0][uv_l].uv = (j / k, vv0); f.loops[1][uv_l].uv = ((j + 1) / k, vv0)
            f.loops[2][uv_l].uv = ((j + 1) / k, vv1); f.loops[3][uv_l].uv = (j / k, vv1)
    c0 = bm.verts.new(Vector(pts[0]))
    for j in range(k):
        f = bm.faces.new((c0, rings[0][(j + 1) % k], rings[0][j]))
        for lp in f.loops: lp[uv_l].uv = (0.5, v_hi)
    tip_d = (Vector(pts[-1]) - Vector(pts[-2])).normalized()
    c1 = bm.verts.new(Vector(pts[-1]) + tip_d * tip_ext)
    for j in range(k):
        f = bm.faces.new((c1, rings[-1][j], rings[-1][(j + 1) % k]))
        for lp in f.loops: lp[uv_l].uv = (0.5, v_lo)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m"); bm.to_mesh(me); bm.free()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj); obj.data.materials.append(mat)
    if subd > 0:
        sb = obj.modifiers.new("Sub", "SUBSURF"); sb.levels = subd; sb.render_levels = subd
        with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj]):
            bpy.ops.object.modifier_apply(modifier=sb.name)
    obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))
    return obj


# =============================================================================
# 1. UPRIGHT V6.2 SKULL SURFACE (6 MODULAR FACE SHAPES, W < H, ZERO SQUASH!)
# =============================================================================
def head_point(z: float, ang: float, shape: str = "standard") -> Vector:
    u = max(-1.0, min(1.0, (z - HEAD_ZC) / HEAD_RZ))
    base = max(1e-5, 1.0 - (abs(u) ** 2.30)) ** (1.0 / 2.30)
    low_m = smoothstep(0.18, -0.22, u)

    if shape == "round":
        cheek = 1.0 + 0.095 * math.exp(-((u + 0.34) / 0.32) ** 2) * low_m
        rx = 0.190 * base * cheek
    elif shape == "square":
        jaw = 1.0 + 0.085 * math.exp(-((u + 0.56) / 0.25) ** 2) * low_m
        rx = 0.190 * base * jaw
    elif shape == "wide_flat":
        wide_c = 1.0 + 0.115 * math.exp(-((u + 0.42) / 0.34) ** 2) * low_m
        rx = 0.192 * base * wide_c
    elif shape == "slim_long":
        slim = 1.0 - 0.10 * smoothstep(0.05, -0.88, u)
        rx = 0.184 * base * slim
    else:  # 'standard' / 'v_chin' (upright handsome Switch egg-oval!)
        taper = 1.0 - 0.11 * (smoothstep(-0.20, -0.96, u) ** 1.35)
        rx = 0.188 * base * taper

    sa, ca = math.sin(ang), -math.cos(ang)
    is_front = max(0.0, -ca)
    ry_back = 0.198 * base
    front_flat = max(1e-5, 1.0 - (abs(u) ** 2.65)) ** (1.0 / 2.65)
    chin_tuck = 1.0 - 0.025 * smoothstep(-0.55, -0.98, u)
    ry_front = 0.186 * (0.58 * base + 0.42 * front_flat) * chin_tuck
    ry = ry_front * is_front + ry_back * (1.0 - is_front)
    z_out = z + (0.010 * smoothstep(-0.60, -0.98, u) if shape == "wide_flat" and u < -0.60 else 0.0)
    return Vector((sa * rx, ca * ry + HEAD_CY, z_out))


def head_normal(z: float, ang: float, shape: str = "square") -> Vector:
    p0 = head_point(z, ang, shape)
    pz = head_point(min(HEAD_ZC + HEAD_RZ * 0.98, z + 0.004), ang, shape)
    pa = head_point(z, ang + 0.02, shape)
    n = (pa - p0).cross(pz - p0)
    if n.length < 1e-6:
        return Vector((0, -1, 0))
    n.normalize()
    if n.dot(Vector((math.sin(ang), -math.cos(ang), 0.0))) < 0:
        n = -n
    return n


def max_envelope(z: float, ang: float) -> tuple[Vector, Vector]:
    best_p, best_r2 = None, -1.0
    for shp in ("v_chin", "round", "square", "wide_flat", "slim_long"):
        p = head_point(z, ang, shp)
        r2 = p.x * p.x + (p.y - HEAD_CY) ** 2
        if r2 > best_r2:
            best_r2, best_p = r2, p
    v = best_p - Vector((0.0, HEAD_CY, HEAD_ZC))
    n = v.normalized() if v.length > 1e-6 else Vector((math.sin(ang), -math.cos(ang), 0.0))
    return best_p, n


def build_head_shells():
    for shape in ALL_FACE_SHAPES:
        clear_scene()
        mat_skin = make_mat("Mat_Skin", "#F7D4B6")
        mat_face = make_mat("Mat_FaceMask", "#FFFFFF")

        bm = bmesh.new()
        segs_a, segs_z = 48, 34
        rings = []
        for j in range(1, segs_z):
            phi = -math.pi * 0.5 + math.pi * (j / segs_z)
            z = HEAD_ZC + math.sin(phi) * HEAD_RZ
            rings.append([bm.verts.new(head_point(z, -math.pi + 2.0 * math.pi * (i / segs_a), shape)) for i in range(segs_a)])
        v_bot = bm.verts.new((0.0, HEAD_CY, HEAD_ZC - HEAD_RZ))
        v_top = bm.verts.new((0.0, HEAD_CY, HEAD_ZC + HEAD_RZ))
        for i in range(segs_a):
            ni = (i + 1) % segs_a
            bm.faces.new((v_bot, rings[0][ni], rings[0][i]))
            bm.faces.new((v_top, rings[-1][i], rings[-1][ni]))
        for r in range(len(rings) - 1):
            for i in range(segs_a):
                ni = (i + 1) % segs_a
                bm.faces.new((rings[r][i], rings[r][ni], rings[r + 1][ni], rings[r + 1][i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bvh = BVHTree.FromBMesh(bm)

        me = bpy.data.meshes.new("Mii_HeadShell_m"); bm.to_mesh(me); bm.free()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.uv_layers.new(name="UVMap")
        oh = bpy.data.objects.new("Mii_HeadShell", me)
        bpy.context.scene.collection.objects.link(oh); oh.data.materials.append(mat_skin)

        ear_z = 0.168
        ear_x = head_point(ear_z, math.pi * 0.5, shape).x + 0.002
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            make_sphere(f"Mii_Ear_{side}", (sgn * ear_x, 0.004, ear_z), (0.024, 0.020, 0.042), 16, 10, mat_skin)

        # Full bold Nintendo Switch 54.5-deg FaceMask w/ BVH +4.5mm guaranteed clearance!
        bm_f = bmesh.new()
        uv_f = bm_f.loops.layers.uv.new("UVMap")
        nu, nv = 28, 22
        z_lo, z_hi = 0.022, 0.398
        ang_max = math.radians(54.5)
        grid = []
        min_clr = 999.0
        for j in range(nv + 1):
            z = z_lo + (z_hi - z_lo) * (j / nv)
            row = []
            for i in range(nu + 1):
                ang = -ang_max + 2.0 * ang_max * (i / nu)
                p_est = head_point(z, ang, shape)
                loc, n_m, _, _ = bvh.find_nearest(p_est)
                n_out = n_m.normalized()
                if n_out.dot(Vector((math.sin(ang), -math.cos(ang), 0.0))) < 0:
                    n_out = -n_out
                p_fin = loc + n_out * 0.0045
                loc2, n2, _, _ = bvh.find_nearest(p_fin)
                sd = (p_fin - loc2).dot(n2.normalized())
                if sd < 0.0040:
                    p_fin = loc2 + n2.normalized() * 0.0045
                    sd = 0.0045
                min_clr = min(min_clr, sd)
                row.append(bm_f.verts.new(p_fin))
            grid.append(row)
        for j in range(nv):
            for i in range(nu):
                f = bm_f.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
                f.loops[0][uv_f].uv = (i / nu, j / nv)
                f.loops[1][uv_f].uv = ((i + 1) / nu, j / nv)
                f.loops[2][uv_f].uv = ((i + 1) / nu, (j + 1) / nv)
                f.loops[3][uv_f].uv = (i / nu, (j + 1) / nv)
        bmesh.ops.recalc_face_normals(bm_f, faces=bm_f.faces)
        me_f = bpy.data.meshes.new("Mii_FaceMask_m"); bm_f.to_mesh(me_f); bm_f.free()
        me_f.polygons.foreach_set("use_smooth", [True] * len(me_f.polygons))
        of = bpy.data.objects.new("Mii_FaceMask", me_f)
        bpy.context.scene.collection.objects.link(of); of.data.materials.append(mat_face)
        assert min_clr >= 0.0038
        export_glb(f"head_shell_{shape}.glb")


# =============================================================================
# 2. 5 DELICATE V6.2 SWITCH NOSES (2.4-2.8mm GRAPHIC INK + SOFT BRIDGE!)
# =============================================================================
def build_noses():
    y_surf = head_point(0.166, 0.0, "standard").y
    for style in ("l_classic", "button_j", "wedge", "aquiline_tall", "round_grandpa"):
        clear_scene()
        mat_skin = make_mat("Mat_Skin", "#F7D4B6")
        mat_ink = make_mat("Mat_Ink", "#1B1614")
        if style == "l_classic":
            make_sphere("Mii_NoseBody", (0.0, y_surf - 0.011, 0.162), (0.015, 0.017, 0.032), 14, 10, mat_skin)
            make_tube("Mii_NoseInk", [
                (Vector((-0.002, y_surf - 0.012, 0.196)), 0.0025, 0.0025),
                (Vector((-0.011, y_surf - 0.025, 0.152)), 0.0028, 0.0028),
                (Vector((-0.009, y_surf - 0.026, 0.141)), 0.0028, 0.0028),
                (Vector(( 0.006, y_surf - 0.024, 0.140)), 0.0026, 0.0026),
            ], 8, mat_ink, round_caps=True)
        elif style == "button_j":
            make_sphere("Mii_NoseBody", (0.0, y_surf - 0.010, 0.155), (0.013, 0.014, 0.020), 14, 10, mat_skin)
            make_tube("Mii_NoseInk", [
                (Vector((-0.003, y_surf - 0.016, 0.172)), 0.0024, 0.0024),
                (Vector((-0.010, y_surf - 0.024, 0.147)), 0.0026, 0.0026),
                (Vector(( 0.005, y_surf - 0.023, 0.143)), 0.0025, 0.0025),
            ], 8, mat_ink, round_caps=True)
        elif style == "aquiline_tall":
            make_sphere("Mii_NoseBody", (0.0, y_surf - 0.014, 0.165), (0.016, 0.022, 0.038), 14, 10, mat_skin)
            make_tube("Mii_NoseInk", [
                (Vector((-0.003, y_surf - 0.014, 0.202)), 0.0025, 0.0025),
                (Vector((-0.012, y_surf - 0.031, 0.152)), 0.0028, 0.0028),
                (Vector((-0.010, y_surf - 0.032, 0.138)), 0.0028, 0.0028),
                (Vector(( 0.007, y_surf - 0.028, 0.137)), 0.0026, 0.0026),
            ], 8, mat_ink, round_caps=True)
        elif style == "round_grandpa":
            make_sphere("Mii_NoseBody", (0.0, y_surf - 0.014, 0.158), (0.022, 0.021, 0.025), 16, 12, mat_skin)
            make_tube("Mii_NoseInk", [
                (Vector((-0.018, y_surf - 0.023, 0.150)), 0.0025, 0.0025),
                (Vector((-0.008, y_surf - 0.031, 0.139)), 0.0028, 0.0028),
                (Vector(( 0.008, y_surf - 0.031, 0.139)), 0.0028, 0.0028),
                (Vector(( 0.018, y_surf - 0.023, 0.150)), 0.0025, 0.0025),
            ], 8, mat_ink, round_caps=True)
        else:  # wedge
            make_sphere("Mii_NoseBody", (0.0, y_surf - 0.010, 0.155), (0.013, 0.015, 0.020), 14, 10, mat_skin)
            make_tube("Mii_NoseInk", [
                (Vector((-0.009, y_surf - 0.020, 0.160)), 0.0023, 0.0023),
                (Vector(( 0.000, y_surf - 0.025, 0.143)), 0.0025, 0.0025),
                (Vector(( 0.009, y_surf - 0.020, 0.160)), 0.0023, 0.0023),
            ], 8, mat_ink, round_caps=True)
        export_glb(f"nose_{style}.glb")


# =============================================================================
# 3. V6.2 SMOOTH-CROWN VOLUMETRIC HAIR BACK & FRONT MODULES (ZERO BUMPS, ZERO SPEARS!)
# =============================================================================
def build_smooth_dome(name, z_bot, z_top, extra_r_side, extra_r_top, front_cut_z, mat,
                      segs=52, n_body=14, n_crown=10, flare_bot=0.0, tuck_bot=0.0,
                      part_groove=0.0, ear_arch=0.0, top_puff_x=0.0, fringe_slits=False):
    bm = bmesh.new()
    z_crown_start = HEAD_ZC + HEAD_RZ * 0.42
    o_rings = []
    for r_i in range(n_body + n_crown):
        if r_i <= n_body:
            tb = r_i / n_body
            z_base = z_bot + (z_crown_start - z_bot) * tb
            rad_s, t = 1.0, 0.62 * tb
        else:
            tc = (r_i - n_body) / n_crown
            ang_lat = tc * (math.pi * 0.485)
            z_base = z_crown_start + (z_top - z_crown_start) * math.sin(ang_lat)
            rad_s, t = math.cos(ang_lat), 0.62 + 0.38 * tc
        ring = []
        for i in range(segs):
            ang = -math.pi + 2.0 * math.pi * (i / segs)
            a_deg = math.degrees(ang)
            if fringe_slits:
                front_m = smoothstep(66.0, 48.0, abs(a_deg))
                slit = 0.0
                for sc in (-26.0, 4.0, 30.0):
                    slit = max(slit, max(0.0, 1.0 - abs(a_deg - sc) / 4.2) ** 1.3)
                lift = max(0.0, (front_cut_z + 0.028 * slit) - z_bot) * front_m * ((1.0 - t) ** 1.35)
            else:
                front = max(0.0, math.cos(ang))
                lift = max(0.0, front_cut_z - z_bot) * smoothstep(0.28, 0.80, front) * ((1.0 - t) ** 1.35)
            if ear_arch > 0.0:
                d_ear = abs(abs(ang) - math.pi * 0.5)
                lift += ear_arch * math.exp(-((d_ear / 0.25) ** 2)) * ((1.0 - t) ** 1.35)
            z = min(z_top - 0.002, z_base + lift * (1.0 if r_i <= n_body else max(0.0, 1.0 - (r_i - n_body) / 3.0)))
            zc_cl = max(HEAD_ZC - HEAD_RZ * 0.95, min(HEAD_ZC + HEAD_RZ * 0.60, z if r_i <= n_body else z_crown_start))
            p_env, _ = max_envelope(zc_cl, ang)

            temple_puff = top_puff_x * abs(math.sin(ang)) * math.exp(-((t - 0.58) / 0.28) ** 2)
            extra_r = extra_r_side * (1.0 - 0.20 * t) + extra_r_top * t + temple_puff
            flare = flare_bot * ((1.0 - t) ** 1.15) - tuck_bot * smoothstep(0.26, 0.0, t)
            groove = -part_groove * math.exp(-((abs(ang) if abs(ang) < 1.5 else math.pi - abs(ang)) / 0.16) ** 2) * smoothstep(0.55, 0.96, t)

            dx, dy = p_env.x, p_env.y - HEAD_CY
            r_xy = math.hypot(dx, dy)
            ux = dx / r_xy if r_xy > 1e-5 else math.sin(ang)
            uy = dy / r_xy if r_xy > 1e-5 else -math.cos(ang)
            out_r = (r_xy + extra_r + flare) * rad_s
            front_c = max(0.0, math.cos(ang))
            if front_c > 0.55 and r_i <= n_body:
                snug = smoothstep(0.55, 0.95, front_c) * (1.0 - smoothstep(0.32, 0.62, t))
                out_r = max(r_xy + 0.015, out_r - 0.010 * snug)
            ring.append(bm.verts.new((ux * out_r, HEAD_CY + uy * out_r, z + groove)))
        o_rings.append(ring)

    uv_l = bm.loops.layers.uv.new("UVMap")
    actual_n = len(o_rings) - 1
    for r in range(actual_n):
        vv0, vv1 = r / (actual_n + 1), (r + 1) / (actual_n + 1)
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((o_rings[r][i], o_rings[r][ni], o_rings[r + 1][ni], o_rings[r + 1][i]))
            f.loops[0][uv_l].uv = (i / segs, vv0); f.loops[1][uv_l].uv = ((i + 1) / segs, vv0)
            f.loops[2][uv_l].uv = ((i + 1) / segs, vv1); f.loops[3][uv_l].uv = (i / segs, vv1)
    c_top = bm.verts.new((0.0, HEAD_CY, z_top))
    for i in range(segs):
        ni = (i + 1) % segs
        f = bm.faces.new((c_top, o_rings[-1][i], o_rings[-1][ni]))
        for lp in f.loops: lp[uv_l].uv = (0.5, 0.99)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m"); bm.to_mesh(me); bm.free()
    oh = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(oh); oh.data.materials.append(mat)
    sol = oh.modifiers.new("Sol", "SOLIDIFY"); sol.thickness = 0.014; sol.offset = 1.0
    with bpy.context.temp_override(object=oh, active_object=oh, selected_objects=[oh]):
        bpy.ops.object.modifier_apply(modifier=sol.name)
    oh.data.polygons.foreach_set("use_smooth", [True] * len(oh.data.polygons))
    return oh


def lock_on_env(name, ang_list, z_list, off_list, widths, thicks, mat, subd=1, tip_ext=0.014, v_range=(0.0, 1.0)):
    pts, outs = [], []
    for ang, z, off in zip(ang_list, z_list, off_list):
        zc = max(HEAD_ZC - HEAD_RZ * 0.94, min(HEAD_ZC + HEAD_RZ * 0.95, z))
        p_env, n_env = max_envelope(zc, ang)
        n_dir = Vector((n_env.x, n_env.y, n_env.z * (0.25 if z < HEAD_ZC else 0.78))).normalized()
        pts.append(Vector((p_env.x, p_env.y, z)) + n_dir * off)
        outs.append(Vector((math.sin(ang), -math.cos(ang), 0.25 if z > HEAD_ZC + 0.12 else 0.0)).normalized())
    lk = make_chunky_lock(name, pts, widths, thicks, outs, mat, subd=subd, tip_ext=tip_ext, v_range=v_range)
    ys = [v.co.y for v in lk.data.vertices]
    assert not (min(ys) < -0.10 and max(ys) > 0.10 and abs(ang_list[0]) > 2.2), f"Spear detected in {name}"
    return lk


def build_hair_back_modules():
    # 1. SHORT FLUFFY SWITCH CROP (approved V6.2 Hero 1 volume!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#4A2E20")
    build_smooth_dome("HairBack_short", 0.135, 0.522, 0.030, 0.026, 0.312, mat_h, tuck_bot=0.014, ear_arch=0.068, top_puff_x=0.022)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        lock_on_env(f"Short_Side_{side}", [sgn * math.radians(64), sgn * math.radians(68), sgn * math.radians(70)],
                    [0.340, 0.238, 0.165], [0.028, 0.026, 0.016], [0.038, 0.030, 0.010], [0.016, 0.015, 0.008], mat_h)
    export_glb("hair_back_short.glb")

    # 2. FLUFFY ROUNDED SWITCH BOB (approved V6.2 Hero 4 volume!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#4E3220")
    build_smooth_dome("HairBack_bob", 0.088, 0.522, 0.032, 0.026, 0.305, mat_h, flare_bot=0.016, tuck_bot=0.022, part_groove=0.004, top_puff_x=0.022)
    export_glb("hair_back_bob.glb")

    # 3. SLEEK SEAMLESS SHOULDER-LENGTH LONG HAIR (approved V6.2 Hero 2 w/ cheek curtains!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#6B4226")
    build_smooth_dome("HairBack_long", -0.068, 0.516, 0.026, 0.022, 0.308, mat_h, segs=60, flare_bot=0.022, part_groove=0.003, top_puff_x=0.010)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        for k, (deg, z_end) in enumerate(((64, -0.055), (82, -0.072))):
            a = sgn * math.radians(deg)
            lock_on_env(f"Long_Curtain_{side}_{k}", [a, a, a, a], [0.395, 0.240, 0.075, z_end],
                        [0.012, 0.030, 0.042, 0.044], [0.048, 0.054, 0.052, 0.036], [0.014, 0.019, 0.019, 0.013], mat_h)
    export_glb("hair_back_long.glb")

    # 3B. SEAMLESS STRAIGHT-FRINGE LONG HAIR (1-piece Hero 2 seamless bangs + long hair!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#6B4226")
    build_smooth_dome("HairBack_long_fringe", -0.068, 0.516, 0.026, 0.022, 0.258, mat_h, segs=64, flare_bot=0.022, top_puff_x=0.010, fringe_slits=True)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        for k, (deg, z_end) in enumerate(((64, -0.055), (82, -0.072))):
            a = sgn * math.radians(deg)
            lock_on_env(f"LongF_Curtain_{side}_{k}", [a, a, a, a], [0.395, 0.240, 0.075, z_end],
                        [0.012, 0.030, 0.042, 0.044], [0.048, 0.054, 0.052, 0.036], [0.014, 0.019, 0.019, 0.013], mat_h)
    export_glb("hair_back_long_fringe.glb")

    # 4. CUTE SWITCH PONYTAIL (smooth V6.2 crown + 3D scrunchie + lively arched ponytail locks!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#4A2E20"); mat_tie = make_mat("Mat_Scrunchie", "#D85B6E")
    build_smooth_dome("HairBack_pony", 0.132, 0.518, 0.026, 0.022, 0.308, mat_h, ear_arch=0.068, top_puff_x=0.012)
    tie_pts = [(Vector((math.cos(2 * math.pi * k / 12) * 0.046, HEAD_CY + 0.214 + math.sin(2 * math.pi * k / 12) * 0.014,
                        HEAD_ZC + 0.092 + math.sin(2 * math.pi * k / 12) * 0.044)), 0.017, 0.017) for k in range(13)]
    make_tube("Pony_Tie", tie_pts, 10, mat_tie, cap_s=False, cap_e=False, round_caps=False)
    for idx, (x0, xe, ya, ze, w0) in enumerate([
        (0.0, 0.0, 0.135, -0.175, 0.054), (-0.022, -0.055, 0.125, -0.155, 0.044), (0.022, 0.055, 0.125, -0.155, 0.044),
        (-0.016, -0.088, 0.105, -0.125, 0.036), (0.016, 0.088, 0.105, -0.125, 0.036),
        (-0.010, -0.036, 0.155, -0.115, 0.040), (0.010, 0.036, 0.155, -0.115, 0.040),
    ]):
        yt = HEAD_CY + 0.215
        make_chunky_lock(f"Pony_Lock_{idx}", [
            (x0, yt, HEAD_ZC + 0.092), (xe * 0.45, yt + ya * 0.72, HEAD_ZC + 0.078),
            (xe * 0.85, yt + ya, HEAD_ZC - 0.035), (xe, yt + ya * 0.86, HEAD_ZC + ze),
        ], [w0 * 0.65, w0, w0 * 0.82, w0 * 0.18], [0.020, 0.024, 0.020, 0.010],
            [(0, 0.7, 0.7), (0, 0.9, 0.4), (0, 1.0, 0.0), (0, 0.9, -0.3)], mat_h, subd=1, tip_ext=0.016)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        lock_on_env(f"Pony_Strand_{side}", [sgn * math.radians(65), sgn * math.radians(67), sgn * math.radians(64)],
                    [0.340, 0.220, 0.110], [0.020, 0.024, 0.020], [0.024, 0.020, 0.008], [0.012, 0.010, 0.006], mat_h)
    export_glb("hair_back_ponytail.glb")

    # 5. HAT-COMPATIBLE UNDER-CAPS (snug under V6.2 hats!)
    for style, zb, zt, fc in (("hat_flat", 0.145, 0.405, 0.320), ("long_hat", -0.060, 0.405, 0.325)):
        clear_scene(); mat_h = make_mat("Mat_Hair", "#5A3926")
        build_smooth_dome(f"HairBack_{style}", zb, zt, 0.014, 0.012, fc, mat_h, flare_bot=0.020 if style == "long_hat" else 0.0, ear_arch=0.055 if style == "hat_flat" else 0.0)
        export_glb(f"hair_back_{style}.glb")

    # 6. GRANDMA SCULPTED CURLY PERM (soft fluffy V6.2 silver halo!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#C6C8CC")
    build_smooth_dome("Grandma_Base", 0.130, 0.520, 0.028, 0.024, 0.318, mat_h, top_puff_x=0.020)
    for idx, (deg, z_c, wc) in enumerate([
        (-56, 0.425, 0.044), (-28, 0.458, 0.048), (0, 0.468, 0.050), (28, 0.458, 0.048), (56, 0.425, 0.044),
        (-92, 0.340, 0.048), (92, 0.340, 0.048), (-98, 0.245, 0.048), (98, 0.245, 0.048),
        (-112, 0.165, 0.044), (112, 0.165, 0.044),
        (-142, 0.355, 0.052), (180, 0.370, 0.056), (142, 0.355, 0.052),
        (-145, 0.235, 0.052), (180, 0.245, 0.056), (145, 0.235, 0.052),
    ]):
        lock_on_env(f"Grandma_Wave_{idx}", [math.radians(deg - 12), math.radians(deg), math.radians(deg + 12)],
                    [z_c - 0.014, z_c + 0.016, z_c - 0.016], [0.022, 0.042, 0.022],
                    [wc * 0.72, wc, wc * 0.65], [0.022, 0.032, 0.020], mat_h, subd=1, tip_ext=0.008)
    export_glb("hair_back_grandma_perm.glb")

    # 7. GRANDPA HORSESHOE FRINGE
    clear_scene(); mat_h = make_mat("Mat_Hair", "#C6C8CC")
    band_pts = []
    for k in range(19):
        back_ang = math.radians(-105.0 + 210.0 * (k / 18.0))
        ang_h = math.pi - back_ang
        z_b = HEAD_ZC - 0.010 + 0.020 * (abs(math.sin(back_ang)) ** 1.5)
        p_env, n_env = max_envelope(z_b, ang_h)
        band_pts.append((p_env + Vector((n_env.x, n_env.y, 0.0)).normalized() * 0.020,
                         0.034 if abs(math.sin(back_ang)) > 0.7 else 0.042, 0.052))
    make_tube("Grandpa_Horseshoe", band_pts, 14, mat_h, round_caps=True)
    for idx, deg in enumerate([-150, -122, -96, 180, 150, 122, 96]):
        a = math.radians(deg)
        lock_on_env(f"Grandpa_Nape_{idx}", [a, a], [HEAD_ZC - 0.022, HEAD_ZC - 0.125], [0.022, 0.018], [0.046, 0.020], [0.018, 0.010], mat_h, subd=0)
    export_glb("hair_back_grandpa_fringe.glb")

    # 8. WESTERN VOLUMINOUS WAVY TOUSLED
    clear_scene(); mat_h = make_mat("Mat_Hair", "#8A5630")
    build_smooth_dome("Wavy_Base", 0.115, 0.524, 0.030, 0.026, 0.318, mat_h, top_puff_x=0.022)
    for idx, (angs, zs, offs, wd) in enumerate([
        ([-35, -18, 8],   [0.430, 0.395, 0.315], [0.012, 0.034, 0.028], 0.064),
        ([ 12,  35, 58],  [0.430, 0.388, 0.305], [0.012, 0.034, 0.026], 0.062),
        ([-68, -56, -42], [0.405, 0.360, 0.285], [0.014, 0.032, 0.024], 0.054),
        ([-88, -96, -84], [0.385, 0.265, 0.125], [0.026, 0.036, 0.024], 0.052),
        ([ 88,  96,  84], [0.385, 0.265, 0.125], [0.026, 0.036, 0.024], 0.052),
    ]):
        lock_on_env(f"Wavy_Lock_{idx}", [math.radians(a) for a in angs], zs, offs, [wd * 0.85, wd, wd * 0.28], [0.020, 0.026, 0.012], mat_h)
    export_glb("hair_back_wavy_tousled.glb")


def build_hair_front_modules():
    """All V6.2 front bangs — roots smoothly tucked at z=0.425 (ZERO crown bumps!), sweeping right down to brows!"""
    # 1. FLUFFY NOTCHED SWITCH SHORT BANGS (approved V6.2 Hero 1 bangs!) -> saved as hair_front_side_part & hair_front_full
    for fname, asym in (("hair_front_side_part.glb", True), ("hair_front_full.glb", False)):
        clear_scene(); mat_h = make_mat("Mat_Hair", "#4A2E20")
        specs = [
            (-48, -56, 0.246, 0.052, 0.024, 0.030),
            (-28, -33, 0.270 if not asym else 0.276, 0.056, 0.025, 0.028),
            (-10, -14 if not asym else -20, 0.276, 0.056, 0.025, 0.027),
            (  9,   4 if not asym else -2,  0.268, 0.058, 0.026, 0.028),
            ( 28,  26 if not asym else 34,  0.274, 0.056, 0.025, 0.028),
            ( 48,  55, 0.246, 0.052, 0.024, 0.030),
        ]
        for idx, (ar, at, zt, wm, tm, ot) in enumerate(specs):
            a0, a1 = math.radians(ar), math.radians(at)
            lock_on_env(f"Bang_{idx}", [a0 * 0.72, a0 * 0.90, 0.5 * (a0 + a1), a1], [0.425, 0.372, 0.318, zt],
                        [0.006, 0.024, 0.031, ot], [wm * 0.78, wm * 1.04, wm, wm * 0.24], [tm * 0.50, tm * 0.90, tm, tm * 0.42], mat_h)
        export_glb(fname)

    # 2. BLUNT / KID-BOB ARCHED BANGS (approved V6.2 Hero 4!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#4A2E20")
    for idx, (ar, at, zt, wm) in enumerate([
        (-52, -56, 0.220, 0.048), (-30, -34, 0.268, 0.052), (-10, -12, 0.272, 0.052),
        ( 10,  12, 0.272, 0.052), ( 30,  34, 0.268, 0.052), ( 52,  56, 0.220, 0.048),
    ]):
        a0, a1 = math.radians(ar), math.radians(at)
        lock_on_env(f"Blunt_{idx}", [a0 * 0.72, a0 * 0.90, a1, a1], [0.425, 0.372, 0.318, zt],
                    [0.006, 0.024, 0.031, 0.027], [wm * 0.78, wm * 1.04, wm, wm * 0.36], [0.014, 0.022, 0.022, 0.014], mat_h)
    export_glb("hair_front_blunt.glb")

    # 3. MIDDLE-PART CURTAIN BANGS (ref_sw_01 char #2 & ref_sw_02!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#5A3926")
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        lock_on_env(f"CurtainMain_{side}", [sgn * math.radians(8), sgn * math.radians(26), sgn * math.radians(48), sgn * math.radians(64)],
                    [0.425, 0.378, 0.315, 0.258], [0.008, 0.028, 0.030, 0.024], [0.052, 0.066, 0.058, 0.022], [0.018, 0.026, 0.022, 0.010], mat_h)
        lock_on_env(f"CurtainSide_{side}", [sgn * math.radians(20), sgn * math.radians(44), sgn * math.radians(68)],
                    [0.415, 0.335, 0.220], [0.008, 0.026, 0.022], [0.042, 0.044, 0.016], [0.015, 0.018, 0.008], mat_h)
    export_glb("hair_front_curtain.glb")

    # 4. CHOPPY SPIKY BANGS (ref_sw_03 guy #2!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#262220")
    for idx, (a0, a1, zt, wd) in enumerate([
        (-56, -64, 0.256, 0.038), (-38, -44, 0.278, 0.044), (-18, -24, 0.264, 0.048),
        (  2,  -4, 0.280, 0.050), ( 22,  28, 0.266, 0.048), ( 40,  46, 0.278, 0.044), (56, 64, 0.256, 0.038),
    ]):
        lock_on_env(f"Spiky_{idx}", [math.radians(a0 * 0.72), math.radians(0.5 * (a0 + a1)), math.radians(a1)],
                    [0.422, 0.352, zt], [0.008, 0.028, 0.026], [wd, wd * 0.85, wd * 0.12], [0.016, 0.022, 0.008], mat_h, subd=0)
    export_glb("hair_front_spiky.glb")

    # 5. HAT-FRIENDLY SWEPT BANGS (peeking cleanly under hats!)
    clear_scene(); mat_h = make_mat("Mat_Hair", "#6B4226")
    for idx, (a0, a1, zt, wd) in enumerate([
        (-44, -52, 0.236, 0.042), (-24, -32, 0.274, 0.040), (0, -8, 0.280, 0.040), (24, 18, 0.276, 0.040), (46, 52, 0.244, 0.038),
    ]):
        lock_on_env(f"Swept_{idx}", [math.radians(a0), math.radians(0.5 * (a0 + a1)), math.radians(a1)],
                    [0.355, 0.312, zt], [0.018, 0.024, 0.020], [wd, wd * 0.88, wd * 0.20], [0.014, 0.016, 0.008], mat_h, subd=1)
    export_glb("hair_front_swept.glb")

    # 6. WESTERN POMPADOUR WAVE
    clear_scene(); mat_h = make_mat("Mat_Hair", "#D8A94A")
    make_chunky_lock("Pomp_Main", [
        (0.114, HEAD_CY - 0.112, 0.440), (0.022, HEAD_CY - 0.184, 0.478), (-0.090, HEAD_CY - 0.204, 0.438),
        (-0.176, HEAD_CY - 0.150, 0.355), (-0.194, HEAD_CY - 0.072, 0.280),
    ], [0.068, 0.092, 0.090, 0.066, 0.032], [0.028, 0.038, 0.036, 0.026, 0.014],
        [(0.15, -0.75, 0.65), (0.0, -0.82, 0.58), (-0.38, -0.82, 0.42), (-0.78, -0.60, 0.15), (-0.92, -0.35, 0.0)], mat_h)
    make_chunky_lock("Pomp_Side", [
        (0.106, HEAD_CY - 0.118, 0.432), (0.166, HEAD_CY - 0.140, 0.370), (0.194, HEAD_CY - 0.072, 0.292),
    ], [0.052, 0.056, 0.032], [0.020, 0.022, 0.014], [(0.48, -0.80, 0.35), (0.80, -0.58, 0.12), (0.94, -0.30, 0.0)], mat_h)
    export_glb("hair_front_pompadour.glb")


# =============================================================================
# 4. V6.2 3D BEARD, HATS & GLASSES (ALIGNED TO UPRIGHT V6.2 HEAD!)
# =============================================================================
def build_beards_3d():
    clear_scene(); mat_h = make_mat("Mat_Hair", "#C6C8CC")
    beard_pts = []
    for k in range(19):
        u = -1.0 + 2.0 * (k / 18.0)
        ang = u * math.radians(68.0)
        z = 0.018 + 0.150 * (abs(u) ** 1.65)
        p = head_point(z, ang, "square")
        n = head_normal(z, ang, "square")
        rad_w = 0.030 * (1.0 - 0.62 * (abs(u) ** 1.7)) + 0.008
        rad_t = 0.035 * (1.0 - 0.56 * (abs(u) ** 1.5)) + 0.008
        beard_pts.append((p + n * (0.010 - 0.007 * abs(u)), rad_w, rad_t))
    make_tube("Beard3D_Jaw", beard_pts, 14, mat_h, round_caps=True)
    p_c = head_point(0.028, 0.0, "square")
    make_sphere("Beard3D_ChinPuff", (0.0, p_c.y - 0.012, 0.026), (0.092, 0.052, 0.042), 16, 12, mat_h)
    mst_pts = []
    for k in range(11):
        u = -1.0 + 2.0 * (k / 10.0)
        ang = u * math.radians(28.0)
        z = 0.124 - 0.018 * (u * u)
        p = head_point(z, ang, "square")
        n = head_normal(z, ang, "square")
        rad = 0.013 * (1.0 - 0.25 * abs(u))
        mst_pts.append((p + n * 0.011, rad, rad * 0.85))
    make_tube("Beard3D_Mustache", mst_pts, 10, mat_h, round_caps=True)
    export_glb("beard_3d_full.glb")


def build_hats():
    # 1. Approved V6.2 Chunky Olive-Charcoal Bucket Hat w/ Woven White Front Tag!
    clear_scene()
    mat_hat = make_mat("Mat_Hat", "#3B3D32")
    mat_band = make_mat("Mat_HatBand", "#282A22")
    mat_patch = make_mat("Mat_HatPatch", "#EFECE2")
    bm = bmesh.new(); segs = 44
    hat_rings = [
        (0.322, 0.214, 0.222), (0.285, 0.282, 0.294), (0.296, 0.284, 0.296), (0.342, 0.224, 0.234),
        (0.375, 0.220, 0.230), (0.455, 0.212, 0.222), (0.515, 0.194, 0.204), (0.534, 0.155, 0.165),
    ]
    h_rings = [[bm.verts.new((math.sin(-math.pi + 2 * math.pi * i / segs) * rx,
                              -math.cos(-math.pi + 2 * math.pi * i / segs) * ry + HEAD_CY, z)) for i in range(segs)]
               for z, rx, ry in hat_rings]
    for r in range(len(h_rings) - 1):
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((h_rings[r][i], h_rings[r][ni], h_rings[r + 1][ni], h_rings[r + 1][i]))
    ct = bm.verts.new((0.0, HEAD_CY, 0.538))
    for i in range(segs): bm.faces.new((ct, h_rings[-1][i], h_rings[-1][(i + 1) % segs]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("BucketHat_m"); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.uv_layers.new(name="UVMap")
    oh = bpy.data.objects.new("BucketHat", me); bpy.context.scene.collection.objects.link(oh); oh.data.materials.append(mat_hat)
    b_pts = [(Vector((math.sin(-math.pi + 2 * math.pi * i / segs) * 0.223,
                      -math.cos(-math.pi + 2 * math.pi * i / segs) * 0.233 + HEAD_CY, 0.354)), 0.010, 0.016) for i in range(segs + 1)]
    make_tube("BucketHat_Band", b_pts, 8, mat_band, cap_s=False, cap_e=False, round_caps=False)
    bm_p = bmesh.new(); bmesh.ops.create_cube(bm_p, size=1.0)
    bmesh.ops.scale(bm_p, vec=(0.088, 0.012, 0.044), verts=bm_p.verts)
    bmesh.ops.translate(bm_p, vec=(0.0, -0.224 + HEAD_CY, 0.432), verts=bm_p.verts)
    me_p = bpy.data.meshes.new("BucketHat_Patch_m"); bm_p.to_mesh(me_p); bm_p.free(); me_p.uv_layers.new(name="UVMap")
    op = bpy.data.objects.new("BucketHat_Patch", me_p); bpy.context.scene.collection.objects.link(op); op.data.materials.append(mat_patch)
    export_glb("hat_bucket_charcoal.glb")

    # 2. Oatmeal Straw Boater Hat w/ Dark Ribbon Band (ref_sw_04!)
    clear_scene()
    mat_straw = make_mat("Mat_Hat", "#DFC996", img_path=TEX_DIR / "hat_straw_oatmeal.png")
    mat_rib = make_mat("Mat_HatBand", "#2F2C2A")
    bm = bmesh.new(); segs = 44
    straw_rings = [
        (0.340, 0.214, 0.222), (0.330, 0.335, 0.348), (0.342, 0.336, 0.350), (0.352, 0.218, 0.228),
        (0.495, 0.205, 0.215), (0.515, 0.185, 0.195), (0.520, 0.120, 0.125),
    ]
    s_rings = [[bm.verts.new((math.sin(-math.pi + 2 * math.pi * i / segs) * rx,
                              -math.cos(-math.pi + 2 * math.pi * i / segs) * ry + HEAD_CY, z)) for i in range(segs)]
               for z, rx, ry in straw_rings]
    uv_l = bm.loops.layers.uv.new("UVMap")
    for r in range(len(s_rings) - 1):
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((s_rings[r][i], s_rings[r][ni], s_rings[r + 1][ni], s_rings[r + 1][i]))
            for lp in f.loops: lp[uv_l].uv = (i / segs, r / len(s_rings))
    ct = bm.verts.new((0.0, HEAD_CY, 0.522))
    for i in range(segs):
        f = bm.faces.new((ct, s_rings[-1][i], s_rings[-1][(i + 1) % segs]))
        for lp in f.loops: lp[uv_l].uv = (0.5, 0.98)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("StrawHat_m"); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    oh = bpy.data.objects.new("StrawHat", me); bpy.context.scene.collection.objects.link(oh); oh.data.materials.append(mat_straw)
    r_pts = [(Vector((math.sin(-math.pi + 2 * math.pi * i / segs) * 0.219,
                      -math.cos(-math.pi + 2 * math.pi * i / segs) * 0.229 + HEAD_CY, 0.372)), 0.010, 0.022) for i in range(segs + 1)]
    make_tube("StrawHat_Band", r_pts, 8, mat_rib, cap_s=False, cap_e=False, round_caps=False)
    export_glb("hat_straw_oatmeal.glb")

    # 3. Brick-Red Cuffed Knit Beanie
    clear_scene()
    mat_b = make_mat("Mat_Hat", "#B8483E", img_path=TEX_DIR / "hat_beanie_brick.png")
    bm = bmesh.new(); segs = 40
    b_rings_spec = [
        (0.320, 0.216, 0.226), (0.358, 0.228, 0.238), (0.398, 0.224, 0.234), (0.415, 0.212, 0.222),
        (0.478, 0.194, 0.204), (0.528, 0.138, 0.145), (0.550, 0.055, 0.058),
    ]
    b_rings = [[bm.verts.new((math.sin(-math.pi + 2 * math.pi * i / segs) * rx,
                              -math.cos(-math.pi + 2 * math.pi * i / segs) * ry + HEAD_CY, z)) for i in range(segs)]
               for z, rx, ry in b_rings_spec]
    uv_l = bm.loops.layers.uv.new("UVMap")
    for r in range(len(b_rings) - 1):
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((b_rings[r][i], b_rings[r][ni], b_rings[r + 1][ni], b_rings[r + 1][i]))
            for lp in f.loops: lp[uv_l].uv = (i / segs, r / len(b_rings))
    ct = bm.verts.new((0.0, HEAD_CY, 0.554))
    for i in range(segs):
        f = bm.faces.new((ct, b_rings[-1][i], b_rings[-1][(i + 1) % segs]))
        for lp in f.loops: lp[uv_l].uv = (0.5, 0.98)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("BeanieHat_m"); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    oh = bpy.data.objects.new("BeanieHat", me); bpy.context.scene.collection.objects.link(oh); oh.data.materials.append(mat_b)
    export_glb("hat_beanie_brick.glb")


def build_glasses():
    zc = 0.212  # Exact V6.2 upright eye center!
    y_front = head_point(zc, 0.0, "standard").y - 0.018
    for style, hex_c in (("square", "#4C3524"), ("round", "#2E2C2A"), ("half_rim", "#A88246")):
        clear_scene()
        mat = make_mat("Mat_Glasses", hex_c, roughness=0.35)
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            cx = sgn * 0.078
            pts = []
            for i in range(23):
                a = 2.0 * math.pi * (i / 22.0)
                ca, sa = math.cos(a), math.sin(a)
                if style == "square":
                    sx = math.copysign(abs(ca) ** 0.5, ca) * 0.066; sz = math.copysign(abs(sa) ** 0.5, sa) * 0.052; th = 0.0074
                elif style == "half_rim":
                    sx = math.copysign(abs(ca) ** 0.62, ca) * 0.064; sz = math.copysign(abs(sa) ** 0.62, sa) * 0.048
                    th = 0.0072 if sa > 0.05 else 0.0036
                else:
                    sx = ca * 0.062; sz = sa * 0.058; th = 0.0060
                px = cx + sx; py = y_front + 0.022 * ((px / 0.14) ** 2)
                pts.append((Vector((px, py, zc + sz)), th, 0.0064))
            make_tube(f"GlassFrame_{side}", pts, 10, mat, cap_s=False, cap_e=False, round_caps=False)
        make_tube("GlassBridge", [
            (Vector((-0.015, y_front - 0.002, zc + 0.012)), 0.0064, 0.0064),
            (Vector(( 0.000, y_front - 0.004, zc + 0.014)), 0.0064, 0.0064),
            (Vector(( 0.015, y_front - 0.002, zc + 0.012)), 0.0064, 0.0064),
        ], 8, mat, round_caps=True)
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            make_tube(f"GlassTemple_{side}", [
                (Vector((sgn * 0.144, y_front + 0.024, zc + 0.008)), 0.005, 0.005),
                (Vector((sgn * 0.184, -0.055, zc - 0.014)), 0.005, 0.005),
                (Vector((sgn * 0.184,  0.022, 0.184)), 0.005, 0.005),
            ], 8, mat, round_caps=True)
        export_glb(f"glasses_{style}.glb")


# =============================================================================
# 5. UV-UNWRAPPED V6.2 LOW-PROFILE FLAT SHOES + HAND PROPS
# =============================================================================
def _build_textured_shoe(name, z_bot, z_sole_top, z_top, half_w, y_heel, y_toe, mat, front_slope=0.62, flat_box=2.85):
    bm = bmesh.new(); segs = 32
    ring_specs = [
        (z_bot,                                    half_w * 0.97, y_heel * 0.97, y_toe * 0.98, 3.0,      "sole", 0.00),
        (z_sole_top,                               half_w * 1.00, y_heel * 1.00, y_toe * 1.00, 3.0,      "sole", 0.235),
        (z_sole_top + 0.001,                       half_w * 0.98, y_heel * 0.98, y_toe * 0.98, flat_box, "side", 0.245),
        (z_sole_top + (z_top - z_sole_top) * 0.42, half_w * 0.96, y_heel * 0.97, y_toe * 0.95, flat_box, "side", 0.48),
        (z_sole_top + (z_top - z_sole_top) * 0.80, half_w * 0.90, y_heel * 0.94, y_toe * 0.88, 2.6,      "side", 0.715),
        (z_sole_top + (z_top - z_sole_top) * 0.81, half_w * 0.89, y_heel * 0.93, y_toe * 0.87, 2.6,      "top",  0.72),
        (z_sole_top + (z_top - z_sole_top) * 0.93, half_w * 0.62, y_heel * 0.84, y_toe * (0.48 + 0.16 * (1.0 - front_slope)), 2.4, "top", 0.86),
        (z_top,                                    half_w * 0.28, y_heel * 0.65, y_toe * 0.12, 2.2,      "top",  0.96),
    ]
    rings = []
    for z, hw, yh, yt, p_sq, _, _ in ring_specs:
        yc, hy = 0.5 * (yh + yt), 0.5 * abs(yh - yt)
        ring = []
        for i in range(segs):
            a = -math.pi + 2.0 * math.pi * (i / segs)
            sa, ca = math.sin(a), -math.cos(a)
            toe_n = 1.0 - 0.13 * max(0.0, -ca)
            ring.append(bm.verts.new((math.copysign(abs(sa) ** (2.0 / p_sq), sa) * hw * toe_n,
                                      yc + math.copysign(abs(ca) ** (2.0 / p_sq), ca) * hy, z)))
        rings.append(ring)
    uv_l = bm.loops.layers.uv.new("UVMap")

    def top_uv(p: Vector):
        u = 0.5 + (p.x / max(1e-4, half_w * 1.12)) * 0.42
        ty = (y_heel - p.y) / max(1e-4, y_heel - y_toe)
        return (max(0.02, min(0.98, u)), max(0.722, min(0.996, 0.725 + max(0.0, min(1.0, ty)) * 0.268)))

    for r in range(len(rings) - 1):
        z0k, v0 = ring_specs[r][5], ring_specs[r][6]
        z1k, v1 = ring_specs[r + 1][5], ring_specs[r + 1][6]
        is_top = (z0k == "top" and z1k == "top")
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((rings[r][i], rings[r][ni], rings[r + 1][ni], rings[r + 1][i]))
            if is_top:
                for lp in f.loops: lp[uv_l].uv = top_uv(lp.vert.co)
            else:
                u0, u1 = i / segs, (i + 1) / segs
                vv0 = v0 if z0k == z1k else (0.24 if z1k == "side" else 0.715)
                vv1 = v1 if z0k == z1k else (0.245 if z1k == "side" else 0.718)
                f.loops[0][uv_l].uv = (u0, vv0); f.loops[1][uv_l].uv = (u1, vv0)
                f.loops[2][uv_l].uv = (u1, vv1); f.loops[3][uv_l].uv = (u0, vv1)
    cb = bm.verts.new((0.0, 0.5 * (y_heel + y_toe), z_bot))
    ct = bm.verts.new((0.0, 0.5 * (y_heel + y_toe) + 0.010, z_top))
    for i in range(segs):
        ni = (i + 1) % segs
        fb = bm.faces.new((cb, rings[0][ni], rings[0][i]))
        for lp in fb.loops: lp[uv_l].uv = (0.5, 0.02)
        ft = bm.faces.new((ct, rings[-1][i], rings[-1][ni]))
        for lp in ft.loops: lp[uv_l].uv = top_uv(lp.vert.co)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_m"); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    obj = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(obj); obj.data.materials.append(mat)
    return obj


def build_shoes():
    clear_scene(); m = make_mat("Mat_ShoeTex", "#FFFFFF")
    _build_textured_shoe("Shoe_Loafer", -0.060, -0.048, -0.008, 0.052, 0.055, -0.112, m, front_slope=0.58, flat_box=2.95)
    export_glb("shoe_loafer_tan.glb")

    clear_scene(); m = make_mat("Mat_ShoeTex", "#FFFFFF")
    _build_textured_shoe("Shoe_Flat", -0.060, -0.051, -0.020, 0.049, 0.052, -0.105, m, front_slope=0.45, flat_box=2.75)
    export_glb("shoe_flat_mint.glb")

    clear_scene(); m = make_mat("Mat_ShoeTex", "#FFFFFF")
    _build_textured_shoe("Shoe_Sneaker", -0.060, -0.047, -0.006, 0.053, 0.057, -0.115, m, front_slope=0.65, flat_box=2.90)
    export_glb("shoe_sneaker_navy.glb")


def build_props():
    clear_scene()
    mat_case = make_mat("Mat_PhoneCase", "#2E6B8A"); mat_scr = make_mat("Mat_PhoneScreen", "#A8DCF0")
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.068, 0.012, 0.120), verts=bm.verts); bmesh.ops.translate(bm, vec=(-0.035, -0.020, 0.040), verts=bm.verts)
    me = bpy.data.meshes.new("Prop_Phone_m"); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
    op = bpy.data.objects.new("Prop_Phone", me); bpy.context.scene.collection.objects.link(op); op.data.materials.append(mat_case)
    bm2 = bmesh.new(); bmesh.ops.create_cube(bm2, size=1.0)
    bmesh.ops.scale(bm2, vec=(0.056, 0.004, 0.104), verts=bm2.verts); bmesh.ops.translate(bm2, vec=(-0.035, -0.013, 0.040), verts=bm2.verts)
    me2 = bpy.data.meshes.new("Prop_PhoneScr_m"); bm2.to_mesh(me2); bm2.free(); me2.uv_layers.new(name="UVMap")
    os_ = bpy.data.objects.new("Prop_PhoneScr", me2); bpy.context.scene.collection.objects.link(os_); os_.data.materials.append(mat_scr)
    export_glb("prop_phone.glb")

    clear_scene()
    mat_bag = make_mat("Mat_Bag", "#DFC8A2"); mat_band = make_mat("Mat_BagBand", "#2F7A8C")
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.155, 0.085, 0.175), verts=bm.verts); bmesh.ops.translate(bm, vec=(0.020, 0.000, -0.145), verts=bm.verts)
    me = bpy.data.meshes.new("Prop_Bag_m"); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
    ob = bpy.data.objects.new("Prop_Bag", me); bpy.context.scene.collection.objects.link(ob); ob.data.materials.append(mat_bag)
    bm2 = bmesh.new(); bmesh.ops.create_cube(bm2, size=1.0)
    bmesh.ops.scale(bm2, vec=(0.159, 0.089, 0.042), verts=bm2.verts); bmesh.ops.translate(bm2, vec=(0.020, 0.000, -0.145), verts=bm2.verts)
    me2 = bpy.data.meshes.new("Prop_BagBand_m"); bm2.to_mesh(me2); bm2.free(); me2.uv_layers.new(name="UVMap")
    ob2 = bpy.data.objects.new("Prop_BagBand", me2); bpy.context.scene.collection.objects.link(ob2); ob2.data.materials.append(mat_band)
    for sy in (-0.025, 0.025):
        make_tube(f"Prop_BagHandle_{sy}", [(Vector((-0.025, sy, -0.058)), 0.006, 0.006),
                                           (Vector((0.020, sy, 0.006)), 0.006, 0.006),
                                           (Vector((0.065, sy, -0.058)), 0.006, 0.006)], 8, mat_band, round_caps=True)
    export_glb("prop_shop_bag.glb")


# =============================================================================
# 6. V6.2 BODIES + FULL 12 GROUNDED BIOMECHANICAL ANIMATIONS (ZERO FOOT-FLOATING!)
# =============================================================================
def build_body(archetype: str, z_crotch: float, torso_h: float, out_name: str):
    clear_scene()
    mat_outfit = make_mat("Mat_Outfit", "#FFFFFF")
    mat_skin = make_mat("Mat_Skin", "#F7D4B6")

    leg_span = z_crotch - ANKLE_Z
    z_knee = ANKLE_Z + leg_span * 0.495
    z_pelvis = z_crotch + torso_h * 0.055
    z_waist = z_crotch + torso_h * 0.36
    z_chest = z_crotch + torso_h * 0.68
    z_collar = z_crotch + torso_h
    head_pivot_z = z_collar - 0.002
    w_scale = 1.0 if torso_h >= 0.43 else 0.94

    def build_loft(name, rings_spec, segs=28, cap_top=False, cap_bot=False, v_range=(0.48, 0.985), pleat_amp=0.0):
        bm = bmesh.new(); v_rings = []; n_r = len(rings_spec)
        for r_idx, (z, rx, ry, cy) in enumerate(rings_spec):
            t_r = r_idx / max(1, n_r - 1)
            ring = []
            for i in range(segs):
                ang = -math.pi + 2.0 * math.pi * (i / segs)
                sa, ca = math.sin(ang), -math.cos(ang)
                pf = 1.0 + pleat_amp * (1.0 - t_r) * math.cos(ang * 10.0)
                ring.append(bm.verts.new((math.copysign(abs(sa) ** (2.0 / 2.35), sa) * rx * pf,
                                          cy + math.copysign(abs(ca) ** (2.0 / 2.35), ca) * ry * pf, z)))
            v_rings.append(ring)
        for r in range(n_r - 1):
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((v_rings[r][i], v_rings[r][ni], v_rings[r + 1][ni], v_rings[r + 1][i]))
        if cap_bot:
            cb = bm.verts.new((0.0, rings_spec[0][3], rings_spec[0][0]))
            for i in range(segs): bm.faces.new((cb, v_rings[0][(i + 1) % segs], v_rings[0][i]))
        if cap_top:
            ct = bm.verts.new((0.0, rings_spec[-1][3], rings_spec[-1][0]))
            for i in range(segs): bm.faces.new((ct, v_rings[-1][i], v_rings[-1][(i + 1) % segs]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(name + "_m"); bm.to_mesh(me); bm.free()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        uv_l = me.uv_layers.new(name="UVMap").data
        z_min, z_max = min(r[0] for r in rings_spec), max(r[0] for r in rings_spec)
        v0, v1 = v_range
        for poly in me.polygons:
            angs = [math.atan2(me.vertices[me.loops[li].vertex_index].co.x, -me.vertices[me.loops[li].vertex_index].co.y) for li in poly.loop_indices]
            straddles = (max(angs) - min(angs)) > math.pi
            for li, ang in zip(poly.loop_indices, angs):
                p = me.vertices[me.loops[li].vertex_index].co
                if straddles and ang < 0.0: ang += 2.0 * math.pi
                u_m = max(0.006, min(0.614, 0.02 + 0.58 * ((ang + math.pi) / (2.0 * math.pi))))
                tz = max(0.0, min(1.0, (p.z - z_min) / max(1e-4, z_max - z_min)))
                uv_l[li].uv = (u_m, max(0.004, min(0.996, v0 + (v1 - v0) * tz)))
        me.update()
        obj = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(obj); obj.data.materials.append(mat_outfit)
        return obj

    body_parts = []
    z_top_hem = (z_crotch + torso_h * 0.14) if archetype == "skirt" else (z_crotch + 0.004)
    top_rings = [
        (z_top_hem + 0.018, 0.114 * w_scale, 0.074 * w_scale, 0.0),
        (z_top_hem,         0.144 * w_scale, 0.092 * w_scale, 0.0),
        (z_top_hem + 0.014, 0.146 * w_scale, 0.094 * w_scale, 0.0),
        (z_waist,           0.136 * w_scale, 0.087 * w_scale, 0.0),
        (z_chest,           0.125 * w_scale, 0.080 * w_scale, 0.0),
        (z_collar - 0.062,  0.114 * w_scale, 0.074 * w_scale, 0.0),
        (z_collar - 0.028,  0.088 * w_scale, 0.064 * w_scale, 0.0),
        (z_collar - 0.004,  0.058,           0.052,           0.0),
        (z_collar - 0.014,  0.044,           0.042,           0.0),
    ]
    body_parts.append(("top", build_loft("Mii_Top", top_rings, segs=28, v_range=(0.480, 0.985))))

    extra_legs = []
    if archetype != "skirt":
        pel_rings = [
            (z_crotch - 0.025, 0.128 * w_scale, 0.082 * w_scale, 0.0),
            (z_crotch + 0.008, 0.132 * w_scale, 0.084 * w_scale, 0.0),
            (z_crotch + 0.052, 0.128 * w_scale, 0.082 * w_scale, 0.0),
        ]
        body_parts.append(("pelvis_blk", build_loft("Mii_PantsHip", pel_rings, segs=24, cap_top=True, cap_bot=True, v_range=(0.39, 0.46))))
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            lx = sgn * (LEG_X * w_scale)
            bm = bmesh.new()
            leg_slices = [
                (z_crotch + 0.020,           0.062 * w_scale, 0.065 * w_scale),
                (z_crotch - leg_span * 0.16, 0.061 * w_scale, 0.064 * w_scale),
                (z_knee,                     0.059 * w_scale, 0.062 * w_scale),
                (ANKLE_Z + leg_span * 0.22,  0.058 * w_scale, 0.061 * w_scale),
                (ANKLE_Z + 0.014,            0.058 * w_scale, 0.061 * w_scale),
                (ANKLE_Z + 0.002,            0.059 * w_scale, 0.062 * w_scale),
                (ANKLE_Z + 0.000,            0.050 * w_scale, 0.054 * w_scale),
                (ANKLE_Z + 0.008,            0.036,           0.038),
            ]
            segs_l = 20
            l_rings = [[bm.verts.new((lx + math.sin(-math.pi + 2 * math.pi * i / segs_l) * rx,
                                      -math.cos(-math.pi + 2 * math.pi * i / segs_l) * ry, z)) for i in range(segs_l)] for z, rx, ry in leg_slices]
            for r in range(len(l_rings) - 1):
                for i in range(segs_l):
                    ni = (i + 1) % segs_l
                    bm.faces.new((l_rings[r][i], l_rings[r][ni], l_rings[r + 1][ni], l_rings[r + 1][i]))
            ct = bm.verts.new((lx, 0.0, leg_slices[0][0])); cb = bm.verts.new((lx, 0.0, leg_slices[-1][0]))
            for i in range(segs_l):
                ni = (i + 1) % segs_l
                bm.faces.new((ct, l_rings[0][ni], l_rings[0][i]))
                bm.faces.new((cb, l_rings[-1][i], l_rings[-1][ni]))
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            me = bpy.data.meshes.new(f"Mii_PantLeg_{side}_m"); bm.to_mesh(me); bm.free()
            me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
            uv_l = me.uv_layers.new(name="UVMap").data
            for poly in me.polygons:
                angs = [math.atan2(me.vertices[me.loops[li].vertex_index].co.x - lx, -me.vertices[me.loops[li].vertex_index].co.y) for li in poly.loop_indices]
                straddles = (max(angs) - min(angs)) > math.pi
                for li, ang in zip(poly.loop_indices, angs):
                    p = me.vertices[me.loops[li].vertex_index].co
                    if straddles and ang < 0.0: ang += 2.0 * math.pi
                    u_m = max(0.008, min(0.612, 0.02 + 0.58 * ((ang + math.pi) / (2.0 * math.pi))))
                    tz = max(0.0, min(1.0, (p.z - ANKLE_Z) / max(0.05, z_crotch - ANKLE_Z)))
                    uv_l[li].uv = (u_m, 0.030 + 0.420 * tz)
            me.update()
            o_leg = bpy.data.objects.new(f"Mii_PantLeg_{side}", me)
            bpy.context.scene.collection.objects.link(o_leg); o_leg.data.materials.append(mat_outfit)
            body_parts.append((f"pant_{side}", o_leg))
    else:
        z_sk_hem = ANKLE_Z + leg_span * 0.24
        # Dense smooth A-line loft rings across hip (z_crotch) & knee (z_knee) so Sit_Bench/Sit_Chat & Walk_Stroll bend like real cloth!
        z_sk_top = z_top_hem + 0.036
        def _sk_r(z_val):
            t_s = max(0.0, min(1.0, (z_val - z_sk_hem) / max(1e-4, z_sk_top - z_sk_hem)))
            rx = (0.162 * (1.0 - t_s) + 0.130 * t_s) * w_scale
            ry = (0.108 * (1.0 - t_s) + 0.084 * t_s) * w_scale
            return (z_val, rx, ry, 0.0)
        sk_rings = [
            (z_sk_hem + 0.016, 0.120 * w_scale, 0.080 * w_scale, 0.0),
            (z_sk_hem,         0.160 * w_scale, 0.106 * w_scale, 0.0),
            _sk_r(z_sk_hem + 0.014),
            _sk_r(z_knee - 0.042),
            _sk_r(z_knee),
            _sk_r(z_knee + 0.042),
            _sk_r(0.5 * (z_knee + z_crotch)),
            _sk_r(z_crotch - 0.055),
            _sk_r(z_crotch - 0.018),
            _sk_r(z_crotch + 0.018),
            (z_top_hem - 0.006, 0.138 * w_scale, 0.090 * w_scale, 0.0),
            (z_sk_top,          0.130 * w_scale, 0.084 * w_scale, 0.0),
        ]
        body_parts.append(("skirt", build_loft("Mii_Skirt", sk_rings, segs=32, cap_top=True, v_range=(0.040, 0.460), pleat_amp=0.018)))
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            lx = sgn * (LEG_X * w_scale)
            extra_legs.append((side, make_tube(f"Mii_SkirtLeg_{side}", [
                (Vector((lx, 0, ANKLE_Z - 0.008)), 0.037, 0.039),
                (Vector((lx, 0, z_knee)),          0.041, 0.043),
                (Vector((lx, 0, z_crotch - 0.02)), 0.045, 0.047),
            ], 16, mat_skin, round_caps=False)))

    obj_neck = make_tube("Mii_Neck", [
        (Vector((0, 0, z_collar - 0.040)), 0.044, 0.042),
        (Vector((0, 0, z_collar + 0.004)), 0.041, 0.039),
        (Vector((0, 0, z_collar + 0.042)), 0.044, 0.042),
    ], 18, mat_skin, round_caps=False)

    arm_objs = {"L": [], "R": []}; arm_joints = {}; hand_pos = {}
    z_sh = z_collar - 0.062; z_wr = z_crotch + torso_h * 0.145; z_el = 0.5 * (z_sh + z_wr)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        sh = Vector((sgn * 0.095 * w_scale, 0.0, z_sh))
        el = Vector((sgn * 0.156 * w_scale, 0.0, z_el))
        wr = Vector((sgn * 0.210 * w_scale, 0.0, z_wr))
        arm_joints[side] = (sh, el, wr)
        arm_dir = (wr - el).normalized()
        slv_pts = []
        for k in range(15):
            tt = k / 14.0
            p_k = sh.lerp(el, tt / 0.5) if tt <= 0.5 else el.lerp(wr, (tt - 0.5) / 0.5)
            r_x = 0.047 * (1.0 - tt) + 0.041 * tt + 0.004 * smoothstep(0.78, 1.0, tt)
            r_y = 0.045 * (1.0 - tt) + 0.039 * tt + 0.004 * smoothstep(0.78, 1.0, tt)
            slv_pts.append((p_k, r_x, r_y))
        obj_slv = make_tube(f"Mii_Sleeve_{side}", slv_pts, 18, mat_outfit, uv_mode="sleeve", round_caps=True)
        hc = wr + arm_dir * 0.038; hand_pos[side] = hc
        bm_h = bmesh.new(); bmesh.ops.create_uvsphere(bm_h, u_segments=16, v_segments=10, radius=1.0)
        bmesh.ops.scale(bm_h, vec=(0.035, 0.026, 0.037), verts=bm_h.verts)
        bm_t = bmesh.new(); bmesh.ops.create_uvsphere(bm_t, u_segments=10, v_segments=8, radius=1.0)
        bmesh.ops.scale(bm_t, vec=(0.015, 0.014, 0.019), verts=bm_t.verts)
        bmesh.ops.translate(bm_t, vec=(-sgn * 0.027, -0.010, 0.005), verts=bm_t.verts)
        me_tmp = bpy.data.meshes.new("_th"); bm_t.to_mesh(me_tmp); bm_t.free(); bm_h.from_mesh(me_tmp); bpy.data.meshes.remove(me_tmp)
        bmesh.ops.rotate(bm_h, matrix=Euler((0.0, sgn * math.radians(18), 0.0), "XYZ").to_matrix(), verts=bm_h.verts)
        bmesh.ops.translate(bm_h, vec=hc, verts=bm_h.verts)
        bmesh.ops.recalc_face_normals(bm_h, faces=bm_h.faces)
        me_h = bpy.data.meshes.new(f"Mii_Hand_{side}_m"); bm_h.to_mesh(me_h); bm_h.free()
        me_h.polygons.foreach_set("use_smooth", [True] * len(me_h.polygons)); me_h.uv_layers.new(name="UVMap")
        obj_hand = bpy.data.objects.new(f"Mii_Hand_{side}", me_h)
        bpy.context.scene.collection.objects.link(obj_hand); obj_hand.data.materials.append(mat_skin)
        arm_objs[side].extend([obj_slv, obj_hand])

    # Shared 15-bone VisitorRig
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
    add_b("head",   (0, 0, head_pivot_z), (0, 0, head_pivot_z + 0.50), "chest", False)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        sh, el, wr = arm_joints[side]
        add_b(f"upperarm.{side}", sh, el, "chest", False)
        add_b(f"forearm.{side}",  el, wr - Vector((0, 0, 0.015)), f"upperarm.{side}", True)
        hc = hand_pos[side]
        add_b(f"hand_socket.{side}", hc, hc + Vector((0, 0, 0.08)), f"forearm.{side}", False)
        lx = sgn * (LEG_X * w_scale)
        add_b(f"thigh.{side}", (lx, 0, z_crotch), (lx, 0, z_knee), "pelvis", False)
        add_b(f"shin.{side}",  (lx, 0, z_knee),   (lx, 0, ANKLE_Z), f"thigh.{side}", True)
        add_b(f"foot.{side}",  (lx, 0, ANKLE_Z),  (lx, 0, ANKLE_Z + 0.08), f"shin.{side}", False)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Skinning
    obj_neck.parent = arm; mn = obj_neck.modifiers.new("Arm", "ARMATURE"); mn.object = arm
    vgc = obj_neck.vertex_groups.new(name="chest"); vgh = obj_neck.vertex_groups.new(name="head")
    for v in obj_neck.data.vertices:
        t = smoothstep(z_collar - 0.015, z_collar + 0.024, v.co.z)
        if t > 1e-4: vgh.add([v.index], t, "REPLACE")
        if 1.0 - t > 1e-4: vgc.add([v.index], 1.0 - t, "REPLACE")

    for side, leg_o in extra_legs:
        leg_o.parent = arm; ml = leg_o.modifiers.new("Arm", "ARMATURE"); ml.object = arm
        vt = leg_o.vertex_groups.new(name=f"thigh.{side}"); vs = leg_o.vertex_groups.new(name=f"shin.{side}")
        for v in leg_o.data.vertices:
            t = smoothstep(z_knee - 0.025, z_knee + 0.025, v.co.z)
            if t > 1e-4: vt.add([v.index], t, "REPLACE")
            if 1.0 - t > 1e-4: vs.add([v.index], 1.0 - t, "REPLACE")

    for side, sgn in (("L", -1.0), ("R", 1.0)):
        sh, el, wr = arm_joints[side]; ax = (wr - sh).normalized()
        for o in arm_objs[side]:
            o.parent = arm; ma = o.modifiers.new("Arm", "ARMATURE"); ma.object = arm
            vu = o.vertex_groups.new(name=f"upperarm.{side}"); vf = o.vertex_groups.new(name=f"forearm.{side}")
            if "Hand" in o.name: vf.add([v.index for v in o.data.vertices], 1.0, "REPLACE")
            else:
                for v in o.data.vertices:
                    t = smoothstep(-0.025, 0.025, (v.co - el).dot(ax))
                    if t > 1e-4: vf.add([v.index], t, "REPLACE")
                    if 1.0 - t > 1e-4: vu.add([v.index], 1.0 - t, "REPLACE")

    for pk, o_part in body_parts:
        o_part.parent = arm; mp = o_part.modifiers.new("Arm", "ARMATURE"); mp.object = arm
        for bn in [b.name for b in arm_data.bones]: o_part.vertex_groups.new(name=bn)
        for v in o_part.data.vertices:
            p = v.co; w = {}
            if pk == "top":
                if p.z > z_chest - 0.02:
                    t = smoothstep(z_chest - 0.05, z_chest + 0.025, p.z); w["chest"] = t; w["spine"] = 1.0 - t
                elif p.z > z_waist - 0.04:
                    t = smoothstep(z_waist - 0.08, z_waist, p.z); w["spine"] = t; w["pelvis"] = 1.0 - t
                else: w["pelvis"] = 1.0
            elif pk == "pelvis_blk": w["pelvis"] = 1.0
            elif pk == "skirt":
                # Smooth pelvis -> thigh -> shin drape with smooth L/R cross-fade across x=0:
                # Follows legs cleanly in Walk_Stroll AND drapes forward over thighs & down over knees in Sit_Bench/Sit_Chat!
                t_hip = smoothstep(z_crotch - 0.065, z_crotch + 0.022, p.z)
                leg_w = 1.0 - t_hip
                t_knee = smoothstep(z_knee - 0.035, z_knee + 0.035, p.z)
                frac_l = smoothstep(0.065 * w_scale, -0.065 * w_scale, p.x)
                frac_r = 1.0 - frac_l
                w["pelvis"]  = t_hip
                w["thigh.L"] = leg_w * t_knee * frac_l
                w["thigh.R"] = leg_w * t_knee * frac_r
                w["shin.L"]  = leg_w * (1.0 - t_knee) * frac_l
                w["shin.R"]  = leg_w * (1.0 - t_knee) * frac_r
            elif pk.startswith("pant_"):
                sd = pk.split("_")[1]
                if p.z > z_crotch - leg_span * 0.14:
                    t = smoothstep(z_crotch - leg_span * 0.14, z_crotch + 0.015, p.z); w["pelvis"] = t; w[f"thigh.{sd}"] = 1.0 - t
                elif p.z > z_knee - 0.03:
                    t = smoothstep(z_knee - 0.03, z_knee + 0.03, p.z); w["thigh." + sd] = t; w["shin." + sd] = 1.0 - t
                else: w[f"shin.{sd}"] = 1.0
            tot = sum(w.values()) or 1.0
            for bn, val in w.items():
                if val > 1e-4: o_part.vertex_groups[bn].add([v.index], val / tot, "REPLACE")

    # =========================================================================
    # ALL 12 GROUNDED BIOMECHANICAL V6.2 AQUARIUM VISITOR ANIMATIONS!
    # =========================================================================
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    bpy.context.scene.render.fps = 24
    arm.animation_data_create()
    actions = []

    def set_rot(pb, rx=0, ry=0, rz=0):
        rot_w = Euler((math.radians(rx), math.radians(ry), math.radians(rz)), "XYZ").to_matrix()
        rm = pb.bone.matrix_local.to_3x3()
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (rm.inverted() @ rot_w @ rm).to_quaternion()

    def set_loc(pb, d):
        pb.location = pb.bone.matrix_local.to_3x3().inverted() @ Vector(d)

    def reset_p():
        for pb in arm.pose.bones:
            pb.location = (0, 0, 0); pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = (1, 0, 0, 0)

    def key_all(f):
        for pb in arm.pose.bones:
            pb.keyframe_insert(data_path="location", frame=f)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=f)

    def new_act(nm):
        a = bpy.data.actions.new(nm); arm.animation_data.action = a
        if len(a.slots) > 0: arm.animation_data.action_slot = a.slots[0]
        return a

    # 1. Idle_Stand — 100% planted feet (pelvis.z=0!), gentle upper-body breathing & curious glance!
    a = new_act("Idle_Stand")
    for f, ph in ((1, 0.0), (25, 0.5), (50, 1.0), (75, 0.5), (100, 0.0)):
        reset_p(); sw = math.sin(ph * math.pi)
        set_rot(arm.pose.bones["spine"], rx=1.2 * sw)
        set_rot(arm.pose.bones["chest"], rx=-1.0 * sw)
        set_rot(arm.pose.bones["upperarm.L"], rx=-2, ry=-1.5 * sw)
        set_rot(arm.pose.bones["upperarm.R"], rx=-2, ry= 1.5 * sw)
        set_rot(arm.pose.bones["forearm.L"], rx=-6); set_rot(arm.pose.bones["forearm.R"], rx=-6)
        set_rot(arm.pose.bones["head"], rx=-1 + 2 * sw, rz=6.5 if f == 25 else (-6.5 if f == 75 else 0.0))
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 2. Walk_Stroll — Silky Nintendo Switch 8-keyframe grounded forward walk (24f = 1.00s, ZERO foot-floating/buzz!)
    a = new_act("Walk_Stroll")
    walk_keys = [
        # f,  thL,  snL, wfL,  thR,  snR, wfR,  arL, faL,  arR, faR,   bob,    swX, pelRz, chRz
        ( 1,  -31,    4, -10,   19,    8,  14,   17,  -8,  -20, -18, -0.009,  0.000,   4.0, -3.5),
        ( 4,  -18,   10,   0,   12,   22,  10,   13,  -8,  -16, -16, -0.005, -0.004,   2.8, -2.2),
        ( 7,   -1,    3,   0,  -11,   34,  -4,    0, -10,    0, -10,  0.001, -0.005,   0.0,  0.0),
        (10,   12,    5,   8,  -32,   13,  -9,  -13, -15,   11,  -9,  0.003, -0.003,  -3.2,  2.8),
        (13,   19,    8,  14,  -31,    4, -10,  -20, -18,   17,  -8, -0.009,  0.000,  -4.0,  3.5),
        (16,   12,   22,  10,  -18,   10,   0,  -16, -16,   13,  -8, -0.005,  0.004,  -2.8,  2.2),
        (19,  -11,   34,  -4,   -1,    3,   0,    0, -10,    0, -10,  0.001,  0.005,   0.0,  0.0),
        (22,  -32,   13,  -9,   12,    5,   8,   11,  -9,  -13, -15,  0.003,  0.003,   3.2, -2.8),
        (25,  -31,    4, -10,   19,    8,  14,   17,  -8,  -20, -18, -0.009,  0.000,   4.0, -3.5),
    ]
    for f, thL, snL, wfL, thR, snR, wfR, arL, faL, arR, faR, bob, swX, pelRz, chRz in walk_keys:
        reset_p()
        set_loc(arm.pose.bones["pelvis"], (swX, 0.0, bob))
        set_rot(arm.pose.bones["pelvis"], rx=1.5, rz=pelRz)
        set_rot(arm.pose.bones["chest"], rx=2.2, rz=chRz)
        set_rot(arm.pose.bones["head"], rx=-1.5, rz=-chRz * 0.5)
        set_rot(arm.pose.bones["thigh.L"], rx=thL); set_rot(arm.pose.bones["shin.L"], rx=snL); set_rot(arm.pose.bones["foot.L"], rx=wfL - (thL + snL))
        set_rot(arm.pose.bones["thigh.R"], rx=thR); set_rot(arm.pose.bones["shin.R"], rx=snR); set_rot(arm.pose.bones["foot.R"], rx=wfR - (thR + snR))
        set_rot(arm.pose.bones["upperarm.L"], rx=arL, ry=-2); set_rot(arm.pose.bones["forearm.L"], rx=faL)
        set_rot(arm.pose.bones["upperarm.R"], rx=arR, ry= 2); set_rot(arm.pose.bones["forearm.R"], rx=faR)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 3. Sit_Bench — Calibrated to aquarium viewing bench: relaxed arms resting naturally on thighs/lap!
    sit_dz = 0.458 - z_crotch
    a = new_act("Sit_Bench")
    for f, sw in ((1, 0.0), (35, 1.0), (70, 0.0), (105, -1.0), (140, 0.0)):
        reset_p()
        set_loc(arm.pose.bones["pelvis"], (0, 0.02, sit_dz))
        set_rot(arm.pose.bones["thigh.L"], rx=-85, rz=-4); set_rot(arm.pose.bones["thigh.R"], rx=-85, rz=4)
        set_rot(arm.pose.bones["shin.L"], rx=82); set_rot(arm.pose.bones["shin.R"], rx=82)
        set_rot(arm.pose.bones["upperarm.L"], rx=-2, ry=-13); set_rot(arm.pose.bones["upperarm.R"], rx=-2, ry=13)
        set_rot(arm.pose.bones["forearm.L"], rx=-46, ry=-8, rz=18); set_rot(arm.pose.bones["forearm.R"], rx=-46, ry=8, rz=-18)
        set_rot(arm.pose.bones["head"], rx=-2 + 2 * sw, rz=6 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 4. Look_Point — Planted feet, excited pointing up at whale shark / giant reef!
    a = new_act("Look_Point")
    for f, ph in ((1, 0.0), (25, 0.5), (50, 1.0), (75, 0.5), (100, 0.0)):
        reset_p(); sw = math.sin(ph * math.pi)
        set_rot(arm.pose.bones["spine"], rx=-2 - 2 * sw)
        set_rot(arm.pose.bones["chest"], rx=-2, rz=-5 * sw)
        set_rot(arm.pose.bones["upperarm.L"], rx=-14, ry=-3); set_rot(arm.pose.bones["forearm.L"], rx=-24)
        set_rot(arm.pose.bones["upperarm.R"], rx=-52, ry=-62 + 8 * sw); set_rot(arm.pose.bones["forearm.R"], rx=-18, ry=-14 - 6 * sw)
        set_rot(arm.pose.bones["head"], rx=7 + 3 * sw, rz=5 * math.cos(ph * math.pi))
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 5. Shop_Buy — Planted feet, browsing/presenting at souvenir counter!
    a = new_act("Shop_Buy")
    for f, ph in ((1, 0.0), (30, 1.0), (60, 0.0)):
        reset_p(); sw = math.sin(ph * math.pi)
        set_rot(arm.pose.bones["upperarm.L"], rx=-12, ry=-3); set_rot(arm.pose.bones["forearm.L"], rx=-20)
        set_rot(arm.pose.bones["upperarm.R"], rx=-28 - 8 * sw, ry=6); set_rot(arm.pose.bones["forearm.R"], rx=-44 - 6 * sw)
        set_rot(arm.pose.bones["head"], rx=-4 + 3 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 6. Take_Photo — Planted feet, framing both hands neatly to photograph the giant tank!
    a = new_act("Take_Photo")
    for f, ph in ((1, 0.0), (20, 0.5), (44, 1.0), (68, 0.5), (90, 0.0)):
        reset_p(); sw = math.sin(ph * math.pi)
        set_rot(arm.pose.bones["chest"], rx=-3 + 2 * sw)
        set_rot(arm.pose.bones["upperarm.L"], rx=-46, ry=28); set_rot(arm.pose.bones["forearm.L"], rx=-68, ry=-24)
        set_rot(arm.pose.bones["upperarm.R"], rx=-46, ry=-28); set_rot(arm.pose.bones["forearm.R"], rx=-68, ry=24)
        set_rot(arm.pose.bones["head"], rx=4 + 2 * sw, rz=-3 + 6 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 7. Cheer_Clap — Planted feet, cheerful Switch applause!
    a = new_act("Cheer_Clap")
    for f in (1, 10, 19, 28, 37, 46, 55):
        reset_p(); cl = 1.0 if ((f // 9) % 2 == 1) else 0.0
        set_rot(arm.pose.bones["spine"], rx=3 * cl); set_rot(arm.pose.bones["chest"], rx=4 * cl)
        set_rot(arm.pose.bones["upperarm.L"], rx=-34, ry=22 + 16 * cl); set_rot(arm.pose.bones["forearm.L"], rx=-60, ry=-22 - 14 * cl)
        set_rot(arm.pose.bones["upperarm.R"], rx=-34, ry=-22 - 16 * cl); set_rot(arm.pose.bones["forearm.R"], rx=-60, ry=22 + 14 * cl)
        set_rot(arm.pose.bones["head"], rx=4 * cl, rz=4 if (f % 18 < 9) else -4)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 8. Think_Wonder — Planted feet, curious aquarium contemplation!
    a = new_act("Think_Wonder")
    for f, ph in ((1, 0.0), (35, 0.5), (70, 1.0), (105, 0.5), (140, 0.0)):
        reset_p(); sw = math.sin(ph * math.pi)
        set_rot(arm.pose.bones["chest"], rx=3, rz=-4)
        set_rot(arm.pose.bones["upperarm.L"], rx=-18, ry=10); set_rot(arm.pose.bones["forearm.L"], rx=-36, ry=-12)
        set_rot(arm.pose.bones["upperarm.R"], rx=-56, ry=-20); set_rot(arm.pose.bones["forearm.R"], rx=-88, ry=26)
        set_rot(arm.pose.bones["head"], rx=-4 + 3 * sw, rz=9 + 4 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 9. Wave_Hello — Planted feet, friendly warm wave!
    a = new_act("Wave_Hello")
    for f, ph in ((1, 0.0), (12, 0.25), (24, 0.50), (36, 0.75), (48, 1.0)):
        reset_p(); wv = math.sin(ph * math.pi * 4.0)
        set_rot(arm.pose.bones["chest"], rz=-3 + 2 * wv)
        set_rot(arm.pose.bones["upperarm.L"], rx=-8, ry=-2); set_rot(arm.pose.bones["forearm.L"], rx=-16)
        set_rot(arm.pose.bones["upperarm.R"], rx=-68, ry=-56 + 10 * wv); set_rot(arm.pose.bones["forearm.R"], rx=-38, ry=-14 + 14 * wv)
        set_rot(arm.pose.bones["head"], rx=3, rz=-6 + 4 * wv)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 10. Laugh_Giggle — Planted feet, joyful shoulder shake!
    a = new_act("Laugh_Giggle")
    for f in (1, 10, 19, 28, 37, 46, 55):
        reset_p(); b = 1.0 if ((f // 9) % 2 == 1) else 0.0; sd = 1.0 if (f % 18 < 9) else -1.0
        set_rot(arm.pose.bones["spine"], rx=-3 - 3 * b); set_rot(arm.pose.bones["chest"], rx=-4 - 3 * b)
        set_rot(arm.pose.bones["upperarm.L"], rx=-24, ry=20 + 10 * b); set_rot(arm.pose.bones["forearm.L"], rx=-48 - 10 * b)
        set_rot(arm.pose.bones["upperarm.R"], rx=-24, ry=-20 - 10 * b); set_rot(arm.pose.bones["forearm.R"], rx=-48 - 10 * b)
        set_rot(arm.pose.bones["head"], rx=-8 - 6 * b, rz=5 * sd)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 11. Shock_Gasp — Planted feet, surprised lean-back!
    a = new_act("Shock_Gasp")
    for f, g in ((1, 0.25), (14, 1.0), (38, 0.92), (56, 0.35), (72, 0.25)):
        reset_p()
        set_rot(arm.pose.bones["spine"], rx=-9 * g); set_rot(arm.pose.bones["chest"], rx=-7 * g)
        set_rot(arm.pose.bones["upperarm.L"], rx=-54 * g - 14 * (1 - g), ry=40 * g + 4)
        set_rot(arm.pose.bones["forearm.L"], rx=-60 * g - 16 * (1 - g), ry=-14 * g)
        set_rot(arm.pose.bones["upperarm.R"], rx=-54 * g - 14 * (1 - g), ry=-40 * g - 4)
        set_rot(arm.pose.bones["forearm.R"], rx=-60 * g - 16 * (1 - g), ry=14 * g)
        set_rot(arm.pose.bones["head"], rx=-7 * g, rz=4 * math.sin(f * 0.22))
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 12. Sit_Chat — Lively bench conversation!
    a = new_act("Sit_Chat")
    for f, ph in ((1, 0.0), (24, 0.25), (48, 0.50), (72, 0.75), (96, 1.0)):
        reset_p(); sw = math.sin(ph * math.pi * 2.0); cw = math.cos(ph * math.pi * 2.0)
        set_loc(arm.pose.bones["pelvis"], (0, 0.02, sit_dz))
        set_rot(arm.pose.bones["thigh.L"], rx=-85, rz=-4); set_rot(arm.pose.bones["thigh.R"], rx=-85, rz=4)
        set_rot(arm.pose.bones["shin.L"], rx=82); set_rot(arm.pose.bones["shin.R"], rx=82)
        set_rot(arm.pose.bones["upperarm.L"], rx=-34, ry=8 + 10 * sw); set_rot(arm.pose.bones["forearm.L"], rx=-36 - 14 * sw, ry=-12)
        set_rot(arm.pose.bones["upperarm.R"], rx=-40, ry=-10 - 12 * cw); set_rot(arm.pose.bones["forearm.R"], rx=-40 + 14 * cw, ry=12)
        set_rot(arm.pose.bones["head"], rx=-2 + 5 * sw, rz=11 * cw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 13. Work_Feed — Aquarist holding bucket on left + gentle fish-food tossing with right hand!
    a = new_act("Work_Feed")
    for f, ph in ((1, 0.0), (18, 0.25), (36, 0.50), (54, 0.75), (72, 1.0)):
        reset_p(); sw = math.sin(ph * math.pi * 2.0)
        set_rot(arm.pose.bones["spine"], rx=4 + 2 * sw)
        set_rot(arm.pose.bones["chest"], rx=3, rz=-4 * sw)
        set_rot(arm.pose.bones["upperarm.L"], rx=-18, ry=6); set_rot(arm.pose.bones["forearm.L"], rx=-34)
        set_rot(arm.pose.bones["upperarm.R"], rx=-32 - 22 * sw, ry=-16 - 8 * sw)
        set_rot(arm.pose.bones["forearm.R"], rx=-48 + 20 * sw)
        set_rot(arm.pose.bones["head"], rx=4 + 3 * sw, rz=4 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 14. Work_Explain — Docent holding clipboard on left + warm public-talk right-hand gestures!
    a = new_act("Work_Explain")
    for f, ph in ((1, 0.0), (24, 0.25), (48, 0.50), (72, 0.75), (96, 1.0)):
        reset_p(); sw = math.sin(ph * math.pi * 2.0); cw = math.cos(ph * math.pi * 2.0)
        set_rot(arm.pose.bones["chest"], rz=6 * sw)
        set_rot(arm.pose.bones["upperarm.L"], rx=-26, ry=14); set_rot(arm.pose.bones["forearm.L"], rx=-68, ry=-14)
        set_rot(arm.pose.bones["upperarm.R"], rx=-44 - 10 * sw, ry=-34 - 16 * cw)
        set_rot(arm.pose.bones["forearm.R"], rx=-36 + 14 * sw, ry=-10)
        set_rot(arm.pose.bones["head"], rx=2 + 3 * sw, rz=14 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 15. Work_Repair — Maintenance tech leaning forward & turning wrench rhythmically!
    a = new_act("Work_Repair")
    for f, ph in ((1, 0.0), (14, 0.25), (28, 0.50), (42, 0.75), (56, 1.0)):
        reset_p(); sw = math.sin(ph * math.pi * 2.0)
        set_rot(arm.pose.bones["spine"], rx=10); set_rot(arm.pose.bones["chest"], rx=8, rz=-4 + 3 * sw)
        set_rot(arm.pose.bones["upperarm.L"], rx=-34, ry=12); set_rot(arm.pose.bones["forearm.L"], rx=-52)
        set_rot(arm.pose.bones["upperarm.R"], rx=-48 - 10 * sw, ry=-10)
        set_rot(arm.pose.bones["forearm.R"], rx=-58 + 18 * sw, ry=16 * sw)
        set_rot(arm.pose.bones["head"], rx=-10, rz=4)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    # 16. Work_Clean — Cleaner sweeping floor mop / glass squeegee smoothly side-to-side!
    a = new_act("Work_Clean")
    for f, ph in ((1, 0.0), (18, 0.25), (36, 0.50), (54, 0.75), (72, 1.0)):
        reset_p(); sw = math.sin(ph * math.pi * 2.0)
        set_rot(arm.pose.bones["spine"], rx=6); set_rot(arm.pose.bones["chest"], rx=4, rz=10 * sw)
        set_rot(arm.pose.bones["upperarm.L"], rx=-28, ry=16 + 12 * sw); set_rot(arm.pose.bones["forearm.L"], rx=-42)
        set_rot(arm.pose.bones["upperarm.R"], rx=-34, ry=-12 + 16 * sw); set_rot(arm.pose.bones["forearm.R"], rx=-44 - 8 * sw)
        set_rot(arm.pose.bones["head"], rx=-6, rz=8 * sw)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    bpy.ops.object.mode_set(mode="OBJECT")
    arm.animation_data.action = None
    for t in list(arm.animation_data.nla_tracks): arm.animation_data.nla_tracks.remove(t)
    for act in actions:
        tr = arm.animation_data.nla_tracks.new(); tr.name = act.name
        st = tr.strips.new(act.name, int(act.frame_range[0]), act); st.name = act.name
        if hasattr(st, "action_slot") and len(act.slots) > 0: st.action_slot = act.slots[0]
    export_glb(out_name, with_anims=True)


def main():
    # 1. All 4 Locked Production V6.2 Bodies (2.65 adult + 2.42 child) w/ full 12 grounded actions!
    build_body("long_pants", z_crotch=0.455, torso_h=0.450, out_name="body_long_pants.glb")
    build_body("skirt",      z_crotch=0.455, torso_h=0.450, out_name="body_skirt.glb")
    build_body("long_pants", z_crotch=0.365, torso_h=0.400, out_name="body_child_pants.glb")
    build_body("skirt",      z_crotch=0.365, torso_h=0.400, out_name="body_child_skirt.glb")
    # 2. All V6.2 Modular Heads, Noses, Hair, Beards, Hats, Glasses, UV Shoes & Props!
    build_head_shells()
    build_noses()
    build_hair_back_modules()
    build_hair_front_modules()
    build_beards_3d()
    build_hats()
    build_glasses()
    build_shoes()
    build_props()
    print("V6_2_FULL_PRODUCTION_LIBRARY_DONE")


if __name__ == "__main__":
    main()
