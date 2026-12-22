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

	// Vertical sand cross-section pressed flush against the glass walls.
	float side_wall = 1.0 - smoothstep(0.18, 0.58, abs(world_normal.y));

	// High-turbidity muddy water softens sharp sand-grain micro-contrast via mip bias (zero blur in clear water!).
	// On top faces, blend two rotated multi-scale UV layers via world noise to eliminate repeating tile grids on 48m mega-tanks!
	vec3 dry_col = base_color;
	if (use_texture) {
		vec3 tex_a = texture(albedo_tex, UV, turb * 2.8).rgb;
		if (side_wall < 0.95) {
			mat2 rot_uv = mat2(vec2(0.80, -0.60), vec2(0.60, 0.80));
			vec2 uv_b = (rot_uv * (UV * 0.67)) + vec2(0.37, 0.61);
			vec3 tex_b = texture(albedo_tex, uv_b, turb * 2.8).rgb;
			float blend_w = smoothstep(0.24, 0.76, sand_vnoise(local_pos.xz * 0.42 + vec2(5.7, 2.3)));
			dry_col = mix(tex_a, tex_b, blend_w * (1.0 - side_wall));
		} else {
			dry_col = tex_a;
		}
		if (turb > 0.01) {
			vec3 avg_sand = textureLod(albedo_tex, UV, 6.0).rgb;
			dry_col = mix(dry_col, avg_sand, turb * 0.55);
		}
	}

	// Organic multi-scale natural seabed variation (±10% broad drift + ±4% medium ripple + subtle mineral warmth)
	// plus subtle screen-space micro-grain relief so coarse gravel, shells & reef rock crevices feel tactile.
	if (side_wall < 0.95) {
		float n_broad = sand_vnoise(local_pos.xz * 0.55 + vec2(3.1, 1.7));
		float n_med = sand_vnoise(local_pos.xz * 2.85 - vec2(2.4, 4.9));
		float n_warm = sand_vnoise(local_pos.xz * 1.45 + vec2(9.2, 6.1));
		float lum_var = 0.90 + 0.18 * n_broad + 0.08 * (n_med - 0.5);
		vec3 mineral_tint = mix(vec3(0.95, 0.98, 1.03), vec3(1.04, 1.00, 0.93), n_warm);
		dry_col *= mix(mineral_tint * lum_var, vec3(1.0), side_wall);
		if (use_texture && turb < 0.65) {
			float grain_h = dot(dry_col, vec3(0.30, 0.55, 0.15));
			vec3 dpdx = dFdx(VERTEX);
			vec3 dpdy = dFdy(VERTEX);
			vec3 tx_raw = dpdx - NORMAL * dot(dpdx, NORMAL);
			vec3 ty_raw = dpdy - NORMAL * dot(dpdy, NORMAL);
			float lx = length(tx_raw);
			float ly = length(ty_raw);
			if (lx > 1e-6 && ly > 1e-6) {
				vec3 t_x = tx_raw / lx;
				vec3 t_y = ty_raw / ly;
				vec3 bump = t_x * clamp(-dFdx(grain_h) * 2.2, -0.45, 0.45) + t_y * clamp(-dFdy(grain_h) * 2.2, -0.45, 0.45);
				NORMAL = normalize(NORMAL + bump * 0.24 * (1.0 - side_wall) * (1.0 - turb));
			}
		}
	}

	// Pure physical index-matching darkening (n_air=1.0 -> n_water=1.333) + turbidity pore infusion + deep-column downward irradiance attenuation
	vec3 wet_col = pow(max(dry_col, vec3(0.001)), vec3(mix(1.0, 1.30, wet))) * mix(1.0, 0.78, wet);
	float depth_below_wl = max(0.0, waterline_y - local_pos.y);
	float deep_floor_atten = exp(-max(depth_below_wl - 5.5, 0.0) * 0.072);
	wet_col *= mix(1.0, deep_floor_atten, sub_mask);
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
