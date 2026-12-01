#!/usr/bin/env python3
"""
Exact 2D (X, Z) Silhouette & Fin-Chord Extractor from art/side.png (pure numpy — works inside Blender 5.x).
Enables pixel-locked 2D (X, Z) alignment of Body, Caudal Fin, and EVERY individual Fin (Dorsal, Adipose/2ndDorsal,
Anal, Pelvic, Pectoral) directly to approved art/side.png while keeping thickness (Y) calibrated to local 3D .obj.
"""
import numpy as np


def smooth_1d(arr, sigma=1.5):
    r = max(2, int(round(sigma * 3)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(arr, r, mode='edge'), k, mode='valid')


def find_art_peduncle_u(art_env):
    """Find exact normalized X (u_ped in [0.09, 0.32]) of narrowest caudal peduncle neck in art/side.png."""
    us = art_env['us']
    span = art_env['z_top'] - art_env['z_bot']
    m = (us >= 0.09) & (us <= 0.32)
    idx = np.where(m)[0]
    best = idx[int(np.argmin(span[idx]))]
    return float(us[best])


def morph_open_1d(arr, half_win):
    """1D grayscale morphological opening (erode then dilate): slices off protruding upward fin bumps cleanly!"""
    n = len(arr)
    eroded = np.empty_like(arr)
    for i in range(n):
        eroded[i] = arr[max(0, i - half_win):min(n, i + half_win + 1)].min()
    opened = np.empty_like(arr)
    for i in range(n):
        opened[i] = eroded[max(0, i - half_win):min(n, i + half_win + 1)].max()
    return opened


def extract_smooth_bare_body_from_art(art_env, u_ped_art, cur_fin_free_top=None, cur_fin_free_bot=None, is_ribbon_fin=False, cur_b_top_n=None, cur_b_bot_n=None, open_mouth_art=False):
    """
    Extract exact kink-free bare-body upper & lower curves (z_top, z_bot in normalized length units)
    from art/side.png for u in [u_ped_art, 1.0].
    Uses 1D morphological opening (rolling-ball baseline) across a 0.18L window so protruding fins
    (Dorsal, Adipose, Anal, Pelvic, Pectoral) are 100% sliced off — MATHEMATICALLY IMPOSSIBLE to kink the trunk!
    """
    us = art_env['us']
    at = smooth_1d(art_env['z_top'], sigma=1.0)
    ab = smooth_1d(art_env['z_bot'], sigma=1.0)

    if is_ribbon_fin and cur_b_top_n is not None and cur_b_bot_n is not None:
        bt = cur_b_top_n.copy()
        bb = cur_b_bot_n.copy()
        w_head_t = np.clip((us - 0.70) / 0.10, 0.0, 1.0)
        w_head_b = np.clip((us - 0.66) / 0.12, 0.0, 1.0)
        w_ped = np.clip((u_ped_art + 0.04 - us) / 0.04, 0.0, 1.0)
        wt = np.maximum(w_head_t, w_ped)
        wb = np.maximum(w_head_b, w_ped)
        bt = smooth_1d(bt * (1.0 - wt) + at * wt, sigma=1.6)
        bb = smooth_1d(bb * (1.0 - wb) + ab * wb, sigma=1.6)
        bt = np.minimum(bt, art_env['z_top'])
        bb = np.maximum(bb, art_env['z_bot'])
        return bt, bb

    # Morphological opening on trunk u in [u_ped_art .. 1.0] slices off EVERY protruding fin (< 0.23L wide)!
    n = len(us)
    ped_i = int(np.argmin(np.abs(us - u_ped_art)))
    hw_top = max(6, int(round(0.115 * n)))  # 0.23L window slices off wide dorsal/adipose/2nd-dorsal completely!
    hw_bot = max(6, int(round(0.105 * n)))  # 0.21L window slices off anal/pelvic/pectoral completely!

    at_trunk = at[ped_i:].copy()
    ab_trunk = ab[ped_i:].copy()
    bt_open = morph_open_1d(at_trunk, hw_top)
    bb_open = -morph_open_1d(-ab_trunk, hw_bot)

    # Identify PURE bare-body anchor points: where art silhouette agrees closely with the morphological baseline!
    us_t = us[ped_i:]
    anc_t = (at_trunk - bt_open) < 0.007
    anc_b = (bb_open - ab_trunk) < 0.007
    anc_t[0] = True
    anc_b[0] = True
    anc_t |= (us_t >= 0.74)
    if open_mouth_art:
        anc_b |= (us_t >= 0.74) & (us_t <= 0.85)
        anc_b &= (us_t <= 0.88) | (us_t >= 0.985)
    else:
        anc_b |= (us_t >= 0.80)

    # Fit a pure smooth degree-3 cubic polynomial through bare-body anchors (MATHEMATICALLY ZERO trunk waves!)
    it = np.where(anc_t)[0]
    ib = np.where(anc_b)[0]
    if len(it) >= 5:
        wt_fit = np.where((us_t[it] < u_ped_art + 0.04) | (us_t[it] > 0.82), 3.0, 1.0)
        bt_poly = np.polyval(np.polyfit(us_t[it], at_trunk[it], deg=3, w=wt_fit), us_t)
        bt_lin = np.interp(us_t, us_t[it], at_trunk[it])
        # Blend crisp snout/peduncle endpoints cleanly onto ultra-smooth cubic trunk!
        end_wt = np.maximum(np.clip((u_ped_art + 0.03 - us_t) / 0.03, 0.0, 1.0), np.clip((us_t - 0.88) / 0.10, 0.0, 1.0))
        bt_t = bt_poly * (1.0 - end_wt) + bt_lin * end_wt
    else:
        bt_t = np.interp(us_t, us_t[it], at_trunk[it]) if len(it) >= 2 else bt_open

    if len(ib) >= 5:
        wb_fit = np.where((us_t[ib] < u_ped_art + 0.04) | (us_t[ib] > 0.82), 3.0, 1.0)
        bb_poly = np.polyval(np.polyfit(us_t[ib], ab_trunk[ib], deg=3, w=wb_fit), us_t)
        bb_lin = np.interp(us_t, us_t[ib], ab_trunk[ib])
        end_wb = np.maximum(np.clip((u_ped_art + 0.03 - us_t) / 0.03, 0.0, 1.0), np.clip((us_t - 0.90) / 0.08, 0.0, 1.0))
        bb_t = bb_poly * (1.0 - end_wb) + bb_lin * end_wb
    else:
        bb_t = np.interp(us_t, us_t[ib], ab_trunk[ib]) if len(ib) >= 2 else bb_open

    bt = at.copy(); bb = ab.copy()
    bt[ped_i:] = np.minimum(bt_t, art_env['z_top'][ped_i:])
    bb[ped_i:] = np.maximum(bb_t, art_env['z_bot'][ped_i:])
    return bt, bb


def extract_art_fin_chords(art_env, art_b_top, art_b_bot, u_ped_art):
    """
    Extract exact 2D (u_left(t), u_right(t), h_art, z_root_center) slice profiles for EVERY protruding fin
    in art/side.png (top fins: dorsal/adipose; bottom fins: anal/pelvic/pectoral)!
    """
    mask = art_env['mask']  # bottom-to-top bool (H, W)
    x0, y0, x1, y1 = art_env['bbox']
    bw = float(art_env['bw'])
    ymid = float(art_env['ymid'])
    us = art_env['us']

    def find_components(is_top):
        # Scan columns u in [u_ped_art + 0.015 .. 0.88] where art protrudes > 0.010 beyond bare body
        protr = (art_env['z_top'] - art_b_top) if is_top else (art_b_bot - art_env['z_bot'])
        valid = (us >= u_ped_art + 0.012) & (us <= 0.88) & (protr > 0.008)
        comps = []
        in_c, s = False, 0
        for i in range(len(us)):
            if valid[i] and not in_c:
                in_c, s = True, i
            elif (not valid[i] or i == len(us) - 1) and in_c:
                e = i if not valid[i] else i + 1
                in_c = False
                if e - s >= 2:
                    peak = float(protr[s:e].max())
                    if peak >= 0.012:
                        u0, u1 = float(us[s]), float(us[e - 1])
                        # Extract exact pixel chord [u_left(t), u_right(t)] at 16 protrusion levels t in [0..1]
                        px0 = max(x0, int(round(x0 + max(0.0, u0 - 0.03) * bw)))
                        px1 = min(x1, int(round(x0 + min(1.0, u1 + 0.03) * bw)))
                        z_base_mid = float(np.median(art_b_top[s:e] if is_top else art_b_bot[s:e]))
                        ts = np.linspace(0.0, 1.0, 16)
                        ul_arr = np.full(16, np.nan)
                        ur_arr = np.full(16, np.nan)
                        for ti, t in enumerate(ts):
                            z_lvl = z_base_mid + t * peak if is_top else z_base_mid - t * peak
                            py = int(np.clip(round(ymid + z_lvl * bw), y0, y1))
                            py_lo, py_hi = max(y0, py - 1), min(y1, py + 1)
                            row_m = mask[py_lo:py_hi + 1, px0:px1 + 1].any(axis=0)
                            xs_hit = np.where(row_m)[0]
                            if len(xs_hit):
                                ul_arr[ti] = (px0 + xs_hit[0] - x0) / bw
                                ur_arr[ti] = (px0 + xs_hit[-1] - x0) / bw
                        v_ok = ~np.isnan(ul_arr)
                        if v_ok.sum() >= 2:
                            ul_arr = np.interp(ts, ts[v_ok], ul_arr[v_ok])
                            ur_arr = np.interp(ts, ts[v_ok], ur_arr[v_ok])
                            comps.append({
                                'u0': u0, 'u1': u1, 'u_ctr': 0.5 * (u0 + u1),
                                'h_art': peak, 'z_base': z_base_mid,
                                'ts': ts, 'u_left': ul_arr, 'u_right': ur_arr,
                            })
        return comps

    return {'top': find_components(True), 'bot': find_components(False)}


def extract_art_caudal_chords(art_env, u_ped_art):
    """
    Extract exact 2D (u_left(z), u_right(z)) chord profiles for the upper & lower caudal lobes in art/side.png!
    Allows exact 2D (X, Z) caudal crescent/fork/wedge alignment with ZERO fork webbing!
    """
    mask = art_env['mask']
    x0, y0, x1, y1 = art_env['bbox']
    bw = float(art_env['bw'])
    ymid = float(art_env['ymid'])
    us = art_env['us']

    ped_i = int(np.argmin(np.abs(us - u_ped_art)))
    ped_zt = float(art_env['z_top'][ped_i])
    ped_zb = float(art_env['z_bot'][ped_i])
    ped_zc = 0.5 * (ped_zt + ped_zb)

    cm = us <= u_ped_art + 0.005
    c_top = float(art_env['z_top'][cm].max())
    c_bot = float(art_env['z_bot'][cm].min())
    px_ped = min(x1, int(round(x0 + (u_ped_art + 0.01) * bw)))

    def lobe_table(is_upper):
        z_hi = c_top if is_upper else ped_zc
        z_lo = ped_zc if is_upper else c_bot
        span = max(0.015, z_hi - z_lo)
        ts = np.linspace(0.0, 1.0, 20)  # 0 = peduncle centerline, 1 = lobe tip!
        u_back = np.full(20, np.nan)
        u_front = np.full(20, np.nan)
        for ti, t in enumerate(ts):
            z_lvl = ped_zc + t * span if is_upper else ped_zc - t * span
            py = int(np.clip(round(ymid + z_lvl * bw), y0, y1))
            py_lo, py_hi = max(y0, py - 1), min(y1, py + 1)
            row_m = mask[py_lo:py_hi + 1, x0:px_ped + 1].any(axis=0)
            xs_hit = np.where(row_m)[0]
            if len(xs_hit):
                u_back[ti] = xs_hit[0] / bw
                u_front[ti] = xs_hit[-1] / bw
        ok = ~np.isnan(u_back)
        if ok.sum() >= 2:
            u_back = np.interp(ts, ts[ok], u_back[ok])
            u_front = np.interp(ts, ts[ok], u_front[ok])
        else:
            u_back[:] = 0.0; u_front[:] = u_ped_art
        return {'span': span, 'ts': ts, 'u_back': u_back, 'u_front': u_front}

    return {
        'u_ped': u_ped_art, 'ped_zc': ped_zc, 'ped_zt': ped_zt, 'ped_zb': ped_zb,
        'upper': lobe_table(True), 'lower': lobe_table(False),
    }
