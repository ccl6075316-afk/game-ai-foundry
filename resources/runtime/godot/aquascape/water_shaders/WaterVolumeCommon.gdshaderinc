// Shared ray-volume geometry helpers used by both TankWaterVolume.gdshader (Pass 2 blend_add)
// and TankWaterVolumeMul.gdshader (Pass 1 blend_mul). Zero duplicated projection/ray-clip math.

vec3 unproject(vec2 uv, float depth, mat4 inverse_projection, mat4 inverse_view) {
	vec3 ndc;
	#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
		ndc = vec3(uv, depth) * 2.0 - 1.0;
	#else
		ndc = vec3(uv * 2.0 - 1.0, depth);
	#endif
	vec4 p = inverse_projection * vec4(ndc, 1.0);
	return (inverse_view * vec4(p.xyz / p.w, 1.0)).xyz;
}

float front_wave_height(vec2 xz_m, float t, float wave_amp) {
	float h = 0.0;
	h += exp(sin(dot(xz_m, vec2(0.94, 0.34)) * 1.05 + t * 1.05) - 1.0) * 0.30;
	h += exp(sin(dot(xz_m, vec2(-0.28, 0.96)) * 1.49 + t * 1.21 + 1.73) - 1.0) * 0.186;
	h += exp(sin(dot(xz_m, vec2(-0.88, -0.47)) * 2.12 + t * 1.39 + 3.46) - 1.0) * 0.115;
	return (h - 0.30) * wave_amp * 2.2;
}

vec2 ray_box(vec3 p, vec3 d, float distance_to_hit, float top_local) {
	vec3 safe_d = mix(vec3(-1e-6), vec3(1e-6), greaterThanEqual(d, vec3(0.0)));
	safe_d = mix(d, safe_d, lessThan(abs(d), vec3(1e-6)));
	vec3 a = (vec3(-3.0, 0.0, -1.5) - p) / safe_d;
	vec3 b = (vec3(3.0, top_local, 1.5) - p) / safe_d;
	vec3 mn = min(a, b);
	vec3 mx = max(a, b);
	return vec2(max(0.0, max(mn.x, max(mn.y, mn.z))), min(distance_to_hit, min(mx.x, min(mx.y, mx.z))));
}

vec2 clip_ellipse(vec3 p, vec3 d, vec2 seg) {
	vec2 pe = vec2(p.x / 3.0, p.z / 1.5);
	vec2 de = vec2(d.x / 3.0, d.z / 1.5);
	float a = dot(de, de);
	float b = dot(pe, de);
	float c = dot(pe, pe) - 1.0;
	if (a < 1e-7) {
		return c <= 0.0 ? seg : vec2(1.0, -1.0);
	}
	float disc = b * b - a * c;
	if (disc < 0.0) {
		return vec2(1.0, -1.0);
	}
	float r = sqrt(disc);
	return vec2(max(seg.x, (-b - r) / a), min(seg.y, (-b + r) / a));
}
