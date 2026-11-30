"""Build a closed low-poly RootedCurrent aquatic plant (.blend + .glb) inside Blender.

Reads a prepared layout JSON (with atlas UV rectangles, crown/root/leaf descriptors,
and nominal complete-instance dimensions) plus a packed RGBA nearest-neighbor atlas,
builds closed manifold 3D shells for the root crown, fibrous roots, curved petioles,
and arched broadleaf plates, writes TEXCOORD_1 (Water flow) and linear FLOAT_COLOR
COLOR_0 (Water pivots), saves an editable packed .blend file, and exports a GLB.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector


def _argv():
    args = sys.argv
    return args[args.index("--") + 1 :] if "--" in args else []


def parse_args():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--spec", type=Path, required=True)
    p.add_argument("--atlas", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--blend", type=Path, default=None)
    p.add_argument("--gray", action="store_true")
    return p.parse_args(_argv())


def gltf_to_blender_uv(u, v_gltf):
    """Blender UV origin is bottom-left; glTF TEXCOORD_0 origin is top-left."""
    return (float(u), float(1.0 - v_gltf))


def atlas_uv(rect, lu, lv_from_bottom):
    """Map local (lu in [0,1], lv_from_bottom in [0,1]) into atlas glTF UV, then Blender UV.

    rect is [u0, v0_top, u1, v1_bottom] in normalized top-down image coordinates.
    """
    u0, v0, u1, v1 = rect
    u = u0 + (u1 - u0) * lu
    v_gltf = v1 - (v1 - v0) * lv_from_bottom
    return gltf_to_blender_uv(u, v_gltf)


def build_plant(spec, atlas_path, output_path, blend_path, gray):
    verts = []
    faces = []
    loop_uvs = []
    flow = []  # (sway_weight, phase, pivot_vec_gltf_y_up)

    def add_face(indices, uvs):
        faces.append(tuple(indices))
        loop_uvs.extend(uvs)

    rects = spec["atlas_rects"]

    def add_tube(points, radii, sides, patch_key, sway_weights, phase, pivot, bend_weight):
        """Closed manifold tapered tube along a 3D polyline (Y-up glTF space)."""
        pts = [Vector(p) for p in points]
        n_rings = len(pts)
        start = len(verts)
        prev_up = None
        for r_idx, p in enumerate(pts):
            if r_idx == 0:
                tangent = (pts[1] - pts[0]).normalized()
            elif r_idx == n_rings - 1:
                tangent = (pts[-1] - pts[-2]).normalized()
            else:
                tangent = (pts[r_idx + 1] - pts[r_idx - 1]).normalized()
            ref = Vector((0.0, 0.0, 1.0)) if abs(tangent.z) < 0.88 else Vector((1.0, 0.0, 0.0))
            if prev_up is None:
                u_axis = tangent.cross(ref).normalized()
            else:
                u_axis = (prev_up - tangent * prev_up.dot(tangent))
                if u_axis.length < 1e-6:
                    u_axis = tangent.cross(ref).normalized()
                else:
                    u_axis.normalize()
            v_axis = tangent.cross(u_axis).normalized()
            prev_up = u_axis
            rad = float(radii[r_idx])
            sw = float(sway_weights[r_idx])
            for s in range(sides):
                ang = s * math.tau / sides
                offset = u_axis * (math.cos(ang) * rad) + v_axis * (math.sin(ang) * rad)
                verts.append(p + offset)
                flow.append((sw, phase, pivot, bend_weight))

        rect = rects[patch_key]
        for r_idx in range(n_rings - 1):
            v0 = r_idx / max(1, n_rings - 1)
            v1 = (r_idx + 1) / max(1, n_rings - 1)
            for s in range(sides):
                sn = (s + 1) % sides
                a = start + r_idx * sides + s
                b = start + r_idx * sides + sn
                c = start + (r_idx + 1) * sides + sn
                d = start + (r_idx + 1) * sides + s
                u0 = s / sides
                u1 = (s + 1) / sides
                add_face(
                    [a, b, c, d],
                    [
                        atlas_uv(rect, u0, v0),
                        atlas_uv(rect, u1, v0),
                        atlas_uv(rect, u1, v1),
                        atlas_uv(rect, u0, v1),
                    ],
                )
        # Bottom cap (reversed winding) and top cap
        bot = [start + s for s in reversed(range(sides))]
        top = [start + (n_rings - 1) * sides + s for s in range(sides)]
        add_face(bot, [atlas_uv(rect, 0.5 + 0.3 * math.cos(s * math.tau / sides), 0.15) for s in range(sides)])
        add_face(top, [atlas_uv(rect, 0.5 + 0.3 * math.cos(s * math.tau / sides), 0.85) for s in range(sides)])

    def add_crown(crown_cfg):
        """Closed bumpy tuber / root crown sitting at the plant base (pinned sway=0)."""
        cx, cy, cz = crown_cfg["center"]
        rx, ry, rz = crown_cfg["radii"]
        sides = int(crown_cfg.get("sides", 7))
        rings = crown_cfg.get(
            "rings",
            [
                (-1.0, 0.42),
                (-0.48, 0.92),
                (0.10, 1.00),
                (0.68, 0.82),
                (1.00, 0.36),
            ],
        )
        start = len(verts)
        pivot = Vector((cx, cy, cz))
        for k, (yf, rf) in enumerate(rings):
            for s in range(sides):
                ang = s * math.tau / sides
                bump = 1.0 + 0.08 * math.sin(s * 2.7 + k * 1.3)
                x = cx + math.cos(ang) * rx * rf * bump
                z = cz + math.sin(ang) * rz * rf * bump
                y = cy + yf * ry
                verts.append(Vector((x, y, z)))
                flow.append((0.0, 0.0, pivot, 0.0))
        rect = rects["crown"]
        for k in range(len(rings) - 1):
            v0 = k / (len(rings) - 1)
            v1 = (k + 1) / (len(rings) - 1)
            for s in range(sides):
                sn = (s + 1) % sides
                a = start + k * sides + s
                b = start + k * sides + sn
                c = start + (k + 1) * sides + sn
                d = start + (k + 1) * sides + s
                add_face(
                    [a, b, c, d],
                    [
                        atlas_uv(rect, s / sides, v0),
                        atlas_uv(rect, (s + 1) / sides, v0),
                        atlas_uv(rect, (s + 1) / sides, v1),
                        atlas_uv(rect, s / sides, v1),
                    ],
                )
        bot = [start + s for s in reversed(range(sides))]
        top = [start + (len(rings) - 1) * sides + s for s in range(sides)]
        add_face(bot, [atlas_uv(rect, 0.5 + 0.32 * math.cos(s * math.tau / sides), 0.5 + 0.32 * math.sin(s * math.tau / sides)) for s in range(sides)])
        add_face(top, [atlas_uv(rect, 0.5 + 0.32 * math.cos(s * math.tau / sides), 0.5 + 0.32 * math.sin(s * math.tau / sides)) for s in range(sides)])

    def add_leaf_blade(leaf_cfg, petiole_tip, petiole_dir, pivot, phase, sw_base):
        """Closed 3D arched & cupped broadleaf shell mapped to a native leaf sprite."""
        rect_key = f"leaf_{int(leaf_cfg['leaf_index'])}"
        rect = rects[rect_key]
        aspect = float(spec["leaf_aspects"][int(leaf_cfg["leaf_index"])])  # width / height
        length = float(leaf_cfg["length"])
        width = length * aspect * float(leaf_cfg.get("width_scale", 1.0))
        thickness = float(leaf_cfg.get("thickness", max(0.0018, length * 0.015)))
        arch = float(leaf_cfg.get("arch", 0.22))
        cup = float(leaf_cfg.get("cup", 0.08))
        yaw = math.radians(float(leaf_cfg["yaw_deg"]))
        pitch = math.radians(float(leaf_cfg.get("blade_pitch_deg", 35.0)))
        roll = math.radians(float(leaf_cfg.get("roll_deg", 0.0)))
        base_offset = float(leaf_cfg.get("attach_v", 0.25))  # petiole meets leaf heart-notch sinus

        # Local basis: forward = outward/upward leaf axis, right = blade width, up = blade normal
        fwd_horiz = Vector((math.cos(yaw), 0.0, math.sin(yaw)))
        forward = (fwd_horiz * math.cos(pitch) + Vector((0.0, math.sin(pitch), 0.0))).normalized()
        right = Vector((0.0, 1.0, 0.0)).cross(forward)
        if right.length < 1e-5:
            right = Vector((1.0, 0.0, 0.0))
        right.normalize()
        up = forward.cross(right).normalized()
        # Apply gentle natural leaf roll around forward axis
        if abs(roll) > 1e-5:
            cr, sr = math.cos(roll), math.sin(roll)
            right, up = right * cr + up * sr, -right * sr + up * cr

        u_steps = (0.0, 0.5, 1.0)
        v_steps = (0.0, 0.34, 0.68, 1.0)
        nu, nv = len(u_steps), len(v_steps)

        def blade_surface_point(u, v, side_sign):
            # Longitudinal arch: rises gently in middle, droops gracefully near tip
            s = v - base_offset
            arch_drop = -arch * length * (v * v * 1.15 - 0.35 * v)
            # Transverse V-cup along midrib (edges curl slightly upward/downward naturally)
            edge_dist = abs(u - 0.5) * 2.0
            cup_lift = cup * width * (edge_dist * edge_dist - 0.35) * math.sin(max(0.05, v) * math.pi)
            # Slight organic tip twist
            twist = float(leaf_cfg.get("twist", 0.0)) * v * (u - 0.5) * width
            center = (
                petiole_tip
                + forward * (s * length)
                + right * ((u - 0.5) * width)
                + up * (arch_drop + cup_lift + twist)
            )
            return center + up * (side_sign * thickness * 0.5)

        start = len(verts)
        # Side 0 = top (+1), Side 1 = bottom (-1)
        for side_idx, side_sign in enumerate((1.0, -1.0)):
            for vi, v in enumerate(v_steps):
                sw = min(1.0, sw_base + (1.0 - sw_base) * (v ** 1.05))
                for ui, u in enumerate(u_steps):
                    verts.append(blade_surface_point(u, v, side_sign))
                    flow.append((sw, phase, pivot, 1.0))

        def idx(side_idx, vi, ui):
            return start + side_idx * (nu * nv) + vi * nu + ui

        # Top surface (+up normal) and bottom surface (-up normal)
        for vi in range(nv - 1):
            for ui in range(nu - 1):
                u0, u1 = u_steps[ui], u_steps[ui + 1]
                v0, v1 = v_steps[vi], v_steps[vi + 1]
                uv00 = atlas_uv(rect, u0, v0)
                uv10 = atlas_uv(rect, u1, v0)
                uv11 = atlas_uv(rect, u1, v1)
                uv01 = atlas_uv(rect, u0, v1)
                # Top quad
                add_face(
                    [idx(0, vi, ui), idx(0, vi, ui + 1), idx(0, vi + 1, ui + 1), idx(0, vi + 1, ui)],
                    [uv00, uv10, uv11, uv01],
                )
                # Bottom quad (reversed winding so outward normal faces -up)
                add_face(
                    [idx(1, vi, ui), idx(1, vi + 1, ui), idx(1, vi + 1, ui + 1), idx(1, vi, ui + 1)],
                    [uv00, uv01, uv11, uv10],
                )

        # Perimeter closed rim so open_edges == 0 and nonmanifold_edges == 0
        perim = []
        for ui in range(nu):
            perim.append((0, ui))
        for vi in range(1, nv):
            perim.append((vi, nu - 1))
        for ui in range(nu - 2, -1, -1):
            perim.append((nv - 1, ui))
        for vi in range(nv - 2, 0, -1):
            perim.append((vi, 0))

        for k in range(len(perim)):
            v_a, u_a = perim[k]
            v_b, u_b = perim[(k + 1) % len(perim)]
            uva = atlas_uv(rect, u_steps[u_a], v_steps[v_a])
            uvb = atlas_uv(rect, u_steps[u_b], v_steps[v_b])
            add_face(
                [idx(0, v_a, u_a), idx(1, v_a, u_a), idx(1, v_b, u_b), idx(0, v_b, u_b)],
                [uva, uva, uvb, uvb],
            )

    # 1. Build root crown
    crown = spec["crown"]
    add_crown(crown)
    crown_center = Vector(crown["center"])

    # 2. Build fibrous roots extending downward from crown underside (pinned sway=0)
    for root_cfg in spec.get("roots", []):
        pts = [Vector(p) for p in root_cfg["points"]]
        radii = root_cfg["radii"]
        add_tube(
            pts,
            radii,
            sides=int(root_cfg.get("sides", 3)),
            patch_key="root",
            sway_weights=[0.0] * len(pts),
            phase=0.0,
            pivot=crown_center,
            bend_weight=0.0,
        )

    # 3. Build petioles + broadleaf shells
    for leaf_cfg in spec["leaves"]:
        yaw = math.radians(float(leaf_cfg["yaw_deg"]))
        pet_len = float(leaf_cfg["petiole_len"])
        pet_tilt = math.radians(float(leaf_cfg.get("petiole_tilt_deg", 32.0)))
        base_r = float(leaf_cfg.get("crown_offset_r", 0.012))
        radial = Vector((math.cos(yaw), 0.0, math.sin(yaw)))
        p0 = crown_center + radial * base_r + Vector((0.0, 0.002, 0.0))
        p_mid = p0 + radial * (pet_len * 0.48 * math.sin(pet_tilt)) + Vector((0.0, pet_len * 0.56 * math.cos(pet_tilt), 0.0))
        p_tip = p0 + radial * (pet_len * math.sin(pet_tilt)) + Vector((0.0, pet_len * math.cos(pet_tilt), 0.0))
        sw_base = float(leaf_cfg.get("petiole_tip_sway", 0.24))
        phase = float(leaf_cfg["phase"]) % 1.0
        pet_rad = float(leaf_cfg.get("petiole_radius", 0.0042))
        add_tube(
            [p0, p_mid, p_tip],
            [pet_rad * 1.15, pet_rad * 0.92, pet_rad * 0.72],
            sides=3,
            patch_key="petiole",
            sway_weights=[0.0, sw_base * 0.45, sw_base],
            phase=phase,
            pivot=p0,
            bend_weight=1.0,
        )
        add_leaf_blade(leaf_cfg, p_tip, (p_tip - p_mid).normalized(), p0, phase, sw_base)

    # Scale complete instance to exact nominal_xyz_m and anchor bottom on y = 0, centered X/Z
    nom_x, nom_y, nom_z = [float(x) for x in spec["nominal_xyz_m"]]
    xs = [v.x for v in verts]
    ys = [v.y for v in verts]
    zs = [v.z for v in verts]
    min_v = Vector((min(xs), min(ys), min(zs)))
    max_v = Vector((max(xs), max(ys), max(zs)))
    span_v = max_v - min_v
    origin = Vector(((min_v.x + max_v.x) * 0.5, min_v.y, (min_v.z + max_v.z) * 0.5))
    sx = nom_x / max(span_v.x, 1e-6)
    sy = nom_y / max(span_v.y, 1e-6)
    sz = nom_z / max(span_v.z, 1e-6)

    def scale_pt(v):
        return Vector(((v.x - origin.x) * sx, (v.y - origin.y) * sy, (v.z - origin.z) * sz))

    verts = [scale_pt(v) for v in verts]
    flow = [(sw, ph, scale_pt(piv), bw) for sw, ph, piv, bw in flow]

    # Compute RootedCurrent anchor bounding box
    piv_xs = [p.x for _, _, p, _ in flow]
    piv_ys = [p.y for _, _, p, _ in flow]
    piv_zs = [p.z for _, _, p, _ in flow]
    anchor_min = Vector((min(piv_xs) - 0.0005, min(piv_ys) - 0.0005, min(piv_zs) - 0.0005))
    anchor_max = Vector((max(piv_xs) + 0.0005, max(piv_ys) + 0.0005, max(piv_zs) + 0.0005))
    anchor_size = anchor_max - anchor_min

    # Build Blender scene (glTF Y-up -> Blender Z-up: (x, -z, y))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0

    mesh = bpy.data.meshes.new(spec["id"] + "_mesh")
    mesh.from_pydata([(v.x, -v.z, v.y) for v in verts], [], faces)
    mesh.update()

    uv_art = mesh.uv_layers.new(name="Pixel artwork")
    uv_flow = mesh.uv_layers.new(name="Water flow")
    for i, loop in enumerate(mesh.loops):
        uv_art.data[i].uv = loop_uvs[i]
        sw, ph, _, _ = flow[loop.vertex_index]
        # glTF V = 1 - Blender V; store (sw, 1 - ph) so exported TEXCOORD_1 is (sw, ph)
        uv_flow.data[i].uv = (sw, 1.0 - ph)
    mesh.uv_layers.active_index = 0

    col = mesh.color_attributes.new(name="Water pivots", type="FLOAT_COLOR", domain="POINT")
    for i, (_, _, piv, bw) in enumerate(flow):
        r = (piv.x - anchor_min.x) / anchor_size.x
        g = (piv.y - anchor_min.y) / anchor_size.y
        b = (piv.z - anchor_min.z) / anchor_size.z
        col.data[i].color = (r, g, b, bw)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    non_man = [e for e in bm.edges if not e.is_manifold]
    if non_man:
        raise RuntimeError(f"Non-manifold edges found before export: {len(non_man)}")
    bm.to_mesh(mesh)
    bm.free()

    for poly in mesh.polygons:
        poly.use_smooth = False
    mesh.update()

    obj = bpy.data.objects.new(spec["id"], mesh)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    mat = bpy.data.materials.new(spec["id"] + "_nearest_pixel")
    mat.use_nodes = True
    obj.data.materials.append(mat)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.05

    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(atlas_path))
    tex.image.pack()
    tex.interpolation = "Closest"
    tex.extension = "EXTEND"

    if gray:
        bsdf.inputs["Base Color"].default_value = (0.48, 0.50, 0.52, 1.0)
    else:
        links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    # Alpha scissor > 0.5 for crisp pixel-art broadleaf contours
    gt = nodes.new("ShaderNodeMath")
    gt.operation = "GREATER_THAN"
    gt.inputs[1].default_value = 0.5
    links.new(tex.outputs["Alpha"], gt.inputs[0])
    links.new(gt.outputs[0], bsdf.inputs["Alpha"])

    obj["geometry_budget_type"] = spec["budget_type"]
    obj["nominal_xyz_m"] = [nom_x, nom_y, nom_z]
    obj["anchor_min"] = [anchor_min.x, anchor_min.y, anchor_min.z]
    obj["anchor_size"] = [anchor_size.x, anchor_size.y, anchor_size.z]
    obj["amplitude"] = float(spec["amplitude"])
    obj["rooted_current_uv"] = "UV2.x sway [0..1], UV2.y phase [0..1], COLOR_0 linear anchor RGB + bend A"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if blend_path and not gray:
        blend_path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), compress=True)

    bpy.ops.export_scene.gltf(
        filepath=str(output_path),
        export_format="GLB",
        export_texcoords=True,
        export_vertex_color="ACTIVE",
        export_animations=False,
        export_extras=True,
    )

    proof = {
        "id": spec["id"],
        "triangles": len(mesh.polygons),
        "vertices": len(mesh.vertices),
        "nominal_xyz_m": [nom_x, nom_y, nom_z],
        "rooted_current": {
            "anchor_min": [anchor_min.x, anchor_min.y, anchor_min.z],
            "anchor_size": [anchor_size.x, anchor_size.y, anchor_size.z],
            "amplitude": float(spec["amplitude"]),
        },
        "pinned_vertices": sum(1 for sw, _, _, _ in flow if sw <= 0.08),
        "moving_vertices": sum(1 for sw, _, _, _ in flow if sw > 0.08),
    }
    output_path.with_suffix(".build.json").write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    a = parse_args()
    build_plant(json.loads(a.spec.read_text(encoding="utf-8")), a.atlas, a.output, a.blend, a.gray)
