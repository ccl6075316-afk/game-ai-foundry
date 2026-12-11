#!/usr/bin/env python3
"""Offline physics baker for Aquarium Water v3.0:
1) 2D Phillips/Tessendorf FFT Ocean Spectrum -> 512x512 seamless Normal + Height PNG (water_fft_normal.png)
2) 4.19M-ray Snell Law (IOR=1.333) photon-splatted Caustics -> 512x512 seamless RGB 3-depth PNG (water_caustics_rgb.png)
   - R: Shallow sharp lacy filaments (1.1m, blur=0.7px)
   - G: Mid-depth oceanic ribbons (2.6m, blur=1.8px, PZ2 2-pass equivalent)
   - B: Deep ocean soft dappled sand light (5.0m, blur=4.2px, PZ2 3-pass cascade equivalent)
Deterministic seed; outputs identical bytes across runs.
"""
import math
import pathlib
import numpy as np
from PIL import Image


def gaussian_blur_periodic(img: np.ndarray, sigma: float) -> np.ndarray:
    """Exact periodic Gaussian blur in frequency domain (100% seamless tiling)."""
    if sigma <= 0.05:
        return img
    h, w = img.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    g = np.exp(-2.0 * (math.pi ** 2) * (sigma ** 2) * (fx ** 2 + fy ** 2))
    return np.real(np.fft.ifft2(np.fft.fft2(img) * g)).astype(np.float32)


def bake_fft_wave_field(n: int = 512, patch_m: float = 4.2, seed: int = 20261211):
    rng = np.random.default_rng(seed)
    # Periodic wave vectors kx, kz in rad/m
    k_idx = np.fft.fftfreq(n) * n
    kx = (2.0 * math.pi / patch_m) * k_idx[None, :]
    kz = (2.0 * math.pi / patch_m) * k_idx[:, None]
    k2 = kx * kx + kz * kz
    k = np.sqrt(np.maximum(k2, 1e-12))

    # Wind direction & Phillips gravity + capillary tail spectrum
    wind_dir = np.array([0.88, 0.475], dtype=np.float64)
    wind_dir /= np.linalg.norm(wind_dir)
    v_wind = 5.6
    g = 9.81
    l_p = (v_wind * v_wind) / g

    k_dot_w = (kx * wind_dir[0] + kz * wind_dir[1]) / k
    # Mix directional wind bias with isotropic tank circulation ripples so waves feel organic from all sides
    dir_factor = 0.42 + 0.58 * (np.abs(k_dot_w) ** 1.4)
    l_small = 0.018
    phillips = np.exp(-1.0 / np.maximum(k2 * l_p * l_p, 1e-6)) / np.maximum(k2 * k2, 1e-8)
    phillips *= dir_factor * np.exp(-k2 * l_small * l_small)

    # Boost crisp mid-to-high capillary ripple band (8..70 rad/m = 9cm..75cm ripples)
    capillary = np.exp(-((np.log(np.maximum(k, 0.1)) - math.log(24.0)) ** 2) / 1.15) * (1.0 / np.maximum(k ** 2.35, 1e-6))
    spectrum = phillips * 1.0 + capillary * 0.012
    spectrum[0, 0] = 0.0
    # Suppress ultra-low 1-cycle fundamental so there are zero giant obvious tile-wide hills
    spectrum[k < (2.0 * math.pi / patch_m) * 1.6] *= 0.12

    xi_r = rng.standard_normal((n, n))
    xi_i = rng.standard_normal((n, n))
    h0 = (xi_r + 1j * xi_i) * np.sqrt(spectrum * 0.5)

    # Evolve slightly by dispersion omega(k) = sqrt(g*k) to get natural asymmetric phase distribution
    omega = np.sqrt(g * k)
    t_snap = 3.7
    ht = h0 * np.exp(1j * omega * t_snap)

    height = np.real(np.fft.ifft2(ht)).astype(np.float64)
    dh_dx = np.real(np.fft.ifft2(1j * kx * ht)).astype(np.float64)
    dh_dz = np.real(np.fft.ifft2(1j * kz * ht)).astype(np.float64)

    # Normalize slopes to physically realistic calm-to-rippling indoor aquarium amplitude (RMS slope ~0.16)
    rms_slope = math.sqrt(float(np.mean(dh_dx * dh_dx + dh_dz * dh_dz)))
    target_rms = 0.24
    scale = target_rms / max(rms_slope, 1e-9)
    height *= scale
    dh_dx *= scale
    dh_dz *= scale

    return height, dh_dx, dh_dz, patch_m


def trace_caustic_channel(dh_dx: np.ndarray, dh_dz: np.ndarray, patch_m: float, depth_m: float, blur_sigma: float, supersample: int = 4) -> np.ndarray:
    """Snell's law photon splatting on periodic 2D FFT surface normals."""
    n = dh_dx.shape[0]
    m = n * supersample

    # Periodic bilinear upsample of wave slopes to trace m*m (4.19M) rays smoothly
    def upsample_periodic(arr: np.ndarray, factor: int) -> np.ndarray:
        arr_f = np.fft.fft2(arr)
        out_f = np.zeros((arr.shape[0] * factor, arr.shape[1] * factor), dtype=np.complex128)
        half = arr.shape[0] // 2
        out_f[:half, :half] = arr_f[:half, :half]
        out_f[:half, -half:] = arr_f[:half, -half:]
        out_f[-half:, :half] = arr_f[-half:, :half]
        out_f[-half:, -half:] = arr_f[-half:, -half:]
        return np.real(np.fft.ifft2(out_f)) * (factor * factor)

    sx = upsample_periodic(dh_dx, supersample)
    sz = upsample_periodic(dh_dz, supersample)

    # Surface normal n = normalize(-sx, 1, -sz), incident I = (0, -1, 0)
    inv_len = 1.0 / np.sqrt(sx * sx + sz * sz + 1.0)
    nx = -sx * inv_len
    ny = inv_len
    nz = -sz * inv_len

    # Snell's law: eta = n_air / n_water = 1 / 1.333
    eta = 1.0 / 1.333
    cos_i = ny  # -dot(I, n)
    k_snell = np.maximum(1.0 - eta * eta * (1.0 - cos_i * cos_i), 1e-6)
    c_fac = eta * cos_i - np.sqrt(k_snell)
    tx = c_fac * nx
    ty = -eta + c_fac * ny
    tz = c_fac * nz

    # Horizontal displacement on seafloor at depth_m (in texture pixel units)
    px_per_m = n / patch_m
    disp_x = (tx / np.minimum(ty, -0.05)) * depth_m * px_per_m
    disp_z = (tz / np.minimum(ty, -0.05)) * depth_m * px_per_m

    grid_u = (np.arange(m, dtype=np.float64) + 0.5) / supersample
    u0, v0 = np.meshgrid(grid_u, grid_u)
    x_hit = np.mod(u0 + disp_x, n)
    y_hit = np.mod(v0 + disp_z, n)

    # Bilinear photon splatting onto n x n periodic buffer
    x0 = np.floor(x_hit).astype(np.int32)
    y0 = np.floor(y_hit).astype(np.int32)
    fx = (x_hit - x0).astype(np.float32)
    fy = (y_hit - y0).astype(np.float32)
    x1 = (x0 + 1) % n
    y1 = (y0 + 1) % n

    acc = np.zeros((n, n), dtype=np.float32)
    np.add.at(acc, (y0, x0), (1.0 - fx) * (1.0 - fy))
    np.add.at(acc, (y0, x1), fx * (1.0 - fy))
    np.add.at(acc, (y1, x0), (1.0 - fx) * fy)
    np.add.at(acc, (y1, x1), fx * fy)

    # Normalize by average ray count per pixel (= supersample^2)
    density = acc / float(supersample * supersample)
    density = gaussian_blur_periodic(density, blur_sigma)

    # Physical caustic intensity curve: subtract dark trough floor, soft-compress brilliant convergence peaks
    # Mean density is ~1.0; dark troughs are ~0.2..0.6, bright focusing filaments are 1.8..5.5
    excess = np.maximum(density - 0.55, 0.0)
    mapped = np.log1p(excess * 1.45) / np.log1p(3.6)
    # Gentle contrast stretch so filaments sparkle cleanly without clipping
    p995 = float(np.percentile(mapped, 99.6))
    mapped = np.clip(mapped / max(p995, 1e-4), 0.0, 1.0)
    return mapped.astype(np.float32)


def main() -> None:
    n = 512
    height, dh_dx, dh_dz, patch_m = bake_fft_wave_field(n=n, patch_m=4.2, seed=20261211)

    # Pack Normal + Height (R=nx, G=nz, B=ny, A=height_01)
    inv_len = 1.0 / np.sqrt(dh_dx * dh_dx + dh_dz * dh_dz + 1.0)
    nx = -dh_dx * inv_len
    nz = -dh_dz * inv_len
    ny = inv_len
    h_lo, h_hi = float(np.percentile(height, 1.0)), float(np.percentile(height, 99.0))
    h_norm = np.clip((height - h_lo) / max(h_hi - h_lo, 1e-6), 0.0, 1.0)

    normal_rgba = np.zeros((n, n, 4), dtype=np.uint8)
    normal_rgba[..., 0] = np.clip((nx * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    normal_rgba[..., 1] = np.clip((nz * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    normal_rgba[..., 2] = np.clip((ny * 0.5 + 0.5) * 255.0 + 0.5, 0, 255).astype(np.uint8)
    normal_rgba[..., 3] = np.clip(h_norm * 255.0 + 0.5, 0, 255).astype(np.uint8)

    # Physically, fine capillary ripples focus shallow while broader swells focus deeper.
    sx_s = gaussian_blur_periodic(dh_dx.astype(np.float32), 1.6).astype(np.float64)
    sz_s = gaussian_blur_periodic(dh_dz.astype(np.float32), 1.6).astype(np.float64)
    sx_m = gaussian_blur_periodic(dh_dx.astype(np.float32), 4.2).astype(np.float64)
    sz_m = gaussian_blur_periodic(dh_dz.astype(np.float32), 4.2).astype(np.float64)
    sx_d = gaussian_blur_periodic(dh_dx.astype(np.float32), 8.5).astype(np.float64)
    sz_d = gaussian_blur_periodic(dh_dz.astype(np.float32), 8.5).astype(np.float64)
    c_shallow = trace_caustic_channel(sx_s, sz_s, patch_m, depth_m=1.15, blur_sigma=0.75, supersample=4)
    c_mid = trace_caustic_channel(sx_m, sz_m, patch_m, depth_m=2.80, blur_sigma=1.40, supersample=4)
    c_deep = trace_caustic_channel(sx_d, sz_d, patch_m, depth_m=5.20, blur_sigma=2.60, supersample=4)

    caustics_rgb = np.zeros((n, n, 3), dtype=np.uint8)
    caustics_rgb[..., 0] = np.clip(c_shallow * 255.0 + 0.5, 0, 255).astype(np.uint8)
    caustics_rgb[..., 1] = np.clip(c_mid * 255.0 + 0.5, 0, 255).astype(np.uint8)
    caustics_rgb[..., 2] = np.clip(c_deep * 255.0 + 0.5, 0, 255).astype(np.uint8)

    # Save directly into fishing-2d game assets & foundry runtime mirror
    out_dirs = [
        pathlib.Path("/Users/czl/projects/game-ai-foundry/projects/fishing-2d/game/scripts/aquarium/water_textures"),
        pathlib.Path("/Users/czl/projects/game-ai-foundry/resources/runtime/godot/aquascape/water_textures"),
    ]
    for d in out_dirs:
        d.mkdir(parents=True, exist_ok=True)
        Image.fromarray(normal_rgba, mode="RGBA").save(d / "water_fft_normal.png", optimize=True)
        Image.fromarray(caustics_rgb, mode="RGB").save(d / "water_caustics_rgb.png", optimize=True)

    # Also save a side-by-side preview sheet in scratch for visual inspection
    scratch = pathlib.Path("/Users/czl/.gemini/antigravity/brain/261509b4-d51f-4e74-9f9e-0b380d45e469/scratch")
    Image.fromarray(normal_rgba[..., :3], mode="RGB").save(scratch / "baked_fft_normal_preview.png")
    Image.fromarray(caustics_rgb[..., 0], mode="L").save(scratch / "baked_caustic_shallow_R.png")
    Image.fromarray(caustics_rgb[..., 1], mode="L").save(scratch / "baked_caustic_mid_G.png")
    Image.fromarray(caustics_rgb[..., 2], mode="L").save(scratch / "baked_caustic_deep_B.png")

    norm_kb = (out_dirs[0] / "water_fft_normal.png").stat().st_size / 1024.0
    caus_kb = (out_dirs[0] / "water_caustics_rgb.png").stat().st_size / 1024.0
    print(f"BAKED OK: water_fft_normal.png ({norm_kb:.1f} KB), water_caustics_rgb.png ({caus_kb:.1f} KB)")


if __name__ == "__main__":
    main()
