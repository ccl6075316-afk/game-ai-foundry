shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

// GPU-instanced PBR mega-school swimming shader (handles 500~2000+ real PBR fish in 1 draw call).
// INSTANCE_CUSTOM: x = swim_phase, y = tail_amp, z = turn_bend, w = shimmer_boost

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic;
uniform bool has_albedo_tex = true;
uniform vec4 albedo_tint : source_color = vec4(1.0);
uniform float alpha_scissor = 0.45;

uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic;
uniform bool has_normal_tex = false;
uniform float normal_depth = 0.85;

uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap_anisotropic;
uniform bool has_orm_tex = false;

uniform float head_sign = 1.0;
uniform float wet_roughness = 0.46;
uniform float wet_specular = 0.34;
uniform float scale_metallic = 0.16;
uniform float silver_flash_gain = 0.42;

// Tank water environment sync
uniform float tank_origin_y = 0.0;
uniform float waterline = 21.8;
uniform float sand_y = 0.14;
uniform float clock = 0.0;
uniform vec3 top_water_light : source_color = vec3(0.70, 0.90, 0.98);
uniform vec3 side_water_ambient : source_color = vec3(0.08, 0.28, 0.50);
uniform vec3 caustic_color : source_color = vec3(0.76, 0.94, 1.0);
uniform float caustic_strength = 0.62;
uniform float light_gain = 1.0;
uniform float ambient_base_gain = 1.0;

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying float v_shimmer;

void vertex() {
	// Normalized nose-to-tail coordinate u in [0, 1] (mesh local X spans [-0.5, +0.5])
	float u = clamp(0.5 - VERTEX.x * head_sign, 0.0, 1.0);
	float phase = INSTANCE_CUSTOM.x;
	float amp = INSTANCE_CUSTOM.y;
	float turn_bend = INSTANCE_CUSTOM.z;
	v_shimmer = INSTANCE_CUSTOM.w;

	float body_mask = pow(u, 1.80);
	float head_recoil = (1.0 - smoothstep(0.0, 0.26, u)) * 0.12;
	float wave = sin(phase - u * 5.6) * amp * (body_mask - head_recoil);
	float curve = turn_bend * (u * u);

	// Zero-bandwidth 3D dorsoventral pitch arch derived directly from world-space forward pitch!
	vec3 fwd_w = normalize((MODEL_MATRIX * vec4(head_sign, 0.0, 0.0, 0.0)).xyz);
	float pitch_arch = -clamp(fwd_w.y, -0.50, 0.50) * 0.13 * (u * u);

	VERTEX.z += wave + curve;
	VERTEX.y += pitch_arch;

	// Inverse-transpose Jacobian shear normal sway (signed by NORMAL.z so both flanks tilt accurately!)
	float d_wave = cos(phase - u * 5.6) * amp * (-5.6 * body_mask) + turn_bend * 2.0 * u;
	NORMAL = normalize(NORMAL + vec3(d_wave * head_sign * NORMAL.z * 0.35, 0.0, 0.0));

	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

float fast_caustic(vec2 xz, float t) {
	vec2 p1 = xz * 0.65 + vec2(t * 0.22, -t * 0.15);
	vec2 p2 = xz * 1.12 + vec2(-t * 0.17, t * 0.24);
	float w1 = sin(p1.x * 2.1 + cos(p1.y * 1.9 + t * 0.7));
	float w2 = sin(p2.y * 2.3 + cos(p2.x * 2.0 - t * 0.6));
	float c = clamp(0.5 + 0.5 * (w1 * w2), 0.0, 1.0);
	return pow(c, 2.2);
}

void fragment() {
	vec4 tex = has_albedo_tex ? texture(albedo_tex, UV) : vec4(1.0);
	if (tex.a < alpha_scissor) {
		discard;
	}
	vec3 base_col = tex.rgb * albedo_tint.rgb;

	float rough = wet_roughness;
	float metal = scale_metallic;
	float ao = 1.0;
	if (has_orm_tex) {
		vec3 orm = texture(orm_tex, UV).rgb;
		ao = mix(1.0, orm.r, 0.55);
		rough = mix(wet_roughness, orm.g, 0.45);
		metal = max(scale_metallic, orm.b * 0.55);
	}
	if (has_normal_tex) {
		NORMAL_MAP = texture(normal_tex, UV).rgb;
		NORMAL_MAP_DEPTH = normal_depth;
	}

	vec3 n_w = normalize(v_world_normal);
	if (!FRONT_FACING) {
		n_w = -n_w;
	}
	float local_y = v_world_pos.y - tank_origin_y;
	float depth_m = max(0.0, waterline - local_y);
	float col_h = max(1.0, waterline - sand_y);
	float depth_t = clamp(depth_m / col_h, 0.0, 1.0);
	float top_facing = clamp(n_w.y * 0.5 + 0.5, 0.0, 1.0);

	// Overhead caustic shimmer + silver lateral glint when fish bank in sunbeams
	float caust = fast_caustic(v_world_pos.xz, clock) * caustic_strength * (1.0 - depth_t * 0.52) * smoothstep(0.20, 0.92, top_facing);
	vec3 view_w = normalize(CAMERA_POSITION_WORLD - v_world_pos);
	float ndv = clamp(abs(dot(n_w, view_w)), 0.0, 1.0);
	float flank_flash = pow(1.0 - ndv, 2.3) * (0.45 + 0.55 * top_facing) * silver_flash_gain * (0.60 + v_shimmer * 0.65);

	// True PBR fish skin without duplicate water absorption (exact camera-distance Beer-Lambert runs in the water volume pass!)
	ALBEDO = base_col;
	ROUGHNESS = clamp(rough, 0.22, 0.92);
	METALLIC = clamp(metal, 0.0, 0.55);
	SPECULAR = wet_specular;
	AO = ao * clamp(max(ambient_base_gain, light_gain * 0.65), 0.0, 1.0);
	AO_LIGHT_AFFECT = 0.0;

	// Neutral 360-degree underwater volumetric bounce + uneven water-shaft sweep + metallic flank flash (strictly 0 when tank lights are off!)
	float shaft_w = 0.5 + 0.5 * sin(v_world_pos.x * 0.32 + v_world_pos.z * 0.14 + clock * 0.14);
	float shaft_mod = mix(0.68, 1.48, smoothstep(0.18, 0.92, shaft_w));
	vec3 neutral_fill = mix(vec3(0.40, 0.46, 0.52), vec3(0.90, 0.95, 0.98), top_facing * 0.78) * (0.60 + 0.36 * (1.0 - depth_t)) * mix(0.88, 1.0, clamp(ambient_base_gain, 0.0, 1.0));
	vec3 top_rim = mix(vec3(0.92), top_water_light, 0.28) * (0.28 + 0.32 * (1.0 - depth_t)) * (0.35 + 0.65 * top_facing) * shaft_mod;
	EMISSION = (base_col * (neutral_fill + top_rim) + mix(vec3(0.98), caustic_color, 0.35) * (caust * 0.48 + flank_flash * 0.74) * shaft_mod) * clamp(light_gain, 0.0, 1.8);
}
