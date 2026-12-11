shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled;

uniform float clock = 0.0;
uniform vec3 bubble_tint : source_color = vec3(0.84, 0.96, 1.0);
uniform vec3 box_min = vec3(-3.0, 0.1, -1.5);
uniform vec3 box_size = vec3(6.0, 2.6, 3.0);
uniform float bubble_alpha = 0.65;

varying float b_alpha;

void vertex() {
	float seed = INSTANCE_CUSTOM.x;
	float size_m = INSTANCE_CUSTOM.y;
	float rise_spd = INSTANCE_CUSTOM.z;
	float slot = INSTANCE_CUSTOM.w;

	float height_span = max(box_size.y - 0.12, 0.25);
	float cycle = fract(seed + clock * rise_spd / max(height_span, 0.8));
	float rise_curve = mix(cycle, cycle * cycle, 0.24);

	float wing_x = slot < 0.5 ? 0.22 : 0.78;
	float wing_z = slot < 0.5 ? 0.42 : 0.36;
	float jx = (fract(sin(seed * 78.233) * 43758.5453) - 0.5) * min(0.32, box_size.x * 0.08);
	float jz = (fract(sin(seed * 39.417) * 23421.631) - 0.5) * min(0.28, box_size.z * 0.08);
	float wt = clock * (2.2 + seed * 1.4) + seed * 37.7;
	float wobble = min(0.24, box_size.x * 0.04) * (0.25 + cycle * 1.15);

	vec3 local_pos = vec3(
		box_min.x + clamp(wing_x * box_size.x + jx + sin(wt) * wobble + cycle * min(0.35, box_size.x * 0.05), 0.12, max(box_size.x - 0.12, 0.15)),
		box_min.y + 0.06 + rise_curve * height_span,
		box_min.z + clamp(wing_z * box_size.z + jz + cos(wt * 0.86) * wobble, 0.12, max(box_size.z - 0.12, 0.15))
	);

	vec3 world_pos = (MODEL_MATRIX * vec4(local_pos, 1.0)).xyz;
	vec3 view_pos = (VIEW_MATRIX * vec4(world_pos, 1.0)).xyz;
	vec3 view_dir = normalize(world_pos - CAMERA_POSITION_WORLD);
	float top_fade = 1.0 - smoothstep(0.46, 0.78, abs(view_dir.y));
	float dist = max(0.0, -view_pos.z);
	float end_fade = smoothstep(0.0, 0.07, cycle) * (1.0 - smoothstep(0.90, 1.0, cycle));
	b_alpha = end_fade * exp(-dist * 0.065) * smoothstep(28.0, 14.0, dist) * top_fade * bubble_alpha;

	view_pos.xy += VERTEX.xy * size_m * (0.78 + 0.48 * cycle);
	POSITION = PROJECTION_MATRIX * vec4(view_pos, 1.0);
}

void fragment() {
	if (b_alpha <= 0.004) {
		discard;
	}
	vec2 q = (UV - vec2(0.5)) * 2.0;
	float r = length(q);
	if (r > 1.0) {
		discard;
	}
	float rim = smoothstep(0.42, 0.94, r) * (1.0 - smoothstep(0.94, 1.0, r));
	float spec = pow(clamp(1.0 - length(q - vec2(-0.26, -0.32)) * 2.1, 0.0, 1.0), 2.8);
	float inner = 0.10 * (1.0 - r);
	ALBEDO = bubble_tint * (0.42 + 0.74 * rim) + vec3(0.84, 0.96, 1.0) * spec;
	ALPHA = clamp((inner + 0.78 * rim + 0.65 * spec) * b_alpha, 0.0, 0.92);
}
