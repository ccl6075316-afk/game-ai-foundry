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
uniform float wave_amp_m = 0.0;
uniform float surface_ripple = 0.28;
uniform bool full_height_backing = false;
uniform vec2 half_xz = vec2(7.5, 4.0);
uniform vec3 tank_origin_world = vec3(0.0, 0.0, -2.45);
uniform float clock = 0.0;

// Real 3D per-light custom rig (in shell-local meters)
uniform int custom_light_count = 0;
uniform vec4 custom_light_pos[6];
uniform vec4 custom_light_dir[6];
uniform vec4 custom_light_col[6];
uniform vec4 custom_light_cone[6];

varying vec3 tank_local;
varying vec3 lining_local;
varying vec3 lining_normal;

float waterline_wave_dy(vec2 xz_m, float t, float amp_m, float ripple_amt) {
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
	tank_local = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz - tank_origin_world;
	lining_local = VERTEX;
	lining_normal = normalize(NORMAL);
}

vec3 eval_lining_custom_lights(vec3 p_local, vec3 n_local) {
	vec3 sum = vec3(0.0);
	for (int i = 0; i < 6; i++) {
		if (i >= custom_light_count) {
			break;
		}
		float energy = custom_light_col[i].w;
		if (energy <= 0.001) {
			continue;
		}
		float ltype = custom_light_pos[i].w;
		vec3 fwd = normalize(custom_light_dir[i].xyz);
		vec3 to_light;
		float atten = 1.0;
		if (ltype > 2.5) {
			to_light = -fwd;
		} else {
			vec3 delta = custom_light_pos[i].xyz - p_local;
			float d = length(delta);
			to_light = delta / max(d, 0.001);
			float range_m = max(custom_light_dir[i].w, 1.0);
			atten = pow(clamp(1.0 - d / range_m, 0.0, 1.0), max(custom_light_cone[i].z, 0.25));
			if (ltype < 0.5 || (ltype > 1.5 && ltype < 2.5)) {
				float cos_a = dot(-to_light, fwd);
				float cone = smoothstep(custom_light_cone[i].x, custom_light_cone[i].y, cos_a);
				atten *= (ltype < 0.5) ? pow(cone, 1.35) : cone;
			}
		}
		if (atten <= 0.001) {
			continue;
		}
		float ndotl = mix(0.28, 1.0, clamp(dot(n_local, to_light), 0.0, 1.0));
		sum += custom_light_col[i].rgb * (energy * atten * ndotl);
	}
	return sum;
}

void fragment() {
	float wl_dyn = clamp(waterline + waterline_wave_dy(tank_local.xz, clock, wave_amp_m, surface_ripple), 0.08, max(0.09, tank_height - 0.018));
	// In ocean-depth mode (follow water color), stop cleanly at the rolling waterline so dry upper glass stays open & transparent!
	if (!full_height_backing && tank_local.y > wl_dyn + 0.006) {
		discard;
	}
	float h_denom = full_height_backing ? max(tank_height, 0.1) : max(wl_dyn, 0.1);
	float h = clamp(tank_local.y / h_denom, 0.0, 1.0);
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

	float top_band = smoothstep(0.45, 0.90, h) * (1.0 - smoothstep(0.90, 0.98, h));
	float cloud_a = 0.5 + 0.5 * sin(tank_local.x * 0.24 + cos(tank_local.y * 0.32 + clock * 0.14) * 1.2 + tank_local.z * 0.18);
	float cloud_b = 0.5 + 0.5 * cos(tank_local.x * 0.42 - tank_local.y * 0.26 - clock * 0.11 + 1.4);
	float uneven_bg = mix(0.58, 1.18, smoothstep(0.14, 0.88, cloud_a * 0.62 + cloud_b * 0.38));
	grad *= mix(1.0, uneven_bg, smoothstep(7.0, 14.0, half_xz.x));
	float shimmer = 0.5 + 0.5 * sin(tank_local.x * 0.85 + tank_local.z * 0.7 + clock * 0.42);
	grad += upper_color * top_band * shimmer * 0.22 * side_fade;
	// Subtle upward sand-bounce scatter glow right above the bright bed (anchors water depth without washing dark backplates)
	float bed_bounce = exp(-max(h - 0.04, 0.0) / 0.13) * smoothstep(0.0, 0.05, h) * (1.0 - smoothstep(0.18, 0.85, rx));
	grad += mix(mid_color, upper_color, 0.45) * bed_bounce * 0.16;

	float eff_bright = clamp(lining_brightness, 0.0, 3.2);
	#if CURRENT_RENDERER != RENDERER_COMPATIBILITY
		// Calibrate linear HDR ocean lining brightness so luminous ocean backdrops match real pelagic water curtains
		eff_bright = pow(eff_bright, 1.35) * (full_height_backing ? 0.92 : 0.68);
	#endif
	vec3 lit;
	if (custom_light_count > 0) {
		// Real per-light illumination + underwater multiple-scattering bounce on the back wall:
		// studio_black stays true matte black (grad ~ 0), frosted_white glows bright crisp white,
		// and ocean backdrops receive realistic diffused water light strictly proportional to active tank lights.
		vec3 base_ambient = grad * corner_soft * eff_bright * 0.58;
		vec3 direct_lit = eval_lining_custom_lights(lining_local, normalize(lining_normal));
		lit = base_ambient + grad * direct_lit * 0.72;
	} else {
		lit = grad * corner_soft * eff_bright;
	}
	if (full_height_backing) {
		// Physical pasted backing film (ADA frosted white / studio black) continues above waterline with subtle dry-air lift
		float above_w = smoothstep(wl_dyn - 0.012, wl_dyn + 0.020, tank_local.y);
		lit = mix(lit, lit * 1.08, above_w);
	}
	ALBEDO = lit;
}
