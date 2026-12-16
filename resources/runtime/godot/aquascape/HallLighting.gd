extends Node3D
## Shared hall lighting + configurable theater darkness & HDR Glow atmosphere.
## Retained source artwork and legacy save documents remain 100% compatible.
const PROFILE := "res://assets/aquarium-hall-blue-v5/lighting.json"

const ATMOSPHERE_DEFAULT := {
	"theme": "",
	"theater_darkness": 0.0,
	"light_temp": 0.0,
	"floor_gloss": 0.50,
	"tank_spill": 0.45,
	"outdoor_visible": true,
	"wall_wash_mode": "auto",
	"glow_enabled": false,
	"glow_intensity": 0.56,
}

const HALL_THEME_IDS := ["", "custom", "gallery_coastal", "sumida_warm", "abyss_theater", "coastal_day", "acnh_museum"]
const WALL_WASH_MODES := ["auto", "warm", "cool", "off"]

const LIGHTING_PRESETS := [
	{
		"id": "gallery_coastal",
		"name": "美术馆自然日光",
		"theme": "gallery_coastal",
		"theater_darkness": 0.0,
		"light_temp": 0.16,
		"floor_gloss": 0.56,
		"tank_spill": 0.28,
		"outdoor_visible": true,
		"wall_wash_mode": "auto",
		"glow_enabled": true,
		"glow_intensity": 0.36,
	},
	{
		"id": "sumida_warm",
		"name": "墨田暖木暮光",
		"theme": "sumida_warm",
		"theater_darkness": 0.42,
		"light_temp": 0.65,
		"floor_gloss": 0.64,
		"tank_spill": 0.78,
		"outdoor_visible": true,
		"wall_wash_mode": "warm",
		"glow_enabled": true,
		"glow_intensity": 0.50,
	},
	{
		"id": "abyss_theater",
		"name": "深海琉璃暗厅",
		"theme": "abyss_theater",
		"theater_darkness": 0.90,
		"light_temp": -0.78,
		"floor_gloss": 0.64,
		"tank_spill": 1.24,
		"outdoor_visible": false,
		"wall_wash_mode": "cool",
		"glow_enabled": true,
		"glow_intensity": 0.60,
	},
	{
		"id": "coastal_day",
		"name": "明朗海滨晴日",
		"theme": "coastal_day",
		"theater_darkness": 0.0,
		"light_temp": -0.18,
		"floor_gloss": 0.60,
		"tank_spill": 0.24,
		"outdoor_visible": true,
		"wall_wash_mode": "auto",
		"glow_enabled": true,
		"glow_intensity": 0.40,
	},
]

const HALL_THEME_PRESETS := [
	{
		"id": "gallery_coastal",
		"name": "现代海滨美术馆",
		"desc": "暖白微水泥厚墙 · 3D浅白蜡木格栅 · 极简海滨",
		"tex": "res://assets/hall-pbr-v1/textures/smooth_gal_terrazzo.png",
		"accent": "#648996",
		"base_floor_finish": 24,
		"wall_finish": 9,
		"exterior_wall": {"profile": "smooth_gallery", "theme": "smooth_gallery"},
		"hall_atmosphere": {
			"theme": "gallery_coastal", "theater_darkness": 0.0, "light_temp": 0.16,
			"floor_gloss": 0.56, "tank_spill": 0.28, "outdoor_visible": true,
			"wall_wash_mode": "auto", "glow_enabled": true, "glow_intensity": 0.36,
		},
	},
	{
		"id": "sumida_warm",
		"name": "墨田暖木水光馆",
		"desc": "3D胡桃木竖格栅厚墙 · 丝滑暖灰水磨石 · 暖木冷水",
		"tex": "res://assets/hall-pbr-v1/textures/smooth_sumida_wood.png",
		"accent": "#b88248",
		"base_floor_finish": 27,
		"wall_finish": 11,
		"exterior_wall": {"profile": "smooth_sumida", "theme": "smooth_sumida"},
		"hall_atmosphere": {
			"theme": "sumida_warm", "theater_darkness": 0.42, "light_temp": 0.65,
			"floor_gloss": 0.64, "tank_spill": 0.78, "outdoor_visible": true,
			"wall_wash_mode": "warm", "glow_enabled": true, "glow_intensity": 0.50,
		},
	},
	{
		"id": "abyss_theater",
		"name": "深海琉璃剧场",
		"desc": "深海绀青厚墙暗金细边 · 丝滑深海板岩 · 缸光映石",
		"tex": "res://assets/hall-pbr-v1/textures/smooth_abyss_slate.png",
		"accent": "#2b78b8",
		"base_floor_finish": 28,
		"wall_finish": 10,
		"exterior_wall": {"profile": "smooth_abyss", "theme": "smooth_abyss"},
		"hall_atmosphere": {
			"theme": "abyss_theater", "theater_darkness": 0.90, "light_temp": -0.78,
			"floor_gloss": 0.64, "tank_spill": 1.24, "outdoor_visible": false,
			"wall_wash_mode": "cool", "glow_enabled": true, "glow_intensity": 0.60,
		},
	},
	{
		"id": "coastal_day",
		"name": "明朗海滨馆",
		"desc": "海雾蓝圆角厚墙 · 丝滑冰蓝石 · 阳光海滨",
		"tex": "res://assets/hall-pbr-v1/textures/smooth_aq_ice_stone.png",
		"accent": "#28a2c4",
		"base_floor_finish": 21,
		"wall_finish": 9,
		"exterior_wall": {"profile": "smooth_coastal", "theme": "smooth_coastal"},
		"hall_atmosphere": {
			"theme": "coastal_day", "theater_darkness": 0.0, "light_temp": -0.18,
			"floor_gloss": 0.60, "tank_spill": 0.24, "outdoor_visible": true,
			"wall_wash_mode": "auto", "glow_enabled": true, "glow_intensity": 0.40,
		},
	},
]

const ATMOSPHERE_PRESETS := LIGHTING_PRESETS

var profile: Dictionary
var atmosphere: Dictionary = ATMOSPHERE_DEFAULT.duplicate(true)
var environment: WorldEnvironment
var fill: DirectionalLight3D
var enabled := true
var building := true
var exhibits: Array = []
var guides: Array = []
var _sky_mat: ProceduralSkyMaterial
var _sky_res: Sky
var _refl_probe: ReflectionProbe
var _outdoor_context: Node3D
var _plaza_mat: StandardMaterial3D
var _sea_mat: StandardMaterial3D
var _grass_mat: StandardMaterial3D
var _spot_rig: Node3D

static func valid_atmosphere(value: Variant) -> bool:
	if not value is Dictionary:
		return false
	if value.is_empty():
		return true
	if value.has("theme"):
		var t: Variant = value["theme"]
		if not (t is String) or not (str(t) in HALL_THEME_IDS):
			return false
	if value.has("theater_darkness"):
		var d: Variant = value["theater_darkness"]
		if not (d is float or d is int) or not is_finite(float(d)) or float(d) < 0.0 or float(d) > 1.0:
			return false
	if value.has("light_temp"):
		var lt: Variant = value["light_temp"]
		if not (lt is float or lt is int) or not is_finite(float(lt)) or float(lt) < -1.0 or float(lt) > 1.0:
			return false
	if value.has("floor_gloss"):
		var fg: Variant = value["floor_gloss"]
		if not (fg is float or fg is int) or not is_finite(float(fg)) or float(fg) < 0.0 or float(fg) > 1.0:
			return false
	if value.has("tank_spill"):
		var ts: Variant = value["tank_spill"]
		if not (ts is float or ts is int) or not is_finite(float(ts)) or float(ts) < 0.0 or float(ts) > 1.6:
			return false
	if value.has("outdoor_visible") and not (value["outdoor_visible"] is bool):
		return false
	if value.has("wall_wash_mode"):
		var wm: Variant = value["wall_wash_mode"]
		if not (wm is String) or not (str(wm) in WALL_WASH_MODES):
			return false
	if value.has("glow_enabled") and not (value["glow_enabled"] is bool):
		return false
	if value.has("glow_intensity"):
		var g: Variant = value["glow_intensity"]
		if not (g is float or g is int) or not is_finite(float(g)) or float(g) < 0.0 or float(g) > 1.0:
			return false
	return true

static func lighting_preset_by_id(preset_id: String) -> Dictionary:
	for p in LIGHTING_PRESETS:
		if str(p.id) == preset_id:
			return p
	return {}

static func normalized_atmosphere(value: Variant = {}) -> Dictionary:
	var result := ATMOSPHERE_DEFAULT.duplicate(true)
	if value is Dictionary and valid_atmosphere(value):
		var tid := str(value.get("theme", ""))
		var seed_preset := lighting_preset_by_id(tid)
		if not seed_preset.is_empty():
			for key in result:
				if seed_preset.has(key):
					result[key] = seed_preset[key]
		for key in result:
			if value.has(key):
				result[key] = value[key]
	return result

func _ready() -> void:
	profile = JSON.parse_string(FileAccess.get_file_as_string(PROFILE))
	environment = WorldEnvironment.new()
	environment.environment = Environment.new()
	add_child(environment)
	environment.environment.background_mode = Environment.BG_COLOR
	environment.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	fill = DirectionalLight3D.new()
	# Overhead museum gallery lighting angle (top-down with gentle sculpting slant, never side-window sunbeams)
	fill.rotation_degrees = Vector3(-74, -22, 0)
	fill.shadow_blur = 1.6
	fill.shadow_bias = 0.04
	fill.directional_shadow_max_distance = 52.0
	add_child(fill)
	_build_flagship_rigs()
	set_state(true, true)

func _build_flagship_rigs() -> void:
	_sky_mat = ProceduralSkyMaterial.new()
	_sky_mat.sky_top_color = Color("2e7ac0")
	_sky_mat.sky_horizon_color = Color("b2d9ee")
	_sky_mat.ground_bottom_color = Color("315870")
	_sky_mat.ground_horizon_color = Color("82aec7")
	_sky_mat.sun_angle_max = 35.0
	_sky_mat.sun_curve = 0.12
	_sky_res = Sky.new()
	_sky_res.sky_material = _sky_mat

	_refl_probe = ReflectionProbe.new()
	_refl_probe.name = "HallFlagshipReflectionProbe"
	_refl_probe.position = Vector3(0.0, 2.2, 0.0)
	_refl_probe.size = Vector3(44.0, 10.0, 28.0)
	_refl_probe.box_projection = true
	_refl_probe.intensity = 1.02
	_refl_probe.blend_distance = 1.5
	_refl_probe.enable_shadows = false
	_refl_probe.update_mode = ReflectionProbe.UPDATE_ONCE
	_refl_probe.visible = false
	add_child(_refl_probe)

	_spot_rig = Node3D.new()
	_spot_rig.name = "HallFlagshipSpots"
	_spot_rig.visible = false
	add_child(_spot_rig)
	for pos in [Vector3(-8.4, 5.6, -2.2), Vector3(0.0, 5.8, -2.0), Vector3(8.4, 5.6, -2.2)]:
		var sp := SpotLight3D.new()
		sp.position = pos
		sp.rotation_degrees = Vector3(-80.0, 0.0, 0.0)
		sp.light_color = Color("d8f4ff")
		sp.light_energy = 1.20
		sp.light_specular = 0.05
		sp.spot_range = 10.5
		sp.spot_angle = 46.0
		sp.spot_attenuation = 1.35
		sp.shadow_enabled = false
		_spot_rig.add_child(sp)

	_outdoor_context = Node3D.new()
	_outdoor_context.name = "HallOutdoorCoastalContext"
	_outdoor_context.visible = false
	add_child(_outdoor_context)

	_plaza_mat = StandardMaterial3D.new()
	_plaza_mat.albedo_texture = load("res://assets/hall-pbr-v1/textures/smooth_aq_plaza.png")
	_plaza_mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	_plaza_mat.uv1_triplanar = true
	_plaza_mat.uv1_world_triplanar = true
	_plaza_mat.uv1_scale = Vector3.ONE * 0.5
	_plaza_mat.albedo_color = Color("d8ceba")
	_plaza_mat.roughness = 0.76
	_plaza_mat.metallic_specular = 0.14
	var plaza_mi := MeshInstance3D.new()
	var plaza_box := BoxMesh.new()
	plaza_box.size = Vector3(56.0, 0.36, 40.0)
	plaza_mi.mesh = plaza_box
	plaza_mi.material_override = _plaza_mat
	plaza_mi.position = Vector3(0.0, -0.23, 0.0)
	plaza_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_outdoor_context.add_child(plaza_mi)

	var curb_mat := StandardMaterial3D.new()
	curb_mat.albedo_color = Color("b7b0a0")
	curb_mat.roughness = 0.86
	for spec in [
		[Vector3(0.0, -0.02, -20.1), Vector3(56.6, 0.42, 0.45)],
		[Vector3(0.0, -0.02,  20.1), Vector3(56.6, 0.42, 0.45)],
		[Vector3(-28.1, -0.02, 0.0), Vector3(0.45, 0.42, 40.6)],
		[Vector3( 28.1, -0.02, 0.0), Vector3(0.45, 0.42, 40.6)],
	]:
		var cm := MeshInstance3D.new()
		var cb := BoxMesh.new()
		cb.size = spec[1]
		cm.mesh = cb
		cm.material_override = curb_mat
		cm.position = spec[0]
		_outdoor_context.add_child(cm)

	_grass_mat = StandardMaterial3D.new()
	_grass_mat.albedo_color = Color("5d966a")
	_grass_mat.roughness = 0.92
	for gspec in [
		[Vector3(-24.0, 0.02, -8.5), Vector3(4.5, 0.16, 8.0)],
		[Vector3( 24.0, 0.02, -4.0), Vector3(4.5, 0.16, 14.0)],
		[Vector3(0.0, 0.02, -16.5), Vector3(38.0, 0.16, 3.6)],
	]:
		var gm := MeshInstance3D.new()
		var gb := BoxMesh.new()
		gb.size = gspec[1]
		gm.mesh = gb
		gm.material_override = _grass_mat
		gm.position = gspec[0]
		_outdoor_context.add_child(gm)

	_sea_mat = StandardMaterial3D.new()
	_sea_mat.albedo_color = Color("247fb0")
	_sea_mat.roughness = 0.14
	_sea_mat.metallic = 0.12
	_sea_mat.metallic_specular = 0.82
	var sea_mi := MeshInstance3D.new()
	var sea_plane := PlaneMesh.new()
	sea_plane.size = Vector2(300.0, 300.0)
	sea_mi.mesh = sea_plane
	sea_mi.material_override = _sea_mat
	sea_mi.position = Vector3(0.0, -0.64, 0.0)
	sea_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_outdoor_context.add_child(sea_mi)

func _bake_probe_once() -> void:
	if is_instance_valid(_refl_probe):
		_refl_probe.update_mode = ReflectionProbe.UPDATE_ONCE

func get_theme_floor_params() -> Dictionary:
	var tid: String = str(atmosphere.get("theme", ""))
	if tid == "":
		return {"active": false}
	var gloss := clampf(float(atmosphere.get("floor_gloss", 0.56)), 0.0, 1.0)
	var spill := clampf(float(atmosphere.get("tank_spill", 0.45)), 0.0, 1.6)
	var dark := clampf(float(atmosphere.get("theater_darkness", 0.0)), 0.0, 1.0)
	var temp := clampf(float(atmosphere.get("light_temp", 0.0)), -1.0, 1.0)
	# Smooth parametric floor roughness & specular: gloss 0 -> matte 0.66/0.28, gloss 1 -> polished 0.16/0.78
	var f_rough := lerpf(0.66, 0.16, gloss)
	var f_spec := lerpf(0.28, 0.78, gloss)
	# Subtle day-mode color balance on bright stone floors; pure neutral white on dark/twilight stones
	var warm_day := Color("e4dfd7")
	var cool_day := Color("d4dfe6")
	var day_tint := cool_day.lerp(warm_day, clampf(temp * 0.5 + 0.5, 0.0, 1.0))
	var tile_col := day_tint.lerp(Color.WHITE, smoothstep(0.15, 0.55, dark))
	if tid == "gallery_coastal":
		tile_col = Color("e2ded7")
	elif tid == "coastal_day":
		tile_col = Color("d4dfe6")
	elif tid in ["sumida_warm", "abyss_theater"]:
		tile_col = Color.WHITE
	elif tid == "acnh_museum":
		tile_col = Color(0.95, 0.96, 0.97)
	return {
		"active": true,
		"caustic_spill": spill,
		"rock_spill": spill * 1.14,
		"floor_roughness": f_rough,
		"floor_specular": f_spec,
		"tile_color": tile_col,
	}

func apply_atmosphere(config: Dictionary) -> void:
	atmosphere = normalized_atmosphere(config)
	set_state(enabled, building)

func set_state(use_exhibit_lighting: bool, construction: bool) -> void:
	enabled = use_exhibit_lighting
	building = construction
	var env := environment.environment
	var tid: String = str(atmosphere.get("theme", ""))
	if tid != "" and tid in HALL_THEME_IDS:
		_apply_flagship_theme(tid, env)
		return
	if is_instance_valid(_outdoor_context):
		_outdoor_context.visible = false
	if is_instance_valid(_refl_probe):
		_refl_probe.visible = false
	if is_instance_valid(_spot_rig):
		_spot_rig.visible = false
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	env.ssao_enabled = false
	env.ssr_enabled = false
	var base_bg := Color(profile.background) if enabled else Color("101f2b")
	var base_amb_col := Color(profile.ambient_color) if enabled else Color("e0eee7")
	var base_amb_e := float(profile.build_ambient if building else profile.walk_ambient) if enabled else .64
	var base_fill_col := Color(profile.fill_color) if enabled else Color("f2eed6")
	var base_fill_e := float(profile.build_fill if building else profile.walk_fill) if enabled else .40

	var dark := clampf(float(atmosphere.get("theater_darkness", 0.0)), 0.0, 1.0)
	var eff_dark := dark * (0.42 if building else 1.0)
	# Keep outer void obsidian-slate in theater mode even during build (calibrated for Compatibility Filmic gamma)
	env.background_color = base_bg.lerp(Color(0.002, 0.005, 0.012), maxf(eff_dark, dark * 0.88))
	env.ambient_light_color = base_amb_col.lerp(Color("163a66"), eff_dark * 0.85)
	env.ambient_light_energy = lerpf(base_amb_e, 0.08, eff_dark)
	fill.light_color = base_fill_col.lerp(Color("c4eaff"), eff_dark * 0.6)
	fill.light_energy = lerpf(base_fill_e, 0.05, eff_dark)
	fill.shadow_enabled = not enabled

	var glow_on := bool(atmosphere.get("glow_enabled", false))
	var glow_i := clampf(float(atmosphere.get("glow_intensity", 0.56)), 0.0, 1.0)
	env.glow_enabled = glow_on and glow_i > 0.01
	if env.glow_enabled:
		env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
		env.tonemap_exposure = 1.06
		env.glow_intensity = glow_i
		env.glow_strength = 0.88
		env.glow_bloom = lerpf(0.05, 0.22, glow_i)
		env.glow_hdr_threshold = 0.80
		env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SOFTLIGHT
	else:
		env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
		env.tonemap_exposure = 1.0

	exhibits = exhibits.filter(func(ref): return ref.get_ref() != null)
	guides = guides.filter(func(ref): return ref.get_ref() != null)
	for ref in exhibits:
		var rig: Node3D = ref.get_ref()
		rig.visible = enabled
		_apply_tank_profile(rig)
	for ref in guides:
		var guide: MeshInstance3D = ref.get_ref()
		guide.visible = enabled
		guide.material_override.albedo_color = Color(profile.guide_color)
	if is_inside_tree():
		for node in get_tree().get_nodes_in_group("museum_sconce_light"):
			if node is Light3D:
				var sl := node as Light3D
				var base_e: float = float(sl.get_meta("base_energy", 0.58))
				sl.light_energy = lerpf(base_e, base_e * 1.85, eff_dark)

func apply_profile(config: Dictionary) -> void:
	# Review can replay V4 with identical geometry, fish pose and camera.
	profile = config.duplicate(true)
	set_state(enabled, building)

func _apply_flagship_theme(tid: String, env: Environment) -> void:
	var dark := clampf(float(atmosphere.get("theater_darkness", 0.0)), 0.0, 1.0)
	var temp := clampf(float(atmosphere.get("light_temp", 0.0)), -1.0, 1.0)
	var out_vis := bool(atmosphere.get("outdoor_visible", true))
	var wash_mode := str(atmosphere.get("wall_wash_mode", "auto"))

	var spot_tint := Color("d8f4ff")
	var spot_scale := 0.85

	if tid == "gallery_coastal":
		env.background_color = Color("9ab4c2")
		_sky_mat.sky_top_color = Color("5d89a6")
		_sky_mat.sky_horizon_color = Color("d5e2e8")
		_sky_mat.ground_bottom_color = Color("4a5459")
		_sky_mat.ground_horizon_color = Color("9fb0b8")
		env.ambient_light_color = Color("c0cdd4")
		env.ambient_light_energy = 0.38
		fill.rotation_degrees = Vector3(-82, -24, 0)
		fill.light_color = Color("fff6e8")
		fill.light_energy = 0.76
		fill.shadow_enabled = true
		fill.shadow_blur = 3.2
		fill.shadow_opacity = 0.44
		spot_tint = Color("e0f6ff")
		spot_scale = 0.82
		if is_instance_valid(_outdoor_context):
			_outdoor_context.visible = out_vis
			_plaza_mat.albedo_color = Color("cdc7bb")
			_sea_mat.albedo_color = Color("3a7794")
			_grass_mat.albedo_color = Color("6b8c6e")
	elif tid == "coastal_day":
		env.background_color = Color("5ca4cf")
		_sky_mat.sky_top_color = Color("2e7ac0")
		_sky_mat.sky_horizon_color = Color("b2d9ee")
		_sky_mat.ground_bottom_color = Color("315870")
		_sky_mat.ground_horizon_color = Color("82aec7")
		env.ambient_light_color = Color("86b8d6")
		env.ambient_light_energy = 0.38
		fill.rotation_degrees = Vector3(-82, -22, 0)
		fill.light_color = Color("fff3de")
		fill.light_energy = 0.74
		fill.shadow_enabled = true
		fill.shadow_blur = 3.2
		fill.shadow_opacity = 0.46
		spot_tint = Color("d8f4ff")
		spot_scale = 0.85
		if is_instance_valid(_outdoor_context):
			_outdoor_context.visible = out_vis
			_plaza_mat.albedo_color = Color("d8ceba")
			_sea_mat.albedo_color = Color("247fb0")
			_grass_mat.albedo_color = Color("5d966a")
	elif tid == "sumida_warm":
		env.background_color = Color("16242f")
		_sky_mat.sky_top_color = Color("183247")
		_sky_mat.sky_horizon_color = Color("4a6e82")
		_sky_mat.ground_bottom_color = Color("131d24")
		_sky_mat.ground_horizon_color = Color("2b3e4a")
		env.ambient_light_color = Color("8ca8b8")
		env.ambient_light_energy = 0.34
		fill.rotation_degrees = Vector3(-84, -20, 0)
		fill.light_color = Color("ffebd0")
		fill.light_energy = 0.64
		fill.shadow_enabled = true
		fill.shadow_blur = 3.0
		fill.shadow_opacity = 0.48
		spot_tint = Color("8adcf5")
		spot_scale = 0.90
		if is_instance_valid(_outdoor_context):
			_outdoor_context.visible = out_vis
			_plaza_mat.albedo_color = Color("5e656b")
			_sea_mat.albedo_color = Color("193e54")
			_grass_mat.albedo_color = Color("365448")
	elif tid == "abyss_theater":
		env.background_color = Color("040d16")
		_sky_mat.sky_top_color = Color("051424")
		_sky_mat.sky_horizon_color = Color("0f324d")
		_sky_mat.ground_bottom_color = Color("030910")
		_sky_mat.ground_horizon_color = Color("081b2b")
		env.ambient_light_color = Color("1d5580")
		env.ambient_light_energy = 0.16
		fill.rotation_degrees = Vector3(-86, -18, 0)
		fill.light_color = Color("4da0d8")
		fill.light_energy = 0.16
		fill.shadow_enabled = true
		fill.shadow_blur = 3.0
		fill.shadow_opacity = 0.45
		spot_tint = Color("42c6f5")
		spot_scale = 0.72
		if is_instance_valid(_outdoor_context):
			_outdoor_context.visible = out_vis
			_plaza_mat.albedo_color = Color("283440")
			_sea_mat.albedo_color = Color("0c2030")
			_grass_mat.albedo_color = Color("1b302a")
	elif tid == "acnh_museum":
		env.background_color = Color("162732")
		_sky_mat.sky_top_color = Color("2b5870")
		_sky_mat.sky_horizon_color = Color("86b0c0")
		_sky_mat.ground_bottom_color = Color("1c2d36")
		_sky_mat.ground_horizon_color = Color("466370")
		env.ambient_light_color = Color("9fbcc8")
		env.ambient_light_energy = 0.38
		fill.rotation_degrees = Vector3(-84, -22, 0)
		fill.light_color = Color("fcf0db")
		fill.light_energy = 0.62
		fill.shadow_enabled = true
		fill.shadow_blur = 3.0
		fill.shadow_opacity = 0.45
		spot_tint = Color("c2ecfa")
		spot_scale = 0.90
		if is_instance_valid(_outdoor_context):
			_outdoor_context.visible = out_vis
	else:
		# Parametric S-Class Custom Lighting: true overhead indoor ceiling gallery light (zero diagonal outdoor sun shadows!)
		var t01 := clampf(temp * 0.5 + 0.5, 0.0, 1.0) # 0 = cool ocean blue, 0.5 = neutral gallery, 1.0 = warm amber wood
		var day_bg := Color("5fa6cf").lerp(Color("a8bcc4"), t01)
		var twi_bg := Color("122230").lerp(Color("1f262c"), t01)
		var aby_bg := Color("040d16").lerp(Color("0d0b0c"), t01 * 0.45)
		env.background_color = day_bg.lerp(twi_bg, smoothstep(0.0, 0.52, dark)).lerp(aby_bg, smoothstep(0.45, 1.0, dark))

		var day_top := Color("2e7ac0").lerp(Color("7297ad"), t01)
		var twi_top := Color("14304a").lerp(Color("2b3540"), t01)
		var aby_top := Color("051424").lerp(Color("12151a"), t01 * 0.5)
		_sky_mat.sky_top_color = day_top.lerp(twi_top, smoothstep(0.0, 0.52, dark)).lerp(aby_top, smoothstep(0.45, 1.0, dark))

		var day_hor := Color("b0d8ee").lerp(Color("ded9cd"), t01)
		var twi_hor := Color("3b617a").lerp(Color("665e54"), t01)
		var aby_hor := Color("0f324d").lerp(Color("221e1c"), t01 * 0.5)
		_sky_mat.sky_horizon_color = day_hor.lerp(twi_hor, smoothstep(0.0, 0.52, dark)).lerp(aby_hor, smoothstep(0.45, 1.0, dark))

		var day_gnd := Color("315870").lerp(Color("524d47"), t01)
		var aby_gnd := Color("030910").lerp(Color("0b0a0a"), t01 * 0.5)
		_sky_mat.ground_bottom_color = day_gnd.lerp(aby_gnd, dark)
		_sky_mat.ground_horizon_color = _sky_mat.sky_horizon_color.darkened(0.32)

		var amb_cool := Color("7ab3d4").lerp(Color("1c5682"), dark)
		var amb_warm := Color("d6cbb8").lerp(Color("45372b"), dark)
		env.ambient_light_color = amb_cool.lerp(amb_warm, t01)
		env.ambient_light_energy = lerpf(0.38, 0.14, pow(dark, 1.15))

		var key_cool := Color("e6f4ff").lerp(Color("4da0d8"), dark)
		var key_warm := Color("fff2d6").lerp(Color("ffcf94"), dark * 0.85)
		fill.light_color = key_cool.lerp(key_warm, t01)
		fill.light_energy = lerpf(0.75, 0.14, pow(dark, 1.25))
		fill.rotation_degrees = Vector3(lerpf(-82.0, -86.0, dark), lerpf(-24.0, -18.0, dark), 0.0)
		fill.shadow_enabled = true
		fill.shadow_blur = 3.2
		fill.shadow_opacity = 0.46

		spot_tint = Color("42c6f5").lerp(Color("e2f5ff"), 1.0 - dark * 0.65).lerp(Color("ffefd4"), maxf(temp, 0.0) * 0.35)
		spot_scale = lerpf(0.86, 0.72, dark)

		if is_instance_valid(_outdoor_context):
			_outdoor_context.visible = out_vis
			var p_day := Color("d4ccbc").lerp(Color("cdc6b8"), t01)
			var p_night := Color("2d3844").lerp(Color("423b36"), t01)
			_plaza_mat.albedo_color = p_day.lerp(p_night, smoothstep(0.10, 0.88, dark))
			_sea_mat.albedo_color = Color("267eb0").lerp(Color("0b2030"), smoothstep(0.08, 0.90, dark))
			_grass_mat.albedo_color = Color("5e9468").lerp(Color("1c3029"), smoothstep(0.08, 0.90, dark))

	env.sky = _sky_res
	env.background_mode = Environment.BG_COLOR
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_sky_contribution = 0.72
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 1.06
	env.ssao_enabled = true
	env.ssao_radius = 1.15
	env.ssao_intensity = 1.75
	env.ssao_power = 1.35
	env.ssao_detail = 0.55
	env.ssr_enabled = true
	env.ssr_max_steps = 48
	env.ssr_fade_in = 0.10
	env.ssr_fade_out = 1.80
	env.ssr_depth_tolerance = 0.30
	var glow_on := bool(atmosphere.get("glow_enabled", true))
	var glow_i := clampf(float(atmosphere.get("glow_intensity", 0.42)), 0.0, 1.0)
	env.glow_enabled = glow_on and glow_i > 0.01
	env.glow_intensity = glow_i
	env.glow_strength = 0.78
	env.glow_bloom = lerpf(0.04, 0.18, glow_i)
	env.glow_hdr_threshold = 0.96
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SOFTLIGHT

	if is_instance_valid(_spot_rig):
		_spot_rig.visible = true
		for ch in _spot_rig.get_children():
			if ch is SpotLight3D:
				var sp := ch as SpotLight3D
				sp.light_color = spot_tint
				sp.light_energy = 1.40 * spot_scale
	if is_instance_valid(_refl_probe):
		# On Forward+ SubViewport (own_world_3d), baking a giant interior ReflectionProbe
		# replaces ambient/reflection inside its box with black when walk camera enters it.
		# Forward+ SSR + SKY reflection already provides crisp floor/water reflections cleanly.
		_refl_probe.visible = false

	exhibits = exhibits.filter(func(ref): return ref.get_ref() != null)
	guides = guides.filter(func(ref): return ref.get_ref() != null)
	for ref in exhibits:
		var rig: Node3D = ref.get_ref()
		rig.visible = enabled
		_apply_tank_profile(rig)
	for ref in guides:
		var guide: MeshInstance3D = ref.get_ref()
		guide.visible = enabled
		guide.material_override.albedo_color = Color(profile.guide_color)
	if is_inside_tree():
		var dark_mul := lerpf(1.0, 1.90, dark)
		for node in get_tree().get_nodes_in_group("museum_sconce_light"):
			if node is Light3D:
				var sl := node as Light3D
				if not sl.has_meta("base_color"):
					sl.set_meta("base_color", sl.light_color)
				var base_e: float = float(sl.get_meta("base_energy", 0.58))
				var base_c: Color = sl.get_meta("base_color") as Color
				if wash_mode == "off":
					sl.visible = false
				else:
					sl.visible = true
					sl.light_energy = base_e * dark_mul
					if wash_mode == "warm":
						sl.light_color = Color("ffd59a")
					elif wash_mode == "cool":
						sl.light_color = Color("5ec8ff")
					else:
						# "auto": preserve wall's native color on presets; smoothly match temperature in custom mode
						sl.light_color = base_c if tid != "custom" else Color("66c9ff").lerp(Color("ffd59a"), clampf(temp * 0.5 + 0.5, 0.0, 1.0))

func _apply_tank_profile(rig: Node3D) -> void:
	var tank = rig.get_parent()
	var wcfg: Dictionary = tank.get("water_config") if (tank != null and tank.get("water_config") is Dictionary) else {}
	var water_on: bool = bool(wcfg.get("enabled", true))
	var surf_glow: float = clampf(float(wcfg.get("surface_glow", 1.0)), 0.4, 1.8) if water_on else 1.0
	for i in profile.tank_positions_x_m.size():
		var lamp: SpotLight3D = rig.get_node("TankTop%d" % i)
		lamp.light_color = Color(profile.tank_color)
		lamp.set_meta("base_energy", float(profile.tank_energy))
		lamp.light_energy = float(profile.tank_energy) * surf_glow
		rig.get_node("TankStrip%d" % i).material_override.albedo_color = Color(profile.get("fixture_color", "a3bdc2"))
	var spill: OmniLight3D = rig.get_node("BlueSpill")
	var base_spill_color := Color(profile.get("spill_color", "226ac8"))
	var base_spill_energy := float(profile.get("spill_energy", 0.0))
	var base_spill_range := float(profile.get("spill_range_m", 4.0))
	spill.set_meta("base_color", base_spill_color)
	spill.set_meta("base_energy", base_spill_energy)
	spill.set_meta("base_range", base_spill_range)
	var spill_amt := clampf(float(wcfg.get("gallery_spill", 0.0)), 0.0, 1.0)
	if spill_amt > 0.005 and water_on:
		spill.light_color = Color(str(wcfg.get("tint", "1cb6ff")))
		spill.light_energy = maxf(base_spill_energy, spill_amt * 2.4)
		spill.omni_range = maxf(base_spill_range, 6.5)
	else:
		spill.light_color = base_spill_color
		spill.light_energy = base_spill_energy
		spill.omni_range = base_spill_range
	var blue: bool = enabled and profile.has("backdrop_upper")
	tank.backdrop_paint.shader = load("res://scripts/aquarium/HallBlueBackdrop.gdshader" if blue else "res://scripts/aquarium/MarineBackdrop.gdshader")
	if blue:
		tank.backdrop_paint.set_shader_parameter("upper_color", Color(profile.backdrop_upper))
		tank.backdrop_paint.set_shader_parameter("lower_color", Color(profile.backdrop_lower))

func _fixture(parent: Node3D, at: Vector3, size: Vector3, color: Color, self_lit: bool) -> MeshInstance3D:
	var mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = size
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.roughness = 1
	if self_lit:
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mesh.mesh = box
	mesh.material_override = material
	mesh.position = at
	mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mesh)
	return mesh

func attach_tank(tank: Node3D) -> Node3D:
	var rig := Node3D.new()
	rig.name = "ExhibitLighting"
	tank.add_child(rig)
	for i in profile.tank_positions_x_m.size():
		var x: float = profile.tank_positions_x_m[i]
		var z: float = profile.tank_front_z_m
		_fixture(rig, Vector3(x, 2.79, z), Vector3(2.35, .045, .13), Color("243943"), false)
		var strip := _fixture(rig, Vector3(x, 2.762, z), Vector3(2.2, .012, .055), Color("a3bdc2"), true)
		strip.name = "TankStrip%d" % i
		var light := SpotLight3D.new()
		light.name = "TankTop%d" % i
		rig.add_child(light)
		light.position = Vector3(x, 2.72, z)
		light.rotation.x = deg_to_rad(float(profile.tank_tilt_degrees))
		light.light_color = Color(profile.tank_color)
		light.light_energy = float(profile.tank_energy)
		light.spot_range = float(profile.tank_range_m)
		light.spot_angle = float(profile.tank_angle_degrees)
		light.spot_attenuation = float(profile.tank_attenuation)
		light.spot_angle_attenuation = float(profile.tank_edge_attenuation)
		light.shadow_enabled = i < int(profile.tank_shadow_count)
		light.shadow_bias = .04
		light.shadow_normal_bias = .5
	var spill := OmniLight3D.new()
	spill.name = "BlueSpill"
	rig.add_child(spill)
	spill.position = Vector3(0, .45, 1.72)
	spill.omni_attenuation = 1.6
	spill.light_specular = 0.04
	spill.shadow_enabled = false
	_apply_tank_profile(rig)
	rig.visible = enabled
	exhibits.append(weakref(rig))
	return rig

func add_guide(parent: Node3D, at: Vector3, size: Vector3) -> void:
	var marker := _fixture(parent, at, size, Color(profile.guide_color), true)
	marker.name = "LowGuideLight"
	marker.visible = enabled
	guides.append(weakref(marker))
