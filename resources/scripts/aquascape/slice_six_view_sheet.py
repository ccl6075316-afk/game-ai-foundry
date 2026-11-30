"""Slice a 3x2 orthographic six-view concept sheet into cropped views, 1-bit outlines, and material-source.handoff.json.

Expected 3x2 sheet order (matching arch-six-material/six-material-views.jpg):
  Row 0: front, right, rear
  Row 1: left,  top,   bottom

Always visually audit the six views BEFORE running build_reef_relief_set.py;
use --flip-left / --flip-right if an AI-generated end view faces the wrong Z direction.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sheet", type=Path, help="Path to 3x2 six-view PNG on solid white background.")
    parser.add_argument("output_dir", type=Path, help="Output directory (e.g. <source_root>/<asset_id>).")
    parser.add_argument("--id", required=True, help="Snake_case asset ID.")
    parser.add_argument("--name-zh", required=True, help="Chinese display name.")
    parser.add_argument("--budget", default="rock", choices=["rock", "large_rock", "wood", "decor"], help="geometry-budgets.json category.")
    parser.add_argument("--size-xyz", nargs=3, type=float, required=True, metavar=("W", "H", "D"), help="Nominal size XYZ in meters.")
    parser.add_argument("--white-threshold", type=int, default=245, help="RGB threshold below which a pixel counts as foreground.")
    parser.add_argument("--flip-left", action="store_true", help="Flip LEFT view horizontally to align +Z/-Z with RIGHT view.")
    parser.add_argument("--flip-right", action="store_true", help="Flip RIGHT view horizontally to align +Z/-Z with LEFT view.")
    parser.add_argument("--review", default="Pending operator six-view structural audit.", help="Operator review note stored in handoff.")
    args = parser.parse_args()

    sheet = args.sheet.resolve()
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    arr = np.asarray(Image.open(sheet).convert("RGB"))
    fg = (arr < args.white_threshold).any(axis=2)
    fg = ndi.binary_fill_holes(fg)
    fg = ndi.binary_opening(fg, iterations=1)
    labels, n = ndi.label(fg)
    sizes = sorted([(int((labels == i).sum()), i) for i in range(1, n + 1)], reverse=True)
    if len(sizes) < 6:
        raise RuntimeError(f"Expected 6 separated view components, found {len(sizes)} in {sheet}")

    boxes = []
    for _, idx in sizes[:6]:
        ys, xs = np.where(labels == idx)
        boxes.append((float(ys.mean()), float(xs.mean()), int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1, idx))
    boxes.sort(key=lambda b: b[0])
    row0 = sorted(boxes[:3], key=lambda b: b[1])
    row1 = sorted(boxes[3:], key=lambda b: b[1])
    ordered = [
        ("front", row0[0], False),
        ("right", row0[1], args.flip_right),
        ("rear", row0[2], False),
        ("left", row1[0], args.flip_left),
        ("top", row1[1], False),
        ("bottom", row1[2], False),
    ]

    raw_sha = sha256_file(sheet)
    views = {}
    audit = {}
    for name, (_, _, x0, y0, x1, y1, idx), flip_x in ordered:
        rgb = arr[y0:y1, x0:x1].copy()
        mask = labels[y0:y1, x0:x1] == idx
        rgb[~mask] = 255
        if flip_x:
            rgb = rgb[:, ::-1]
            mask = mask[:, ::-1]
        p_png = out_dir / f"{name}.png"
        p_out = out_dir / f"{name}-outline.png"
        Image.fromarray(rgb).save(p_png)
        Image.fromarray((mask.astype(np.uint8) * 255)).convert("1").save(p_out)
        w_px, h_px = int(rgb.shape[1]), int(rgb.shape[0])
        views[name] = {
            "path": f"{name}.png",
            "source_png_sha256": sha256_file(p_png),
            "outline_sha256": sha256_file(p_out),
            "input": str(sheet),
            "input_sha256": raw_sha,
            "pixel_size": [w_px, h_px],
            "flipped_x": flip_x,
        }
        audit[name] = {"px": [w_px, h_px], "aspect": round(w_px / max(h_px, 1), 3)}

    handoff = {
        "id": args.id,
        "name_zh": args.name_zh,
        "geometry_budget": args.budget,
        "nominal_xyz_m": list(args.size_xyz),
        "views": views,
        "review": args.review,
        "user_acceptance": "pending",
    }
    handoff_path = out_dir / "material-source.handoff.json"
    handoff_path.write_text(json.dumps(handoff, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"ok": True, "handoff": str(handoff_path), "audit": audit}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
