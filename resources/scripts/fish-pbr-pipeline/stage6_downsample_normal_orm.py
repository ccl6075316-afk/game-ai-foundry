"""Stage 6 Step 1: Downsample Normal & ORM maps (2048->1024) on all 84 fish while keeping crisp 2K Albedo.
Usage:
  1) python3 stage6_downsample_normal_orm.py --prep --swim-dir <dir> --tmp-dir <tmp>
  2) blender -b --python stage6_downsample_normal_orm.py -- --apply --swim-dir <dir> --tmp-dir <tmp>
"""
import argparse
import hashlib
import io
import json
import pathlib
import struct
import sys
import tempfile


def extract_glb_textures(glb_path: pathlib.Path):
    data = glb_path.read_bytes()
    jlen = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + jlen].decode())
    bin_off = 20 + jlen + 8
    mat = gltf["materials"][0]
    pbr = mat.get("pbrMetallicRoughness", {})
    out = {}
    for role, ti in [
        ("albedo", pbr.get("baseColorTexture")),
        ("orm", pbr.get("metallicRoughnessTexture")),
        ("normal", mat.get("normalTexture")),
    ]:
        if not ti:
            continue
        ii = gltf["textures"][ti["index"]]["source"]
        bv = gltf["bufferViews"][gltf["images"][ii]["bufferView"]]
        raw = data[bin_off + bv.get("byteOffset", 0) : bin_off + bv.get("byteOffset", 0) + bv["byteLength"]]
        out[role] = raw
    return out


def run_prep(swim_dir: pathlib.Path, tmp_dir: pathlib.Path):
    import numpy as np
    from PIL import Image

    tmp_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for d in sorted(swim_dir.iterdir()):
        glb = d / f"{d.name}.glb"
        if not glb.exists():
            continue
        sp = d.name
        tex = extract_glb_textures(glb)
        need = {}
        for role in ("normal", "orm"):
            if role not in tex:
                continue
            im = Image.open(io.BytesIO(tex[role]))
            w, h = im.size
            if w >= 2048:
                nw, nh = w // 2, h // 2
                if role == "normal":
                    im_rgb = im.convert("RGB").resize((nw, nh), Image.LANCZOS)
                    arr = np.asarray(im_rgb, dtype=np.float32) / 255.0 * 2.0 - 1.0
                    norm = np.linalg.norm(arr, axis=-1, keepdims=True)
                    arr = arr / np.maximum(norm, 1e-6)
                    arr = np.clip((arr * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
                    out_im = Image.fromarray(arr, mode="RGB")
                else:
                    out_im = im.convert("RGB").resize((nw, nh), Image.LANCZOS)
                out_p = tmp_dir / f"{sp}_{role}_{nw}x{nh}.png"
                out_im.save(out_p, format="PNG", optimize=True)
                need[role] = str(out_p)
        if need:
            jobs.append({"species": sp, "replacements": need, "old_glb_bytes": glb.stat().st_size})

    manifest_p = tmp_dir / "stage6_jobs.json"
    manifest_p.write_text(json.dumps(jobs, indent=2))
    print(f"STAGE6_PREP_DONE: {len(jobs)} species queued -> {manifest_p}")


def run_apply(swim_dir: pathlib.Path, tmp_dir: pathlib.Path):
    import bpy

    manifest_p = tmp_dir / "stage6_jobs.json"
    jobs = json.loads(manifest_p.read_text())

    def find_role_images():
        found = {}
        for mat in bpy.data.materials:
            if not mat.use_nodes:
                continue
            for node in mat.node_tree.nodes:
                if node.type != "BSDF_PRINCIPLED":
                    continue
                # Normal: BSDF.Normal -> NormalMap -> TexImage
                n_in = node.inputs.get("Normal")
                if n_in and n_in.is_linked:
                    src = n_in.links[0].from_node
                    if src.type == "NORMAL_MAP" and src.inputs["Color"].is_linked:
                        src2 = src.inputs["Color"].links[0].from_node
                        if src2.type == "TEX_IMAGE" and src2.image:
                            found["normal"] = src2.image
                    elif src.type == "TEX_IMAGE" and src.image:
                        found["normal"] = src.image
                # ORM: BSDF.Roughness -> SeparateColor -> TexImage (or direct TexImage)
                r_in = node.inputs.get("Roughness")
                if r_in and r_in.is_linked:
                    src = r_in.links[0].from_node
                    if src.type in ("SEPARATE_COLOR", "SEPRGB") and src.inputs[0].is_linked:
                        src2 = src.inputs[0].links[0].from_node
                        if src2.type == "TEX_IMAGE" and src2.image:
                            found["orm"] = src2.image
                    elif src.type == "TEX_IMAGE" and src.image:
                        found["orm"] = src.image
        return found

    def export_glb(out_path: pathlib.Path):
        saved = bpy.context.scene.get("glTF2ExportSettings")
        if saved:
            try:
                d = dict(saved)
                d["filepath"] = str(out_path)
                bpy.ops.export_scene.gltf(**d)
                return
            except Exception:
                pass
        bpy.ops.export_scene.gltf(
            filepath=str(out_path),
            export_format="GLB",
            export_texcoords=True,
            export_normals=True,
            export_tangents=False,
            export_materials="EXPORT",
            export_skins=True,
            export_animations=True,
            export_frame_range=False,
            export_force_sampling=True,
            export_nla_strips=True,
            export_optimize_animation_size=False,
            export_def_bones=False,
            export_image_format="AUTO",
        )

    total_before = 0
    total_after = 0
    failures = []
    for idx, job in enumerate(jobs, 1):
        sp = job["species"]
        blend_p = swim_dir / sp / "fish.blend"
        glb_p = swim_dir / sp / f"{sp}.glb"
        bpy.ops.wm.open_mainfile(filepath=str(blend_p))
        imgs = find_role_images()
        for role, png_path in job["replacements"].items():
            img = imgs.get(role)
            if img is None:
                failures.append((sp, f"missing_{role}_node"))
                continue
            orig_cs = img.colorspace_settings.name
            if img.packed_file:
                img.unpack(method="REMOVE")
            img.filepath = str(png_path)
            img.reload()
            img.colorspace_settings.name = orig_cs
            img.pack()
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(blend_p))
        export_glb(glb_p)
        sha1 = hashlib.sha256(glb_p.read_bytes()).hexdigest()

        # Cold-export verification
        bpy.ops.wm.open_mainfile(filepath=str(blend_p))
        with tempfile.TemporaryDirectory() as td:
            p2 = pathlib.Path(td) / f"{sp}.glb"
            export_glb(p2)
            sha2 = hashlib.sha256(p2.read_bytes()).hexdigest()
        new_bytes = glb_p.stat().st_size
        total_before += job["old_glb_bytes"]
        total_after += new_bytes
        if sha1 != sha2:
            failures.append((sp, "COLD_EXPORT_MISMATCH"))
        print(
            f"[{idx:02d}/{len(jobs)}] {sp:24s} "
            f"{job['old_glb_bytes']/1e6:5.2f}MB -> {new_bytes/1e6:5.2f}MB | "
            f"{'EXACT_MATCH' if sha1 == sha2 else 'MISMATCH'} | {sha1[:12]}",
            flush=True,
        )

    print(
        f"STAGE6_APPLY_DONE: {len(jobs)} species | "
        f"{total_before/1e6:.1f}MB -> {total_after/1e6:.1f}MB "
        f"(-{(1.0 - total_after/max(1,total_before))*100:.1f}%) | failures={len(failures)} {failures}"
    )


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser()
    ap.add_argument("--prep", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--swim-dir", required=True, type=pathlib.Path)
    ap.add_argument("--tmp-dir", required=True, type=pathlib.Path)
    args = ap.parse_args(argv)
    if args.prep:
        run_prep(args.swim_dir, args.tmp_dir)
    if args.apply:
        run_apply(args.swim_dir, args.tmp_dir)


if __name__ == "__main__":
    main()
