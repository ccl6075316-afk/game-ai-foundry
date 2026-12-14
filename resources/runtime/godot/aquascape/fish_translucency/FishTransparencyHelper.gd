extends RefCounted
class_name FishTransparencyHelper
## Unified 84-species underwater transparency wrapper (6 biological tiers + quality toggle).
## Zero modifications to .glb assets on disk. Integrated with FishUnderwaterOptics.gd.

const SYS_DIR := "res://scripts/aquarium/fish_translucency"
const PROFILES_PATH := SYS_DIR + "/fish_transparency_profiles_84.json"
const OPAQUE_LIT_PATH := "res://scripts/aquarium/FishUnderwaterLit.gdshader"

static var _cache_loaded: bool = false
static var _profiles_db: Dictionary = {}
static var _sh_opaque_lit: Shader
static var _sh_body_opaque: Shader
static var _sh_body_trans: Shader
static var _sh_fin_trans: Shader

static func _ensure_loaded() -> void:
	if _cache_loaded:
		return
	var txt := FileAccess.get_file_as_string(PROFILES_PATH)
	var parsed: Variant = JSON.parse_string(txt)
	if parsed is Dictionary:
		_profiles_db = parsed
	_sh_opaque_lit = load(OPAQUE_LIT_PATH)
	_sh_body_opaque = load(SYS_DIR + "/FishUnderwaterBodyOpaque.gdshader")
	_sh_body_trans = load(SYS_DIR + "/FishUnderwaterBodyTranslucent.gdshader")
	_sh_fin_trans = load(SYS_DIR + "/FishUnderwaterFinTranslucent.gdshader")
	_cache_loaded = true

static func get_species_config(species: String) -> Dictionary:
	_ensure_loaded()
	var sp_map: Dictionary = _profiles_db.get("species", {})
	var presets: Dictionary = _profiles_db.get("presets", {})
	var entry: Dictionary = sp_map.get(species, {"tier": "T3_fleshy_opaque"})
	var tier_name: String = String(entry.get("tier", "T3_fleshy_opaque"))
	var cfg: Dictionary = (presets.get(tier_name, {"mode": "single_pass_opaque"}) as Dictionary).duplicate(true)
	cfg["tier"] = tier_name
	var ov: Dictionary = entry.get("overrides", {})
	for k in ov:
		cfg[k] = ov[k]
	return cfg

static func _compute_local_len(model: Node3D) -> float:
	var box := AABB()
	var first := true
	for mi: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		if mi.mesh != null:
			var b := mi.mesh.get_aabb()
			if first:
				box = b
				first = false
			else:
				box = box.merge(b)
	return maxf(box.size.x, 0.001) if not first else 1.0

static func apply_to_model(
	model: Node3D,
	species: String,
	enable_translucency: bool = true,
	waterline: float = 3.2,
	sand_y: float = -0.8,
	surface_opt: Dictionary = {}
) -> Array[Dictionary]:
	_ensure_loaded()
	var cfg := get_species_config(species)
	var mode: String = String(cfg.get("mode", "single_pass_opaque"))
	var local_len := _compute_local_len(model)
	var records: Array[Dictionary] = []

	for mi: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		if mi.mesh == null:
			continue
		for s in mi.mesh.get_surface_count():
			var orig: Material = mi.get_active_material(s)
			if not (orig is BaseMaterial3D):
				continue
			var bm := orig as BaseMaterial3D
			var mat_name := bm.resource_name.to_lower()
			var has_tex := bm.albedo_texture != null
			var has_n := bm.normal_enabled and bm.normal_texture != null
			var orm_tex: Texture2D = bm.roughness_texture if bm.roughness_texture != null else bm.metallic_texture
			var split_atlas := has_tex and (bm.albedo_texture.get_width() == bm.albedo_texture.get_height() * 2)
			var is_eye_surf := "eye" in mat_name
			var has_alpha_cutout := (
				bm.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
				or bm.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA
			)
			var is_fin_surf := (not is_eye_surf) and ("fin" in mat_name or has_alpha_cutout)
			var scissor_val := bm.alpha_scissor_threshold if bm.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR else 0.45

			var bind_common := func(mat: ShaderMaterial):
				mat.set_shader_parameter("has_albedo_tex", has_tex)
				if has_tex:
					mat.set_shader_parameter("albedo_tex", bm.albedo_texture)
				mat.set_shader_parameter("albedo_tint", bm.albedo_color)
				mat.set_shader_parameter("use_vertex_color", bm.vertex_color_use_as_albedo)
				mat.set_shader_parameter("has_normal_tex", has_n)
				if has_n:
					mat.set_shader_parameter("normal_tex", bm.normal_texture)
					mat.set_shader_parameter("normal_depth", maxf(bm.normal_scale, 1.0) * 1.15)
				mat.set_shader_parameter("has_orm_tex", orm_tex != null)
				if orm_tex != null:
					mat.set_shader_parameter("orm_tex", orm_tex)
					mat.set_shader_parameter("has_ao_tex", bm.ao_enabled and bm.ao_texture != null)
				else:
					mat.set_shader_parameter("has_ao_tex", false)
				mat.set_shader_parameter("has_split_atlas_uv", split_atlas)
				mat.set_shader_parameter("waterline", waterline)
				mat.set_shader_parameter("sand_y", sand_y)
				if not surface_opt.is_empty():
					mat.set_shader_parameter("wet_roughness", float(surface_opt.get("roughness", 0.72)))
					mat.set_shader_parameter("wet_specular", float(surface_opt.get("specular", 0.16)))
					mat.set_shader_parameter("scale_metallic", float(surface_opt.get("metallic", 0.02)))
					mat.set_shader_parameter("scale_sheen", float(surface_opt.get("sheen", 0.14)))

			# Build single-pass opaque fallback material (used for T3/T4 or when translucency toggle is OFF)
			var mat_opaque := ShaderMaterial.new()
			mat_opaque.shader = _sh_opaque_lit
			bind_common.call(mat_opaque)
			mat_opaque.set_shader_parameter("is_eye", is_eye_surf)
			mat_opaque.set_shader_parameter("is_fin", split_atlas or is_fin_surf)
			mat_opaque.set_shader_parameter("alpha_scissor", scissor_val)
			mat_opaque.set_shader_parameter("fin_translucency", float(cfg.get("fin_translucency", surface_opt.get("fin_sss", 0.24))))

			var mat_trans: ShaderMaterial = mat_opaque
			var extra_mats: Array[ShaderMaterial] = [mat_opaque]

			if split_atlas and (mode == "two_pass_fin_only" or mode == "two_pass_body_and_fin"):
				var body_mat := ShaderMaterial.new()
				var use_bt := (mode == "two_pass_body_and_fin")
				body_mat.shader = _sh_body_trans if use_bt else _sh_body_opaque
				body_mat.render_priority = 0
				bind_common.call(body_mat)
				body_mat.set_shader_parameter("is_eye", is_eye_surf)
				body_mat.set_shader_parameter("is_fin", false)
				if use_bt:
					body_mat.set_shader_parameter("model_len_local", local_len)
					body_mat.set_shader_parameter("body_translucency", float(cfg.get("body_translucency", 0.50)))
					body_mat.set_shader_parameter("body_pigment_protect", float(cfg.get("body_pigment_protect", 0.88)))
					body_mat.set_shader_parameter("body_trans_x_start", float(cfg.get("body_trans_x_start", 0.16)))
					var tint_arr: Array = cfg.get("body_trans_tint", [0.86, 0.96, 0.98])
					body_mat.set_shader_parameter("body_trans_tint", Color(float(tint_arr[0]), float(tint_arr[1]), float(tint_arr[2])))

				var fin_mat := ShaderMaterial.new()
				fin_mat.shader = _sh_fin_trans
				# Render translucent fins AFTER water volume passes (123/124) & BEFORE outer glass (127)
				# with embedded analytical underwater transmission so distant backgrounds stay depth-accurate!
				fin_mat.render_priority = 125
				bind_common.call(fin_mat)
				fin_mat.set_shader_parameter("is_fin", true)
				fin_mat.set_shader_parameter("alpha_scissor", scissor_val)
				fin_mat.set_shader_parameter("fin_membrane_alpha", float(cfg.get("fin_membrane_alpha", 0.34)))
				fin_mat.set_shader_parameter("fin_ray_alpha", float(cfg.get("fin_ray_alpha", 0.84)))
				fin_mat.set_shader_parameter("fin_pigment_opacity", float(cfg.get("fin_pigment_opacity", 0.45)))
				fin_mat.set_shader_parameter("fin_fresnel_boost", float(cfg.get("fin_fresnel_boost", 0.30)))
				fin_mat.set_shader_parameter("fin_translucency", float(cfg.get("fin_translucency", 0.58)))

				body_mat.next_pass = fin_mat
				mat_trans = body_mat
				extra_mats.append(body_mat)
				extra_mats.append(fin_mat)

			var active_mat: ShaderMaterial = mat_trans if enable_translucency else mat_opaque
			mi.set_surface_override_material(s, active_mat)
			records.append({
				"mesh": mi,
				"surface": s,
				"orig": orig,
				"lit": active_mat,
				"opaque": mat_opaque,
				"trans": mat_trans,
				"all_mats": extra_mats,
				"tier": cfg["tier"],
				"mode": mode,
				"species": species,
			})
	return records

static func set_translucency_enabled(records: Array[Dictionary], enabled: bool) -> void:
	for rec in records:
		var mi: MeshInstance3D = rec["mesh"]
		if is_instance_valid(mi):
			var mat: ShaderMaterial = rec["trans"] if enabled else rec["opaque"]
			rec["lit"] = mat
			mi.set_surface_override_material(int(rec["surface"]), mat)
		for m: ShaderMaterial in rec["all_mats"]:
			if is_instance_valid(m):
				m.set_shader_parameter("translucency_enable", 1.0 if enabled else 0.0)

static func set_clock(records: Array[Dictionary], clock_s: float) -> void:
	for rec in records:
		for m: ShaderMaterial in rec["all_mats"]:
			if is_instance_valid(m):
				m.set_shader_parameter("clock", clock_s)
