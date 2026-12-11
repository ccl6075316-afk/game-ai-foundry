shader_type spatial;
render_mode unshaded, cull_back;

// Seamless deep-ocean inner tank lining (inward-facing quads with cull_back so isometric outside views
// stay crystal-clear while front/gallery views dissolve into deep velvety cobalt ocean abyss).
uniform vec3 upper_color : source_color = vec3(0.08, 0.34, 0.56);
uniform vec3 mid_color : source_color = vec3(0.03, 0.16, 0.36);
uniform vec3 lower_color : source_color = vec3(0.015, 0.08, 0.22);
uniform float lining_brightness = 1.0;
uniform float lining_vignette = 0.35;
uniform float tank_height = 5.1;
uniform float waterline = 4.38;
uniform vec2 half_xz = vec2(7.5, 4.0);
uniform vec3 tank_origin_world = vec3(0.0, 0.0, -2.45);
uniform float clock = 0.0;

varying vec3 tank_local;

void vertex() {
	tank_local = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz - tank_origin_world;
}

void fragment() {
	float h = clamp(tank_local.y / max(tank_height, 0.1), 0.0, 1.0);
	// Vertical ocean-light gradient controlled by user lining_brightness & lining_vignette paintbrushes
	vec3 grad = mix(lower_color, mid_color, smoothstep(0.0, 0.50, h));
	grad = mix(grad, upper_color, smoothstep(0.42, 0.94, h));

	// Configurable edge vignette: 0.0 = Dubai/Atlantis full-width luminous sky-blue wall, 0.8 = deep theater framing
	float vig = clamp(lining_vignette, 0.0, 1.0);
	float rx = clamp(abs(tank_local.x) / max(half_xz.x, 0.1), 0.0, 1.0);
	float rz = clamp((half_xz.y - tank_local.z) / max(half_xz.y * 2.0, 0.1), 0.0, 1.0);
	float side_fade = 1.0 - (0.68 * vig) * pow(rx, 1.9);
	float depth_vignette = mix(1.0 - 0.38 * vig, 1.0, smoothstep(0.0, 0.55, rz));
	float corner_soft = clamp(side_fade * depth_vignette, mix(0.92, 0.28, vig), 1.0);

	float top_band = smoothstep(0.58, 0.88, h) * (1.0 - smoothstep(0.88, 0.94, h));
	float shimmer = 0.5 + 0.5 * sin(tank_local.x * 1.15 + tank_local.z * 0.9 + clock * 0.48);
	grad += upper_color * top_band * shimmer * 0.14 * side_fade;

	float above_water = smoothstep(waterline - 0.02, waterline + 0.10, tank_local.y);
	vec3 dry_upper = vec3(0.006, 0.012, 0.024);
	ALBEDO = mix(grad * corner_soft * clamp(lining_brightness, 0.02, 3.2), dry_upper, above_water);
}
