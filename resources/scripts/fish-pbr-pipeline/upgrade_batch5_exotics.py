#!/usr/bin/env python3
"""
Specialized Batch 5 Exotic & Great White Shark 5-State Locomotion Upgrader (SOP v2.3).
Implements 5 biomechanically distinct locomotion engines on Blender 5.0.1 with deterministic -t 1 EXACT_MATCH:
  1. great_white_shark : Thunniform Lamnid shark (2.4s, lambda=1.05 BL, +1.8 deg lift, stiff hydrofoil pectorals, obligate_ram, Predation + JawOpen)
  2. electric_eel      : Gymnotiform 6-segment ventral anal-fin traveling wave (k=2, 1.5 waves) on calm rigid electric body
  3. ocean_sunfish     : Watanabe & Sato (2008) synchronous dorsal+anal lift-based wing flapping + clavus rudder
  4. pacific_halibut   : Pleuronectiform vertical (±Z) dorso-ventral Midline-IK wave + horizontal curved turns
  5. spotted_eagle_ray : Rosenberger (2001) Mobuliform bilateral 2-segment wing flight + 24 deg banked soaring turns + whip tail
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from collections import deque
from pathlib import Path

import bpy
import numpy as np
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


def find_verified_axis(arm_obj, pb, candidate_local_axis: Vector, test_fn, base_q: Quaternion | None = None) -> Vector:
    ax = candidate_local_axis.normalized()
    q0 = base_q.copy() if base_q is not None else Quaternion((1.0, 0.0, 0.0, 0.0))
    pb.rotation_mode = "QUATERNION"
    pb.rotation_quaternion = q0
    bpy.context.view_layer.update()
    tip0 = arm_obj.matrix_world @ pb.tail
    pb.rotation_quaternion = q0 @ Quaternion(ax, 0.25)
    bpy.context.view_layer.update()
    tip1 = arm_obj.matrix_world @ pb.tail
    pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    bpy.context.view_layer.update()
    return ax if test_fn(tip0, tip1) else -ax


def smoothstep01(u: float) -> float:
    c = max(0.0, min(1.0, u))
    return c * c * (3.0 - 2.0 * c)


def eval_env(env_pts: list[tuple[float, float]], s: float) -> float:
    s = max(0.0, min(1.0, s))
    for (s0, a0), (s1, a1) in zip(env_pts[:-1], env_pts[1:]):
        if s <= s1:
            u = smoothstep01((s - s0) / max(1e-6, s1 - s0))
            return a0 + (a1 - a0) * u
    return env_pts[-1][1]


def lock_eyeballs_to_socket(mesh_obj, spine_names: list[str]) -> int:
    me = mesh_obj.data
    n_v = len(me.vertices)
    adj = [[] for _ in range(n_v)]
    for e in me.edges:
        a, b = e.vertices
        adj[a].append(b)
        adj[b].append(a)
    seen = [-1] * n_v
    comps = []
    for u in range(n_v):
        if seen[u] != -1:
            continue
        cid = len(comps)
        q = deque([u])
        seen[u] = cid
        mem = []
        while q:
            cur = q.popleft()
            mem.append(cur)
            for nb in adj[cur]:
                if seen[nb] == -1:
                    seen[nb] = cid
                    q.append(nb)
        comps.append(mem)

    body_cid = max(range(len(comps)), key=lambda c: len(comps[c]))
    body_vs = np.array(comps[body_cid], dtype=np.int32)
    co0 = np.array([v.co[:] for v in me.vertices], dtype=np.float64)
    spine_set = set(spine_names)
    vgroups = {vg.index: vg.name for vg in mesh_obj.vertex_groups}

    locked = 0
    for cid, mem in enumerate(comps):
        if cid == body_cid or not (240 <= len(mem) <= 340):
            continue
        ec0 = co0[mem].mean(axis=0)
        if not (ec0[0] > 0.05 and abs(ec0[1]) > 0.008):
            continue
        e_vs = np.array(mem, dtype=np.int32)
        erad = float(np.linalg.norm(co0[e_vs] - ec0, axis=1).max())
        d_b = np.linalg.norm(co0[body_vs] - ec0, axis=1)
        cand = body_vs[d_b < erad * 1.45]
        rim_vs = [int(vi) for vi in cand if sum(g.weight for g in me.vertices[int(vi)].groups if vgroups.get(g.group) == "jaw_lower") < 0.15]
        rim_vs = np.array(rim_vs, dtype=np.int32) if len(rim_vs) >= 4 else body_vs[np.argsort(d_b)[:12]]
        w_acc = {}
        for vi in rim_vs:
            inv_d = 1.0 / max(1e-4, float(np.linalg.norm(co0[vi] - ec0)))
            for g in me.vertices[int(vi)].groups:
                gn = vgroups.get(g.group, "")
                if gn in spine_set and g.weight > 1e-5:
                    w_acc[gn] = w_acc.get(gn, 0.0) + inv_d * g.weight
        tot = sum(w_acc.values())
        if tot <= 1e-6:
            continue
        w_norm = {k: v / tot for k, v in w_acc.items() if (v / tot) > 1e-4}
        e_list = e_vs.tolist()
        for vg in mesh_obj.vertex_groups:
            vg.remove(e_list)
        for gn, wv in w_norm.items():
            mesh_obj.vertex_groups[gn].add(e_list, wv, "REPLACE")
        locked += 1
    return locked


def convert_jaw_actions_to_quaternions(arm_obj, jaw_bn: str | None = "jaw_lower"):
    q_closed = Quaternion((1.0, 0.0, 0.0, 0.0))
    closed_deg = 0.0
    if jaw_bn is None or jaw_bn not in arm_obj.pose.bones:
        for pb in arm_obj.pose.bones:
            pb.rotation_mode = "QUATERNION"
        return q_closed, closed_deg

    pb_j = arm_obj.pose.bones[jaw_bn]
    sampled = {}
    for nm in ("JawClosed", "JawOpen", "JawWide"):
        if nm not in bpy.data.actions:
            continue
        act = bpy.data.actions[nm]
        fcs = [fc for fc in iter_action_fcurves(act) if f'"{jaw_bn}"' in fc.data_path]
        if not fcs:
            continue
        fr0, fr1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
        is_euler = any("rotation_euler" in fc.data_path for fc in fcs)
        is_quat = any("rotation_quaternion" in fc.data_path for fc in fcs)
        fq = []
        for fr in range(fr0, fr1 + 1):
            if is_euler:
                e = [0.0, 0.0, 0.0]
                for fc in fcs:
                    if "rotation_euler" in fc.data_path and fc.array_index < 3:
                        e[fc.array_index] = float(fc.evaluate(fr))
                q = Euler(tuple(e), pb_j.rotation_mode if pb_j.rotation_mode != "QUATERNION" else "XYZ").to_quaternion()
            elif is_quat:
                qv = [1.0, 0.0, 0.0, 0.0]
                for fc in fcs:
                    if "rotation_quaternion" in fc.data_path and fc.array_index < 4:
                        qv[fc.array_index] = float(fc.evaluate(fr))
                q = Quaternion(tuple(qv)).normalized()
            else:
                q = Quaternion((1.0, 0.0, 0.0, 0.0))
            fq.append((fr, q))
        if fq:
            sampled[nm] = fq
            if nm == "JawClosed":
                q_closed = fq[0][1].copy()
                closed_deg = round(math.degrees(q_closed.angle), 2)

    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.location = Vector((0.0, 0.0, 0.0))
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.scale = Vector((1.0, 1.0, 1.0))

    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()

    for nm, fq in sampled.items():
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
        prev_q = None
        for fr, q in fq:
            qc = q.copy()
            if prev_q is not None and prev_q.dot(qc) < 0.0:
                qc = -qc
            prev_q = qc
            pb_j.rotation_quaternion = qc
            pb_j.keyframe_insert(data_path="rotation_quaternion", frame=fr)
        set_linear_fcurves(new_a)
    pb_j.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
    return q_closed, closed_deg


def clear_locomotion_actions(arm_obj, modes=("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend")):
    if arm_obj.animation_data is None:
        arm_obj.animation_data_create()
    for tr in list(arm_obj.animation_data.nla_tracks):
        if tr.name in modes or any(st.action and st.action.name in modes for st in tr.strips):
            arm_obj.animation_data.nla_tracks.remove(tr)
    for mn in modes:
        if mn in bpy.data.actions:
            oa = bpy.data.actions[mn]
            if arm_obj.animation_data.action == oa:
                arm_obj.animation_data.action = None
            bpy.data.actions.remove(oa)


def finalize_and_cold_export(arm_obj, mesh_obj, species: str, out_dir: Path, keep_actions: tuple[str, ...], meta: dict) -> dict:
    existing_nla = {st.action.name for tr in arm_obj.animation_data.nla_tracks for st in tr.strips if st.action}
    for act in list(bpy.data.actions):
        if act.name in keep_actions and act.name not in existing_nla:
            trk = arm_obj.animation_data.nla_tracks.new()
            trk.name = act.name
            fr0, fr1 = int(round(act.frame_range[0])), int(round(act.frame_range[1]))
            st = trk.strips.new(act.name, 1, act)
            st.action_frame_start = fr0
            st.action_frame_end = max(fr0 + 1, fr1)
            trk.mute = True
    arm_obj.animation_data.action = bpy.data.actions["Swim"]
    for pb in arm_obj.pose.bones:
        pb.rotation_quaternion = Quaternion((1.0, 0.0, 0.0, 0.0))
        pb.location = Vector((0.0, 0.0, 0.0))
    bpy.ops.object.mode_set(mode="OBJECT")

    out_dir.mkdir(parents=True, exist_ok=True)
    bp = out_dir / "fish.blend"
    gp = out_dir / f"{species}.glb"
    cp = out_dir / f"{species}_cold.glb"
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(bp))

    def cold(dst: Path) -> str:
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = "0"
        code = (
            f"import bpy; bpy.ops.wm.open_mainfile(filepath={str(bp)!r}); "
            "bpy.context.scene.render.threads_mode = 'FIXED'; bpy.context.scene.render.threads = 1; "
            f"bpy.ops.export_scene.gltf(filepath={str(dst)!r}, export_format='GLB', "
            "export_texcoords=True, export_normals=True, export_tangents=True, "
            "export_skins=True, export_animations=True, export_animation_mode='NLA_TRACKS', "
            "export_optimize_animation_size=False)"
        )
        subprocess.run([bpy.app.binary_path, "-t", "1", "--background", "--factory-startup", "--python-expr", code], check=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return hashlib.sha256(dst.read_bytes()).hexdigest()

    s1 = cold(gp)
    s2 = cold(cp)
    cp.unlink(missing_ok=True)
    assert s1 == s2, f"{species} COLD EXPORT MISMATCH"

    stats = {
        "species": species,
        "bones": len(arm_obj.data.bones),
        "tris": sum(len(p.vertices) - 2 for p in mesh_obj.data.polygons),
        "cold_export": "EXACT_MATCH",
        "sha256": s1,
    }
    (out_dir / "swim_stats.json").write_text(json.dumps(stats, indent=2, ensure_ascii=False))
    (out_dir / "locomotion_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print("BATCH5_UPGRADED", json.dumps(stats, ensure_ascii=False))
    return stats


def get_root_axes(arm_obj, pb_root, head_bn: str, tail_bn: str):
    pb_h = arm_obj.pose.bones[head_bn]
    pb_t = arm_obj.pose.bones[tail_bn]
    # Pitch UP (+Z at nose)
    ax_p = world_axis_to_local(pb_root, Vector((0.0, -1.0, 0.0)))
    pb_root.rotation_quaternion = Quaternion((1, 0, 0, 0)); bpy.context.view_layer.update()
    hz0 = (arm_obj.matrix_world @ pb_h.tail).z
    pb_root.rotation_quaternion = Quaternion(ax_p, 0.25); bpy.context.view_layer.update()
    hz1 = (arm_obj.matrix_world @ pb_h.tail).z
    pb_root.rotation_quaternion = Quaternion((1, 0, 0, 0)); bpy.context.view_layer.update()
    if hz1 < hz0:
        ax_p = -ax_p
    # Roll around +X
    ax_r = world_axis_to_local(pb_root, Vector((1.0, 0.0, 0.0)))
    # Yaw LEFT (tail moves toward -Y, nose toward +Y)
    ax_y = world_axis_to_local(pb_root, Vector((0.0, 0.0, 1.0)))
    pb_root.rotation_quaternion = Quaternion((1, 0, 0, 0)); bpy.context.view_layer.update()
    ty0 = (arm_obj.matrix_world @ pb_t.tail).y
    pb_root.rotation_quaternion = Quaternion(ax_y, 0.25); bpy.context.view_layer.update()
    ty1 = (arm_obj.matrix_world @ pb_t.tail).y
    pb_root.rotation_quaternion = Quaternion((1, 0, 0, 0)); bpy.context.view_layer.update()
    if ty1 > ty0:
        ax_y = -ax_y
    return ax_p, ax_r, ax_y


# ==============================================================================
# 1. GREAT WHITE SHARK — Thunniform Lamnid Shark (22 bones, Predation + JawOpen)
# ==============================================================================
def build_great_white_shark(src_blend: Path, out_dir: Path):
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm
    # Smoothly re-distribute ONLY existing spine weights (body_00..07) using broad overlapping C2 Gaussian splines!
    # Preserves 100% of feeding_head/jaw/oral_floor/Pectoral/Pelvic/FirstDorsal/SecondDorsal/Anal/Caudal weights,
    # while completely eliminating the sharp piecewise flank kink around body_05/body_06 (x = -0.10..-0.22)!
    trunk_bones = ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "body_06", "body_07"]
    trunk_set = set(trunk_bones)
    trunk_xs = [float(arm.data.bones[bn].head_local.x) for bn in trunk_bones]
    # Bone centers (midway between head[i] and head[i+1])
    trunk_mids = [0.5 * (trunk_xs[i] + trunk_xs[i + 1]) for i in range(len(trunk_xs) - 1)] + [trunk_xs[-1] - 0.045]
    sigma_tr = 0.088  # ~0.85 * seg_len -> butter-smooth overlapping C2 spline!
    me = mesh.data
    vgroups = {vg.index: vg.name for vg in mesh.vertex_groups}
    x_head_cut = trunk_xs[0]  # +0.415
    for v in me.vertices:
        w_tr_tot = sum(g.weight for g in v.groups if vgroups.get(g.group) in trunk_set)
        if w_tr_tot < 1e-4:
            continue
        x = v.co.x
        other_w = [(vgroups[g.group], g.weight) for g in v.groups if vgroups.get(g.group) not in trunk_set and g.weight > 1e-5]
        # C1 smooth neck gate so head stays rigid while trunk blends seamlessly
        raw = [math.exp(-0.5 * ((x - xm) / sigma_tr) ** 2) for xm in trunk_mids]
        neck_gate = smoothstep01((x_head_cut - x) / 0.14)
        for i in range(1, len(raw)):
            raw[i] *= neck_gate
        # Keep Top-4 spine influences for clean GPU skinning
        top4 = sorted(enumerate(raw), key=lambda it: it[1], reverse=True)[:4]
        s4 = sum(val for _, val in top4)
        if s4 <= 1e-12:
            continue
        for vg in mesh.vertex_groups:
            vg.remove([v.index])
        for gn, wv in other_w:
            mesh.vertex_groups[gn].add([v.index], wv, "REPLACE")
        for bi, val in top4:
            nw = w_tr_tot * (val / s4)
            if nw > 1e-4:
                mesh.vertex_groups[trunk_bones[bi]].add([v.index], nw, "REPLACE")
    print("GWS_TRUNK_GAUSSIAN_RESKINNED")

    bpy.ops.object.mode_set(mode="POSE")
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
        pb.location = Vector((0, 0, 0))
    bpy.context.view_layer.update()

    # Duplicate Predation -> JawOpen so reviewer's JawOpen plays the authentic white-shark bite!
    if "Predation" in bpy.data.actions and "JawOpen" not in bpy.data.actions:
        a_jo = bpy.data.actions["Predation"].copy()
        a_jo.name = "JawOpen"

    clear_locomotion_actions(arm)

    spine_chain = ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "body_06", "body_07", "CaudalUpper"]
    spine_yaw_ax = {}
    for bn in spine_chain + ["CaudalLower"]:
        pb = arm.pose.bones[bn]
        ax0 = world_axis_to_local(pb, Vector((0, 0, 1)))
        spine_yaw_ax[bn] = find_verified_axis(arm, pb, ax0, lambda t0, t1: t1.y > t0.y)

    # Pectoral dihedral (+Z up) and pitch (+Z at trailing edge)
    pec_axes = {}
    for bn, s in (("Pectoral_left", +1.0), ("Pectoral_right", -1.0)):
        pb = arm.pose.bones[bn]
        ax_d = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((1, 0, 0))), lambda t0, t1: t1.z > t0.z)
        ax_p = world_axis_to_local(pb, Vector((0, s, 0)))
        pec_axes[bn] = (s, ax_d, ax_p)

    # Dorsal & Anal roll
    med_axes = {}
    for bn in ("FirstDorsal", "SecondDorsal", "Anal"):
        if bn in arm.pose.bones:
            pb = arm.pose.bones[bn]
            med_axes[bn] = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((1, 0, 0))), lambda t0, t1: t1.y > t0.y)

    # Jaw open downward (-Z)
    pb_j = arm.pose.bones["jaw_lower"]
    ax_jaw = find_verified_axis(arm, pb_j, world_axis_to_local(pb_j, Vector((0, 1, 0))), lambda t0, t1: t1.z < t0.z)

    pb_root = arm.pose.bones["root"]
    ax_rp, ax_rr, ax_ry = get_root_axes(arm, pb_root, "body_00", "CaudalUpper")
    root_loc_y = (pb_root.bone.matrix_local.to_3x3().inverted() @ Vector((0, 1, 0))).normalized()

    n_frames = 72  # 2.40 s = 0.42 Hz exact adult Great White cruising!
    lam_bl = 1.28  # Authentic stiff-bodied Lamnid wavelength (Donley & Shadwick 2003): silky smooth posterior flank!
    k_w = 2.0 * math.pi / lam_bl
    turn_r = 1.35
    x_com = 0.08
    bank_deg = 15.0

    # C-infinity analytic Lamnid amplitude envelope (zero piecewise corner at body_06!)
    def eval_y(xv, th, sc):
        sv = max(0.0, min(1.0, 0.50 - xv))
        head_recoil = 0.0055 * (max(0.0, 1.0 - sv / 0.30) ** 2)
        amp = head_recoil + 0.0035 + 0.092 * (sv ** 3.0)
        return sc * amp * math.sin(th - k_w * sv)

    b0_hx = float(arm.data.bones["body_00"].head_local.x)
    root_lead = (b0_hx - x_com) / turn_r
    # Use smooth virtual segment endpoints for body_07 & CaudalUpper so body_06 never absorbs a 17-deg sharp kink!
    seg_spans = []
    for bi, bn in enumerate(spine_chain):
        bd = arm.data.bones[bn]
        xh = float(bd.head_local.x)
        if bn == "body_07":
            xt = -0.395
        elif bn == "CaudalUpper":
            xh = -0.395
            xt = -0.500
        elif bi + 1 < len(spine_chain):
            xt = float(arm.data.bones[spine_chain[bi + 1]].head_local.x)
        else:
            xt = float(bd.tail_local.x)
        seg_spans.append((bn, xh, xt))
    bone_arc = {bn: max(0.04, abs(xh - xt)) / turn_r for bn, xh, xt in seg_spans}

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

            pb_root.location = root_loc_y * eval_y(b0_hx, th, sc)
            q_trim = Quaternion(ax_rp, math.radians(1.8 + 14.0 * pd))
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
                arm.pose.bones[bn].rotation_quaternion = Quaternion(spine_yaw_ax[bn], ang)
                if bn == "CaudalUpper":
                    caudal_ang = ang
            # CRITICAL: CaudalLower points down-back (113 deg from CaudalUpper!), so MUST use its OWN verified yaw axis!
            arm.pose.bones["CaudalLower"].rotation_quaternion = Quaternion(spine_yaw_ax["CaudalLower"], caudal_ang)

            # Stiff hydrofoil pectorals (Hoffmann et al. 2019)
            for bn, (s, ax_d, ax_p) in pec_axes.items():
                dih = math.radians(2.8) * math.sin(th - 0.85)
                pit = math.radians(1.8) * math.cos(th - 0.85)
                if td != 0.0:
                    is_in = (s * td) > 0
                    dih += math.radians(-16.0 if is_in else +10.0)
                    pit += math.radians(-12.0 if is_in else +8.0)
                elif pd != 0.0:
                    pit += math.radians(14.0 * pd)
                    dih += math.radians(-5.0 * pd)
                arm.pose.bones[bn].rotation_quaternion = Quaternion(ax_d, dih) @ Quaternion(ax_p, pit)

            for bn, ax_m in med_axes.items():
                amp = 4.0 if bn == "FirstDorsal" else 5.0
                ph = 1.65 if bn == "FirstDorsal" else 2.25
                arm.pose.bones[bn].rotation_quaternion = Quaternion(ax_m, math.radians(amp * sc) * math.sin(th - ph) + math.radians(-6.0 * td))

            # Obligate-ram steady slight gape (3.5 -> 4.1 deg)
            arm.pose.bones["jaw_lower"].rotation_quaternion = Quaternion(ax_jaw, math.radians(3.5 + 0.6 * 0.5 * (1.0 - math.cos(th))))

            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb_root.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    meta = {
        "species": "great_white_shark",
        "display_name": "Great White Shark (大白鲨)",
        "locomotion_mode": "thunniform_lamnid_shark",
        "can_station_hold": False,
        "station_hold_type": "none_obligate_ram",
        "ventilation_mode": "obligate_ram",
        "jaw_cruise_gape_deg": 3.5,
        "jaw_breath_amp_deg": 0.6,
        "jaw_breath_hz": 0.42,
        "base_period_s": 2.4,
        "base_tbf_hz": 0.42,
        "stride_length_bl": 0.68,
        "speed_bl_s": {"min": 0.30, "cruise": 0.45, "burst": 2.20},
        "wavelength_bl": lam_bl,
        "turn_radius_bl": {"min_tight": 0.65, "clip_max_curve": turn_r, "cruise": 1.55},
        "com_x": x_com,
        "max_bank_deg": bank_deg,
        "evidence_doc": "evidence/great_white_shark.md",
    }
    return finalize_and_cold_export(arm, mesh, "great_white_shark", out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "Predation", "JawOpen"), meta)


# ==============================================================================
# 2. ELECTRIC EEL — Gymnotiform 6-Segment Anal-Fin Ribbon Traveling Wave
# ==============================================================================
def build_electric_eel(src_blend: Path, out_dir: Path):
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm

    spine_order = ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"]
    lock_eyeballs_to_socket(mesh, spine_order)

    # Add 8 ventral anal-fin ribbon bones along X = +0.18 .. -0.42, Z = -0.036 -> -0.074 for rich readable wave!
    anal_xs = [0.18, 0.10, 0.02, -0.06, -0.14, -0.22, -0.30, -0.40]
    anal_names = [f"anal_seg_{i:02d}" for i in range(len(anal_xs))]
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    spine_mids = []
    for sn in ["body_01", "body_02", "body_03", "body_04", "body_05"]:
        b = eb[sn]
        spine_mids.append((sn, 0.5 * (b.head.x + b.tail.x)))
    for an, ax in zip(anal_names, anal_xs):
        par_nm = min(spine_mids, key=lambda it: abs(it[1] - ax))[0]
        nb = eb.new(an)
        nb.head = Vector((ax, 0.0, -0.035))
        nb.tail = Vector((ax, 0.0, -0.074))
        nb.parent = eb[par_nm]
        nb.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")

    # Smoothly re-weight the thin ventral anal-fin ribbon (z < -0.032, |y| < 0.026) onto anal_seg_00..07!
    me = mesh.data
    for an in anal_names:
        if an not in mesh.vertex_groups:
            mesh.vertex_groups.new(name=an)
    vgroups = {vg.index: vg.name for vg in mesh.vertex_groups}
    sigma_x = 0.060
    n_ribbon = 0
    for v in me.vertices:
        x, y, z = v.co.x, v.co.y, v.co.z
        if x < 0.22 and x > -0.46 and z < -0.032 and abs(y) < 0.026:
            w_fin = smoothstep01((-0.032 - z) / 0.018) * smoothstep01((0.026 - abs(y)) / 0.012)
            if w_fin > 0.02:
                # Existing weights scaled by (1 - w_fin)
                old_w = [(vgroups[g.group], g.weight) for g in v.groups if g.weight > 1e-5]
                raw_a = [math.exp(-0.5 * ((x - ax) / sigma_x) ** 2) for ax in anal_xs]
                sa = sum(raw_a)
                for vg in mesh.vertex_groups:
                    vg.remove([v.index])
                for gn, wv in old_w:
                    nw = wv * (1.0 - w_fin)
                    if nw > 1e-4:
                        mesh.vertex_groups[gn].add([v.index], nw, "REPLACE")
                for an, ra in zip(anal_names, raw_a):
                    aw = w_fin * (ra / sa)
                    if aw > 1e-4:
                        mesh.vertex_groups[an].add([v.index], aw, "REPLACE")
                n_ribbon += 1
    print(f"ELECTRIC_EEL_RIBBON_WEIGHTED verts={n_ribbon}")

    bpy.ops.object.mode_set(mode="POSE")
    q_jaw_closed, _ = convert_jaw_actions_to_quaternions(arm, "jaw_lower")
    clear_locomotion_actions(arm)

    spine_yaw_ax = {bn: find_verified_axis(arm, arm.pose.bones[bn], world_axis_to_local(arm.pose.bones[bn], Vector((0, 0, 1))), lambda t0, t1: t1.y > t0.y) for bn in spine_order}
    anal_roll_ax = {an: find_verified_axis(arm, arm.pose.bones[an], world_axis_to_local(arm.pose.bones[an], Vector((1, 0, 0))), lambda t0, t1: t1.y > t0.y) for an in anal_names}
    pec_axes = {}
    for bn, s in (("pectoral_l", +1.0), ("pectoral_r", -1.0)):
        pb = arm.pose.bones[bn]
        u_w = (arm.matrix_world.to_3x3() @ (pb.bone.tail_local - pb.bone.head_local)).normalized()
        w_out = Vector((0, s, 0))
        ax_abd = find_verified_axis(arm, pb, world_axis_to_local(pb, u_w.cross(w_out)), lambda t0, t1: abs(t1.y) > abs(t0.y))
        ax_fea = Vector((0, 1, 0))
        ax_scu = find_verified_axis(arm, pb, world_axis_to_local(pb, w_out), lambda t0, t1: t1.z > t0.z)
        pec_axes[bn] = (s, ax_abd, ax_fea, ax_scu)

    pb_j = arm.pose.bones["jaw_lower"]
    ax_jaw = find_verified_axis(arm, pb_j, world_axis_to_local(pb_j, Vector((0, 1, 0))), lambda t0, t1: t1.z < t0.z, q_jaw_closed)
    pb_root = arm.pose.bones["root"]
    ax_rp, ax_rr, ax_ry = get_root_axes(arm, pb_root, "body_00", "tail_01")
    root_loc_y = (pb_root.bone.matrix_local.to_3x3().inverted() @ Vector((0, 1, 0))).normalized()

    n_frames = 72  # 2.4 s
    lam_bl = 0.85
    k_w = 2.0 * math.pi / lam_bl
    turn_r = 0.85
    x_com = 0.08
    bank_deg = 7.0
    # Ultra-calm rigid electric-organ body during straight Swim (~4.5% BL subtle glide!)
    env_pts = [(0.00, 0.004), (0.30, 0.003), (0.60, 0.009), (0.85, 0.017), (1.00, 0.024)]
    x_split = float(arm.data.bones["body_01"].head_local.x)
    root_lead = (x_split - x_com) / turn_r
    bone_arc = {}
    for bn in spine_order:
        bd = arm.data.bones[bn]
        ell = abs(float(bd.head_local.x - bd.tail_local.x))
        bone_arc[bn] = (0.5 * ell / turn_r) if (bd.tail_local.x > bd.head_local.x) else (ell / turn_r)

    def eval_y(xv, th, sc):
        sv = max(0.0, min(1.0, 0.50 - xv))
        return sc * eval_env(env_pts, sv) * math.sin(th - k_w * sv)

    for mode in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"):
        td = +1.0 if mode == "TurnLeft" else (-1.0 if mode == "TurnRight" else 0.0)
        pd = +1.0 if mode == "Ascend" else (-1.0 if mode == "Descend" else 0.0)
        sc = 1.25 if pd > 0 else (0.90 if pd < 0 else (1.30 if td != 0 else 1.0))
        act = bpy.data.actions.new(mode)
        arm.animation_data.action = act
        for fr in range(1, n_frames + 2):
            th = 2.0 * math.pi * (fr - 1) / float(n_frames)
            for pb in arm.pose.bones:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
                pb.location = Vector((0, 0, 0))

            pb_root.location = root_loc_y * eval_y(x_split, th, sc)
            if pd != 0.0:
                pb_root.rotation_quaternion = Quaternion(ax_rp, math.radians(14.0 * pd))
            elif td != 0.0:
                pb_root.rotation_quaternion = Quaternion(ax_ry, +td * root_lead) @ Quaternion(ax_rr, math.radians(-bank_deg * td))

            prev_b = 0.0
            for bn in spine_order:
                bd = arm.data.bones[bn]
                xh, xt = float(bd.head_local.x), float(bd.tail_local.x)
                yh, yt = eval_y(xh, th, sc), eval_y(xt, th, sc)
                if xt > xh:
                    ang = math.atan2(yt - yh, xt - xh)
                else:
                    beta = math.atan2(yt - yh, xh - xt)
                    ang = beta - prev_b
                    prev_b = beta
                if td != 0.0:
                    ang += +td * bone_arc[bn]
                arm.pose.bones[bn].rotation_quaternion = Quaternion(spine_yaw_ax[bn], ang)

            # GYMNOTIFORM ANAL FIN TRAVELING WAVE (k=2 = 0.83 Hz, 1.8 wavelengths along ventral ribbon!)
            for ai, an in enumerate(anal_names):
                u_rib = ai / float(max(1, len(anal_names) - 1))
                amp_deg = 46.0 * (0.72 + 0.28 * math.sin(math.pi * u_rib))
                ang_a = math.radians(amp_deg) * math.sin(2.0 * th - 1.8 * 2.0 * math.pi * u_rib)
                arm.pose.bones[an].rotation_quaternion = Quaternion(anal_roll_ax[an], ang_a)

            for bn, (s, ax_abd, ax_fea, ax_scu) in pec_axes.items():
                phi_s = 0.0 if s > 0 else 0.85
                abd = math.radians(12.0 + 18.0 * 0.5 * (1.0 + math.sin(2.0 * th - phi_s)))
                fea = math.radians(14.0) * math.cos(2.0 * th - phi_s) * s
                scu = math.radians(8.0) * math.sin(2.0 * th - phi_s + 0.45) + math.radians(12.0 * pd)
                arm.pose.bones[bn].rotation_quaternion = Quaternion(ax_abd, abd) @ Quaternion(ax_fea, fea) @ Quaternion(ax_scu, scu)

            arm.pose.bones["jaw_lower"].rotation_quaternion = q_jaw_closed @ Quaternion(ax_jaw, math.radians(0.6 + 2.4 * 0.5 * (1.0 - math.cos(th))))

            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb_root.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    meta = {
        "species": "electric_eel",
        "display_name": "Electric Eel (电鳗)",
        "locomotion_mode": "gymnotiform_anal_wave",
        "can_station_hold": True,
        "station_hold_type": "electrosensory_midwater_hover",
        "ventilation_mode": "buccal_pump",
        "jaw_cruise_gape_deg": 0.6,
        "jaw_breath_amp_deg": 2.4,
        "jaw_breath_hz": 0.42,
        "base_period_s": 2.4,
        "base_tbf_hz": 0.83,
        "stride_length_bl": 0.40,
        "speed_bl_s": {"min": 0.0, "cruise": 0.45, "burst": 2.50},
        "wavelength_bl": lam_bl,
        "turn_radius_bl": {"min_tight": 0.30, "clip_max_curve": turn_r, "cruise": 1.05},
        "com_x": x_com,
        "max_bank_deg": bank_deg,
        "evidence_doc": "evidence/electric_eel.md",
    }
    return finalize_and_cold_export(arm, mesh, "electric_eel", out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "JawClosed", "JawOpen", "JawWide"), meta)


# ==============================================================================
# 3. OCEAN SUNFISH — Watanabe & Sato (2008) Dorsal + Anal Synchronous Wing Flight
# ==============================================================================
def build_ocean_sunfish(src_blend: Path, out_dir: Path):
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm

    spine_order = ["body_00", "body_01", "body_02", "body_03", "body_04", "body_05", "tail_00", "tail_01"]
    lock_eyeballs_to_socket(mesh, spine_order)

    # Reposition dorsal_00/dorsal_01 and anal_00 + add anal_01 directly inside the huge tall vertical fins!
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    eb["dorsal_00"].parent = eb["body_03"]
    eb["dorsal_00"].use_connect = False
    eb["dorsal_00"].head = Vector((-0.16, 0.0, +0.32))
    eb["dorsal_00"].tail = Vector((-0.16, 0.0, +0.55))
    eb["dorsal_01"].parent = eb["dorsal_00"]
    eb["dorsal_01"].use_connect = True
    eb["dorsal_01"].head = Vector((-0.16, 0.0, +0.55))
    eb["dorsal_01"].tail = Vector((-0.16, 0.0, +0.79))

    eb["anal_00"].parent = eb["body_03"]
    eb["anal_00"].use_connect = False
    eb["anal_00"].head = Vector((-0.16, 0.0, -0.32))
    eb["anal_00"].tail = Vector((-0.16, 0.0, -0.55))
    anal1 = eb.new("anal_01")
    anal1.parent = eb["anal_00"]
    anal1.use_connect = True
    anal1.head = Vector((-0.16, 0.0, -0.55))
    anal1.tail = Vector((-0.16, 0.0, -0.79))
    bpy.ops.object.mode_set(mode="OBJECT")

    # Smoothly skin the tall dorsal (z > +0.28) and anal (z < -0.28) fins to dorsal_00/01 & anal_00/01!
    for bn in ("dorsal_00", "dorsal_01", "anal_00", "anal_01"):
        if bn not in mesh.vertex_groups:
            mesh.vertex_groups.new(name=bn)
    me = mesh.data
    vgroups = {vg.index: vg.name for vg in mesh.vertex_groups}
    n_df = n_af = 0
    for v in me.vertices:
        x, y, z = v.co.x, v.co.y, v.co.z
        if x < 0.04 and z > 0.28:
            w_fin = smoothstep01((z - 0.28) / 0.09)
            w_tip = smoothstep01((z - 0.47) / 0.16)
            old_w = [(vgroups[g.group], g.weight) for g in v.groups if g.weight > 1e-5]
            for vg in mesh.vertex_groups:
                vg.remove([v.index])
            for gn, wv in old_w:
                if wv * (1.0 - w_fin) > 1e-4:
                    mesh.vertex_groups[gn].add([v.index], wv * (1.0 - w_fin), "REPLACE")
            if w_fin * (1.0 - w_tip) > 1e-4:
                mesh.vertex_groups["dorsal_00"].add([v.index], w_fin * (1.0 - w_tip), "REPLACE")
            if w_fin * w_tip > 1e-4:
                mesh.vertex_groups["dorsal_01"].add([v.index], w_fin * w_tip, "REPLACE")
            n_df += 1
        elif x < 0.04 and z < -0.28:
            w_fin = smoothstep01((-0.28 - z) / 0.09)
            w_tip = smoothstep01((-0.47 - z) / 0.16)
            old_w = [(vgroups[g.group], g.weight) for g in v.groups if g.weight > 1e-5]
            for vg in mesh.vertex_groups:
                vg.remove([v.index])
            for gn, wv in old_w:
                if wv * (1.0 - w_fin) > 1e-4:
                    mesh.vertex_groups[gn].add([v.index], wv * (1.0 - w_fin), "REPLACE")
            if w_fin * (1.0 - w_tip) > 1e-4:
                mesh.vertex_groups["anal_00"].add([v.index], w_fin * (1.0 - w_tip), "REPLACE")
            if w_fin * w_tip > 1e-4:
                mesh.vertex_groups["anal_01"].add([v.index], w_fin * w_tip, "REPLACE")
            n_af += 1
    print(f"SUNFISH_WINGS_WEIGHTED dorsal={n_df} anal={n_af}")

    bpy.ops.object.mode_set(mode="POSE")
    q_jaw_closed, _ = convert_jaw_actions_to_quaternions(arm, "jaw_lower")
    clear_locomotion_actions(arm)

    spine_yaw_ax = {bn: find_verified_axis(arm, arm.pose.bones[bn], world_axis_to_local(arm.pose.bones[bn], Vector((0, 0, 1))), lambda t0, t1: t1.y > t0.y) for bn in spine_order}
    # Verified side-to-side flapping (+Y) and feathering (longitudinal twist around bone Y) for dorsal & anal wings
    d0_roll = find_verified_axis(arm, arm.pose.bones["dorsal_00"], world_axis_to_local(arm.pose.bones["dorsal_00"], Vector((1, 0, 0))), lambda t0, t1: t1.y > t0.y)
    d1_roll = find_verified_axis(arm, arm.pose.bones["dorsal_01"], world_axis_to_local(arm.pose.bones["dorsal_01"], Vector((1, 0, 0))), lambda t0, t1: t1.y > t0.y)
    a0_roll = find_verified_axis(arm, arm.pose.bones["anal_00"], world_axis_to_local(arm.pose.bones["anal_00"], Vector((1, 0, 0))), lambda t0, t1: t1.y > t0.y)
    a1_roll = find_verified_axis(arm, arm.pose.bones["anal_01"], world_axis_to_local(arm.pose.bones["anal_01"], Vector((1, 0, 0))), lambda t0, t1: t1.y > t0.y)
    d0_twist = world_axis_to_local(arm.pose.bones["dorsal_00"], Vector((0, 0, 1)))
    a0_twist = world_axis_to_local(arm.pose.bones["anal_00"], Vector((0, 0, 1)))

    pec_axes = {}
    for bn, s in (("pectoral_l", +1.0), ("pectoral_r", -1.0)):
        pb = arm.pose.bones[bn]
        u_w = (arm.matrix_world.to_3x3() @ (pb.bone.tail_local - pb.bone.head_local)).normalized()
        w_out = Vector((0, s, 0))
        ax_abd = find_verified_axis(arm, pb, world_axis_to_local(pb, u_w.cross(w_out)), lambda t0, t1: abs(t1.y) > abs(t0.y))
        ax_scu = find_verified_axis(arm, pb, world_axis_to_local(pb, w_out), lambda t0, t1: t1.z > t0.z)
        pec_axes[bn] = (s, ax_abd, Vector((0, 1, 0)), ax_scu)

    pb_j = arm.pose.bones["jaw_lower"]
    ax_jaw = find_verified_axis(arm, pb_j, world_axis_to_local(pb_j, Vector((0, 1, 0))), lambda t0, t1: t1.z < t0.z, q_jaw_closed)
    pb_root = arm.pose.bones["root"]
    ax_rp, ax_rr, ax_ry = get_root_axes(arm, pb_root, "body_00", "tail_01")
    root_loc_y = (pb_root.bone.matrix_local.to_3x3().inverted() @ Vector((0, 1, 0))).normalized()

    n_frames = 72  # 2.4 s = 0.42 Hz (Watanabe & Sato 2008: 0.3-0.6 Hz!)
    turn_r = 1.40
    x_com = 0.08
    bank_deg = 12.0
    x_split = float(arm.data.bones["body_01"].head_local.x)
    root_lead = (x_split - x_com) / turn_r

    for mode in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"):
        td = +1.0 if mode == "TurnLeft" else (-1.0 if mode == "TurnRight" else 0.0)
        pd = +1.0 if mode == "Ascend" else (-1.0 if mode == "Descend" else 0.0)
        act = bpy.data.actions.new(mode)
        arm.animation_data.action = act
        for fr in range(1, n_frames + 2):
            th = 2.0 * math.pi * (fr - 1) / float(n_frames)
            for pb in arm.pose.bones:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
                pb.location = Vector((0, 0, 0))

            # Subtle counter-recoil lateral sway of massive rigid disc body
            pb_root.location = root_loc_y * (-0.008 * math.sin(th))
            q_rec = Quaternion(ax_rr, math.radians(-2.2 * math.sin(th)))
            if pd != 0.0:
                pb_root.rotation_quaternion = Quaternion(ax_rp, math.radians(15.0 * pd)) @ q_rec
            elif td != 0.0:
                pb_root.rotation_quaternion = Quaternion(ax_ry, +td * root_lead) @ Quaternion(ax_rr, math.radians(-bank_deg * td)) @ q_rec
            else:
                pb_root.rotation_quaternion = q_rec

            # Rigid disc body + clavus rudder steering on TurnLeft/TurnRight!
            for bn in spine_order:
                bd = arm.data.bones[bn]
                ell = abs(float(bd.head_local.x - bd.tail_local.x))
                ang = 0.0
                if bn in ("body_04", "body_05", "tail_00", "tail_01"):
                    ang += math.radians(2.0 if bn in ("body_04", "body_05") else 4.0) * math.sin(th - 1.2)
                if td != 0.0:
                    # Clavus deflects smoothly along turning arc
                    rud_scale = 0.35 if bn in ("body_00", "body_01", "body_02", "body_03") else 1.40
                    ang += +td * (ell / turn_r) * rud_scale
                arm.pose.bones[bn].rotation_quaternion = Quaternion(spine_yaw_ax[bn], ang)

            # WATANABE & SATO (2008) SYNCHRONOUS DORSAL + ANAL WING FLAPPING (+ quadrature angle-of-attack feathering!)
            amp_w = 28.0 * (1.10 if pd > 0 else (0.90 if pd < 0 else 1.0))
            bias_t = -8.0 * td
            arm.pose.bones["dorsal_00"].rotation_quaternion = Quaternion(d0_roll, math.radians(amp_w * math.sin(th) + bias_t)) @ Quaternion(d0_twist, math.radians(14.0 * math.cos(th)))
            arm.pose.bones["dorsal_01"].rotation_quaternion = Quaternion(d1_roll, math.radians(16.0 * math.sin(th - 0.95)))
            arm.pose.bones["anal_00"].rotation_quaternion = Quaternion(a0_roll, math.radians(amp_w * math.sin(th) + bias_t)) @ Quaternion(a0_twist, math.radians(14.0 * math.cos(th)))
            arm.pose.bones["anal_01"].rotation_quaternion = Quaternion(a1_roll, math.radians(16.0 * math.sin(th - 0.95)))

            # Tiny stabilizing pectorals
            for bn, (s, ax_abd, ax_fea, ax_scu) in pec_axes.items():
                phi_s = 0.0 if s > 0 else 0.70
                abd = math.radians(10.0 + 12.0 * 0.5 * (1.0 + math.sin(2.0 * th - phi_s)))
                fea = math.radians(10.0) * math.cos(2.0 * th - phi_s) * s
                scu = math.radians(6.0) * math.sin(2.0 * th - phi_s) + math.radians(14.0 * pd)
                arm.pose.bones[bn].rotation_quaternion = Quaternion(ax_abd, abd) @ Quaternion(ax_fea, fea) @ Quaternion(ax_scu, scu)

            # Beak-like small mouth anchored to JawClosed (+33 deg!) -> tiny 1.2..3.6 deg breathing!
            arm.pose.bones["jaw_lower"].rotation_quaternion = q_jaw_closed @ Quaternion(ax_jaw, math.radians(1.2 + 2.4 * 0.5 * (1.0 - math.cos(th))))

            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb_root.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    meta = {
        "species": "ocean_sunfish",
        "display_name": "Ocean Sunfish (翻车鱼)",
        "locomotion_mode": "mola_dorsal_anal_lift",
        "can_station_hold": True,
        "station_hold_type": "slow_pelagic_hover",
        "ventilation_mode": "buccal_pump",
        "jaw_cruise_gape_deg": 1.2,
        "jaw_breath_amp_deg": 2.4,
        "jaw_breath_hz": 0.42,
        "base_period_s": 2.4,
        "base_tbf_hz": 0.42,
        "stride_length_bl": 0.65,
        "speed_bl_s": {"min": 0.0, "cruise": 0.50, "burst": 2.00},
        "wavelength_bl": 1.00,
        "turn_radius_bl": {"min_tight": 0.75, "clip_max_curve": turn_r, "cruise": 1.65},
        "com_x": x_com,
        "max_bank_deg": bank_deg,
        "evidence_doc": "evidence/ocean_sunfish.md",
    }
    return finalize_and_cold_export(arm, mesh, "ocean_sunfish", out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "JawClosed", "JawOpen", "JawWide"), meta)


# ==============================================================================
# 4. PACIFIC HALIBUT — Pleuronectiform Dorso-Ventral (±Z) Flatfish Wave
# ==============================================================================
def build_pacific_halibut(src_blend: Path, out_dir: Path):
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm

    spine_order = ["body_00", "spine_01", "spine_02", "spine_03", "spine_04", "spine_05"]
    lock_eyeballs_to_socket(mesh, spine_order)

    bpy.ops.object.mode_set(mode="POSE")
    q_jaw_closed, _ = convert_jaw_actions_to_quaternions(arm, "jaw_lower")
    clear_locomotion_actions(arm)

    # Vertical pitch axes (+Z at tip) for dorso-ventral propulsion + horizontal yaw (+Y at tip) for turning!
    spine_pitch_ax = {bn: find_verified_axis(arm, arm.pose.bones[bn], world_axis_to_local(arm.pose.bones[bn], Vector((0, 1, 0))), lambda t0, t1: t1.z > t0.z) for bn in spine_order}
    spine_yaw_ax = {bn: find_verified_axis(arm, arm.pose.bones[bn], world_axis_to_local(arm.pose.bones[bn], Vector((0, 0, 1))), lambda t0, t1: t1.y > t0.y) for bn in spine_order}

    pb_j = arm.pose.bones["jaw_lower"]
    # Halibut jaw opens laterally/downward — check from JawOpen if available
    ax_jaw = find_verified_axis(arm, pb_j, world_axis_to_local(pb_j, Vector((0, 1, 0))), lambda t0, t1: t1.z < t0.z, q_jaw_closed)
    pb_root = arm.pose.bones["root"]
    ax_rp, ax_rr, ax_ry = get_root_axes(arm, pb_root, "body_00", "spine_05")
    root_loc_z = (pb_root.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, 1))).normalized()

    n_frames = 72  # 2.4 s
    lam_bl = 0.88
    k_w = 2.0 * math.pi / lam_bl
    turn_r = 1.05
    x_com = 0.08
    bank_deg = 14.0
    env_pts = [(0.00, 0.011), (0.24, 0.007), (0.50, 0.032), (0.76, 0.066), (1.00, 0.095)]
    x_split = float(arm.data.bones["spine_01"].head_local.x)
    root_lead = (x_split - x_com) / turn_r
    bone_arc = {}
    for bn in spine_order:
        bd = arm.data.bones[bn]
        ell = abs(float(bd.head_local.x - bd.tail_local.x))
        bone_arc[bn] = (0.5 * ell / turn_r) if (bd.tail_local.x > bd.head_local.x) else (ell / turn_r)

    def eval_z(xv, th, sc):
        sv = max(0.0, min(1.0, 0.50 - xv))
        return sc * eval_env(env_pts, sv) * math.sin(th - k_w * sv)

    for mode in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"):
        td = +1.0 if mode == "TurnLeft" else (-1.0 if mode == "TurnRight" else 0.0)
        pd = +1.0 if mode == "Ascend" else (-1.0 if mode == "Descend" else 0.0)
        sc = 1.15 if pd > 0 else (0.88 if pd < 0 else (1.10 if td != 0 else 1.0))
        act = bpy.data.actions.new(mode)
        arm.animation_data.action = act
        for fr in range(1, n_frames + 2):
            th = 2.0 * math.pi * (fr - 1) / float(n_frames)
            for pb in arm.pose.bones:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
                pb.location = Vector((0, 0, 0))

            pb_root.location = root_loc_z * eval_z(x_split, th, sc)
            if pd != 0.0:
                pb_root.rotation_quaternion = Quaternion(ax_rp, math.radians(15.0 * pd))
            elif td != 0.0:
                pb_root.rotation_quaternion = Quaternion(ax_ry, +td * root_lead) @ Quaternion(ax_rr, math.radians(-bank_deg * td))

            prev_b = 0.0
            for bn in spine_order:
                bd = arm.data.bones[bn]
                xh, xt = float(bd.head_local.x), float(bd.tail_local.x)
                zh, zt = eval_z(xh, th, sc), eval_z(xt, th, sc)
                if xt > xh:
                    ang_p = math.atan2(zt - zh, xt - xh)
                else:
                    beta = math.atan2(zt - zh, xh - xt)
                    ang_p = beta - prev_b
                    prev_b = beta
                q_p = Quaternion(spine_pitch_ax[bn], ang_p)
                if td != 0.0:
                    q_y = Quaternion(spine_yaw_ax[bn], +td * bone_arc[bn])
                    arm.pose.bones[bn].rotation_quaternion = q_y @ q_p
                else:
                    arm.pose.bones[bn].rotation_quaternion = q_p

            arm.pose.bones["jaw_lower"].rotation_quaternion = q_jaw_closed @ Quaternion(ax_jaw, math.radians(0.6 + 2.6 * 0.5 * (1.0 - math.cos(th))))

            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb_root.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    meta = {
        "species": "pacific_halibut",
        "display_name": "Pacific Halibut (太平洋大比目鱼)",
        "locomotion_mode": "pleuronectiform_dorsoventral",
        "can_station_hold": True,
        "station_hold_type": "seabed_flat_camouflage",
        "ventilation_mode": "buccal_pump",
        "jaw_cruise_gape_deg": 0.6,
        "jaw_breath_amp_deg": 2.6,
        "jaw_breath_hz": 0.42,
        "base_period_s": 2.4,
        "base_tbf_hz": 0.42,
        "stride_length_bl": 0.54,
        "speed_bl_s": {"min": 0.0, "cruise": 0.60, "burst": 4.00},
        "wavelength_bl": lam_bl,
        "turn_radius_bl": {"min_tight": 0.40, "clip_max_curve": turn_r, "cruise": 1.25},
        "com_x": x_com,
        "max_bank_deg": bank_deg,
        "evidence_doc": "evidence/pacific_halibut.md",
    }
    return finalize_and_cold_export(arm, mesh, "pacific_halibut", out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "JawClosed", "JawOpen", "JawWide"), meta)


# ==============================================================================
# 5. SPOTTED EAGLE RAY — Rosenberger (2001) Mobuliform Bilateral Wing Flight
# ==============================================================================
def build_spotted_eagle_ray(src_blend: Path, out_dir: Path):
    bpy.ops.wm.open_mainfile(filepath=str(src_blend))
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    mesh = max([o for o in bpy.data.objects if o.type == "MESH"], key=lambda o: len(o.data.polygons))
    bpy.context.scene.render.fps = 30
    bpy.context.view_layer.objects.active = arm

    # Reposition pectoral_L/R_01 -> 02 accurately inside the triangular eagle-ray wings (|Y|=0.045..0.213, X~+0.28)!
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    for side, s in (("L", +1.0), ("R", -1.0)):
        b1 = eb[f"pectoral_{side}_01"]
        b2 = eb[f"pectoral_{side}_02"]
        b1.parent = eb["body_00"]
        b1.use_connect = False
        b1.head = Vector((+0.28, s * 0.045, -0.012))
        b1.tail = Vector((+0.28, s * 0.130, -0.018))
        b2.parent = b1
        b2.use_connect = True
        b2.head = Vector((+0.28, s * 0.130, -0.018))
        b2.tail = Vector((+0.28, s * 0.215, -0.026))
    bpy.ops.object.mode_set(mode="OBJECT")

    # Smoothly skin the huge triangular wings (|y| > 0.042, x > 0.02) onto pectoral_L/R_01 & 02!
    for bn in ("pectoral_L_01", "pectoral_L_02", "pectoral_R_01", "pectoral_R_02"):
        if bn not in mesh.vertex_groups:
            mesh.vertex_groups.new(name=bn)
    me = mesh.data
    vgroups = {vg.index: vg.name for vg in mesh.vertex_groups}
    n_wl = n_wr = 0
    for v in me.vertices:
        x, y, z = v.co.x, v.co.y, v.co.z
        ay = abs(y)
        if x > 0.02 and ay > 0.040:
            w_wing = smoothstep01((ay - 0.040) / 0.035)
            w_out = smoothstep01((ay - 0.105) / 0.065)
            side = "L" if y > 0 else "R"
            old_w = [(vgroups[g.group], g.weight) for g in v.groups if g.weight > 1e-5]
            for vg in mesh.vertex_groups:
                vg.remove([v.index])
            for gn, wv in old_w:
                if wv * (1.0 - w_wing) > 1e-4:
                    mesh.vertex_groups[gn].add([v.index], wv * (1.0 - w_wing), "REPLACE")
            if w_wing * (1.0 - w_out) > 1e-4:
                mesh.vertex_groups[f"pectoral_{side}_01"].add([v.index], w_wing * (1.0 - w_out), "REPLACE")
            if w_wing * w_out > 1e-4:
                mesh.vertex_groups[f"pectoral_{side}_02"].add([v.index], w_wing * w_out, "REPLACE")
            if y > 0:
                n_wl += 1
            else:
                n_wr += 1
    print(f"EAGLE_RAY_WINGS_WEIGHTED L={n_wl} R={n_wr}")

    bpy.ops.object.mode_set(mode="POSE")
    q_jaw_closed, _ = convert_jaw_actions_to_quaternions(arm, "jaw_lower")
    clear_locomotion_actions(arm)

    # Verified wing flap (+Z UP!) and chordwise pitch (around World Y) axes!
    wing_axes = {}
    for side, s in (("L", +1.0), ("R", -1.0)):
        for seg in ("01", "02"):
            bn = f"pectoral_{side}_{seg}"
            pb = arm.pose.bones[bn]
            ax_up = find_verified_axis(arm, pb, world_axis_to_local(pb, Vector((1, 0, 0))), lambda t0, t1: t1.z > t0.z)
            ax_pit = world_axis_to_local(pb, Vector((0, 1, 0)))
            wing_axes[bn] = (s, ax_up, ax_pit)

    spine_order = ["spine_01", "spine_02", "spine_03", "spine_04", "spine_05"]
    spine_pitch_ax = {bn: find_verified_axis(arm, arm.pose.bones[bn], world_axis_to_local(arm.pose.bones[bn], Vector((0, 1, 0))), lambda t0, t1: t1.z > t0.z) for bn in spine_order}
    spine_yaw_ax = {bn: find_verified_axis(arm, arm.pose.bones[bn], world_axis_to_local(arm.pose.bones[bn], Vector((0, 0, 1))), lambda t0, t1: t1.y > t0.y) for bn in spine_order}

    pb_j = arm.pose.bones["jaw_lower"]
    ax_jaw = find_verified_axis(arm, pb_j, world_axis_to_local(pb_j, Vector((0, 1, 0))), lambda t0, t1: t1.z < t0.z, q_jaw_closed)
    pb_root = arm.pose.bones["root"]
    ax_rp, ax_rr, ax_ry = get_root_axes(arm, pb_root, "body_00", "spine_05")
    root_loc_z = (pb_root.bone.matrix_local.to_3x3().inverted() @ Vector((0, 0, 1))).normalized()

    n_frames = 78  # 2.6 s = 0.38 Hz soaring mobuliform flight!
    turn_r = 1.15
    x_com = 0.16
    bank_deg = 24.0
    x_split = float(arm.data.bones["spine_01"].head_local.x)
    root_lead = (x_split - x_com) / turn_r
    bone_arc = {}
    for bn in spine_order:
        bd = arm.data.bones[bn]
        ell = abs(float(bd.head_local.x - bd.tail_local.x))
        bone_arc[bn] = ell / turn_r

    for mode in ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend"):
        td = +1.0 if mode == "TurnLeft" else (-1.0 if mode == "TurnRight" else 0.0)
        pd = +1.0 if mode == "Ascend" else (-1.0 if mode == "Descend" else 0.0)
        act = bpy.data.actions.new(mode)
        arm.animation_data.action = act
        for fr in range(1, n_frames + 2):
            th = 2.0 * math.pi * (fr - 1) / float(n_frames)
            for pb in arm.pose.bones:
                pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
                pb.location = Vector((0, 0, 0))

            # Subtle counter-phase body heave during wing downstroke
            pb_root.location = root_loc_z * (-0.008 * math.sin(th))
            q_pitch_bob = Quaternion(ax_rp, math.radians(2.2 * math.cos(th) + 16.0 * pd))
            if td != 0.0:
                pb_root.rotation_quaternion = Quaternion(ax_ry, +td * root_lead) @ Quaternion(ax_rr, math.radians(-bank_deg * td)) @ q_pitch_bob
            else:
                pb_root.rotation_quaternion = q_pitch_bob

            # MOBULIFORM BILATERAL VERTICAL WING FLIGHT (inner + 65-deg lagged soaring wingtip + chordwise twist!)
            for side, s in (("L", +1.0), ("R", -1.0)):
                # Outer wing gets slightly larger stroke on banked turn!
                turn_boost = 1.12 if (td != 0.0 and (s * td) < 0) else (0.86 if (td != 0.0 and (s * td) > 0) else 1.0)
                asc_boost = 1.12 if pd > 0 else (0.82 if pd < 0 else 1.0)
                sc_w = turn_boost * asc_boost
                _, ax_u1, ax_p1 = wing_axes[f"pectoral_{side}_01"]
                _, ax_u2, ax_p2 = wing_axes[f"pectoral_{side}_02"]
                ang1 = math.radians(2.0 + 30.0 * sc_w * math.sin(th))
                pit1 = math.radians(10.0 * math.cos(th))
                ang2 = math.radians(28.0 * sc_w * math.sin(th - 1.15))  # ~66 deg soaring tip lag!
                pit2 = math.radians(8.0 * math.cos(th - 1.15))
                arm.pose.bones[f"pectoral_{side}_01"].rotation_quaternion = Quaternion(ax_u1, ang1) @ Quaternion(ax_p1, pit1)
                arm.pose.bones[f"pectoral_{side}_02"].rotation_quaternion = Quaternion(ax_u2, ang2) @ Quaternion(ax_p2, pit2)

            # Long slender whip tail trails sleekly & calmly behind disk (max ~6 deg total gentle trail!)
            for si, bn in enumerate(spine_order):
                u_t = si / float(len(spine_order) - 1)
                ang_p = math.radians((0.8 + 1.4 * u_t) * math.sin(th - 1.2 - 0.85 * u_t))
                q_p = Quaternion(spine_pitch_ax[bn], ang_p)
                if td != 0.0:
                    q_y = Quaternion(spine_yaw_ax[bn], +td * bone_arc[bn] * (0.65 + 0.5 * u_t))
                    arm.pose.bones[bn].rotation_quaternion = q_y @ q_p
                else:
                    arm.pose.bones[bn].rotation_quaternion = q_p

            arm.pose.bones["jaw_lower"].rotation_quaternion = q_jaw_closed @ Quaternion(ax_jaw, math.radians(0.6 + 2.0 * 0.5 * (1.0 - math.cos(th))))

            for pb in arm.pose.bones:
                pb.keyframe_insert(data_path="rotation_quaternion", frame=fr)
            pb_root.keyframe_insert(data_path="location", frame=fr)
        set_linear_fcurves(act)

    meta = {
        "species": "spotted_eagle_ray",
        "display_name": "Spotted Eagle Ray (斑点鹰鳐)",
        "locomotion_mode": "mobuliform_wing_flight",
        "can_station_hold": False,
        "station_hold_type": "current_glide_or_brief_rest",
        "ventilation_mode": "buccal_pump",
        "jaw_cruise_gape_deg": 0.6,
        "jaw_breath_amp_deg": 2.0,
        "jaw_breath_hz": 0.38,
        "base_period_s": 2.6,
        "base_tbf_hz": 0.38,
        "stride_length_bl": 0.85,
        "speed_bl_s": {"min": 0.20, "cruise": 0.90, "burst": 3.50},
        "wavelength_bl": 1.00,
        "turn_radius_bl": {"min_tight": 0.55, "clip_max_curve": turn_r, "cruise": 1.40},
        "com_x": x_com,
        "max_bank_deg": bank_deg,
        "evidence_doc": "evidence/spotted_eagle_ray.md",
    }
    return finalize_and_cold_export(arm, mesh, "spotted_eagle_ray", out_dir, ("Swim", "TurnLeft", "TurnRight", "Ascend", "Descend", "JawClosed", "JawOpen", "JawWide"), meta)


BUILDERS = {
    "great_white_shark": build_great_white_shark,
    "electric_eel": build_electric_eel,
    "ocean_sunfish": build_ocean_sunfish,
    "pacific_halibut": build_pacific_halibut,
    "spotted_eagle_ray": build_spotted_eagle_ray,
}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--species", required=True, choices=sorted(BUILDERS.keys()))
    ap.add_argument("--src-blend", required=True, type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    args = ap.parse_args(argv)
    BUILDERS[args.species](args.src_blend, args.out_dir)


if __name__ == "__main__":
    main()
