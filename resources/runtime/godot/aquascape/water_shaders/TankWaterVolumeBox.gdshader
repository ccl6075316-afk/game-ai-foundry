shader_type spatial;
// Per-Tank 3D Volume Box Pass 2 (render_priority = 124, blend_add):
// - Unlimited tanks via cull_front 3D box proxy (zero 8-tank cap, zero empty-floor overdraw)
// - Real 3D analytical shadow occlusion for BOTH caustics AND 16-step volumetric god-rays (reefs + live fish!)
// - Dual-lobe Henyey-Greenstein scattering, 2px edge-preserving depth normals, 16-step midpoint integration.
render_mode unshaded, cull_front, depth_test_disabled, depth_draw_never, blend_add;

uniform sampler2D scene_color : hint_screen_texture, filter_linear;
uniform sampler2D scene_depth : hint_depth_texture, filter_nearest;
uniform sampler2D caustics_tex : repeat_enable, filter_linear_mipmap;

uniform vec4 water_x;
uniform vec4 water_y;
uniform vec4 water_z;
uniform vec4 water_color;
uniform vec4 water_optics;
uniform vec4 water_extra;
uniform vec4 water_deep;
uniform vec4 water_shaft;
uniform vec4 water_extinction;
uniform vec4 water_caustic_tint;
uniform vec4 water_light_tilt;
uniform float water_lighting_mode = 0.0;
uniform vec4 water_light_focus = vec4(0.0, 0.0, 1.0, 0.0);
uniform float water_scatter_fog = 0.30;
uniform vec4 water_contact = vec4(0.72, 0.85, 0.0, 0.0);
uniform vec4 water_radii = vec4(0.0);
uniform int poly_plane_count = 0;
uniform vec4 poly_planes[24];
uniform float tank_clock = 0.0;

// Step 2: Real-time 3D tank occluders (reefs/arches + live large fish) in slab-local meters
uniform int occ_count = 0;
uniform vec4 occ_cy[24];
uniform vec4 occ_hs[24];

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

float hg_phase(float cos_theta, float g) {
	float g2 = g * g;
	return (1.0 - g2) / (12.56637 * pow(max(1.0 + g2 - 2.0 * g * cos_theta, 0.08), 1.5));
}

float sample_caustic_depth(vec2 uv, float depth_below) {
	vec3 tex = texture(caustics_tex, uv).rgb;
	float w_shallow = clamp(1.0 - depth_below * 0.48, 0.0, 1.0);
	float w_deep = smoothstep(2.0, 5.8, depth_below);
	float w_mid = clamp(1.0 - w_shallow - w_deep, 0.0, 1.0);
	return tex.r * w_shallow + tex.g * w_mid + tex.b * w_deep;
}

float refractive_caustic(vec2 xz, float scale, float depth_below, float t, float ripple_amt) {
	float s = max(scale, 0.25) * 0.36;
	vec2 uv1 = xz * s + vec2(-t * 0.042, t * 0.032);
	mat2 rot37 = mat2(vec2(0.7986, -0.6018), vec2(0.6018, 0.7986));
	vec2 uv2 = (rot37 * xz) * (s * 1.37) + vec2(t * 0.048, t * 0.036);
	float c1 = sample_caustic_depth(uv1, depth_below);
	float c2 = sample_caustic_depth(uv2, depth_below);
	float web = c1 * 0.56 + c2 * 0.52 + c1 * c2 * 0.58;
	float chop_atten = mix(1.08, 0.72, clamp(ripple_amt, 0.0, 1.0));
	return clamp(web * chop_atten, 0.0, 1.65);
}

float skylight_envelope(vec2 xz_m, vec2 half_xz_m, float light_mode, vec4 light_focus) {
	vec2 nxz = xz_m / max(half_xz_m, vec2(0.5));
	if (light_focus.w > 0.5) {
		vec2 d = (nxz - light_focus.xy) / max(light_focus.z, 0.25);
		float spot = exp(-dot(d, d) * 1.15);
		return clamp(0.16 + spot * 1.06, 0.14, 1.20);
	}
	if (light_mode < 0.5) {
		float edge_x = 1.0 - 0.16 * smoothstep(0.76, 1.02, abs(nxz.x));
		float edge_z = 1.0 - 0.14 * smoothstep(0.76, 1.02, abs(nxz.y));
		float bay_freq = clamp(half_xz_m.x * 0.36, 1.5, 4.0);
		float bays = 0.90 + 0.10 * cos(nxz.x * 3.14159 * bay_freq * 0.5);
		return clamp(edge_x * edge_z * bays * 1.08, 0.78, 1.15);
	}
	if (light_mode > 1.5) {
		return 0.86;
	}
	float edge_x = 1.0 - smoothstep(0.48, 1.00, abs(nxz.x));
	float edge_z = 1.0 - smoothstep(0.48, 1.00, abs(nxz.y));
	float bay_freq = clamp(half_xz_m.x * 0.42, 1.5, 4.2);
	float bays = 0.72 + 0.28 * cos(nxz.x * 3.14159 * bay_freq * 0.65);
	return clamp(0.16 + edge_x * edge_z * bays * 1.02, 0.14, 1.18);
}

float shaft_pattern(vec2 surf_xz_m, vec2 half_xz_m, float depth_below, float t, float top_down, float light_mode, vec4 light_focus) {
	float x_warp = surf_xz_m.x + sin(surf_xz_m.y * 0.55 + t * 0.26) * 0.52;
	float c1 = sin(x_warp * 1.15 + surf_xz_m.y * 0.28 + t * 0.34) * 0.5 + 0.5;
	float c2 = sin(x_warp * 2.45 - surf_xz_m.y * 0.52 - t * 0.29 + 1.3) * 0.5 + 0.5;
	float c3 = sin(x_warp * 0.68 + surf_xz_m.y * 0.36 + t * 0.19 + 2.5) * 0.5 + 0.5;
	float sharpness = (light_focus.w > 0.5) ? mix(3.15, 2.05, smoothstep(0.45, 1.35, light_focus.z)) : ((light_mode < 0.5) ? 2.15 : ((light_mode > 1.5) ? 1.85 : 3.25));
	float broad = pow(clamp(c1 * 0.48 + c2 * 0.36 + c3 * 0.24 - 0.06, 0.0, 1.0), sharpness);

	float s1 = sin(x_warp * 4.4 + surf_xz_m.y * 1.15 + t * 0.64) * 0.5 + 0.5;
	float s2 = sin(x_warp * 7.1 - surf_xz_m.y * 1.75 - t * 0.52 + 0.9) * 0.5 + 0.5;
	float streaks = pow(s1 * s2, 2.35) * exp(-depth_below * 0.36) * (1.0 - top_down);

	float env = mix(skylight_envelope(surf_xz_m, half_xz_m, light_mode, light_focus), 0.88, top_down);
	return (broad * 1.12 + streaks * 1.15) * env;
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
			segment = clip_convex_poly_single(p, d, segment, poly_planes, poly_plane_count);
		} else if (shape_kind > 0.5) {
			segment = clip_ellipse(p, d, segment);
		} else {
			segment = clip_rounded_rect(p, d, segment, half_m.xz, water_radii);
		}
	}
	float wet_len = passage_wet_length_dry(origin, direction, segment, dry_count, dry_profile, dry_a, dry_b);
	vec3 hit_local = local_point(hit);
	vec3 hit_m = vec3(hit_local.x * scale_x, hit_local.y * scale_y, hit_local.z * scale_z);
	bool hit_inside = inside_water_shape_single(hit_local, dynamic_top_local, shape_kind, half_m.xz, water_radii, 0.04, poly_planes, poly_plane_count) && !passage_contains_dry(hit, dry_count, dry_profile, dry_a, dry_b);

	if (wet_len < 0.0005 && !hit_inside) {
		discard;
	}

	// Edge-preserving 2-pixel central-difference depth-normal reconstruction (zero depth staircase moire!)
	vec2 px2 = 2.0 / max(VIEWPORT_SIZE, vec2(1.0));
	float d_r = texture(scene_depth, clamp(SCREEN_UV + vec2(px2.x, 0.0), vec2(0.001), vec2(0.999))).r;
	float d_l = texture(scene_depth, clamp(SCREEN_UV - vec2(px2.x, 0.0), vec2(0.001), vec2(0.999))).r;
	float d_u = texture(scene_depth, clamp(SCREEN_UV + vec2(0.0, px2.y), vec2(0.001), vec2(0.999))).r;
	float d_d = texture(scene_depth, clamp(SCREEN_UV - vec2(0.0, px2.y), vec2(0.001), vec2(0.999))).r;
	vec3 hit_dx = (abs(d_r - raw_depth) < abs(d_l - raw_depth))
		? (unproject(SCREEN_UV + vec2(px2.x, 0.0), d_r, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX) - hit)
		: (hit - unproject(SCREEN_UV - vec2(px2.x, 0.0), d_l, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX));
	vec3 hit_dy = (abs(d_u - raw_depth) < abs(d_d - raw_depth))
		? (unproject(SCREEN_UV + vec2(0.0, px2.y), d_u, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX) - hit)
		: (hit - unproject(SCREEN_UV - vec2(0.0, px2.y), d_d, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX));
	vec3 surf_n = cross(hit_dx, hit_dy);
	float n_len = length(surf_n);
	vec3 hit_normal = n_len > 1e-7 ? surf_n / n_len : vec3(0.0, 1.0, 0.0);
	if (dot(hit_normal, direction) > 0.0) {
		hit_normal = -hit_normal;
	}
	float up_mask = smoothstep(-0.08, 0.42, hit_normal.y);

	vec3 color = texture(scene_color, SCREEN_UV).rgb;
	vec3 shallow_scatter = water_color.rgb;
	float absorption_strength = max(water_color.a, 0.0);
	float fog_strength = max(water_scatter_fog, 0.0);
	float visibility_m = max(water_optics.x, 0.5);
	float reflection_amt = clamp(water_optics.y, 0.0, 0.4);
	float caustic_strength = max(water_optics.w, 0.0);
	float shaft_strength = water_extra.w >= 0.0 ? water_extra.w : clamp(water_optics.y * 2.8 + 0.14, 0.0, 0.58);

	vec3 deep_scatter = water_deep.a >= 0.0 ? water_deep.rgb : shallow_scatter * vec3(0.20, 0.34, 0.45);
	float vertical_decay = water_deep.a >= 0.0 ? water_deep.a : 0.24;
	vec3 shaft_color = water_shaft.a > 0.0001 ? water_shaft.rgb : mix(shallow_scatter, vec3(0.92, 0.96, 0.96), 0.72);
	float caustic_scale = water_shaft.a > 0.0001 ? water_shaft.a : 0.72;
	vec3 extinction_rgb = (water_extinction.x + water_extinction.y + water_extinction.z) > 0.01
		? water_extinction.rgb
		: mix(vec3(1.85, 0.85, 1.15), vec3(2.95, 1.02, 0.52), clamp((shallow_scatter.b - shallow_scatter.r) * 1.6 + 0.5, 0.0, 1.0));
	float meniscus_strength = water_extinction.a;
	vec3 caustic_color = water_caustic_tint.a > 0.0001 ? water_caustic_tint.rgb : mix(shallow_scatter, vec3(0.96, 0.98, 0.96), 0.82);
	float shaft_decay = water_caustic_tint.a > 0.0001 ? water_caustic_tint.a : 0.28;
	vec3 light_tilt = water_light_tilt.w > 0.0001 ? water_light_tilt.xyz : vec3(0.24, 1.0, 0.14);
	float surface_glow = water_light_tilt.w > 0.0001 ? clamp(water_light_tilt.w, 0.01, 2.8) : 1.0;
	float light_mode = water_lighting_mode;
	vec4 light_focus = water_light_focus;
	float edge_caustics = clamp(water_contact.y, 0.0, 1.0);
	float glass_owns_meniscus = water_contact.z;

	vec3 d_m_dir = normalize(vec3(d.x * scale_x, d.y * scale_y, d.z * scale_z));
	vec3 light_dir_norm = normalize(light_tilt);
	float top_down = smoothstep(0.45, 0.86, abs(d_m_dir.y));
	float ray_cross = length(cross(d_m_dir, light_dir_norm));
	float shaft_view_mask = smoothstep(0.18, 0.72, ray_cross) * (1.0 - 0.90 * top_down);

	vec3 added_caustics = vec3(0.0);
	vec3 total_trans = vec3(1.0);
	vec3 total_scatter = vec3(0.0);
	float meniscus_blend = 0.0;
	vec3 meniscus_target = vec3(0.0);

	// 1) Shadow-occluded refractive wave-lens caustics (automatically darkens under reefs, arches & swimming fish!)
	if (hit_inside && caustic_strength > 0.001 && hit_m.y < dynamic_top_m - 0.015) {
		float below_surface = smoothstep(0.015, 0.24, dynamic_top_m - hit_m.y);
		if (up_mask * below_surface > 0.005) {
			float caustics_vis = eval_occluder_visibility(hit_m + vec3(0.0, 0.035, 0.0), light_dir_norm, occ_count, occ_cy, occ_hs);
			float shadow_mul = mix(0.05, 1.0, caustics_vis);
			float depth_below = max(0.0, dynamic_top_m - hit_m.y);
			vec2 proj_xz = hit_m.xz + (light_tilt.xz / max(light_tilt.y, 0.25)) * depth_below;
			float disp = 0.016 * exp(-depth_below * 0.26);
			float c_r = refractive_caustic(proj_xz + vec2(disp, 0.0), caustic_scale, depth_below, tank_clock, ripple_amt);
			float c_g = refractive_caustic(proj_xz, caustic_scale, depth_below, tank_clock, ripple_amt);
			float c_b = refractive_caustic(proj_xz - vec2(disp, 0.0), caustic_scale, depth_below, tank_clock, ripple_amt);
			vec3 c_rgb = vec3(c_r, c_g, c_b) * caustic_color;
			float depth_fade = exp(-depth_below * 0.14);
			float raw_pool = skylight_envelope(proj_xz, half_m.xz, light_mode, light_focus);
			float pool = mix(mix(raw_pool, max(raw_pool, 0.82), edge_caustics * 0.65), 0.94, top_down * 0.85);
			vec2 floor_edge = abs(hit_m.xz) / max(half_m.xz, vec2(0.1));
			float base_edge_soft = 1.0 - mix(0.12, 0.48, step(0.5, light_mode) * step(light_mode, 1.5)) * smoothstep(0.72, 1.0, max(floor_edge.x, floor_edge.y));
			float edge_soft = mix(base_edge_soft, 1.0, edge_caustics);
			float surface_boost = mix(0.45, 1.25, clamp(dot(color, vec3(0.3, 0.55, 0.15)) * 2.2, 0.0, 1.0));
			float top_caustic_atten = mix(1.0, 0.58, top_down);
			vec3 sand_bounce = mix(shallow_scatter, caustic_color, 0.58) * 0.09 * surface_glow * surface_boost * mix(0.35, 1.0, caustics_vis);
			added_caustics = (c_rgb * 0.62 * top_caustic_atten * shadow_mul + sand_bounce) * up_mask * below_surface * depth_fade * pool * edge_soft * caustic_strength * surface_boost;
		}
	}

	// 2) Distance-adaptive shadow-occluded midpoint volumetric god-rays + scatter fog
	//    Zero loop iterations when both fog & shafts are off; 6 steps for distant hall tanks, 10 for close-ups!
	if (wet_len >= 0.0005) {
		float seg_span = max(segment.y - segment.x, 0.0001);
		float wet_ratio = clamp(wet_len / seg_span, 0.0, 1.0);
		float sigma_t = 1.0 / visibility_m;
		vec3 step_ext = extinction_rgb * sigma_t * absorption_strength;

		vec3 tank_trans = vec3(1.0);
		vec3 tank_scatter = vec3(0.0);
		bool has_shafts = (shaft_strength > 0.001 && shaft_view_mask > 0.004);
		bool has_fog = (fog_strength > 0.001);

		if (has_shafts || has_fog) {
			int steps = (segment.x > 14.0) ? 6 : 10;
			float dt = seg_span / float(steps);
			float ds = dt * wet_ratio;
			vec3 step_trans = exp(-step_ext * ds);
			vec3 x_ext = step_ext * ds;
			vec3 integ_factor = mix(vec3(ds), (vec3(1.0) - step_trans) / max(step_ext, vec3(1e-5)), greaterThan(x_ext, vec3(1e-4)));

			float cos_phase = dot(d_m_dir, -light_dir_norm);
			float dual_hg = mix(hg_phase(cos_phase, 0.72), hg_phase(cos_phase, -0.45), 0.35);
			float mie_phase = clamp(0.55 + dual_hg * 3.4, 0.48, 2.25);

			for (int s = 0; s < 10; s++) {
				if (s >= steps) {
					break;
				}
				float t_s = segment.x + (float(s) + 0.5) * dt;
				if (dry_count > 0 && passage_contains_dry(origin + direction * t_s, dry_count, dry_profile, dry_a, dry_b)) {
					continue;
				}
				vec3 pos_local = p + d * t_s;
				vec3 pos_m = vec3(pos_local.x * scale_x, pos_local.y * scale_y, pos_local.z * scale_z);
				float h = clamp(pos_m.y / max(half_m.y, 0.1), 0.0, 1.0);
				float depth_below = max(0.0, half_m.y - pos_m.y);
				float step_vis = (occ_count > 0)
					? eval_occluder_visibility(pos_m, light_dir_norm, occ_count, occ_cy, occ_hs)
					: 1.0;

				vec3 local_scatter = vec3(0.0);
				if (has_fog) {
					float down_light = exp(-depth_below * vertical_decay) * mix(0.48, 1.0, step_vis);
					vec2 norm_xz = pos_m.xz / max(half_m.xz, vec2(0.1));
					float radial_glow;
					if (light_focus.w > 0.5) {
						vec2 df = (norm_xz - light_focus.xy) / max(light_focus.z, 0.30);
						radial_glow = mix(0.48, 1.10, exp(-dot(df, df) * 0.85));
					} else {
						float radial_spot = mix(0.44, 1.08, exp(-dot(norm_xz * vec2(0.80, 0.70), norm_xz * vec2(0.80, 0.70))));
						float radial_uniform = mix(0.92, 1.06, exp(-dot(norm_xz * vec2(0.45, 0.45), norm_xz * vec2(0.45, 0.45))));
						radial_glow = (light_mode < 0.5) ? radial_uniform : ((light_mode > 1.5) ? 0.92 : radial_spot);
					}
					float center_glow = mix(radial_glow, 0.90, top_down * 0.78);
					vec3 water_col = mix(deep_scatter, shallow_scatter, pow(h, 0.70));
					float pool_s = mix(skylight_envelope(pos_m.xz, half_m.xz, light_mode, light_focus), 0.84, top_down);
					float surface_halo = exp(-depth_below * 1.18) * 0.34 * surface_glow * pool_s * mix(1.0, 0.24, top_down) * mix(0.55, 1.0, step_vis);
					float lum_gain = mix(surface_glow, clamp(surface_glow, 0.10, 2.2), top_down * 0.35);
					local_scatter += (water_col * down_light * center_glow * lum_gain + shallow_scatter * surface_halo) * fog_strength * sigma_t * 1.18;
				}

				if (has_shafts) {
					vec2 surf_xz = pos_m.xz + (light_tilt.xz / max(light_tilt.y, 0.25)) * depth_below;
					float pad_x = (light_mode < 0.5 || light_focus.w > 0.5) ? 0.25 : min(1.4, half_m.x * 0.35);
					float pad_z = (light_mode < 0.5 || light_focus.w > 0.5) ? 0.20 : min(1.0, half_m.z * 0.35);
					float inside_top = smoothstep(half_m.x + 0.3, half_m.x - pad_x, abs(surf_xz.x))
									 * smoothstep(half_m.z + 0.2, half_m.z - pad_z, abs(surf_xz.y));
					float ray_val = shaft_pattern(surf_xz, half_m.xz, depth_below, tank_clock, top_down, light_mode, light_focus) * inside_top * step_vis;
					float ray_depth_fade = exp(-depth_below * shaft_decay) * smoothstep(0.06, 0.55, pos_m.y);
					float glass_clearance = smoothstep(0.15, 1.10, t_s - segment.x);
					local_scatter += shaft_color * ray_val * ray_depth_fade * glass_clearance * mie_phase * shaft_view_mask * shaft_strength * 0.26;
				}

				vec3 integ = local_scatter * integ_factor;
				tank_scatter += tank_trans * integ;
				tank_trans *= step_trans;
			}
		} else {
			tank_trans = exp(-step_ext * wet_len);
		}

		if (reflection_amt > 0.005) {
			vec3 entry_local_r = p + d * segment.x;
			vec3 entry_m_r = vec3(entry_local_r.x * scale_x, entry_local_r.y * scale_y, entry_local_r.z * scale_z);
			float top_hit = smoothstep(0.06, 0.0, abs(entry_m_r.y - dynamic_top_m));
			float fres_top = pow(1.0 - clamp(abs(d_m_dir.y), 0.0, 1.0), 2.4);
			float rip_wave = 0.75 + 0.25 * sin(entry_m_r.x * 5.2 + tank_clock * 2.2 + cos(entry_m_r.z * 4.6 - tank_clock * 1.8));
			float glass_fres = pow(1.0 - clamp(abs(d_m_dir.z), 0.0, 1.0), 3.0) * (1.0 - top_hit) * 0.35;
			tank_scatter += mix(shallow_scatter, shaft_color, 0.65) * reflection_amt * (top_hit * fres_top * rip_wave * 0.72 + glass_fres * 0.28);
		}

		total_scatter = tank_scatter;
		total_trans = tank_trans;

		// Legacy front-wall meniscus glow (only for legacy HallTank3D without ShellGlass)
		if (meniscus_strength > 0.005 && glass_owns_meniscus < 0.5) {
			vec3 entry_local = p + d * segment.x;
			vec3 entry_m = vec3(entry_local.x * scale_x, entry_local.y * scale_y, entry_local.z * scale_z);
			float at_side_wall = 1.0 - smoothstep(0.025, 0.08, abs(entry_m.y - dynamic_top_m) - 0.04);
			float dist_to_surf = abs(entry_m.y - dynamic_top_m);
			if (at_side_wall > 0.01 && dist_to_surf < 0.14) {
				float glass_band = exp(-pow(dist_to_surf / 0.024, 2.0));
				float top_line = exp(-pow((entry_m.y - dynamic_top_m) / 0.012, 2.0));
				float shimmer = 0.78 + 0.22 * sin(entry_m.x * 4.5 + tank_clock * 2.8 + cos(entry_m.z * 4.0 - tank_clock * 2.1));
				vec3 band_col = mix(shallow_scatter * 0.78, shaft_color * 1.18, top_line * 0.65 + 0.25) * shimmer * clamp(surface_glow, 0.4, 1.5);
				meniscus_blend = clamp((glass_band * 0.55 + top_line * 0.55) * meniscus_strength, 0.0, 0.86);
				meniscus_target = band_col;
			}
		}
	}

	vec3 added = added_caustics * total_trans + total_scatter;
	if (meniscus_blend > 0.001) {
		added = added * (1.0 - meniscus_blend) + meniscus_target * meniscus_blend;
	}
	ALBEDO = max(added, vec3(0.0));
	ALPHA = 1.0;
}
