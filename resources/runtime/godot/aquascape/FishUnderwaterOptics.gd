extends RefCounted
## Runtime-only photographic underwater lighting & 6-tier translucency wrapper for all 84 display fish.
## Integrates FishTransparencyHelper (T1a/T1b translucent body+fins, T2a/T2b/T2c opaque body + translucent fins,
## T3/T4 opaque) and syncs per-tank water optics (scatter, caustics, light tilt, visibility).
## Never modifies source .glb meshes or textures on disk.

const Translucency := preload("res://scripts/aquarium/fish_translucency/FishTransparencyHelper.gd")
const WaterProfile := preload("res://scripts/aquarium/TankWaterProfile.gd")

const SHARK_SPECIES := [
	"blacktip_reef_shark",
	"great_hammerhead",
	"scalloped_hammerhead",
	"smooth_hammerhead",
	"whale_shark",
	"bull_shark",
	"great_white_shark",
	"greenland_shark",
	"nurse_shark",
	"nursehound",
	"shortfin_mako_shark",
	"thresher_shark",
	"tiger_shark",
	"skye_manta",
	"spotted_eagle_ray",
]

const SILVERY_MARINE_SPECIES := [
	"black_seabream",
	"red_seabream",
	"sea_bass",
	"atlantic_salmon",
	"pacific_bluefin_tuna",
	"yellowfin_tuna",
	"atlantic_sailfish",
	"blue_marlin",
	"swordfish",
	"hairtail",
	"largehead_hairtail",
	"silver_arowana",
	"silver_carp",
	"mahi_mahi",
	"yellow_croaker",
	"atlantic_tarpon",
	"bigeye_trevally",
	"giant_trevally",
	"great_barracuda",
	"japanese_scad",
	"japanese_anchovy",
	"atlantic_herring",
	"sardine",
]

const SPECIES_OVERRIDES := {
	"blacktip_reef_shark": {"roughness": 0.88, "specular": 0.08, "metallic": 0.0, "sheen": 0.02, "fin_sss": 0.16},
	"black_seabream": {"roughness": 0.64, "specular": 0.20, "metallic": 0.04, "sheen": 0.24, "fin_sss": 0.32},
	"red_seabream": {"roughness": 0.62, "specular": 0.22, "metallic": 0.05, "sheen": 0.28, "fin_sss": 0.38},
}

static func species_profile(species: String) -> Dictionary:
	if SPECIES_OVERRIDES.has(species):
		return SPECIES_OVERRIDES[species]
	if species in SHARK_SPECIES:
		return {"roughness": 0.74, "specular": 0.18, "metallic": 0.02, "sheen": 0.11, "fin_sss": 0.20}
	if species in SILVERY_MARINE_SPECIES:
		return {"roughness": 0.56, "specular": 0.28, "metallic": 0.08, "sheen": 0.30, "fin_sss": 0.34}
	return {"roughness": 0.68, "specular": 0.18, "metallic": 0.03, "sheen": 0.16, "fin_sss": 0.28}

static func get_tier(species: String) -> String:
	return str(Translucency.get_species_config(species).get("tier", "T3_fleshy_opaque"))

static func wrap_model(model: Node3D, species: String, waterline := 4.38, sand_y := 0.10, enable_translucency := true) -> Array[Dictionary]:
	var opt := species_profile(species)
	return Translucency.apply_to_model(model, species, enable_translucency, waterline, sand_y, opt)

static func apply_records(records: Array[Dictionary], enabled: bool, params: Dictionary = {}, enable_translucency := true) -> void:
	for rec in records:
		var mesh: MeshInstance3D = rec.mesh
		if not is_instance_valid(mesh):
			continue
		if enabled:
			var mats: Array = rec.get("all_mats", [rec.lit])
			for m in mats:
				if is_instance_valid(m):
					var sm := m as ShaderMaterial
					for key in params:
						sm.set_shader_parameter(key, params[key])
					sm.set_shader_parameter("translucency_enable", 1.0 if enable_translucency else 0.0)
			var active: ShaderMaterial = rec.get("trans", rec.lit) if enable_translucency else rec.get("opaque", rec.lit)
			rec["lit"] = active
			mesh.set_surface_override_material(rec.surface, active)
		else:
			mesh.set_surface_override_material(rec.surface, rec.orig)

static func sync_tank_water(
	records: Array[Dictionary],
	water_cfg: Dictionary,
	waterline: float,
	sand_y: float,
	clock: float,
	tank_origin_world: Vector3 = Vector3.ZERO,
	tank_half_xz: Vector2 = Vector2(3.0, 1.5),
	sand_bounce_color: Color = Color("d8d0b8"),
	light_gain: float = 1.0,
	base_light_on: bool = true,
	tank_basis: Basis = Basis.IDENTITY
) -> void:
	if records.is_empty():
		return
	var cfg := WaterProfile.normalized(water_cfg) if not water_cfg.is_empty() else WaterProfile.DEFAULT
	var water_on := bool(cfg.get("enabled", true))
	if not water_on:
		apply_records(records, false)
		return
	var trans_on := bool(cfg.get("fish_translucency", true))
	var raw_lg := clampf(maxf(light_gain, 0.0), 0.0, 2.2)
	# Underwater 360-deg scattered volume fill follows a perceptual response curve (strictly 0 when lights are OFF,
	# prevents pitch-black fish outside narrow overhead spotlight cones when custom lamps run at 0.25..0.55 gain!)
	var scatter_lg := pow(raw_lg, 0.58) if raw_lg > 0.0001 else 0.0
	var lg := clampf(0.03 + scatter_lg * 0.97, 0.03, 2.2) if base_light_on else clampf(scatter_lg, 0.0, 2.2)
	var tint := WaterProfile.as_color(cfg.get("tint", WaterProfile.DEFAULT.tint), Color("2f829c"))
	var deep := WaterProfile.as_color(cfg.get("deep_scatter", WaterProfile.DEFAULT.deep_scatter), Color("0b2a42"))
	var shaft := WaterProfile.as_color(cfg.get("shaft_color", WaterProfile.DEFAULT.shaft_color), Color("c4e4ea"))
	var caustic_col := WaterProfile.as_color(cfg.get("caustic_color", WaterProfile.DEFAULT.caustic_color), Color("e2f2ee"))
	var vis := float(cfg.get("visibility_m", 8.0))
	var strength := float(cfg.get("strength", 0.82))
	var clarity := clampf((vis - 2.0) / 14.0, 0.0, 1.0)
	var top_light := shaft.lerp(tint.lightened(0.45), 0.25) * lerpf(0.78, 1.08, clarity) * lg
	var side_amb := deep.lerp(tint, lerpf(0.40, 0.76, clarity)) * lerpf(0.60, 1.0, clampf(strength + 0.25, 0.0, 1.0)) * lg
	var caustics_total := clampf(float(cfg.get("caustics", 0.44)) * float(cfg.get("fish_caustics_gain", 1.0)) * clampf(light_gain, 0.0, 2.0), 0.0, 2.0)
	var fill_gain := clampf(float(cfg.get("fish_fill_gain", 1.0)), 0.5, 1.8)
	var refl := clampf((0.86 + float(cfg.get("reflection", 0.12)) * 1.1) * fill_gain * lg, 0.06 if base_light_on else 0.0, 2.4)
	var tilt := Vector3(float(cfg.get("light_tilt_x", 0.24)), 1.0, float(cfg.get("light_tilt_z", 0.14)))
	var ext_vec := WaterProfile.extinction_vector(
		float(cfg.get("red_absorption", WaterProfile.DEFAULT.red_absorption)),
		float(cfg.get("blue_clarity", WaterProfile.DEFAULT.blue_clarity)),
		tint
	)
	var scatter_fog := clampf(float(cfg.get("scatter_fog", WaterProfile.DEFAULT.scatter_fog)), 0.0, 1.0)
	var v_decay := clampf(float(cfg.get("vertical_decay", WaterProfile.DEFAULT.vertical_decay)), 0.0, 0.8)
	var surf_glow := clampf(float(cfg.get("surface_glow", 1.0)) * lg, 0.03 if base_light_on else 0.0, 2.4)

	var params := {
		"tank_origin_world": tank_origin_world,
		"tank_inv_rot": tank_basis.orthonormalized().transposed(),
		"tank_half_xz": Vector2(maxf(tank_half_xz.x, 0.5), maxf(tank_half_xz.y, 0.5)),
		"waterline": waterline,
		"sand_y": sand_y,
		"clock": clock,
		"light_tilt": tilt,
		"top_water_light": top_light,
		"side_water_ambient": side_amb,
		"sand_bounce_color": sand_bounce_color,
		"caustic_color": caustic_col,
		"caustic_strength": caustics_total,
		"reflection_strength": refl,
		"ambient_base_gain": 1.0 if base_light_on else 0.0,
		"water_extinction": ext_vec,
		"water_visibility_m": maxf(vis, 0.5),
		"water_strength": maxf(strength, 0.0),
		"water_scatter_fog": scatter_fog,
		"water_shallow_tint": tint,
		"water_deep_tint": deep,
		"water_vertical_decay": v_decay,
		"water_surface_glow": surf_glow,
	}
	apply_records(records, true, params, trans_on)

static func set_clock(records: Array[Dictionary], clock: float) -> void:
	Translucency.set_clock(records, clock)

static func set_tank_origin(records: Array[Dictionary], origin: Vector3, tank_basis: Basis = Basis.IDENTITY) -> void:
	var inv_rot := tank_basis.orthonormalized().transposed()
	for rec in records:
		for m in rec.get("all_mats", [rec.lit]):
			if is_instance_valid(m):
				var sm := m as ShaderMaterial
				sm.set_shader_parameter("tank_origin_world", origin)
				sm.set_shader_parameter("tank_inv_rot", inv_rot)
