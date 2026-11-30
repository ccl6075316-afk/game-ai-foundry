"""Build and validate a crisp pixel-art RootedCurrent aquatic plant (.blend + .glb).

Pipeline:
1. Extract isolated leaf plates from a detached-leaves sheet using border flood-fill
   matting + binary alpha (0/255) + EDT interior RGB bleed (zero white halo).
2. Sample crisp opaque donor swatches (petiole, crown, root) from the 6-view turnaround
   sheet and pack everything at native pixel density into one RGBA nearest-neighbor atlas.
3. Run Blender (`blender_rooted_plant.py`) to build closed manifold 3D shells for the
   root crown, fibrous roots, curved petioles, and arched broadleaf plates, saving both
   an editable packed `.blend` master and `.glb` (plus `-gray.glb`).
4. Post-process GLB (deindex, float32 COLOR_0, NEAREST sampler 9728, MASK 0.5) and run
   repository validators (`validate_art_models.inspect`, `optimize_scenery.metrics`,
   `validate_scenery_budget.validate_rooted_current`, and `geometry-budgets.json`).
"""
import argparse
import hashlib
import io
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parents[2]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from optimize_scenery import metrics  # noqa: E402
from rig_plant_current import array, read_glb  # noqa: E402
from validate_art_models import inspect  # noqa: E402
from validate_scenery_budget import validate_rooted_current  # noqa: E402


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_blender(explicit: Path | None) -> Path:
    if explicit:
        return explicit
    candidates = [
        Path.home() / ".gamefactory/toolchain/blender5/Blender.app/Contents/MacOS/Blender",
        Path.home() / ".gamefactory/toolchain/blender/Blender.app/Contents/MacOS/Blender",
        Path("/Applications/Blender.app/Contents/MacOS/Blender"),
    ]
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError("Blender executable not found; pass --blender <path>")


def border_flood_foreground(rgb: np.ndarray, white_thresh: int = 236, sat_thresh: int = 18) -> np.ndarray:
    """True for foreground plant pixels; only background connected to image border is cleared."""
    hi = rgb.max(axis=2)
    lo = rgb.min(axis=2)
    bg_like = (hi >= white_thresh) & ((hi - lo) <= sat_thresh)
    seed = np.zeros_like(bg_like, dtype=bool)
    seed[0, :] = bg_like[0, :]
    seed[-1, :] = bg_like[-1, :]
    seed[:, 0] = bg_like[:, 0]
    seed[:, -1] = bg_like[:, -1]
    bg = ndi.binary_propagation(seed, mask=bg_like)
    fg = ~bg
    # Remove 1-pixel fringe of bright anti-aliased edge pixels touching background
    near_bg = ndi.binary_dilation(bg, iterations=1)
    bright_fringe = near_bg & (hi >= 218) & ((hi - lo) <= 32)
    fg = fg & (~bright_fringe)
    fg = ndi.binary_fill_holes(fg)
    return fg


def extract_leaves(leaves_path: Path, expected_count: int | None = None, margin: int = 4):
    """Extract sorted left-to-right RGBA leaf plates with binary alpha and EDT edge bleed."""
    img = Image.open(leaves_path).convert("RGB")
    rgb = np.asarray(img)
    fg = border_flood_foreground(rgb)
    labeled, n = ndi.label(fg)
    boxes = []
    slices = ndi.find_objects(labeled)
    min_area = max(500, int(rgb.shape[0] * rgb.shape[1] * 0.005))
    for label_id, sl in enumerate(slices, start=1):
        if sl is None:
            continue
        sub_mask = labeled[sl] == label_id
        area = int(sub_mask.sum())
        if area < min_area:
            continue
        y0, y1 = sl[0].start, sl[0].stop
        x0, x1 = sl[1].start, sl[1].stop
        boxes.append((x0, y0, x1, y1, label_id, area))
    boxes.sort(key=lambda b: b[0])
    if expected_count and len(boxes) != expected_count:
        raise ValueError(f"Expected {expected_count} leaves in {leaves_path}, found {len(boxes)}")
    plates = []
    for x0, y0, x1, y1, label_id, _ in boxes:
        h, w = y1 - y0, x1 - x0
        sub_rgb = rgb[y0:y1, x0:x1].copy()
        sub_mask = labeled[y0:y1, x0:x1] == label_id
        # Pad with transparent margin so UV edges [0,1] never clip dark pixel outline
        out_h, out_w = h + margin * 2, w + margin * 2
        padded_rgb = np.zeros((out_h, out_w, 3), dtype=np.uint8)
        padded_mask = np.zeros((out_h, out_w), dtype=bool)
        padded_rgb[margin : margin + h, margin : margin + w] = sub_rgb
        padded_mask[margin : margin + h, margin : margin + w] = sub_mask
        # EDT interior bleed fills transparent pixels with nearest leaf-edge pigment
        inds = ndi.distance_transform_edt(~padded_mask, return_distances=False, return_indices=True)
        padded_rgb[~padded_mask] = padded_rgb[inds[0], inds[1]][~padded_mask]
        rgba = np.dstack([padded_rgb, (padded_mask.astype(np.uint8) * 255)])
        plates.append(Image.fromarray(rgba, mode="RGBA"))
    return plates


def sample_swatch(six_views_img: Image.Image, box_norm: list[float], size: int = 128) -> Image.Image:
    """Crop a donor region from six_views (normalized [x0,y0,x1,y1]) and fill white/gray backing via EDT."""
    w, h = six_views_img.size
    x0 = int(round(box_norm[0] * w))
    y0 = int(round(box_norm[1] * h))
    x1 = int(round(box_norm[2] * w))
    y1 = int(round(box_norm[3] * h))
    crop = six_views_img.crop((x0, y0, x1, y1)).convert("RGB")
    rgb = np.asarray(crop).copy()
    hi = rgb.max(axis=2)
    lo = rgb.min(axis=2)
    # Exclude white/light-gray backing AND 1px anti-aliased fringe around stems/roots
    bg = (hi >= 192) & ((hi - lo) <= 32)
    bg = ndi.binary_dilation(bg, iterations=1)
    trusted = ~bg
    if trusted.sum() < 24:
        trusted = ~((hi >= 210) & ((hi - lo) <= 24))
    if trusted.sum() < 16:
        raise ValueError(f"Donor swatch box {box_norm} has too few non-white pixels ({int(trusted.sum())})")
    inds = ndi.distance_transform_edt(~trusted, return_distances=False, return_indices=True)
    rgb[~trusted] = rgb[inds[0], inds[1]][~trusted]
    tile = Image.fromarray(rgb, mode="RGB").resize((size, size), Image.Resampling.NEAREST).convert("RGBA")
    return tile


def pack_atlas(plates: list[Image.Image], swatches: dict[str, Image.Image], atlas_path: Path, pad: int = 8):
    """Pack native-resolution leaf plates on top row + opaque donor swatches on bottom row."""
    max_leaf_h = max(p.height for p in plates)
    total_leaf_w = sum(p.width for p in plates) + pad * (len(plates) + 1)
    swatch_h = max(im.height for im in swatches.values())
    total_swatch_w = sum(im.width for im in swatches.values()) + pad * (len(swatches) + 1)
    atlas_w = max(total_leaf_w, total_swatch_w)
    atlas_h = max_leaf_h + swatch_h + pad * 3

    # Round up to multiple of 16 for clean GPU alignment without resampling source pixels
    atlas_w = ((atlas_w + 15) // 16) * 16
    atlas_h = ((atlas_h + 15) // 16) * 16

    canvas = Image.new("RGBA", (atlas_w, atlas_h), (0, 0, 0, 0))
    rects = {}
    aspects = []

    cursor_x = pad
    for idx, plate in enumerate(plates):
        y = pad
        canvas.paste(plate, (cursor_x, y))
        rects[f"leaf_{idx}"] = [
            cursor_x / atlas_w,
            y / atlas_h,
            (cursor_x + plate.width) / atlas_w,
            (y + plate.height) / atlas_h,
        ]
        aspects.append(plate.width / max(1, plate.height))
        cursor_x += plate.width + pad

    cursor_x = pad
    swatch_y = max_leaf_h + pad * 2
    for key, tile in swatches.items():
        canvas.paste(tile, (cursor_x, swatch_y))
        # Inset swatch UV by 2px so nearest sampling never hits adjacent transparent border
        rects[key] = [
            (cursor_x + 2) / atlas_w,
            (swatch_y + 2) / atlas_h,
            (cursor_x + tile.width - 2) / atlas_w,
            (swatch_y + tile.height - 2) / atlas_h,
        ]
        cursor_x += tile.width + pad

    atlas_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(atlas_path, optimize=True)
    return rects, aspects, (atlas_w, atlas_h)


def postprocess_glb(raw_path: Path, final_path: Path, alpha_mode: str = "MASK", alpha_cutoff: float = 0.5):
    """Deindex triangles, convert COLOR_0 to float32, enforce NEAREST (9728) & MASK 0.5."""
    doc, binary = read_glb(raw_path)
    out = bytearray()
    views = []
    accessors = []

    def push(data: bytes, target: int | None = None) -> int:
        while len(out) % 4:
            out.append(0)
        offset = len(out)
        out.extend(data)
        view = {"buffer": 0, "byteOffset": offset, "byteLength": len(data)}
        if target is not None:
            view["target"] = target
        views.append(view)
        return len(views) - 1

    def push_array(arr: np.ndarray, kind: str, bounds: bool = False) -> int:
        arr = np.ascontiguousarray(arr, dtype="<f4")
        bv = push(arr.tobytes(), 34962)
        acc = {
            "bufferView": bv,
            "componentType": 5126,
            "count": len(arr),
            "type": kind,
        }
        if bounds:
            acc["min"] = arr.min(axis=0).astype(float).tolist()
            acc["max"] = arr.max(axis=0).astype(float).tolist()
        accessors.append(acc)
        return len(accessors) - 1

    for mesh in doc.get("meshes", []):
        for prim in mesh.get("primitives", []):
            indices = array(doc, binary, prim.pop("indices")).ravel() if "indices" in prim else None
            new_attrs = {}
            for name, acc_idx in prim["attributes"].items():
                data = array(doc, binary, acc_idx)
                acc_meta = doc["accessors"][acc_idx]
                if indices is not None:
                    data = data[indices]
                if name == "COLOR_0":
                    if acc_meta["componentType"] == 5123:
                        data = data.astype(np.float32) / 65535.0
                    elif acc_meta["componentType"] == 5121:
                        data = data.astype(np.float32) / 255.0
                    else:
                        data = data.astype(np.float32)
                    if data.shape[1] == 3:
                        data = np.hstack([data, np.ones((len(data), 1), dtype=np.float32)])
                    kind = "VEC4"
                else:
                    data = data.astype(np.float32)
                    kind = acc_meta["type"]
                new_attrs[name] = push_array(data, kind, bounds=(name == "POSITION"))
            prim["attributes"] = new_attrs

    for image in doc.get("images", []):
        old_view = doc["bufferViews"][image["bufferView"]]
        off = old_view.get("byteOffset", 0)
        payload = binary[off : off + old_view["byteLength"]]
        image["bufferView"] = push(payload)

    for sampler in doc.get("samplers", []):
        sampler["magFilter"] = 9728
        sampler["minFilter"] = 9728
        sampler["wrapS"] = 33071
        sampler["wrapT"] = 33071

    for mat in doc.get("materials", []):
        mat["doubleSided"] = False
        mat["alphaMode"] = alpha_mode
        if alpha_mode == "MASK":
            mat["alphaCutoff"] = alpha_cutoff
        pbr = mat.setdefault("pbrMetallicRoughness", {})
        pbr["metallicFactor"] = 0.0
        pbr["roughnessFactor"] = 1.0

    doc["bufferViews"] = views
    doc["accessors"] = accessors
    doc["buffers"] = [{"byteLength": len(out)}]

    head = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    while len(head) % 4:
        head += b" "
    while len(out) % 4:
        out.append(0)
    total_len = 12 + 8 + len(head) + 8 + len(out)
    final_path.write_bytes(
        struct.pack("<III", 0x46546C67, 2, total_len)
        + struct.pack("<II", len(head), 0x4E4F534A)
        + head
        + struct.pack("<II", len(out), 0x004E4942)
        + bytes(out)
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--layout", type=Path, required=True, help="Plant layout JSON")
    p.add_argument("--six-views", type=Path, required=True, help="6-view turnaround PNG")
    p.add_argument("--leaves", type=Path, required=True, help="Detached leaves PNG")
    p.add_argument("--output-dir", type=Path, required=True, help="Output build directory")
    p.add_argument("--blender", type=Path, default=None, help="Path to Blender executable")
    args = p.parse_args()

    blender = find_blender(args.blender)
    layout = json.loads(args.layout.read_text(encoding="utf-8"))
    asset_id = layout["id"]
    out_dir = args.output_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extract native-resolution leaf plates & donor swatches, pack RGBA atlas
    expected_leaves = layout.get("expected_leaf_plates")
    plates = extract_leaves(args.leaves, expected_count=expected_leaves)
    six_img = Image.open(args.six_views).convert("RGB")
    swatch_boxes = layout["swatch_boxes_norm"]
    swatches = {k: sample_swatch(six_img, box, size=128) for k, box in swatch_boxes.items()}

    atlas_path = out_dir / f"{asset_id}-atlas.png"
    rects, aspects, atlas_size = pack_atlas(plates, swatches, atlas_path)

    prepared = dict(layout)
    prepared["atlas_rects"] = rects
    prepared["leaf_aspects"] = aspects
    spec_path = out_dir / f"{asset_id}-prepared.json"
    spec_path.write_text(json.dumps(prepared, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 2. Build textured .blend + .glb and -gray.glb via Blender
    blender_script = SCRIPTS_DIR / "blender_rooted_plant.py"
    raw_glb = out_dir / f"{asset_id}.raw.glb"
    final_glb = out_dir / f"{asset_id}.glb"
    blend_path = out_dir / f"{asset_id}.blend"
    raw_gray = out_dir / f"{asset_id}-gray.raw.glb"
    final_gray = out_dir / f"{asset_id}-gray.glb"

    for is_gray, target_raw in ((False, raw_glb), (True, raw_gray)):
        cmd = [
            str(blender),
            "-b",
            "-t",
            "2",
            "--python-exit-code",
            "19",
            "--python",
            str(blender_script),
            "--",
            "--spec",
            str(spec_path),
            "--atlas",
            str(atlas_path),
            "--output",
            str(target_raw),
        ]
        if is_gray:
            cmd.append("--gray")
        else:
            cmd.extend(["--blend", str(blend_path)])
        log_path = out_dir / ("blender-gray.log" if is_gray else "blender.log")
        with log_path.open("w", encoding="utf-8") as logf:
            subprocess.run(cmd, stdout=logf, stderr=subprocess.STDOUT, check=True)

    # 3. Post-process GLBs
    postprocess_glb(raw_glb, final_glb, alpha_mode="MASK", alpha_cutoff=0.5)
    postprocess_glb(raw_gray, final_gray, alpha_mode="MASK", alpha_cutoff=0.5)
    build_meta = json.loads(raw_glb.with_suffix(".build.json").read_text(encoding="utf-8"))
    raw_glb.unlink()
    raw_glb.with_suffix(".build.json").unlink()
    raw_gray.unlink()
    raw_gray.with_suffix(".build.json").unlink()

    # 4. Run repository validators
    policy = json.loads((ROOT / "resources/aquascape/geometry-budgets.json").read_text(encoding="utf-8"))
    budget = policy["types"][layout["budget_type"]]
    geo_check = inspect(final_glb, allow_alpha_mask=True)
    m = metrics(final_glb)
    doc, binary = read_glb(final_glb)
    current_data, current_failures = validate_rooted_current(doc, binary, build_meta["rooted_current"])

    failures = list(geo_check["failures"]) + list(current_failures)
    if m["triangles"] > budget["hard_limit"]:
        failures.append(f"triangles {m['triangles']} exceeds hard_limit {budget['hard_limit']}")
    if geo_check["nonmanifold_edges"] != 0:
        failures.append(f"nonmanifold_edges={geo_check['nonmanifold_edges']}")

    pos_arr = array(doc, binary, doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"])
    size_m = [round(float(x), 4) for x in (pos_arr.max(axis=0) - pos_arr.min(axis=0))]

    validation = {
        "schema_version": 1,
        "command": "aquascape.build-rooted-plant",
        "ok": not failures,
        "id": asset_id,
        "name_zh": layout["name_zh"],
        "scientific_name": layout["scientific_name"],
        "budget_type": layout["budget_type"],
        "budget": budget,
        "triangles": m["triangles"],
        "bytes": m["bytes"],
        "size_m": size_m,
        "nominal_xyz_m": layout["nominal_xyz_m"],
        "open_edges": geo_check["open_edges"],
        "nonmanifold_edges": geo_check["nonmanifold_edges"],
        "atlas_size": list(atlas_size),
        "leaf_plates_extracted": len(plates),
        "rooted_current": build_meta["rooted_current"],
        "rooted_current_validation": current_data,
        "files": {
            "glb": str(final_glb),
            "gray_glb": str(final_gray),
            "blend": str(blend_path),
            "atlas": str(atlas_path),
            "six_views_sha256": sha256_file(args.six_views),
            "leaves_sha256": sha256_file(args.leaves),
            "glb_sha256": sha256_file(final_glb),
            "blend_sha256": sha256_file(blend_path),
        },
        "failures": failures,
    }
    val_path = out_dir / "asset.validation.json"
    val_path.write_text(json.dumps(validation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    catalog_entry = {
        "id": asset_id,
        "name_zh": layout["name_zh"],
        "scientific_name": layout["scientific_name"],
        "category": "plant",
        "environment": layout.get("environment", "freshwater"),
        "budget_type": layout["budget_type"],
        "material_mode": "mask",
        "nominal_xyz_m": layout["nominal_xyz_m"],
        "triangles": m["triangles"],
        "placement_anchor": "bottom",
        "rooted_current": build_meta["rooted_current"],
    }
    (out_dir / "catalog-entry.json").write_text(
        json.dumps(catalog_entry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps({"ok": validation["ok"], "id": asset_id, "triangles": m["triangles"], "budget": budget, "open_edges": geo_check["open_edges"], "nonmanifold_edges": geo_check["nonmanifold_edges"], "rooted_current": current_data, "failures": failures}, ensure_ascii=False))
    return 0 if validation["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
