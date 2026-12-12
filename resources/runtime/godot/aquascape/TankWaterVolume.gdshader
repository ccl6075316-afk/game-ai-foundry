shader_type spatial;
render_mode blend_add, unshaded, fog_disabled, cull_disabled, depth_test_disabled, depth_draw_never;
#include "res://scripts/aquarium/passage/PassageDryVolume.gdshaderinc"
#include "res://scripts/aquarium/water_shaders/WaterVolumeCommon.gdshaderinc"

// Stratified seawater spectral absorption, volumetric crepuscular light shafts,
// normal-aware benthic Voronoi caustics, elliptic/box shell clipping, and
// optional undulating 3D wave top meniscus. Shared by up to 8 tanks.

uniform sampler2D scene_color : hint_screen_texture, repeat_disable, filter_nearest;
uniform sampler2D scene_depth : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler2D caustics_tex : repeat_enable, filter_linear_mipmap_anisotropic;
uniform int water_count = 0;
uniform vec4 water_x[8];
uniform vec4 water_y[8];
uniform vec4 water_z[8];
uniform vec4 water_color[8];
uniform vec4 water_optics[8];
uniform vec4 water_extra[8];
uniform vec4 water_deep[8];
uniform vec4 water_shaft[8];
uniform vec4 water_extinction[8];
uniform vec4 water_caustic_tint[8];
uniform vec4 water_light_tilt[8];
uniform vec4 water_contact[8]; // x=wetness, y=edge_caustics, z=glass_handles_meniscus, w=reserved
uniform vec4 water_radii[8];   // per-corner radii in meters: (-,-), (+,-), (+,+), (-,+)
uniform float water_clock[8];
uniform float water_lighting_mode[8];
uniform vec4 water_light_focus[8];
uniform float water_scatter_fog[8];
uniform float water_has_clock = 0.0;
uniform float clock = 0.0;

void vertex() {
	POSITION = vec4(VERTEX.xy, 0.0, 1.0);
}

vec3 local_point(vec3 p, int i) {
	return vec3(dot(water_x[i], vec4(p, 1.0)), dot(water_y[i], vec4(p, 1.0)), dot(water_z[i], vec4(p, 1.0)));
}

vec3 local_direction(vec3 d, int i) {
	return vec3(dot(water_x[i].xyz, d), dot(water_y[i].xyz, d), dot(water_z[i].xyz, d));
}

float hg_phase(float cos_theta, float g) {
	float g2 = g * g;
	float denom = max(1.0 + g2 - 2.0 * g * cos_theta, 0.08);
	return (1.0 - g2) / (12.5663706 * pow(denom, 1.5));
}

// Sample offline Snell-ray-traced RGB 3-depth caustics (R=1.15m shallow lace, G=2.8m mid ribbons, B=5.2m deep sand webs).
// Dual non-integer counter-scrolling layers eliminate tiling while producing genuine organic dancing caustics.
float sample_caustic_depth(vec2 uv, float depth_below) {
	vec3 rgb = texture(caustics_tex, uv).rgb;
	float t1 = smoothstep(0.6, 2.8, depth_below);
	float t2 = smoothstep(2.6, 5.4, depth_below);
	float c = mix(rgb.r, rgb.g, t1);
	return mix(c, rgb.b, t2);
}

float refractive_caustic(vec2 xz, float scale, float depth_below, float t, float ripple_amt) {
	float s = scale * 0.29;
	vec2 uv1 = xz * s + vec2(-t * 0.042, t * 0.031);
	mat2 rot37 = mat2(vec2(0.7986, -0.6018), vec2(0.6018, 0.7986));
	vec2 uv2 = (rot37 * xz) * (s * 1.37) + vec2(t * 0.048, t * 0.036);

	float c1 = sample_caustic_depth(uv1, depth_below);
	float c2 = sample_caustic_depth(uv2, depth_below);
	// Combine dual layers: additive ribs + sparkling intersection hotspots (natural water lensing)
	float web = c1 * 0.56 + c2 * 0.52 + c1 * c2 * 0.58;
	// PZ2 calm-vs-choppy rule: slightly softer focus at extreme choppiness
	float chop_atten = mix(1.08, 0.72, clamp(ripple_amt, 0.0, 1.0));
	return clamp(web * chop_atten, 0.0, 1.65);
}

// Lighting-mode-aware & custom-lamp-aware skylight envelope:
// When custom lights are active (light_focus.w > 0.5), centers shafts & caustics on custom lamp hotspot & spread!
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

// High-contrast slender oceanarium light curtains (scales naturally with lighting_mode & custom lamp positions)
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

	// Edge-preserving 2-pixel central-difference depth-normal reconstruction.
	// Eliminates 24-bit OpenGL Compatibility depth-quantization staircase moire on flat sand & vertical backdrops!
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
	vec3 cross_n = cross(hit_dx, hit_dy);
	float clen = length(cross_n);
	vec3 hit_n_world = clen > 1e-6 ? (cross_n / clen) : vec3(0.0, 1.0, 0.0);
	if (dot(hit_n_world, -direction) < 0.0) {
		hit_n_world = -hit_n_world;
	}
	float deriv_guard = 1.0 - smoothstep(0.45, 1.15, max(length(hit_dx), length(hit_dy)));
	// Clean threshold well above vertical-wall depth quantization noise (prevents swimming caustic moire on backdrops!)
	float up_mask = smoothstep(0.36, 0.78, hit_n_world.y) * deriv_guard;

	vec3 color = texture(scene_color, SCREEN_UV).rgb;
	vec3 added_caustics = vec3(0.0);
	vec3 total_trans = vec3(1.0);
	vec3 total_scatter = vec3(0.0);
	float meniscus_blend = 0.0;
	vec3 meniscus_target = vec3(0.0);
	bool covered = false;

	for (int i = 0; i < 8; i++) {
		if (i >= water_count) {
			break;
		}
		vec3 p = local_point(origin, i);
		vec3 d = local_direction(direction, i);

		float scale_x = 1.0 / max(length(water_x[i].xyz), 0.0001);
		float scale_y = 1.0 / max(length(water_y[i].xyz), 0.0001);
		float scale_z = 1.0 / max(length(water_z[i].xyz), 0.0001);
		vec3 half_m = vec3(3.0 * scale_x, 2.775 * scale_y, 1.5 * scale_z);

		float shape_kind = water_extra[i].y;
		float wave_amp_m = water_extra[i].z;
		float t_tank = water_has_clock > 0.5 ? water_clock[i] : clock;
		float ripple_amt = clamp(water_optics[i].z, 0.0, 1.0);
		float dynamic_top_local = 2.775;
		float dynamic_top_m = half_m.y;

		if (wave_amp_m > 0.001) {
			float top_pad_local = (wave_amp_m * 2.0) / max(scale_y, 0.001);
			vec2 rough_seg = ray_box(p, d, distance_to_hit, 2.775 + top_pad_local);
			vec3 approx_entry = p + d * rough_seg.x;
			vec2 approx_xz_m = vec2(approx_entry.x * scale_x, approx_entry.z * scale_z);
			float wave_dy_m = front_wave_height(approx_xz_m, t_tank, wave_amp_m);
			wave_dy_m += sin(approx_xz_m.x * 6.5 + t_tank * 2.1) * cos(approx_xz_m.y * 5.8 - t_tank * 1.7) * wave_amp_m * ripple_amt * 0.22;
			dynamic_top_local = 2.775 + wave_dy_m / max(scale_y, 0.001);
			dynamic_top_m = half_m.y + wave_dy_m;
		}

		vec2 segment = ray_box(p, d, distance_to_hit, dynamic_top_local);
		if (segment.y > segment.x) {
			if (shape_kind > 0.5) {
				segment = clip_ellipse(p, d, segment);
			} else {
				segment = clip_rounded_rect(p, d, segment, half_m.xz, water_radii[i]);
			}
		}
		float wet_len = passage_wet_length(origin, direction, segment);
		vec3 hit_local = local_point(hit, i);
		vec3 hit_m = vec3(hit_local.x * scale_x, hit_local.y * scale_y, hit_local.z * scale_z);
		bool hit_inside = inside_water_shape(hit_local, dynamic_top_local, shape_kind, half_m.xz, water_radii[i], 0.06) && !passage_contains(hit);

		if (wet_len < 0.0005 && !hit_inside) {
			continue;
		}
		covered = true;

		vec4 optics = water_optics[i];
		vec4 tint = water_color[i];
		vec3 shallow_scatter = tint.rgb;
		float absorption_strength = max(tint.a, 0.0);
		float fog_strength = max(water_scatter_fog[i], 0.0);
		float visibility_m = max(optics.x, 0.5);
		float reflection_amt = clamp(optics.y, 0.0, 0.4);
		float caustic_strength = max(optics.w, 0.0);
		float shaft_strength = water_extra[i].w >= 0.0 ? water_extra[i].w : clamp(optics.y * 2.8 + 0.14, 0.0, 0.58);

		vec3 deep_scatter = water_deep[i].a >= 0.0 ? water_deep[i].rgb : shallow_scatter * vec3(0.20, 0.34, 0.45);
		float vertical_decay = water_deep[i].a >= 0.0 ? water_deep[i].a : 0.24;
		vec3 shaft_color = water_shaft[i].a > 0.0001 ? water_shaft[i].rgb : mix(shallow_scatter, vec3(0.92, 0.96, 0.96), 0.72);
		float caustic_scale = water_shaft[i].a > 0.0001 ? water_shaft[i].a : 0.72;
		vec3 extinction_rgb = (water_extinction[i].x + water_extinction[i].y + water_extinction[i].z) > 0.01
			? water_extinction[i].rgb
			: mix(vec3(1.85, 0.85, 1.15), vec3(2.95, 1.02, 0.52), clamp((shallow_scatter.b - shallow_scatter.r) * 1.6 + 0.5, 0.0, 1.0));
		float meniscus_strength = water_extinction[i].a;
		vec3 caustic_color = water_caustic_tint[i].a > 0.0001 ? water_caustic_tint[i].rgb : mix(shallow_scatter, vec3(0.96, 0.98, 0.96), 0.82);
		float shaft_decay = water_caustic_tint[i].a > 0.0001 ? water_caustic_tint[i].a : 0.28;
		vec3 light_tilt = water_light_tilt[i].w > 0.0001 ? water_light_tilt[i].xyz : vec3(0.24, 1.0, 0.14);
		float surface_glow = water_light_tilt[i].w > 0.0001 ? clamp(water_light_tilt[i].w, 0.01, 2.8) : 1.0;
		float light_mode = water_lighting_mode[i];
		vec4 light_focus = water_light_focus[i];
		float edge_caustics = clamp(water_contact[i].y, 0.0, 1.0);
		float glass_owns_meniscus = water_contact[i].z;

		vec3 d_m_dir = normalize(vec3(d.x * scale_x, d.y * scale_y, d.z * scale_z));
		vec3 light_dir_norm = normalize(light_tilt);
		float top_down = smoothstep(0.45, 0.86, abs(d_m_dir.y));
		float ray_cross = length(cross(d_m_dir, light_dir_norm));
		float shaft_view_mask = smoothstep(0.18, 0.72, ray_cross) * (1.0 - 0.90 * top_down);

		// 1) Zero-margin normal-aware refractive wave-lens caustics right up to the glass contact seam
		if (hit_inside && caustic_strength > 0.001 && hit_m.y < dynamic_top_m - 0.015) {
			float below_surface = smoothstep(0.015, 0.24, dynamic_top_m - hit_m.y);
			if (up_mask * below_surface > 0.005) {
				float depth_below = max(0.0, dynamic_top_m - hit_m.y);
				vec2 proj_xz = hit_m.xz + (light_tilt.xz / max(light_tilt.y, 0.25)) * depth_below;
				float disp = 0.016 * exp(-depth_below * 0.26);
				float c_r = refractive_caustic(proj_xz + vec2(disp, 0.0), caustic_scale, depth_below, t_tank, ripple_amt);
				float c_g = refractive_caustic(proj_xz, caustic_scale, depth_below, t_tank, ripple_amt);
				float c_b = refractive_caustic(proj_xz - vec2(disp, 0.0), caustic_scale, depth_below, t_tank, ripple_amt);
				vec3 c_rgb = vec3(c_r, c_g, c_b) * caustic_color;
				float depth_fade = exp(-depth_below * 0.14);
				float raw_pool = skylight_envelope(proj_xz, half_m.xz, light_mode, light_focus);
				float pool = mix(mix(raw_pool, max(raw_pool, 0.82), edge_caustics * 0.65), 0.94, top_down * 0.85);
				vec2 floor_edge = abs(hit_m.xz) / max(half_m.xz, vec2(0.1));
				float base_edge_soft = 1.0 - mix(0.12, 0.48, step(0.5, light_mode) * step(light_mode, 1.5)) * smoothstep(0.72, 1.0, max(floor_edge.x, floor_edge.y));
				float edge_soft = mix(base_edge_soft, 1.0, edge_caustics);
				float surface_boost = mix(0.45, 1.25, clamp(dot(color, vec3(0.3, 0.55, 0.15)) * 2.2, 0.0, 1.0));
				// Crisp physical ray-traced caustics on sand & reef rocks (gentle attenuation in top-down)
				float top_caustic_atten = mix(1.0, 0.58, top_down);
				vec3 sand_bounce = mix(shallow_scatter, caustic_color, 0.58) * 0.09 * surface_glow * surface_boost;
				added_caustics += (c_rgb * 0.62 * top_caustic_atten + sand_bounce) * up_mask * below_surface * depth_fade * pool * edge_soft * caustic_strength * surface_boost;
			}
		}

		if (wet_len < 0.0005) {
			continue;
		}

		// 2) Stratified spectral absorption + dual-lobe Henyey-Greenstein volumetric shafts
		// Smooth 16-step midpoint Riemann integration (zero screen-space IGN dither moire on backdrops!)
		const int STEPS = 16;
		float seg_span = max(segment.y - segment.x, 0.0001);
		float dt = seg_span / float(STEPS);
		float wet_ratio = clamp(wet_len / seg_span, 0.0, 1.0);
		float ds = dt * wet_ratio;
		float sigma_t = 1.0 / visibility_m;
		vec3 step_ext = extinction_rgb * sigma_t * absorption_strength;
		vec3 step_trans = exp(-step_ext * ds);
		vec3 x_ext = step_ext * ds;
		vec3 integ_factor = mix(vec3(ds), (vec3(1.0) - step_trans) / max(step_ext, vec3(1e-5)), greaterThan(x_ext, vec3(1e-4)));

		// PZ2 WaterVolume dual-lobe phase (pForwardScatter=0.75, pBackwardScatter=-0.50, weight=0.50)
		float cos_phase = dot(d_m_dir, -light_dir_norm);
		float dual_hg = mix(hg_phase(cos_phase, 0.72), hg_phase(cos_phase, -0.45), 0.35);
		float mie_phase = clamp(0.55 + dual_hg * 3.4, 0.48, 2.25);

		vec3 tank_trans = vec3(1.0);
		vec3 tank_scatter = vec3(0.0);

		for (int s = 0; s < STEPS; s++) {
			float t_s = segment.x + (float(s) + 0.5) * dt;
			if (dry_count > 0 && passage_contains(origin + direction * t_s)) {
				continue;
			}
			vec3 pos_local = p + d * t_s;
			vec3 pos_m = vec3(pos_local.x * scale_x, pos_local.y * scale_y, pos_local.z * scale_z);
			float h = clamp(pos_m.y / max(half_m.y, 0.1), 0.0, 1.0);
			float depth_below = max(0.0, half_m.y - pos_m.y);

			vec3 local_scatter = vec3(0.0);
			if (fog_strength > 0.001) {
				float down_light = exp(-depth_below * vertical_decay);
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
				float surface_halo = exp(-depth_below * 1.18) * 0.34 * surface_glow * pool_s * mix(1.0, 0.24, top_down);
				float lum_gain = mix(surface_glow, clamp(surface_glow, 0.10, 2.2), top_down * 0.35);
				local_scatter += (water_col * down_light * center_glow * lum_gain + shallow_scatter * surface_halo) * fog_strength * sigma_t * 1.18;
			}

			if (shaft_strength > 0.001 && shaft_view_mask > 0.004) {
				vec2 surf_xz = pos_m.xz + (light_tilt.xz / max(light_tilt.y, 0.25)) * depth_below;
				float pad_x = (light_mode < 0.5 || light_focus.w > 0.5) ? 0.25 : min(1.4, half_m.x * 0.35);
				float pad_z = (light_mode < 0.5 || light_focus.w > 0.5) ? 0.20 : min(1.0, half_m.z * 0.35);
				float inside_top = smoothstep(half_m.x + 0.3, half_m.x - pad_x, abs(surf_xz.x))
								 * smoothstep(half_m.z + 0.2, half_m.z - pad_z, abs(surf_xz.y));
				float ray_val = shaft_pattern(surf_xz, half_m.xz, depth_below, t_tank, top_down, light_mode, light_focus) * inside_top;
				float ray_depth_fade = exp(-depth_below * shaft_decay) * smoothstep(0.06, 0.55, pos_m.y);
				float glass_clearance = smoothstep(0.15, 1.10, t_s - segment.x);
				local_scatter += shaft_color * ray_val * ray_depth_fade * glass_clearance * mie_phase * shaft_view_mask * shaft_strength * 0.26;
			}

			vec3 integ = local_scatter * integ_factor;
			tank_scatter += tank_trans * integ;
			tank_trans *= step_trans;
		}

		// Subtle grazing reflection sheen on water surface & glass interface
		if (reflection_amt > 0.005) {
			vec3 entry_local_r = p + d * segment.x;
			vec3 entry_m_r = vec3(entry_local_r.x * scale_x, entry_local_r.y * scale_y, entry_local_r.z * scale_z);
			float top_hit = smoothstep(0.06, 0.0, abs(entry_m_r.y - dynamic_top_m));
			float fres_top = pow(1.0 - clamp(abs(d_m_dir.y), 0.0, 1.0), 2.4);
			float rip_wave = 0.75 + 0.25 * sin(entry_m_r.x * 5.2 + t_tank * 2.2 + cos(entry_m_r.z * 4.6 - t_tank * 1.8));
			float glass_fres = pow(1.0 - clamp(abs(d_m_dir.z), 0.0, 1.0), 3.0) * (1.0 - top_hit) * 0.35;
			tank_scatter += mix(shallow_scatter, shaft_color, 0.65) * reflection_amt * (top_hit * fres_top * rip_wave * 0.72 + glass_fres * 0.28);
		}

		total_scatter += total_trans * tank_scatter;
		total_trans *= tank_trans;

		// 3) Legacy front-glass meniscus only when tank glass shader does not own the 360-deg meniscus
		if (glass_owns_meniscus < 0.5 && meniscus_strength > 0.01 && wave_amp_m > 0.001) {
			vec3 entry_local = p + d * segment.x;
			vec3 entry_m = vec3(entry_local.x * scale_x, entry_local.y * scale_y, entry_local.z * scale_z);
			if (abs(entry_m.z - half_m.z) < 0.08) {
				float dist_to_line = abs(entry_m.y - dynamic_top_m);
				float band = exp(-pow(dist_to_line / 0.042, 2.0));
				float shimmer = 0.72 + (0.18 + 0.22 * ripple_amt) * sin(entry_m.x * 3.8 + t_tank * 2.4 + sin(entry_m.x * 1.7 - t_tank * 1.3));
				meniscus_blend = max(meniscus_blend, band * meniscus_strength);
				meniscus_target = mix(shallow_scatter * 1.4, shaft_color * 1.15, 0.65) * shimmer;
			}
		}
	}

	// Preserve the original framebuffer outside water, including low-value room pixels.
	if (!covered) {
		discard;
	}

	vec3 add_col = (added_caustics * total_trans + total_scatter) * (1.0 - meniscus_blend);
	if (meniscus_blend > 0.001) {
		add_col += meniscus_target * meniscus_blend;
	}
	ALBEDO = add_col;
	ALPHA = 1.0;
}
