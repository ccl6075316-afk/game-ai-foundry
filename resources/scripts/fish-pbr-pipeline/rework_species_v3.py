#!/usr/bin/env python3
"""
Unified V3 Side-View-First + Library-Width + Seamless-Caudal + Red-Seabream-Relief Rework Engine (Blender 5.x).

Fixes ALL 5 audit defects in a single deterministic pass while preserving existing rigs, animations, and oral cavities:
  1. Side-View Locked to art/side.png (zero volume-transfer / snout-transfer Z distortion!)
  2. Top-Down Width (Y) Calibrated to Local 3D Library .obj (smooth rounded snout, zero pinch!)
  3. Smooth Continuous Head/Snout Envelope (zero forehead cave-in, beak hump, or box-nose step!)
  4. Seamless Continuous Caudal Fin Root seated inside peduncle with smooth thickness fairing (zero axial gap/height step!)
  5. Red-Seabream-Grade 3D Sculpting + 4D Normal/ORM via fish_pbr_relief_core (strict ShaderNode links — zero ORM-in-Normal!)
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fish_pbr_relief_core as core
import art_silhouette_2d as a2d


def load_art_rgba(art_path: Path):
    """Load art/side.png via Blender's built-in image loader (zero PIL dependency inside Blender!)."""
    img = bpy.data.images.load(str(art_path), check_existing=False)
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    # Blender pixels are bottom-to-top (y=0 bottom, y=h-1 top), which matches +Z up!
    return buf.reshape((h, w, 4))


def extract_art_envelopes(art_rgba, n_samples=128):
    """Extract normalized side-view full silhouette & clean bare-body silhouette from art/side.png.
    Coordinates: u in [0=tail, 1=snout], z in normalized length units (+Z up, 0 at vertical bbox center)."""
    h, w, _ = art_rgba.shape
    # Check corners for alpha vs solid grey background
    corners = np.concatenate([
        art_rgba[:3, :3].reshape(-1, 4), art_rgba[:3, -3:].reshape(-1, 4),
        art_rgba[-3:, :3].reshape(-1, 4), art_rgba[-3:, -3:].reshape(-1, 4)
    ], axis=0)
    if np.all(corners[:, 3] < 0.1):
        mask = art_rgba[:, :, 3] > 0.5
    else:
        bg = np.median(corners[:, :3], axis=0)
        mask = np.sum(np.abs(art_rgba[:, :, :3] - bg), axis=2) > 0.14

    # Detect vertical row bands (if 2-row sheet, top band is at HIGHER y in bottom-to-top coords!)
    row_cnt = mask.sum(axis=1)
    bands, start, in_b = [], 0, False
    for y, c in enumerate(row_cnt):
        if c > 4 and not in_b:
            in_b, start = True, y
        elif c <= 4 and in_b:
            if y - start > 15:
                bands.append((start, y - 1))
            in_b = False
    if in_b and h - start > 15:
        bands.append((start, h - 1))
    # Top row in bottom-to-top coords = last band!
    y0, y1 = bands[-1]
    sub = mask[y0:y1 + 1]
    xs = np.where(sub.any(axis=0))[0]
    x0, x1 = int(xs[0]), int(xs[-1])
    bw = max(1, x1 - x0)
    bh = max(1, y1 - y0)
    ymid = 0.5 * (y0 + y1)

    us = np.linspace(0.0, 1.0, n_samples)
    z_top = np.zeros(n_samples, dtype=np.float64)
    z_bot = np.zeros(n_samples, dtype=np.float64)
    for i, u in enumerate(us):
        px = int(round(x0 + u * (bw - 1)))
        px0, px1 = max(x0, px - 1), min(x1, px + 1)
        ys = np.where(mask[y0:y1 + 1, px0:px1 + 1].any(axis=1))[0]
        if len(ys):
            z_bot[i] = (y0 + ys[0] - ymid) / bw
            z_top[i] = (y0 + ys[-1] - ymid) / bw
        elif i > 0:
            z_bot[i] = z_bot[i - 1]
            z_top[i] = z_top[i - 1]

    return {
        'bbox': (x0, y0, x1, y1),  # bottom-to-top pixel coords
        'bw': bw, 'bh': bh, 'ymid': ymid,
        'aspect_HL': bh / bw,
        'us': us, 'z_top': z_top, 'z_bot': z_bot,
        'mask': mask, 'rgba': art_rgba,
    }


def extract_body_envelope_from_regions(npz_path: Path, art_env, n_samples=128):
    """Extract exact bare-body contour from source-regions.npz ('skin_interior'), aligned to art_env coords."""
    z = np.load(npz_path)
    if 'skin_interior' not in z:
        return None
    skin = z['skin_interior'].astype(bool)
    # source-regions.npz is top-to-bottom! Flip vertically to match bottom-to-top (+Z up)
    skin = skin[::-1, :]
    # Also compute full foreground in npz to align exact bbox
    full = skin.copy()
    for k in ('Dorsal', 'Anal', 'Caudal', 'Pelvic', 'Pectoral'):
        if k in z:
            full |= z[k].astype(bool)[::-1, :]
    ys_f = np.where(full.any(axis=1))[0]
    xs_f = np.where(full.any(axis=0))[0]
    fx0, fx1 = int(xs_f[0]), int(xs_f[-1])
    fy0, fy1 = int(ys_f[0]), int(ys_f[-1])
    fbw = max(1, fx1 - fx0)
    fymid = 0.5 * (fy0 + fy1)

    us = np.linspace(0.0, 1.0, n_samples)
    b_top = np.full(n_samples, np.nan)
    b_bot = np.full(n_samples, np.nan)
    for i, u in enumerate(us):
        px = int(round(fx0 + u * (fbw - 1)))
        px0, px1 = max(fx0, px - 1), min(fx1, px + 1)
        ys = np.where(skin[:, px0:px1 + 1].any(axis=1))[0]
        if len(ys):
            b_bot[i] = (ys[0] - fymid) / fbw
            b_top[i] = (ys[-1] - fymid) / fbw
    valid = ~np.isnan(b_top)
    if not valid.any():
        return None
    u_ped = float(us[valid][0])
    u_tip = float(us[valid][-1])
    b_top = np.interp(us, us[valid], b_top[valid])
    b_bot = np.interp(us, us[valid], b_bot[valid])
    # Light 1D Gaussian smooth (sigma=1.2) to guarantee smooth silhouette with zero sharp steps/cave-ins
    k = np.exp(-0.5 * (np.arange(-4, 5) / 1.2) ** 2); k /= k.sum()
    b_top_s = np.convolve(np.pad(b_top, 4, mode='edge'), k, mode='valid')
    b_bot_s = np.convolve(np.pad(b_bot, 4, mode='edge'), k, mode='valid')
    # Keep snout tip crisp
    b_top_s[-3:] = b_top[-3:]; b_bot_s[-3:] = b_bot[-3:]
    # Clamp strictly inside full art silhouette
    b_top_s = np.minimum(b_top_s, art_env['z_top'])
    b_bot_s = np.maximum(b_bot_s, art_env['z_bot'])
    return {'us': us, 'z_top': b_top_s, 'z_bot': b_bot_s, 'u_ped': u_ped, 'u_tip': u_tip, 'npz_bbox': (fx0, fy0, fx1, fy1)}


def load_obj_width_profile(obj_path: Path, n_samples=64):
    """Read local 3D library .obj and extract clean 3-station width profile (trunk, head, snout) immune to protruding pectoral fins."""
    vs = []
    with obj_path.open(errors='replace') as f:
        for line in f:
            if line.startswith('v '):
                parts = line.split()
                if len(parts) >= 4:
                    vs.append((float(parts[1]), float(parts[2]), float(parts[3])))
    pts = np.array(vs, dtype=np.float64)
    spans = np.ptp(pts, axis=0)
    order = np.argsort(spans)  # [width_ax, height_ax, length_ax]
    w_ax, h_ax, l_ax = int(order[0]), int(order[1]), int(order[2])
    L = max(1e-6, spans[l_ax])
    u = (pts[:, l_ax] - pts[:, l_ax].min()) / L
    w_ctr = float(np.median(pts[:, w_ax]))
    w_abs = np.abs(pts[:, w_ax] - w_ctr) / L
    # Orient u=1 toward head (wider at 72..88% vs 12..28%)
    w_low = float(np.percentile(w_abs[(u > 0.12) & (u < 0.28)], 80)) if ((u > 0.12) & (u < 0.28)).any() else 0.0
    w_high = float(np.percentile(w_abs[(u > 0.72) & (u < 0.88)], 80)) if ((u > 0.72) & (u < 0.88)).any() else 0.0
    if w_low > w_high:
        u = 1.0 - u
    # Clean stations excluding protruding lateral pectoral tips (use 80th percentile in mid-trunk, 88th in head/snout)
    def st_hw(u0, u1, pct=82):
        m = (u >= u0) & (u <= u1)
        return float(np.percentile(w_abs[m], pct)) if m.any() else float(np.percentile(w_abs, pct))
    trunk_hw = st_hw(0.35, 0.58, 80)
    head_hw = st_hw(0.78, 0.88, 86)
    snout_hw = st_hw(0.89, 0.96, 86)
    return {'trunk_hw': trunk_hw, 'head_hw': head_hw, 'snout_hw': snout_hw}


def smooth_1d(arr, sigma=1.5):
    r = max(2, int(round(sigma * 3)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(arr, r, mode='edge'), k, mode='valid')


def triangle_column_envelope(u_all, zs, tri_edges, us, vert_mask=None):
    """Exact continuous triangle-edge sliced Z envelope along u in [0,1] (ZERO sparse-ring gaps!)."""
    if vert_mask is not None:
        em = vert_mask[tri_edges[:, 0]] & vert_mask[tri_edges[:, 1]]
        edges = tri_edges[em]
    else:
        edges = tri_edges
    top = np.full(len(us), np.nan)
    bot = np.full(len(us), np.nan)
    if len(edges) == 0:
        return np.zeros_like(us), np.zeros_like(us)
    ua = u_all[edges[:, 0]]; ub = u_all[edges[:, 1]]
    za = zs[edges[:, 0]]; zb = zs[edges[:, 1]]
    u_lo = np.minimum(ua, ub); u_hi = np.maximum(ua, ub)
    du = ub - ua
    safe_du = np.where(np.abs(du) > 1e-8, du, 1.0)
    for i, u in enumerate(us):
        m = (u_lo <= u) & (u_hi >= u)
        if m.any():
            t = np.where(np.abs(du[m]) > 1e-8, (u - ua[m]) / safe_du[m], 0.5)
            t = np.clip(t, 0.0, 1.0)
            zc = za[m] + t * (zb[m] - za[m])
            top[i] = float(zc.max())
            bot[i] = float(zc.min())
    valid = ~np.isnan(top)
    if not valid.any():
        return np.zeros_like(us), np.zeros_like(us)
    top = np.interp(us, us[valid], top[valid])
    bot = np.interp(us, us[valid], bot[valid])
    return top, bot


def warp_caudal_2d(verts, old_verts, c_list, x_min, L, u_ped_mesh, ped_x_new, ped_z_bot, ped_z_top, ped_w, old_ped_ctr, art_cc, is_shark=False):
    """Exact 2D (X, Z) caudal lobe chord alignment to art/side.png (fork-safe, flush sub-peduncle root, ZERO red missing tail!)."""
    if not c_list:
        return
    ped_z_ctr = 0.5 * (ped_z_top + ped_z_bot)
    ped_h = max(1e-4, ped_z_top - ped_z_bot)
    u_ped_art = float(art_cc['u_ped'])
    old_u = (old_verts[c_list, 0] - x_min) / L
    old_dz = old_verts[c_list, 2] - old_ped_ctr

    # Measure current mesh caudal lobe spans & [u_back(t), u_front(t)] per lobe
    def build_mesh_lobe(is_upper):
        m = (old_dz >= 0.0) if is_upper else (old_dz < 0.0)
        if not m.any():
            return 0.05 * L, np.linspace(0, 1, 16), np.zeros(16), np.full(16, u_ped_mesh)
        span = max(0.02 * L, float(np.abs(old_dz[m]).max()))
        ts = np.linspace(0.0, 1.0, 16)
        ub = np.full(16, np.nan); uf = np.full(16, np.nan)
        t_v = np.abs(old_dz[m]) / span
        u_v = old_u[m]
        for ti, t in enumerate(ts):
            hit = np.abs(t_v - t) < 0.09
            if hit.any():
                ub[ti] = float(u_v[hit].min()); uf[ti] = float(u_v[hit].max())
        ok = ~np.isnan(ub)
        if ok.sum() >= 2:
            ub = np.interp(ts, ts[ok], ub[ok]); uf = np.interp(ts, ts[ok], uf[ok])
        else:
            ub[:] = float(u_v.min()); uf[:] = float(u_v.max())
        return span, ts, ub, uf

    m_up = build_mesh_lobe(True)
    m_dn = build_mesh_lobe(False)
    a_up = art_cc['upper']
    a_dn = art_cc['lower']

    target_front_x = ped_x_new + (0.002 * L if is_shark else 0.008 * L)
    for idx_k, vi in enumerate(c_list):
        ox, oy, oz = old_verts[vi]
        dz = oz - old_ped_ctr
        is_up = (dz >= 0.0)
        m_span, m_ts, m_ub, m_uf = m_up if is_up else m_dn
        a_lobe = a_up if is_up else a_dn
        t_z = float(np.clip(abs(dz) / m_span, 0.0, 1.0))

        # Exact 2D X chord mapping at relative height t_z!
        ou = (ox - x_min) / L
        mb = float(np.interp(t_z, m_ts, m_ub))
        mf = float(np.interp(t_z, m_ts, m_uf))
        sx = float(np.clip((ou - mb) / max(0.012, mf - mb), 0.0, 1.0))
        ab = float(np.interp(t_z, a_lobe['ts'], a_lobe['u_back']))
        af = float(np.interp(t_z, a_lobe['ts'], a_lobe['u_front']))
        nu_art = ab + sx * max(0.012, af - ab)
        nx_art = x_min + nu_art * L

        # Smoothly lock peduncle root (high ou near u_ped_mesh) to target_front_x!
        root_t = float(core.smoothstep(u_ped_mesh - 0.055, u_ped_mesh - 0.004, ou))
        nx = nx_art * (1.0 - root_t) + (target_front_x - max(0.0, u_ped_mesh - ou) * L) * root_t
        nx = min(nx, target_front_x)

        # Exact 2D Z lobe height mapping (flush-clamped inside peduncle at root!)
        art_span_L = float(a_lobe['span']) * L
        nz_art = ped_z_ctr + (t_z * art_span_L if is_up else -t_z * art_span_L)
        j_blend = float(core.smoothstep(ped_x_new - 0.040 * L, ped_x_new - 0.004 * L, nx))
        nz = nz_art
        if j_blend > 0.25:
            lim_top = ped_z_top - 0.03 * ped_h
            lim_bot = ped_z_bot + 0.03 * ped_h
            cw = float(core.smoothstep(0.25, 0.85, j_blend))
            nz = nz * (1.0 - cw) + float(np.clip(nz, lim_bot, lim_top)) * cw

        # Thickness fairing (sub-flush on bony fish; preserved natural 3D thickness on sharks!)
        if not is_shark:
            y_sign = 1.0 if oy >= 0.0 else -1.0
            blade_y = min(0.0035 * L, max(0.0004 * L, abs(oy)))
            fair_b = float(core.smoothstep(ped_x_new - 0.036 * L, ped_x_new + 0.002 * L, nx))
            rel_z = np.clip((nz - ped_z_ctr) / max(1e-4, 0.5 * ped_h), -1.0, 1.0)
            ped_oval_y = ped_w * math.sqrt(max(0.04, 1.0 - 0.88 * rel_z * rel_z))
            ny = y_sign * (blade_y * (1.0 - fair_b) + min(0.46 * ped_oval_y, max(blade_y, 0.40 * ped_oval_y)) * fair_b)
        else:
            ny = oy
        verts[vi] = (nx, ny, nz)


def warp_fin_2d_to_art(verts, f_list, x_min, L, tgt_b_curve, us, art_comp, is_top, x_lock_root=True):
    """Map a discrete mesh fin's (X, Z) vertices pixel-accurately onto its matching 2D art/side.png fin chord profile!"""
    if not f_list or art_comp is None:
        return
    f_pts = verts[f_list]
    f_u = (f_pts[:, 0] - x_min) / L
    f_zb = np.interp(f_u, us, tgt_b_curve)
    protr = (f_pts[:, 2] - f_zb) if is_top else (f_zb - f_pts[:, 2])
    pos_m = protr > 0.001 * L
    if not pos_m.any():
        return
    cur_peak = max(0.012 * L, float(np.percentile(protr[pos_m], 99)))
    art_peak = max(0.012 * L, float(art_comp['h_art']) * L)

    # Measure current mesh fin's [u_left(t), u_right(t)] across 12 height slices t in [0..1]
    t_vals = np.clip(protr / cur_peak, 0.0, 1.0)
    ms_ts = np.linspace(0.0, 1.0, 12)
    m_ul = np.full(12, np.nan); m_ur = np.full(12, np.nan)
    for ti, t in enumerate(ms_ts):
        hit = pos_m & (np.abs(t_vals - t) < 0.14)
        if hit.any():
            m_ul[ti] = float(f_u[hit].min()); m_ur[ti] = float(f_u[hit].max())
    ok = ~np.isnan(m_ul)
    if ok.sum() >= 2:
        m_ul = np.interp(ms_ts, ms_ts[ok], m_ul[ok])
        m_ur = np.interp(ms_ts, ms_ts[ok], m_ur[ok])
    else:
        m_ul[:] = float(f_u[pos_m].min()); m_ur[:] = float(f_u[pos_m].max())

    a_ts = art_comp['ts']
    a_ul = art_comp['u_left']
    a_ur = art_comp['u_right']

    for k_i, vi in enumerate(f_list):
        dz = float(protr[k_i])
        if dz <= 0.0:
            # Embedded root stays smoothly seated inside body line!
            tb = float(f_zb[k_i])
            verts[vi, 2] = tb + max(-0.005 * L, dz) if is_top else tb - max(-0.005 * L, dz)
            continue
        t = float(np.clip(dz / cur_peak, 0.0, 1.0))
        ou = float(f_u[k_i])
        ml = float(np.interp(t, ms_ts, m_ul))
        mr = float(np.interp(t, ms_ts, m_ur))
        s = float(np.clip((ou - ml) / max(0.008, mr - ml), 0.0, 1.0))
        al = float(np.interp(t, a_ts, a_ul))
        ar = float(np.interp(t, a_ts, a_ur))
        nu_art = al + s * max(0.006, ar - al)
        # Smooth blend in X from root (0.35 if x_lock_root else 1.0) to full blade (1.0) so root never tears!
        xb = float(core.smoothstep(0.0, 0.22, t)) if x_lock_root else 1.0
        xb = 0.55 + 0.45 * xb if x_lock_root else 1.0
        nu = ou * (1.0 - xb) + nu_art * xb
        verts[vi, 0] = x_min + nu * L
        # Re-sample body Z at new nu so fin attaches seamlessly onto body contour!
        tb_new = float(np.interp(nu, us, tgt_b_curve))
        nz = tb_new + t * art_peak if is_top else tb_new - t * art_peak
        verts[vi, 2] = nz


def fix_lateral_geometry(mesh_obj, arm_obj, roles, art_env, body_env, obj_w_profile, mode='school', sp='', geometry_json_path=None):
    """
    Re-register mesh geometry strictly to:
      - Side-view art (art_env / body_env) for ALL X-Z contours (body, head, mouth, dorsal, anal, caudal!)
      - Local 3D library .obj for smooth top-down width (Y) — never pinching wide snouts!
      - Seamless continuous caudal fin seated inside peduncle with smooth thickness fairing!
    """
    me = mesh_obj.data
    verts = np.array([v.co[:] for v in me.vertices], dtype=np.float64)
    x_min, x_max = float(verts[:, 0].min()), float(verts[:, 0].max())
    L = max(1e-6, x_max - x_min)
    u_all = (verts[:, 0] - x_min) / L

    # Identify vertex sets by part role & bone name
    vg_names = [g.name.lower() for g in mesh_obj.vertex_groups]
    body_vs = set(); fin_vs = set(); oral_vs = set(); eye_vs = set(); tooth_vs = set()
    dorsal_vs = set(); anal_vs = set(); caudal_vs = set(); pec_vs = set(); pelv_vs = set()

    # Use explicit part names (mesh attribute OR author/geometry.json!)
    part_attr = me.attributes.get('foundry_logical_part_id') or me.attributes.get('foundry_part')
    part_names = {}
    if 'foundry_parts' in me:
        part_names = {i: n.lower() for i, n in enumerate(json.loads(me['foundry_parts']))}
    elif 'foundry_geometry_parts_json' in me:
        for it in json.loads(me['foundry_geometry_parts_json']):
            part_names[int(it['part_id'])] = f"{it.get('role','')} {it.get('logical_name','')}".lower()
    elif geometry_json_path and Path(geometry_json_path).is_file():
        lp = json.loads(Path(geometry_json_path).read_text()).get('logical_parts', {})
        part_names = {int(v): k.lower() for k, v in lp.items()}

    for p in me.polygons:
        r = int(roles[p.index])
        pname = part_names.get(int(part_attr.data[p.index].value), '') if (part_attr and part_names) else ''
        if r == 4:
            eye_vs.update(p.vertices)
        elif r == 3:
            oral_vs.update(p.vertices)
        elif r == 5:
            tooth_vs.update(p.vertices)
        elif r == 2:
            fin_vs.update(p.vertices)
            # Determine which fin
            if 'caudal' in pname:
                caudal_vs.update(p.vertices)
            elif 'dorsal' in pname:
                dorsal_vs.update(p.vertices)
            elif 'anal' in pname:
                anal_vs.update(p.vertices)
            elif 'pectoral' in pname:
                pec_vs.update(p.vertices)
            elif 'pelvic' in pname:
                pelv_vs.update(p.vertices)
            else:
                # Fallback via vertex groups
                wsum = {}
                for vi in p.vertices:
                    for g in me.vertices[vi].groups:
                        gn = vg_names[g.group]
                        wsum[gn] = wsum.get(gn, 0.0) + g.weight
                best = max(wsum, key=wsum.get) if wsum else ''
                if 'caudal' in best or 'tail' in best:
                    caudal_vs.update(p.vertices)
                elif 'dorsal' in best:
                    dorsal_vs.update(p.vertices)
                elif 'anal' in best:
                    anal_vs.update(p.vertices)
                elif 'pectoral' in best:
                    pec_vs.update(p.vertices)
                elif 'pelvic' in best:
                    pelv_vs.update(p.vertices)
        else:
            body_vs.update(p.vertices)

    # Disjoint priority for displacement
    pure_body = sorted(body_vs - fin_vs)
    all_body_and_oral = sorted((body_vs | oral_vs | eye_vs | tooth_vs) - fin_vs)

    # Build exact triangle-edge list for continuous gap-free slicing!
    me.calc_loop_triangles()
    tri_arr = np.array([lt.vertices[:] for lt in me.loop_triangles], dtype=np.int64)
    tri_edges = np.concatenate([tri_arr[:, [0, 1]], tri_arr[:, [1, 2]], tri_arr[:, [2, 0]]], axis=0)
    body_mask = np.zeros(len(verts), dtype=bool)
    body_mask[pure_body] = True

    # Current continuous body & full envelopes along u (ZERO sparse-ring holes!)
    us = art_env['us']
    b_idx = np.array(pure_body, dtype=int)
    cur_b_top, cur_b_bot = triangle_column_envelope(u_all, verts[:, 2], tri_edges, us, body_mask)
    cur_f_top, cur_f_bot = triangle_column_envelope(u_all, verts[:, 2], tri_edges, us, None)
    cur_HL = float((verts[:, 2].max() - verts[:, 2].min()) / L)
    art_HL = float(art_env['aspect_HL'])

    # ---------- 0) EXACT AXIAL PEDUNCLE LOCK (u_ped_mesh -> u_ped_art) ----------
    u_ped_mesh = float(np.clip(u_all[b_idx].min(), 0.06, 0.38))
    u_ped_art = a2d.find_art_peduncle_u(art_env)

    def map_u(u_old):
        if u_old >= u_ped_mesh:
            return u_ped_art + (u_old - u_ped_mesh) / max(1e-4, 1.0 - u_ped_mesh) * (1.0 - u_ped_art)
        return (u_old / max(1e-4, u_ped_mesh)) * u_ped_art

    u_mapped_all = np.where(
        u_all >= u_ped_mesh,
        u_ped_art + (u_all - u_ped_mesh) / max(1e-4, 1.0 - u_ped_mesh) * (1.0 - u_ped_art),
        (u_all / max(1e-4, u_ped_mesh)) * u_ped_art,
    )

    # Remap cur_b_top / cur_b_bot & fin-free flags into art u-space (u_mapped)
    us_mapped_back = np.where(
        us >= u_ped_art,
        u_ped_mesh + (us - u_ped_art) / max(1e-4, 1.0 - u_ped_art) * (1.0 - u_ped_mesh),
        (us / max(1e-4, u_ped_art)) * u_ped_mesh,
    )
    cur_b_top_u = np.interp(us_mapped_back, us, cur_b_top)
    cur_b_bot_u = np.interp(us_mapped_back, us, cur_b_bot)
    cur_f_top_u = np.interp(us_mapped_back, us, cur_f_top)
    cur_f_bot_u = np.interp(us_mapped_back, us, cur_f_bot)

    ff_top_u = (cur_f_top_u - cur_b_top_u) < 0.015 * L
    ff_bot_u = (cur_b_bot_u - cur_f_bot_u) < 0.015 * L
    trunk_zone = (us >= max(0.24, u_ped_art + 0.04)) & (us <= 0.72)
    is_ribbon_fin = bool(ff_top_u[trunk_zone].mean() < 0.28) if trunk_zone.any() else False

    # Target bare-body envelope DIRECTLY from approved art/side.png (NEVER stale source-regions.npz!)
    art_top_L = art_env['z_top'] * L
    art_bot_L = art_env['z_bot'] * L
    if is_ribbon_fin:
        # Exact aspect-ratio restoration (e.g., blue_tang 1.56x -> exact 1.00x art_HL!)
        r_glob = float(np.clip(art_HL / max(1e-4, cur_HL), 0.50, 1.50))
        cur_z_mid = 0.5 * (float(verts[:, 2].max()) + float(verts[:, 2].min()))
        z_off = -r_glob * cur_z_mid
        bt_n, bb_n = a2d.extract_smooth_bare_body_from_art(
            art_env, u_ped_art, is_ribbon_fin=True,
            cur_b_top_n=(cur_b_top_u * r_glob + z_off) / L,
            cur_b_bot_n=(cur_b_bot_u * r_glob + z_off) / L,
        )
        tgt_b_top = bt_n * L
        tgt_b_bot = bb_n * L
    else:
        bt_n, bb_n = a2d.extract_smooth_bare_body_from_art(
            art_env, u_ped_art,
            cur_fin_free_top=ff_top_u,
            cur_fin_free_bot=ff_bot_u,
            is_ribbon_fin=False,
            open_mouth_art=(mode == 'predator'),
        )
        tgt_b_top = bt_n * L
        tgt_b_bot = bb_n * L

    # Extract exact 2D art fin chord profiles & caudal chord profiles!
    art_fins = a2d.extract_art_fin_chords(art_env, tgt_b_top / L, tgt_b_bot / L, u_ped_art)
    art_caudal = a2d.extract_art_caudal_chords(art_env, u_ped_art)

    tgt_f_top = art_top_L
    tgt_f_bot = art_bot_L

    # Save old positions for bone delta tracking
    old_verts = verts.copy()

    # ---------- 1) Remap Body & Oral (X, Z) strictly onto art/side.png Peduncle + Bare-Body Envelope ----------
    def map_body_z(u_old_val, z_val):
        u_new_val = map_u(u_old_val)
        c_t = float(np.interp(u_old_val, us, cur_b_top))
        c_b = float(np.interp(u_old_val, us, cur_b_bot))
        t_t = float(np.interp(u_new_val, us, tgt_b_top))
        t_b = float(np.interp(u_new_val, us, tgt_b_bot))
        c_span = max(1e-4, c_t - c_b)
        frac = (z_val - c_b) / c_span
        return t_b + frac * (t_t - t_b)

    body_and_oral_no_eyes = sorted((body_vs | oral_vs | tooth_vs) - fin_vs - eye_vs)
    for vi in body_and_oral_no_eyes:
        uo = float(u_all[vi])
        verts[vi, 0] = x_min + map_u(uo) * L
        verts[vi, 2] = map_body_z(uo, old_verts[vi, 2])

    # ---------- 2) Calibrate Top-Down Width & Snout Fullness smoothly to Local 3D Library .obj (3-station monotonic!) ----------
    w_scale_curve = np.ones(len(us), dtype=np.float64)
    if obj_w_profile is not None:
        mid_b = b_idx[(u_all[b_idx] >= 0.35) & (u_all[b_idx] <= 0.58)]
        head_b = b_idx[(u_all[b_idx] >= 0.78) & (u_all[b_idx] <= 0.88)]
        snout_b = b_idx[(u_all[b_idx] >= 0.89) & (u_all[b_idx] <= 0.96)]
        cur_trunk_hw = float(np.percentile(np.abs(old_verts[mid_b, 1]), 92)) / L if len(mid_b) else 0.07
        cur_head_hw = float(np.percentile(np.abs(old_verts[head_b, 1]), 92)) / L if len(head_b) else cur_trunk_hw * 0.85
        cur_snout_hw = float(np.percentile(np.abs(old_verts[snout_b, 1]), 92)) / L if len(snout_b) else cur_trunk_hw * 0.55
        min_sc = 0.88 if art_HL > 0.38 else 0.80
        sc_trunk = float(np.clip(obj_w_profile['trunk_hw'] / max(0.015, cur_trunk_hw), min_sc, 1.38))
        sc_head = float(np.clip(obj_w_profile['head_hw'] / max(0.012, cur_head_hw), min_sc, 1.48))
        # Snout width inferred directly from local .obj (prevents pinched bird-beaks on predators & slender fish!)
        sc_snout = float(np.clip(obj_w_profile['snout_hw'] / max(0.010, cur_snout_hw), min_sc, 1.62))
        w_scale_curve = np.interp(us, [0.0, 0.55, 0.82, 0.93, 1.0], [sc_trunk, sc_trunk, sc_head, sc_snout, sc_snout])
        w_scale_curve = smooth_1d(w_scale_curve, sigma=3.0)
        for vi in body_and_oral_no_eyes:
            verts[vi, 1] = old_verts[vi, 1] * float(np.interp(u_all[vi], us, w_scale_curve))

    # ---------- 2b) C1 Bilateral Midline Fairing on Forehead, Mouth & Chin + Smooth Anterior Lower Belly ----------
    # Eliminates vertical forehead knife-edge creases (blue_tang), pinched mouth beaks & chin scoops (goliath_tigerfish / anchovy)!
    body_adj = {}
    body_set = set(pure_body)
    for lt in me.loop_triangles:
        v0, v1, v2 = lt.vertices
        for a, b in ((v0, v1), (v1, v2), (v2, v0)):
            if a in body_set and b in body_set:
                body_adj.setdefault(a, set()).add(b)
                body_adj.setdefault(b, set()).add(a)
    # Build jaw_lower vertex set so we don't accidentally weld open lip slit shut across upper/lower jaws
    jaw_vgs = {gi for gi, gn in enumerate(vg_names) if 'jaw' in gn}
    is_jaw_v = {vi for vi in pure_body if any(g.group in jaw_vgs and g.weight > 0.25 for g in me.vertices[vi].groups)}

    # 6 passes of C1 midline & anterior-belly fairing
    for _ in range(6):
        v_next = verts.copy()
        for vi in pure_body:
            u = u_all[vi]
            if u < 0.52:
                continue
            nbs = body_adj.get(vi)
            if not nbs or len(nbs) < 2:
                continue
            ay = abs(verts[vi, 1])
            # Zone A: Anterior head/forehead/snout/chin midline (u >= 0.72, |y| < 0.036*L)
            # Only average with same-jaw-side neighbors so upper & lower lips stay cleanly separated!
            if u >= 0.72 and ay < 0.036 * L:
                same_nbs = [nb for nb in nbs if (nb in is_jaw_v) == (vi in is_jaw_v)]
                if len(same_nbs) >= 2:
                    nb_arr = verts[same_nbs]
                    avg_x = float(nb_arr[:, 0].mean())
                    avg_z = float(nb_arr[:, 2].mean())
                    mid_w = float(1.0 - core.smoothstep(0.008 * L, 0.036 * L, ay))
                    # Smooth X strongly across Y=0 (eliminates protruding diamond bird-beak & sunken chin bowl!)
                    wx = 0.55 * mid_w
                    # Smooth Z gently on forehead crown & chin (preserves lip crease!)
                    wz = 0.35 * mid_w
                    v_next[vi, 0] = verts[vi, 0] * (1.0 - wx) + avg_x * wx
                    v_next[vi, 2] = verts[vi, 2] * (1.0 - wz) + avg_z * wz
            # Zone B: Anterior lower belly fairing (u in [0.52..0.88], lower 40% of local height) -> silky torpedo belly!
            if 0.52 <= u <= 0.88:
                tb = float(np.interp(u, us, tgt_b_bot))
                tt = float(np.interp(u, us, tgt_b_top))
                if verts[vi, 2] < tb + 0.38 * (tt - tb):
                    nb_arr = verts[list(nbs)]
                    v_next[vi, 2] = verts[vi, 2] * 0.78 + float(nb_arr[:, 2].mean()) * 0.22
                    if ay > 0.004 * L:
                        avg_ay = float(np.mean(np.abs(nb_arr[:, 1])))
                        v_next[vi, 1] = math.copysign(ay * 0.80 + avg_ay * 0.20, verts[vi, 1])
        verts = v_next

    # Horizontal lateral-neighbor lock for exact Y=0 midline vertices on snout/lips (erases blue_tang inverted-V lip notch & forehead peak!)
    front_b = [vi for vi in pure_body if u_all[vi] >= 0.78]
    if front_b:
        side_ring = [vi for vi in front_b if 0.0035 * L <= abs(verts[vi, 1]) <= 0.022 * L]
        if side_ring:
            sr_arr = verts[side_ring]
            sr_jaw = np.array([vi in is_jaw_v for vi in side_ring], dtype=bool)
            for vi in front_b:
                if abs(verts[vi, 1]) < 0.003 * L:
                    same_j = (sr_jaw == (vi in is_jaw_v))
                    cand = sr_arr[same_j] if same_j.any() else sr_arr
                    # Prefer immediate horizontal neighbors (weight X difference heavily so lip-edge matches lip-edge, NOT forehead!)
                    d2 = (cand[:, 0] - verts[vi, 0]) ** 2 * 4.0 + (cand[:, 2] - verts[vi, 2]) ** 2
                    k_idx = np.argsort(d2)[:min(4, len(cand))]
                    lat_x = float(np.median(cand[k_idx, 0]))
                    lat_z = float(np.median(cand[k_idx, 2]))
                    # Pull any protruding Y=0 lip spike/notch strictly flush with its left-right arch!
                    if verts[vi, 0] > lat_x:
                        verts[vi, 0] = verts[vi, 0] * 0.15 + lat_x * 0.85
                    verts[vi, 2] = verts[vi, 2] * 0.10 + lat_z * 0.90

    # Keep oral cavity liner strictly recessed INSIDE exterior lips (prevents oral liner poking through closed mouth like tigerfish!)
    if oral_vs:
        pure_oral = sorted(oral_vs - body_vs - fin_vs)
        if pure_oral and front_b:
            ext_front_x = float(np.percentile(verts[front_b, 0], 98))
            for vi in pure_oral:
                if verts[vi, 0] > ext_front_x - 0.008 * L:
                    # Smoothly tuck anterior oral tip 5mm inside the closed lip!
                    excess = verts[vi, 0] - (ext_front_x - 0.008 * L)
                    verts[vi, 0] = (ext_front_x - 0.008 * L) + excess * 0.25
                    verts[vi, 1] *= 0.88

    # Gently broaden overly-pinched cross-sections right behind snout tip (u in [0.85..0.97]) toward smooth U-arch
    for vi in pure_body:
        u = u_all[vi]
        if 0.84 <= u <= 0.975:
            ay = abs(verts[vi, 1])
            if 0.002 * L < ay < 0.035 * L:
                arch_boost = 1.0 + 0.14 * float(core.smoothstep(0.84, 0.93, u) * (1.0 - core.smoothstep(0.955, 0.985, u)))
                verts[vi, 1] *= arch_boost

    # ---------- 3) Rigidly Circular 3D Eyeballs seated cleanly on newly smooth cheek surface (NEVER squashed oval!) ----------
    if eye_vs:
        for side in (-1.0, 1.0):
            evs = [vi for vi in eye_vs if old_verts[vi, 1] * side > 0]
            if not evs:
                continue
            ep_old = old_verts[evs]
            ex_old = float(ep_old[:, 0].mean()); ez_old = float(ep_old[:, 2].mean())
            u_eye_old = float(np.clip((ex_old - x_min) / L, 0.0, 1.0))
            ex_new = x_min + map_u(u_eye_old) * L
            ez_new = map_body_z(u_eye_old, ez_old)
            c_span_e = max(1e-4, float(np.interp(u_eye_old, us, cur_b_top) - np.interp(u_eye_old, us, cur_b_bot)))
            t_span_e = max(1e-4, float(np.interp(map_u(u_eye_old), us, tgt_b_top) - np.interp(map_u(u_eye_old), us, tgt_b_bot)))
            r_eye_sc = float(np.clip(t_span_e / c_span_e, 0.78, 1.15))
            rx_old = max(0.004 * L, 0.5 * float(ep_old[:, 0].ptp()))
            rz_old = max(0.004 * L, 0.5 * float(ep_old[:, 2].ptp()))
            r_tgt = min(rx_old, rz_old) * r_eye_sc
            sx_e = r_tgt / rx_old
            sz_e = r_tgt / rz_old
            y_sc_e = float(np.interp(u_eye_old, us, w_scale_curve))
            for vi in evs:
                verts[vi, 0] = ex_new + (old_verts[vi, 0] - ex_old) * sx_e
                verts[vi, 2] = ez_new + (old_verts[vi, 2] - ez_old) * sz_e
                verts[vi, 1] = old_verts[vi, 1] * y_sc_e
            ep_new = verts[evs]
            near_b = [vi for vi in pure_body if verts[vi, 1] * side > 0 and math.hypot(verts[vi, 0] - ex_new, verts[vi, 2] - ez_new) < r_tgt * 1.7]
            if near_b:
                cheek_y = float(np.median(np.abs(verts[near_b, 1])))
                cur_base_y = float(np.percentile(np.abs(ep_new[:, 1]), 15))
                shift_y = side * (cheek_y - 0.0005 * L - cur_base_y)
                for vi in evs:
                    verts[vi, 1] += shift_y

    # ---------- 4) EXACT 2D (X, Z) Peduncle-Feathered Caudal Fin Lock to art/side.png ----------
    if caudal_vs:
        c_list = sorted(caudal_vs)
        ped_x_actual = float(verts[b_idx, 0].min())
        for vi in b_idx:
            dx_ped = verts[vi, 0] - ped_x_actual
            if dx_ped < 0.038 * L:
                t_tap = float(core.smoothstep(0.0, 0.038 * L, dx_ped))
                verts[vi, 1] *= (0.22 + 0.78 * t_tap)

        ped_band = b_idx[verts[b_idx, 0] <= ped_x_actual + 0.025 * L]
        ped_z_top = float(verts[ped_band, 2].max())
        ped_z_bot = float(verts[ped_band, 2].min())
        ped_w = float(np.max(np.abs(verts[ped_band, 1])))
        old_ped_band = b_idx[old_verts[b_idx, 0] <= float(old_verts[b_idx, 0].min()) + 0.025 * L]
        old_ped_ctr = 0.5 * (float(old_verts[old_ped_band, 2].max()) + float(old_verts[old_ped_band, 2].min()))

        warp_caudal_2d(verts, old_verts, c_list, x_min, L, u_ped_mesh, ped_x_actual, ped_z_bot, ped_z_top, ped_w, old_ped_ctr, art_caudal, is_shark=False)

    # ---------- 5) EXACT 2D (X, Z) Per-Fin Lock for Dorsal / Adipose / Anal Fins ----------
    # Split dorsal_vs by connected X-clusters (so e.g. goliath_tigerfish dorsal_00 & adipose dorsal_01 match their own art fins!)
    def split_x_clusters(v_list, gap=0.05):
        if not v_list:
            return []
        s_v = sorted(v_list, key=lambda vi: float(u_all[vi]))
        clusters = [[s_v[0]]]
        for vi in s_v[1:]:
            if float(u_all[vi]) - float(u_all[clusters[-1][-1]]) > gap:
                clusters.append([vi])
            else:
                clusters[-1].append(vi)
        return clusters

    for fin_set, is_top in ((dorsal_vs, True), (anal_vs, False)):
        if not fin_set:
            continue
        f_all = sorted(fin_set - caudal_vs)
        if not f_all:
            continue
        # First shift X via map_u & Z via body ratio so fin starts aligned in art space
        for vi in f_all:
            uo = float(u_all[vi])
            un = map_u(uo)
            verts[vi, 0] = x_min + un * L
            cb = float(np.interp(uo, us, cur_b_top if is_top else cur_b_bot))
            tb = float(np.interp(un, us, tgt_b_top if is_top else tgt_b_bot))
            dz = old_verts[vi, 2] - cb
            verts[vi, 2] = tb + dz

        if is_ribbon_fin:
            # Ribbon fins (e.g. blue_tang): trace exact continuous art_top / art_bot envelope!
            f_un = (verts[f_all, 0] - x_min) / L
            f_cb = np.interp(u_all[f_all], us, cur_b_top if is_top else cur_b_bot)
            f_tb = np.interp(f_un, us, tgt_b_top if is_top else tgt_b_bot)
            f_tf = np.interp(f_un, us, tgt_f_top if is_top else tgt_f_bot)
            if is_top:
                op = old_verts[f_all, 2] - f_cb
                cp = float(np.percentile(op[op > 0], 98)) if (op > 0).any() else 0.02 * L
                ap = float(np.percentile(np.maximum(0.0, f_tf - f_tb), 98))
                sc = float(np.clip(ap / max(0.01 * L, cp), 0.45, 1.35))
                for vi, dz, tb, tf in zip(f_all, op, f_tb, f_tf):
                    verts[vi, 2] = min(tb + dz * sc, tf) if dz >= 0 else tb + max(-0.005 * L, dz * sc)
            else:
                op = f_cb - old_verts[f_all, 2]
                cp = float(np.percentile(op[op > 0], 98)) if (op > 0).any() else 0.02 * L
                ap = float(np.percentile(np.maximum(0.0, f_tb - f_tf), 98))
                sc = float(np.clip(ap / max(0.01 * L, cp), 0.45, 1.35))
                for vi, dz, tb, tf in zip(f_all, op, f_tb, f_tf):
                    verts[vi, 2] = max(tb - dz * sc, tf) if dz >= 0 else tb - max(-0.005 * L, dz * sc)
        else:
            # Discrete fins: match EACH cluster to its exact 2D art fin chord profile!
            cands = art_fins['top' if is_top else 'bot']
            for cl in split_x_clusters(f_all, gap=0.045):
                u_ctr = float(np.mean((verts[cl, 0] - x_min) / L))
                best_c = min(cands, key=lambda c: abs(c['u_ctr'] - u_ctr)) if cands else None
                if best_c is not None and abs(best_c['u_ctr'] - u_ctr) < 0.14:
                    warp_fin_2d_to_art(verts, cl, x_min, L, tgt_b_top if is_top else tgt_b_bot, us, best_c, is_top, x_lock_root=True)
                else:
                    # Fallback smooth height clamp to art envelope
                    f_un = (verts[cl, 0] - x_min) / L
                    f_tb = np.interp(f_un, us, tgt_b_top if is_top else tgt_b_bot)
                    f_tf = np.interp(f_un, us, tgt_f_top if is_top else tgt_f_bot)
                    for vi, tb, tf in zip(cl, f_tb, f_tf):
                        if is_top:
                            verts[vi, 2] = min(verts[vi, 2], max(tb + 0.004 * L, tf))
                        else:
                            verts[vi, 2] = max(verts[vi, 2], min(tb - 0.004 * L, tf))

    # ---------- 6) Re-seat, Smooth & 2D-Art-Lock Pectoral / Pelvic Fins! ----------
    mid_m = (us >= 0.35) & (us <= 0.65)
    paired_z_sc = float(np.clip(
        np.median((tgt_b_top[mid_m] - tgt_b_bot[mid_m]) / np.maximum(1e-4, cur_b_top_u[mid_m] - cur_b_bot_u[mid_m])),
        0.60, 1.35
    )) if mid_m.any() else 1.0

    fin_adj = {}
    for lt in me.loop_triangles:
        v0, v1, v2 = lt.vertices
        for a, b in ((v0, v1), (v1, v2), (v2, v0)):
            fin_adj.setdefault(a, set()).add(b)
            fin_adj.setdefault(b, set()).add(a)

    for fin_set, is_pec in ((pec_vs, True), (pelv_vs, False)):
        if not fin_set:
            continue
        for side in (-1.0, 1.0):
            fl = [vi for vi in fin_set if old_verts[vi, 1] * side > 0]
            if not fl:
                continue
            ys_abs = np.abs(old_verts[fl, 1])
            root_thresh = np.percentile(ys_abs, 25)
            roots = [vi for vi in fl if abs(old_verts[vi, 1]) <= root_thresh + 0.002 * L]
            rx_old = float(np.mean(old_verts[roots, 0]))
            rz_old = float(np.mean(old_verts[roots, 2]))
            ry_old = float(np.mean(np.abs(old_verts[roots, 1])))
            ru_old = float(np.clip((rx_old - x_min) / L, 0.0, 1.0))
            rx_new = x_min + map_u(ru_old) * L
            rz_new = map_body_z(ru_old, rz_old)
            near_b = [vi for vi in pure_body if verts[vi, 1] * side > 0 and abs(verts[vi, 0] - rx_new) < 0.03 * L and abs(verts[vi, 2] - rz_new) < 0.04 * L]
            new_flank_y = float(np.median(np.abs(verts[near_b, 1]))) if near_b else ry_old
            ry_new = new_flank_y - 0.0018 * L

            lat_span = float(np.max(ys_abs) - ry_old)
            lat_tuck = 1.0
            if is_pec and lat_span > 0.11 * L:
                lat_tuck = float(np.clip((0.095 * L) / lat_span, 0.52, 0.92))

            for vi in fl:
                dx = old_verts[vi, 0] - rx_old
                dz = (old_verts[vi, 2] - rz_old) * paired_z_sc
                dy_out = max(0.0, abs(old_verts[vi, 1]) - ry_old)
                if lat_tuck < 0.99 and dy_out > 0:
                    extra_sweep = dy_out * math.sqrt(max(0.0, 1.0 - lat_tuck * lat_tuck))
                    dx -= extra_sweep * 0.45
                    dz -= extra_sweep * 0.25
                verts[vi, 0] = rx_new + dx
                verts[vi, 2] = rz_new + dz
                verts[vi, 1] = side * (ry_new + dy_out * lat_tuck)

            # Lock protruding pelvic / pectoral blade directly to matching 2D art/side.png lower fin silhouette!
            u_ctr_p = float(np.mean((verts[fl, 0] - x_min) / L))
            best_bot = min(art_fins['bot'], key=lambda c: abs(c['u_ctr'] - u_ctr_p)) if art_fins['bot'] else None
            if best_bot is not None and abs(best_bot['u_ctr'] - u_ctr_p) < 0.12:
                # Only warp vertices protruding below bare body (or whole blade smoothly scaled from root!)
                f_pts = verts[fl]
                f_u_cur = (f_pts[:, 0] - x_min) / L
                f_zb = np.interp(f_u_cur, us, tgt_b_bot)
                protr_b = f_zb - f_pts[:, 2]
                cur_bot_z = float(f_pts[:, 2].min())
                tgt_bot_z = float(best_bot['z_base'] - best_bot['h_art']) * L
                if rz_new - cur_bot_z > 0.010 * L and rz_new - tgt_bot_z > 0.010 * L:
                    # Smooth 2D root-anchored scale in Z and X chord to match exact art fin tip & width!
                    z_sc_f = float(np.clip((rz_new - tgt_bot_z) / (rz_new - cur_bot_z), 0.55, 1.85))
                    cur_u0, cur_u1 = float(f_u_cur.min()), float(f_u_cur.max())
                    art_u0, art_u1 = float(best_bot['u_left'].min()), float(best_bot['u_right'].max())
                    for vi in fl:
                        frac_z = float(np.clip((rz_new - verts[vi, 2]) / max(0.01 * L, rz_new - cur_bot_z), 0.0, 1.0))
                        verts[vi, 2] = rz_new - (rz_new - verts[vi, 2]) * z_sc_f
                        # Smoothly expand/align X chord from root (frac_z=0) to blade (frac_z=1)!
                        su = float(np.clip(((verts[vi, 0] - x_min) / L - cur_u0) / max(0.01, cur_u1 - cur_u0), 0.0, 1.0))
                        al_z = float(np.interp(frac_z, best_bot['ts'], best_bot['u_left']))
                        ar_z = float(np.interp(frac_z, best_bot['ts'], best_bot['u_right']))
                        nu_tgt = al_z + su * max(0.008, ar_z - al_z)
                        xb = float(core.smoothstep(0.05, 0.40, frac_z))
                        verts[vi, 0] = verts[vi, 0] * (1.0 - xb) + (x_min + nu_tgt * L) * xb
            elif not is_pec:
                # Clamp pelvic tip cleanly inside art_bot (e.g. blue_tang small pelvic fin!)
                for vi in fl:
                    un = float(np.clip((verts[vi, 0] - x_min) / L, 0.0, 1.0))
                    ab_z = float(np.interp(un, us, tgt_f_bot))
                    if verts[vi, 2] < ab_z:
                        verts[vi, 2] = ab_z

            # 5 passes of smooth interior Laplacian fairing on paired fin (erases crumpled zigzag creases!)
            fl_set = set(fl)
            root_set = set(roots)
            for _ in range(5):
                vn = verts.copy()
                for vi in fl:
                    if vi in root_set:
                        continue
                    nbs = [nb for nb in fin_adj.get(vi, ()) if nb in fl_set]
                    if len(nbs) >= 3:
                        nb_p = verts[nbs]
                        vn[vi, 1] = verts[vi, 1] * 0.45 + float(nb_p[:, 1].mean()) * 0.55
                        vn[vi, 2] = verts[vi, 2] * 0.85 + float(nb_p[:, 2].mean()) * 0.15
                        vn[vi, 0] = verts[vi, 0] * 0.85 + float(nb_p[:, 0].mean()) * 0.15
                verts = vn

    # Apply new vertex coordinates to mesh
    for i, co in enumerate(verts):
        me.vertices[i].co = Vector(co)
    me.update()

    # ---------- 7) Re-align Armature Bone Rest Positions (Edit Mode) to match updated (X, Y, Z) geometry ----------
    if arm_obj is not None:
        bpy.ops.object.select_all(action='DESELECT')
        arm_obj.select_set(True)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode='EDIT')
        for eb in arm_obj.data.edit_bones:
            for pt_attr in ('head', 'tail'):
                pt = getattr(eb, pt_attr)
                uo = float(np.clip((pt.x - x_min) / L, 0.0, 1.0))
                new_x = x_min + map_u(uo) * L
                new_z = map_body_z(uo, pt.z)
                new_y = pt.y * float(np.interp(uo, us, w_scale_curve)) if abs(pt.y) > 1e-4 else pt.y
                setattr(eb, pt_attr, Vector((new_x, new_y, new_z)))
        bpy.ops.object.mode_set(mode='OBJECT')

    return verts


def fix_shark_geometry_and_albedo(mesh_obj, arm_obj, roles, art_env, sp=''):
    """Kink-free shark silhouette alignment: keep trunk 100% smooth, adjust ONLY dorsal/caudal/ventral fins to art/side.png, then re-project crisp countershaded Albedo!"""
    me = mesh_obj.data
    verts = np.array([v.co[:] for v in me.vertices], dtype=np.float64)
    old_verts = verts.copy()
    x_min, x_max = float(verts[:, 0].min()), float(verts[:, 0].max())
    L = max(1e-6, x_max - x_min)
    u_all = (verts[:, 0] - x_min) / L

    # Read exact per-vertex fin weights from shark vertex groups (EVERY fin tracked independently!)
    vg_names = [g.name.lower() for g in mesh_obj.vertex_groups]
    n_v = len(verts)
    w_d1 = np.zeros(n_v, dtype=np.float64)
    w_d2 = np.zeros(n_v, dtype=np.float64)
    w_caudal = np.zeros(n_v, dtype=np.float64)
    w_pec = np.zeros(n_v, dtype=np.float64)
    w_pelv = np.zeros(n_v, dtype=np.float64)
    w_anal = np.zeros(n_v, dtype=np.float64)
    for vi, v in enumerate(me.vertices):
        for g in v.groups:
            gn = vg_names[g.group]
            if 'second' in gn and 'dorsal' in gn:
                w_d2[vi] += g.weight
            elif 'dorsal' in gn:
                w_d1[vi] += g.weight
            elif 'caudal' in gn:
                w_caudal[vi] += g.weight
            elif 'pectoral' in gn:
                w_pec[vi] += g.weight
            elif 'pelvic' in gn:
                w_pelv[vi] += g.weight
            elif 'anal' in gn:
                w_anal[vi] += g.weight
    w_dorsal = np.clip(w_d1 + w_d2, 0.0, 1.0)
    w_caudal = np.clip(w_caudal, 0.0, 1.0)
    w_ventral = np.clip(w_pec + w_pelv + w_anal, 0.0, 1.0)
    is_trunk = (w_dorsal < 0.15) & (w_caudal < 0.15) & (w_ventral < 0.15)

    me.calc_loop_triangles()
    tri_arr = np.array([lt.vertices[:] for lt in me.loop_triangles], dtype=np.int64)
    tri_edges = np.concatenate([tri_arr[:, [0, 1]], tri_arr[:, [1, 2]], tri_arr[:, [2, 0]]], axis=0)

    us = art_env['us']
    cur_t_top, cur_t_bot = triangle_column_envelope(u_all, old_verts[:, 2], tri_edges, us, is_trunk)
    cur_f_top, cur_f_bot = triangle_column_envelope(u_all, old_verts[:, 2], tri_edges, us, None)

    # 0) EXACT AXIAL PEDUNCLE LOCK (u_ped_mesh -> u_ped_art)
    u_ped_mesh = float(np.percentile(u_all[w_caudal > 0.05], 95)) if (w_caudal > 0.05).any() else 0.18
    u_ped_art = a2d.find_art_peduncle_u(art_env)

    def map_u(u_old):
        if u_old >= u_ped_mesh:
            return u_ped_art + (u_old - u_ped_mesh) / max(1e-4, 1.0 - u_ped_mesh) * (1.0 - u_ped_art)
        return (u_old / max(1e-4, u_ped_mesh)) * u_ped_art

    us_back = np.where(
        us >= u_ped_art,
        u_ped_mesh + (us - u_ped_art) / max(1e-4, 1.0 - u_ped_art) * (1.0 - u_ped_mesh),
        (us / max(1e-4, u_ped_art)) * u_ped_mesh,
    )
    ff_top_u = (np.interp(us_back, us, cur_f_top) - np.interp(us_back, us, cur_t_top)) < 0.015 * L
    ff_bot_u = (np.interp(us_back, us, cur_t_bot) - np.interp(us_back, us, cur_f_bot)) < 0.015 * L

    # 1) Exact smooth bare-trunk contour directly from art/side.png (fixes shark back slope & chin!)
    bt_n, bb_n = a2d.extract_smooth_bare_body_from_art(art_env, u_ped_art, ff_top_u, ff_bot_u, is_ribbon_fin=False)
    new_t_top = bt_n * L
    new_t_bot = bb_n * L
    art_fins = a2d.extract_art_fin_chords(art_env, bt_n, bb_n, u_ped_art)
    art_caudal = a2d.extract_art_caudal_chords(art_env, u_ped_art)
    art_top = art_env['z_top'] * L
    art_bot = art_env['z_bot'] * L

    def map_trunk_z(u_old_val, z_val):
        u_new_val = map_u(u_old_val)
        ct = float(np.interp(u_old_val, us, cur_t_top))
        cb = float(np.interp(u_old_val, us, cur_t_bot))
        tt = float(np.interp(u_new_val, us, new_t_top))
        tb = float(np.interp(u_new_val, us, new_t_bot))
        c_span = max(1e-4, ct - cb)
        return tb + ((z_val - cb) / c_span) * (tt - tb)

    # First remap ALL vertices cleanly in X via map_u and trunk vertices in Z via map_trunk_z!
    for i in range(n_v):
        uo = float(u_all[i])
        verts[i, 0] = x_min + map_u(uo) * L
        if is_trunk[i]:
            verts[i, 2] = map_trunk_z(uo, old_verts[i, 2])
        else:
            # Preserve exact protrusion delta above/below trunk line before per-fin 2D warp!
            ct = float(np.interp(uo, us, cur_t_top)); cb = float(np.interp(uo, us, cur_t_bot))
            tt = float(np.interp(map_u(uo), us, new_t_top)); tb = float(np.interp(map_u(uo), us, new_t_bot))
            oz = old_verts[i, 2]
            if oz > ct:
                verts[i, 2] = tt + (oz - ct)
            elif oz < cb:
                verts[i, 2] = tb + (oz - cb)
            else:
                verts[i, 2] = map_trunk_z(uo, oz)

    # 2) EXACT 2D (X, Z) Warp for FirstDorsal & SecondDorsal independently!
    for w_arr in (w_d1, w_d2):
        idx_d = np.where((w_arr > 0.05) & (verts[:, 2] > np.interp((verts[:, 0] - x_min) / L, us, new_t_top) - 0.004 * L))[0]
        if len(idx_d) < 4:
            continue
        u_ctr = float(np.mean((verts[idx_d, 0] - x_min) / L))
        cands = art_fins['top']
        best_c = min(cands, key=lambda c: abs(c['u_ctr'] - u_ctr)) if cands else None
        if best_c is not None and abs(best_c['u_ctr'] - u_ctr) < 0.14:
            warp_fin_2d_to_art(verts, idx_d.tolist(), x_min, L, new_t_top, us, best_c, True, x_lock_root=True)

    # 3) EXACT 2D (X, Z) Caudal Crescent Warp (fills 100% of broad shark tail lobes!)
    c_mask = (w_caudal > 0.02) | (u_all < u_ped_mesh - 0.01)
    c_list = np.where(c_mask)[0].tolist()
    if c_list:
        ped_x_new = x_min + u_ped_art * L
        ped_zt = float(np.interp(u_ped_art, us, new_t_top))
        ped_zb = float(np.interp(u_ped_art, us, new_t_bot))
        old_ped_ctr = 0.5 * (float(np.interp(u_ped_mesh, us, cur_t_top)) + float(np.interp(u_ped_mesh, us, cur_t_bot)))
        warp_caudal_2d(verts, old_verts, c_list, x_min, L, u_ped_mesh, ped_x_new, ped_zb, ped_zt, 0.02 * L, old_ped_ctr, art_caudal, is_shark=True)

    # 4) EXACT 2D (X, Z) Independent Warp for Pectoral, Pelvic, AND Anal fins!
    for w_arr, is_pec_sh in ((w_pec, True), (w_pelv, False), (w_anal, False)):
        idx_v = np.where(w_arr > 0.08)[0]
        if len(idx_v) < 4:
            continue
        u_ctr = float(np.mean((verts[idx_v, 0] - x_min) / L))
        cands = art_fins['bot']
        best_c = min(cands, key=lambda c: abs(c['u_ctr'] - u_ctr)) if cands else None
        if best_c is not None and abs(best_c['u_ctr'] - u_ctr) < 0.13:
            warp_fin_2d_to_art(verts, idx_v.tolist(), x_min, L, new_t_bot, us, best_c, False, x_lock_root=True)
        else:
            # Clamp oversized pelvic/anal strictly inside art_bot!
            for vi in idx_v:
                un = float(np.clip((verts[vi, 0] - x_min) / L, 0.0, 1.0))
                ab_z = float(np.interp(un, us, art_bot))
                tb_z = float(np.interp(un, us, new_t_bot))
                if verts[vi, 2] < ab_z:
                    verts[vi, 2] = min(tb_z, ab_z)

    # 5) Smooth C1 midline symmetry & relax snout-tip starburst pole on front shark face!
    sh_adj = {}
    for lt in me.loop_triangles:
        v0, v1, v2 = lt.vertices
        for a, b in ((v0, v1), (v1, v2), (v2, v0)):
            sh_adj.setdefault(a, set()).add(b)
            sh_adj.setdefault(b, set()).add(a)
    for _ in range(5):
        vn = verts.copy()
        for i in range(n_v):
            if u_all[i] >= 0.80 and abs(verts[i, 1]) < 0.035 * L:
                nbs = [nb for nb in sh_adj.get(i, ()) if abs(verts[nb, 2] - verts[i, 2]) < 0.030 * L]
                if len(nbs) >= 2:
                    mid_w = float(1.0 - core.smoothstep(0.005 * L, 0.035 * L, abs(verts[i, 1])))
                    vn[i, 0] = verts[i, 0] * (1.0 - 0.45 * mid_w) + float(verts[nbs, 0].mean()) * (0.45 * mid_w)
                    vn[i, 2] = verts[i, 2] * (1.0 - 0.25 * mid_w) + float(verts[nbs, 2].mean()) * (0.25 * mid_w)
        verts = vn

    for i, co in enumerate(verts):
        me.vertices[i].co = Vector(co)
    if 'custom_normal' in me.attributes:
        me.attributes.remove(me.attributes['custom_normal'])
    me.update()

    # Re-align armature rest bones smoothly in (X, Z)
    if arm_obj is not None:
        bpy.ops.object.select_all(action='DESELECT')
        arm_obj.select_set(True)
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode='EDIT')
        for eb in arm_obj.data.edit_bones:
            bn = eb.name.lower()
            for pt_attr in ('head', 'tail'):
                pt = getattr(eb, pt_attr)
                uo = float(np.clip((pt.x - x_min) / L, 0.0, 1.0))
                nx = x_min + map_u(uo) * L
                nz = map_trunk_z(uo, pt.z)
                if 'dorsal' in bn and pt_attr == 'tail':
                    nz = min(nz, float(np.interp(map_u(uo), us, art_top)))
                setattr(eb, pt_attr, Vector((nx, pt.y, nz)))
        bpy.ops.object.mode_set(mode='OBJECT')

    # Clean 3D-Spatial Countershading Color Grading on EXISTING Seamless 3D-UV Atlas!
    # (NEVER crude orthographic side-projection — ZERO dorsal midline stripe, ZERO blotches, ZERO front-face smudges!)
    mat = me.materials[0]
    bsdf, alb_node, _, _, _ = core.find_material_images_by_links(mat)
    alb_img = alb_node.image
    alb_arr = core.read_blender_image(alb_img)
    ah, aw, _ = alb_arr.shape

    me.calc_loop_triangles()
    uv_layer = me.uv_layers.active.data
    pos_map = np.zeros((ah, aw, 3), dtype=np.float32)
    nrm_z_map = np.zeros((ah, aw), dtype=np.float32)
    pec_map = np.zeros((ah, aw), dtype=np.float32)
    valid_map = np.zeros((ah, aw), dtype=bool)
    for lt in me.loop_triangles:
        role = int(roles[lt.polygon_index])
        if role in (3, 4, 5):  # preserve oral, eyes, teeth 100% untouched!
            continue
        tri_uv = np.array([uv_layer[li].uv[:] for li in lt.loops], dtype=np.float64)
        tri_p = np.array([me.vertices[vi].co[:] for vi in lt.vertices], dtype=np.float32)
        fn = np.cross(tri_p[1] - tri_p[0], tri_p[2] - tri_p[0])
        fn_z = float(fn[2] / max(1e-8, np.linalg.norm(fn)))
        tri_pec = float(np.mean([w_pec[vi] for vi in lt.vertices]))
        xy = tri_uv * np.array([aw, ah], dtype=np.float64) - 0.5
        lo_x = max(0, int(math.ceil(xy[:, 0].min()))); hi_x = min(aw - 1, int(math.floor(xy[:, 0].max())))
        lo_y = max(0, int(math.ceil(xy[:, 1].min()))); hi_y = min(ah - 1, int(math.floor(xy[:, 1].max())))
        if hi_x < lo_x or hi_y < lo_y:
            continue
        mat2 = (xy[1:] - xy[0]).T
        det = mat2[0, 0] * mat2[1, 1] - mat2[0, 1] * mat2[1, 0]
        if abs(det) < 1e-12:
            continue
        inv2 = np.array([[mat2[1, 1], -mat2[0, 1]], [-mat2[1, 0], mat2[0, 0]]], dtype=np.float64) / det
        yy, xx = np.mgrid[lo_y:hi_y + 1, lo_x:hi_x + 1]
        dx = xx - xy[0, 0]; dy = yy - xy[0, 1]
        b1 = inv2[0, 0] * dx + inv2[0, 1] * dy
        b2 = inv2[1, 0] * dx + inv2[1, 1] * dy
        b0 = 1.0 - b1 - b2
        ins = (b0 >= -1e-4) & (b1 >= -1e-4) & (b2 >= -1e-4)
        if not ins.any():
            continue
        py, px = yy[ins], xx[ins]
        pos_map[py, px] = b0[ins, None] * tri_p[0] + b1[ins, None] * tri_p[1] + b2[ins, None] * tri_p[2]
        nrm_z_map[py, px] = fn_z
        pec_map[py, px] = tri_pec
        valid_map[py, px] = True

    # Sample target clean dorsal & belly RGB directly from art/side.png (median colors, zero spatial smearing!)
    art_mask = art_env['mask']
    x0, y0, x1, y1 = art_env['bbox']
    sub_rgb = art_env['rgba'][y0:y1 + 1, x0:x1 + 1, :3]
    sub_m = art_mask[y0:y1 + 1, x0:x1 + 1]
    sh_h, sh_w = sub_m.shape
    dors_m = sub_m[int(sh_h * 0.56):int(sh_h * 0.72), int(sh_w * 0.30):int(sh_w * 0.75)]
    bell_m = sub_m[int(sh_h * 0.30):int(sh_h * 0.44), int(sh_w * 0.45):int(sh_w * 0.80)]
    dors_rgb = np.median(sub_rgb[int(sh_h * 0.56):int(sh_h * 0.72), int(sh_w * 0.30):int(sh_w * 0.75)][dors_m], axis=0) if dors_m.any() else np.array([0.32, 0.36, 0.40])
    bell_rgb = np.median(sub_rgb[int(sh_h * 0.30):int(sh_h * 0.44), int(sh_w * 0.45):int(sh_w * 0.80)][bell_m], axis=0) if bell_m.any() else np.array([0.84, 0.85, 0.86])

    # Grade original clean UV atlas smoothly using existing luminance detail + 3D countershading height!
    vy, vx = np.where(valid_map)
    px_3d = pos_map[vy, vx, 0]
    pz_3d = pos_map[vy, vx, 2]
    u_3d = np.clip((px_3d - x_min) / L, 0.0, 1.0)
    z_top_3d = np.interp(u_3d, us, new_t_top)
    z_bot_3d = np.interp(u_3d, us, new_t_bot)
    z_rel = (pz_3d - z_bot_3d) / np.maximum(1e-4, z_top_3d - z_bot_3d)
    # Crisp natural great-white countershading line around 42% trunk height + dark slate pectoral upper face (matches art/side.png!)
    cs_line = 0.40 + 0.06 * core.smoothstep(0.70, 0.92, u_3d)
    is_dorsal_zone = core.smoothstep(cs_line - 0.07, cs_line + 0.07, z_rel)
    pec_upper = core.smoothstep(0.10, 0.35, pec_map[vy, vx]) * core.smoothstep(-0.15, 0.15, nrm_z_map[vy, vx])
    is_dorsal_zone = np.maximum(is_dorsal_zone, pec_upper)

    orig_rgb = alb_arr[vy, vx, :3]
    orig_lum = 0.299 * orig_rgb[:, 0] + 0.587 * orig_rgb[:, 1] + 0.114 * orig_rgb[:, 2]
    # Preserve dark features (gills, dark eye rim, dark markings) via multiplicative detail factor!
    dors_med_l = max(0.15, float(np.median(orig_lum[is_dorsal_zone > 0.6]))) if (is_dorsal_zone > 0.6).any() else 0.55
    bell_med_l = max(0.15, float(np.median(orig_lum[is_dorsal_zone < 0.4]))) if (is_dorsal_zone < 0.4).any() else 0.78
    # Calibrate true high-contrast dark charcoal-slate dorsal & crisp stark-white belly under 3D studio PBR lighting!
    dors_rgb = np.clip(dors_rgb * 0.62, 0.14, 0.36)
    bell_rgb = np.clip(bell_rgb * 1.10, 0.84, 0.96)
    detail_d = np.clip(orig_lum / dors_med_l, 0.25, 1.35)[:, None]
    detail_b = np.clip(orig_lum / bell_med_l, 0.35, 1.18)[:, None]
    graded_d = np.clip(dors_rgb[None, :] * detail_d, 0.0, 1.0)
    graded_b = np.clip(bell_rgb[None, :] * detail_b, 0.0, 1.0)
    graded = graded_b * (1.0 - is_dorsal_zone[:, None]) + graded_d * is_dorsal_zone[:, None]

    new_alb = alb_arr.copy()
    # Blend 88% graded true-contrast countershading + 12% original UV atlas (rich charcoal dorsal + stark white belly!)
    blended = np.clip(graded * 0.88 + orig_rgb * 0.12, 0.0, 1.0)

    # Erase baked-in pale dorsal/forehead UV-seam stripe (|y| < 0.045*L on upper back/forehead)
    # by smoothly replacing with clean flanking dorsal RGB sampled at the same u_3d!
    py_3d = np.abs(pos_map[vy, vx, 1])
    flank_m = (py_3d >= 0.036 * L) & (py_3d <= 0.085 * L) & (is_dorsal_zone > 0.55)
    if flank_m.any():
        u_bins = np.linspace(0.0, 1.0, 24)
        flank_rgb_curve = np.tile(dors_rgb, (24, 1))
        for bi in range(24):
            bm = flank_m & (np.abs(u_3d - u_bins[bi]) < 0.08)
            if bm.any():
                flank_rgb_curve[bi] = np.median(blended[bm], axis=0)
            elif bi > 0:
                flank_rgb_curve[bi] = flank_rgb_curve[bi - 1]
        flank_rgb_curve = np.stack([smooth_1d(flank_rgb_curve[:, c], sigma=1.8) for c in range(3)], axis=1)
        target_crown = np.stack([np.interp(u_3d, u_bins, flank_rgb_curve[:, c]) for c in range(3)], axis=1)
        # Wide smooth blend across dorsal/forehead midline (100% erases pale forehead seam strip!)
        seam_w = (1.0 - core.smoothstep(0.014 * L, 0.044 * L, py_3d)) * core.smoothstep(0.32, 0.52, z_rel)
        blended = blended * (1.0 - seam_w[:, None]) + target_crown * seam_w[:, None]

    new_alb[vy, vx, :3] = np.clip(blended, 0.0, 1.0)
    new_alb[:, :, :3] = core.nearest_pad_2d(valid_map, [new_alb[:, :, :3]], passes=18)[0]

    # Save fresh packed Albedo image
    tag = mat.name.replace('_PBR', '')
    img_alb = bpy.data.images.new(f'{tag}_V3_Albedo', width=aw, height=ah, alpha=False, float_buffer=False)
    img_alb.colorspace_settings.name = 'sRGB'
    img_alb.alpha_mode = 'NONE'
    img_alb.pixels.foreach_set(np.clip(new_alb, 0.0, 1.0).astype(np.float32).ravel())
    img_alb.pack()
    alb_node.image = img_alb


def clean_dorsal_crown_albedo(mesh_obj, roles, tex_dir=None):
    """Eliminate ugly dorsal-crown mirror stripe/fin-ghost artifacts in top view by blending the narrow dorsal crest."""
    mat = mesh_obj.data.materials[0]
    bsdf, alb_node, _, _, _ = core.find_material_images_by_links(mat)
    if alb_node is None or alb_node.image is None:
        return
    alb_img = alb_node.image
    alb_arr = core.read_blender_image(alb_img)
    ah, aw, _ = alb_arr.shape
    me = mesh_obj.data
    me.calc_loop_triangles()
    uv_layer = me.uv_layers.active.data

    # Identify dorsal crest texels (|y| < 0.018*L & top 18% of local body height) on body_skin
    b_pts = np.array([me.vertices[vi].co[:] for p in me.polygons if int(roles[p.index]) == 1 for vi in p.vertices], dtype=np.float64)
    L = max(1e-5, float(b_pts[:, 0].ptp()))
    crest = np.zeros((ah, aw), dtype=np.float32)
    for lt in me.loop_triangles:
        if int(roles[lt.polygon_index]) != 1:
            continue
        p3 = np.array([me.vertices[vi].co[:] for vi in lt.vertices])
        # Check if triangle is near dorsal crown (normal points mostly +Z)
        n = np.cross(p3[1] - p3[0], p3[2] - p3[0])
        nl = np.linalg.norm(n)
        if nl < 1e-10 or n[2] / nl < 0.65:
            continue
        tri_uv = np.array([uv_layer[li].uv[:] for li in lt.loops])
        xy = tri_uv * np.array([aw, ah]) - 0.5
        lo_x = max(0, int(math.floor(xy[:, 0].min()))); hi_x = min(aw - 1, int(math.ceil(xy[:, 0].max())))
        lo_y = max(0, int(math.floor(xy[:, 1].min()))); hi_y = min(ah - 1, int(math.ceil(xy[:, 1].max())))
        if hi_x >= lo_x and hi_y >= lo_y:
            crest[lo_y:hi_y + 1, lo_x:hi_x + 1] = 1.0

    new_alb = alb_arr.copy()
    changed = False
    if crest.sum() > 20:
        crest_sm = core.gaussian_filter(crest, sigma=3.0)
        alb_sm = np.stack([core.gaussian_filter(alb_arr[:, :, c], sigma=4.5) for c in range(3)], axis=2)
        new_alb[:, :, :3] = alb_arr[:, :, :3] * (1.0 - 0.65 * crest_sm[:, :, None]) + alb_sm * (0.65 * crest_sm[:, :, None])
        changed = True

    # Clean muddy grey alpha-scissor fringes on fin atlas (right half) by padding opaque fin RGB outward!
    if aw >= ah * 1.5:
        split = aw // 2
        fin_rgb = new_alb[:, split:, :3]
        fin_a = new_alb[:, split:, 3]
        opaque_m = fin_a > 0.72
        if opaque_m.any() and (~opaque_m).any():
            fin_rgb_pad = core.nearest_pad_2d(opaque_m, [fin_rgb], passes=10)[0]
            edge_w = (1.0 - core.smoothstep(0.55, 0.85, fin_a)) * (fin_a > 0.05)
            new_alb[:, split:, :3] = fin_rgb * (1.0 - edge_w[:, :, None]) + fin_rgb_pad * edge_w[:, :, None]
            changed = True

    if changed:
        tag = mat.name.replace('_PBR', '')
        img_alb = bpy.data.images.new(f'{tag}_V3_Albedo', width=aw, height=ah, alpha=True, float_buffer=False)
        img_alb.colorspace_settings.name = 'sRGB'
        img_alb.pixels.foreach_set(np.clip(new_alb, 0.0, 1.0).astype(np.float32).ravel())
        if tex_dir:
            p = Path(tex_dir) / 'fish_albedo.png'
            p.parent.mkdir(parents=True, exist_ok=True)
            img_alb.filepath_raw = str(p)
            img_alb.file_format = 'PNG'
            img_alb.save()
        img_alb.pack()
        alb_node.image = img_alb


def fix_caudal_junction_only(mesh_obj, roles):
    """Surgical flush caudal-root & peduncle taper fix (e.g., red_seabream upper caudal ledge) preserving body/head/PBR 100%!"""
    me = mesh_obj.data
    verts = np.array([v.co[:] for v in me.vertices], dtype=np.float64)
    L = max(1e-6, float(verts[:, 0].ptp()))
    vg_names = [g.name.lower() for g in mesh_obj.vertex_groups]
    body_vs, caudal_vs = set(), set()
    for p in me.polygons:
        r = int(roles[p.index])
        if r == 1:
            body_vs.update(p.vertices)
        elif r == 2:
            w_c = sum(g.weight for vi in p.vertices for g in me.vertices[vi].groups if 'caudal' in vg_names[g.group])
            if w_c > 0.2:
                caudal_vs.update(p.vertices)
    b_idx = np.array(sorted(body_vs - caudal_vs), dtype=int)
    c_list = sorted(caudal_vs)
    if len(b_idx) == 0 or len(c_list) == 0:
        return
    ped_x = float(verts[b_idx, 0].min())
    # Gently taper peduncle rear-most 2.6% thickness so body flows seamlessly into caudal blade
    for vi in b_idx:
        dx = verts[vi, 0] - ped_x
        if dx < 0.026 * L:
            t_tap = float(core.smoothstep(0.0, 0.026 * L, dx))
            verts[vi, 1] *= (0.68 + 0.32 * t_tap)
    ped_band = b_idx[verts[b_idx, 0] <= ped_x + 0.025 * L]
    ped_z_top = float(verts[ped_band, 2].max())
    ped_z_bot = float(verts[ped_band, 2].min())
    ped_z_ctr = 0.5 * (ped_z_top + ped_z_bot)
    ped_h = max(1e-4, ped_z_top - ped_z_bot)
    ped_w = float(np.max(np.abs(verts[ped_band, 1])))
    # Smoothly pull upper/lower caudal root margins strictly flush inside [ped_z_bot, ped_z_top] at the junction!
    for vi in c_list:
        ox, oy, oz = verts[vi]
        j_blend = float(core.smoothstep(ped_x - 0.048 * L, ped_x - 0.004 * L, ox))
        if j_blend > 0.0:
            lim_top = ped_z_top - 0.03 * ped_h
            lim_bot = ped_z_bot + 0.03 * ped_h
            nz = oz * (1.0 - j_blend) + float(np.clip(oz, lim_bot, lim_top)) * j_blend
            verts[vi, 2] = nz
            rel_z = np.clip((nz - ped_z_ctr) / max(1e-4, 0.5 * ped_h), -1.0, 1.0)
            ped_oval_y = ped_w * math.sqrt(max(0.04, 1.0 - 0.88 * rel_z * rel_z))
            if abs(oy) > 0.48 * ped_oval_y:
                verts[vi, 1] = math.copysign(abs(oy) * (1.0 - j_blend) + 0.48 * ped_oval_y * j_blend, oy)
    for i, co in enumerate(verts):
        me.vertices[i].co = Vector(co)
    me.update()
    core.apply_spatial_smooth_normals(mesh_obj, roles, dot_threshold=0.35)


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument('--species', required=True)
    ap.add_argument('--mode', choices=['school', 'predator', 'shark', 'caudal_only'], required=True)
    ap.add_argument('--skin-class', default='medium_scale')
    ap.add_argument('--art', type=Path, default=None)
    ap.add_argument('--regions-npz', type=Path, default=None)
    ap.add_argument('--geometry-json', type=Path, default=None)
    ap.add_argument('--ref-obj', type=Path, default=None)
    ap.add_argument('--sculpt-strength', type=float, default=1.0)
    ap.add_argument('--out-blend', type=Path, required=True)
    ap.add_argument('--out-glb', type=Path, required=True)
    ap.add_argument('--tex-dir', type=Path, default=None)
    ap.add_argument('--cold', type=Path, default=None)
    args = ap.parse_args(argv)

    mesh_obj, arm_obj = core.find_primary_mesh_and_armature()
    if args.cold:
        core.export_deterministic_glb(args.cold, arm_obj, mesh_obj)
        return

    roles = core.classify_mesh_faces(mesh_obj, geometry_json_path=args.geometry_json)

    if args.mode == 'caudal_only':
        fix_caudal_junction_only(mesh_obj, roles)
        args.out_blend.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(args.out_blend))
        core.export_deterministic_glb(args.out_glb, arm_obj, mesh_obj)
        print('REWORK_V3_OK', json.dumps({
            'species': args.species, 'mode': args.mode, 'out_glb': str(args.out_glb),
            'sha256': hashlib.sha256(args.out_glb.read_bytes()).hexdigest(),
            'tris': sum(len(p.vertices) - 2 for p in mesh_obj.data.polygons),
        }))
        return

    art_rgba = load_art_rgba(args.art)
    art_env = extract_art_envelopes(art_rgba)

    if args.mode in ('school', 'predator'):
        body_env = extract_body_envelope_from_regions(args.regions_npz, art_env) if (args.regions_npz and args.regions_npz.is_file()) else None
        obj_w = load_obj_width_profile(args.ref_obj) if (args.ref_obj and args.ref_obj.is_file()) else None
        fix_lateral_geometry(mesh_obj, arm_obj, roles, art_env, body_env, obj_w, mode=args.mode, sp=args.species, geometry_json_path=args.geometry_json)
        clean_dorsal_crown_albedo(mesh_obj, roles, tex_dir=args.tex_dir)
    elif args.mode == 'shark':
        fix_shark_geometry_and_albedo(mesh_obj, arm_obj, roles, art_env, sp=args.species)

    # Now run Red-Seabream-Grade 3D Anatomical Sculpting + 4D Normal/ORM Baker (strict ShaderNode links!)
    anat = core.detect_anatomy(mesh_obj, roles)
    if args.sculpt_strength > 0:
        roles, anat = core.sculpt_head_3d(mesh_obj, roles, anat, args.skin_class, args.sculpt_strength, allow_subdiv=False)
    else:
        core.apply_spatial_smooth_normals(mesh_obj, roles)
    core.bake_4d_pbr_maps(mesh_obj, roles, anat, args.skin_class, tex_dir=args.tex_dir)

    args.out_blend.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out_blend))
    core.export_deterministic_glb(args.out_glb, arm_obj, mesh_obj)
    print('REWORK_V3_OK', json.dumps({
        'species': args.species,
        'mode': args.mode,
        'out_glb': str(args.out_glb),
        'sha256': hashlib.sha256(args.out_glb.read_bytes()).hexdigest(),
        'tris': sum(len(p.vertices) - 2 for p in mesh_obj.data.polygons),
    }))


if __name__ == '__main__':
    main()
