#!/usr/bin/env python3
"""
Tomodachi Life: Living the Dream (v4 Modular) — Crisp Minimalist Switch Vector Face Layers & Low-Sat Fashion Textures!
Strictly grounded in the 179 official Switch screenshots (ref_sw_01..06):
  1. DECOUPLED 4-SLOT FACE LAYERS (RGBA transparent, composited live in Godot shader!):
     - Brows: brows_arched, brows_flat_cool, brows_thick (white-on-alpha so shader tints to ANY hair/brow color!)
     - Eyes : eyes_classic_cute, eyes_cool_almond, eyes_bright_sparkle, eyes_happy_arc, eyes_blink
     - Mouth: mouth_smile_line, mouth_smirk, mouth_open_o, mouth_happy_grin, mouth_coral_lips
     - FX   : fx_blush_soft, fx_blush_slashes (iconic Switch //// pink bars!), fx_none
  2. LOW-SAT TRENDY SWITCH OUTFITS (matching enjoy_008_img_moyamoya_2.jpg & nintendo_004_slide_about_1.jpg!):
     - outfit_blazer_charcoal : Charcoal open jacket over cream tee + slim dark trousers
     - outfit_olive_cardigan  : Botanical print / olive casual jacket over white tee + forest pants
     - outfit_cream_skirt     : Cream knit crewneck w/ tiny necklace + floral/navy midi skirt
     - outfit_green_layer     : Forest green layered tee w/ pocket + warm khaki straight trousers
     - outfit_coral_stripes   : Clean coral/cream striped sweater + indigo straight jeans
  3. MUTED TRENDY HATS (matching fg_rev2_144_064.jpg, nintendo_004, fg_rev2_150!):
     - hat_bucket_charcoal : Charcoal bucket hat w/ fine concentric brim stitching & crisp 'Mii' woven label
     - hat_straw_oatmeal   : Oatmeal woven straw hat w/ dark charcoal ribbon band
     - hat_beanie_brick    : Brick-red ribbed knit beanie w/ vertical cable-knit ridges
  4. CLEAN COMPACT SHOES:
     - shoe_loafer_tan, shoe_sneaker_navy, shoe_flat_mint
"""
import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

OUT_GAME = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4/textures")
OUT_GAME.mkdir(parents=True, exist_ok=True)


def hex_rgba(h, a=255):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def hex_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], dtype=np.float32)


def draw_arc(draw, cx, cy, rx, ry, a0, a1, color, width, steps=160):
    r = width * 0.5
    for i in range(steps + 1):
        t = math.radians(a0 + (a1 - a0) * (i / steps))
        px, py = cx + rx * math.cos(t), cy + ry * math.sin(t)
        draw.ellipse([px - r, py - r, px + r, py + r], fill=color)


def draw_curve(draw, pts, color, width):
    r = width * 0.5
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        steps = max(4, int(math.hypot(x1 - x0, y1 - y0) / max(1.0, r * 0.35)))
        for k in range(steps + 1):
            t = k / steps
            px = x0 + (x1 - x0) * t
            py = y0 + (y1 - y0) * t
            draw.ellipse([px - r, py - r, px + r, py + r], fill=color)


def save_ss(img, name, size=512):
    out = OUT_GAME / f"{name}.png"
    img.resize((size, size), Image.Resampling.LANCZOS).save(out)
    print("SAVED:", out.name)


# =============================================================================
# 1. DECOUPLED 4-SLOT SWITCH MII VECTOR FACE LAYERS (CALIBRATED TO NINTENDO 44/60/76/86 GOLDEN LINES!)
# =============================================================================
def build_face_layers():
    """
    FaceMask covers z=[0.805 .. 1.185] (span 0.380m) & ang_max=62 deg (~88% of front face width):
      - Brows (44% head -> z=1.089): y = 259 px
      - Eyes  (60% head -> z=1.001): y = 496 px, wider 30% face width (erx=148px), 80% outer span!
      - Blush (66% head -> z=0.935): y = 668 px
      - Mouth (86% head -> z=0.859): y = 876 px, wider ~30% face width!
    """
    SS = 1024
    s = SS / 1024.0
    ink = hex_rgba("#181513")
    wht = (255, 255, 255, 255)
    lx, rx = 264 * s, 760 * s
    by = 260 * s
    ey = 496 * s

    # --- A. BROWS (5 styles — pure white so shader tints cleanly to ANY hair/brow color!) ---
    for name in ("brows_arched", "brows_flat_cool", "brows_thick", "brows_soft_droop", "brows_short_cute"):
        im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if name == "brows_arched":
            draw_arc(d, lx, by + 30 * s, 134 * s, 52 * s, 208, 332, wht, int(30 * s))
            draw_arc(d, rx, by + 30 * s, 134 * s, 52 * s, 208, 332, wht, int(30 * s))
        elif name == "brows_flat_cool":
            draw_curve(d, [(124 * s, by + 16 * s), (264 * s, by - 2 * s), (394 * s, by + 14 * s)], wht, int(34 * s))
            draw_curve(d, [(900 * s, by + 16 * s), (760 * s, by - 2 * s), (630 * s, by + 14 * s)], wht, int(34 * s))
        elif name == "brows_thick":
            d.polygon([(118 * s, by + 22 * s), (398 * s, by - 12 * s), (392 * s, by + 34 * s), (128 * s, by + 52 * s)], fill=wht)
            d.polygon([(906 * s, by + 22 * s), (626 * s, by - 12 * s), (632 * s, by + 34 * s), (896 * s, by + 52 * s)], fill=wht)
        elif name == "brows_soft_droop":
            # Gentle worried/sweet outward-sloping brows
            draw_curve(d, [(128 * s, by + 30 * s), (260 * s, by + 6 * s), (384 * s, by - 4 * s)], wht, int(28 * s))
            draw_curve(d, [(896 * s, by + 30 * s), (764 * s, by + 6 * s), (640 * s, by - 4 * s)], wht, int(28 * s))
        elif name == "brows_short_cute":
            # Compact cute oval brows (great for kids / tsubura dot eyes!)
            draw_arc(d, lx, by + 22 * s, 88 * s, 36 * s, 212, 328, wht, int(26 * s))
            draw_arc(d, rx, by + 22 * s, 88 * s, 36 * s, 212, 328, wht, int(26 * s))
        save_ss(im, name)

    # --- B. 8 SOFT, CHARMING, ZERO-STARING SWITCH MII EYE STYLES! ---
    # GOLDEN RULE: Upper eyelid ALWAYS cleanly covers top 25-32% of iris/pupil (NEVER show a staring white ring on top!)

    def draw_almond_eye(draw, ex, side, erx, ery, iris_col, pupil_r, tilt_outer=0.0, lash_wing=True, lower_line=False):
        """Draw a gentle, non-staring Switch Mii almond eye where the upper lid cleanly clips the top of the iris."""
        # Build eye shape on a local temp mask so iris NEVER pokes above the upper lid!
        loc = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
        ld = ImageDraw.Draw(loc)
        # Sclera ellipse slightly flattened vertically (almond, NOT staring round circle!)
        ld.ellipse([ex - erx, ey - ery + tilt_outer * 0.2, ex + erx, ey + ery], fill=wht)
        # Iris centered slightly HIGH so top 28% gets naturally tucked under the upper eyelid!
        ix = ex - side * 5 * s
        iy = ey - ery * 0.14
        ir = ery * 0.96
        ld.ellipse([ix - ir, iy - ir, ix + ir, iy + ir], fill=iris_col)
        ld.ellipse([ix - pupil_r, iy - pupil_r, ix + pupil_r, iy + pupil_r], fill=ink)
        # Crisp glossy Nintendo highlight dot (slightly offset upper-left)
        hr = max(12 * s, pupil_r * 0.42)
        ld.ellipse([ix - pupil_r * 0.85 - hr * 0.5, iy - pupil_r * 0.65 - hr * 0.5,
                    ix - pupil_r * 0.85 + hr * 0.5, iy - pupil_r * 0.65 + hr * 0.5], fill=wht)

        # Clip cleanly to sleek almond eye opening mask (top curve dips smoothly over upper iris!)
        mask = Image.new("L", (SS, SS), 0)
        md = ImageDraw.Draw(mask)
        pts = []
        n_p = 36
        for i in range(n_p):
            t = i / n_p
            ang = 2.0 * math.pi * t
            ca, sa = math.cos(ang), math.sin(ang)
            px = ex + ca * erx
            # Upper lid (sa < 0) sits gently lower; lower lid (sa > 0) stays soft
            if sa < 0:
                py = ey + sa * (ery * 0.82) + (tilt_outer * max(0.0, side * ca))
            else:
                py = ey + sa * (ery * 0.92) + (tilt_outer * 0.5 * max(0.0, side * ca))
            pts.append((px, py))
        md.polygon(pts, fill=255)
        loc.putalpha(mask)
        im.alpha_composite(loc)

        # Bold sleek Nintendo Switch upper eyelid arc along top rim
        top_pts = []
        for k in range(17):
            u = -1.0 + 2.0 * (k / 16.0)
            px = ex + u * (erx + 4 * s)
            arc_y = -math.sqrt(max(0.0, 1.0 - u * u)) * (ery * 0.84)
            py = ey + arc_y + (tilt_outer * max(0.0, side * u))
            top_pts.append((px, py))
        draw_curve(draw, top_pts, ink, int(30 * s))
        if lower_line:
            bot_pts = []
            for k in range(13):
                u = -0.82 + 1.64 * (k / 12.0)
                px = ex + u * erx
                arc_y = math.sqrt(max(0.0, 1.0 - u * u)) * (ery * 0.92)
                py = ey + arc_y + (tilt_outer * 0.5 * max(0.0, side * u))
                bot_pts.append((px, py))
            draw_curve(draw, bot_pts, ink, int(10 * s))
        if lash_wing:
            ox, oy = top_pts[-1] if side > 0 else top_pts[0]
            draw_curve(draw, [(ox - side * 8 * s, oy + 2 * s), (ox + side * 34 * s, oy - 16 * s + tilt_outer * 0.4)], ink, int(20 * s))

    # 1. Classic Cute Switch Mii Almond Eyes (soft warm dark-brown iris, ZERO top white sclera!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        draw_almond_eye(d, ex, side, 128 * s, 72 * s, hex_rgba("#382014"), 38 * s, tilt_outer=-6 * s, lash_wing=True, lower_line=False)
    save_ss(im, "eyes_classic_cute")

    # 2. Tsubura Glossy Black Dot/Bean Eyes (iconic ultra-cute zero-scary Switch Mii style!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        drx, dry = 56 * s, 68 * s
        d.ellipse([ex - drx, ey - dry, ex + drx, ey + dry], fill=ink)
        d.ellipse([ex - 24 * s, ey - 32 * s, ex + 2 * s, ey - 6 * s], fill=wht)
    save_ss(im, "eyes_tsubura_dot")

    # 3. Sweet Gentle Droopy Puppy Eyes (タレ目 — warm & cozy!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        draw_almond_eye(d, ex, side, 126 * s, 68 * s, hex_rgba("#4A2E1B"), 36 * s, tilt_outer=24 * s, lash_wing=False, lower_line=False)
    save_ss(im, "eyes_droopy_gentle")

    # 4. Cool Relaxed Half-Open Switch Mii Eyes (clipped cleanly under straight upper lid — ZERO poke-out!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        erx, ery = 130 * s, 62 * s
        loc = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
        ld = ImageDraw.Draw(loc)
        ld.ellipse([ex - erx, ey - ery, ex + erx, ey + ery], fill=wht)
        ix, iy = ex - side * 5 * s, ey - 4 * s
        ld.ellipse([ix - 52 * s, iy - 52 * s, ix + 52 * s, iy + 52 * s], fill=ink)
        ld.ellipse([ix - 20 * s, iy - 16 * s, ix - 2 * s, iy + 2 * s], fill=wht)
        # Clean half-moon clip mask: straight relaxed upper lid at ey - 20*s!
        mask = Image.new("L", (SS, SS), 0)
        md = ImageDraw.Draw(mask)
        pts = [(ex - erx, ey - 18 * s), (ex, ey - 24 * s), (ex + erx, ey - 18 * s)]
        for k in range(1, 20):
            ang = math.pi * (k / 20.0)
            pts.append((ex + math.cos(ang) * erx, ey + math.sin(ang) * ery))
        md.polygon(pts, fill=255)
        loc.putalpha(mask)
        im.alpha_composite(loc)
        # Crisp lower rim & bold straight upper eyelid bar
        bot_pts = [(ex + math.cos(math.pi * k / 16.0) * erx, ey + math.sin(math.pi * k / 16.0) * ery) for k in range(1, 16)]
        draw_curve(d, bot_pts, ink, int(12 * s))
        draw_curve(d, [(ex - erx - 8 * s, ey - 18 * s), (ex, ey - 24 * s), (ex + erx + 8 * s, ey - 18 * s)], ink, int(32 * s))
    save_ss(im, "eyes_cool_almond")

    # 5. Friendly Soft Navy-Blue Almond Eyes (NO bottom outline, larger cozy pupil — 100% ZERO staring!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        draw_almond_eye(d, ex, side, 126 * s, 64 * s, hex_rgba("#2B4C8C"), 42 * s, tilt_outer=-4 * s, lash_wing=True, lower_line=False)
    save_ss(im, "eyes_bright_sparkle")

    # 6. Playful Chic Cat-Eyes (ツリ目 — crisp upward wing!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        draw_almond_eye(d, ex, side, 130 * s, 66 * s, hex_rgba("#2E5C48"), 36 * s, tilt_outer=-26 * s, lash_wing=True, lower_line=False)
    save_ss(im, "eyes_cat_sharp")

    # 7. Joyful Laughing Arc Eyes (^ ^)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_arc(d, lx, ey + 34 * s, 118 * s, 86 * s, 200, 340, ink, int(30 * s))
    draw_arc(d, rx, ey + 34 * s, 118 * s, 86 * s, 200, 340, ink, int(30 * s))
    save_ss(im, "eyes_happy_arc")

    # 8. Calm Serene Smiling-Line Eyes (糸目 — classic chill Switch Mii!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_arc(d, lx, ey + 42 * s, 118 * s, 44 * s, 212, 328, ink, int(26 * s))
    draw_arc(d, rx, ey + 42 * s, 118 * s, 44 * s, 212, 328, ink, int(26 * s))
    save_ss(im, "eyes_sleepy_line")

    # 9. Clean Blink Line (— —)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_curve(d, [(lx - 114 * s, ey + 10 * s), (lx, ey + 18 * s), (lx + 114 * s, ey + 10 * s)], ink, int(28 * s))
    draw_curve(d, [(rx - 114 * s, ey + 10 * s), (rx, ey + 18 * s), (rx + 114 * s, ey + 10 * s)], ink, int(28 * s))
    save_ss(im, "eyes_blink")

    # 10. Western Emerald-Green Almond Eyes (ZERO staring — upper lid covers top 30% of iris!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        draw_almond_eye(d, ex, side, 128 * s, 64 * s, hex_rgba("#2D764C"), 40 * s, tilt_outer=-6 * s, lash_wing=True, lower_line=False)
    save_ss(im, "eyes_emerald_western")

    # 11. Warm Golden-Hazel Almond Eyes (Western / Senior friendly eyes — ZERO staring!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        draw_almond_eye(d, ex, side, 126 * s, 64 * s, hex_rgba("#8A5A28"), 40 * s, tilt_outer=4 * s, lash_wing=False, lower_line=False)
    save_ss(im, "eyes_hazel_gentle")

    # 12. Star-Struck Sparkle Eyes (星星眼 — golden 4-point star inside glossy dark eye, ultra-cute for rare fish!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    gold = hex_rgba("#FFD94A")
    for ex, side in ((lx, -1), (rx, +1)):
        erx, ery = 104 * s, 90 * s
        d.ellipse([ex - erx, ey - ery, ex + erx, ey + ery], fill=ink)
        # Crisp 4-point Nintendo sparkle star inside each eye!
        r_out, r_in = 66 * s, 22 * s
        star_pts = []
        for k in range(8):
            ang = math.radians(k * 45.0 - 90.0)
            rr = r_out if k % 2 == 0 else r_in
            star_pts.append((ex + math.cos(ang) * rr, ey + math.sin(ang) * rr))
        d.polygon(star_pts, fill=gold)
        d.ellipse([ex - 54 * s, ey - 50 * s, ex - 24 * s, ey - 20 * s], fill=wht)
    save_ss(im, "eyes_star_sparkle")

    # 13. Adoring Heart Eyes (爱心眼 — vibrant Switch coral-pink graphic hearts!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    hrt_c = hex_rgba("#FF4F84")
    hrt_hi = hex_rgba("#FF9BB8")
    for ex, side in ((lx, -1), (rx, +1)):
        pts = []
        for i in range(64):
            t = 2.0 * math.pi * (i / 64.0)
            hx = 16.0 * (math.sin(t) ** 3)
            hy = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((ex + hx * 6.4 * s, ey + hy * 6.0 * s))
        d.polygon(pts, fill=hrt_c)
        d.ellipse([ex - 52 * s, ey - 46 * s, ex - 22 * s, ey - 18 * s], fill=hrt_hi)
    save_ss(im, "eyes_heart_love")

    # 14. Playful Tight Laughing '> <' Eyes (爆笑/撒娇挤眼!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_curve(d, [(lx - 102 * s, ey - 58 * s), (lx + 90 * s, ey + 2 * s), (lx - 102 * s, ey + 60 * s)], ink, int(30 * s))
    draw_curve(d, [(rx + 102 * s, ey - 58 * s), (rx - 90 * s, ey + 2 * s), (rx + 102 * s, ey + 60 * s)], ink, int(30 * s))
    save_ss(im, "eyes_tight_xd")

    # 15. Cute Cartoon Surprised Eyes (惊呼/吓一跳 — clean round outline + tiny startled dot!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        erx, ery = 84 * s, 84 * s
        d.ellipse([ex - erx, ey - ery, ex + erx, ey + ery], fill=wht, outline=ink, width=int(20 * s))
        d.ellipse([ex - 26 * s, ey - 26 * s, ex + 26 * s, ey + 26 * s], fill=ink)
        d.ellipse([ex - 16 * s, ey - 18 * s, ex - 4 * s, ey - 6 * s], fill=wht)
    save_ss(im, "eyes_surprised_wide")

    # 16. Cozy Drowsy / Sleepy Half-Closed Eyes (困倦/打盹半垂眼!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for ex, side in ((lx, -1), (rx, +1)):
        erx, ery = 122 * s, 46 * s
        loc = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
        ld = ImageDraw.Draw(loc)
        ld.ellipse([ex - erx, ey - ery, ex + erx, ey + ery], fill=wht)
        ld.ellipse([ex - 42 * s, ey - 24 * s, ex + 42 * s, ey + 50 * s], fill=ink)
        mask = Image.new("L", (SS, SS), 0)
        md = ImageDraw.Draw(mask)
        pts = [(ex - erx, ey + 4 * s), (ex + erx, ey + 4 * s)]
        for k in range(1, 20):
            ang = math.pi * (k / 20.0)
            pts.append((ex + math.cos(ang) * erx, ey + 4 * s + math.sin(ang) * (ery * 0.92)))
        md.polygon(pts, fill=255)
        loc.putalpha(mask)
        im.alpha_composite(loc)
        draw_curve(d, [(ex - erx - 6 * s, ey + 2 * s), (ex, ey + 8 * s), (ex + erx + 6 * s, ey + 2 * s)], ink, int(30 * s))
    save_ss(im, "eyes_drowsy_half")

    # --- C. 7 AUTHENTIC SWITCH MII MOUTHS (positioned strictly at 86% head golden line!) ---
    my = 872 * s
    # 1. Friendly Smile Line
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_arc(d, 512 * s, my - 46 * s, 150 * s, 68 * s, 22, 158, ink, int(24 * s))
    save_ss(im, "mouth_smile_line")

    # 2. Cheeky Asymmetric Smirk
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_curve(d, [(372 * s, my + 8 * s), (506 * s, my + 18 * s), (620 * s, my - 10 * s), (656 * s, my - 30 * s)], ink, int(24 * s))
    save_ss(im, "mouth_smirk")

    # 3. Cute Cat Smile 'ω' (exact tribute to bucket-hat kid in ref_sw_04!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_arc(d, 444 * s, my - 14 * s, 68 * s, 44 * s, 12, 165, ink, int(24 * s))
    draw_arc(d, 580 * s, my - 14 * s, 68 * s, 44 * s, 15, 168, ink, int(24 * s))
    save_ss(im, "mouth_cat_w")

    # 4. Classic Open 'O' Talk / Amazed Mouth
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([412 * s, my - 66 * s, 612 * s, my + 72 * s], fill=ink)
    save_ss(im, "mouth_open_o")

    # 5. Crisp White-Teeth Happy Grin
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    mx0, mx1, my0, my1 = 352 * s, 672 * s, my - 50 * s, my + 78 * s
    d.chord([mx0, my0 - 46 * s, mx1, my1], start=0, end=180, fill=wht, outline=ink, width=int(24 * s))
    draw_curve(d, [(mx0 + 8 * s, my0 + 20 * s), (512 * s, my0 + 28 * s), (mx1 - 8 * s, my0 + 20 * s)], ink, int(24 * s))
    save_ss(im, "mouth_happy_grin")

    # 6. Clean Graphic Coral-Red Mii Lips
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    lip_top = hex_rgba("#D64B4B")
    lip_bot = hex_rgba("#E86A5A")
    d.polygon([
        (372 * s, my - 4 * s), (450 * s, my - 34 * s), (512 * s, my - 18 * s),
        (574 * s, my - 34 * s), (652 * s, my - 4 * s), (512 * s, my + 10 * s),
    ], fill=lip_top)
    d.chord([384 * s, my - 50 * s, 640 * s, my + 52 * s], start=10, end=170, fill=lip_bot)
    draw_curve(d, [(380 * s, my - 2 * s), (512 * s, my + 5 * s), (644 * s, my - 2 * s)], hex_rgba("#A83434"), int(11 * s))
    save_ss(im, "mouth_coral_lips")

    # 7. Deadpan Flat Straight Line (— iconic Nintendo Switch dry-humor Mii mouth from ref_sw_02!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_curve(d, [(396 * s, my + 4 * s), (628 * s, my + 4 * s)], ink, int(26 * s))
    save_ss(im, "mouth_tiny_flat")

    # 8. Big Joyful Open Laugh Mouth (哈哈大笑 — dark crimson interior + white teeth strip + pink tongue!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    mx0, mx1, my0, my1 = 338 * s, 686 * s, my - 46 * s, my + 106 * s
    d.chord([mx0, my0 - 60 * s, mx1, my1], start=0, end=180, fill=hex_rgba("#7C1E26"), outline=ink, width=int(22 * s))
    # Pink tongue arc at bottom
    d.chord([410 * s, my + 10 * s, 614 * s, my1 - 6 * s], start=180, end=360, fill=hex_rgba("#F27988"))
    # Crisp white upper teeth band
    d.rectangle([mx0 + 20 * s, my0 + 22 * s, mx1 - 20 * s, my0 + 52 * s], fill=wht)
    # Re-stroke clean upper rim & outer chord
    d.chord([mx0, my0 - 60 * s, mx1, my1], start=0, end=180, outline=ink, width=int(22 * s))
    draw_curve(d, [(mx0 + 8 * s, my0 + 20 * s), (512 * s, my0 + 26 * s), (mx1 - 8 * s, my0 + 20 * s)], ink, int(22 * s))
    save_ss(im, "mouth_big_laugh")

    # 9. Cute Wiggly Shocked / Nervous Mouth ('﹏')
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_pts = []
    for k in range(25):
        u = k / 24.0
        px = (368 + 288 * u) * s
        py = (my + 6 + 22 * math.sin(u * math.pi * 4.0)) * s
        w_pts.append((px, py))
    draw_curve(d, w_pts, ink, int(24 * s))
    save_ss(im, "mouth_wavy_uh")

    # 10. Cute Pouting / Thinking Curve Mouth (嘟嘴 / 思考小嘴!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_arc(d, 512 * s, my + 56 * s, 118 * s, 64 * s, 210, 330, ink, int(24 * s))
    save_ss(im, "mouth_pout_mini")

    # 11. Tiny Sleepy / Whistling 'o' Mouth
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([462 * s, my - 38 * s, 562 * s, my + 48 * s], fill=ink)
    save_ss(im, "mouth_whistle_o")

    # --- D. EMOTION FX OVERLAYS ---
    # 1. Soft Rosy Cheek Ovals (below wide eyes!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([76 * s, 632 * s, 286 * s, 762 * s], fill=hex_rgba("#F29A88", 135))
    d.ellipse([738 * s, 632 * s, 948 * s, 762 * s], fill=hex_rgba("#F29A88", 135))
    save_ss(im, "fx_blush_soft")

    # 2. Iconic Nintendo Switch Neon-Pink Blush Slashes //// (exact match to fg_rev2_137_057.jpg!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pink = hex_rgba("#FF3E96", 242)
    for base_x in (92, 728):
        for k in range(4):
            sx = (base_x + k * 52) * s
            draw_curve(d, [(sx + 26 * s, 616 * s), (sx - 12 * s, 748 * s)], pink, int(28 * s))
    save_ss(im, "fx_blush_slashes")

    # 3. Empty transparent FX
    save_ss(Image.new("RGBA", (SS, SS), (0, 0, 0, 0)), "fx_none")

    # 4. Classic Cartoon Sky-Blue Sweat Drop on right temple (惊呼 / 尴尬汗滴!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = 890 * s, 286 * s
    drop_pts = []
    for i in range(40):
        t = 2.0 * math.pi * (i / 40.0)
        # Teardrop shape: pointed top, round bottom
        dx = math.sin(t) * (54 * s) * (0.55 + 0.45 * math.sin(t * 0.5))
        dy = -math.cos(t) * (94 * s)
        drop_pts.append((cx + dx, cy + dy))
    d.polygon(drop_pts, fill=hex_rgba("#58C4F6"), outline=hex_rgba("#1E6A9E"), width=int(12 * s))
    d.ellipse([cx - 24 * s, cy + 12 * s, cx - 2 * s, cy + 48 * s], fill=(255, 255, 255, 220))
    save_ss(im, "fx_sweat_drop")

    # 5. Joyful Golden Cheek Sparkle Stars (星星眼 / 欢呼双颊闪光!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([80 * s, 636 * s, 280 * s, 756 * s], fill=hex_rgba("#F5A492", 115))
    d.ellipse([744 * s, 636 * s, 944 * s, 756 * s], fill=hex_rgba("#F5A492", 115))
    for sx, sy, sr in ((135, 650, 48), (235, 725, 30), (889, 650, 48), (789, 725, 30)):
        pts = []
        for k in range(8):
            ang = math.radians(k * 45.0 - 90.0)
            rr = (sr if k % 2 == 0 else sr * 0.34) * s
            pts.append((sx * s + math.cos(ang) * rr, sy * s + math.sin(ang) * rr))
        d.polygon(pts, fill=hex_rgba("#FFD53D"), outline=hex_rgba("#D9941A"), width=int(6 * s))
    save_ss(im, "fx_sparkle_stars")

    # 6. Cute Floating Pink Cheek Hearts (心动双颊小爱心!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([76 * s, 632 * s, 286 * s, 762 * s], fill=hex_rgba("#FF7DA6", 120))
    d.ellipse([738 * s, 632 * s, 948 * s, 762 * s], fill=hex_rgba("#FF7DA6", 120))
    for hx0, hy0, sc in ((152, 686, 2.8), (872, 686, 2.8)):
        pts = []
        for i in range(48):
            t = 2.0 * math.pi * (i / 48.0)
            hx = 16.0 * (math.sin(t) ** 3)
            hy = -(13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))
            pts.append((hx0 * s + hx * sc * s, hy0 * s + hy * sc * s))
        d.polygon(pts, fill=hex_rgba("#FF3D7F"))
    save_ss(im, "fx_cheek_hearts")

    # 7. Playful Cartoon Anger Cross-Vein '#' on temple + rosy cheeks (俏皮生气小井字!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    red = hex_rgba("#E83848")
    cx, cy = 874 * s, 212 * s
    draw_curve(d, [(cx - 56 * s, cy - 16 * s), (cx - 18 * s, cy - 16 * s), (cx - 18 * s, cy - 56 * s)], red, int(18 * s))
    draw_curve(d, [(cx + 56 * s, cy - 16 * s), (cx + 18 * s, cy - 16 * s), (cx + 18 * s, cy - 56 * s)], red, int(18 * s))
    draw_curve(d, [(cx - 56 * s, cy + 16 * s), (cx - 18 * s, cy + 16 * s), (cx - 18 * s, cy + 56 * s)], red, int(18 * s))
    draw_curve(d, [(cx + 56 * s, cy + 16 * s), (cx + 18 * s, cy + 16 * s), (cx + 18 * s, cy + 56 * s)], red, int(18 * s))
    d.ellipse([90 * s, 640 * s, 260 * s, 740 * s], fill=hex_rgba("#F06868", 110))
    d.ellipse([764 * s, 640 * s, 934 * s, 740 * s], fill=hex_rgba("#F06868", 110))
    save_ss(im, "fx_anger_vein")

    # --- E. FACIAL DETAIL OVERLAYS (Wrinkles & Freckles — white-on-alpha, shader tints warmly to skin shadow!) ---
    # 1. Empty detail
    save_ss(Image.new("RGBA", (SS, SS), (0, 0, 0, 0)), "detail_none")

    # 2. Soft Mature / Gentle Senior Wrinkles (Nintendo 'しわがある': 2 curved laugh lines + subtle under-eye arcs!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_soft = (255, 255, 255, 190)
    # Laugh lines beside mouth (exact match to fg_rev2_085_004.jpg #4 & nintendo_016!)
    draw_curve(d, [(326 * s, 772 * s), (288 * s, 836 * s), (274 * s, 912 * s)], w_soft, int(18 * s))
    draw_curve(d, [(698 * s, 772 * s), (736 * s, 836 * s), (750 * s, 912 * s)], w_soft, int(18 * s))
    # Subtle soft under-eye laugh curves
    draw_arc(d, lx, ey + 34 * s, 96 * s, 54 * s, 28, 148, (255, 255, 255, 130), int(12 * s))
    draw_arc(d, rx, ey + 34 * s, 96 * s, 54 * s, 32, 152, (255, 255, 255, 130), int(12 * s))
    save_ss(im, "detail_wrinkle_soft")

    # 3. Warm Elderly Grandpa / Grandma Wrinkles (Nintendo 'しわが多い': crow's feet + double laugh lines + under-eye!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_eld = (255, 255, 255, 215)
    w_mid = (255, 255, 255, 160)
    # Friendly double laugh lines flanking mouth (nintendo_012_obj_dailylife_2.jpg!)
    draw_curve(d, [(332 * s, 756 * s), (284 * s, 832 * s), (266 * s, 918 * s)], w_eld, int(18 * s))
    draw_curve(d, [(692 * s, 756 * s), (740 * s, 832 * s), (758 * s, 918 * s)], w_eld, int(18 * s))
    draw_curve(d, [(272 * s, 780 * s), (236 * s, 842 * s), (224 * s, 902 * s)], w_mid, int(13 * s))
    draw_curve(d, [(752 * s, 780 * s), (788 * s, 842 * s), (800 * s, 902 * s)], w_mid, int(13 * s))
    # Friendly outer crow's feet beside eyes (make_001_obj_1.jpg & fg_rev2_085_004.jpg #5!)
    draw_curve(d, [(134 * s, 502 * s), (86 * s, 488 * s)], w_eld, int(14 * s))
    draw_curve(d, [(138 * s, 526 * s), (88 * s, 536 * s)], w_eld, int(14 * s))
    draw_curve(d, [(890 * s, 502 * s), (938 * s, 488 * s)], w_eld, int(14 * s))
    draw_curve(d, [(886 * s, 526 * s), (936 * s, 536 * s)], w_eld, int(14 * s))
    # Gentle under-eye smile creases + tiny forehead crease
    draw_arc(d, lx, ey + 34 * s, 102 * s, 56 * s, 25, 150, w_mid, int(13 * s))
    draw_arc(d, rx, ey + 34 * s, 102 * s, 56 * s, 30, 155, w_mid, int(13 * s))
    draw_curve(d, [(386 * s, 174 * s), (512 * s, 166 * s), (638 * s, 174 * s)], w_mid, int(13 * s))
    save_ss(im, "detail_wrinkle_elder")

    # 4. Cute Western Freckles across upper cheeks & nose bridge (nintendo_004_slide_about_1.jpg!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w_frk = (255, 255, 255, 195)
    frk_pts = [
        (170, 646, 11), (218, 668, 12), (262, 648, 10), (192, 698, 10), (242, 696, 11), (144, 676, 9),
        (854, 646, 11), (806, 668, 12), (762, 648, 10), (832, 698, 10), (782, 696, 11), (880, 676, 9),
        (454, 664, 9),  (512, 658, 10), (570, 664, 9),
    ]
    for fx, fy, fr in frk_pts:
        d.ellipse([(fx - fr) * s, (fy - fr) * s, (fx + fr) * s, (fy + fr) * s], fill=w_frk)
    save_ss(im, "detail_freckles")

    # --- F. 2D FLAT SWITCH MII FACIAL HAIR LAYERS (white-on-alpha, tinted live to hair_color!) ---
    # 1. Empty beard
    save_ss(Image.new("RGBA", (SS, SS), (0, 0, 0, 0)), "beard_none")

    # 2. Classic Friendly Gentleman / Grandpa Mustache (clean arched upper-lip mustache!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_curve(d, [
        (338 * s, 844 * s), (400 * s, 796 * s), (476 * s, 782 * s),
        (512 * s, 786 * s), (548 * s, 782 * s), (624 * s, 796 * s), (686 * s, 844 * s),
    ], wht, int(46 * s))
    save_ss(im, "beard_mustache_classic")

    # 3. Stylish Mustache + Chin Goatee (exact match to nintendo_016_obj_dailylife_3.jpg!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Neat upper-lip mustache bar
    d.polygon([
        (356 * s, 822 * s), (402 * s, 784 * s), (622 * s, 784 * s),
        (668 * s, 822 * s), (656 * s, 836 * s), (368 * s, 836 * s),
    ], fill=wht)
    # Crisp sculpted chin goatee patch below mouth
    d.polygon([
        (430 * s, 944 * s), (478 * s, 938 * s), (512 * s, 954 * s),
        (546 * s, 938 * s), (594 * s, 944 * s), (580 * s, 1004 * s),
        (512 * s, 1018 * s), (444 * s, 1004 * s),
    ], fill=wht)
    save_ss(im, "beard_goatee")

    # 4. Connected Trimmed Circle Beard + Mustache (exact match to nintendo_010_slide_dailylife_1_3.jpg!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Outer beard oval ring framing mouth cleanly
    draw_curve(d, [
        (344 * s, 832 * s), (402 * s, 784 * s), (512 * s, 774 * s),
        (622 * s, 784 * s), (680 * s, 832 * s),
    ], wht, int(44 * s))
    draw_curve(d, [
        (338 * s, 844 * s), (344 * s, 922 * s), (396 * s, 976 * s),
        (512 * s, 998 * s), (628 * s, 976 * s), (680 * s, 922 * s), (686 * s, 844 * s),
    ], wht, int(56 * s))
    # Fill lower chin solid beneath mouth
    d.chord([348 * s, 882 * s, 676 * s, 1018 * s], start=10, end=170, fill=wht)
    save_ss(im, "beard_trimmed_circle")

    # 5. Full Jawline Beard + Mustache (2D conformal version wrapping whole lower face!)
    im = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # Wide lower-jaw beard sweeping from sideburns to chin
    d.polygon([
        (110 * s, 680 * s), (176 * s, 700 * s), (228 * s, 838 * s),
        (318 * s, 916 * s), (512 * s, 934 * s), (706 * s, 916 * s),
        (796 * s, 838 * s), (848 * s, 700 * s), (914 * s, 680 * s),
        (890 * s, 892 * s), (764 * s, 1012 * s), (512 * s, 1024 * s),
        (260 * s, 1012 * s), (134 * s, 892 * s),
    ], fill=wht)
    # Thick curved upper-lip mustache joining cheek beard
    draw_curve(d, [
        (294 * s, 858 * s), (378 * s, 788 * s), (512 * s, 776 * s),
        (646 * s, 788 * s), (730 * s, 858 * s),
    ], wht, int(52 * s))
    save_ss(im, "beard_full_jaw")


# =============================================================================
# 2. LOW-SAT TRENDY SWITCH OUTFITS (matching enjoy_008_img_moyamoya_2.jpg!)
# =============================================================================
def build_outfits():
    size = 1024
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    v = 1.0 - yy / (size - 1)
    u = xx / (size - 1)
    z_m = v * 0.80  # v4 body spans z=0.088..0.780!
    m_main = u <= 0.62
    u_loc = np.clip(u / 0.62, 0.0, 1.0)
    m_arm = u > 0.62

    def save_arr(arr, name):
        Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").save(OUT_GAME / f"{name}.png")
        print("SAVED:", f"{name}.png")

    # 1. Charcoal Open Blazer + Cream Tee + Crisp Tailored Trousers (ref_sw_01 char #1!)
    arr = np.full((size, size, 3), hex_rgb("#26272B"), dtype=np.float32)
    c_jkt = hex_rgb("#2B2D33")
    c_lap = hex_rgb("#191B20")
    c_hi  = hex_rgb("#3A3D45")
    c_tee = hex_rgb("#F4F1E8")
    c_tee_d = hex_rgb("#DCD6C8")
    c_btn = hex_rgb("#B5763C")
    c_pnt = hex_rgb("#23252A")
    c_seam = hex_rgb("#3D404A")
    m_top = m_main & (z_m >= 0.376)
    m_bot = m_main & (z_m < 0.376)
    arr[m_top] = c_jkt
    # Tapered open blazer lapels revealing crisp cream tee (wider near chest, clean vertical below!)
    tee_w = np.where(z_m > 0.62, 0.088 + 0.04 * (z_m - 0.62) / 0.16, 0.082)
    m_front_tee = m_top & (np.abs(u_loc - 0.50) < tee_w)
    arr[m_front_tee] = c_tee
    # Crewneck collar shadow on inner tee
    arr[m_front_tee & (z_m > 0.725)] = c_tee_d
    # Crisp dark blazer lapel edge + folded collar highlight
    arr[m_top & (np.abs(np.abs(u_loc - 0.50) - tee_w - 0.008) < 0.011)] = c_lap
    arr[m_top & (z_m > 0.56) & (np.abs(np.abs(u_loc - 0.50) - tee_w - 0.028) < 0.012)] = c_hi
    # Signature warm wooden blazer button on right lapel (ref_sw_01 char #1!)
    b_d = ((u_loc - 0.402) * 1.0) ** 2 + ((z_m - 0.505) * 1.4) ** 2
    arr[m_top & (b_d < 0.00024)] = c_btn
    # Subtle side welt pockets + crisp hem edge
    for px0, px1 in ((0.30, 0.38), (0.62, 0.70)):
        arr[m_top & (np.abs(z_m - 0.445) < 0.007) & (u_loc >= px0) & (u_loc <= px1)] = c_lap
    arr[m_top & (z_m < 0.398)] = c_lap
    arr[m_bot] = c_pnt
    arr[m_bot & (np.abs(u_loc - 0.50) < 0.007)] = c_seam
    arr[m_bot & (z_m < 0.075)] = c_lap
    arr[m_arm] = c_jkt
    arr[m_arm & (v < 0.10)] = c_lap
    arr[m_arm & (v >= 0.10) & (v < 0.12)] = c_hi
    save_arr(arr, "outfit_blazer_charcoal")

    # 2. Forest-Green Layered Tee w/ Pocket & Red Hem Tag + Khaki Straight Chinos (ref_sw_01 char #4!)
    arr = np.full((size, size, 3), hex_rgb("#2F6445"), dtype=np.float32)
    c_grn = hex_rgb("#2F6847")
    c_grn_d = hex_rgb("#204B32")
    c_grn_l = hex_rgb("#3E7F58")
    c_slv_l = hex_rgb("#828766")
    c_slv_d = hex_rgb("#64694C")
    c_khk = hex_rgb("#CEB784")
    c_khk_d = hex_rgb("#A68F5E")
    c_tag = hex_rgb("#D64B58")
    m_top = m_main & (z_m >= 0.376)
    m_bot = m_main & (z_m < 0.376)
    arr[m_top] = c_grn
    # Ribbed crewneck band
    arr[m_top & (z_m >= 0.735)] = c_grn_d
    # Crisp stitched chest pocket on left chest
    m_pk = m_top & (z_m >= 0.545) & (z_m <= 0.620) & (u_loc >= 0.54) & (u_loc <= 0.62)
    arr[m_pk] = c_grn_l
    arr[m_top & (z_m >= 0.540) & (z_m <= 0.624) & (u_loc >= 0.535) & (u_loc <= 0.625) & (~m_pk)] = c_grn_d
    # Cute woven red hem tag on lower left (ref_sw_01 char #4!)
    arr[m_top & (z_m >= 0.395) & (z_m <= 0.432) & (u_loc >= 0.57) & (u_loc <= 0.61)] = c_tag
    arr[m_top & (z_m < 0.398)] = c_grn_d
    arr[m_bot] = c_khk
    arr[m_bot & (z_m < 0.085)] = c_khk_d
    arr[m_bot & ((np.abs(u_loc - 0.25) < 0.009) | (np.abs(u_loc - 0.75) < 0.009))] = c_khk_d
    arr[m_arm & (v >= 0.52)] = c_grn
    arr[m_arm & (v >= 0.49) & (v < 0.52)] = c_grn_d
    arr[m_arm & (v < 0.49)] = c_slv_l
    arr[m_arm & (v < 0.09)] = c_slv_d
    save_arr(arr, "outfit_green_layer")

    # 3. Cream Knit Sweater w/ Tiny Pendant + Deep Forest Botanical Midi Skirt (ref_sw_01 char #3!)
    arr = np.full((size, size, 3), hex_rgb("#F4EBD2"), dtype=np.float32)
    c_crm = hex_rgb("#F5EDD6")
    c_rib = hex_rgb("#DDD0AE")
    c_pnd = hex_rgb("#48544B")
    c_skt = hex_rgb("#27362F")
    c_skt_d = hex_rgb("#1C2722")
    c_flr1 = hex_rgb("#DF644C")
    c_flr2 = hex_rgb("#7FA86A")
    c_flr3 = hex_rgb("#F1CA6B")
    m_top = m_main & (z_m >= 0.376)
    m_sk  = m_main & (z_m < 0.376)
    arr[m_top] = c_crm
    # Ribbed hem & collar with subtle vertical knit grooves
    rib_g = (((u_loc * 64.0).astype(np.int32) % 2) == 0)
    arr[m_top & (z_m < 0.418)] = c_rib
    arr[m_top & (z_m < 0.418) & rib_g] = c_crm * 0.96
    arr[m_top & (z_m >= 0.732)] = c_rib
    # Cute minimalist necklace cord + pendant (ref_sw_01 char #3!)
    neck_v = np.abs(np.abs(u_loc - 0.50) - np.clip((z_m - 0.625) * 0.42, 0.0, 0.070)) < 0.0055
    arr[m_top & (z_m >= 0.625) & (z_m <= 0.735) & neck_v] = c_pnd
    pnd_d = ((u_loc - 0.50) * 1.0) ** 2 + ((z_m - 0.618) * 1.3) ** 2
    arr[m_top & (pnd_d < 0.00022)] = c_pnd
    # Rich botanical floral pattern on midi skirt
    arr[m_sk] = c_skt
    fx = (u_loc * 10.0) % 1.0 - 0.5
    fy = (z_m * 16.0) % 1.0 - 0.5
    dot1 = (fx * fx + fy * fy) < 0.048
    dot1_c = (fx * fx + fy * fy) < 0.012
    fx2 = ((u_loc * 10.0 + 0.5) % 1.0) - 0.5
    fy2 = ((z_m * 16.0 + 0.5) % 1.0) - 0.5
    dot2 = (fx2 * fx2 + fy2 * fy2) < 0.042
    arr[m_sk & dot1] = c_flr1
    arr[m_sk & dot1_c] = c_flr3
    arr[m_sk & dot2] = c_flr2
    arr[m_sk & (z_m < 0.065)] = c_skt_d
    arr[m_arm] = c_crm
    arr[m_arm & (v < 0.12)] = c_rib
    save_arr(arr, "outfit_cream_skirt")

    # 4. Warm Terracotta-Cream Breton Stripes + Crisp Indigo Jeans w/ Stitched Cuffs
    arr = np.full((size, size, 3), hex_rgb("#F6F1E6"), dtype=np.float32)
    c_st1 = hex_rgb("#F7F2E8")
    c_st2 = hex_rgb("#DA7356")
    c_st_r = hex_rgb("#E5DDD0")
    c_den = hex_rgb("#3B587A")
    c_den_d = hex_rgb("#283E58")
    c_den_s = hex_rgb("#C9A46A")
    m_sh = m_main & (z_m >= 0.376)
    m_bot = m_main & (z_m < 0.376)
    st = (((z_m - 0.376) * 18.0).astype(np.int32) % 2) == 0
    arr[m_sh & st] = c_st1
    arr[m_sh & (~st)] = c_st2
    arr[m_sh & (z_m >= 0.735)] = c_st_r
    arr[m_sh & (z_m < 0.398)] = c_st_r
    arr[m_bot] = c_den
    arr[m_bot & (z_m < 0.088)] = c_den_d
    arr[m_bot & (np.abs(z_m - 0.090) < 0.005)] = c_den_s
    arr[m_bot & ((np.abs(u_loc - 0.25) < 0.007) | (np.abs(u_loc - 0.75) < 0.007))] = c_den_d
    slv_st = (((v - 0.10) * 12.0).astype(np.int32) % 2) == 0
    arr[m_arm & slv_st] = c_st2
    arr[m_arm & (~slv_st)] = c_st1
    arr[m_arm & (v < 0.10)] = c_st_r
    save_arr(arr, "outfit_terracotta_stripes")

    # 5. Cozy Quilted Olive Cardigan + Cream Shirt + Warm Chestnut Pants/Skirt
    arr = np.full((size, size, 3), hex_rgb("#687442"), dtype=np.float32)
    c_olv = hex_rgb("#687442")
    c_olv_d = hex_rgb("#505A31")
    c_olv_l = hex_rgb("#7C8A52")
    c_shr = hex_rgb("#F5F0E2")
    c_btn = hex_rgb("#D2C8A5")
    c_brn = hex_rgb("#7B4A34")
    c_brn_d = hex_rgb("#5A3322")
    m_top = m_main & (z_m >= 0.376)
    m_bot = m_main & (z_m < 0.376)
    arr[m_top] = c_olv
    q1 = (((u_loc * 16.0 + z_m * 20.0) % 1.0) < 0.08)
    q2 = (((u_loc * 16.0 - z_m * 20.0) % 1.0) < 0.08)
    arr[m_top & (q1 | q2)] = c_olv_d
    v_half = np.clip((z_m - 0.50) * 0.36, 0.0, 0.095)
    arr[m_top & (z_m >= 0.50) & (np.abs(u_loc - 0.50) < v_half)] = c_shr
    arr[m_top & (np.abs(u_loc - 0.50) < 0.014) & (z_m < 0.52)] = c_olv_d
    for bz in (0.43, 0.49, 0.55):
        arr[m_top & (np.abs(z_m - bz) < 0.011) & (np.abs(u_loc - 0.522) < 0.012)] = c_btn
    arr[m_top & (z_m < 0.402)] = c_olv_d
    arr[m_bot] = c_brn
    arr[m_bot & (z_m < 0.085)] = c_brn_d
    arr[m_arm] = c_olv
    arr[m_arm & (v < 0.10)] = c_olv_l
    save_arr(arr, "outfit_cardigan_olive")

    # 6. Classic Grandpa Knit Sweater Vest (Burgundy-Heather) + White Collared Shirt + Charcoal Slacks
    arr = np.full((size, size, 3), hex_rgb("#7B343E"), dtype=np.float32)
    c_vst = hex_rgb("#7B343E")
    c_vst_d = hex_rgb("#5B232B")
    c_vst_a = hex_rgb("#CFA46C")
    c_wht = hex_rgb("#F7F5EE")
    c_slk = hex_rgb("#44474E")
    c_slk_d = hex_rgb("#2E3036")
    m_top = m_main & (z_m >= 0.376)
    m_bot = m_main & (z_m < 0.376)
    arr[m_top] = c_vst
    dx = np.abs(((u_loc * 10.0) % 1.0) - 0.5)
    dy = np.abs(((z_m * 14.0) % 1.0) - 0.5)
    arr[m_top & (np.abs(dx + dy - 0.38) < 0.04)] = c_vst_a
    v_half = np.clip((z_m - 0.56) * 0.44, 0.0, 0.090)
    arr[m_top & (z_m >= 0.56) & (np.abs(u_loc - 0.50) < v_half)] = c_wht
    arr[m_top & (z_m < 0.412)] = c_vst_d
    arr[m_bot] = c_slk
    arr[m_bot & (z_m < 0.085)] = c_slk_d
    arr[m_arm] = c_wht
    arr[m_arm & (v < 0.10)] = hex_rgb("#E3DFD3")
    save_arr(arr, "outfit_vest_grandpa")

    # 7. Western Indigo Denim Jacket + White Tee + Warm Camel Chinos
    arr = np.full((size, size, 3), hex_rgb("#3D5F8A"), dtype=np.float32)
    c_dnm = hex_rgb("#3D5F8A")
    c_dnm_d = hex_rgb("#2B4668")
    c_dnm_s = hex_rgb("#C99E5F")
    c_tee = hex_rgb("#F7F6F2")
    c_cam = hex_rgb("#BE9566")
    c_cam_d = hex_rgb("#967148")
    m_top = m_main & (z_m >= 0.376)
    m_bot = m_main & (z_m < 0.376)
    arr[m_top] = c_dnm
    arr[m_top & (np.abs(u_loc - 0.50) < 0.075)] = c_tee
    arr[m_top & (np.abs(np.abs(u_loc - 0.50) - 0.080) < 0.008)] = c_dnm_d
    for px0, px1 in ((0.32, 0.40), (0.60, 0.68)):
        arr[m_top & (z_m >= 0.545) & (z_m <= 0.625) & (u_loc >= px0) & (u_loc <= px1)] = c_dnm_d
        arr[m_top & (np.abs(z_m - 0.602) < 0.006) & (u_loc >= px0) & (u_loc <= px1)] = c_dnm_s
    arr[m_top & (z_m < 0.402)] = c_dnm_d
    arr[m_bot] = c_cam
    arr[m_bot & (z_m < 0.085)] = c_cam_d
    arr[m_bot & ((np.abs(u_loc - 0.25) < 0.008) | (np.abs(u_loc - 0.75) < 0.008))] = c_cam_d
    arr[m_arm] = c_dnm
    arr[m_arm & (v < 0.10)] = c_dnm_d
    save_arr(arr, "outfit_denim_western")

    # 8. Cheerful European Sky-Blue Blouse + Butter-Yellow Polka Skirt
    arr = np.full((size, size, 3), hex_rgb("#6BA2D4"), dtype=np.float32)
    c_sky = hex_rgb("#6BA2D4")
    c_sky_d = hex_rgb("#5489BC")
    c_col = hex_rgb("#FAF7EE")
    c_yel = hex_rgb("#EBC65E")
    c_yel_d = hex_rgb("#D2AA42")
    m_top = m_main & (z_m >= 0.376)
    m_sk  = m_main & (z_m < 0.376)
    arr[m_top] = c_sky
    arr[m_top & (z_m >= 0.725)] = c_col
    arr[m_top & (z_m < 0.398)] = c_sky_d
    arr[m_sk] = c_yel
    fx = (u_loc * 12.0) % 1.0 - 0.5
    fy = (z_m * 18.0) % 1.0 - 0.5
    arr[m_sk & ((fx * fx + fy * fy) < 0.036)] = c_col
    arr[m_sk & (z_m < 0.075)] = c_yel_d
    arr[m_arm] = c_sky
    arr[m_arm & (v < 0.12)] = c_col
    save_arr(arr, "outfit_floral_dress")


# =============================================================================
# 3. MUTED TRENDY SWITCH HATS (matching ref_sw_04, ref_sw_05, fg_rev2_150!)
# =============================================================================
def build_hats():
    size = 1024
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    v = 1.0 - yy / (size - 1)
    u = xx / (size - 1)

    # 1. Charcoal Bucket Hat w/ Concentric Brim Stitching & Woven 'Mii' Label (fg_rev2_144_064.jpg!)
    c_base = hex_rgb("#363532")
    c_seam = hex_rgb("#22211F")
    c_hi = hex_rgb("#484642")
    arr = np.full((size, size, 3), c_base, dtype=np.float32)
    # Brim zone (v < 0.42): 4 crisp concentric dark stitching rings!
    for vr in (0.08, 0.17, 0.26, 0.35):
        arr[np.abs(v - vr) < 0.009] = c_seam
    arr[v < 0.025] = c_seam
    # Crown/brim crease line + crown top edge crease
    arr[np.abs(v - 0.42) < 0.012] = c_seam
    arr[np.abs(v - 0.86) < 0.012] = c_seam
    arr[v > 0.87] = c_hi * 0.94
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    # Minimalist cream woven front 'Mii' patch (u=0.50, v=0.58)
    bx, by = int(0.50 * size), int((1.0 - 0.58) * size)
    d.rectangle([bx - 56, by - 28, bx + 56, by + 28], fill=hex_rgba("#F2EFE4"), outline=hex_rgba("#1E1D1B"), width=5)
    d.rectangle([bx - 44, by - 18, bx + 44, by + 18], outline=hex_rgba("#2B2926"), width=3)
    # Stylized 'Mii' squiggle inside patch
    draw_curve(d, [(bx - 30, by + 8), (bx - 22, by - 8), (bx - 12, by + 6), (bx - 2, by - 8), (bx + 6, by + 8)], hex_rgba("#22211F"), 6)
    draw_curve(d, [(bx + 18, by - 2), (bx + 18, by + 9)], hex_rgba("#22211F"), 6)
    draw_curve(d, [(bx + 30, by - 2), (bx + 30, by + 9)], hex_rgba("#22211F"), 6)
    d.ellipse([bx + 15, by - 12, bx + 21, by - 6], fill=hex_rgba("#22211F"))
    d.ellipse([bx + 27, by - 12, bx + 33, by - 6], fill=hex_rgba("#22211F"))
    img.save(OUT_GAME / "hat_bucket_charcoal.png")
    print("SAVED: hat_bucket_charcoal.png")

    # 2. Oatmeal Straw Boater / Sun Hat w/ Charcoal Ribbon (nintendo_004_slide_about_1.jpg!)
    c_str = hex_rgb("#E5D5AE")
    c_str_d = hex_rgb("#C9B68A")
    c_rib = hex_rgb("#2C2D30")
    arr = np.full((size, size, 3), c_str, dtype=np.float32)
    # Fine clean woven straw horizontal/vertical graphic lines
    h_line = ((yy // 10).astype(np.int32) % 2) == 0
    v_line = ((xx // 18).astype(np.int32) % 2) == 0
    arr[h_line] = c_str * 0.96
    arr[v_line & (~h_line)] = c_str_d * 0.98
    # Bold dark charcoal hatband right above brim (v in [0.42..0.58])!
    arr[(v >= 0.42) & (v <= 0.58)] = c_rib
    arr[v < 0.03] = c_str_d
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").save(OUT_GAME / "hat_straw_oatmeal.png")
    print("SAVED: hat_straw_oatmeal.png")

    # 3. Brick-Red Ribbed Knit Beanie (fg_rev2_150_070.jpg!)
    c_red = hex_rgb("#C94648")
    c_red_d = hex_rgb("#9A3034")
    c_red_l = hex_rgb("#DB5B5D")
    arr = np.full((size, size, 3), c_red, dtype=np.float32)
    # Chunky ribbed brim (v < 0.34) with vertical rib grooves
    rib = np.sin(2.0 * math.pi * u * 28.0)
    arr[(v < 0.34) & (rib < -0.35)] = c_red_d
    arr[(v < 0.34) & (rib > 0.45)] = c_red_l
    arr[np.abs(v - 0.34) < 0.012] = c_red_d
    # Subtle cable-knit vertical panels on crown
    cab = np.sin(2.0 * math.pi * u * 8.0)
    arr[(v >= 0.34) & (np.abs(cab) > 0.85)] = c_red_d
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").save(OUT_GAME / "hat_beanie_brick.png")
    print("SAVED: hat_beanie_brick.png")


def main():
    import os
    if os.environ.get("OUTFITS_ONLY", "0") == "1":
        build_outfits()
        print("MII_V4_OUTFITS_ONLY_DONE")
        return
    build_face_layers()
    build_outfits()
    build_hats()
    print("MII_V4_TEXTURES_DONE")


if __name__ == "__main__":
    main()
