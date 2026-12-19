shader_type canvas_item;

// Neutral luminance-adaptive anti-banding micro-grain on the SubViewport blit TextureRect.
// Single texture tap only (zero forced cool tint, zero CA extra taps, zero vignette).
uniform float enabled = 1.0;
uniform float grain_strength = 0.35;

float opt_hash(vec2 p) {
	return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
}

void fragment() {
	vec4 base = texture(TEXTURE, UV);
	if (enabled < 0.5 || grain_strength <= 0.001) {
		COLOR = base;
	} else {
		vec3 c = base.rgb;
		float luma = dot(c, vec3(0.299, 0.587, 0.114));
		vec2 px = floor(UV / max(TEXTURE_PIXEL_SIZE, vec2(1e-5)));
		float fr = fract(TIME * 6.37);
		float n_mono = opt_hash(px + fr * 97.0) + opt_hash(px * 1.37 + fr * 61.0) - 1.0;
		float grain_amt = (0.0028 + 0.0072 * (1.0 - smoothstep(0.0, 0.32, luma))) * grain_strength;
		c += vec3(n_mono) * grain_amt;
		COLOR = vec4(clamp(c, vec3(0.0), vec3(1.0)), base.a);
	}
}
