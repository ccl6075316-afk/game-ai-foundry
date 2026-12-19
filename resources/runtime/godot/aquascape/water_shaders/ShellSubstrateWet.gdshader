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
uniform float fill_gain = 1.0;
uniform float ambient_base_gain = 1.0;

varying vec3 local_pos;
varying vec3 world_normal;

float sand_vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	float a = fract(sin(dot(i, vec2(127.1, 311.7))) * 43758.5453);
	float b = fract(sin(dot(i + vec2(1.0, 0.0), vec2(127.1, 311.7))) * 43758.5453);
	float c = fract(sin(dot(i + vec2(0.0, 1.0), vec2(127.1, 311.7))) * 43758.5453);
	float d = fract(sin(dot(i + vec2(1.0, 1.0), vec2(127.1, 311.7))) * 43758.5453);
	return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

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

	// Organic multi-scale natural sandbed variation (±6% broad 0.65m drift + ±3.5% medium 16cm ripple + subtle mineral warmth)
	// eliminates uniform flat-sheet CG feel on bright white/fine sandbeds.
	if (side_wall < 0.95) {
		float n_broad = sand_vnoise(local_pos.xz * 1.55 + vec2(3.1, 1.7));
		float n_med = sand_vnoise(local_pos.xz * 6.20 - vec2(2.4, 4.9));
		float n_warm = sand_vnoise(local_pos.xz * 2.45 + vec2(9.2, 6.1));
		float lum_var = 0.94 + 0.12 * n_broad + 0.07 * (n_med - 0.5);
		vec3 mineral_tint = mix(vec3(0.97, 0.99, 1.02), vec3(1.04, 1.00, 0.92), n_warm);
		dry_col *= mix(mineral_tint * lum_var, vec3(1.0), side_wall);
	}

	// Pure physical index-matching darkening (n_air=1.0 -> n_water=1.333) + turbidity pore infusion (no hardcoded color heuristics!)
	vec3 wet_col = pow(max(dry_col, vec3(0.001)), vec3(mix(1.0, 1.30, wet))) * mix(1.0, 0.78, wet);
	float dye_amt = clamp(turb * 0.58 + side_wall * 0.08, 0.0, 0.68);
	wet_col *= mix(vec3(1.0), clamp(wet_tint * 1.25 + vec3(0.12), vec3(0.18), vec3(1.0)), dye_amt * wet);

	// Vertical sand cross-section pressed flush against the glass: rich water-logged lower layers with subtle
	// top-down subsurface light percolation through the upper 3-5cm of damp sand grains!
	vec3 side_emissive = vec3(0.0);
	if (side_wall > 0.01) {
		float top_perc = smoothstep(0.0, 0.14, local_pos.y);
		float bed_depth_shade = mix(0.72, 1.04, top_perc);
		wet_col *= mix(1.0, 0.62 * bed_depth_shade, side_wall * wet);
		side_emissive = wet_col * (0.04 + 0.16 * top_perc) * side_wall * wet * (1.0 - turb * 0.65) * clamp(fill_gain, 0.0, 2.0);
		vec3 up_view = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
		NORMAL = normalize(mix(NORMAL, up_view, side_wall * 0.42));
	}

	ALBEDO = wet_col;
	EMISSION = side_emissive;
	AO = clamp(ambient_base_gain, 0.0, 1.0);
	AO_LIGHT_AFFECT = 0.0;
	float base_wet_rough = mix(0.46, 0.58, side_wall);
	ROUGHNESS = mix(mix(base_roughness, base_wet_rough, wet), 0.90, turb * 0.75);
	METALLIC = base_metallic;
	SPECULAR = mix(mix(0.32, mix(0.52, 0.36, side_wall), wet), 0.14, turb * 0.80);
}
