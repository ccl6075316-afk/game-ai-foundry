extends Node3D
## Shared hall lighting + configurable theater darkness & HDR Glow atmosphere.
## Retained source artwork and legacy save documents remain 100% compatible.
const PROFILE := "res://assets/aquarium-hall-blue-v5/lighting.json"

const ATMOSPHERE_DEFAULT := {
	"theater_darkness": 0.0,
	"glow_enabled": false,
	"glow_intensity": 0.56,
}

const ATMOSPHERE_PRESETS := [
	{"id": "standard", "name": "标准展厅", "theater_darkness": 0.0, "glow_enabled": false, "glow_intensity": 0.56},
	{"id": "chimelong_theater", "name": "沉浸剧场（长隆/亚特兰蒂斯）", "theater_darkness": 0.85, "glow_enabled": true, "glow_intensity": 0.56},
	{"id": "deep_night", "name": "极夜深海馆", "theater_darkness": 0.96, "glow_enabled": true, "glow_intensity": 0.72},
]

var profile: Dictionary
var atmosphere: Dictionary = ATMOSPHERE_DEFAULT.duplicate(true)
var environment: WorldEnvironment
var fill: DirectionalLight3D
var enabled := true
var building := true
var exhibits: Array = []
var guides: Array = []

static func valid_atmosphere(value: Variant) -> bool:
	if not value is Dictionary:
		return false
	if value.is_empty():
		return true
	if value.has("theater_darkness"):
		var d: Variant = value["theater_darkness"]
		if not (d is float or d is int) or not is_finite(float(d)) or float(d) < 0.0 or float(d) > 1.0:
			return false
	if value.has("glow_enabled") and not (value["glow_enabled"] is bool):
		return false
	if value.has("glow_intensity"):
		var g: Variant = value["glow_intensity"]
		if not (g is float or g is int) or not is_finite(float(g)) or float(g) < 0.0 or float(g) > 1.0:
			return false
	return true

static func normalized_atmosphere(value: Variant = {}) -> Dictionary:
	var result := ATMOSPHERE_DEFAULT.duplicate(true)
	if value is Dictionary and valid_atmosphere(value):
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
	set_state(true, true)

func apply_atmosphere(config: Dictionary) -> void:
	atmosphere = normalized_atmosphere(config)
	set_state(enabled, building)

func set_state(use_exhibit_lighting: bool, construction: bool) -> void:
	enabled = use_exhibit_lighting
	building = construction
	var env := environment.environment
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
