#!/usr/bin/env python3
"""SOP v3.6 Section 10.1: Read-only Audit & Native SOP Feature Extractor for Legacy Formal Fish.

Directly imports and executes:
  1. `prepare_body_first_donors.measure_obj_trunk_width(local_obj)` -> exact 3x3 `fin_thickness_ratios`
     (`t_fin / W_body_max_obj`) from local `resources/fish-database/` reference `.obj` models!
  2. Real image-based painted lip-line detection on the BEFORE ortho side render (using exact camera
     world-space mapping from `render_f1_before` + `prepare_body_first_donors.detect_operculum_multicue()`),
     producing exact 3D `(x, z)` lip polyline + 2x zoomed visual verification overlay!

Outputs `refurbish_spec.json` per species into `work/rework-80-20261130/formal_<sp>/refurbish_spec.json`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter, gaussian_filter1d

ROOT = Path("/Users/czl/projects/game-ai-foundry")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prepare_body_first_donors as prep

DB_REF = ROOT / "resources/fish-database/references"
DB_MESH = ROOT / "resources/fish-database/artifacts/fishing-master-cdn-cnformal1-20261102/mesh-exports"
OUT_BASE = ROOT / "work/rework-80-20261130"
SCRATCH = Path("/Users/czl/.gemini/antigravity/brain/8a6dc941-f9ca-4747-ac72-73d43edbfabf/scratch/f1_audit")

# Species -> local fish-database reference JSON slug + whether painted lip line exists
SPECIES_DB_MAP: dict[str, dict] = {
    # Batch F1
    "yellow_croaker": {"slug": "yellowcroaker", "has_painted_lip": True, "sail_thin_dorsal": False},
    "mahi_mahi": {"slug": "dolphinfish", "has_painted_lip": True, "sail_thin_dorsal": False},
    "pacific_bluefin_tuna": {"slug": "bluefintuna", "has_painted_lip": True, "sail_thin_dorsal": False},
    "atlantic_sailfish": {"slug": "sailfish", "has_painted_lip": False, "sail_thin_dorsal": True},
    "african_catfish": {"slug": "africansharptoothcatfish", "has_painted_lip": False, "sail_thin_dorsal": False},
    "silver_arowana": {"slug": "sliverarowana", "has_painted_lip": True, "sail_thin_dorsal": False},
    # Batch F2 (with visually verified 2x-grid exact main operculum control anchors for curved/angled cichlid & cyprinid opercula)
    "carp": {
        "slug": "commoncarp", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(708, 173), (692, 188), (682, 214), (684, 240), (694, 260), (710, 276)],
    },
    "crucian": {
        "slug": "cruciancarp", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(700, 182), (680, 194), (668, 218), (670, 244), (681, 265), (696, 276)],
    },
    "grass_carp": {
        "slug": "grasscarp", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(766, 170), (756, 185), (751, 212), (756, 238), (766, 257), (780, 270)],
    },
    "bluegill": {"slug": "bluegill", "has_painted_lip": True, "sail_thin_dorsal": False},
    "nile_tilapia": {
        "slug": "niletilapia", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(706, 170), (682, 190), (662, 218), (674, 248), (686, 272), (698, 290)],
    },
    "piranha": {
        "slug": "redeyepiranha", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(660, 180), (638, 200), (626, 232), (632, 262), (652, 286), (676, 300)],
    },
    # Batch F3 (all 6 visually verified on 2x coordinate grids per SOP v3.7 Section 10.1 #4)
    "atlantic_salmon": {
        "slug": "atlanticsalmon", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(786, 182), (766, 200), (756, 224), (758, 248), (772, 266), (792, 276)],
    },
    "brown_trout": {
        "slug": "browntrout", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(766, 178), (744, 194), (730, 220), (735, 246), (752, 266), (774, 278)],
    },
    "rainbow_trout": {
        "slug": "rainbowtrout-rest-mesh", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(776, 174), (756, 194), (744, 222), (750, 248), (766, 268), (788, 280)],
    },
    "sea_bass": {
        "slug": "europeanseabass", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(746, 160), (714, 180), (690, 204), (702, 236), (718, 264), (736, 282)],
    },
    "zander": {
        "slug": "zander", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(746, 180), (724, 194), (708, 214), (722, 242), (744, 262), (768, 274)],
    },
    "peacock_bass": {
        "slug": "orinocopeacockbass", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(696, 168), (676, 188), (660, 208), (674, 244), (688, 276), (706, 296)],
    },
    # Batch F4 (all 4 visually verified on 2x/3x coordinate grids per SOP v3.7 Section 10.1 #4)
    "black_seabream": {
        "slug": "yellowfinseabream", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(686, 160), (668, 184), (652, 210), (668, 248), (686, 276), (706, 294)],
    },
    "red_emperor": {
        "slug": "redsnapper", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(666, 158), (636, 178), (612, 200), (632, 232), (654, 258), (676, 276)],
    },
    "clownfish": {
        "slug": "clownfish", "has_painted_lip": True, "sail_thin_dorsal": False,
        "gill_ctrl_px": [(708, 172), (694, 198), (690, 224), (702, 254), (722, 280), (746, 298)],
    },
    "hairtail": {
        "slug": "largeheadhairtail", "has_painted_lip": False, "sail_thin_dorsal": True,
        "gill_ctrl_px": [(828, 202), (814, 210), (806, 221), (818, 232), (832, 240)],
    },
}


def resolve_local_obj(slug: str) -> Path | None:
    p = DB_REF / f"fishing-master-cdn-cnformal1-20261102-{slug}.json"
    if not p.exists():
        cands = sorted(DB_REF.glob(f"*{slug}*.json"))
        p = cands[0] if cands else None
    if not p or not p.exists():
        return None
    d = json.loads(p.read_text())
    for aid in d.get("artifact_ids", []):
        if ":obj-" in aid:
            h = aid.split(":obj-")[-1]
            obj_p = DB_MESH / f"{h}.obj"
            if obj_p.exists():
                return obj_p
    return None


def trace_painted_lip_curve(
    img_path: Path,
    box_info: dict,
    eye_xz: tuple[float, float, float],
    jaw_x_range: tuple[float, float],
) -> dict | None:
    """Detect the REAL painted dark maxilla/lip crease directly from the BEFORE ortho side render!

    Maps pixel (u_px, v_px) <-> Blender 3D (x, z) using the exact Godot ortho camera parameters:
      Godot (X, Y) == Blender (X, Z) because Blender glTF export rotates +Z -> +Y and +Y -> -Z.
    Uses dynamic-programming ridge tracing on vertical dark-crease / Sobel-Y energy inside the jaw ROI
    strictly below the eye and bounded to the jaw span — ZERO guessed straight lines!
    """
    im = Image.open(img_path).convert("RGB")
    W, H = im.size
    rgb = np.array(im, dtype=np.float32) / 255.0
    bg = rgb[4, 4]
    fg = np.max(np.abs(rgb - bg[None, None, :]), axis=2) > (10.0 / 255.0)
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]

    # Exact Godot ortho camera mapping:
    # Vertical world span = cam_size (centered at ctr_y); horizontal span = cam_size * (W / H) (centered at ctr_x)
    cam_sz = float(box_info["cam_size"])
    cx_w = float(box_info["ctr_x"])
    cz_w = float(box_info["ctr_z"])  # Godot Y == Blender Z!
    span_x = cam_sz * (W / H)
    span_z = cam_sz

    def world_to_px(xw: float, zw: float) -> tuple[float, float]:
        px = (xw - cx_w) / span_x * W + 0.5 * W
        py = -(zw - cz_w) / span_z * H + 0.5 * H
        return px, py

    def px_to_world(px: float, py: float) -> tuple[float, float]:
        xw = (px - 0.5 * W) / W * span_x + cx_w
        zw = -(py - 0.5 * H) / H * span_z + cz_w
        return xw, zw

    eye_x, eye_z, eye_r = eye_xz
    jx0, jx1 = jaw_x_range
    # Search ROI: from slightly behind jaw_lower rear corner (up to under eye center) forward to snout tip!
    x_start_w = min(jx0 - 0.015, eye_x - 0.25 * eye_r)
    x_end_w = jx1 - 0.004
    eye_px, eye_py = world_to_px(eye_x, eye_z)
    eye_r_px = abs(world_to_px(eye_x + eye_r, eye_z)[0] - eye_px)
    px0, _ = world_to_px(x_start_w, eye_z)
    px1, _ = world_to_px(x_end_w, eye_z)
    # Allow upturned mouths (like silver_arowana) above eye_bot while strictly masking out the eyeball circle!
    _, py_top_lim = world_to_px(eye_x, eye_z + 0.45 * eye_r)
    ix0 = max(4, int(round(min(px0, px1))))
    ix1 = min(W - 5, int(round(max(px0, px1))))
    if ix1 - ix0 < 12:
        return None

    # Dark-crease response: local vertical dark valley (blurred_lum - lum) + dark-outline weighting
    l_sm = gaussian_filter(lum, sigma=0.8)
    l_bg = gaussian_filter(lum, sigma=5.0)
    dark_valley = np.clip(l_bg - l_sm, 0.0, 1.0)
    crease_score = dark_valley * (1.25 - 0.85 * l_sm)
    # Strictly exclude pixels inside 1.30 * eye_r of the eyeball so the eye rim NEVER pulls the lip curve!
    yy_all, xx_all = np.mgrid[0:H, 0:W]
    near_eye = ((xx_all - eye_px) ** 2 + (yy_all - eye_py) ** 2) < ((1.32 * eye_r_px) ** 2)
    crease_score[near_eye] = -0.30

    # Dynamic programming trace from snout tip (rightmost ix1) backward to maxilla corner (leftmost ix0)!
    cols = list(range(ix1, ix0 - 1, -1))
    y_min_g = max(4, int(round(py_top_lim)))
    band_lo, band_hi = y_min_g, H - 5
    ys_tip = np.where(fg[band_lo:band_hi, ix1])[0] + band_lo
    if len(ys_tip) < 4:
        for tx in range(ix1, ix0, -1):
            ys_t = np.where(fg[band_lo:band_hi, tx])[0] + band_lo
            if len(ys_t) >= 6:
                ix1 = tx
                ys_tip = ys_t
                break
    cols = list(range(ix1, ix0 - 1, -1))
    if len(cols) < 12:
        return None

    ys_all = np.where(fg[:, ix0:ix1 + 1])[0]
    y_max_g = min(H - 5, int(ys_all.max()) - 3) if len(ys_all) else H - 5
    if y_max_g <= y_min_g + 8:
        return None
    ny = y_max_g - y_min_g + 1
    nc = len(cols)

    # Check if there is a clean background mouth-notch right at the snout tip
    notch_y = None
    for tx in range(min(W - 4, ix1 + 6), max(ix0, ix1 - 12), -1):
        ys_f = np.where(fg[y_min_g:y_max_g + 1, tx])[0] + y_min_g
        if len(ys_f) >= 4:
            diffs = np.diff(ys_f)
            if diffs.max() >= 3:
                gi = int(np.argmax(diffs))
                notch_y = 0.5 * (ys_f[gi] + ys_f[gi + 1])
                break

    dp = np.full((nc, ny), -1e9, dtype=np.float32)
    back = np.zeros((nc, ny), dtype=np.int32)

    for ci, x in enumerate(cols):
        col_fg = fg[y_min_g:y_max_g + 1, x]
        fg_ys = np.where(col_fg)[0]
        if len(fg_ys) < 4:
            continue
        bot_lim = int(fg_ys[-1]) - 3
        s_col = crease_score[y_min_g:y_max_g + 1, x].copy()
        s_col[~col_fg] = -0.05
        if bot_lim > 0:
            s_col[bot_lim:] = -0.25

        if ci == 0:
            if notch_y is not None:
                yy = np.arange(y_min_g, y_max_g + 1, dtype=np.float32)
                dp[0] = s_col - 0.020 * np.abs(yy - notch_y)
            else:
                dp[0] = s_col
        else:
            prev = dp[ci - 1]
            # Anatomical mouth cleft moves monotonically level-or-downward (dy >= 0 in image Y) from snout back to jaw corner!
            for dy_step in (0, 1, 2):
                pen = 0.008 * (dy_step * dy_step)
                shifted = np.full(ny, -1e9, dtype=np.float32)
                if dy_step == 0:
                    shifted[:] = prev
                else:
                    shifted[dy_step:] = prev[:-dy_step]
                cand = shifted - pen + s_col
                better = cand > dp[ci]
                dp[ci, better] = cand[better]
                back[ci, better] = np.clip(np.arange(ny) - dy_step, 0, ny - 1)[better]

    # Trim tail where crease energy drops below threshold (find real maxilla corner, not cheek!)
    # Trace best path from end back to start, then cut where local crease signal fades out
    best_y_end = int(np.argmax(dp[nc - 1]))
    path_y = np.zeros(nc, dtype=np.float32)
    cur = best_y_end
    for ci in range(nc - 1, -1, -1):
        path_y[ci] = y_min_g + cur
        cur = int(back[ci, cur])

    # Reverse so X increases left->right
    xs_px = np.array(cols[::-1], dtype=np.float32)
    ys_px = path_y[::-1]
    ys_sm = gaussian_filter1d(ys_px, sigma=2.2, mode="nearest")

    # Sample crease strength along traced curve to verify it's a REAL painted lip line
    curve_scores = np.array([float(crease_score[int(np.clip(round(y), 0, H - 1)), int(x)]) for x, y in zip(xs_px, ys_sm)])
    mean_score = float(np.mean(curve_scores))

    # Trim weak left tail (behind real maxilla corner)
    strong = np.where(curve_scores >= max(0.035, 0.32 * float(np.percentile(curve_scores, 85))))[0]
    if len(strong) >= 8:
        i_trim = max(0, int(strong[0]) - 2)
        xs_px = xs_px[i_trim:]
        ys_sm = ys_sm[i_trim:]
        curve_scores = curve_scores[i_trim:]

    # Convert traced pixel curve directly to exact Blender 3D (x, z) polyline!
    pts_xz = [list(px_to_world(float(x), float(y))) for x, y in zip(xs_px, ys_sm)]
    pts_px = [[float(x), float(y)] for x, y in zip(xs_px, ys_sm)]
    return {
        "detected": bool(mean_score >= 0.045 and len(pts_xz) >= 10),
        "mean_crease_score": round(mean_score, 4),
        "pts_xz": [[round(p[0], 5), round(p[1], 5)] for p in pts_xz],
        "pts_px": [[round(p[0], 2), round(p[1], 2)] for p in pts_px],
    }


def trace_painted_gill_curve(
    img_path: Path,
    box_info: dict,
    eye_xz: tuple[float, float, float],
    body_z_at_gill: tuple[float, float] | None = None,
    pec_xz_box: tuple[float, float, float, float] | None = None,
    preoperc_skip_frac: float = 0.0,
    top_crop: float = 0.0,
    cfg_override: dict | None = None,
) -> dict | None:
    """Directly calls upgraded SOP v3.6 `prepare_body_first_donors.detect_operculum_multicue()`!

    Uses unsharp contrast sharpening + smooth-cheek-to-scaly-trunk texture jump + CIE Lab color edge
    + pectoral anterior root anchor + automatic opercular ear-flap wrapping + signal-driven endpoint trimming.
    """
    im = Image.open(img_path).convert("RGB")
    W, H = im.size
    rgb = np.array(im, dtype=np.float32) / 255.0
    bg = rgb[4, 4]
    fg = np.max(np.abs(rgb - bg[None, None, :]), axis=2) > (10.0 / 255.0)
    xs_fg = np.where(fg.any(axis=0))[0]
    if len(xs_fg) < 20:
        return None
    body_x0, body_x1 = int(xs_fg[0]), int(xs_fg[-1])

    cam_sz = float(box_info["cam_size"])
    cx_w = float(box_info["ctr_x"])
    cz_w = float(box_info["ctr_z"])
    span_x = cam_sz * (W / H)
    span_z = cam_sz

    def world_to_px(xw: float, zw: float) -> tuple[float, float]:
        return ((xw - cx_w) / span_x * W + 0.5 * W, -(zw - cz_w) / span_z * H + 0.5 * H)

    def px_to_world(px: float, py: float) -> tuple[float, float]:
        return ((px - 0.5 * W) / W * span_x + cx_w, -(py - 0.5 * H) / H * span_z + cz_w)

    if body_z_at_gill is not None:
        z_lo_b, z_hi_b = body_z_at_gill
        if top_crop > 0.0:
            z_hi_b = z_hi_b - top_crop * (z_hi_b - z_lo_b)
        _, py_hi = world_to_px(cx_w, z_hi_b)
        _, py_lo = world_to_px(cx_w, z_lo_b)
        y_body_top = max(0, int(round(min(py_hi, py_lo))))
        y_body_bot = min(H - 1, int(round(max(py_hi, py_lo))))
    else:
        ys_fg = np.where(fg.any(axis=1))[0]
        y_body_top, y_body_bot = int(ys_fg[0]), int(ys_fg[-1])

    pec_mask = np.zeros_like(fg, dtype=bool)
    pec_x_front = None
    if pec_xz_box is not None:
        pxa, pza = world_to_px(pec_xz_box[0], pec_xz_box[3])
        pxb, pzb = world_to_px(pec_xz_box[1], pec_xz_box[2])
        ix0, ix1 = max(0, int(round(min(pxa, pxb))) - 2), min(W - 1, int(round(max(pxa, pxb))) + 2)
        iy0, iy1 = max(0, int(round(min(pza, pzb))) - 2), min(H - 1, int(round(max(pza, pzb))) + 2)
        pec_mask[iy0:iy1 + 1, ix0:ix1 + 1] = True
        pec_x_front = float(max(pxa, pxb))

    eye_x, eye_z, eye_r = eye_xz
    epx, epy = world_to_px(eye_x, eye_z)
    er_px = abs(world_to_px(eye_x + eye_r, eye_z)[0] - epx)
    eye_d = {"cx": epx, "cy": epy, "r": er_px}

    _, pts_px_clean, gill_meta = prep.detect_operculum_multicue(
        rgb, fg, body_x0, body_x1, y_body_top, y_body_bot, eye_d, pec_mask, pec_x_front, cfg_override or {}
    )

    pts_xz = [list(px_to_world(float(p[0]), float(p[1]))) for p in pts_px_clean]
    order = np.argsort([p[1] for p in pts_xz])
    pts_xz_sorted = [[round(pts_xz[i][0], 5), round(pts_xz[i][1], 5)] for i in order]
    return {
        "detected": bool(len(pts_xz_sorted) >= 6),
        "pts_xz": pts_xz_sorted,
        "pts_px": pts_px_clean,
        "has_ear_flap": bool(gill_meta.get("has_ear_flap", False)),
        "source": str(gill_meta.get("source", "multicue_v2")),
    }


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit-dir", type=str, default=str(SCRATCH))
    ap.add_argument("--meta-name", type=str, default="f1_camera_and_jaw_meta.json")
    ap.add_argument("--overlay-name", type=str, default="qa_f1_lip_detect_overlay.png")
    ap.add_argument("species", nargs="*")
    args = ap.parse_args()

    audit_dir = Path(args.audit_dir)
    meta_p = audit_dir / args.meta_name
    meta = json.loads(meta_p.read_text())
    sp_list = args.species if args.species else list(meta.keys())

    overlay_tiles = []
    for sp in sp_list:
        info = SPECIES_DB_MAP[sp]
        obj_p = resolve_local_obj(info["slug"])
        obj_stats = None
        if obj_p is not None:
            try:
                obj_stats = prep.measure_obj_trunk_width(obj_p)
            except Exception as exc:
                print(f"WARN {sp} measure_obj_trunk_width failed: {exc}")

        fin_ratios = (obj_stats or {}).get("fin_thickness_ratios", {}) if obj_stats else {}
        if obj_stats and obj_stats.get("W_trunk_max_over_L", 0) > 0.36:
            print(f"NOTE {sp}: local .obj looks curved/non-straight (W/L={obj_stats['W_trunk_max_over_L']}), using verified red_seabream fallback")
            fin_ratios = {}

        m = meta[sp]
        bef_img = audit_dir / "before" / f"{sp}_side.png"
        lip_res = None
        if info["has_painted_lip"] and bef_img.exists():
            lip_res = trace_painted_lip_curve(
                bef_img,
                m["cam"],
                (m["eye_x"], m["eye_z"], m["eye_r"]),
                (m["jaw_x0"], m["jaw_x1"]),
            )
        gill_res = None
        if bef_img.exists():
            g_cfg = dict(info.get("gill_cfg") or {})
            if info.get("gill_ctrl_px"):
                ctrl = info["gill_ctrl_px"]
                ys_c = np.array([p[1] for p in ctrl], dtype=np.float64)
                xs_c = np.array([p[0] for p in ctrl], dtype=np.float64)
                cs = CubicSpline(ys_c, xs_c, bc_type="natural")
                y_ev = np.linspace(ys_c[0], ys_c[-1], 24)
                x_ev = cs(y_ev)
                g_cfg["gill_curve_pts"] = [[round(float(x), 2), round(float(y), 2)] for x, y in zip(x_ev, y_ev)]
            gill_res = trace_painted_gill_curve(
                bef_img,
                m["cam"],
                (m["eye_x"], m["eye_z"], m["eye_r"]),
                tuple(m["body_z_at_gill"]) if "body_z_at_gill" in m else None,
                tuple(m["pec_xz_box"]) if m.get("pec_xz_box") else None,
                float(info.get("gill_preoperc_skip_frac", 0.0)),
                float(info.get("gill_top_crop", 0.0)),
                g_cfg,
            )

        spec = {
            "species": sp,
            "local_obj": str(obj_p) if obj_p else "",
            "sail_thin_dorsal": info["sail_thin_dorsal"],
            "has_painted_lip": info["has_painted_lip"],
            "obj_W_trunk_max_over_L": (obj_stats or {}).get("W_trunk_max_over_L"),
            "fin_thickness_ratios": fin_ratios,
            "lip_curve": lip_res,
            "gill_curve": gill_res,
        }
        out_dir = OUT_BASE / f"formal_{sp}"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "refurbish_spec.json").write_text(json.dumps(spec, indent=2))
        print(
            f"AUDIT_SPEC {sp:22s} | obj_fins={sorted(fin_ratios.keys())} | "
            f"gill_n={len(gill_res['pts_xz']) if gill_res else 0} | "
            f"lip_detected={lip_res['detected'] if lip_res else False} "
            f"(score={lip_res['mean_crease_score'] if lip_res else 0:.3f}, n={len(lip_res['pts_xz']) if lip_res else 0})"
        )

        if bef_img.exists():
            im = Image.open(bef_img).convert("RGB")
            W, H = im.size
            cx0, cy0, cx1, cy1 = int(W * 0.52), int(H * 0.12), int(W * 0.99), int(H * 0.88)
            crop = im.crop((cx0, cy0, cx1, cy1)).resize((560, 420), Image.Resampling.LANCZOS)
            dr = ImageDraw.Draw(crop)
            sx = 560.0 / (cx1 - cx0)
            sy = 420.0 / (cy1 - cy0)
            if gill_res and gill_res["detected"]:
                gpts = [((p[0] - cx0) * sx, (p[1] - cy0) * sy) for p in gill_res["pts_px"]]
                if len(gpts) >= 2:
                    dr.line(gpts, fill=(0, 230, 255), width=3)
            if lip_res and lip_res["detected"]:
                pts = [((p[0] - cx0) * sx, (p[1] - cy0) * sy) for p in lip_res["pts_px"]]
                if len(pts) >= 2:
                    dr.line(pts, fill=(0, 255, 110), width=3)
            dr.rectangle([4, 4, 390, 28], fill=(15, 18, 22))
            lbl = f"{sp} | gill(cyan)={'OK' if (gill_res and gill_res['detected']) else 'NO'} | lip(green)={'OK' if (lip_res and lip_res['detected']) else 'SKIP'}"
            dr.text((10, 10), lbl, fill=(0, 255, 220))
            overlay_tiles.append(crop)

    if overlay_tiles:
        cols = 3
        rows = (len(overlay_tiles) + cols - 1) // cols
        sheet = Image.new("RGB", (560 * cols, 420 * rows), (20, 22, 26))
        for i, t in enumerate(overlay_tiles):
            sheet.paste(t, ((i % cols) * 560, (i // cols) * 420))
        out_ov = audit_dir / args.overlay_name
        sheet.save(out_ov)
        print("WROTE_LIP_OVERLAY", out_ov)


if __name__ == "__main__":
    main()
