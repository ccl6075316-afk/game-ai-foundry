#!/usr/bin/env python3
"""
Production V6.2 High-Craft 2x-Supersampled (2048 -> 1024 Lanczos) Switch Visitor Texture Painter
Generates ALL 9 production outfits + 3 UV-mapped shoes directly into:
  projects/fishing-2d/game/assets/visitors-tomodachi-v4/textures/
All face/expression textures (v5 extracted) are left 100% UNTOUCHED!
"""
import math
import random
from pathlib import Path
from PIL import Image, ImageDraw

from paint_v6_rich_textures import (
    S, FINAL_S, X_BODY_MAX, X_FRONT, Y_SPLIT,
    add_weave_noise, draw_dashed_line, add_garment_ao,
)

PROD_TEX_DIR = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4/textures")
V6_EXP_DIR = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4/v6_exp")
PROD_TEX_DIR.mkdir(parents=True, exist_ok=True)


def save_prod(img: Image.Image, fname: str):
    out = img.convert("RGB").resize((FINAL_S, FINAL_S), Image.Resampling.LANCZOS)
    out.save(PROD_TEX_DIR / fname, optimize=True)


def copy_approved_v6_base():
    """Copies the 4 already-approved V6.2 outfits & 3 UV shoes cleanly into production textures/."""
    mapping = [
        ("v6_outfit_blazer.png",         "outfit_blazer_charcoal.png"),
        ("v6_outfit_sweater_floral.png", "outfit_cream_skirt.png"),
        ("v6_outfit_street_green.png",   "outfit_green_layer.png"),
        ("v6_outfit_kid_sailor.png",     "outfit_kid_sailor.png"),
        ("v6_shoe_loafer.png",           "shoe_loafer_tan.png"),
        ("v6_shoe_maryjane.png",         "shoe_flat_mint.png"),
        ("v6_shoe_sneaker.png",          "shoe_sneaker_navy.png"),
    ]
    for src_n, dst_n in mapping:
        src = V6_EXP_DIR / src_n
        if src.exists():
            Image.open(src).save(PROD_TEX_DIR / dst_n, optimize=True)


def paint_remaining_five_outfits():
    # -------------------------------------------------------------------------
    # 5. outfit_terracotta_stripes.png: Warm Coral-Terracotta & Cream Breton Knit + Indigo Cuffed Denim
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#FAF4E6")
    dr = ImageDraw.Draw(img)
    for y in range(118, Y_SPLIT - 88, 138):
        dr.rectangle([0, y, X_BODY_MAX, y + 62], fill="#CF5B42")
        dr.line([(0, y), (X_BODY_MAX, y)], fill="#A8432D", width=4)
        dr.line([(0, y + 62), (X_BODY_MAX, y + 62)], fill="#E27C64", width=4)
    # Boat-neck cream-navy trim & ribbed waist hem
    dr.rectangle([0, 0, X_BODY_MAX, 64], fill="#EFE6D2")
    dr.line([(0, 64), (X_BODY_MAX, 64)], fill="#314B6E", width=10)
    dr.rectangle([0, Y_SPLIT - 84, X_BODY_MAX, Y_SPLIT], fill="#EFE6D2")
    for rx in range(0, X_BODY_MAX, 22):
        dr.line([(rx, Y_SPLIT - 84), (rx, Y_SPLIT)], fill="#DCD0B6", width=5)
    # Cute stitched navy chest pocket w/ tiny white shell button!
    dr.rounded_rectangle([X_FRONT + 104, 320, X_FRONT + 226, 444], radius=12, fill="#2F496B", outline="#1F324A", width=5)
    draw_dashed_line(dr, (X_FRONT + 114, 344), (X_FRONT + 216, 344), "#9BB8DE", width=3, dash=10, gap=8)
    dr.ellipse([X_FRONT + 156, 366, X_FRONT + 174, 384], fill="#FAF4E6", outline="#1D2E45", width=3)
    # Sleeves
    dr.rectangle([X_BODY_MAX, 0, S, S], fill="#FAF4E6")
    for y in range(100, S - 150, 174):
        dr.rectangle([X_BODY_MAX, y, S, y + 78], fill="#CF5B42")
    dr.rectangle([X_BODY_MAX, S - 150, S, S], fill="#EFE6D2")
    for rx in range(X_BODY_MAX, S, 22):
        dr.line([(rx, S - 150), (rx, S)], fill="#DCD0B6", width=5)
    # Deep indigo stitched denim jeans w/ ochre top-stitch & rolled cuff
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S - 155], fill="#334E78")
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, Y_SPLIT + 86], fill="#2B4266")
    draw_dashed_line(dr, (0, Y_SPLIT + 72), (X_BODY_MAX, Y_SPLIT + 72), "#DDA34B", width=5, dash=14, gap=10)
    dr.line([(X_FRONT, Y_SPLIT + 10), (X_FRONT, Y_SPLIT + 260)], fill="#213452", width=7)
    for sgn in (-1, 1):
        draw_dashed_line(dr, (X_FRONT + sgn * 314, Y_SPLIT + 12), (X_FRONT + sgn * 314, S - 160), "#DDA34B", width=4, dash=14, gap=10)
    dr.rectangle([0, S - 155, X_BODY_MAX, S], fill="#6C8DB8")
    dr.line([(0, S - 155), (X_BODY_MAX, S - 155)], fill="#223554", width=8)
    img = add_weave_noise(img, (0, 0, S, Y_SPLIT), amp=5, mode="knit", seed=61)
    img = add_weave_noise(img, (0, Y_SPLIT, X_BODY_MAX, S), amp=6, mode="twill", seed=62)
    save_prod(add_garment_ao(img), "outfit_terracotta_stripes.png")

    # -------------------------------------------------------------------------
    # 6. outfit_denim_western.png: Classic Trucker Denim Jacket (Brass Buttons + Flap Pockets) + Warm Camel Chinos
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#4A6FA0")
    dr = ImageDraw.Draw(img)
    # Inner white crew tee down center opening
    dr.polygon([(X_FRONT - 115, 0), (X_FRONT + 115, 0), (X_FRONT + 96, Y_SPLIT), (X_FRONT - 96, Y_SPLIT)], fill="#F7F4EC")
    dr.arc([X_FRONT - 92, -62, X_FRONT + 92, 128], 0, 180, fill="#DDD7C8", width=16)
    # Denim trucker jacket front plackets, ochre double-stitching, brass shank buttons & twin chest flap pockets!
    for sgn in (-1, 1):
        # Drop shadow onto white tee
        dr.line([(X_FRONT + sgn * 102, 0), (X_FRONT + sgn * 90, Y_SPLIT)], fill="#DCD6C8", width=14)
        # Folded denim collar lapel
        dr.polygon([(X_FRONT + sgn * 112, 0), (X_FRONT + sgn * 238, 128), (X_FRONT + sgn * 155, 198), (X_FRONT + sgn * 104, 88)],
                   fill="#577FB3", outline="#2E4A70")
        # Front placket & ochre top-stitching
        dr.line([(X_FRONT + sgn * 112, 0), (X_FRONT + sgn * 96, Y_SPLIT)], fill="#284266", width=9)
        draw_dashed_line(dr, (X_FRONT + sgn * 134, 18), (X_FRONT + sgn * 118, Y_SPLIT - 20), "#E0A84E", width=4, dash=14, gap=10)
        # Vertical trucker V-seams
        draw_dashed_line(dr, (X_FRONT + sgn * 235, 220), (X_FRONT + sgn * 205, Y_SPLIT - 30), "#E0A84E", width=4, dash=14, gap=10)
        # Twin chest flap pockets w/ brass buttons!
        px0 = X_FRONT + (168 if sgn > 0 else -334)
        px1 = px0 + 166
        dr.rounded_rectangle([px0, 265, px1, 435], radius=10, fill="#446796", outline="#2A4469", width=5)
        dr.polygon([(px0, 265), (px1, 265), (px1, 326), (0.5 * (px0 + px1), 356), (px0, 326)], fill="#547BB0", outline="#2A4469")
        draw_dashed_line(dr, (px0 + 10, 316), (0.5 * (px0 + px1), 344), "#E0A84E", width=3, dash=10, gap=8)
        draw_dashed_line(dr, (px1 - 10, 316), (0.5 * (px0 + px1), 344), "#E0A84E", width=3, dash=10, gap=8)
        bx = 0.5 * (px0 + px1)
        dr.ellipse([bx - 13, 322, bx + 13, 348], fill="#DFAC52", outline="#6E4E1B", width=4)
    # Placket brass buttons along left placket
    for by in (340, 560, 780):
        dr.ellipse([X_FRONT - 148, by - 16, X_FRONT - 116, by + 16], fill="#DFAC52", outline="#6E4E1B", width=4)
    # Denim waist band hem
    dr.rectangle([0, Y_SPLIT - 76, X_BODY_MAX, Y_SPLIT], fill="#40628F")
    draw_dashed_line(dr, (0, Y_SPLIT - 72), (X_BODY_MAX, Y_SPLIT - 72), "#E0A84E", width=4, dash=14, gap=10)
    # Sleeves w/ denim cuff & brass button
    dr.rectangle([X_BODY_MAX, 0, S, S], fill="#4A6FA0")
    dr.rectangle([X_BODY_MAX, S - 150, S, S], fill="#416391")
    draw_dashed_line(dr, (X_BODY_MAX, S - 144), (S, S - 144), "#E0A84E", width=4, dash=14, gap=10)
    dr.ellipse([X_BODY_MAX + 320, S - 92, X_BODY_MAX + 350, S - 62], fill="#DFAC52", outline="#6E4E1B", width=4)
    # Warm camel corduroy/chino trousers
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#C49A6C")
    for cx in range(12, X_BODY_MAX, 24):
        dr.line([(cx, Y_SPLIT), (cx, S)], fill="#BA9062", width=4)
    dr.line([(0, Y_SPLIT + 86), (X_BODY_MAX, Y_SPLIT + 86)], fill="#916E48", width=6)
    dr.line([(X_FRONT, Y_SPLIT + 10), (X_FRONT, Y_SPLIT + 270)], fill="#8E6B45", width=6)
    dr.rectangle([0, S - 130, X_BODY_MAX, S], fill="#B58C5E")
    dr.line([(0, S - 130), (X_BODY_MAX, S - 130)], fill="#8A6741", width=6)
    img = add_weave_noise(img, (0, 0, S, Y_SPLIT), amp=7, mode="twill", seed=71)
    img = add_weave_noise(img, (0, Y_SPLIT, X_BODY_MAX, S), amp=5, mode="twill", seed=72)
    save_prod(add_garment_ao(img), "outfit_denim_western.png")

    # -------------------------------------------------------------------------
    # 7. outfit_floral_dress.png: Sky-Blue Peter-Pan Collar Knit Cardigan + Sunny Mustard Daisy Midi Skirt!
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#629FD6")
    dr = ImageDraw.Draw(img)
    # Soft vertical cardigan knit ribs
    for kx in range(28, X_BODY_MAX, 68):
        dr.line([(kx, 20), (kx, Y_SPLIT - 95)], fill="#5691C7", width=12)
    # Crisp white Peter-Pan rounded collar at top front!
    for sgn in (-1, 1):
        dr.pieslice([X_FRONT + (0 if sgn > 0 else -200), -58, X_FRONT + (200 if sgn > 0 else 0), 178],
                    0, 180, fill="#FAF8F2", outline="#3B6E9E", width=6)
    # Center cardigan button placket w/ 4 pearl buttons!
    dr.rectangle([X_FRONT - 34, 155, X_FRONT + 34, Y_SPLIT], fill="#5691C7", outline="#3F74A6", width=4)
    for by in (250, 440, 630, 820):
        dr.ellipse([X_FRONT - 18, by - 18, X_FRONT + 18, by + 18], fill="#FFFBF0", outline="#7A96B0", width=5)
    # Ribbed hem & cuffs
    dr.rectangle([0, Y_SPLIT - 98, X_BODY_MAX, Y_SPLIT], fill="#528CC2")
    for rx in range(0, X_BODY_MAX, 22):
        dr.line([(rx, Y_SPLIT - 98), (rx, Y_SPLIT)], fill="#4379AD", width=5)
    dr.rectangle([X_BODY_MAX, 0, S, S], fill="#629FD6")
    dr.rectangle([X_BODY_MAX, S - 165, S, S], fill="#528CC2")
    for rx in range(X_BODY_MAX, S, 22):
        dr.line([(rx, S - 165), (rx, S)], fill="#4379AD", width=5)
    # Sunny Warm Mustard-Yellow Botanical Daisy Midi Skirt w/ soft vertical pleats!
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#E0B642")
    rng = random.Random(303)
    for row in range(6):
        fy = Y_SPLIT + 90 + row * 155
        off = 55 if row % 2 == 0 else 135
        for col in range(7):
            fx = off + col * 182 + rng.randint(-20, 20)
            if fx > X_BODY_MAX - 30 or fy > S - 40:
                continue
            # Sage leaves
            dr.ellipse([fx - 34, fy - 12, fx + 34, fy + 16], fill="#6C9E54")
            # Crisp ivory 6-petal daisy!
            for k in range(6):
                a = k * (math.pi / 3.0)
                px, py = fx + math.cos(a) * 22, fy + math.sin(a) * 22
                dr.ellipse([px - 15, py - 15, px + 15, py + 15], fill="#FFFDF5")
            dr.ellipse([fx - 12, fy - 12, fx + 12, fy + 12], fill="#D97B29", outline="#8F4C14", width=3)
    # Soft vertical pleat light/shadow
    ov_pl = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    dpl = ImageDraw.Draw(ov_pl)
    for x in range(0, X_BODY_MAX, 8):
        w = math.sin(x * math.pi * 2.0 / 128.0)
        dpl.line([(x, Y_SPLIT), (x, S)], fill=(255, 255, 255, int(18 * w)) if w > 0 else (75, 50, 10, int(24 * (-w))), width=8)
    img = Image.alpha_composite(img.convert("RGBA"), ov_pl).convert("RGB")
    dr = ImageDraw.Draw(img)
    dr.line([(0, S - 48), (X_BODY_MAX, S - 48)], fill="#A88224", width=6)
    img = add_weave_noise(img, (0, 0, S, Y_SPLIT), amp=5, mode="knit", seed=81)
    save_prod(add_garment_ao(img), "outfit_floral_dress.png")

    # -------------------------------------------------------------------------
    # 8. outfit_cardigan_olive.png: Cozy Grandma Sage-Olive Knit Cardigan + Cream Lace Blouse + Warm Plaid Skirt!
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#6B7C54")
    dr = ImageDraw.Draw(img)
    # Cozy vertical knit ribbing on olive cardigan
    for kx in range(24, X_BODY_MAX, 56):
        dr.line([(kx, 20), (kx, Y_SPLIT - 95)], fill="#5F7049", width=10)
    # Cream lace-trimmed blouse V-front
    dr.polygon([(X_FRONT - 135, 0), (X_FRONT + 135, 0), (X_FRONT + 48, 420), (X_FRONT - 48, 420)], fill="#FAF3E2")
    dr.polygon([(X_FRONT - 52, 420), (X_FRONT + 52, 420), (X_FRONT + 52, Y_SPLIT), (X_FRONT - 52, Y_SPLIT)], fill="#5D6E47")
    # Scalloped lace collar border & pearl brooch!
    for sgn in (-1, 1):
        dr.line([(X_FRONT + sgn * 135, 0), (X_FRONT + sgn * 48, 420)], fill="#4A5838", width=10)
        draw_dashed_line(dr, (X_FRONT + sgn * 154, 18), (X_FRONT + sgn * 66, 420), "#8D9E75", width=4, dash=12, gap=10)
    # Pearl buttons down lower cardigan + warm patch pockets
    for by in (475, 650, 825):
        dr.ellipse([X_FRONT - 18, by - 18, X_FRONT + 18, by + 18], fill="#F7EBD2", outline="#5E523C", width=5)
    for sgn in (-1, 1):
        px0 = X_FRONT + (165 if sgn > 0 else -335)
        dr.rounded_rectangle([px0, 680, px0 + 170, 860], radius=14, fill="#5F7049", outline="#445233", width=5)
    # Ribbed hem & sleeves
    dr.rectangle([0, Y_SPLIT - 92, X_BODY_MAX, Y_SPLIT], fill="#596944")
    dr.rectangle([X_BODY_MAX, 0, S, S], fill="#6B7C54")
    dr.rectangle([X_BODY_MAX, S - 155, S, S], fill="#596944")
    for rx in range(X_BODY_MAX, S, 22):
        dr.line([(rx, S - 155), (rx, S)], fill="#4B5939", width=5)
    # Warm Heritage Tartan / Plaid Pleated Midi Skirt!
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#7C523B")
    for px in range(0, X_BODY_MAX, 128):
        dr.rectangle([px, Y_SPLIT, px + 44, S], fill="#5E3C2A")
        dr.line([(px + 84, Y_SPLIT), (px + 84, S)], fill="#C9A25B", width=8)
    for py in range(Y_SPLIT, S, 128):
        dr.rectangle([0, py, X_BODY_MAX, py + 38], fill="#613E2B")
        dr.line([(0, py + 82), (X_BODY_MAX, py + 82)], fill="#C9A25B", width=8)
        dr.line([(0, py + 62), (X_BODY_MAX, py + 62)], fill="#4A6345", width=10)
    img = add_weave_noise(img, (0, 0, S, S), amp=5, mode="knit", seed=91)
    save_prod(add_garment_ao(img), "outfit_cardigan_olive.png")

    # -------------------------------------------------------------------------
    # 9. outfit_vest_grandpa.png: Classic Grandpa Diamond-Argyle Knit Vest + Oxford Shirt + Tweed Trousers!
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#4B6352")
    dr = ImageDraw.Draw(img)
    # Crisp classic diamond argyle pattern across grandpa's knit vest!
    for row in range(6):
        cy = 120 + row * 170
        for col in range(8):
            cx = 76 + col * 164 + (82 if row % 2 == 1 else 0)
            if cx > X_BODY_MAX + 60 or cy > Y_SPLIT - 40:
                continue
            dcol = "#C89B54" if (row + col) % 2 == 0 else "#3A4F40"
            dr.polygon([(cx, cy - 72), (cx + 62, cy), (cx, cy + 72), (cx - 62, cy)], fill=dcol)
            # Crisp thin cream cross-stitch diagonal argyle lines
            dr.line([(cx - 62, cy - 72), (cx + 62, cy + 72)], fill="#EFE5CA", width=3)
            dr.line([(cx + 62, cy - 72), (cx - 62, cy + 72)], fill="#EFE5CA", width=3)
    # Crisp ivory oxford shirt V-collar + cute burgundy bow-tie/tie!
    dr.polygon([(X_FRONT - 130, 0), (X_FRONT + 130, 0), (X_FRONT, 285)], fill="#F8F3E6")
    dr.polygon([(X_FRONT - 122, 0), (X_FRONT - 20, 128), (X_FRONT - 148, 138)], fill="#FFFBF2", outline="#C9C0AC")
    dr.polygon([(X_FRONT + 122, 0), (X_FRONT + 20, 128), (X_FRONT + 148, 138)], fill="#FFFBF2", outline="#C9C0AC")
    # Classic burgundy knit tie
    dr.polygon([(X_FRONT - 26, 95), (X_FRONT + 26, 95), (X_FRONT + 18, 145), (X_FRONT - 18, 145)], fill="#8C333A", outline="#521B20")
    dr.polygon([(X_FRONT - 18, 145), (X_FRONT + 18, 145), (X_FRONT + 34, 285), (X_FRONT, 315), (X_FRONT - 34, 285)], fill="#8C333A", outline="#521B20")
    # Ribbed dark-forest V-neck trim & waist hem
    dr.line([(X_FRONT - 132, 0), (X_FRONT, 290), (X_FRONT + 132, 0)], fill="#2D3F32", width=18)
    dr.rectangle([0, Y_SPLIT - 92, X_BODY_MAX, Y_SPLIT], fill="#384D3E")
    for rx in range(0, X_BODY_MAX, 22):
        dr.line([(rx, Y_SPLIT - 92), (rx, Y_SPLIT)], fill="#2A3B2F", width=5)
    # Crisp ivory oxford shirt sleeves w/ buttoned cuffs!
    dr.rectangle([X_BODY_MAX, 0, S, S], fill="#F6F1E4")
    dr.rectangle([X_BODY_MAX, S - 165, S, S], fill="#EAE2D0")
    dr.line([(X_BODY_MAX, S - 165), (S, S - 165)], fill="#C7BEA8", width=6)
    dr.ellipse([X_BODY_MAX + 320, S - 100, X_BODY_MAX + 346, S - 74], fill="#C9B99B", outline="#7A6D55", width=3)
    # Warm espresso-brown tweed herringbone trousers w/ belt & brass buckle!
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#5E493A")
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, Y_SPLIT + 86], fill="#3A291E")  # leather belt!
    dr.rounded_rectangle([X_FRONT - 46, Y_SPLIT + 12, X_FRONT + 46, Y_SPLIT + 74], radius=8, fill="#D4A64E", outline="#6E4E1B", width=6)
    dr.line([(X_FRONT, Y_SPLIT + 86), (X_FRONT, S - 30)], fill="#6E5747", width=6)
    dr.rectangle([0, S - 110, X_BODY_MAX, S], fill="#523E30")
    dr.line([(0, S - 110), (X_BODY_MAX, S - 110)], fill="#3B2B20", width=6)
    img = add_weave_noise(img, (0, 0, X_BODY_MAX, Y_SPLIT), amp=5, mode="knit", seed=101)
    img = add_weave_noise(img, (0, Y_SPLIT, X_BODY_MAX, S), amp=7, mode="twill", seed=102)
    save_prod(add_garment_ao(img), "outfit_vest_grandpa.png")


if __name__ == "__main__":
    copy_approved_v6_base()
    paint_remaining_five_outfits()
    print("[V6.2 PROD] All 9 tailored Switch outfits & 3 UV shoes saved to production textures/!")
