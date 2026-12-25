#!/usr/bin/env python3
"""
Generate 6 Hall-Matched Full-PBR Facility Skin Texture Packs + Transparent Functional Badges
for AquariumHall3D's 18 visitor facilities.

Design principles (aligned to AGENTS.md & Static Prop PBR SOP v1.0):
  - Zero rustic cartoon orange wood knots; every skin matches a real Aquarium Hall theme
    (smooth_gallery, smooth_abyss, smooth_coastal/modern_plastic, smooth_sumida, ceramic_white, coral_terrazzo).
  - Each skin is a genuinely distinct physical material class with its OWN calibrated
    albedo (<= 0.84 anti-overexposure), tangent-space normal, and packed ORM (R=AO, G=Roughness, B=Metallic):
      1. gallery_ash    : Bleached Japanese/MUJI ash timber + honed grey micro-terrazzo + brushed dark bronze
      2. abyss_metal    : Anodized midnight-navy brushed aluminum + midnight abyss slate + satin champagne brass
      3. ocean_plastic  : Glossy molded sea-glass ABS/HPL plastic (ZERO wood grain!) + glossy polar-white Corian/HPL + stainless steel
      4. sumida_walnut  : Refined roasted Sumida walnut + warm honed taupe terrazzo + brushed warm brass
      5. ceramic_white  : Satin-gloss mist-white baked ceramic lacquer (ZERO wood grain!) + sea-mist ice stone + brushed silver aluminum
      6. coral_terrazzo : Matte porous honed coral travertine stone + warm sand limestone + satin rose-bronze
  - Generates 5 crisp transparent-alpha functional badges (cafe, souvenir, burger, trash general, trash recycle)
    composited over ANY active skin via FacilityFrontBadge.gdshader.
  - Also saves a visual contact sheet to the scratch directory for inspection.
"""
from __future__ import annotations

import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage as ndi

REPO_ROOT = Path(__file__).resolve().parents[3]
SKINS_ROOT = REPO_ROOT / "projects/fishing-2d/game/assets/hall-pbr-v1/facility_skins"
BADGES_DIR = SKINS_ROOT / "badges"
SCRATCH_PREVIEW = Path("/Users/czl/.gemini/antigravity/brain/dc743abe-7590-42d0-982e-e3a2a71f8093/scratch/skin_library_contact_sheet.png")

SIZE = 512


def _tile_noise(size: int, sigma_x: float, sigma_y: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = rng.standard_normal((size, size)).astype(np.float32)
    f = ndi.gaussian_filter(n, sigma=(sigma_y, sigma_x), mode="wrap")
    f -= f.mean()
    s = f.std() + 1e-6
    return (f / s).astype(np.float32)


def _fbm_tile(size: int, octaves: list[tuple[float, float, float]], seed: int) -> np.ndarray:
    acc = np.zeros((size, size), dtype=np.float32)
    wsum = 0.0
    for i, (sx, sy, w) in enumerate(octaves):
        acc += _tile_noise(size, sx, sy, seed + i * 37) * w
        wsum += w
    acc /= max(wsum, 1e-6)
    return acc


def _hex_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32) / 255.0


def _height_to_normal(height: np.ndarray, strength: float, smooth_sigma: float = 0.8) -> np.ndarray:
    h = ndi.gaussian_filter(height, sigma=smooth_sigma, mode="wrap") if smooth_sigma > 0 else height
    gx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
    gy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
    nz = np.ones_like(gx)
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + nz * nz + 1e-8)
    # OpenGL tangent-space normal (+Y up -> negate gy)
    nx = (-gx * inv) * 0.5 + 0.5
    ny = (gy * inv) * 0.5 + 0.5
    nzc = (nz * inv) * 0.5 + 0.5
    return np.clip(np.stack([nx, ny, nzc], axis=-1), 0.0, 1.0)


def _save_pbr(out_dir: Path, prefix: str, albedo: np.ndarray, height: np.ndarray,
              normal_strength: float, ao: np.ndarray, rough: np.ndarray, metal: np.ndarray,
              max_albedo: float = 0.83, normal_smooth: float = 0.8) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    cal = np.clip(albedo, 0.0, max_albedo)
    nrm = _height_to_normal(height, strength=normal_strength, smooth_sigma=normal_smooth)
    orm = np.clip(np.stack([ao, rough, metal], axis=-1), 0.0, 1.0)

    Image.fromarray((cal * 255.0).round().astype(np.uint8)).save(out_dir / f"{prefix}_albedo.png", optimize=True)
    Image.fromarray((nrm * 255.0).round().astype(np.uint8)).save(out_dir / f"{prefix}_normal.png", optimize=True)
    Image.fromarray((orm * 255.0).round().astype(np.uint8)).save(out_dir / f"{prefix}_orm.png", optimize=True)


# ---------------------------------------------------------------------------
# Material Synthesizers (all 100% seamlessly tileable, architectural craft)
# ---------------------------------------------------------------------------

def make_straight_architectural_wood(
    base_hex: str, grain_hex: str, pore_hex: str,
    base_rough: float, seed: int, horizontal: bool = True
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Refined MUJI/Sumida architectural straight-grain timber (NO cartoon orange knots)."""
    base = _hex_rgb(base_hex)
    grain = _hex_rgb(grain_hex)
    pore = _hex_rgb(pore_hex)

    # Subtle long straight grain fibers
    u = np.linspace(0, 2 * np.pi, SIZE, endpoint=False)
    v = np.linspace(0, 2 * np.pi, SIZE, endpoint=False)
    uu, vv = np.meshgrid(u, v)

    warp = _fbm_tile(SIZE, [(28.0, 10.0, 0.7), (12.0, 5.0, 0.3)], seed) * 0.22
    coord = vv if horizontal else uu
    stripes = (
        0.55 * np.sin(coord * 9.0 + warp * 4.5)
        + 0.30 * np.sin(coord * 21.0 + warp * 7.0 + 1.3)
        + 0.15 * np.sin(coord * 43.0 + warp * 9.0 + 2.7)
    )
    stripes = (stripes * 0.5 + 0.5).astype(np.float32)

    fine_fibers = _fbm_tile(SIZE, [(22.0, 1.6, 0.65), (9.0, 0.9, 0.35)] if horizontal else [(1.6, 22.0, 0.65), (0.9, 9.0, 0.35)], seed + 11)
    broad_tone = _fbm_tile(SIZE, [(48.0, 24.0, 1.0)], seed + 29)
    pores = np.clip(-fine_fibers - 0.85, 0.0, 1.0)

    t = np.clip(0.28 * stripes + 0.14 * (fine_fibers * 0.5 + 0.5) + 0.08 * broad_tone, 0.0, 1.0)
    col = base * (1.0 - t[..., None] * 0.42) + grain * (t[..., None] * 0.42)
    col = col * (1.0 - pores[..., None] * 0.26) + pore * (pores[..., None] * 0.26)

    height = (0.35 * stripes + 0.45 * (fine_fibers * 0.5 + 0.5) - 0.65 * pores).astype(np.float32)
    ao = np.clip(0.98 - pores * 0.10 - (1.0 - stripes) * 0.03, 0.85, 1.0).astype(np.float32)
    rough = np.clip(base_rough + pores * 0.10 + (0.5 - stripes) * 0.05, 0.25, 0.82).astype(np.float32)
    metal = np.zeros((SIZE, SIZE), dtype=np.float32)
    return col, height, ao, rough, metal


def make_glossy_molded_plastic(
    base_hex: str, highlight_hex: str, base_rough: float, seed: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Smooth modern architectural molded ABS / compact HPL plastic (ZERO wood grain!)."""
    base = _hex_rgb(base_hex)
    hi = _hex_rgb(highlight_hex)

    # Extremely subtle molded micro-satin uniformity (razor-clean factory ABS/HPL plastic!)
    broad = _fbm_tile(SIZE, [(72.0, 72.0, 0.7), (28.0, 28.0, 0.3)], seed)
    micro = _tile_noise(SIZE, 1.8, 1.8, seed + 53)

    col = base * (1.0 + broad[..., None] * 0.007) + (hi - base) * np.clip(broad[..., None] * 0.015, 0.0, 0.02)
    # Ultra-smooth surface height (only very faint micro-orange-peel so reflections stay crisp!)
    height = (0.12 * broad + 0.16 * micro).astype(np.float32)
    ao = np.full((SIZE, SIZE), 0.99, dtype=np.float32)
    rough = np.clip(base_rough + micro * 0.012 + broad * 0.008, 0.14, 0.36).astype(np.float32)
    metal = np.zeros((SIZE, SIZE), dtype=np.float32)
    return col, height, ao, rough, metal


def make_brushed_metal(
    base_hex: str, streak_hex: str, base_rough: float, base_metal: float, seed: int, vertical: bool = False
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Anodized brushed marine aluminum / stainless steel / champagne brass / architectural bronze."""
    base = _hex_rgb(base_hex)
    streak = _hex_rgb(streak_hex)

    if vertical:
        brushed = _fbm_tile(SIZE, [(0.6, 44.0, 0.60), (1.3, 22.0, 0.25), (0.5, 72.0, 0.15)], seed)
    else:
        brushed = _fbm_tile(SIZE, [(44.0, 0.6, 0.60), (22.0, 1.3, 0.25), (72.0, 0.5, 0.15)], seed)
    broad = _fbm_tile(SIZE, [(64.0, 64.0, 1.0)], seed + 19)

    b01 = np.clip(brushed * 0.32 + 0.5, 0.0, 1.0)
    col = base * (1.0 - b01[..., None] * 0.14) + streak * (b01[..., None] * 0.14)
    col *= (1.0 + broad[..., None] * 0.008)

    height = (0.75 * brushed + 0.06 * broad).astype(np.float32)
    ao = np.clip(0.98 - np.abs(brushed) * 0.025, 0.92, 1.0).astype(np.float32)
    rough = np.clip(base_rough + brushed * 0.042 + broad * 0.008, 0.16, 0.55).astype(np.float32)
    metal = np.full((SIZE, SIZE), base_metal, dtype=np.float32)
    return col, height, ao, rough, metal


def make_honed_stone_terrazzo(
    base_hex: str, fleck_a_hex: str, fleck_b_hex: str,
    base_rough: float, seed: int, fleck_density: float = 0.014, porous: bool = False
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Clean modern gallery micro-terrazzo / honed abyss slate / coral travertine."""
    base = _hex_rgb(base_hex)
    fa = _hex_rgb(fleck_a_hex)
    fb = _hex_rgb(fleck_b_hex)

    cloud = _fbm_tile(SIZE, [(48.0, 48.0, 0.55), (16.0, 16.0, 0.30), (4.5, 4.5, 0.15)], seed)
    fine = _tile_noise(SIZE, 1.4, 1.4, seed + 17)

    col = base * (1.0 + cloud[..., None] * 0.022 + fine[..., None] * 0.010)

    # Mineral flecks (subtle architectural terrazzo specks)
    rng = np.random.default_rng(seed + 101)
    fleck_mask_a = np.zeros((SIZE, SIZE), dtype=np.float32)
    fleck_mask_b = np.zeros((SIZE, SIZE), dtype=np.float32)
    n_flecks = int(SIZE * SIZE * fleck_density / 16.0)
    for idx in range(n_flecks):
        cx = int(rng.integers(0, SIZE))
        cy = int(rng.integers(0, SIZE))
        rx = int(rng.integers(1, 4))
        ry = int(rng.integers(1, 4))
        target = fleck_mask_a if (idx % 2 == 0) else fleck_mask_b
        for dy in range(-ry, ry + 1):
            for dx in range(-rx, rx + 1):
                if dx * dx / max(rx * rx, 1) + dy * dy / max(ry * ry, 1) <= 1.0:
                    target[(cy + dy) % SIZE, (cx + dx) % SIZE] = 0.65
    fleck_mask_a = ndi.gaussian_filter(fleck_mask_a, sigma=0.6, mode="wrap")
    fleck_mask_b = ndi.gaussian_filter(fleck_mask_b, sigma=0.6, mode="wrap")

    col = col * (1.0 - fleck_mask_a[..., None]) + fa * fleck_mask_a[..., None]
    col = col * (1.0 - fleck_mask_b[..., None]) + fb * fleck_mask_b[..., None]

    if porous:
        # Travertine horizontal mineral strata + tiny pores
        strata = _fbm_tile(SIZE, [(34.0, 3.2, 0.7), (14.0, 1.8, 0.3)], seed + 203)
        pits = np.clip(-strata - 1.05, 0.0, 1.0)
        col = col * (1.0 + strata[..., None] * 0.05) * (1.0 - pits[..., None] * 0.24)
        height = (0.45 * strata + 0.25 * cloud - 1.15 * pits + 0.15 * fine).astype(np.float32)
        ao = np.clip(0.96 - pits * 0.22 - np.clip(-strata, 0, 1) * 0.04, 0.72, 1.0).astype(np.float32)
        rough = np.clip(base_rough + pits * 0.16 + cloud * 0.04, 0.42, 0.85).astype(np.float32)
    else:
        height = (0.35 * cloud + 0.25 * fine + 0.12 * fleck_mask_a - 0.10 * fleck_mask_b).astype(np.float32)
        ao = np.clip(0.98 - np.abs(cloud) * 0.03, 0.90, 1.0).astype(np.float32)
        rough = np.clip(base_rough + cloud * 0.045 - fleck_mask_a * 0.05, 0.28, 0.78).astype(np.float32)

    metal = np.zeros((SIZE, SIZE), dtype=np.float32)
    return col, height, ao, rough, metal


def apply_vertical_slats(
    col: np.ndarray, height: np.ndarray, ao: np.ndarray, rough: np.ndarray, metal: np.ndarray,
    num_slats: int = 8, groove_depth: float = 0.75, groove_darken: float = 0.42
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Turn any base material (wood, plastic, brushed metal, stone) into crisp architectural vertical slats/flutes."""
    x = np.linspace(0.0, num_slats, SIZE, endpoint=False)
    frac = x - np.floor(x)  # 0..1 within each slat
    # Smooth beveled slat profile: flat crown from 0.10..0.90, crisp chamfered dark groove near 0/1
    edge_dist = np.minimum(frac, 1.0 - frac)
    groove = np.clip(1.0 - edge_dist / 0.11, 0.0, 1.0)
    groove = groove * groove * (3.0 - 2.0 * groove)  # smoothstep
    g2d = np.broadcast_to(groove[None, :], (SIZE, SIZE)).astype(np.float32)

    # Subtle per-slat tonal variation for architectural realism
    slat_idx = np.floor(x).astype(int)
    rng = np.random.default_rng(777)
    slat_shifts = rng.uniform(-0.03, 0.03, size=num_slats).astype(np.float32)
    s_var = np.broadcast_to(slat_shifts[slat_idx][None, :], (SIZE, SIZE))

    s_col = col * (1.0 + s_var[..., None]) * (1.0 - g2d[..., None] * groove_darken)
    s_height = (height * 0.45 - g2d * groove_depth * 3.8).astype(np.float32)
    s_ao = np.clip(ao * (1.0 - g2d * 0.48), 0.45, 1.0).astype(np.float32)
    s_rough = np.clip(rough + g2d * 0.18, 0.15, 0.90).astype(np.float32)
    s_metal = metal * (1.0 - g2d * 0.35)
    return s_col, s_height, s_ao, s_rough, s_metal


# ---------------------------------------------------------------------------
# Transparent-Background Functional Badges (for Counter Front + Trash Doors)
# ---------------------------------------------------------------------------

def _draw_counter_badge(kind: str, out_path: Path) -> None:
    """Render crisp RGBA transparent-bg architectural medallion centered on counter front panel.
    Drawn on an exact 2.9062:1 physical-aspect canvas (matching prop_service_counter_base front UV)
    and resampled cleanly to 1024x512 so the circle renders 100.0% geometrically round in 3D!"""
    W_OUT, H_OUT = 1024, 512
    S = 2
    H = H_OUT * S
    W = int(round(H * 2.90625))  # exact 2.90625:1 physical aspect of mat_counter_front_panel
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    cx, cy = W // 2, H // 2
    r_outer = int(172 * S)
    r_ring = int(160 * S)
    r_inner = int(148 * S)

    # Soft drop shadow ring
    d.ellipse([cx - r_outer, cy - r_outer + 7 * S, cx + r_outer, cy + r_outer + 7 * S], fill=(12, 22, 28, 85))
    # Metallic/cream outer bezel
    d.ellipse([cx - r_ring, cy - r_ring, cx + r_ring, cy + r_ring], fill=(214, 206, 192, 255))

    if kind == "cafe":
        disc_col = (44, 108, 122, 255)   # refined architectural sea-teal
        icon_col = (232, 226, 214, 255)
    elif kind == "souvenir":
        disc_col = (48, 102, 134, 255)   # deep marine blue
        icon_col = (232, 226, 214, 255)
    else:  # burger
        disc_col = (168, 92, 54, 255)    # refined terracotta-amber
        icon_col = (236, 229, 216, 255)

    d.ellipse([cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner], fill=disc_col)

    if kind == "cafe":
        # Crisp modern coffee cup + saucer + two gentle steam waves
        d.rounded_rectangle([cx - 74 * S, cy + 50 * S, cx + 74 * S, cy + 66 * S], radius=8 * S, fill=icon_col)
        d.rounded_rectangle([cx - 58 * S, cy - 18 * S, cx + 44 * S, cy + 46 * S], radius=18 * S, fill=icon_col)
        d.rectangle([cx - 58 * S, cy - 18 * S, cx + 44 * S, cy + 10 * S], fill=icon_col)
        d.arc([cx + 26 * S, cy - 10 * S, cx + 76 * S, cy + 34 * S], start=-90, end=90, fill=icon_col, width=12 * S)
        for sx in (-22 * S, 10 * S):
            pts = [
                (cx + sx, cy - 32 * S),
                (cx + sx + 10 * S, cy - 54 * S),
                (cx + sx - 5 * S, cy - 74 * S),
                (cx + sx + 5 * S, cy - 92 * S),
            ]
            d.line(pts, fill=icon_col, width=10 * S, joint="curve")
    elif kind == "souvenir":
        # Crisp modern aquarium gift/shopping bag with small fish emblem
        d.arc([cx - 32 * S, cy - 90 * S, cx + 32 * S, cy - 22 * S], start=180, end=360, fill=icon_col, width=13 * S)
        bag_pts = [
            (cx - 64 * S, cy - 48 * S),
            (cx + 64 * S, cy - 48 * S),
            (cx + 72 * S, cy + 64 * S),
            (cx - 72 * S, cy + 64 * S),
        ]
        d.polygon(bag_pts, fill=icon_col)
        d.rounded_rectangle([cx - 72 * S, cy + 38 * S, cx + 72 * S, cy + 72 * S], radius=16 * S, fill=icon_col)
        d.ellipse([cx - 30 * S, cy - 8 * S, cx + 22 * S, cy + 32 * S], fill=disc_col)
        d.polygon([(cx + 14 * S, cy + 12 * S), (cx + 40 * S, cy - 6 * S), (cx + 40 * S, cy + 30 * S)], fill=disc_col)
        d.ellipse([cx - 18 * S, cy + 6 * S, cx - 8 * S, cy + 16 * S], fill=icon_col)
    else:  # burger
        # Clean iconic architectural fast-food burger silhouette
        d.pieslice([cx - 72 * S, cy - 76 * S, cx + 72 * S, cy + 20 * S], start=180, end=360, fill=icon_col)
        d.rounded_rectangle([cx - 72 * S, cy - 34 * S, cx + 72 * S, cy - 16 * S], radius=8 * S, fill=icon_col)
        for sx, sy in [(-28, -54), (0, -60), (28, -52)]:
            d.ellipse([cx + (sx - 6) * S, cy + (sy - 4) * S, cx + (sx + 6) * S, cy + (sy + 4) * S], fill=disc_col)
        d.rounded_rectangle([cx - 78 * S, cy - 2 * S, cx + 78 * S, cy + 24 * S], radius=12 * S, fill=icon_col)
        d.rounded_rectangle([cx - 70 * S, cy + 36 * S, cx + 70 * S, cy + 66 * S], radius=14 * S, fill=icon_col)

    out = img.resize((W_OUT, H_OUT), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_path, optimize=True)


def _draw_trash_badge(kind: str, out_path: Path) -> None:
    """Render crisp 512x512 RGBA transparent-bg modern museum waste pictogram."""
    W, H = 512, 512
    S = 2
    img = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    cx, cy = W * S // 2, int(H * S * 0.40)
    r = int(104 * S)
    # Clean architectural circular enamel medallion so it reads crisply on BOTH dark abyss & light plastic!
    if kind == "general":
        disc = (62, 74, 86, 245)
        fg = (232, 234, 236, 255)
    else:  # recycle
        disc = (42, 118, 126, 245)
        fg = (232, 238, 238, 255)

    d.ellipse([cx - r - 6 * S, cy - r - 6 * S, cx + r + 6 * S, cy + r + 6 * S], fill=(220, 224, 226, 230))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=disc)

    if kind == "general":
        # Minimal trash bin icon
        d.rounded_rectangle([cx - 42 * S, cy - 42 * S, cx + 42 * S, cy - 30 * S], radius=5 * S, fill=fg)
        d.rounded_rectangle([cx - 16 * S, cy - 54 * S, cx + 16 * S, cy - 40 * S], radius=4 * S, fill=fg)
        d.polygon([
            (cx - 36 * S, cy - 24 * S), (cx + 36 * S, cy - 24 * S),
            (cx + 28 * S, cy + 50 * S), (cx - 28 * S, cy + 50 * S),
        ], fill=fg)
        for lx in (-14 * S, 0, 14 * S):
            d.line([(cx + lx, cy - 10 * S), (cx + lx * 0.85, cy + 36 * S)], fill=disc, width=7 * S)
    else:
        # Clean 3-arrow recycle triangle
        rad = 44 * S
        for i in range(3):
            a0 = math.radians(-90 + i * 120 + 14)
            a1 = math.radians(-90 + (i + 1) * 120 - 14)
            p0 = (cx + math.cos(a0) * rad, cy + math.sin(a0) * rad)
            p1 = (cx + math.cos(a1) * rad, cy + math.sin(a1) * rad)
            d.line([p0, p1], fill=fg, width=12 * S)
            # Arrow head at p1
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            ln = math.hypot(dx, dy) + 1e-6
            ux, uy = dx / ln, dy / ln
            px, py = -uy, ux
            tip = (p1[0] + ux * 10 * S, p1[1] + uy * 10 * S)
            left = (p1[0] - ux * 14 * S + px * 15 * S, p1[1] - uy * 14 * S + py * 15 * S)
            right = (p1[0] - ux * 14 * S - px * 15 * S, p1[1] - uy * 14 * S - py * 15 * S)
            d.polygon([tip, left, right], fill=fg)

    out = img.resize((W, H), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_path, optimize=True)


# ---------------------------------------------------------------------------
# Build All 6 Hall-Matched Skins
# ---------------------------------------------------------------------------

def build_all_skins() -> None:
    SKINS_ROOT.mkdir(parents=True, exist_ok=True)
    BADGES_DIR.mkdir(parents=True, exist_ok=True)

    # 1. gallery_ash — Modern Japanese Coastal Art Gallery (smooth_gallery default, calibrated for daylight!)
    s1 = SKINS_ROOT / "gallery_ash"
    p_col, p_h, p_ao, p_r, p_m = make_straight_architectural_wood(
        base_hex="#b9a68c", grain_hex="#a18d71", pore_hex="#867258", base_rough=0.45, seed=101
    )
    _save_pbr(s1, "primary", p_col, p_h, normal_strength=0.44, ao=p_ao, rough=p_r, metal=p_m)
    sl_col, sl_h, sl_ao, sl_r, sl_m = apply_vertical_slats(
        *make_straight_architectural_wood("#b7a48a", "#9f8b6f", "#847056", 0.46, 102, horizontal=False),
        num_slats=10, groove_depth=0.72, groove_darken=0.38
    )
    _save_pbr(s1, "slat", sl_col, sl_h, normal_strength=0.75, ao=sl_ao, rough=sl_r, metal=sl_m)
    st_col, st_h, st_ao, st_r, st_m = make_honed_stone_terrazzo(
        "#beb8ac", "#a49d91", "#ccc6bc", base_rough=0.56, seed=103, fleck_density=0.012
    )
    _save_pbr(s1, "stone", st_col, st_h, normal_strength=0.32, ao=st_ao, rough=st_r, metal=st_m)
    fr_col, fr_h, fr_ao, fr_r, fr_m = make_brushed_metal(
        "#403c38", "#57524c", base_rough=0.32, base_metal=0.65, seed=104
    )
    _save_pbr(s1, "frame", fr_col, fr_h, normal_strength=0.30, ao=fr_ao, rough=fr_r, metal=fr_m)

    # 2. abyss_metal — Churaumi Deep Ocean Theater (smooth_abyss flagship hall!)
    s2 = SKINS_ROOT / "abyss_metal"
    p_col, p_h, p_ao, p_r, p_m = make_brushed_metal(
        "#253b52", "#355370", base_rough=0.30, base_metal=0.78, seed=201, vertical=False
    )
    _save_pbr(s2, "primary", p_col, p_h, normal_strength=0.36, ao=p_ao, rough=p_r, metal=p_m)
    sl_col, sl_h, sl_ao, sl_r, sl_m = apply_vertical_slats(
        *make_brushed_metal("#24394f", "#34506d", 0.32, 0.76, 202, vertical=True),
        num_slats=10, groove_depth=0.78, groove_darken=0.45
    )
    _save_pbr(s2, "slat", sl_col, sl_h, normal_strength=0.80, ao=sl_ao, rough=sl_r, metal=sl_m)
    st_col, st_h, st_ao, st_r, st_m = make_honed_stone_terrazzo(
        "#1f3145", "#2d4660", "#162433", base_rough=0.46, seed=203, fleck_density=0.010
    )
    _save_pbr(s2, "stone", st_col, st_h, normal_strength=0.32, ao=st_ao, rough=st_r, metal=st_m)
    fr_col, fr_h, fr_ao, fr_r, fr_m = make_brushed_metal(
        "#c9a76c", "#dfc28d", base_rough=0.25, base_metal=0.86, seed=204
    )
    _save_pbr(s2, "frame", fr_col, fr_h, normal_strength=0.26, ao=fr_ao, rough=fr_r, metal=fr_m)

    # 3. ocean_plastic — Glossy Molded Ocean-Blue ABS/HPL Plastic (ZERO wood grain! Clear plastic reflections!)
    s3 = SKINS_ROOT / "ocean_plastic"
    p_col, p_h, p_ao, p_r, p_m = make_glossy_molded_plastic(
        "#4c94ab", "#72b7cc", base_rough=0.20, seed=301
    )
    _save_pbr(s3, "primary", p_col, p_h, normal_strength=0.10, ao=p_ao, rough=p_r, metal=p_m)
    sl_col, sl_h, sl_ao, sl_r, sl_m = apply_vertical_slats(
        *make_glossy_molded_plastic("#529bb2", "#78bdd2", 0.21, 302),
        num_slats=10, groove_depth=0.68, groove_darken=0.28
    )
    _save_pbr(s3, "slat", sl_col, sl_h, normal_strength=0.62, ao=sl_ao, rough=sl_r, metal=sl_m)
    st_col, st_h, st_ao, st_r, st_m = make_glossy_molded_plastic(
        "#cfd9df", "#dce4e9", base_rough=0.24, seed=303
    )
    _save_pbr(s3, "stone", st_col, st_h, normal_strength=0.10, ao=st_ao, rough=st_r, metal=st_m)
    fr_col, fr_h, fr_ao, fr_r, fr_m = make_brushed_metal(
        "#c5ced4", "#dce3e8", base_rough=0.22, base_metal=0.90, seed=304
    )
    _save_pbr(s3, "frame", fr_col, fr_h, normal_strength=0.24, ao=fr_ao, rough=fr_r, metal=fr_m)

    # 4. sumida_walnut — Sumida Warm Roasted Walnut & Honed Stone + Satin Brass (smooth_sumida)
    s4 = SKINS_ROOT / "sumida_walnut"
    p_col, p_h, p_ao, p_r, p_m = make_straight_architectural_wood(
        base_hex="#6c4b34", grain_hex="#543825", pore_hex="#3c2618", base_rough=0.38, seed=401
    )
    _save_pbr(s4, "primary", p_col, p_h, normal_strength=0.46, ao=p_ao, rough=p_r, metal=p_m)
    sl_col, sl_h, sl_ao, sl_r, sl_m = apply_vertical_slats(
        *make_straight_architectural_wood("#6b4a33", "#523623", "#3a2517", 0.39, 402, horizontal=False),
        num_slats=10, groove_depth=0.76, groove_darken=0.44
    )
    _save_pbr(s4, "slat", sl_col, sl_h, normal_strength=0.78, ao=sl_ao, rough=sl_r, metal=sl_m)
    st_col, st_h, st_ao, st_r, st_m = make_honed_stone_terrazzo(
        "#7d766d", "#948c82", "#676058", base_rough=0.52, seed=403, fleck_density=0.015
    )
    _save_pbr(s4, "stone", st_col, st_h, normal_strength=0.34, ao=st_ao, rough=st_r, metal=st_m)
    fr_col, fr_h, fr_ao, fr_r, fr_m = make_brushed_metal(
        "#c8a56a", "#dec08a", base_rough=0.27, base_metal=0.84, seed=404
    )
    _save_pbr(s4, "frame", fr_col, fr_h, normal_strength=0.28, ao=fr_ao, rough=fr_r, metal=fr_m)

    # 5. ceramic_white — Coastal Mist-White Satin Baked Lacquer + Ice Limestone + Anodized Silver
    s5 = SKINS_ROOT / "ceramic_white"
    p_col, p_h, p_ao, p_r, p_m = make_glossy_molded_plastic(
        "#bcc6cc", "#cbd4da", base_rough=0.27, seed=501
    )
    _save_pbr(s5, "primary", p_col, p_h, normal_strength=0.08, ao=p_ao, rough=p_r, metal=p_m)
    sl_col, sl_h, sl_ao, sl_r, sl_m = apply_vertical_slats(
        *make_glossy_molded_plastic("#bac4ca", "#c8d2d8", 0.28, 502),
        num_slats=10, groove_depth=0.62, groove_darken=0.26
    )
    _save_pbr(s5, "slat", sl_col, sl_h, normal_strength=0.58, ao=sl_ao, rough=sl_r, metal=sl_m)
    st_col, st_h, st_ao, st_r, st_m = make_honed_stone_terrazzo(
        "#afc2cc", "#c7d6de", "#97adb8", base_rough=0.46, seed=503, fleck_density=0.012
    )
    _save_pbr(s5, "stone", st_col, st_h, normal_strength=0.28, ao=st_ao, rough=st_r, metal=st_m)
    fr_col, fr_h, fr_ao, fr_r, fr_m = make_brushed_metal(
        "#b4bec6", "#ccd4db", base_rough=0.28, base_metal=0.82, seed=504
    )
    _save_pbr(s5, "frame", fr_col, fr_h, normal_strength=0.26, ao=fr_ao, rough=fr_r, metal=fr_m)

    # 6. coral_terrazzo — Honed Coral Travertine Stone + Sand Limestone + Satin Rose-Bronze
    s6 = SKINS_ROOT / "coral_terrazzo"
    p_col, p_h, p_ao, p_r, p_m = make_honed_stone_terrazzo(
        "#c0b098", "#d1c3ad", "#a4937a", base_rough=0.62, seed=601, fleck_density=0.016, porous=True
    )
    _save_pbr(s6, "primary", p_col, p_h, normal_strength=0.48, ao=p_ao, rough=p_r, metal=p_m)
    sl_col, sl_h, sl_ao, sl_r, sl_m = apply_vertical_slats(
        *make_honed_stone_terrazzo("#bea98f", "#cfc0a8", "#9f8c72", 0.64, 602, fleck_density=0.012, porous=True),
        num_slats=10, groove_depth=0.72, groove_darken=0.36
    )
    _save_pbr(s6, "slat", sl_col, sl_h, normal_strength=0.76, ao=sl_ao, rough=sl_r, metal=sl_m)
    st_col, st_h, st_ao, st_r, st_m = make_honed_stone_terrazzo(
        "#cfc3af", "#ddd3c2", "#b7aa94", base_rough=0.58, seed=603, fleck_density=0.014, porous=True
    )
    _save_pbr(s6, "stone", st_col, st_h, normal_strength=0.38, ao=st_ao, rough=st_r, metal=st_m)
    fr_col, fr_h, fr_ao, fr_r, fr_m = make_brushed_metal(
        "#9d6d50", "#b88769", base_rough=0.32, base_metal=0.78, seed=604
    )
    _save_pbr(s6, "frame", fr_col, fr_h, normal_strength=0.28, ao=fr_ao, rough=fr_r, metal=fr_m)

    # Functional transparent badges
    _draw_counter_badge("cafe", BADGES_DIR / "badge_cafe.png")
    _draw_counter_badge("souvenir", BADGES_DIR / "badge_souvenir.png")
    _draw_counter_badge("burger", BADGES_DIR / "badge_burger.png")
    _draw_trash_badge("general", BADGES_DIR / "badge_trash_general.png")
    _draw_trash_badge("recycle", BADGES_DIR / "badge_trash_recycle.png")

    # Contact sheet for visual QA
    skins = ["gallery_ash", "abyss_metal", "ocean_plastic", "sumida_walnut", "ceramic_white", "coral_terrazzo"]
    slots = ["primary", "slat", "stone", "frame"]
    cell = 160
    pad = 12
    sheet = Image.new("RGB", (pad + len(slots) * (cell + pad), pad + len(skins) * (cell + pad) + 180), (28, 32, 38))
    dr = ImageDraw.Draw(sheet)
    for r_i, sk in enumerate(skins):
        for c_i, sl in enumerate(slots):
            im = Image.open(SKINS_ROOT / sk / f"{sl}_albedo.png").resize((cell, cell), Image.Resampling.LANCZOS)
            x0 = pad + c_i * (cell + pad)
            y0 = pad + r_i * (cell + pad)
            sheet.paste(im, (x0, y0))
            dr.rectangle([x0, y0, x0 + 140, y0 + 18], fill=(14, 18, 24))
            dr.text((x0 + 4, y0 + 3), f"{sk[:11]}/{sl}", fill=(235, 240, 244))
    # Paste 5 badges along bottom row
    by = pad + len(skins) * (cell + pad) + 8
    badge_files = ["badge_cafe.png", "badge_souvenir.png", "badge_burger.png", "badge_trash_general.png", "badge_trash_recycle.png"]
    for bi, bf in enumerate(badge_files):
        bm = Image.open(BADGES_DIR / bf).convert("RGBA")
        bg = Image.new("RGBA", (128, 128), (52, 62, 74, 255))
        bm.thumbnail((124, 124), Image.Resampling.LANCZOS)
        bg.alpha_composite(bm, ((128 - bm.width) // 2, (128 - bm.height) // 2))
        sheet.paste(bg.convert("RGB"), (pad + bi * 136, by))

    SCRATCH_PREVIEW.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(SCRATCH_PREVIEW)
    total_kb = sum(p.stat().st_size for p in SKINS_ROOT.rglob("*.png")) / 1024.0
    print(f"[OK] Built 6 full-PBR skins + 5 badges under {SKINS_ROOT} ({total_kb:.1f} KB total)")
    print(f"[OK] Contact sheet: {SCRATCH_PREVIEW}")


if __name__ == "__main__":
    build_all_skins()
