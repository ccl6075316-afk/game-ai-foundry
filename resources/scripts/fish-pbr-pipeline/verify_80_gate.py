#!/usr/bin/env python3
"""Hard automated QA gate for the 80-species rework (6 new audit criteria + PBR contract)."""
import hashlib
import io
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path('/Users/czl/projects/game-ai-foundry')
sys.path.insert(0, str(ROOT / 'cli'))
try:
    from fish_budget import check_triangle_budget
except Exception:
    check_triangle_budget = None

COMP_NP = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
TYPE_CNT = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}

SKIN_THRESHOLDS = {
    'coarse_scale': {'body_p90': 0.16, 'body_hf': 0.22, 'fin_p90': 0.22, 'fin_hf': 0.24},
    'medium_scale': {'body_p90': 0.14, 'body_hf': 0.18, 'fin_p90': 0.20, 'fin_hf': 0.22},
    'reef_stripe':  {'body_p90': 0.10, 'body_hf': 0.14, 'fin_p90': 0.18, 'fin_hf': 0.20},
    'scaleless_wet':{'body_p90': 0.06, 'body_hf': 0.08, 'fin_p90': 0.15, 'fin_hf': 0.18},
    'shark_dermal': {'body_p90': 0.06, 'body_hf': 0.09, 'fin_p90': 0.00, 'fin_hf': 0.00},
    'cetacean_special': {'body_p90': 0.06, 'body_hf': 0.08, 'fin_p90': 0.00, 'fin_hf': 0.00},
}


def read_accessor_np(gltf, bin_data, acc_idx):
    acc = gltf['accessors'][acc_idx]
    bv = gltf['bufferViews'][acc['bufferView']]
    dtype = np.dtype(COMP_NP[acc['componentType']]).newbyteorder('<')
    cnt = TYPE_CNT[acc['type']]
    base = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
    n = acc['count']
    elem_sz = dtype.itemsize * cnt
    stride = bv.get('byteStride', elem_sz)
    if stride == elem_sz:
        arr = np.frombuffer(bin_data, dtype=dtype, count=n * cnt, offset=base)
        return arr.reshape((n, cnt)) if cnt > 1 else arr
    out = np.empty((n, cnt), dtype=dtype)
    for i in range(n):
        out[i] = np.frombuffer(bin_data, dtype=dtype, count=cnt, offset=base + i * stride)
    return out if cnt > 1 else out[:, 0]


def extract_art_silhouette(art_path: Path):
    im = Image.open(art_path).convert('RGBA')
    arr = np.asarray(im)
    h, w, _ = arr.shape
    corners = np.concatenate([arr[:2, :2].reshape(-1, 4), arr[:2, -2:].reshape(-1, 4),
                              arr[-2:, :2].reshape(-1, 4), arr[-2:, -2:].reshape(-1, 4)], axis=0)
    if np.all(corners[:, 3] < 20):
        mask = arr[:, :, 3] > 128
    else:
        bg = np.median(corners[:, :3], axis=0)
        mask = np.sum(np.abs(arr[:, :, :3].astype(np.float32) - bg), axis=2) > 36
    # Detect row bands (take upper row if 2-row sheet)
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
    y0, y1 = bands[0]
    sub = mask[y0:y1 + 1]
    xs = np.where(sub.any(axis=0))[0]
    x0, x1 = int(xs[0]), int(xs[-1])
    bw = max(1, x1 - x0)
    bh = max(1, y1 - y0)
    ymid = 0.5 * (y0 + y1)
    n_bins = 40
    z_top = np.zeros(n_bins)
    z_bot = np.zeros(n_bins)
    for b in range(n_bins):
        fx0 = x0 + int(b / n_bins * bw)
        fx1 = max(fx0 + 1, x0 + int((b + 1) / n_bins * bw))
        ys = np.where(mask[y0:y1 + 1, fx0:fx1].any(axis=1))[0]
        if len(ys):
            z_top[b] = (ymid - (y0 + ys[0])) / bw
            z_bot[b] = (ymid - (y0 + ys[-1])) / bw
    return bh / bw, z_top, z_bot


def verify_glb(glb_path: Path, skin_class: str = 'medium_scale', art_path: Path = None,
               real_length_cm: float = None, anatomical_group: str = 'standard_lateral',
               head_sign: int = 1, skip_side_check: bool = False):
    raw_glb = glb_path.read_bytes()
    glb_sha = hashlib.sha256(raw_glb).hexdigest()
    jlen, _ = struct.unpack_from('<II', raw_glb, 12)
    gltf = json.loads(raw_glb[20:20 + jlen])
    boff = 20 + jlen
    blen, _ = struct.unpack_from('<II', raw_glb, boff)
    bin_data = raw_glb[boff + 8:boff + 8 + blen]

    meshes = gltf.get('meshes', [])
    mats = gltf.get('materials', [])
    imgs = gltf.get('images', [])
    texs = gltf.get('textures', [])
    nodes = gltf.get('nodes', [])
    skins = gltf.get('skins', [])

    prim_cnt = sum(len(m['primitives']) for m in meshes)
    m0 = mats[0] if mats else {}
    mname = m0.get('name', '')
    amode = m0.get('alphaMode', 'OPAQUE')

    pos_list, uv_list, jnt_list, wgt_list, tri_list = [], [], [], [], []
    tris = 0
    v_offset = 0
    has_tan = True
    for m in meshes:
        for pr in m['primitives']:
            a = pr['attributes']
            if 'TANGENT' not in a:
                has_tan = False
            p_arr = read_accessor_np(gltf, bin_data, a['POSITION'])
            pos_list.append(p_arr)
            uv_list.append(read_accessor_np(gltf, bin_data, a['TEXCOORD_0']))
            jnt_list.append(read_accessor_np(gltf, bin_data, a['JOINTS_0']) if 'JOINTS_0' in a else np.zeros((len(p_arr), 4), np.int32))
            wgt_list.append(read_accessor_np(gltf, bin_data, a['WEIGHTS_0']) if 'WEIGHTS_0' in a else np.zeros((len(p_arr), 4), np.float32))
            if 'indices' in pr:
                idx_arr = read_accessor_np(gltf, bin_data, pr['indices']).ravel().astype(np.int64)
                tri_list.append(idx_arr.reshape(-1, 3) + v_offset)
                tris += len(idx_arr) // 3
            v_offset += len(p_arr)

    pos = np.concatenate(pos_list, axis=0).astype(np.float64)
    uv = np.concatenate(uv_list, axis=0).astype(np.float64)
    jnt = np.concatenate(jnt_list, axis=0)
    wgt = np.concatenate(wgt_list, axis=0)
    tri_idx = np.concatenate(tri_list, axis=0) if tri_list else np.zeros((0, 3), dtype=np.int64)

    def get_img_bytes(tex_ref):
        if not tex_ref or 'index' not in tex_ref:
            return None
        img_i = texs[tex_ref['index']]['source']
        bv = gltf['bufferViews'][imgs[img_i]['bufferView']]
        return bin_data[bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']]

    alb_bytes = get_img_bytes(m0.get('pbrMetallicRoughness', {}).get('baseColorTexture'))
    nrm_bytes = get_img_bytes(m0.get('normalTexture'))
    orm_bytes = get_img_bytes(m0.get('pbrMetallicRoughness', {}).get('metallicRoughnessTexture'))

    alb_im = Image.open(io.BytesIO(alb_bytes)).convert('RGBA')
    is_2to1 = alb_im.size[0] >= alb_im.size[1] * 1.5

    # 1) Normal integrity & relief
    nrm_sha = hashlib.sha256(nrm_bytes).hexdigest() if nrm_bytes else ''
    orm_sha = hashlib.sha256(orm_bytes).hexdigest() if orm_bytes else ''
    nrm_arr = np.asarray(Image.open(io.BytesIO(nrm_bytes)).convert('RGB'), dtype=np.float32)
    r_med, g_med, b_med = [float(np.median(nrm_arr[:, :, c])) for c in range(3)]
    nrm_scale = float(m0.get('normalTexture', {}).get('scale', 1.0))
    nx = (nrm_arr[:, :, 0] / 255.0 * 2.0 - 1.0) * nrm_scale
    ny = (nrm_arr[:, :, 1] / 255.0 * 2.0 - 1.0) * nrm_scale
    tilt = np.hypot(nx, ny)
    dx = np.hypot(nx[:, 1:] - nx[:, :-1], ny[:, 1:] - ny[:, :-1])
    dy = np.hypot(nx[1:, :] - nx[:-1, :], ny[1:, :] - ny[:-1, :])
    hf = dx[:-1, :] + dy[:, :-1]
    split = nrm_arr.shape[1] // 2 if is_2to1 else nrm_arr.shape[1]
    b_p90 = float(np.percentile(tilt[:, :split], 90))
    b_hf = float(np.percentile(hf[:, :split - 1], 90))
    f_p90 = float(np.percentile(tilt[:, split:], 90)) if is_2to1 else 0.0
    f_hf = float(np.percentile(hf[:, split:], 90)) if is_2to1 else 0.0
    r_span = int(nrm_arr[:, :, 0].max() - nrm_arr[:, :, 0].min())
    g_span = int(nrm_arr[:, :, 1].max() - nrm_arr[:, :, 1].min())

    # 2) Geometry: head smoothness & caudal junction
    x_min, x_max = float(pos[:, 0].min()), float(pos[:, 0].max())
    y_min, y_max = float(pos[:, 1].min()), float(pos[:, 1].max())
    z_min, z_max = float(pos[:, 2].min()), float(pos[:, 2].max())
    L = max(1e-6, x_max - x_min)
    H = max(1e-6, y_max - y_min)
    W = max(1e-6, z_max - z_min)
    y_mid = 0.5 * (y_min + y_max)
    ux = (pos[:, 0] - x_min) / L if head_sign >= 0 else (x_max - pos[:, 0]) / L
    vy = (pos[:, 1] - y_mid) / L
    wz = pos[:, 2] / L

    jnames = [nodes[j].get('name', '').lower() for j in skins[0]['joints']] if skins else []
    fin_kw = ('dorsal', 'caudal', 'anal', 'pectoral', 'pelvic', 'adipose', 'tailfin', 'fin')
    non_caudal_fin_kw = ('dorsal', 'anal', 'pectoral', 'pelvic', 'adipose')
    caudal_kw = ('caudal', 'fluke', 'tailfin')
    is_caudal = np.zeros(len(pos), bool)
    is_other_fin = np.zeros(len(pos), bool)
    is_fin = np.zeros(len(pos), bool)
    for k in range(4):
        names_k = [jnames[idx] if idx < len(jnames) else '' for idx in jnt[:, k]]
        cw = np.array([any(kw in nm for kw in caudal_kw) for nm in names_k]) * wgt[:, k]
        ow = np.array([any(kw in nm for kw in non_caudal_fin_kw) for nm in names_k]) * wgt[:, k]
        fw = np.array([any(kw in nm for kw in fin_kw) for nm in names_k]) * wgt[:, k]
        is_caudal |= (cw > 0.02)
        is_other_fin |= (ow > 0.05)
        is_fin |= (fw > 0.35)
    if is_2to1:
        # On 2:1 split atlases, right half (uv.x >= 0.50) contains ALL fins including seated caudal roots!
        is_caudal |= (uv[:, 0] >= 0.50) & (~is_other_fin) & (ux < 0.32)
        is_fin |= (uv[:, 0] >= 0.50)
    is_body = ~is_fin & ~is_caudal

    n_bins = 40
    glb_top = np.full(n_bins, -1e9); glb_bot = np.full(n_bins, 1e9)
    body_top = np.full(n_bins, -1e9); body_bot = np.full(n_bins, 1e9); body_w = np.zeros(n_bins)

    # Exact continuous triangle-edge slicing across bin centers (zero sparse-ring gaps!)
    def slice_edges(edges_ab):
        top = np.full(n_bins, -1e9); bot = np.full(n_bins, 1e9); wid = np.zeros(n_bins)
        if len(edges_ab) == 0:
            return top, bot, wid
        ua = ux[edges_ab[:, 0]]; ub = ux[edges_ab[:, 1]]
        ya = vy[edges_ab[:, 0]]; yb = vy[edges_ab[:, 1]]
        za = np.abs(wz[edges_ab[:, 0]]); zb = np.abs(wz[edges_ab[:, 1]])
        u_lo = np.minimum(ua, ub); u_hi = np.maximum(ua, ub)
        du = ub - ua
        for b in range(n_bins):
            uc = (b + 0.5) / n_bins
            m = (u_lo <= uc) & (u_hi >= uc)
            if m.any():
                t = np.where(np.abs(du[m]) > 1e-8, (uc - ua[m]) / np.where(np.abs(du[m]) > 1e-8, du[m], 1.0), 0.5)
                t = np.clip(t, 0.0, 1.0)
                yc = ya[m] + t * (yb[m] - ya[m])
                zc = za[m] + t * (zb[m] - za[m])
                top[b] = float(yc.max()); bot[b] = float(yc.min()); wid[b] = float(zc.max() * 2.0)
        return top, bot, wid

    if len(tri_idx) > 0:
        all_edges = np.concatenate([tri_idx[:, [0, 1]], tri_idx[:, [1, 2]], tri_idx[:, [2, 0]]], axis=0)
        glb_top, glb_bot, _ = slice_edges(all_edges)
        body_e_mask = is_body[all_edges[:, 0]] & is_body[all_edges[:, 1]]
        body_top, body_bot, body_w = slice_edges(all_edges[body_e_mask])
    else:
        bins = np.clip((ux * n_bins).astype(int), 0, n_bins - 1)
        for b in range(n_bins):
            m = bins == b
            if m.any():
                glb_top[b] = vy[m].max(); glb_bot[b] = vy[m].min()
            mb = m & is_body
            if mb.any():
                body_top[b] = vy[mb].max(); body_bot[b] = vy[mb].min(); body_w[b] = np.abs(wz[mb]).max() * 2.0

    # Head & trunk smoothness check (catches BOTH forehead/snout cave-ins AND mid-trunk zig-zag kinks!)
    dip_h = dip_w = trunk_kink = 0.0
    valid_hb = [b for b in range(26, 39) if body_top[b] > body_bot[b]]
    for i in range(1, len(valid_hb) - 1):
        b0, b1, b2 = valid_hb[i - 1], valid_hb[i], valid_hb[i + 1]
        if b1 < 37:
            eh = 0.5 * ((body_top[b0] - body_bot[b0]) + (body_top[b2] - body_bot[b2]))
            ch = body_top[b1] - body_bot[b1]
            if ch < eh:
                dip_h = max(dip_h, (eh - ch) / max(1e-4, eh))
            ew = 0.5 * (body_w[b0] + body_w[b2])
            if body_w[b1] < ew:
                dip_w = max(dip_w, (ew - body_w[b1]) / max(1e-4, ew))
    # Trunk spine-kink detector (bins 8..34): measures local vertical deviation of top/bottom silhouette from neighbor average
    valid_tb = [b for b in range(8, 35) if body_top[b] > body_bot[b]]
    for i in range(1, len(valid_tb) - 1):
        b0, b1, b2 = valid_tb[i - 1], valid_tb[i], valid_tb[i + 1]
        lh = max(1e-4, body_top[b1] - body_bot[b1])
        dt = abs(body_top[b1] - 0.5 * (body_top[b0] + body_top[b2])) / lh
        db = abs(body_bot[b1] - 0.5 * (body_bot[b0] + body_bot[b2])) / lh
        trunk_kink = max(trunk_kink, dt, db)

    # Caudal junction
    caudal_info = {'axial_gap': 0.0, 'z_offset_ratio': 0.0, 'h_ratio': 1.0}
    if is_body.any() and is_caudal.any():
        ped_x = float(ux[is_body].min())
        pb = is_body & (ux <= ped_x + 0.025)
        ped_y_ctr = 0.5 * (float(vy[pb].min()) + float(vy[pb].max()))
        ped_h = max(1e-4, float(vy[pb].max() - vy[pb].min()))
        c_xmax = float(ux[is_caudal].max())
        # Measure caudal root height right at the peduncle cross-section (ux near ped_x)
        cb = is_caudal & (ux >= ped_x - 0.010) & (ux <= ped_x + 0.015)
        if not cb.any():
            cb = is_caudal & (ux >= c_xmax - 0.018)
        if not cb.any():
            cb = is_caudal
        cr_y_ctr = 0.5 * (float(vy[cb].min()) + float(vy[cb].max()))
        cr_h = max(1e-4, float(vy[cb].max() - vy[cb].min()))
        caudal_info = {
            'axial_gap': round(ped_x - c_xmax, 4),
            'z_offset_ratio': round(abs(cr_y_ctr - ped_y_ctr) / ped_h, 3),
            'h_ratio': round(cr_h / ped_h, 3),
        }

    # 3) Side-view art alignment
    art_info = None
    if art_path and art_path.is_file() and not skip_side_check:
        art_hl, at, ab = extract_art_silhouette(art_path)
        gt = np.where(glb_top > glb_bot, glb_top, 0.0)
        gb = np.where(glb_top > glb_bot, glb_bot, 0.0)
        ov = np.maximum(0.0, np.minimum(gt, at) - np.maximum(gb, ab))
        un = np.maximum(0.0, np.maximum(gt, at) - np.minimum(gb, ab))
        iou_all = float(ov.sum() / max(1e-5, un.sum()))
        iou_tail = float(ov[:10].sum() / max(1e-5, un[:10].sum()))
        head_h_rat = float(np.maximum(0.0, gt[29:39] - gb[29:39]).sum() / max(1e-5, np.maximum(0.0, at[29:39] - ab[29:39]).sum()))
        art_info = {
            'hl_ratio': round((H / L) / max(1e-5, art_hl), 3),
            'iou_all': round(iou_all, 3),
            'iou_tail': round(iou_tail, 3),
            'head_h_ratio': round(head_h_rat, 3),
        }

    # Evaluate gates
    thr = SKIN_THRESHOLDS.get(skin_class, SKIN_THRESHOLDS['medium_scale'])
    checks = {
        'single_draw_call': (len(meshes) == 1 and prim_cnt == 1 and len(mats) == 1),
        'has_tangent': has_tan,
        'safe_mat_name': ('eye' not in mname.lower() and 'fin' not in mname.lower()),
        'normal_not_orm': (nrm_sha != orm_sha and 120 <= r_med <= 136 and 120 <= g_med <= 136 and b_med >= 235),
        'body_relief_ok': (b_p90 >= thr['body_p90'] and b_hf >= thr['body_hf']),
        'fin_relief_ok': (not is_2to1) or (f_p90 >= thr['fin_p90'] and f_hf >= thr['fin_hf']),
        'head_smooth_ok': (dip_h <= 0.075 and dip_w <= 0.085 and trunk_kink <= 0.14),
        'caudal_junction_ok': (not is_2to1) or (caudal_info['axial_gap'] <= 0.010 and caudal_info['z_offset_ratio'] <= 0.18 and 0.65 <= caudal_info['h_ratio'] <= 1.45),
    }
    if real_length_cm and check_triangle_budget:
        bchk = check_triangle_budget(tris, real_length_cm, anatomical_group=anatomical_group)
        checks['budget_ok'] = bool(bchk.get('passed', True))
    if art_info:
        checks['side_hl_ok'] = (0.94 <= art_info['hl_ratio'] <= 1.06)
        checks['side_iou_ok'] = (art_info['iou_all'] >= 0.85)
        checks['head_ratio_ok'] = (0.88 <= art_info['head_h_ratio'] <= 1.12)
        checks['tail_iou_ok'] = (art_info['iou_tail'] >= 0.80)

    checks = {k: bool(v) for k, v in checks.items()}
    return {
        'glb': str(glb_path),
        'sha256': glb_sha,
        'tris': tris,
        'mat_name': mname,
        'alpha': amode,
        'normal': {
            'med_rgb': [round(r_med, 1), round(g_med, 1), round(b_med, 1)],
            'span_rg': [r_span, g_span],
            'body_p90': round(b_p90, 4), 'body_hf': round(b_hf, 4),
            'fin_p90': round(f_p90, 4), 'fin_hf': round(f_hf, 4),
        },
        'head_dip': {'h': round(dip_h, 3), 'w': round(dip_w, 3), 'trunk_kink': round(trunk_kink, 3)},
        'caudal': caudal_info,
        'art': art_info,
        'checks': checks,
        'passed': all(checks.values()),
    }


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('glb', type=Path)
    ap.add_argument('--skin-class', default='medium_scale')
    ap.add_argument('--art', type=Path, default=None)
    ap.add_argument('--length-cm', type=float, default=None)
    ap.add_argument('--group', default='standard_lateral')
    ap.add_argument('--skip-side', action='store_true')
    args = ap.parse_args()
    res = verify_glb(args.glb, args.skin_class, args.art, args.length_cm, args.group, skip_side_check=args.skip_side)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res['passed'] else 1)
