extends RefCounted
## Display mesh for a committed tank, with independently drawn wettable bed, optical glass, and water surface.
const Design = preload("ShellDesign.gd")
const BEDS = {
	"fine_sand": ["细沙", preload("res://assets/aquascape-sand-v1/fine-sand.png")],
	"quartz_white": ["白石英", preload("res://assets/aquascape-substrates-v2/quartz_white.png")],
	"coral_coarse_sand": ["粗颗粒珊瑚砂", preload("res://assets/aquascape-substrates-v2/coral_coarse_sand.png")],
	"crushed_shell_sand": ["碎贝壳海沙", preload("res://assets/aquascape-substrates-v2/crushed_shell_sand.png")],
	"reef_rock_bed": ["深海礁岩碎底", preload("res://assets/aquascape-substrates-v2/reef_rock_bed.png")],
	"white_sand_reef_mix": ["白沙混碎礁", preload("res://assets/aquascape-substrates-v2/white_sand_reef_mix.png")],
	"white_sand_shell_mix": ["白沙混碎贝", preload("res://assets/aquascape-substrates-v2/white_sand_shell_mix.png")],
	"river_gravel": ["河砾", preload("res://assets/aquascape-substrates-v2/river_gravel.png")],
	"aquasoil_dark": ["深色底泥", preload("res://assets/aquascape-substrates-v2/aquasoil_dark.png")],
	"bare": ["裸缸底（无沙）", null]
}
const Interior = preload("ShellInterior.gd")
const WaterProfile = preload("../TankWaterProfile.gd")
const FFT_NORMAL_TEX := preload("res://scripts/aquarium/water_textures/water_fft_normal.png")
const GLASS_SHADER := preload("ShellGlass.gdshader")
const SUBSTRATE_WET_SHADER := preload("res://scripts/aquarium/water_shaders/ShellSubstrateWet.gdshader")
const DEFAULT_BED = {"substrate": "fine_sand", "depth_cm": 5, "base_light": false}
static var finishes := {}
static var _water_grid_path := PackedVector2Array()
static var _water_grid_verts := PackedVector2Array()

static func valid_interior(value: Variant) -> bool:
	return value is Dictionary and value.get("substrate") is String and BEDS.has(value.substrate) and Design.number(value.get("depth_cm")) and value.depth_cm >= 0 and value.depth_cm <= 20 and (value.substrate != "bare" or (value.depth_cm == 0 and value.get("heights", []).is_empty())) and Interior.valid(value)

static func apply_substrate_water_params(mat: ShaderMaterial, water_cfg: Dictionary, waterline_y: float, fill_gain: float = 1.0, ambient_base_gain: float = 1.0) -> void:
	if mat == null or mat.shader != SUBSTRATE_WET_SHADER:
		return
	mat.set_shader_parameter("water_enabled", bool(water_cfg.get("enabled", true)))
	mat.set_shader_parameter("waterline_y", waterline_y)
	mat.set_shader_parameter("wetness", clampf(float(water_cfg.get("wetness", WaterProfile.DEFAULT.wetness)), 0.0, 1.0))
	var raw_tint := WaterProfile.as_color(water_cfg.get("tint", WaterProfile.DEFAULT.tint))
	var str_v := clampf(float(water_cfg.get("strength", WaterProfile.DEFAULT.strength)), 0.0, 1.0)
	var eff_tint := Color(0.86, 0.88, 0.90).lerp(raw_tint, str_v)
	mat.set_shader_parameter("wet_tint", eff_tint)
	var fog_v := clampf(float(water_cfg.get("scatter_fog", WaterProfile.DEFAULT.scatter_fog)), 0.0, 1.0)
	var vis_v := maxf(float(water_cfg.get("visibility_m", WaterProfile.DEFAULT.visibility_m)), 1.5)
	var raw_turb := fog_v * (6.0 / vis_v)
	var turb := clampf((raw_turb - 0.24) / 0.76, 0.0, 1.0)
	mat.set_shader_parameter("water_turbidity", turb)
	mat.set_shader_parameter("fill_gain", clampf(fill_gain, 0.0, 2.0))
	mat.set_shader_parameter("ambient_base_gain", clampf(ambient_base_gain, 0.0, 1.0))

static func apply_glass_water_params(mat: ShaderMaterial, water_cfg: Dictionary, waterline_y: float, bed_y: float, surf_bright: float = -1.0, tank_height: float = -1.0) -> void:
	if mat == null or mat.shader != GLASS_SHADER:
		return
	var bright := surf_bright if surf_bright >= 0.0 else clampf(float(water_cfg.get("surface_glow", 1.0)), 0.03, 2.2)
	var wave_amp_m := WaterProfile.wave_amp_meters(water_cfg, waterline_y, tank_height)
	mat.set_shader_parameter("shallow_tint", WaterProfile.as_color(water_cfg.get("tint", WaterProfile.DEFAULT.tint)))
	mat.set_shader_parameter("deep_tint", WaterProfile.as_color(water_cfg.get("deep_scatter", WaterProfile.DEFAULT.deep_scatter)))
	mat.set_shader_parameter("highlight_tint", WaterProfile.as_color(water_cfg.get("shaft_color", WaterProfile.DEFAULT.shaft_color)))
	mat.set_shader_parameter("surface_speed", float(water_cfg.get("current_speed", 1.0)))
	mat.set_shader_parameter("surface_ripple", float(water_cfg.get("ripple", 0.28)))
	mat.set_shader_parameter("surface_wave", float(water_cfg.get("wave_amp", 0.22)))
	mat.set_shader_parameter("surface_reflection", float(water_cfg.get("reflection", 0.16)))
	mat.set_shader_parameter("surface_brightness", bright)
	mat.set_shader_parameter("water_enabled", bool(water_cfg.get("enabled", true)))
	mat.set_shader_parameter("waterline_y", waterline_y)
	mat.set_shader_parameter("tank_height", tank_height)
	mat.set_shader_parameter("bed_y", bed_y)
	mat.set_shader_parameter("wave_amp_m", wave_amp_m)
	mat.set_shader_parameter("meniscus_strength", clampf(float(water_cfg.get("meniscus_strength", WaterProfile.DEFAULT.meniscus_strength)), 0.0, 1.0))
	mat.set_shader_parameter("glass_style", float(clampi(int(round(float(water_cfg.get("glass_style", WaterProfile.DEFAULT.glass_style)))), 0, 3)))
	mat.set_shader_parameter("glass_refraction", clampf(float(water_cfg.get("glass_refraction", WaterProfile.DEFAULT.glass_refraction)), 0.0, 1.0))
	mat.set_shader_parameter("glass_edge_tint", clampf(float(water_cfg.get("glass_edge_tint", WaterProfile.DEFAULT.glass_edge_tint)), 0.0, 1.0))

static func paint(id: String) -> Material:
	if finishes.has(id):
		return finishes[id]
	if id in ["glass", "water"]:
		var transparent := ShaderMaterial.new()
		transparent.shader = GLASS_SHADER
		transparent.set_shader_parameter("water", id == "water")
		if id == "water":
			transparent.set_shader_parameter("fft_normal_tex", FFT_NORMAL_TEX)
		# Render priority stack:
		#   123 = TankWaterVolumeBox (underwater Beer-Lambert absorption, caustics, fog & god-rays)
		#   124 = Water surface (top-down ripples + real lamp reflections, and underside TIR mirror)
		#   125 = Translucent fish fins & underwater bubbles
		#   126 = Water-surface bubble pop rings
		#   127 = Outer aquarium glass walls & 360-deg waterline meniscus
		transparent.render_priority = 127 if id == "glass" else 124
		finishes[id] = transparent
	elif BEDS.has(id):
		var sub := ShaderMaterial.new()
		sub.shader = SUBSTRATE_WET_SHADER
		if id != "bare" and BEDS[id][1] != null:
			sub.set_shader_parameter("use_texture", true)
			sub.set_shader_parameter("albedo_tex", BEDS[id][1])
			sub.set_shader_parameter("base_roughness", 0.92)
		else:
			sub.set_shader_parameter("use_texture", false)
			sub.set_shader_parameter("base_color", Color("#70898b"))
			sub.set_shader_parameter("base_roughness", 0.88)
		sub.set_shader_parameter("base_metallic", 0.0)
		apply_substrate_water_params(sub, WaterProfile.DEFAULT, 2.4)
		finishes[id] = sub
	else:
		var solid := StandardMaterial3D.new()
		solid.cull_mode = BaseMaterial3D.CULL_DISABLED
		solid.albedo_color = Color("#485961")
		solid.metallic = 0.42
		solid.roughness = 0.36
		finishes[id] = solid
	return finishes[id]

static func face_vertex(mesh: ImmediateMesh, p: Vector2, y: float, n: Vector3) -> void:
	mesh.surface_set_normal(n)
	mesh.surface_set_uv(p * 1.25)
	mesh.surface_add_vertex(Vector3(p.x, y, p.y))

static func cap(mesh: ImmediateMesh, path: PackedVector2Array, triangles: PackedInt32Array, y: float, material: Material) -> void:
	mesh.surface_begin(Mesh.PRIMITIVE_TRIANGLES, material)
	for i in triangles:
		face_vertex(mesh, path[i], y, Vector3.UP)
	mesh.surface_end()

static func water_cap_grid(mesh: ImmediateMesh, path: PackedVector2Array, box: Rect2, y: float, material: Material) -> void:
	# Subdivided contour-clipped grid (~0.42m cells) so 3D rolling waves smoothly deform the entire water surface & front waterline!
	if path != _water_grid_path:
		var verts := PackedVector2Array()
		var nx := clampi(ceili(box.size.x / 0.42), 14, 36)
		var nz := clampi(ceili(box.size.y / 0.42), 10, 24)
		var step := Vector2(box.size.x / float(nx), box.size.y / float(nz))
		for z in nz:
			for x in nx:
				var p := box.position + Vector2(float(x) * step.x, float(z) * step.y)
				var tile := PackedVector2Array([p, p + Vector2(step.x, 0.0), p + step, p + Vector2(0.0, step.y)])
				for poly in Geometry2D.intersect_polygons(path, tile):
					for j in Geometry2D.triangulate_polygon(poly):
						verts.append(poly[j])
		if verts.is_empty():
			for j in Geometry2D.triangulate_polygon(path):
				verts.append(path[j])
		_water_grid_path = path
		_water_grid_verts = verts
	mesh.surface_begin(Mesh.PRIMITIVE_TRIANGLES, material)
	for p in _water_grid_verts:
		face_vertex(mesh, p, y, Vector3.UP)
	mesh.surface_end()

static func band(mesh: ImmediateMesh, path: PackedVector2Array, low: float, high: float, material: Material) -> void:
	mesh.surface_begin(Mesh.PRIMITIVE_TRIANGLES, material)
	var n_pts := path.size()
	var seg_normals: Array[Vector3] = []
	seg_normals.resize(n_pts)
	for i in n_pts:
		var a := path[i]
		var b := path[(i + 1) % n_pts]
		seg_normals[i] = Vector3(b.y - a.y, 0.0, a.x - b.x).normalized()
	for i in n_pts:
		var a := path[i]
		var b := path[(i + 1) % n_pts]
		var n_cur := seg_normals[i]
		var n_prev := seg_normals[(i - 1 + n_pts) % n_pts]
		var n_next := seg_normals[(i + 1) % n_pts]
		# Smooth normals across curved arcs (rounded corners / ellipses) while keeping sharp box corners crisp
		var na := (n_prev + n_cur).normalized() if n_prev.dot(n_cur) > 0.75 else n_cur
		var nb := (n_cur + n_next).normalized() if n_cur.dot(n_next) > 0.75 else n_cur
		for j in [0, 1, 2, 0, 2, 3]:
			var is_a: bool = (j == 0 or j == 3)
			face_vertex(mesh, a if is_a else b, low if j < 2 else high, na if is_a else nb)
	mesh.surface_end()

static func build(data: Dictionary) -> ImmediateMesh:
	var path := Design.contour(data.design)
	var triangles := Geometry2D.triangulate_polygon(path)
	var height: float = data.design.height
	var interior: Dictionary = data.get("interior", DEFAULT_BED)
	var bed_y := 0.04 if interior.substrate == "bare" else float(interior.depth_cm) * 0.01
	var wl := Interior.effective_waterline(height, interior)
	var water_cfg: Dictionary = WaterProfile.from_shell_interior(interior)

	var bed_mat: Material = paint(interior.substrate).duplicate()
	if bed_mat is ShaderMaterial:
		apply_substrate_water_params(bed_mat as ShaderMaterial, water_cfg, wl)

	# Inset substrate polygon 4mm inside the glass contour so sand walls NEVER coplanar Z-fight with glass!
	var inset_polys := Geometry2D.offset_polygon(path, -0.004, Geometry2D.JOIN_MITER)
	var sand_path: PackedVector2Array = inset_polys[0] if not inset_polys.is_empty() and inset_polys[0].size() >= 3 else path
	var sand_tris := Geometry2D.triangulate_polygon(sand_path)

	var mesh := ImmediateMesh.new()
	if interior.get("heights", []).is_empty():
		cap(mesh, sand_path, sand_tris, bed_y, bed_mat)
	else:
		preload("ShellBedMesh.gd").draw(mesh, sand_path, Interior.bounds(data.design), interior, height, bed_mat)
	var base_rim := minf(0.025, bed_y)
	if not interior.get("heights", []).is_empty():
		preload("ShellBedMesh.gd").edges(mesh, sand_path, Interior.bounds(data.design), interior, height, bed_mat, base_rim)
	else:
		base_rim = bed_y
	band(mesh, path, 0, base_rim, paint("rim"))

	var glass: ShaderMaterial = paint("glass").duplicate()
	var passage: Dictionary = interior.get("passage", {})
	var route_points := PackedVector4Array()
	var passage_path: Array = passage.get("points", [])
	for i in passage_path.size():
		var point: Array = passage_path[i]
		var start_radius := preload("ShellPassage.gd").node_radius(passage, i)
		var end_radius := preload("ShellPassage.gd").segment_width(passage, mini(i, passage_path.size() - 2)) * 0.5
		route_points.append(Vector4(point[0], point[1], start_radius, end_radius))
	var count := route_points.size()
	route_points.resize(12)
	glass.set_shader_parameter("passage_count", count)
	glass.set_shader_parameter("passage_points", route_points)
	apply_glass_water_params(glass, water_cfg, wl, bed_y, -1.0, height)
	band(mesh, path, base_rim, height, glass)

	if water_cfg.get("enabled", true):
		var water_cap: ShaderMaterial = paint("water").duplicate()
		apply_glass_water_params(water_cap, water_cfg, wl, bed_y, -1.0, height)
		water_cap_grid(mesh, path, Interior.bounds(data.design), wl, water_cap)
	band(mesh, path, height - 0.018, height, paint("rim"))
	return mesh
