shader_type spatial;
// Per-Tank 3D Volume Box Pass 1 (render_priority = 123, blend_mul):
// Unlimited tanks (zero 8-tank global cap, zero empty-floor overdraw) via cull_front 3D box proxy!
// Computes exact two-leg Beer-Lambert spectral absorption (first-leg downward depth + second-leg view ray)
// plus zero-thickness porous wetness for submerged rocks/sand right up to the glass wall.
render_mode unshaded, cull_front, depth_test_disabled, depth_draw_never, blend_mul;

uniform sampler2D scene_depth : hint_depth_texture, filter_nearest;

uniform vec4 water_x;
uniform vec4 water_y;
uniform vec4 water_z;
uniform vec4 water_color;
uniform vec4 water_optics;
uniform vec4 water_extra;
uniform vec4 water_extinction;
uniform vec4 water_contact;
uniform float water_scatter_fog = 0.30;
uniform vec4 water_radii;
uniform int poly_plane_count = 0;
uniform vec4 poly_planes[24];
uniform float tank_clock = 0.0;

uniform int dry_count = 0;
uniform vec4 dry_profile = vec4(2.4, 2.35, 1.0, 0.35);
uniform vec4 dry_a[48];
uniform vec4 dry_b[48];

#include "res://scripts/aquarium/water_shaders/WaterVolumeBoxCommon.gdshaderinc"

vec3 local_point(vec3 p) {
	return vec3(dot(water_x.xyz, p) + water_x.w, dot(water_y.xyz, p) + water_y.w, dot(water_z.xyz, p) + water_z.w);
}

vec3 local_direction(vec3 d) {
	return vec3(dot(water_x.xyz, d), dot(water_y.xyz, d), dot(water_z.xyz, d));
}

void fragment() {
	float raw_depth = texture(scene_depth, SCREEN_UV).r;
	vec3 hit = unproject(SCREEN_UV, raw_depth, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
	vec3 p0 = unproject(SCREEN_UV, 0.00001, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
	vec3 p1 = unproject(SCREEN_UV, 0.99999, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
	bool rev_z = length(p1 - CAMERA_POSITION_WORLD) < length(p0 - CAMERA_POSITION_WORLD);
	vec3 near_point = rev_z ? p1 : p0;
	vec3 far_point = rev_z ? p0 : p1;
	vec3 direction = normalize(far_point - near_point);
	vec3 origin = near_point;
	float distance_to_hit = max(0.0, dot(hit - origin, direction));

	vec3 p = local_point(origin);
	vec3 d = local_direction(direction);

	float scale_x = 1.0 / max(length(water_x.xyz), 0.0001);
	float scale_y = 1.0 / max(length(water_y.xyz), 0.0001);
	float scale_z = 1.0 / max(length(water_z.xyz), 0.0001);
	vec3 half_m = vec3(3.0 * scale_x, 2.775 * scale_y, 1.5 * scale_z);

	float shape_kind = water_extra.y;
	float wave_amp_m = water_extra.z;
	float ripple_amt = clamp(water_optics.z, 0.0, 1.0);
	float dynamic_top_local = 2.775;
	float dynamic_top_m = half_m.y;

	if (wave_amp_m > 0.001) {
		float top_pad_local = (wave_amp_m * 2.0) / max(scale_y, 0.001);
		vec2 rough_seg = ray_box(p, d, distance_to_hit, 2.775 + top_pad_local);
		vec3 approx_entry = p + d * rough_seg.x;
		vec2 approx_xz_m = vec2(approx_entry.x * scale_x, approx_entry.z * scale_z);
		float wave_dy_m = front_wave_height(approx_xz_m, tank_clock, wave_amp_m);
		wave_dy_m += sin(approx_xz_m.x * 6.5 + tank_clock * 2.1) * cos(approx_xz_m.y * 5.8 - tank_clock * 1.7) * wave_amp_m * ripple_amt * 0.22;
		dynamic_top_local = 2.775 + wave_dy_m / max(scale_y, 0.001);
		dynamic_top_m = half_m.y + wave_dy_m;
	}

	vec2 segment = ray_box(p, d, distance_to_hit, dynamic_top_local);
	if (segment.y > segment.x) {
		if (shape_kind > 1.5) {
			segment = clip_convex_poly_single(p, d, segment);
		} else if (shape_kind > 0.5) {
			segment = clip_ellipse(p, d, segment);
		} else {
			segment = clip_rounded_rect(p, d, segment, half_m.xz, water_radii);
		}
	}
	float wet_len = passage_wet_length_dry(origin, direction, segment);

	vec3 hit_local = local_point(hit);
	vec3 hit_m = vec3(hit_local.x * scale_x, hit_local.y * scale_y, hit_local.z * scale_z);
	bool hit_inside = inside_water_shape_single(hit_local, dynamic_top_local, shape_kind, half_m.xz, water_radii, 0.035) && !passage_contains_dry(hit);

	if (wet_len < 0.0005 && !hit_inside) {
		discard;
	}

	vec3 shallow_scatter = water_color.rgb;
	float absorption_strength = max(water_color.a, 0.0);
	float visibility_m = max(water_optics.x, 0.5);
	vec3 extinction_rgb = (water_extinction.x + water_extinction.y + water_extinction.z) > 0.01
		? water_extinction.rgb
		: mix(vec3(1.85, 0.85, 1.15), vec3(2.95, 1.02, 0.52), clamp((shallow_scatter.b - shallow_scatter.r) * 1.6 + 0.5, 0.0, 1.0));
	float meniscus_strength = water_extinction.a;
	float fog_strength = max(water_scatter_fog, 0.0);
	float sigma_s = fog_strength / visibility_m;
	vec3 ext = extinction_rgb * (1.0 / visibility_m) * absorption_strength;
	// Total optical extinction = spectral absorption + particulate out-scattering (so murky/muddy water genuinely softens & attenuates the bed!)
	vec3 ext_total = ext + vec3(sigma_s * 0.85);

	vec3 total_trans = vec3(1.0);
	float meniscus_blend = 0.0;

	// 1) Universal zero-thickness porous wetness for submerged rocks/reefs/props right up to the glass wall
	//    Gate water-hue dye by absorption_strength so Air-Clear (strength = 0) keeps pure neutral wetness!
	float wetness_amt = clamp(water_contact.x, 0.0, 1.0);
	if (hit_inside && wetness_amt > 0.005) {
		float sub_wet = smoothstep(dynamic_top_m + 0.045, dynamic_top_m - 0.02, hit_m.y) * wetness_amt;
		vec3 wet_base = mix(vec3(0.84, 0.88, 0.90), clamp(shallow_scatter * 0.72 + vec3(0.36), vec3(0.42), vec3(0.95)), 0.52 * clamp(absorption_strength, 0.0, 1.0));
		total_trans *= mix(vec3(1.0), wet_base, sub_wet);
	}

	// 2) First-leg downward diffuse water-depth spectral absorption + particulate turbidity attenuation
	//    Uses true downwelling attenuation (no min_e luminance stripping!) + hemisphere path factor (1.28x),
	//    so front-bottom sand right against the glass carries full water color & turbidity instead of popping clear!
	if (hit_inside && (absorption_strength > 0.001 || fog_strength > 0.001) && hit_m.y < dynamic_top_m) {
		float depth_below = max(0.0, dynamic_top_m - hit_m.y);
		float eff_depth = (depth_below * 1.28) / (1.0 + depth_below * 0.07);
		float min_e = min(ext.r, min(ext.g, ext.b));
		vec3 ext_down = (ext - vec3(min_e)) * 0.96 + vec3(min_e) * 0.84 + vec3(sigma_s * 0.92);
		total_trans *= exp(-ext_down * eff_depth);
	}

	// 3) Second-leg Beer-Lambert view-ray spectral absorption + particulate out-scattering
	//    Gentle far-distance compression keeps front-to-back & center-to-edge color continuous without a pale front rim.
	if (wet_len >= 0.0005) {
		float eff_wet = wet_len / (1.0 + wet_len * 0.055);
		total_trans *= exp(-ext_total * eff_wet);

		// Legacy front-wall meniscus darkening (only for legacy HallTank3D without ShellGlass)
		if (meniscus_strength > 0.005 && water_contact.z < 0.5) {
			vec3 entry_local = p + d * segment.x;
			vec3 entry_m = vec3(entry_local.x * scale_x, entry_local.y * scale_y, entry_local.z * scale_z);
			float at_side_wall = 1.0 - smoothstep(0.025, 0.08, abs(entry_m.y - dynamic_top_m) - 0.04);
			float dist_to_surf = abs(entry_m.y - dynamic_top_m);
			if (at_side_wall > 0.01 && dist_to_surf < 0.14) {
				float glass_band = exp(-pow(dist_to_surf / 0.024, 2.0));
				float top_line = exp(-pow((entry_m.y - dynamic_top_m) / 0.012, 2.0));
				float m_alpha = clamp((glass_band * 0.55 + top_line * 0.55) * meniscus_strength, 0.0, 0.86);
				meniscus_blend = max(meniscus_blend, m_alpha);
			}
		}
	}

	vec3 final_mul = clamp(total_trans * (1.0 - meniscus_blend), vec3(0.0), vec3(1.0));
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		// Forward+ / Mobile blend_mul operates in Linear HDR; convert sRGB transmittance to linear space (floor at 1e-5 against Metal fast-math NaN)!
		final_mul = pow(max(final_mul, vec3(1e-5)), vec3(2.2));
	#endif
	ALBEDO = final_mul;
	ALPHA = 1.0;
}
