extends RefCounted
## Runtime-only embedded underwater optics wrapper for all 202 aquascape props (rocks, reefs, corals,
## driftwood, arches). Preserves PBR maps, alpha scissor, RootedCurrent sway, and StoneAlgae moss, while
## adding physical wet/dry waterline transitions, wave-matched capillary splash bands, and underwater bounce.
## Never modifies source .glb meshes or textures on disk.

const PROP_SHADER := preload("res://scripts/aquarium/water_shaders/ShellPropUnderwater.gdshader")
const WaterProfile := preload("res://scripts/aquarium/TankWaterProfile.gd")

static func wrap_model(model: Node3D) -> Array[Dictionary]:
	var records: Array[Dictionary] = []
	for mi: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		if mi.mesh == null:
			continue
		for s in mi.mesh.get_surface_count():
			# Respect existing custom ShaderMaterials (RootedCurrent / StoneAlgae)
			var override_mat: Material = mi.get_surface_override_material(s)
			if override_mat is ShaderMaterial:
				continue
			var orig: Material = mi.get_active_material(s)
			if not (orig is BaseMaterial3D):
				continue
			var bm := orig as BaseMaterial3D
			# Skip pure alpha-blended decorative decals; wrap opaque & alpha-scissor solids
			if bm.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA:
				continue
			var sm := ShaderMaterial.new()
			sm.shader = PROP_SHADER
			var has_tex := bm.albedo_texture != null
			sm.set_shader_parameter("has_albedo_tex", has_tex)
			if has_tex:
				sm.set_shader_parameter("albedo_tex", bm.albedo_texture)
			sm.set_shader_parameter("albedo_tint", bm.albedo_color)
			sm.set_shader_parameter("use_vertex_color", bm.vertex_color_use_as_albedo)
			var use_scissor := (bm.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR)
			sm.set_shader_parameter("use_alpha_scissor", use_scissor)
			sm.set_shader_parameter("alpha_scissor", bm.alpha_scissor_threshold if use_scissor else 0.45)

			var has_n := bm.normal_enabled and bm.normal_texture != null
			sm.set_shader_parameter("has_normal_tex", has_n)
			if has_n:
				sm.set_shader_parameter("normal_tex", bm.normal_texture)
				sm.set_shader_parameter("normal_depth", bm.normal_scale)

			var orm_tex: Texture2D = bm.roughness_texture if bm.roughness_texture != null else bm.metallic_texture
			sm.set_shader_parameter("has_orm_tex", orm_tex != null)
			if orm_tex != null:
				sm.set_shader_parameter("orm_tex", orm_tex)
				sm.set_shader_parameter("has_ao_tex", bm.ao_enabled and bm.ao_texture != null)
			else:
				sm.set_shader_parameter("has_ao_tex", false)
			sm.set_shader_parameter("base_roughness", bm.roughness)
			sm.set_shader_parameter("base_metallic", bm.metallic)
			sm.set_shader_parameter("base_specular", bm.metallic_specular)

			mi.set_surface_override_material(s, sm)
			records.append({"mesh": mi, "surface": s, "mat": sm, "orig": orig})
	return records

static func sync_tank_water(
	records: Array[Dictionary],
	water_cfg: Dictionary,
	waterline: float,
	sand_y: float,
	wave_amp_m: float,
	clock: float,
	tank_origin_world: Vector3,
	light_gain: float = 1.0,
	base_light_on: bool = true
) -> void:
	if records.is_empty():
		return
	var enabled := bool(water_cfg.get("enabled", true))
	var tint := WaterProfile.as_color(water_cfg.get("tint", WaterProfile.DEFAULT.tint), Color("2f829c"))
	var str_v := clampf(float(water_cfg.get("strength", WaterProfile.DEFAULT.strength)), 0.0, 1.0)
	var eff_tint := Color(0.86, 0.88, 0.90).lerp(tint, str_v)
	var deep := WaterProfile.as_color(water_cfg.get("deep_scatter", WaterProfile.DEFAULT.deep_scatter), Color("0b2a42"))
	var lg := clampf(0.04 + maxf(light_gain, 0.0) * 0.96, 0.04, 2.0) if base_light_on else clampf(maxf(light_gain, 0.0), 0.0, 2.0)
	var side_amb := deep.lerp(tint, 0.48) * lg
	var wetness := clampf(float(water_cfg.get("wetness", WaterProfile.DEFAULT.wetness)), 0.0, 1.0)
	var ripple := clampf(float(water_cfg.get("ripple", WaterProfile.DEFAULT.ripple)), 0.0, 1.0)
	for rec in records:
		var sm: ShaderMaterial = rec.mat
		if not is_instance_valid(sm):
			continue
		sm.set_shader_parameter("water_enabled", enabled)
		sm.set_shader_parameter("tank_origin_world", tank_origin_world)
		sm.set_shader_parameter("waterline", waterline)
		sm.set_shader_parameter("sand_y", sand_y)
		sm.set_shader_parameter("wave_amp_m", wave_amp_m)
		sm.set_shader_parameter("surface_ripple", ripple)
		sm.set_shader_parameter("clock", clock)
		sm.set_shader_parameter("wetness", wetness)
		sm.set_shader_parameter("wet_tint", eff_tint)
		sm.set_shader_parameter("side_water_ambient", side_amb)
		sm.set_shader_parameter("fill_gain", lg)
		sm.set_shader_parameter("ambient_base_gain", 1.0 if base_light_on else 0.0)

static func set_clock_and_origin(records: Array[Dictionary], clock: float, tank_origin_world: Vector3) -> void:
	for rec in records:
		var sm: ShaderMaterial = rec.mat
		if is_instance_valid(sm):
			sm.set_shader_parameter("clock", clock)
			sm.set_shader_parameter("tank_origin_world", tank_origin_world)
