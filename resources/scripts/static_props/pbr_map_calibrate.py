#!/usr/bin/env python3
"""
Standard PBR Albedo Energy Calibration + Soft Normal/ORM Extraction
Authoritative tool for Static Prop & Hardscape PBR SOP (v1.0).

Usage:
  .venv/bin/python resources/scripts/static_props/pbr_map_calibrate.py <input_img> <out_prefix> [--gain 0.82] [--max-val 0.84] [--normal-strength 1.0] [--base-rough 0.64]
"""
from __future__ import annotations

import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as ndi


def calibrate_and_extract(
    src_path: Path,
    out_prefix: Path,
    gain: float = 0.82,
    max_val: float = 0.84,
    normal_strength: float = 1.0,
    base_rough: float = 0.64,
    rough_var: float = 0.08,
) -> dict[str, Path]:
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    im = Image.open(src_path).convert("RGB")
    raw = np.asarray(im, dtype=np.float32) / 255.0

    # 1. Calibrated PBR Albedo (prevents diffuse reflectance > 0.84 blowout under Forward+ lights)
    cal = np.clip(raw * gain, 0.0, max_val)
    albedo_out = Path(f"{out_prefix}_albedo_cal.png")
    Image.fromarray((cal * 255.0).astype(np.uint8)).save(albedo_out)

    # 2. Soft micro-surface Normal (gaussian pre-smoothed to eliminate spiky pixel noise)
    lum = 0.299 * raw[..., 0] + 0.587 * raw[..., 1] + 0.114 * raw[..., 2]
    lum_s = ndi.gaussian_filter(lum, sigma=1.4)
    gx = ndi.sobel(lum_s, axis=1) * normal_strength
    gy = ndi.sobel(lum_s, axis=0) * normal_strength
    nz = np.ones_like(gx)
    inv_len = 1.0 / (np.sqrt(gx * gx + gy * gy + nz * nz) + 1e-6)
    nrm = np.stack([(-gx * inv_len) * 0.5 + 0.5, (gy * inv_len) * 0.5 + 0.5, (nz * inv_len) * 0.5 + 0.5], axis=-1)
    normal_out = Path(f"{out_prefix}_normal.png")
    Image.fromarray(np.clip(nrm * 255.0, 0, 255).astype(np.uint8)).save(normal_out)

    # 3. Clean ORM (R=AO 1.0, G=Soft Matte Roughness, B=Metallic 0.0)
    r_ch = np.clip(base_rough + (0.5 - lum_s) * rough_var, 0.48, 0.85)
    orm = np.stack([np.ones_like(r_ch), r_ch, np.zeros_like(r_ch)], axis=-1)
    orm_out = Path(f"{out_prefix}_orm.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8)).save(orm_out)

    return {"albedo": albedo_out, "normal": normal_out, "orm": orm_out}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("input_img", type=Path)
    ap.add_argument("out_prefix", type=Path)
    ap.add_argument("--gain", type=float, default=0.82)
    ap.add_argument("--max-val", type=float, default=0.84)
    ap.add_argument("--normal-strength", type=float, default=1.0)
    ap.add_argument("--base-rough", type=float, default=0.64)
    args = ap.parse_args()
    res = calibrate_and_extract(
        args.input_img,
        args.out_prefix,
        gain=args.gain,
        max_val=args.max_val,
        normal_strength=args.normal_strength,
        base_rough=args.base_rough,
    )
    print(f"[CALIBRATE] {args.input_img.name} -> {res['albedo'].name}, {res['normal'].name}, {res['orm'].name}")


if __name__ == "__main__":
    main()
