#!/usr/bin/env python3
"""
High-Craft 2x-Supersampled (2048 -> 1024 Lanczos) Public Aquarium Staff Uniform & Shoe Texture Painter (V6.2)
Matches our approved 4-role staff design sheet & exact V6.2 Nintendo Switch fabric craft:
  1. staff_aquarist.png    — Ocean-teal polo w/ white whale logo + dark-navy multi-pocket utility vest + ID badge + navy cargo pants
  2. staff_cashier.png     — Crisp warm-ivory collared barista/retail shirt + rich espresso-caramel canvas bib apron + waist pocket + name tag + dark charcoal trousers
  3. staff_maintenance.png — Warm amber-ochre & slate-grey two-tone utility shirt + leather tool belt w/ pouches + charcoal work pants
  4. staff_cleaner.png     — Fresh sky-mint collared service smock w/ white piping + nametag + dark-slate waist apron pouch + slate pants
  5. shoe_staff_boot.png   — Dark-navy waterproof deck/work shoe w/ stitched welt & textured sole
  6. shoe_staff_sneaker.png— Clean grey-and-white non-slip service sneaker w/ eyelets & crisscross laces
"""
import math
from pathlib import Path
from PIL import Image, ImageDraw

from paint_v6_rich_textures import (
    S, FINAL_S, X_BODY_MAX, X_FRONT, Y_SPLIT,
    add_weave_noise, draw_dashed_line, add_garment_ao,
)

PROD_TEX_DIR = Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/assets/visitors-tomodachi-v4/textures")
PROD_TEX_DIR.mkdir(parents=True, exist_ok=True)


def save_prod(img: Image.Image, fname: str):
    out = img.convert("RGB").resize((FINAL_S, FINAL_S), Image.Resampling.LANCZOS)
    out.save(PROD_TEX_DIR / fname, optimize=True)


def draw_id_badge(dr, cx, cy, lanyard_col="#23648A"):
    """Crisp aquarium staff lanyard + laminated photo ID badge."""
    dr.line([(X_FRONT - 68, 0), (cx, cy - 32), (X_FRONT + 68, 0)], fill=lanyard_col, width=8)
    dr.rounded_rectangle([cx - 46, cy - 26, cx + 46, cy + 36], radius=8, fill="#F7F8FA", outline="#28384A", width=5)
    dr.rectangle([cx - 38, cy - 16, cx - 8, cy + 20], fill="#6CA0C8", outline="#385875", width=3)  # photo box
    dr.ellipse([cx - 29, cy - 10, cx - 17, cy + 2], fill="#F5D0B2")
    dr.line([(cx + 2, cy - 8), (cx + 36, cy - 8)], fill="#244260", width=6)
    dr.line([(cx + 2, cy + 6), (cx + 30, cy + 6)], fill="#7A8E9E", width=5)
    dr.line([(cx + 2, cy + 18), (cx + 26, cy + 18)], fill="#7A8E9E", width=4)


def paint_staff_uniforms():
    # -------------------------------------------------------------------------
    # 1. AQUARIST / KEEPER (staff_aquarist.png)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#2D3F59")  # Dark-navy utility vest base
    dr = ImageDraw.Draw(img)
    # Ocean-teal quick-dry polo collar & V-neck center peeking above vest!
    dr.polygon([(X_FRONT - 140, 0), (X_FRONT + 140, 0), (X_FRONT, 345)], fill="#35A0A6")
    # Polo collar wings + placket buttons
    dr.polygon([(X_FRONT - 132, 0), (X_FRONT - 18, 128), (X_FRONT - 155, 138)], fill="#46B8BE", outline="#1F6F74")
    dr.polygon([(X_FRONT + 132, 0), (X_FRONT + 18, 128), (X_FRONT + 155, 138)], fill="#46B8BE", outline="#1F6F74")
    dr.line([(X_FRONT, 96), (X_FRONT, 285)], fill="#1F6F74", width=8)
    for by in (148, 212):
        dr.ellipse([X_FRONT - 9, by - 9, X_FRONT + 9, by + 9], fill="#E6F7F8", outline="#1D5E63", width=3)
    # Vest center zipper & stitched seams
    dr.line([(X_FRONT, 345), (X_FRONT, Y_SPLIT)], fill="#1A2638", width=10)
    draw_dashed_line(dr, (X_FRONT - 18, 360), (X_FRONT - 18, Y_SPLIT - 20), "#536E94", width=3, dash=12, gap=8)
    draw_dashed_line(dr, (X_FRONT + 18, 360), (X_FRONT + 18, Y_SPLIT - 20), "#536E94", width=3, dash=12, gap=8)
    # Cute crisp white whale aquarium logo on right chest (viewer right!)
    wx, wy = X_FRONT + 178, 255
    dr.ellipse([wx - 46, wy - 20, wx + 26, wy + 20], fill="#F5FAFC")
    dr.polygon([(wx + 20, wy), (wx + 52, wy - 24), (wx + 48, wy + 20)], fill="#F5FAFC")
    dr.ellipse([wx - 28, wy - 6, wx - 20, wy + 2], fill="#24354D")
    # Multi-pocket utility vest pockets (4 crisp cargo pockets!)
    for sgn in (-1, 1):
        px0 = X_FRONT + (108 if sgn > 0 else -288)
        px1 = px0 + 180
        # Upper chest pocket
        dr.rounded_rectangle([px0, 385, px1, 535], radius=10, fill="#354A69", outline="#1C293D", width=5)
        dr.rectangle([px0, 385, px1, 430], fill="#3F577A", outline="#1C293D", width=4)
        # Lower cargo utility pocket
        dr.rounded_rectangle([px0 - 8, 620, px1 + 8, 860], radius=12, fill="#354A69", outline="#1C293D", width=5)
        dr.rectangle([px0 - 8, 620, px1 + 8, 675], fill="#3F577A", outline="#1C293D", width=4)
        draw_dashed_line(dr, (px0 + 8, 662), (px1 - 8, 662), "#6785B0", width=3, dash=10, gap=8)
    # ID badge lanyard right at center chest!
    draw_id_badge(dr, X_FRONT, 470, lanyard_col="#298794")
    # Short-sleeve ocean-teal quick-dry polo sleeves + exposed forearm skin!
    dr.rectangle([X_BODY_MAX, 0, S, 760], fill="#35A0A6")
    dr.line([(X_BODY_MAX, 760), (S, 760)], fill="#1F6F74", width=10)
    draw_dashed_line(dr, (X_BODY_MAX, 738), (S, 738), "#7AE0E6", width=3, dash=14, gap=10)
    dr.rectangle([X_BODY_MAX, 760, S, S], fill="#F4CFAF")  # short-sleeve forearm!
    # Navy waterproof cargo trousers w/ side knee pockets & stitched seams!
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#243347")
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, Y_SPLIT + 86], fill="#1B2636")
    dr.line([(X_FRONT, Y_SPLIT + 10), (X_FRONT, Y_SPLIT + 260)], fill="#141D29", width=7)
    for sgn in (-1, 1):
        # Side cargo thigh pockets
        cx = X_FRONT + sgn * 290
        dr.rounded_rectangle([cx - 65, Y_SPLIT + 240, cx + 65, Y_SPLIT + 470], radius=10, fill="#2C3E57", outline="#16202E", width=5)
        dr.rectangle([cx - 65, Y_SPLIT + 240, cx + 65, Y_SPLIT + 290], fill="#344966", outline="#16202E", width=4)
    dr.rectangle([0, S - 120, X_BODY_MAX, S], fill="#1D2A3B")
    img = add_weave_noise(img, (0, 0, X_BODY_MAX, S), amp=5, mode="twill", seed=111)
    save_prod(add_garment_ao(img), "staff_aquarist.png")

    # -------------------------------------------------------------------------
    # 2. CAFE BARISTA / GIFT SHOP CASHIER (staff_cashier.png)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#F6F0E4")  # Crisp warm-ivory barista/cashier collared shirt!
    dr = ImageDraw.Draw(img)
    # Soft cream shirt collar + front button placket
    dr.polygon([(X_FRONT - 135, 0), (X_FRONT - 14, 132), (X_FRONT - 165, 148)], fill="#FDFBF7", outline="#B8AEA0")
    dr.polygon([(X_FRONT + 135, 0), (X_FRONT + 14, 132), (X_FRONT + 165, 148)], fill="#FDFBF7", outline="#B8AEA0")
    dr.line([(X_FRONT, 128), (X_FRONT, 285)], fill="#C8BEB0", width=5)
    # Rich espresso-caramel canvas barista bib apron (instant 25m contrast vs teal/amber/mint!)
    apron_col = "#7B4A2D"
    apron_dark = "#56321C"
    apron_hi = "#945D3B"
    # Neck & shoulder apron straps wrapping cleanly to back
    for sgn in (-1, 1):
        dr.rectangle([X_FRONT + sgn * 155 - 24, 0, X_FRONT + sgn * 155 + 24, 290], fill=apron_dark, outline="#3B2111", width=4)
        # Brass D-ring buckle where strap meets bib!
        dr.rounded_rectangle([X_FRONT + sgn * 155 - 22, 235, X_FRONT + sgn * 155 + 22, 275], radius=6, fill="#D9B05B", outline="#735318", width=4)
    # Dark charcoal barista trousers across lower body
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#30353D")
    # Waist wrap apron band encircling entire torso cleanly (front + sides + back!)
    dr.rectangle([0, Y_SPLIT - 82, X_BODY_MAX, Y_SPLIT - 20], fill=apron_dark, outline="#3B2111", width=5)
    # Back apron bow-knot & dangling tie tails at back seam (x=0 & x=X_BODY_MAX)
    for bx in (0, X_BODY_MAX):
        dr.polygon([(bx - 42, Y_SPLIT - 24), (bx + 42, Y_SPLIT - 24), (bx + 78, Y_SPLIT + 150), (bx + 18, Y_SPLIT + 150)], fill=apron_col, outline="#3B2111")
        dr.polygon([(bx - 42, Y_SPLIT - 24), (bx + 42, Y_SPLIT - 24), (bx - 18, Y_SPLIT + 150), (bx - 78, Y_SPLIT + 150)], fill=apron_col, outline="#3B2111")
        dr.ellipse([bx - 36, Y_SPLIT - 70, bx + 36, Y_SPLIT - 14], fill=apron_hi, outline="#3B2111", width=5)
    # Front bib + apron skirt extending cleanly down over upper trousers
    dr.rounded_rectangle([X_FRONT - 235, 258, X_FRONT + 235, Y_SPLIT + 420], radius=18, fill=apron_col, outline="#3B2111", width=7)
    # Contrast topstitching along bib & pocket edges
    draw_dashed_line(dr, (X_FRONT - 215, 282), (X_FRONT + 215, 282), "#C89972", width=3, dash=14, gap=10)
    draw_dashed_line(dr, (X_FRONT - 215, 282), (X_FRONT - 215, Y_SPLIT + 400), "#C89972", width=3, dash=14, gap=10)
    draw_dashed_line(dr, (X_FRONT + 215, 282), (X_FRONT + 215, Y_SPLIT + 400), "#C89972", width=3, dash=14, gap=10)
    # Crisp white staff name badge on upper bib + little teal ocean emblem!
    dr.rounded_rectangle([X_FRONT + 56, 335, X_FRONT + 186, 404], radius=10, fill="#FAFBFD", outline="#3B2111", width=5)
    dr.ellipse([X_FRONT + 70, 350, X_FRONT + 102, 388], fill="#39A5B0")
    dr.line([(X_FRONT + 114, 362), (X_FRONT + 174, 362)], fill="#3B2A20", width=6)
    dr.line([(X_FRONT + 114, 380), (X_FRONT + 162, 380)], fill="#8C7B70", width=5)
    # Large divided front apron pocket (for order pad & pen!)
    dr.rounded_rectangle([X_FRONT - 175, Y_SPLIT + 40, X_FRONT + 175, Y_SPLIT + 295], radius=14, fill=apron_hi, outline="#3B2111", width=6)
    dr.line([(X_FRONT, Y_SPLIT + 40), (X_FRONT, Y_SPLIT + 295)], fill="#3B2111", width=6)
    # Little silver pen clipped into right pocket
    dr.rounded_rectangle([X_FRONT + 102, Y_SPLIT + 8, X_FRONT + 124, Y_SPLIT + 88], radius=6, fill="#D8E0E8", outline="#2E3640", width=4)
    # Warm ivory sleeves with neatly rolled cuffs
    dr.rectangle([X_BODY_MAX, 0, S, S - 150], fill="#F6F0E4")
    dr.rectangle([X_BODY_MAX, S - 150, S, S - 92], fill="#E6DEC8")
    dr.line([(X_BODY_MAX, S - 150), (S, S - 150)], fill="#9E9382", width=5)
    dr.rectangle([X_BODY_MAX, S - 92, S, S], fill="#F6D4B6")  # forearm below rolled cuff
    img = add_weave_noise(img, (0, 0, X_BODY_MAX, S), amp=5, mode="twill", seed=121)
    save_prod(add_garment_ao(img), "staff_cashier.png")

    # -------------------------------------------------------------------------
    # 3. MAINTENANCE TECHNICIAN (staff_maintenance.png)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#E39B3E")  # Warm amber-ochre upper work shirt!
    dr = ImageDraw.Draw(img)
    # Two-tone slate-grey lower torso block (iconic high-vis tech work shirt!)
    dr.rectangle([0, 620, X_BODY_MAX, Y_SPLIT], fill="#5E6670")
    dr.line([(0, 620), (X_BODY_MAX, 620)], fill="#3E444C", width=8)
    # Slate collared neck + front button placket
    dr.polygon([(X_FRONT - 135, 0), (X_FRONT - 16, 132), (X_FRONT - 165, 146)], fill="#6C7580", outline="#383E45")
    dr.polygon([(X_FRONT + 135, 0), (X_FRONT + 16, 132), (X_FRONT + 165, 146)], fill="#6C7580", outline="#383E45")
    dr.rectangle([X_FRONT - 26, 95, X_FRONT + 26, Y_SPLIT], fill="#D48D32", outline="#8F5C1A", width=4)
    dr.rectangle([X_FRONT - 26, 620, X_FRONT + 26, Y_SPLIT], fill="#525A63", outline="#343940", width=4)
    for by in (220, 405, 580, 745):
        dr.ellipse([X_FRONT - 12, by - 12, X_FRONT + 12, by + 12], fill="#3B4047", outline="#1F2226", width=4)
    # Twin utility chest flap pockets (ochre + slate accents!)
    for sgn in (-1, 1):
        px0 = X_FRONT + (108 if sgn > 0 else -278)
        px1 = px0 + 170
        dr.rounded_rectangle([px0, 290, px1, 470], radius=10, fill="#D68E33", outline="#825316", width=5)
        dr.rectangle([px0, 290, px1, 355], fill="#6C7580" if sgn > 0 else "#E8A64E", outline="#523610", width=4)
    # Iconic BROWN LEATHER UTILITY TOOL BELT w/ brass buckle & side tool pouches right at waist hem!
    dr.rectangle([0, Y_SPLIT - 140, X_BODY_MAX, Y_SPLIT - 24], fill="#734A2B")
    dr.line([(0, Y_SPLIT - 140), (X_BODY_MAX, Y_SPLIT - 140)], fill="#4A2E19", width=8)
    dr.line([(0, Y_SPLIT - 24), (X_BODY_MAX, Y_SPLIT - 24)], fill="#4A2E19", width=8)
    dr.rounded_rectangle([X_FRONT - 54, Y_SPLIT - 134, X_FRONT + 54, Y_SPLIT - 30], radius=10, fill="#D9A84E", outline="#6E4E1B", width=8)
    dr.rectangle([X_FRONT - 24, Y_SPLIT - 110, X_FRONT + 24, Y_SPLIT - 54], fill="#59381E")
    # Twin hanging tool belt pouches on sides
    for sgn in (-1, 1):
        tx = X_FRONT + sgn * 255
        dr.rounded_rectangle([tx - 62, Y_SPLIT - 148, tx + 62, Y_SPLIT - 6], radius=10, fill="#855633", outline="#4A2E19", width=6)
        dr.rectangle([tx - 46, Y_SPLIT - 124, tx + 46, Y_SPLIT - 82], fill="#633D21")
    # Rolled-up amber sleeves + slate cuff roll + forearm skin!
    dr.rectangle([X_BODY_MAX, 0, S, 780], fill="#E39B3E")
    dr.rectangle([X_BODY_MAX, 780, S, 920], fill="#6C7580")
    dr.line([(X_BODY_MAX, 780), (S, 780)], fill="#3E444C", width=8)
    dr.line([(X_BODY_MAX, 920), (S, 920)], fill="#3E444C", width=8)
    dr.rectangle([X_BODY_MAX, 920, S, S], fill="#EEC19B")
    # Dark charcoal straight work trousers w/ double-stitched knee reinforcements
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#3F444C")
    dr.line([(X_FRONT, Y_SPLIT + 10), (X_FRONT, Y_SPLIT + 270)], fill="#292D33", width=7)
    dr.rectangle([0, Y_SPLIT + 370, X_BODY_MAX, Y_SPLIT + 640], fill="#494F59")  # knee guard panel!
    draw_dashed_line(dr, (0, Y_SPLIT + 382), (X_BODY_MAX, Y_SPLIT + 382), "#6E7785", width=3, dash=14, gap=10)
    draw_dashed_line(dr, (0, Y_SPLIT + 628), (X_BODY_MAX, Y_SPLIT + 628), "#6E7785", width=3, dash=14, gap=10)
    img = add_weave_noise(img, (0, 0, X_BODY_MAX, S), amp=6, mode="twill", seed=131)
    save_prod(add_garment_ao(img), "staff_maintenance.png")

    # -------------------------------------------------------------------------
    # 4. CLEANER / JANITOR (staff_cleaner.png)
    # -------------------------------------------------------------------------
    img = Image.new("RGB", (S, S), "#A8DCE3")  # Fresh sky-mint service smock!
    dr = ImageDraw.Draw(img)
    # Crisp white sailor/service collar & front piped trim!
    dr.polygon([(X_FRONT - 140, 0), (X_FRONT - 14, 140), (X_FRONT - 175, 152)], fill="#F7FCFD", outline="#4E8D96")
    dr.polygon([(X_FRONT + 140, 0), (X_FRONT + 14, 140), (X_FRONT + 175, 152)], fill="#F7FCFD", outline="#4E8D96")
    dr.line([(X_FRONT, 128), (X_FRONT, 595)], fill="#589BA6", width=8)
    # Crisp white chest nametag (viewer right!)
    dr.rounded_rectangle([X_FRONT + 120, 268, X_FRONT + 242, 326], radius=8, fill="#FFFFFF", outline="#467C85", width=5)
    dr.line([(X_FRONT + 140, 297), (X_FRONT + 222, 297)], fill="#356870", width=8)
    # Iconic DARK-SLATE UTILITY WAIST APRON POUCH around lower torso (from concept sheet!)
    dr.rectangle([0, 610, X_BODY_MAX, Y_SPLIT - 90], fill="#424C57")
    dr.line([(0, 610), (X_BODY_MAX, 610)], fill="#283038", width=10)
    dr.line([(0, Y_SPLIT - 90), (X_BODY_MAX, Y_SPLIT - 90)], fill="#283038", width=8)
    # Waist apron front divided pockets
    dr.rounded_rectangle([X_FRONT - 235, 650, X_FRONT + 235, Y_SPLIT - 115], radius=12, fill="#4E5A66", outline="#262E36", width=5)
    dr.line([(X_FRONT - 55, 650), (X_FRONT - 55, Y_SPLIT - 115)], fill="#262E36", width=6)
    dr.line([(X_FRONT + 85, 650), (X_FRONT + 85, Y_SPLIT - 115)], fill="#262E36", width=6)
    draw_dashed_line(dr, (X_FRONT - 220, 672), (X_FRONT + 220, 672), "#8A9BAE", width=3, dash=12, gap=8)
    # Lower sky-mint smock hem peeking cleanly beneath waist pouch
    dr.line([(0, Y_SPLIT - 14), (X_BODY_MAX, Y_SPLIT - 14)], fill="#5595A0", width=6)
    # Short sky-mint sleeves w/ crisp white piped cuff + forearm skin!
    dr.rectangle([X_BODY_MAX, 0, S, 760], fill="#A8DCE3")
    dr.rectangle([X_BODY_MAX, 700, S, 760], fill="#F7FCFD")
    dr.line([(X_BODY_MAX, 700), (S, 700)], fill="#5595A0", width=6)
    dr.rectangle([X_BODY_MAX, 760, S, S], fill="#F5CFAF")
    # Clean dark-slate straight service trousers
    dr.rectangle([0, Y_SPLIT, X_BODY_MAX, S], fill="#4A545E")
    dr.line([(X_FRONT, Y_SPLIT + 16), (X_FRONT, S - 30)], fill="#5C6773", width=5)
    dr.rectangle([0, S - 110, X_BODY_MAX, S], fill="#3D464F")
    img = add_weave_noise(img, (0, 0, X_BODY_MAX, S), amp=4, mode="weave", seed=141)
    save_prod(add_garment_ao(img), "staff_cleaner.png")


def paint_staff_shoes():
    Y_TOP_END = 574
    Y_SOLE_BEG = 1556

    # 1. Dark-Navy Waterproof Deck / Work Shoe (shoe_staff_boot.png)
    img = Image.new("RGB", (S, S), "#2B3C54")
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, Y_SOLE_BEG, S, S], fill="#1C2533")
    dr.rectangle([0, Y_SOLE_BEG, S, Y_SOLE_BEG + 46], fill="#3D5270")
    draw_dashed_line(dr, (0, Y_SOLE_BEG + 22), (S, Y_SOLE_BEG + 22), "#9BB5D6", width=5, dash=18, gap=12)
    dr.rectangle([0, 0, S, Y_TOP_END], fill="#2F425C")
    dr.arc([420, 75, S - 420, 420], 180, 360, fill="#1B283B", width=16)
    dr.ellipse([490, 385, S - 490, 565], fill="#192333", outline="#4C6487", width=10)
    img = add_weave_noise(img, (0, 0, S, Y_SOLE_BEG), amp=5, mode="suede", seed=151)
    save_prod(img, "shoe_staff_boot.png")

    # 2. Clean Grey-and-White Non-Slip Service Sneaker (shoe_staff_sneaker.png)
    img = Image.new("RGB", (S, S), "#8A949E")
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, Y_SOLE_BEG, S, S], fill="#F5F6F7")
    dr.rectangle([0, Y_SOLE_BEG + 58, S, Y_SOLE_BEG + 80], fill="#53606E")
    dr.rectangle([0, S - 70, S, S], fill="#5A636C")
    dr.rectangle([0, 0, S, Y_TOP_END], fill="#8A949E")
    dr.ellipse([360, -110, S - 360, 175], fill="#F5F6F7", outline="#D2D6DA", width=8)
    dr.rounded_rectangle([680, 162, S - 680, 520], radius=36, fill="#F2F4F6", outline="#5A6673", width=8)
    ys_lace = [212, 282, 352, 422]
    xl, xr = 638, S - 638
    for idx, yl in enumerate(ys_lace):
        if idx < len(ys_lace) - 1:
            yn = ys_lace[idx + 1]
            dr.line([(xl, yl), (xr, yn)], fill="#FFFFFF", width=22)
            dr.line([(xr, yl), (xl, yn)], fill="#FFFFFF", width=22)
        if idx == 0:
            dr.line([(xl, yl), (xr, yl)], fill="#FFFFFF", width=24)
        for ex in (xl, xr):
            dr.ellipse([ex - 18, yl - 18, ex + 18, yl + 18], fill="#E4E7EB", outline="#485461", width=5)
    dr.ellipse([580, 495, S - 580, 595], fill="#485461", outline="#FFFFFF", width=12)
    img = add_weave_noise(img, (0, 0, S, Y_SOLE_BEG), amp=4, mode="weave", seed=152)
    save_prod(img, "shoe_staff_sneaker.png")
    print("[V6.2 STAFF] Painted 4 staff uniforms & 2 UV staff shoes (2048 -> 1024)!")


if __name__ == "__main__":
    paint_staff_uniforms()
    paint_staff_shoes()
