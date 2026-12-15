shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled;

uniform float clock = 0.0;
uniform vec3 box_min = vec3(-3.0, 0.1, -1.5);
uniform vec3 box_size = vec3(6.0, 4.0, 3.0);
uniform float light_gain = 1.0;
uniform vec3 light_tint : source_color = vec3(0.92, 0.98, 1.0);
uniform float ripple_strength = 0.80;

uniform vec4 emitter_pos[6];
uniform vec4 emitter_param[6];
uniform vec4 emitter_style[6];
uniform vec4 emitter_color[6];

varying float v_alpha;
varying float v_life;
varying vec3 v_col;

float hash1(float n) {
	return fract(sin(n * 127.1 + 311.7) * 43758.5453123);
}

void vertex() {
	float seed = INSTANCE_CUSTOM.x;
	float span_u = INSTANCE_CUSTOM.y;
	float rank = INSTANCE_CUSTOM.z;
	int idx = clamp(int(floor(INSTANCE_CUSTOM.w + 0.5)), 0, 5);

	vec4 e_pos = emitter_pos[idx];
	vec4 e_par = emitter_param[idx];
	vec4 e_sty = emitter_style[idx];
	vec3 e_col = emitter_color[idx].rgb;

	float enabled = e_pos.w;
	float density = e_sty.y;
	if (enabled < 0.5 || rank > density || density <= 0.005 || ripple_strength <= 0.005) {
		v_alpha = 0.0;
		v_life = 0.0;
		v_col = vec3(0.0);
		POSITION = vec4(2.0, 2.0, 2.0, 1.0);
	} else {
		float kind = e_sty.x;
		float width_frac = e_par.x;
		float yaw = e_par.y;
		float size_scale = e_par.z;
		float spd = e_par.w;

		float life = fract(seed + clock * (0.72 + spd * 0.45));
		float cy = cos(yaw);
		float sy = sin(yaw);
		mat2 rot = mat2(vec2(cy, -sy), vec2(sy, cy));

		vec2 center_xz = box_min.xz + box_size.xz * e_pos.xy;
		float h2 = hash1(seed * 91.7 + float(idx) * 17.3) * 2.0 - 1.0;
		vec2 off = vec2(0.0);
		if (kind < 0.5) {
			float r_sp = max(0.14, width_frac * min(box_size.x, box_size.z) * 0.65);
			float a = seed * 62.83 + floor(clock * 0.4) * 1.9;
			off = vec2(cos(a), sin(a)) * abs(span_u) * r_sp;
		} else if (kind < 1.5) {
			float bar_half = max(0.25, width_frac * box_size.x * 0.5);
			off = rot * vec2(span_u * bar_half, h2 * 0.16);
		} else if (kind < 2.5) {
			float sx = max(0.32, width_frac * box_size.x * 0.46);
			float sz = max(0.24, width_frac * box_size.z * 0.40);
			off = rot * vec2(span_u * sx, h2 * sz);
		} else {
			float r_sp = max(0.18, width_frac * min(box_size.x, box_size.z) * 0.78);
			float a = seed * 83.4;
			off = vec2(cos(a), sin(a)) * abs(span_u) * r_sp;
		}

		vec2 xz = clamp(center_xz + off, box_min.xz + vec2(0.12), box_min.xz + box_size.xz - vec2(0.12));
		float ring_diam = (0.12 + 0.44 * sqrt(life)) * clamp(size_scale, 0.55, 1.45) * (kind > 2.5 ? 1.28 : 1.0);
		float y_top = box_min.y + box_size.y - 0.012;
		vec3 local_pos = vec3(xz.x + VERTEX.x * ring_diam, y_top, xz.y + VERTEX.y * ring_diam);

		float fade = smoothstep(0.0, 0.12, life) * pow(1.0 - life, 1.35);
		v_life = life;
		v_alpha = clamp(fade * ripple_strength * clamp(0.45 + density * 0.55, 0.35, 1.0) * clamp(0.18 + light_gain * 0.85, 0.12, 1.4), 0.0, 0.92);
		#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
			vec3 e_col_lin = pow(max(e_col, vec3(1e-5)), vec3(2.2));
			float ring_hdr = 0.72;
		#else
			vec3 e_col_lin = e_col;
			float ring_hdr = 1.0;
		#endif
		v_col = mix(e_col_lin, vec3(0.96, 0.995, 1.0), 0.72) * mix(vec3(1.0), light_tint, 0.35) * clamp(0.35 + light_gain * 0.78, 0.15, 1.85) * ring_hdr;
		POSITION = PROJECTION_MATRIX * VIEW_MATRIX * MODEL_MATRIX * vec4(local_pos, 1.0);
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
	float ang = atan(q.y, q.x);
	float breakup = 0.52 + 0.48 * sin(ang * 3.0 + v_life * 4.5) * cos(ang * 2.0 - v_life * 3.2);
	float ring_r = mix(0.22, 0.88, v_life);
	float ring_w = mix(0.24, 0.15, v_life);
	float ring = exp(-pow((r - ring_r) / ring_w, 2.0)) * breakup * 0.34;
	float pop_dot = exp(-r * r * 18.0) * (1.0 - smoothstep(0.04, 0.30, v_life)) * 0.62;
	float a = clamp((ring + pop_dot) * v_alpha * 0.72, 0.0, 0.52);
	if (a <= 0.01) {
		discard;
	}
	ALBEDO = v_col;
	ALPHA = a;
}
