shader_type spatial;
render_mode blend_mul, unshaded, fog_disabled, cull_disabled, depth_test_disabled, depth_draw_never;
#include "res://scripts/aquarium/passage/PassageDryVolume.gdshaderinc"
#include "res://scripts/aquarium/water_shaders/WaterVolumeCommon.gdshaderinc"

// Pass 1 (render_priority = 123): Analytic per-channel RGB spectral absorption
// + zero-thickness porous underwater wetness (for imported rocks, reefs, and submerged surfaces
// even at wet_len ≈ 0mm right against the glass wall).
// Multiplied over the live framebuffer before Pass 2 (priority 124), bubbles (125/126), and glass (127).

uniform sampler2D scene_depth : hint_depth_texture, repeat_disable, filter_nearest;
uniform int water_count = 0;
uniform vec4 water_x[8];
uniform vec4 water_y[8];
uniform vec4 water_z[8];
uniform vec4 water_color[8];
uniform vec4 water_optics[8];
uniform vec4 water_extra[8];
uniform vec4 water_extinction[8];
uniform vec4 water_contact[8]; // x=wetness, y=edge_caustics, z=glass_handles_meniscus, w=reserved
uniform vec4 water_radii[8];   // per-corner radii in meters: (-,-), (+,-), (+,+), (-,+)
uniform float water_clock[8];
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

	vec3 total_trans = vec3(1.0);
	float meniscus_blend = 0.0;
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
		bool hit_inside = inside_water_shape(hit_local, dynamic_top_local, shape_kind, half_m.xz, water_radii[i], 0.04) && !passage_contains(hit);

		if (wet_len < 0.0005 && !hit_inside) {
			continue;
		}
		covered = true;

		// Shared optical parameters for both first-leg downward depth absorption and second-leg view ray absorption.
		vec4 optics = water_optics[i];
		vec4 tint = water_color[i];
		vec3 shallow_scatter = tint.rgb;
		float absorption_strength = max(tint.a, 0.0);
		float visibility_m = max(optics.x, 0.5);
		vec3 extinction_rgb = (water_extinction[i].x + water_extinction[i].y + water_extinction[i].z) > 0.01
			? water_extinction[i].rgb
			: mix(vec3(1.85, 0.85, 1.15), vec3(2.95, 1.02, 0.52), clamp((shallow_scatter.b - shallow_scatter.r) * 1.6 + 0.5, 0.0, 1.0));
		float meniscus_strength = water_extinction[i].a;
		vec3 ext = extinction_rgb * (1.0 / visibility_m) * absorption_strength;

		// 1) Universal zero-thickness porous wetness for submerged rocks/reefs/props right up to the glass wall (wet_len ≈ 0).
		float wetness_amt = clamp(water_contact[i].x, 0.0, 1.0);
		if (hit_inside && wetness_amt > 0.005) {
			float sub_wet = smoothstep(dynamic_top_m + 0.045, dynamic_top_m - 0.02, hit_m.y) * wetness_amt;
			vec3 porous_mul = mix(vec3(1.0), vec3(0.81, 0.87, 0.91), sub_wet);
			total_trans *= porous_mul;
		}

		// 2) First-leg downward water-depth spectral absorption (sunlight travels from top surface down to sand/fish):
		// Even at wet_len ≈ 0mm right behind the front glass, bottom sand & rocks sit under meters of water
		// so they naturally soak up chromatic water light without adding any fog or darkening the dominant channel!
		if (hit_inside && absorption_strength > 0.001) {
			float depth_below = max(0.0, dynamic_top_m - hit_m.y);
			float eff_depth = depth_below / (1.0 + depth_below * 0.06);
			float min_e = min(ext.r, min(ext.g, ext.b));
			vec3 ext_chroma = ext - vec3(min_e);
			vec3 ext_down = ext_chroma * 0.92 + vec3(min_e) * 0.35;
			total_trans *= exp(-ext_down * eff_depth);
		}

		// 3) Second-leg view-ray spectral absorption (hit -> camera through water)
		if (wet_len >= 0.0005) {
			total_trans *= exp(-ext * wet_len);

			// Legacy front-wall meniscus only when tank glass shader does not own the 360-deg meniscus.
			if (water_contact[i].z < 0.5 && meniscus_strength > 0.01 && wave_amp_m > 0.001) {
				vec3 entry_local = p + d * segment.x;
				vec3 entry_m = vec3(entry_local.x * scale_x, entry_local.y * scale_y, entry_local.z * scale_z);
				if (abs(entry_m.z - half_m.z) < 0.08) {
					float dist_to_line = abs(entry_m.y - dynamic_top_m);
					float band = exp(-pow(dist_to_line / 0.042, 2.0));
					meniscus_blend = max(meniscus_blend, band * meniscus_strength);
				}
			}
		}
	}

	if (!covered) {
		discard;
	}

	ALBEDO = total_trans * (1.0 - meniscus_blend);
	ALPHA = 1.0;
}
