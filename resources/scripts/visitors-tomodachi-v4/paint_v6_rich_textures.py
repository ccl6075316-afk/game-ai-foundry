#!/usr/bin/env python3
"""
High-Craft 2x-Supersampled (2048 -> 1024 Lanczos) Nintendo Switch 'Tomodachi Life' Texture Painter (V6.2)
Generates rich, tactile, tailored Switch-grade garment & shoe textures:
  - Subtle woven fabric grain (wool suiting, knit ribbing, cotton jersey, denim twill, chino weave)
  - Authentic garment construction (notched blazer lapels, welt pockets, stitching, buttons, fly/pockets,
    layered botanical floral garden illustration, soft cloth folds & ambient occlusion)
  - Dedicated 1024x1024 UV-mapped shoe textures:
      1. v6_shoe_loafer.png   — Moccasin U-apron stitched oat-suede penny loafer + welt sole
      2. v6_shoe_maryjane.png — Forest-green polka-dot ballet flat + piped trim + dainty toe bow
      3. v6_shoe_sneaker.png  — Cobalt canvas skate sneaker + eyelets + crisscross laces + tongue tag + foxing stripe
"""
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

OUT_DIR = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4/v6_exp")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Paint at 2048x2048 then Lanczos-downsample to 1024x1024 for buttery anti-aliased Nintendo crispness!
S = 2048
FINAL_S = 1024
X_BODY_MAX = 1276   # u = 0.623
X_FRONT = 634       # u = 0.310 (exact dead front of torso & trousers!)
Y_SPLIT = 1064      # v = 0.480 (top garment bottom / bottom garment top)


def save_supersampled(img: Image.Image, fname: str):
    out = img.convert("RGB").resize((FINAL_S, FINAL_S), Image.Resampling.LANCZOS)
    out.save(OUT_DIR / fname, optimize=True)


def add_weave_noise(img: Image.Image, box, amp=6, mode="weave", seed=42):
    """Adds subtle tactile Nintendo cloth weave/knit/twill grain within box (x0,y0,x1,y1)."""
    rng = random.Random(seed)
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    # Tile a fast 32x32 procedural fabric pattern for crisp uniform textile weave!
    tile = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    tp = tile.load()
    for ty in range(32):
        for tx in range(32):
            if mode == "twill":
                d = ((tx + ty) % 6)
                v = amp if d < 2 else (-amp if d == 4 else 0)
            elif mode == "knit":
                # Subtle V-stitch vertical knit ribs
                rib = math.sin(tx * math.pi * 2.0 / 8.0)
                row = math.sin((ty + (tx % 8) * 0.5) * math.pi * 2.0 / 8.0)
                v = int(amp * (0.65 * rib + 0.35 * row))
            elif mode == "suede":
                v = rng.randint(-amp, amp)
            else:  # woven wool/canvas
                v = amp if ((tx // 2 + ty // 2) % 2 == 0) else -amp
                v += rng.randint(-2, 2)
            if v >= 0:
                tp[tx, ty] = (255, 255, 255, min(255, v * 3))
            else:
                tp[tx, ty] = (20, 18, 24, min(255, (-v) * 3))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for oy in range(0, h, 32):
        for ox in range(0, w, 32):
            ov.paste(tile, (ox, oy))
    base_rgba = img.convert("RGBA")
    region = base_rgba.crop(box)
    comp = Image.alpha_composite(region, ov)
    base_rgba.paste(comp, (x0, y0))
    return base_rgba.convert("RGB")


def draw_dashed_line(dr, p0, p1, color, width=3, dash=14, gap=10):
    x0, y0 = p0
    x1, y1 = p1
    dist = math.hypot(x1 - x0, y1 - y0)
    if dist < 1:
        return
    dx, dy = (x1 - x0) / dist, (y1 - y0) / dist
    cur = 0.0
    while cur < dist:
        e = min(dist, cur + dash)
        dr.line([(x0 + dx * cur, y0 + dy * cur), (x0 + dx * e, y0 + dy * e)], fill=color, width=width)
        cur += dash + gap


def add_garment_ao(img: Image.Image):
    """Adds soft warm Nintendo chin-on-collar shadow, waist under-hem AO, and subtle vertical side-drape depth."""
    ov = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    # 1. Warm chin-on-collar shadow (top 150px)
    for y in range(0, 150):
        a = int(58 * (1.0 - y / 150.0) ** 1.6)
        dr.line([(0, y), (X_BODY_MAX, y)], fill=(42, 24, 18, a))
    # 2. Top-hem subtle underside occlusion & bottom-waist drop shadow
    for dy in range(0, 52):
        a = int(34 * (1.0 - dy / 52.0) ** 1.5)
        dr.line([(0, Y_SPLIT - dy), (X_BODY_MAX, Y_SPLIT - dy)], fill=(20, 18, 26, a))
        dr.line([(0, Y_SPLIT + dy), (X_BODY_MAX, Y_SPLIT + dy)], fill=(20, 18, 26, int(a * 1.4)))
    # 3. Gentle sleeve cuff shadow & underarm depth
    for dy in range(0, 90):
        a = int(28 * (1.0 - dy / 90.0))
        dr.line([(X_BODY_MAX, dy), (S, dy)], fill=(22, 18, 26, a))
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


# =============================================================================
# 1. RICH SWITCH OUTFITS (2048 -> 1024)
# =============================================================================
def paint_outfits():
    # -------------------------------------------------------------------------
    # HERO 1: Tailored Charcoal-Wool Open Blazer + Ivory Knit Tee + Pinstripe Trousers (ref_sw_01 #1!)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#37373B")
    dr = ImageDraw.Draw(img)
    # Tailored subtle pinstripe trousers (bottom half)
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#2E3036")
    for px in range(18, X_BODY_MAX, 34):
        dr.line([(px, Y_SPLIT), (px, S)], fill="#393C44", width=3)
    # Subtle tailored trouser center crease highlight & side outseam stitching
    dr.line([(X_FRONT, Y_SPLIT + 20), (X_FRONT, S - 40)], fill="#454852", width=6)
    dr.line([(X_FRONT - 320, Y_SPLIT), (X_FRONT - 320, S)], fill="#23252A", width=5)
    dr.line([(X_FRONT + 320, Y_SPLIT), (X_FRONT + 320, S)], fill="#23252A", width=5)
    draw_dashed_line(dr, (X_FRONT - 312, Y_SPLIT + 16), (X_FRONT - 312, S - 30), "#484B54", width=3, dash=14, gap=10)
    draw_dashed_line(dr, (X_FRONT + 312, Y_SPLIT + 16), (X_FRONT + 312, S - 30), "#484B54", width=3, dash=14, gap=10)
    # Subtle trouser hem cuff fold
    dr.line([(0, S - 64), (X_BODY_MAX, S - 64)], fill="#1F2026", width=6)
    draw_dashed_line(dr, (0, S - 52), (X_BODY_MAX, S - 52), "#474A54", width=3, dash=16, gap=10)

    # Sleeves with tailored cuff vent & 2 tiny blazer cuff buttons!
    dr.rectangle([X_BODY_MAX, 0, S, S], fill="#37373B")
    dr.rectangle([X_BODY_MAX, S - 165, S, S], fill="#313135")
    dr.line([(X_BODY_MAX, S - 165), (S, S - 165)], fill="#232327", width=6)
    draw_dashed_line(dr, (X_BODY_MAX, S - 150), (S, S - 150), "#4E4E55", width=3, dash=14, gap=10)
    for by in (S - 115, S - 62):
        dr.ellipse([X_BODY_MAX + 320, by - 14, X_BODY_MAX + 348, by + 14], fill="#5E4634", outline="#1F1D1C", width=3)

    # Soft ivory knit inner V-neck tee w/ soft drapery shading
    dr.polygon([(X_FRONT - 146, 0), (X_FRONT + 146, 0), (X_FRONT + 106, Y_SPLIT), (X_FRONT - 106, Y_SPLIT)], fill="#F5F0E4")
    # Soft vertical tee fold shading
    for dx, a_col in ((-56, "#EAE3D4"), (0, "#FDF9F0"), (56, "#EAE3D4")):
        dr.line([(X_FRONT + dx, 240), (X_FRONT + dx * 0.85, Y_SPLIT - 20)], fill=a_col, width=18)
    # Ribbed V-neck collar band
    dr.polygon([(X_FRONT - 102, 0), (X_FRONT + 102, 0), (X_FRONT, 265)], fill="#ECE4D2")
    dr.line([(X_FRONT - 102, 0), (X_FRONT, 265), (X_FRONT + 102, 0)], fill="#D4C9B4", width=16)
    dr.line([(X_FRONT - 88, 0), (X_FRONT, 238), (X_FRONT + 88, 0)], fill="#C5B9A2", width=5)

    # Tailored Notched Blazer Lapels (both sides!) + cast shadow onto ivory tee
    for sgn in (-1, 1):
        # Soft drop shadow on ivory tee
        dr.polygon([
            (X_FRONT + sgn * 144, 0), (X_FRONT + sgn * 126, 0),
            (X_FRONT + sgn * 90, Y_SPLIT), (X_FRONT + sgn * 108, Y_SPLIT),
        ], fill="#DDD6C6")
        # Notched lapel panel (slightly lighter brushed wool highlight!)
        lapel = [
            (X_FRONT + sgn * 142, 0),
            (X_FRONT + sgn * 228, 120),
            (X_FRONT + sgn * 190, 210),
            (X_FRONT + sgn * 246, 268),
            (X_FRONT + sgn * 150, 610),
            (X_FRONT + sgn * 106, Y_SPLIT),
            (X_FRONT + sgn * 106, 0),
        ]
        # Clean inner lapel edge
        dr.polygon([
            (X_FRONT + sgn * 142, 0),
            (X_FRONT + sgn * 224, 150),
            (X_FRONT + sgn * 188, 224),
            (X_FRONT + sgn * 238, 276),
            (X_FRONT + sgn * 122, 640),
            (X_FRONT + sgn * 106, 640),
            (X_FRONT + sgn * 142, 0),
        ], fill="#45454B", outline="#232327")
        # Crisp blazer opening edge & pick-stitching
        dr.line([(X_FRONT + sgn * 144, 0), (X_FRONT + sgn * 106, Y_SPLIT)], fill="#1E1E22", width=10)
        draw_dashed_line(dr, (X_FRONT + sgn * 162, 24), (X_FRONT + sgn * 124, Y_SPLIT - 24), "#595962", width=3, dash=12, gap=10)

    # Chest welt pocket (right side of viewer) w/ subtle white pocket-square peek!
    dr.polygon([(X_FRONT + 210, 320), (X_FRONT + 318, 308), (X_FRONT + 322, 342), (X_FRONT + 214, 354)], fill="#EFECE2")
    dr.rectangle([X_FRONT + 206, 344, X_FRONT + 332, 372], fill="#43434A", outline="#1F1F24", width=5)
    # Lower flap pockets (both sides!)
    for sgn in (-1, 1):
        px0 = X_FRONT + (195 if sgn > 0 else -355)
        px1 = px0 + 160
        dr.rounded_rectangle([px0, 745, px1, 800], radius=10, fill="#404047", outline="#1E1E22", width=6)
        draw_dashed_line(dr, (px0 + 12, 788), (px1 - 12, 788), "#5A5A64", width=3, dash=12, gap=8)
    # Iconic warm tortoiseshell/wood blazer button + stitched buttonhole!
    dr.ellipse([X_FRONT - 168, 636, X_FRONT - 114, 690], fill="#B87A48", outline="#4A2E18", width=6)
    dr.ellipse([X_FRONT - 156, 648, X_FRONT - 134, 666], fill="#D49A6A")  # wood gloss
    for bx, by in ((X_FRONT - 148, 656), (X_FRONT - 134, 656), (X_FRONT - 148, 670), (X_FRONT - 134, 670)):
        dr.ellipse([bx - 3, by - 3, bx + 3, by + 3], fill="#4A2E18")
    # Stitched buttonhole on opposite side
    dr.line([(X_FRONT + 122, 663), (X_FRONT + 158, 663)], fill="#1B1B1F", width=8)
    # Blazer bottom hem stitching
    dr.line([(0, Y_SPLIT - 12), (X_BODY_MAX, Y_SPLIT - 12)], fill="#1D1D22", width=10)
    draw_dashed_line(dr, (0, Y_SPLIT - 28), (X_BODY_MAX, Y_SPLIT - 28), "#52525C", width=3, dash=16, gap=10)

    img = add_weave_noise(img, (0, 0, S, Y_SPLIT), amp=5, mode="twill", seed=11)
    img = add_weave_noise(img, (0, Y_SPLIT, X_BODY_MAX, S), amp=4, mode="twill", seed=12)
    save_supersampled(add_garment_ao(img), "v6_outfit_blazer.png")

    # -------------------------------------------------------------------------
    # HERO 2: Fine-Knit Cream Sweater w/ Cable Ribbing & Necklace + Rich Botanical Floral Skirt (ref_sw_01 #3!)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#F6F0DC")
    dr = ImageDraw.Draw(img)
    # Soft vertical sweater cable-knit texture columns across torso
    for kx in range(28, X_BODY_MAX, 74):
        dr.line([(kx, 20), (kx, Y_SPLIT - 110)], fill="#ECE4CC", width=14)
        dr.line([(kx + 6, 20), (kx + 6, Y_SPLIT - 110)], fill="#FBF7EA", width=5)
    # Chunky ribbed collar band, waist hem & sleeve cuffs
    dr.rectangle([0, 0, X_BODY_MAX, 68], fill="#EAE0C4")
    dr.rectangle([0, Y_SPLIT - 118, X_BODY_MAX, Y_SPLIT], fill="#EAE0C4")
    dr.line([(0, Y_SPLIT - 118), (X_BODY_MAX, Y_SPLIT - 118)], fill="#D4C7A6", width=6)
    for rx in range(0, X_BODY_MAX, 24):
        dr.line([(rx, 0), (rx, 68)], fill="#D8CCA9", width=5)
        dr.line([(rx, Y_SPLIT - 118), (rx, Y_SPLIT)], fill="#D8CCA9", width=5)
    dr.rectangle([X_BODY_MAX, 0, S, S], fill="#F6F0DC")
    dr.rectangle([X_BODY_MAX, S - 190, S, S], fill="#EAE0C4")
    dr.line([(X_BODY_MAX, S - 190), (S, S - 190)], fill="#D4C7A6", width=6)
    for rx in range(X_BODY_MAX, S, 24):
        dr.line([(rx, S - 190), (rx, S)], fill="#D8CCA9", width=5)

    # Delicate braided cord necklace w/ shadow + faceted jade pendant + brass bead (ref_sw_01 #3!)
    dr.line([(X_FRONT - 96, 6), (X_FRONT + 4, 298), (X_FRONT + 104, 6)], fill="#D8CEB6", width=14)  # soft cast shadow
    dr.line([(X_FRONT - 96, 0), (X_FRONT, 292), (X_FRONT + 96, 0)], fill="#485B45", width=10)
    dr.line([(X_FRONT, 292), (X_FRONT, 468)], fill="#485B45", width=8)
    # Small gold knot bead + tassel tips
    dr.ellipse([X_FRONT - 14, 456, X_FRONT + 14, 484], fill="#C99E4E", outline="#6E5222", width=4)
    dr.ellipse([X_FRONT - 32, 260, X_FRONT + 32, 324], fill="#38734A", outline="#1F462C", width=6)
    dr.ellipse([X_FRONT - 18, 272, X_FRONT + 2, 292], fill="#6BB37E")  # specular gem glint

    # RICH BOTANICAL GARDEN FLORAL MIDI SKIRT (dense layered blossoms, buds, leaves, stems & soft vertical pleats!)
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#212F27")
    rng = random.Random(2026)
    # Subtle trailing dark-emerald vine stems
    for vx in range(60, X_BODY_MAX, 160):
        pts = [(vx + int(math.sin(t * 0.5) * 42), Y_SPLIT + t * 54) for t in range(20)]
        dr.line(pts, fill="#2E4B38", width=8)
    # Dense hand-crafted botanical motifs across entire skirt wrap
    palette = [
        ("#E95648", "#FF9A8B", "#FFE484"),  # Coral poppy
        ("#F4C446", "#FFF099", "#C46A28"),  # Sunny marigold
        ("#E87A48", "#FFB88C", "#FFF2B2"),  # Warm tangerine
        ("#F5EDE0", "#FFFFFF", "#F2B84B"),  # Ivory daisy
        ("#D84A5E", "#FF8FA0", "#FFE999"),  # Rose blossom
    ]
    centers = []
    for row in range(6):
        fy_base = Y_SPLIT + 86 + row * 158
        cols = 7 if row % 2 == 0 else 6
        x_off = 55 if row % 2 == 0 else 138
        for col in range(cols):
            fx = x_off + col * 184 + rng.randint(-28, 28)
            fy = fy_base + rng.randint(-26, 26)
            if fx < 30 or fx > X_BODY_MAX - 30 or fy > S - 40:
                continue
            centers.append((fx, fy, palette[(row * 3 + col) % len(palette)], rng.uniform(0.85, 1.18)))
    # Draw layered foliage behind flowers
    for fx, fy, _, sc in centers:
        for la in (0.4, 2.2, 4.1):
            ang = la + rng.uniform(-0.35, 0.35)
            lx = fx + math.cos(ang) * 44 * sc
            ly = fy + math.sin(ang) * 44 * sc
            r_l = int(28 * sc)
            dr.ellipse([lx - r_l, ly - r_l * 0.65, lx + r_l, ly + r_l * 0.65], fill="#356E47" if la < 2 else "#498C57")
            dr.line([(fx, fy), (lx, ly)], fill="#265234", width=3)
    # Draw multi-petal flowers + golden centers + tiny filler berry dots
    for fx, fy, (c_main, c_hi, c_mid), sc in centers:
        n_pet = 5 if sc > 0.96 else 6
        for k in range(n_pet):
            a = k * (2.0 * math.pi / n_pet) + 0.2
            px = fx + math.cos(a) * 24 * sc
            py = fy + math.sin(a) * 24 * sc
            rp = int(19 * sc)
            dr.ellipse([px - rp, py - rp, px + rp, py + rp], fill=c_main)
            dr.ellipse([px - rp * 0.55, py - rp * 0.55, px + rp * 0.35, py + rp * 0.35], fill=c_hi)
        rc = int(12 * sc)
        dr.ellipse([fx - rc, fy - rc, fx + rc, fy + rc], fill=c_mid, outline="#5A3A1E", width=2)
    # Small accent wildflower buds & cream dots
    for _ in range(55):
        bx = rng.randint(24, X_BODY_MAX - 24)
        by = rng.randint(Y_SPLIT + 24, S - 36)
        dr.ellipse([bx - 8, by - 8, bx + 8, by + 8], fill=rng.choice(["#FFF0B8", "#F07A68", "#6EB87A"]))
    # Subtle skirt vertical pleat light/shadow & hem top-stitch
    ov_pl = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    dpl = ImageDraw.Draw(ov_pl)
    for x in range(0, X_BODY_MAX, 8):
        wave = math.sin(x * math.pi * 2.0 / 128.0)
        if wave > 0:
            dpl.line([(x, Y_SPLIT), (x, S)], fill=(255, 255, 255, int(14 * wave)), width=8)
        else:
            dpl.line([(x, Y_SPLIT), (x, S)], fill=(10, 14, 12, int(24 * (-wave))), width=8)
    img = Image.alpha_composite(img.convert("RGBA"), ov_pl).convert("RGB")
    dr = ImageDraw.Draw(img)
    dr.line([(0, S - 46), (X_BODY_MAX, S - 46)], fill="#16201B", width=6)
    draw_dashed_line(dr, (0, S - 34), (X_BODY_MAX, S - 34), "#466350", width=3, dash=14, gap=10)

    img = add_weave_noise(img, (0, 0, S, Y_SPLIT), amp=5, mode="knit", seed=21)
    save_supersampled(add_garment_ao(img), "v6_outfit_sweater_floral.png")

    # -------------------------------------------------------------------------
    # HERO 3: Layered Forest-Green Street Tee w/ Stitched Pocket & Red Star Tag + Tailored Khaki Chinos (ref_sw_01 #4!)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#2F6C49")
    dr = ImageDraw.Draw(img)
    # Double-ribbed crewneck collar
    dr.rectangle([0, 0, X_BODY_MAX, 58], fill="#25573A")
    for rx in range(0, X_BODY_MAX, 18):
        dr.line([(rx, 0), (rx, 58)], fill="#1E472F", width=4)
    dr.line([(0, 58), (X_BODY_MAX, 58)], fill="#1C402B", width=6)
    draw_dashed_line(dr, (0, 72), (X_BODY_MAX, 72), "#478C64", width=3, dash=14, gap=10)

    # Soft cotton jersey drape folds on torso
    for dx, col in ((-180, "#2A6142"), (165, "#2A6142"), (0, "#347550")):
        dr.line([(X_FRONT + dx, 220), (X_FRONT + dx * 1.08, Y_SPLIT - 90)], fill=col, width=28)

    # Stitched chest pocket (viewer right) w/ folded top hem, subtle crease & cast shadow
    dr.rounded_rectangle([X_FRONT + 102, 342, X_FRONT + 236, 488], radius=12, fill="#225236")
    dr.rounded_rectangle([X_FRONT + 96, 336, X_FRONT + 230, 480], radius=12, fill="#2B6343", outline="#1C452E", width=5)
    dr.line([(X_FRONT + 96, 366), (X_FRONT + 230, 366)], fill="#1E4A31", width=5)
    draw_dashed_line(dr, (X_FRONT + 106, 354), (X_FRONT + 220, 354), "#4C946B", width=3, dash=10, gap=8)
    draw_dashed_line(dr, (X_FRONT + 106, 470), (X_FRONT + 220, 470), "#4C946B", width=3, dash=10, gap=8)

    # Layered lower hem rib & double top-stitch + iconic woven red star brand tag (ref_sw_01 #4!)
    dr.rectangle([0, Y_SPLIT - 52, X_BODY_MAX, Y_SPLIT], fill="#275B3D")
    draw_dashed_line(dr, (0, Y_SPLIT - 58), (X_BODY_MAX, Y_SPLIT - 58), "#498F67", width=3, dash=14, gap=10)
    # Red star woven tag
    tx0, ty0, tx1, ty1 = X_FRONT + 128, Y_SPLIT - 148, X_FRONT + 226, Y_SPLIT - 46
    dr.rounded_rectangle([tx0 + 4, ty0 + 4, tx1 + 4, ty1 + 4], radius=8, fill="#1B422B")
    dr.rounded_rectangle([tx0, ty0, tx1, ty1], radius=8, fill="#D94545", outline="#8F2626", width=5)
    # Crisp 5-point cream star inside red patch!
    cx_s, cy_s = 0.5 * (tx0 + tx1), 0.5 * (ty0 + ty1)
    star_pts = []
    for k in range(10):
        ang = -math.pi * 0.5 + k * math.pi / 5.0
        r = 28 if k % 2 == 0 else 12
        star_pts.append((cx_s + math.cos(ang) * r, cy_s + math.sin(ang) * r))
    dr.polygon(star_pts, fill="#FFF6DE")

    # Layered two-tone sleeves (dark green outer short sleeve + olive-sage waffle long sleeve w/ cuff rib!)
    dr.rectangle([X_BODY_MAX, 0, S, 840], fill="#2F6C49")
    dr.rectangle([X_BODY_MAX, 840, S, S], fill="#818D64")
    dr.rectangle([X_BODY_MAX, 840, S, 875], fill="#68734F")  # cast shadow of outer short sleeve!
    dr.line([(X_BODY_MAX, 840), (S, 840)], fill="#1F4B32", width=10)
    draw_dashed_line(dr, (X_BODY_MAX, 816), (S, 816), "#4B9169", width=3, dash=14, gap=10)
    dr.rectangle([X_BODY_MAX, S - 140, S, S], fill="#737F58")
    for rx in range(X_BODY_MAX, S, 20):
        dr.line([(rx, S - 140), (rx, S)], fill="#626D4A", width=4)

    # Tailored Warm Khaki Chinos (waistband, belt loops, side seams, diagonal slant pockets, crisp hem cuff!)
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#CCAFA0")
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#CCB182")
    # Waistband & fly stitching
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, Y_SPLIT + 95], fill="#BFA374")
    dr.line([(0, Y_SPLIT + 95), (X_BODY_MAX, Y_SPLIT + 95)], fill="#9E8458", width=6)
    dr.line([(X_FRONT, Y_SPLIT + 10), (X_FRONT, Y_SPLIT + 290)], fill="#9C8256", width=6)
    dr.arc([X_FRONT - 32, Y_SPLIT + 180, X_FRONT + 56, Y_SPLIT + 310], 0, 90, fill="#9C8256", width=5)
    # Diagonal chino front pockets + double-stitched side outseams + center leg crease
    for sgn in (-1, 1):
        dr.line([(X_FRONT + sgn * 185, Y_SPLIT + 95), (X_FRONT + sgn * 285, Y_SPLIT + 245)], fill="#91774C", width=7)
        draw_dashed_line(dr, (X_FRONT + sgn * 172, Y_SPLIT + 102), (X_FRONT + sgn * 270, Y_SPLIT + 248), "#E5CE9E", width=3, dash=12, gap=8)
        dr.line([(X_FRONT + sgn * 318, Y_SPLIT), (X_FRONT + sgn * 318, S)], fill="#A88E60", width=6)
        draw_dashed_line(dr, (X_FRONT + sgn * 308, Y_SPLIT + 14), (X_FRONT + sgn * 308, S - 24), "#DFC798", width=3, dash=14, gap=10)
    # Soft knee crease & turn-up chino hem cuff
    dr.line([(0, Y_SPLIT + 470), (X_BODY_MAX, Y_SPLIT + 470)], fill="#C2A778", width=16)
    dr.rectangle([0, S - 150, X_BODY_MAX, S], fill="#BEA373")
    dr.line([(0, S - 150), (X_BODY_MAX, S - 150)], fill="#947B50", width=8)
    draw_dashed_line(dr, (0, S - 134), (X_BODY_MAX, S - 134), "#E3CC9D", width=3, dash=14, gap=10)

    img = add_weave_noise(img, (0, 0, S, Y_SPLIT), amp=4, mode="weave", seed=31)
    img = add_weave_noise(img, (0, Y_SPLIT, X_BODY_MAX, S), amp=5, mode="twill", seed=32)
    save_supersampled(add_garment_ao(img), "v6_outfit_street_green.png")

    # -------------------------------------------------------------------------
    # HERO 4: Coastal Textured Knit Striped Kid Pullover + Anchor Patch + Stitched Rolled-Cuff Denim!
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#FAF5E8")
    dr = ImageDraw.Draw(img)
    # Crisp textured coastal marine stripes (alternating navy-sky & cream with fine knit edge!)
    for y in range(120, Y_SPLIT - 95, 142):
        dr.rectangle([0, y, X_BODY_MAX, y + 66], fill="#357AC0")
        dr.line([(0, y), (X_BODY_MAX, y)], fill="#2A639E", width=4)
        dr.line([(0, y + 66), (X_BODY_MAX, y + 66)], fill="#5295D6", width=4)
    # Sunny mustard ribbed collar & hem!
    dr.rectangle([0, 0, X_BODY_MAX, 76], fill="#F0B542")
    dr.rectangle([0, Y_SPLIT - 92, X_BODY_MAX, Y_SPLIT], fill="#F0B542")
    for rx in range(0, X_BODY_MAX, 20):
        dr.line([(rx, 0), (rx, 76)], fill="#D99C2E", width=5)
        dr.line([(rx, Y_SPLIT - 92), (rx, Y_SPLIT)], fill="#D99C2E", width=5)
    # Cute woven circular aquarium whale/anchor crest badge on left chest!
    bx, by = X_FRONT + 150, 345
    dr.ellipse([bx - 52, by - 52, bx + 52, by + 52], fill="#F0B542", outline="#1F4A78", width=6)
    dr.ellipse([bx - 38, by - 38, bx + 38, by + 38], fill="#24558A")
    # Mini stylized cream anchor/fish silhouette inside badge
    dr.line([(bx, by - 22), (bx, by + 22)], fill="#FFF6DE", width=6)
    dr.line([(bx - 16, by - 8), (bx + 16, by - 8)], fill="#FFF6DE", width=5)
    dr.arc([bx - 22, by - 6, bx + 22, by + 24], 15, 165, fill="#FFF6DE", width=6)

    # Matching striped knit sleeves + mustard ribbed cuffs
    dr.rectangle([X_BODY_MAX, 0, S, S], fill="#FAF5E8")
    for y in range(110, S - 170, 178):
        dr.rectangle([X_BODY_MAX, y, S, y + 82], fill="#357AC0")
    dr.rectangle([X_BODY_MAX, S - 165, S, S], fill="#F0B542")
    for rx in range(X_BODY_MAX, S, 20):
        dr.line([(rx, S - 165), (rx, S)], fill="#D99C2E", width=5)

    # Rich Indigo Denim Jeans w/ Ochre Top-Stitching, Copper Rivets, Pockets & Rolled Selvedge Cuffs!
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S - 175], fill="#37578A")
    # Subtle indigo denim fade highlights on front thighs
    dr.ellipse([X_FRONT - 260, Y_SPLIT + 180, X_FRONT + 260, S - 260], fill="#42659C")
    # Waistband & fly
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, Y_SPLIT + 92], fill="#2F4C7A")
    draw_dashed_line(dr, (0, Y_SPLIT + 78), (X_BODY_MAX, Y_SPLIT + 78), "#E2AA4A", width=5, dash=14, gap=10)
    dr.line([(X_FRONT, Y_SPLIT + 12), (X_FRONT, Y_SPLIT + 260)], fill="#243B61", width=7)
    draw_dashed_line(dr, (X_FRONT + 16, Y_SPLIT + 92), (X_FRONT + 16, Y_SPLIT + 245), "#E2AA4A", width=4, dash=12, gap=8)
    # Front denim pockets w/ ochre top-stitching & copper rivets!
    for sgn in (-1, 1):
        dr.arc([X_FRONT + (140 if sgn > 0 else -320), Y_SPLIT + 55, X_FRONT + (320 if sgn > 0 else -140), Y_SPLIT + 240],
               90 if sgn > 0 else 0, 180 if sgn > 0 else 90, fill="#22385C", width=8)
        dr.arc([X_FRONT + (152 if sgn > 0 else -308), Y_SPLIT + 66, X_FRONT + (308 if sgn > 0 else -152), Y_SPLIT + 228],
               90 if sgn > 0 else 0, 180 if sgn > 0 else 90, fill="#E2AA4A", width=4)
        # Tiny shiny copper rivet!
        rx_v = X_FRONT + sgn * 155
        dr.ellipse([rx_v - 10, Y_SPLIT + 148, rx_v + 10, Y_SPLIT + 168], fill="#D88A4B", outline="#5A3316", width=3)
        # Ochre side outseam
        draw_dashed_line(dr, (X_FRONT + sgn * 314, Y_SPLIT + 10), (X_FRONT + sgn * 314, S - 180), "#E2AA4A", width=4, dash=14, gap=10)
    # Rolled-up light-indigo cuff w/ crisp red-and-white selvedge seam stripe!
    dr.rectangle([0, S - 175, X_BODY_MAX, S], fill="#7C9EC9")
    dr.line([(0, S - 175), (X_BODY_MAX, S - 175)], fill="#243A5E", width=10)
    draw_dashed_line(dr, (0, S - 155), (X_BODY_MAX, S - 155), "#E2AA4A", width=4, dash=14, gap=10)
    for sgn in (-1, 1):
        dr.rectangle([X_FRONT + sgn * 310 - 8, S - 172, X_FRONT + sgn * 310 + 8, S], fill="#F4F1EA")
        dr.line([(X_FRONT + sgn * 310, S - 172), (X_FRONT + sgn * 310, S)], fill="#D64848", width=4)

    img = add_weave_noise(img, (0, 0, S, Y_SPLIT), amp=5, mode="knit", seed=41)
    img = add_weave_noise(img, (0, Y_SPLIT, X_BODY_MAX, S), amp=7, mode="twill", seed=42)
    save_supersampled(add_garment_ao(img), "v6_outfit_kid_sailor.png")


# =============================================================================
# 2. DEDICATED 2048 -> 1024 UV-MAPPED SWITCH SHOE TEXTURES!
# UV Layout on Shoe_Upper / Shoe_Sole:
#   - Bottom band v in [0.00..0.24] (y_img = 1556..2048): Sole side wall & foxing band!
#   - Side wrap   v in [0.24..0.72] (y_img = 573..1556):  Full perimeter side wall (u=0.5 is dead FRONT TOE, u=0/1 is HEEL!)
#   - Top vamp    v in [0.72..1.00] (y_img = 0..573):     Clean planar top-down map of shoe top (x=0..2048 maps left..right, y=0=TOE, y=573=HEEL!)
# =============================================================================
def paint_shoes():
    Y_TOP_END = 574    # v = 0.72 (above this: top-down planar vamp map! y=40 is toe tip, y=540 is heel!)
    Y_SOLE_BEG = 1556  # v = 0.24 (below this: sole edge / foxing tape!)

    # -------------------------------------------------------------------------
    # SHOE 1: Stitched Oat-Suede Penny Loafer (ref_sw_01 #1!)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#D5BF98")
    dr = ImageDraw.Draw(img)
    # Sole welt band (warm tan-brown stacked leather sole + white welt stitching!)
    dr.rectangle([0, Y_SOLE_BEG, S, S], fill="#9E8664")
    dr.rectangle([0, Y_SOLE_BEG, S, Y_SOLE_BEG + 55], fill="#7D6748")  # welt groove
    draw_dashed_line(dr, (0, Y_SOLE_BEG + 28), (S, Y_SOLE_BEG + 28), "#E8DCC6", width=6, dash=20, gap=14)
    dr.rectangle([0, S - 90, S, S], fill="#635038")  # dark rubber outsole bottom

    # Side-wall loafer moccasin piping & heel counter stitching
    dr.line([(0, Y_SOLE_BEG - 12), (S, Y_SOLE_BEG - 12)], fill="#B09872", width=12)
    # Heel counter curved seam at u=0..0.18 and u=0.82..1.0
    for hx0, hx1 in ((0, 380), (S - 380, S)):
        dr.rectangle([hx0, Y_TOP_END + 120, hx1, Y_SOLE_BEG - 16], fill="#C9B28B")
        draw_dashed_line(dr, (hx0, Y_TOP_END + 140), (hx1, Y_TOP_END + 140), "#8A704E", width=5, dash=18, gap=12)
    # Front moccasin side ridge (around u=0.5)
    dr.arc([S // 2 - 420, Y_TOP_END + 80, S // 2 + 420, Y_TOP_END + 680], 195, 345, fill="#9A805A", width=14)
    draw_dashed_line(dr, (S // 2 - 360, Y_TOP_END + 220), (S // 2 + 360, Y_TOP_END + 220), "#F2E7D0", width=4, dash=14, gap=10)

    # TOP VAMP PLANAR MAP (y=0..574: y=40 = TOE, y=540 = HEEL, x=1024 = CENTER!)
    dr.rectangle([0, 0, S, Y_TOP_END], fill="#D8C29C")
    # Classic stitched U-apron moccasin seam around front toe!
    dr.arc([420, 75, S - 420, 420], 180, 360, fill="#8F7550", width=16)
    dr.arc([448, 96, S - 448, 410], 180, 360, fill="#EFE4CE", width=6)
    # Penny-loafer saddle strap across mid-instep w/ iconic diamond slot!
    dr.rounded_rectangle([320, 265, S - 320, 382], radius=24, fill="#BFA47A", outline="#7A6140", width=8)
    dr.rounded_rectangle([S // 2 - 125, 298, S // 2 + 125, 348], radius=18, fill="#8A6E4A", outline="#5E482E", width=5)
    # Dark espresso leather collar lining around ankle opening (back half y=395..560)
    dr.ellipse([480, 390, S - 480, 565], fill="#5E452F", outline="#8F7350", width=10)

    img = add_weave_noise(img, (0, 0, S, Y_SOLE_BEG), amp=6, mode="suede", seed=51)
    save_supersampled(img, "v6_shoe_loafer.png")

    # -------------------------------------------------------------------------
    # SHOE 2: Forest-Green Polka-Dot Switch Flat w/ Piped Collar & Dainty Toe Bow (ref_sw_01 #3!)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#377850")
    dr = ImageDraw.Draw(img)
    # Crisp thin cream-beige flat sole + subtle stitch groove
    dr.rectangle([0, Y_SOLE_BEG, S, S], fill="#E6E0D0")
    dr.line([(0, Y_SOLE_BEG + 20), (S, Y_SOLE_BEG + 20)], fill="#C4BCA8", width=8)
    dr.rectangle([0, S - 80, S, S], fill="#B8AF9B")

    # Crisp Switch white polka dots across sides & toe (exact ref_sw_01 #3 detail!)
    for row_y in range(Y_TOP_END + 90, Y_SOLE_BEG - 50, 145):
        off = 72 if ((row_y // 145) % 2 == 0) else 0
        for px in range(off + 40, S, 165):
            dr.ellipse([px - 30, row_y - 30, px + 30, row_y + 30], fill="#F5F2E6")
    # Crisp cream piped collar trim along upper side rim
    dr.rectangle([0, Y_TOP_END, S, Y_TOP_END + 48], fill="#F2EFE4")
    dr.line([(0, Y_TOP_END + 48), (S, Y_TOP_END + 48)], fill="#235436", width=8)

    # TOP VAMP PLANAR MAP (y=0..574: front green polka-dot toe + cute cream bow + clean skin instep opening!)
    dr.rectangle([0, 0, S, Y_TOP_END], fill="#377850")
    for py in (85, 195):
        for px in range(360, S - 320, 190):
            dr.ellipse([px - 28, py - 24, px + 28, py + 24], fill="#F5F2E6")
    # Clean low-cut rounded ballet-flat opening exposing warm peach instep skin (y=245..555)!
    dr.ellipse([360, 225, S - 360, 565], fill="#F2EFE4")  # outer white piping border
    dr.ellipse([415, 255, S - 415, 550], fill="#F6D0B0", outline="#D6A888", width=10)
    # Dainty tied ribbon bow right at front edge of collar opening!
    bx, by = S // 2, 232
    dr.polygon([(bx, by), (bx - 135, by - 52), (bx - 135, by + 42)], fill="#F7F4E8", outline="#245436", width=6)
    dr.polygon([(bx, by), (bx + 135, by - 52), (bx + 135, by + 42)], fill="#F7F4E8", outline="#245436", width=6)
    dr.rounded_rectangle([bx - 30, by - 28, bx + 30, by + 28], radius=12, fill="#FFFFFF", outline="#245436", width=6)

    img = add_weave_noise(img, (0, 0, S, Y_SOLE_BEG), amp=4, mode="weave", seed=52)
    save_supersampled(img, "v6_shoe_maryjane.png")

    # -------------------------------------------------------------------------
    # SHOE 3: Sleek Cobalt Canvas Skate Sneaker w/ White Foxing Stripe, Eyelets & Crisscross Laces (ref_sw_01 #4!)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#355C9C")
    dr = ImageDraw.Draw(img)
    # Crisp white rubber foxing tape w/ iconic dark-navy pinstripe & diamond-textured rubber toe bumper!
    dr.rectangle([0, Y_SOLE_BEG, S, S], fill="#F5F4EE")
    dr.rectangle([0, Y_SOLE_BEG + 58, S, Y_SOLE_BEG + 82], fill="#243D69")  # classic skate-shoe foxing stripe!
    dr.rectangle([0, S - 75, S, S], fill="#8A6E4E")  # classic gum-rubber outsole bottom!
    # Textured white rubber front bumper around toe (u=0.36..0.64)
    for tx in range(int(S * 0.36), int(S * 0.64), 26):
        dr.line([(tx, Y_SOLE_BEG + 100), (tx, S - 85)], fill="#E0DED6", width=5)

    # Canvas sneaker side-panel double stitching & white swoosh/stripe accent!
    dr.line([(0, Y_TOP_END + 65), (S, Y_TOP_END + 65)], fill="#244275", width=10)
    draw_dashed_line(dr, (0, Y_TOP_END + 95), (S, Y_TOP_END + 95), "#D8E4F5", width=5, dash=18, gap=12)
    # White classic canvas side accent stripe on left & right sides (u~0.25 and u~0.75)
    for cx_s in (int(S * 0.24), int(S * 0.76)):
        dr.polygon([(cx_s - 150, Y_SOLE_BEG - 30), (cx_s - 70, Y_SOLE_BEG - 30),
                    (cx_s + 130, Y_TOP_END + 220), (cx_s + 50, Y_TOP_END + 220)], fill="#F2F4F8")
        # Two tiny metallic ventilation eyelets near sole!
        for ex in (cx_s - 60, cx_s + 40):
            dr.ellipse([ex - 16, Y_SOLE_BEG - 110, ex + 16, Y_SOLE_BEG - 78], fill="#D4D8E0", outline="#203861", width=5)
            dr.ellipse([ex - 7, Y_SOLE_BEG - 101, ex + 7, Y_SOLE_BEG - 87], fill="#1D2C47")
    # Crisp white rubber toe-cap arch wrapping onto front lower wall (u=0.38..0.62)
    dr.pieslice([int(S * 0.36), Y_SOLE_BEG - 360, int(S * 0.64), Y_SOLE_BEG + 260], 180, 360, fill="#F5F4EE", outline="#D6D5CE", width=6)

    # TOP VAMP PLANAR MAP (y=0..574: white rubber toe-cap + canvas eyestay + metal eyelets + crisscross white laces + tongue tag!)
    dr.rectangle([0, 0, S, Y_TOP_END], fill="#355C9C")
    # Crisp white rubber toe-cap at very front (y=0..165)
    dr.ellipse([360, -110, S - 360, 175], fill="#F5F4EE", outline="#D4D3CC", width=8)
    # White padded canvas tongue down the center (x=660..1388, y=165..520)
    dr.rounded_rectangle([680, 162, S - 680, 520], radius=36, fill="#ECEEE8", outline="#244275", width=8)
    # Eyestay stitched blue borders on both sides of tongue
    for sx0, sx1 in ((520, 710), (S - 710, S - 520)):
        dr.rounded_rectangle([sx0, 165, sx1, 470], radius=16, fill="#2E518A", outline="#1F3A66", width=6)
        draw_dashed_line(dr, (sx0 + 18, 180), (sx0 + 18, 455), "#B8CCE8", width=4, dash=14, gap=10)
    # 4 pairs of silver metallic eyelets + CRISSCROSS WHITE WOVEN LACES!
    ys_lace = [208, 278, 348, 418]
    xl, xr = 638, S - 638
    for idx in range(len(ys_lace)):
        yl = ys_lace[idx]
        # Crisscross X-laces between consecutive pairs
        if idx < len(ys_lace) - 1:
            yn = ys_lace[idx + 1]
            dr.line([(xl, yl), (xr, yn)], fill="#C8CCD4", width=30)
            dr.line([(xl, yl), (xr, yn)], fill="#FFFFFF", width=22)
            dr.line([(xr, yl), (xl, yn)], fill="#C8CCD4", width=30)
            dr.line([(xr, yl), (xl, yn)], fill="#FFFFFF", width=22)
        # Straight bar lace at bottom eyelet
        if idx == 0:
            dr.line([(xl, yl), (xr, yl)], fill="#C8CCD4", width=32)
            dr.line([(xl, yl), (xr, yl)], fill="#FFFFFF", width=24)
        # Silver eyelets
        for ex in (xl, xr):
            dr.ellipse([ex - 20, yl - 20, ex + 20, yl + 20], fill="#D8DCE4", outline="#203861", width=5)
            dr.ellipse([ex - 9, yl - 9, ex + 9, yl + 9], fill="#4A5568")
    # Cute tiny woven red-and-white brand label at top of tongue!
    dr.rounded_rectangle([S // 2 - 96, 448, S // 2 + 96, 498], radius=8, fill="#D64848", outline="#8F2828", width=5)
    dr.line([(S // 2 - 54, 473), (S // 2 + 54, 473)], fill="#FFF6DE", width=10)
    # Padded collar ankle opening at heel
    dr.ellipse([580, 495, S - 580, 595], fill="#24385A", outline="#E8ECF2", width=12)

    img = add_weave_noise(img, (0, 0, S, Y_SOLE_BEG), amp=5, mode="weave", seed=53)
    save_supersampled(img, "v6_shoe_sneaker.png")
    print("[V6.2] Painted 4 rich tailored Switch outfits + 3 detailed UV-mapped Switch shoe textures (2048 -> 1024)!")


if __name__ == "__main__":
    paint_outfits()
    paint_shoes()
