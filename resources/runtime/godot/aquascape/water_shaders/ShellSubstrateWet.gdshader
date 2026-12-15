shader_type spatial;
render_mode cull_disabled;

// Physically-motivated porous wetness & turbidity substrate shader (PZ2 g_porousWaterAmount inspired).
// Darkens and infuses submerged sand/gravel/bare floor with the actual water hue right up to 0mm glass contact,
// softens micro-grain & specular under high turbidity, and shades vertical sand cross-sections against the glass
// as damp, water-logged pore-saturated substrate rather than a bright dry rim.

uniform sampler2D albedo_tex : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform bool use_texture = true;
uniform vec3 base_color : source_color = vec3(0.84, 0.80, 0.72);
uniform float base_roughness = 0.90;
uniform float base_metallic = 0.0;
uniform float waterline_y = 2.4;
uniform float wetness = 0.72;
uniform vec3 wet_tint : source_color = vec3(0.22, 0.56, 0.72);
uniform float water_turbidity = 0.0;
uniform bool water_enabled = true;

varying vec3 local_pos;
varying vec3 world_normal;

void vertex() {
	local_pos = VERTEX;
	world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	// Capillary wicking rises ~5.5cm above waterline on emergent dunes; 100% saturated right below waterline.
	float sub_mask = water_enabled ? smoothstep(waterline_y + 0.055, waterline_y - 0.015, local_pos.y) : 0.0;
	float wet = clamp(sub_mask * wetness, 0.0, 1.0);
	float turb = clamp(water_turbidity, 0.0, 1.0) * sub_mask;

	// High-turbidity muddy water softens sharp sand-grain micro-contrast via mip bias (zero blur in clear water!)
	vec3 dry_col = use_texture ? texture(albedo_tex, UV, turb * 2.8).rgb : base_color;
	if (turb > 0.01) {
		vec3 avg_sand = use_texture ? textureLod(albedo_tex, UV, 6.0).rgb : base_color;
		dry_col = mix(dry_col, avg_sand, turb * 0.55);
	}

	// Vertical sand cross-section pressed flush against the glass walls.
	float side_wall = 1.0 - smoothstep(0.18, 0.58, abs(world_normal.y));

	// Optical index-matching darkening (n_air=1.0 -> n_water=1.333): power curve deepens chroma while lowering albedo.
	vec3 wet_col = pow(max(dry_col, vec3(0.001)), vec3(mix(1.0, 1.42, wet))) * mix(1.0, 0.72, wet);

	// True pore-water infusion: work in perceptual sRGB so Forward+ Linear HDR never dilutes dark tea/emerald tints!
	// Water physically permeates between sand grains (and even deeper inside the vertical cross-section against the glass).
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		vec3 wt_srgb = pow(max(wet_tint, vec3(0.001)), vec3(0.4545));
	#else
		vec3 wt_srgb = wet_tint;
	#endif
	vec3 pore_tint_srgb = mix(vec3(0.90), clamp(wt_srgb * 1.18, vec3(0.18), vec3(1.0)), mix(0.68, 0.86, side_wall));
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		vec3 pore_tint = pow(pore_tint_srgb, vec3(2.2));
	#else
		vec3 pore_tint = pore_tint_srgb;
	#endif
	wet_col *= mix(vec3(1.0), pore_tint, wet);

	// Vertical sand cross-section pressed flush against the glass is shadowed by the sand above and fully water-logged:
	// keep it visibly damper & darker than the sunlit sand top (with gentle downward pore darkening), never a bright dry rim!
	if (side_wall > 0.01) {
		float bed_depth_shade = mix(0.76, 1.0, smoothstep(0.0, 0.16, local_pos.y));
		wet_col *= mix(1.0, 0.58 * bed_depth_shade, side_wall * wet);
		vec3 up_view = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
		NORMAL = normalize(mix(NORMAL, up_view, side_wall * 0.42));
	}

	ALBEDO = wet_col;
	float base_wet_rough = mix(0.46, 0.58, side_wall);
	ROUGHNESS = mix(mix(base_roughness, base_wet_rough, wet), 0.90, turb * 0.75);
	METALLIC = base_metallic;
	SPECULAR = mix(mix(0.32, mix(0.52, 0.36, side_wall), wet), 0.14, turb * 0.80);
}
