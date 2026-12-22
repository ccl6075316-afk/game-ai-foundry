shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

// Photographic single-pass underwater fish shading (T3/T4 opaque species & translucency-OFF fallback).
// Uses shared FishUnderwaterCommon.gdshaderinc for consistent underwater caustics, fill, and eye optics.

#include "res://scripts/aquarium/fish_translucency/FishUnderwaterCommon.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic;
uniform bool has_albedo_tex = true;
uniform vec4 albedo_tint : source_color = vec4(1.0);
uniform bool use_vertex_color = false;
uniform bool is_fin = false;
uniform bool is_eye = false;
uniform bool has_split_atlas_uv = false;
uniform float alpha_scissor = 0.5;

uniform sampler2D normal_tex : hint_normal, filter_linear_mipmap_anisotropic;
uniform bool has_normal_tex = false;
uniform float normal_depth = 1.0;

uniform sampler2D orm_tex : hint_default_white, filter_linear_mipmap_anisotropic;
uniform bool has_orm_tex = false;
uniform bool has_ao_tex = false;

uniform float wet_roughness = 0.84;
uniform float wet_specular = 0.10;
uniform float scale_metallic = 0.0;
uniform float scale_sheen = 0.04;
uniform float fin_translucency = 0.25;

uniform vec3 tank_origin_world = vec3(0.0, 0.0, -2.45);
uniform mat3 tank_inv_rot = mat3(1.0);
uniform vec2 tank_half_xz = vec2(7.5, 4.0);
uniform float waterline = 4.38;
uniform float sand_y = 0.10;
uniform float clock = 0.0;
uniform vec3 light_tilt = vec3(0.24, 1.0, 0.14);
uniform vec3 top_water_light : source_color = vec3(0.76, 0.90, 0.92);
uniform vec3 side_water_ambient : source_color = vec3(0.16, 0.36, 0.48);
uniform vec3 sand_bounce_color : source_color = vec3(0.76, 0.78, 0.70);
uniform vec3 caustic_color : source_color = vec3(0.88, 0.96, 0.94);
uniform float caustic_strength = 0.55;
uniform float reflection_strength = 1.0;
uniform float ambient_base_gain = 1.0;

varying vec3 v_world_pos;
varying vec3 v_world_normal;
varying vec3 v_world_tangent;
varying vec3 v_world_binormal;

void vertex() {
	v_world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	v_world_normal = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	v_world_tangent = normalize((MODEL_MATRIX * vec4(TANGENT, 0.0)).xyz);
	v_world_binormal = normalize((MODEL_MATRIX * vec4(BINORMAL, 0.0)).xyz);
}

void fragment() {
	vec4 tex = has_albedo_tex ? texture(albedo_tex, UV) : vec4(1.0);
	vec3 base_albedo = tex.rgb * albedo_tint.rgb;
	if (use_vertex_color) {
		base_albedo *= COLOR.rgb;
	}
	float alpha = tex.a * albedo_tint.a;
	if (is_fin && alpha < alpha_scissor) {
		discard;
	}

	vec3 n_map = has_normal_tex ? texture(normal_tex, UV).rgb : vec3(0.5, 0.5, 1.0);
	if (has_normal_tex) {
		NORMAL_MAP = n_map;
		NORMAL_MAP_DEPTH = normal_depth;
	}
	float ridge_len;
	vec3 n_w = fish_decode_world_normal(v_world_normal, v_world_tangent, v_world_binormal, FRONT_FACING, has_normal_tex, n_map, normal_depth, ridge_len);

	bool pixel_is_fin = has_split_atlas_uv ? (UV.x >= 0.5) : is_fin;
	vec3 orm = has_orm_tex ? texture(orm_tex, UV).rgb : vec3(1.0, wet_roughness, scale_metallic);
	float ao_val, rough_val, metal_val, eye_w;
	fish_eval_orm_and_eye(has_orm_tex, has_ao_tex, orm, has_split_atlas_uv, pixel_is_fin, is_eye, UV, wet_roughness, scale_metallic, ao_val, rough_val, metal_val, eye_w);

	vec3 v_w = normalize(CAMERA_POSITION_WORLD - v_world_pos);
	vec3 tank_pos = tank_inv_rot * (v_world_pos - tank_origin_world);
	float depth_below = max(0.0, waterline - tank_pos.y);
	float height_above_sand = max(0.0, tank_pos.y - sand_y);
	vec3 l_dir = normalize(light_tilt);

	vec2 proj_xz = tank_pos.xz + (light_tilt.xz / max(light_tilt.y, 0.25)) * depth_below;
	float c_soft = fish_soft_caustics(proj_xz + vec2(0.0, tank_pos.y * 0.22), clock);
	float dorsal_wrap = smoothstep(-0.18, 0.72, dot(n_w, l_dir));
	float depth_atten = fish_depth_attenuation(depth_below, waterline);

	float c_active = (1.0 - eye_w) * clamp(caustic_strength * reflection_strength, 0.0, 1.2);
	float dapple_mod = mix(1.0, mix(0.88, 1.18, clamp(c_soft, 0.0, 1.0)), dorsal_wrap * c_active);
	vec3 final_albedo = base_albedo * dapple_mod * mix(1.0, ao_val, 0.55);

	ALBEDO = final_albedo;
	AO = ao_val * clamp(max(ambient_base_gain, reflection_strength * 0.65), 0.0, 1.0);
	AO_LIGHT_AFFECT = 0.0;
	ROUGHNESS = rough_val;
	SPECULAR = mix(pixel_is_fin ? 0.12 : (has_orm_tex ? mix(0.36, 0.14, rough_val) : wet_specular), 0.54, eye_w);
	METALLIC = metal_val;

	vec3 neutral_top;
	vec3 body_lit = fish_eval_body_lighting(
		base_albedo, final_albedo, n_w, v_w, l_dir, tank_pos, height_above_sand, clock,
		c_soft, dorsal_wrap, depth_atten, ao_val, rough_val, metal_val, eye_w,
		has_orm_tex, scale_sheen, top_water_light, side_water_ambient, sand_bounce_color,
		caustic_color, caustic_strength, ambient_base_gain, neutral_top
	);

	vec3 fin_sss = vec3(0.0);
	if (pixel_is_fin && fin_translucency > 0.01) {
		float membrane_weight = has_orm_tex ? smoothstep(0.45, 0.72, rough_val) : 1.0;
		float backlit = pow(clamp(dot(-v_w, normalize(l_dir + n_w * 0.4)), 0.0, 1.0), 1.5);
		vec3 fin_tint = mix(base_albedo * 1.18, neutral_top, 0.32);
		fin_sss = fin_tint * (0.14 + 0.30 * backlit) * fin_translucency * mix(0.45, 1.25, membrane_weight) * depth_atten;
	}

	EMISSION = (body_lit + fin_sss) * reflection_strength;
}
