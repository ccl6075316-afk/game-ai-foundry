#!/usr/bin/env python3
"""
Legacy Formal Specials & Sharks Biomechanical Swim Motion Upgrader (SOP v2.3).
Covers the 8 specialized legacy formal species:
  1. hairtail               (67 bones, +X, L=9.96m — Amiiform dorsal ribbon + Anguilliform silver wave, closed jaw)
  2. blacktip_reef_shark    (22 bones, +X, L=1.00m — Carcharhiniform reef patrol + live quaternion JawOpen)
  3. great_hammerhead       (22 bones, +X, L=3.98m — Sphyrnid cephalofoil sweep + agile banked turns + live JawOpen)
  4. scalloped_hammerhead   (22 bones, +X, L=2.49m — Schooling Sphyrnid cruiser + live JawOpen)
  5. smooth_hammerhead      (22 bones, +X, L=2.99m — Pelagic Sphyrnid cruiser + live JawOpen)
  6. whale_shark            (7 bones,  -X, L=8.00m — Slow ram-filter subcarangiform + suction Shape Keys)
  7. skye_manta             (17 bones, -Y, wings ±X — Mobuliform 3-segment oscillatory flight + FilterFeed/JawOpen)
  8. loggerhead             (11 bones, -X, L=1.16m — Sea turtle figure-8 power-stroke foreflipper flight + live JawOpen)

Strictly preserves original mesh, UVs, PBR textures, shape keys, and deterministic -t 1 cold GLB export.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Quaternion, Vector


def set_linear_fcurves(act):
    for fc in getattr(act, "fcurves", []):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"
    for layer in getattr(act, "layers", []):
        for strip in getattr(layer, "strips", []):
            for cb in getattr(strip, "channelbags", []):
                for fc in cb.fcurves:
                    for kp in fc.keyframe_points:
                        kp.interpolation = "LINEAR"


def iter_action_fcurves(act):
    for fc in getattr(act, "fcurves", []):
        yield fc
    for layer in getattr(act, "layers", []):
        for strip in getattr(layer, "strips", []):
            for cb in getattr(strip, "channelbags", []):
                for fc in cb.fcurves:
                    yield fc


def world_axis_to_local(pb, world_axis: Vector) -> Vector:
    m_inv = pb.bone.matrix_local.to_3x3().inverted()
    return (m_inv @ world_axis.normalized()).normalized()


def find_verified_axis(arm_obj, pb, candidate_local_axis: Vector, test_fn) -> Vector:
    ax = candidate_local_axis.normalized()
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    t0 = arm_obj.matrix_world @ pb.tail
    pb.rotation_quaternion = Quaternion(ax, 0.25)
    bpy.context.view_layer.update()
    t1 = arm_obj.matrix_world @ pb.tail
    pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    return ax if test_fn(t0, t1) else -ax


def verify_jaw_open_axis(arm_obj, pb_j, q_ref: Quaternion, fwd_world: Vector) -> Vector:
    """Verify local jaw axis that drops a virtual chin point (head + 0.04*fwd) DOWN (-Z). Works on hinge-pin jaws!"""
    lat_world = Vector((0.0, 0.0, 1.0)).cross(fwd_world.normalized()).normalized()
    ax0 = world_axis_to_local(pb_j, lat_world)
    rest_inv = pb_j.bone.matrix_local.inverted()
    p_chin = pb_j.bone.head_local + fwd_world.normalized() * 0.04
    pb_j.rotation_quaternion = q_ref
    bpy.context.view_layer.update()
    z0 = (arm_obj.matrix_world @ pb_j.matrix @ rest_inv @ p_chin).z
    pb_j.rotation_quaternion = q_ref @ Quaternion(ax0, 0.25)
    bpy.context.view_layer.update()
    z1 = (arm_obj.matrix_world @ pb_j.matrix @ rest_inv @ p_chin).z
    pb_j.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    return ax0 if z1 < z0 else -ax0


def convert_jaw_actions_to_quaternions(arm_obj, jaw_names: tuple[str, ...]):
    """Convert any existing JawClosed/JawOpen/JawWide Euler actions to QUATERNION before switching pose bones."""
    sampled = {}
    q_closed_map = {}
    jaw_act_names = ("JawClosed", "JawOpen", "JawWide")
    for nm in jaw_act_names:
        if nm not in bpy.data.actions:
            continue
        act = bpy.data.actions[nm]
        fcs = list(iter_action_fcurves(act))
        fr0, fr1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
        bone_frames = {}
        for jbn in jaw_names:
            if jbn not in arm_obj.pose.bones:
                continue
            pb = arm_obj.pose.bones[jbn]
            jfcs = [fc for fc in fcs if f'"{jbn}"' in fc.data_path]
            if not jfcs:
                continue
            is_eu = any("rotation_euler" in fc.data_path for fc in jfcs)
            is_qu = any("rotation_quaternion" in fc.data_path for fc in jfcs)
            arr = []
            for fr in range(fr0, fr1 + 1):
                if is_eu:
                    ex = ey = ez = 0.0
                    for fc in jfcs:
                        if "rotation_euler" in fc.data_path:
                            v = float(fc.evaluate(fr))
                            if fc.array_index == 0:
                                ex = v
                            elif fc.array_index == 1:
                                ey = v
                            elif fc.array_index == 2:
                                ez = v
                    rm = pb.rotation_mode if pb.rotation_mode != "QUATERNION" else "XYZ"
                    q = Euler((ex, ey, ez), rm).to_quaternion()
                elif is_qu:
                    qw, qx, qy, qz = 1.0, 0.0, 0.0, 0.0
                    for fc in jfcs:
                        if "rotation_quaternion" in fc.data_path:
                            v = float(fc.evaluate(fr))
                            if fc.array_index == 0:
                                qw = v
                            elif fc.array_index == 1:
                                qx = v
                            elif fc.array_index == 2:
                                qy = v
                            elif fc.array_index == 3:
                                qz = v
                    q = Quaternion((qw, qx, qy, qz)).normalized()
                else:
                    q = Quaternion((1.0, 0.0, 0.0, 0.0))
                arr.append((fr, q))
            if arr:
                bone_frames[jbn] = arr
                if nm == "JawClosed":
                    q_closed_map[jbn] = arr[0][1].copy()
        if bone_frames:
            sampled[nm] = bone_frames

    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.location = Vector((0.0, 0.0, 0.0))
        pb.scale = Vector((1.0, 1.0, 1.0))

    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()

    for nm, bone_frames in sampled.items():
        for tr in list(arm_obj.animation_data.nla_tracks):
            if tr.name == nm or any(st.action and st.action.name == nm for st in tr.strips):
                arm_obj.animation_data.nla_tracks.remove(tr)
        if nm in bpy.data.actions:
            old_a = bpy.data.actions[nm]
            if arm_obj.animation_data.action == old_a:
                arm_obj.animation_data.action = None
            bpy.data.actions.remove(old_a)
        new_a = bpy.data.actions.new(nm)
        arm_obj.animation_data.action = new_a
        for jbn, arr in bone_frames.items():
            pb = arm_obj.pose.bones[jbn]
            prev_q = None
            for fr, q in arr:
                qc = q.copy()
                if prev_q is not None and prev_q.dot(qc) < 0.0:
                    qc = -qc
                prev_q = qc
                pb.rotation_quaternion = qc
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        set_linear_fcurves(new_a)
    return q_closed_map


def clear_locomotion_actions(arm_obj, names=("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend")):
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    for tr in list(arm_obj.animation_data.nla_tracks):
        if tr.name in names or any(st.action and st.action.name in names for st in tr.strips):
            arm_obj.animation_data.nla_tracks.remove(tr)
    for mn in names:
        if mn in bpy.data.actions:
            a = bpy.data.actions[mn]
            if arm_obj.animation_data.action == a:
                arm_obj.animation_data.action = None
            bpy.data.actions.remove(a)


def smoothstep01(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def finalize_and_cold_export(arm_obj, mesh_obj, species: str, out_dir: Path, keep_actions: tuple[str, ...], meta: dict):
    out_dir.mkdir(parents=True, exist_ok=True)
    # Remove any unrequested NLA strips & push keep_actions cleanly
    for tr in list(arm_obj.animation_data.nla_tracks):
        arm_obj.animation_data.nla_tracks.remove(tr)
    for an in keep_actions:
        if an in bpy.data.actions:
            act = bpy.data.actions[an]
            trk = arm_obj.animation_data.nla_tracks.new()
            trk.name = an
            fr0, fr1 = int(act.frame_range[0]), int(act.frame_range[1])
            st = trk.strips.new(an, 1, act)
            st.action_frame_start = fr0
            st.action_frame_end = max(fr0 + 1, fr1)
            trk.mute = True
    if "Swim" in bpy.data.actions:
        arm_obj.animation_data.action = bpy.data.actions["Swim"]

    for pb in arm_obj.pose.bones:
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.location = Vector((0.0, 0.0, 0.0))
    bpy.ops.object.mode_set(mode="OBJECT")

    blend_path = out_dir / "fish.blend"
    glb_path = out_dir / f"{species}.glb"
    cold_path = out_dir / f"{species}_cold.glb"
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))

    def run_cold(dst: Path) -> str:
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = "0"
        code = (
            f"import bpy; bpy.ops.wm.open_mainfile(filepath={str(blend_path)!r}); "
            "bpy.context.scene.render.threads_mode='FIXED'; bpy.context.scene.render.threads=1; "
            f"bpy.ops.export_scene.gltf(filepath={str(dst)!r}, export_format='GLB', "
            "export_texcoords=True, export_normals=True, export_tangents=True, "
            "export_skins=True, export_animations=True, export_animation_mode='NLA_TRACKS', "
            "export_optimize_animation_size=False)"
        )
        subprocess.run([bpy.app.binary_path, "-t", "1", "--background", "--factory-startup", "--python-expr", code],
                       check=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return hashlib.sha256(dst.read_bytes()).hexdigest()

    sha1 = run_cold(glb_path)
    sha2 = run_cold(cold_path)
    cold_path.unlink(missing_ok=True)
    assert sha1 == sha2, f"COLD EXPORT MISMATCH: {sha1} != {sha2}"

    stats = {
        "species": species,
        "bones": len(arm_obj.data.bones),
        "tris": sum(len(p.vertices) - 2 for p in mesh_obj.data.polygons),
        "actions_exported": [an for an in keep_actions if an in bpy.data.actions],
        "cold_export": "EXACT_MATCH",
        "sha256": sha1,
    }
    (out_dir / "swim_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False))
    (out_dir / "locomotion_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print("LEGACY_SPECIAL_UPGRADED", json.dumps(stats, ensure_ascii=False))
    return stats


# ==============================================================================
# 1. HAIRTAIL (带鱼) — 67 bones, Amiiform Dorsal Ribbon + Anguilliform Silver Wave
# ==============================================================================
def build_hairtail(src_blend: Path, out_dir: Path):
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")

    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.location = Vector((0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    clear_locomotion_actions(arm)

    xs = [v.co.x for v in mesh.data.vertices]
    x_snout, x_tail = max(xs), min(xs)
    L = x_snout - x_tail  # ~9.96

    spine = [f"Body_{i:02d}" for i in range(24) if f"Body_{i:02d}" in arm.pose.bones]
    yaw_ax = {}
    for bn in spine:
        pb = arm.pose.bones[bn]
        yaw_ax[bn] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((0, 0, 1))), lambda t0, t1: t1.y > t0.y)

    # Dorsal ribbon bones (20 bases + 20 tips): lateral wave around World X!
    dors_ax = {}
    for pb in arm.pose.bones:
        if pb.name.startswith("Dorsal_"):
            dors_ax[pb.name] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((1, 0, 0))), lambda t0, t1: t1.y > t0.y)

    pec_axes = {}
    for bn in ("Pectoral_Near", "Pectoral_Far"):
        if bn in arm.pose.bones:
            pb = arm.pose.bones[bn]
            s = +1.0 if pb.bone.head_local.y >= 0.0 else -1.0
            ax_a = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((0, 0, 1))), lambda t0, t1: abs(t1.y) > abs(t0.y))
            pec_axes[bn] = (s, ax_a)

    pb0 = arm.pose.bones[spine[0]]
    ax_p0 = find_verified_axis(arm, pb0, world_axis_to_local(pb0, Vector((0, -1, 0))), lambda t0, t1: t1.z < t0.z)
    # Note: Body_00 tail is behind head, so nose UP pitches tail DOWN (-Z)!
    ax_r0 = world_axis_to_local(pb0, Vector((1, 0, 0)))
    loc_y0 = (pb0.bone.matrix_local.to_3x3().inverted() @ Vector((0, 1, 0))).normalized()

    n_frames = 72  # 2.40 s hypnotic silver-ribbon wave
    lam_bl = 0.72
    k_w = 2.0 * math.pi / lam_bl
    turn_r = 0.78 * L

    def eval_y(xv, th, sc):
        sv = max(0.0, min(1.0, (x_snout - xv) / L))
        # Classic anguilliform/trichiurid gradual silver-ribbon envelope (subtle head, long flowing tail!)
        amp = L * (0.006 + 0.088 * (sv ** 1.85))
        return sc * amp * math.sin(th - k_w * sv)

    spans = []
    for i, bn in enumerate(spine):
        xh = float(arm.data.bones[bn].head_local.x)
        xt = float(arm.data.bones[spine[i + 1]].head_local.x) if i + 1 < len(spine) else x_tail
        spans.append((bn, xh, xt))

    for mode in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"):
        td = +1.0 if mode == "TurnLeft" else (-1.0 if mode == "TurnRight" else 0.0)
        pd = +1.0 if mode == "Ascend" else (-1.0 if mode == "Descend" else 0.0)
        sc = 1.12 if pd > 0 else (0.90 if pd < 0 else (1.15 if td != 0 else 1.0))
        act = bpy.data.actions.new(mode)
        arm.animation_data.action = act
        for fr in range(1, n_frames + 2):
            th = 2.0 * math.pi * (fr - 1) / float(n_frames)
            for pb in arm.pose.bones:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
                pb.location = Vector((0, 0, 0))

            pb0.location = loc_y0 * eval_y(spans[0][1], th, sc)
            prev_b = 0.0
            for idx, (bn, xh, xt) in enumerate(spans):
                beta = math.atan2(eval_y(xt, th, sc) - eval_y(xh, th, sc), max(1e-4, xh - xt))
                ang = beta - prev_b + (+td * abs(xh - xt) / turn_r if td != 0.0 else 0.0)
                prev_b = beta
                q = Quaternion(yaw_ax[bn], ang)
                if idx == 0:
                    q_trim = Quaternion(ax_p0, math.radians(15.0 * pd)) @ Quaternion(ax_r0, math.radians(-8.0 * td))
                    q = q_trim @ q
                arm.pose.bones[bn].rotation_quaternion = q

            # Amiiform dorsal ribbon: fast 2x traveling wave along all 20 segments + lagged tips!
            for bn, ax_d in dors_ax.items():
                bx = float(arm.data.bones[bn].head_local.x)
                sd = max(0.0, min(1.0, (x_snout - bx) / L))
                is_tip = bn.endswith("_Tip")
                amp_d = (20.0 if is_tip else 16.0) * (0.65 + 0.35 * sd)
                ph_d = (2.0 * math.pi * sd / 0.42) + (0.70 if is_tip else 0.0)
                arm.pose.bones[bn].rotation_quaternion = Quaternion(ax_d, math.radians(amp_d) * math.sin(2.0 * th - ph_d))

            for bn, (s, ax_a) in pec_axes.items():
                arm.pose.bones[bn].rotation_quaternion = Quaternion(ax_a, math.radians(10.0 + 12.0 * 0.5 * (1.0 + math.sin(2.0 * th - (0.0 if s > 0 else 0.8)))))

            # Per user rule (AGENTS.md): Hairtail keeps closed calm LowerJaw (no open-jaw button)
            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb0.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    meta = {
        "species": "hairtail",
        "display_name": "Largehead Hairtail (带鱼)",
        "locomotion_mode": "amiiform_anguilliform_ribbon",
        "can_station_hold": True,
        "station_hold_type": "dorsal_ribbon_hover",
        "ventilation_mode": "buccal_pump_closed_jaw",
        "jaw_cruise_gape_deg": 0.0,
        "jaw_breath_amp_deg": 0.0,
        "jaw_breath_hz": 0.0,
        "base_period_s": 2.4,
        "base_tbf_hz": 0.42,
        "stride_length_bl": 0.46,
        "speed_bl_s": {"min": 0.0, "cruise": 0.45, "burst": 4.5},
        "wavelength_bl": lam_bl,
        "turn_radius_bl": {"min_tight": 0.25, "clip_max_curve": 0.78, "cruise": 0.95},
        "com_x": 0.12,
        "max_bank_deg": 8.0,
        "evidence_doc": "evidence/hairtail.md",
    }
    return finalize_and_cold_export(arm, mesh, "hairtail", out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"), meta)


# ==============================================================================
# 2. LEGACY 4 SHARKS (Blacktip Reef + 3 Hammerheads, 22 bones, arbitrary meter scale)
# ==============================================================================
LEGACY_SHARK_SPECS = {
    "blacktip_reef_shark": {
        "display_name": "Blacktip Reef Shark (黑鳍礁鲨)",
        "frames": 60, "lam_bl": 0.98, "turn_r": 1.00, "bank_deg": 15.0,
        "head_recoil": 0.012, "base_amp": 0.005, "tail_amp": 0.095, "exp": 2.4,
        "gape": 3.2, "breath": 0.6, "mode": "carcharhiniform_reef_shark",
        "stride": 0.64, "spd": (0.35, 0.70, 3.8), "rad": (0.40, 1.00, 1.20),
    },
    "great_hammerhead": {
        "display_name": "Great Hammerhead (大双髻鲨)",
        "frames": 66, "lam_bl": 1.00, "turn_r": 0.95, "bank_deg": 18.0,
        "head_recoil": 0.016, "base_amp": 0.006, "tail_amp": 0.098, "exp": 2.3,
        "gape": 3.5, "breath": 0.6, "mode": "sphyrnid_hammerhead_shark",
        "stride": 0.62, "spd": (0.30, 0.60, 3.5), "rad": (0.35, 0.95, 1.15),
    },
    "scalloped_hammerhead": {
        "display_name": "Scalloped Hammerhead (路氏双髻鲨)",
        "frames": 60, "lam_bl": 0.98, "turn_r": 0.92, "bank_deg": 17.0,
        "head_recoil": 0.015, "base_amp": 0.006, "tail_amp": 0.096, "exp": 2.3,
        "gape": 3.5, "breath": 0.6, "mode": "sphyrnid_schooling_shark",
        "stride": 0.63, "spd": (0.32, 0.68, 3.8), "rad": (0.35, 0.92, 1.12),
    },
    "smooth_hammerhead": {
        "display_name": "Smooth Hammerhead (无沟双髻鲨)",
        "frames": 63, "lam_bl": 1.02, "turn_r": 0.98, "bank_deg": 16.0,
        "head_recoil": 0.014, "base_amp": 0.0055, "tail_amp": 0.095, "exp": 2.35,
        "gape": 3.5, "breath": 0.6, "mode": "sphyrnid_pelagic_shark",
        "stride": 0.64, "spd": (0.35, 0.72, 4.0), "rad": (0.38, 0.98, 1.18),
    },
}


def build_legacy_shark(species: str, src_blend: Path, out_dir: Path):
    cfg = LEGACY_SHARK_SPECS[species]
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm

    xs = [v.co.x for v in mesh.data.vertices]
    x_snout, x_tail = max(xs), min(xs)
    L = x_snout - x_tail

    # Smooth C2 trunk weight redistribution (keeps all fin/jaw/head weights 100% intact, zero flank kink!)
    # CRITICAL: On legacy hammerheads, CaudalUpper_bone/CaudalLower_bone have unscaled pivots 1m forward of body_06!
    # Fold their weights into the smooth body_00..body_07 chain so body_07 bends the tail around its REAL anatomical pivot!
    trunk_bones = [f"body_{i:02d}" for i in range(8) if f"body_{i:02d}" in arm.data.bones]
    trunk_set = set(trunk_bones)
    bad_caudal_bones = set()
    for cb_nm in ("CaudalUpper_bone", "CaudalLower_bone"):
        if cb_nm in arm.data.bones and "body_06" in arm.data.bones:
            if arm.data.bones[cb_nm].head_local.x > arm.data.bones["body_06"].head_local.x + 0.15 * L:
                bad_caudal_bones.add(cb_nm)
    fold_set = trunk_set | bad_caudal_bones

    txs = [float(arm.data.bones[bn].head_local.x) for bn in trunk_bones]
    tmids = [0.5 * (txs[i] + txs[i + 1]) for i in range(len(txs) - 1)] + [0.5 * (txs[-1] + x_tail)]
    sigma = 0.095 * L
    me = mesh.data
    for bn in trunk_bones:
        if bn not in mesh.vertex_groups:
            mesh.vertex_groups.new(name=bn)
    vgroups = {vg.index: vg.name for vg in mesh.vertex_groups}
    x_head_cut = txs[0]
    for v in me.vertices:
        w_tr = sum(g.weight for g in v.groups if vgroups.get(g.group) in fold_set)
        if w_tr < 1e-4:
            continue
        x = v.co.x
        other_w = [(vgroups[g.group], g.weight) for g in v.groups if vgroups.get(g.group) not in fold_set and g.weight > 1e-5]
        raw = [math.exp(-0.5 * ((x - xm) / sigma) ** 2) for xm in tmids]
        gate = smoothstep01((x_head_cut - x) / (0.14 * L))
        for i in range(1, len(raw)):
            raw[i] *= gate
        top4 = sorted(enumerate(raw), key=lambda it: it[1], reverse=True)[:4]
        s4 = sum(val for _, val in top4)
        if s4 <= 1e-12:
            continue
        for vg in mesh.vertex_groups:
            vg.remove([v.index])
        for gn, wv in other_w:
            mesh.vertex_groups[gn].add([v.index], wv, "REPLACE")
        for bi, val in top4:
            nw = w_tr * (val / s4)
            if nw > 1e-4:
                mesh.vertex_groups[trunk_bones[bi]].add([v.index], nw, "REPLACE")

    bpy.ops.object.mode_set(mode="POSE")
    q_closed_map = convert_jaw_actions_to_quaternions(arm, ("jaw_lower", "jaw_upper", "oral_floor", "feeding_head"))
    clear_locomotion_actions(arm)

    def find_b(pfx: str):
        for b in arm.pose.bones:
            if b.name == pfx or b.name == pfx + "_bone":
                return b.name
        return None

    caud_u = None if bad_caudal_bones else find_b("CaudalUpper")
    caud_l = None if bad_caudal_bones else find_b("CaudalLower")
    spine_chain = trunk_bones + ([caud_u] if caud_u else [])

    yaw_ax = {}
    for bn in spine_chain + ([caud_l] if caud_l else []):
        pb = arm.pose.bones[bn]
        yaw_ax[bn] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((0, 0, 1))), lambda t0, t1: t1.y > t0.y)

    pec_axes = {}
    for pfx in ("Pectoral_left", "Pectoral_right"):
        bn = find_b(pfx)
        if bn:
            pb = arm.pose.bones[bn]
            s = +1.0 if pb.bone.tail_local.y > 0.0 else -1.0
            ax_d = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((1, 0, 0))), lambda t0, t1: t1.z > t0.z)
            ax_p = world_axis_to_local(pb, Vector((0, s, 0)))
            pec_axes[bn] = (s, ax_d, ax_p)

    med_axes = {}
    for pfx in ("FirstDorsal", "SecondDorsal", "Anal"):
        bn = find_b(pfx)
        if bn:
            pb = arm.pose.bones[bn]
            med_axes[bn] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((1, 0, 0))), lambda t0, t1: t1.y > t0.y)

    pb_j = arm.pose.bones.get("jaw_lower")
    q_jc = q_closed_map.get("jaw_lower", Quaternion((1, 0, 0, 0)))
    ax_jaw = verify_jaw_open_axis(arm, pb_j, q_jc, Vector((1, 0, 0))) if pb_j else None

    pb_root = arm.pose.bones["root"]
    pb_b0 = arm.pose.bones["body_00"]
    pb_tl = arm.pose.bones[spine_chain[-1]]
    ax_rp = world_axis_to_local(pb_root, Vector((0, -1, 0)))
    pb_root.rotation_quaternion = Quaternion((1, 0, 0, 0)); bpy.context.view_layer.update()
    z0 = (arm.matrix_world @ pb_b0.head).z
    pb_root.rotation_quaternion = Quaternion(ax_rp, 0.25); bpy.context.view_layer.update()
    z1 = (arm.matrix_world @ pb_b0.head).z
    pb_root.rotation_quaternion = Quaternion((1, 0, 0, 0)); bpy.context.view_layer.update()
    if z1 < z0:
        ax_rp = -ax_rp
    ax_rr = world_axis_to_local(pb_root, Vector((1, 0, 0)))
    ax_ry = world_axis_to_local(pb_root, Vector((0, 0, 1)))
    ty0 = (arm.matrix_world @ pb_tl.tail).y
    pb_root.rotation_quaternion = Quaternion(ax_ry, 0.25); bpy.context.view_layer.update()
    ty1 = (arm.matrix_world @ pb_tl.tail).y
    pb_root.rotation_quaternion = Quaternion((1, 0, 0, 0)); bpy.context.view_layer.update()
    if ty1 > ty0:
        ax_ry = -ax_ry
    root_loc_y = (pb_root.bone.matrix_local.to_3x3().inverted() @ Vector((0, 1, 0))).normalized()

    n_frames = cfg["frames"]
    lam_bl = cfg["lam_bl"]
    k_w = 2.0 * math.pi / lam_bl
    turn_r_m = cfg["turn_r"] * L
    x_com = x_snout - 0.42 * L
    bank_deg = cfg["bank_deg"]

    def eval_y(xv, th, sc):
        sv = max(0.0, min(1.0, (x_snout - xv) / L))
        amp = L * (cfg["head_recoil"] * (max(0.0, 1.0 - sv / 0.30) ** 2) + cfg["base_amp"] + cfg["tail_amp"] * (sv ** cfg["exp"]))
        return sc * amp * math.sin(th - k_w * sv)

    # Smooth non-overlapping virtual spans (prevents body_06/body_07/Caudal stub kink!)
    seg_spans = []
    for i, bn in enumerate(spine_chain):
        xh = float(arm.data.bones[bn].head_local.x)
        if i == len(spine_chain) - 2:
            xt = 0.5 * (xh + x_tail)
        elif i == len(spine_chain) - 1:
            xh = 0.5 * (float(arm.data.bones[spine_chain[-2]].head_local.x) + x_tail)
            xt = x_tail
        else:
            xt = float(arm.data.bones[spine_chain[i + 1]].head_local.x)
        seg_spans.append((bn, xh, xt))
    bone_arc = {bn: max(0.03 * L, abs(xh - xt)) / turn_r_m for bn, xh, xt in seg_spans}
    b0_hx = float(arm.data.bones["body_00"].head_local.x)
    root_lead = (b0_hx - x_com) / turn_r_m

    for mode in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"):
        td = +1.0 if mode == "TurnLeft" else (-1.0 if mode == "TurnRight" else 0.0)
        pd = +1.0 if mode == "Ascend" else (-1.0 if mode == "Descend" else 0.0)
        sc = 1.12 if pd > 0 else (0.90 if pd < 0 else (1.12 if td != 0 else 1.0))
        act = bpy.data.actions.new(mode)
        arm.animation_data.action = act
        for fr in range(1, n_frames + 2):
            th = 2.0 * math.pi * (fr - 1) / float(n_frames)
            for pb in arm.pose.bones:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
                pb.location = Vector((0, 0, 0))

            pb_root.location = root_loc_y * eval_y(b0_hx, th, sc)
            q_trim = Quaternion(ax_rp, math.radians(1.5 + 14.0 * pd))
            if td != 0.0:
                pb_root.rotation_quaternion = Quaternion(ax_ry, +td * root_lead) @ Quaternion(ax_rr, math.radians(-bank_deg * td)) @ q_trim
            else:
                pb_root.rotation_quaternion = q_trim

            prev_b = 0.0
            caudal_ang = 0.0
            for bn, xh, xt in seg_spans:
                beta = math.atan2(eval_y(xt, th, sc) - eval_y(xh, th, sc), max(1e-4, xh - xt))
                ang = beta - prev_b + (+td * bone_arc[bn] if td != 0.0 else 0.0)
                prev_b = beta
                arm.pose.bones[bn].rotation_quaternion = Quaternion(yaw_ax[bn], ang)
                if bn == caud_u:
                    caudal_ang = ang
            # CRITICAL: CaudalLower uses its OWN verified yaw axis!
            if caud_l:
                arm.pose.bones[caud_l].rotation_quaternion = Quaternion(yaw_ax[caud_l], caudal_ang)

            for bn, (s, ax_d, ax_p) in pec_axes.items():
                dih = math.radians(3.0) * math.sin(th - 0.85)
                pit = math.radians(2.0) * math.cos(th - 0.85)
                if td != 0.0:
                    is_in = (s * td) > 0
                    dih += math.radians(-16.0 if is_in else +10.0)
                    pit += math.radians(-12.0 if is_in else +8.0)
                elif pd != 0.0:
                    pit += math.radians(14.0 * pd)
                    dih += math.radians(-5.0 * pd)
                arm.pose.bones[bn].rotation_quaternion = Quaternion(ax_d, dih) @ Quaternion(ax_p, pit)

            for bn, ax_m in med_axes.items():
                amp = 4.0 if "First" in bn else 5.5
                ph = 1.65 if "First" in bn else 2.25
                arm.pose.bones[bn].rotation_quaternion = Quaternion(ax_m, math.radians(amp * sc) * math.sin(th - ph) + math.radians(-6.0 * td))

            if pb_j and ax_jaw:
                open_deg = cfg["gape"] + cfg["breath"] * 0.5 * (1.0 - math.cos(th))
                pb_j.rotation_quaternion = q_jc @ Quaternion(ax_jaw, math.radians(open_deg))

            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb_root.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    per_s = round(n_frames / 30.0, 2)
    meta = {
        "species": species,
        "display_name": cfg["display_name"],
        "locomotion_mode": cfg["mode"],
        "can_station_hold": False,
        "station_hold_type": "none_obligate_ram",
        "ventilation_mode": "obligate_ram",
        "jaw_cruise_gape_deg": cfg["gape"],
        "jaw_breath_amp_deg": cfg["breath"],
        "jaw_breath_hz": round(1.0 / per_s, 2),
        "base_period_s": per_s,
        "base_tbf_hz": round(1.0 / per_s, 2),
        "stride_length_bl": cfg["stride"],
        "speed_bl_s": {"min": cfg["spd"][0], "cruise": cfg["spd"][1], "burst": cfg["spd"][2]},
        "wavelength_bl": lam_bl,
        "turn_radius_bl": {"min_tight": cfg["rad"][0], "clip_max_curve": cfg["rad"][1], "cruise": cfg["rad"][2]},
        "com_x": 0.08,
        "max_bank_deg": bank_deg,
        "evidence_doc": f"evidence/{species}.md",
    }
    return finalize_and_cold_export(arm, mesh, species, out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "JawClosed", "JawOpen", "JawWide"), meta)


# ==============================================================================
# 3. WHALE SHARK (鲸鲨) — 7 bones, -X facing (head=0 -> tail=+8.0), Suction Shape Keys
# ==============================================================================
def build_whale_shark(src_blend: Path, out_dir: Path):
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")

    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
        pb.location = Vector((0, 0, 0))
    bpy.context.view_layer.update()
    clear_locomotion_actions(arm, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "SlowCruise"))

    chain = ["Head", "Trunk", "RearTrunk", "PeduncleA", "PeduncleB", "TailBase", "Tail"]
    x_head = float(arm.data.bones["Head"].head_local.x)  # 0.0
    x_tail = float(arm.data.bones["Tail"].tail_local.x)  # +8.0
    L = x_tail - x_head  # +8.0 (tail is +X, head is -X!)

    yaw_ax = {}
    for bn in chain:
        pb = arm.pose.bones[bn]
        yaw_ax[bn] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((0, 0, 1))), lambda t0, t1: t1.y > t0.y)

    pb0 = arm.pose.bones["Head"]
    # Nose faces -X, so pitching nose UP (+Z) moves Head.tail (+X) DOWN (-Z)!
    ax_p0 = find_verified_axis(arm, pb0, world_axis_to_local(pb0, Vector((0, 1, 0))), lambda t0, t1: t1.z < t0.z)
    ax_r0 = world_axis_to_local(pb0, Vector((-1, 0, 0)))
    loc_y0 = (pb0.bone.matrix_local.to_3x3().inverted() @ Vector((0, 1, 0))).normalized()

    n_frames = 96  # 3.20 s (0.31 Hz) majestic whale shark stroke (Gleiss et al. 2011)
    lam_bl = 1.08
    k_w = 2.0 * math.pi / lam_bl
    turn_r = 1.65 * L

    def eval_y(xv, th, sc):
        sv = max(0.0, min(1.0, (xv - x_head) / L))
        amp = L * (0.010 * (max(0.0, 1.0 - sv / 0.30) ** 2) + 0.005 + 0.092 * (sv ** 2.3))
        return sc * amp * math.sin(th - k_w * sv)

    spans = [(bn, float(arm.data.bones[bn].head_local.x), float(arm.data.bones[bn].tail_local.x)) for bn in chain]

    for mode in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"):
        td = +1.0 if mode == "TurnLeft" else (-1.0 if mode == "TurnRight" else 0.0)
        pd = +1.0 if mode == "Ascend" else (-1.0 if mode == "Descend" else 0.0)
        sc = 1.12 if pd > 0 else (0.90 if pd < 0 else (1.10 if td != 0 else 1.0))
        act = bpy.data.actions.new(mode)
        arm.animation_data.action = act
        for fr in range(1, n_frames + 2):
            th = 2.0 * math.pi * (fr - 1) / float(n_frames)
            for pb in arm.pose.bones:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
                pb.location = Vector((0, 0, 0))
            pb0.location = loc_y0 * eval_y(x_head, th, sc)
            prev_b = 0.0
            for idx, (bn, xh, xt) in enumerate(spans):
                beta = math.atan2(eval_y(xt, th, sc) - eval_y(xh, th, sc), max(1e-4, xt - xh))
                # Fish faces -X: left turn (+td) curves tail toward -Y!
                ang = beta - prev_b + (-td * abs(xt - xh) / turn_r if td != 0.0 else 0.0)
                prev_b = beta
                q = Quaternion(yaw_ax[bn], ang)
                if idx == 0:
                    q = Quaternion(ax_p0, math.radians(13.0 * pd)) @ Quaternion(ax_r0, math.radians(-10.0 * td)) @ q
                arm.pose.bones[bn].rotation_quaternion = q
            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb0.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    # Also build a clean JawOpen suction-filter shape-key animation if shape keys exist!
    if mesh.data.shape_keys and "SuctionIntake" in mesh.data.shape_keys.key_blocks:
        sk = mesh.data.shape_keys
        if sk.animation_data is None:
            sk.animation_data_create()
        for tr in list(sk.animation_data.nla_tracks):
            sk.animation_data.nla_tracks.remove(tr)
        if "JawOpen_SK" in bpy.data.actions:
            bpy.data.actions.remove(bpy.data.actions["JawOpen_SK"])
        sk_act = bpy.data.actions.new("JawOpen_SK")
        sk.animation_data.action = sk_act
        for fr in range(1, 74):
            u = (fr - 1) / 72.0
            v_in = 0.5 * (1.0 - math.cos(2.0 * math.pi * u))
            v_bp = max(0.0, math.sin(2.0 * math.pi * (u - 0.15)))
            sk.key_blocks["SuctionIntake"].value = v_in
            sk.key_blocks["SuctionIntake"].keyframe_insert(data_path="value", frame=fr)
            if "BuccalPump" in sk.key_blocks:
                sk.key_blocks["BuccalPump"].value = 0.65 * v_bp
                sk.key_blocks["BuccalPump"].keyframe_insert(data_path="value", frame=fr)
        set_linear_fcurves(sk_act)
        trk = sk.animation_data.nla_tracks.new()
        trk.name = "JawOpen"
        st = trk.strips.new("JawOpen", 1, sk_act)
        st.action_frame_start = 1; st.action_frame_end = 73
        trk.mute = True
        sk.key_blocks["SuctionIntake"].value = 0.0
        if "BuccalPump" in sk.key_blocks:
            sk.key_blocks["BuccalPump"].value = 0.0

    meta = {
        "species": "whale_shark",
        "display_name": "Whale Shark (鲸鲨)",
        "locomotion_mode": "subcarangiform_filter_giant",
        "can_station_hold": False,
        "station_hold_type": "vertical_suction_feed_only",
        "ventilation_mode": "ram_filter_and_suction",
        "jaw_cruise_gape_deg": 4.0,
        "jaw_breath_amp_deg": 0.5,
        "jaw_breath_hz": 0.31,
        "base_period_s": 3.2,
        "base_tbf_hz": 0.31,
        "stride_length_bl": 0.60,
        "speed_bl_s": {"min": 0.12, "cruise": 0.22, "burst": 1.2},
        "wavelength_bl": lam_bl,
        "turn_radius_bl": {"min_tight": 0.90, "clip_max_curve": 1.65, "cruise": 1.90},
        "com_x": 0.0,
        "max_bank_deg": 10.0,
        "native_forward_axis": "-X",
        "evidence_doc": "evidence/whale_shark.md",
    }
    return finalize_and_cold_export(arm, mesh, "whale_shark", out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"), meta)


# ==============================================================================
# 4. SKYE MANTA (鬼蝠鲼) — 17 bones, -Y facing, wings ±X — Mobuliform Flight
# ==============================================================================
def build_skye_manta(src_blend: Path, out_dir: Path):
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")

    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
        pb.location = Vector((0, 0, 0))
    bpy.context.view_layer.update()
    clear_locomotion_actions(arm, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "Cruise", "JawOpen"))

    # Manta faces -Y (head at y=-0.43, tail at y=+2.03); wings span ±X!
    pb_tr = arm.pose.bones["Trunk"]
    # Nose is -Y: pitching nose UP (+Z) moves Trunk.tail (+Y) DOWN (-Z)!
    ax_pitch_up = find_verified_axis(arm, pb_tr, world_axis_to_local(pb_tr, Vector((1, 0, 0))), lambda t0, t1: t1.z < t0.z)
    # Roll right/left around forward (-Y) axis
    ax_roll_l = world_axis_to_local(pb_tr, Vector((0, -1, 0)))
    # Yaw left (+Z rotates -Y nose toward +X? Wait: Z x (-Y) = +X! So +Z turns -Y nose toward +X = RIGHT; -Z turns nose LEFT (-X)!)
    ax_yaw_l = find_verified_axis(arm, pb_tr, world_axis_to_local(pb_tr, Vector((0, 0, -1))), lambda t0, t1: t1.x > t0.x)
    loc_z = (pb_tr.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, 1))).normalized()

    wing_flap = {}
    wing_tw = {}
    for side, s in (("L", -1.0), ("R", +1.0)):
        for k in (1, 2, 3):
            bn = f"{side}_Wing{k}"
            pb = arm.pose.bones[bn]
            # Flap UP (+Z) around forward (-Y) axis!
            wing_flap[bn] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((0, -1, 0))), lambda t0, t1: t1.z > t0.z)
            # Chordwise feather twist around spanwise axis
            wing_tw[bn] = world_axis_to_local(pb, Vector((s, 0, 0)))

    tail_pitch = {}
    tail_yaw = {}
    for bn in ("Tail1", "Tail2", "Tail3"):
        pb = arm.pose.bones[bn]
        tail_pitch[bn] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((1, 0, 0))), lambda t0, t1: t1.z > t0.z)
        tail_yaw[bn] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((0, 0, 1))), lambda t0, t1: t1.x > t0.x)

    lobe_ax = {}
    for side in ("L", "R"):
        for k in (1, 2, 3):
            bn = f"{side}_Lobe{k}"
            pb = arm.pose.bones[bn]
            lobe_ax[bn] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((1, 0, 0))), lambda t0, t1: t1.z < t0.z)

    pb_lip = arm.pose.bones.get("LowerLip")
    ax_lip = find_verified_axis(arm, pb_lip, world_axis_to_local(pb_lip, Vector((1, 0, 0))), lambda t0, t1: t1.z < t0.z) if pb_lip else None

    n_frames = 84  # 2.80 s (0.36 Hz) majestic Mobuliform wingbeat (Fish et al. 2016)
    for mode in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"):
        td = +1.0 if mode == "TurnLeft" else (-1.0 if mode == "TurnRight" else 0.0)
        pd = +1.0 if mode == "Ascend" else (-1.0 if mode == "Descend" else 0.0)
        sc = 1.15 if pd > 0 else (0.75 if pd < 0 else 1.0)
        act = bpy.data.actions.new(mode)
        arm.animation_data.action = act
        for fr in range(1, n_frames + 2):
            th = 2.0 * math.pi * (fr - 1) / float(n_frames)
            for pb in arm.pose.bones:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
                pb.location = Vector((0, 0, 0))

            # Subtle graceful body heave & pitch recoil synchronized with wing downstroke!
            pb_tr.location = loc_z * (0.045 * sc * math.sin(th - 0.55))
            pitch_deg = 16.0 * pd + 2.8 * sc * math.sin(th - 0.30)
            bank_deg = 24.0 * td
            pb_tr.rotation_quaternion = Quaternion(ax_yaw_l, math.radians(8.0 * td)) @ Quaternion(ax_roll_l, math.radians(bank_deg)) @ Quaternion(ax_pitch_up, math.radians(pitch_deg))

            # 3-segment Mobuliform soaring wave (inner -> mid -> flexible wingtip lag!)
            for side, s in (("L", -1.0), ("R", +1.0)):
                # s = -1 for Left (-X), +1 for Right (+X); inner turn wing dips slightly
                is_in = (s * td) < 0.0  # Left turn (+td) -> Left wing (-X) is inner!
                bias1 = (-8.0 if is_in else +6.0) if td != 0.0 else 0.0
                for k, (amp, ph, tw_amp) in ((1, (26.0, 0.0, 5.0)), (2, (22.0, 0.65, 6.0)), (3, (26.0, 1.30, 5.0))):
                    bn = f"{side}_Wing{k}"
                    fl = math.radians((amp * sc) * math.sin(th - ph) + (bias1 if k == 1 else 0.0))
                    tw = math.radians(tw_amp * sc * math.cos(th - ph))
                    arm.pose.bones[bn].rotation_quaternion = Quaternion(wing_flap[bn], fl) @ Quaternion(wing_tw[bn], tw)

            # Calm trailing whip tail (gentle counter-phase follow-through + turn curve)
            for k, (ap, ph) in ((1, (2.2, 0.8)), (2, (2.6, 1.3)), (3, (2.4, 1.8))):
                bn = f"Tail{k}"
                arm.pose.bones[bn].rotation_quaternion = Quaternion(tail_pitch[bn], math.radians(ap * math.sin(th - ph))) @ Quaternion(tail_yaw[bn], math.radians(5.5 * td))

            # Subtle cephalic lobe wave & calm filter gape
            for side in ("L", "R"):
                for k in (1, 2, 3):
                    bn = f"{side}_Lobe{k}"
                    arm.pose.bones[bn].rotation_quaternion = Quaternion(lobe_ax[bn], math.radians(3.5 * math.sin(th - 0.3 * k)))
            if pb_lip and ax_lip:
                pb_lip.rotation_quaternion = Quaternion(ax_lip, math.radians(4.0 + 1.5 * 0.5 * (1.0 - math.cos(th))))

            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb_tr.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    # JawOpen = wide ram-filter feed (LowerLip drops + cephalic lobes unfurl!)
    act_jo = bpy.data.actions.new("JawOpen")
    arm.animation_data.action = act_jo
    for fr in range(1, 62):
        u = (fr - 1) / 60.0
        w = 0.5 * (1.0 - math.cos(2.0 * math.pi * u))
        for pb in arm.pose.bones:
            pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
        if pb_lip and ax_lip:
            pb_lip.rotation_quaternion = Quaternion(ax_lip, math.radians(24.0 * w))
        for side in ("L", "R"):
            for k in (1, 2, 3):
                bn = f"{side}_Lobe{k}"
                arm.pose.bones[bn].rotation_quaternion = Quaternion(lobe_ax[bn], math.radians(-14.0 * w))
        for pb in arm.pose.bones:
            pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
    set_linear_fcurves(act_jo)

    meta = {
        "species": "skye_manta",
        "display_name": "Giant Oceanic Manta Ray (鬼蝠鲼)",
        "locomotion_mode": "mobuliform_oscillatory_flight",
        "can_station_hold": False,
        "station_hold_type": "current_hover_soar_only",
        "ventilation_mode": "ram_filter",
        "jaw_cruise_gape_deg": 4.0,
        "jaw_breath_amp_deg": 1.5,
        "jaw_breath_hz": 0.36,
        "base_period_s": 2.8,
        "base_tbf_hz": 0.36,
        "stride_length_bl": 0.78,
        "speed_bl_s": {"min": 0.25, "cruise": 0.55, "burst": 2.4},
        "wavelength_bl": 1.40,
        "turn_radius_bl": {"min_tight": 0.65, "clip_max_curve": 1.15, "cruise": 1.40},
        "com_x": 0.0,
        "max_bank_deg": 24.0,
        "native_forward_axis": "-Y",
        "evidence_doc": "evidence/skye_manta.md",
    }
    return finalize_and_cold_export(arm, mesh, "skye_manta", out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "JawOpen"), meta)


# ==============================================================================
# 5. LOGGERHEAD SEA TURTLE (红海龟) — 11 bones, -X facing, Figure-8 Foreflipper Flight
# ==============================================================================
def build_loggerhead(src_blend: Path, out_dir: Path):
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")

    q_closed_map = convert_jaw_actions_to_quaternions(arm, ("jaw_lower",))
    clear_locomotion_actions(arm, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "Loggerhead_Swim"))

    # Loggerhead faces -X (Head at x=-0.70, Tail at x=+0.46); Shoulder.L at +Y, Shoulder.R at -Y!
    pb_b = arm.pose.bones["Body"]
    # Body points from (0,0,0) to (-0.30,0,0), so pitching nose (-X) UP moves Body.tail UP (+Z)!
    ax_pitch_up = find_verified_axis(arm, pb_b, world_axis_to_local(pb_b, Vector((0, 1, 0))), lambda t0, t1: t1.z > t0.z)
    ax_roll_l = world_axis_to_local(pb_b, Vector((-1, 0, 0)))
    # Turning LEFT when facing -X moves Body.tail (-X) toward -Y!
    ax_yaw_l = find_verified_axis(arm, pb_b, world_axis_to_local(pb_b, Vector((0, 0, 1))), lambda t0, t1: t1.y < t0.y)
    loc_z = (pb_b.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, 1))).normalized()

    sh_axes = {}
    ff_axes = {}
    hf_axes = {}
    for suf, s in (("L", +1.0), ("R", -1.0)):
        pb_s = arm.pose.bones[f"Shoulder.{suf}"]
        # Vertical powerstroke UP (+Z) around forward (-X) axis
        ax_up = find_verified_axis(arm, pb_s, world_axis_to_local(pb_s, Vector((-1, 0, 0))), lambda t0, t1: t1.z > t0.z)
        # Fore-aft sweep FORWARD (-X) around World Z
        ax_fwd = find_verified_axis(arm, pb_s, world_axis_to_local(pb_s, Vector((0, 0, 1))), lambda t0, t1: t1.x < t0.x)
        # Hydrofoil pitch/feather twist around spanwise Y axis
        ax_tw = world_axis_to_local(pb_s, Vector((0, s, 0)))
        sh_axes[suf] = (s, ax_up, ax_fwd, ax_tw)

        pb_f = arm.pose.bones[f"Foreflipper.{suf}"]
        ax_fup = find_verified_axis(arm, pb_f, world_axis_to_local(pb_f, Vector((-1, 0, 0))), lambda t0, t1: t1.z > t0.z)
        ax_ffwd = find_verified_axis(arm, pb_f, world_axis_to_local(pb_f, Vector((0, 0, 1))), lambda t0, t1: t1.x < t0.x)
        ff_axes[suf] = (ax_fup, ax_ffwd)

        pb_h = arm.pose.bones[f"Hindflipper.{suf}"]
        ax_hup = find_verified_axis(arm, pb_h, world_axis_to_local(pb_h, Vector((0, 1, 0))), lambda t0, t1: t1.z > t0.z)
        ax_hout = find_verified_axis(arm, pb_h, world_axis_to_local(pb_h, Vector((0, 0, 1))), lambda t0, t1: abs(t1.y) > abs(t0.y))
        hf_axes[suf] = (s, ax_hup, ax_hout)

    pb_nk = arm.pose.bones["Neck"]
    pb_hd = arm.pose.bones["Head"]
    ax_nk_p = find_verified_axis(arm, pb_nk, world_axis_to_local(pb_nk, Vector((0, 1, 0))), lambda t0, t1: t1.z > t0.z)
    ax_nk_y = find_verified_axis(arm, pb_nk, world_axis_to_local(pb_nk, Vector((0, 0, 1))), lambda t0, t1: t1.y < t0.y)
    ax_hd_p = find_verified_axis(arm, pb_hd, world_axis_to_local(pb_hd, Vector((0, 1, 0))), lambda t0, t1: t1.z > t0.z)
    pb_j = arm.pose.bones.get("jaw_lower")
    q_jc = q_closed_map.get("jaw_lower", Quaternion((1, 0, 0, 0)))
    ax_jaw = verify_jaw_open_axis(arm, pb_j, q_jc, Vector((-1, 0, 0))) if pb_j else None

    n_frames = 78  # 2.60 s (0.38 Hz) steady sea turtle power-stroke flight (Davenport et al. 1984; Wyneken 1997)
    for mode in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"):
        td = +1.0 if mode == "TurnLeft" else (-1.0 if mode == "TurnRight" else 0.0)
        pd = +1.0 if mode == "Ascend" else (-1.0 if mode == "Descend" else 0.0)
        sc = 1.12 if pd > 0 else (0.78 if pd < 0 else 1.0)
        act = bpy.data.actions.new(mode)
        arm.animation_data.action = act
        for fr in range(1, n_frames + 2):
            th = 2.0 * math.pi * (fr - 1) / float(n_frames)
            for pb in arm.pose.bones:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
                pb.location = Vector((0, 0, 0))

            # Rigid shell subtle heave & pitch recoil
            pb_b.location = loc_z * (0.025 * sc * math.sin(th - 0.50))
            pitch_deg = 16.0 * pd + 2.8 * sc * math.sin(th - 0.35)
            bank_deg = 18.0 * td
            pb_b.rotation_quaternion = Quaternion(ax_yaw_l, math.radians(8.0 * td)) @ Quaternion(ax_roll_l, math.radians(bank_deg)) @ Quaternion(ax_pitch_up, math.radians(pitch_deg))

            # Bilateral synchronous Figure-8 Power-Stroke Foreflipper Flight!
            for suf, (s, ax_up, ax_fwd, ax_tw) in sh_axes.items():
                # Facing -X: Left side is -Y (s=-1)? Wait: (-X) x (+Z) = +Y! So LEFT of -X is +Y (Shoulder.L)!
                # Wait: right-hand rule: X_fwd=(-1,0,0), Z_up=(0,0,1) -> Y_left = Z x X = (0,0,1)x(-1,0,0) = (0,-1,0) = -Y!
                # Let's check turn inner side consistently with ax_yaw_l (which swings nose toward -Y = R side!):
                is_in = (s * td) < 0.0
                fl_sc = sc * (0.55 if (td != 0.0 and is_in) else (1.18 if td != 0.0 else 1.0))
                # Figure-8: vertical flap sin(th), fore-aft sweep cos(th) + 2nd harmonic figure-8, feather pitch cos(th)!
                ang_up = math.radians(34.0 * fl_sc * math.sin(th) + 4.0)
                ang_fwd = math.radians(18.0 * fl_sc * math.cos(th) + 5.0 * fl_sc * math.sin(2.0 * th) - (14.0 if (td != 0.0 and is_in) else 0.0))
                ang_tw = math.radians(32.0 * fl_sc * math.cos(th - 0.15))
                arm.pose.bones[f"Shoulder.{suf}"].rotation_quaternion = Quaternion(ax_up, ang_up) @ Quaternion(ax_fwd, ang_fwd) @ Quaternion(ax_tw, ang_tw)

                ax_fup, ax_ffwd = ff_axes[suf]
                # Elastic distal foreflipper tip lags by ~0.70 rad!
                f_up = math.radians(24.0 * fl_sc * math.sin(th - 0.70))
                f_fwd = math.radians(10.0 * fl_sc * math.cos(th - 0.70))
                arm.pose.bones[f"Foreflipper.{suf}"].rotation_quaternion = Quaternion(ax_fup, f_up) @ Quaternion(ax_ffwd, f_fwd)

            # Hindflippers = streamlined trailing rudders / pitch elevators (minimal stroke in cruise!)
            for suf, (s, ax_hup, ax_hout) in hf_axes.items():
                is_in = (s * td) < 0.0
                h_up = math.radians(14.0 * pd + 3.0 * math.sin(th - 1.1))
                h_out = math.radians((20.0 if is_in else 4.0) if td != 0.0 else (3.5 * math.sin(th - 1.1)))
                arm.pose.bones[f"Hindflipper.{suf}"].rotation_quaternion = Quaternion(ax_hup, h_up) @ Quaternion(ax_hout, h_out)

            # Calm stabilized neck/head looking into the turn + closed lung-breathing beak!
            pb_nk.rotation_quaternion = Quaternion(ax_nk_y, math.radians(10.0 * td)) @ Quaternion(ax_nk_p, math.radians(-2.0 * math.sin(th - 0.35) + 5.0 * pd))
            pb_hd.rotation_quaternion = Quaternion(ax_hd_p, math.radians(-1.5 * math.sin(th - 0.45)))
            if pb_j and ax_jaw:
                # Air-breathing marine reptile: beak stays firmly closed underwater (0.2 deg micro-seal)!
                pb_j.rotation_quaternion = q_jc @ Quaternion(ax_jaw, math.radians(0.2))

            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb_b.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    meta = {
        "species": "loggerhead",
        "display_name": "Loggerhead Sea Turtle (红海龟)",
        "locomotion_mode": "subaqueous_foreflipper_flight",
        "can_station_hold": True,
        "station_hold_type": "benthic_rest_or_slow_tread",
        "ventilation_mode": "air_breather_closed_beak",
        "jaw_cruise_gape_deg": 0.2,
        "jaw_breath_amp_deg": 0.0,
        "jaw_breath_hz": 0.0,
        "base_period_s": 2.6,
        "base_tbf_hz": 0.38,
        "stride_length_bl": 0.85,
        "speed_bl_s": {"min": 0.0, "cruise": 0.45, "burst": 2.5},
        "wavelength_bl": 1.50,
        "turn_radius_bl": {"min_tight": 0.55, "clip_max_curve": 1.05, "cruise": 1.30},
        "com_x": 0.0,
        "max_bank_deg": 18.0,
        "native_forward_axis": "-X",
        "evidence_doc": "evidence/loggerhead.md",
    }
    return finalize_and_cold_export(arm, mesh, "loggerhead", out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "JawClosed", "JawOpen", "JawWide"), meta)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--species", required=True, choices=[
        "hairtail", "blacktip_reef_shark", "great_hammerhead", "scalloped_hammerhead",
        "smooth_hammerhead", "whale_shark", "skye_manta", "loggerhead"
    ])
    ap.add_argument("--src-blend", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    args = ap.parse_args(argv)
    if args.species == "hairtail":
        build_hairtail(args.src_blend, args.out_dir)
    elif args.species in LEGACY_SHARK_SPECS:
        build_legacy_shark(args.species, args.src_blend, args.out_dir)
    elif args.species == "whale_shark":
        build_whale_shark(args.src_blend, args.out_dir)
    elif args.species == "skye_manta":
        build_skye_manta(args.src_blend, args.out_dir)
    elif args.species == "loggerhead":
        build_loggerhead(args.src_blend, args.out_dir)


if __name__ == "__main__":
    main()
