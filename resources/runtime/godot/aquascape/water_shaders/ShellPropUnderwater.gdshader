shader_type spatial;
// Runtime embedded underwater optics for all 202 aquascape props (rocks, reefs, corals, driftwood, arches).
// Provides physical wet/dry waterline transitions (with wave-matched capillary splash rim), porous underwater
// saturation/roughness response, and underwater ambient bounce without mutating .glb assets on disk.
render_mode cull_back, depth_draw_opaque, diffuse_burley, specular_schlick_ggx;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic;
uniform bool has_albedo_tex = false;
uniform vec4 albedo_tint : source_color = vec4(1.0);
uniform bool use_vertex_color = false;
uniform bool use_alpha_scissor = false;
uniform float alpha_scissor = 0.45;

uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic;
uniform bool has_normal_tex = false;
uniform float normal_depth = 1.0;

uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap_anisotropic;
uniform bool has_orm_tex = false;
uniform bool has_ao_tex = false;
uniform float base_roughness = 0.86;
uniform float base_metallic = 0.0;
uniform float base_specular = 0.35;

uniform bool water_enabled = true;
uniform vec3 tank_origin_world = vec3(0.0);
uniform float waterline = 3.0;
uniform float sand_y = 0.08;
uniform float wave_amp_m = 0.04;
uniform float surface_ripple = 0.28;
uniform float clock = 0.0;
uniform float wetness = 0.72;
uniform vec3 wet_tint : source_color = vec3(0.18, 0.51, 0.61);
uniform vec3 side_water_ambient : source_color = vec3(0.14, 0.36, 0.48);
uniform vec3 sand_bounce_color : source_color = vec3(0.76, 0.78, 0.70);
uniform float fill_gain = 1.0;

varying vec3 v_world_pos;
varying vec3 v_world_normal;

float prop_wave_dy(vec2 xz_m, float t, float amp_m, float ripple_amt) {
	if (amp_m <= 0.0005) {
		return 0.0;
	}
	float w1 = sin(dot(xz_m, vec2(1.42, 0.58)) + t * 1.85) * 0.46;
	float w2 = sin(dot(xz_m, vec2(-0.85, 1.82)) + t * 2.35 + 1.4) * 0.30;
	float w3 = sin(dot(xz_m, vec2(2.35, -1.55)) - t * 2.80 + 2.9) * 0.16;
	float w4 = cos(dot(xz_m, vec2(-3.10, -2.40)) + t * 3.40 + 0.7) * 0.08;
	float dy = (w1 + w2 + w3 + w4) * amp_m;
	dy += sin(xz_m.x * 6.5 + t * 2.1) * cos(xz_m.y * 5.8 - t * 1.7) * amp_m * clamp(ripple_amt, 0.0, 1.0) * 0.22;
	return dy;
}

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec4 tex = has_albedo_tex ? texture(albedo_tex, UV) : vec4(1.0);
	float alpha = tex.a * albedo_tint.a;
	if (use_alpha_scissor && alpha < alpha_scissor) {
		discard;
	}
	vec3 col = tex.rgb * albedo_tint.rgb;
	if (use_vertex_color) {
		col *= COLOR.rgb;
	}

	if (has_normal_tex) {
		NORMAL_MAP = texture(normal_tex, UV).rgb;
		NORMAL_MAP_DEPTH = normal_depth;
	}

	float ao_val = 1.0;
	float rough = base_roughness;
	float metal = base_metallic;
	if (has_orm_tex) {
		vec3 orm = texture(orm_tex, UV).rgb;
		if (has_ao_tex) {
			ao_val = orm.r;
		}
		rough = clamp(orm.g * base_roughness, 0.08, 1.0);
		metal = clamp(orm.b * base_metallic, 0.0, 1.0);
	}

	vec3 n_w = normalize(v_world_normal);
	float spec = base_specular;
	vec3 emit = vec3(0.0);

	if (water_enabled) {
		vec3 tank_pos = v_world_pos - tank_origin_world;
		float wl_dyn = waterline + prop_wave_dy(tank_pos.xz, clock, wave_amp_m, surface_ripple);
		float dy = tank_pos.y - wl_dyn;
		float wet_w = clamp(wetness, 0.0, 1.0);

		// Submerged below dynamic waterline
		float sub_mask = 1.0 - smoothstep(-0.02, 0.03, dy);
		// Capillary splash zone climbing 14cm above the waves on emergent rocks/reefs
		float splash_band = (1.0 - smoothstep(0.0, 0.14 + wave_amp_m * 0.65, dy)) * smoothstep(-0.02, 0.015, dy);
		float total_wet = clamp(max(sub_mask, splash_band * 0.85), 0.0, 1.0) * wet_w;

		// Porous rock/wood darkens & absorbs actual water hue when submerged (Linear-HDR safe!)
		#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
			vec3 wt_s = pow(max(wet_tint, vec3(0.001)), vec3(0.4545));
			vec3 prop_tint = pow(mix(vec3(0.88), clamp(wt_s * 1.15, vec3(0.22), vec3(1.0)), 0.42), vec3(2.2));
		#else
			vec3 prop_tint = mix(vec3(0.88), clamp(wet_tint * 1.15, vec3(0.22), vec3(1.0)), 0.42);
		#endif
		vec3 wet_col = pow(max(col, vec3(0.001)), vec3(1.18)) * prop_tint;
		col = mix(col, wet_col, total_wet * 0.65);

		// Splash band in air has strong glossy water film; submerged rock has moderated wet sheen
		rough = mix(rough, clamp(rough * 0.62, 0.22, 0.76), sub_mask * wet_w);
		rough = mix(rough, clamp(rough * 0.36, 0.14, 0.42), splash_band * wet_w);
		spec = mix(spec, 0.68, splash_band * wet_w);

		// Subtle underwater hemisphere fill + sand bounce (keeps deep crevices grounded, never crushed pitch-black)
		if (sub_mask > 0.01) {
			float depth_below = max(0.0, wl_dyn - tank_pos.y);
			float height_above_sand = max(0.0, tank_pos.y - sand_y);
			float depth_atten = exp(-depth_below * 0.12);
			float down_face = smoothstep(0.25, -0.75, n_w.y);
			float sand_prox = exp(-height_above_sand * 0.55);
			vec3 amb = col * side_water_ambient * 0.14 * depth_atten * ao_val;
			vec3 bounce = col * sand_bounce_color * down_face * sand_prox * 0.18 * ao_val;
			emit = (amb + bounce) * sub_mask * clamp(fill_gain, 0.05, 2.0);
		}
	}

	ALBEDO = col;
	AO = ao_val;
	ROUGHNESS = rough;
	METALLIC = metal;
	SPECULAR = spec;
	EMISSION = emit;
}
