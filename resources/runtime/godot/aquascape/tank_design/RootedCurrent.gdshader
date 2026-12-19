shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

#include "res://scripts/aquarium/PlantSwayMotion.gdshaderinc"

uniform sampler2D artwork : source_color, filter_nearest, repeat_disable;
uniform float alpha_cutoff = 0.0;
instance uniform float current_speed = 1.0;
instance uniform float ambient_base_gain = 1.0;

void vertex() {
    float clump_phase = fract(MODEL_MATRIX[3].x * 0.17 + MODEL_MATRIX[3].z * 0.23);
    sway_plant(VERTEX, NORMAL, UV2, COLOR, MODEL_MATRIX, vec4(clump_phase, 0.72, 0.0, 0.0), TIME * current_speed * 1.45);
}

void fragment() {
    vec4 texel = texture(artwork, UV);
    if (texel.a < alpha_cutoff) { discard; }
    ALBEDO = texel.rgb;
    AO = clamp(ambient_base_gain, 0.0, 1.0);
    AO_LIGHT_AFFECT = 0.0;
    ROUGHNESS = 1.0;
}
