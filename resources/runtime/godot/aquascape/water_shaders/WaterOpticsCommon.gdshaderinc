// Single Source of Truth for Aquarium Water Optics (included by TankWaterVolumeBox, FishUnderwaterFinTranslucent, etc.)
// Eliminates duplicated wave heights, Beer-Lambert absorption drift, and double-dyeing across passes.

float opt_wave_height(vec2 xz_m, float t, float amp_m, float ripple_amt) {
	if (amp_m <= 0.0005) {
		return 0.0;
	}
	float w1 = sin(dot(xz_m, vec2(1.42, 0.58)) + t * 1.85) * 0.46;
	float w2 = sin(dot(xz_m, vec2(-0.85, 1.82)) + t * 2.35 + 1.4) * 0.30;
	float w3 = sin(dot(xz_m, vec2(2.35, -1.55)) - t * 2.80 + 2.9) * 0.16;
	float w4 = cos(dot(xz_m, vec2(-3.10, -2.40)) + t * 3.40 + 0.7) * 0.08;
	float dy = (w1 + w2 + w3 + w4) * amp_m;
	dy += sin(xz_m.x * 6.5 + t * 2.1) * cos(xz_m.y * 5.8 - t * 1.7) * amp_m * clamp(ripple_amt, 0.0, 1.0) * 0.22;
	return dy;
}

// Shared progressive camera-ray distance curve: crystal-clear at 0..1.5m, unchanged 0..16m, true exponential deep-ocean fade 16..48m.
float opt_effective_wet_len(float wet_len) {
	return (wet_len * 1.32) / (1.0 + wet_len * 0.042) + max(wet_len - 16.0, 0.0) * 0.65;
}

// Camera-distance-first physical Beer-Lambert transmittance:
// - `wet_len` (exact camera-to-object underwater path) drives spectral absorption so near-glass fish (0..1.5m)
//   preserve ~95-100% of their true natural colors even in deep 10m tanks!
// - `depth_below` (overhead light leg) applies only gentle physical downward attenuation (zero near-glass blue dye!).
vec3 opt_water_transmittance(
	float wet_len,
	float depth_below,
	vec3 extinction_rgb,
	float visibility_m,
	float absorption_strength,
	float fog_strength
) {
	float inv_vis = 1.0 / max(visibility_m, 0.5);
	float sigma_s = max(fog_strength, 0.0) * inv_vis;
	vec3 ext = extinction_rgb * inv_vis * max(absorption_strength, 0.0);
	vec3 ext_total = ext + vec3(sigma_s * 0.85);

	float eff_wet = opt_effective_wet_len(wet_len);
	vec3 view_trans = exp(-ext_total * eff_wet);

	// Gentle downward overhead attenuation (luminance-biased so deep near-glass fish stay color-true!)
	float eff_depth = (max(depth_below, 0.0) * 0.22) / (1.0 + max(depth_below, 0.0) * 0.08);
	float ext_luma = dot(ext, vec3(0.28, 0.48, 0.24));
	vec3 ext_down = mix(vec3(ext_luma), ext, 0.35) + vec3(sigma_s * 0.55);
	vec3 down_trans = exp(-ext_down * eff_depth);

	return clamp(view_trans * down_trans, vec3(0.0), vec3(1.0));
}

// Physical Multiple In-Scattering Equilibrium + Upper-Water Skylight Canopy Scatter:
// Strictly gated by camera underwater path `wet_len` (> 1.4m) so foreground fish & sand near the glass
// stay razor-sharp & true-color, while 4..28m deep water blooms into a luminous sunlit curtain!
vec3 opt_water_inscatter(
	float wet_len,
	float mid_y_m,
	float dynamic_top_m,
	float half_y_m,
	vec3 view_trans,
	vec3 shallow_scatter,
	vec3 deep_scatter,
	vec3 shaft_color,
	float vertical_decay,
	float absorption_strength,
	float surface_glow
) {
	if (absorption_strength <= 0.001 || surface_glow <= 0.001 || wet_len <= 0.001) {
		return vec3(0.0);
	}
	float tall_scale = max(1.0, half_y_m / 11.0);
	float mid_h = clamp(mid_y_m / min(max(half_y_m, 0.1), 11.0), 0.0, 1.0);
	float depth_mid = max(0.0, dynamic_top_m - mid_y_m);
	// Distance gate starts at 1.4m so near-glass fish (0..1.4m) have ZERO hazy blue veil over them!
	float dist_gate = smoothstep(1.4, 9.5, wet_len);
	float down_irrad = mix(0.46, 1.0, exp(-depth_mid * max(vertical_decay, 0.05) * (0.45 / tall_scale)));
	vec3 eq_col = mix(max(deep_scatter, shallow_scatter * 0.30), shallow_scatter * 1.52, pow(mid_h, 0.48));
	// Upper sunlit skylight canopy (normalizes gracefully above 11m so 18m+ ocean tanks glow brightly!)
	float canopy_depth = exp(-depth_mid * (0.34 / tall_scale)) * smoothstep(0.02, 0.28, mid_h);
	float canopy_dist = smoothstep(1.8, 7.5, wet_len);
	vec3 top_sun_boost = mix(shallow_scatter * 1.65, shaft_color * 1.25, 0.48) * canopy_depth * canopy_dist * 1.12;
	vec3 light_mod = mix(vec3(1.0), clamp(shaft_color * 1.15, vec3(0.25), vec3(1.35)), 0.34);
	vec3 inscatter_a = clamp(vec3(1.0) - clamp(view_trans, vec3(0.0), vec3(1.0)), vec3(0.0), vec3(1.0));
	float luma_in = clamp(dot(inscatter_a, vec3(0.28, 0.46, 0.26)), 0.0, 1.0);
	float abs_gate = smoothstep(0.0, 0.14, absorption_strength);
	float light_pow = pow(clamp(surface_glow, 0.0, 2.4), 1.12);
	return (eq_col * luma_in * dist_gate + top_sun_boost * max(luma_in, 0.32)) * light_mod * down_irrad * light_pow * abs_gate * 0.82;
}
