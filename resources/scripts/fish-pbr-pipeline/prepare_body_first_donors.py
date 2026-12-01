#!/usr/bin/env python3
"""General Body-First Multi-View Donor Preparation Pipeline (Side + Bare-Body + Top-Down + Local OBJ).

Implements the proven Foundry body-first production workflow:
  1. Register finless bare_side.png onto approved art/side.png (sub-pixel scale + shift via NCC).
  2. Extract exact finless body silhouette (BODY_TOP_PTS, BODY_BOT_PTS) and seamless padded body texture.
  3. Analyze orthographic top.png (cross-checked against local 3D .obj trunk width W/L) to extract:
       - Exact dorsal body half-width profile TOP_HW_PTS(x)
       - True 3D pectoral fin sweep length & outward bend angle (ang_out) from Side + Top!
  4. Subtract bare body from art/side.png (plus RGB-diff for flank-overlapping pectoral fin) to extract
     exact pixel-accurate RGBA fin cutouts: dorsal, adipose/dorsal2 (if present), caudal, anal, pelvic, pectoral.
  5. Detect eye center/radius, gill line, and mouth landmarks (closed slit vs open jaw).
  6. Save visual QC montage (donors_qc.jpg) so every donor is visually verified before 3D building.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import (
    binary_closing,
    binary_dilation,
    binary_erosion,
    binary_fill_holes,
    binary_opening,
    distance_transform_edt,
    gaussian_filter,
    gaussian_filter1d,
    label,
    zoom,
)


def estimate_bg_color(rgb: np.ndarray, patch: int = 24) -> np.ndarray:
    corners = np.vstack([
        rgb[:patch, :patch].reshape(-1, 3),
        rgb[:patch, -patch:].reshape(-1, 3),
        rgb[-patch:, :patch].reshape(-1, 3),
        rgb[-patch:, -patch:].reshape(-1, 3),
    ])
    return np.median(corners, axis=0).astype(np.float32)


def extract_fg(rgb: np.ndarray, thresh: float = 16.0 / 255.0, soft_lo: float = 9.0 / 255.0, soft_hi: float = 24.0 / 255.0):
    bg = estimate_bg_color(rgb)
    dist = np.linalg.norm(rgb - bg[None, None, :], axis=2)
    fg = dist > thresh
    fg = binary_fill_holes(fg)
    # Keep largest connected component to drop dust
    lbl, n = label(fg)
    if n > 1:
        counts = np.bincount(lbl.ravel())
        counts[0] = 0
        fg = lbl == int(np.argmax(counts))
    soft_alpha = np.clip((dist - soft_lo) / max(soft_hi - soft_lo, 1e-6), 0.0, 1.0)
    return fg, soft_alpha, bg, dist


def bbox_of(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return (0, 0, 0, 0)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def measure_obj_trunk_width(obj_path: Path | None) -> dict[str, Any] | None:
    """Measure the EXACT fin-free top-view longitudinal width profile W_obj(s in [0..1]) directly from local .obj!

    Rasterizes ONLY the pectoral-free upper-dorsal half of the .obj (z > z_mid + 0.05*H) onto an orthographic
    (X, Y) top-view grid so outstretched pectoral & pelvic fins are 100% excluded, AND measures the true
    exact body silhouette width from caudal peduncle to snout tip!
    """
    if obj_path is None or not obj_path.exists():
        return None
    pts = []
    faces = []
    with obj_path.open("r", errors="ignore") as f:
        for line in f:
            if line.startswith("v "):
                parts = line.split()
                if len(parts) >= 4:
                    pts.append((float(parts[1]), float(parts[2]), float(parts[3])))
            elif line.startswith("f "):
                idx = [int(p.split("/")[0]) - 1 for p in line.split()[1:]]
                for k in range(1, len(idx) - 1):
                    faces.append((idx[0], idx[k], idx[k + 1]))
    if len(pts) < 50:
        return None
    V = np.asarray(pts, dtype=np.float64)
    spans = V.max(axis=0) - V.min(axis=0)
    w_ax, h_ax, l_ax = [int(i) for i in np.argsort(spans)]
    L = float(spans[l_ax])
    if L < 1e-6:
        return None
    X = (V[:, l_ax] - V[:, l_ax].min()) / L  # 0..1 along total fish length
    w_center = float(np.median(V[:, w_ax]))
    Y = (V[:, w_ax] - w_center) / L
    h_min, h_max = float(V[:, h_ax].min()), float(V[:, h_ax].max())
    H_span = max(1e-6, h_max - h_min)
    Z = (V[:, h_ax] - 0.5 * (h_min + h_max)) / H_span  # -0.5..+0.5

    # Orient so head (wider anterior half) is toward X -> 1.0
    if np.percentile(np.abs(Y[X < 0.35]), 90) > np.percentile(np.abs(Y[X > 0.65]), 90):
        X = 1.0 - X

    # Orient Z so dorsal (pectoral-free upper half) is +Z BEFORE extracting top-view width!
    mid_z = (X >= 0.45) & (X <= 0.80)
    Z_ori = Z.copy()
    if np.any(mid_z & (Z_ori > 0.0)) and np.any(mid_z & (Z_ori <= 0.0)):
        if np.percentile(np.abs(Y[mid_z & (Z_ori > 0.0)]), 96) > np.percentile(np.abs(Y[mid_z & (Z_ori <= 0.0)]), 96):
            Z_ori = -Z_ori

    # Measure EXACT species-faithful top-down body silhouette via 200 X-stations:
    # 1) `w_all`: full triangle-edge outer width (includes pectoral spikes in mid-body, exact in fin-free head & peduncle)
    # 2) `w_upper`: dorsal/mid-trunk edges (Z_ori > -0.02, 100% pectoral/pelvic-free!) -> preserves EACH species' OWN true
    #    top-view curve (plump front-mid for bass/carp, slender torpedo for anchovy, disc-oval for blue_tang) with ZERO straight-line flattening!
    T_arr = np.asarray(faces, dtype=np.int32)
    edges = np.vstack([T_arr[:, [0, 1]], T_arr[:, [1, 2]], T_arr[:, [2, 0]]])
    ex0, ex1 = X[edges[:, 0]], X[edges[:, 1]]
    ey0, ey1 = np.abs(Y[edges[:, 0]]), np.abs(Y[edges[:, 1]])
    ez0, ez1 = Z_ori[edges[:, 0]], Z_ori[edges[:, 1]]
    up_edge = (ez0 > -0.02) & (ez1 > -0.02)

    u_dense = np.linspace(0.002, 0.998, 200)
    w_all = np.zeros(200, dtype=np.float64)
    w_upper = np.zeros(200, dtype=np.float64)
    for i, uc in enumerate(u_dense):
        m_e = ((ex0 <= uc) & (ex1 >= uc)) | ((ex1 <= uc) & (ex0 >= uc))
        if np.any(m_e):
            dx_e = ex1[m_e] - ex0[m_e]
            t_e = np.where(np.abs(dx_e) > 1e-8, (uc - ex0[m_e]) / dx_e, 0.0)
            w_all[i] = float(2.0 * np.max(ey0[m_e] + t_e * (ey1[m_e] - ey0[m_e])))
        elif i > 0:
            w_all[i] = w_all[i - 1]
        m_u = m_e & up_edge
        if np.any(m_u):
            dx_u = ex1[m_u] - ex0[m_u]
            t_u = np.where(np.abs(dx_u) > 1e-8, (uc - ex0[m_u]) / dx_u, 0.0)
            w_upper[i] = float(2.0 * np.max(ey0[m_u] + t_u * (ey1[m_u] - ey0[m_u])))
        elif i > 0:
            w_upper[i] = w_upper[i - 1]

    # Calibrate `w_upper` to full-section max width using fin-free anchor zones (rear peduncle [0.24..0.38] & head [0.80..0.94])
    fin_free_m = (((u_dense >= 0.24) & (u_dense <= 0.38)) | ((u_dense >= 0.80) & (u_dense <= 0.94))) & (w_upper > 1e-4)
    if np.sum(fin_free_m) >= 10:
        scale_up = float(np.clip(np.median(w_all[fin_free_m] / w_upper[fin_free_m]), 1.0, 1.18))
        w_torso = w_upper * scale_up
        # In guaranteed fin-free snout & rear zones, use exact w_all; in pectoral zone [0.36..0.82], take min(w_all, w_torso)
        # so real mid-body fullness is 100% preserved while pectoral blades are cleanly excluded!
        pec_zone_w = (u_dense >= 0.36) & (u_dense <= 0.84)
        w_dense = np.where(pec_zone_w, np.minimum(w_all, w_torso * 1.03), w_all)
    else:
        w_dense = w_all.copy()
    w_dense = gaussian_filter1d(w_dense, sigma=2.0, mode="nearest")
    # Preserve exact anterior snout rounding (u > 0.88) un-blurred!
    snout_m = u_dense > 0.88
    w_dense[snout_m] = 0.75 * w_all[snout_m] + 0.25 * w_dense[snout_m]

    # Find u_ped_obj: leftmost point in [0.12..0.28] where body begins (width >= 16% of max trunk width)
    w_peak = float(np.percentile(w_dense[(u_dense >= 0.38) & (u_dense <= 0.85)], 95))
    ped_cands = np.where((u_dense >= 0.12) & (u_dense <= 0.30) & (w_dense >= w_peak * 0.16))[0]
    u_ped_obj = float(u_dense[ped_cands[0]]) if len(ped_cands) else 0.18

    s_stations = np.linspace(0.0, 1.0, 40)
    u_stations = u_ped_obj + s_stations * (0.997 - u_ped_obj)
    w_smooth = np.interp(u_stations, u_dense, w_dense)
    w_smooth[0] = float(np.clip(w_smooth[0], 0.008, w_peak * 0.28))
    w_smooth[-1] = float(np.clip(w_smooth[-1], 0.010, w_peak * 0.42))

    # Measure real vertical cross-section egg asymmetry (`egg_skew`) in anterior head/cheek (X in [0.72..0.88], pectoral-free!)
    egg_skew = 0.0
    h_sel = (X >= 0.72) & (X <= 0.88)
    if np.sum(h_sel) >= 40:
        zs_h, ys_h = Z_ori[h_sel], np.abs(Y[h_sel])
        z_lo_h, z_hi_h = float(np.percentile(zs_h, 5)), float(np.percentile(zs_h, 95))
        z_mid_h = 0.5 * (z_lo_h + z_hi_h)
        z_half_h = max(0.02, 0.5 * (z_hi_h - z_lo_h))
        z_rel_h = (zs_h - z_mid_h) / z_half_h
        m_up = (z_rel_h >= 0.35) & (z_rel_h <= 0.78)
        m_dn = (z_rel_h >= -0.78) & (z_rel_h <= -0.35)
        m_md = np.abs(z_rel_h) <= 0.25
        if np.sum(m_up) >= 6 and np.sum(m_dn) >= 6 and np.sum(m_md) >= 6:
            w_up = float(np.percentile(ys_h[m_up], 90))
            w_dn = float(np.percentile(ys_h[m_dn], 90))
            w_md = max(1e-4, float(np.percentile(ys_h[m_md], 90)))
            egg_skew = float(np.clip((w_dn - w_up) / w_md, -0.14, 0.26))

    return {
        "W_trunk_max_over_L": round(float(w_smooth.max()), 4),
        "u_ped_obj": round(u_ped_obj, 4),
        "H_bbox_over_L": round(float(H_span / L), 4),
        "W_bbox_over_L": round(float(spans[w_ax] / L), 4),
        "egg_skew": round(egg_skew, 4),
        "s_stations": [round(float(v), 4) for v in s_stations],
        "w_over_L_profile": [round(float(v), 4) for v in w_smooth],
    }


def register_bare_to_side(
    side_rgb: np.ndarray,
    side_fg: np.ndarray,
    bare_rgb: np.ndarray,
    bare_fg: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Register bare_side.png onto side.png canvas with sub-pixel scale + translation via multi-scale NCC."""
    Hs, Ws = side_rgb.shape[:2]
    Hb, Wb = bare_rgb.shape[:2]
    sx0, sy0, sx1, sy1 = bbox_of(side_fg)
    bx0, by0, bx1, by1 = bbox_of(bare_fg)

    # Initial estimate:
    # If canvas shapes are identical and snout right-edges are very close, start near scale=1.0!
    same_shape = (Hs == Hb and Ws == Wb)
    # Estimate body height in side_fg around the anterior-mid head/trunk (excluding dorsal/pelvic fins roughly)
    side_w = sx1 - sx0
    bare_w = bx1 - bx0
    bare_h = by1 - by0

    # Measure side_fg vertical center at snout-adjacent region (rightmost 15% of side_fg, fin-free!)
    snout_zone_s = side_fg[:, max(0, sx1 - int(0.14 * side_w)):sx1]
    snout_ys_s = np.where(snout_zone_s)[0]
    cy_snout_s = float(np.mean(snout_ys_s)) if len(snout_ys_s) else 0.5 * (sy0 + sy1)

    snout_zone_b = bare_fg[:, max(0, bx1 - int(0.18 * bare_w)):bx1]
    snout_ys_b = np.where(snout_zone_b)[0]
    cy_snout_b = float(np.mean(snout_ys_b)) if len(snout_ys_b) else 0.5 * (by0 + by1)

    # Also measure vertical span in the head/snout zone (x in [sx1 - 0.16*side_w .. sx1 - 0.04*side_w])
    # which has ZERO dorsal/anal/caudal fins on almost all fish!
    def head_band_stats(fg_m, x1_m, span_w):
        xa = max(0, int(x1_m - 0.16 * span_w))
        xb = max(xa + 4, int(x1_m - 0.04 * span_w))
        cols = fg_m[:, xa:xb]
        hs = cols.sum(axis=0)
        ys_mid = []
        for c in range(cols.shape[1]):
            ys = np.where(cols[:, c])[0]
            if len(ys):
                ys_mid.append(0.5 * (ys[0] + ys[-1]))
        return float(np.median(hs[hs > 0])) if np.any(hs > 0) else 50.0, float(np.median(ys_mid)) if ys_mid else 0.0

    # Luma images for fast NCC registration
    def to_luma(img):
        return (0.299 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.114 * img[:, :, 2]).astype(np.float32)

    s_luma = to_luma(side_rgb)
    b_luma = to_luma(bare_rgb)
    # Gradient magnitude is even more robust to slight lighting shifts!
    def grad_mag(lu):
        gy, gx = np.gradient(gaussian_filter(lu, 1.0))
        return np.hypot(gx, gy)

    s_feat = grad_mag(s_luma)
    b_feat = grad_mag(b_luma)

    # Crop bare_fg tightly for template matching
    b_crop_fg = bare_fg[by0:by1, bx0:bx1]
    b_crop_lu = b_luma[by0:by1, bx0:bx1]
    b_crop_gr = b_feat[by0:by1, bx0:bx1]

    # Candidate initial scale
    if same_shape:
        # img2img strength=0.25 locks the exact pixel grid; only allow tiny refinement!
        scale_candidates = np.linspace(0.985, 1.015, 13)
    else:
        # Estimate scale from bare_w vs typical body_len/total_len ratio (0.76..0.90)
        est_s = (0.83 * side_w) / max(bare_w, 1)
        scale_candidates = np.linspace(est_s * 0.80, est_s * 1.25, 19)

    def eval_transform(scale: float, dx_snout: float, dy_center: float, step: int = 2) -> float:
        # Map bare crop coords (x_c, y_c) -> side coords:
        # right edge of bare crop (bare_w) maps to sx1 + dx_snout
        # vertical center of bare snout maps to cy_snout_s + dy_center
        x0_t = (sx1 + dx_snout) - bare_w * scale
        y0_t = (cy_snout_s + dy_center) - (cy_snout_b - by0) * scale

        # Sample interior of bare_fg excluding the leftmost 15% (peduncle/caudal color transition)
        ys_c = np.arange(2, bare_h - 2, step)
        xs_c = np.arange(int(0.15 * bare_w), bare_w - 2, step)
        yy_c, xx_c = np.meshgrid(ys_c, xs_c, indexing="ij")
        m = b_crop_fg[yy_c, xx_c]
        if np.sum(m) < 40:
            return -1e9
        yy_s = np.round(y0_t + yy_c[m] * scale).astype(np.int32)
        xx_s = np.round(x0_t + xx_c[m] * scale).astype(np.int32)
        inb = (yy_s >= 0) & (yy_s < Hs) & (xx_s >= 0) & (xx_s < Ws)
        if np.mean(inb) < 0.85:
            return -1e9
        yy_s, xx_s = yy_s[inb], xx_s[inb]
        # Mask overlap penalty: bare body MUST lie inside side_fg!
        fg_cover = float(np.mean(side_fg[yy_s, xx_s]))
        if fg_cover < 0.85:
            return -1.0 + fg_cover

        v_b_lu = b_crop_lu[yy_c[m][inb], xx_c[m][inb]]
        v_s_lu = s_luma[yy_s, xx_s]
        v_b_gr = b_crop_gr[yy_c[m][inb], xx_c[m][inb]]
        v_s_gr = s_feat[yy_s, xx_s]

        def ncc(a, b):
            a0 = a - a.mean()
            b0 = b - b.mean()
            denom = float(np.linalg.norm(a0) * np.linalg.norm(b0))
            return float(np.dot(a0, b0) / denom) if denom > 1e-8 else 0.0

        return 0.55 * ncc(v_b_lu, v_s_lu) + 0.30 * ncc(v_b_gr, v_s_gr) + 0.15 * fg_cover

    # Coarse search
    best_score = -1e9
    best_params = (1.0, 0.0, 0.0)
    for sc in scale_candidates:
        for dx in (-12.0, -6.0, 0.0, 6.0, 12.0):
            for dy in (-16.0, -8.0, 0.0, 8.0, 16.0):
                score = eval_transform(float(sc), dx, dy, step=4)
                if score > best_score:
                    best_score = score
                    best_params = (float(sc), dx, dy)

    # Medium refinement
    sc0, dx0, dy0 = best_params
    for sc in np.linspace(sc0 * 0.96, sc0 * 1.04, 13):
        for dx in np.linspace(dx0 - 6.0, dx0 + 6.0, 9):
            for dy in np.linspace(dy0 - 8.0, dy0 + 8.0, 9):
                score = eval_transform(float(sc), float(dx), float(dy), step=3)
                if score > best_score:
                    best_score = score
                    best_params = (float(sc), float(dx), float(dy))

    # Fine sub-pixel refinement
    sc0, dx0, dy0 = best_params
    for sc in np.linspace(sc0 - 0.012, sc0 + 0.012, 13):
        for dx in np.linspace(dx0 - 2.5, dx0 + 2.5, 11):
            for dy in np.linspace(dy0 - 2.5, dy0 + 2.5, 11):
                score = eval_transform(float(sc), float(dx), float(dy), step=2)
                if score > best_score:
                    best_score = score
                    best_params = (float(sc), float(dx), float(dy))

    sc_f, dx_f, dy_f = best_params
    x0_t = (sx1 + dx_f) - bare_w * sc_f
    y0_t = (cy_snout_s + dy_f) - (cy_snout_b - by0) * sc_f

    # Warp bare_rgb and bare_fg into side.png coordinate grid via bilinear interpolation
    yy_s, xx_s = np.mgrid[:Hs, :Ws].astype(np.float32)
    src_x = bx0 + (xx_s - x0_t) / sc_f
    src_y = by0 + (yy_s - y0_t) / sc_f

    in_src = (src_x >= 0.0) & (src_x <= Wb - 1.001) & (src_y >= 0.0) & (src_y <= Hb - 1.001)
    sx_c = np.clip(src_x, 0.0, Wb - 1.001)
    sy_c = np.clip(src_y, 0.0, Hb - 1.001)
    ix0 = np.floor(sx_c).astype(np.int32)
    iy0 = np.floor(sy_c).astype(np.int32)
    ix1 = np.minimum(ix0 + 1, Wb - 1)
    iy1 = np.minimum(iy0 + 1, Hb - 1)
    fx = (sx_c - ix0)[:, :, None]
    fy = (sy_c - iy0)[:, :, None]

    aligned_rgb = (
        (bare_rgb[iy0, ix0] * (1.0 - fx) + bare_rgb[iy0, ix1] * fx) * (1.0 - fy)
        + (bare_rgb[iy1, ix0] * (1.0 - fx) + bare_rgb[iy1, ix1] * fx) * fy
    )
    bg_s = estimate_bg_color(side_rgb)
    aligned_rgb = np.where(in_src[:, :, None], aligned_rgb, bg_s[None, None, :])

    fg_f = bare_fg.astype(np.float32)
    aligned_fg_f = (
        (fg_f[iy0, ix0] * (1.0 - fx[:, :, 0]) + fg_f[iy0, ix1] * fx[:, :, 0]) * (1.0 - fy[:, :, 0])
        + (fg_f[iy1, ix0] * (1.0 - fx[:, :, 0]) + fg_f[iy1, ix1] * fx[:, :, 0]) * fy[:, :, 0]
    )
    aligned_fg = in_src & (aligned_fg_f > 0.5)
    # Clip aligned_fg cleanly to side_fg (plus 1px tolerance) so bare body never extends outside approved side art!
    aligned_fg = aligned_fg & binary_dilation(side_fg, iterations=1)
    aligned_fg = binary_fill_holes(aligned_fg)

    reg_info = {
        "scale": round(sc_f, 5),
        "dx_snout": round(dx_f, 2),
        "dy_center": round(dy_f, 2),
        "x0_in_side": round(x0_t, 2),
        "y0_in_side": round(y0_t, 2),
        "ncc_score": round(best_score, 4),
    }
    return aligned_rgb.astype(np.float32), aligned_fg, reg_info


def extract_body_contours(body_mask: np.ndarray, n_stations: int = 36) -> tuple[np.ndarray, np.ndarray, int, int]:
    """Extract smooth BODY_TOP_PTS and BODY_BOT_PTS from aligned bare_body_mask."""
    bx0, by0, bx1, by1 = bbox_of(body_mask)
    xs_all = np.arange(bx0, bx1)
    top_y = np.full(len(xs_all), np.nan, dtype=np.float32)
    bot_y = np.full(len(xs_all), np.nan, dtype=np.float32)
    for i, x in enumerate(xs_all):
        ys = np.where(body_mask[:, x])[0]
        if len(ys) > 0:
            top_y[i] = float(ys[0])
            bot_y[i] = float(ys[-1])
    valid = ~np.isnan(top_y)
    top_y = np.interp(xs_all, xs_all[valid], top_y[valid])
    bot_y = np.interp(xs_all, xs_all[valid], bot_y[valid])
    # Light 1D smoothing preserving endpoints cleanly
    top_s = gaussian_filter1d(top_y, sigma=1.6, mode="nearest")
    bot_s = gaussian_filter1d(bot_y, sigma=1.6, mode="nearest")
    # Preserve exact snout tip vertical center at right end
    top_s[-1] = top_y[-1]
    bot_s[-1] = bot_y[-1]

    # Sample denser near snout & peduncle using cosine-blended spacing
    t = np.linspace(0.0, 1.0, n_stations)
    t_dense = 0.5 * (1.0 - np.cos(math.pi * t))
    t_mix = 0.65 * t + 0.35 * t_dense
    px_s = bx0 + t_mix * (bx1 - 1 - bx0)
    ty_s = np.interp(px_s, xs_all, top_s)
    by_s = np.interp(px_s, xs_all, bot_s)
    top_pts = np.stack([px_s, ty_s], axis=1).astype(np.float32)
    bot_pts = np.stack([px_s, by_s], axis=1).astype(np.float32)
    return top_pts, bot_pts, bx0, bx1 - 1


def analyze_top_view(
    top_rgb: np.ndarray,
    body_x0: int,
    body_x1: int,
    side_x0: int,
    side_x1: int,
    obj_stats: dict[str, float] | None,
    width_override: float | None = None,
) -> dict[str, Any]:
    """Extract clean dorsal half-width profile TOP_HW_PTS(px) AND true 3D pectoral sweep & angle from top.png!"""
    top_fg, _, _, _ = extract_fg(top_rgb, thresh=14.0 / 255.0)
    tx0, ty0, tx1, ty1 = bbox_of(top_fg)
    L_top = float(max(1, tx1 - tx0))

    # Ensure fish faces RIGHT in top.png (check wider anterior half vs tail half)
    # Wait: forked tail can be wide at the very left 12%, so compare width in [0.18..0.38] vs [0.62..0.85]
    def median_h(u0, u1):
        xa = int(tx0 + u0 * L_top)
        xb = int(tx0 + u1 * L_top)
        return float(np.median(top_fg[:, xa:xb].sum(axis=0)))

    if median_h(0.18, 0.38) > median_h(0.62, 0.85) * 1.15:
        top_rgb = top_rgb[:, ::-1, :].copy()
        top_fg = top_fg[:, ::-1].copy()
        tx0, ty0, tx1, ty1 = bbox_of(top_fg)
        L_top = float(max(1, tx1 - tx0))

    # Find symmetry centerline cy_top from head + mid-posterior trunk (excluding pectoral spikes)
    mid_cols = top_fg[:, int(tx0 + 0.18 * L_top):int(tx0 + 0.92 * L_top)]
    y_centers = []
    for c in range(mid_cols.shape[1]):
        ys = np.where(mid_cols[:, c])[0]
        if len(ys) > 4:
            y_centers.append(0.5 * (ys[0] + ys[-1]))
    cy_top = float(np.median(y_centers)) if y_centers else 0.5 * (ty0 + ty1)

    # Measure raw symmetric half-width at every x in [tx0..tx1)
    xs_t = np.arange(tx0, tx1)
    u_t = (xs_t - tx0) / max(1.0, L_top - 1.0)
    hw_top_raw = np.zeros(len(xs_t), dtype=np.float32)
    hw_bot_raw = np.zeros(len(xs_t), dtype=np.float32)
    for i, x in enumerate(xs_t):
        ys = np.where(top_fg[:, x])[0]
        if len(ys) > 0:
            hw_top_raw[i] = max(0.0, cy_top - float(ys[0]))
            hw_bot_raw[i] = max(0.0, float(ys[-1]) - cy_top)
    hw_sym = 0.5 * (hw_top_raw + hw_bot_raw)

    # Separate body half-width from pectoral fin lateral spikes AND caudal fin!
    # In top view:
    #   - Caudal fin is at u < u_ped_top (roughly where width has a local minimum in u in [0.10..0.30])
    #   - Pectoral fins are sharp symmetric spikes in u in [0.35..0.82] where hw_sym > body envelope!
    ped_zone = (u_t >= 0.08) & (u_t <= 0.30)
    if np.any(ped_zone):
        ped_idx = np.where(ped_zone)[0][int(np.argmin(gaussian_filter1d(hw_sym[ped_zone], 3.0)))]
        u_ped_top = float(u_t[ped_idx])
    else:
        u_ped_top = 0.16

    # Body region in top view: u in [u_ped_top .. 1.0]
    # Detect pectoral spikes: compare hw_sym against a robust smooth body baseline.
    # Notice: outside pectoral fins (u in [u_ped_top..0.44] and u in [0.76..0.98]), hw_sym is pure body!
    # Wait: pectoral fins can start around u=0.65..0.78 and sweep back to u=0.45..0.68.
    # Let's detect the exact pectoral spike by finding where hw_sym exceeds a concave hull / rolling percentile
    # or where d(hw_sym)/du spikes sharply!
    body_sel = u_t >= u_ped_top
    u_b = u_t[body_sel]
    hw_b = hw_sym[body_sel].copy()

    # Smooth derivative to find sudden jump up (going backward from snout u=0.95 -> u=0.35)
    # First get an initial upper-envelope-free body estimate by fitting a smooth low-order curve to non-spike regions:
    # On any fish in top view, width at u in [u_ped_top .. u_ped_top+0.20] and [0.78 .. 0.99] is pure body (no pectorals)!
    #Wait: eyes can slightly bulge at u~0.85, and pectoral root is around u~0.68..0.80.
    # Better: find the global max of hw_b in u in [0.35..0.82] — if it's > 1.35x the width at u=0.80 or u=0.35, it's definitely the pectoral fins!
    hw_s = gaussian_filter1d(hw_b, 2.5)
    # Compute local 2nd derivative / excess over a smooth cubic/quartic fit on anchor points outside the spike!
    # Iteratively clip points that stick out > 12% above a smooth unimodal body curve!
    keep = np.ones(len(u_b), dtype=bool)
    # Anchor points: peduncle, rear body [u_ped..u_ped+0.16], and head [0.80..1.0]
    # First pass: mask out obvious tall spikes > 1.30 * median(hw_s[head_or_mid])
    ref_body_w = float(np.percentile(hw_s[(u_b >= 0.72) & (u_b <= 0.90)], 75)) if np.any((u_b >= 0.72) & (u_b <= 0.90)) else float(np.median(hw_s))
    # Also check rear-mid [u_ped+0.08 .. 0.48]
    rear_w = float(np.percentile(hw_s[(u_b >= u_ped_top + 0.08) & (u_b <= 0.48)], 75)) if np.any((u_b >= u_ped_top + 0.08) & (u_b <= 0.48)) else ref_body_w
    est_max_body_hw = max(ref_body_w, rear_w) * 1.18
    keep &= (hw_s <= est_max_body_hw)

    # Fit smooth polynomial of degree 4 to kept points (normalized s in [0, 1] from peduncle to snout)
    s_b = (u_b - u_ped_top) / max(1e-5, 1.0 - u_ped_top)
    for _ in range(4):
        if np.sum(keep) < 12:
            keep[:] = True
            break
        # Weight endpoints strongly so peduncle and snout tip stay exact
        w_fit = np.ones(len(s_b), dtype=np.float64)
        w_fit[s_b < 0.05] = 4.0
        w_fit[s_b > 0.92] = 4.0
        coeffs = np.polyfit(s_b[keep], hw_b[keep], deg=4, w=w_fit[keep])
        pred = np.maximum(1.0, np.polyval(coeffs, s_b))
        # Anything sticking out > 14% above pred in the pectoral zone (s in [0.18..0.85]) is pectoral fin!
        is_spike = (s_b >= 0.18) & (s_b <= 0.85) & (hw_b > pred * 1.14)
        keep = ~is_spike

    body_hw_curve = np.maximum(1.5, np.polyval(coeffs, s_b))
    # Bridge cleanly across the detected pectoral spike (with generous 18px margin so zero shoulder bump!)
    pec_spike_mask = (s_b >= 0.20) & (s_b <= 0.85) & (hw_b > body_hw_curve * 1.12)
    pec_spike_dil = binary_dilation(pec_spike_mask, iterations=18)
    valid_body = ~pec_spike_dil
    if np.sum(valid_body) >= 6:
        body_hw_interp = np.interp(s_b, s_b[valid_body], hw_s[valid_body])
        body_hw_clean = np.where(pec_spike_dil, np.minimum(body_hw_interp, body_hw_curve * 1.04), hw_s)
    else:
        body_hw_clean = body_hw_curve
    body_hw_clean = gaussian_filter1d(body_hw_clean, sigma=16.0, mode="nearest")
    # Enforce graceful fusiform peduncle taper across rear 35% of body (matches top.png smoothly!)
    hw_max_raw = float(body_hw_clean.max())
    ped_taper = np.clip(s_b / 0.34, 0.0, 1.0)
    ped_cap = hw_max_raw * (0.14 + 0.86 * (ped_taper ** 0.78))
    body_hw_clean = np.minimum(body_hw_clean, ped_cap)
    body_hw_clean = gaussian_filter1d(body_hw_clean, sigma=8.0, mode="nearest")
    body_hw_clean[-1] = min(body_hw_clean[-1], hw_max_raw * 0.16)

    # Measure EXACT pectoral fin geometry from the spike in top.png!
    pec_info: dict[str, Any] = {
        "detected_in_top": False,
        "ang_out_deg": 32.0,
        "pec_span_y_over_L": 0.14,
        "pec_sweep_x_over_L": 0.14,
        "u_root_top": 0.72,
        "u_tip_top": 0.56,
    }
    if np.sum(pec_spike_mask) >= 10:
        sp_idxs = np.where(pec_spike_mask)[0]
        # Anterior root = rightmost edge of pectoral spike where fin leaves the body!
        i_root = int(sp_idxs[-1])
        # Tip = point of maximum outward reach (hw_b max)!
        i_tip = int(sp_idxs[int(np.argmax(hw_b[sp_idxs]))])
        u_root = float(u_b[i_root])
        u_tip = float(u_b[i_tip])
        y_root_px = float(body_hw_clean[i_root])
        y_tip_px = float(hw_b[i_tip])

        dx_top_L = max(0.02, u_root - u_tip)  # backward sweep as fraction of total length L
        dy_top_L = max(0.03, (y_tip_px - y_root_px) / L_top)  # outward reach per side as fraction of L
        # True outward sweep angle (yaw from -X axis toward +-Y axis)!
        ang_out_rad = math.atan2(dy_top_L, dx_top_L)
        ang_out_deg = float(np.clip(math.degrees(ang_out_rad), 18.0, 58.0))
        pec_info = {
            "detected_in_top": True,
            "ang_out_deg": round(ang_out_deg, 1),
            "pec_span_y_over_L": round(dy_top_L, 4),
            "pec_sweep_x_over_L": round(dx_top_L, 4),
            "pec_3d_xy_len_over_L": round(math.hypot(dx_top_L, dy_top_L), 4),
            "u_root_top": round(u_root, 4),
            "u_tip_top": round(u_tip, 4),
            "y_root_px": round(y_root_px, 1),
            "y_tip_px": round(y_tip_px, 1),
            "x_root_top_px": int(tx0 + u_root * L_top),
            "x_tip_top_px": int(tx0 + u_tip * L_top),
        }

    # Build TOP_HW_PTS directly from the LOCAL 3D .obj LONGITUDINAL PROFILE (user mandate:
    # head width, chest width, mid-body width, rear body & peduncle thickness MUST come from the 3D .obj model;
    # top.png is used ONLY to infer pectoral fin 3D length & outward bend angle!)
    w_top_raw_over_L = float(2.0 * body_hw_clean.max() / L_top)
    L_side = float(max(1, side_x1 - side_x0))
    n_pts = 24
    s_sample = np.linspace(0.0, 1.0, n_pts)
    px_sample = body_x0 + s_sample * (body_x1 - body_x0)

    if obj_stats is not None and "w_over_L_profile" in obj_stats:
        w_obj_prof = np.asarray(obj_stats["w_over_L_profile"], dtype=np.float32)
        s_obj = np.asarray(obj_stats["s_stations"], dtype=np.float32)
        w_prof = np.interp(s_sample, s_obj, w_obj_prof)
        if width_override is not None:
            w_prof *= float(width_override) / max(float(w_prof.max()), 1e-4)
        target_w_over_L = float(w_prof.max())
        width_source = "local_obj_full_profile"
        hw_sample = 0.5 * w_prof * L_side
    else:
        target_w_over_L = float(width_override) if width_override is not None else float(np.clip(w_top_raw_over_L, 0.065, 0.24))
        width_source = "top_png_fallback"
        target_max_hw_px = 0.5 * target_w_over_L * L_side
        scale_hw = target_max_hw_px / max(float(body_hw_clean.max()), 1e-4)
        hw_sample = np.interp(s_sample, s_b, body_hw_clean) * scale_hw
        hw_sample[0] = max(hw_sample[0], target_max_hw_px * 0.14)
        hw_sample[-1] = np.clip(hw_sample[-1], target_max_hw_px * 0.12, target_max_hw_px * 0.24)
    top_hw_pts = np.stack([px_sample, hw_sample], axis=1).astype(np.float32)

    return {
        "top_hw_pts": top_hw_pts,
        "w_top_raw_over_L": round(w_top_raw_over_L, 4),
        "target_w_over_L": round(target_w_over_L, 4),
        "width_source": width_source,
        "pectoral_top": pec_info,
        "top_debug": {
            "tx0": tx0, "ty0": ty0, "tx1": tx1, "ty1": ty1,
            "cy_top": cy_top, "u_ped_top": u_ped_top,
            "u_b": u_b, "hw_b": hw_b, "body_hw_clean": body_hw_clean,
            "top_rgb": top_rgb,
        },
    }


def detect_eye(bare_rgb: np.ndarray, body_mask: np.ndarray, body_x0: int, body_x1: int, top_pts: np.ndarray, bot_pts: np.ndarray) -> dict[str, float]:
    """Detect eye center (px, py) and radius in aligned bare_side.png."""
    H, W = bare_rgb.shape[:2]
    body_len = float(body_x1 - body_x0)
    luma = 0.299 * bare_rgb[:, :, 0] + 0.587 * bare_rgb[:, :, 1] + 0.114 * bare_rgb[:, :, 2]

    # Eye always lies in upper-anterior head: x in [body_x0 + 0.72*L .. body_x0 + 0.94*L],
    # vertical fraction from dorsal edge in [0.16 .. 0.58] of local body height!
    xa = int(body_x0 + 0.74 * body_len)
    xb = int(body_x0 + 0.94 * body_len)
    yy, xx = np.mgrid[:H, :W]
    yt_x = np.interp(xx[0], top_pts[:, 0], top_pts[:, 1])
    yb_x = np.interp(xx[0], bot_pts[:, 0], bot_pts[:, 1])
    h_x = np.maximum(10.0, yb_x - yt_x)
    vfrac = (yy - yt_x[None, :]) / h_x[None, :]

    head_roi = body_mask & (xx >= xa) & (xx <= xb) & (vfrac >= 0.16) & (vfrac <= 0.56)
    # Dark pupil pixels: lowest luminance inside head_roi (with high local radial contrast = ring around dark center!)
    if not np.any(head_roi):
        ex = body_x0 + 0.85 * body_len
        ey = float(np.interp(ex, top_pts[:, 0], top_pts[:, 1]) + 0.35 * (np.interp(ex, bot_pts[:, 0], bot_pts[:, 1]) - np.interp(ex, top_pts[:, 0], top_pts[:, 1])))
        return {"cx": round(ex, 1), "cy": round(ey, 1), "r": round(max(12.0, 0.025 * body_len), 1)}

    # Compute local dark-center score (pupil is dark disk surrounded by brighter iris/skin!)
    l_s = gaussian_filter(luma, 2.0)
    l_bg = gaussian_filter(luma, 14.0)
    dark_disk = np.where(head_roi, np.maximum(0.0, l_bg - l_s) * np.maximum(0.0, 0.35 - l_s), 0.0)
    # Smooth score to find center of dark pupil
    score = gaussian_filter(dark_disk, 4.0)
    best_idx = int(np.argmax(score))
    ey, ex = divmod(best_idx, W)

    # Estimate pupil + iris radius cleanly
    pupil_m = head_roi & (luma < min(0.18, float(l_s[ey, ex]) + 0.10)) & (np.hypot(xx - ex, yy - ey) < 0.06 * body_len)
    lbl, n = label(pupil_m)
    if n >= 1 and lbl[ey, ex] > 0:
        comp = lbl == lbl[ey, ex]
        ys_p, xs_p = np.where(comp)
        ex = float(xs_p.mean())
        ey = float(ys_p.mean())
        r_pupil = float(math.sqrt(len(xs_p) / math.pi))
        r_eye = float(np.clip(r_pupil * 1.75, 0.018 * body_len, 0.045 * body_len))
    else:
        r_eye = float(0.026 * body_len)

    return {"cx": round(float(ex), 1), "cy": round(float(ey), 1), "r": round(r_eye, 1)}


def detect_mouth(bare_rgb: np.ndarray, body_mask: np.ndarray, body_x0: int, body_x1: int, top_pts: np.ndarray, bot_pts: np.ndarray, eye: dict[str, float]) -> dict[str, Any]:
    """Detect mouth cleft height, corner position, and whether the mouth is open (e.g. goliath_tigerfish / anchovy) or closed.

    For toothed wide-open jaws (e.g. goliath_tigerfish), painted white teeth can bridge across the dark oral gap
    in bare_body_mask; we explicitly detect BOTH background gaps AND dark-oral-interior + thin vertical teeth
    so open_prof tracks the TRUE upper-jaw bone lower rim and TRUE lower-jaw bone upper rim cleanly back to the jaw hinge!
    """
    H, W = bare_rgb.shape[:2]
    body_len = float(body_x1 - body_x0)
    luma = 0.299 * bare_rgb[:, :, 0] + 0.587 * bare_rgb[:, :, 1] + 0.114 * bare_rgb[:, :, 2]

    # Check if there is an open concave notch at the anterior snout right-edge!
    # Also treat interior mouth cavity (dark pixels between upper & lower jaw rims right of eye) as open mouth!
    x_scan_start = max(int(eye["cx"] - eye["r"] * 0.5), int(body_x1 - 0.145 * body_len))
    # First check raw background gap in body_mask:
    raw_gaps = []
    for x in range(x_scan_start, body_x1):
        ys = np.where(body_mask[:, x])[0]
        if len(ys) < 3:
            continue
        diffs = np.diff(ys)
        gaps = np.where(diffs > 5)[0]
        if len(gaps) >= 1:
            g = gaps[int(np.argmax(diffs[gaps]))]
            gap_h = int(ys[g + 1] - ys[g])
            if gap_h >= 6:
                raw_gaps.append((x, int(ys[g]), int(ys[g + 1]), int(ys[0]), int(ys[-1])))

    is_open = len(raw_gaps) >= max(8, int(0.020 * body_len))
    if is_open:
        # Refine upper & lower jaw bone edges cleanly (strictly BELOW the eye bottom so pupil NEVER triggers a fake gap!)
        y_eye_bot = int(eye["cy"] + eye["r"] * 0.70)
        y_jaw_lo = max(y_eye_bot, min(g[3] for g in raw_gaps) - 4)
        y_jaw_hi = min(H, max(g[4] for g in raw_gaps) + 6)
        jaw_roi_mask = body_mask[y_jaw_lo:y_jaw_hi, x_scan_start:body_x1]
        jaw_roi_luma = luma[y_jaw_lo:y_jaw_hi, x_scan_start:body_x1]
        solid_bone = jaw_roi_mask & (jaw_roi_luma > 0.20)
        struct_h = np.ones((1, 9), dtype=bool)
        solid_bone = binary_opening(solid_bone, structure=struct_h)

        # Restrict x_scan_start for solid_bone to right of eye center (or raw_gaps start - 20px) so cheek shadows never trigger!
        x_mouth_min = max(x_scan_start, min(g[0] for g in raw_gaps) - int(0.03 * body_len))
        open_cols = []
        for idx_x, x in enumerate(range(x_scan_start, body_x1)):
            if x < x_mouth_min:
                continue
            col_b = body_mask[:, x]
            ys_all = np.where(col_b)[0]
            if len(ys_all) < 4:
                continue
            y_top_ext = int(ys_all[0])
            y_bot_ext = int(ys_all[-1])
            col_s = solid_bone[:, idx_x]
            ys_s = np.where(col_s)[0]
            if len(ys_s) >= 2:
                diffs_s = np.diff(ys_s)
                gs = np.where(diffs_s > 6)[0]
                if len(gs) >= 1:
                    g = gs[int(np.argmax(diffs_s[gs]))]
                    y_u_bot = y_jaw_lo + int(ys_s[g])
                    y_l_top = y_jaw_lo + int(ys_s[g + 1])
                    if y_l_top - y_u_bot >= 8:
                        open_cols.append((x, y_u_bot, y_l_top, y_top_ext, y_bot_ext))
                        continue
            for rg in raw_gaps:
                if rg[0] == x:
                    open_cols.append(rg)
                    break

        if len(open_cols) < 6:
            open_cols = raw_gaps
        open_cols.sort(key=lambda t: t[0])

        # Smooth upper_bot and lower_top along X so jawbone rims are clean smooth curves (zero tooth jaggedness!)
        xs_o = np.array([c[0] for c in open_cols], dtype=np.float32)
        yub_o = gaussian_filter1d(np.array([c[1] for c in open_cols], dtype=np.float32), 2.5, mode="nearest")
        ylt_o = gaussian_filter1d(np.array([c[2] for c in open_cols], dtype=np.float32), 2.5, mode="nearest")
        yut_o = gaussian_filter1d(np.array([c[3] for c in open_cols], dtype=np.float32), 2.0, mode="nearest")
        ylb_o = gaussian_filter1d(np.array([c[4] for c in open_cols], dtype=np.float32), 2.0, mode="nearest")

        x_corner = float(xs_o[0]) - max(6.0, 0.012 * body_len)
        y_corner = float(0.5 * (yub_o[0] + ylt_o[0]))
        # Measure ACTUAL upper jaw tip and lower jaw tip independently (detects subterminal overhanging snouts like anchovy!)
        x_utop = float(xs_o[-1])
        y_utop = float(yub_o[-1])
        # Scan right edge of upper jaw vs lower jaw separately in body_mask!
        mid_gap_y = int(round(0.5 * (yub_o[-1] + ylt_o[-1])))
        ys_u_tip, xs_u_tip = np.where(body_mask[max(0, y_jaw_lo - 40):mid_gap_y, x_mouth_min:body_x1 + 1])
        ys_l_tip, xs_l_tip = np.where(body_mask[mid_gap_y:min(H, y_jaw_hi + 20), x_mouth_min:body_x1 + 1])
        x_upper_end = float(x_mouth_min + xs_u_tip.max()) if len(xs_u_tip) else x_utop
        x_lower_end = float(x_mouth_min + xs_l_tip.max()) if len(xs_l_tip) else x_utop
        is_subterminal = (x_upper_end - x_lower_end) >= max(8.0, 0.008 * body_len) and (float(np.max(ylt_o - yub_o)) / body_len < 0.045)
        step = max(1, len(xs_o) // 12)
        prof_out = [
            [int(round(xs_o[i])), int(round(yub_o[i])), int(round(ylt_o[i])), int(round(yut_o[i])), int(round(ylb_o[i]))]
            for i in range(0, len(xs_o), step)
        ]
        if prof_out[-1][0] != int(round(xs_o[-1])):
            prof_out.append([int(round(xs_o[-1])), int(round(yub_o[-1])), int(round(ylt_o[-1])), int(round(yut_o[-1])), int(round(ylb_o[-1]))])
        return {
            "mode": "subterminal_jaw" if is_subterminal else "open_jaw",
            "corner_px": [round(x_corner, 1), round(y_corner, 1)],
            "tip_px": [round(float(body_x1), 1), round(0.5 * (y_utop + float(ylt_o[-1])), 1)],
            "upper_tip_px": [round(x_upper_end, 1), round(y_utop, 1)],
            "lower_tip_px": [round(x_lower_end, 1), round(float(ylt_o[-1]), 1)],
            "gap_max_px": int(round(float(np.max(ylt_o - yub_o)))),
            "open_profile": prof_out,
        }

    # Closed / slightly parted mouth:
    # Snout tip height is midpoint of top & bot at body_x1 - 3px
    y_tip = 0.5 * (float(np.interp(body_x1 - 3, top_pts[:, 0], top_pts[:, 1])) + float(np.interp(body_x1 - 3, bot_pts[:, 0], bot_pts[:, 1])))
    # Look for dark horizontal mouth slit in rightmost 8% of body, strictly below eye bottom!
    luma = 0.299 * bare_rgb[:, :, 0] + 0.587 * bare_rgb[:, :, 1] + 0.114 * bare_rgb[:, :, 2]
    xa = max(int(eye["cx"] + eye["r"] * 0.8), int(body_x1 - 0.085 * body_len))
    xb = body_x1 - 1
    ya = max(int(eye["cy"] + eye["r"] * 0.8), int(y_tip - 0.045 * body_len))
    yb = min(H, int(y_tip + 0.055 * body_len))
    slit_y = y_tip
    corner_x = float(body_x1 - 0.050 * body_len)
    corner_y = y_tip + 3.0
    if xb > xa + 4 and yb > ya + 4:
        sub_l = luma[ya:yb, xa:xb]
        sub_m = body_mask[ya:yb, xa:xb]
        # Dark slit pixels below eye
        dark = sub_m & (sub_l < np.percentile(sub_l[sub_m], 14) if np.any(sub_m) else False)
        if np.sum(dark) >= 6:
            dys, dxs = np.where(dark)
            q_right = dxs >= np.percentile(dxs, 60)
            q_left = dxs <= np.percentile(dxs, 25)
            slit_y = float(ya + np.median(dys[q_right]))
            corner_x = float(np.clip(xa + np.percentile(dxs, 12), body_x1 - 0.078 * body_len, body_x1 - 0.030 * body_len))
            corner_y = float(np.clip(ya + np.median(dys[q_left]), slit_y - 12.0, slit_y + 18.0))

    return {
        "mode": "closed_slit",
        "corner_px": [round(corner_x, 1), round(corner_y, 1)],
        "tip_px": [round(float(body_x1), 1), round(slit_y, 1)],
    }


def extract_fins(
    side_rgb: np.ndarray,
    side_fg: np.ndarray,
    side_soft_alpha: np.ndarray,
    bare_rgb: np.ndarray,
    body_mask: np.ndarray,
    top_pts: np.ndarray,
    bot_pts: np.ndarray,
    body_x0: int,
    body_x1: int,
    eye: dict[str, float],
    out_dir: Path,
    cfg: dict[str, Any],
) -> tuple[dict[str, Any], np.ndarray]:
    """Extract exact pixel-accurate RGBA cutouts for EVERY fin (dorsal, adipose, caudal, anal, pelvic, pectoral)!"""
    H, W = side_rgb.shape[:2]
    yy, xx = np.mgrid[:H, :W]
    body_len = float(body_x1 - body_x0)
    body_top_y = np.interp(xx[0], top_pts[:, 0], top_pts[:, 1])
    body_bot_y = np.interp(xx[0], bot_pts[:, 0], bot_pts[:, 1])
    body_mid_y = 0.5 * (body_top_y + body_bot_y)
    body_h_x = np.maximum(12.0, body_bot_y - body_top_y)

    # 1) Pectoral fin detection using RGB difference between side_rgb (WITH pectoral) and bare_rgb (WITHOUT pectoral)!
    # Search in the anatomical pectoral ROI: behind gill/eye, in [0.42..0.84] of body length, lower-mid flank + below belly!
    pec_x_min = body_x0 + float(cfg.get("pec_roi_x0", 0.42)) * body_len
    pec_x_max = min(eye["cx"] - eye["r"] * 0.4, body_x0 + float(cfg.get("pec_roi_x1", 0.86)) * body_len)
    pec_roi_on_body = (
        body_mask
        & (xx >= pec_x_min)
        & (xx <= pec_x_max)
        & (yy >= body_top_y[None, :] + 0.34 * body_h_x[None, :])
        & (yy <= body_bot_y[None, :] + 8.0)
    )
    rgb_diff = np.linalg.norm(side_rgb - bare_rgb, axis=2)
    # Also check below-belly protruding exterior pixels in the anterior pectoral zone (x > 0.56*body_len)
    ext_fins = side_fg & (~binary_erosion(body_mask, iterations=1))

    if "pectoral_polygon" in cfg:
        poly_p = Image.new("L", (W, H), 0)
        ImageDraw.Draw(poly_p).polygon([tuple(pt) for pt in cfg["pectoral_polygon"]], fill=255)
        pec_mask = (np.asarray(poly_p) > 127) & side_fg
    else:
        # Adaptive threshold for pectoral fin diff on body (stricter so ZERO body scales leak above pectoral root!)
        diff_vals = rgb_diff[pec_roi_on_body]
        diff_thresh = float(cfg.get("pec_diff_thresh", max(0.145, float(np.percentile(diff_vals, 90)) * 0.80 if len(diff_vals) else 0.16)))
        pec_interior = pec_roi_on_body & (rgb_diff > diff_thresh)
        pec_interior = binary_opening(pec_interior, iterations=1)
        pec_interior = binary_closing(pec_interior, iterations=2)

        # Grab exterior pectoral lobe below belly connected to pec_interior,
        # AND strip any far-side peeking pectoral fin tip (e.g. japanese_anchovy secondary lower-left lobe!)
        pec_ext_zone = ext_fins & (xx >= pec_x_min - 0.06 * body_len) & (xx <= pec_x_max + 0.03 * body_len) & (yy >= body_mid_y[None, :])
        pec_union = pec_interior | pec_ext_zone
        lbl_p, n_p = label(binary_dilation(pec_union, iterations=2))
        pec_mask = np.zeros((H, W), dtype=bool)
        if n_p >= 1:
            best_c, best_score = 0, 0.0
            for c in range(1, n_p + 1):
                cm = (lbl_p == c) & pec_union
                area = int(cm.sum())
                if area < 150:
                    continue
                ov_int = int((cm & pec_interior).sum())
                ys_c, xs_c = np.where(cm)
                cx_u = (xs_c.mean() - body_x0) / body_len
                sc = ov_int * 3.0 + area * (1.0 if 0.50 <= cx_u <= 0.84 else 0.25)
                if sc > best_score:
                    best_score = sc
                    best_c = c
            if best_c > 0:
                pec_mask = binary_fill_holes((lbl_p == best_c) & pec_union)
                pec_in = pec_mask & body_mask
                col_h = pec_in.sum(axis=0)
                pec_in[:, col_h < 8] = False
                pec_in = binary_erosion(pec_in, iterations=1)
                pec_in = binary_closing(pec_in, iterations=2)
                pec_ext = pec_mask & (~body_mask)
                if np.sum(pec_ext) >= 80:
                    ys_e = np.where(pec_ext.any(axis=1))[0]
                    for y_row in ys_e:
                        xs_row = np.where(pec_ext[y_row])[0]
                        if len(xs_row) >= 4:
                            gaps_x = np.where(np.diff(xs_row) >= 4)[0]
                            if len(gaps_x) >= 1:
                                x_keep_start = int(xs_row[gaps_x[-1] + 1])
                                pec_ext[y_row, :x_keep_start] = False
                    le_p, ne_p = label(binary_opening(pec_ext, iterations=1))
                    if ne_p > 1:
                        cnts = np.bincount(le_p.ravel()); cnts[0] = 0
                        pec_ext = binary_dilation(le_p == int(np.argmax(cnts)), iterations=1) & pec_ext
                pec_mask = (pec_in | pec_ext) & side_fg
                lp2, np2 = label(binary_dilation(pec_mask, iterations=1))
                if np2 > 1:
                    cnts = np.bincount(lp2.ravel()); cnts[0] = 0
                    pec_mask = (lp2 == int(np.argmax(cnts))) & pec_mask

    # 2) Exterior fin components (strictly separated into Caudal | Dorsal | Ventral zones!)
    # CRITICAL CAUDAL CONTINUITY FIX: Follow the ENTIRE connected caudal fin component forward along the
    # peduncle (up to body_x0 + 0.14*body_len) instead of chopping vertically at body_x0 + 0.048*L!
    # Preserves 100% of the smooth upper/lower flaring caudal-peduncle silhouette from art/side.png (ZERO 90-deg stair steps!).
    ext_all = side_fg & (~body_mask) & (~binary_dilation(pec_mask, iterations=2))
    caudal_x_seed = int(body_x0 + max(12.0, 0.032 * body_len))
    caudal_x_max = int(body_x0 + max(36.0, 0.135 * body_len))
    caudal_root_plug = body_mask & (xx <= int(body_x0 + max(18.0, 0.034 * body_len)))
    caudal_zone = (ext_all & (xx <= caudal_x_max)) | caudal_root_plug
    lc_c, nc_c = label(binary_closing(caudal_zone, iterations=2))
    caudal_seed_labels = set(np.unique(lc_c[caudal_zone & (xx <= caudal_x_seed)])) - {0}
    caudal_mask = np.isin(lc_c, list(caudal_seed_labels)) & caudal_zone

    ext_non_caudal = ext_all & (~caudal_mask) & (xx > caudal_x_seed) & (xx <= eye["cx"] - eye["r"] * 0.3)
    # Strip thin <=5px skin-rim slivers at each X column independently above & below body_mid_y
    ext_dorsal = ext_non_caudal & (yy < body_mid_y[None, :])
    ext_ventral = ext_non_caudal & (yy >= body_mid_y[None, :])
    d_col_h = ext_dorsal.sum(axis=0)
    v_col_h = ext_ventral.sum(axis=0)
    ext_dorsal_core = ext_dorsal.copy()
    ext_dorsal_core[:, d_col_h < 6] = False
    ext_ventral_core = ext_ventral.copy()
    ext_ventral_core[:, v_col_h < 6] = False

    # Close small 2px gaps between translucent fin rays before labeling dorsal/ventral fins!
    lbl_d, n_d = label(binary_closing(ext_dorsal_core, iterations=2))
    lbl_v, n_v = label(binary_closing(ext_ventral_core, iterations=2))

    dorsal_comps = []
    for c in range(1, n_d + 1):
        cm = (lbl_d == c) & ext_dorsal
        area = int(cm.sum())
        max_h = int(cm.sum(axis=0).max()) if area else 0
        if area < 220 or max_h < 10:
            continue
        ys_c, xs_c = np.where(cm)
        dorsal_comps.append((area, float(xs_c.mean()), cm))

    ventral_comps = []
    for c in range(1, n_v + 1):
        cm = (lbl_v == c) & ext_ventral
        area = int(cm.sum())
        max_h = int(cm.sum(axis=0).max()) if area else 0
        if area < 220 or max_h < 10:
            continue
        ys_c, xs_c = np.where(cm)
        ventral_comps.append((area, float(xs_c.mean()), cm))

    # Keep only largest connected component of caudal touching the tail
    if np.any(caudal_mask):
        lc, nc = label(binary_closing(caudal_mask, iterations=2))
        if nc > 1:
            cnts = np.bincount(lc.ravel()); cnts[0] = 0
            caudal_mask = (lc == int(np.argmax(cnts))) & caudal_mask

    # Classify dorsal components: main dorsal (largest) + optional rear adipose / dorsal2!
    dorsal_comps.sort(key=lambda t: t[0], reverse=True)
    fin_masks: dict[str, np.ndarray] = {}
    if dorsal_comps:
        fin_masks["dorsal"] = dorsal_comps[0][2]
        if len(dorsal_comps) >= 2 and not cfg.get("skip_adipose", False):
            for idx_d, (area_d, xm_d, cm_d) in enumerate(dorsal_comps[1:], start=2):
                if area_d >= 240:
                    name_d = "adipose" if xm_d < dorsal_comps[0][1] and area_d < dorsal_comps[0][0] * 0.35 else f"dorsal{idx_d}"
                    fin_masks[name_d] = cm_d

    if np.any(caudal_mask):
        fin_masks["caudal"] = caudal_mask

    # Classify ventral components cleanly: take top-2 by area, sort left-to-right -> leftmost = anal, rightmost = pelvic!
    ventral_comps.sort(key=lambda t: t[0], reverse=True)
    ventral_top = sorted(ventral_comps[:2], key=lambda t: t[1])
    if len(ventral_top) == 1:
        if ventral_top[0][1] < body_x0 + 0.48 * body_len:
            fin_masks["anal"] = ventral_top[0][2]
        else:
            fin_masks["pelvic"] = ventral_top[0][2]
    elif len(ventral_top) >= 2:
        fin_masks["anal"] = ventral_top[0][2]
        fin_masks["pelvic"] = ventral_top[1][2]

    if np.sum(pec_mask) >= 120:
        fin_masks["pectoral"] = pec_mask

    # 3) Add seamless root overlap into the body for every exterior fin & save clean RGBA cutouts!
    fin_meta: dict[str, Any] = {}

    def save_fin_cutout(name: str, mask_raw: np.ndarray, pad_px: int = 5):
        # CRITICAL USER FIX: NEVER copy body_mask scale pixels into dorsal/anal/pelvic fin cutouts!
        # Keep pure_fin strictly to real fin pixels (outside body_mask for median/pelvic fins),
        # then extend ONLY the fin's OWN fin-root color/alpha inward by 5px via EDT dilation for seamless 3D seating!
        pure_fin = mask_raw.copy()
        if name in ("dorsal", "adipose", "dorsal2", "anal", "pelvic", "caudal"):
            pure_fin = pure_fin & (~body_mask)
            if name == "pelvic":
                ys_p = np.where(pure_fin.any(axis=1))[0]
                for yr in ys_p:
                    xs_r = np.where(pure_fin[yr])[0]
                    if len(xs_r) >= 4:
                        gx = np.where(np.diff(xs_r) >= 4)[0]
                        if len(gx) >= 1:
                            pure_fin[yr, :int(xs_r[gx[-1] + 1])] = False
        m = pure_fin.copy()
        root_pad_mask = np.zeros_like(m)
        if name == "caudal":
            # Full-height peduncle root embed (ZERO upper/lower C-shaped holes where caudal meets body!)
            ov_px = int(cfg.get("caudal_root_overlap_px", max(26, int(0.036 * body_len))))
            ys_pf = np.where(pure_fin.any(axis=1))[0]
            pf_y0 = int(ys_pf.min()) if len(ys_pf) else 0
            pf_y1 = int(ys_pf.max()) if len(ys_pf) else H - 1
            root_pad_mask = body_mask & (xx <= body_x0 + ov_px) & (yy >= pf_y0) & (yy <= pf_y1)
            m = m | root_pad_mask
        elif name in ("dorsal", "adipose", "dorsal2"):
            col_touch = (pure_fin & (yy >= body_top_y[None, :] - 7)).any(axis=0)
            root_pad_mask = body_mask & col_touch[None, :] & (yy >= body_top_y[None, :] - 1) & (yy <= body_top_y[None, :] + 7)
            m = m | root_pad_mask
        elif name in ("anal", "pelvic"):
            col_touch = (pure_fin & (yy <= body_bot_y[None, :] + 7)).any(axis=0)
            root_pad_mask = body_mask & col_touch[None, :] & (yy <= body_bot_y[None, :] + 1) & (yy >= body_bot_y[None, :] - 7)
            m = m | root_pad_mask

        ys, xs = np.where(m)
        if len(xs) == 0:
            return None
        x0 = max(0, int(xs.min()) - pad_px)
        x1 = min(W, int(xs.max()) + pad_px + 1)
        y0 = max(0, int(ys.min()) - pad_px)
        y1 = min(H, int(ys.max()) + pad_px + 1)

        sub_rgb = side_rgb[y0:y1, x0:x1].copy()
        sub_m = m[y0:y1, x0:x1]
        sub_pure = pure_fin[y0:y1, x0:x1]
        sub_bm = body_mask[y0:y1, x0:x1]
        sub_rpad = root_pad_mask[y0:y1, x0:x1]

        # Fill internal translucent-membrane holes (e.g. pale anchovy fin webbing between rays!)
        sub_m_filled = binary_fill_holes(binary_closing(sub_m, iterations=2))
        sub_m_interior = binary_erosion(sub_m_filled, iterations=2)
        if name == "pectoral":
            sub_a = np.where(sub_m_filled, np.where(sub_bm | sub_m_interior, 1.0, np.maximum(0.85, side_soft_alpha[y0:y1, x0:x1])), 0.0).astype(np.float32)
            sub_a = gaussian_filter(sub_a, 0.7)
            sub_a = np.clip((sub_a - 0.15) / 0.70, 0.0, 1.0)
            l_fa, n_fa = label(sub_a > 0.35)
            if n_fa > 1:
                cnts = np.bincount(l_fa.ravel()); cnts[0] = 0
                keep_fa = binary_dilation(l_fa == int(np.argmax(cnts)), iterations=2)
                sub_a = np.where(keep_fa, sub_a, 0.0)
        else:
            sub_a = np.where(sub_m_filled, np.where(sub_rpad | sub_m_interior, 1.0, np.maximum(0.75, side_soft_alpha[y0:y1, x0:x1])), 0.0).astype(np.float32)

        # Fill root_pad_mask RGB strictly from PURE FIN pixels:
        # For caudal, extend fin-ray colors horizontally left->right along each row so root plug has clean horizontal rays!
        solid_color_src = (sub_pure & (sub_a > 0.65)) if name in ("dorsal", "adipose", "dorsal2", "anal", "pelvic", "caudal") else (sub_a > 0.72)
        if name == "caudal" and np.any(solid_color_src):
            for yr in range(sub_rgb.shape[0]):
                xs_s = np.where(solid_color_src[yr])[0]
                if len(xs_s) > 0:
                    rx = int(xs_s[-1])
                    fill_cols = (~solid_color_src[yr]) & (np.arange(sub_rgb.shape[1]) > rx)
                    if np.any(fill_cols):
                        sub_rgb[yr, fill_cols] = sub_rgb[yr, max(0, rx - 2):rx + 1].mean(axis=0)
                        solid_color_src[yr, fill_cols] = True
        if np.any(solid_color_src):
            _, ind = distance_transform_edt(~solid_color_src, return_indices=True)
            sub_rgb = np.where(~solid_color_src[:, :, None], sub_rgb[ind[0], ind[1]], sub_rgb)

        rgba = np.dstack([sub_rgb, sub_a])
        Image.fromarray(np.round(np.clip(rgba, 0.0, 1.0) * 255.0).astype(np.uint8)).save(out_dir / f"fin_{name}.png")

        # Find exact root anchor point for paired fins (pectoral, pelvic)
        info: dict[str, Any] = {
            "bbox": [x0, y0, x1, y1],
            "size": [x1 - x0, y1 - y0],
            "area_px": int(sub_m.sum()),
        }
        if name == "pectoral":
            # Root is the rightmost (anterior-most) 15% of the pectoral fin mask!
            x_r_cut = float(np.percentile(xs, 88))
            root_sel = xs >= x_r_cut
            rx = float(np.median(xs[root_sel]))
            ry = float(np.median(ys[root_sel]))
            # Tip is the farthest point from root
            dists = np.hypot(xs - rx, ys - ry)
            i_far = int(np.argmax(dists))
            info["root_px"] = [round(rx, 1), round(ry, 1)]
            info["tip_px"] = [round(float(xs[i_far]), 1), round(float(ys[i_far]), 1)]
            info["side_len_px"] = round(float(dists[i_far]), 1)
        elif name == "pelvic":
            # Root is the top-right (anterior-dorsal) edge touching the belly!
            y_r_cut = float(np.percentile(ys, 15))
            root_sel = ys <= y_r_cut
            rx = float(np.percentile(xs[root_sel], 75))
            ry = float(np.median(ys[root_sel]))
            info["root_px"] = [round(rx, 1), round(ry, 1)]
        return info

    for fname, fmask in fin_masks.items():
        res = save_fin_cutout(fname, fmask)
        if res is not None:
            fin_meta[fname] = res

    return fin_meta, pec_mask


def detect_real_gill_curve(
    side_rgb: np.ndarray,
    bare_rgb: np.ndarray,
    pec_mask: np.ndarray,
    body_mask: np.ndarray,
    top_pts: np.ndarray,
    bot_pts: np.ndarray,
    body_x0: int,
    body_x1: int,
    eye: dict[str, float],
    fin_meta: dict[str, Any],
    cfg: dict[str, Any],
) -> tuple[float, list[list[float]], list[list[float]]]:
    """Trace the ACTUAL painted operculum (gill-cover) directly from SIDE VIEW (side.png)!

    1. Uses side_rgb directly (substituting bare_rgb ONLY inside pec_mask where pectoral fin covers lower gill).
    2. Uses a 2nd-derivative thin-valley crease filter (d2L/dx2 minus broad step-edge penalty |L(x+8)-L(x-8)|)
       anchored strictly to the anatomical operculum zone behind the eye [eye_cx - 0.195*L .. eye_cx - 0.90*eye_r],
       so broad dark body stripes (like blue_tang's black palette band) NEVER hijack the gill path!
    3. Allows wide oblique sweep [-4..+4 px/row] near dorsal/ventral ends so forward-swept lower gill margins track cleanly.
    """
    preoperc_pts = cfg.get("preoperc_curve_pts", [])
    if "gill_curve_pts" in cfg and len(cfg["gill_curve_pts"]) >= 3:
        pts_cfg = [[round(float(p[0]), 1), round(float(p[1]), 1)] for p in cfg["gill_curve_pts"]]
        gill_mid_x = float(np.median([p[0] for p in pts_cfg]))
        return gill_mid_x, pts_cfg, preoperc_pts

    H, W = side_rgb.shape[:2]
    body_len = float(body_x1 - body_x0)
    # Composite clean gill-inspection image: original side.png everywhere EXCEPT inside pectoral fin cutout!
    pec_dil = binary_dilation(pec_mask, iterations=2)
    gill_src = np.where(pec_dil[:, :, None], bare_rgb, side_rgb)
    luma = 0.299 * gill_src[:, :, 0] + 0.587 * gill_src[:, :, 1] + 0.114 * gill_src[:, :, 2]

    # True THIN crease detector: local 2nd-derivative valley (bright on BOTH sides of a 2-4px crease)
    # MINUS broad step-edge penalty so a 40px black stripe edge gets zero score!
    l_s = gaussian_filter(luma, sigma=(1.2, 1.1))
    l_left = np.roll(gaussian_filter(luma, sigma=(1.5, 2.2)), 5, axis=1)
    l_right = np.roll(gaussian_filter(luma, sigma=(1.5, 2.2)), -5, axis=1)
    valley = np.maximum(0.0, 0.5 * (l_left + l_right) - l_s)
    step_asym = np.abs(np.roll(gaussian_filter(luma, sigma=(2.0, 3.0)), 9, axis=1) -
                       np.roll(gaussian_filter(luma, sigma=(2.0, 3.0)), -9, axis=1))
    # Also detect thin shadow-edge where operculum plate drops onto trunk (bright cheek -> dark crease -> trunk)
    thin_crease = np.clip(valley - 0.32 * step_asym, 0.0, 0.35) * 2.2 + 0.35 * np.clip(l_right - l_s, 0.0, 0.25)

    # Search window STRICTLY anchored to eye position (anatomical operculum always sits 0.04..0.19*L behind eye center!)
    x_min = max(int(body_x0 + 0.58 * body_len), int(eye["cx"] - 0.195 * body_len))
    x_max = max(x_min + 16, int(eye["cx"] - max(eye["r"] * 0.90, 0.025 * body_len)))

    x_mid = 0.5 * (x_min + x_max)
    yt = int(round(float(np.interp(x_mid, top_pts[:, 0], top_pts[:, 1]))))
    yb = int(round(float(np.interp(x_mid, bot_pts[:, 0], bot_pts[:, 1]))))
    bh = max(20, yb - yt)
    y0 = max(0, yt + int(0.18 * bh))
    y1 = min(H - 1, yb - int(0.07 * bh))
    n_y = max(8, y1 - y0 + 1)
    n_x = max(8, x_max - x_min + 1)

    roi_score = thin_crease[y0:y1 + 1, x_min:x_max + 1].copy()
    roi_mask = body_mask[y0:y1 + 1, x_min:x_max + 1]
    cost = np.where(roi_mask, 1.0 - 5.5 * roi_score, 5.0)

    # Mild anatomical C-curve prior: posterior apex near mid-height, sweeping gently forward at dorsal & ventral throat
    xs_rel = np.arange(n_x, dtype=np.float32)
    x_prior_mid = 0.36 * n_x
    for r in range(n_y):
        v_rel = (r / max(1, n_y - 1)) * 2.0 - 1.0  # -1 top, 0 mid, +1 bottom
        sweep = 0.22 * n_x * (v_rel ** 2) + (0.14 * n_x * max(0.0, v_rel) ** 1.6)
        x_pr = x_prior_mid + sweep
        cost[r] += 0.10 * ((xs_rel - x_pr) / max(12.0, 0.50 * n_x)) ** 2

    dp = np.full((n_y, n_x), 1e9, dtype=np.float64)
    back = np.zeros((n_y, n_x), dtype=np.int32)
    dp[0] = cost[0]
    for r in range(1, n_y):
        max_step = 4 if (r < 0.22 * n_y or r > 0.72 * n_y) else 2
        for c in range(n_x):
            c_lo = max(0, c - max_step)
            c_hi = min(n_x - 1, c + max_step)
            best_c = c
            best_v = 1e18
            for pc in range(c_lo, c_hi + 1):
                step_pen = 0.022 * abs(c - pc) + 0.014 * ((c - pc) ** 2)
                val = dp[r - 1, pc] + step_pen
                if val < best_v:
                    best_v = val
                    best_c = pc
            dp[r, c] = best_v + cost[r, c]
            back[r, c] = best_c

    path_c = np.zeros(n_y, dtype=np.float32)
    cur = int(np.argmin(dp[-1]))
    for r in range(n_y - 1, -1, -1):
        path_c[r] = float(cur)
        cur = int(back[r, cur])

    path_x = gaussian_filter1d(x_min + path_c, sigma=max(3.5, n_y * 0.045), mode="nearest")
    path_y = np.arange(y0, y1 + 1, dtype=np.float32)
    idxs = np.linspace(0, n_y - 1, 18).astype(np.int32)
    pts = [[round(float(path_x[i]), 1), round(float(path_y[i]), 1)] for i in idxs]
    gill_mid_x = float(np.median(path_x))
    return gill_mid_x, pts, preoperc_pts


def render_qc_montage(
    side_rgb: np.ndarray,
    bare_rgb: np.ndarray,
    body_mask: np.ndarray,
    top_pts: np.ndarray,
    bot_pts: np.ndarray,
    eye: dict[str, float],
    mouth: dict[str, Any],
    top_res: dict[str, Any],
    fin_meta: dict[str, Any],
    gill_curve_pts: list[list[float]],
    out_dir: Path,
):
    """Save a crisp 3-row visual QC sheet:
       Row 1: Approved side.png with body contour (green), eye (yellow), mouth (red), pectoral root->tip (cyan)
       Row 2: Aligned clean finless bare_side.png (with contour check)
       Row 3: Top view with extracted body width (green) and detected pectoral sweep/angle (cyan) + fin strip
    """
    H, W = side_rgb.shape[:2]
    # Row 1: Side art + overlays
    r1 = Image.fromarray(np.round(np.clip(side_rgb, 0, 1) * 255).astype(np.uint8))
    d1 = ImageDraw.Draw(r1)
    d1.line([tuple(p) for p in top_pts], fill=(60, 255, 110), width=2)
    d1.line([tuple(p) for p in bot_pts], fill=(60, 255, 110), width=2)
    ex, ey, er = eye["cx"], eye["cy"], eye["r"]
    d1.ellipse([ex - er, ey - er, ex + er, ey + er], outline=(255, 230, 60), width=2)
    mcx, mcy = mouth["corner_px"]
    mtx, mty = mouth["tip_px"]
    d1.line([(mcx, mcy), (mtx, mty)], fill=(255, 70, 70), width=3)
    d1.ellipse([mcx - 4, mcy - 4, mcx + 4, mcy + 4], fill=(255, 70, 70))
    if "pectoral" in fin_meta and "root_px" in fin_meta["pectoral"]:
        prx, pry = fin_meta["pectoral"]["root_px"]
        ptx, pty = fin_meta["pectoral"]["tip_px"]
        d1.line([(prx, pry), (ptx, pty)], fill=(40, 240, 255), width=3)
        d1.ellipse([prx - 5, pry - 5, prx + 5, pry + 5], fill=(40, 240, 255))
    if len(gill_curve_pts) >= 2:
        d1.line([tuple(p) for p in gill_curve_pts], fill=(255, 40, 220), width=3)
    for fname, fmeta in fin_meta.items():
        x0, y0, x1, y1 = fmeta["bbox"]
        d1.rectangle([x0, y0, x1, y1], outline=(255, 180, 50), width=2)
        d1.text((x0 + 4, max(2, y0 - 12)), fname, fill=(255, 220, 90))

    # Row 2: Aligned clean finless bare body
    bg = np.array([0.28, 0.28, 0.28], dtype=np.float32)
    r2_arr = np.where(body_mask[:, :, None], bare_rgb, bg[None, None, :])
    r2 = Image.fromarray(np.round(np.clip(r2_arr, 0, 1) * 255).astype(np.uint8))
    d2 = ImageDraw.Draw(r2)
    d2.text((12, 10), f"ALIGNED BARE BODY (mouth={mouth['mode']}, W/L={top_res['target_w_over_L']:.3f} [{top_res['width_source']}])", fill=(240, 255, 200))

    # Row 3: Top view analysis
    td = top_res["top_debug"]
    t_rgb = td["top_rgb"]
    th, tw = t_rgb.shape[:2]
    t_img = Image.fromarray(np.round(np.clip(t_rgb, 0, 1) * 255).astype(np.uint8))
    dt = ImageDraw.Draw(t_img)
    cy = td["cy_top"]
    L_t = float(td["tx1"] - td["tx0"])
    xs_u = td["tx0"] + td["u_b"] * L_t
    pts_up = [(float(x), float(cy - hw)) for x, hw in zip(xs_u[::4], td["body_hw_clean"][::4])]
    pts_dn = [(float(x), float(cy + hw)) for x, hw in zip(xs_u[::4], td["body_hw_clean"][::4])]
    if len(pts_up) >= 2:
        dt.line(pts_up, fill=(60, 255, 110), width=3)
        dt.line(pts_dn, fill=(60, 255, 110), width=3)
    pt = top_res["pectoral_top"]
    if pt.get("detected_in_top"):
        xr, xt = pt["x_root_top_px"], pt["x_tip_top_px"]
        yr, yt = pt["y_root_px"], pt["y_tip_px"]
        dt.line([(xr, cy - yr), (xt, cy - yt)], fill=(40, 240, 255), width=4)
        dt.line([(xr, cy + yr), (xt, cy + yt)], fill=(40, 240, 255), width=4)
    dt.text((12, 10), f"TOP VIEW: pec_ang_out={pt['ang_out_deg']} deg | span_y/L={pt['pec_span_y_over_L']} | raw W/L={top_res['w_top_raw_over_L']} -> target {top_res['target_w_over_L']}", fill=(240, 255, 200))
    t_img = t_img.resize((W, int(round(th * W / tw))), Image.Resampling.LANCZOS)

    # Row 4: Cutout fins strip on checkerboard/slate
    strip_h = 220
    r4 = Image.new("RGB", (W, strip_h), (48, 52, 58))
    d4 = ImageDraw.Draw(r4)
    fin_names = list(fin_meta.keys())
    slot_w = max(1, W // max(1, len(fin_names)))
    for i, fn in enumerate(fin_names):
        im_f = Image.open(out_dir / f"fin_{fn}.png").convert("RGBA")
        scale_f = min((slot_w - 24) / max(1, im_f.width), (strip_h - 36) / max(1, im_f.height))
        nw, nh = max(1, int(im_f.width * scale_f)), max(1, int(im_f.height * scale_f))
        im_fr = im_f.resize((nw, nh), Image.Resampling.LANCZOS)
        ox = i * slot_w + (slot_w - nw) // 2
        oy = 26 + (strip_h - 32 - nh) // 2
        r4.paste(im_fr, (ox, oy), im_fr)
        d4.text((i * slot_w + 10, 6), f"fin_{fn} ({im_f.width}x{im_f.height})", fill=(240, 240, 250))

    total_h = r1.height + r2.height + t_img.height + r4.height
    canvas = Image.new("RGB", (W, total_h), (30, 30, 34))
    y_cur = 0
    for im in (r1, r2, t_img, r4):
        canvas.paste(im, (0, y_cur))
        y_cur += im.height
    canvas.save(out_dir / "donors_qc.jpg", quality=92)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--species", required=True)
    ap.add_argument("--side", required=True, type=Path)
    ap.add_argument("--bare", required=True, type=Path)
    ap.add_argument("--top", required=True, type=Path)
    ap.add_argument("--obj", type=Path, default=None)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--config", type=Path, default=None)
    ap.add_argument("--width-override", type=float, default=None)
    args = ap.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(args.config.read_text()) if args.config and args.config.exists() else {}

    side_rgb = np.asarray(Image.open(args.side).convert("RGB"), dtype=np.float32) / 255.0
    bare_rgb_raw = np.asarray(Image.open(args.bare).convert("RGB"), dtype=np.float32) / 255.0
    top_rgb = np.asarray(Image.open(args.top).convert("RGB"), dtype=np.float32) / 255.0

    side_fg, side_soft_alpha, bg_side, _ = extract_fg(side_rgb)
    bare_fg_raw, _, _, _ = extract_fg(bare_rgb_raw)

    sx0, sy0, sx1, sy1 = bbox_of(side_fg)
    bare_rgb, body_mask, reg_info = register_bare_to_side(side_rgb, side_fg, bare_rgb_raw, bare_fg_raw)
    top_pts, bot_pts, bx0, bx1 = extract_body_contours(body_mask)

    # Preserve authentic caudal-peduncle body markings (e.g. blue_tang's yellow scalpel wedge) inside bare body
    # ONLY where side_rgb genuinely differs strongly in hue/chroma from bare_rgb near the peduncle (zero flat-tone vertical seam!)
    H_s, W_s = side_rgb.shape[:2]
    yy_p, xx_p = np.mgrid[:H_s, :W_s]
    body_len_s = float(max(1, bx1 - bx0))
    yt_p = np.interp(xx_p[0], top_pts[:, 0], top_pts[:, 1])
    yb_p = np.interp(xx_p[0], bot_pts[:, 0], bot_pts[:, 1])
    ped_color_diff = np.linalg.norm(side_rgb - bare_rgb, axis=2) > 0.25
    ped_keep = (
        binary_erosion(body_mask, iterations=2)
        & (xx_p <= bx0 + 0.22 * body_len_s)
        & (yy_p >= yt_p[None, :] + 3.0)
        & (yy_p <= yb_p[None, :] - 3.0)
        & ped_color_diff
    )
    ped_keep = binary_opening(ped_keep, iterations=1)
    ped_keep = binary_dilation(ped_keep, iterations=2)
    ped_w = gaussian_filter(ped_keep.astype(np.float32), 2.0) * body_mask.astype(np.float32)
    bare_rgb = bare_rgb * (1.0 - ped_w[:, :, None]) + side_rgb * ped_w[:, :, None]

    # Seamless padded finless body donor (erode 3px so zero background edge halo bleeds!)
    body_inner = binary_erosion(body_mask, iterations=3)
    if not np.any(body_inner):
        body_inner = body_mask
    _, idx_b = distance_transform_edt(~body_inner, return_indices=True)
    bare_padded = bare_rgb[idx_b[0], idx_b[1]]

    vis_bare = np.where(body_mask[:, :, None], bare_rgb, bg_side[None, None, :])
    Image.fromarray(np.round(np.clip(vis_bare, 0, 1) * 255).astype(np.uint8)).save(out_dir / "clean_finless_side_vis.png")
    Image.fromarray(np.round(np.clip(bare_padded, 0, 1) * 255).astype(np.uint8)).save(out_dir / "clean_finless_side_padded.png")
    Image.fromarray(np.round(np.clip(side_rgb, 0, 1) * 255).astype(np.uint8)).save(out_dir / "side_ref.png")

    obj_stats = measure_obj_trunk_width(args.obj)
    top_res = analyze_top_view(top_rgb, bx0, bx1, sx0, sx1, obj_stats, width_override=args.width_override or cfg.get("width_override"))
    # Save clean finless dorsal top-down body texture (mapped cleanly to [0..1] along body x and [-1..+1] across width!)
    td = top_res["top_debug"]
    t_rgb = td["top_rgb"]
    th_t, tw_t = t_rgb.shape[:2]
    cy_t = float(td["cy_top"])
    tx0_t, tx1_t = float(td["tx0"]), float(td["tx1"])
    L_t = max(1.0, tx1_t - tx0_t)
    u_ped_t = float(td["u_ped_top"])
    u_b_t = td["u_b"]
    hw_b_t = td["body_hw_clean"]
    # Build normalized (256 height x 1024 width) dorsal texture strip: col = s in [0..1] (peduncle->snout), row = y/hw in [-1..+1]
    d_w, d_h = 1024, 256
    s_grid = np.linspace(0.0, 1.0, d_w, dtype=np.float32)
    r_grid = np.linspace(-0.88, 0.88, d_h, dtype=np.float32)  # stay slightly inside body edge (0.88) to avoid bg halo!
    u_grid = u_ped_t + s_grid * (1.0 - u_ped_t)
    hw_grid = np.interp(u_grid, u_b_t, hw_b_t)
    px_t = np.clip(tx0_t + u_grid[None, :] * L_t, 0.0, tw_t - 1.001)
    py_t = np.clip(cy_t + r_grid[:, None] * hw_grid[None, :], 0.0, th_t - 1.001)
    ix0 = np.floor(px_t).astype(np.int32); iy0 = np.floor(py_t).astype(np.int32)
    ix1 = np.minimum(ix0 + 1, tw_t - 1); iy1 = np.minimum(iy0 + 1, th_t - 1)
    fx_t = (px_t - ix0)[:, :, None]; fy_t = (py_t - iy0)[:, :, None]
    dorsal_strip = (
        (t_rgb[iy0, ix0] * (1.0 - fx_t) + t_rgb[iy0, ix1] * fx_t) * (1.0 - fy_t)
        + (t_rgb[iy1, ix0] * (1.0 - fx_t) + t_rgb[iy1, ix1] * fx_t) * fy_t
    )
    # Symmetrize dorsal strip gently left/right so top lighting is spotless and even!
    dorsal_strip = 0.5 * (dorsal_strip + dorsal_strip[::-1, :, :])
    Image.fromarray(np.round(np.clip(dorsal_strip, 0, 1) * 255).astype(np.uint8)).save(out_dir / "clean_dorsal_top_strip.png")

    eye = detect_eye(bare_rgb, body_mask, bx0, bx1, top_pts, bot_pts)
    if "eye_override" in cfg:
        eye.update(cfg["eye_override"])
    mouth = detect_mouth(bare_rgb, body_mask, bx0, bx1, top_pts, bot_pts, eye)
    if "mouth_override" in cfg:
        mouth.update(cfg["mouth_override"])

    fin_meta, pec_mask = extract_fins(
        side_rgb, side_fg, side_soft_alpha, bare_rgb, body_mask,
        top_pts, bot_pts, bx0, bx1, eye, out_dir, cfg,
    )

    gill_post_px, gill_curve_pts, preoperc_curve_pts = detect_real_gill_curve(
        side_rgb, bare_rgb, pec_mask, body_mask, top_pts, bot_pts, bx0, bx1, eye, fin_meta, cfg
    )

    render_qc_montage(
        side_rgb, bare_rgb, body_mask, top_pts, bot_pts,
        eye, mouth, top_res, fin_meta, gill_curve_pts, out_dir,
    )

    # Coordinate frame: total side-view fish length (sx1 - sx0) = 1.0 in 3D, centered at X=0, Z=0!
    cx = 0.5 * (sx0 + sx1)
    cy = 0.5 * (sy0 + sy1)
    scale = float(max(1, sx1 - sx0))

    # Compute true 3D pectoral angle & length combining Side + Top!
    pec_3d = dict(top_res["pectoral_top"])
    if "pectoral" in fin_meta and "root_px" in fin_meta["pectoral"]:
        prx, pry = fin_meta["pectoral"]["root_px"]
        ptx, pty = fin_meta["pectoral"]["tip_px"]
        dx_s = max(0.01, (prx - ptx) / scale)
        dz_s = (pry - pty) / scale  # positive = sweeps upward, negative = sweeps downward
        dy_t = float(pec_3d["pec_span_y_over_L"])
        # True 3D pectoral length vs side projected length -> foreshortening factor
        len_side = math.hypot(dx_s, dz_s)
        len_3d = math.hypot(dx_s, dy_t, dz_s)
        # Yaw angle in XY plane using side dx & top dy (clamped realistically!)
        ang_out_combined = float(np.clip(math.degrees(math.atan2(dy_t, max(dx_s, 0.03))), 20.0, 56.0))
        pec_3d.update({
            "dx_side_L": round(dx_s, 4),
            "dz_side_L": round(dz_s, 4),
            "len_side_L": round(len_side, 4),
            "len_3d_L": round(len_3d, 4),
            "ang_out_deg_combined": round(ang_out_combined, 1),
        })

    meta = {
        "species": args.species,
        "side_image_size": [int(side_rgb.shape[1]), int(side_rgb.shape[0])],
        "side_bbox": [sx0, sy0, sx1, sy1],
        "body_x_span": [int(bx0), int(bx1)],
        "gill_post_px": round(gill_post_px, 1),
        "gill_curve_pts": gill_curve_pts,
        "preoperc_curve_pts": preoperc_curve_pts,
        "side_origin": {"cx": round(cx, 2), "cy": round(cy, 2), "scale": round(scale, 2)},
        "registration": reg_info,
        "obj_stats": obj_stats,
        "width_calibration": {
            "w_top_raw_over_L": top_res["w_top_raw_over_L"],
            "target_w_over_L": top_res["target_w_over_L"],
            "width_source": top_res["width_source"],
        },
        "pectoral_3d": pec_3d,
        "eye": eye,
        "mouth": mouth,
        "body_top_pts": np.round(top_pts, 2).tolist(),
        "body_bot_pts": np.round(bot_pts, 2).tolist(),
        "top_hw_pts": np.round(top_res["top_hw_pts"], 2).tolist(),
        "fins": fin_meta,
    }
    (out_dir / "donors_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"DONORS_READY [{args.species}]: reg_ncc={reg_info['ncc_score']} W/L={top_res['target_w_over_L']}({top_res['width_source']}) "
          f"pec_ang={pec_3d.get('ang_out_deg_combined', pec_3d['ang_out_deg'])}deg mouth={mouth['mode']} fins={list(fin_meta.keys())}")


if __name__ == "__main__":
    main()
