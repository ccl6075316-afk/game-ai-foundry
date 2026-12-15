shader_type spatial;
render_mode depth_draw_always, cull_disabled, diffuse_burley, specular_schlick_ggx;

// Pass 1 (Body + Eye + Mouth): 100% depth-buffered (NO `ALPHA` output -> zero back-wall sorting stripes & zero eye/mouth culling!).
// Fin pixels (UV.x >= 0.5) are discarded here and rendered in `next_pass` (FishUnderwaterFinPass.gdshader) with true alpha blending.
// For T1 translucent small fish (body_translucency > 0), softly refracts the opaque aquarium backdrop via `hint_screen_texture`
// through thin dorsal/rear muscle while keeping eyes, vivid neon stripes, and silvery gut sac 100% crisp and solid.

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic;
uniform bool has_albedo_tex = true;
uniform vec4 albedo_tint : source_color = vec4(1.0);
uniform bool use_vertex_color = false;
uniform bool is_fin = false;
uniform bool is_eye = false;
uniform bool has_split_atlas_uv = true;

uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic;
uniform bool has_normal_tex = false;
uniform float normal_depth = 1.0;

uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap_anisotropic;
uniform bool has_orm_tex = false;
uniform bool has_ao_tex = false;

uniform sampler2D screen_tex : hint_screen_texture, filter_linear_mipmap;

uniform float translucency_enable = 1.0;
uniform float body_translucency = 0.0;
uniform float body_pigment_protect = 0.88;
uniform float model_len_local = 1.0;
uniform float body_trans_x_start = 0.20;
uniform vec3 body_trans_tint : source_color = vec3(0.86, 0.96, 0.98);

uniform float wet_roughness = 0.72;
uniform float wet_specular = 0.16;
uniform float scale_metallic = 0.04;
uniform float scale_sheen = 0.18;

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
uniform float caustic_strength = 0.52;
uniform float reflection_strength = 1.0;

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying vec3 v_world_tangent;
varying vec3 v_world_binormal;
varying vec3 v_local_pos;

void vertex() {
	v_local_pos = VERTEX;
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_world_tangent = normalize((MODEL_MATRIX * vec4(TANGENT, 0.0)).xyz);
	v_world_binormal = normalize((MODEL_MATRIX * vec4(BINORMAL, 0.0)).xyz);
}

vec2 hash22(vec2 p) {
	p = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
	return fract(sin(p) * 43758.5453);
}

float soft_caustic_cell(vec2 p, float t) {
	vec2 n = floor(p);
	vec2 f = fract(p);
	float d1 = 8.0;
	float d2 = 8.0;
	for (int j = -1; j <= 1; j++) {
		for (int i = -1; i <= 1; i++) {
			vec2 g = vec2(float(i), float(j));
			vec2 o = hash22(n + g);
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

float soft_fish_caustics(vec2 xz, float t) {
	vec2 p1 = xz * 1.45 + vec2(t * 0.20, -t * 0.14);
	mat2 rot = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
	vec2 p2 = (rot * xz) * 2.25 + vec2(-t * 0.16, t * 0.21);
	float c1 = soft_caustic_cell(p1, t * 1.05);
	float c2 = soft_caustic_cell(p2, t * 1.35 + 1.9);
	return clamp(c1 * 0.62 + c2 * 0.48, 0.0, 1.25);
}

float overhead_pools(vec2 xz) {
	vec2 nxz = xz / max(tank_half_xz, vec2(0.5));
	float p0 = exp(-dot((nxz - vec2(-0.48, 0.10)) * vec2(2.25, 1.44), (nxz - vec2(-0.48, 0.10)) * vec2(2.25, 1.44)));
	float p1 = exp(-dot((nxz - vec2(0.0, 0.04)) * vec2(1.95, 1.36), (nxz - vec2(0.0, 0.04)) * vec2(1.95, 1.36)));
	float p2 = exp(-dot((nxz - vec2(0.48, 0.10)) * vec2(2.25, 1.44), (nxz - vec2(0.48, 0.10)) * vec2(2.25, 1.44)));
	return clamp(0.38 + p0 * 0.68 + p1 * 0.92 + p2 * 0.68, 0.0, 1.25);
}

void fragment() {
	bool pixel_is_fin = has_split_atlas_uv ? (UV.x >= 0.5) : is_fin;
	if (pixel_is_fin) {
		discard;
	}

	vec4 tex = has_albedo_tex ? texture(albedo_tex, UV) : vec4(1.0);
	vec3 base_albedo = tex.rgb * albedo_tint.rgb;
	if (use_vertex_color) {
		base_albedo *= COLOR.rgb;
	}

	vec3 n_w = normalize(v_world_normal);
	if (!FRONT_FACING) {
		n_w = -n_w;
	}
	if (has_normal_tex) {
		vec3 n_map = texture(normal_tex, UV).rgb;
		NORMAL_MAP = n_map;
		NORMAL_MAP_DEPTH = normal_depth;
		vec3 n_ts = n_map * 2.0 - 1.0;
		n_ts.xy *= normal_depth;
		vec3 t_w = normalize(v_world_tangent);
		vec3 b_w = normalize(v_world_binormal);
		if (!FRONT_FACING) {
			t_w = -t_w;
			b_w = -b_w;
		}
		n_w = normalize(t_w * n_ts.x + b_w * n_ts.y + n_w * max(n_ts.z, 0.1));
	}

	float eye_w = is_eye ? 1.0 : 0.0;
	float ao_val = 1.0;
	float rough_val = wet_roughness;
	float metal_val = scale_metallic;
	if (has_orm_tex) {
		vec3 orm = texture(orm_tex, UV).rgb;
		if (has_ao_tex) {
			ao_val = orm.r;
		}
		float shark_eye_w = (!has_split_atlas_uv) ? (1.0 - smoothstep(0.24, 0.34, orm.g)) : 0.0;
		bool atlas_eye = has_split_atlas_uv && UV.x < 0.09 && UV.y > 0.82 && orm.g < 0.36;
		eye_w = (is_eye || atlas_eye) ? 1.0 : shark_eye_w;
		rough_val = mix(clamp(mix(orm.g, 0.62, 0.14), 0.28, 0.94), clamp(orm.g, 0.12, 0.45), eye_w);
		metal_val = mix(clamp(orm.b * 0.92, 0.0, 0.28), orm.b, eye_w);
	}

	vec3 v_w = normalize(CAMERA_POSITION_WORLD - v_world_pos);
	float ndotv = clamp(abs(dot(n_w, v_w)), 0.0, 1.0);
	float fresnel = pow(1.0 - ndotv, 2.2);

	vec3 tank_pos = v_world_pos - tank_origin_world;
	float depth_below = max(0.0, waterline - tank_pos.y);
	float height_above_sand = max(0.0, tank_pos.y - sand_y);
	vec3 l_dir = normalize(light_tilt);

	vec2 proj_xz = tank_pos.xz + (light_tilt.xz / max(light_tilt.y, 0.25)) * depth_below;
	vec2 dapple_xz = proj_xz + vec2(0.0, tank_pos.y * 0.22);
	float pool = overhead_pools(proj_xz);
	float c_soft = soft_fish_caustics(dapple_xz, clock);
	float dorsal_wrap = smoothstep(-0.18, 0.72, dot(n_w, l_dir));
	float depth_atten = exp(-depth_below * 0.10);

	float c_active = (1.0 - eye_w) * clamp(caustic_strength * reflection_strength, 0.0, 1.2);
	float dapple_mod = mix(1.0, mix(0.86, 1.20, clamp(c_soft, 0.0, 1.0)), dorsal_wrap * c_active);

	// T1 small-fish translucent flesh transmission (zero sorting artifacts!)
	vec3 body_trans_col = vec3(0.0);
	float body_trans_w = 0.0;
	if (eye_w < 0.5 && body_translucency > 0.01 && translucency_enable > 0.01) {
		#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
			vec3 srgb_b = pow(max(base_albedo, vec3(1e-5)), vec3(0.4545));
		#else
			vec3 srgb_b = base_albedo;
		#endif
		float luma_b = dot(srgb_b, vec3(0.299, 0.587, 0.114));
		float cmax_b = max(srgb_b.r, max(srgb_b.g, srgb_b.b));
		float cmin_b = min(srgb_b.r, min(srgb_b.g, srgb_b.b));
		float sat_b = (cmax_b > 0.001) ? ((cmax_b - cmin_b) / cmax_b) : 0.0;

		float x_norm = v_local_pos.x / max(model_len_local, 0.001);
		float y_norm = v_local_pos.y / max(model_len_local, 0.001);

		float vivid_stripe = smoothstep(0.30, 0.60, sat_b);
		float rear_thin = smoothstep(body_trans_x_start + 0.16, body_trans_x_start - 0.30, x_norm);
		float dorsal_thin = smoothstep(-0.02, 0.08, y_norm);
		float thin_zone = clamp(max(rear_thin, dorsal_thin * smoothstep(0.32, 0.12, x_norm) * 0.85), 0.0, 1.0);
		float gut_protect = smoothstep(0.34, 0.62, luma_b) * smoothstep(-0.14, 0.16, x_norm) * smoothstep(0.04, -0.05, y_norm);
		float solid_mask = clamp(max(vivid_stripe, gut_protect) * body_pigment_protect, 0.0, 0.94);

		float thin_view = mix(0.38, 1.0, pow(ndotv, 0.60));
		body_trans_w = body_translucency * translucency_enable * (1.0 - solid_mask) * mix(0.22, 1.0, thin_zone) * thin_view;
		body_trans_w = clamp(body_trans_w, 0.0, 0.78);

		if (body_trans_w > 0.005) {
			vec3 view_n = normalize((VIEW_MATRIX * vec4(n_w, 0.0)).xyz);
			vec2 refract_uv = clamp(SCREEN_UV - view_n.xy * 0.010, vec2(0.002), vec2(0.998));
			vec3 bg_blur = textureLod(screen_tex, refract_uv, 1.35).rgb;
			vec3 flesh_filter = mix(body_trans_tint, base_albedo * 1.25 + vec3(0.10), 0.38);
			body_trans_col = bg_blur * flesh_filter;
		}
	}

	vec3 final_albedo = base_albedo * dapple_mod * mix(1.0, ao_val, 0.65);
	if (body_trans_w > 0.005) {
		final_albedo *= (1.0 - body_trans_w * 0.72);
	}

	ALBEDO = final_albedo;
	AO = ao_val;
	ROUGHNESS = mix(rough_val, min(rough_val, 0.34), body_trans_w * 0.45);
	SPECULAR = mix(has_orm_tex ? mix(0.36, 0.14, rough_val) : wet_specular, 0.54, eye_w);
	METALLIC = metal_val * (1.0 - body_trans_w * 0.6);

	float up_factor = clamp(n_w.y * 0.5 + 0.5, 0.0, 1.0);
	float down_factor = smoothstep(0.26, -0.68, n_w.y);
	float sand_prox = exp(-height_above_sand * 0.24);
	float bounce_soft = 0.85 + 0.22 * soft_fish_caustics(tank_pos.xz * 0.45, clock * 0.65);

	vec3 hemi_ambient = mix(side_water_ambient * 0.78, top_water_light * 0.50, smoothstep(0.32, 0.94, up_factor));
	vec3 ambient_fill = final_albedo * hemi_ambient * (0.28 + 0.28 * pool) * depth_atten * ao_val;
	vec3 sand_bounce = final_albedo * sand_bounce_color * down_factor * sand_prox * pool * bounce_soft * mix(0.56, 0.22, eye_w) * ao_val;
	vec3 caustic_lift = (1.0 - eye_w) * (final_albedo * caustic_color * c_soft * dorsal_wrap * depth_atten * pool * caustic_strength * 0.54 * ao_val);

	vec3 half_vec = normalize(l_dir + v_w);
	float ndoth = clamp(dot(n_w, half_vec), 0.0, 1.0);
	vec3 satin_roll = vec3(0.0);
	if (eye_w < 1.0) {
		float effective_sheen = has_orm_tex ? (scale_sheen * (0.65 + 2.6 * metal_val) * (1.28 - rough_val)) : scale_sheen;
		float soft_satin = pow(ndoth, 6.5) * effective_sheen * pool * depth_atten * smoothstep(-0.2, 0.6, n_w.y + 0.35);
		float wet_dorsal = pow(ndoth, 24.0) * dorsal_wrap * depth_atten * 0.32;
		satin_roll = mix(base_albedo, vec3(0.90, 0.96, 0.99), 0.58) * (soft_satin * 0.48 + wet_dorsal) * ao_val;
	}
	if (eye_w > 0.0) {
		float cornea_glint = pow(ndoth, 36.0) * 0.55 + pow(ndoth, 8.0) * 0.12;
		satin_roll = mix(satin_roll, top_water_light * cornea_glint * pool * depth_atten, eye_w);
	}

	vec3 body_glass_rim = vec3(0.0);
	if (body_trans_w > 0.005) {
		float backlit_b = pow(clamp(dot(-v_w, normalize(l_dir + n_w * 0.4)), 0.0, 1.0), 1.6);
		body_glass_rim = body_trans_col * (body_trans_w * 1.08) + top_water_light * body_trans_tint * (0.20 * backlit_b + 0.16 * fresnel) * body_trans_w * pool;
	}

	EMISSION = (ambient_fill + sand_bounce + caustic_lift + satin_roll) * reflection_strength + body_glass_rim;
}
