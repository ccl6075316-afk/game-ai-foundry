#!/usr/bin/env python3
"""
V6.2 Public Aquarium Staff 3D Hat, Handheld Props & UV Staff Shoes Builder
Strictly matches our approved V6.2 Nintendo Switch chassis & staff concept design:
  - hat_cap_staff.glb     — Navy peaked baseball work cap (for Maintenance / Aquarist)
  - shoe_staff_boot.glb   — UV-mapped low-profile waterproof deck/work shoe
  - shoe_staff_sneaker.glb— UV-mapped low-profile non-slip service sneaker
  - prop_feed_bucket.glb  — Light-blue tapered feeding bucket + handle + feed pellets + silver scoop
  - prop_clipboard.glb    — Warm wooden aquarium clipboard + crisp chart sheet + metallic clip
  - prop_wrench.glb       — Sculpted compact silver mechanic wrench (open jaw + box end)
  - prop_squeegee.glb     — Turquoise-and-silver long-handled glass squeegee / mop
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bmesh
import bpy
from mathutils import Euler, Vector

from build_v6_prod_library import (
    HEAD_CY, clear_scene, make_mat, make_tube, make_sphere, export_glb, _build_textured_shoe,
)


def build_staff_cap():
    """Crisp Switch peaked navy work cap (fits V6.2 upright head cleanly!)."""
    clear_scene()
    mat_cap = make_mat("Mat_Hat", "#2F486E")
    mat_brim = make_mat("Mat_HatBand", "#223552")
    mat_btn = make_mat("Mat_HatPatch", "#DCE6F2")

    # Smooth rounded dome crown sitting snugly from z=0.335..0.542
    bm = bmesh.new(); segs = 40
    dome_rings = [
        (0.335, 0.214, 0.224),
        (0.382, 0.218, 0.228),
        (0.440, 0.205, 0.215),
        (0.494, 0.172, 0.180),
        (0.530, 0.108, 0.114),
        (0.544, 0.036, 0.038),
    ]
    rings = [[bm.verts.new((math.sin(-math.pi + 2 * math.pi * i / segs) * rx,
                            -math.cos(-math.pi + 2 * math.pi * i / segs) * ry + HEAD_CY, z)) for i in range(segs)]
             for z, rx, ry in dome_rings]
    for r in range(len(rings) - 1):
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((rings[r][i], rings[r][ni], rings[r + 1][ni], rings[r + 1][i]))
    ct = bm.verts.new((0.0, HEAD_CY, 0.548))
    for i in range(segs): bm.faces.new((ct, rings[-1][i], rings[-1][(i + 1) % segs]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("StaffCap_Dome_m"); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.uv_layers.new(name="UVMap")
    oc = bpy.data.objects.new("StaffCap_Dome", me); bpy.context.scene.collection.objects.link(oc); oc.data.materials.append(mat_cap)
    sol = oc.modifiers.new("Sol", "SOLIDIFY"); sol.thickness = 0.010; sol.offset = 1.0
    with bpy.context.temp_override(object=oc, active_object=oc, selected_objects=[oc]):
        bpy.ops.object.modifier_apply(modifier=sol.name)

    # Curved front peak / visor (-Y forward, sweeping gently down!)
    bm_v = bmesh.new()
    nu, nv = 18, 6
    v_grid = []
    for j in range(nv + 1):
        tv = j / nv  # 0 = cap edge, 1 = front visor tip
        row = []
        for i in range(nu + 1):
            u = -1.0 + 2.0 * (i / nu)
            ang = u * math.radians(62.0)
            r_in = 0.214
            ext = (0.145 * math.cos(u * math.pi * 0.48)) * tv
            r = r_in + ext
            z = 0.348 - 0.022 * tv + 0.014 * (1.0 - u * u) * tv
            row.append(bm_v.verts.new((math.sin(ang) * r, -math.cos(ang) * (r + 0.008) + HEAD_CY, z)))
        v_grid.append(row)
    for j in range(nv):
        for i in range(nu):
            bm_v.faces.new((v_grid[j][i], v_grid[j][i + 1], v_grid[j + 1][i + 1], v_grid[j + 1][i]))
    bmesh.ops.recalc_face_normals(bm_v, faces=bm_v.faces)
    me_v = bpy.data.meshes.new("StaffCap_Visor_m"); bm_v.to_mesh(me_v); bm_v.free()
    me_v.polygons.foreach_set("use_smooth", [True] * len(me_v.polygons)); me_v.uv_layers.new(name="UVMap")
    ov = bpy.data.objects.new("StaffCap_Visor", me_v); bpy.context.scene.collection.objects.link(ov); ov.data.materials.append(mat_brim)
    sol_v = ov.modifiers.new("Sol", "SOLIDIFY"); sol_v.thickness = 0.012; sol_v.offset = -0.5
    with bpy.context.temp_override(object=ov, active_object=ov, selected_objects=[ov]):
        bpy.ops.object.modifier_apply(modifier=sol_v.name)

    # Top crown button + subtle front whale emblem badge
    make_sphere("StaffCap_Btn", (0.0, HEAD_CY, 0.556), (0.018, 0.018, 0.010), 12, 8, mat_btn)
    export_glb("hat_cap_staff.glb")


def build_staff_shoes():
    clear_scene(); m = make_mat("Mat_ShoeTex", "#FFFFFF")
    _build_textured_shoe("Shoe_StaffBoot", -0.060, -0.047, -0.005, 0.054, 0.057, -0.114, m, front_slope=0.58, flat_box=2.95)
    export_glb("shoe_staff_boot.glb")

    clear_scene(); m = make_mat("Mat_ShoeTex", "#FFFFFF")
    _build_textured_shoe("Shoe_StaffSneaker", -0.060, -0.047, -0.006, 0.053, 0.057, -0.115, m, front_slope=0.65, flat_box=2.90)
    export_glb("shoe_staff_sneaker.glb")


def build_staff_props():
    """All 4 handheld staff props positioned cleanly relative to hand_socket.R (0,0,0)!"""
    # 1. AQUARIST FEEDING BUCKET + WIRE HANDLE + FEED PELLETS + SILVER SCOOP
    clear_scene()
    mat_bkt = make_mat("Mat_Bucket", "#5CA9D6")
    mat_rim = make_mat("Mat_BucketRim", "#3D7FA8")
    mat_feed = make_mat("Mat_Feed", "#D4B882")
    mat_met = make_mat("Mat_Metal", "#C8D0D8")
    # Tapered bucket hanging naturally below hand_socket.R (z=-0.26..-0.09)
    bm = bmesh.new(); segs = 22
    b_rings = [(-0.265, 0.066), (-0.258, 0.068), (-0.112, 0.088), (-0.098, 0.094), (-0.092, 0.092), (-0.108, 0.082)]
    rs = [[bm.verts.new((0.025 + math.cos(2 * math.pi * i / segs) * r, math.sin(2 * math.pi * i / segs) * r, z)) for i in range(segs)]
          for z, r in b_rings]
    for r in range(len(rs) - 1):
        for i in range(segs):
            ni = (i + 1) % segs
            bm.faces.new((rs[r][i], rs[r][ni], rs[r + 1][ni], rs[r + 1][i]))
    cb = bm.verts.new((0.025, 0.0, -0.265)); cf = bm.verts.new((0.025, 0.0, -0.125))
    for i in range(segs):
        ni = (i + 1) % segs
        bm.faces.new((cb, rs[0][ni], rs[0][i]))
        bm.faces.new((cf, rs[-1][i], rs[-1][ni]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("FeedBucket_m"); bm.to_mesh(me); bm.free()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons)); me.uv_layers.new(name="UVMap")
    ob = bpy.data.objects.new("FeedBucket", me); bpy.context.scene.collection.objects.link(ob); ob.data.materials.append(mat_bkt)
    # Inner feed surface mound + metallic bail handle + sticking-out scoop handle!
    make_sphere("FeedMound", (0.025, 0.0, -0.118), (0.076, 0.076, 0.024), 14, 8, mat_feed)
    h_pts = []
    for k in range(13):
        a = math.pi * (k / 12.0)
        h_pts.append((Vector((0.025, math.cos(a) * 0.092, -0.105 + math.sin(a) * 0.115)), 0.006, 0.006))
    make_tube("BucketHandle", h_pts, 8, mat_rim, round_caps=True)
    make_tube("FeedScoop", [(Vector((0.015, 0.010, -0.120)), 0.012, 0.010),
                            (Vector((0.068, 0.022, -0.042)), 0.008, 0.006)], 8, mat_met, round_caps=True)
    export_glb("prop_feed_bucket.glb")

    # 2. DOCENT WOODEN CLIPBOARD + CRISP AQUARIUM GUIDE SHEET + METAL CLIP
    clear_scene()
    mat_wd = make_mat("Mat_Wood", "#B88452")
    mat_pp = make_mat("Mat_Paper", "#F7F5EE")
    mat_cl = make_mat("Mat_Metal", "#7A8C99")
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.145, 0.012, 0.205), verts=bm.verts)
    bmesh.ops.rotate(bm, matrix=Euler((math.radians(22), math.radians(-18), math.radians(15)), "XYZ").to_matrix(), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(-0.032, -0.048, 0.036), verts=bm.verts)
    me = bpy.data.meshes.new("Clipboard_Board_m"); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
    o1 = bpy.data.objects.new("Clipboard_Board", me); bpy.context.scene.collection.objects.link(o1); o1.data.materials.append(mat_wd)

    bm2 = bmesh.new(); bmesh.ops.create_cube(bm2, size=1.0)
    bmesh.ops.scale(bm2, vec=(0.124, 0.006, 0.175), verts=bm2.verts)
    bmesh.ops.translate(bm2, vec=(0.0, -0.008, -0.004), verts=bm2.verts)
    bmesh.ops.rotate(bm2, matrix=Euler((math.radians(22), math.radians(-18), math.radians(15)), "XYZ").to_matrix(), verts=bm2.verts)
    bmesh.ops.translate(bm2, vec=(-0.032, -0.048, 0.036), verts=bm2.verts)
    me2 = bpy.data.meshes.new("Clipboard_Paper_m"); bm2.to_mesh(me2); bm2.free(); me2.uv_layers.new(name="UVMap")
    o2 = bpy.data.objects.new("Clipboard_Paper", me2); bpy.context.scene.collection.objects.link(o2); o2.data.materials.append(mat_pp)

    bm3 = bmesh.new(); bmesh.ops.create_cube(bm3, size=1.0)
    bmesh.ops.scale(bm3, vec=(0.058, 0.018, 0.024), verts=bm3.verts)
    bmesh.ops.translate(bm3, vec=(0.0, -0.010, 0.088), verts=bm3.verts)
    bmesh.ops.rotate(bm3, matrix=Euler((math.radians(22), math.radians(-18), math.radians(15)), "XYZ").to_matrix(), verts=bm3.verts)
    bmesh.ops.translate(bm3, vec=(-0.032, -0.048, 0.036), verts=bm3.verts)
    me3 = bpy.data.meshes.new("Clipboard_Clip_m"); bm3.to_mesh(me3); bm3.free(); me3.uv_layers.new(name="UVMap")
    o3 = bpy.data.objects.new("Clipboard_Clip", me3); bpy.context.scene.collection.objects.link(o3); o3.data.materials.append(mat_cl)
    export_glb("prop_clipboard.glb")

    # 3. MAINTENANCE TECHNICIAN SILVER WRENCH
    clear_scene()
    mat_met = make_mat("Mat_Metal", "#C6CED6")
    # Clean shaft extending forward-down from hand_socket.R
    make_tube("Wrench_Shaft", [
        (Vector((0.0,  0.040,  0.020)), 0.012, 0.007),
        (Vector((0.0, -0.140, -0.020)), 0.014, 0.008),
    ], 10, mat_met, round_caps=True)
    # Sculpted C-jaw head at front (-Y)
    jaw_pts = []
    for k in range(11):
        a = math.radians(-125 + 250 * (k / 10.0))
        jaw_pts.append((Vector((math.sin(a) * 0.030, -0.158 + math.cos(a) * 0.028, -0.024)), 0.011, 0.008))
    make_tube("Wrench_Jaw", jaw_pts, 8, mat_met, round_caps=True)
    # Box-ring end at rear (+Y)
    ring_pts = [(Vector((math.sin(2 * math.pi * k / 10) * 0.018, 0.056 + math.cos(2 * math.pi * k / 10) * 0.018, 0.024)), 0.007, 0.007)
                for k in range(11)]
    make_tube("Wrench_Ring", ring_pts, 8, mat_met, cap_s=False, cap_e=False, round_caps=False)
    export_glb("prop_wrench.glb")

    # 4. CLEANER TURQUOISE GLASS SQUEEGEE / FLOOR MOP
    clear_scene()
    mat_pol = make_mat("Mat_Pole", "#C8D4DC")
    mat_trq = make_mat("Mat_Turquoise", "#3EB4B8")
    mat_rub = make_mat("Mat_Rubber", "#F0F5F7")
    # Vertical pole held comfortably in right hand (extends down to floor & slightly above hand!)
    make_tube("Mop_Pole", [
        (Vector((0.015, -0.045, -0.490)), 0.011, 0.011),
        (Vector((0.015, -0.045,  0.220)), 0.011, 0.011),
    ], 10, mat_pol, round_caps=True)
    # Turquoise grip cap at top
    make_tube("Mop_Grip", [
        (Vector((0.015, -0.045, 0.145)), 0.015, 0.015),
        (Vector((0.015, -0.045, 0.245)), 0.015, 0.015),
    ], 10, mat_trq, round_caps=True)
    # Squeegee / microfiber mop head at bottom!
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(0.240, 0.056, 0.024), verts=bm.verts)
    bmesh.ops.translate(bm, vec=(0.015, -0.045, -0.498), verts=bm.verts)
    me = bpy.data.meshes.new("Mop_Head_m"); bm.to_mesh(me); bm.free(); me.uv_layers.new(name="UVMap")
    oh = bpy.data.objects.new("Mop_Head", me); bpy.context.scene.collection.objects.link(oh); oh.data.materials.append(mat_trq)
    bm2 = bmesh.new(); bmesh.ops.create_cube(bm2, size=1.0)
    bmesh.ops.scale(bm2, vec=(0.248, 0.062, 0.018), verts=bm2.verts)
    bmesh.ops.translate(bm2, vec=(0.015, -0.045, -0.514), verts=bm2.verts)
    me2 = bpy.data.meshes.new("Mop_Pad_m"); bm2.to_mesh(me2); bm2.free(); me2.uv_layers.new(name="UVMap")
    op = bpy.data.objects.new("Mop_Pad", me2); bpy.context.scene.collection.objects.link(op); op.data.materials.append(mat_rub)
    export_glb("prop_squeegee.glb")


def main():
    build_staff_cap()
    build_staff_shoes()
    build_staff_props()
    print("V6_2_STAFF_ASSETS_DONE")


if __name__ == "__main__":
    main()
