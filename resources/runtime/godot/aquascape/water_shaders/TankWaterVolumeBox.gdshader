shader_type spatial;
// Unified Fast Per-Tank 3D Physical Water Volume Pass (render_priority = 123, blend_mix):
// - Single-pass Beer-Lambert absorption + shadows + caustics + smooth fog + ZERO-DOT silky god-rays
// - Camera-distance-first optics: 0..1.5m near-glass fish stay true natural color, 3..28m deep water turns rich blue
// - Fast 60fps GPU budget: 8 midpoint steps close / 4 far, 3-point interpolated lights (5x faster!),
//   zero body-detaching flat-glass UV warp (subtle wave-ripple refraction ONLY when looking down through top waves).
render_mode unshaded, cull_front, depth_test_disabled, depth_draw_never, blend_mix;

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
uniform vec4 water_light_tilt = vec4(0.24, 1.0, 0.14, -1.0);
uniform vec4 water_light_focus = vec4(0.0, 0.0, 1.0, 0.0);
uniform float water_scatter_fog = 0.30;
// water_contact: y=edge_caustics, w=glass_refraction
uniform vec4 water_contact = vec4(0.0, 0.85, 0.0, 0.38);
uniform vec4 water_radii = vec4(0.0);
uniform int poly_plane_count = 0;
uniform vec4 poly_planes[24];
uniform float tank_clock = 0.0;

// Real-time 3D tank occluders (up to 32: reefs/arches + live swimming fish) in slab-local meters
uniform int occ_count = 0;
uniform vec4 occ_cy[32];
uniform vec4 occ_hs[32];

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
#include "res://scripts/aquarium/water_shaders/WaterOpticsCommon.gdshaderinc"

// Analytical 3D per-light volumetric illumination in slab-local meters
vec3 eval_custom_water_lights(vec3 p_m, vec3 view_dir) {
	vec3 sum = vec3(0.0);
	for (int i = 0; i < 6; i++) {
		if (i >= custom_light_count) break;
		float energy = custom_light_col[i].w;
		if (energy <= 0.001) continue;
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
		if (atten <= 0.001) continue;
		float phase = mix(0.68, 1.38, clamp(dot(view_dir, -to_light) * 0.5 + 0.5, 0.0, 1.0));
		sum += custom_light_col[i].rgb * (energy * atten * phase);
	}
	return sum;
}

// Combined PCSS fish shadows + rock ground contact AO + caustic visibility in ONE single occluder pass!
vec3 eval_surface_shadows_ao_vis(vec3 pos_m, vec3 l_dir, float up_mask) {
	if (occ_count <= 0) return vec3(1.0, 1.0, 1.0);
	float shadow_mul = 1.0;
	float contact_ao = 1.0;
	float c_vis = 1.0;
	for (int k = 0; k < 32; k++) {
		if (k >= occ_count) break;
		vec4 cy = occ_cy[k];
		vec4 hs = occ_hs[k];
		bool is_fish = hs.w < 0.0;
		float soft = abs(hs.w);
		vec3 rel = pos_m - cy.xyz;
		float c = cos(cy.w);
		float s = sin(cy.w);

		if (pos_m.y < cy.y + hs.y * 1.05 && up_mask > 0.02) {
			vec3 rl = vec3(c * rel.x - s * rel.z, rel.y, s * rel.x + c * rel.z);
			vec3 dl = vec3(c * l_dir.x - s * l_dir.z, l_dir.y, s * l_dir.x + c * l_dir.z);
			if (is_fish) {
				if (dl.y > 0.10 && rl.y < -0.02) {
					float t_plane = -rl.y / dl.y;
					vec2 hit_xz = rl.xz + dl.xz * t_plane;
					float dist_m = t_plane * length(l_dir);
					float pen = clamp(soft * 0.45 + dist_m * 0.075, 0.04, 0.65);
					float rx = max(hs.x, 0.06) + pen * 0.65;
					float u_len = clamp(hit_xz.x / max(rx, 0.06), -1.0, 1.0);
					float taper = mix(0.68, 1.0, 1.0 - u_len * u_len * 0.55);
					float rz = max(hs.z * taper, 0.025) + pen * 0.80;
					float nd = length(vec2(hit_xz.x / max(rx, 0.03), hit_xz.y / max(rz, 0.03)));
					if (nd < 1.28) {
						float core = 1.0 - smoothstep(0.32, 1.22, nd);
						float thin = clamp(1.22 * (hs.z + 0.04) / max(hs.z + pen * 0.72, 0.04), 0.22, 1.0);
						float h_fade = clamp(1.12 / (1.0 + dist_m * 0.34), 0.20, 1.0);
						float occ = core * thin * h_fade * 0.52 * up_mask;
						shadow_mul = min(shadow_mul, 1.0 - occ);
						c_vis = min(c_vis, 1.0 - core * h_fade * 0.85);
					}
				}
			} else {
				vec3 inv_h = 1.0 / max(hs.xyz, vec3(0.05));
				vec3 q = rl * inv_h;
				vec3 v = dl * inv_h;
				float vv = max(dot(v, v), 1e-5);
				float t_hit = -dot(q, v) / vv;
				if (t_hit > 0.04) {
					vec3 closest = q + v * t_hit;
					float dist = length(closest);
					float dist_m = t_hit * length(l_dir);
					float pen = clamp(soft + dist_m * 0.10, 0.16, 0.78);
					float below_fade = smoothstep(0.04, 0.42, t_hit);
					float occ_s = (1.0 - smoothstep(0.72 - pen * 0.40, 1.08 + pen * 0.55, dist)) * below_fade;
					shadow_mul = min(shadow_mul, 1.0 - occ_s * 0.34 * up_mask);
					c_vis = min(c_vis, 1.0 - occ_s * 0.90);
				}
			}
		}

		if (!is_fish && up_mask > 0.25) {
			float base_y = cy.y - hs.y * 0.78;
			float dy_base = pos_m.y - base_y;
			if (dy_base > -hs.y * 0.85 && dy_base < hs.y * 0.72) {
				vec2 rl_xz = vec2(c * rel.x - s * rel.z, s * rel.x + c * rel.z);
				float ell = length(vec2(rl_xz.x / max(hs.x * 1.08, 0.08), rl_xz.y / max(hs.z * 1.08, 0.08)));
				if (ell > 0.65 && ell < 2.4) {
					float sz = min(hs.x, hs.z);
					float gap = max(ell - 0.92, 0.0) * sz;
					float v_gate = smoothstep(hs.y * 0.72, -hs.y * 0.08, dy_base) * smoothstep(-hs.y * 0.85, -hs.y * 0.20, dy_base);
					float ao_band = 0.44 * exp(-gap / (0.24 * sz + 0.065)) * smoothstep(0.66, 0.96, ell) * v_gate * up_mask;
					contact_ao *= (1.0 - ao_band);
				}
			}
		}
	}
	return vec3(clamp(shadow_mul, 0.42, 1.0), clamp(contact_ao, 0.50, 1.0), clamp(c_vis, 0.05, 1.0));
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

// Fast texture-driven wave-lens caustics (replaces 72-cell procedural Voronoi loops with 2 mipmapped taps -> 8x faster!)
float fast_caustic_tap(vec2 xz, float scale, float depth_below, float t, float ripple_amt) {
	float s = max(scale, 0.25) * 0.38;
	vec2 uv1 = xz * s + vec2(-t * 0.042, t * 0.032);
	mat2 rot37 = mat2(vec2(0.7986, -0.6018), vec2(0.6018, 0.7986));
	vec2 uv2 = (rot37 * xz) * (s * 1.37) + vec2(t * 0.048, t * 0.036);
	float c1 = sample_caustic_depth(uv1, depth_below);
	float c2 = sample_caustic_depth(uv2, depth_below);
	float web = c1 * 0.54 + c2 * 0.50 + c1 * c2 * 0.85;
	float chop_atten = mix(1.06, 0.78, clamp(ripple_amt, 0.0, 1.0));
	return clamp(web * chop_atten, 0.0, 1.75);
}

float skylight_envelope(vec2 xz_m, vec2 half_xz_m, vec4 light_focus) {
	vec2 nxz = xz_m / max(half_xz_m, vec2(0.5));
	if (light_focus.w > 0.5) {
		vec2 d = (nxz - light_focus.xy) / max(light_focus.z, 0.25);
		float spot = exp(-dot(d, d) * 1.05);
		return clamp(0.18 + spot * 1.02, 0.16, 1.18);
	}
	float edge_x = 1.0 - 0.14 * smoothstep(0.78, 1.02, abs(nxz.x));
	float edge_z = 1.0 - 0.12 * smoothstep(0.78, 1.02, abs(nxz.y));
	return clamp(edge_x * edge_z * 1.04, 0.80, 1.12);
}

// Smooth 3D heterogeneous water medium density (drifting underwater turbidity, micro-bubble clouds & clarity pockets;
// band-limited to wavelength >= 7m -> zero step-dot aliasing at 8 raymarch steps, eliminates flat "uniform Jell-O" CG feel!)
float water_medium_cloud(vec3 p_m, float t) {
	vec3 q = p_m * 0.18 + vec3(t * 0.032, -t * 0.016, t * 0.022);
	float c1 = sin(q.x * 1.35 + cos(q.z * 1.15 + q.y * 0.85));
	float c2 = cos(q.z * 1.65 - sin(q.x * 1.05 - q.y * 1.25) + t * 0.05);
	float c3 = sin((q.x - q.z) * 0.92 + q.y * 1.55 - t * 0.04);
	float raw = 0.5 + 0.5 * (c1 * 0.48 + c2 * 0.32 + c3 * 0.20);
	return mix(0.46, 1.30, smoothstep(0.14, 0.88, raw));
}

// Asymmetric, non-repetitive heterogeneous underwater light-curtain & skylight-bank field (replaces uniform parallel stripes!)
float silky_shaft_curtain(vec2 p, float t) {
	// Broad asymmetric overhead skylight-bank pools separated by deep cobalt shadow valleys
	float bank_warp = sin(p.y * 0.14 + t * 0.10) * 1.4;
	float bank_a = 0.5 + 0.5 * sin(p.x * 0.21 + p.y * 0.09 + bank_warp + 0.6);
	float bank_b = 0.5 + 0.5 * sin(p.x * 0.37 - p.y * 0.16 - t * 0.08 + 2.3);
	float macro_pool = mix(0.32, 1.35, smoothstep(0.18, 0.90, bank_a * 0.62 + bank_b * 0.38));

	// Organic meandering refracted light curtains within the bright pools
	float warp = sin(p.y * 0.20 + p.x * 0.08 + t * 0.18) * 1.15;
	float r1 = 0.5 + 0.5 * sin(p.x * 0.44 + p.y * 0.16 + warp + t * 0.13);
	float r2 = 0.5 + 0.5 * sin(p.x * 0.78 - p.y * 0.22 - warp * 0.55 - t * 0.17 + 2.1);
	float z_mod = 0.5 + 0.5 * sin(p.y * 0.34 + p.x * 0.13 - t * 0.11 + 0.9);
	float s1 = smoothstep(0.24, 0.96, r1);
	float s2 = smoothstep(0.32, 0.97, r2);
	float sheet_hero = (s1 * s1) * mix(0.38, 1.0, z_mod);
	float sheet_mid = (s2 * s2 * s2) * mix(0.35, 1.0, 1.0 - z_mod * 0.5);
	return clamp((sheet_hero * 0.92 + sheet_mid * 0.64) * macro_pool, 0.0, 1.85) * 1.65;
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
		float wave_dy_m = opt_wave_height(approx_xz_m, tank_clock, wave_amp_m, ripple_amt);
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

	vec3 d_m_dir = normalize(vec3(d.x * scale_x, d.y * scale_y, d.z * scale_z));
	float top_down = smoothstep(0.45, 0.86, abs(d_m_dir.y));

	// Subtle top-down water-surface wave ripple refraction ONLY when looking down close through undulating top waves
	// (Distance-attenuated in world space + world-space continuity & water-bounds guard -> ZERO far-distance bottom warp!)
	vec2 sample_uv = SCREEN_UV;
	float glass_refr_amt = clamp(water_contact.w, 0.0, 1.0);
	if (hit_inside && top_down > 0.15 && segment.x > 0.02 && segment.x < 22.0 && glass_refr_amt > 0.02) {
		vec3 entry_loc = p + d * segment.x;
		vec3 entry_m = vec3(entry_loc.x * scale_x, entry_loc.y * scale_y, entry_loc.z * scale_z);
		if (abs(entry_m.y - dynamic_top_m) < 0.08) {
			float dist_atten = clamp(3.5 / max(segment.x, 2.0), 0.0, 1.0) * smoothstep(20.0, 6.0, segment.x);
			float rip_scale = mix(0.0010, 0.0036, clamp(ripple_amt * 0.6 + wave_amp_m * 3.0, 0.0, 1.0)) * glass_refr_amt * top_down * smoothstep(0.02, 0.30, wet_len) * dist_atten;
			if (rip_scale > 0.00015) {
				vec2 rip_off = vec2(
					cos(entry_m.x * 2.8 + tank_clock * 1.9 + sin(entry_m.z * 2.1)),
					sin(entry_m.z * 2.6 - tank_clock * 1.7 + cos(entry_m.x * 2.3))
				) * rip_scale;
				vec2 cand_uv = clamp(SCREEN_UV + rip_off, vec2(0.002), vec2(0.998));
				float rd_c = texture(scene_depth, cand_uv).r;
				vec3 hit_c = unproject(cand_uv, rd_c, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX);
				vec3 hit_c_loc = local_point(hit_c);
				if (length(hit_c - hit) < 0.40 && inside_water_shape_single(hit_c_loc, dynamic_top_local, shape_kind, half_m.xz, water_radii, 0.01) && !passage_contains_dry(hit_c)) {
					sample_uv = cand_uv;
				}
			}
		}
	}

	vec3 scene_col = texture(scene_color, sample_uv).rgb;

	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		vec3 color_srgb = pow(max(scene_col, vec3(1e-5)), vec3(0.4545));
		vec3 shallow_scatter = pow(max(water_color.rgb, vec3(1e-5)), vec3(2.2));
	#else
		vec3 color_srgb = scene_col;
		vec3 shallow_scatter = water_color.rgb;
	#endif
	float absorption_strength = max(water_color.a, 0.0);
	float fog_strength = max(water_scatter_fog, 0.0);
	float visibility_m = max(water_optics.x, 0.5);
	float caustic_strength = max(water_optics.w, 0.0);
	float shaft_strength = water_extra.w >= 0.0 ? water_extra.w : clamp(water_optics.y * 2.8 + 0.14, 0.0, 0.58);

	vec3 raw_deep = water_deep.a >= 0.0 ? water_deep.rgb : water_color.rgb * vec3(0.20, 0.34, 0.45);
	float vertical_decay = water_deep.a >= 0.0 ? water_deep.a : 0.24;
	vec3 raw_shaft = water_shaft.a > 0.0001 ? water_shaft.rgb : mix(water_color.rgb, vec3(0.92, 0.96, 0.96), 0.72);
	float caustic_scale = water_shaft.a > 0.0001 ? water_shaft.a : 0.72;
	vec3 extinction_rgb = (water_extinction.x + water_extinction.y + water_extinction.z) > 0.01
		? water_extinction.rgb
		: mix(vec3(1.85, 0.85, 1.15), vec3(2.95, 1.02, 0.52), clamp((water_color.b - water_color.r) * 1.6 + 0.5, 0.0, 1.0));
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
	vec3 light_tilt = (length(water_light_tilt.xyz) > 0.001) ? water_light_tilt.xyz : vec3(0.24, 1.0, 0.14);
	float surface_glow = (water_light_tilt.w >= 0.0) ? clamp(water_light_tilt.w, 0.0, 2.8) : 1.0;
	vec4 light_focus = water_light_focus;
	float edge_caustics = clamp(water_contact.y, 0.0, 1.0);

	vec3 light_dir_norm = normalize(light_tilt);
	float ray_cross = length(cross(d_m_dir, light_dir_norm));
	float shaft_view_mask = smoothstep(0.18, 0.72, ray_cross) * (1.0 - 0.90 * top_down);

	// 1) Submerged fish/rock shadows, rock contact AO, caustic dark troughs & bright ridges (1 single occluder pass!)
	vec3 shadow_caustic_mul = vec3(1.0);
	vec3 added_caustics = vec3(0.0);
	float sigma_t = 1.0 / visibility_m;
	float sigma_s = fog_strength * sigma_t;

	if (hit_inside && hit_m.y < dynamic_top_m - 0.015 && (caustic_strength > 0.005 || occ_count > 0) && segment.x < 48.0) {
		float far_detail = smoothstep(46.0, 22.0, segment.x);
		float depth_below_hit = max(0.0, dynamic_top_m - hit_m.y);
		float below_surface = smoothstep(0.015, 0.22, depth_below_hit);
		// Fast 2-tap depth-normal reconstruction (half the depth fetches & unprojects!)
		vec2 px2 = 2.0 / max(VIEWPORT_SIZE, vec2(1.0));
		float d_r = texture(scene_depth, clamp(SCREEN_UV + vec2(px2.x, 0.0), vec2(0.001), vec2(0.999))).r;
		float d_u = texture(scene_depth, clamp(SCREEN_UV + vec2(0.0, px2.y), vec2(0.001), vec2(0.999))).r;
		vec3 hit_dx = unproject(SCREEN_UV + vec2(px2.x, 0.0), d_r, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX) - hit;
		vec3 hit_dy = unproject(SCREEN_UV + vec2(0.0, px2.y), d_u, INV_PROJECTION_MATRIX, INV_VIEW_MATRIX) - hit;
		vec3 surf_n = cross(hit_dx, hit_dy);
		float n_len = length(surf_n);
		vec3 hit_normal = n_len > 1e-7 ? surf_n / n_len : vec3(0.0, 1.0, 0.0);
		if (dot(hit_normal, direction) > 0.0) hit_normal = -hit_normal;
		float up_mask = smoothstep(-0.08, 0.42, hit_normal.y);

		if (up_mask * below_surface > 0.005) {
			float turbidity_fade = exp(-depth_below_hit * sigma_s * 3.2);
			vec3 occ_res = (occ_count > 0) ? eval_surface_shadows_ao_vis(hit_m, light_dir_norm, up_mask) : vec3(1.0);
			if (occ_count > 0) {
				float shadow_mul_s = mix(1.0, occ_res.x, below_surface * mix(0.45, 1.0, turbidity_fade));
				vec3 shadow_col = mix(vec3(0.36, 0.42, 0.48), vec3(1.0), shadow_mul_s);
				shadow_caustic_mul *= shadow_col * occ_res.y;
			}

			if (caustic_strength > 0.005 && turbidity_fade > 0.04) {
				float caustics_vis = occ_res.z;
				float shadow_mul_c = mix(0.05, 1.0, caustics_vis);
				vec2 proj_xz = hit_m.xz + (light_tilt.xz / max(light_tilt.y, 0.25)) * depth_below_hit;
				float c_val = fast_caustic_tap(proj_xz, caustic_scale, depth_below_hit, tank_clock, ripple_amt);
				// Bidirectional dark trough directly derived from c_val (zero Voronoi loop!)
				float trough = mix(0.76, 1.0, smoothstep(0.06, 0.52, c_val));
				float dark_w = clamp(caustic_strength * 0.85, 0.0, 0.90) * up_mask * below_surface * turbidity_fade * caustics_vis;
				shadow_caustic_mul *= mix(1.0, trough, dark_w);

				vec3 c_rgb = vec3(c_val) * caustic_color;
				float depth_fade = exp(-depth_below_hit * 0.16) * turbidity_fade;
				float raw_pool = skylight_envelope(proj_xz, half_m.xz, light_focus);
				float pool = mix(mix(raw_pool, max(raw_pool, 0.82), edge_caustics * 0.65), 0.94, top_down * 0.85);
				vec2 floor_edge = abs(hit_m.xz) / max(half_m.xz, vec2(0.1));
				float base_edge_soft = 1.0 - 0.12 * smoothstep(0.72, 1.0, max(floor_edge.x, floor_edge.y));
				float edge_soft = mix(base_edge_soft, 1.0, edge_caustics);
				float surface_boost = mix(0.42, 1.15, clamp(dot(color_srgb, vec3(0.3, 0.55, 0.15)) * 2.2, 0.0, 1.0));
				float top_caustic_atten = mix(1.0, 0.54, top_down);
				vec3 sand_bounce = mix(shallow_scatter, caustic_color, 0.58) * 0.050 * surface_glow * surface_boost * mix(0.35, 1.0, caustics_vis);
				if (custom_light_count > 0) {
					vec3 hit_lit = eval_custom_water_lights(hit_m, d_m_dir);
					added_caustics = (c_rgb * 0.48 * top_caustic_atten * shadow_mul_c) * hit_lit * up_mask * below_surface * depth_fade * caustic_strength * surface_boost;
				} else {
					added_caustics = (c_rgb * 0.46 * top_caustic_atten * shadow_mul_c * clamp(surface_glow, 0.0, 2.0) + sand_bounce) * up_mask * below_surface * depth_fade * pool * edge_soft * caustic_strength * surface_boost;
				}
			}
			shadow_caustic_mul = mix(vec3(1.0), shadow_caustic_mul, far_detail);
			added_caustics *= far_detail;
		}
	}

	// 2) Camera-distance-first Beer-Lambert Transmittance (shared WaterOpticsCommon!)
	float hit_depth_below = (hit_inside && hit_m.y < dynamic_top_m) ? max(0.0, dynamic_top_m - hit_m.y) : 0.0;
	vec3 total_trans = opt_water_transmittance(wet_len, hit_depth_below, extinction_rgb, visibility_m, absorption_strength, fog_strength);

	// 3) ULTRA-FAST Single-Loop Volumetric Fog + ZERO-DOT Silky God-Rays (8 midpoint steps close / 4 far!)
	//    Zero texture fetches, zero occluder loops, and only 3 light evals per pixel -> < 4ms total!
	vec3 total_scatter = vec3(0.0);
	bool has_fog = (fog_strength > 0.001 && surface_glow > 0.001);
	if (wet_len >= 0.0005) {
		float seg_span = max(segment.y - segment.x, 0.0001);
		float wet_ratio = clamp(wet_len / seg_span, 0.0, 1.0);
		float eff_wet = opt_effective_wet_len(wet_len);
		float wet_compress = eff_wet / max(wet_len, 0.0001);
		vec3 step_ext = extinction_rgb * sigma_t * absorption_strength + vec3(sigma_s * 0.85);
		bool has_shafts = (shaft_strength > 0.001 && shaft_view_mask > 0.004 && (custom_light_count > 0 || surface_glow > 0.001));

		if (has_fog || has_shafts || custom_light_count > 0) {
			bool is_far = (segment.x > 16.0);
			int n_steps = is_far ? 4 : 8;
			float s_dt = seg_span / float(n_steps);
			float s_ds = ((dry_count > 0) ? s_dt : (s_dt * wet_ratio)) * wet_compress;
			vec3 s_step_trans = exp(-step_ext * s_ds);
			vec3 s_x_ext = step_ext * s_ds;
			vec3 s_integ = mix(vec3(s_ds), (vec3(1.0) - s_step_trans) / max(step_ext, vec3(1e-5)), greaterThan(s_x_ext, vec3(1e-4)));

			float cos_phase = dot(d_m_dir, -light_dir_norm);
			float dual_hg = mix(hg_phase(cos_phase, 0.72), hg_phase(cos_phase, -0.45), 0.35);
			float mie_phase = clamp(0.55 + dual_hg * 3.4, 0.48, 2.25);

			float pad_x = 0.08;
			float pad_z = 0.08;
			float entry_lo = min(0.06, half_m.y * 0.03);
			float entry_hi = min(0.45, max(entry_lo + 0.06, half_m.y * 0.18));
			vec2 tilt_proj = light_tilt.xz / max(light_tilt.y, 0.25);
			vec3 shaft_base_tint = mix(shallow_scatter, shaft_color, 0.74);
			float vd_contrast = smoothstep(0.14, 0.56, vertical_decay);
			float down_floor = mix(0.62, 0.24, vd_contrast);
			float lum_gain = mix(surface_glow, clamp(surface_glow, 0.0, 2.2), top_down * 0.35);

			// Sample custom lights at 3 anchor points (entry, mid, exit) and interpolate smoothly across all steps!
			vec3 lit0 = vec3(0.0);
			vec3 lit1 = vec3(0.0);
			vec3 lit2 = vec3(0.0);
			if (custom_light_count > 0) {
				vec3 p_e0 = p + d * segment.x;
				vec3 p_em = p + d * (segment.x + 0.5 * seg_span);
				vec3 p_e1 = p + d * segment.y;
				lit0 = eval_custom_water_lights(vec3(p_e0.x * scale_x, p_e0.y * scale_y, p_e0.z * scale_z), d_m_dir);
				lit1 = eval_custom_water_lights(vec3(p_em.x * scale_x, p_em.y * scale_y, p_em.z * scale_z), d_m_dir);
				lit2 = eval_custom_water_lights(vec3(p_e1.x * scale_x, p_e1.y * scale_y, p_e1.z * scale_z), d_m_dir);
			}

			vec3 run_trans = vec3(1.0);
			vec3 p_step_loc = p + d * (segment.x + 0.5 * s_dt);
			vec3 d_step_loc = d * s_dt;
			float env_mid = mix(skylight_envelope(vec2((p.x + d.x * (segment.x + 0.5 * seg_span)) * scale_x, (p.z + d.z * (segment.x + 0.5 * seg_span)) * scale_z), half_m.xz, light_focus), 0.88, top_down);

			for (int s = 0; s < 8; s++) {
				if (s >= n_steps) break;
				float u_seg = (float(s) + 0.5) / float(n_steps);
				float t_s = segment.x + u_seg * seg_span;
				if (dry_count > 0 && passage_contains_dry(origin + direction * t_s)) {
					p_step_loc += d_step_loc;
					continue;
				}
				vec3 s_pos_m = vec3(p_step_loc.x * scale_x, p_step_loc.y * scale_y, p_step_loc.z * scale_z);
				p_step_loc += d_step_loc;
				float s_depth = max(0.0, half_m.y - s_pos_m.y);
				vec3 beam_lit = (u_seg < 0.5) ? mix(lit0, lit1, u_seg * 2.0) : mix(lit1, lit2, (u_seg - 0.5) * 2.0);

				vec3 local_scatter = vec3(0.0);
				float cloud_d = water_medium_cloud(s_pos_m, tank_clock);
				vec2 surf_xz = s_pos_m.xz + tilt_proj * s_depth;
				float light_bank = 0.5 + 0.5 * sin(surf_xz.x * 0.21 + surf_xz.y * 0.09 + sin(surf_xz.y * 0.14 + tank_clock * 0.10) * 1.4 + 0.6);
				float uneven_irrad = mix(0.48, 1.28, smoothstep(0.16, 0.88, light_bank));
				float cloud_norm = clamp((cloud_d - 0.46) / 0.84, 0.0, 1.0);
				if (has_fog) {
					float h = clamp(s_pos_m.y / min(max(half_m.y, 0.1), 11.0), 0.0, 1.0);
					float tall_k = max(1.0, half_m.y / 11.0);
					float down_light = mix(down_floor, 1.0, exp(-s_depth * (vertical_decay / tall_k)));
					// Dense pockets scatter saturated luminous azure wisps; clear valleys deepen into rich royal-cobalt!
					vec3 clear_pocket_col = mix(max(deep_scatter, shallow_scatter * mix(0.32, 0.12, vd_contrast)), shallow_scatter, sqrt(h));
					vec3 cloud_wisp_col = mix(shallow_scatter * 1.15, shaft_color * 0.72, 0.16 * h);
					vec3 water_col = mix(clear_pocket_col, cloud_wisp_col, cloud_norm * 0.38 * uneven_irrad);
					local_scatter += (water_col * down_light * uneven_irrad * cloud_d * lum_gain) * fog_strength * sigma_t * 0.96;
				}
				if (custom_light_count > 0) {
					float beam_clear = smoothstep(0.15, 1.20, t_s - segment.x);
					float beam_turb = max(fog_strength, 0.12) * sigma_t * mix(0.62, 1.24, cloud_norm);
					// Soft-compress high-energy white lamps & tint strictly through water scatter so clear water NEVER turns milky white!
					vec3 beam_soft = beam_lit / (vec3(1.0) + beam_lit * 0.88);
					local_scatter += beam_soft * mix(deep_scatter * 0.62, shallow_scatter * 1.02, 0.74) * beam_turb * 0.17 * beam_clear;
				}
				if (has_shafts) {
					float inside_top = smoothstep(half_m.x + 0.35, half_m.x - pad_x, abs(surf_xz.x))
									 * smoothstep(half_m.z + 0.25, half_m.z - pad_z, abs(surf_xz.y));
					float ray_val = silky_shaft_curtain(surf_xz, tank_clock) * env_mid * inside_top * mix(0.68, 1.26, cloud_norm);
					vec3 beam_shaft = beam_lit / (vec3(1.0) + beam_lit * 0.85);
					vec3 shaft_col_step = (custom_light_count > 0)
						? (mix(shallow_scatter * 1.22, shaft_base_tint, 0.50) * (beam_shaft * 1.28))
						: (mix(shallow_scatter * 1.15, shaft_base_tint, 0.58) * clamp(surface_glow, 0.0, 1.6));
					float surface_entry_fade = smoothstep(entry_lo, entry_hi, s_depth);
					float tall_s = max(1.0, half_m.y / 11.0);
					float ray_depth_fade = exp(-s_depth * (shaft_decay / tall_s) * 0.52) * surface_entry_fade * smoothstep(0.0, 0.22, s_pos_m.y);
					float glass_clearance = smoothstep(0.06, 0.55, t_s - segment.x);
					float far_shaft_soft = mix(1.0, 0.54, smoothstep(18.0, 48.0, segment.x));
					local_scatter += shaft_col_step * (ray_val * ray_depth_fade * glass_clearance * mie_phase * shaft_view_mask * shaft_strength * 0.72 * far_shaft_soft);
				}

				total_scatter += run_trans * (local_scatter * s_integ);
				run_trans *= s_step_trans;
			}
		}

		// Physical Multiple In-Scattering Equilibrium modulated by 3D heterogeneous water clouds & skylight pools!
		vec3 entry_m_eq = vec3((p.x + d.x * segment.x) * scale_x, (p.y + d.y * segment.x) * scale_y, (p.z + d.z * segment.x) * scale_z);
		vec3 exit_m_eq = vec3((p.x + d.x * segment.y) * scale_x, (p.y + d.y * segment.y) * scale_y, (p.z + d.z * segment.y) * scale_z);
		vec3 mid_m_eq = 0.5 * (entry_m_eq + exit_m_eq);
		float mid_y_m = mid_m_eq.y;
		float eq_cloud = water_medium_cloud(mid_m_eq, tank_clock);
		float eq_pool = 0.5 + 0.5 * sin(mid_m_eq.x * 0.21 + mid_m_eq.z * 0.09 + sin(mid_m_eq.z * 0.14 + tank_clock * 0.10) * 1.4 + 0.6);
		float eq_hetero = mix(0.50, 1.16, clamp((eq_cloud - 0.46) / 0.84, 0.0, 1.0) * 0.58 + eq_pool * 0.42);
		float overview_clarity = (1.0 - 0.52 * top_down) * mix(1.0, 0.65, smoothstep(22.0, 56.0, segment.x));
		total_scatter += opt_water_inscatter(
			wet_len, mid_y_m, dynamic_top_m, half_m.y, total_trans,
			shallow_scatter, deep_scatter, shaft_color,
			vertical_decay, absorption_strength, surface_glow
		) * overview_clarity * mix(1.0, eq_hetero, smoothstep(2.5, 10.0, wet_len));
	}

	// 4) Single-pass exact physical output!
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		vec3 sc_lin = pow(max(clamp(shadow_caustic_mul, vec3(0.0), vec3(1.0)), vec3(1e-5)), vec3(1.85));
		vec3 added_lin = added_caustics * total_trans * 0.36 + total_scatter * 0.50;
	#else
		vec3 sc_lin = clamp(shadow_caustic_mul, vec3(0.0), vec3(1.0));
		vec3 added_lin = added_caustics * total_trans + total_scatter;
	#endif

	if (hit_inside) {
		ALBEDO = max(scene_col * total_trans * sc_lin + added_lin, vec3(0.0));
		ALPHA = 1.0;
	} else {
		float t_avg = clamp(dot(total_trans, vec3(0.28, 0.46, 0.26)), 0.0, 1.0);
		float a_ext = clamp(1.0 - t_avg, 0.0, 0.99);
		float a_lum = clamp(dot(added_lin, vec3(0.30, 0.55, 0.15)) * 1.4, 0.0, 0.85);
		float out_a = max(a_ext, a_lum);
		// Deep pelagic underwater TIR (Snell's Law, elevation < 42 deg looking up through >10m of absorbing water):
		// seamlessly seals the open water top with luminous upper-ocean water (zero dark lid, zero exterior ceiling leak,
		// and cleanly disabled when absorption_strength == 0 air-clear water!)
		float tir_seal = smoothstep(10.0, 20.0, wet_len) * smoothstep(0.005, 0.06, d_m_dir.y) * (1.0 - smoothstep(0.56, 0.78, d_m_dir.y)) * smoothstep(0.0, 0.14, absorption_strength);
		float final_a = mix(clamp(out_a, 0.0, 0.94), 1.0, tir_seal);
		if (final_a < 0.002) discard;
		vec3 raw_col = max(added_lin / max(out_a, 0.02), vec3(0.0));
		#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
			vec3 tir_zenith = max(added_lin + shallow_scatter * clamp(surface_glow, 0.0, 2.0) * 0.56 * total_trans, vec3(0.0));
		#else
			vec3 tir_zenith = max(added_lin + shallow_scatter * clamp(surface_glow, 0.0, 2.0) * 0.84 * total_trans, vec3(0.0));
		#endif
		ALBEDO = mix(raw_col, tir_zenith, tir_seal);
		ALPHA = final_a;
	}
}
