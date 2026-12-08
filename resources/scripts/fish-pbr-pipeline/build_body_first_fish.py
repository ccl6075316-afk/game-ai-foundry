#!/usr/bin/env python3
"""General From-Scratch Body-First Volumetric PBR Fish Builder (Blender 5.0.1) — V3.

Combines ALL user-mandated quality standards ("兼收并蓄"):
  1. FULL 24-station body width & thickness profile directly from local 3D .obj model (head, cheek,
     chest, mid-trunk, rear body, and caudal peduncle — never distorted by top.png!).
  2. REAL 3D VOLUMETRIC THICK FINS (closed solid lenticular/airfoil meshes with stitched perimeter
     walls — thick anatomical root & leading spine tapering smoothly to crisp thin trailing edge;
     NEVER paper-thin 0-thickness 2D sheets!).
  3. Pectoral fin 3D sweep length & outward angle inferred from Side + Top, with hydrofoil thickness.
  4. TRUE 3D GEOMETRICALLY SPHERICAL EYEBALLS (equal R in X/Y/Z seated in orbital socket — NEVER
     elongated or squashed when viewed from Top View!).
  5. TRUE 3D SCULPTED ROLLED LIPS + 100% SEPARATED ARTICULATED UPPER/LOWER JAWS + 3-RING HOLLOW
     ORAL CAVITY on EVERY species (with BOTH 'Swim' AND 'JawOpen' animations verified open & closed!).
  6. 真鲷-grade 4D Gray-Clay PBR Relief:
       - STRICTLY ZERO scales anterior to the true posterior operculum edge (head/gill/cheek clean!)
       - BOLD 3D + Normal operculum & pre-operculum crescent sculpting
       - BOLD 3D + Normal rolled upper & lower lips
       - BOLD lateral line groove + border ridges along flank
       - Crisp volumetric fin rays on BOTH sides of every thick 3D fin
       - Pure crisp side-projected body texture (ZERO blurry top.png paste over dorsal scales!)
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Euler, Vector
from mathutils.bvhtree import BVHTree


# ========================== MATH & IMAGE UTILITIES (PURE NUMPY) ==========================

def smoothstep(a, b, x):
    denom = b - a
    denom = np.where(np.abs(denom) < 1e-8, 1e-8, denom)
    t = np.clip((x - a) / denom, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def load_image_rgba(path: Path) -> np.ndarray:
    img = bpy.data.images.load(str(path), check_existing=False)
    w, h = img.size
    arr = np.empty((h, w, 4), dtype=np.float32)
    img.pixels.foreach_get(arr.ravel())
    bpy.data.images.remove(img)
    return arr[::-1].copy()


def gaussian_blur_2d(arr: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0.1:
        return arr.copy()
    r = max(1, int(math.ceil(3.0 * sigma)))
    xs = np.arange(-r, r + 1, dtype=np.float32)
    k = np.exp(-0.5 * (xs / sigma) ** 2)
    k /= k.sum()

    def conv1d(a, axis):
        pad_width = [(0, 0)] * a.ndim
        pad_width[axis] = (r, r)
        ap = np.pad(a, pad_width, mode="edge")
        out = np.zeros_like(a)
        for i, w in enumerate(k):
            sl = [slice(None)] * a.ndim
            sl[axis] = slice(i, i + a.shape[axis])
            out += w * ap[tuple(sl)]
        return out

    return conv1d(conv1d(arr, 0), 1)


def nearest_pad(data: np.ndarray, valid_mask: np.ndarray, iters: int = 24) -> np.ndarray:
    out = data.copy()
    mask = valid_mask.copy()
    for _ in range(iters):
        if mask.all():
            break
        acc = np.zeros_like(out)
        cnt = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sm = np.roll(mask, (dy, dx), axis=(0, 1))
            sd = np.roll(out, (dy, dx), axis=(0, 1))
            if dy == -1:
                sm[-1, :] = False
            elif dy == 1:
                sm[0, :] = False
            if dx == -1:
                sm[:, -1] = False
            elif dx == 1:
                sm[:, 0] = False
            acc += sd * sm[..., None] if out.ndim == 3 else sd * sm
            cnt += sm.astype(np.float32)
        fill = (~mask) & (cnt > 0)
        if not np.any(fill):
            break
        if out.ndim == 3:
            out[fill] = acc[fill] / cnt[fill, None]
        else:
            out[fill] = acc[fill] / cnt[fill]
        mask[fill] = True
    return out


def sample_bilinear(img: np.ndarray, px: np.ndarray, py: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    px = np.clip(px, 0.0, w - 1.001)
    py = np.clip(py, 0.0, h - 1.001)
    x0 = np.floor(px).astype(np.int32)
    y0 = np.floor(py).astype(np.int32)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx = (px - x0)[..., None]
    fy = (py - y0)[..., None]
    c00 = img[y0, x0]
    c10 = img[y0, x1]
    c01 = img[y1, x0]
    c11 = img[y1, x1]
    return (c00 * (1 - fx) + c10 * fx) * (1 - fy) + (c01 * (1 - fx) + c11 * fx) * fy


def rasterize_polygon_mask(h: int, w: int, poly_xy: list[list[float]]) -> np.ndarray:
    """Pure-NumPy even-odd ray-crossing point-in-polygon mask on (h, w) pixel grid."""
    pts = np.asarray(poly_xy, dtype=np.float32)
    if len(pts) < 3:
        return np.zeros((h, w), dtype=bool)
    x0 = max(0, int(math.floor(pts[:, 0].min())) - 1)
    x1 = min(w, int(math.ceil(pts[:, 0].max())) + 2)
    y0 = max(0, int(math.floor(pts[:, 1].min())) - 1)
    y1 = min(h, int(math.ceil(pts[:, 1].max())) + 2)
    if x1 <= x0 or y1 <= y0:
        return np.zeros((h, w), dtype=bool)
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    inside = np.zeros((y1 - y0, x1 - x0), dtype=bool)
    n = len(pts)
    for i in range(n):
        ax, ay = pts[i]
        bx, by = pts[(i + 1) % n]
        cond = ((ay > yy) != (by > yy)) & (xx < (bx - ax) * (yy - ay) / ((by - ay) + 1e-12) + ax)
        inside ^= cond
    out = np.zeros((h, w), dtype=bool)
    out[y0:y1, x0:x1] = inside
    return out


# ========================== COORDINATE HELPER ==========================

class FishContext:
    def __init__(self, donors_dir: Path, preset: str = "medium_scale"):
        self.donors_dir = donors_dir
        self.meta = json.loads((donors_dir / "donors_meta.json").read_text())
        cfg_p = donors_dir.parent / "config.json"
        self.extra_cfg = json.loads(cfg_p.read_text()) if cfg_p.exists() else {}
        self.species = self.meta["species"]
        self.preset = preset
        orig = self.meta["side_origin"]
        self.cx = float(orig["cx"])
        self.cy = float(orig["cy"])
        self.scale = float(orig["scale"])
        self.body_top_pts = np.asarray(self.meta["body_top_pts"], dtype=np.float32)
        self.body_bot_pts = np.asarray(self.meta["body_bot_pts"], dtype=np.float32)
        self.top_hw_pts = np.asarray(self.meta["top_hw_pts"], dtype=np.float32)
        self.bx0 = float(self.meta["body_x_span"][0])
        self.bx1 = float(self.meta["body_x_span"][1])
        self.body_len_px = max(10.0, self.bx1 - self.bx0)
        # TRUE posterior operculum / gill-cover edge (strictly ahead of pectoral fin root -> ZERO scales on gill!)
        eye = self.meta["eye"]
        default_gill = float(eye["cx"]) - max(3.5 * float(eye["r"]), 0.10 * self.body_len_px)
        self.gill_post_px = float(self.meta.get("gill_post_px", default_gill))
        # Exact detected real gill-cover curve from side.png ([[px, py], ...] sorted top->bottom)!
        raw_gc = self.meta.get("gill_curve_pts", [])
        if len(raw_gc) >= 2:
            gc = np.asarray(raw_gc, dtype=np.float32)
            gc_x = (gc[:, 0] - self.cx) / self.scale
            gc_z = (self.cy - gc[:, 1]) / self.scale
            ord_z = np.argsort(gc_z)
            self.gill_z_pts = gc_z[ord_z]
            self.gill_x_pts = gc_x[ord_z]
            self.gill_z_min = float(self.gill_z_pts[0])
            self.gill_z_max = float(self.gill_z_pts[-1])
            self.gill_y_px_pts = gc[:, 1]
            self.gill_x_px_pts = gc[:, 0]
        else:
            self.gill_z_pts = None
            self.gill_x_pts = None
            self.gill_z_min = -0.10
            self.gill_z_max = 0.10
            self.gill_y_px_pts = None
            self.gill_x_px_pts = None

        raw_po = self.meta.get("preoperc_curve_pts", [])
        if len(raw_po) >= 2:
            po = np.asarray(raw_po, dtype=np.float32)
            po_x = (po[:, 0] - self.cx) / self.scale
            po_z = (self.cy - po[:, 1]) / self.scale
            ord_po = np.argsort(po_z)
            self.preoperc_z_pts = po_z[ord_po]
            self.preoperc_x_pts = po_x[ord_po]
            self.preoperc_z_min = float(self.preoperc_z_pts[0])
            self.preoperc_z_max = float(self.preoperc_z_pts[-1])
        else:
            self.preoperc_z_pts = None
            self.preoperc_x_pts = None
            self.preoperc_z_min = -0.05
            self.preoperc_z_max = 0.05

        # Optional per-species painted lip-band polygons (`upper_outer/upper_inner`, `lower_inner/lower_outer` in side.png px!)
        lip_bands = self.extra_cfg.get("lip_bands") or self.meta.get("lip_bands")
        self.lip_band_mask_2d = None
        self.lip_dome_2d = None
        if lip_bands and "upper_outer" in lip_bands and "upper_inner" in lip_bands:
            sr_im = load_image_rgba(donors_dir / "side_ref.png")
            sh_l, sw_l = sr_im.shape[:2]
            up_poly = list(lip_bands["upper_outer"]) + list(lip_bands["upper_inner"])[::-1]
            m_up = rasterize_polygon_mask(sh_l, sw_l, up_poly)
            m_lo = np.zeros_like(m_up)
            if "lower_inner" in lip_bands and "lower_outer" in lip_bands:
                lo_poly = list(lip_bands["lower_inner"]) + list(lip_bands["lower_outer"])[::-1]
                m_lo = rasterize_polygon_mask(sh_l, sw_l, lo_poly)
            self.lip_band_mask_2d = gaussian_blur_2d((m_up | m_lo).astype(np.float32), 1.05)

            def _convex_lip_dome(mask_b: np.ndarray) -> np.ndarray:
                if not np.any(mask_b):
                    return np.zeros((sh_l, sw_l), dtype=np.float32)
                ys_m, xs_m = np.where(mask_b)
                y0, y1 = max(0, int(ys_m.min()) - 4), min(sh_l, int(ys_m.max()) + 5)
                x0, x1 = max(0, int(xs_m.min()) - 4), min(sw_l, int(xs_m.max()) + 5)
                sub = mask_b[y0:y1, x0:x1]
                hh, ww = sub.shape
                dist = np.where(sub, 999.0, 0.0).astype(np.float32)
                for r in range(1, hh):
                    dist[r, :] = np.minimum(dist[r, :], dist[r - 1, :] + 1.0)
                for r in range(hh - 2, -1, -1):
                    dist[r, :] = np.minimum(dist[r, :], dist[r + 1, :] + 1.0)
                for c in range(1, ww):
                    dist[:, c] = np.minimum(dist[:, c], dist[:, c - 1] + 1.0)
                for c in range(ww - 2, -1, -1):
                    dist[:, c] = np.minimum(dist[:, c], dist[:, c + 1] + 1.0)
                # Diagonal chamfer refinement for smooth rounded cylindrical lip pillow
                for r in range(1, hh):
                    dist[r, 1:] = np.minimum(dist[r, 1:], dist[r - 1, :-1] + 1.414)
                    dist[r, :-1] = np.minimum(dist[r, :-1], dist[r - 1, 1:] + 1.414)
                for r in range(hh - 2, -1, -1):
                    dist[r, 1:] = np.minimum(dist[r, 1:], dist[r + 1, :-1] + 1.414)
                    dist[r, :-1] = np.minimum(dist[r, :-1], dist[r + 1, 1:] + 1.414)
                d_peak = max(3.5, float(np.percentile(dist[sub], 92)))
                t_arch = np.clip(dist / d_peak, 0.0, 1.0)
                # Steep overhanging convex rise at outer lip margin + plump outward-rounded lip cushion!
                dome_sub = np.where(sub, np.sin(0.5 * math.pi * (t_arch ** 0.58)), 0.0).astype(np.float32)
                dome_sub = gaussian_blur_2d(dome_sub, 0.85)
                out = np.zeros((sh_l, sw_l), dtype=np.float32)
                out[y0:y1, x0:x1] = dome_sub
                return out

            self.lip_dome_2d = np.maximum(_convex_lip_dome(m_up), _convex_lip_dome(m_lo))

        # SOP v4.0 HARD SCRIPT-LEVEL GATE:
        # Refuse to build any bony fish without 2x-grid verified lip_bands (or explicit lipless_beak_override).
        # Physically prevents regressing to old blind uncalibrated `closed_slit` hole-poking!
        _mouth = self.meta.get("mouth", {})
        _lipless_ok = bool(self.extra_cfg.get("lipless_beak_override", False) or _mouth.get("lipless_beak_override", False))
        if not _lipless_ok:
            if not (_mouth.get("mouth_verified") is True and _mouth.get("from_lip_bands") is True and self.lip_dome_2d is not None):
                raise RuntimeError(
                    f"SOP v4.0 HARD GATE [{self.meta.get('species', '?')}]: build_body_first_fish.py refuses unverified/blind mouth! "
                    f"Required: mouth_verified=True, from_lip_bands=True, and valid 4-curve lip_bands (lip_dome_2d != None). "
                    f"Run prepare_body_first_donors.py --prep-grid-only, mark lip_bands on head_lip_gill_grid_2x.png, re-run donors, then build."
                )

    def sample_lip_band(self, px_val: float, py_val: float) -> float:
        src = self.lip_dome_2d if self.lip_dome_2d is not None else self.lip_band_mask_2d
        if src is None:
            return 0.0
        h, w = src.shape
        ix = int(np.clip(round(px_val), 0, w - 1))
        iy = int(np.clip(round(py_val), 0, h - 1))
        return float(src[iy, ix])

    def real_gill_x_at_z(self, z_val):
        if self.gill_z_pts is not None:
            return np.interp(z_val, self.gill_z_pts, self.gill_x_pts)
        gx, _, _, _ = self.sample_bounds(self.gill_post_px)
        return np.full_like(z_val, gx, dtype=np.float32) if isinstance(z_val, np.ndarray) else gx

    def real_preoperc_x_at_z(self, z_val):
        if self.preoperc_z_pts is not None:
            return np.interp(z_val, self.preoperc_z_pts, self.preoperc_x_pts)
        return None

    def real_gill_px_at_py(self, py_val: float) -> float:
        if self.gill_y_px_pts is not None:
            return float(np.interp(py_val, self.gill_y_px_pts, self.gill_x_px_pts))
        return self.gill_post_px

    def px_to_xz(self, px: float, py: float) -> tuple[float, float]:
        return (px - self.cx) / self.scale, (self.cy - py) / self.scale

    def xz_to_px(self, x, z):
        return x * self.scale + self.cx, self.cy - z * self.scale

    def sample_bounds(self, px_val: float) -> tuple[float, float, float, float]:
        y_top = float(np.interp(px_val, self.body_top_pts[:, 0], self.body_top_pts[:, 1]))
        y_bot = float(np.interp(px_val, self.body_bot_pts[:, 0], self.body_bot_pts[:, 1]))
        hw = float(np.interp(px_val, self.top_hw_pts[:, 0], self.top_hw_pts[:, 1]))
        x, z_top = self.px_to_xz(px_val, y_top)
        _, z_bot = self.px_to_xz(px_val, y_bot)
        return x, z_top, z_bot, hw / self.scale


# ========================== STAGE 1: WATERTIGHT BODY + SCULPTED LIPS + SEPARATED JAWS ==========================

def get_budget_profile(species: str, tier_override: str = "auto") -> tuple[int, int, int, float, str]:
    """Return (n_ang, n_rear, n_head, fin_scale, tier_name) from roster LOD0 budget."""
    tier = tier_override
    if tier == "auto":
        roster_p = Path(__file__).resolve().parent / "expansion-80-roster-20261129.json"
        hard_max = 5000
        if roster_p.exists():
            try:
                roster = json.loads(roster_p.read_text())
                for s in roster.get("species", []):
                    if s.get("species") == species:
                        hard_max = int(s.get("lod0_hard_max_tris", 5000))
                        break
            except Exception:
                pass
        if hard_max <= 5500:
            tier = "schooling"
        elif hard_max <= 8500:
            tier = "predator"
        else:
            tier = "high"
    if tier == "schooling":
        return 28, 13, 9, 0.62, "schooling(<=5k)"
    elif tier == "predator":
        return 36, 17, 12, 0.78, "predator(<=8k)"
    return 48, 26, 18, 1.00, "high(<=12k)"


def build_body_and_mouth(ctx: FishContext, n_ang: int = 40, n_rear: int = 20, n_head: int = 14):
    """Watertight bare body locked to bare_side.png + local .obj full width profile,
    with 3D sculpted rolled lips, 100% separated Upper & Lower Jaw Shells, and 3-ring hollow oral cavity!
    """
    q = n_ang // 4
    n_jaw_seg = n_ang // 2
    n_jaw_pts = n_jaw_seg + 1
    thetas = np.linspace(0.0, 2.0 * math.pi, n_ang, endpoint=False)

    mouth = ctx.meta["mouth"]
    mouth_mode = mouth.get("mode", "closed_slit")
    mcx, mcy = float(mouth["corner_px"][0]), float(mouth["corner_px"][1])
    mtx, mty = float(mouth["tip_px"][0]), float(mouth["tip_px"][1])
    min_mcx_frac = 0.50 if mouth.get("from_lip_bands", False) else 0.76
    mcx = float(np.clip(mcx, ctx.bx0 + min_mcx_frac * ctx.body_len_px, ctx.bx1 - max(18.0, 0.024 * ctx.body_len_px)))

    x_ped, _, _, _ = ctx.sample_bounds(ctx.bx0)
    x_snout, _, _, _ = ctx.sample_bounds(ctx.bx1)
    x_span = max(0.25, x_snout - x_ped)
    x_corner, mouth_z_corner = ctx.px_to_xz(mcx, mcy)

    def body_u(vx_val: float) -> float:
        u_norm = float(np.clip((vx_val - (x_ped - 0.015)) / (x_span + 0.03), 0.0, 1.0))
        u_smooth = 0.85 * u_norm + 0.15 * (u_norm ** 2)
        return 0.018 + 0.468 * u_smooth

    def ring_pair_vv(ai: int):
        if ai < n_ang // 2:
            v_i = 0.58 + 0.36 * (ai / (n_ang / 2.0))
            v_j = 0.58 + 0.36 * ((ai + 1) / (n_ang / 2.0))
        else:
            v_i = 0.58 + 0.36 * ((ai - n_ang) / (n_ang / 2.0))
            v_j = 0.58 + 0.36 * ((ai + 1 - n_ang) / (n_ang / 2.0))
        return v_i, v_j

    verts: list[Vector] = []
    faces: list[tuple[int, int, int]] = []
    part_ids: list[int] = []
    face_uvs: list[list[tuple[float, float]]] = []
    vert_jaw_w: list[float] = []

    def add_vert(vec: Vector, jw: float = 0.0) -> int:
        idx = len(verts)
        verts.append(vec)
        vert_jaw_w.append(float(jw))
        return idx

    # LOCAL-.OBJ-GRADE 2-RING OVERHANGING SPLIT-NORMAL 3D GILL COVER (100%复刻本地标准OBJ灰模鳃盖鼓起效果!):
    #   - Rear Trunk (n_rear=26 rings, si=0..25): pure un-bumped smooth trunk ending at `ring_gill_inner` tucked 1mm inside gill slit
    #   - Gill-Slit Step Wall (si=25 -> si=26): dedicated crisp step wall from `ring_gill_inner` outward to `ring_gill_outer`
    #     with split sharp-edge normals (ZERO normal bleed onto trunk -> body 100% flat, ZERO double-ridge groove!)
    #   - Head / Operculum / Cheek (n_head=18 rings, si=26..43): maximum bulge right at `ring_gill_outer` (靠近腮一侧鼓得最多),
    #     tapering smoothly & monotonically across the cheek to 0.0 (flat) at `mcx`!
    gill_px_base = ctx.gill_post_px
    _, zt_g, zb_g, _ = ctx.sample_bounds(gill_px_base)
    z_g_mid = 0.5 * (zt_g + zb_g)
    h_g_half = max(0.03, 0.5 * (zt_g - zb_g))
    g_mid_px = ctx.real_gill_px_at_py(ctx.cy - z_g_mid * ctx.scale)

    # Precompute exact per-angle gill split curve `px_gill_ai`, `fade_z_ai`, and `px_inner / px_outer`!
    px_gill_ai = np.zeros(n_ang, dtype=np.float64)
    fade_z_ai = np.zeros(n_ang, dtype=np.float64)
    _, zt_gm, zb_gm, _ = ctx.sample_bounds(g_mid_px)
    zc_gm = 0.5 * (zt_gm + zb_gm)
    for ai, th in enumerate(thetas):
        ct = math.cos(th)
        st = math.sin(th)
        vz_g = zc_gm + (ct ** 0.92) * max(0.002, zt_gm - zc_gm) if ct >= 0.0 else zc_gm - ((-ct) ** 0.92) * max(0.002, zc_gm - zb_gm)
        gc_px = float(np.clip(ctx.real_gill_px_at_py(ctx.cy - vz_g * ctx.scale), ctx.bx0 + 45.0, mcx - 28.0))
        fz = float(
            smoothstep(ctx.gill_z_min - 0.010, ctx.gill_z_min + 0.005, vz_g)
            * (1.0 - smoothstep(ctx.gill_z_max - 0.015, ctx.gill_z_max - 0.001, vz_g))
            * smoothstep(0.08, 0.28, abs(st))
        )
        fade_z_ai[ai] = fz
        px_gill_ai[ai] = gc_px * fz + g_mid_px * (1.0 - fz)

    px_inner_ai = px_gill_ai + 1.4 * fade_z_ai
    # Overhanging gill-rim crest (`ring_gill_crest`) + 3.5px forward rounded opercular bevel peak (`ring_gill_peak`)!
    px_crest_ai = px_gill_ai - 0.6 * fade_z_ai + 1.3 * (1.0 - fade_z_ai)
    px_peak_ai = px_gill_ai + 3.2 * fade_z_ai + 2.8 * (1.0 - fade_z_ai)

    x0, zt0, zb0, _ = ctx.sample_bounds(ctx.bx0)
    rear_center_idx = add_vert(Vector((x0 - 0.004, 0.0, 0.5 * (zt0 + zb0))), 0.0)

    s_rear_arr = np.linspace(0.0, 1.0, n_rear)
    s_rear_arr = 0.78 * s_rear_arr + 0.22 * (0.5 - 0.5 * np.cos(math.pi * s_rear_arr))
    s_head_sub = np.linspace(0.055, 1.0, n_head - 1)
    s_head_sub = 0.80 * s_head_sub + 0.20 * (0.5 - 0.5 * np.cos(math.pi * s_head_sub))

    ring_indices = []
    ring_uv_x = []  # strictly monotonic X for clean fold-free body_u UVs!

    # Real species vertical cross-section egg asymmetry from local .obj (>0 = narrower dorsal crown, fuller lower cheek & belly!)
    egg_skew = float((ctx.meta.get("obj_stats") or {}).get("egg_skew", 0.0))
    use_obj_cs = bool(ctx.extra_cfg.get("use_obj_cross_section", False))
    obj_cs_raw = (ctx.meta.get("obj_stats") or {}).get("obj_cross_section") if use_obj_cs else None
    if obj_cs_raw and "y_ratio" in obj_cs_raw:
        _cs_s = np.asarray(obj_cs_raw["s_grid"], dtype=np.float64)
        _cs_z = np.asarray(obj_cs_raw["zf_grid"], dtype=np.float64)
        _cs_y = np.asarray(obj_cs_raw["y_ratio"], dtype=np.float64)
    else:
        _cs_s = _cs_z = _cs_y = None
    disable_gill = bool(ctx.extra_cfg.get("disable_gill_step", False))
    clavus_feather = bool(ctx.extra_cfg.get("clavus_rear_feather", False))
    lip_bulge_scale = float(ctx.extra_cfg.get("lip_bulge_scale", 1.0))

    def sample_obj_cs(s_u: float, zf: float) -> float:
        ns, nz = _cs_y.shape
        fs = float(np.clip(s_u, 0.0, 1.0)) * (ns - 1)
        fz = float(np.clip(zf, 0.0, 1.0)) * (nz - 1)
        i0 = min(ns - 2, max(0, int(fs)))
        j0 = min(nz - 2, max(0, int(fz)))
        ds = fs - i0
        dz = fz - j0
        v0 = _cs_y[i0, j0] * (1.0 - dz) + _cs_y[i0, j0 + 1] * dz
        v1 = _cs_y[i0 + 1, j0] * (1.0 - dz) + _cs_y[i0 + 1, j0 + 1] * dz
        return float(v0 * (1.0 - ds) + v1 * ds)

    def eval_ring_vertex(px_v: float, ai: int, si_global: int, is_head_plate: bool, bulge_fac: float):
        ct = math.cos(thetas[ai])
        st = math.sin(thetas[ai])
        x, z_top, z_bot, hw = ctx.sample_bounds(px_v)
        # Smoothly feather peduncle thickness right into caudal fin root blade (ZERO rear step at tail base!)
        if clavus_feather and si_global <= 6:
            t_ped = si_global / 6.0
            hw *= 0.06 + 0.94 * (t_ped ** 0.78)
        elif si_global <= 4:
            t_ped = si_global / 4.0
            hw *= 0.24 + 0.76 * (t_ped ** 0.72)
        zc_nat = 0.5 * (z_top + z_bot)
        t_eq = float(smoothstep(mcx - 0.09 * ctx.body_len_px, mcx, px_v))
        z_eq_target = float(np.clip(mouth_z_corner, z_bot + 0.18 * (z_top - z_bot), z_top - 0.18 * (z_top - z_bot)))
        z_eq = zc_nat * (1.0 - t_eq) + z_eq_target * t_eq
        if ct >= 0.0:
            vz = z_eq + (ct ** 0.92) * max(0.002, z_top - z_eq)
        else:
            vz = z_eq - ((-ct) ** 0.92) * max(0.002, z_eq - z_bot)
        if _cs_y is not None:
            zf = float(np.clip((vz - z_bot) / max(1e-4, z_top - z_bot), 0.0, 1.0))
            s_u = float(np.clip((px_v - ctx.bx0) / max(1.0, ctx.body_len_px), 0.0, 1.0))
            yr = sample_obj_cs(s_u, zf)
            vy = math.copysign(hw * yr, st) if abs(st) > 1e-6 else 0.0
        else:
            # Pure C-infinity lateral width modulated by local .obj egg cross-section (上窄下宽蛋形截面!)
            egg_fac = 1.0 - egg_skew * ct * (0.72 + 0.28 * (1.0 - ct * ct))
            vy = st * hw * egg_fac

        if is_head_plate:
            # Exact local-.obj opercular bulge: crisp overhanging crest -> rounded bevel peak -> smooth taper across cheek to 0.0!
            if not disable_gill:
                fz = float(fade_z_ai[ai])
                step_out = (0.042 * hw + 0.0018) * fz * (abs(st) ** 0.52)
                vy += math.copysign(step_out * bulge_fac, st)

            # Convex 3D lip-band cushion where painted lip band extends behind mcx (matches overhanging gill cover edge!)
            py_v = ctx.cy - vz * ctx.scale
            lb_w = ctx.sample_lip_band(px_v, py_v)
            if lb_w > 0.02 and abs(st) > 0.12 and lip_bulge_scale > 0.0:
                vy += math.copysign((0.0026 + 0.014 * hw) * lb_w * lip_bulge_scale * (abs(st) ** 0.58), st)

        jw = 0.0
        if is_head_plate and px_v >= mcx - 0.045 * ctx.body_len_px and ct < -0.22:
            jw = 0.28 * float(smoothstep(mcx - 0.045 * ctx.body_len_px, mcx, px_v)) * float(smoothstep(-0.22, -0.82, ct))
        return Vector((x, vy, vz)), jw

    # 1a) Build Rear Trunk rings (si = 0 .. n_rear - 1, ending at `ring_gill_inner`)
    for si, sr in enumerate(s_rear_arr):
        ring = []
        uv_xs = []
        for ai in range(n_ang):
            px_v = float(ctx.bx0 + sr * (px_inner_ai[ai] - ctx.bx0))
            vec, jw = eval_ring_vertex(px_v, ai, si, False, 0.0)
            ring.append(add_vert(vec, jw))
            px_uv = float(ctx.bx0 + sr * ((px_gill_ai[ai] - 1.5) - ctx.bx0))
            uv_xs.append((px_uv - ctx.cx) / ctx.scale)
        ring_indices.append(ring)
        ring_uv_x.append(uv_xs)

    # 1b) Build Opercular Rim Crest (`ring_gill_crest`, 72% step) + Rounded Bevel Peak (`ring_gill_peak`, 100% step) + Cheek taper!
    ring_crest, uv_crest = [], []
    for ai in range(n_ang):
        vec, jw = eval_ring_vertex(float(px_crest_ai[ai]), ai, n_rear, True, 0.72)
        ring_crest.append(add_vert(vec, jw))
        uv_crest.append(((float(px_gill_ai[ai]) + 0.4) - ctx.cx) / ctx.scale)
    ring_indices.append(ring_crest)
    ring_uv_x.append(uv_crest)

    ring_peak, uv_peak = [], []
    for ai in range(n_ang):
        vec, jw = eval_ring_vertex(float(px_peak_ai[ai]), ai, n_rear + 1, True, 1.00)
        ring_peak.append(add_vert(vec, jw))
        uv_peak.append(((float(px_gill_ai[ai]) + 2.8) - ctx.cx) / ctx.scale)
    ring_indices.append(ring_peak)
    ring_uv_x.append(uv_peak)

    for hi, sh in enumerate(s_head_sub):
        ring = []
        uv_xs = []
        decay = float((1.0 - sh) ** 1.18)
        for ai in range(n_ang):
            px_v = float(px_peak_ai[ai] + sh * (mcx - px_peak_ai[ai]))
            vec, jw = eval_ring_vertex(px_v, ai, n_rear + 2 + hi, True, decay)
            ring.append(add_vert(vec, jw))
            px_uv = float((px_gill_ai[ai] + 2.8) + sh * (mcx - (px_gill_ai[ai] + 2.8)))
            uv_xs.append((px_uv - ctx.cx) / ctx.scale)
        ring_indices.append(ring)
        ring_uv_x.append(uv_xs)

    # Record exact sharp-crease edge pairs along `ring_gill_inner` (n_rear - 1) and `ring_gill_crest` (n_rear),
    # leaving `ring_gill_peak` (n_rear + 1) smooth so the 3mm rear opercular bevel catches front-side & rear-oblique light identically to local .obj!
    sharp_edge_pairs: set[tuple[int, int]] = set()
    if not disable_gill:
        r_in = ring_indices[n_rear - 1]
        r_out = ring_indices[n_rear]
        for ai in range(n_ang):
            aj = (ai + 1) % n_ang
            if 0.5 * (fade_z_ai[ai] + fade_z_ai[aj]) > 0.08:
                a1, b1 = r_in[ai], r_in[aj]
                a2, b2 = r_out[ai], r_out[aj]
                sharp_edge_pairs.add((min(a1, b1), max(a1, b1)))
                sharp_edge_pairs.add((min(a2, b2), max(a2, b2)))

    # Rear cap faces (outward -X winding)
    r0 = ring_indices[0]
    u_rc = body_u(verts[rear_center_idx].x)
    for i in range(n_ang):
        j = (i + 1) % n_ang
        v_i, v_j = ring_pair_vv(i)
        faces.append((rear_center_idx, r0[i], r0[j]))
        part_ids.append(3)
        face_uvs.append([(u_rc, 0.5 * (v_i + v_j)), (body_u(ring_uv_x[0][i]), v_i), (body_u(ring_uv_x[0][j]), v_j)])

    # Trunk + Gill-Step + Head quads
    for si in range(len(ring_indices) - 1):
        ra = ring_indices[si]
        rb = ring_indices[si + 1]
        pid = 4 if si >= n_rear - 1 else 3
        for i in range(n_ang):
            j = (i + 1) % n_ang
            v_i, v_j = ring_pair_vv(i)
            ua_i, ua_j = body_u(ring_uv_x[si][i]), body_u(ring_uv_x[si][j])
            ub_i, ub_j = body_u(ring_uv_x[si + 1][i]), body_u(ring_uv_x[si + 1][j])
            faces.append((ra[i], rb[j], ra[j]))
            part_ids.append(pid)
            face_uvs.append([(ua_i, v_i), (ub_j, v_j), (ua_j, v_j)])
            faces.append((ra[i], rb[i], rb[j]))
            part_ids.append(pid)
            face_uvs.append([(ua_i, v_i), (ub_i, v_i), (ub_j, v_j)])

    # 2) SPLIT UPPER & LOWER JAW SHELLS WITH 3D SCULPTED ROLLED LIPS (真鲷-grade lip relief!)
    def upper_m_vv(m: int) -> float:
        return 0.58 + 0.36 * ((m - q) / float(n_jaw_seg))

    def lower_pair_vv(m: int):
        if m < q:
            return 0.76 + 0.18 * (m / float(q)), 0.76 + 0.18 * ((m + 1) / float(q))
        return 0.22 + 0.18 * ((m - q) / float(q)), 0.22 + 0.18 * ((m + 1 - q) / float(q))

    last_ring = ring_indices[-1]
    upper_arcs = [[last_ring[(3 * q + m) % n_ang] for m in range(n_jaw_pts)]]
    lower_arcs = [[last_ring[q + m] for m in range(n_jaw_pts)]]

    gap_ratio = float(mouth.get("gap_max_px", 0)) / ctx.body_len_px
    open_prof = np.asarray(mouth.get("open_profile", []), dtype=np.float32)
    has_open_prof = len(open_prof) >= 2 and mouth_mode in ("open_jaw", "anchovy_jaw", "subterminal_jaw")
    allow_fangs = bool(mouth.get("has_fangs", ctx.meta.get("has_fangs", ctx.species in ("goliath_tigerfish",))))
    is_fanged_open = allow_fangs and (mouth_mode == "open_jaw") and (gap_ratio >= 0.045)
    n_jaw_st = 6 if is_fanged_open else 8

    upper_tip_px = float(mouth.get("upper_tip_px", [ctx.bx1, mty])[0])
    lower_tip_px = float(mouth.get("lower_tip_px", [ctx.bx1, mty])[0])
    upper_tip_px = max(mcx + 10.0, min(ctx.bx1, upper_tip_px))
    lower_tip_px = max(mcx + 10.0, min(ctx.bx1, lower_tip_px))
    upper_tip_py = float(mouth.get("upper_tip_px", [ctx.bx1, mty])[1])
    lower_tip_py = float(mouth.get("lower_tip_px", [ctx.bx1, mty])[1])
    is_billfish = (upper_tip_px - lower_tip_px) > 40.0
    x_lower_tip = (lower_tip_px - ctx.cx) / ctx.scale

    def sample_jaw_bounds(px_st: float, is_upper: bool):
        # CRITICAL C1 HEAD-TO-SNOUT CONTINUITY FIX:
        # ALWAYS take dorsal snout crest (z_top_st), ventral chin keel (z_bot_st), and width (hw_st)
        # directly from ctx.sample_bounds(px_st) so there is ZERO sunken dent ahead of the eye!
        x_st, z_top_st, z_bot_st, hw_st = ctx.sample_bounds(px_st)
        if has_open_prof:
            if is_upper:
                y_u_bot = float(np.interp(px_st, open_prof[:, 0], open_prof[:, 1]))
                _, z_lip = ctx.px_to_xz(px_st, y_u_bot)
                t_o = float(smoothstep(mcx, float(open_prof[0, 0]) + 4.0, px_st))
                z_lip = mouth_z_corner * (1.0 - t_o) + z_lip * t_o
                # For overhanging billfish spears/swords (px_st past lower_tip_px), z_bot_st IS the true underside of the bill!
                z_lip = max(z_lip, z_bot_st)
                if is_fanged_open:
                    y_u_top = float(np.interp(px_st, open_prof[:, 0], open_prof[:, 3]))
                    _, z_crest_o = ctx.px_to_xz(px_st, y_u_top)
                    z_crest = max(z_crest_o, z_lip + 0.0035)
                else:
                    min_thick = 0.00045 if (is_billfish and px_st > lower_tip_px + 6.0) else 0.0014
                    z_crest = max(z_top_st, z_lip + min_thick)
                return x_st, z_lip, z_crest, hw_st
            else:
                y_l_top = float(np.interp(px_st, open_prof[:, 0], open_prof[:, 2]))
                _, z_lip = ctx.px_to_xz(px_st, y_l_top)
                t_o = float(smoothstep(mcx, float(open_prof[0, 0]) + 4.0, px_st))
                z_lip = mouth_z_corner * (1.0 - t_o) + z_lip * t_o
                if is_fanged_open:
                    y_l_bot = float(np.interp(px_st, open_prof[:, 0], open_prof[:, 4]))
                    _, z_keel_o = ctx.px_to_xz(px_st, y_l_bot)
                    z_keel = min(z_keel_o, z_lip - 0.0035)
                else:
                    z_keel = min(z_bot_st, z_lip - 0.0014)
                return x_st, z_lip, z_keel, hw_st
        else:
            # Compact sculpted or curved closed-slit bony fish mouth:
            # Follow exact `slit_curve_pts` (derived from `upper_inner` & `lower_inner` lip lines!) when available!
            slit_pts = mouth.get("slit_curve_pts", [])
            if len(slit_pts) >= 2:
                slit_arr = np.asarray(slit_pts, dtype=np.float64)
                py_mid = float(np.interp(px_st, slit_arr[:, 0], slit_arr[:, 1]))
                if is_upper:
                    py_u = py_mid - 0.35
                    _, z_lip = ctx.px_to_xz(px_st, py_u)
                    return x_st, z_lip, max(z_top_st, z_lip + 0.0012), hw_st
                else:
                    py_l = py_mid + 0.35
                    _, z_lip = ctx.px_to_xz(px_st, py_l)
                    return x_st, z_lip, min(z_bot_st, z_lip - 0.0012), hw_st
            if is_upper:
                t_m = float(np.clip((px_st - mcx) / max(1.0, upper_tip_px - mcx), 0.0, 1.0))
                py_mid = 0.5 * (upper_tip_py + lower_tip_py) if abs(upper_tip_py - lower_tip_py) <= 3.0 else upper_tip_py
                py_u = mcy * (1.0 - t_m) + (py_mid - 0.35 if abs(upper_tip_py - lower_tip_py) <= 3.0 else upper_tip_py) * t_m
                _, z_lip = ctx.px_to_xz(px_st, py_u)
                z_lip_clean = max(z_lip, mouth_z_corner + 0.00012 * t_m) if abs(upper_tip_py - lower_tip_py) <= 3.0 else z_lip
                return x_st, z_lip_clean, max(z_top_st, z_lip_clean + 0.0012), hw_st
            else:
                t_m = float(np.clip((px_st - mcx) / max(1.0, lower_tip_px - mcx), 0.0, 1.0))
                py_mid = 0.5 * (upper_tip_py + lower_tip_py) if abs(upper_tip_py - lower_tip_py) <= 3.0 else lower_tip_py
                py_l = mcy * (1.0 - t_m) + (py_mid + 0.35 if abs(upper_tip_py - lower_tip_py) <= 3.0 else lower_tip_py) * t_m
                _, z_lip = ctx.px_to_xz(px_st, py_l)
                z_lip_clean = min(z_lip, mouth_z_corner - 0.00012 * t_m) if abs(upper_tip_py - lower_tip_py) <= 3.0 else z_lip
                return x_st, z_lip_clean, min(z_bot_st, z_lip_clean - 0.0012), hw_st

    # Build Upper Jaw Shell — C1-continuous with fuller cheek + TRUE 3D CARVED & EXTRUDED LIP BAND (立体裁切唇带, 真鲷标杆同款!)
    u_fracs = [0.18, 0.38, 0.58, 0.76, 0.90, 1.00] if is_fanged_open else [0.14, 0.30, 0.50, 0.70, 0.83, 0.87, 0.94, 1.00]
    _xs13 = np.arange(13, dtype=np.float64)
    _xs_jaw = np.linspace(0.0, 12.0, n_jaw_pts)
    lip_deg_profile = np.interp(_xs_jaw, _xs13, [-90.0, -83.0, -75.5, -71.0, -52.0, -26.0, 0.0, 26.0, 52.0, 71.0, 75.5, 83.0, 90.0]).tolist()
    lat_band_y = np.interp(_xs_jaw, _xs13, [0.00035, 0.00125, 0.00095, -0.00030, 0.0, 0.0, 0.0, 0.0, 0.0, -0.00030, 0.00095, 0.00125, 0.00035]).tolist()
    lat_band_z = np.interp(_xs_jaw, _xs13, [0.0000, 0.00035, 0.00025, -0.00025, 0.0, 0.0, 0.0, 0.0, 0.0, -0.00025, 0.00025, 0.00035, 0.0000]).tolist()

    ulip_profile_xz = [(x_corner, mouth_z_corner)]
    llip_profile_xz = [(x_corner, mouth_z_corner)]
    L_jaw_u = max(0.03, (upper_tip_px - mcx) / ctx.scale)
    L_jaw_l = max(0.03, (lower_tip_px - mcx) / ctx.scale)

    for k, fr in enumerate(u_fracs, start=1):
        px_st = mcx + fr * (upper_tip_px - mcx)
        x_st, z_ulip, z_crest, hw_st = sample_jaw_bounds(px_st, True)
        ulip_profile_xz.append((x_st, z_ulip))
        if is_fanged_open:
            tip_round = 0.86 if k == 5 else (0.62 if k == 6 else 1.0)
            hw_here = max(hw_st * tip_round, 0.014)
        else:
            if k == n_jaw_st:
                z_crest = min(z_crest, z_ulip + 0.00115)
            elif k == n_jaw_st - 1:  # k=7: plump outward-convex front upper lip cushion
                z_crest = min(z_crest, max(z_ulip + 0.0030, 0.48 * z_crest + 0.52 * z_ulip))
            elif k == n_jaw_st - 2:  # k=6: smooth upper lip-line transition
                z_crest = min(z_crest, max(z_ulip + 0.0036, 0.66 * z_crest + 0.34 * z_ulip))
            # Silky continuous U-arc snout width taper (or crisp V-taper for pointed-rostrum / overhanging billfish!)
            is_pointed_snout = bool(ctx.extra_cfg.get("pointed_snout", False)) or is_billfish
            u_tip = max(0.0, (fr - 0.58) / 0.42)
            if is_pointed_snout:
                tip_round = max(0.18 if is_billfish else 0.22, 1.0 - (0.82 if is_billfish else 0.76) * (u_tip ** 1.15))
                hw_floor_u = 0.0013 if is_billfish else 0.0018
            else:
                tip_round = math.sqrt(max(0.30, 1.0 - (u_tip ** 2.15) * 0.62))
                hw_floor_u = 0.0062
            hw_here = max(hw_st * tip_round, hw_floor_u)

        t_focus = 0.0 if (ctx.lip_band_mask_2d is not None) else float(smoothstep(0.0, 0.26, fr))
        band_env = 0.0 if (ctx.lip_band_mask_2d is not None) else (float(smoothstep(0.04, 0.22, fr)) * (1.0 - 0.55 * (fr ** 3)))
        is_pointed_snout = bool(ctx.extra_cfg.get("pointed_snout", False)) or is_billfish
        arc_depth_u = min((0.14 if is_pointed_snout else 0.46) * hw_here, (0.10 if is_billfish else (0.14 if is_pointed_snout else 0.36)) * L_jaw_u)
        arc = []
        for m in range(n_jaw_pts):
            ang_u = (m - q) * (math.pi / float(n_jaw_seg))
            if is_fanged_open:
                ct = math.cos(ang_u)
                st = math.sin(ang_u)
                recede = arc_depth_u * (fr ** 1.35) * (st * st)
                vx = x_st - recede
                vz = z_ulip + (ct ** 0.88) * max(0.0005, z_crest - z_ulip)
                egg_u = 1.0 - egg_skew * ct * (0.72 + 0.28 * (1.0 - ct * ct))
                vy = st * hw_here * egg_u
            else:
                ang = ang_u * (1.0 - t_focus) + math.radians(lip_deg_profile[m]) * t_focus
                ct = math.cos(ang)
                st = math.sin(ang)
                # Pure C-infinity trigonometric elliptical U-arc (sin & sin^2 -> ZERO middle cusp, ZERO left/right corners!)
                recede = arc_depth_u * (fr ** 1.35) * (st * st)
                use_fb = 0.0 if (ctx.lip_band_mask_2d is not None) else 1.0
                front_step_x = use_fb * ((-0.00045 * (ct ** 0.8)) if k == n_jaw_st - 2 else (0.00045 * (ct ** 0.8) if k == n_jaw_st - 1 else 0.0))
                front_step_y = use_fb * ((-0.00025 * (ct ** 0.8)) if k == n_jaw_st - 2 else (0.00075 if k == n_jaw_st - 1 else 0.0))
                vx = x_st - recede + front_step_x
                # Evaluate both lip height AND width at swept-back vx so the 3D mouth rim is a single silky C-infinity arch!
                if recede > 1e-4:
                    _, z_ulip_v, z_crest_v, hw_v = sample_jaw_bounds(float(np.clip(ctx.cx + vx * ctx.scale, mcx, upper_tip_px)), True)
                    if k == n_jaw_st:
                        z_crest_v = min(z_crest_v, z_ulip_v + 0.00115)
                    elif k == n_jaw_st - 1:
                        z_crest_v = min(z_crest_v, max(z_ulip_v + 0.0030, 0.48 * z_crest_v + 0.52 * z_ulip_v))
                    elif k == n_jaw_st - 2:
                        z_crest_v = min(z_crest_v, max(z_ulip_v + 0.0036, 0.66 * z_crest_v + 0.34 * z_ulip_v))
                    hw_use = hw_here * (1.0 - st * st) + max(hw_v * tip_round, 0.0018 if is_pointed_snout else 0.0062) * (st * st)
                else:
                    z_ulip_v, z_crest_v, hw_use = z_ulip, z_crest, hw_here
                vz = z_ulip_v + (ct ** 0.92) * max(0.0002, z_crest_v - z_ulip_v) + lat_band_z[m] * band_env
                egg_u = 1.0 - egg_skew * ct * (0.72 + 0.28 * (1.0 - ct * ct))
                lip_y_out = lat_band_y[m] * band_env + front_step_y
                vy = st * (hw_use * egg_u + lip_y_out)
            if ctx.lip_band_mask_2d is not None and abs(st) > 0.08 and lip_bulge_scale > 0.0:
                lb_w = ctx.sample_lip_band(ctx.cx + vx * ctx.scale, ctx.cy - vz * ctx.scale)
                if lb_w > 0.02:
                    vy += math.copysign((0.0028 + 0.016 * hw_here) * lb_w * lip_bulge_scale * (abs(st) ** 0.55) * (1.0 - 0.18 * (fr ** 4)), st)
            arc.append(add_vert(Vector((vx, vy, vz)), 0.0))
        upper_arcs.append(arc)

    for k in range(len(upper_arcs) - 1):
        ua = upper_arcs[k]
        ub = upper_arcs[k + 1]
        for m in range(n_jaw_seg):
            v_m, v_n = upper_m_vv(m), upper_m_vv(m + 1)
            ua_m, ua_n = body_u(verts[ua[m]].x), body_u(verts[ua[m + 1]].x)
            ub_m, ub_n = body_u(verts[ub[m]].x), body_u(verts[ub[m + 1]].x)
            faces.append((ua[m], ub[m + 1], ua[m + 1]))
            part_ids.append(4)
            face_uvs.append([(ua_m, v_m), (ub_n, v_n), (ua_n, v_n)])
            faces.append((ua[m], ub[m], ub[m + 1]))
            part_ids.append(4)
            face_uvs.append([(ua_m, v_m), (ub_m, v_m), (ub_n, v_n)])

    # Build Lower Jaw Shell — matching smooth TRUE 3D CARVED & EXTRUDED LOWER LIP BAND!
    l_specs = (
        [(0.18, 0.52, 0.58), (0.38, 0.76, 0.80), (0.58, 0.90, 0.93), (0.76, 0.96, 0.98), (0.90, 0.99, 1.00), (1.00, 1.00, 1.00)]
        if is_fanged_open else
        [
            (0.14, 0.46, 0.52), (0.30, 0.72, 0.78), (0.50, 0.88, 0.92), (0.70, 0.95, 0.97),
            (0.83, 0.98, 0.99), (0.87, 0.99, 1.00), (0.94, 1.00, 1.00), (1.00, 1.00, 1.00),
        ]
    )
    for k, (fr, jw_rim, jw_chin) in enumerate(l_specs, start=1):
        px_st = mcx + fr * (lower_tip_px - mcx)
        x_st, z_llip, z_keel, hw_st = sample_jaw_bounds(px_st, False)
        llip_profile_xz.append((x_st, z_llip))
        if is_fanged_open:
            tip_round = 0.86 if k == 5 else (0.62 if k == 6 else 1.0)
            hw_here = max(hw_st * tip_round, 0.013) * 0.95
        else:
            if k == n_jaw_st:
                z_keel = max(z_keel, z_llip - 0.00115)
            elif k == n_jaw_st - 1:
                z_keel = max(z_keel, min(z_llip - 0.0029, 0.48 * z_keel + 0.52 * z_llip))
            elif k == n_jaw_st - 2:
                z_keel = max(z_keel, min(z_llip - 0.0035, 0.66 * z_keel + 0.34 * z_llip))
            tuck = 1.0 - 0.045 * float(smoothstep(0.0, 0.55, fr))
            is_pointed_snout = bool(ctx.extra_cfg.get("pointed_snout", False)) or is_billfish
            u_tip = max(0.0, (fr - 0.58) / 0.42)
            if is_pointed_snout:
                tip_round = max(0.18 if is_billfish else 0.22, 1.0 - (0.80 if is_billfish else 0.76) * (u_tip ** 1.15))
                hw_floor_l = 0.0018
            else:
                tip_round = math.sqrt(max(0.30, 1.0 - (u_tip ** 2.15) * 0.62))
                hw_floor_l = 0.0058
            hw_here = max(hw_st * tip_round * tuck, hw_floor_l)

        t_focus = 0.0 if (ctx.lip_band_mask_2d is not None) else float(smoothstep(0.0, 0.26, fr))
        band_env = 0.0 if (ctx.lip_band_mask_2d is not None) else (float(smoothstep(0.04, 0.22, fr)) * (1.0 - 0.55 * (fr ** 3)))
        is_pointed_snout = bool(ctx.extra_cfg.get("pointed_snout", False)) or is_billfish
        arc_depth_l = min((0.15 if is_pointed_snout else 0.46) * hw_here, (0.14 if is_pointed_snout else 0.36) * L_jaw_l)
        arc = []
        for m in range(n_jaw_pts):
            ang_u = (m - q) * (math.pi / float(n_jaw_seg))
            if is_fanged_open:
                ct = math.cos(ang_u)
                st = -math.sin(ang_u)
                recede = arc_depth_l * (fr ** 1.35) * (st * st)
                vx = x_st - recede
                vz = z_llip - (ct ** 0.88) * max(0.0005, z_llip - z_keel)
                egg_l = 1.0 + egg_skew * ct * (0.72 + 0.28 * (1.0 - ct * ct))
                vy = st * hw_here * egg_l
            else:
                ang = ang_u * (1.0 - t_focus) + math.radians(lip_deg_profile[m]) * t_focus
                ct = math.cos(ang)
                st = -math.sin(ang)
                recede = arc_depth_l * (fr ** 1.35) * (st * st)
                use_fb = 0.0 if (ctx.lip_band_mask_2d is not None) else 1.0
                front_step_x = use_fb * ((-0.00040 * (ct ** 0.8)) if k == n_jaw_st - 2 else (0.00040 * (ct ** 0.8) if k == n_jaw_st - 1 else 0.0))
                front_step_y = use_fb * ((-0.00022 * (ct ** 0.8)) if k == n_jaw_st - 2 else (0.00070 if k == n_jaw_st - 1 else 0.0))
                vx = x_st - recede + front_step_x
                if recede > 1e-4:
                    _, z_llip_v, z_keel_v, hw_v = sample_jaw_bounds(float(np.clip(ctx.cx + vx * ctx.scale, mcx, lower_tip_px)), False)
                    if k == n_jaw_st:
                        z_keel_v = max(z_keel_v, z_llip_v - 0.00115)
                    elif k == n_jaw_st - 1:
                        z_keel_v = max(z_keel_v, min(z_llip_v - 0.0029, 0.48 * z_keel_v + 0.52 * z_llip_v))
                    elif k == n_jaw_st - 2:
                        z_keel_v = max(z_keel_v, min(z_llip_v - 0.0035, 0.66 * z_keel_v + 0.34 * z_llip_v))
                    hw_use = hw_here * (1.0 - st * st) + max(hw_v * tip_round * tuck, 0.0018 if is_pointed_snout else 0.0058) * (st * st)
                else:
                    z_llip_v, z_keel_v, hw_use = z_llip, z_keel, hw_here
                vz = z_llip_v - (ct ** 0.92) * max(0.0002, z_llip_v - z_keel_v) - lat_band_z[m] * band_env
                egg_l = 1.0 + egg_skew * ct * (0.72 + 0.28 * (1.0 - ct * ct))
                lip_y_out = lat_band_y[m] * band_env + front_step_y
                vy = st * (hw_use * egg_l + lip_y_out)
            if ctx.lip_band_mask_2d is not None and abs(st) > 0.08 and lip_bulge_scale > 0.0:
                lb_w = ctx.sample_lip_band(ctx.cx + vx * ctx.scale, ctx.cy - vz * ctx.scale)
                if lb_w > 0.02:
                    vy += math.copysign((0.0028 + 0.016 * hw_here) * lb_w * lip_bulge_scale * (abs(st) ** 0.55) * (1.0 - 0.18 * (fr ** 4)), st)
            jw = jw_rim * (1.0 - ct) + jw_chin * ct
            arc.append(add_vert(Vector((vx, vy, vz)), jw))
        lower_arcs.append(arc)

    for k in range(len(lower_arcs) - 1):
        la = lower_arcs[k]
        lb = lower_arcs[k + 1]
        for m in range(n_jaw_seg):
            v_m, v_n = lower_pair_vv(m)
            la_m, la_n = body_u(verts[la[m]].x), body_u(verts[la[m + 1]].x)
            lb_m, lb_n = body_u(verts[lb[m]].x), body_u(verts[lb[m + 1]].x)
            faces.append((la[m], lb[m + 1], la[m + 1]))
            part_ids.append(4)
            face_uvs.append([(la_m, v_m), (lb_n, v_n), (la_n, v_n)])
            faces.append((la[m], lb[m], lb[m + 1]))
            part_ids.append(4)
            face_uvs.append([(la_m, v_m), (lb_m, v_m), (lb_n, v_n)])

    # 3) TRUE CARVED HOLLOW ORAL CAVITY (100% independent upper palate & lower oral floor — ZERO fused bridge!)
    mouth_loop = []
    mouth_loop.append((upper_arcs[0][0], 0))  # Right mouth corner
    for k in range(1, n_jaw_st):
        mouth_loop.append((upper_arcs[k][0], +1))
    for m in range(n_jaw_pts):
        mouth_loop.append((upper_arcs[n_jaw_st][m], +1))
    for k in range(n_jaw_st - 1, 0, -1):
        mouth_loop.append((upper_arcs[k][n_jaw_seg], +1))
    mouth_loop.append((upper_arcs[0][n_jaw_seg], 0))  # Left mouth corner
    for k in range(1, n_jaw_st):
        mouth_loop.append((lower_arcs[k][0], -1))
    for m in range(n_jaw_pts):
        mouth_loop.append((lower_arcs[n_jaw_st][m], -1))
    for k in range(n_jaw_st - 1, 0, -1):
        mouth_loop.append((lower_arcs[k][n_jaw_seg], -1))

    n_loop = len(mouth_loop)
    mouth_ring0 = [vi for vi, _ in mouth_loop]
    x_throat = x_corner - 0.042
    x_chamber_max = x_corner + 0.005

    oral_rings = []
    # Ring 1: rounded inner lip rim strictly tucked INSIDE upper jaw crest & lower jaw keel
    # (NEVER pokes above upper_arcs[n_jaw_st] z_crest = z_ulip + 0.00025 -> ZERO red snout tip on nile_perch/perch/grouper!)
    r_inner = []
    for vi, tag in mouth_loop:
        p = verts[vi]
        jw_p = vert_jaw_w[vi]
        x_in = p.x - 0.0065
        px_in = float(np.clip(ctx.cx + x_in * ctx.scale, mcx, ctx.bx1))
        t_tip_p = float(smoothstep(x_snout - 0.025, x_snout - 0.002, p.x))
        if tag == +1:
            _, z_ul_in, z_cr_in, _ = sample_jaw_bounds(px_in, True)
            if is_billfish and p.x > x_lower_tip + 0.004:
                # Keep underside of projecting spear/sword flush inside the slim bill envelope (never poking downward!)
                z_in = min(z_cr_in - 0.0003, max(p.z, z_ul_in + 0.0001))
                r_inner.append(add_vert(Vector((p.x - 0.002, p.y * 0.55, z_in)), 0.0))
            else:
                z_safe_hi = min(z_cr_in - 0.0024, p.z - 0.0008 * t_tip_p)
                z_in = min(p.z - 0.0003, z_safe_hi)
                r_inner.append(add_vert(Vector((x_in, p.y * 0.72, z_in)), 0.0))
        elif tag == -1:
            _, z_ll_in, z_kl_in, _ = sample_jaw_bounds(px_in, False)
            z_safe_lo = max(z_kl_in + 0.0024, p.z + 0.0008 * t_tip_p)
            z_in = max(p.z + 0.0003, z_safe_lo)
            r_inner.append(add_vert(Vector((x_in, p.y * 0.72, z_in)), jw_p))
        else:
            r_inner.append(add_vert(Vector((p.x - 0.0055, p.y * 0.72, p.z)), 0.25))
    oral_rings.append(r_inner)

    # Ring 2: deep hollow oral chamber strictly clamped inside outer jaw envelope!
    r_chamber = []
    for vi, tag in mouth_loop:
        p = verts[vi]
        jw_p = vert_jaw_w[vi]
        x_ch = min(p.x - 0.020, x_chamber_max)
        px_ch = float(np.clip(ctx.cx + x_ch * ctx.scale, ctx.bx0, ctx.bx1))
        _, z_top_ch, z_bot_ch, _ = ctx.sample_bounds(px_ch)
        if tag == +1:
            z_ch = min(max(p.z + 0.003, mouth_z_corner + 0.010), z_top_ch - 0.006)
            r_chamber.append(add_vert(Vector((x_ch, p.y * 0.60, z_ch)), 0.0))
        elif tag == -1:
            z_ch = max(min(p.z - 0.003, mouth_z_corner - 0.010), z_bot_ch + 0.006)
            r_chamber.append(add_vert(Vector((x_ch, p.y * 0.60, z_ch)), 0.55 * jw_p))
        else:
            r_chamber.append(add_vert(Vector((x_ch, p.y * 0.56, mouth_z_corner)), 0.15))
    oral_rings.append(r_chamber)

    # Ring 3: dark throat
    r_throat = []
    for vi, tag in mouth_loop:
        p = verts[vi]
        z_th = mouth_z_corner + (0.006 if tag > 0 else (-0.006 if tag < 0 else 0.0))
        r_throat.append(add_vert(Vector((x_throat, p.y * 0.30, z_th)), 0.0))
    oral_rings.append(r_throat)

    def oral_uv(v: Vector):
        u = 0.148 + 0.092 * float(np.clip((v.x - (x_throat - 0.01)) / max(0.05, x_snout - x_throat + 0.01), 0.0, 1.0))
        vv = 0.02 + 0.14 * float(np.clip((v.z - mouth_z_corner + 0.035) / 0.07, 0.0, 1.0))
        return (u, vv)

    prev = mouth_ring0
    for cur in oral_rings:
        for t in range(n_loop):
            tn = (t + 1) % n_loop
            faces.append((prev[t], cur[tn], prev[tn]))
            part_ids.append(5)
            face_uvs.append([oral_uv(verts[prev[t]]), oral_uv(verts[cur[tn]]), oral_uv(verts[prev[tn]])])
            faces.append((prev[t], cur[t], cur[tn]))
            part_ids.append(5)
            face_uvs.append([oral_uv(verts[prev[t]]), oral_uv(verts[cur[t]]), oral_uv(verts[cur[tn]])])
        prev = cur

    throat_center = add_vert(Vector((x_throat - 0.010, 0.0, mouth_z_corner)), 0.0)
    uv_tc = oral_uv(verts[throat_center])
    last_o = oral_rings[-1]
    for t in range(n_loop):
        tn = (t + 1) % n_loop
        faces.append((last_o[t], throat_center, last_o[tn]))
        part_ids.append(5)
        face_uvs.append([oral_uv(verts[last_o[t]]), uv_tc, oral_uv(verts[last_o[tn]])])

    # 4) 3D Conical Predatory Fangs for wide-open toothed predators (e.g. goliath_tigerfish)
    # Upper fangs strictly rigid (jaw_w=0.0), lower fangs 100% bound to jaw_lower (jaw_w=1.0) so they interlock cleanly when biting!
    if is_fanged_open:
        gap_3d = float(mouth["gap_max_px"]) / ctx.scale

        def add_tooth(base_pt: Vector, tip_pt: Vector, r_base: float, jw_val: float):
            n_t = 6
            axis = tip_pt - base_pt
            if axis.length < 1e-4:
                return
            az = axis.normalized()
            ref = Vector((1.0, 0.0, 0.0)) if abs(az.x) < 0.8 else Vector((0.0, 1.0, 0.0))
            ax = az.cross(ref).normalized()
            ay = az.cross(ax).normalized()
            ring_b = []
            for ti in range(n_t):
                ang = 2.0 * math.pi * ti / n_t
                pt = base_pt - az * 0.002 + (ax * math.cos(ang) + ay * math.sin(ang)) * r_base
                ring_b.append(add_vert(pt, jw_val))
            tip_i = add_vert(tip_pt, jw_val)
            uv_ivory = (0.28, 0.08)
            for ti in range(n_t):
                tj = (ti + 1) % n_t
                faces.append((ring_b[ti], ring_b[tj], tip_i))
                part_ids.append(13)
                face_uvs.append([uv_ivory, uv_ivory, uv_ivory])

        for k_st in (1, 2, 3, 4, 5):
            for sgn in (+1.0, -1.0):
                pu = verts[upper_arcs[k_st][n_jaw_seg if sgn > 0 else 0]]
                pl = verts[lower_arcs[k_st][0 if sgn > 0 else n_jaw_seg]]
                tooth_h = gap_3d * (0.18 + 0.16 * (k_st / 5.0))
                r_b = tooth_h * 0.22
                add_tooth(Vector((pu.x, pu.y * 0.84, pu.z + 0.001)),
                          Vector((pu.x - 0.001, pu.y * 0.76, pu.z - tooth_h)), r_b, 0.0)
                add_tooth(Vector((pl.x, pl.y * 0.84, pl.z - 0.001)),
                          Vector((pl.x - 0.001, pl.y * 0.76, pl.z + tooth_h * 0.90)),
                          r_b * 0.92, vert_jaw_w[lower_arcs[k_st][0 if sgn > 0 else n_jaw_seg]])
        for m_idx in (n_jaw_seg // 3, (2 * n_jaw_seg) // 3):
            pu = verts[upper_arcs[n_jaw_st][m_idx]]
            pl = verts[lower_arcs[n_jaw_st][m_idx]]
            tooth_h = gap_3d * 0.30
            add_tooth(Vector((pu.x - 0.001, pu.y * 0.82, pu.z + 0.001)),
                      Vector((pu.x - 0.002, pu.y * 0.76, pu.z - tooth_h)), tooth_h * 0.22, 0.0)
            add_tooth(Vector((pl.x - 0.001, pl.y * 0.82, pl.z - 0.001)),
                      Vector((pl.x - 0.002, pl.y * 0.76, pl.z + tooth_h * 0.88)), tooth_h * 0.20, 1.0)

    d_tri = faces[n_ang]
    n_chk = (verts[d_tri[1]] - verts[d_tri[0]]).cross(verts[d_tri[2]] - verts[d_tri[0]])
    assert n_chk.z > 0.0, f"Trunk dorsal normal inverted! {n_chk}"

    upper_lip_idx = upper_arcs[n_jaw_st][q]
    return verts, faces, part_ids, face_uvs, vert_jaw_w, upper_lip_idx, (x_corner, mouth_z_corner, gill_px_base, ulip_profile_xz, llip_profile_xz, sharp_edge_pairs)


# ========================== STAGE 2: TRUE 3D GEOMETRICALLY SPHERICAL EYEBALLS ==========================

def build_3d_eyes(ctx: FishContext, body_verts, body_faces):
    """Build pair of 48-seg 3D eyeballs whose emergence contour on the sloped cheek is a 100.0% PERFECT CIRCLE in Side View!

    Previously a constant-Y sphere got partially swallowed on its rear/dorsal rim by the sloped thicker cheek,
    making the visible eye look D-shaped / embedded. Seating the socket base onto the exact raycast 48-angle cheek rim
    `y_rim(a)` guarantees `r == r_eye` meets the cheek around ALL 360 deg (100% circular in Side View + zero buried iris!).
    """
    bvh = BVHTree.FromPolygons([tuple(v) for v in body_verts], body_faces, all_triangles=True)
    eye = ctx.meta["eye"]
    eye_cx, eye_cz = ctx.px_to_xz(float(eye["cx"]), float(eye["cy"]))
    r_eye = float(eye["r"]) / ctx.scale

    verts, faces, uvs, normals = [], [], [], []
    n_sec = 48
    angs = np.linspace(0.0, 2.0 * math.pi, n_sec, endpoint=False)

    for side in (1.0, -1.0):
        hit_c, _, _, _ = bvh.ray_cast(Vector((eye_cx, side * 0.5, eye_cz)), Vector((0.0, -side, 0.0)))
        y_ctr_cheek = abs(hit_c.y) if hit_c is not None else 0.035

        rim_y = np.full(n_sec, y_ctr_cheek, dtype=np.float64)
        for ai, a in enumerate(angs):
            rx = eye_cx + r_eye * math.cos(a)
            rz = eye_cz + r_eye * math.sin(a)
            hit, _, _, _ = bvh.ray_cast(Vector((rx, side * 0.5, rz)), Vector((0.0, -side, 0.0)))
            if hit is not None:
                rim_y[ai] = abs(hit.y)
        # Smooth circularly around the 48 rim angles so socket boundary is silky C2-smooth!
        rim_pad = np.r_[rim_y[-4:], rim_y, rim_y[:4]]
        k_sm = np.exp(-0.5 * (np.arange(-4, 5) / 1.8) ** 2); k_sm /= k_sm.sum()
        rim_y = np.convolve(rim_pad, k_sm, mode="valid")
        y0_base = max(y_ctr_cheek, float(rim_y.mean()))
        dome_h = 0.34 * r_eye

        ring_ids = []
        r_fracs = [0.0, 0.24, 0.48, 0.72, 0.90, 1.00, 1.08]
        for r_idx, rf in enumerate(r_fracs):
            if r_idx == 0:
                y_ap = y0_base + dome_h
                idx = len(verts)
                verts.append(Vector((eye_cx, side * y_ap, eye_cz)))
                normals.append((0.0, side, 0.0))
                uvs.append((0.062, 0.112))
                ring_ids.append([idx])
                continue
            r_list = []
            for ai, a in enumerate(angs):
                ca, sa = math.cos(a), math.sin(a)
                x = eye_cx + rf * r_eye * ca
                z = eye_cz + rf * r_eye * sa
                if rf <= 1.0:
                    y_base = y0_base * (1.0 - rf * rf) + float(rim_y[ai]) * (rf * rf)
                    # Guarantee strictly outside cheek everywhere inside rf < 1.0!
                    if rf < 0.999:
                        hit_i, _, _, _ = bvh.ray_cast(Vector((x, side * 0.5, z)), Vector((0.0, -side, 0.0)))
                        if hit_i is not None:
                            y_base = max(y_base, abs(hit_i.y) + 0.00035 * (1.0 - rf))
                    y_mag = y_base + dome_h * math.sqrt(max(0.0, 1.0 - rf * rf))
                else:
                    # Buried socket skirt tucked cleanly inside cheek skin -> 100% watertight socket!
                    y_mag = float(rim_y[ai]) - 0.0012
                y = side * y_mag

                rf_n = min(0.96, rf) * 0.58
                nx = rf_n * ca
                nz = rf_n * sa
                ny = side * math.sqrt(max(0.05, 1.0 - nx * nx - nz * nz))

                idx = len(verts)
                verts.append(Vector((x, y, z)))
                normals.append((nx, ny, nz))

                dx_uv = min(rf, 1.08) * ca
                dz_uv = min(rf, 1.08) * sa
                u_eye = 0.062 + 0.050 * dx_uv
                v_eye = 0.112 + 0.100 * dz_uv
                uvs.append((u_eye, v_eye))
                r_list.append(idx)
            ring_ids.append(r_list)

        for i in range(n_sec):
            k = (i + 1) % n_sec
            tri_list = [[ring_ids[0][0], ring_ids[1][i], ring_ids[1][k]]]
            for ra, rb in zip(ring_ids[1:], ring_ids[2:]):
                tri_list.append([ra[i], rb[i], rb[k]])
                tri_list.append([ra[i], rb[k], ra[k]])
            for tri in tri_list:
                if side > 0:
                    tri = [tri[0], tri[2], tri[1]]
                faces.append(tuple(tri))

    return verts, faces, uvs, normals, (eye_cx, eye_cz, r_eye, r_eye)


def build_3d_barbels(ctx: FishContext):
    """Build watertight tapered 3D tube barbels (part_id=14) traced from local .obj barbel islands.

    Each entry in `config.json["barbels"]` specifies:
      - `pts`: list of [x, y, z] 3D centerline points from root to tip (in normalized fish 3D coords)
      - `r_base`, `r_tip`: radii at root and near-tip (closed conical point at tip + closed root cap!)
      - `jaw_w`: 0.0 (maxillary/rostrum, rigid to body_00) or 1.0 (chin, moves with jaw_lower)
      - `mirror`: bool (default True -> emits both +Y and mirrored -Y barbels)
      - `n_sides`: int (default 5), `n_seg`: int (default 5), `root_embed`: float (default 0.004)
    """
    specs = ctx.extra_cfg.get("barbels", [])
    if not specs:
        return [], [], [], []

    verts: list[Vector] = []
    faces: list[tuple[int, int, int]] = []
    uvs: list[tuple[float, float]] = []
    jaw_ws: list[float] = []

    def resample_polyline(pts_in: list[Vector], n_out: int) -> list[Vector]:
        if len(pts_in) < 2:
            return pts_in
        dists = [0.0]
        for a, b in zip(pts_in[:-1], pts_in[1:]):
            dists.append(dists[-1] + (b - a).length)
        tot = max(1e-6, dists[-1])
        res = []
        for k in range(n_out):
            target = tot * (k / float(max(1, n_out - 1)))
            seg = 0
            while seg < len(dists) - 2 and dists[seg + 1] < target:
                seg += 1
            span = max(1e-6, dists[seg + 1] - dists[seg])
            a_f = (target - dists[seg]) / span
            res.append(pts_in[seg].lerp(pts_in[seg + 1], a_f))
        return res

    def emit_one_tube(pts_raw: list[Vector], r_base: float, r_tip: float, jw_val: float, n_sides: int, n_seg: int, root_embed: float, u_band: float):
        if len(pts_raw) < 2:
            return
        p_ext = list(pts_raw)
        if root_embed > 1e-5:
            t0 = (p_ext[1] - p_ext[0])
            if t0.length > 1e-6:
                p_ext[0] = p_ext[0] - t0.normalized() * root_embed
        pts = resample_polyline(p_ext, n_seg + 1)

        # Parallel-transport right-handed frames (N, B, T) with N x B = T
        tangents = []
        for k in range(len(pts)):
            if k == 0:
                t = pts[1] - pts[0]
            elif k == len(pts) - 1:
                t = pts[-1] - pts[-2]
            else:
                t = pts[k + 1] - pts[k - 1]
            tangents.append(t.normalized() if t.length > 1e-6 else Vector((1.0, 0.0, 0.0)))

        t0 = tangents[0]
        ref = Vector((1.0, 0.0, 0.0)) if abs(t0.x) < 0.85 else Vector((0.0, 0.0, 1.0))
        n_cur = (ref - t0 * ref.dot(t0)).normalized()
        frames = []
        for k, tk in enumerate(tangents):
            if k > 0:
                n_proj = n_cur - tk * n_cur.dot(tk)
                if n_proj.length > 1e-6:
                    n_cur = n_proj.normalized()
            bk = tk.cross(n_cur).normalized()
            frames.append((n_cur.copy(), bk, tk))

        # Rings for stations 0 .. n_seg - 1, then closed conical tip at station n_seg!
        rings = []
        for k in range(n_seg):
            frac = k / float(n_seg)
            r_k = r_base * ((1.0 - frac) ** 0.72) + r_tip * (frac ** 0.72)
            nk, bk, _ = frames[k]
            ring = []
            v_uv = 0.03 + 0.14 * frac
            for si in range(n_sides):
                ang = 2.0 * math.pi * si / float(n_sides)
                pt = pts[k] + (nk * math.cos(ang) + bk * math.sin(ang)) * r_k
                ring.append(len(verts))
                verts.append(pt)
                uvs.append((u_band, v_uv))
                jaw_ws.append(jw_val)
            rings.append(ring)

        # Closed root center cap (outward -T)
        root_idx = len(verts)
        verts.append(pts[0].copy())
        uvs.append((u_band, 0.03))
        jaw_ws.append(jw_val)
        r0 = rings[0]
        for si in range(n_sides):
            sj = (si + 1) % n_sides
            faces.append((root_idx, r0[sj], r0[si]))

        # Side quads (outward +N)
        for ra, rb in zip(rings[:-1], rings[1:]):
            for si in range(n_sides):
                sj = (si + 1) % n_sides
                faces.append((ra[si], ra[sj], rb[sj]))
                faces.append((ra[si], rb[sj], rb[si]))

        # Closed pointed tip cap (outward +N/+T)
        tip_idx = len(verts)
        verts.append(pts[-1].copy())
        uvs.append((u_band, 0.17))
        jaw_ws.append(jw_val)
        rl = rings[-1]
        for si in range(n_sides):
            sj = (si + 1) % n_sides
            faces.append((rl[si], rl[sj], tip_idx))

    for b_idx, bcfg in enumerate(specs):
        pts_plus = [Vector((float(p[0]), float(p[1]), float(p[2]))) for p in bcfg["pts"]]
        r_base = float(bcfg.get("r_base", 0.0045))
        r_tip = float(bcfg.get("r_tip", 0.0012))
        jw_val = float(bcfg.get("jaw_w", 0.0))
        n_sides = int(bcfg.get("n_sides", 5))
        n_seg = int(bcfg.get("n_seg", 5))
        root_embed = float(bcfg.get("root_embed", 0.004))
        u_band = 0.355 + (b_idx % 4) * 0.030
        emit_one_tube(pts_plus, r_base, r_tip, jw_val, n_sides, n_seg, root_embed, u_band)
        if bool(bcfg.get("mirror", True)):
            pts_minus = [Vector((p.x, -p.y, p.z)) for p in pts_plus]
            emit_one_tube(pts_minus, r_base, r_tip, jw_val, n_sides, n_seg, root_embed, u_band)

    return verts, faces, uvs, jaw_ws


# ========================== STAGE 3: REAL 3D VOLUMETRIC THICK FINS (CLOSED SOLID!) ==========================

def build_volumetric_fin(
    ctx: FishContext,
    fin_name: str,
    part_id: int,
    fin_rgba: np.ndarray,
    fin_info: dict,
    nx: int,
    ny: int,
    tile_uv: tuple[float, float, float, float],
    kind: str,
    side: float = 0.0,
):
    """Build a TRUE 100% SOLID CLOSED SILHOUETTE-CONFORMING 3D FIN SLAB (like local .obj / red_seabream / shark!).

    NO rectangular grid + alpha_scissor hollow cuts! The mesh boundary ITSELF traces the exact 2D fin silhouette:
      - Caudal: row-wise [x_left(y) .. x_right(y)] -> handles BOTH forked sickle tails & rounded paddle tails 1:1!
      - Dorsal / Dorsal2 / Adipose / Anal / Pectoral / Pelvic: column-wise [y_top(x) .. y_bot(x)] -> exact contour!
    Full thickness matches red_seabream & local .obj exactly:
      - Anatomical root (embedded in body): 4.4–5.2 mm (caudal root matches peduncle)
      - Mid-blade: 1.8–2.6 mm (sleek solid airfoil, ZERO 20mm puffy pillow!)
      - Outer perimeter rim: 0.8–0.9 mm closed solid stitched bevel walls all around (ZERO split sheets, ZERO alpha holes!)
    """
    x0, y0, x1, y1 = fin_info["bbox"]
    fh, fw = fin_rgba.shape[:2]
    tx0, ty0, tw, th = tile_uv
    alpha = fin_rgba[:, :, 3]
    mask = alpha >= 0.45
    if not np.any(mask):
        mask = alpha > 0.20

    pec_3d = ctx.meta.get("pectoral_3d", {})
    _, _, _, hw_ped = ctx.sample_bounds(ctx.bx0)

    if kind == "pectoral":
        prx, pry = fin_info.get("root_px", [x1 - 4.0, 0.5 * (y0 + y1)])
        ptx, pty = fin_info.get("tip_px", [x0 + 4.0, 0.5 * (y0 + y1)])
        x_root, z_root = ctx.px_to_xz(prx, pry)
        x_tip, z_tip = ctx.px_to_xz(ptx, pty)
        _, zt_r, zb_r, hw_root = ctx.sample_bounds(prx)
        z_mid_r = 0.5 * (zt_r + zb_r)
        z_half_r = max(0.015, 0.5 * (zt_r - zb_r))
        z_rel = float(np.clip((z_root - z_mid_r) / z_half_r, -0.95, 0.95))
        flank_y_root = hw_root * math.sqrt(max(0.18, 1.0 - z_rel * z_rel)) * 0.84
        side_reach = max(0.03, math.hypot(x_root - x_tip, z_root - z_tip))
        span_y_top = float(pec_3d.get("pec_span_y_over_L", 0.10))
        if "pec_span_y_over_L_override" in ctx.extra_cfg:
            span_y_target = float(ctx.extra_cfg["pec_span_y_over_L_override"])
        else:
            span_y_target = float(np.clip(span_y_top, side_reach * 0.52, side_reach * 1.45))
    elif kind == "pelvic":
        prx, pry = fin_info.get("root_px", [0.65 * x1 + 0.35 * x0, y0 + 6.0])
        x_root, z_root = ctx.px_to_xz(prx, pry)
        _, _, _, hw_root = ctx.sample_bounds(prx)

    # 1) Build exact silhouette-conforming (nu+1) x (nv+1) normalized fin-pixel UV grid (U_grid, V_grid in [0..1])
    use_row_grid = (fin_name == "caudal") or (fin_name == "pectoral" and bool(ctx.extra_cfg.get("pectoral_row_grid", False)))
    if use_row_grid:
        nu = max(5, int(round(nx * 0.58))) if fin_name == "caudal" else max(6, nx)
        nv = max(10, int(round(ny * 0.80))) if fin_name == "caudal" else max(8, ny)
        row_valid = np.where(mask.any(axis=1))[0]
        ry0, ry1 = int(row_valid[0]), int(row_valid[-1])
        ys_samp = np.linspace(ry0, ry1, nv + 1)
        xL = np.zeros(nv + 1, dtype=np.float64)
        xR = np.zeros(nv + 1, dtype=np.float64)
        for iy, yf in enumerate(ys_samp):
            yi = int(np.clip(round(yf), 0, fh - 1))
            xs_r = np.where(mask[yi, :])[0]
            if len(xs_r) == 0:
                xs_r = np.where(mask[max(0, yi - 2):min(fh, yi + 3), :].any(axis=0))[0]
            if len(xs_r) >= 2:
                xL[iy], xR[iy] = float(xs_r[0]), float(xs_r[-1])
            elif len(xs_r) == 1:
                xL[iy], xR[iy] = max(0.0, float(xs_r[0]) - 1.0), min(float(fw - 1), float(xs_r[0]) + 1.0)
            else:
                xL[iy], xR[iy] = float(fw) * 0.5, float(fw) * 0.5 + 2.0
        # Ensure minimum 2px horizontal span so lobe tips never collapse
        mid_x = 0.5 * (xL + xR)
        half_x = np.maximum(1.5, 0.5 * (xR - xL))
        xL, xR = np.clip(mid_x - half_x, 0.0, fw - 1.0), np.clip(mid_x + half_x, 0.0, fw - 1.0)
        U_grid = np.zeros((nv + 1, nu + 1), dtype=np.float64)
        V_grid = np.zeros((nv + 1, nu + 1), dtype=np.float64)
        for iy in range(nv + 1):
            t_u = np.linspace(0.0, 1.0, nu + 1)
            U_grid[iy, :] = (xL[iy] + t_u * (xR[iy] - xL[iy])) / max(1.0, float(fw - 1))
            V_grid[iy, :] = ys_samp[iy] / max(1.0, float(fh - 1))
    else:
        # Column-wise exact silhouette for dorsal, dorsal2, adipose, anal, pectoral, pelvic!
        nu = max(12, nx) if fin_name in ("dorsal", "anal") else max(9, nx)
        nv = max(3, ny - 1)
        col_valid = np.where(mask.any(axis=0))[0]
        cx0, cx1 = int(col_valid[0]), int(col_valid[-1])
        xs_samp = np.linspace(cx0, cx1, nu + 1)
        # Snap nearest interior column directly onto the true sharp peak/tip of dorsal, dorsal2, adipose, anal, pelvic
        # so narrow tall peaks (e.g. yellowfin_tuna dorsal2 peak, sharp pelvic tips) are NEVER flat-topped!
        if nu >= 4 and (cx1 - cx0) >= 6:
            peak_x = None
            if fin_name in ("dorsal", "dorsal2", "adipose"):
                ys_all, xs_all = np.where(mask)
                if len(ys_all):
                    top_y = int(ys_all.min())
                    peak_x = float(np.median(xs_all[ys_all <= top_y + 1]))
            elif fin_name in ("anal", "anal2", "pelvic"):
                ys_all, xs_all = np.where(mask)
                if len(ys_all):
                    bot_y = int(ys_all.max())
                    peak_x = float(np.median(xs_all[ys_all >= bot_y - 1]))
            if peak_x is not None and (cx0 + 1.5) < peak_x < (cx1 - 1.5):
                k_near = int(np.argmin(np.abs(xs_samp[1:-1] - peak_x))) + 1
                xs_samp[k_near] = peak_x
                xs_samp = np.sort(xs_samp)
        yT = np.zeros(nu + 1, dtype=np.float64)
        yB = np.zeros(nu + 1, dtype=np.float64)
        for ix, xf in enumerate(xs_samp):
            xi = int(np.clip(round(xf), 0, fw - 1))
            ys_c = np.where(mask[:, xi])[0]
            if len(ys_c) == 0:
                ys_c = np.where(mask[:, max(0, xi - 2):min(fw, xi + 3)].any(axis=1))[0]
            if len(ys_c) >= 2:
                yT[ix], yB[ix] = float(ys_c[0]), float(ys_c[-1])
            elif len(ys_c) == 1:
                yT[ix], yB[ix] = max(0.0, float(ys_c[0]) - 1.0), min(float(fh - 1), float(ys_c[0]) + 1.0)
            else:
                yT[ix], yB[ix] = float(fh) * 0.5, float(fh) * 0.5 + 2.0
        mid_y = 0.5 * (yT + yB)
        half_y = np.maximum(1.5, 0.5 * (yB - yT))
        yT, yB = np.clip(mid_y - half_y, 0.0, fh - 1.0), np.clip(mid_y + half_y, 0.0, fh - 1.0)
        U_grid = np.zeros((nv + 1, nu + 1), dtype=np.float64)
        V_grid = np.zeros((nv + 1, nu + 1), dtype=np.float64)
        for ix in range(nu + 1):
            t_v = np.linspace(0.0, 1.0, nv + 1)
            U_grid[:, ix] = xs_samp[ix] / max(1.0, float(fw - 1))
            V_grid[:, ix] = (yT[ix] + t_v * (yB[ix] - yT[ix])) / max(1.0, float(fh - 1))

    # 2) Evaluate 3D center position, blade normal, and EXACT local-.OBJ proportional multi-point thickness!
    # User spec: match local .obj's multi-point (front/mid/rear x root/mid/tip) fin-to-body width ratio
    # `t_fin_ours(u, v) = (t_fin_obj(u, v) / W_body_max_obj) * W_body_max_ours`!
    W_body_max_ours = float(2.0 * np.max(ctx.top_hw_pts[:, 1]) / max(ctx.scale, 1e-4))
    fin_ratios_all = (ctx.meta.get("obj_stats") or {}).get("fin_thickness_ratios", {}) or {}

    def _get_fin_grid(fn: str) -> tuple[np.ndarray | None, float]:
        if fn in fin_ratios_all:
            return np.asarray(fin_ratios_all[fn], dtype=np.float64), 1.0
        if fn in ("dorsal2", "adipose") and "dorsal" in fin_ratios_all:
            return np.asarray(fin_ratios_all["dorsal"], dtype=np.float64), 0.85
        if fn == "pelvic":
            if "pectoral" in fin_ratios_all:
                return np.asarray(fin_ratios_all["pectoral"], dtype=np.float64), 0.82
            if "anal" in fin_ratios_all:
                return np.asarray(fin_ratios_all["anal"], dtype=np.float64), 0.85
        if fn == "pectoral" and "dorsal" in fin_ratios_all:
            return np.asarray(fin_ratios_all["dorsal"], dtype=np.float64), 0.90
        return None, 1.0

    ratio_grid, ratio_scale = _get_fin_grid(fin_name)

    def sample_obj_ht(t_span_tip: float, t_long: float, fallback_ht: float) -> float:
        """Bilinearly sample 3x3 (root/mid/tip x col0/col1/col2) local-.OBJ ratio grid -> half-thickness ht."""
        if ratio_grid is None or ratio_grid.shape != (3, 3):
            return fallback_ht
        rs = float(np.clip(t_span_tip, 0.0, 1.0)) * 2.0
        cs = float(np.clip(t_long, 0.0, 1.0)) * 2.0
        r0 = min(1, int(math.floor(rs)))
        c0 = min(1, int(math.floor(cs)))
        fr = rs - r0
        fc = cs - c0
        val = (
            ratio_grid[r0, c0] * (1.0 - fr) * (1.0 - fc)
            + ratio_grid[r0, c0 + 1] * (1.0 - fr) * fc
            + ratio_grid[r0 + 1, c0] * fr * (1.0 - fc)
            + ratio_grid[r0 + 1, c0 + 1] * fr * fc
        )
        return float(0.5 * val * ratio_scale * W_body_max_ours)

    # Pure-NumPy interior alpha-cutout proximity check:
    # Only pinch thickness at interior concave transparent valleys (e.g. sickle notches / serrated dorsal valleys)
    # so alpha_scissor NEVER reveals a hollow split gap while solid blades keep 100% OBJ-matched thickness!
    def near_interior_cutout(u_n: float, v_n: float) -> float:
        """Return 0.0 inside deep opaque fin interior, 1.0 right on/in an interior transparent cutout pixel."""
        ix_p = int(np.clip(round(u_n * (fw - 1)), 0, fw - 1))
        iy_p = int(np.clip(round(v_n * (fh - 1)), 0, fh - 1))
        r_chk = 3
        y_a, y_b = max(0, iy_p - r_chk), min(fh, iy_p + r_chk + 1)
        x_a, x_b = max(0, ix_p - r_chk), min(fw, ix_p + r_chk + 1)
        patch = mask[y_a:y_b, x_a:x_b]
        frac_opaq = float(np.mean(patch)) if patch.size else 1.0
        if not mask[iy_p, ix_p]:
            return 1.0
        return float(np.clip((0.88 - frac_opaq) / 0.50, 0.0, 1.0))

    def eval_node(ix: int, iy: int) -> tuple[Vector, Vector, float, tuple[float, float]]:
        u = float(U_grid[iy, ix])
        v = float(V_grid[iy, ix])
        px = x0 + u * (x1 - x0)
        py = y0 + v * (y1 - y0)
        x, z = ctx.px_to_xz(px, py)

        tu = ix / float(nu)  # 0..1 along grid columns
        tv = iy / float(nv)  # 0..1 along grid rows
        is_perim = (ix == 0 or ix == nu or iy == 0 or iy == nv)
        # For smooth-margined solid fins (caudal, pectoral, pelvic), pull perimeter UV slightly inward
        # toward the solid interior (alpha=1.0) so alpha_scissor NEVER clips closed perimeter walls in top view!
        u_uv, v_uv = u, v
        if is_perim and fin_name in ("caudal", "pectoral", "pelvic"):
            ix_in = min(nu, max(0, ix + (1 if ix == 0 else (-1 if ix == nu else 0))))
            iy_in = min(nv, max(0, iy + (1 if iy == 0 else (-1 if iy == nv else 0))))
            u_tgt, v_tgt = float(U_grid[iy_in, ix_in]), float(V_grid[iy_in, ix_in])
            ix_t = int(np.clip(round(u_tgt * (fw - 1)), 0, fw - 1))
            iy_t = int(np.clip(round(v_tgt * (fh - 1)), 0, fh - 1))
            if fin_rgba[iy_t, ix_t, 3] >= 0.85:
                du_s, dv_s = (u_tgt - u) * (fw - 1), (v_tgt - v) * (fh - 1)
                dist_px = max(1e-4, math.hypot(du_s, dv_s))
                # Pull 3.0px inward along grid interior direction (capped to 45% of one cell)
                step_f = min(0.45, 3.0 / dist_px)
                u_uv = float(np.clip(u + (u_tgt - u) * step_f, 0.0, 1.0))
                v_uv = float(np.clip(v + (v_tgt - v) * step_f, 0.0, 1.0))
                ix_c = int(np.clip(round(u_uv * (fw - 1)), 0, fw - 1))
                iy_c = int(np.clip(round(v_uv * (fh - 1)), 0, fh - 1))
                if fin_rgba[iy_c, ix_c, 3] < 0.85:
                    u_uv = 0.55 * u_uv + 0.45 * u_tgt
                    v_uv = 0.55 * v_uv + 0.45 * v_tgt

        uv_u = tx0 + (0.02 + 0.96 * u_uv) * tw
        uv_v = ty0 + (0.02 + 0.96 * (1.0 - v_uv)) * th
        cut_w = 0.0 if is_perim else near_interior_cutout(u, v)

        if kind == "median":
            if fin_name == "caudal":
                # Plunge ONLY the submerged peduncle center root slightly forward (keep exposed upper/lower leading edges 1:1 locked!)
                _, z_pt_x, z_pb_x, _ = ctx.sample_bounds(ctx.bx0)
                in_ped_z = float(smoothstep(z_pb_x - 0.010, z_pb_x + 0.008, z)) * (1.0 - float(smoothstep(z_pt_x - 0.008, z_pt_x + 0.010, z)))
                x += 0.008 * float(smoothstep(0.75, 1.0, u)) * in_ped_z
                t_tip = float(np.clip(1.0 - tu, 0.0, 1.0))  # tu=1 is peduncle root, tu=0 is fork/lobe tip
                ht_root_fb = float(np.clip(hw_ped * 0.62, 0.0032, 0.0068))
                ht_fb = 0.0006 + (ht_root_fb - 0.0006) * ((1.0 - t_tip) ** 1.85)
                # Col 0=bottom lobe (tv=1), Col 1=center fork (tv=0.5), Col 2=top lobe (tv=0)
                ht_obj = sample_obj_ht(t_tip, 1.0 - tv, ht_fb)
                # True hydrofoil caudal profile: sturdy anterior root, slimmed mid-blade,
                # decisive rearward knife taper (`t_tip -> 1`) AND inward top/bottom lobe margin pinch (`tv -> 0, 1`)!
                rear_taper = 1.0 - 0.78 * (t_tip ** 1.30)
                rim_y = 0.24 + 0.76 * (math.sin(tv * math.pi) ** 0.60)
                ht = ht_obj * 0.76 * rear_taper * rim_y
                if t_tip < 0.28:
                    root_blend = (1.0 - t_tip / 0.28) ** 1.35
                    ht = max(ht, hw_ped * 0.56 * root_blend * (0.32 + 0.68 * (math.sin(tv * math.pi) ** 0.55)))
                if cut_w > 0.0:
                    ht = ht * (1.0 - cut_w) + min(ht, 0.00045) * cut_w
                # Hard razor ceiling right on the rear trailing edge & outer lobe tips
                if t_tip > 0.85:
                    ht = min(ht, 0.00048)
                if t_tip >= 0.99 or tv <= 0.01 or tv >= 0.99:
                    ht = min(ht, 0.00030)
                ht = float(np.clip(ht, 0.00024, 0.0078))
            elif fin_name in ("dorsal", "adipose", "dorsal2"):
                # Plunge ONLY genuine back-root vertices (strictly near body_top contour, never free-hanging tips!)
                _, z_bt_x, _, _ = ctx.sample_bounds(float(np.clip(px, ctx.bx0, ctx.bx1)))
                near_back = 1.0 - float(smoothstep(0.006, 0.020, abs(z - z_bt_x)))
                z -= 0.0045 * float(smoothstep(0.55, 1.0, tv)) * near_back
                t_tip = float(np.clip(1.0 - tv, 0.0, 1.0))  # tv=1 is back root, tv=0 is dorsal tip
                ht_fb = 0.0005 + (0.0036 - 0.0005) * ((1.0 - t_tip) ** 1.5)
                # Col 0=rear (tu=0), Col 1=mid (tu=0.5), Col 2=front (tu=1)
                ht = sample_obj_ht(t_tip, tu, ht_fb)
                # True hydrofoil taper to razor knife-edge along free dorsal crest & outer margins (matches local .obj!)
                if t_tip > 0.72:
                    ht *= 1.0 - 0.68 * ((t_tip - 0.72) / 0.28)
                if tv == 0.0:
                    ht = min(ht, 0.00026)
                if (tu == 0.0 or tu == 1.0) and t_tip > 0.15:
                    ht = min(ht, 0.00032)
                if cut_w > 0.0:
                    ht = ht * (1.0 - cut_w) + min(ht, 0.00030) * cut_w
                ht = float(np.clip(ht, 0.00018, 0.0095))
            else:  # anal
                # Plunge ONLY genuine belly-root vertices (strictly near body_bot contour -> NEVER yanks sickle tips like goliath_tigerfish!)
                _, _, z_bb_x, _ = ctx.sample_bounds(float(np.clip(px, ctx.bx0, ctx.bx1)))
                near_belly = 1.0 - float(smoothstep(0.006, 0.020, abs(z - z_bb_x)))
                z += 0.0075 * float(smoothstep(0.55, 1.0, 1.0 - tv)) * near_belly
                t_tip = float(np.clip(tv, 0.0, 1.0))  # tv=0 is belly root, tv=1 is anal tip
                ht_fb = 0.0005 + (0.0034 - 0.0005) * ((1.0 - t_tip) ** 1.5)
                ht = sample_obj_ht(t_tip, tu, ht_fb)
                if t_tip > 0.72:
                    ht *= 1.0 - 0.68 * ((t_tip - 0.72) / 0.28)
                if tv == 1.0:
                    ht = min(ht, 0.00026)
                if (tu == 0.0 or tu == 1.0) and t_tip > 0.15:
                    ht = min(ht, 0.00032)
                if cut_w > 0.0:
                    ht = ht * (1.0 - cut_w) + min(ht, 0.00030) * cut_w
                ht = float(np.clip(ht, 0.00018, 0.0090))
            return Vector((x, 0.0, z)), Vector((0.0, 1.0, 0.0)), ht, (uv_u, uv_v)

        elif kind == "pectoral":
            if bool(ctx.extra_cfg.get("pectoral_seat_on_flank", False)):
                # Full-chord flank-seated pectoral (use with pectoral_row_grid=true for downward sickle pectorals!):
                # iy=0 (tv=0) is the EXACT top root chord; iy=nv (tv=1) is the sharp bottom tip!
                lift_z = float(ctx.extra_cfg.get("pectoral_lift_z_px", 18.0)) / ctx.scale
                z_use = z + lift_z * ((1.0 - min(1.0, tv / 0.38)) ** 1.45)
                # Evaluate hull flank width at the lifted root height (constant along tv -> ZERO S-kink in Front view!)
                _, zt_l, zb_l, hw_l = ctx.sample_bounds(float(np.clip(px, ctx.bx0, ctx.bx1)))
                zc_l = 0.5 * (zt_l + zb_l)
                zh_l = max(0.012, 0.5 * (zt_l - zb_l))
                z_top_row = ctx.px_to_xz(px, float(y0))[1] + lift_z
                zr_top = float(np.clip((z_top_row - zc_l) / zh_l, -0.94, 0.94))
                flank_y_top = hw_l * math.sqrt(max(0.10, 1.0 - zr_top * zr_top))
                t_span = float(np.clip(tv, 0.0, 1.0))
                y_root_here = max(0.003, flank_y_top - 0.0055)
                y_tip_here = max(y_root_here + 0.020, flank_y_top + span_y_target)
                camber = 0.003 * math.sin(t_span * math.pi)
                y_out = y_root_here + (y_tip_here - y_root_here) * (t_span ** 0.88) + camber
                y = side * y_out
                z = z_use
                ray_dx = max(1e-4, x_root - x_tip)
                ray_dz = z_tip - z_root
                n_blade = Vector((1.0, 0.0, 0.0)).cross(Vector((-ray_dx, side * span_y_target, ray_dz)))
                if n_blade.length < 1e-4:
                    n_blade = Vector((0.0, side, 0.0))
                else:
                    n_blade.normalize()
                if n_blade.y * (side if side != 0 else 1.0) < 0:
                    n_blade = -n_blade
                ht_fb = 0.0004 + (0.0034 - 0.0004) * ((1.0 - t_span) ** 1.45)
                ht = sample_obj_ht(t_span, tu, ht_fb)
                if t_span > 0.68:
                    ht *= 1.0 - 0.75 * ((t_span - 0.68) / 0.32)
                if tv == 1.0 or (tu == 0.0 and t_span > 0.12) or (tu == 1.0 and t_span > 0.20):
                    ht = min(ht, 0.00024)
                if cut_w > 0.0:
                    ht = ht * (1.0 - cut_w) + min(ht, 0.00026) * cut_w
                ht = float(np.clip(ht, 0.00018, 0.0080))
                return Vector((x, y, z)), n_blade, ht, (uv_u, uv_v)

            dx = x_root - x
            dz = z - z_root
            t_along = float(np.clip(math.hypot(max(0.0, dx), dz) / side_reach, 0.0, 1.25))
            ray_dx = max(1e-4, x_root - x_tip)
            ray_dz = z_tip - z_root
            ray_len = max(1e-4, math.hypot(ray_dx, ray_dz))
            chord_perp = float(np.clip(((x - x_root) * (-ray_dz) + (z - z_root) * (-ray_dx)) / (ray_len * max(0.04, side_reach * 0.55)), -0.75, 0.75))
            camber = 0.007 * math.sin(min(1.0, t_along) * math.pi)
            roll_y = 0.22 * span_y_target * chord_perp * smoothstep(0.08, 0.45, t_along)
            if dx < 0.0:
                y_out = max(0.004, flank_y_root - (-dx) * 0.45)
            else:
                y_out = max(flank_y_root * 0.80, flank_y_root + (t_along ** 0.90) * span_y_target + camber + roll_y)
            y = side * y_out
            tang_x = Vector((-ray_dx, side * span_y_target, ray_dz)).normalized()
            tang_z = Vector((0.0, side * 0.22 * span_y_target / max(0.04, side_reach), 1.0)).normalized()
            n_blade = tang_x.cross(tang_z)
            if n_blade.length < 1e-4:
                n_blade = Vector((0.0, 1.0, 0.0))
            else:
                n_blade.normalize()
            if n_blade.y * (side if side != 0 else 1.0) < 0:
                n_blade = -n_blade
            ht_fb = (0.0006 + (0.0038 - 0.0006) * ((1.0 - min(1.0, t_along)) ** 1.4)) * (1.0 + 0.22 * max(0.0, chord_perp))
            t_ch = float(np.clip(0.5 + 0.65 * chord_perp, 0.0, 1.0))  # 0=trailing, 1=leading
            ht = sample_obj_ht(min(1.0, t_along), t_ch, ht_fb)
            if t_along > 0.75:
                ht *= 1.0 - 0.65 * min(1.0, (t_along - 0.75) / 0.25)
            if is_perim and t_along > 0.25:
                ht = min(ht, 0.00028)
            if cut_w > 0.0:
                ht = ht * (1.0 - cut_w) + min(ht, 0.00032) * cut_w
            ht = float(np.clip(ht, 0.00018, 0.0085))
            return Vector((x, y, z)), n_blade, ht, (uv_u, uv_v)

        else:  # pelvic
            # Plunge ONLY genuine belly-root vertices into lower hull (never yanks free tips!)
            _, _, z_bb_x, _ = ctx.sample_bounds(float(np.clip(px, ctx.bx0, ctx.bx1)))
            near_belly = 1.0 - float(smoothstep(0.006, 0.020, abs(z - z_bb_x)))
            z += 0.0075 * float(smoothstep(0.55, 1.0, 1.0 - tv)) * near_belly
            dz_down = max(0.0, z_root - z)
            dx_back = max(0.0, x_root - x)
            dist_p = math.hypot(dz_down, dx_back * 0.6)
            y_out = max(0.006, hw_root * 0.22) + dist_p * math.sin(math.radians(22.0))
            y = side * y_out
            n_blade = Vector((0.0, math.cos(math.radians(22.0)), -side * math.sin(math.radians(22.0)))).normalized()
            t_tip = float(np.clip(tv, 0.0, 1.0))
            ht_fb = 0.0005 + (0.0032 - 0.0005) * ((1.0 - t_tip) ** 1.4)
            ht = sample_obj_ht(t_tip, tu, ht_fb)
            if t_tip > 0.72:
                ht *= 1.0 - 0.68 * ((t_tip - 0.72) / 0.28)
            if tv == 1.0:
                ht = min(ht, 0.00024)
            if cut_w > 0.0:
                ht = ht * (1.0 - cut_w) + min(ht, 0.00030) * cut_w
            ht = float(np.clip(ht, 0.00018, 0.0075))
            return Vector((x, y, z)), n_blade, ht, (uv_u, uv_v)

    verts: list[Vector] = []
    uvs: list[tuple[float, float]] = []
    faces: list[tuple[int, int, int]] = []
    v_plus = np.zeros((nv + 1, nu + 1), dtype=np.int32)
    v_minus = np.zeros((nv + 1, nu + 1), dtype=np.int32)
    ctrs = [[None] * (nu + 1) for _ in range(nv + 1)]
    n_mid = Vector((0.0, 1.0, 0.0))

    for iy in range(nv + 1):
        for ix in range(nu + 1):
            ctr, n_dir, ht, uv = eval_node(ix, iy)
            ctrs[iy][ix] = ctr
            if iy == nv // 2 and ix == nu // 2:
                n_mid = n_dir
            ip = len(verts)
            verts.append(ctr + n_dir * ht)
            uvs.append(uv)
            im = len(verts)
            verts.append(ctr - n_dir * ht)
            uvs.append(uv)
            v_plus[iy, ix] = ip
            v_minus[iy, ix] = im

    # Determine outward winding orientation at grid center
    flip_winding = False
    ic_y, ic_x = max(0, nv // 2 - 1), max(0, nu // 2 - 1)
    g_nrm = (ctrs[ic_y][ic_x + 1] - ctrs[ic_y][ic_x]).cross(ctrs[ic_y + 1][ic_x] - ctrs[ic_y][ic_x])
    if g_nrm.dot(n_mid) < 0.0:
        flip_winding = True

    # Build BOTH solid faces (+side and -side) cleanly across the full silhouette-conforming grid!
    for iy in range(nv):
        for ix in range(nu):
            p00, m00 = int(v_plus[iy, ix]), int(v_minus[iy, ix])
            p10, m10 = int(v_plus[iy, ix + 1]), int(v_minus[iy, ix + 1])
            p11, m11 = int(v_plus[iy + 1, ix + 1]), int(v_minus[iy + 1, ix + 1])
            p01, m01 = int(v_plus[iy + 1, ix]), int(v_minus[iy + 1, ix])
            if not flip_winding:
                faces.append((p00, p10, p11))
                faces.append((p00, p11, p01))
                faces.append((m00, m11, m10))
                faces.append((m00, m01, m11))
            else:
                faces.append((p00, p11, p10))
                faces.append((p00, p01, p11))
                faces.append((m00, m10, m11))
                faces.append((m00, m11, m01))

    # Stitch 100% CLOSED SOLID PERIMETER WALLS all the way around the 4 silhouette edges!
    def stitch_wall(pa: int, pb: int, ma: int, mb: int):
        if not flip_winding:
            faces.append((pa, ma, mb))
            faces.append((pa, mb, pb))
        else:
            faces.append((pa, mb, ma))
            faces.append((pa, pb, mb))

    for ix in range(nu):
        # Top boundary edge (iy=0, ix -> ix+1)
        stitch_wall(int(v_plus[0, ix]), int(v_plus[0, ix + 1]), int(v_minus[0, ix]), int(v_minus[0, ix + 1]))
        # Bottom boundary edge (iy=nv, ix+1 -> ix)
        stitch_wall(int(v_plus[nv, ix + 1]), int(v_plus[nv, ix]), int(v_minus[nv, ix + 1]), int(v_minus[nv, ix]))
    for iy in range(nv):
        # Right boundary edge (ix=nu, iy -> iy+1)
        stitch_wall(int(v_plus[iy, nu]), int(v_plus[iy + 1, nu]), int(v_minus[iy, nu]), int(v_minus[iy + 1, nu]))
        # Left boundary edge (ix=0, iy+1 -> iy)
        stitch_wall(int(v_plus[iy + 1, 0]), int(v_plus[iy, 0]), int(v_minus[iy + 1, 0]), int(v_minus[iy, 0]))

    return verts, faces, uvs, [part_id] * len(faces)


# ========================== STAGE 4: CRISP SEAMLESS ALBEDO + 真鲷-GRADE 4D CLAY PBR ==========================

def pack_fin_tiles(fin_names: list[str]) -> dict[str, tuple[float, float, float, float]]:
    slots = {
        "dorsal":   (0.51, 0.64, 0.47, 0.34),
        "caudal":   (0.51, 0.28, 0.23, 0.34),
        "anal":     (0.75, 0.32, 0.23, 0.30),
        "pectoral": (0.75, 0.02, 0.23, 0.28),
        "pelvic":   (0.51, 0.02, 0.23, 0.24),
        "adipose":  (0.84, 0.64, 0.14, 0.14),
        "dorsal2":  (0.76, 0.64, 0.22, 0.34),
        "anal2":    (0.90, 0.32, 0.09, 0.24),
    }
    if "anal2" in fin_names:
        slots["anal"] = (0.75, 0.32, 0.14, 0.30)
    if "dorsal2" in fin_names and "adipose" in fin_names:
        slots["dorsal"] = (0.51, 0.64, 0.20, 0.34)
        slots["dorsal2"] = (0.72, 0.64, 0.14, 0.34)
        slots["adipose"] = (0.87, 0.64, 0.11, 0.20)
    elif "dorsal2" in fin_names:
        slots["dorsal"] = (0.51, 0.64, 0.24, 0.34)
    elif "adipose" in fin_names:
        slots["dorsal"] = (0.51, 0.64, 0.32, 0.34)
    return {fn: slots[fn] for fn in fin_names if fn in slots}


def bake_pbr_atlas(ctx: FishContext, mesh, fin_images: dict, fin_tiles: dict, eye_info, mouth_z: float, gill_px_base: float, ulip_profile_xz=None, llip_profile_xz=None):
    """Bake 2048x1024 pure crisp Albedo + 真鲷-grade 4D Clay Normal & ORM.

    Key fixes from user critique:
      - STRICTLY ZERO scales anterior to true operculum posterior edge gill_px_base!
      - Localized operculum dipole (ZERO ridge above eye, ZERO line between eye and gill) + bold sculpted lip lines!
      - Pure crisp side-projected body texture (ZERO blurry top.png dorsal paste!).
      - For wide-open toothed predators, clean painted 2D teeth out of the jaw gap on body texture
        so ONLY real 3D conical fangs appear!
    """
    W, H = 2048, 1024
    side_img = load_image_rgba(ctx.donors_dir / "clean_finless_side_padded.png")[:, :, :3]
    side_ref = load_image_rgba(ctx.donors_dir / "side_ref.png")[:, :, :3]

    # Clean painted 2D dark/tan mouth interior/teeth inside jaw cleft on side_img so ONLY real 3D carved lips & hollow oral cavity appear!
    mouth = ctx.meta["mouth"]
    prof = np.asarray(mouth.get("open_profile", []), dtype=np.float32)
    if len(prof) >= 2 and mouth.get("mode") in ("open_jaw", "anchovy_jaw", "subterminal_jaw"):
        sh_i, sw_i = side_img.shape[:2]
        yy_i, xx_i = np.mgrid[:sh_i, :sw_i]
        x_o0, x_o1 = int(prof[0, 0]), min(sw_i - 1, int(prof[-1, 0]) + 16)
        yub_i = np.interp(xx_i[0], prof[:, 0], prof[:, 1])
        ylt_i = np.interp(xx_i[0], prof[:, 0], prof[:, 2])
        gap_mask = (xx_i >= x_o0) & (xx_i <= x_o1) & (yy_i >= yub_i[None, :] - 2.5) & (yy_i <= ylt_i[None, :] + 2.5)
        if mouth.get("mode") == "open_jaw":
            # Strip white background / painted front-fang tip pixels right at snout & chin tips so 3D snout skin is 100% pure!
            luma_open = 0.213 * side_img[:, :, 0] + 0.715 * side_img[:, :, 1] + 0.072 * side_img[:, :, 2]
            gap_mask |= (xx_i >= int(ctx.bx1 - 18)) & (luma_open > 0.84)
        side_img = nearest_pad(side_img, ~gap_mask, iters=36)
    elif mouth.get("mode") == "closed_slit":
        sh_i, sw_i = side_img.shape[:2]
        mcx_i, mcy_i = float(mouth["corner_px"][0]), float(mouth["corner_px"][1])
        ut_y = float(mouth.get("upper_tip_px", mouth["tip_px"])[1])
        lt_y = float(mouth.get("lower_tip_px", mouth["tip_px"])[1])
        yy_i, xx_i = np.mgrid[:sh_i, :sw_i]
        t_mx = np.clip((xx_i[0] - mcx_i) / max(1.0, ctx.bx1 - mcx_i), 0.0, 1.0)
        yu_line = mcy_i * (1.0 - t_mx) + ut_y * t_mx
        yl_line = mcy_i * (1.0 - t_mx) + lt_y * t_mx
        luma_s = 0.213 * side_img[:, :, 0] + 0.715 * side_img[:, :, 1] + 0.072 * side_img[:, :, 2]
        # Reference clean snout/cheek skin patch right above/behind mouth corner (eliminates tan mouth smudge on blue_tang!)
        r_y0, r_y1 = max(0, int(mcy_i - 24)), max(1, int(mcy_i - 10))
        r_x0, r_x1 = max(0, int(mcx_i - 22)), max(1, int(mcx_i - 4))
        med_skin = np.median(side_img[r_y0:r_y1, r_x0:r_x1].reshape(-1, 3), axis=0)
        col_diff = np.linalg.norm(side_img - med_skin[None, None, :], axis=2)
        slit_roi = (xx_i >= int(mcx_i - 6)) & (yy_i >= np.minimum(yu_line, yl_line)[None, :] - 10) & (yy_i <= np.maximum(yu_line, yl_line)[None, :] + 14)
        dark_slit = slit_roi & ((luma_s < 0.45) | (col_diff > 0.14))
        if np.any(dark_slit):
            side_img = nearest_pad(side_img, ~dark_slit, iters=36)

    eye = ctx.meta["eye"]
    eye_px, eye_py, eye_r_px = float(eye["cx"]), float(eye["cy"]), float(eye["r"])
    eye_cx, eye_cz, eye_rx, eye_rz = eye_info

    ih, iw = side_img.shape[:2]
    ring_cols = []
    for a in np.linspace(0, 2 * math.pi, 16, endpoint=False):
        rx_s = int(np.clip(eye_px + eye_r_px * 1.45 * math.cos(a), 0, iw - 1))
        ry_s = int(np.clip(eye_py + eye_r_px * 1.45 * math.sin(a), 0, ih - 1))
        ring_cols.append(side_img[ry_s, rx_s])
    clean_eye_rim = np.median(np.asarray(ring_cols, dtype=np.float32), axis=0)

    albedo = np.zeros((H, W, 4), dtype=np.float32)
    pos_map = np.zeros((H, W, 3), dtype=np.float32)
    part_map = np.zeros((H, W), dtype=np.int32)

    uv_layer = mesh.uv_layers.active.data
    part_attr = mesh.attributes["foundry_logical_part_id"].data
    x_snout, _, _, _ = ctx.sample_bounds(ctx.bx1)
    x_ped, _, _, _ = ctx.sample_bounds(ctx.bx0)
    x_gill, _, _, _ = ctx.sample_bounds(gill_px_base)
    _, zt_g, zb_g, _ = ctx.sample_bounds(gill_px_base)
    z_g_mid = 0.5 * (zt_g + zb_g)
    h_g_half = max(0.03, 0.5 * (zt_g - zb_g))

    # Sample clean lip-adjacent skin tone so outer rolled inner-lip bevel matches species lip color (ZERO brown band on blue_tang!)
    mcx_s, mcy_s = float(mouth["corner_px"][0]), float(mouth["corner_px"][1])
    ls_y0, ls_y1 = max(0, int(mcy_s - 22)), max(1, int(mcy_s - 8))
    ls_x0, ls_x1 = max(0, int(mcx_s - 20)), max(1, int(mcx_s - 4))
    lip_skin_tint = np.median(side_img[ls_y0:ls_y1, ls_x0:ls_x1].reshape(-1, 3), axis=0).astype(np.float32)

    for poly in mesh.polygons:
        pid = int(part_attr[poly.index].value)
        if pid not in (3, 4, 5, 13):
            continue
        loops = list(poly.loop_indices)
        tri_uv = np.array([[uv_layer[l].uv.x, 1.0 - uv_layer[l].uv.y] for l in loops], dtype=np.float32)
        tri_xyz = np.array([tuple(mesh.vertices[mesh.loops[l].vertex_index].co) for l in loops], dtype=np.float32)

        xy = tri_uv * np.array([W, H], dtype=np.float32) - 0.5
        lo = np.maximum(0, np.floor(xy.min(axis=0)).astype(np.int32))
        hi = np.minimum([W - 1, H - 1], np.ceil(xy.max(axis=0)).astype(np.int32))
        if hi[0] < lo[0] or hi[1] < lo[1]:
            continue
        yy, xx = np.mgrid[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]
        mat = (xy[1:] - xy[0]).T
        if abs(np.linalg.det(mat)) < 1e-8:
            continue
        inv_mat = np.linalg.inv(mat).T
        bc = (np.stack((xx, yy), axis=-1) - xy[0]) @ inv_mat
        b0 = 1.0 - bc[:, :, 0] - bc[:, :, 1]
        valid = (b0 >= -1e-4) & (bc[:, :, 0] >= -1e-4) & (bc[:, :, 1] >= -1e-4)
        if not np.any(valid):
            continue
        vy, vx = yy[valid], xx[valid]
        weights = np.clip(np.stack((b0[valid], bc[:, :, 0][valid], bc[:, :, 1][valid]), axis=-1), 0.0, 1.0).astype(np.float64)
        p3 = (weights @ tri_xyz.astype(np.float64)).astype(np.float32)

        pos_map[vy, vx] = p3
        part_map[vy, vx] = pid

        if pid == 5:
            # Deep throat -> dark oral crimson -> outer 7mm inner-lip bevel shaded in species' own lip skin color
            # (eliminates any bright red pixel bleed at the upper/lower snout tip when closed or open!)
            t_rim = smoothstep(x_snout - 0.011, x_snout - 0.0015, p3[:, 0])[:, None]
            if mouth.get("mode") == "closed_slit":
                t_mid = smoothstep(x_snout - 0.055, x_snout - 0.014, p3[:, 0])[:, None]
                deep_col = np.array([0.08, 0.035, 0.045], dtype=np.float32) * (1.0 - t_mid) + (lip_skin_tint * 0.42)[None, :] * t_mid
                albedo[vy, vx, :3] = deep_col * (1.0 - t_rim) + (lip_skin_tint * 0.76)[None, :] * t_rim
            else:
                t_in = smoothstep(x_snout - 0.08, x_snout - 0.010, p3[:, 0])[:, None]
                oral_col = np.array([0.09, 0.032, 0.036], dtype=np.float32) * (1.0 - t_in) + np.array([0.28, 0.11, 0.10], dtype=np.float32) * t_in
                base_oral = oral_col * (1.0 - t_rim) + (lip_skin_tint * 0.58)[None, :] * t_rim
                # Underside of overhanging billfish spear/sword past lower_tip_px is outer bill skin, NOT red palate!
                l_tip_px = float(mouth.get("lower_tip_px", [ctx.bx1, 0])[0])
                u_tip_px = float(mouth.get("upper_tip_px", [ctx.bx1, 0])[0])
                if u_tip_px - l_tip_px > 40.0:
                    x_lt = (l_tip_px - ctx.cx) / ctx.scale
                    t_bill = smoothstep(x_lt - 0.006, x_lt + 0.012, p3[:, 0])[:, None]
                    base_oral = base_oral * (1.0 - t_bill) + (lip_skin_tint * 0.62)[None, :] * t_bill
                albedo[vy, vx, :3] = base_oral
            albedo[vy, vx, 3] = 1.0
        elif pid == 13:
            albedo[vy, vx, :3] = np.array([0.92, 0.89, 0.82], dtype=np.float32)
            albedo[vy, vx, 3] = 1.0
        else:
            # SOP Circumferential Dorsal/Ventral Reflection + Exact Flank Mapping (from school/body_colour.py & paint.py):
            # - Lateral flank uses exact s_py so side silhouette & markings match side.png 100.0%!
            # - Dorsal crown (theta -> 0) and ventral belly (theta -> pi) smoothly reflect across the clean interior
            #   dorsal/ventral tissue band instead of clamping to 1 edge pixel -> ZERO top/bottom smeared bands!
            s_px, s_py = ctx.xz_to_px(p3[:, 0], p3[:, 2])
            s_px = np.clip(s_px, ctx.bx0, ctx.bx1 - 1.5)
            yt_local = np.interp(s_px, ctx.body_top_pts[:, 0], ctx.body_top_pts[:, 1])
            yb_local = np.interp(s_px, ctx.body_bot_pts[:, 0], ctx.body_bot_pts[:, 1])
            hw_local = np.maximum(2.5, np.interp(s_px, ctx.top_hw_pts[:, 0], ctx.top_hw_pts[:, 1])) / ctx.scale
            h_local = np.maximum(8.0, yb_local - yt_local)
            z_mid_px = 0.5 * (yt_local + yb_local)
            theta = np.arctan2(np.abs(p3[:, 1]) / hw_local, (z_mid_px - s_py) / (0.5 * h_local))  # 0=top, pi/2=side, pi=belly

            pad_m = np.minimum(4.5, 0.22 * np.maximum(1.0, yb_local - yt_local))
            lo_y = yt_local + pad_m
            hi_y = yb_local - pad_m
            s_py_c = np.clip(s_py, lo_y, hi_y)
            w_top_wrap = 1.0 - smoothstep(0.05 * math.pi, 0.22 * math.pi, theta)
            w_bot_wrap = smoothstep(0.78 * math.pi, 0.95 * math.pi, theta)
            py_top_ref = lo_y + 0.055 * h_local * (1.0 - theta / (0.24 * math.pi))
            py_bot_ref = hi_y - 0.075 * h_local * (1.0 - (math.pi - theta) / (0.24 * math.pi))
            s_py_final = s_py_c * (1.0 - w_top_wrap - w_bot_wrap) + np.clip(py_top_ref, lo_y, hi_y) * w_top_wrap + np.clip(py_bot_ref, lo_y, hi_y) * w_bot_wrap
            col = sample_bilinear(side_img, s_px, s_py_final)

            # Clean orbital bed behind 3D eye (samples at 1.62x radius outside painted 2D eye shadow!)
            ed = np.hypot((p3[:, 0] - eye_cx) / max(eye_rx, 1e-5), (p3[:, 2] - eye_cz) / max(eye_rz, 1e-5))
            in_eye_bed = ed < 1.34
            if np.any(in_eye_bed):
                ang = np.arctan2(p3[in_eye_bed, 2] - eye_cz, p3[in_eye_bed, 0] - eye_cx)
                ring_px = (eye_cx + eye_rx * 1.62 * np.cos(ang)) * ctx.scale + ctx.cx
                ring_py = ctx.cy - (eye_cz + eye_rz * 1.62 * np.sin(ang)) * ctx.scale
                ring_col = sample_bilinear(side_img, ring_px, ring_py)
                fade = (1.0 - smoothstep(0.94, 1.34, ed[in_eye_bed]))[:, None]
                col[in_eye_bed] = col[in_eye_bed] * (1.0 - fade) + ring_col * fade

            albedo[vy, vx, :3] = col
            albedo[vy, vx, 3] = 1.0

    # Ivory tooth tile
    ty_i0, ty_i1 = int(H * (1.0 - 0.14)), int(H * (1.0 - 0.02))
    tx_i0, tx_i1 = int(W * 0.25), int(W * 0.32)
    albedo[ty_i0:ty_i1, tx_i0:tx_i1, :3] = np.array([0.92, 0.89, 0.82], dtype=np.float32)
    albedo[ty_i0:ty_i1, tx_i0:tx_i1, 3] = 1.0
    part_map[ty_i0:ty_i1, tx_i0:tx_i1] = np.where(part_map[ty_i0:ty_i1, tx_i0:tx_i1] == 0, 13, part_map[ty_i0:ty_i1, tx_i0:tx_i1])

    # Dedicated Barbel UV Swatches (u in [0.34, 0.47], v in [0.02, 0.18]) — smooth gradient or banded rings!
    barbel_specs = ctx.extra_cfg.get("barbels", [])
    for b_idx, bcfg in enumerate(barbel_specs[:4]):
        u0_b = 0.340 + b_idx * 0.030
        u1_b = u0_b + 0.030
        bx0_p, bx1_p = int(W * u0_b), int(W * u1_b)
        by0_p, by1_p = int(H * (1.0 - 0.18)), int(H * (1.0 - 0.02))
        c_root = np.asarray(bcfg.get("color_root", lip_skin_tint.tolist()), dtype=np.float32)
        c_tip = np.asarray(bcfg.get("color_tip", np.clip(c_root * 1.12 + 0.06, 0.0, 1.0).tolist()), dtype=np.float32)
        t_v = np.linspace(1.0, 0.0, max(1, by1_p - by0_p), dtype=np.float32)[:, None, None]
        if bool(bcfg.get("banded", False)):
            freq = float(bcfg.get("band_freq", 4.0))
            band_w = (0.5 + 0.5 * np.sin(t_v * freq * 2.0 * math.pi)) > 0.45
            grad_b = np.where(band_w, c_tip[None, None, :], c_root[None, None, :])
        else:
            grad_b = c_root[None, None, :] * (1.0 - t_v) + c_tip[None, None, :] * t_v
        albedo[by0_p:by1_p, bx0_p:bx1_p, :3] = grad_b
        albedo[by0_p:by1_p, bx0_p:bx1_p, 3] = 1.0
        part_map[by0_p:by1_p, bx0_p:bx1_p] = 14

    # Dedicated 2x high-res 1:1 Original-Art Eye Cutout Tile!
    # Preserves 100% of art/side.png's crisp specular catchlight, metallic silver/gold iris, scleral ring, and pupil
    # WITHOUT wiping out catchlights (`pupil_glare`) or blurring cheek skin across the iris!
    ey0, ey1 = int(H * (1.0 - 0.220)), int(H * (1.0 - 0.004))
    ex0, ex1 = int(W * 0.004), int(W * 0.120)
    ey_grid, ex_grid = np.mgrid[ey0:ey1, ex0:ex1]
    u_g = (ex_grid + 0.5) / W
    v_g = 1.0 - (ey_grid + 0.5) / H
    edx = (u_g - 0.062) / 0.050
    edz = (v_g - 0.112) / 0.100
    er = np.hypot(edx, edz)
    eye_valid = er <= 1.14

    src_ex = eye_px + edx * eye_r_px
    src_ey = eye_py - edz * eye_r_px
    eye_col = sample_bilinear(side_ref, src_ex, src_ey)
    # Keep 100% untouched original art eye inside er <= 0.96; only feather the hidden buried socket skirt [0.96..1.14]!
    rim_blend = (0.85 * smoothstep(0.96, 1.14, er))[:, :, None]
    eye_col = eye_col * (1.0 - rim_blend) + clean_eye_rim * rim_blend

    albedo[ey0:ey1, ex0:ex1, :3] = np.where(eye_valid[:, :, None], eye_col, albedo[ey0:ey1, ex0:ex1, :3])
    albedo[ey0:ey1, ex0:ex1, 3] = np.where(eye_valid, 1.0, albedo[ey0:ey1, ex0:ex1, 3])
    part_map[ey0:ey1, ex0:ex1] = np.where(eye_valid, 12, part_map[ey0:ey1, ex0:ex1])

    # Stamp crisp RGBA fin cutouts + synthesize 真鲷-grade radial fin-ray ridges!
    fin_mask = np.zeros((H, W), dtype=bool)
    fin_ray_height = np.zeros((H, W), dtype=np.float32)
    for fname, (tx0, ty0, tw, th) in fin_tiles.items():
        f_rgba = fin_images[fname]
        fh, fw = f_rgba.shape[:2]
        px0 = int(round((tx0 + 0.02 * tw) * W))
        px1 = int(round((tx0 + 0.98 * tw) * W))
        py0 = int(round((1.0 - (ty0 + 0.98 * th)) * H))
        py1 = int(round((1.0 - (ty0 + 0.02 * th)) * H))
        fy_g, fx_g = np.mgrid[py0:py1, px0:px1]
        su = (fx_g - px0 + 0.5) / max(1, px1 - px0) * (fw - 1)
        sv = (fy_g - py0 + 0.5) / max(1, py1 - py0) * (fh - 1)
        sampled = sample_bilinear(f_rgba, su, sv)
        valid_f = sampled[:, :, 3] > 0.35
        # Sleek 0.6-2.5mm solid silhouette-conforming fin slabs (matching red_seabream / arapaima):
        # keep padded_f_rgb for halo-free edges + exact original-art alpha cutout for serrated dorsal spines & concave sickle notches!
        padded_f_rgb = nearest_pad(sampled[:, :, :3], valid_f, iters=18)
        albedo[py0:py1, px0:px1, :3] = padded_f_rgb
        albedo[py0:py1, px0:px1, 3] = sampled[:, :, 3]
        fin_mask[py0:py1, px0:px1] = valid_f
        part_map[py0:py1, px0:px1] = np.where(valid_f, 6, part_map[py0:py1, px0:px1])

        fu_n = (fx_g - px0) / max(1.0, float(px1 - px0))
        fv_n = (fy_g - py0) / max(1.0, float(py1 - py0))
        if fname == "caudal":
            ang_r = np.arctan2(fv_n - 0.50, 0.96 - fu_n)
            dist_r = np.hypot(0.96 - fu_n, fv_n - 0.50)
            ray_wave = np.sin(ang_r * 38.0)
            ray_env = smoothstep(0.05, 0.22, dist_r)
        elif fname in ("dorsal", "adipose", "dorsal2"):
            ray_wave = np.sin((fu_n * 24.0 + fv_n * 6.0) * math.pi)
            ray_env = smoothstep(0.02, 0.18, 1.0 - fv_n)
        elif fname in ("anal", "anal2"):
            ray_wave = np.sin((fu_n * 20.0 - fv_n * 5.0) * math.pi)
            ray_env = smoothstep(0.02, 0.18, fv_n)
        elif fname == "pectoral":
            ang_r = np.arctan2(fv_n - 0.55, 0.95 - fu_n)
            dist_r = np.hypot(0.95 - fu_n, fv_n - 0.55)
            ray_wave = np.sin(ang_r * 28.0)
            ray_env = smoothstep(0.06, 0.22, dist_r)
        else:
            ang_r = np.arctan2(fv_n - 0.08, 0.85 - fu_n)
            dist_r = np.hypot(0.85 - fu_n, fv_n - 0.08)
            ray_wave = np.sin(ang_r * 24.0)
            ray_env = smoothstep(0.06, 0.22, dist_r)

        f_luma = padded_f_rgb[:, :, 0] * 0.213 + padded_f_rgb[:, :, 1] * 0.715 + padded_f_rgb[:, :, 2] * 0.072
        f_hp = f_luma - gaussian_blur_2d(f_luma, 3.0)
        tile_h = (0.072 * ray_wave * ray_env + 0.70 * np.clip(f_hp, -0.18, 0.18)) * valid_f.astype(np.float32)
        fin_ray_height[py0:py1, px0:px1] = tile_h

    albedo[:, :, :3] = nearest_pad(albedo[:, :, :3], part_map > 0, iters=30)
    albedo[:, :W // 2, 3] = 1.0

    # ---- 真鲷-GRADE 4D CLAY NORMAL + ORM (STRICTLY ZERO SCALES ON HEAD / GILL COVER!) ----
    pos_pad = nearest_pad(pos_map, np.isin(part_map, [3, 4, 5]), iters=12)
    X, Y, Z = pos_pad[:, :, 0], pos_pad[:, :, 1], pos_pad[:, :, 2]
    is_skin = np.isin(part_map, [3, 4])
    is_oral = (part_map == 5)
    is_eye = (part_map == 12)
    is_tooth = (part_map == 13)
    is_barbel = (part_map == 14)

    L = albedo[:, :, 0] * 0.213 + albedo[:, :, 1] * 0.715 + albedo[:, :, 2] * 0.072
    L_blur = gaussian_blur_2d(L, 2.4)
    micro = np.clip(L - L_blur, -0.20, 0.20)

    preset_cfg = {
        "coarse_scale": (58.0, 66.0, 0.155, 0.80),
        "medium_scale": (78.0, 88.0, 0.130, 0.68),
        "reef_stripe":  (96.0, 108.0, 0.115, 0.62),
        "scaleless_wet": (130.0, 148.0, 0.040, 0.40),
    }
    su_freq, sv_freq, scale_amp, micro_amp = preset_cfg.get(ctx.preset, preset_cfg["medium_scale"])

    # Exact REAL detected operculum (gill cover) posterior curve from bare_side.png — ZERO fake parabola, ZERO scales on gill!
    gill_x_curve = ctx.real_gill_x_at_z(Z)
    d_gill = X - gill_x_curve
    strictly_behind_gill = 1.0 - smoothstep(-0.016, -0.001, d_gill)

    eye_dist = np.hypot((X - eye_cx) / max(eye_rx, 1e-5), (Z - eye_cz) / max(eye_rz, 1e-5))
    trunk_mask = is_skin.astype(np.float32) * strictly_behind_gill * smoothstep(x_ped - 0.01, x_ped + 0.025, X)

    gy_L, gx_L = np.gradient(L_blur)
    not_stripe = 1.0 - smoothstep(0.016, 0.055, gaussian_blur_2d(np.hypot(gx_L, gy_L), 2.5))

    # Crisp imbricated scales — using TRUE 360-deg circumferential surface arc Z_arc (ZERO top/bottom foreshortening stretch!)
    s_px_all = X * ctx.scale + ctx.cx
    yt_all = np.interp(s_px_all, ctx.body_top_pts[:, 0], ctx.body_top_pts[:, 1])
    yb_all = np.interp(s_px_all, ctx.body_bot_pts[:, 0], ctx.body_bot_pts[:, 1])
    hw_all = np.maximum(2.5, np.interp(s_px_all, ctx.top_hw_pts[:, 0], ctx.top_hw_pts[:, 1])) / ctx.scale
    z_top_all = (ctx.cy - yt_all) / ctx.scale
    z_bot_all = (ctx.cy - yb_all) / ctx.scale
    z_mid_all = 0.5 * (z_top_all + z_bot_all)
    z_half_all = np.maximum(0.015, 0.5 * (z_top_all - z_bot_all))
    theta_all = np.arctan2(np.abs(Y) / hw_all, (Z - z_mid_all) / z_half_all)
    Z_arc = z_mid_all + z_half_all * (1.0 - 2.0 * theta_all / math.pi) * 1.15

    scale_u = X * su_freq + 0.24 * np.sin(Z_arc * 38.0)
    scale_v = Z_arc * sv_freq
    row_shift = 0.5 * (np.floor(scale_u) % 2.0)
    fu = (scale_u - np.floor(scale_u)) - 0.5
    fv = (scale_v + row_shift - np.floor(scale_v + row_shift)) - 0.5
    scale_r2 = fu * fu * 1.20 + fv * fv * 1.25
    scale_dome = np.clip(1.0 - 2.8 * scale_r2, 0.0, 1.0) ** 0.68
    scale_shingle = scale_dome * (0.65 + 0.35 * smoothstep(-0.48, 0.25, -fu))

    flank_relief = (scale_amp * scale_shingle + micro_amp * micro * not_stripe) * trunk_mask

    # True 3D overhanging split-normal gill cover ALREADY produces 100% authentic local-.obj opercular shading -> ZERO normal-map gill groove!
    operc_relief = np.zeros_like(X)

    # Subtle clean orbital socket rim + Convex Outward-Arched Overhanging Lip Cushion (matching overhanging gill cover!)
    orb_rim = is_skin.astype(np.float32) * 0.028 * np.exp(-((eye_dist - 1.12) / 0.14) ** 2)
    if ctx.lip_dome_2d is not None:
        s_py_all = ctx.cy - Z * ctx.scale
        lb_dome = sample_bilinear(ctx.lip_dome_2d[..., None], s_px_all, s_py_all)[:, :, 0]
        # True convex arched lip pillow rising crisply at the outer cheek/chin lip border (+dy_h OpenGL normal!)
        lip_roll = is_skin.astype(np.float32) * 0.195 * lb_dome * smoothstep(0.03 * hw_all, 0.16 * hw_all, np.abs(Y) + 0.005)
    elif ctx.lip_band_mask_2d is not None:
        s_py_all = ctx.cy - Z * ctx.scale
        lb_tex = sample_bilinear(ctx.lip_band_mask_2d[..., None], s_px_all, s_py_all)[:, :, 0]
        lip_roll = is_skin.astype(np.float32) * 0.165 * lb_tex * smoothstep(0.03 * hw_all, 0.16 * hw_all, np.abs(Y) + 0.005)
    else:
        mcx_m, mcy_m = float(mouth["corner_px"][0]), float(mouth["corner_px"][1])
        x_mc_3d, _ = ctx.px_to_xz(mcx_m, mcy_m)
        if ulip_profile_xz and len(ulip_profile_xz) >= 2:
            up_arr = np.asarray(sorted(ulip_profile_xz, key=lambda t: t[0]), dtype=np.float32)
            lp_arr = np.asarray(sorted(llip_profile_xz, key=lambda t: t[0]), dtype=np.float32)
            z_ulip_line = np.interp(X, up_arr[:, 0], up_arr[:, 1])
            z_llip_line = np.interp(X, lp_arr[:, 0], lp_arr[:, 1])
        else:
            ut_px_m, ut_py_m = [float(v) for v in mouth.get("upper_tip_px", mouth["tip_px"])]
            lt_px_m, lt_py_m = [float(v) for v in mouth.get("lower_tip_px", mouth["tip_px"])]
            t_lip_x = np.clip((s_px_all - mcx_m) / max(1.0, ctx.bx1 - mcx_m), 0.0, 1.0)
            z_ulip_line = (ctx.cy - (mcy_m * (1.0 - t_lip_x) + ut_py_m * t_lip_x)) / ctx.scale
            z_llip_line = (ctx.cy - (mcy_m * (1.0 - t_lip_x) + lt_py_m * t_lip_x)) / ctx.scale
        lip_mask = is_skin.astype(np.float32) * smoothstep(x_mc_3d - 0.006, x_mc_3d + 0.004, X)
        d_ulip = Z - z_ulip_line
        d_llip = z_llip_line - Z
        lip_roll = lip_mask * (
            0.165 * np.exp(-((d_ulip - 0.0028) / 0.0026) ** 2)
            + 0.155 * np.exp(-((d_llip - 0.0028) / 0.0026) ** 2)
        )

    # BOLD Arched Lateral Line along upper flank (disabled for scaleless/sunfish/shark species when requested!)
    if bool(ctx.extra_cfg.get("disable_gill_step", False)):
        operc_relief = np.zeros_like(X)
    if bool(ctx.extra_cfg.get("disable_lateral_line", False)):
        lat_line = np.zeros_like(X)
        if bool(ctx.extra_cfg.get("disable_gill_step", False)):
            flank_relief = (micro_amp * micro * not_stripe) * is_skin.astype(np.float32)
    else:
        t_ll = np.clip((X - x_ped) / max(0.20, x_gill - x_ped), 0.0, 1.0)
        ll_z = z_g_mid + h_g_half * (0.06 + 0.34 * np.sin(t_ll * math.pi * 0.85))
        d_ll = Z - ll_z
        lat_line = trunk_mask * (
            -0.072 * np.exp(-((d_ll) / 0.0048) ** 2)
            + 0.042 * np.exp(-((np.abs(d_ll) - 0.0078) / 0.0042) ** 2)
        )

    # Optional 5 sculpted curved shark gill slits (`shark_gill_slits: [x0_px, x1_px, y0_px, y1_px]`)
    shark_gill_relief = np.zeros_like(X)
    sgs = ctx.extra_cfg.get("shark_gill_slits")
    if sgs and len(sgs) == 4:
        gx0_px, gx1_px, gy0_px, gy1_px = [float(v) for v in sgs]
        gx0_3d, gz_hi = ctx.px_to_xz(gx0_px, gy0_px)
        gx1_3d, gz_lo = ctx.px_to_xz(gx1_px, gy1_px)
        if gz_lo > gz_hi:
            gz_lo, gz_hi = gz_hi, gz_lo
        g_z_env = smoothstep(gz_lo - 0.008, gz_lo + 0.008, Z) * (1.0 - smoothstep(gz_hi - 0.008, gz_hi + 0.008, Z))
        g_side = is_skin.astype(np.float32) * smoothstep(0.010, 0.028, np.abs(Y))
        for gxv in np.linspace(gx0_3d, gx1_3d, 5):
            dx_g = X - (gxv - 0.004 * np.sin(np.clip((Z - gz_lo) / max(0.01, gz_hi - gz_lo), 0.0, 1.0) * math.pi))
            shark_gill_relief -= 0.095 * np.exp(-((dx_g / 0.0028) ** 2)) * g_z_env * g_side

    height = flank_relief + operc_relief + orb_rim + lip_roll + lat_line + fin_ray_height + shark_gill_relief

    dy_h, dx_h = np.gradient(height)
    seam = np.zeros((H, W), dtype=bool)
    for ax in (0, 1):
        p_roll = np.roll(part_map, 1, axis=ax)
        lip_edge = np.isin(part_map, [4, 5]) & np.isin(p_roll, [4, 5])
        seam |= (np.linalg.norm(pos_pad - np.roll(pos_pad, 1, axis=ax), axis=2) > 0.018) & (~lip_edge)
        seam |= (part_map != p_roll) & (~lip_edge)
    guard = (1.0 - smoothstep(0.02, 0.25, gaussian_blur_2d(seam.astype(np.float32), 1.6))) * (~seam).astype(np.float32)

    slope_body = 14.5 * guard
    slope_fin = 16.0 * guard
    slope = np.where(fin_mask, slope_fin, slope_body)
    # CRITICAL OpenGL / glTF tangent-space normal convention:
    # `height[row, col]` is top-down (`row` increases downward = `-v_blender`), whereas OpenGL +G points UP (`+v_blender` = `-row`),
    # so a positive convex bump MUST have `n = (-dH/dcol, +dH/drow, 1)` -> lips, scales & orbital rims render 100% CONVEX!
    n_vec = np.dstack((-dx_h * slope, +dy_h * slope, np.ones((H, W), dtype=np.float32)))
    n_vec[is_eye | is_oral | is_tooth | is_barbel] = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    n_vec /= np.maximum(np.linalg.norm(n_vec, axis=2, keepdims=True), 1e-8)
    nrm_out = np.clip(n_vec * 0.5 + 0.5, 0.0, 1.0)

    # Match 真鲷 (`red_seabream`) benchmark ORM: satin-matte painted pixel-art feel (Roughness ~0.58-0.66, Metallic ~0.02-0.05)
    # — eliminates blown-out wet-plastic glare so every original pixel spot, stripe, and scale stays razor sharp!
    ao = np.clip(1.0 - 0.24 * np.abs(height) - 0.16 * np.clip(-operc_relief * 7.0, 0.0, 1.0) - 0.22 * np.clip(-shark_gill_relief * 7.0, 0.0, 1.0), 0.72, 1.0)
    ao = np.where(is_barbel, 0.94, ao)
    is_silvery = ctx.preset == "medium_scale"
    base_rough = float(ctx.extra_cfg.get("base_roughness", 0.60 if is_silvery else 0.64))
    rough = np.clip(base_rough - 0.10 * scale_shingle * trunk_mask - 0.08 * micro * trunk_mask, 0.50, 0.78)
    rough = np.where(fin_mask, 0.64, rough)
    rough = np.where(is_oral, 0.86, rough)
    rough = np.where(is_tooth, 0.32, rough)
    rough = np.where(is_barbel, 0.56, rough)
    base_metal = float(ctx.extra_cfg.get("base_metallic", 0.055 if is_silvery else 0.025))
    metal = np.where(is_skin, base_metal * trunk_mask, 0.0)
    metal = np.where(fin_mask, 0.015, metal)
    metal = np.where(is_barbel, 0.020, metal)

    orm = np.stack((ao, rough, metal), axis=2)
    eye_rough_patch = 0.18 + 0.28 * smoothstep(0.66, 0.98, er)
    orm[ey0:ey1, ex0:ex1, 0] = np.where(eye_valid, 1.0, orm[ey0:ey1, ex0:ex1, 0])
    orm[ey0:ey1, ex0:ex1, 1] = np.where(eye_valid, eye_rough_patch, orm[ey0:ey1, ex0:ex1, 1])
    orm[ey0:ey1, ex0:ex1, 2] = np.where(eye_valid, 0.0, orm[ey0:ey1, ex0:ex1, 2])

    def make_blender_img(name: str, arr_topdown: np.ndarray, is_srgb: bool):
        h_o, w_o = arr_topdown.shape[:2]
        rgba = np.concatenate([arr_topdown, np.ones((h_o, w_o, 1), dtype=np.float32)], axis=2) if arr_topdown.shape[2] == 3 else arr_topdown
        img = bpy.data.images.new(name, width=w_o, height=h_o, alpha=(arr_topdown.shape[2] == 4))
        img.colorspace_settings.name = "sRGB" if is_srgb else "Non-Color"
        img.pixels.foreach_set(np.ascontiguousarray(rgba[::-1], dtype=np.float32).ravel())
        img.filepath_raw = str(ctx.donors_dir / f"{name}.png")
        img.file_format = "PNG"
        img.save()
        img.pack()
        return img

    sp_tag = ctx.species.title().replace("_", "")
    return (
        make_blender_img(f"{sp_tag}_PBR_Albedo", np.clip(albedo, 0.0, 1.0), True),
        make_blender_img(f"{sp_tag}_PBR_Normal", nrm_out, False),
        make_blender_img(f"{sp_tag}_PBR_ORM", np.clip(orm, 0.0, 1.0), False),
    )


# ========================== STAGE 5: ARMATURE + SWIM + JAWOPEN ==========================

def create_armature_and_weights(ctx: FishContext, mesh_obj, vert_jaw_w, upper_lip_idx, x_corner, mouth_z_corner):
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    arm_obj = bpy.context.active_object
    arm_obj.name = "Armature"
    arm = arm_obj.data
    arm.name = f"{ctx.species}_rig"

    for b in list(arm.edit_bones):
        arm.edit_bones.remove(b)

    def add_bone(name, head, tail, parent_name=None, roll=0.0):
        b = arm.edit_bones.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        b.roll = roll
        if parent_name:
            b.parent = arm.edit_bones[parent_name]
        return b

    x_ped, _, _, _ = ctx.sample_bounds(ctx.bx0)
    x_snout, _, _, _ = ctx.sample_bounds(ctx.bx1)
    xs_sp = np.linspace(x_snout - 0.16 * (x_snout - x_ped), x_ped, 6)
    x_tail_end = -0.50

    add_bone("root", (0.10, 0.0, 0.0), (0.02, 0.0, 0.0))
    add_bone("body_00", (float(xs_sp[0]), 0.0, 0.0), (float(x_snout), 0.0, 0.0), "root")
    # Anatomical jaw hinge tucked right behind/below mouth corners!
    add_bone("jaw_lower", (x_corner - 0.010, 0.0, mouth_z_corner - 0.014), (x_snout, 0.0, mouth_z_corner - 0.014), "body_00")
    add_bone("body_01", (float(xs_sp[0]), 0.0, 0.0), (float(xs_sp[1]), 0.0, 0.0), "root")
    add_bone("body_02", (float(xs_sp[1]), 0.0, 0.0), (float(xs_sp[2]), 0.0, 0.0), "body_01")
    add_bone("body_03", (float(xs_sp[2]), 0.0, 0.0), (float(xs_sp[3]), 0.0, 0.0), "body_02")
    add_bone("body_04", (float(xs_sp[3]), 0.0, 0.0), (float(xs_sp[4]), 0.0, 0.0), "body_03")
    add_bone("body_05", (float(xs_sp[4]), 0.0, 0.0), (float(xs_sp[5]), 0.0, 0.0), "body_04")
    x_tmid = 0.5 * (float(xs_sp[5]) + x_tail_end)
    add_bone("tail_00", (float(xs_sp[5]), 0.0, 0.0), (x_tmid, 0.0, 0.0), "body_05")
    add_bone("tail_01", (x_tmid, 0.0, 0.0), (x_tail_end, 0.0, 0.0), "tail_00")

    add_bone("dorsal_00", (0.08, 0.0, 0.12), (-0.02, 0.0, 0.20), "body_02")
    add_bone("dorsal_01", (-0.10, 0.0, 0.10), (-0.22, 0.0, 0.18), "body_03")
    add_bone("anal_00", (-0.12, 0.0, -0.09), (-0.22, 0.0, -0.15), "body_03")

    from mathutils.bvhtree import BVHTree

    mesh = mesh_obj.data
    part_attr = mesh.attributes["foundry_logical_part_id"].data
    v_part = {}
    body_poly_verts = []
    body_polys = []
    for poly in mesh.polygons:
        pid = int(part_attr[poly.index].value)
        for vi in poly.vertices:
            v_part[vi] = pid
        if pid in (0, 1, 2, 3, 13):
            body_polys.append(tuple(poly.vertices))
    body_verts = [v.co.copy() for v in mesh.vertices]
    body_bvh = BVHTree.FromPolygons(body_verts, body_polys) if body_polys else None

    spine_bone_x = [
        ("body_01", 0.5 * (float(xs_sp[0]) + float(xs_sp[1]))),
        ("body_02", 0.5 * (float(xs_sp[1]) + float(xs_sp[2]))),
        ("body_03", 0.5 * (float(xs_sp[2]) + float(xs_sp[3]))),
        ("body_04", 0.5 * (float(xs_sp[3]) + float(xs_sp[4]))),
        ("body_05", 0.5 * (float(xs_sp[4]) + float(xs_sp[5]))),
    ]

    def _detect_paired_fin_bone(pid_target, fallback_head, fallback_tail, fallback_parent):
        vis = [vi for vi, p in v_part.items() if p == pid_target]
        if not vis or body_bvh is None:
            return fallback_head, fallback_tail, fallback_parent, {}
        d_map = {}
        hit_poly_map = {}
        for vi in vis:
            loc, _, p_idx, dist = body_bvh.find_nearest(body_verts[vi])
            d_map[vi] = float(dist) if dist is not None else 0.0
            hit_poly_map[vi] = int(p_idx) if p_idx is not None else -1
        sorted_vis = sorted(vis, key=lambda vi: d_map[vi])
        n_root = max(3, min(12, len(sorted_vis) // 6))
        n_tip = max(3, min(12, len(sorted_vis) // 6))
        p_root = np.mean([body_verts[vi] for vi in sorted_vis[:n_root]], axis=0)
        p_tip = np.mean([body_verts[vi] for vi in sorted_vis[-n_tip:]], axis=0)
        if np.linalg.norm(p_tip - p_root) < 0.015:
            p_tip = p_root + np.array([-0.05, 0.03 if p_root[1] >= 0 else -0.03, -0.04])
        best_parent = min(spine_bone_x, key=lambda kv: abs(float(p_root[0]) - kv[1]))[0]
        return tuple(float(c) for c in p_root), tuple(float(c) for c in p_tip), best_parent, (d_map, hit_poly_map)

    fins = ctx.meta["fins"]
    if "pectoral" in fins and "root_px" in fins["pectoral"]:
        prx, pry = fins["pectoral"]["root_px"]
        ptx, pty = fins["pectoral"]["tip_px"]
        px_r, pz_r = ctx.px_to_xz(prx, pry)
        px_t, pz_t = ctx.px_to_xz(ptx, pty)
        _, _, _, hw_r = ctx.sample_bounds(prx)
        sy_t = float(ctx.meta.get("pectoral_3d", {}).get("pec_span_y_over_L", 0.10))
    else:
        px_r, pz_r, px_t, pz_t, hw_r, sy_t = 0.20, -0.04, 0.08, -0.06, 0.05, 0.10

    pec_l_h, pec_l_t, pec_l_p, pec_l_info = _detect_paired_fin_bone(
        8, (px_r, hw_r * 0.85, pz_r), (px_t, hw_r * 0.85 + sy_t, pz_t), "body_01"
    )
    pec_r_h, pec_r_t, pec_r_p, pec_r_info = _detect_paired_fin_bone(
        9, (px_r, -hw_r * 0.85, pz_r), (px_t, -(hw_r * 0.85 + sy_t), pz_t), "body_01"
    )
    pel_l_h, pel_l_t, pel_l_p, pel_l_info = _detect_paired_fin_bone(
        10, (0.05, 0.015, -0.09), (-0.04, 0.045, -0.16), "body_02"
    )
    pel_r_h, pel_r_t, pel_r_p, pel_r_info = _detect_paired_fin_bone(
        11, (0.05, -0.015, -0.09), (-0.04, -0.045, -0.16), "body_02"
    )
    add_bone("pectoral_l", pec_l_h, pec_l_t, pec_l_p)
    add_bone("pectoral_r", pec_r_h, pec_r_t, pec_r_p)
    add_bone("pelvic_l", pel_l_h, pel_l_t, pel_l_p)
    add_bone("pelvic_r", pel_r_h, pel_r_t, pel_r_p)

    bpy.ops.object.mode_set(mode="OBJECT")

    mesh_obj.parent = arm_obj
    mod = mesh_obj.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm_obj

    vgroups = {b.name: mesh_obj.vertex_groups.new(name=b.name) for b in arm.bones}

    spine_bones = [
        ("body_00", 0.5 * (float(xs_sp[0]) + x_snout)),
        ("body_01", 0.5 * (float(xs_sp[0]) + float(xs_sp[1]))),
        ("body_02", 0.5 * (float(xs_sp[1]) + float(xs_sp[2]))),
        ("body_03", 0.5 * (float(xs_sp[2]) + float(xs_sp[3]))),
        ("body_04", 0.5 * (float(xs_sp[3]) + float(xs_sp[4]))),
        ("body_05", 0.5 * (float(xs_sp[4]) + float(xs_sp[5]))),
        ("tail_00", 0.5 * (float(xs_sp[5]) + x_tmid)),
        ("tail_01", 0.5 * (x_tmid + x_tail_end)),
    ]

    def _spine_weights_at_x(xq):
        raw_w = [(bname, math.exp(-((xq - bx) / 0.12) ** 2)) for bname, bx in spine_bones]
        raw_w.sort(key=lambda kv: kv[1], reverse=True)
        top4 = raw_w[:4]
        s_w = sum(w for _, w in top4) or 1.0
        return [(bname, w / s_w) for bname, w in top4 if w / s_w > 1e-4]

    paired_fin_cfg = {
        8: ("pectoral_l", pec_l_info),
        9: ("pectoral_r", pec_r_info),
        10: ("pelvic_l", pel_l_info),
        11: ("pelvic_r", pel_r_info),
    }
    paired_dmax = {}
    for pid_k, (_, info_k) in paired_fin_cfg.items():
        if isinstance(info_k, tuple) and info_k[0]:
            paired_dmax[pid_k] = max(0.015, float(np.percentile(list(info_k[0].values()), 95)))
        else:
            paired_dmax[pid_k] = 0.05

    for v in mesh.vertices:
        vi = v.index
        pid = v_part.get(vi, 3)
        x, y, z = v.co.x, v.co.y, v.co.z

        if pid == 12:
            vgroups["body_00"].add([vi], 1.0, "REPLACE")
            continue
        if pid == 14:
            jw_b = vert_jaw_w[vi] if vi < len(vert_jaw_w) else 0.0
            if jw_b > 0.01:
                vgroups["jaw_lower"].add([vi], jw_b, "REPLACE")
            if 1.0 - jw_b > 1e-4:
                vgroups["body_00"].add([vi], 1.0 - jw_b, "REPLACE")
            continue
        if pid in paired_fin_cfg:
            fin_bname, info_k = paired_fin_cfg[pid]
            if isinstance(info_k, tuple) and vi in info_k[0]:
                d_body = info_k[0][vi]
                p_idx = info_k[1].get(vi, -1)
                t_eff = max(0.0, (d_body - 0.004) / paired_dmax[pid])
                w_fin = float(smoothstep(0.10, 0.48, t_eff))
                if p_idx >= 0 and p_idx < len(body_polys):
                    xq = float(np.mean([body_verts[bvi].x for bvi in body_polys[p_idx]]))
                else:
                    xq = x
            else:
                w_fin = float(smoothstep(px_r, px_t, x))
                xq = x
            if w_fin > 1e-4:
                vgroups[fin_bname].add([vi], w_fin, "REPLACE")
            w_body = 1.0 - w_fin
            if w_body > 1e-4:
                for bname, sw in _spine_weights_at_x(xq)[:3]:
                    vgroups[bname].add([vi], w_body * sw, "REPLACE")
            continue

        jw = vert_jaw_w[vi] if vi < len(vert_jaw_w) else 0.0
        if vi != upper_lip_idx and jw > 0.01:
            vgroups["jaw_lower"].add([vi], jw, "REPLACE")
            if 1.0 - jw > 1e-4:
                vgroups["body_00"].add([vi], 1.0 - jw, "REPLACE")
            continue

        for bname, sw in _spine_weights_at_x(x):
            vgroups[bname].add([vi], sw, "REPLACE")

    # 1) Swim action (60 frames @ 30fps)
    bpy.context.scene.render.fps = 30
    bpy.context.scene.frame_start = 1
    bpy.context.scene.frame_end = 60
    arm_obj.animation_data_create()

    # Compute exact jaw close & open angles for static inspection & loop animations!
    m_mode_a = ctx.meta["mouth"].get("mode", "closed_slit")
    gap_ratio_a = float(ctx.meta["mouth"].get("gap_max_px", 0)) / ctx.body_len_px
    if m_mode_a == "open_jaw" and gap_ratio_a >= 0.015:
        gap_3d_a = float(ctx.meta["mouth"].get("gap_max_px", 0)) / ctx.scale
        jaw_len_a = max(0.05, float(ctx.bx1 - ctx.meta["mouth"]["corner_px"][0]) / ctx.scale)
        closed_pose_rad = min(math.radians(33.0), math.atan2(gap_3d_a, jaw_len_a) * 1.16)
        open_pose_rad = -math.radians(2.5 if gap_ratio_a >= 0.045 else 14.0)
        peak_demo_rad = closed_pose_rad if gap_ratio_a >= 0.045 else open_pose_rad
    elif m_mode_a == "anchovy_jaw":
        closed_pose_rad = math.radians(3.5)
        open_pose_rad = -math.radians(15.0)
        peak_demo_rad = open_pose_rad
    else:
        closed_pose_rad = math.radians(0.8)
        open_pose_rad = -math.radians(float(ctx.extra_cfg.get("jaw_open_deg", 24.0)))
        peak_demo_rad = open_pose_rad

    def build_static_jaw_action(act_name: str, rad_val: float):
        act = bpy.data.actions.new(name=act_name)
        act.use_fake_user = True
        arm_obj.animation_data.action = act
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode="POSE")
        for pb in arm_obj.pose.bones:
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        pb_jaw = arm_obj.pose.bones["jaw_lower"]
        # Slight 0.002 rad micro-delta between frame 1 and 30 prevents Blender glTF optimizer from stripping the track!
        pb_jaw.rotation_euler = Euler((rad_val, 0.0, 0.0), "XYZ")
        pb_jaw.keyframe_insert(data_path="rotation_euler", frame=1)
        pb_jaw.rotation_euler = Euler((rad_val + 0.0015, 0.0, 0.0), "XYZ")
        pb_jaw.keyframe_insert(data_path="rotation_euler", frame=30)
        bpy.ops.object.mode_set(mode="OBJECT")
        return act

    def build_action(act_name: str, is_jaw_demo: bool):
        act = bpy.data.actions.new(name=act_name)
        act.use_fake_user = True
        arm_obj.animation_data.action = act
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode="POSE")
        for pb in arm_obj.pose.bones:
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        for f in range(1, 62, 3):
            t = (f - 1) / 60.0
            ang = 2.0 * math.pi * t
            if not is_jaw_demo:
                for bname, amp, phase in [
                    ("body_01", 0.03, 0.0), ("body_02", 0.07, 0.6), ("body_03", 0.11, 1.3),
                    ("body_04", 0.16, 2.0), ("body_05", 0.21, 2.7), ("tail_00", 0.25, 3.3), ("tail_01", 0.27, 3.9),
                ]:
                    pb = arm_obj.pose.bones[bname]
                    pb.rotation_euler = Euler((0.0, 0.0, amp * math.sin(ang - phase)), "XYZ")
                    pb.keyframe_insert(data_path="rotation_euler", frame=f)
                for bname, sgn, phase in [("pectoral_l", 1.0, 0.0), ("pectoral_r", -1.0, 0.6)]:
                    pb = arm_obj.pose.bones[bname]
                    pb.rotation_euler = Euler((0.10 * math.cos(ang - phase) * sgn, 0.0, 0.20 * math.sin(ang - phase) * sgn), "XYZ")
                    pb.keyframe_insert(data_path="rotation_euler", frame=f)
                pb_jaw = arm_obj.pose.bones["jaw_lower"]
                pb_jaw.rotation_euler = Euler((-0.04 * (0.5 - 0.5 * math.cos(ang)), 0.0, 0.0), "XYZ")
                pb_jaw.keyframe_insert(data_path="rotation_euler", frame=f)
            else:
                pb_jaw = arm_obj.pose.bones["jaw_lower"]
                s_wave = 0.5 - 0.5 * math.cos(ang)
                # User-mandated full open-close cycle: starts & ends at true JawClosed (not open rest pose!)
                jaw_rad = closed_pose_rad + (open_pose_rad - closed_pose_rad) * s_wave
                pb_jaw.rotation_euler = Euler((jaw_rad, 0.0, 0.0), "XYZ")
                pb_jaw.keyframe_insert(data_path="rotation_euler", frame=f)
        bpy.ops.object.mode_set(mode="OBJECT")
        return act

    build_static_jaw_action("JawClosed", closed_pose_rad)
    build_static_jaw_action("JawWide", open_pose_rad)
    act_jaw = build_action("JawOpen", True)
    act_swim = build_action("Swim", False)
    arm_obj.animation_data.action = act_swim
    # Reset pose to rest frame 0 cleanly
    for pb in arm_obj.pose.bones:
        pb.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
    return arm_obj


def export_settings():
    return dict(
        export_format="GLB",
        use_selection=False,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_skins=True,
        export_all_influences=False,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_nla_strips=False,
        export_yup=True,
        export_optimize_animation_keep_anim_armature=False,
        export_optimize_animation_keep_anim_object=False,
    )


def main():
    argv = sys.argv
    if "--" not in argv:
        raise SystemExit("Usage: blender -b --python build_body_first_fish.py -- --donors <dir> --out-blend <p> --out-glb <p> [--preset medium_scale]")
    args = argv[argv.index("--") + 1:]

    def get_arg(flag, default=None):
        return args[args.index(flag) + 1] if flag in args else default

    donors_dir = Path(get_arg("--donors")).resolve()
    out_blend = Path(get_arg("--out-blend")).resolve()
    out_glb = Path(get_arg("--out-glb")).resolve()
    preset = get_arg("--preset", "medium_scale")
    budget_tier = get_arg("--budget-tier", "auto")
    out_blend.parent.mkdir(parents=True, exist_ok=True)
    out_glb.parent.mkdir(parents=True, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    ctx = FishContext(donors_dir, preset=preset)
    n_ang, n_rear, n_head, fin_scale, tier_name = get_budget_profile(ctx.species, budget_tier)
    n_rear = int(ctx.extra_cfg.get("n_rear_override", n_rear))
    n_head = int(ctx.extra_cfg.get("n_head_override", n_head))
    fin_scale = float(ctx.extra_cfg.get("fin_scale_override", fin_scale))
    print(f"BUDGET_TIER [{ctx.species}]: {tier_name} n_ang={n_ang} rings={n_rear}+{n_head} fin_scale={fin_scale}")

    b_verts, b_faces, b_parts, b_face_uvs, vert_jaw_w, upper_lip_idx, (x_corner, mouth_z_corner, gill_px_base, ulip_profile_xz, llip_profile_xz, sharp_edge_pairs) = build_body_and_mouth(ctx, n_ang=n_ang, n_rear=n_rear, n_head=n_head)
    e_verts, e_faces, e_uvs, e_normals, eye_info = build_3d_eyes(ctx, b_verts, b_faces)
    br_verts, br_faces, br_uvs, br_jws = build_3d_barbels(ctx)

    fin_names = list(ctx.meta["fins"].keys())
    fin_tiles = pack_fin_tiles(fin_names)
    fin_images = {k: load_image_rgba(donors_dir / f"fin_{k}.png") for k in fin_tiles}

    def sn(val: int, lo: int = 4) -> int:
        return max(lo, int(round(val * fin_scale)))

    fin_specs = []
    if "dorsal" in fin_tiles:
        fin_specs.append(("dorsal", 6, sn(16, 10), sn(7, 5), "median", 0.0))
    if "adipose" in fin_tiles:
        fin_specs.append(("adipose", 7, sn(5, 4), sn(4, 3), "median", 0.0))
    if "dorsal2" in fin_tiles:
        fin_specs.append(("dorsal2", 7, sn(9, 6), sn(5, 4), "median", 0.0))
    if "caudal" in fin_tiles:
        fin_specs.append(("caudal", 2, sn(18, 12), sn(18, 12), "median", 0.0))
    if "anal" in fin_tiles:
        fin_specs.append(("anal", 1, sn(11, 7), sn(6, 4), "median", 0.0))
    if "anal2" in fin_tiles:
        fin_specs.append(("anal2", 1, sn(5, 4), sn(4, 3), "median", 0.0))
    if "pectoral" in fin_tiles:
        fin_specs.append(("pectoral", 8, sn(10, 7), sn(8, 5), "pectoral", 1.0))
        fin_specs.append(("pectoral", 9, sn(10, 7), sn(8, 5), "pectoral", -1.0))
    if "pelvic" in fin_tiles:
        fin_specs.append(("pelvic", 10, sn(7, 5), sn(6, 4), "pelvic", 1.0))
        fin_specs.append(("pelvic", 11, sn(7, 5), sn(6, 4), "pelvic", -1.0))

    all_verts = list(b_verts)
    all_faces = list(b_faces)
    all_parts = list(b_parts)
    all_loop_uvs = list(b_face_uvs)
    all_custom_normals = [[None, None, None] for _ in b_faces]

    eye_off = len(all_verts)
    all_verts.extend(e_verts)
    vert_jaw_w.extend([0.0] * len(e_verts))
    for tri in e_faces:
        all_faces.append((tri[0] + eye_off, tri[1] + eye_off, tri[2] + eye_off))
        all_parts.append(12)
        all_loop_uvs.append([e_uvs[tri[0]], e_uvs[tri[1]], e_uvs[tri[2]]])
        all_custom_normals.append([e_normals[tri[0]], e_normals[tri[1]], e_normals[tri[2]]])

    if br_verts:
        br_off = len(all_verts)
        all_verts.extend(br_verts)
        vert_jaw_w.extend(br_jws)
        for tri in br_faces:
            all_faces.append((tri[0] + br_off, tri[1] + br_off, tri[2] + br_off))
            all_parts.append(14)
            all_loop_uvs.append([br_uvs[tri[0]], br_uvs[tri[1]], br_uvs[tri[2]]])
            all_custom_normals.append([None, None, None])

    for fname, pid, nx, ny, kind, side in fin_specs:
        f_verts, f_faces, f_uvs, f_parts = build_volumetric_fin(
            ctx, fname, pid, fin_images[fname], ctx.meta["fins"][fname], nx, ny, fin_tiles[fname], kind, side
        )
        off = len(all_verts)
        all_verts.extend(f_verts)
        for tri in f_faces:
            all_faces.append((tri[0] + off, tri[1] + off, tri[2] + off))
            all_parts.append(pid)
            all_loop_uvs.append([f_uvs[tri[0]], f_uvs[tri[1]], f_uvs[tri[2]]])
            all_custom_normals.append([None, None, None])

    sp_title = ctx.species.title().replace("_", "")
    mesh = bpy.data.meshes.new(f"{sp_title}Mesh")
    mesh.from_pydata(all_verts, [], all_faces)
    mesh.update()

    obj = bpy.data.objects.new(sp_title, mesh)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj

    part_attr = mesh.attributes.new("foundry_logical_part_id", "INT", "FACE")
    for p, pid in zip(mesh.polygons, all_parts):
        p.use_smooth = True
        part_attr.data[p.index].value = pid

    # Mark exact gill-step inner & outer ring loops sharp so Blender computes crisp local-.obj split normals!
    for e in mesh.edges:
        va, vb = int(e.vertices[0]), int(e.vertices[1])
        if (min(va, vb), max(va, vb)) in sharp_edge_pairs:
            e.use_edge_sharp = True

    uv_layer = mesh.uv_layers.new(name="UVMap")
    for p, f_uvs in zip(mesh.polygons, all_loop_uvs):
        for li, uv in zip(p.loop_indices, f_uvs):
            uv_layer.data[li].uv = uv

    mesh.update()
    corner_nrms = []
    for p, c_nrms in zip(mesh.polygons, all_custom_normals):
        for li, cn in zip(p.loop_indices, c_nrms):
            corner_nrms.append(cn if cn is not None else tuple(mesh.corner_normals[li].vector))
    mesh.normals_split_custom_set(corner_nrms)
    mesh.update()

    img_alb, img_nrm, img_orm = bake_pbr_atlas(ctx, mesh, fin_images, fin_tiles, eye_info, mouth_z_corner, gill_px_base, ulip_profile_xz, llip_profile_xz)

    mat = bpy.data.materials.new(name=f"{sp_title}_PBR_Mat")
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    nt.nodes.clear()

    out_n = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out_n.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    math_gt = nt.nodes.new("ShaderNodeMath")
    math_gt.operation = "GREATER_THAN"
    math_gt.inputs[1].default_value = 0.5
    nt.links.new(tex_alb.outputs["Alpha"], math_gt.inputs[0])
    nt.links.new(math_gt.outputs["Value"], bsdf.inputs["Alpha"])

    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.image = img_nrm
    nrm_map_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_map_node.inputs["Strength"].default_value = 1.0
    nt.links.new(tex_nrm.outputs["Color"], nrm_map_node.inputs["Color"])
    nt.links.new(nrm_map_node.outputs["Normal"], bsdf.inputs["Normal"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = img_orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    gltf_out = nt.nodes.new("ShaderNodeGroup")
    ao_tree = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    ao_tree.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gltf_out.node_tree = ao_tree
    nt.links.new(sep.outputs["Red"], gltf_out.inputs["Occlusion"])

    mesh.materials.append(mat)
    arm_obj = create_armature_and_weights(ctx, obj, vert_jaw_w, upper_lip_idx, x_corner, mouth_z_corner)
    mesh["foundry_upper_lip_vertex_index"] = int(upper_lip_idx)

    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.scene["glTF2ExportSettings"] = export_settings()
    bpy.ops.wm.save_as_mainfile(filepath=str(out_blend))

    bpy.ops.object.select_all(action="DESELECT")
    arm_obj.select_set(True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.export_scene.gltf(filepath=str(out_glb), **export_settings())

    print("BODY_FIRST_V3_BUILD_OK", json.dumps({
        "species": ctx.species,
        "triangles": len(mesh.polygons),
        "vertices": len(mesh.vertices),
        "bones": len(arm_obj.data.bones),
        "fins": fin_names,
        "mouth_mode": ctx.meta["mouth"]["mode"],
        "glb_bytes": out_glb.stat().st_size,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
