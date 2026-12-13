shader_type spatial;
render_mode cull_disabled;

// Physically-motivated porous wetness substrate shader (PZ2 g_porousWaterAmount inspired).
// Darkens and saturates sand/gravel/bare floor immediately below waterline (even at 0mm glass contact),
// drops roughness for wet specular sheen, and adds a capillary wicking zone above the waterline.
// Vertical sand cross-sections pressed against the glass receive realistic upward-biased underwater
// scatter lighting so they show rich wet sand grain instead of falling into black shadow.

uniform sampler2D albedo_tex : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform bool use_texture = true;
uniform vec3 base_color : source_color = vec3(0.84, 0.80, 0.72);
uniform float base_roughness = 0.90;
uniform float base_metallic = 0.0;
uniform float waterline_y = 2.4;
uniform float wetness = 0.72;
uniform vec3 wet_tint : source_color = vec3(0.22, 0.56, 0.72);
uniform bool water_enabled = true;

varying vec3 local_pos;
varying vec3 world_normal;

void vertex() {
	local_pos = VERTEX;
	world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec3 dry_col = use_texture ? texture(albedo_tex, UV).rgb : base_color;

	// Capillary wicking rises ~5.5cm above waterline on emergent dunes; 100% saturated right below waterline.
	float sub_mask = water_enabled ? smoothstep(waterline_y + 0.055, waterline_y - 0.015, local_pos.y) : 0.0;
	float wet = clamp(sub_mask * wetness, 0.0, 1.0);

	// Vertical sand cross-section pressed flush against the glass walls.
	float side_wall = 1.0 - smoothstep(0.18, 0.58, abs(world_normal.y));

	// Optical index-matching darkening (n_air=1.0 -> n_water=1.333): power curve deepens chroma while lowering albedo.
	vec3 wet_col = pow(max(dry_col, vec3(0.001)), vec3(mix(1.0, 1.40, wet))) * mix(1.0, 0.76, wet);

	// Subtle neutral-cool aquatic bias keeps wet sand rich and natural rather than muddy orange.
	vec3 aqua_bias = mix(vec3(1.0), mix(vec3(0.90, 0.96, 1.0), wet_tint * 0.65 + vec3(0.55), 0.22), wet);
	wet_col *= aqua_bias;

	// Underwater internal scatter & sand-top bounce illuminate the vertical sand wall pressed against glass:
	// biasing its shading normal toward +Y lets overhead tank lights light the sand cross-section naturally
	// (eliminates black shadow bands along corners/rims while still responding cleanly to tank light dimming!).
	if (side_wall > 0.01) {
		vec3 up_view = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
		NORMAL = normalize(mix(NORMAL, up_view, side_wall * 0.68));
	}

	ALBEDO = wet_col;
	ROUGHNESS = mix(base_roughness, mix(0.48, 0.52, side_wall), wet);
	METALLIC = base_metallic;
	SPECULAR = mix(0.32, 0.54, wet);
}
