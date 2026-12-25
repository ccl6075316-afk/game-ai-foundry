#!/usr/bin/env python3
"""
Lossless GLB Embedded Texture Sync:
Updates the default embedded wood/slat/stone/metal images inside the 19 facility GLBs
from the old rustic swirling oak to the new hall-matched `gallery_ash` PBR skin pack
WITHOUT touching a single vertex, normal, tangent, UV, or triangle!
Also regenerates `counter_front_{cafe,souvenir,burger}.png` to match `gallery_ash`.
"""
from __future__ import annotations

import io
import json
import struct
from pathlib import Path
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[3]
PROPS_DIR = REPO_ROOT / "projects/fishing-2d/game/assets/hall-pbr-v1/props"
SKINS_DIR = REPO_ROOT / "projects/fishing-2d/game/assets/hall-pbr-v1/facility_skins"
TEX_DIR = REPO_ROOT / "projects/fishing-2d/game/assets/hall-pbr-v1/textures"

FACILITY_GLBS = [
    "prop_service_counter_base.glb",
    "prop_counter_top_cafe.glb",
    "prop_counter_top_souvenir.glb",
    "prop_counter_top_burger.glb",
    "prop_vending_drink.glb",
    "prop_vending_snack.glb",
    "prop_dining_table_round.glb",
    "prop_dining_table_square.glb",
    "prop_dining_stool_round.glb",
    "prop_dining_chair.glb",
    "prop_restroom_stall.glb",
    "prop_restroom_half_stall.glb",
    "prop_restroom_sink.glb",
    "prop_trash_bin.glb",
    "prop_plushie_shelf.glb",
    "prop_merch_rack.glb",
    "prop_donation_box.glb",
    "prop_info_kiosk.glb",
    "prop_deluxe_bench.glb",
]


def _encode_img(path: Path, is_albedo: bool) -> tuple[bytes, str]:
    im = Image.open(path).convert("RGB")
    buf = io.BytesIO()
    if is_albedo:
        im.save(buf, format="JPEG", quality=86, optimize=True)
        return buf.getvalue(), "image/jpeg"
    else:
        im.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), "image/png"


def _rebuild_counter_fronts() -> None:
    """Update standalone counter_front_{cafe,souvenir,burger}.png to match gallery_ash default."""
    base_tile = Image.open(SKINS_DIR / "gallery_ash/primary_albedo.png").convert("RGBA")
    # Tile 2x1 to 1024x512
    panel = Image.new("RGBA", (1024, 512))
    panel.paste(base_tile, (0, 0))
    panel.paste(base_tile, (512, 0))
    for kind in ("cafe", "souvenir", "burger"):
        badge = Image.open(SKINS_DIR / f"badges/badge_{kind}.png").convert("RGBA")
        out = panel.copy()
        out.alpha_composite(badge)
        out.convert("RGB").save(TEX_DIR / f"counter_front_{kind}.png", optimize=True)


def _patch_glb(glb_path: Path, replacements: dict[str, tuple[bytes, str]]) -> int:
    raw = glb_path.read_bytes()
    magic, ver, total_len = struct.unpack("<4sII", raw[:12])
    assert magic == b"glTF" and ver == 2
    jlen, jtype = struct.unpack("<I4s", raw[12:20])
    assert jtype == b"JSON"
    gltf = json.loads(raw[20:20 + jlen].decode("utf-8"))
    b_off = 20 + jlen
    blen, btype = struct.unpack("<I4s", raw[b_off:b_off + 8])
    assert btype == b"BIN\x00"
    bin_orig = raw[b_off + 8:b_off + 8 + blen]

    # Map image index -> replacement bytes if its name matches a legacy default texture
    img_replace: dict[int, tuple[bytes, str]] = {}
    for idx, img in enumerate(gltf.get("images", [])):
        name = img.get("name", "")
        if name in replacements:
            img_replace[idx] = replacements[name]
    if not img_replace:
        return 0

    # Rebuild BIN buffer cleanly: keep all non-replaced bufferViews intact, swap replaced image bufferViews
    bv_to_img: dict[int, int] = {}
    for idx in img_replace:
        bv_idx = gltf["images"][idx].get("bufferView")
        if bv_idx is not None:
            bv_to_img[bv_idx] = idx

    new_bin = bytearray()
    for bv_idx, bv in enumerate(gltf.get("bufferViews", [])):
        # 4-byte align every bufferView
        while len(new_bin) % 4 != 0:
            new_bin.append(0)
        new_off = len(new_bin)
        if bv_idx in bv_to_img:
            img_idx = bv_to_img[bv_idx]
            data, mime = img_replace[img_idx]
            new_bin.extend(data)
            bv["byteOffset"] = new_off
            bv["byteLength"] = len(data)
            gltf["images"][img_idx]["mimeType"] = mime
        else:
            old_off = bv.get("byteOffset", 0)
            old_len = bv["byteLength"]
            new_bin.extend(bin_orig[old_off:old_off + old_len])
            bv["byteOffset"] = new_off

    while len(new_bin) % 4 != 0:
        new_bin.append(0)
    gltf["buffers"][0]["byteLength"] = len(new_bin)

    jbytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(jbytes) % 4 != 0:
        jbytes += b" "

    out_len = 12 + 8 + len(jbytes) + 8 + len(new_bin)
    out = bytearray()
    out.extend(struct.pack("<4sII", b"glTF", 2, out_len))
    out.extend(struct.pack("<I4s", len(jbytes), b"JSON"))
    out.extend(jbytes)
    out.extend(struct.pack("<I4s", len(new_bin), b"BIN\x00"))
    out.extend(new_bin)
    glb_path.write_bytes(bytes(out))
    return len(img_replace)


def main() -> None:
    _rebuild_counter_fronts()
    ga = SKINS_DIR / "gallery_ash"
    replacements = {
        "seamless_oak_albedo_cal": _encode_img(ga / "primary_albedo.png", True),
        "seamless_oak_normal": _encode_img(ga / "primary_normal.png", False),
        "seamless_oak_orm": _encode_img(ga / "primary_orm.png", False),
        "sink_oak_slats_cal": _encode_img(ga / "slat_albedo.png", True),
        "sink_oak_slats_normal": _encode_img(ga / "slat_normal.png", False),
        "stylized_terrazzo_albedo_cal": _encode_img(ga / "stone_albedo.png", True),
        "stylized_terrazzo_normal": _encode_img(ga / "stone_normal.png", False),
        "stylized_terrazzo_orm": _encode_img(ga / "stone_orm.png", False),
        "stylized_metal_albedo_cal": _encode_img(ga / "frame_albedo.png", True),
        "stylized_metal_normal": _encode_img(ga / "frame_normal.png", False),
        "stylized_metal_orm": _encode_img(ga / "frame_orm.png", False),
        "counter_front_cafe": _encode_img(TEX_DIR / "counter_front_cafe.png", True),
    }
    total_patched = 0
    for fn in FACILITY_GLBS:
        p = PROPS_DIR / fn
        if not p.exists():
            continue
        n = _patch_glb(p, replacements)
        total_patched += n
        print(f"  {fn:34s}: patched {n} default textures ({p.stat().st_size / 1024:.0f} KB)")
    total_mb = sum((PROPS_DIR / fn).stat().st_size for fn in FACILITY_GLBS if (PROPS_DIR / fn).exists()) / (1024 * 1024)
    print(f"[OK] Synced {total_patched} embedded default textures across 19 GLBs (total={total_mb:.2f} MB, ZERO mesh changes)")


if __name__ == "__main__":
    main()
