shader_type spatial;
// Depth-correct forward translucent fin pass (render_priority = 125, AFTER water volume passes 123/124,
// BEFORE outer glass 127):
// - `depth_draw_never` ensures the opaque background seen THROUGH semi-transparent fin membranes receives its
//   EXACT deep water absorption & fog from Pass 123/124 (zero cutout halo!), while depth testing against opaque
//   fish bodies and rocks remains 100% exact.
// - Embeds analytical two-leg Beer-Lambert absorption + scatter fog at the fin's true 3D position!
render_mode blend_mix, depth_draw_never, cull_back, diffuse_burley, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic;
uniform bool has_albedo_tex = true;
uniform vec4 albedo_tint : source_color = vec4(1.0);
uniform bool use_vertex_color = false;
uniform bool is_fin = true;
uniform bool has_split_atlas_uv = true;
uniform float alpha_scissor = 0.45;

uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic;
uniform bool has_normal_tex = false;
uniform float normal_depth = 1.0;

uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap_anisotropic;
uniform bool has_orm_tex = false;
uniform bool has_ao_tex = false;

uniform float translucency_enable = 1.0;
uniform float fin_membrane_alpha = 0.34;
uniform float fin_ray_alpha = 0.84;
uniform float fin_pigment_opacity = 0.40;
uniform float fin_fresnel_boost = 0.30;
uniform float fin_translucency = 0.60;

uniform vec3 tank_origin_world = vec3(0.0, 0.0, 0.0);
uniform vec2 tank_half_xz = vec2(6.0, 4.0);
uniform float waterline = 3.2;
uniform float sand_y = -0.8;
uniform float clock = 0.0;
uniform vec3 light_tilt = vec3(0.24, 1.0, 0.18);
uniform vec3 top_water_light : source_color = vec3(0.78, 0.92, 0.95);
uniform vec3 side_water_ambient : source_color = vec3(0.18, 0.40, 0.52);
uniform vec3 sand_bounce_color : source_color = vec3(0.76, 0.78, 0.70);
uniform vec3 caustic_color : source_color = vec3(0.88, 0.96, 0.94);
uniform float caustic_strength = 0.48;
uniform float reflection_strength = 1.0;

// Embedded forward underwater transmission & scatter (matches TankWaterVolumeBoxMul/Add without depth-buffer error!)
uniform vec3 water_extinction = vec3(2.45, 0.95, 0.62);
uniform float water_visibility_m = 8.0;
uniform float water_strength = 0.0;
uniform float water_scatter_fog = 0.0;
uniform vec3 water_shallow_tint : source_color = vec3(0.18, 0.51, 0.61);
uniform vec3 water_deep_tint : source_color = vec3(0.04, 0.16, 0.26);
uniform float water_vertical_decay = 0.22;
uniform float water_surface_glow = 1.0;

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying vec3 v_world_tangent;
varying vec3 v_world_binormal;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_world_tangent = normalize((MODEL_MATRIX * vec4(TANGENT, 0.0)).xyz);
	v_world_binormal = normalize((MODEL_MATRIX * vec4(BINORMAL, 0.0)).xyz);
}

// Fast analytical 2-wave underwater shimmer (replaces 18-iteration Voronoi on thin translucent membranes!)
float fast_fin_shimmer(vec2 xz, float t) {
	float w1 = sin(xz.x * 4.2 + xz.y * 2.6 + t * 1.45);
	float w2 = cos(xz.x * 3.1 - xz.y * 5.0 - t * 1.20);
	return clamp(0.45 + 0.32 * (w1 * w2 + 0.5 * w1), 0.0, 1.0);
}

float overhead_pools_fast(vec2 xz) {
	vec2 nxz = xz / max(tank_half_xz, vec2(0.5));
	float p = exp(-dot(nxz * vec2(1.4, 1.1), nxz * vec2(1.4, 1.1)));
	return clamp(0.42 + p * 0.80, 0.0, 1.22);
}

void fragment() {
	bool pixel_is_fin = has_split_atlas_uv ? (UV.x >= 0.5) : is_fin;
	if (!pixel_is_fin) {
		discard;
	}

	vec4 tex = has_albedo_tex ? texture(albedo_tex, UV) : vec4(1.0);
	float tex_alpha = tex.a * albedo_tint.a;
	if (tex_alpha < alpha_scissor) {
		discard;
	}

	vec3 base_albedo = tex.rgb * albedo_tint.rgb;
	if (use_vertex_color) {
		base_albedo *= COLOR.rgb;
	}

	vec3 n_w = normalize(v_world_normal);
	float normal_ray_ridge = 0.0;
	if (has_normal_tex) {
		vec3 n_map = texture(normal_tex, UV).rgb;
		NORMAL_MAP = n_map;
		NORMAL_MAP_DEPTH = normal_depth;
		vec3 n_ts = n_map * 2.0 - 1.0;
		normal_ray_ridge = length(n_ts.xy);
		n_ts.xy *= normal_depth;
		vec3 t_w = normalize(v_world_tangent);
		vec3 b_w = normalize(v_world_binormal);
		n_w = normalize(t_w * n_ts.x + b_w * n_ts.y + n_w * max(n_ts.z, 0.1));
	}

	float ao_val = 1.0;
	float rough_val = 0.84;
	if (has_orm_tex) {
		vec3 orm = texture(orm_tex, UV).rgb;
		if (has_ao_tex) {
			ao_val = orm.r;
		}
		rough_val = clamp(mix(orm.g, 0.62, 0.32), 0.28, 0.94);
	}

	vec3 v_w = normalize(CAMERA_POSITION_WORLD - v_world_pos);
	float ndotv = clamp(abs(dot(n_w, v_w)), 0.0, 1.0);
	float fresnel = pow(1.0 - ndotv, 2.2);

	vec3 tank_pos = v_world_pos - tank_origin_world;
	float depth_below = max(0.0, waterline - tank_pos.y);
	float height_above_sand = max(0.0, tank_pos.y - sand_y);
	vec3 l_dir = normalize(light_tilt);

	float pool = overhead_pools_fast(tank_pos.xz);
	float c_soft = fast_fin_shimmer(tank_pos.xz, clock);
	float dorsal_wrap = smoothstep(-0.18, 0.72, dot(n_w, l_dir));
	float depth_atten = exp(-depth_below * 0.10);

	// Automatic Fin-Ray vs Membrane vs Pigment separation (evaluate perceptual luma/sat in sRGB under Forward+!)
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		vec3 srgb_alb = pow(max(base_albedo, vec3(1e-5)), vec3(0.4545));
	#else
		vec3 srgb_alb = base_albedo;
	#endif
	float luma = dot(srgb_alb, vec3(0.299, 0.587, 0.114));
	float cmax = max(srgb_alb.r, max(srgb_alb.g, srgb_alb.b));
	float cmin = min(srgb_alb.r, min(srgb_alb.g, srgb_alb.b));
	float sat = (cmax > 0.001) ? ((cmax - cmin) / cmax) : 0.0;

	float ray_norm = smoothstep(0.04, 0.24, normal_ray_ridge);
	vec3 blur_rgb = textureLod(albedo_tex, UV, 2.8).rgb * albedo_tint.rgb;
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		vec3 blur_srgb = pow(max(blur_rgb, vec3(1e-5)), vec3(0.4545));
	#else
		vec3 blur_srgb = blur_rgb;
	#endif
	float blur_luma = dot(blur_srgb, vec3(0.299, 0.587, 0.114));
	float ray_hp = smoothstep(0.015, 0.11, abs(luma - blur_luma));
	float dark_band = smoothstep(0.42, 0.14, luma);
	float pigment_w = clamp(max(sat * 0.95, dark_band * 1.18), 0.0, 1.0) * fin_pigment_opacity;
	float bright_root = smoothstep(0.72, 0.90, luma) * 0.26;

	float ray_w = clamp(max(ray_norm * 0.85, ray_hp * 0.80) + pigment_w + bright_root, 0.0, 1.0);
	float membrane_factor = 1.0 - ray_w;

	float fin_a = mix(fin_membrane_alpha, fin_ray_alpha, ray_w);
	fin_a = clamp(fin_a + fresnel * fin_fresnel_boost * (1.0 - fin_a), 0.14, 0.96);
	float edge_fade = smoothstep(alpha_scissor, min(0.95, alpha_scissor + 0.25), tex_alpha);
	float out_alpha = mix(1.0, fin_a * mix(0.78, 1.0, edge_fade), translucency_enable);

	float c_active = clamp(caustic_strength * reflection_strength, 0.0, 1.1);
	float dapple_mod = mix(1.0, mix(0.88, 1.16, c_soft), dorsal_wrap * c_active);
	vec3 final_albedo = base_albedo * dapple_mod * mix(1.0, ao_val, 0.65);

	ALBEDO = final_albedo;
	ALPHA = out_alpha;
	AO = ao_val;
	ROUGHNESS = rough_val;
	SPECULAR = mix(0.14, 0.30, fresnel);
	METALLIC = 0.0;

	float up_factor = clamp(n_w.y * 0.5 + 0.5, 0.0, 1.0);
	float down_factor = smoothstep(0.22, -0.70, n_w.y);
	float sand_prox = exp(-height_above_sand * 0.50);

	vec3 hemi_ambient = mix(side_water_ambient * 0.85, top_water_light * 0.42, smoothstep(0.35, 0.95, up_factor));
	vec3 ambient_fill = final_albedo * hemi_ambient * (0.26 + 0.24 * pool) * depth_atten * ao_val;
	vec3 sand_bounce = final_albedo * sand_bounce_color * down_factor * sand_prox * pool * 0.38 * ao_val;
	vec3 caustic_lift = final_albedo * caustic_color * c_soft * dorsal_wrap * depth_atten * pool * caustic_strength * 0.26 * ao_val;

	vec3 fin_sss = vec3(0.0);
	if (fin_translucency > 0.01) {
		float backlit = pow(clamp(dot(-v_w, normalize(l_dir + n_w * 0.35)), 0.0, 1.0), 1.4);
		float overhead_trans = smoothstep(-0.2, 0.85, l_dir.y);
		vec3 fin_tint = mix(base_albedo * 1.25 + vec3(0.06), top_water_light, 0.38);
		float sss_w = mix(0.45, 1.35, membrane_factor);
		fin_sss = fin_tint * (0.18 * overhead_trans * pool + 0.40 * backlit * pool + 0.22 * fresnel * pool) * fin_translucency * sss_w * depth_atten;
	}

	vec3 fin_emit = (ambient_fill + sand_bounce + caustic_lift + fin_sss) * reflection_strength;

	// Embedded forward underwater optical integration (exact fin 3D position -> camera entry in tank box)
	if (water_strength > 0.001 || water_scatter_fog > 0.001) {
		vec3 cam_local = CAMERA_POSITION_WORLD - tank_origin_world;
		vec3 ray_vec = tank_pos - cam_local;
		float ray_dist = length(ray_vec);
		vec3 ray_dir = ray_vec / max(ray_dist, 0.0001);
		vec3 safe_d = mix(vec3(-1e-6), vec3(1e-6), greaterThanEqual(ray_dir, vec3(0.0)));
		safe_d = mix(ray_dir, safe_d, lessThan(abs(ray_dir), vec3(1e-6)));
		vec3 bmin = vec3(-tank_half_xz.x, 0.0, -tank_half_xz.y);
		vec3 bmax = vec3(tank_half_xz.x, max(waterline, 0.1), tank_half_xz.y);
		vec3 t1 = (bmin - cam_local) / safe_d;
		vec3 t2 = (bmax - cam_local) / safe_d;
		vec3 tmin = min(t1, t2);
		float t_enter = max(0.0, max(tmin.x, max(tmin.y, tmin.z)));
		float wet_len = max(0.0, ray_dist - t_enter);

		// Exact parity with TankWaterVolumeBoxMul.gdshader (two-leg spectral absorption + particulate turbidity + far compression)
		float inv_vis = 1.0 / max(water_visibility_m, 0.5);
		float sigma_s = max(water_scatter_fog, 0.0) * inv_vis;
		vec3 ext = water_extinction * inv_vis * max(water_strength, 0.0);
		vec3 ext_total = ext + vec3(sigma_s * 0.85);
		float eff_depth = (depth_below * 1.28) / (1.0 + depth_below * 0.07);
		float min_e = min(ext.r, min(ext.g, ext.b));
		vec3 ext_down = (ext - vec3(min_e)) * 0.96 + vec3(min_e) * 0.84 + vec3(sigma_s * 0.92);
		float eff_wet = wet_len / (1.0 + wet_len * 0.055);
		vec3 trans = exp(-ext_down * eff_depth) * exp(-ext_total * eff_wet);
		#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
			trans = pow(max(clamp(trans, vec3(0.0), vec3(1.0)), vec3(1e-5)), vec3(2.2));
		#endif

		ALBEDO = final_albedo * trans;
		fin_emit *= trans;
		if (water_scatter_fog > 0.001 && wet_len > 0.001) {
			float h_frac = clamp(tank_pos.y / max(waterline, 0.1), 0.0, 1.0);
			float down_l = exp(-depth_below * water_vertical_decay);
			vec3 w_col = mix(water_deep_tint, water_shallow_tint, pow(h_frac, 0.70));
			vec3 fog_a = vec3(1.0) - exp(-ext * wet_len);
			float scalar_fog = 1.0 - exp(-inv_vis * water_scatter_fog * wet_len * 0.85);
			#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
				float fog_scale = 0.55;
			#else
				float fog_scale = 1.0;
			#endif
			fin_emit += w_col * down_l * water_surface_glow * max(fog_a * water_scatter_fog, vec3(scalar_fog * 0.55)) * fog_scale;
		}
	}

	EMISSION = fin_emit;
}
