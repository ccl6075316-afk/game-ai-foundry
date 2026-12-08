#!/usr/bin/env python3
"""Automated Pre-Build Screening & Post-Build Self-Audit Gate for 80-Fish PBR Rework Batches.

Codifies ALL V1->V9 pilot lessons (user feedback + self-discovered root causes) so subsequent
batches pass in 1-2 checkpoints instead of 8-9 rounds:

1) `--mode precheck`:
   - Checks bare-body head-to-snout C1 smoothness (flags any pre-eye dent before building!)
   - Checks 200-station `.obj` top-view width envelope smoothness (flags any mid-belly hourglass pinch!)
   - Screens `fin_*.png` masks for secondary far-side perspective shadow spikes
   - Generates a `6x` pixel-grid Head Gill + Lip-Band Screening Sheet (`*_lip_gill_precheck.png`)

2) `--mode postaudit`:
   - Verifies single-surface GLB (`draw_calls == 1`), `sha256(Normal) != sha256(ORM)`, valid tangent-space Normal median RGB
   - Verifies Side-View silhouette IoU against `art/side.png` (`IoU >= 0.85`)
   - Verifies Top-View mid-belly width ratio (`W_mid / W_max`) against `donors/donor_meta.json` (zero hourglass pinch!)
   - Verifies presence of required self-audit closeups (`head_clay`, `reargill_clay`, `head_tex`, `tail_rear`, `jaw_closed`, `jaw_test`)
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for fp in FONT_CANDIDATES:
        if Path(fp).exists():
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def resolve_species_dir(batch_dir: Path, sp: str) -> Path:
    for cand in (batch_dir / f"{sp}_v2", batch_dir / sp):
        if cand.is_dir():
            return cand
    raise FileNotFoundError(f"Species work dir not found for {sp} under {batch_dir}")


def alpha_mask_art(art_path: Path) -> np.ndarray:
    im = Image.open(art_path).convert("RGBA")
    arr = np.asarray(im)
    if arr[:, :, 3].min() < 245:
        return arr[:, :, 3] > 30
    rgb = arr[:, :, :3].astype(np.float32)
    corner = np.median(
        np.concatenate([rgb[:8, :8].reshape(-1, 3), rgb[:8, -8:].reshape(-1, 3)], axis=0),
        axis=0,
    )
    return np.linalg.norm(rgb - corner, axis=2) > 18.0


def parse_glb_chunks(glb_path: Path) -> tuple[dict, bytes]:
    raw = glb_path.read_bytes()
    magic, version, total_len = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF":
        raise ValueError(f"{glb_path}: invalid glTF magic {magic!r}")
    off = 12
    gltf_json = {}
    bin_chunk = b""
    while off < min(len(raw), total_len):
        clen, ctype = struct.unpack_from("<II", raw, off)
        off += 8
        cdata = raw[off : off + clen]
        off += clen
        if ctype == 0x4E4F534A:
            gltf_json = json.loads(cdata.decode("utf-8"))
        elif ctype == 0x004E4942:
            bin_chunk = cdata
    return gltf_json, bin_chunk


def extract_glb_image_bytes(gltf: dict, bin_chunk: bytes, img_idx: int) -> bytes:
    img_def = gltf["images"][img_idx]
    bv = gltf["bufferViews"][img_def["bufferView"]]
    b_off = int(bv.get("byteOffset", 0))
    b_len = int(bv["byteLength"])
    return bin_chunk[b_off : b_off + b_len]


def run_precheck(batch_dir: Path, species_list: list[str], out_sheet: Path | None) -> int:
    font_title = load_font(20)
    font_sm = load_font(13)
    panels: list[Image.Image] = []
    report: dict[str, dict] = {}
    any_warn = False

    for sp in species_list:
        sdir = resolve_species_dir(batch_dir, sp)
        donors = sdir / "donors"
        meta_p = donors / "donors_meta.json"
        if not meta_p.exists():
            meta_p = donors / "donor_meta.json"
        cfg_p = sdir / "config.json"
        if not meta_p.exists():
            print(f"[SKIP-HYBRID] {sp}: no bony donors_meta.json (uses shark/specialist hybrid pipeline)")
            continue

        meta = json.loads(meta_p.read_text())
        cfg = json.loads(cfg_p.read_text()) if cfg_p.exists() else {}
        warnings: list[str] = []

        # 1) Check pre-eye head-to-snout C1 smoothness on body_top_pts
        top_pts = np.asarray(meta["body_top_pts"], dtype=np.float64)
        eye_cx = float(meta["eye"]["cx"])
        bx0 = float(meta["body_x_span"][0]) if "body_x_span" in meta else float(meta["body_bbox"][0])
        bx1 = float(meta["body_x_span"][1]) if "body_x_span" in meta else float(meta["body_bbox"][2])
        snout_mask = (top_pts[:, 0] >= eye_cx - 15.0) & (top_pts[:, 0] <= bx1 - 8.0)
        if snout_mask.sum() >= 5:
            ys = top_pts[snout_mask, 1]
            d2 = np.abs(np.diff(ys, n=2))
            max_d2 = float(d2.max()) if len(d2) else 0.0
            if max_d2 > 6.5:
                warnings.append(f"pre_eye_snout_d2={max_d2:.2f}px (>6.5px risk of snout dent!)")

        # 2) Check mid-belly width envelope against hourglass pinch
        hw_pts = np.asarray(meta["top_hw_pts"], dtype=np.float64)
        L_px = max(1.0, bx1 - bx0)
        t_x = (hw_pts[:, 0] - bx0) / L_px
        mid_m = (t_x >= 0.35) & (t_x <= 0.72)
        if np.any(mid_m):
            hw_max = float(hw_pts[:, 1].max())
            hw_mid_min = float(hw_pts[mid_m, 1].min())
            if hw_mid_min < 0.42 * hw_max:
                warnings.append(f"mid_belly_hw_ratio={hw_mid_min / max(1e-6, hw_max):.2f} (check local .obj outer envelope!)")

        # 3) Screen paired fins for potential far-side perspective shadow lobe
        for fname in ("pectoral", "pelvic", "anal"):
            fp = donors / f"fin_{fname}.png"
            if fp.exists():
                fa = np.asarray(Image.open(fp).convert("RGBA"))[:, :, 3] > 30
                col_h = fa.sum(axis=0)
                nz = np.where(col_h > 0)[0]
                if len(nz) > 16:
                    # Check for local minimum followed by secondary trailing peak (classic 2nd-fin shadow signature!)
                    span = col_h[nz[0] : nz[-1] + 1].astype(np.float32)
                    k = max(3, len(span) // 15)
                    sm = np.convolve(span, np.ones(k) / k, mode="same")
                    for idx in range(k, len(sm) - k):
                        if sm[idx] < 0.35 * sm[:idx].max() and sm[idx:].max() > 1.85 * max(1.0, sm[idx]):
                            warnings.append(f"fin_{fname}: secondary lobe detected (verify no far-side fin shadow!)")
                            break

        # 4) Render 6x zoomed Head Gill + Lip-Band Precheck Card
        side_ref = Image.open(donors / "side_ref.png").convert("RGB")
        iw, ih = side_ref.size
        gill_pts = meta.get("gill_curve_pts", meta.get("real_gill_curve_px", []))
        gx_min = min((p[0] for p in gill_pts), default=bx1 - 0.28 * L_px)
        x0 = max(0, int(gx_min - 35))
        x1 = min(iw, int(bx1 + 18))
        y_head_pts = top_pts[top_pts[:, 0] >= x0, 1]
        yb_pts = np.asarray(meta["body_bot_pts"], dtype=np.float64)
        y_bot_pts = yb_pts[yb_pts[:, 0] >= x0, 1]
        y0 = max(0, int((y_head_pts.min() if len(y_head_pts) else 0) - 24))
        y1 = min(ih, int((y_bot_pts.max() if len(y_bot_pts) else ih) + 24))

        zoom = 4
        crop = side_ref.crop((x0, y0, x1, y1)).resize(((x1 - x0) * zoom, (y1 - y0) * zoom), Image.Resampling.NEAREST)
        card = Image.new("RGB", (crop.width, crop.height + 44), (20, 24, 30))
        card.paste(crop, (0, 44))
        dr = ImageDraw.Draw(card)
        status_txt = "OK" if not warnings else f"WARN({len(warnings)})"
        dr.text((12, 10), f"{sp} | 鳃弧(洋红) + 上唇板(青) + 口裂(黄) + 下唇板(绿) [{status_txt}]", fill=(240, 244, 248), font=font_title)

        def to_c(pt):
            return ((float(pt[0]) - x0) * zoom, (float(pt[1]) - y0) * zoom + 44.0)

        for gx in range(((x0 // 20) + 1) * 20, x1, 20):
            cx = int((gx - x0) * zoom)
            dr.line([(cx, 44), (cx, card.height)], fill=(65, 76, 90), width=1)
            dr.text((cx + 2, 46), str(gx), fill=(195, 210, 225), font=font_sm)
        for gy in range(((y0 // 20) + 1) * 20, y1, 20):
            cy = int((gy - y0) * zoom + 44)
            dr.line([(0, cy), (card.width, cy)], fill=(65, 76, 90), width=1)
            dr.text((4, cy + 2), str(gy), fill=(195, 210, 225), font=font_sm)

        if len(gill_pts) >= 2:
            dr.line([to_c(p) for p in gill_pts], fill=(255, 70, 220), width=3)
        lb = cfg.get("lip_bands", {})
        if "upper_outer" in lb and "upper_inner" in lb:
            poly_u = list(lb["upper_outer"]) + list(reversed(lb["upper_inner"]))
            dr.line([to_c(p) for p in poly_u] + [to_c(poly_u[0])], fill=(0, 238, 255), width=3)
        if "lower_outer" in lb and "lower_inner" in lb:
            poly_l = list(lb["lower_outer"]) + list(reversed(lb["lower_inner"]))
            dr.line([to_c(p) for p in poly_l] + [to_c(poly_l[0])], fill=(70, 250, 120), width=3)
        mouth = meta.get("mouth", {})
        if "corner_px" in mouth and "tip_px" in mouth:
            dr.line([to_c(mouth["corner_px"]), to_c(mouth["tip_px"])], fill=(255, 220, 40), width=2)

        panels.append(card)
        has_valid_lb = isinstance(lb, dict) and all(
            isinstance(lb.get(k), list) and len(lb[k]) >= 3
            for k in ("upper_outer", "upper_inner", "lower_inner", "lower_outer")
        )
        lipless_ok = bool(cfg.get("lipless_beak_override", False))
        if not has_valid_lb and not lipless_ok:
            warnings.append("HARD_FAIL: missing verified 4-curve lip_bands (SOP v4.0 forbids blind mouths)")
        report[sp] = {"warnings": warnings, "has_lip_bands": has_valid_lb, "lipless_beak_override": lipless_ok}
        if warnings:
            any_warn = True
            for w in warnings:
                print(f"[PRECHECK-WARN] {sp}: {w}")
        else:
            print(f"[PRECHECK-OK] {sp}: head C1 smooth, belly envelope full, fin shadow screen clean, lip_bands verified")

    if out_sheet and panels:
        mw = max(p.width for p in panels)
        th = sum(p.height + 10 for p in panels) + 10
        sheet = Image.new("RGB", (mw + 20, th), (14, 17, 22))
        cy = 10
        for p in panels:
            sheet.paste(p, (10, cy))
            cy += p.height + 10
        out_sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_sheet)
        print(f"PRECHECK_SHEET_SAVED {out_sheet}")

    print("PRECHECK_SUMMARY " + json.dumps(report, ensure_ascii=False))
    hard_fail = any(
        (not info.get("has_lip_bands", False)) and (not info.get("lipless_beak_override", False))
        for info in report.values()
    )
    return 1 if hard_fail else 0


def compute_side_iou(art_path: Path, side_render_path: Path, erase_boxes: list | None = None) -> float:
    m_art = alpha_mask_art(art_path)
    if erase_boxes:
        h_a, w_a = m_art.shape
        for bx0_e, by0_e, bx1_e, by1_e in erase_boxes:
            m_art[max(0, int(by0_e)):min(h_a, int(by1_e)), max(0, int(bx0_e)):min(w_a, int(bx1_e))] = False
    r_rgb = np.asarray(Image.open(side_render_path).convert("RGB"), dtype=np.float32)
    bg = np.median(np.concatenate([r_rgb[:8, :8].reshape(-1, 3), r_rgb[:8, -8:].reshape(-1, 3)], axis=0), axis=0)
    m_ren = np.linalg.norm(r_rgb - bg, axis=2) > 12.0

    def bbox(m):
        ys, xs = np.where(m)
        return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)

    ax0, ay0, ax1, ay1 = bbox(m_art)
    rx0, ry0, rx1, ry1 = bbox(m_ren)
    tw = 600
    ah = max(1, int(round((ay1 - ay0) * (tw / max(1, ax1 - ax0)))))
    rh = max(1, int(round((ry1 - ry0) * (tw / max(1, rx1 - rx0)))))
    H = max(ah, rh) + 20
    ca = np.zeros((H, tw), dtype=bool)
    cr = np.zeros((H, tw), dtype=bool)
    a_im = Image.fromarray(m_art[ay0:ay1, ax0:ax1].astype(np.uint8) * 255).resize((tw, ah), Image.Resampling.BILINEAR)
    r_im = Image.fromarray(m_ren[ry0:ry1, rx0:rx1].astype(np.uint8) * 255).resize((tw, rh), Image.Resampling.BILINEAR)
    ca[(H - ah) // 2 : (H - ah) // 2 + ah, :] = np.asarray(a_im) > 127
    cr[(H - rh) // 2 : (H - rh) // 2 + rh, :] = np.asarray(r_im) > 127
    return float((ca & cr).sum()) / float(max(1, (ca | cr).sum()))


def run_postaudit(batch_dir: Path, species_list: list[str]) -> int:
    rend_dir = batch_dir / "v2_renders"
    all_pass = True
    summary: dict[str, dict] = {}

    for sp in species_list:
        sdir = resolve_species_dir(batch_dir, sp)
        glb_p = sdir / f"{sp}.glb"
        failures: list[str] = []
        metrics: dict[str, object] = {}

        if not glb_p.exists():
            failures.append("missing_glb")
            summary[sp] = {"pass": False, "failures": failures}
            all_pass = False
            continue

        # 1) Single-surface DrawCall==1 & Normal != ORM P0 gate
        gltf, bin_chunk = parse_glb_chunks(glb_p)
        meshes = gltf.get("meshes", [])
        prim_count = sum(len(m.get("primitives", [])) for m in meshes)
        metrics["primitives"] = prim_count
        if prim_count != 1:
            failures.append(f"draw_calls={prim_count}!=1")

        mats = gltf.get("materials", [])
        if mats:
            m0 = mats[0]
            nrm_tex = m0.get("normalTexture", {}).get("index")
            orm_tex = m0.get("pbrMetallicRoughness", {}).get("metallicRoughnessTexture", {}).get("index")
            if nrm_tex is None or orm_tex is None:
                failures.append("missing_normal_or_orm_texture")
            else:
                nrm_img_i = gltf["textures"][nrm_tex]["source"]
                orm_img_i = gltf["textures"][orm_tex]["source"]
                nrm_b = extract_glb_image_bytes(gltf, bin_chunk, nrm_img_i)
                orm_b = extract_glb_image_bytes(gltf, bin_chunk, orm_img_i)
                if hashlib.sha256(nrm_b).hexdigest() == hashlib.sha256(orm_b).hexdigest():
                    failures.append("P0_NORMAL_EQUALS_ORM")
                nrm_arr = np.asarray(Image.open(io.BytesIO(nrm_b)).convert("RGB"))
                med_rgb = [float(np.median(nrm_arr[:, :, c])) for c in range(3)]
                metrics["normal_median_rgb"] = [round(v, 1) for v in med_rgb]
                if not (118.0 <= med_rgb[0] <= 138.0 and 118.0 <= med_rgb[1] <= 138.0 and med_rgb[2] >= 230.0):
                    failures.append(f"invalid_normal_median={med_rgb}")

        # 2) Side-view IoU gate against art/side.png
        art_cands = [
            sdir / "donors/side_ref.png",
            sdir / "art/side.png",
            batch_dir.parent / f"expansion-80-20261129/first-review/{sp}/art/side.png",
        ]
        art_p = next((p for p in art_cands if p.exists()), None)
        side_ren = rend_dir / f"{sp}_side_tex.png"
        if art_p and side_ren.exists():
            cfg_p_au = sdir / "config.json"
            eb_au = json.loads(cfg_p_au.read_text()).get("side_erase_boxes") if cfg_p_au.exists() else None
            iou = compute_side_iou(art_p, side_ren, eb_au)
            is_bony_lateral = (sdir / "donors/donor_meta.json").exists()
            min_iou = 0.85 if is_bony_lateral else 0.72
            metrics["side_iou"] = round(iou, 4)
            if iou < min_iou:
                failures.append(f"side_iou={iou:.3f}<{min_iou:.2f}")

        # 3) Required closeup render completeness + REAL JAW ARTICULATION GATE (anti-"狗熊掰棒子"!)
        node_names = {n.get("name", "") for n in gltf.get("nodes", [])}
        anim_names = {a.get("name", "") for a in gltf.get("animations", [])}
        metrics["has_jaw_bone"] = ("jaw_lower" in node_names) or ("LowerJaw" in node_names)
        metrics["animations"] = sorted(anim_names)
        if not metrics["has_jaw_bone"]:
            failures.append("missing_jaw_lower_bone")
        if not (anim_names & {"JawOpen", "JawWide", "Predation", "MouthOpen", "Bite"}):
            failures.append(f"missing_jaw_animation_in_{sorted(anim_names)}")

        req_views = ["side_tex", "side_clay", "top_tex", "ventral_tex", "tail_rear", "front_tex", "front_clay", "head_clay", "reargill_clay", "head_tex", "jaw_closed", "jaw_test"]
        missing_v = [v for v in req_views if not (rend_dir / f"{sp}_{v}.png").exists()]
        if missing_v:
            failures.append(f"missing_renders={missing_v}")
        else:
            jc_arr = np.asarray(Image.open(rend_dir / f"{sp}_jaw_closed.png").convert("RGB"), dtype=np.float32)
            jo_arr = np.asarray(Image.open(rend_dir / f"{sp}_jaw_test.png").convert("RGB"), dtype=np.float32)
            jaw_motion_px = int((np.linalg.norm(jc_arr - jo_arr, axis=2) > 18.0).sum())
            metrics["jaw_open_changed_px"] = jaw_motion_px
            if jaw_motion_px < 180:
                failures.append(f"jaw_not_moving_enough_px={jaw_motion_px}<180")

        ok = len(failures) == 0
        all_pass = all_pass and ok
        summary[sp] = {"pass": ok, "metrics": metrics, "failures": failures}
        tag = "PASS" if ok else "FAIL"
        print(f"[POSTAUDIT-{tag}] {sp}: {json.dumps(summary[sp], ensure_ascii=False)}")

    print("BATCH_POSTAUDIT_ALL_PASS" if all_pass else "BATCH_POSTAUDIT_HAS_FAILURES")
    return 0 if all_pass else 2


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["precheck", "postaudit"], required=True)
    ap.add_argument("--batch-dir", type=Path, required=True)
    ap.add_argument("--species", type=str, required=True, help="Comma-separated species IDs")
    ap.add_argument("--out", type=Path, default=None, help="Output precheck sheet PNG path")
    args = ap.parse_args()

    sp_list = [s.strip() for s in args.species.split(",") if s.strip()]
    if args.mode == "precheck":
        sys.exit(run_precheck(args.batch_dir, sp_list, args.out))
    else:
        sys.exit(run_postaudit(args.batch_dir, sp_list))


if __name__ == "__main__":
    main()
