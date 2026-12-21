// Shared underwater lighting, caustics, normal-map decode, and ORM/eye helpers
// for all 4 runtime fish shaders (FishUnderwaterLit, BodyOpaque, BodyTranslucent, FinTranslucent).
// Single source of truth: eliminates 4x GLSL copy-paste drift across 84 display species.

vec2 fish_hash22(vec2 p) {
	p = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
	return fract(sin(p) * 43758.5453);
}

float fish_soft_caustic_cell(vec2 p, float t) {
	vec2 n = floor(p);
	vec2 f = fract(p);
	float d1 = 8.0;
	float d2 = 8.0;
	for (int j = -1; j <= 1; j++) {
		for (int i = -1; i <= 1; i++) {
			vec2 g = vec2(float(i), float(j));
			vec2 o = fish_hash22(n + g);
			o = 0.5 + 0.40 * sin(t + 6.28318 * o);
			vec2 r = g + o - f;
			float d = dot(r, r);
			if (d < d1) {
				d2 = d1;
				d1 = d;
			} else if (d < d2) {
				d2 = d;
			}
		}
	}
	float edge = sqrt(d2) - sqrt(d1);
	return pow(clamp(1.0 - smoothstep(0.0, 0.46, edge), 0.0, 1.0), 1.35);
}

float fish_soft_caustics(vec2 xz, float t) {
	vec2 p1 = xz * 1.45 + vec2(t * 0.20, -t * 0.14);
	mat2 rot = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	vec2 p2 = (rot * xz) * 2.25 + vec2(-t * 0.16, t * 0.21);
	float c1 = fish_soft_caustic_cell(p1, t * 1.05);
	float c2 = fish_soft_caustic_cell(p2, t * 1.35 + 1.9);
	return clamp(c1 * 0.62 + c2 * 0.48, 0.0, 1.25);
}

vec3 fish_decode_world_normal(
	vec3 world_n,
	vec3 world_t,
	vec3 world_b,
	bool front_facing,
	bool has_normal_tex,
	vec3 n_map,
	float normal_depth,
	out float ridge_len
) {
	vec3 n_w = normalize(world_n);
	if (!front_facing) {
		n_w = -n_w;
	}
	ridge_len = 0.0;
	if (has_normal_tex) {
		vec3 n_ts = n_map * 2.0 - 1.0;
		ridge_len = length(n_ts.xy);
		n_ts.xy *= normal_depth;
		vec3 t_w = normalize(world_t);
		vec3 b_w = normalize(world_b);
		if (!front_facing) {
			t_w = -t_w;
			b_w = -b_w;
		}
		n_w = normalize(t_w * n_ts.x + b_w * n_ts.y + n_w * max(n_ts.z, 0.1));
	}
	return n_w;
}

void fish_eval_orm_and_eye(
	bool has_orm_tex,
	bool has_ao_tex,
	vec3 orm,
	bool has_split_atlas_uv,
	bool pixel_is_fin,
	bool is_eye,
	vec2 uv,
	float default_rough,
	float default_metal,
	out float ao_val,
	out float rough_val,
	out float metal_val,
	out float eye_w
) {
	eye_w = is_eye ? 1.0 : 0.0;
	ao_val = 1.0;
	rough_val = pixel_is_fin ? 0.88 : default_rough;
	metal_val = pixel_is_fin ? 0.0 : default_metal;
	if (has_orm_tex) {
		if (has_ao_tex) {
			ao_val = orm.r;
		}
		float shark_eye_w = (!has_split_atlas_uv && !pixel_is_fin) ? (1.0 - smoothstep(0.24, 0.34, orm.g)) : 0.0;
		bool atlas_eye = has_split_atlas_uv && !pixel_is_fin && uv.x < 0.09 && uv.y > 0.82 && orm.g < 0.36;
		eye_w = (is_eye || atlas_eye) ? 1.0 : shark_eye_w;
		rough_val = mix(clamp(mix(orm.g, 0.62, pixel_is_fin ? 0.32 : 0.14), 0.28, 0.94), clamp(orm.g, 0.12, 0.45), eye_w);
		metal_val = mix(clamp(orm.b * 0.92, 0.0, 0.28), orm.b, eye_w);
	}
}

// Unified 360-degree neutral underwater hemisphere fill, sand bounce, dorsal caustics, satin roll, cornea glint & rim.
// Keeps near-glass fish color-true (exact Beer-Lambert distance absorption runs in TankWaterVolumeBox) while
// preventing pitch-black side flanks outside narrow overhead spotlights.
vec3 fish_eval_body_lighting(
	vec3 base_albedo,
	vec3 final_albedo,
	vec3 n_w,
	vec3 v_w,
	vec3 l_dir,
	vec3 tank_pos,
	float height_above_sand,
	float clock,
	float c_soft,
	float dorsal_wrap,
	float depth_atten,
	float ao_val,
	float rough_val,
	float metal_val,
	float eye_w,
	bool has_orm_tex,
	float scale_sheen,
	vec3 top_water_light,
	vec3 side_water_ambient,
	vec3 sand_bounce_color,
	vec3 caustic_color,
	float caustic_strength,
	float ambient_base_gain,
	out vec3 neutral_top_out
) {
	float up_factor = clamp(n_w.y * 0.5 + 0.5, 0.0, 1.0);
	float down_factor = smoothstep(0.26, -0.68, n_w.y);
	float sand_prox = exp(-height_above_sand * 0.12);
	float bounce_soft = 0.85 + 0.22 * fish_soft_caustics(tank_pos.xz * 0.45, clock * 0.65);

	vec3 neutral_side = mix(vec3(0.46, 0.50, 0.54), side_water_ambient, 0.24);
	vec3 neutral_top = mix(vec3(0.68, 0.72, 0.75), top_water_light, 0.30);
	neutral_top_out = neutral_top;

	vec3 hemi_ambient = mix(neutral_side * 0.86, neutral_top * 0.76, smoothstep(0.22, 0.92, up_factor));
	vec3 ambient_fill = final_albedo * hemi_ambient * 0.92 * depth_atten * mix(0.65, 1.0, ao_val) * mix(0.88, 1.0, clamp(ambient_base_gain, 0.0, 1.0));
	vec3 sand_bounce = final_albedo * sand_bounce_color * down_factor * sand_prox * bounce_soft * mix(0.68, 0.20, eye_w) * ao_val;
	vec3 caustic_lift = (1.0 - eye_w) * (final_albedo * mix(vec3(0.96), caustic_color, 0.40) * c_soft * dorsal_wrap * depth_atten * caustic_strength * 0.48 * ao_val);

	float ndotv = clamp(abs(dot(n_w, v_w)), 0.0, 1.0);
	float rim_wrap = pow(1.0 - ndotv, 2.6) * (0.35 + 0.65 * up_factor) * (1.0 - eye_w);
	vec3 water_rim = mix(final_albedo, neutral_top, 0.42) * rim_wrap * 0.22 * depth_atten * ao_val;

	vec3 half_vec = normalize(l_dir + v_w);
	float ndoth = clamp(dot(n_w, half_vec), 0.0, 1.0);
	vec3 satin_roll = vec3(0.0);
	if (eye_w < 1.0) {
		float effective_sheen = has_orm_tex ? (scale_sheen * (0.65 + 2.6 * metal_val) * (1.28 - rough_val)) : scale_sheen;
		float soft_satin = pow(ndoth, 6.5) * effective_sheen * depth_atten * smoothstep(-0.2, 0.6, n_w.y + 0.35);
		float wet_dorsal = pow(ndoth, 24.0) * dorsal_wrap * depth_atten * 0.32;
		satin_roll = mix(base_albedo, vec3(0.92, 0.96, 0.98), 0.58) * (soft_satin * 0.46 + wet_dorsal) * ao_val;
	}
	if (eye_w > 0.0) {
		float cornea_glint = pow(ndoth, 36.0) * 0.55 + pow(ndoth, 8.0) * 0.12;
		satin_roll = mix(satin_roll, neutral_top * cornea_glint * depth_atten, eye_w);
	}

	return ambient_fill + sand_bounce + caustic_lift + satin_roll + water_rim;
}
