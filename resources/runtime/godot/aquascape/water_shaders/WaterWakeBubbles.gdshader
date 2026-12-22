shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled;
#include "res://scripts/aquarium/water_shaders/BubbleOptics.gdshaderinc"

uniform sampler2D depth_tex : hint_depth_texture, repeat_disable, filter_nearest;
uniform float clock = 0.0;
uniform vec3 box_min = vec3(-3.0, 0.1, -1.5);
uniform vec3 box_size = vec3(6.0, 4.0, 3.0);
uniform float light_gain = 1.0;
uniform vec3 light_tint : source_color = vec3(0.90, 0.97, 1.0);
uniform float wake_alpha = 0.65;
uniform float iridescence = 0.35;
uniform mat4 tank_inv_xform = mat4(1.0);

uniform int light_count = 0;
uniform vec4 light_pos[6];
uniform vec4 light_dir[6];
uniform vec4 light_col[6];
uniform vec4 light_cone[6];

varying float v_alpha;
varying vec3 v_tint;
varying vec3 v_direct_light;
varying float v_view_depth;
varying vec2 v_spec_uv;
varying float v_seed_phase;

void vertex() {
	float spawn_t = INSTANCE_CUSTOM.x;
	float base_diam = INSTANCE_CUSTOM.y;
	float rise_spd = INSTANCE_CUSTOM.z;
	float seed = INSTANCE_CUSTOM.w;

	float age = clock - spawn_t;
	float max_life = mix(2.2, 4.4, fract(seed * 7.31));
	if (spawn_t <= 0.0 || age < 0.0 || age > max_life || base_diam <= 0.001 || wake_alpha <= 0.005) {
		v_alpha = 0.0;
		v_tint = vec3(0.0);
		v_direct_light = vec3(0.0);
		v_view_depth = 1.0;
		v_spec_uv = vec2(-0.26, -0.32);
		v_seed_phase = 0.0;
		POSITION = vec4(2.0, 2.0, 2.0, 1.0);
	} else {
		float life = clamp(age / max_life, 0.0, 1.0);
		float rise_y = age * rise_spd * (0.72 + 0.45 * life);
		float wt = age * (3.8 + seed * 2.2) + seed * 47.0;
		float wob = (0.025 + 0.085 * life);
		vec3 disp = vec3(sin(wt) * wob, rise_y, cos(wt * 0.87) * wob);

		vec3 world_pos = (MODEL_MATRIX * vec4(disp, 1.0)).xyz;
		vec3 local_pos = (tank_inv_xform * vec4(world_pos, 1.0)).xyz;
		float waterline_y = box_min.y + box_size.y;
		if (local_pos.y > waterline_y) {
			v_alpha = 0.0;
			v_tint = vec3(0.0);
			v_direct_light = vec3(0.0);
			v_view_depth = 1.0;
			v_spec_uv = vec2(-0.26, -0.32);
			v_seed_phase = 0.0;
			POSITION = vec4(2.0, 2.0, 2.0, 1.0);
		} else {
			float surf_fade = smoothstep(waterline_y, waterline_y - 0.14, local_pos.y);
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

			float diam = max(base_diam * (0.78 + 0.42 * life), min(dist, 8.0) * 0.0014);
			float far_fade = smoothstep(48.0, 18.0, dist);
			float fade = smoothstep(0.0, 0.08, life) * (1.0 - smoothstep(0.72, 1.0, life)) * surf_fade * smoothstep(0.20, 0.65, dist) * far_fade;
			vec3 ambient_col = light_tint * clamp(light_gain * 0.46, 0.0, 0.70);

			v_alpha = clamp(fade * wake_alpha * clamp(light_gain * 1.08, 0.0, 1.2), 0.0, 0.92);
			v_tint = vec3(0.86, 0.97, 1.0) * (ambient_col + direct_rgb * 0.55);
			v_direct_light = direct_rgb;
			v_view_depth = dist;
			v_spec_uv = spec_uv;
			v_seed_phase = seed;

			view_pos.xy += VERTEX.xy * diam;
			POSITION = PROJECTION_MATRIX * vec4(view_pos, 1.0);
		}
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
	float soft_depth = sample_bubble_soft_depth(depth_tex, SCREEN_UV, INV_PROJECTION_MATRIX, v_view_depth, 0.14);
	if (soft_depth <= 0.01) {
		discard;
	}
	vec4 shaded = shade_underwater_bubble(q, r, v_tint, v_direct_light, v_spec_uv, v_seed_phase, iridescence, 0.0, v_alpha * soft_depth);
	ALBEDO = shaded.rgb;
	ALPHA = shaded.a;
}
