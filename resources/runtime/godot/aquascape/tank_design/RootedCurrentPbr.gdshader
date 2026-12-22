shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

#include "res://scripts/aquarium/PlantSwayMotion.gdshaderinc"

uniform sampler2D artwork : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D normal_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D orm_map : hint_default_white, filter_linear_mipmap_anisotropic, repeat_disable;
uniform float alpha_cutoff = 0.5;
uniform float normal_scale = 0.85;
instance uniform float current_speed = 1.0;
instance uniform float ambient_base_gain = 1.0;

void vertex() {
	float clump_phase = fract(MODEL_MATRIX[3].x * 0.17 + MODEL_MATRIX[3].z * 0.23);
	sway_plant(VERTEX, NORMAL, UV2, COLOR, MODEL_MATRIX, vec4(clump_phase, 0.72, 0.0, 0.0), TIME * current_speed * 1.45);
}

void fragment() {
	vec4 texel = texture(artwork, UV);
	if (texel.a < alpha_cutoff) { discard; }
	vec3 orm = texture(orm_map, UV).rgb;
	ALBEDO = texel.rgb;
	NORMAL_MAP = texture(normal_map, UV).rgb;
	NORMAL_MAP_DEPTH = normal_scale;
	AO = orm.r * clamp(ambient_base_gain, 0.0, 1.0);
	AO_LIGHT_AFFECT = 0.0;
	ROUGHNESS = orm.g;
	METALLIC = orm.b;
	SPECULAR = 0.20;
}
