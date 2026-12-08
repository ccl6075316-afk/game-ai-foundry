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


def _rasterize_obj_thickness(
    Vn: np.ndarray,
    F: np.ndarray,
    ax_a: int,
    ax_b: int,
    ax_ray: int,
    a_vals: np.ndarray,
    b_vals: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Exact orthographic ray-cast thickness map T[nb, na] = max(ray) - min(ray) along ax_ray."""
    na, nb = len(a_vals), len(b_vals)
    r_min = np.full((nb, na), np.inf, dtype=np.float64)
    r_max = np.full((nb, na), -np.inf, dtype=np.float64)
    A0, B0, R0 = Vn[F[:, 0], ax_a], Vn[F[:, 0], ax_b], Vn[F[:, 0], ax_ray]
    A1, B1, R1 = Vn[F[:, 1], ax_a], Vn[F[:, 1], ax_b], Vn[F[:, 1], ax_ray]
    A2, B2, R2 = Vn[F[:, 2], ax_a], Vn[F[:, 2], ax_b], Vn[F[:, 2], ax_ray]
    da = float(a_vals[1] - a_vals[0])
    db = float(b_vals[1] - b_vals[0])
    a_lo = np.clip(np.floor((np.minimum(np.minimum(A0, A1), A2) - a_vals[0]) / da).astype(np.int32), 0, na - 1)
    a_hi = np.clip(np.ceil((np.maximum(np.maximum(A0, A1), A2) - a_vals[0]) / da).astype(np.int32), 0, na - 1)
    b_lo = np.clip(np.floor((np.minimum(np.minimum(B0, B1), B2) - b_vals[0]) / db).astype(np.int32), 0, nb - 1)
    b_hi = np.clip(np.ceil((np.maximum(np.maximum(B0, B1), B2) - b_vals[0]) / db).astype(np.int32), 0, nb - 1)
    for t in range(len(F)):
        ia0, ia1, ib0, ib1 = int(a_lo[t]), int(a_hi[t]), int(b_lo[t]), int(b_hi[t])
        v0a, v0b = A1[t] - A0[t], B1[t] - B0[t]
        v1a, v1b = A2[t] - A0[t], B2[t] - B0[t]
        det = v0a * v1b - v1a * v0b
        if abs(det) < 1e-12:
            continue
        inv_det = 1.0 / det
        ga = a_vals[ia0:ia1 + 1][None, :] - A0[t]
        gb = b_vals[ib0:ib1 + 1][:, None] - B0[t]
        u = (ga * v1b - v1a * gb) * inv_det
        v = (v0a * gb - ga * v0b) * inv_det
        w = 1.0 - u - v
        hit = (u >= -1e-4) & (v >= -1e-4) & (w >= -1e-4)
        if not np.any(hit):
            continue
        rv = w * R0[t] + u * R1[t] + v * R2[t]
        sub_min = r_min[ib0:ib1 + 1, ia0:ia1 + 1]
        sub_max = r_max[ib0:ib1 + 1, ia0:ia1 + 1]
        sub_min[hit] = np.minimum(sub_min[hit], rv[hit])
        sub_max[hit] = np.maximum(sub_max[hit], rv[hit])
    valid = np.isfinite(r_min) & np.isfinite(r_max)
    thick = np.where(valid, np.maximum(0.0, r_max - r_min), 0.0)
    return thick, valid, r_min, r_max


def _measure_paired_fin_blade_thickness(
    Vn: np.ndarray,
    F: np.ndarray,
    x_grid: np.ndarray,
    w_body: np.ndarray,
    W_body_max: float,
    x_lo: float,
    x_hi: float,
    z_max_rel: float | None = None,
) -> list[list[float]] | None:
    """Measure TRUE perpendicular blade thickness (via inward normal-ray casting) of detached pectoral/pelvic fin blades!

    Immune to pectoral/pelvic tilt angle (works identically for flat 0°, tilted 45°, or near-vertical 85° blades).
    Returns a 3x3 (root/mid/tip x trailing/mid/leading) ratio grid t_blade / W_body_max!
    """
    P0, P1, P2 = Vn[F[:, 0]], Vn[F[:, 1]], Vn[F[:, 2]]
    C = (P0 + P1 + P2) / 3.0
    E1, E2 = P1 - P0, P2 - P0
    N = np.cross(E1, E2)
    area2 = np.linalg.norm(N, axis=1)
    ok_n = area2 > 1e-10
    N[ok_n] /= area2[ok_n, None]

    # Detached fin triangles: |Y| strictly outside body flank half-width + margin, inside [x_lo..x_hi]
    hw_at_c = 0.5 * np.interp(C[:, 0], x_grid, w_body)
    sel = ok_n & (C[:, 0] >= x_lo) & (C[:, 0] <= x_hi) & (np.abs(C[:, 2]) > hw_at_c + 0.012)
    if z_max_rel is not None:
        z_lo_all, z_hi_all = float(Vn[:, 1].min()), float(Vn[:, 1].max())
        sel &= (C[:, 1] <= z_lo_all + z_max_rel * max(1e-5, z_hi_all - z_lo_all))
    fin_idx = np.where(sel)[0]
    if len(fin_idx) < 12:
        return None

    # Use positive-Y side (or whichever side has more fin triangles)
    pos_idx = fin_idx[C[fin_idx, 2] > 0.0]
    neg_idx = fin_idx[C[fin_idx, 2] < 0.0]
    side_idx = pos_idx if len(pos_idx) >= len(neg_idx) else neg_idx
    if len(side_idx) < 8:
        return None

    # Subsample up to 180 triangles on that fin for ultra-fast vectorized Möller-Trumbore normal-ray thickness!
    if len(side_idx) > 180:
        pick = np.linspace(0, len(side_idx) - 1, 180).astype(np.int32)
        q_idx = side_idx[pick]
    else:
        q_idx = side_idx

    # All candidate target triangles on the same fin side
    t_P0, t_E1, t_E2 = P0[side_idx], E1[side_idx], E2[side_idx]
    max_t = 0.14 * W_body_max  # blade cannot exceed 14% of max body width

    samples = []  # (t_span in [0..1], t_chord in [0..1], thick_ratio)
    y_abs_s = np.abs(C[side_idx, 2])
    y_min_f, y_max_f = float(np.percentile(y_abs_s, 5)), float(np.percentile(y_abs_s, 98))
    z_min_f, z_max_f = float(np.percentile(C[side_idx, 1], 5)), float(np.percentile(C[side_idx, 1], 95))
    y_span_f = max(1e-4, y_max_f - y_min_f)
    z_span_f = max(1e-4, z_max_f - z_min_f)

    for qi in q_idx:
        orig = C[qi]
        n_q = N[qi]
        best_d = None
        for sgn in (-1.0, 1.0):
            D = sgn * n_q
            h = np.cross(D[None, :], t_E2)
            a = np.sum(t_E1 * h, axis=1)
            m = np.abs(a) > 1e-10
            if not np.any(m):
                continue
            f_inv = 1.0 / a[m]
            s = orig[None, :] - t_P0[m]
            u = f_inv * np.sum(s * h[m], axis=1)
            m2 = (u >= -1e-4) & (u <= 1.0001)
            if not np.any(m2):
                continue
            q_vec = np.cross(s[m2], t_E1[m][m2])
            v = f_inv[m2] * np.sum(D[None, :] * q_vec, axis=1)
            m3 = (v >= -1e-4) & (u[m2] + v <= 1.0001)
            if not np.any(m3):
                continue
            t_hit = f_inv[m2][m3] * np.sum(t_E2[m][m2][m3] * q_vec[m3], axis=1)
            pos_hits = t_hit[(t_hit > 1e-4) & (t_hit <= max_t)]
            if len(pos_hits):
                d_min = float(pos_hits.min())
                if best_d is None or d_min < best_d:
                    best_d = d_min
        if best_d is not None:
            t_sp = float(np.clip((abs(orig[2]) - y_min_f) / y_span_f, 0.0, 1.0))
            t_ch = float(np.clip((orig[1] - z_min_f) / z_span_f, 0.0, 1.0))
            samples.append((t_sp, t_ch, best_d / W_body_max))

    if len(samples) < 6:
        return None
    arr = np.asarray(samples, dtype=np.float64)
    grid = np.zeros((3, 3), dtype=np.float64)
    for i, (sa, sb) in enumerate(((0.0, 0.36), (0.36, 0.72), (0.72, 1.01))):
        for j, (ca, cb) in enumerate(((0.0, 0.34), (0.34, 0.67), (0.67, 1.01))):
            m = (arr[:, 0] >= sa) & (arr[:, 0] < sb) & (arr[:, 1] >= ca) & (arr[:, 1] < cb)
            if np.any(m):
                grid[i, j] = float(np.median(arr[m, 2]))
    return _sanitize_fin_ratio_grid(grid, root_cap=0.11, mid_cap=0.075, tip_cap=0.042, min_tip=0.003)


def _sanitize_fin_ratio_grid(
    grid: np.ndarray,
    root_cap: float = 0.13,
    mid_cap: float = 0.090,
    tip_cap: float = 0.050,
    min_tip: float = 0.003,
) -> list[list[float]]:
    """Fill any sparse cells smoothly from neighbors and enforce realistic monotonic root >= mid >= tip taper."""
    g = grid.copy().astype(np.float64)
    caps = [root_cap, mid_cap, tip_cap]
    # Fill missing cells within each row first, then from global median
    valid_all = g[g > 1e-4]
    fallback = float(np.median(valid_all)) if len(valid_all) else 0.032
    for i in range(3):
        row = g[i]
        nz = row[row > 1e-4]
        r_med = float(np.median(nz)) if len(nz) else (fallback * (1.25 if i == 0 else (0.85 if i == 1 else 0.45)))
        for j in range(3):
            if g[i, j] <= 1e-4:
                g[i, j] = r_med
            g[i, j] = float(np.clip(g[i, j], min_tip, caps[i]))
    # Enforce gentle monotonic taper root >= mid >= tip per column while preserving front-vs-rear asymmetry!
    for j in range(3):
        g[2, j] = float(np.clip(g[2, j], min_tip, tip_cap))
        g[1, j] = float(np.clip(max(g[1, j], g[2, j] * 1.15), min_tip * 1.25, mid_cap))
        g[0, j] = float(np.clip(max(g[0, j], g[1, j] * 1.15), min_tip * 1.50, root_cap))
    return [[round(float(v), 4) for v in row] for row in g]


def measure_obj_trunk_width(obj_path: Path | None, cfg: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Measure BOTH the EXACT fin-free top-view longitudinal width profile W_obj(s in [0..1])
    AND multi-point (3x3) fin-to-body thickness ratios (t_fin / W_body_max) directly from local .obj!

    Uses 3D orthographic vertical-thickness slicing (`_rasterize_obj_thickness`) so outstretched pectoral & pelvic
    fins (whether horizontal OR near-vertical like giant_grouper!) are 100% excluded from trunk width,
    preserving exact species-specific concave rear tapers and measuring true fin thickness proportions!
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
    iqr_all = np.array([float(np.percentile(V[:, a], 85) - np.percentile(V[:, a], 15)) for a in range(3)])
    l_ax = int(np.argmax(spans))
    # Tall-finned fish guard (e.g. ocean_sunfish): if vertical fin span exceeds body length, core torso IQR picks l_ax!
    l_iqr = int(np.argmax(iqr_all))
    if l_iqr != l_ax and iqr_all[l_iqr] > 1.35 * max(1e-6, iqr_all[l_ax]):
        l_ax = l_iqr
    rem_axes = [a for a in (0, 1, 2) if a != l_ax]
    L = float(spans[l_ax])
    if L < 1e-6:
        return None
    X = (V[:, l_ax] - V[:, l_ax].min()) / L  # 0..1 along total fish length
    # Tail-Fin Flatness Theorem: a vertical caudal fin is razor-thin laterally (w_ax) and tall
    # vertically (h_ax), yielding flatness ratio 7x..72x at the tail end even on round/flat-bellied
    # fish (alligator_gar, amur_sturgeon) where torso p85-p15 width can exceed vertical height.
    def _end_flatness(mask):
        if int(mask.sum()) < 12:
            return 0.0, rem_axes[0], rem_axes[1]
        s0 = float(np.percentile(V[mask, rem_axes[0]], 98) - np.percentile(V[mask, rem_axes[0]], 2))
        s1 = float(np.percentile(V[mask, rem_axes[1]], 98) - np.percentile(V[mask, rem_axes[1]], 2))
        if s0 <= s1:
            return s1 / max(1e-5, s0), rem_axes[0], rem_axes[1]
        return s0 / max(1e-5, s1), rem_axes[1], rem_axes[0]

    fl_lo, w_lo, h_lo = _end_flatness(X <= 0.14)
    fl_hi, w_hi, h_hi = _end_flatness(X >= 0.86)
    tail_identified = False
    if max(fl_lo, fl_hi) >= 2.5:
        tail_identified = True
        if fl_hi > fl_lo:
            w_ax, h_ax = w_hi, h_hi
            X = 1.0 - X  # put tail at X=0, head at X=1
        else:
            w_ax, h_ax = w_lo, h_lo
    else:
        # Fallback for non-vertical tails: core torso spread (p85 - p15)
        iqr_rem = [float(np.percentile(V[:, a], 85) - np.percentile(V[:, a], 15)) for a in rem_axes]
        w_ax, h_ax = (rem_axes[0], rem_axes[1]) if iqr_rem[0] <= iqr_rem[1] else (rem_axes[1], rem_axes[0])

    w_center = float(np.median(V[:, w_ax]))
    Y = (V[:, w_ax] - w_center) / L
    h_min, h_max = float(V[:, h_ax].min()), float(V[:, h_ax].max())
    H_span = max(1e-6, h_max - h_min)
    Z = (V[:, h_ax] - 0.5 * (h_min + h_max)) / H_span  # -0.5..+0.5

    # Fallback head orientation if tail flatness did not decide
    if not tail_identified:
        if np.percentile(np.abs(Y[X < 0.35]), 90) > np.percentile(np.abs(Y[X > 0.65]), 90):
            X = 1.0 - X

    # Orient Z so dorsal (pectoral-free upper half) is +Z BEFORE extracting top-view width!
    mid_z = (X >= 0.45) & (X <= 0.80)
    Z_ori = Z.copy()
    if np.any(mid_z & (Z_ori > 0.0)) and np.any(mid_z & (Z_ori <= 0.0)):
        if np.percentile(np.abs(Y[mid_z & (Z_ori > 0.0)]), 96) > np.percentile(np.abs(Y[mid_z & (Z_ori <= 0.0)]), 96):
            Z_ori = -Z_ori

    T_arr = np.asarray(faces, dtype=np.int32)
    Z_L = (Z_ori + 0.5) * (H_span / L)  # 0..H_L in normalized total-length units
    H_L = float(Z_L.max() - Z_L.min())
    Vn = np.column_stack([X, Z_L, Y])  # col0=X(tail->snout), col1=Z_up(0..H_L), col2=Y_lat

    # 1) EXACT FIN-FREE TOP-VIEW BODY WIDTH PROFILE via 3D vertical-thickness slice!
    nx, ny = 128, 129
    u_dense = np.linspace(0.004, 0.996, nx)
    y_abs_max = max(0.05, float(np.abs(Y).max()) * 1.02)
    y_grid = np.linspace(-y_abs_max, y_abs_max, ny)
    dz_top, v_top, _, _ = _rasterize_obj_thickness(Vn, T_arr, 0, 2, 1, u_dense, y_grid)
    iy_mid = ny // 2
    dy_step = max(1e-6, float(y_grid[1] - y_grid[0]))
    # Sample trunk reference height just outside thin midline dorsal/anal fins (|y| ~= 0.018*L)
    # so tall sickle 2nd dorsal / anal fins (e.g. yellowfin_tuna) NEVER inflate h_c and pinch the rear trunk!
    off_y = max(2, min(ny // 4, int(round(0.018 / dy_step))))
    w_raw = np.zeros(nx, dtype=np.float64)
    for ix in range(nx):
        col_dz = dz_top[:, ix]
        col_v = v_top[:, ix]
        h_c_mid = float(np.max(col_dz[max(0, iy_mid - 2):min(ny, iy_mid + 3)]))
        if h_c_mid <= 1e-4:
            if ix > 0:
                w_raw[ix] = w_raw[ix - 1]
            continue
        sh_vals = [float(col_dz[j]) for j in (iy_mid - off_y, iy_mid + off_y) if 0 <= j < ny and col_v[j]]
        h_c = min(h_c_mid, max(sh_vals)) if sh_vals else h_c_mid
        hw_sum = 0.0
        for sgn in (1, -1):
            hw = 0.0
            for step in range(1, ny // 2):
                iy = iy_mid + sgn * step
                if not col_v[iy]:
                    break
                # Stop strictly before any attached pectoral/pelvic blade collar (dz < 0.30 * h_c in fin zone;
                # extends to u=0.86 so forward-set horizontal pectoral wings on sturgeon/bottom-dwellers are excluded)
                if 0.35 <= u_dense[ix] <= 0.86 and abs(y_grid[iy]) > 0.025 and col_dz[iy] < 0.30 * h_c:
                    break
                hw = abs(y_grid[iy])
            hw_sum += hw
        w_raw[ix] = hw_sum

    # Gentle chord clamp ONLY across the tiny pectoral/pelvic root attachment collar (never flattens real concave rear taper!)
    w_clean = w_raw.copy()
    for _ in range(10):
        wn = w_clean.copy()
        for k in (6, 4):
            w_chord = 0.5 * (np.roll(wn, k) + np.roll(wn, -k))
            m_sp = (u_dense >= 0.32) & (u_dense <= 0.86) & (wn > w_chord * 1.035)
            wn[m_sp] = w_chord[m_sp] * 1.008
        w_clean = wn
    if cfg and bool(cfg.get("obj_preserve_shoulder", False)):
        # For round-shouldered pelagic predators (e.g. blue_marlin, swordfish) where long bills shift
        # the real trunk shoulder peak into u in [0.40..0.76], recover true pectoral-free upper-trunk width!
        z_mid_b = 0.5 * (float(np.percentile(Z_L[(X > 0.40) & (X < 0.72)], 10)) + float(np.percentile(Z_L[(X > 0.40) & (X < 0.72)], 90)))
        h_b_est = max(0.05, float(np.percentile(Z_L[(X > 0.40) & (X < 0.72)], 90) - np.percentile(Z_L[(X > 0.40) & (X < 0.72)], 10)))
        for ix in range(nx):
            if 0.25 <= u_dense[ix] <= 0.82:
                sel_u = (np.abs(X - u_dense[ix]) < 0.018) & (Z_L >= z_mid_b - 0.08 * h_b_est) & (Z_L <= z_mid_b + 0.34 * h_b_est)
                if np.sum(sel_u) >= 8:
                    w_up_loc = 2.0 * float(np.percentile(np.abs(Y[sel_u]), 98))
                    if w_up_loc > w_clean[ix]:
                        w_clean[ix] = w_up_loc
    w_dense = gaussian_filter1d(w_clean, sigma=1.6, mode="nearest")
    snout_m = u_dense > 0.90
    w_dense[snout_m] = 0.78 * w_raw[snout_m] + 0.22 * w_dense[snout_m]

    # Find u_ped_obj: leftmost point in [0.14..0.28] where body begins (width >= 16% of max trunk width)
    w_peak = float(np.percentile(w_dense[(u_dense >= 0.38) & (u_dense <= 0.86)], 98))
    ped_cands = np.where((u_dense >= 0.14) & (u_dense <= 0.28) & (w_dense >= w_peak * 0.16))[0]
    u_ped_obj = float(u_dense[ped_cands[0]]) if len(ped_cands) else 0.18

    s_stations = np.linspace(0.0, 1.0, 40)
    u_stations = u_ped_obj + s_stations * (0.996 - u_ped_obj)
    w_smooth = np.interp(u_stations, u_dense, w_dense)
    w_smooth[0] = float(np.clip(w_smooth[0], 0.008, w_peak * 0.28))
    w_smooth[-1] = float(np.clip(w_smooth[-1], 0.010, w_peak * 0.42))
    W_body_max_obj = max(1e-4, float(w_smooth.max()))

    # 2) EXACT MULTI-POINT (3x3) LOCAL .OBJ FIN-TO-BODY THICKNESS RATIOS (t_fin / W_body_max_obj)!
    nz = 72
    z_grid = np.linspace(float(Z_L.min()) + 0.002, float(Z_L.max()) - 0.002, nz)
    ty_side, v_side, _, _ = _rasterize_obj_thickness(Vn, T_arr, 0, 1, 2, u_dense, z_grid)
    dor_mask = np.zeros_like(v_side)
    ana_mask = np.zeros_like(v_side)
    cau_mask = v_side & (u_dense[None, :] <= u_ped_obj - 0.005) & (ty_side < 0.22 * W_body_max_obj)

    for ix in range(nx):
        if u_dense[ix] < u_ped_obj + 0.02 or u_dense[ix] > 0.78:
            continue
        col_ty = ty_side[:, ix]
        col_v = v_side[:, ix]
        thr = min(0.18 * W_body_max_obj, max(0.006, 0.24 * w_dense[ix]))
        body_zs = np.where(col_v & (col_ty >= thr))[0]
        if len(body_zs) < 3:
            continue
        zb_lo, zb_hi = int(body_zs[0]), int(body_zs[-1])
        # Leave 3-bin margin above dorsal back / 2-bin below belly so curved body shoulder never leaks into fin root!
        if zb_hi + 3 < nz:
            dor_mask[zb_hi + 3:, ix] = col_v[zb_hi + 3:] & (col_ty[zb_hi + 3:] < thr)
        if u_dense[ix] < 0.56 and zb_lo - 2 > 0:
            ana_mask[:zb_lo - 2, ix] = col_v[:zb_lo - 2] & (col_ty[:zb_lo - 2] < thr)

    def _median_fin_grid(fmask: np.ndarray, mode: str, root_cap: float, mid_cap: float, tip_cap: float) -> list[list[float]] | None:
        zs, xs = np.where(fmask)
        if len(xs) < 6:
            return None
        grid = np.zeros((3, 3), dtype=np.float64)
        if mode == "caudal":
            z0f, z1f = int(zs.min()), int(zs.max())
            for j in range(3):
                za = z0f + j * (z1f - z0f) / 3.0
                zb = z0f + (j + 1) * (z1f - z0f) / 3.0
                sel_j = (zs >= za) & (zs <= zb)
                if not np.any(sel_j):
                    continue
                xj, zj = xs[sel_j], zs[sel_j]
                xa, xb = int(xj.min()), int(xj.max())
                if xb <= xa:
                    continue
                t_sp = (xb - xj) / float(xb - xa)  # 0=root(right), 1=tip(left)
                for i, (ta, tb) in enumerate(((0.08, 0.38), (0.38, 0.72), (0.72, 0.98))):
                    s = (t_sp >= ta) & (t_sp <= tb)
                    if np.any(s):
                        grid[i, j] = float(np.median(ty_side[zj[s], xj[s]])) / W_body_max_obj
        else:
            x0f, x1f = int(xs.min()), int(xs.max())
            for j in range(3):
                xa = x0f + j * (x1f - x0f) / 3.0
                xb = x0f + (j + 1) * (x1f - x0f) / 3.0
                sel_j = (xs >= xa) & (xs <= xb)
                if not np.any(sel_j):
                    continue
                xj, zj = xs[sel_j], zs[sel_j]
                za, zb = int(zj.min()), int(zj.max())
                if zb <= za:
                    continue
                t_sp = ((zj - za) / float(zb - za)) if mode == "dorsal" else ((zb - zj) / float(zb - za))
                for i, (ta, tb) in enumerate(((0.05, 0.38), (0.38, 0.72), (0.72, 0.98))):
                    s = (t_sp >= ta) & (t_sp <= tb)
                    if np.any(s):
                        grid[i, j] = float(np.median(ty_side[zj[s], xj[s]])) / W_body_max_obj
        return _sanitize_fin_ratio_grid(grid, root_cap=root_cap, mid_cap=mid_cap, tip_cap=tip_cap, min_tip=0.003)

    fin_ratios: dict[str, Any] = {}
    dg = _median_fin_grid(dor_mask, "dorsal", root_cap=0.11, mid_cap=0.078, tip_cap=0.045)
    if dg is not None:
        fin_ratios["dorsal"] = dg
    cg = _median_fin_grid(cau_mask, "caudal", root_cap=0.135, mid_cap=0.095, tip_cap=0.050)
    if cg is not None:
        fin_ratios["caudal"] = cg
    ag = _median_fin_grid(ana_mask, "anal", root_cap=0.105, mid_cap=0.075, tip_cap=0.045)
    if ag is not None:
        fin_ratios["anal"] = ag
    pg = _measure_paired_fin_blade_thickness(Vn, T_arr, u_dense, w_dense, W_body_max_obj, x_lo=0.38, x_hi=0.78)
    if pg is not None:
        fin_ratios["pectoral"] = pg
    plg = _measure_paired_fin_blade_thickness(Vn, T_arr, u_dense, w_dense, W_body_max_obj, x_lo=0.34, x_hi=0.70, z_max_rel=0.30)
    if plg is not None:
        fin_ratios["pelvic"] = plg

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

    # Extract normalized 2D vertical cross-section half-width ratios `y_ratio(s, zf)` directly from `.obj` `ty_side`
    # so flat/lenticular diamond species (e.g. ocean_sunfish) match local `.obj` Side + Front + Top 1:1!
    n_cs_s, n_cs_z = 24, 25
    cs_s_grid = np.linspace(0.0, 1.0, n_cs_s)
    cs_z_grid = np.linspace(0.0, 1.0, n_cs_z)
    cs_mat = np.zeros((n_cs_s, n_cs_z), dtype=np.float64)
    ell_fallback = np.sqrt(np.clip(1.0 - (2.0 * cs_z_grid - 1.0) ** 2, 0.0, 1.0))
    for i_s, sv in enumerate(cs_s_grid):
        u_q = u_ped_obj + sv * (0.992 - u_ped_obj)
        ix_c = int(np.argmin(np.abs(u_dense - u_q)))
        col_ty = ty_side[:, ix_c]
        col_v = v_side[:, ix_c]
        w_loc = max(1e-4, float(w_dense[ix_c]))
        thr_cs = min(0.18 * W_body_max_obj, max(0.008, 0.22 * w_loc))
        bzs = np.where(col_v & (col_ty >= thr_cs))[0]
        if len(bzs) >= 5:
            zb0, zb1 = int(bzs[0]), int(bzs[-1])
            # Extend 1 bin out on top & bottom to capture sharp keel taper to 0
            zb0_e = max(0, zb0 - 1)
            zb1_e = min(nz - 1, zb1 + 1)
            zf_src = np.linspace(0.0, 1.0, zb1_e - zb0_e + 1)
            prof = np.interp(cs_z_grid, zf_src, col_ty[zb0_e:zb1_e + 1])
            pmax = max(1e-5, float(prof.max()))
            prof = np.clip(prof / pmax, 0.0, 1.0)
            prof[0] = 0.0
            prof[-1] = 0.0
            cs_mat[i_s] = prof
        else:
            cs_mat[i_s] = ell_fallback
    cs_mat = gaussian_filter(cs_mat, sigma=(0.9, 0.7), mode="nearest")
    for i_s in range(n_cs_s):
        pm = float(cs_mat[i_s].max())
        if pm > 1e-4:
            cs_mat[i_s] /= pm
        cs_mat[i_s, 0] = 0.0
        cs_mat[i_s, -1] = 0.0

    return {
        "W_trunk_max_over_L": round(float(w_smooth.max()), 4),
        "u_ped_obj": round(u_ped_obj, 4),
        "H_bbox_over_L": round(float(H_span / L), 4),
        "W_bbox_over_L": round(float(spans[w_ax] / L), 4),
        "egg_skew": round(egg_skew, 4),
        "s_stations": [round(float(v), 4) for v in s_stations],
        "w_over_L_profile": [round(float(v), 4) for v in w_smooth],
        "obj_cross_section": {
            "s_grid": [round(float(v), 4) for v in cs_s_grid],
            "zf_grid": [round(float(v), 4) for v in cs_z_grid],
            "y_ratio": [[round(float(v), 4) for v in row] for row in cs_mat],
        },
        "fin_thickness_ratios": fin_ratios,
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


def build_verified_mouth_from_cfg(
    cfg: dict[str, Any],
    top_pts: np.ndarray,
    bot_pts: np.ndarray,
    body_x1: int,
) -> dict[str, Any] | None:
    """SOP v4.0 HARD GATE: Build mouth geometry metadata ONLY from explicit 2x-grid verified `lip_bands`
    (or explicit `lipless_beak_override` + `mouth_override` for hard-bill species).

    Old blind heuristic `detect_mouth()` has been permanently removed at the script level so uncalibrated
    `closed_slit` mouths can NEVER slip into 3D modeling silently.
    """
    lb = cfg.get("lip_bands")
    if isinstance(lb, dict) and not cfg.get("ignore_lip_mouth", False):
        req_keys = ("upper_outer", "upper_inner", "lower_inner", "lower_outer")
        if all(isinstance(lb.get(k), list) and len(lb[k]) >= 3 for k in req_keys):
            ui = sorted(lb["upper_inner"], key=lambda p: p[0])
            li = sorted(lb["lower_inner"], key=lambda p: p[0])
            ui_arr = np.asarray(ui, dtype=np.float64)
            li_arr = np.asarray(li, dtype=np.float64)
            x_c = 0.5 * (ui_arr[0, 0] + li_arr[0, 0])
            y_c = 0.5 * (ui_arr[0, 1] + li_arr[0, 1])
            x_u_end, y_u_end = float(ui_arr[-1, 0]), float(ui_arr[-1, 1])
            x_l_end, y_l_end = float(li_arr[-1, 0]), float(li_arr[-1, 1])
            x_end = max(x_u_end, x_l_end)
            xs_samp = np.linspace(x_c + 2.0, x_end, 18)
            y_ub_s = np.interp(xs_samp, ui_arr[:, 0], ui_arr[:, 1])
            y_lt_s = np.interp(xs_samp, li_arr[:, 0], li_arr[:, 1])
            y_ut_s = np.interp(xs_samp, top_pts[:, 0], top_pts[:, 1])
            y_lb_s = np.interp(xs_samp, bot_pts[:, 0], bot_pts[:, 1])
            gap_max = float(np.max(y_lt_s - y_ub_s))
            slit_curve = [[round(float(xs_samp[i]), 1), round(float(0.5 * (y_ub_s[i] + y_lt_s[i])), 1)] for i in range(len(xs_samp))]
            prof_out = [
                [int(round(xs_samp[i])), int(round(y_ub_s[i])), int(round(y_lt_s[i])), int(round(y_ut_s[i])), int(round(y_lb_s[i]))]
                for i in range(len(xs_samp))
            ]
            is_open_lip = gap_max >= 5.0
            mouth = {
                "mode": "open_jaw" if is_open_lip else "closed_slit",
                "corner_px": [round(float(x_c), 1), round(float(y_c), 1)],
                "tip_px": [round(float(0.5 * (x_u_end + x_l_end)), 1), round(float(0.5 * (y_u_end + y_l_end)), 1)],
                "upper_tip_px": [round(x_u_end, 1), round(y_u_end, 1)],
                "lower_tip_px": [round(x_l_end, 1), round(y_l_end, 1)],
                "gap_max_px": int(round(max(0.0, gap_max))),
                "slit_curve_pts": slit_curve,
                "from_lip_bands": True,
                "mouth_verified": True,
            }
            if is_open_lip:
                mouth["open_profile"] = prof_out
            if "mouth_override" in cfg:
                mouth.update(cfg["mouth_override"])
            return mouth

    if bool(cfg.get("lipless_beak_override", False)) and isinstance(cfg.get("mouth_override"), dict):
        mo = dict(cfg["mouth_override"])
        if "corner_px" in mo and "tip_px" in mo:
            mo.setdefault("mode", "closed_slit")
            mo["from_lip_bands"] = False
            mo["lipless_beak_override"] = True
            mo["mouth_verified"] = True
            return mo

    return None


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
    # Keep caudal_x_max tightly anchored near peduncle (body_x0 + 0.042*L, NEVER 0.135*L which grabs blue_tang dorsal
    # or anchovy 40px back-sliver or creates giant square peduncle cutout holes on largemouth_bass!).
    ext_all = side_fg & (~body_mask) & (~binary_dilation(pec_mask, iterations=2))
    caudal_x_seed = int(body_x0 + max(10.0, 0.024 * body_len))
    caudal_x_max = int(cfg["caudal_x_max_px"]) if "caudal_x_max_px" in cfg else int(body_x0 + max(24.0, float(cfg.get("caudal_x_max_frac", 0.044)) * body_len))
    # Strip <=5px thin horizontal stray back/belly slivers right of body_x0 + 6px when using auto caudal_x_max
    ext_caudal_cand = ext_all & (xx <= caudal_x_max)
    if "caudal_neck_clip" in cfg:
        cx_clip, cy_lo, cy_hi = [int(v) for v in cfg["caudal_neck_clip"]]
        ext_caudal_cand &= ~((xx >= cx_clip) & ((yy < cy_lo) | (yy > cy_hi)))
    if "caudal_top_sep_pts" in cfg:
        sep = np.asarray(cfg["caudal_top_sep_pts"], dtype=np.float64)
        x_s0, x_s1 = float(sep[:, 0].min()), float(sep[:, 0].max())
        y_sep = np.interp(xx[0], sep[:, 0], sep[:, 1])
        ext_caudal_cand &= ~((xx >= x_s0) & (xx <= x_s1) & (yy < y_sep[None, :]))
    if "caudal_x_max_px" not in cfg:
        col_h_c = ext_caudal_cand.sum(axis=0)
        thin_sliver_cols = (np.arange(W) > body_x0 + 6) & (col_h_c <= 5)
        ext_caudal_cand[:, thin_sliver_cols] = False
    plug_x_max = caudal_x_max if "caudal_x_max_px" in cfg else int(body_x0 + max(18.0, 0.036 * body_len))
    caudal_root_plug = body_mask & (xx <= plug_x_max)
    caudal_zone = ext_caudal_cand | caudal_root_plug
    lc_c, nc_c = label(binary_closing(caudal_zone, iterations=2))
    y_ped_lo = float(np.interp(body_x0, top_pts[:, 0], top_pts[:, 1])) - 10.0
    y_ped_hi = float(np.interp(body_x0, bot_pts[:, 0], bot_pts[:, 1])) + 10.0
    caudal_seed_mask = caudal_root_plug | (caudal_zone & (xx <= caudal_x_seed) & (yy >= y_ped_lo) & (yy <= y_ped_hi))
    caudal_seed_labels = set(np.unique(lc_c[caudal_seed_mask])) - {0}
    caudal_mask = np.isin(lc_c, list(caudal_seed_labels)) & caudal_zone

    non_caudal_x_min = int(cfg.get("non_caudal_x_min_px", caudal_x_seed))
    non_caudal_x_max = float(cfg.get("ext_non_caudal_x_max_px", eye["cx"] - eye["r"] * 0.3))
    ext_non_caudal = ext_all & (~caudal_mask) & (xx > non_caudal_x_min) & (xx <= non_caudal_x_max)
    # Strip thin <=5px skin-rim slivers at each X column independently above & below body_mid_y
    ext_dorsal = ext_non_caudal & (yy < body_mid_y[None, :])
    ext_ventral = ext_non_caudal & (yy >= body_mid_y[None, :])
    d_col_h = ext_dorsal.sum(axis=0)
    v_col_h = ext_ventral.sum(axis=0)
    ext_dorsal_core = ext_dorsal.copy()
    ext_dorsal_core[:, d_col_h < 6] = False
    ext_ventral_core = ext_ventral.copy()
    ext_ventral_core[:, v_col_h < int(cfg.get("ventral_min_col_h", 6))] = False
    strip_rim = int(cfg.get("strip_ventral_rim_px", 0))
    if strip_rim > 0:
        near_belly = binary_dilation(body_mask, iterations=strip_rim)
        ext_ventral_core = ext_ventral_core & (~near_belly)
        ext_ventral = ext_ventral & (~near_belly)
    if "pectoral_polygon" in cfg and np.any(pec_mask):
        ext_ventral_core = ext_ventral_core & (~pec_mask)
        ext_ventral = ext_ventral & (~pec_mask)
    if "ventral_split_x" in cfg:
        vsx = int(cfg["ventral_split_x"])
        ext_ventral_core[:, max(0, vsx - 5):min(W, vsx + 6)] = False
        ext_ventral[:, max(0, vsx - 5):min(W, vsx + 6)] = False
    if "ventral_split_box" in cfg:
        bx0_v, by0_v, bx1_v, by1_v = [int(v) for v in cfg["ventral_split_box"]]
        ext_ventral_core[max(0, by0_v):min(H, by1_v), max(0, bx0_v):min(W, bx1_v)] = False
        ext_ventral[max(0, by0_v):min(H, by1_v), max(0, bx0_v):min(W, bx1_v)] = False

    # Close small 2px gaps between translucent fin rays before labeling dorsal/ventral fins!
    lbl_d, n_d = label(binary_closing(ext_dorsal_core, iterations=2))
    lbl_v, n_v = label(binary_closing(ext_ventral_core, iterations=2))

    d_min_area = int(cfg.get("dorsal2_min_area_px", 220))
    d_min_h = int(cfg.get("dorsal2_min_h_px", 10))
    dorsal_comps = []
    for c in range(1, n_d + 1):
        cm = (lbl_d == c) & ext_dorsal
        area = int(cm.sum())
        max_h = int(cm.sum(axis=0).max()) if area else 0
        if area < d_min_area or max_h < d_min_h:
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
            d2_thr = min(240, d_min_area)
            for idx_d, (area_d, xm_d, cm_d) in enumerate(dorsal_comps[1:], start=2):
                if area_d >= d2_thr:
                    name_d = "adipose" if xm_d < dorsal_comps[0][1] and area_d < dorsal_comps[0][0] * 0.35 else f"dorsal{idx_d}"
                    fin_masks[name_d] = cm_d

    if np.any(caudal_mask):
        fin_masks["caudal"] = caudal_mask

    # Classify ventral components cleanly: support optional 2nd rear anal finlet (`anal2`) for billfish/tunas/mackerels,
    # and optional `no_pelvic` for species that biologically lack pelvic fins (e.g. swordfish, ocean_sunfish, eels)!
    ventral_comps.sort(key=lambda t: t[0], reverse=True)
    if cfg.get("no_pelvic", False):
        ventral_sorted = sorted(ventral_comps[:2], key=lambda t: t[1])
        if len(ventral_sorted) == 1:
            fin_masks["anal"] = ventral_sorted[0][2]
        elif len(ventral_sorted) >= 2:
            # Larger one is primary anal, smaller rear one is anal2
            if ventral_sorted[0][0] < ventral_sorted[1][0]:
                fin_masks["anal2"] = ventral_sorted[0][2]
                fin_masks["anal"] = ventral_sorted[1][2]
            else:
                fin_masks["anal"] = ventral_sorted[0][2]
                fin_masks["anal2"] = ventral_sorted[1][2]
    elif cfg.get("keep_anal2", False) and len(ventral_comps) >= 3:
        v3 = sorted(ventral_comps[:3], key=lambda t: t[1])
        fin_masks["anal2"] = v3[0][2]
        fin_masks["anal"] = v3[1][2]
        fin_masks["pelvic"] = v3[2][2]
    else:
        ventral_top = sorted(ventral_comps[:2], key=lambda t: t[1])
        if len(ventral_top) == 1:
            if ventral_top[0][1] < body_x0 + 0.48 * body_len:
                fin_masks["anal"] = ventral_top[0][2]
            else:
                fin_masks["pelvic"] = ventral_top[0][2]
        elif len(ventral_top) >= 2:
            fin_masks["anal"] = ventral_top[0][2]
            fin_masks["pelvic"] = ventral_top[1][2]

    # For swept-back pelvic fins (e.g. humphead_wrasse, flame_angelfish), strip any disconnected belly-rim sliver
    # floating above an air gap right along body_bot_y (<= +14px) — NEVER clipping lower forked pelvic fin tips!
    if "pelvic" in fin_masks:
        pm = fin_masks["pelvic"].copy()
        p_xs = np.where(pm.any(axis=0))[0]
        for xi in p_xs:
            ys_col = np.where(pm[:, xi])[0]
            if len(ys_col) < 2:
                continue
            gaps = np.where(np.diff(ys_col) > 2)[0]
            for g in gaps:
                # Only drop an upper segment if its bottom sits right near the belly edge (belly-rim sliver)
                if ys_col[g] <= body_bot_y[xi] + 14.0:
                    pm[:int(ys_col[g + 1]), xi] = False
        lp_c, np_c = label(binary_closing(pm, iterations=1))
        if np_c >= 1:
            cnts_p = np.bincount(lp_c.ravel()); cnts_p[0] = 0
            pm = (lp_c == int(np.argmax(cnts_p))) & pm
        fin_masks["pelvic"] = pm

    if np.sum(pec_mask) >= 120:
        fin_masks["pectoral"] = pec_mask

    # 3) Add seamless root overlap into the body for every exterior fin & save clean RGBA cutouts!
    fin_meta: dict[str, Any] = {}

    def save_fin_cutout(name: str, mask_raw: np.ndarray, pad_px: int = 5):
        # CRITICAL USER FIX: NEVER copy body_mask scale pixels into dorsal/anal/pelvic fin cutouts!
        # Keep pure_fin strictly to real fin pixels (outside body_mask for median/pelvic fins),
        # then extend ONLY the fin's OWN fin-root color/alpha inward by 5px via EDT dilation for seamless 3D seating!
        pure_fin = mask_raw.copy()
        if name in ("dorsal", "adipose", "dorsal2", "anal", "anal2", "pelvic", "caudal"):
            pure_fin = pure_fin & (~body_mask)
            if name == "pelvic":
                ys_p = np.where(pure_fin.any(axis=1))[0]
                for yr in ys_p:
                    xs_r = np.where(pure_fin[yr])[0]
                    if len(xs_r) >= 4:
                        # Only strip far-detached stray slivers (>=22px gap), NEVER dark stripes/webbing inside the fin!
                        gx = np.where(np.diff(xs_r) >= 22)[0]
                        if len(gx) >= 1:
                            pure_fin[yr, :int(xs_r[gx[-1] + 1])] = False
        m = pure_fin.copy()
        root_pad_mask = np.zeros_like(m)
        if name == "caudal":
            # Full-height peduncle root embed extending all the way to pure_fin's rightmost x
            # so there is NEVER a square concave cutout hole at top/bottom of peduncle (largemouth_bass/anchovy)!
            ys_pf, xs_pf = np.where(pure_fin)
            pf_y0 = int(ys_pf.min()) if len(ys_pf) else 0
            pf_y1 = int(ys_pf.max()) if len(ys_pf) else H - 1
            pf_x_max = int(xs_pf.max()) if len(xs_pf) else (body_x0 + 26)
            ov_px = max(int(cfg.get("caudal_root_overlap_px", max(26, int(0.044 * body_len)))), pf_x_max - body_x0 + 2)
            root_pad_mask = body_mask & (xx <= body_x0 + ov_px) & (yy >= pf_y0) & (yy <= pf_y1)
            m = m | root_pad_mask
        elif name in ("dorsal", "adipose", "dorsal2"):
            col_touch = (pure_fin & (yy >= body_top_y[None, :] - 7)).any(axis=0)
            root_pad_mask = body_mask & col_touch[None, :] & (yy >= body_top_y[None, :] - 1) & (yy <= body_top_y[None, :] + 7)
            m = m | root_pad_mask
        elif name in ("anal", "anal2", "pelvic"):
            col_touch = (pure_fin & (yy <= body_bot_y[None, :] + (2 + strip_rim if strip_rim > 0 else 7))).any(axis=0)
            root_pad_mask = col_touch[None, :] & (yy <= body_bot_y[None, :] + 1 + strip_rim) & (yy >= body_bot_y[None, :] - 7)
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
        solid_color_src = (sub_pure & (sub_a > 0.65)) if name in ("dorsal", "adipose", "dorsal2", "anal", "anal2", "pelvic", "caudal") else (sub_a > 0.72)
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


def _rgb_to_lab_norm(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fast perceptual sRGB [0..1] -> normalized CIE Lab (L*, a*, b* / 100)."""
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    X = lin[:, :, 0] * 0.4124564 + lin[:, :, 1] * 0.3575761 + lin[:, :, 2] * 0.1804375
    Y = lin[:, :, 0] * 0.2126729 + lin[:, :, 1] * 0.7151522 + lin[:, :, 2] * 0.0721750
    Z = lin[:, :, 0] * 0.0193339 + lin[:, :, 1] * 0.1191920 + lin[:, :, 2] * 0.9503041
    def _f(t: np.ndarray) -> np.ndarray:
        return np.where(t > 0.008856, np.cbrt(np.maximum(t, 0.0)), 7.787 * t + 16.0 / 116.0)
    fx, fy, fz = _f(X / 0.95047), _f(Y / 1.0), _f(Z / 1.08883)
    L = (116.0 * fy - 16.0) / 100.0
    a = (500.0 * (fx - fy)) / 100.0
    b = (200.0 * (fy - fz)) / 100.0
    return L.astype(np.float32), a.astype(np.float32), b.astype(np.float32)


def detect_operculum_multicue(
    side_rgb: np.ndarray,
    fg_mask: np.ndarray,
    body_x0: int,
    body_x1: int,
    y_body_top: int,
    y_body_bot: int,
    eye: dict[str, float],
    pec_mask: np.ndarray | None = None,
    pec_x_front: float | None = None,
    cfg: dict[str, Any] | None = None,
) -> tuple[float, list[list[float]], dict[str, Any]]:
    """SOP v3.6 Multi-Cue Main Operculum Rear-Edge Detector (Sharpen + Scale-Texture Jump + CIE Lab + Ear-Flap Wrap).

    Upgrades simple luma-valley tracking to eliminate preopercle false locks, dorsal overshoots, and scale-hopping kinks:
      1. Unsharp-masked local contrast sharpening (enhances faint gill slits instead of blurring them away).
      2. Smooth-cheek vs high-frequency scaly-trunk horizontal texture jump (`tex_jump`): zero at preopercle, peaks at TRUE main operculum!
      3. CIE Lab color boundary + pectoral anterior insertion anchor (`pec_x_front`) naturally distinguishing main operculum from preopercle.
      4. Automatic dark opercular ear-flap blob detection (e.g. bluegill/sunfish) that wraps cleanly BEHIND the ear flap.
      5. Signal-driven dorsal/ventral endpoint auto-trimming + smooth anatomical arc fitting + monotonic throat forward sweep.
    """
    cfg = cfg or {}
    if "gill_ctrl_px" in cfg and len(cfg["gill_ctrl_px"]) >= 4:
        from scipy.interpolate import CubicSpline
        ctrl = sorted([(float(p[0]), float(p[1])) for p in cfg["gill_ctrl_px"]], key=lambda q: q[1])
        cy_arr = np.array([q[1] for q in ctrl], dtype=np.float64)
        cx_arr = np.array([q[0] for q in ctrl], dtype=np.float64)
        cs = CubicSpline(cy_arr, cx_arr, bc_type="natural")
        ys_eval = np.linspace(cy_arr[0], cy_arr[-1], 18)
        xs_eval = cs(ys_eval)
        pts_cfg = [[round(float(x), 2), round(float(y), 2)] for x, y in zip(xs_eval, ys_eval)]
        return float(np.median(xs_eval)), pts_cfg, {"has_ear_flap": False, "source": "gill_ctrl_px_spline"}
    if "gill_curve_pts" in cfg and len(cfg["gill_curve_pts"]) >= 3:
        pts_cfg = [[round(float(p[0]), 2), round(float(p[1]), 2)] for p in cfg["gill_curve_pts"]]
        return float(np.median([p[0] for p in pts_cfg])), pts_cfg, {"has_ear_flap": False, "source": "cfg_override"}

    H, W = side_rgb.shape[:2]
    body_len = float(max(20, body_x1 - body_x0))
    body_h = float(max(30, y_body_bot - y_body_top))
    epx, epy, er_px = float(eye["cx"]), float(eye["cy"]), float(eye["r"])

    rgb_clean = side_rgb.copy()
    if pec_mask is not None and np.any(pec_mask):
        sm = np.stack([gaussian_filter(side_rgb[:, :, c], sigma=7.0) for c in range(3)], axis=2)
        pm_in = pec_mask.copy()
        if pec_x_front is not None:
            pm_in[:, max(0, int(round(pec_x_front)) - 3):] = False
        rgb_clean[pm_in] = sm[pm_in]
    else:
        pec_mask = np.zeros_like(fg_mask, dtype=bool)

    L, a, b = _rgb_to_lab_norm(rgb_clean)
    luma_srgb = 0.2126 * rgb_clean[:, :, 0] + 0.7152 * rgb_clean[:, :, 1] + 0.0722 * rgb_clean[:, :, 2]

    # 1) Unsharp-masked local sharpening -> multi-scale gill slit crease
    L_blur = gaussian_filter(L, sigma=2.2)
    L_sharp = np.clip(L + 1.25 * (L - L_blur), 0.0, 1.0)
    ls = gaussian_filter(L_sharp, sigma=(1.2, 0.9))
    l_r3 = np.roll(gaussian_filter(L_sharp, sigma=(1.4, 1.2)), -4, axis=1)
    l_l3 = np.roll(gaussian_filter(L_sharp, sigma=(1.4, 1.2)), 4, axis=1)
    l_r6 = np.roll(gaussian_filter(L_sharp, sigma=(1.8, 1.8)), -7, axis=1)
    l_l6 = np.roll(gaussian_filter(L_sharp, sigma=(1.8, 1.8)), 7, axis=1)
    valley_fine = np.maximum(0.0, 0.5 * (l_l3 + l_r3) - ls)
    valley_med = np.maximum(0.0, 0.5 * (l_l6 + l_r6) - ls)
    drop_edge = np.maximum(0.0, l_r3 - ls)
    crease_n = np.clip(valley_fine * 2.2 + valley_med * 1.4 + drop_edge * 0.9, 0.0, 0.55) / 0.55

    # 2) Smooth-operculum vs high-frequency scaly-trunk texture transition (immune to preopercle!)
    hp = np.abs(L - gaussian_filter(L, sigma=2.0))
    gy_hp = np.abs(np.gradient(gaussian_filter(L, sigma=0.8), axis=0))
    scale_e = gaussian_filter(hp * 0.6 + gy_hp * 1.4, sigma=(3.5, 4.0))
    tex_left = np.roll(scale_e, 11, axis=1)
    tex_right = np.roll(scale_e, -9, axis=1)
    tex_jump = np.maximum(0.0, tex_left - tex_right)
    tex_jump = np.clip(tex_jump / (np.percentile(tex_jump[fg_mask], 98) + 1e-5), 0.0, 1.2)

    # 3) CIE Lab color boundary across +-5px
    dL = np.roll(gaussian_filter(L, sigma=(1.5, 1.5)), 5, axis=1) - np.roll(gaussian_filter(L, sigma=(1.5, 1.5)), -5, axis=1)
    da = np.roll(gaussian_filter(a, sigma=(1.5, 1.5)), 5, axis=1) - np.roll(gaussian_filter(a, sigma=(1.5, 1.5)), -5, axis=1)
    db = np.roll(gaussian_filter(b, sigma=(1.5, 1.5)), 5, axis=1) - np.roll(gaussian_filter(b, sigma=(1.5, 1.5)), -5, axis=1)
    lab_edge = np.sqrt(0.35 * dL * dL + 1.4 * da * da + 1.4 * db * db)
    lab_edge = np.clip(lab_edge / (np.percentile(lab_edge[fg_mask], 97) + 1e-5), 0.0, 1.2)

    if pec_x_front is not None:
        x_min = max(int(body_x0 + 0.45 * body_len), int(min(pec_x_front - 0.065 * body_len, epx - 0.22 * body_len)))
        x_anchor = float(pec_x_front) + 0.010 * body_len
    else:
        x_min = max(int(body_x0 + 0.50 * body_len), int(epx - 0.20 * body_len))
        x_anchor = epx - 0.10 * body_len
    x_max = max(x_min + 20, int(epx - max(er_px * 1.45, 0.032 * body_len)))

    y_search_top = max(y_body_top + int(0.16 * body_h), int(round(epy - max(2.1 * er_px, 0.24 * body_h))))
    y_search_top = min(y_search_top, int(round(epy - 0.8 * er_px)))
    y_search_bot = min(y_body_bot - int(0.05 * body_h), int(round(y_body_bot - 4)))
    if y_search_bot <= y_search_top + 20:
        y_search_top = y_body_top + int(0.15 * body_h)
        y_search_bot = y_body_bot - int(0.06 * body_h)

    # 4) Compact dark opercular ear-flap detection (e.g. bluegill/sunfish)
    ear_flap_mask = np.zeros_like(fg_mask, dtype=bool)
    l_sm = gaussian_filter(luma_srgb, sigma=1.5)
    l_med = gaussian_filter(luma_srgb, sigma=20.0)
    cand_dark = fg_mask & (~pec_mask) & (l_sm < 0.27) & ((l_med - l_sm) > 0.14)
    ear_zone = np.zeros_like(fg_mask, dtype=bool)
    ez_y0 = max(y_search_top, int(round(epy - 1.5 * er_px)))
    ez_y1 = min(y_search_bot, int(round(epy + 1.4 * er_px)))
    ez_x0 = max(x_min, int(round(x_anchor - 0.060 * body_len)))
    ez_x1 = min(x_max, int(round(x_anchor + 0.040 * body_len)))
    ear_zone[ez_y0:ez_y1 + 1, ez_x0:ez_x1 + 1] = True
    cand_closed = binary_closing(cand_dark & ear_zone, iterations=3)
    lbl_arr, n_cc = label(cand_closed)
    for cid in range(1, n_cc + 1):
        comp = (lbl_arr == cid)
        area = int(comp.sum())
        ys_c, xs_c = np.where(comp)
        w_c = int(xs_c.max() - xs_c.min() + 1)
        h_c = int(ys_c.max() - ys_c.min() + 1)
        if area >= 350 and w_c >= 16 and h_c >= 16 and (area / float(w_c * h_c)) > 0.55 and float(np.percentile(l_sm[comp], 25)) < 0.22:
            ear_flap_mask |= comp

    has_ear_flap = bool(ear_flap_mask.any())
    score_map = 0.50 * crease_n + 0.34 * tex_jump + 0.16 * lab_edge

    flap_rear_boost = np.zeros_like(score_map)
    flap_forbid = np.zeros_like(fg_mask, dtype=bool)
    if has_ear_flap:
        ef_dil = binary_dilation(ear_flap_mask, iterations=2)
        for y in range(ez_y0, ez_y1 + 1):
            xs_ef = np.where(ef_dil[y])[0]
            if len(xs_ef) >= 4:
                x_back, x_front = int(xs_ef[0]), int(xs_ef[-1])
                flap_rear_boost[y, max(0, x_back - 3):min(W, x_back + 2)] = 1.80
                flap_forbid[y, min(W - 1, x_back + 4):min(W, x_front + 14)] = True
        score_map = np.where(flap_forbid, 0.0, score_map + flap_rear_boost)

    n_y = y_search_bot - y_search_top + 1
    n_x = x_max - x_min + 1
    roi_s = score_map[y_search_top:y_search_bot + 1, x_min:x_max + 1].copy()
    roi_m = fg_mask[y_search_top:y_search_bot + 1, x_min:x_max + 1]
    roi_forbid = flap_forbid[y_search_top:y_search_bot + 1, x_min:x_max + 1]
    roi_cr = (crease_n + flap_rear_boost)[y_search_top:y_search_bot + 1, x_min:x_max + 1]
    flap_rows = ear_flap_mask[y_search_top:y_search_bot + 1, x_min:x_max + 1].any(axis=1)
    flap_rows_pad = np.convolve(flap_rows.astype(np.int32), np.ones(25, dtype=np.int32), mode="same") > 0

    xs_world_px = np.arange(x_min, x_max + 1, dtype=np.float32)
    cost = np.where(roi_m, 1.0 - 1.35 * roi_s, 4.0)
    cost = np.where(roi_forbid, cost + 4.5, cost)
    for r in range(n_y):
        v = (r / max(1, n_y - 1)) * 2.0 - 1.0
        sweep = 0.014 * body_len * (v ** 2) + 0.022 * body_len * (max(0.0, v) ** 1.7)
        x_pref = np.clip(x_anchor + sweep, x_min + 2, x_max - 2)
        dx_f = (xs_world_px - x_pref) / max(14.0, 0.045 * body_len)
        w_pr = 0.15 if flap_rows_pad[r] else 1.0
        cost[r] += w_pr * np.where(dx_f > 0, 0.28 * (dx_f ** 2), 0.12 * (dx_f ** 2))

    dp = np.full((n_y, n_x), 1e9, dtype=np.float64)
    back = np.zeros((n_y, n_x), dtype=np.int32)
    dp[0] = cost[0]
    for r in range(1, n_y):
        if flap_rows_pad[r]:
            max_step, sp_lin, sp_q = 8, 0.006, 0.002
        else:
            max_step = 4 if (r < 0.35 * n_y or r > 0.72 * n_y) else 3
            sp_lin, sp_q = 0.036, 0.024
        for c in range(n_x):
            c0, c1 = max(0, c - max_step), min(n_x - 1, c + max_step)
            best_c, best_v = c, 1e18
            for pc in range(c0, c1 + 1):
                val = dp[r - 1, pc] + sp_lin * abs(c - pc) + sp_q * ((c - pc) ** 2)
                if val < best_v:
                    best_v, best_c = val, pc
            dp[r, c] = best_v + cost[r, c]
            back[r, c] = best_c

    path_c = np.zeros(n_y, dtype=np.float32)
    cur = int(np.argmin(dp[-1]))
    for r in range(n_y - 1, -1, -1):
        path_c[r] = float(cur)
        cur = int(back[r, cur])

    # 5) Signal-driven dorsal/ventral endpoint auto-trimming
    sig_along = np.array([roi_s[r, int(round(path_c[r]))] for r in range(n_y)], dtype=np.float32)
    cr_along = np.array([roi_cr[r, int(round(path_c[r]))] for r in range(n_y)], dtype=np.float32)
    sig_sm = gaussian_filter1d(sig_along, sigma=max(2.0, n_y * 0.025), mode="nearest")
    cr_sm = gaussian_filter1d(cr_along, sigma=max(2.0, n_y * 0.025), mode="nearest")
    peak_sig = float(np.percentile(sig_sm[int(0.2 * n_y):int(0.8 * n_y)], 80)) if n_y > 10 else 0.3
    peak_cr = float(np.percentile(cr_sm[int(0.2 * n_y):int(0.8 * n_y)], 80)) if n_y > 10 else 0.25

    mid_r = int(np.argmax(sig_sm[int(0.25 * n_y):int(0.75 * n_y)]) + int(0.25 * n_y))
    r_top = mid_r
    weak_run = 0
    for r in range(mid_r, -1, -1):
        if sig_sm[r] >= max(0.20, 0.48 * peak_sig) and cr_sm[r] >= max(0.14, 0.32 * peak_cr):
            r_top = r
            weak_run = 0
        else:
            weak_run += 1
            if weak_run > max(4, int(0.055 * n_y)):
                break
    r_bot = mid_r
    weak_run = 0
    for r in range(mid_r, n_y):
        if sig_sm[r] >= max(0.15, 0.34 * peak_sig):
            r_bot = r
            weak_run = 0
        else:
            weak_run += 1
            if weak_run > max(7, int(0.09 * n_y)):
                break

    if (r_bot - r_top) < 0.42 * n_y:
        r_top = min(r_top, int(0.22 * n_y))
        r_bot = max(r_bot, int(0.85 * n_y))

    ys_sub = np.arange(y_search_top + r_top, y_search_top + r_bot + 1, dtype=np.float32)
    xs_raw = x_min + path_c[r_top:r_bot + 1]

    t_norm = np.linspace(-1.0, 1.0, len(ys_sub))
    w_fit = np.clip(sig_sm[r_top:r_bot + 1], 0.1, 1.0)
    if has_ear_flap:
        xs_final = gaussian_filter1d(xs_raw, sigma=max(1.8, len(ys_sub) * 0.022), mode="nearest")
    else:
        poly = np.poly1d(np.polyfit(t_norm, xs_raw, deg=2, w=w_fit))
        xs_poly = poly(t_norm)
        xs_smooth = gaussian_filter1d(xs_raw, sigma=max(4.0, len(ys_sub) * 0.06), mode="nearest")
        xs_final = 0.55 * xs_poly + 0.45 * xs_smooth

    n_sub = len(xs_final)
    for i in range(int(0.68 * n_sub), n_sub):
        if xs_final[i] < xs_final[i - 1]:
            xs_final[i] = xs_final[i - 1] + 0.35
    xs_final = gaussian_filter1d(xs_final, sigma=1.5, mode="nearest")

    idxs = np.linspace(0, n_sub - 1, 18).astype(np.int32)
    pts = [[round(float(xs_final[i]), 2), round(float(ys_sub[i]), 2)] for i in idxs]
    return float(np.median(xs_final)), pts, {"has_ear_flap": has_ear_flap, "source": "multicue_v2"}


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


def render_head_lip_gill_grid_2x(
    side_rgb: np.ndarray,
    top_pts: np.ndarray,
    bot_pts: np.ndarray,
    body_x0: int,
    body_x1: int,
    eye: dict[str, float],
    gill_curve_pts: list[list[float]],
    cfg: dict[str, Any],
    mouth: dict[str, Any] | None,
    out_dir: Path,
):
    """SOP v4.0 Mandatory 2x Head/Lip/Operculum Coordinate Grid Overlay (`head_lip_gill_grid_2x.png`).

    Generates a crisp 2x magnified crop of the head (from posterior to the operculum through the snout tip)
    with 20px major / 10px minor pixel coordinate gridlines, overlaid with:
      - Magenta: detected/calibrated main operculum curve (`gill_curve_pts`)
      - Yellow circle: detected/calibrated eye
      - Cyan polygon: `lip_bands.upper_outer` + `upper_inner`
      - Green polygon: `lip_bands.lower_inner` + `lower_outer`
      - Red line: verified mouth slit (`slit_curve_pts` or `corner_px -> tip_px`)
    """
    H, W = side_rgb.shape[:2]
    body_len = float(max(20, body_x1 - body_x0))
    gx_min = min([p[0] for p in gill_curve_pts], default=body_x1 - 0.30 * body_len)
    x0 = max(0, int(min(gx_min, eye["cx"] - 0.22 * body_len) - 36))
    x1 = min(W, int(body_x1 + 28))
    mask_x = (top_pts[:, 0] >= x0) & (top_pts[:, 0] <= x1)
    y_top_h = float(np.min(top_pts[mask_x, 1])) if np.any(mask_x) else float(np.min(top_pts[:, 1]))
    y_bot_h = float(np.max(bot_pts[mask_x, 1])) if np.any(mask_x) else float(np.max(bot_pts[:, 1]))
    y0 = max(0, int(y_top_h - 24))
    y1 = min(H, int(y_bot_h + 24))

    zoom = 2
    crop_src = Image.fromarray(np.round(np.clip(side_rgb[y0:y1, x0:x1], 0, 1) * 255).astype(np.uint8))
    crop = crop_src.resize(((x1 - x0) * zoom, (y1 - y0) * zoom), Image.Resampling.NEAREST)
    hdr_h = 34
    card = Image.new("RGB", (crop.width, crop.height + hdr_h), (18, 22, 28))
    card.paste(crop, (0, hdr_h))
    dr = ImageDraw.Draw(card)

    def to_c(pt):
        return ((float(pt[0]) - x0) * zoom, (float(pt[1]) - y0) * zoom + hdr_h)

    # 10px minor grid + 20px major labeled grid
    for gx in range(((x0 // 10) + 1) * 10, x1, 10):
        cx_g = int((gx - x0) * zoom)
        is_maj = (gx % 20 == 0)
        dr.line([(cx_g, hdr_h), (cx_g, card.height)], fill=(95, 115, 135) if is_maj else (55, 65, 78), width=1)
        if is_maj:
            dr.text((cx_g + 2, hdr_h + 2), str(gx), fill=(255, 240, 160))
    for gy in range(((y0 // 10) + 1) * 10, y1, 10):
        cy_g = int((gy - y0) * zoom + hdr_h)
        is_maj = (gy % 20 == 0)
        dr.line([(0, cy_g), (card.width, cy_g)], fill=(95, 115, 135) if is_maj else (55, 65, 78), width=1)
        if is_maj:
            dr.text((3, cy_g + 2), str(gy), fill=(255, 240, 160))

    ex, ey, er = eye["cx"], eye["cy"], eye["r"]
    p0 = to_c((ex - er, ey - er))
    p1 = to_c((ex + er, ey + er))
    dr.ellipse([p0[0], p0[1], p1[0], p1[1]], outline=(255, 230, 60), width=2)

    if len(gill_curve_pts) >= 2:
        dr.line([to_c(p) for p in gill_curve_pts], fill=(255, 60, 220), width=3)

    lb = cfg.get("lip_bands", {})
    has_lb = isinstance(lb, dict) and all(isinstance(lb.get(k), list) and len(lb[k]) >= 3 for k in ("upper_outer", "upper_inner", "lower_inner", "lower_outer"))
    if has_lb:
        poly_u = list(lb["upper_outer"]) + list(reversed(lb["upper_inner"]))
        poly_l = list(lb["lower_inner"]) + list(reversed(lb["lower_outer"]))
        dr.line([to_c(p) for p in poly_u] + [to_c(poly_u[0])], fill=(0, 240, 255), width=2)
        dr.line([to_c(p) for p in poly_l] + [to_c(poly_l[0])], fill=(70, 255, 120), width=2)

    if mouth is not None:
        slit_pts = mouth.get("slit_curve_pts")
        if slit_pts and len(slit_pts) >= 2:
            dr.line([to_c(p) for p in slit_pts], fill=(255, 65, 65), width=2)
        else:
            dr.line([to_c(mouth["corner_px"]), to_c(mouth["tip_px"])], fill=(255, 65, 65), width=2)

    verified = bool(mouth and mouth.get("mouth_verified"))
    hdr_col = (110, 255, 150) if verified else (255, 90, 90)
    hdr_txt = (
        f"SOP v4.0 2x HEAD GRID [VERIFIED] | Gill(magenta) UpperLip(cyan) LowerLip(green) Slit(red)"
        if verified else
        f"SOP v4.0 2x HEAD GRID [UNVERIFIED MOUTH!] Mark lip_bands & gill_ctrl_px from this grid!"
    )
    dr.text((10, 10), hdr_txt, fill=hdr_col)
    card.save(out_dir / "head_lip_gill_grid_2x.png")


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
    ap.add_argument("--prep-grid-only", action="store_true",
                    help="Stage 1.5 inspection pass: export clean_finless_side_vis.png & head_lip_gill_grid_2x.png "
                         "so lip_bands and gill_ctrl_px can be read accurately before final donor lock.")
    args = ap.parse_args()

    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(args.config.read_text()) if args.config and args.config.exists() else {}

    side_rgb = np.asarray(Image.open(args.side).convert("RGB"), dtype=np.float32) / 255.0
    bare_rgb_raw = np.asarray(Image.open(args.bare).convert("RGB"), dtype=np.float32) / 255.0
    top_rgb = np.asarray(Image.open(args.top).convert("RGB"), dtype=np.float32) / 255.0

    side_fg, side_soft_alpha, bg_side, _ = extract_fg(side_rgb)
    if "side_erase_boxes" in cfg:
        H_se, W_se = side_fg.shape
        for bx0_e, by0_e, bx1_e, by1_e in cfg["side_erase_boxes"]:
            x0e, y0e = max(0, int(bx0_e)), max(0, int(by0_e))
            x1e, y1e = min(W_se, int(bx1_e)), min(H_se, int(by1_e))
            side_fg[y0e:y1e, x0e:x1e] = False
            side_soft_alpha[y0e:y1e, x0e:x1e] = 0.0
    bare_fg_raw, _, _, _ = extract_fg(bare_rgb_raw)

    sx0, sy0, sx1, sy1 = bbox_of(side_fg)
    bare_rgb, body_mask, reg_info = register_bare_to_side(side_rgb, side_fg, bare_rgb_raw, bare_fg_raw)

    # Optional exact anatomical belly/back trim curves (in side.png px) for species where AI bare_side.png
    # failed to erase a low rear anal/dorsal fin strip (e.g. japanese_scad, bigeye_trevally, blue_tang):
    # clips body_mask cleanly along the true body contour and automatically transfers 100% of the fin into fin_*.png!
    H_t, W_t = body_mask.shape
    yy_t, xx_t = np.mgrid[:H_t, :W_t]
    if "body_add_poly" in cfg and len(cfg["body_add_poly"]) >= 3:
        from PIL import Image as _PILImg, ImageDraw as _PILDr
        _pm_im = _PILImg.new("L", (W_t, H_t), 0)
        _PILDr.Draw(_pm_im).polygon([(float(p[0]), float(p[1])) for p in cfg["body_add_poly"]], fill=255)
        add_m = (np.asarray(_pm_im) > 127) & side_fg
        body_mask |= add_m
        bare_rgb = np.where(add_m[:, :, None], side_rgb, bare_rgb)
    if "body_bot_trim_pts" in cfg and len(cfg["body_bot_trim_pts"]) >= 2:
        pts_bt = sorted(cfg["body_bot_trim_pts"], key=lambda p: p[0])
        bt_arr = np.asarray(pts_bt, dtype=np.float64)
        y_bt = np.interp(xx_t[0], bt_arr[:, 0], bt_arr[:, 1])
        in_x = (xx_t[0] >= bt_arr[0, 0]) & (xx_t[0] <= bt_arr[-1, 0])
        body_mask &= (~in_x[None, :]) | (yy_t <= y_bt[None, :])
    if "body_top_trim_pts" in cfg and len(cfg["body_top_trim_pts"]) >= 2:
        pts_tt = sorted(cfg["body_top_trim_pts"], key=lambda p: p[0])
        tt_arr = np.asarray(pts_tt, dtype=np.float64)
        y_tt = np.interp(xx_t[0], tt_arr[:, 0], tt_arr[:, 1])
        in_x = (xx_t[0] >= tt_arr[0, 0]) & (xx_t[0] <= tt_arr[-1, 0])
        body_mask &= (~in_x[None, :]) | (yy_t >= y_tt[None, :])

    if "peduncle_x0" in cfg:
        body_mask &= (xx_t >= int(cfg["peduncle_x0"]))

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

    obj_stats = measure_obj_trunk_width(args.obj, cfg)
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

    mouth = build_verified_mouth_from_cfg(cfg, top_pts, bot_pts, bx1)

    fin_meta, pec_mask = extract_fins(
        side_rgb, side_fg, side_soft_alpha, bare_rgb, body_mask,
        top_pts, bot_pts, bx0, bx1, eye, out_dir, cfg,
    )

    # CRISP 1:1 ORIGINAL-ART BODY COMPOSITE:
    # `side.png` is full 1536x512 crisp pixel art while AI `bare_side.png` is 1024px softened!
    # Keep 100% untouched original `side_rgb` everywhere on the body (head, gill, lips, flank, spots, scales, peduncle),
    # and ONLY feather in `bare_rgb` directly underneath the pectoral fin (`pec_mask`) + 4px outer fin-root rim!
    pec_patch = binary_dilation(pec_mask, iterations=5) if np.any(pec_mask) else np.zeros_like(body_mask)
    pec_blend = np.clip(gaussian_filter(pec_patch.astype(np.float32), 2.0) * 1.35, 0.0, 1.0)
    # If body_bot_trim_pts/body_top_trim_pts trimmed un-erased fin pixels off bare_rgb, keep pure crisp side_rgb
    # right along the trimmed belly/back contour instead of blending fin-contaminated bare_rgb edge_rim!
    if "body_bot_trim_pts" in cfg or "body_top_trim_pts" in cfg:
        use_bare = pec_blend
    else:
        edge_rim = body_mask & (~binary_erosion(body_mask, iterations=4))
        rim_blend = np.clip(gaussian_filter(edge_rim.astype(np.float32), 1.4) * 1.25, 0.0, 1.0)
        use_bare = np.maximum(pec_blend, rim_blend)
    crisp_body_rgb = side_rgb * (1.0 - use_bare[:, :, None]) + bare_rgb * use_bare[:, :, None]
    crisp_padded = crisp_body_rgb[idx_b[0], idx_b[1]]
    crisp_vis = np.where(body_mask[:, :, None], crisp_body_rgb, bg_side[None, None, :])
    Image.fromarray(np.round(np.clip(crisp_vis, 0, 1) * 255).astype(np.uint8)).save(out_dir / "clean_finless_side_vis.png")
    Image.fromarray(np.round(np.clip(crisp_padded, 0, 1) * 255).astype(np.uint8)).save(out_dir / "clean_finless_side_padded.png")

    # SOP v4.0: Always use multi-cue operculum detector (old single-channel detect_real_gill_curve removed!)
    y_body_top = int(round(float(np.min(top_pts[:, 1]))))
    y_body_bot = int(round(float(np.max(bot_pts[:, 1]))))
    pec_x_front = float(fin_meta["pectoral"]["root_px"][0]) if ("pectoral" in fin_meta and "root_px" in fin_meta["pectoral"]) else None
    gill_post_px, gill_curve_pts, gill_meta = detect_operculum_multicue(
        side_rgb=crisp_body_rgb,
        fg_mask=body_mask,
        body_x0=bx0,
        body_x1=bx1,
        y_body_top=y_body_top,
        y_body_bot=y_body_bot,
        eye=eye,
        pec_mask=pec_mask,
        pec_x_front=pec_x_front,
        cfg=cfg,
    )
    preoperc_curve_pts = cfg.get("preoperc_curve_pts", [])

    # ALWAYS export 2x head/lip/operculum coordinate grid BEFORE enforcing the hard mouth gate!
    render_head_lip_gill_grid_2x(
        side_rgb, top_pts, bot_pts, bx0, bx1, eye, gill_curve_pts, cfg, mouth, out_dir
    )

    if mouth is None:
        if args.prep_grid_only:
            print(f"GRID_ONLY_READY [{args.species}]: exported {out_dir / 'head_lip_gill_grid_2x.png'} & "
                  f"{out_dir / 'clean_finless_side_vis.png'} — inspect 2x grid and populate lip_bands & gill_ctrl_px in config!")
            return
        raise RuntimeError(
            f"SOP v4.0 HARD GATE [{args.species}]: Missing verified `lip_bands` (upper_outer, upper_inner, lower_inner, lower_outer, >=3 pts each) "
            f"in config! Blind uncalibrated mouth fallback has been permanently removed. "
            f"Inspect {out_dir / 'head_lip_gill_grid_2x.png'}, mark exact lip_bands & gill_ctrl_px in config, and re-run "
            f"(or pass --prep-grid-only for Stage 1.5 inspection)."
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
    if "pec_span_y_over_L_override" in cfg:
        pec_3d["pec_span_y_over_L"] = round(float(cfg["pec_span_y_over_L_override"]), 4)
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

    top_hw_pts_out = np.asarray(top_res["top_hw_pts"], dtype=np.float32).copy()
    if bool(cfg.get("pointed_snout", False)) and len(top_hw_pts_out) >= 4:
        s_start = float(cfg.get("pointed_snout_start_s", 0.78))
        p_exp = float(cfg.get("pointed_snout_power", 1.05))
        tip_hw = float(cfg.get("pointed_snout_tip_hw_px", 2.5))
        x_lo_hw = float(top_hw_pts_out[0, 0])
        x_hi_hw = float(top_hw_pts_out[-1, 0])
        s_arr = (top_hw_pts_out[:, 0] - x_lo_hw) / max(1.0, x_hi_hw - x_lo_hw)
        hw_at_start = float(np.interp(s_start, s_arr, top_hw_pts_out[:, 1]))
        for idx_hw in range(len(top_hw_pts_out)):
            if s_arr[idx_hw] >= s_start:
                t_sn = float(np.clip((s_arr[idx_hw] - s_start) / max(1e-4, 1.0 - s_start), 0.0, 1.0))
                wedge_hw = hw_at_start * ((1.0 - t_sn) ** p_exp) + tip_hw * t_sn
                top_hw_pts_out[idx_hw, 1] = min(float(top_hw_pts_out[idx_hw, 1]), wedge_hw)

    meta = {
        "species": args.species,
        "side_image_size": [int(side_rgb.shape[1]), int(side_rgb.shape[0])],
        "side_bbox": [sx0, sy0, sx1, sy1],
        "body_x_span": [int(bx0), int(bx1)],
        "gill_post_px": round(gill_post_px, 1),
        "gill_curve_pts": gill_curve_pts,
        "gill_meta": gill_meta,
        "preoperc_curve_pts": preoperc_curve_pts,
        "lip_bands": cfg.get("lip_bands"),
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
        "top_hw_pts": np.round(top_hw_pts_out, 2).tolist(),
        "fins": fin_meta,
    }
    (out_dir / "donors_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(f"DONORS_READY [{args.species}]: reg_ncc={reg_info['ncc_score']} W/L={top_res['target_w_over_L']}({top_res['width_source']}) "
          f"pec_ang={pec_3d.get('ang_out_deg_combined', pec_3d['ang_out_deg'])}deg mouth={mouth['mode']} fins={list(fin_meta.keys())}")


if __name__ == "__main__":
    main()
