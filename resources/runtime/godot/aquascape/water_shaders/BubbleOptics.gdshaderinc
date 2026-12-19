// Shared underwater bubble optical functions used by BOTH WaterCustomBubbles.gdshader
// and WaterWakeBubbles.gdshader:
// 1. Per-bubble 6-light Henyey-Greenstein Mie forward scatter + dynamic specular tracking
// 2. Renderer-agnostic hardware soft-depth fade (OpenGL Compatibility + Forward+/Metal Reverse-Z)
// 3. Physical Snell TIR silver rim + thin-film iridescent sheen + dual specular glints

void eval_bubble_tank_lights(
	vec3 local_pos,
	vec3 cam_to_bubble_local,
	mat3 local_to_view,
	int count,
	vec4 l_pos[6],
	vec4 l_dir[6],
	vec4 l_col[6],
	vec4 l_cone[6],
	out vec3 out_rgb,
	out vec2 out_spec_uv
) {
	out_rgb = vec3(0.0);
	out_spec_uv = vec2(-0.28, -0.34);
	float best_w = 0.0;
	for (int i = 0; i < 6; i++) {
		if (i >= count) break;
		float energy = l_col[i].w;
		if (energy <= 0.001) continue;
		float ltype = l_pos[i].w;
		vec3 to_light;
		float atten = 1.0;
		float g_mie = 0.65;
		if (ltype > 2.5) {
			to_light = normalize(-l_dir[i].xyz);
			g_mie = 0.84;
		} else {
			vec3 delta = l_pos[i].xyz - local_pos;
			float d = length(delta);
			to_light = delta / max(d, 0.001);
			float range_m = max(l_dir[i].w, 1.0);
			atten = pow(clamp(1.0 - d / range_m, 0.0, 1.0), max(l_cone[i].z, 0.25));
			if (ltype < 0.5 || (ltype > 1.5 && ltype < 2.5)) {
				float cos_a = dot(-to_light, normalize(l_dir[i].xyz));
				atten *= smoothstep(l_cone[i].x, l_cone[i].y, cos_a);
			}
		}
		if (atten <= 0.002) continue;
		float cos_theta = dot(cam_to_bubble_local, -to_light);
		float g2 = g_mie * g_mie;
		float hg = (1.0 - g2) / pow(max(1.0 + g2 - 2.0 * g_mie * cos_theta, 0.12), 1.5);
		float mie_boost = clamp(0.45 + hg * 0.34, 0.40, 2.85);
		float w = energy * atten * (0.72 + 0.58 * mie_boost);
		out_rgb += l_col[i].rgb * w;
		if (w > best_w) {
			best_w = w;
			vec3 lv = normalize(local_to_view * to_light);
			vec2 sp = vec2(lv.x, -lv.y);
			float sl = length(sp);
			if (sl > 0.05) {
				out_spec_uv = (sp / sl) * min(0.46, 0.22 + sl * 0.24);
			}
		}
	}
}

float sample_bubble_soft_depth(sampler2D depth_tex, vec2 screen_uv, mat4 inv_proj, float view_depth, float fade_m) {
	float raw_d = texture(depth_tex, screen_uv).r;
	if (raw_d <= 0.00001 || raw_d >= 0.99999) {
		return 1.0;
	}
	#if CURRENT_RENDERER == RENDERER_COMPATIBILITY
		float ndc_z = raw_d * 2.0 - 1.0;
	#else
		float ndc_z = raw_d;
	#endif
	vec4 scene_v = inv_proj * vec4(screen_uv * 2.0 - 1.0, ndc_z, 1.0);
	float scene_dist = -scene_v.z / max(abs(scene_v.w), 0.0001);
	return smoothstep(0.0, fade_m, scene_dist - view_depth);
}

vec4 shade_underwater_bubble(
	vec2 q,
	float r,
	vec3 tint,
	vec3 direct_light,
	vec2 spec_uv,
	float seed_phase,
	float irid_strength,
	float pop_flash,
	float base_alpha
) {
	float rim = pow(smoothstep(0.40, 0.93, r), 1.72) * smoothstep(1.0, 0.90, r);
	float spec_top = pow(clamp(1.0 - length(q - spec_uv) * 2.45, 0.0, 1.0), 3.6);
	float spec_bot = pow(clamp(1.0 - length(q + spec_uv * 0.92) * 2.15, 0.0, 1.0), 2.8) * 0.44;
	float core = 0.12 * (1.0 - r * 0.62);

	float irid_phase = r * 5.6 + seed_phase * 6.2831853 + q.x * 1.4 - q.y * 1.1;
	vec3 irid_col = 0.56 + 0.44 * cos(vec3(0.0, 2.09439, 4.18879) + irid_phase);
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		irid_col = pow(max(irid_col, vec3(1e-5)), vec3(2.2));
		float bub_hdr = 0.72;
	#else
		float bub_hdr = 1.0;
	#endif
	float irid_w = clamp(irid_strength, 0.0, 1.0) * rim * 0.46;

	float lit_scale = clamp(max(max(direct_light.r, direct_light.g), direct_light.b) * 2.2 + max(max(tint.r, tint.g), tint.b) * 2.0, 0.0, 1.0);
	vec3 spec_col = mix(vec3(0.98, 0.995, 1.0), clamp(direct_light, vec3(0.25), vec3(2.4)), 0.45) * lit_scale;
	vec3 rim_col = mix(tint * 1.15, irid_col * (0.75 + 0.55 * clamp(direct_light, vec3(0.2), vec3(1.8))) * lit_scale, irid_w);
	vec3 col = (tint * 0.44 + rim_col * (0.78 * rim) + spec_col * (spec_top * 1.32 + spec_bot * 0.52 + pop_flash * 0.92)) * bub_hdr;
	float alpha = clamp((core + rim * 0.88 + spec_top * 0.95 + spec_bot * 0.42 + pop_flash * 0.58) * base_alpha * lit_scale, 0.0, 0.95);
	return vec4(col, alpha);
}
