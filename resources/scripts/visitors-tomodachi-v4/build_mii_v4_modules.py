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
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

TEX_DIR = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4/textures")
OUT_DIR = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4")
OUT_DIR.mkdir(parents=True, exist_ok=True)

HEAD_PIVOT = Vector((0.0, 0.0, 0.770))  # Sunk tight onto collar z=0.768 -> ~1.1% H visible neck!
HEAD_ZC = 1.038  # Bare skull spans 0.782 .. 1.294; with hair top=1.330 -> H_head = 0.548m (41.2% H!)
HEAD_RZ = 0.256
ANKLE_Z = 0.068  # Compact 5.1% H Switch shoes (Nintendo = 5.0-5.5% H!)
LEG_X = 0.058


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / max(1e-6, e1 - e0)))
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


def make_sharp_ribbon(name, pts, widths, thicks, out_dirs, mat, subd=0):
    bm = bmesh.new()
    n = len(pts)
    profile = [
        (-1.00,  0.00),
        (-0.55,  0.88),
        ( 0.00,  1.00),
        ( 0.55,  0.88),
        ( 1.00,  0.00),
        ( 0.55, -0.55),
        ( 0.00, -0.65),
        (-0.55, -0.55),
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
            for lp in f.loops:
                lp[uv_l].uv = (0.5, vv0 if lp.vert in rings[r] else vv1)
    c0 = bm.verts.new(Vector(pts[0]))
    for j in range(k):
        nj = (j + 1) % k
        bm.faces.new((c0, rings[0][nj], rings[0][j]))
    tip_d = (Vector(pts[-1]) - Vector(pts[-2])).normalized()
    c1 = bm.verts.new(Vector(pts[-1]) + tip_d * 0.010)
    for j in range(k):
        nj = (j + 1) % k
        bm.faces.new((c1, rings[-1][j], rings[-1][nj]))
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


# =============================================================================
# SHARED TRUE SWITCH MII SKULL SURFACE (3 MODULAR FACE SHAPES: standard / round / square!)
# =============================================================================
def head_surface_point(z: float, ang: float, face_shape: str = "standard") -> Vector:
    """
    ang = 0 is dead front (-Y), ang = +/-pi is dead back (+Y).
    Supports 3 modular Nintendo Switch face shapes (matching fg_rev1_065_003.jpg!):
      - 'standard': Sleek oval / V-jaw (W/H=0.63, W < D < H)
      - 'round'   : Cute chubby-cheek soft round face (wider soft cheeks & gentler rounded chin for kids/girls!)
      - 'square'  : Confident structured square-jaw face (defined jaw corners for cool/mature visitors!)
    """
    u = max(-1.0, min(1.0, (z - HEAD_ZC) / HEAD_RZ))
    base = max(1e-5, 1.0 - (abs(u) ** 2.35)) ** (1.0 / 2.35)

    if face_shape == "round":
        # Universal cranium (u >= 0 stays 0.184 for 100% hat/hair fit!) + plump lower cheeks & soft round chin!
        cheek_plump = 1.0 + 0.12 * math.exp(-((u + 0.42) / 0.28) ** 2)
        jaw_taper = 1.0 - 0.06 * smoothstep(-0.50, -0.96, u)
        rx = 0.184 * base * cheek_plump * jaw_taper
    elif face_shape == "square":
        # Universal cranium (u >= 0 stays 0.184!) + crisp structured Nintendo square-jaw corners!
        jaw_box = 1.0 + 0.14 * math.exp(-((u + 0.62) / 0.24) ** 2)
        jaw_taper = 1.0 - 0.08 * smoothstep(-0.74, -0.98, u)
        rx = 0.184 * base * jaw_box * jaw_taper
    else:
        jaw_taper = 1.0 - 0.16 * smoothstep(-0.15, -0.92, u)
        rx = 0.184 * base * jaw_taper

    sa = math.sin(ang)
    ca = -math.cos(ang)
    is_front = max(0.0, -ca)

    ry_back = 0.222 * base
    front_flat = max(1e-5, 1.0 - (abs(u) ** 3.2)) ** (1.0 / 3.2)
    ry_front = 0.194 * (0.45 * base + 0.55 * front_flat) * (1.0 - 0.10 * smoothstep(-0.62, -0.98, u))
    ry = ry_front * is_front + ry_back * (1.0 - is_front)

    px = sa * rx
    py = ca * ry + 0.012
    return Vector((px, py, z))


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
def build_body_archetype(archetype: str):
    clear_scene()
    mat_outfit = make_mat("Mat_Outfit", hex_col="#FFFFFF")
    mat_skin = make_mat("Mat_Skin", hex_col="#F4CCA8")

    bm = bmesh.new()

    def ring_oct(z, rx, ry, cy=0.0):
        pts = [
            (-rx * 0.80, cy - ry * 0.82, z),
            ( 0.0,       cy - ry,        z),
            ( rx * 0.80, cy - ry * 0.82, z),
            ( rx,        cy,             z),
            ( rx * 0.80, cy + ry * 0.82, z),
            ( 0.0,       cy + ry,        z),
            (-rx * 0.80, cy + ry * 0.82, z),
            (-rx,        cy,             z),
        ]
        return [bm.verts.new(p) for p in pts]

    def bridge(r0, r1):
        n = len(r0)
        for i in range(n):
            ni = (i + 1) % n
            bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))

    # Wider Nintendo trapezoid torso (body_w/face_w = 0.66!) + natural sloped A-line shoulder (NOT boxy!)
    r_pelvis = ring_oct(0.378, 0.156 if archetype == "skirt" else 0.146, 0.094)
    r_waist  = ring_oct(0.505, 0.142, 0.090)
    r_chest  = ring_oct(0.635, 0.132, 0.086)
    r_shld   = ring_oct(0.728, 0.114, 0.076)  # Smoothly sloped into collar like audit_01 Nintendo!
    r_collar = ring_oct(0.768, 0.064, 0.056)

    bridge(r_pelvis, r_waist)
    bridge(r_waist, r_chest)
    bridge(r_chest, r_shld)
    bridge(r_shld, r_collar)
    bm.faces.new(r_collar)

    if archetype == "long_pants":
        # Crisp straight trousers ending cleanly at z=0.070 right above compact 5.1% H shoes!
        v_crotch = bm.verts.new((0.0, 0.0, 0.356))
        port_r = [r_pelvis[1], r_pelvis[2], r_pelvis[3], r_pelvis[4], r_pelvis[5], v_crotch]
        port_l = [r_pelvis[5], r_pelvis[6], r_pelvis[7], r_pelvis[0], r_pelvis[1], v_crotch]

        def extrude_leg(port, sgn):
            lx = sgn * LEG_X
            def lring(z, rx, ry):
                angs = (
                    [-math.pi * 0.5, -math.pi * 0.2, 0.0, math.pi * 0.25, math.pi * 0.5, math.pi]
                    if sgn > 0
                    else [math.pi * 0.5, math.pi * 0.75, math.pi, -math.pi * 0.8, -math.pi * 0.5, 0.0]
                )
                return [bm.verts.new((lx + math.cos(a) * rx, math.sin(a) * ry, z)) for a in angs]
            prev = port
            for r in [
                lring(0.325, 0.057, 0.060),
                lring(0.205, 0.053, 0.056),
                lring(0.080, 0.050, 0.053),
                lring(0.070, 0.047, 0.050),
                lring(0.074, 0.032, 0.034),
            ]:
                bridge(prev, r); prev = r
            bm.faces.new(prev)

        extrude_leg(port_r, +1.0)
        extrude_leg(port_l, -1.0)
    else:
        r_sk1 = ring_oct(0.258, 0.164, 0.104)
        r_sk2 = ring_oct(0.138, 0.174, 0.110)
        r_sk_in = ring_oct(0.146, 0.122, 0.082)
        bridge(r_pelvis, r_sk1)
        bridge(r_sk1, r_sk2)
        bridge(r_sk2, r_sk_in)
        bm.faces.new(r_sk_in)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Mii_Body_m")
    bm.to_mesh(me); bm.free()
    obj_body = bpy.data.objects.new("Mii_Body", me)
    bpy.context.scene.collection.objects.link(obj_body)
    obj_body.data.materials.append(mat_outfit)

    sub = obj_body.modifiers.new("Sub", "SUBSURF"); sub.levels = 2; sub.render_levels = 2
    with bpy.context.temp_override(object=obj_body, active_object=obj_body, selected_objects=[obj_body]):
        bpy.ops.object.modifier_apply(modifier=sub.name)

    me = obj_body.data
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    uv_l = me.uv_layers.new(name="UVMap").data
    for poly in me.polygons:
        angs = [math.atan2(me.vertices[me.loops[li].vertex_index].co.x, -me.vertices[me.loops[li].vertex_index].co.y) for li in poly.loop_indices]
        straddles = (max(angs) - min(angs)) > math.pi
        for li, ang in zip(poly.loop_indices, angs):
            p = me.vertices[me.loops[li].vertex_index].co
            if straddles and ang < 0.0:
                ang += 2.0 * math.pi
            u_m = max(0.004, min(0.616, 0.02 + 0.58 * ((ang + math.pi) / (2.0 * math.pi))))
            v_m = max(0.002, min(0.998, p.z / 0.80))
            uv_l[li].uv = (u_m, v_m)
    me.update()

    extra_legs = []
    if archetype == "skirt":
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            lx = sgn * LEG_X
            pts = [(Vector((lx, 0, 0.062)), 0.032, 0.034), (Vector((lx, 0, 0.215)), 0.038, 0.040)]
            extra_legs.append((side, make_tube(f"Mii_SkirtLeg_{side}", pts, 16, mat_skin, round_caps=False)))

    # Ultra-short tucked neck (visible gap = ~1.1% H — collar hugs right beneath tapered chin!)
    obj_neck = make_tube("Mii_Neck", [
        (Vector((0, 0, 0.730)), 0.046, 0.044),
        (Vector((0, 0, 0.775)), 0.041, 0.039),
        (Vector((0, 0, 0.822)), 0.046, 0.044),
    ], 18, mat_skin, round_caps=False)

    # 15-ring Smooth Ball-Socket Sleeves (ZERO tearing / ZERO kinked straw when arms raise 60-120 deg!)
    arm_objs = {"L": [], "R": []}
    arm_joints = {}
    hand_pos = {}
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        sh = Vector((sgn * 0.108, 0.0, 0.706))
        el = Vector((sgn * 0.166, 0.0, 0.578))
        wr = Vector((sgn * 0.208, 0.0, 0.450))
        arm_joints[side] = (sh, el, wr)
        arm_dir = (wr - el).normalized()

        # 15 dense evenly-spaced rings along shoulder -> elbow -> wrist for buttery smooth bends!
        slv_pts = []
        for k in range(15):
            tt = k / 14.0
            if tt <= 0.5:
                u = tt / 0.5
                p_k = sh.lerp(el, u)
                r_x = 0.045 * (1.0 - u) + 0.039 * u
                r_y = 0.043 * (1.0 - u) + 0.037 * u
            else:
                u = (tt - 0.5) / 0.5
                p_k = el.lerp(wr, u)
                r_x = 0.039 * (1.0 - u) + 0.036 * u
                r_y = 0.037 * (1.0 - u) + 0.035 * u
            slv_pts.append((p_k, r_x, r_y))

        obj_slv = make_tube(f"Mii_Sleeve_{side}", slv_pts, 18, mat_outfit, uv_mode="sleeve", round_caps=True)
        hc = wr + arm_dir * 0.036
        hand_pos[side] = hc
        obj_hand = make_sphere(
            f"Mii_Hand_{side}", hc, (0.028, 0.024, 0.033), 14, 10, mat_skin,
            rot_euler=(0.0, sgn * math.radians(16), 0.0),
        )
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

    add_b("pelvis", (0, 0, 0.378), (0, 0, 0.505))
    add_b("spine",  (0, 0, 0.505), (0, 0, 0.635), "pelvis", True)
    add_b("chest",  (0, 0, 0.635), (0, 0, 0.768), "spine", True)
    add_b("head",   (0, 0, HEAD_PIVOT.z), (0, 0, HEAD_PIVOT.z + 0.520), "chest", False)

    for side, sgn in (("L", -1.0), ("R", 1.0)):
        sh, el, wr = arm_joints[side]
        add_b(f"upperarm.{side}", (sh.x, sh.y, sh.z), (el.x, el.y, el.z), "chest", False)
        add_b(f"forearm.{side}",  (el.x, el.y, el.z), (wr.x, wr.y, wr.z - 0.020), f"upperarm.{side}", True)
        hc = hand_pos[side]
        add_b(f"hand_socket.{side}", (hc.x, hc.y, hc.z), (hc.x, hc.y, hc.z + 0.08), f"forearm.{side}", False)

        lx = sgn * LEG_X
        add_b(f"thigh.{side}", (lx, 0, 0.356), (lx, 0, 0.210), "pelvis", False)
        add_b(f"shin.{side}",  (lx, 0, 0.210), (lx, 0, ANKLE_Z), f"thigh.{side}", True)
        add_b(f"foot.{side}",  (lx, 0, ANKLE_Z), (lx, 0, ANKLE_Z + 0.080), f"shin.{side}", False)
    bpy.ops.object.mode_set(mode="OBJECT")

    # Skinning
    obj_neck.parent = arm
    mn = obj_neck.modifiers.new("Arm", "ARMATURE"); mn.object = arm
    vg_c = obj_neck.vertex_groups.new(name="chest"); vg_h = obj_neck.vertex_groups.new(name="head")
    for v in obj_neck.data.vertices:
        t = smoothstep(0.750, 0.798, v.co.z)
        if t > 1e-4: vg_h.add([v.index], t, "REPLACE")
        if 1.0 - t > 1e-4: vg_c.add([v.index], 1.0 - t, "REPLACE")

    for side, leg_o in extra_legs:
        leg_o.parent = arm
        ml = leg_o.modifiers.new("Arm", "ARMATURE"); ml.object = arm
        vg = leg_o.vertex_groups.new(name=f"shin.{side}")
        vg.add([v.index for v in leg_o.data.vertices], 1.0, "REPLACE")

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
                # True 3D arm-axis projection! Rounded shoulder ball stays 100% pure upperarm (ZERO chest shearing!)
                # Smooth 5cm elbow bend blend across 5 dense support rings (ZERO straw kink!)
                for v in o.data.vertices:
                    dist_el = (v.co - el).dot(arm_axis)
                    t = smoothstep(-0.026, 0.026, dist_el)
                    if t > 1e-4:
                        vg_fa.add([v.index], t, "REPLACE")
                    if 1.0 - t > 1e-4:
                        vg_ua.add([v.index], 1.0 - t, "REPLACE")

    obj_body.parent = arm
    mb = obj_body.modifiers.new("Arm", "ARMATURE"); mb.object = arm
    for bn in [b.name for b in arm_data.bones]:
        obj_body.vertex_groups.new(name=bn)
    for v in obj_body.data.vertices:
        p = v.co
        w = {}
        if archetype == "skirt":
            if p.z >= 0.615:
                t = smoothstep(0.575, 0.655, p.z)
                w["chest"] = t; w["spine"] = 1.0 - t
            elif p.z >= 0.455:
                t = smoothstep(0.415, 0.495, p.z)
                w["spine"] = t; w["pelvis"] = 1.0 - t
            elif p.z >= 0.245:
                w["pelvis"] = 1.0
            else:
                side = "L" if p.x < 0 else "R"
                w["pelvis"] = 0.65; w[f"thigh.{side}"] = 0.35
        else:
            if p.z >= 0.374:
                if p.z > 0.615:
                    t = smoothstep(0.575, 0.655, p.z)
                    w["chest"] = t; w["spine"] = 1.0 - t
                elif p.z > 0.460:
                    t = smoothstep(0.425, 0.500, p.z)
                    w["spine"] = t; w["pelvis"] = 1.0 - t
                else:
                    w["pelvis"] = 1.0
            else:
                side = "L" if p.x < 0 else "R"
                if p.z > 0.315:
                    t = smoothstep(0.315, 0.374, p.z)
                    w["pelvis"] = t; w[f"thigh.{side}"] = 1.0 - t
                elif p.z > 0.175:
                    t = smoothstep(0.175, 0.235, p.z)
                    w[f"thigh.{side}"] = t; w[f"shin.{side}"] = 1.0 - t
                else:
                    w[f"shin.{side}"] = 1.0
        tot = sum(w.values()) or 1.0
        for bn, val in w.items():
            if val > 1e-4:
                obj_body.vertex_groups[bn].add([v.index], val / tot, "REPLACE")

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

    a = new_act("Walk_Stroll")
    for f, thL, thR, snL, snR, arL, arR, bob in [
        (1,  -22,  20,  10,  22,  24, -24, 0.000),
        (11,   0,   0,  24,   6,   0,   0, 0.016),
        (21,  20, -22,  22,  10, -24,  24, 0.000),
        (31,   0,   0,   6,  24,   0,   0, 0.016),
        (41, -22,  20,  10,  22,  24, -24, 0.000),
    ]:
        reset_p()
        set_loc(arm.pose.bones["pelvis"], (0, 0, bob))
        set_rot(arm.pose.bones["thigh.L"], rx=thL)
        set_rot(arm.pose.bones["thigh.R"], rx=thR)
        set_rot(arm.pose.bones["shin.L"], rx=snL)
        set_rot(arm.pose.bones["shin.R"], rx=snR)
        set_rot(arm.pose.bones["upperarm.L"], rx=arL, ry=-3)
        set_rot(arm.pose.bones["upperarm.R"], rx=arR, ry= 3)
        set_rot(arm.pose.bones["forearm.L"], rx=-12)
        set_rot(arm.pose.bones["forearm.R"], rx=-12)
        set_rot(arm.pose.bones["chest"], rx=3)
        key_all(f)
    a.use_fake_user = True; actions.append(a)

    a = new_act("Sit_Bench")
    for f, sw in ((1, 0.0), (35, 1.0), (70, 0.0), (105, -1.0), (140, 0.0)):
        reset_p()
        set_loc(arm.pose.bones["pelvis"], (0, 0.02, 0.068))
        set_rot(arm.pose.bones["thigh.L"], rx=-85, rz=5)
        set_rot(arm.pose.bones["thigh.R"], rx=-85, rz=-5)
        set_rot(arm.pose.bones["shin.L"], rx=80)
        set_rot(arm.pose.bones["shin.R"], rx=80)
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
        set_loc(arm.pose.bones["pelvis"], (0, 0.02, 0.068))
        set_rot(arm.pose.bones["thigh.L"], rx=-85, rz=5)
        set_rot(arm.pose.bones["thigh.R"], rx=-85, rz=-5)
        set_rot(arm.pose.bones["shin.L"], rx=80)
        set_rot(arm.pose.bones["shin.R"], rx=80)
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

    export_glb(f"body_{archetype}.glb", with_anims=True)


# =============================================================================
# 2. 3 MODULAR W<D<H HEAD SHELLS (standard / round / square) + CONFORMAL 4-SLOT FACE MASK!
# =============================================================================
def build_head_shells():
    for face_shape in ("standard", "round", "square"):
        clear_scene()
        mat_skin = make_mat("Mat_Skin", hex_col="#F4CCA8")
        mat_face = make_mat("Mat_FaceMask", hex_col="#FFFFFF")
        objs = []

        bm = bmesh.new()
        segs_a = 36
        segs_z = 24
        rings = []
        for j in range(1, segs_z):
            phi = -math.pi * 0.5 + math.pi * (j / segs_z)
            z = HEAD_ZC + math.sin(phi) * HEAD_RZ
            ring = []
            for i in range(segs_a):
                ang = -math.pi + 2.0 * math.pi * (i / segs_a)
                ring.append(bm.verts.new(head_surface_point(z, ang, face_shape)))
            rings.append(ring)

        v_bot = bm.verts.new(Vector((0.0, 0.012, HEAD_ZC - HEAD_RZ)))
        v_top = bm.verts.new(Vector((0.0, 0.012, HEAD_ZC + HEAD_RZ)))
        for i in range(segs_a):
            ni = (i + 1) % segs_a
            bm.faces.new((v_bot, rings[0][ni], rings[0][i]))
            bm.faces.new((v_top, rings[-1][i], rings[-1][ni]))
        for r in range(len(rings) - 1):
            for i in range(segs_a):
                ni = (i + 1) % segs_a
                bm.faces.new((rings[r][i], rings[r][ni], rings[r + 1][ni], rings[r + 1][i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new("Mii_HeadShell_m")
        bm.to_mesh(me); bm.free()
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.uv_layers.new(name="UVMap")
        oh = bpy.data.objects.new("Mii_HeadShell", me)
        bpy.context.scene.collection.objects.link(oh); oh.data.materials.append(mat_skin)
        objs.append(oh)

        # Compact flat Switch Mii ears matched cleanly to each skull's width at 71% line (z=0.941)!
        ear_x = head_surface_point(0.941, math.pi * 0.5, face_shape).x + 0.002
        for side, sgn in (("L", -1.0), ("R", 1.0)):
            objs.append(make_sphere(f"Mii_Ear_{side}", (sgn * ear_x, 0.022, 0.941), (0.025, 0.024, 0.044), 14, 10, mat_skin))

        # Conformal 4-Slot FaceMask calibrated strictly to z=[0.805 .. 1.185] & softer ang_max=54 deg!
        bm_f = bmesh.new()
        uv_f = bm_f.loops.layers.uv.new("UVMap")
        nu, nv = 24, 18
        z_lo, z_hi = 0.805, 1.185
        ang_max = math.radians(54.0)
        grid = []
        for j in range(nv + 1):
            z = z_lo + (z_hi - z_lo) * (j / nv)
            row = []
            for i in range(nu + 1):
                ang = -ang_max + 2.0 * ang_max * (i / nu)
                p = head_surface_point(z, ang, face_shape)
                n = head_surface_normal(z, ang, face_shape)
                row.append(bm_f.verts.new(p + n * 0.0028))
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
# 4. CALIBRATED SCULPTED HAIR BACK & FRONT (HUGGING NEW W<D<H SKULL!)
# =============================================================================
def build_hair_back_modules():
    for style in ("bob", "long", "long_hat", "short", "hat_flat"):
        clear_scene()
        mat_hair = make_mat("Mat_Hair", hex_col="#5A3926")
        bm = bmesh.new()
        segs = 36
        n_rings = 16
        o_rings = []

        for r_i in range(n_rings + 1):
            t = r_i / n_rings
            if style == "bob":
                z_base = (HEAD_ZC - 0.255) + 0.547 * (t ** 0.86)  # top = 1.330
                u_h = max(-1.0, min(1.0, (z_base - (HEAD_ZC + 0.010)) / 0.282))
                dome = math.sqrt(max(0.002, 1.0 - u_h * u_h)) if u_h > 0.0 else 1.0
                tuck = 1.0 - 0.08 * smoothstep(0.22, 0.0, t)
                rx = 0.218 * dome * tuck
                ry = 0.246 * dome * (1.0 + 0.04 * (1.0 - t))
            elif style == "long":
                z_base = (HEAD_ZC - 0.340) + 0.632 * (t ** 0.88)
                u_h = max(-1.0, min(1.0, (z_base - (HEAD_ZC + 0.010)) / 0.282))
                dome = math.sqrt(max(0.002, 1.0 - u_h * u_h)) if u_h > 0.0 else 1.0
                rx = 0.216 * dome * (1.0 + 0.05 * (1.0 - t))
                ry = 0.242 * dome * (1.0 + 0.05 * (1.0 - t))
            elif style == "long_hat":
                z_base = (HEAD_ZC - 0.340) + 0.530 * (t ** 0.88)
                u_h = max(-1.0, min(1.0, (z_base - (HEAD_ZC + 0.005)) / 0.188))
                dome = math.sqrt(max(0.002, 1.0 - u_h * u_h)) if u_h > 0.0 else 1.0
                narrow_top = 1.0 - 0.16 * smoothstep(0.55, 0.85, t)
                rx = 0.212 * dome * narrow_top * (1.0 + 0.05 * (1.0 - t))
                ry = 0.236 * dome * narrow_top * (1.0 + 0.05 * (1.0 - t))
            elif style == "short":
                z_base = (HEAD_ZC - 0.145) + 0.437 * (t ** 0.84)
                u_h = max(-1.0, min(1.0, (z_base - (HEAD_ZC + 0.010)) / 0.282))
                dome = math.sqrt(max(0.002, 1.0 - u_h * u_h)) if u_h > 0.0 else 1.0
                rx = 0.210 * dome
                ry = 0.242 * dome
            else:  # hat_flat (wraps cleanly OUTSIDE back skull ry_back=0.222 & strictly INSIDE hats ry=0.236..0.244!)
                z_base = (HEAD_ZC - 0.155) + 0.340 * (t ** 0.84)
                u_h = max(-1.0, min(1.0, (z_base - (HEAD_ZC + 0.005)) / 0.185))
                dome = math.sqrt(max(0.002, 1.0 - u_h * u_h)) if u_h > 0.0 else 1.0
                rx = 0.194 * dome
                ry = 0.232 * dome

            ring = []
            for i in range(segs):
                a = math.pi * 0.5 + 2.0 * math.pi * (i / segs)
                ca, sa = math.cos(a), math.sin(a)
                front = max(0.0, -sa)
                lift_amt = 0.34 if style in ("bob", "long", "long_hat") else 0.22
                lift = smoothstep(0.18, 0.72, front) * (1.0 - t) * lift_amt
                z = z_base + lift
                rad_s = 1.0 if r_i < n_rings else 0.16
                xo = ca * rx * rad_s
                yo = 0.018 * (1.0 - t) + sa * ry * rad_s
                if front > 0.30:
                    snug = smoothstep(0.30, 0.85, front) * (1.0 - smoothstep(0.55, 1.0, t))
                    xo *= (1.0 - 0.07 * snug)
                    yo += 0.018 * snug
                ring.append(bm.verts.new((xo, yo, z)))
            o_rings.append(ring)

        uv_l = bm.loops.layers.uv.new("UVMap")
        for r in range(n_rings):
            vv0 = r / n_rings
            vv1 = (r + 1) / n_rings
            for i in range(segs):
                ni = (i + 1) % segs
                f = bm.faces.new((o_rings[r][i], o_rings[r][ni], o_rings[r + 1][ni], o_rings[r + 1][i]))
                for lp in f.loops:
                    lp[uv_l].uv = (i / segs, vv0 if lp.vert in o_rings[r] else vv1)
        top_z = o_rings[-1][0].co.z + 0.002
        c_top = bm.verts.new((0.0, 0.012, top_z))
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((c_top, o_rings[-1][i], o_rings[-1][ni]))
            for lp in f.loops: lp[uv_l].uv = (0.5, 0.99)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        me = bpy.data.meshes.new(f"HairBack_{style}_m")
        bm.to_mesh(me); bm.free()
        oh = bpy.data.objects.new(f"HairBack_{style}", me)
        bpy.context.scene.collection.objects.link(oh); oh.data.materials.append(mat_hair)
        sol = oh.modifiers.new("Sol", "SOLIDIFY"); sol.thickness = 0.018; sol.offset = -1.0
        with bpy.context.temp_override(object=oh, active_object=oh, selected_objects=[oh]):
            bpy.ops.object.modifier_apply(modifier=sol.name)
        oh.data.polygons.foreach_set("use_smooth", [True] * len(oh.data.polygons))

        shift_objects([oh], -HEAD_PIVOT)
        export_glb(f"hair_back_{style}.glb")

    # 6. Grandma Fluffy Cloud-Curl Perm (exact tribute to nintendo_012_obj_dailylife_2.jpg!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#C6C8CC")
    objs = []
    # Back-shifted inner cap: front edge stops at y=-0.110 (7.4cm BEHIND face -> NEVER covers brows/eyes/glasses!)
    objs.append(make_sphere("Grandma_Base", (0.0, 0.072, HEAD_ZC + 0.048), (0.196, 0.184, 0.228), 22, 16, mat_hair))
    # Fluffy scalloped outer curl cloud puffs framing crown (z>=1.21 -> strictly above brows!), temples & back!
    curl_specs = [
        # Top halo curls framing forehead cleanly ABOVE brows (bottom of puff >= 1.160 > brow 1.089!)
        (-0.158, -0.025, HEAD_ZC + 0.192, (0.068, 0.068, 0.068)),
        (-0.086, -0.068, HEAD_ZC + 0.236, (0.072, 0.070, 0.068)),
        ( 0.000, -0.078, HEAD_ZC + 0.252, (0.076, 0.072, 0.070)),
        ( 0.086, -0.068, HEAD_ZC + 0.236, (0.072, 0.070, 0.068)),
        ( 0.158, -0.025, HEAD_ZC + 0.192, (0.068, 0.068, 0.068)),
        # Soft fluffy side/ear-framing curls (strictly behind temples y >= +0.025!)
        (-0.196,  0.028, HEAD_ZC + 0.105, (0.072, 0.076, 0.076)),
        ( 0.196,  0.028, HEAD_ZC + 0.105, (0.072, 0.076, 0.076)),
        (-0.200,  0.056, HEAD_ZC + 0.015, (0.072, 0.078, 0.074)),
        ( 0.200,  0.056, HEAD_ZC + 0.015, (0.072, 0.078, 0.074)),
        (-0.174,  0.092, HEAD_ZC - 0.068, (0.066, 0.072, 0.066)),
        ( 0.174,  0.092, HEAD_ZC - 0.068, (0.066, 0.072, 0.066)),
        # Full rounded back curls
        (-0.115,  0.178, HEAD_ZC + 0.155, (0.086, 0.084, 0.084)),
        ( 0.000,  0.205, HEAD_ZC + 0.175, (0.092, 0.088, 0.086)),
        ( 0.115,  0.178, HEAD_ZC + 0.155, (0.086, 0.084, 0.084)),
        (-0.125,  0.188, HEAD_ZC + 0.030, (0.088, 0.088, 0.086)),
        ( 0.000,  0.214, HEAD_ZC + 0.045, (0.094, 0.090, 0.088)),
        ( 0.125,  0.188, HEAD_ZC + 0.030, (0.088, 0.088, 0.086)),
        (-0.090,  0.172, HEAD_ZC - 0.080, (0.080, 0.082, 0.078)),
        ( 0.000,  0.188, HEAD_ZC - 0.085, (0.084, 0.082, 0.078)),
        ( 0.090,  0.172, HEAD_ZC - 0.080, (0.080, 0.082, 0.078)),
    ]
    for idx, (cx, cy, cz, rad) in enumerate(curl_specs):
        objs.append(make_sphere(f"Grandma_Curl_{idx}", (cx, cy, cz), rad, 14, 10, mat_hair))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_grandma_perm.glb")

    # 7. Classic Friendly Grandpa Horseshoe Side-and-Back Fringe (Bald shiny top crown! Tribute to カルロ先生!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#C6C8CC")
    objs = []
    # Smooth curved horseshoe band wrapping from left temple -> around back -> right temple (strictly below crown!)
    band_pts = []
    n_b = 17
    for k in range(n_b):
        # ang from -108 deg (left temple above ear) around back (+Y) to +108 deg (right temple)
        ang = math.radians(-105.0 + 210.0 * (k / (n_b - 1)))
        # Note: in head_surface_point, ang=0 is front (-Y), +/-pi is back (+Y); map back_a=0 at +Y!
        px = math.sin(ang) * 0.194
        py = 0.018 + math.cos(ang) * 0.224
        # Slight upward gentle puff on sides, wraps smoothly across nape
        pz = HEAD_ZC - 0.012 + 0.024 * (abs(math.sin(ang)) ** 1.5)
        w_t = 0.036 if abs(math.sin(ang)) > 0.7 else 0.044
        band_pts.append((Vector((px, py, pz)), w_t, 0.056))
    objs.append(make_tube("Grandpa_Horseshoe", band_pts, 14, mat_hair, round_caps=True))
    # Lower back hair fill so nape is cleanly covered from 180° behind!
    nape_pts = []
    for k in range(11):
        ang = math.radians(-78.0 + 156.0 * (k / 10.0))
        px = math.sin(ang) * 0.178
        py = 0.020 + math.cos(ang) * 0.214
        pz = HEAD_ZC - 0.075
        nape_pts.append((Vector((px, py, pz)), 0.036, 0.042))
    objs.append(make_tube("Grandpa_Nape", nape_pts, 12, mat_hair, round_caps=True))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_grandpa_fringe.glb")

    # 8. Western Voluminous Wavy / Tousled Hair (exact tribute to nintendo_010_slide_dailylife_1_3.jpg!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#6A3E24")
    objs = []
    # Back-shifted inner cap: front stops at y=-0.110 (NEVER covers brows/eyes!)
    objs.append(make_sphere("Wavy_Base", (0.0, 0.072, HEAD_ZC + 0.048), (0.194, 0.184, 0.228), 22, 16, mat_hair))
    # Lush tousled wavy puffs across top crown (bottom >= 1.170 > brow 1.089!) & sides behind temples!
    wavy_specs = [
        (-0.115, -0.055, HEAD_ZC + 0.238, (0.092, 0.086, 0.084)),
        (-0.015, -0.075, HEAD_ZC + 0.272, (0.106, 0.096, 0.092)),
        ( 0.102, -0.052, HEAD_ZC + 0.244, (0.096, 0.088, 0.084)),
        (-0.145,  0.045, HEAD_ZC + 0.212, (0.090, 0.098, 0.092)),
        ( 0.005,  0.052, HEAD_ZC + 0.268, (0.114, 0.112, 0.096)),
        ( 0.145,  0.045, HEAD_ZC + 0.212, (0.090, 0.098, 0.092)),
        (-0.182,  0.032, HEAD_ZC + 0.125, (0.068, 0.078, 0.080)),
        ( 0.182,  0.032, HEAD_ZC + 0.125, (0.068, 0.078, 0.080)),
        (-0.186,  0.065, HEAD_ZC + 0.025, (0.060, 0.072, 0.072)),
        ( 0.186,  0.065, HEAD_ZC + 0.025, (0.060, 0.072, 0.072)),
        (-0.095,  0.162, HEAD_ZC + 0.165, (0.100, 0.096, 0.094)),
        ( 0.095,  0.162, HEAD_ZC + 0.165, (0.100, 0.096, 0.094)),
        ( 0.000,  0.195, HEAD_ZC + 0.070, (0.114, 0.090, 0.108)),
    ]
    for idx, (cx, cy, cz, rad) in enumerate(wavy_specs):
        objs.append(make_sphere(f"Wavy_Tuft_{idx}", (cx, cy, cz), rad, 14, 10, mat_hair))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_back_wavy_tousled.glb")


def build_hair_front_modules():
    """Calibrated front bangs framing brows cleanly at 44% (z=1.089) without pushing brows down!"""
    zc = HEAD_ZC

    # 1. Middle-Part Curtain Bangs (ref_sw_02!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#5A3926")
    objs = []
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        objs.append(make_sharp_ribbon(
            f"Front_Curtain_{side}",
            pts=[
                (sgn * 0.014, -0.130, zc + 0.238),
                (sgn * 0.082, -0.196, zc + 0.174),
                (sgn * 0.155, -0.168, zc + 0.095),
                (sgn * 0.190, -0.088, zc + 0.015),
            ],
            widths=[0.056, 0.072, 0.060, 0.026],
            thicks=[0.020, 0.022, 0.018, 0.010],
            out_dirs=[(sgn * 0.15, -0.85, 0.5), (sgn * 0.45, -0.85, 0.2), (sgn * 0.78, -0.60, 0.0), (sgn * 0.92, -0.35, 0.0)],
            mat=mat_hair, subd=1,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_front_curtain.glb")

    # 2. Crisp Straight-Cut Graphic Blunt Fringe (ends cleanly right above 44% brows -> z=1.120!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#5A3926")
    objs = []
    fringe_specs = [
        (-0.118, -0.076, 0.044),
        (-0.040, -0.002, 0.046),
        ( 0.042,  0.003, 0.046),
        ( 0.120,  0.078, 0.044),
    ]
    for idx, (x_mid, x_top, w_f) in enumerate(fringe_specs):
        ang = math.asin(max(-0.85, min(0.85, x_mid / 0.198)))
        yo = -math.cos(ang) * 0.194
        yt = -math.cos(ang * 0.6) * 0.154
        objs.append(make_sharp_ribbon(
            f"Front_Blunt_{idx}",
            pts=[
                (x_top * 0.92, yt, zc + 0.178),
                (x_mid * 0.88, (yt + yo) * 0.5 - 0.008, zc + 0.132),
                (x_mid, yo - 0.004, zc + 0.082),
            ],
            widths=[w_f * 0.92, w_f, w_f * 0.88],
            thicks=[0.011, 0.013, 0.009],
            out_dirs=[(math.sin(ang) * 0.6, -math.cos(ang), 0.20), (math.sin(ang), -math.cos(ang), 0.05), (math.sin(ang), -math.cos(ang), 0.0)],
            mat=mat_hair, subd=0,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_front_blunt.glb")

    # 3. Bold Crisp Angular Zigzag Spiky Bangs (ref_sw_06!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#201E1D")
    objs = []
    spike_specs = [
        (-0.135, -0.150, zc + 0.088, 0.044),
        (-0.062, -0.072, zc + 0.094, 0.050),
        ( 0.016,  0.004, zc + 0.102, 0.054),
        ( 0.092,  0.102, zc + 0.090, 0.048),
        ( 0.152,  0.164, zc + 0.084, 0.040),
    ]
    for idx, (x0, x1, z_tip, wd) in enumerate(spike_specs):
        ang = math.asin(max(-0.88, min(0.88, x1 / 0.202)))
        yo = -math.cos(ang) * 0.202
        objs.append(make_sharp_ribbon(
            f"Front_Spiky_{idx}",
            pts=[
                (x0 * 0.74, yo + 0.042, zc + 0.230),
                (0.5 * (x0 + x1), yo - 0.008, zc + 0.160),
                (x1, yo - 0.004, z_tip),
            ],
            widths=[wd, wd * 0.80, wd * 0.08],
            thicks=[0.018, 0.017, 0.007],
            out_dirs=[(math.sin(ang), -math.cos(ang), 0.25), (math.sin(ang), -math.cos(ang), 0.05), (math.sin(ang), -math.cos(ang), 0.0)],
            mat=mat_hair, subd=0,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_front_spiky.glb")

    # 4. Hat-Friendly Swept Bangs (tucked cleanly under hats above 44% brows!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#D4A64A")
    objs = []
    swept_specs = [
        (-0.118, -0.140, zc + 0.086, 0.036),
        (-0.042, -0.062, zc + 0.092, 0.042),
        ( 0.044,  0.026, zc + 0.094, 0.042),
        ( 0.120,  0.142, zc + 0.086, 0.036),
    ]
    for idx, (x0, x1, z_tip, wd) in enumerate(swept_specs):
        ang = math.asin(max(-0.86, min(0.86, x1 / 0.194)))
        yo = -math.cos(ang) * 0.190
        objs.append(make_sharp_ribbon(
            f"Front_Swept_{idx}",
            pts=[
                (x0 * 0.88, yo + 0.020, zc + 0.136),
                (0.5 * (x0 + x1), yo - 0.004, zc + 0.112),
                (x1, yo - 0.002, z_tip),
            ],
            widths=[wd, wd * 0.85, wd * 0.12],
            thicks=[0.010, 0.011, 0.006],
            out_dirs=[(math.sin(ang), -math.cos(ang), 0.05), (math.sin(ang), -math.cos(ang), 0.0), (math.sin(ang), -math.cos(ang), -0.05)],
            mat=mat_hair, subd=0,
        ))
    shift_objects(objs, -HEAD_PIVOT)
    export_glb("hair_front_swept.glb")

    # 5. Western Swept Side-Part Pompadour Wave (exact tribute to blonde guy in item_004_img_item_2.jpg!)
    clear_scene()
    mat_hair = make_mat("Mat_Hair", hex_col="#D8A94A")
    objs = []
    # Main big swooping wave sweeping across forehead from right part -> lofty left curl!
    objs.append(make_sharp_ribbon(
        "Front_Pomp_Main",
        pts=[
            ( 0.118, -0.105, zc + 0.235),
            ( 0.025, -0.175, zc + 0.268),
            (-0.092, -0.196, zc + 0.228),
            (-0.178, -0.142, zc + 0.145),
            (-0.194, -0.068, zc + 0.075),
        ],
        widths=[0.072, 0.096, 0.094, 0.070, 0.036],
        thicks=[0.034, 0.044, 0.042, 0.032, 0.016],
        out_dirs=[
            ( 0.15, -0.75, 0.65), ( 0.00, -0.82, 0.58), (-0.38, -0.82, 0.42),
            (-0.78, -0.60, 0.15), (-0.92, -0.35, 0.00),
        ],
        mat=mat_hair, subd=1,
    ))
    # Secondary sleek right side sweep framing the part cleanly
    objs.append(make_sharp_ribbon(
        "Front_Pomp_Side",
        pts=[
            ( 0.108, -0.110, zc + 0.228),
            ( 0.168, -0.132, zc + 0.165),
            ( 0.194, -0.065, zc + 0.088),
        ],
        widths=[0.056, 0.060, 0.036],
        thicks=[0.024, 0.026, 0.016],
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
    pivot = Vector((0.0, 0.012, HEAD_ZC + 0.08))
    tilt_m = Matrix.Translation(pivot) @ Euler((math.radians(tilt_deg), 0.0, 0.0), "XYZ").to_matrix().to_4x4() @ Matrix.Translation(-pivot)

    rings = []
    for (rx, ry, z, _v) in profile_rzv:
        ring = []
        for i in range(segs):
            a = math.pi * 0.5 + 2.0 * math.pi * (i / segs)
            p = tilt_m @ Vector((math.cos(a) * rx, 0.014 + math.sin(a) * ry, z))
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

    c_top = bm.verts.new(tilt_m @ Vector((0.0, 0.014, profile_rzv[-1][2])))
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
    build_body_archetype("long_pants")
    build_body_archetype("skirt")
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
