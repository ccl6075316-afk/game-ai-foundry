shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled;
#include "res://scripts/aquarium/water_shaders/BubbleOptics.gdshaderinc"

uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
uniform float clock = 0.0;
uniform vec3 box_min = vec3(-3.0, 0.1, -1.5);
uniform vec3 box_size = vec3(6.0, 4.0, 3.0);
uniform float light_gain = 1.0;
uniform vec3 light_tint : source_color = vec3(0.90, 0.97, 1.0);
uniform float iridescence = 0.35;

uniform int light_count = 0;
uniform vec4 light_pos[6];
uniform vec4 light_dir[6];
uniform vec4 light_col[6];
uniform vec4 light_cone[6];

uniform vec4 emitter_pos[6];
uniform vec4 emitter_param[6];
uniform vec4 emitter_style[6];
uniform vec4 emitter_color[6];

varying float v_alpha;
varying vec3 v_tint;
varying vec3 v_direct_light;
varying float v_pop;
varying float v_view_depth;
varying vec2 v_spec_uv;
varying float v_seed_phase;

float hash1(float n) {
	return fract(sin(n * 127.1 + 311.7) * 43758.5453123);
}

void vertex() {
	float seed = INSTANCE_CUSTOM.x;
	float sub_scale = INSTANCE_CUSTOM.y;
	float rank = INSTANCE_CUSTOM.z;
	int idx = clamp(int(floor(INSTANCE_CUSTOM.w + 0.5)), 0, 5);

	vec4 e_pos = emitter_pos[idx];
	vec4 e_par = emitter_param[idx];
	vec4 e_sty = emitter_style[idx];
	vec3 e_col = emitter_color[idx].rgb;

	float enabled = e_pos.w;
	float density = e_sty.y;
	if (enabled < 0.5 || rank > density || density <= 0.005) {
		v_alpha = 0.0;
		v_tint = vec3(0.0);
		v_direct_light = vec3(0.0);
		v_pop = 0.0;
		v_view_depth = 1.0;
		v_spec_uv = vec2(-0.28, -0.34);
		v_seed_phase = 0.0;
		POSITION = vec4(2.0, 2.0, 2.0, 1.0);
	} else {
		float kind = e_sty.x;
		float width_frac = e_par.x;
		float yaw = e_par.y;
		float size_scale = e_par.z;
		float spd = e_par.w;

		float start_y = box_min.y + e_pos.z * max(box_size.y - 0.14, 0.2);
		float rise_span = max((box_min.y + box_size.y) - start_y, 0.25);

		float r_spd = spd * mix(0.68, 1.32, clamp(sub_scale * 0.72, 0.0, 1.0)) * (kind > 1.5 && kind < 2.5 ? 0.65 : 1.05);
		float raw_cycle = fract(seed + clock * r_spd / max(rise_span * 0.78, 0.9));

		float cycle = raw_cycle;
		float plume_boost = 1.0;
		if (kind > 2.5) {
			float burst_phase = raw_cycle * 6.2831853 * 2.0;
			cycle = clamp(raw_cycle - 0.055 * sin(burst_phase), 0.0, 1.0);
			float crest = 0.5 + 0.5 * cos(burst_phase);
			plume_boost = mix(0.65, 1.35, crest);
		}

		float y_local = start_y + mix(cycle, cycle * cycle, 0.18) * rise_span;

		vec2 center_xz = box_min.xz + box_size.xz * e_pos.xy;
		float h1 = hash1(seed * 73.1 + float(idx) * 19.3) * 2.0 - 1.0;
		float h2 = hash1(seed * 41.7 + rank * 97.1 + float(idx) * 11.7) * 2.0 - 1.0;
		float cy = cos(yaw);
		float sy = sin(yaw);
		mat2 rot = mat2(vec2(cy, -sy), vec2(sy, cy));

		vec2 offset_xz = vec2(0.0);
		float wt = clock * (2.6 + seed * 1.9) + seed * 43.1 + float(idx) * 7.0;

		if (kind < 0.5) {
			float base_r = max(0.08, width_frac * min(box_size.x, box_size.z) * 0.42);
			float cone_r = base_r * (0.45 + 1.45 * cycle);
			float ang = seed * 62.8318 + clock * (0.8 + rank * 0.6);
			vec2 radial = vec2(cos(ang), sin(ang)) * sqrt(abs(h1)) * cone_r;
			vec2 zig = vec2(sin(wt), cos(wt * 0.83)) * (0.06 + 0.18 * cycle);
			offset_xz = radial + zig;
		} else if (kind < 1.5) {
			float bar_half = max(0.25, width_frac * box_size.x * 0.5);
			float along = h1 * bar_half;
			float across = h2 * 0.09 + sin(h1 * 5.2 + clock * 1.65 + cycle * 4.2) * (0.07 + 0.14 * cycle);
			vec2 local_bar = vec2(along, across) + vec2(sin(wt * 0.9) * 0.05, cos(wt) * 0.04) * cycle;
			offset_xz = rot * local_bar;
		} else if (kind < 2.5) {
			float sx = max(0.35, width_frac * box_size.x * 0.5);
			float sz = max(0.25, width_frac * box_size.z * 0.42);
			vec2 drift = vec2(sin(wt * 0.55 + h2 * 3.0), cos(wt * 0.48 + h1 * 3.0)) * (0.14 + 0.22 * cycle);
			offset_xz = rot * vec2(h1 * sx, h2 * sz) + drift;
		} else {
			float base_r = max(0.12, width_frac * min(box_size.x, box_size.z) * 0.48);
			float puff_r = base_r * (0.35 + 1.95 * cycle) * plume_boost;
			float ang = seed * 94.2 + clock * 1.1;
			offset_xz = vec2(cos(ang), sin(ang)) * sqrt(abs(h1)) * puff_r + vec2(sin(wt * 1.15), cos(wt * 0.95)) * (0.09 + 0.20 * cycle);
		}

		vec2 pos_xz = clamp(center_xz + offset_xz, box_min.xz + vec2(0.08), box_min.xz + box_size.xz - vec2(0.08));
		vec3 local_pos = vec3(pos_xz.x, y_local, pos_xz.y);
		vec3 world_pos = (MODEL_MATRIX * vec4(local_pos, 1.0)).xyz;
		vec3 view_pos = (VIEW_MATRIX * vec4(world_pos, 1.0)).xyz;
		float dist = max(0.12, -view_pos.z);

		vec3 cam_to_b_world = normalize(world_pos - CAMERA_POSITION_WORLD);
		vec3 cam_to_b_local = normalize(transpose(mat3(MODEL_MATRIX)) * cam_to_b_world);
		mat3 local_to_view = mat3(VIEW_MATRIX) * mat3(MODEL_MATRIX);
		vec3 direct_rgb;
		vec2 spec_uv;
		eval_bubble_tank_lights(local_pos, cam_to_b_local, local_to_view, light_count, light_pos, light_dir, light_col, light_cone, direct_rgb, spec_uv);
		if (light_count <= 0) {
			direct_rgb = light_tint * clamp(light_gain * 0.85, 0.0, 2.2);
		}
		float direct_luma = dot(direct_rgb, vec3(0.299, 0.587, 0.114));

		float base_diam = (kind > 1.5 && kind < 2.5) ? 0.038 : ((kind > 2.5) ? 0.095 : 0.072);
		float diam = base_diam * size_scale * sub_scale * (0.74 + 0.52 * cycle) * plume_boost;
		// Keep true physical bubble scale at far distances (never swell into beach balls on zoom-out!):
		// only a tiny sub-pixel floor capped at 10m prevents close/mid micro-mist from aliasing out.
		diam = max(diam, min(dist, 10.0) * 0.0016 * clamp(size_scale, 0.45, 1.25));

		float big_w = smoothstep(0.04, 0.11, diam);
		float wobble_sq = 1.0 + 0.085 * big_w * sin(clock * 8.2 + seed * 51.0);
		float aspect_y = mix(0.98, 0.80, big_w) / wobble_sq;
		float aspect_x = wobble_sq;

		float pop_flash = smoothstep(0.91, 0.96, cycle) * (1.0 - smoothstep(0.96, 1.0, cycle));
		float end_fade = smoothstep(0.0, 0.06, cycle) * (1.0 - smoothstep(0.95, 1.0, cycle));
		float cam_collapse = smoothstep(0.24, 0.78, dist);
		// Smooth far-distance dissolution (full strength through mega-tank viewing distance, dissolves cleanly in hall overview)
		float far_fade = smoothstep(78.0, 34.0, dist);

		vec3 view_dir = normalize((INV_VIEW_MATRIX * vec4(0.0, 0.0, 1.0, 0.0)).xyz);
		float top_soft = mix(1.0, 0.65, smoothstep(0.68, 0.96, abs(view_dir.y)));
		vec3 ambient_col = light_tint * clamp(light_gain * 0.44, 0.0, 0.68);
		float beam_alpha_boost = clamp(direct_luma * 0.65 + light_gain * 0.56, 0.0, 1.25);

		v_alpha = clamp(end_fade * cam_collapse * far_fade * top_soft * mix(0.72, 1.0, big_w) * clamp(0.55 + density * 0.45, 0.4, 1.0) * beam_alpha_boost, 0.0, 1.0);
		#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
			vec3 e_col_lin = pow(max(e_col, vec3(1e-5)), vec3(2.2));
		#else
			vec3 e_col_lin = e_col;
		#endif
		v_tint = e_col_lin * (ambient_col + direct_rgb * 0.58);
		v_direct_light = direct_rgb;
		v_pop = pop_flash;
		v_view_depth = dist;
		v_spec_uv = spec_uv;
		v_seed_phase = seed;

		view_pos.x += VERTEX.x * diam * aspect_x;
		view_pos.y += VERTEX.y * diam * aspect_y;
		POSITION = PROJECTION_MATRIX * vec4(view_pos, 1.0);
	}
}

void fragment() {
	if (v_alpha <= 0.008) {
		discard;
	}
	vec2 q = (UV - vec2(0.5)) * 2.0;
	float r = length(q);
	if (r > 1.0) {
		discard;
	}
	float soft_depth = sample_bubble_soft_depth(depth_tex, SCREEN_UV, INV_PROJECTION_MATRIX, v_view_depth, 0.18);
	if (soft_depth <= 0.01) {
		discard;
	}
	vec4 shaded = shade_underwater_bubble(q, r, v_tint, v_direct_light, v_spec_uv, v_seed_phase, iridescence, v_pop, v_alpha * soft_depth);
	ALBEDO = shaded.rgb;
	ALPHA = shaded.a;
}
