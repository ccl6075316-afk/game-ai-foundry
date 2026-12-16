shader_type spatial;
// Per-Tank 3D Volume Box Pass 2 (render_priority = 124, blend_add):
// - Unlimited tanks via cull_front 3D box proxy (zero 8-tank cap, zero empty-floor overdraw)
// - Real 3D analytical shadow occlusion for BOTH caustics AND distance-adaptive 6/10-step IGN-jittered god-rays (reefs + live fish!)
// - Dual-lobe Henyey-Greenstein scattering, 2px edge-preserving depth normals, turbidity-damped caustics & submerged immersion veil.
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

// Real 3D per-light custom rig (0..6 lamps in slab-local meters)
uniform int custom_light_count = 0;
uniform vec4 custom_light_pos[6];
uniform vec4 custom_light_dir[6];
uniform vec4 custom_light_col[6];
uniform vec4 custom_light_cone[6];

uniform int dry_count = 0;
uniform vec4 dry_profile = vec4(2.4, 2.35, 1.0, 0.35);
uniform vec4 dry_a[48];
uniform vec4 dry_b[48];

#include "res://scripts/aquarium/water_shaders/WaterVolumeBoxCommon.gdshaderinc"

// Analytical 3D per-light volumetric illumination in slab-local meters (spot cone / point orb / area wash / directional beam)
vec3 eval_custom_water_lights(vec3 p_m, vec3 view_dir) {
	vec3 sum = vec3(0.0);
	for (int i = 0; i < 6; i++) {
		if (i >= custom_light_count) {
			break;
		}
		float energy = custom_light_col[i].w;
		if (energy <= 0.001) {
			continue;
		}
		float ltype = custom_light_pos[i].w;
		vec3 fwd = normalize(custom_light_dir[i].xyz);
		vec3 to_light;
		float atten = 1.0;
		if (ltype > 2.5) {
			to_light = -fwd;
		} else {
			vec3 delta = custom_light_pos[i].xyz - p_m;
			float d = length(delta);
			to_light = delta / max(d, 0.001);
			float range_m = max(custom_light_dir[i].w, 1.0);
			atten = pow(clamp(1.0 - d / range_m, 0.0, 1.0), max(custom_light_cone[i].z, 0.25));
			if (ltype < 0.5 || (ltype > 1.5 && ltype < 2.5)) {
				float cos_a = dot(-to_light, fwd);
				float cone = smoothstep(custom_light_cone[i].x, custom_light_cone[i].y, cos_a);
				atten *= (ltype < 0.5) ? pow(cone, 1.35) : cone;
			}
		}
		if (atten <= 0.001) {
			continue;
		}
		float phase = mix(0.68, 1.38, clamp(dot(view_dir, -to_light) * 0.5 + 0.5, 0.0, 1.0));
		sum += custom_light_col[i].rgb * (energy * atten * phase);
	}
	return sum;
}

// Analytical 3D oriented-ellipsoid shadow occlusion along overhead light ray `l_dir` (reads uniforms directly — zero by-value array copy on Metal!).
float eval_occluder_visibility(vec3 pos_m, vec3 l_dir) {
	if (occ_count <= 0) {
		return 1.0;
	}
	float vis = 1.0;
	for (int k = 0; k < 24; k++) {
		if (k >= occ_count) {
			break;
		}
		vec4 cy = occ_cy[k];
		vec4 hs = occ_hs[k];
		if (pos_m.y > cy.y + hs.y * 1.05) {
			continue;
		}
		vec3 rel = pos_m - cy.xyz;
		float c = cos(cy.w);
		float s = sin(cy.w);
		vec3 rl = vec3(c * rel.x - s * rel.z, rel.y, s * rel.x + c * rel.z);
		vec3 dl = vec3(c * l_dir.x - s * l_dir.z, l_dir.y, s * l_dir.x + c * l_dir.z);
		vec3 inv_h = 1.0 / max(hs.xyz, vec3(0.05));
		vec3 q = rl * inv_h;
		vec3 v = dl * inv_h;
		float vv = max(dot(v, v), 1e-5);
		float t_hit = -dot(q, v) / vv;
		if (t_hit <= 0.02) {
			continue;
		}
		vec3 closest = q + v * t_hit;
		float dist = length(closest);
		float dist_m = t_hit * length(l_dir);
		float pen = clamp(hs.w + dist_m * 0.09, 0.14, 0.78);
		float below_fade = smoothstep(0.02, 0.40, t_hit);
		float occ = smoothstep(0.76 - pen * 0.45, 1.04 + pen * 0.55, dist);
		vis = min(vis, mix(1.0, occ, below_fade));
		if (vis < 0.05) {
			return 0.05;
		}
	}
	return vis;
}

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
		float spot = exp(-dot(d, d) * 1.05);
		return clamp(0.18 + spot * 1.02, 0.16, 1.18);
	}
	if (light_mode < 0.5) {
		float edge_x = 1.0 - 0.14 * smoothstep(0.78, 1.02, abs(nxz.x));
		float edge_z = 1.0 - 0.12 * smoothstep(0.78, 1.02, abs(nxz.y));
		return clamp(edge_x * edge_z * 1.04, 0.80, 1.12);
	}
	if (light_mode > 1.5) {
		return 0.88;
	}
	float edge_x = 1.0 - smoothstep(0.48, 1.00, abs(nxz.x));
	float edge_z = 1.0 - smoothstep(0.48, 1.00, abs(nxz.y));
	return clamp(0.18 + edge_x * edge_z * 0.96, 0.16, 1.14);
}

float shaft_pattern(vec2 surf_xz_m, vec2 half_xz_m, float t, float top_down, float light_mode, vec4 light_focus) {
	// Organic aperiodic volumetric sunbeams driven by low-frequency filtered wave-lens `caustics_tex`
	// projected from a high overhead gallery skylight — ZERO periodic sine dot-grids or parallel lamp tubes!
	mat2 rot37 = mat2(vec2(0.7986, -0.6018), vec2(0.6018, 0.7986));
	vec2 uv_a = surf_xz_m * 0.085 + vec2(-t * 0.012, t * 0.009);
	vec2 uv_b = (rot37 * surf_xz_m) * 0.135 + vec2(t * 0.014, t * 0.010);
	float c_a = textureLod(caustics_tex, uv_a, 3.2).g;
	float c_b = textureLod(caustics_tex, uv_b, 2.9).b;
	float organic = clamp(c_a * 0.58 + c_b * 0.42 + c_a * c_b * 0.35, 0.0, 1.0);
	float sharpness = (light_focus.w > 0.5) ? mix(2.20, 1.50, smoothstep(0.45, 1.35, light_focus.z)) : ((light_mode < 0.5) ? 1.60 : ((light_mode > 1.5) ? 1.40 : 2.30));
	float broad = pow(smoothstep(0.14, 0.94, organic), sharpness);

	float env = mix(skylight_envelope(surf_xz_m, half_xz_m, light_mode, light_focus), 0.88, top_down);
	return broad * 1.45 * env;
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
	bool hit_inside = inside_water_shape_single(hit_local, dynamic_top_local, shape_kind, half_m.xz, water_radii, 0.04) && !passage_contains_dry(hit);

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

	vec3 color_raw = texture(scene_color, SCREEN_UV).rgb;
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		vec3 color = pow(max(color_raw, vec3(1e-5)), vec3(0.4545));
		vec3 shallow_scatter = pow(max(water_color.rgb, vec3(1e-5)), vec3(2.2));
	#else
		vec3 color = color_raw;
		vec3 shallow_scatter = water_color.rgb;
	#endif
	float absorption_strength = max(water_color.a, 0.0);
	float fog_strength = max(water_scatter_fog, 0.0);
	float visibility_m = max(water_optics.x, 0.5);
	float reflection_amt = clamp(water_optics.y, 0.0, 0.4);
	float caustic_strength = max(water_optics.w, 0.0);
	float shaft_strength = water_extra.w >= 0.0 ? water_extra.w : clamp(water_optics.y * 2.8 + 0.14, 0.0, 0.58);

	vec3 raw_deep = water_deep.a >= 0.0 ? water_deep.rgb : water_color.rgb * vec3(0.20, 0.34, 0.45);
	float vertical_decay = water_deep.a >= 0.0 ? water_deep.a : 0.24;
	vec3 raw_shaft = water_shaft.a > 0.0001 ? water_shaft.rgb : mix(water_color.rgb, vec3(0.92, 0.96, 0.96), 0.72);
	float caustic_scale = water_shaft.a > 0.0001 ? water_shaft.a : 0.72;
	vec3 extinction_rgb = (water_extinction.x + water_extinction.y + water_extinction.z) > 0.01
		? water_extinction.rgb
		: mix(vec3(1.85, 0.85, 1.15), vec3(2.95, 1.02, 0.52), clamp((water_color.b - water_color.r) * 1.6 + 0.5, 0.0, 1.0));
	float meniscus_strength = water_extinction.a;
	vec3 raw_caustic = water_caustic_tint.a > 0.0001 ? water_caustic_tint.rgb : mix(water_color.rgb, vec3(0.96, 0.98, 0.96), 0.82);
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		vec3 deep_scatter = pow(max(raw_deep, vec3(1e-5)), vec3(2.2));
		vec3 shaft_color = pow(max(raw_shaft, vec3(1e-5)), vec3(2.2));
		vec3 caustic_color = pow(max(raw_caustic, vec3(1e-5)), vec3(2.2));
	#else
		vec3 deep_scatter = raw_deep;
		vec3 shaft_color = raw_shaft;
		vec3 caustic_color = raw_caustic;
	#endif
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
			float caustics_vis = eval_occluder_visibility(hit_m + vec3(0.0, 0.035, 0.0), light_dir_norm);
			float shadow_mul = mix(0.05, 1.0, caustics_vis);
			float depth_below = max(0.0, dynamic_top_m - hit_m.y);
			vec2 proj_xz = hit_m.xz + (light_tilt.xz / max(light_tilt.y, 0.25)) * depth_below;
			float disp = 0.016 * exp(-depth_below * 0.26);
			float c_r = refractive_caustic(proj_xz + vec2(disp, 0.0), caustic_scale, depth_below, tank_clock, ripple_amt);
			float c_g = refractive_caustic(proj_xz, caustic_scale, depth_below, tank_clock, ripple_amt);
			float c_b = refractive_caustic(proj_xz - vec2(disp, 0.0), caustic_scale, depth_below, tank_clock, ripple_amt);
			vec3 c_rgb = vec3(c_r, c_g, c_b) * caustic_color;
			// Murky/turbid water diffuses overhead sunlight so sharp bottom caustics vanish cleanly at depth!
			float turbidity_fade = exp(-depth_below * (fog_strength / visibility_m) * 3.4);
			float depth_fade = exp(-depth_below * 0.16) * turbidity_fade;
			float raw_pool = skylight_envelope(proj_xz, half_m.xz, light_mode, light_focus);
			float pool = mix(mix(raw_pool, max(raw_pool, 0.82), edge_caustics * 0.65), 0.94, top_down * 0.85);
			vec2 floor_edge = abs(hit_m.xz) / max(half_m.xz, vec2(0.1));
			float base_edge_soft = 1.0 - mix(0.12, 0.48, step(0.5, light_mode) * step(light_mode, 1.5)) * smoothstep(0.72, 1.0, max(floor_edge.x, floor_edge.y));
			float edge_soft = mix(base_edge_soft, 1.0, edge_caustics);
			float surface_boost = mix(0.42, 1.15, clamp(dot(color, vec3(0.3, 0.55, 0.15)) * 2.2, 0.0, 1.0));
			float top_caustic_atten = mix(1.0, 0.54, top_down);
			vec3 sand_bounce = mix(shallow_scatter, caustic_color, 0.58) * 0.055 * surface_glow * surface_boost * mix(0.35, 1.0, caustics_vis);
			if (custom_light_count > 0) {
				vec3 hit_lit = eval_custom_water_lights(hit_m, d_m_dir);
				added_caustics = (c_rgb * 0.48 * top_caustic_atten * shadow_mul + vec3(0.06) * surface_boost) * hit_lit * up_mask * below_surface * depth_fade * caustic_strength * surface_boost;
			} else {
				added_caustics = (c_rgb * 0.42 * top_caustic_atten * shadow_mul + sand_bounce) * up_mask * below_surface * depth_fade * pool * edge_soft * caustic_strength * surface_boost;
			}
		}
	}

	// 2) Distance-adaptive shadow-occluded IGN-jittered volumetric god-rays + scatter fog
	//    Zero loop iterations when both fog & shafts are off; 6 steps for distant hall tanks, 10 for close-ups!
	float sigma_t = 1.0 / visibility_m;
	bool has_fog = (fog_strength > 0.001);
	if (wet_len >= 0.0005) {
		float seg_span = max(segment.y - segment.x, 0.0001);
		float wet_ratio = clamp(wet_len / seg_span, 0.0, 1.0);
		// Match Pass 1 (Mul) asymptotic far-distance compression for giant whale pools
		float eff_wet = wet_len / (1.0 + wet_len * 0.055);
		float wet_compress = eff_wet / max(wet_len, 0.0001);
		vec3 step_ext = extinction_rgb * sigma_t * absorption_strength + vec3(fog_strength * sigma_t * 0.85);

		vec3 tank_trans = vec3(1.0);
		vec3 tank_scatter = vec3(0.0);
		bool has_shafts = (shaft_strength > 0.001 && shaft_view_mask > 0.004);

		if (has_shafts || has_fog || custom_light_count > 0) {
			int steps = (segment.x > 14.0) ? 6 : 10;
			float dt = seg_span / float(steps);
			// When dry_count > 0, dry steps are already skipped inside the loop — never double-count wet_ratio!
			float ds = ((dry_count > 0) ? dt : (dt * wet_ratio)) * wet_compress;
			vec3 step_trans = exp(-step_ext * ds);
			vec3 x_ext = step_ext * ds;
			vec3 integ_factor = mix(vec3(ds), (vec3(1.0) - step_trans) / max(step_ext, vec3(1e-5)), greaterThan(x_ext, vec3(1e-4)));

			float cos_phase = dot(d_m_dir, -light_dir_norm);
			float dual_hg = mix(hg_phase(cos_phase, 0.72), hg_phase(cos_phase, -0.45), 0.35);
			float mie_phase = clamp(0.55 + dual_hg * 3.4, 0.48, 2.25);

			// Per-pixel Interleaved Gradient Noise (IGN) ray-march jitter eliminates 10-step horizontal banding at 0 texture cost!
			float ign_jitter = fract(52.9829189 * fract(dot(FRAGCOORD.xy, vec2(0.06711056, 0.00583715))));

			for (int s = 0; s < 10; s++) {
				if (s >= steps) {
					break;
				}
				float t_s = segment.x + (float(s) + ign_jitter) * dt;
				if (dry_count > 0 && passage_contains_dry(origin + direction * t_s)) {
					continue;
				}
				vec3 pos_local = p + d * t_s;
				vec3 pos_m = vec3(pos_local.x * scale_x, pos_local.y * scale_y, pos_local.z * scale_z);
				float h = clamp(pos_m.y / max(half_m.y, 0.1), 0.0, 1.0);
				float depth_below = max(0.0, half_m.y - pos_m.y);
				float step_vis = (occ_count > 0)
					? eval_occluder_visibility(pos_m, light_dir_norm)
					: 1.0;

				vec3 local_scatter = vec3(0.0);
				vec3 beam_lit = (custom_light_count > 0) ? eval_custom_water_lights(pos_m, d_m_dir) : vec3(0.0);
				if (has_fog) {
					// High vertical_decay presets (blackwater / murky estuary / deep ocean) get true photographic
					// top-lit luminous canopy fading into deep shadowy bottom water, while clear bright tanks stay uniform!
					float vd_contrast = smoothstep(0.14, 0.56, vertical_decay);
					float down_floor = mix(0.62, 0.24, vd_contrast);
					float down_light = mix(down_floor, 1.0, exp(-depth_below * vertical_decay)) * mix(0.58, 1.0, step_vis);
					vec2 norm_xz = pos_m.xz / max(half_m.xz, vec2(0.1));
					float radial_glow;
					if (light_focus.w > 0.5) {
						vec2 df = (norm_xz - light_focus.xy) / max(light_focus.z, 0.30);
						radial_glow = mix(0.80, 1.06, exp(-dot(df, df) * 0.72));
					} else {
						float radial_spot = mix(0.76, 1.06, exp(-dot(norm_xz * vec2(0.72, 0.64), norm_xz * vec2(0.72, 0.64))));
						float radial_uniform = mix(0.96, 1.04, exp(-dot(norm_xz * vec2(0.45, 0.45), norm_xz * vec2(0.45, 0.45))));
						radial_glow = (light_mode < 0.5) ? radial_uniform : ((light_mode > 1.5) ? 0.96 : radial_spot);
					}
					float center_glow = mix(radial_glow, 0.95, top_down * 0.78);
					vec3 water_col = mix(max(deep_scatter, shallow_scatter * mix(0.42, 0.16, vd_contrast)), shallow_scatter, pow(h, mix(0.46, 0.80, vd_contrast)));
					float pool_s = mix(skylight_envelope(pos_m.xz, half_m.xz, light_mode, light_focus), 0.90, top_down);
					float halo_decay = mix(1.18, 0.82, vd_contrast);
					float halo_gain = mix(0.24, 0.56, vd_contrast);
					float surface_halo = (custom_light_count > 0) ? 0.0 : (exp(-depth_below * halo_decay) * smoothstep(0.02, 0.24, depth_below) * halo_gain * surface_glow * pool_s * mix(1.0, 0.24, top_down) * mix(0.55, 1.0, step_vis));
					float lum_gain = mix(surface_glow, clamp(surface_glow, 0.10, 2.2), top_down * 0.35);
					local_scatter += (water_col * down_light * center_glow * lum_gain + shallow_scatter * surface_halo) * fog_strength * sigma_t * 1.14;
				}
				if (custom_light_count > 0) {
					float beam_turb = max(fog_strength, 0.18) * sigma_t;
					local_scatter += beam_lit * mix(shallow_scatter, vec3(1.0), 0.52) * beam_turb * 0.44 * mix(0.32, 1.0, step_vis);
				}

				if (has_shafts) {
					vec2 surf_xz = pos_m.xz + (light_tilt.xz / max(light_tilt.y, 0.25)) * depth_below;
					float pad_x = (light_mode < 0.5 || light_focus.w > 0.5) ? 0.08 : min(0.95, half_m.x * 0.24);
					float pad_z = (light_mode < 0.5 || light_focus.w > 0.5) ? 0.08 : min(0.70, half_m.z * 0.24);
					float inside_top = smoothstep(half_m.x + 0.35, half_m.x - pad_x, abs(surf_xz.x))
									 * smoothstep(half_m.z + 0.25, half_m.z - pad_z, abs(surf_xz.y));
					float ray_val = shaft_pattern(surf_xz, half_m.xz, tank_clock, top_down, light_mode, light_focus) * inside_top * step_vis;
					if (custom_light_count > 0) {
						float beam_luma = clamp(dot(beam_lit, vec3(0.30, 0.58, 0.12)) * 0.90, 0.0, 2.6);
						ray_val *= beam_luma;
					}
					// Smooth underwater entry fade (scaled cleanly for shallow/nano tanks!) so volumetric beams never stamp on the surface
					float entry_lo = min(0.22, half_m.y * 0.12);
					float entry_hi = min(1.35, max(entry_lo + 0.08, half_m.y * 0.55));
					float surface_entry_fade = smoothstep(entry_lo, entry_hi, depth_below);
					float ray_depth_fade = exp(-depth_below * shaft_decay) * surface_entry_fade * smoothstep(0.0, 0.20, pos_m.y);
					float glass_clearance = smoothstep(0.04, 0.52, t_s - segment.x);
					local_scatter += shaft_color * ray_val * ray_depth_fade * glass_clearance * mie_phase * shaft_view_mask * shaft_strength * 0.26;
				}

				vec3 integ = local_scatter * integ_factor;
				tank_scatter += tank_trans * integ;
				tank_trans *= step_trans;
			}
		} else {
			tank_trans = exp(-step_ext * eff_wet);
		}

		// Legacy surface sheen (only for legacy HallTank3D without ShellGlass 3D water cap)
		if (reflection_amt > 0.005 && glass_owns_meniscus < 0.5) {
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

	// First-leg submerged immersion scatter veil (runs OUTSIDE wet_len >= 0.0005 so zero-thickness front sand faces stay seamless!):
	// replaces direct light lost to downward particulate turbidity with soft suspended-silt scatter (zero when scatter_fog == 0!).
	if (hit_inside && has_fog && hit_m.y < dynamic_top_m) {
		float hit_depth = max(0.0, dynamic_top_m - hit_m.y);
		float near_glass_w = exp(-wet_len * 0.50);
		float sigma_s = fog_strength * sigma_t;
		float vd_c = smoothstep(0.14, 0.56, vertical_decay);
		float down_veil = (1.0 - exp(-hit_depth * sigma_s * 1.45)) * near_glass_w;
		vec3 veil_col = mix(max(deep_scatter, shallow_scatter * mix(0.44, 0.16, vd_c)), shallow_scatter, mix(0.48, 0.22, vd_c));
		total_scatter += veil_col * down_veil * clamp(surface_glow, 0.12, 1.8) * mix(0.72, 0.52, vd_c);
	}

	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		// Match Pass 1 linear transmittance & calibrate linear HDR additive gain for ACES/Filmic tone mapping
		vec3 lin_trans = pow(max(clamp(total_trans, vec3(0.0), vec3(1.0)), vec3(1e-5)), vec3(2.2));
		vec3 added = added_caustics * lin_trans * 0.48 + total_scatter * 0.62;
	#else
		vec3 added = added_caustics * total_trans + total_scatter;
	#endif
	if (meniscus_blend > 0.001) {
		added = added * (1.0 - meniscus_blend) + meniscus_target * meniscus_blend;
	}
	ALBEDO = max(added, vec3(0.0));
	ALPHA = 1.0;
}
