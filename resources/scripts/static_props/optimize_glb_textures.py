#!/usr/bin/env python3
"""
Lossless-look GLB 2.0 Embedded Texture Optimizer for Game AI Foundry Static Props.
Preserves 100% of mesh geometry, node hierarchy (e.g. StallBody/StallDoor), and material names
while shrinking embedded PBR textures cleanly:
  - Normal & ORM maps: resized to max 512px, lossless PNG (optimize=True) -> zero compression artifacts
  - Repeating material albedos (oak/metal/terrazzo/slat): resized to max 512px, JPEG Q=90 (4:4:4 subsampling=0)
  - Hero graphics / signs / screens / labels: kept up to 1024px, JPEG Q=92 (4:4:4) if opaque else optimized PNG
  - Deduplicates identical image payloads within each GLB.
"""
import io
import json
import os
import struct
import sys
from pathlib import Path
from PIL import Image

GLB_MAGIC = 0x46546C67
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942

REPEATING_KEYWORDS = (
    "oak", "wood", "metal", "terrazzo", "stone", "slat", "ceramic", "cushion", "plush",
)


def classify_image(name: str, is_normal_or_orm: bool):
    low = (name or "").lower()
    if is_normal_or_orm or "normal" in low or "_orm" in low or "rough" in low or "metallic" in low:
        return "data", 512
    if any(k in low for k in REPEATING_KEYWORDS) and not any(
        hero in low for hero in ("front", "panel", "screen", "plaque", "sign", "door", "menu", "ctrl", "emblem", "icon")
    ):
        return "repeat_albedo", 512
    return "hero_albedo", 1024


def find_data_image_indices(gltf: dict) -> set[int]:
    """Identify image indices referenced as normalTexture or metallicRoughnessTexture or occlusionTexture."""
    tex_to_img = {}
    for ti, tex in enumerate(gltf.get("textures", [])):
        if "source" in tex:
            tex_to_img[ti] = tex["source"]
    data_imgs = set()
    for mat in gltf.get("materials", []):
        for key in ("normalTexture", "occlusionTexture"):
            if key in mat and "index" in mat[key]:
                idx = mat[key]["index"]
                if idx in tex_to_img:
                    data_imgs.add(tex_to_img[idx])
        pbr = mat.get("pbrMetallicRoughness", {})
        if "metallicRoughnessTexture" in pbr and "index" in pbr["metallicRoughnessTexture"]:
            idx = pbr["metallicRoughnessTexture"]["index"]
            if idx in tex_to_img:
                data_imgs.add(tex_to_img[idx])
    return data_imgs


def has_meaningful_alpha(im: Image.Image) -> bool:
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        alpha = im.convert("RGBA").getchannel("A")
        lo, _ = alpha.getextrema()
        return lo < 250
    return False


def compress_image_bytes(raw: bytes, name: str, is_data: bool) -> tuple[bytes, str]:
    im = Image.open(io.BytesIO(raw))
    kind, max_dim = classify_image(name, is_data)
    w, h = im.size
    if max(w, h) > max_dim:
        scale = max_dim / float(max(w, h))
        nw, nh = max(4, int(round(w * scale))), max(4, int(round(h * scale)))
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)

    out = io.BytesIO()
    if kind == "data":
        # Lossless RGB PNG for normal & ORM maps (never JPEG!)
        if im.mode != "RGB":
            im = im.convert("RGB")
        im.save(out, format="PNG", optimize=True, compress_level=9)
        return out.getvalue(), "image/png"

    if has_meaningful_alpha(im):
        if im.mode != "RGBA":
            im = im.convert("RGBA")
        im.save(out, format="PNG", optimize=True, compress_level=9)
        return out.getvalue(), "image/png"

    if im.mode != "RGB":
        im = im.convert("RGB")
    q = 90 if kind == "repeat_albedo" else 92
    im.save(out, format="JPEG", quality=q, optimize=True, subsampling=0)
    return out.getvalue(), "image/jpeg"


def optimize_glb(path: Path) -> tuple[int, int, int]:
    data = path.read_bytes()
    old_sz = len(data)
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    assert magic == GLB_MAGIC and version == GLB_VERSION, f"Not a GLB2 file: {path}"

    pos = 12
    json_bytes = None
    bin_bytes = b""
    while pos < total_len:
        clen, ctype = struct.unpack_from("<II", data, pos)
        chunk = data[pos + 8: pos + 8 + clen]
        if ctype == CHUNK_JSON:
            json_bytes = chunk
        elif ctype == CHUNK_BIN:
            bin_bytes = chunk
        pos += 8 + clen

    gltf = json.loads(json_bytes.decode("utf-8"))
    images = gltf.get("images", [])
    if not images:
        return old_sz, old_sz, 0

    bvs = gltf.get("bufferViews", [])
    data_img_idxs = find_data_image_indices(gltf)
    img_bv_indices = {img["bufferView"] for img in images if "bufferView" in img}

    # Rebuild BIN buffer: keep all non-image bufferViews intact first, then append compressed deduplicated images!
    new_bin = bytearray()
    bv_map = {}  # old_bv_idx -> new_bv_idx
    new_bvs = []

    for old_i, bv in enumerate(bvs):
        if old_i in img_bv_indices:
            continue
        off = bv.get("byteOffset", 0)
        length = bv["byteLength"]
        # Align to 4 bytes
        while len(new_bin) % 4 != 0:
            new_bin.append(0)
        new_off = len(new_bin)
        new_bin.extend(bin_bytes[off: off + length])
        nbv = dict(bv)
        nbv["byteOffset"] = new_off
        nbv["byteLength"] = length
        bv_map[old_i] = len(new_bvs)
        new_bvs.append(nbv)

    # Remap accessor & sparse bufferView indices
    for acc in gltf.get("accessors", []):
        if "bufferView" in acc:
            acc["bufferView"] = bv_map[acc["bufferView"]]
        if "sparse" in acc:
            sp = acc["sparse"]
            if "indices" in sp and "bufferView" in sp["indices"]:
                sp["indices"]["bufferView"] = bv_map[sp["indices"]["bufferView"]]
            if "values" in sp and "bufferView" in sp["values"]:
                sp["values"]["bufferView"] = bv_map[sp["values"]["bufferView"]]

    # Compress & deduplicate image payloads
    payload_to_bv = {}
    for img_i, img in enumerate(images):
        if "bufferView" not in img:
            continue
        old_bv = bvs[img["bufferView"]]
        off = old_bv.get("byteOffset", 0)
        length = old_bv["byteLength"]
        raw = bin_bytes[off: off + length]
        comp_bytes, mime = compress_image_bytes(raw, img.get("name", ""), img_i in data_img_idxs)
        key = (mime, comp_bytes)
        if key in payload_to_bv:
            img["bufferView"] = payload_to_bv[key]
        else:
            while len(new_bin) % 4 != 0:
                new_bin.append(0)
            new_off = len(new_bin)
            new_bin.extend(comp_bytes)
            new_bv_idx = len(new_bvs)
            new_bvs.append({
                "buffer": 0,
                "byteOffset": new_off,
                "byteLength": len(comp_bytes),
            })
            payload_to_bv[key] = new_bv_idx
            img["bufferView"] = new_bv_idx
        img["mimeType"] = mime

    while len(new_bin) % 4 != 0:
        new_bin.append(0)

    gltf["bufferViews"] = new_bvs
    gltf["buffers"][0]["byteLength"] = len(new_bin)

    new_json = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    while len(new_json) % 4 != 0:
        new_json += b" "

    total_new = 12 + 8 + len(new_json) + 8 + len(new_bin)
    out = bytearray()
    out.extend(struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_new))
    out.extend(struct.pack("<II", len(new_json), CHUNK_JSON))
    out.extend(new_json)
    out.extend(struct.pack("<II", len(new_bin), CHUNK_BIN))
    out.extend(new_bin)

    path.write_bytes(bytes(out))
    return old_sz, len(out), len(images)


def main():
    targets = [Path(a) for a in sys.argv[1:]]
    if not targets:
        print("Usage: optimize_glb_textures.py <file1.glb> [file2.glb ...]")
        sys.exit(1)
    tot_old = 0
    tot_new = 0
    for p in targets:
        o, n, cnt = optimize_glb(p)
        tot_old += o
        tot_new += n
        pct = 100.0 * (1.0 - n / max(1, o))
        print(f"  {p.name:30s} {o/1024:6.0f}KB -> {n/1024:5.0f}KB  (-{pct:4.1f}%)  imgs={cnt}")
    print(f"TOTAL: {tot_old/1024/1024:.2f} MB -> {tot_new/1024/1024:.2f} MB  (-{100.0*(1.0 - tot_new/max(1,tot_old)):.1f}%)")


if __name__ == "__main__":
    main()
