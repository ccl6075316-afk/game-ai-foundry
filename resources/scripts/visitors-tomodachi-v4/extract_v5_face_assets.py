#!/usr/bin/env python3
"""
Extracts & aligns approved Nintendo Switch-style v5 facial art sheets into 512x512 RGBA PNGs
calibrated strictly to tomodachi_face_mask.gdshader golden UV lines:
  - Brows : center_y = 0.254 (130 px), pure white RGB + smooth alpha (tinted by hair color in shader!)
  - Eyes  : center_y = 0.484 (248 px), exterior flood-fill preserving opaque white sclera & highlights,
            white-decontaminated anti-aliased lashes (ZERO white fringe, ZERO brow bleed!)
  - Blush : center_y = 0.652 (334 px), watercolor color-distance alpha matte
  - Mouth : center_y = 0.852 (436 px), opaque white teeth preserved on open mouths
  - Beard : mustache above mouth (y=386 px), goatee/circle framing mouth (y=436 px), white RGB + alpha
"""
from collections import deque
import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

ART_DIR = Path("/Users/czl/.gemini/antigravity/brain/c5097aeb-5eed-4e7c-8202-65f54f7ed705")
EYES_SHEET = ART_DIR / "mii_eyes_sprite_sheet_v2_1798087451573.jpg"
PARTS_SHEET = ART_DIR / "facial_components_asset_sheet_1798085020459.jpg"
OUT_TEX = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4/textures")
QA_OUT = ART_DIR / "scratch" / "v5_extracted_qa_sheet.png"

CANVAS = 512


def find_segments(mask_1d: np.ndarray, min_gap: int = 16, min_len: int = 4):
    idx = np.where(mask_1d)[0]
    if len(idx) == 0:
        return []
    out = []
    s = int(idx[0])
    prev = int(idx[0])
    for v in idx[1:]:
        v = int(v)
        if v - prev > min_gap:
            if prev - s + 1 >= min_len:
                out.append((s, prev))
            s = v
        prev = v
    if prev - s + 1 >= min_len:
        out.append((s, prev))
    return out


def strip_top_brow(rgb_crop: np.ndarray) -> np.ndarray:
    """v2 bold Tomodachi Mii eye sheet has ZERO eyebrows — return crop directly!"""
    return rgb_crop


def flood_exterior(passable: np.ndarray) -> np.ndarray:
    """4-connected flood-fill from image border on boolean `passable` mask."""
    h, w = passable.shape
    vis = np.zeros((h, w), dtype=bool)
    q = deque()
    for x in range(w):
        if passable[0, x] and not vis[0, x]:
            vis[0, x] = True; q.append((0, x))
        if passable[h - 1, x] and not vis[h - 1, x]:
            vis[h - 1, x] = True; q.append((h - 1, x))
    for y in range(h):
        if passable[y, 0] and not vis[y, 0]:
            vis[y, 0] = True; q.append((y, 0))
        if passable[y, w - 1] and not vis[y, w - 1]:
            vis[y, w - 1] = True; q.append((y, w - 1))
    while q:
        cy, cx = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < h and 0 <= nx < w and passable[ny, nx] and not vis[ny, nx]:
                vis[ny, nx] = True
                q.append((ny, nx))
    return vis


def dilate_mask(mask: np.ndarray, radius: int = 2) -> np.ndarray:
    im = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    for _ in range(radius):
        im = im.filter(ImageFilter.MaxFilter(3))
    return np.array(im) > 127


def erode_mask(mask: np.ndarray, radius: int = 2) -> np.ndarray:
    im = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    for _ in range(radius):
        im = im.filter(ImageFilter.MinFilter(3))
    return np.array(im) > 127


def remove_tiny_specks(alpha_mask: np.ndarray, min_pixels: int = 8) -> np.ndarray:
    """Removes isolated 1-7px stray JPEG/shadow specks while keeping delicate lashes & laugh crinkles."""
    h, w = alpha_mask.shape
    vis = np.zeros((h, w), dtype=bool)
    keep = np.zeros((h, w), dtype=bool)
    for y in range(h):
        for x in range(w):
            if alpha_mask[y, x] and not vis[y, x]:
                comp = []
                q = deque([(y, x)])
                vis[y, x] = True
                while q:
                    cy, cx = q.popleft()
                    comp.append((cy, cx))
                    for dy in (-1, 0, 1):
                        for dx in (-1, 0, 1):
                            if dy == 0 and dx == 0:
                                continue
                            ny, nx = cy + dy, cx + dx
                            if 0 <= ny < h and 0 <= nx < w and alpha_mask[ny, nx] and not vis[ny, nx]:
                                vis[ny, nx] = True
                                q.append((ny, nx))
                if len(comp) >= min_pixels:
                    for cy, cx in comp:
                        keep[cy, cx] = True
    return keep


def extract_eye_rgba(rgb_raw: np.ndarray, is_stroke_only: bool = False) -> Image.Image:
    """
    Extracts a single illustrated eye into crisp RGBA:
      - Preserves 100% opaque white sclera & glossy highlights inside eye boundary
      - Removes white background & faint outer beige shadow cleanly
      - Decontaminates white fringe around dark lashes!
    """
    # Pad 4px white border so exterior flood-fill always reaches around all edges
    pad = 4
    rgb = np.pad(rgb_raw, ((pad, pad), (pad, pad), (0, 0)), mode="constant", constant_values=255).astype(np.float32)
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    chroma = rgb.max(axis=2) - rgb.min(axis=2)

    if is_stroke_only:
        # Pure brush strokes (^ ^, > <)
        a = np.clip((242.0 - lum) / 145.0, 0.0, 1.0)
        # Smooth out tiny JPEG compression specks near white
        a = np.where(a < 0.05, 0.0, a)
        out_rgb = np.clip((rgb - (1.0 - a[:, :, None]) * 255.0) / np.maximum(a[:, :, None], 0.12), 0.0, 255.0)
        rgba = np.concatenate([out_rgb, a[:, :, None] * 255.0], axis=2).astype(np.uint8)
        return Image.fromarray(rgba, mode="RGBA")

    # Build cavity barrier:
    # For authentic Nintendo Mii eyes (many have open bottom lids without a black lower rim!),
    # draw a temporary horizontal closing chord between the left & right lower tips of the eyelid
    # strictly on `barrier` so exterior flood-fill NEVER leaks up into the white sclera!
    h_p, w_p = lum.shape
    ys_grid = np.arange(h_p)[:, None]
    bar_raw = (lum < 155.0) | (chroma > 30.0)
    barrier = dilate_mask(bar_raw, radius=1)
    # Close open bottom eye arch cleanly on `barrier` using convex bottom rim of dark eye pixels
    eye_ys, eye_xs = np.where(bar_raw)
    if len(eye_xs) > 10:
        # Find leftmost & rightmost lower eye corners and seal the bottom ellipse arc lightly on barrier
        x_min, x_max = int(eye_xs.min()), int(eye_xs.max())
        y_bot = int(np.percentile(eye_ys, 92))
        y_mid = int(np.percentile(eye_ys, 55))
        # Seal bottom arc cleanly across full width [x_min .. x_max] so even flat-topped eyes (cool_almond) keep 100% opaque white sclera!
        for cx in range(x_min, x_max + 1):
            col_ys = np.where(bar_raw[:, cx])[0]
            if len(col_ys) > 0:
                u_x = (cx - 0.5 * (x_min + x_max)) / max(1.0, 0.5 * (x_max - x_min))
                arc_y = int(round(y_mid + (y_bot - y_mid) * math.sqrt(max(0.0, 1.0 - u_x * u_x))))
                if 0 <= arc_y < h_p:
                    barrier[arc_y, cx] = True
                    if arc_y + 1 < h_p:
                        barrier[arc_y + 1, cx] = True
                    # Connect outer left/right corners vertically from upper lid down to arc_y
                    if cx <= x_min + 2 or cx >= x_max - 2:
                        top_y = int(col_ys[0])
                        barrier[top_y:arc_y + 1, cx] = True

    exterior_dil = flood_exterior(~barrier)
    inside_core = erode_mask(~exterior_dil, radius=1)
    # Never allow white pixels ABOVE the dark upper-lash arch!
    thick_lash = lum < 120.0
    for cx in range(w_p):
        lash_ys = np.where(thick_lash[:, cx])[0]
        if len(lash_ys) > 0:
            inside_core[:int(lash_ys[0]), cx] = False
        else:
            inside_core[:, cx] = False
    raw_bg = flood_exterior((lum > 236.0) & (chroma < 16.0))

    # Alpha calculation:
    # 1. Strictly inside cavity (sclera + iris + highlights): 100% opaque!
    # 2. Outer lashes/lid strokes: smooth anti-aliased luminance/chroma alpha with white fringe removed!
    stroke_a = np.clip((228.0 - lum) / 118.0, 0.0, 1.0)
    color_a = np.clip((chroma - 22.0) / 36.0, 0.0, 1.0)
    ext_a = np.maximum(stroke_a, color_a)
    ext_a = np.where(raw_bg, 0.0, ext_a)
    ext_a = np.where(ext_a < 0.10, 0.0, ext_a)

    alpha = np.where(inside_core, 1.0, ext_a)
    # Clean any tiny stray outer specks (e.g. 1-5px brow/lid dust)
    valid = remove_tiny_specks(alpha > 0.05, min_pixels=8)
    alpha = np.where(valid, alpha, 0.0)

    out_rgb = rgb.copy()
    edge_mask = (~inside_core) & (alpha > 0.01) & (alpha < 0.995)
    out_rgb[edge_mask] = np.clip(
        (rgb[edge_mask] - (1.0 - alpha[edge_mask, None]) * 255.0) / np.maximum(alpha[edge_mask, None], 0.16),
        0.0, 255.0
    )
    rgba = np.concatenate([out_rgb, alpha[:, :, None] * 255.0], axis=2).astype(np.uint8)
    # Crop back tight to non-transparent bbox
    im = Image.fromarray(rgba, mode="RGBA")
    bb = im.getbbox()
    return im.crop(bb) if bb else im


def extract_tintable_ink_rgba(rgb_raw: np.ndarray, lum_hi: float = 240.0, lum_span: float = 140.0) -> Image.Image:
    """Extracts monochrome ink (brows, beards, freckles) as pure white RGB + smooth alpha for shader tinting!"""
    rgb = rgb_raw.astype(np.float32)
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    a = np.clip((lum_hi - lum) / lum_span, 0.0, 1.0)
    a = np.where(a < 0.05, 0.0, a)
    rgba = np.zeros((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    rgba[:, :, 0:3] = 255
    rgba[:, :, 3] = (a * 255.0).astype(np.uint8)
    im = Image.fromarray(rgba, mode="RGBA")
    bb = im.getbbox()
    return im.crop(bb) if bb else im


def extract_mouth_rgba(rgb_raw: np.ndarray, has_white_teeth: bool = False, is_lips: bool = False) -> Image.Image:
    pad = 4
    rgb = np.pad(rgb_raw, ((pad, pad), (pad, pad), (0, 0)), mode="constant", constant_values=255).astype(np.float32)
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    chroma = rgb.max(axis=2) - rgb.min(axis=2)

    if has_white_teeth:
        ink_or_col = (lum < 210.0) | (chroma > 22.0)
        barrier = dilate_mask(ink_or_col, radius=1)
        inside = erode_mask(~flood_exterior(~barrier), radius=1)
        ext_a = np.maximum(np.clip((236.0 - lum) / 130.0, 0.0, 1.0), np.clip((chroma - 18.0) / 36.0, 0.0, 1.0))
        ext_a = np.where(ext_a < 0.06, 0.0, ext_a)
        alpha = np.where(inside, 1.0, ext_a)
        out_rgb = rgb.copy()
        em = (~inside) & (alpha > 0.01) & (alpha < 0.995)
        out_rgb[em] = np.clip((rgb[em] - (1.0 - alpha[em, None]) * 255.0) / np.maximum(alpha[em, None], 0.16), 0.0, 255.0)
    elif is_lips:
        # Soft coral lips on white: color distance from pure white!
        dist_w = np.linalg.norm(255.0 - rgb, axis=2)
        alpha = np.clip((dist_w - 14.0) / 88.0, 0.0, 1.0)
        alpha = np.where(alpha < 0.04, 0.0, alpha)
        out_rgb = np.clip((rgb - (1.0 - alpha[:, :, None]) * 255.0) / np.maximum(alpha[:, :, None], 0.18), 0.0, 255.0)
    else:
        # Crisp line mouths
        alpha = np.clip((242.0 - lum) / 145.0, 0.0, 1.0)
        alpha = np.where(alpha < 0.05, 0.0, alpha)
        out_rgb = np.clip((rgb - (1.0 - alpha[:, :, None]) * 255.0) / np.maximum(alpha[:, :, None], 0.14), 0.0, 255.0)

    rgba = np.concatenate([out_rgb, alpha[:, :, None] * 255.0], axis=2).astype(np.uint8)
    im = Image.fromarray(rgba, mode="RGBA")
    bb = im.getbbox()
    return im.crop(bb) if bb else im


def extract_watercolor_rgba(rgb_raw: np.ndarray, boost: float = 1.15) -> Image.Image:
    """Clean airy watercolor matte for soft pink cheek blush & Switch /// blush!"""
    rgb = rgb_raw.astype(np.float32)
    # Distance from white (soft rosy tint has high R, lower G/B)
    max_diff = (255.0 - rgb).max(axis=2)
    a = np.clip((max_diff - 6.0) / 105.0 * boost, 0.0, 0.92)
    a = np.where(a < 0.03, 0.0, a)
    out_rgb = np.clip((rgb - (1.0 - a[:, :, None]) * 255.0) / np.maximum(a[:, :, None], 0.22), 0.0, 255.0)
    rgba = np.concatenate([out_rgb, a[:, :, None] * 255.0], axis=2).astype(np.uint8)
    im = Image.fromarray(rgba, mode="RGBA")
    bb = im.getbbox()
    return im.crop(bb) if bb else im


def place_pair_on_canvas(left_im: Image.Image, right_im: Image.Image, center_y: int, half_dx: int, target_w: int, max_h: int) -> Image.Image:
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    # Preserve exact left/right aspect & shared scale
    base_w = max(left_im.width, right_im.width)
    base_h = max(left_im.height, right_im.height)
    sc = min(target_w / max(1, base_w), max_h / max(1, base_h))
    for side_im, cx in ((left_im, CANVAS // 2 - half_dx), (right_im, CANVAS // 2 + half_dx)):
        nw = max(2, int(round(side_im.width * sc)))
        nh = max(2, int(round(side_im.height * sc)))
        rs = side_im.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas.alpha_composite(rs, (cx - nw // 2, center_y - nh // 2))
    return canvas


def place_single_on_canvas(item_im: Image.Image, center_y: int, target_w: int, max_h: int) -> Image.Image:
    canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    sc = min(target_w / max(1, item_im.width), max_h / max(1, item_im.height))
    nw = max(2, int(round(item_im.width * sc)))
    nh = max(2, int(round(item_im.height * sc)))
    rs = item_im.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas.alpha_composite(rs, (CANVAS // 2 - nw // 2, center_y - nh // 2))
    return canvas


def main():
    OUT_TEX.mkdir(parents=True, exist_ok=True)
    qa_tiles = []  # (label, PIL.Image RGBA)

    # =========================================================================
    # 1. EXTRACT ALL 12 ILLUSTRATED SWITCH EYE PAIRS
    # =========================================================================
    eyes_img = np.array(Image.open(EYES_SHEET).convert("RGB"))
    nonwhite = eyes_img.min(axis=2) < 238
    row_bands = find_segments(nonwhite.any(axis=1), min_gap=25)
    assert len(row_bands) == 4, f"Expected 4 eye rows, got {len(row_bands)}"

    # Authentic Nintendo Switch Tomodachi Life bold eye sizing (+38% larger -> ~78% face span!)
    # (row, pair_idx, out_names, is_stroke_only, target_w, max_h, half_dx)
    eye_specs = [
        (0, 0, ["eyes_classic_cute"],                     False, 162, 108, 124),
        (0, 1, ["eyes_tsubura_dot", "eyes_surprised_wide"], False, 142, 114, 120),
        (0, 2, ["eyes_droopy_gentle", "eyes_hazel_gentle"], False, 154, 102, 122),
        (1, 0, ["eyes_cool_almond", "eyes_cat_sharp"],    False, 158, 86,  124),
        (1, 1, ["eyes_bean_dot", "eyes_minimal_dot"],     False,  76, 98,  112),
        (1, 2, ["eyes_sapphire_western", "eyes_bright_sparkle"], False, 158, 106, 122),
        (2, 0, ["eyes_emerald_western"],                  False, 162, 108, 124),
        (2, 1, ["eyes_elder_warm", "eyes_drowsy_half", "eyes_sleepy_line"], False, 160, 88, 124),
        (2, 2, ["eyes_happy_arc"],                        True,  140, 74,  122),
        (3, 0, ["eyes_star_sparkle"],                     False, 146, 120, 120),
        (3, 1, ["eyes_heart_love"],                       False, 146, 120, 120),
        (3, 2, ["eyes_tight_xd"],                         True,  128, 88,  120),
    ]

    for r_i, p_i, names, stroke_only, tw, mh, hdx in eye_specs:
        y0, y1 = row_bands[r_i]
        cols = find_segments(nonwhite[y0:y1 + 1, :].any(axis=0), min_gap=18)
        assert len(cols) == 6, f"Row {r_i} expected 6 eyes, got {len(cols)}"
        lx0, lx1 = cols[p_i * 2]
        rx0, rx1 = cols[p_i * 2 + 1]
        pad = 3
        l_crop = strip_top_brow(eyes_img[max(0, y0 - pad):y1 + pad, max(0, lx0 - pad):lx1 + pad])
        r_crop = strip_top_brow(eyes_img[max(0, y0 - pad):y1 + pad, max(0, rx0 - pad):rx1 + pad])
        l_rgba = extract_eye_rgba(l_crop, is_stroke_only=stroke_only)
        r_rgba = extract_eye_rgba(r_crop, is_stroke_only=stroke_only)
        for nm in names:
            use_tw = int(tw * 1.10) if nm == "eyes_surprised_wide" else tw
            use_mh = int(mh * 1.12) if nm == "eyes_surprised_wide" else mh
            canvas = place_pair_on_canvas(l_rgba, r_rgba, center_y=246, half_dx=hdx, target_w=use_tw, max_h=use_mh)
            canvas.save(OUT_TEX / f"{nm}.png")
            print(f"EXTRACTED EYE: {nm}.png")
        qa_tiles.append((names[0], place_pair_on_canvas(l_rgba, r_rgba, center_y=246, half_dx=hdx, target_w=tw, max_h=mh)))

    # =========================================================================
    # 2. EXTRACT BROWS (TIGHT RIGHT ABOVE EYES y=172!), MOUTHS (COMPACT y=414!), BLUSH, FRECKLES & BEARDS
    # =========================================================================
    parts_img = np.array(Image.open(PARTS_SHEET).convert("RGB"))
    p_nw = parts_img.min(axis=2) < 238
    p_rows = find_segments(p_nw.any(axis=1), min_gap=25)
    assert len(p_rows) == 4, f"Expected 4 part rows, got {len(p_rows)}"

    # Row 0: 6 pairs of eyebrows hugging right above the eyes (y=172 -> authentic Tomodachi tight brow gap!)
    by0, by1 = p_rows[0]
    b_cols = find_segments(p_nw[by0:by1 + 1, :].any(axis=0), min_gap=18)
    assert len(b_cols) == 12, f"Expected 12 brows, got {len(b_cols)}"
    brow_names = ["brows_arched", "brows_flat_cool", "brows_thick", "brows_soft_droop", "brows_short_cute", "brows_elder_bushy"]
    for i, nm in enumerate(brow_names):
        lx0, lx1 = b_cols[i * 2]
        rx0, rx1 = b_cols[i * 2 + 1]
        l_b = extract_tintable_ink_rgba(parts_img[by0 - 3:by1 + 4, lx0 - 3:lx1 + 4])
        r_b = extract_tintable_ink_rgba(parts_img[by0 - 3:by1 + 4, rx0 - 3:rx1 + 4])
        tw = 104 if nm == "brows_short_cute" else 138
        canvas = place_pair_on_canvas(l_b, r_b, center_y=172, half_dx=122, target_w=tw, max_h=54)
        canvas.save(OUT_TEX / f"{nm}.png")
        print(f"EXTRACTED BROW: {nm}.png")
        if i in (0, 2, 5):
            qa_tiles.append((nm, canvas))

    # Row 1: 6 everyday mouths (bolder & slightly higher y=414 for compact Tomodachi face triangle!)
    my0, my1 = p_rows[1]
    m_cols = find_segments(p_nw[my0:my1 + 1, :].any(axis=0), min_gap=20)
    assert len(m_cols) == 6, f"Expected 6 everyday mouths, got {len(m_cols)}"
    mouth1_specs = [
        (0, "mouth_smile_line", False, False, 152, 68),
        (1, "mouth_smirk",      False, False, 140, 64),
        (2, "mouth_cat_w",      False, False, 134, 58),
        (3, "mouth_coral_lips", False, True,  150, 74),
        (4, "mouth_tiny_flat",  False, False, 118, 48),
        (5, "mouth_pout_mini",  False, False,  96, 50),
    ]
    for ci, nm, teeth, lips, tw, mh in mouth1_specs:
        mx0, mx1 = m_cols[ci]
        m_im = extract_mouth_rgba(parts_img[my0 - 4:my1 + 5, mx0 - 4:mx1 + 5], has_white_teeth=teeth, is_lips=lips)
        canvas = place_single_on_canvas(m_im, center_y=414, target_w=tw, max_h=mh)
        canvas.save(OUT_TEX / f"{nm}.png")
        print(f"EXTRACTED MOUTH: {nm}.png")
        if ci in (0, 2, 3):
            qa_tiles.append((nm, canvas))

    # Row 2: 4 expressive open mouths (bold Tomodachi reactions!)
    oy0, oy1 = p_rows[2]
    o_cols = find_segments(p_nw[oy0:oy1 + 1, :].any(axis=0), min_gap=20)
    assert len(o_cols) == 4, f"Expected 4 open mouths, got {len(o_cols)}"
    mouth2_specs = [
        (0, ["mouth_happy_grin"],            True,  166, 98),
        (1, ["mouth_big_laugh"],             True,  184, 114),
        (2, ["mouth_open_o", "mouth_whistle_o"], True, 92, 98),
        (3, ["mouth_wavy_uh"],               True,  154, 86),
    ]
    for ci, names, teeth, tw, mh in mouth2_specs:
        ox0, ox1 = o_cols[ci]
        m_im = extract_mouth_rgba(parts_img[oy0 - 4:oy1 + 5, ox0 - 4:ox1 + 5], has_white_teeth=teeth)
        for nm in names:
            use_tw = int(tw * 0.78) if nm == "mouth_whistle_o" else tw
            use_mh = int(mh * 0.78) if nm == "mouth_whistle_o" else mh
            canvas = place_single_on_canvas(m_im, center_y=414, target_w=use_tw, max_h=use_mh)
            canvas.save(OUT_TEX / f"{nm}.png")
            print(f"EXTRACTED OPEN MOUTH: {nm}.png")
        qa_tiles.append((names[0], place_single_on_canvas(m_im, center_y=414, target_w=tw, max_h=mh)))

    # Row 3: Blush, Slash Blush, Freckles, Mustache, Goatee
    fy0, fy1 = p_rows[3]
    f_cols = find_segments(p_nw[fy0:fy1 + 1, :].any(axis=0), min_gap=18)
    assert len(f_cols) == 8, f"Expected 8 row-3 items, got {len(f_cols)}"

    bl_l = extract_watercolor_rgba(parts_img[fy0 - 4:fy1 + 5, f_cols[0][0] - 4:f_cols[0][1] + 5], boost=1.35)
    bl_r = extract_watercolor_rgba(parts_img[fy0 - 4:fy1 + 5, f_cols[1][0] - 4:f_cols[1][1] + 5], boost=1.35)
    c_bl = place_pair_on_canvas(bl_l, bl_r, center_y=328, half_dx=154, target_w=134, max_h=86)
    c_bl.save(OUT_TEX / "fx_blush_soft.png")
    qa_tiles.append(("fx_blush_soft", c_bl))

    sl_l = extract_watercolor_rgba(parts_img[fy0 - 4:fy1 + 5, f_cols[2][0] - 4:f_cols[2][1] + 5], boost=1.45)
    sl_r = extract_watercolor_rgba(parts_img[fy0 - 4:fy1 + 5, f_cols[3][0] - 4:f_cols[3][1] + 5], boost=1.45)
    c_sl = place_pair_on_canvas(sl_l, sl_r, center_y=328, half_dx=154, target_w=136, max_h=88)
    c_sl.save(OUT_TEX / "fx_blush_slashes.png")
    qa_tiles.append(("fx_blush_slashes", c_sl))

    fr_l = extract_tintable_ink_rgba(parts_img[fy0 - 4:fy1 + 5, f_cols[4][0] - 4:f_cols[4][1] + 5], lum_hi=246.0, lum_span=95.0)
    fr_r = extract_tintable_ink_rgba(parts_img[fy0 - 4:fy1 + 5, f_cols[5][0] - 4:f_cols[5][1] + 5], lum_hi=246.0, lum_span=95.0)
    c_fr = place_pair_on_canvas(fr_l, fr_r, center_y=324, half_dx=142, target_w=118, max_h=82)
    c_fr.save(OUT_TEX / "detail_freckles.png")

    mu = extract_tintable_ink_rgba(parts_img[fy0 - 4:fy1 + 5, f_cols[6][0] - 4:f_cols[6][1] + 5])
    c_mu = place_single_on_canvas(mu, center_y=374, target_w=215, max_h=84)
    c_mu.save(OUT_TEX / "beard_mustache_classic.png")

    gt = extract_tintable_ink_rgba(parts_img[fy0 - 4:fy1 + 5, f_cols[7][0] - 4:f_cols[7][1] + 5])
    c_gt = place_single_on_canvas(gt, center_y=414, target_w=204, max_h=148)
    c_gt.save(OUT_TEX / "beard_trimmed_circle.png")
    c_gt.save(OUT_TEX / "beard_goatee.png")
    print("EXTRACTED BLUSH/FRECKLES/BEARDS OK")

    # =========================================================================
    # 3. BUILD VISUAL QA CONTACT SHEET (PEACH SKIN TOP HALF + DARK NAVY BOTTOM HALF!)
    # =========================================================================
    cols_n = 5
    rows_n = (len(qa_tiles) + cols_n - 1) // cols_n
    cell = 240
    sheet = Image.new("RGB", (cols_n * cell, rows_n * cell), (244, 204, 168))
    for idx, (lbl, im_rgba) in enumerate(qa_tiles):
        r, c = divmod(idx, cols_n)
        # Split background: left peach skin (#F4CCA8), right dark deep-sea (#1C2A3E) to expose ANY white halo!
        bg = Image.new("RGBA", (cell, cell), (244, 204, 168, 255))
        dark = Image.new("RGBA", (cell // 2, cell), (28, 42, 62, 255))
        bg.paste(dark, (cell // 2, 0))
        # Crop tight around the active band so it fills the QA tile nicely
        bb = im_rgba.getbbox()
        if bb:
            crop = im_rgba.crop((max(0, bb[0] - 16), max(0, bb[1] - 16), min(CANVAS, bb[2] + 16), min(CANVAS, bb[3] + 16)))
            crop.thumbnail((cell - 16, cell - 16), Image.Resampling.LANCZOS)
            bg.alpha_composite(crop, ((cell - crop.width) // 2, (cell - crop.height) // 2))
        sheet.paste(bg.convert("RGB"), (c * cell, r * cell))
    QA_OUT.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(QA_OUT)
    print("QA_SHEET_SAVED:", QA_OUT)


if __name__ == "__main__":
    main()
