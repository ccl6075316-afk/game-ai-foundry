#!/usr/bin/env python3
"""
Full 84-Species Automated Biomechanical & Visual-Defect Audit (SOP v2.4).
Evaluates EVERY species' real deformed mesh in Blender 5.0.1 across the full `Swim` cycle:
  1. Finds the TWO peak-excursion frames (left max & right max of posterior body/tail).
  2. Measures midline smoothness / curvature jump / flank-width bulge-or-pinch at both peaks.
  3. Measures exact pectoral fin geometry (length/BL), lateral excursion (swing/BL),
     beat frequency (Hz), peak tip linear speed (BL/s), peak angular speed (deg/s),
     left-right symmetry, and inward belly-clip risk.
  4. Summarizes wavelength, head/tail p2p%, jaw gape, eye slip, and flags every anomaly!
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

PILOTS_DIR = Path("/Users/czl/projects/game-ai-foundry/work/sop-v38-validation-20261203/swim_pilots")
OUT_JSON = PILOTS_DIR / "audit_all_84_report.json"

# Species whose primary propulsion is NOT lateral horizontal BCF body wave
NON_LATERAL_BCF = {
    "ocean_sunfish",      # Dorsal/anal lift-flapping
    "pacific_halibut",    # Vertical dorso-ventral wave
    "spotted_eagle_ray",  # Mobuliform pectoral wing flight
    "skye_manta",         # Mobuliform pectoral wing flight
    "loggerhead",         # Sea turtle foreflipper flight
    "humpback_whale",     # Vertical fluke propulsion
    "blue_whale",         # Vertical fluke propulsion
    "fin_whale",          # Vertical fluke propulsion
    "electric_eel",       # Ventral anal-fin Gymnotiform ribbon
}


def find_pec_bones(arm_obj):
    out = []
    for b in arm_obj.data.bones:
        bl = b.name.lower()
        if any(k in bl for k in ("bodyframe", "auxp", "tip")):
            continue
        if ("pectoral" in bl or "wing1" in bl or "shoulder." in bl):
            out.append(b.name)
    return sorted(out)


def audit_one(sp_dir: Path) -> dict:
    sp = sp_dir.name
    blend_p = sp_dir / "fish.blend"
    meta_p = sp_dir / "locomotion_meta.json"
    stats_p = sp_dir / "swim_stats.json"
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
    stats = json.loads(stats_p.read_text()) if stats_p.exists() else {}

    bpy.ops.wm.open_mainfile(filepath=str(blend_p))
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    if not arms or not meshes:
        return {"species": sp, "error": "missing arm or mesh"}
    arm = arms[0]
    mesh = max(meshes, key=lambda o: len(o.data.polygons))
    if "Swim" not in bpy.data.actions:
        return {"species": sp, "error": "no Swim action"}

    act = bpy.data.actions["Swim"]
    if arm.animation_data is None:
        arm.animation_data_create()
    arm.animation_data.action = act
    fps = float(bpy.context.scene.render.fps or 30)
    f0 = int(round(act.frame_range[0]))
    f1 = int(round(act.frame_range[1]))
    n_fr = max(1, f1 - f0)
    period_s = n_fr / fps

    # Determine native forward axis & body length L
    fwd_str = meta.get("native_forward_axis", "+X")
    # Rest pose vertices
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.rotation_euler = (0, 0, 0)
        pb.location = (0, 0, 0)
    arm.animation_data.action = None
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ev0 = mesh.evaluated_get(deps)
    m0 = ev0.to_mesh()
    co_rest = np.array([v.co[:] for v in m0.vertices], dtype=np.float64)
    ev0.to_mesh_clear()

    if fwd_str == "-Y":
        long_axis, lat_axis, up_axis, sign_fwd = 1, 0, 2, -1.0
    elif fwd_str == "-X":
        long_axis, lat_axis, up_axis, sign_fwd = 0, 1, 2, -1.0
    else:
        long_axis, lat_axis, up_axis, sign_fwd = 0, 1, 2, +1.0

    l_coords = co_rest[:, long_axis] * sign_fwd
    l_max, l_min = float(l_coords.max()), float(l_coords.min())
    L = max(1e-4, l_max - l_min)
    s_rest = (l_max - l_coords) / L  # 0 at snout, 1 at tail

    # Exclude pectoral/pelvic/dorsal/anal fin vertices so midline & flank distortion strictly measure TRUE TRUNK+TAIL!
    vgroups = {vg.index: vg.name for vg in mesh.vertex_groups}
    fin_exclude_keys = ("pectoral", "pelvic", "wing", "shoulder", "flipper", "dorsal", "anal", "adipose", "finlet")
    trunk_mask = np.ones(len(co_rest), dtype=bool)
    for vi, v in enumerate(mesh.data.vertices):
        fin_w = sum(
            g.weight for g in v.groups
            if any(k in vgroups.get(g.group, "").lower() for k in fin_exclude_keys)
        )
        if fin_w > 0.25:
            trunk_mask[vi] = False
    if trunk_mask.sum() < 50:
        trunk_mask[:] = True

    z_span = float(co_rest[trunk_mask, up_axis].max() - co_rest[trunk_mask, up_axis].min())
    z_mid = float(np.median(co_rest[trunk_mask, up_axis]))
    body_band = trunk_mask & (np.abs(co_rest[:, up_axis] - z_mid) < 0.35 * z_span)

    n_st = 16
    st_edges = np.linspace(0.04, 0.96, n_st + 1)
    st_masks = []
    rest_widths = []
    for i in range(n_st):
        m = body_band & (s_rest >= st_edges[i]) & (s_rest < st_edges[i + 1])
        if m.sum() < 4:
            m = trunk_mask & (s_rest >= st_edges[i]) & (s_rest < st_edges[i + 1])
        st_masks.append(m)
        if m.sum() >= 2:
            ys = co_rest[m, lat_axis]
            rest_widths.append(float(ys.max() - ys.min()) / L)
        else:
            rest_widths.append(0.0)

    # Pectoral bone rest geometry
    pec_bones = find_pec_bones(arm)
    pec_info = {}
    for bn in pec_bones:
        b = arm.data.bones[bn]
        blen = float((b.tail_local - b.head_local).length) / L
        ry = abs(float(b.tail_local[lat_axis])) / L
        pec_info[bn] = {"len_bl": blen, "rest_lat_bl": ry, "tips": [], "rots": []}

    # Sample 24 evenly spaced frames across Swim cycle
    arm.animation_data.action = act
    n_samp = 24
    sample_frames = [f0 + int(round(i * n_fr / n_samp)) for i in range(n_samp)]
    dt = period_s / n_samp

    midlines = []      # [n_samp, n_st] lateral center in BL
    widths_all = []    # [n_samp, n_st] lateral width in BL

    for fr in sample_frames:
        bpy.context.scene.frame_set(fr)
        ev = mesh.evaluated_get(deps)
        em = ev.to_mesh()
        co = np.array([v.co[:] for v in em.vertices], dtype=np.float64)
        ev.to_mesh_clear()

        ml = []
        wd = []
        for m in st_masks:
            if m.sum() >= 2:
                ys = co[m, lat_axis]
                ml.append(0.5 * float(ys.max() + ys.min()) / L)
                wd.append(float(ys.max() - ys.min()) / L)
            else:
                ml.append(0.0)
                wd.append(0.0)
        midlines.append(ml)
        widths_all.append(wd)

        for bn in pec_bones:
            pb = arm.pose.bones[bn]
            tip_w = arm.matrix_world @ pb.tail
            pec_info[bn]["tips"].append(np.array([tip_w.x, tip_w.y, tip_w.z], dtype=np.float64) / L)
            q = pb.rotation_quaternion if pb.rotation_mode == "QUATERNION" else pb.rotation_euler.to_quaternion()
            pec_info[bn]["rots"].append(q.copy())

    midlines = np.array(midlines)     # (n_samp, n_st)
    widths_all = np.array(widths_all) # (n_samp, n_st)

    # Tail & snout p2p amplitude (% BL)
    snout_p2p = float((midlines[:, 0].max() - midlines[:, 0].min()) * 100.0)
    mid_p2p = float((midlines[:, n_st // 2].max() - midlines[:, n_st // 2].min()) * 100.0)
    tail_p2p = float((midlines[:, -1].max() - midlines[:, -1].min()) * 100.0)

    # Find the TWO peak-excursion frames (left max & right max of tail station)
    idx_pos = int(np.argmax(midlines[:, -1]))
    idx_neg = int(np.argmin(midlines[:, -1]))
    fr_pos = sample_frames[idx_pos]
    fr_neg = sample_frames[idx_neg]
    tail_pos_pct = float(midlines[idx_pos, -1] * 100.0)
    tail_neg_pct = float(midlines[idx_neg, -1] * 100.0)
    lr_tail_asym_pct = abs(abs(tail_pos_pct) - abs(tail_neg_pct))

    # Measure curvature smoothness & posterior flank width distortion at BOTH peak frames!
    ds = float(st_edges[1] - st_edges[0])
    max_curv_deg = 0.0
    max_curv_station = 0.0
    max_width_distort_pct = 0.0
    max_width_station = 0.0
    for idx in (idx_pos, idx_neg):
        ml = midlines[idx]
        # Segment slope angles along midline (stations 2..n_st-1)
        slopes = [math.degrees(math.atan2(ml[i + 1] - ml[i], ds)) for i in range(n_st - 1)]
        for i in range(1, len(slopes)):
            d_ang = abs(slopes[i] - slopes[i - 1])
            s_loc = 0.5 * (st_edges[i + 1] + st_edges[i])
            if d_ang > max_curv_deg:
                max_curv_deg = d_ang
                max_curv_station = s_loc
        # Posterior flank width distortion (s in [0.45, 0.85], where rest width > 0.03 BL)
        for i in range(n_st):
            s_loc = 0.5 * (st_edges[i] + st_edges[i + 1])
            if 0.45 <= s_loc <= 0.85 and rest_widths[i] > 0.03:
                rel_chg = abs(widths_all[idx, i] - rest_widths[i]) / rest_widths[i] * 100.0
                if rel_chg > max_width_distort_pct:
                    max_width_distort_pct = rel_chg
                    max_width_station = s_loc

    # Pectoral fin metrics (geometry, excursion, beat frequency, angular & linear speed, symmetry, clip)
    pec_summary = {}
    max_pec_len = 0.0
    max_pec_swing_bl = 0.0
    max_pec_tip_spd = 0.0
    max_pec_ang_spd = 0.0
    pec_beat_hz = 0.0
    pec_clip_bl = 0.0
    pec_lat_maxs = []
    for bn, info in pec_info.items():
        tips = np.array(info["tips"])  # (n_samp, 3) in BL
        lats = np.abs(tips[:, lat_axis])
        rest_l = info["rest_lat_bl"]
        min_l, max_l = float(lats.min()), float(lats.max())
        swing_l = max_l - min_l
        pec_lat_maxs.append(max_l)
        # 3D tip linear speed (BL/s)
        d_tips = np.linalg.norm(np.roll(tips, -1, axis=0) - tips, axis=1) / dt
        peak_tip_spd = float(d_tips.max())
        # Angular speed (deg/s) from consecutive pose quaternions
        rots = info["rots"]
        ang_spds = []
        for i in range(n_samp):
            q0 = rots[i]
            q1 = rots[(i + 1) % n_samp]
            dot = min(1.0, abs(q0.dot(q1)))
            ang_deg = math.degrees(2.0 * math.acos(dot))
            ang_spds.append(ang_deg / dt)
        peak_ang_spd = float(max(ang_spds)) if ang_spds else 0.0
        # Dominant harmonic of lateral excursion via FFT -> beat frequency (Hz)
        sig = lats - lats.mean()
        if float(np.std(sig)) > 1e-4:
            spec = np.abs(np.fft.rfft(sig))
            spec[0] = 0.0
            dom_k = int(np.argmax(spec))
            hz = dom_k / period_s
        else:
            dom_k, hz = 0, 0.0

        max_pec_len = max(max_pec_len, info["len_bl"])
        max_pec_swing_bl = max(max_pec_swing_bl, swing_l)
        max_pec_tip_spd = max(max_pec_tip_spd, peak_tip_spd)
        max_pec_ang_spd = max(max_pec_ang_spd, peak_ang_spd)
        pec_beat_hz = max(pec_beat_hz, hz)
        pec_clip_bl = max(pec_clip_bl, max(0.0, rest_l - min_l))
        pec_summary[bn] = {
            "len_bl": round(info["len_bl"], 3),
            "rest_lat_bl": round(rest_l, 3),
            "min_lat_bl": round(min_l, 3),
            "max_lat_bl": round(max_l, 3),
            "swing_bl": round(swing_l, 3),
            "dom_k": dom_k,
            "beat_hz": round(hz, 2),
            "peak_tip_spd_bl_s": round(peak_tip_spd, 2),
            "peak_ang_spd_deg_s": round(peak_ang_spd, 1),
        }

    pec_lr_asym_bl = (max(pec_lat_maxs) - min(pec_lat_maxs)) if len(pec_lat_maxs) >= 2 else 0.0

    # Classify flags cleanly
    flags = []
    mode_str = str(meta.get("locomotion_mode", ""))
    is_labriform = ("labriform" in mode_str) or ("mobuliform" in mode_str) or ("foreflipper" in mode_str) or (sp in ("blue_tang", "flame_angelfish", "longnose_butterflyfish", "discus", "humphead_wrasse", "clownfish", "bluegill", "lionfish"))

    if sp not in NON_LATERAL_BCF:
        # 1) Body kink / sharp bend at peak excursion
        if max_curv_deg >= 14.5:
            flags.append(f"PEAK_KINK(dAng={max_curv_deg:.1f}deg@s={max_curv_station:.2f})")
        elif max_curv_deg >= 11.5:
            flags.append(f"WARN_CURV(dAng={max_curv_deg:.1f}deg@s={max_curv_station:.2f})")
        # 2) Head-to-tail seesaw check
        if tail_p2p > 1.0 and (snout_p2p / tail_p2p) > 0.25:
            flags.append(f"HEAD_WAG(snout={snout_p2p:.1f}%/tail={tail_p2p:.1f}%)")
        # 3) Tail excursion sanity
        if tail_p2p > 24.0:
            flags.append(f"TAIL_WIDE({tail_p2p:.1f}%BL)")
        elif tail_p2p < 10.0:
            flags.append(f"TAIL_STIFF({tail_p2p:.1f}%BL)")
        # 4) Left/Right peak asymmetry
        if lr_tail_asym_pct > 2.2:
            flags.append(f"TAIL_LR_ASYM({lr_tail_asym_pct:.1f}%BL)")
        # 5) Posterior flank width distortion (pinch/bulge)
        if max_width_distort_pct > 28.0:
            flags.append(f"FLANK_DISTORT({max_width_distort_pct:.0f}%@s={max_width_station:.2f})")

    # 6) Long pectoral fin over-flapping / fast-beating check!
    if pec_bones and sp not in ("spotted_eagle_ray", "skye_manta", "loggerhead", "humpback_whale", "blue_whale", "fin_whale"):
        if max_pec_len >= 0.17 and not is_labriform:
            if max_pec_swing_bl >= 0.068 or pec_beat_hz >= 0.90 or max_pec_tip_spd >= 0.36:
                flags.append(f"LONG_PEC_FAST_OR_WIDE(L={max_pec_len:.2f}BL,sw={max_pec_swing_bl:.3f}BL,hz={pec_beat_hz:.2f},v={max_pec_tip_spd:.2f}BL/s)")
        elif max_pec_tip_spd >= 0.55 and not is_labriform:
            flags.append(f"PEC_TIP_FAST(v={max_pec_tip_spd:.2f}BL/s,ang={max_pec_ang_spd:.0f}d/s,hz={pec_beat_hz:.2f})")
        elif max_pec_ang_spd >= 175.0 and not is_labriform:
            flags.append(f"PEC_ANG_FAST(ang={max_pec_ang_spd:.0f}d/s,hz={pec_beat_hz:.2f})")
        if pec_lr_asym_bl >= 0.025:
            flags.append(f"PEC_LR_ASYM({pec_lr_asym_bl*100:.1f}%BL)")
        if pec_clip_bl >= 0.015:
            flags.append(f"PEC_INWARD_DIP({pec_clip_bl*100:.1f}%BL)")
        if max_pec_len >= 0.05 and max_pec_swing_bl < 0.003 and max_pec_ang_spd < 2.0:
            flags.append("PEC_FROZEN")

    return {
        "species": sp,
        "display_name": meta.get("display_name", sp),
        "mode": mode_str,
        "period_s": round(period_s, 2),
        "peak_frames": [fr_pos, fr_neg],
        "snout_p2p_pct": round(snout_p2p, 1),
        "mid_p2p_pct": round(mid_p2p, 1),
        "tail_p2p_pct": round(tail_p2p, 1),
        "tail_peaks_pct": [round(tail_pos_pct, 1), round(tail_neg_pct, 1)],
        "max_curv_deg": round(max_curv_deg, 1),
        "max_curv_s": round(max_curv_station, 2),
        "max_flank_distort_pct": round(max_width_distort_pct, 1),
        "pec_len_bl": round(max_pec_len, 3),
        "pec_swing_bl": round(max_pec_swing_bl, 3),
        "pec_beat_hz": round(pec_beat_hz, 2),
        "pec_tip_spd_bl_s": round(max_pec_tip_spd, 2),
        "pec_ang_spd_deg_s": round(max_pec_ang_spd, 1),
        "pec_lr_asym_pct": round(pec_lr_asym_bl * 100.0, 1),
        "pec_clip_pct": round(pec_clip_bl * 100.0, 1),
        "eye_slip_mm": stats.get("eye_audit", {}).get("max_prot_slip_mm", None),
        "jaw_status": stats.get("jaw_audit", {}).get("status", "OK"),
        "flags": flags,
        "pec_details": pec_summary,
    }


def main():
    sp_dirs = sorted([
        d for d in PILOTS_DIR.iterdir()
        if d.is_dir() and (d / "fish.blend").exists() and (d / f"{d.name}.glb").exists()
    ])
    results = []
    for d in sp_dirs:
        r = audit_one(d)
        results.append(r)
        if r.get("flags"):
            print(f"FLAG  {r['species']:24s} | T={r['period_s']:4.2f}s | tail={r['tail_p2p_pct']:4.1f}% dAng={r['max_curv_deg']:4.1f}d | pecL={r['pec_len_bl']:.2f} sw={r['pec_swing_bl']:.3f} hz={r['pec_beat_hz']:.2f} v={r['pec_tip_spd_bl_s']:.2f} ang={r['pec_ang_spd_deg_s']:5.1f} | {r['flags']}")
    OUT_JSON.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    flagged = [r for r in results if r.get("flags")]
    print(f"\nAUDIT_84_DONE total={len(results)} flagged={len(flagged)} clean={len(results)-len(flagged)}")


if __name__ == "__main__":
    main()
