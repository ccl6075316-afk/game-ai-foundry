shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled, blend_add;

uniform float clock = 0.0;
uniform vec3 mote_color : source_color = vec3(0.76, 0.90, 0.92);
uniform float visibility_m = 8.0;
uniform float density_alpha = 0.34;
uniform vec3 box_min = vec3(-3.0, 0.1, -1.5);
uniform vec3 box_size = vec3(6.0, 2.6, 3.0);
uniform float is_ellipse = 0.0;

varying float v_alpha;

void vertex() {
	float phase = INSTANCE_CUSTOM.x * 6.2831853;
	float size_m = INSTANCE_CUSTOM.y;
	float speed = INSTANCE_CUSTOM.z;
	float y_norm = INSTANCE_CUSTOM.w;

	vec3 local_pos = vec3(
		box_min.x + mod((INSTANCE_CUSTOM.x * box_size.x + clock * speed), max(box_size.x, 0.1)),
		box_min.y + clamp(y_norm * box_size.y + sin(clock * 0.52 + phase) * min(0.11, box_size.y * 0.06), 0.04, max(box_size.y - 0.04, 0.05)),
		box_min.z + clamp(fract(sin(phase * 12.9898) * 43758.5453) * box_size.z + cos(clock * 0.38 - phase * 0.7) * min(0.12, box_size.z * 0.06), 0.04, max(box_size.z - 0.04, 0.05))
	);

	vec2 half_xz = max(box_size.xz * 0.5, vec2(0.1));
	vec2 center_xz = box_min.xz + half_xz;
	vec2 norm_xz = (local_pos.xz - center_xz) / half_xz;
	float edge_fade = is_ellipse > 0.5
		? smoothstep(0.96, 0.74, length(norm_xz))
		: smoothstep(0.96, 0.76, max(abs(norm_xz.x), abs(norm_xz.y)));
	float y_edge = smoothstep(0.0, 0.08, y_norm) * smoothstep(1.0, 0.90, y_norm);

	vec3 world_pos = (MODEL_MATRIX * vec4(local_pos, 1.0)).xyz;
	vec3 view_pos = (VIEW_MATRIX * vec4(world_pos, 1.0)).xyz;
	vec3 view_dir = normalize(world_pos - CAMERA_POSITION_WORLD);
	float top_fade = 1.0 - smoothstep(0.48, 0.80, abs(view_dir.y));
	float dist = max(0.0, -view_pos.z);
	float near_fade = smoothstep(0.35, 1.25, dist);
	float far_fade = exp(-dist / max(visibility_m * 0.95, 2.2)) * smoothstep(28.0, 14.0, dist);
	float top_boost = mix(0.58, 1.28, y_norm);
	float twinkle = 0.72 + 0.28 * sin(clock * 1.7 + phase * 3.1);
	v_alpha = near_fade * far_fade * edge_fade * y_edge * top_boost * twinkle * top_fade * density_alpha;

	view_pos.xy += VERTEX.xy * size_m;
	POSITION = PROJECTION_MATRIX * vec4(view_pos, 1.0);
}

void fragment() {
	if (v_alpha <= 0.002) {
		discard;
	}
	float r = length(UV - vec2(0.5)) * 2.0;
	if (r >= 1.0) {
		discard;
	}
	// Crisp illuminated pinpoint plankton/dust core with delicate halo (no puffy haze blobs)
	float halo = pow(clamp(1.0 - r, 0.0, 1.0), 3.0);
	float core = smoothstep(0.42, 0.0, r) * 0.65;
	float soft = clamp(halo + core, 0.0, 1.25);
	ALBEDO = mote_color * soft * v_alpha;
	ALPHA = clamp(soft * v_alpha, 0.0, 1.0);
}
