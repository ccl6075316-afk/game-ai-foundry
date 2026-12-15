extends Node3D
## Interactive 84-Species Patrol, Schooling & Dynamic SDF Avoidance Reviewer.
## Supports switching arbitrary 84-species mixes & schools, switching tank shapes
## (rect / ellipse / concave L) + viewing passage, dragging reef props live,
## triggering feed/scare external hooks, and inspecting 3D Context Steering / OBB / capsule gizmos.

const PatrolSolver = preload("res://scripts/aquarium/patrol/FishPatrolSolver.cs")
const MegaSchoolSolver = preload("res://scripts/aquarium/patrol/FishMegaSchoolSolver.cs")
const MegaSchoolShader = preload("res://scripts/aquarium/patrol/FishMegaSchoolSwim.gdshader")
const MotionAdapter = preload("res://scripts/aquarium/fish_school/FishSchoolMotionAdapter.gd")
const Factory = preload("res://scripts/aquarium/FishInstanceFactory.gd")
const Design = preload("res://scripts/aquarium/tank_design/ShellDesign.gd")
const Interior = preload("res://scripts/aquarium/tank_design/ShellInterior.gd")
const ShellBed = preload("res://scripts/aquarium/tank_design/ShellBedMesh.gd")
const Finished = preload("res://scripts/aquarium/tank_design/FinishedShell.gd")
const RootedCurrent = preload("res://scripts/aquarium/tank_design/RootedCurrent.gd")
const TankFrame = preload("res://scripts/aquarium/tank_design/ShellTankFrame.gd")
const DetailKit = preload("res://scripts/aquarium/hall_cladding/HallDetailKit.gd")
const Passage = preload("res://scripts/aquarium/tank_design/ShellPassage.gd")
const PassageView = preload("res://scripts/aquarium/tank_design/ShellPassageView.gd")
const WaterProfile = preload("res://scripts/aquarium/TankWaterProfile.gd")
const WaterRendererScript = preload("res://scripts/aquarium/TankWaterRenderer.gd")
const WaterParticlesScript = preload("res://scripts/aquarium/TankWaterParticles.gd")
const FishOptics = preload("res://scripts/aquarium/FishUnderwaterOptics.gd")
const FloorSmoothShader = preload("res://scripts/aquarium/HallFloorSmooth.gdshader")
const FLOOR_STONE_TEX = preload("res://assets/hall-pbr-v1/textures/smooth_aq_ice_stone.png")
const FLOOR_RUNNER_TEX = preload("res://assets/hall-pbr-v1/textures/smooth_aq_indigo_runner.png")
const WALL_TEAL_TEX = preload("res://assets/hall-pbr-v1/textures/museum_teal_wall_albedo.png")

enum InteractMode { ORBIT, DRAG_PROP, FEED, SCARE }
enum ViewMode { VISITOR_GALLERY, GLASS_CLOSEUP, UNDERWATER_DIVE, AERIAL_ORBIT }
const VIEW_MODE_NAMES := [
	"游客步廊平视（主视窗）",
	"前玻璃贴窗仰视",
	"水下潜游视角",
	"全局鸟瞰（自由环绕）",
]

const PRESETS := [
	{
		"name": "Batch 10 · 远洋温顺巨兽与巨鲸收官 (7巨兽 + 1350尾超级鱼群)",
		"tank_size": 5,
		"water_preset": "okinawa_kuroshio",
		"fish": [
			{"id": "whale_shark", "count": 2, "school": ""},
			{"id": "humpback_whale", "count": 1, "school": ""},
			{"id": "fin_whale", "count": 1, "school": ""},
			{"id": "blue_whale", "count": 1, "school": ""},
			{"id": "skye_manta", "count": 2, "school": ""},
		],
		"mega_schools": [
			{"id": "sardine", "count": 650, "style": "baitball", "offset": Vector3(-8.5, 8.2, -10.5), "orbit_rx": 18.0, "orbit_rz": 6.5, "y_min": 4.2, "y_max": 13.5, "phase": 0.4, "swirl": 1.0},
			{"id": "bigeye_trevally", "count": 400, "style": "river", "offset": Vector3(4.0, 9.8, -14.5), "orbit_rx": 32.0, "orbit_rz": 9.5, "y_min": 4.8, "y_max": 15.2, "phase": 1.8, "swirl": -1.0},
			{"id": "yellowback_fusilier", "count": 300, "style": "river", "offset": Vector3(11.0, 6.2, -11.8), "orbit_rx": 24.0, "orbit_rz": 7.5, "y_min": 3.4, "y_max": 12.2, "phase": 3.9, "swirl": 1.0},
		],
	},
	{
		"name": "Batch 9B · 顶级远洋大鲨鱼 (6种, 280~500cm)",
		"tank_size": 4,
		"water_preset": "okinawa_kuroshio",
		"fish": [
			{"id": "bull_shark", "count": 2, "school": ""},
			{"id": "shortfin_mako_shark", "count": 2, "school": ""},
			{"id": "great_hammerhead", "count": 1, "school": ""},
			{"id": "tiger_shark", "count": 1, "school": ""},
			{"id": "thresher_shark", "count": 1, "school": ""},
			{"id": "great_white_shark", "count": 1, "school": ""},
		],
	},
	{
		"name": "Batch 9A · 旗鱼/剑鱼/马林鱼与双髻鲨/黑鳍礁鲨 (6种, 150~350cm)",
		"tank_size": 4,
		"water_preset": "okinawa_kuroshio",
		"fish": [
			{"id": "atlantic_sailfish", "count": 2, "school": ""},
			{"id": "swordfish", "count": 1, "school": ""},
			{"id": "blue_marlin", "count": 1, "school": ""},
			{"id": "blacktip_reef_shark", "count": 2, "school": ""},
			{"id": "scalloped_hammerhead", "count": 3, "school": "hammerhead_school"},
			{"id": "smooth_hammerhead", "count": 2, "school": "smooth_hh_pair"},
		],
	},
	{
		"name": "Batch 8 · 中大型远洋高速鱼、蝠鲼与翻车鱼 (9种, 120~320cm)",
		"tank_size": 3,
		"water_preset": "okinawa_kuroshio",
		"fish": [
			{"id": "giant_trevally", "count": 2, "school": "gt_pair"},
			{"id": "mahi_mahi", "count": 3, "school": "mahi_pack"},
			{"id": "great_barracuda", "count": 1, "school": ""},
			{"id": "atlantic_tarpon", "count": 2, "school": "tarpon_pair"},
			{"id": "pacific_bluefin_tuna", "count": 2, "school": "bluefin_pack"},
			{"id": "yellowfin_tuna", "count": 3, "school": "yellowfin_pack"},
			{"id": "spotted_eagle_ray", "count": 1, "school": ""},
			{"id": "ocean_sunfish", "count": 1, "school": ""},
			{"id": "skye_manta", "count": 1, "school": ""},
		],
	},
	{
		"name": "Batch 7 · 海洋饵鱼群与中小型群游 (7种, 15~60cm)",
		"tank_size": 1,
		"water_preset": "chimelong_luminous_blue",
		"fish": [
			{"id": "japanese_anchovy", "count": 10, "school": "anchovy_baitball"},
			{"id": "sardine", "count": 10, "school": "sardine_baitball"},
			{"id": "japanese_scad", "count": 7, "school": "scad_shoal"},
			{"id": "yellowback_fusilier", "count": 7, "school": "fusilier_cloud"},
			{"id": "atlantic_herring", "count": 7, "school": "herring_shoal"},
			{"id": "yellow_croaker", "count": 5, "school": "croaker_shoal"},
			{"id": "bigeye_trevally", "count": 4, "school": "trevally_pack"},
		],
	},
	{
		"name": "Batch 6 · 巨型淡水掠食/气呼吸与特殊体型 (6种, 100~200cm)",
		"tank_size": 2,
		"water_preset": "clear_stream",
		"fish": [
			{"id": "hairtail", "count": 3, "school": "hairtail_group"},
			{"id": "goliath_tigerfish", "count": 1, "school": ""},
			{"id": "nile_perch", "count": 1, "school": ""},
			{"id": "electric_eel", "count": 2, "school": ""},
			{"id": "alligator_gar", "count": 2, "school": ""},
			{"id": "arapaima", "count": 2, "school": ""},
		],
	},
	{
		"name": "Batch 5 · 淡水掠食者与沉水巨物 (8种, 50~120cm)",
		"tank_size": 1,
		"water_preset": "clear_stream",
		"fish": [
			{"id": "mandarin_fish", "count": 2, "school": ""},
			{"id": "peacock_bass", "count": 2, "school": ""},
			{"id": "zander", "count": 2, "school": ""},
			{"id": "largemouth_bass", "count": 2, "school": ""},
			{"id": "snakehead", "count": 2, "school": ""},
			{"id": "murray_cod", "count": 1, "school": ""},
			{"id": "northern_pike", "count": 2, "school": ""},
			{"id": "black_carp", "count": 2, "school": ""},
		],
	},
	{
		"name": "Batch 4 · 溪流与河湖中大型淡水鱼 (9种, 31~80cm)",
		"tank_size": 1,
		"water_preset": "clear_stream",
		"fish": [
			{"id": "carp", "count": 2, "school": "carp_group"},
			{"id": "nile_tilapia", "count": 2, "school": "tilapia_group"},
			{"id": "koi", "count": 3, "school": "koi_group"},
			{"id": "rainbow_trout", "count": 3, "school": "trout_school"},
			{"id": "atlantic_salmon", "count": 3, "school": "salmon_school"},
			{"id": "grass_carp", "count": 2, "school": "grass_carp_group"},
			{"id": "silver_carp", "count": 3, "school": "silver_carp_school"},
			{"id": "silver_arowana", "count": 1, "school": ""},
			{"id": "brown_trout", "count": 2, "school": ""},
		],
	},
	{
		"name": "Batch 3 · 小型淡水生态与群游 (7种, 4~30cm)",
		"tank_size": 0,
		"water_preset": "planted_aquascape",
		"fish": [
			{"id": "neon_tetra", "count": 10, "school": "tetra_school"},
			{"id": "sharpbelly", "count": 6, "school": "sharpbelly_school"},
			{"id": "piranha", "count": 3, "school": "piranha_pack"},
			{"id": "discus", "count": 4, "school": "discus_school"},
			{"id": "bluegill", "count": 3, "school": "bluegill_group"},
			{"id": "crucian", "count": 3, "school": "crucian_group"},
			{"id": "yellow_perch", "count": 3, "school": "perch_group"},
		],
	},
	{
		"name": "Batch 2A · 小型珊瑚礁鱼+礁顶群游 (7种, 10~35cm)",
		"tank_size": 0,
		"water_preset": "atlantis_tiffany_reef",
		"fish": [
			{"id": "clownfish", "count": 2, "school": ""},
			{"id": "flame_angelfish", "count": 2, "school": ""},
			{"id": "longnose_butterflyfish", "count": 2, "school": ""},
			{"id": "blue_tang", "count": 2, "school": ""},
			{"id": "lionfish", "count": 1, "school": ""},
			{"id": "sea_goldie_anthias", "count": 6, "school": "anthias_cloud"},
			{"id": "blue_green_chromis", "count": 6, "school": "chromis_cloud"},
		],
	},
	{
		"name": "Batch 2B · 中大型礁岩鱼 (7种, 30~220cm)",
		"tank_size": 2,
		"water_preset": "tropical_reef",
		"fish": [
			{"id": "leopard_coralgrouper", "count": 1, "school": ""},
			{"id": "red_emperor", "count": 2, "school": ""},
			{"id": "giant_grouper", "count": 1, "school": ""},
			{"id": "humphead_wrasse", "count": 1, "school": ""},
			{"id": "black_seabream", "count": 2, "school": ""},
			{"id": "red_seabream", "count": 2, "school": ""},
			{"id": "sea_bass", "count": 2, "school": ""},
		],
	},
	{
		"name": "Batch 1 · 底栖趴地与贴底巡游 (8种)",
		"tank_size": 2,
		"water_preset": "classic_blue",
		"fish": [
			{"id": "pacific_halibut", "count": 1, "school": ""},
			{"id": "nurse_shark", "count": 1, "school": ""},
			{"id": "nursehound", "count": 1, "school": ""},
			{"id": "african_catfish", "count": 1, "school": ""},
			{"id": "redtail_catfish", "count": 1, "school": ""},
			{"id": "amur_sturgeon", "count": 1, "school": ""},
			{"id": "greenland_shark", "count": 1, "school": ""},
			{"id": "loggerhead", "count": 1, "school": ""},
		],
	},
	{
		"name": "远洋大群 + 掠食者",
		"tank_size": 3,
		"water_preset": "okinawa_kuroshio",
		"fish": [
			{"id": "pacific_bluefin_tuna", "count": 3, "school": "tuna_pack"},
			{"id": "yellow_croaker", "count": 14, "school": "croaker_shoal"},
			{"id": "shortfin_mako_shark", "count": 1, "school": ""},
			{"id": "mahi_mahi", "count": 3, "school": "mahi_pack"},
			{"id": "atlantic_sailfish", "count": 1, "school": ""},
		],
	},
	{
		"name": "淡水生态（巨骨舌鱼换气）",
		"tank_size": 2,
		"water_preset": "amazon_blackwater",
		"fish": [
			{"id": "arapaima", "count": 2, "school": ""},
			{"id": "discus", "count": 5, "school": "discus_shoal"},
			{"id": "silver_arowana", "count": 1, "school": ""},
			{"id": "peacock_bass", "count": 2, "school": ""},
			{"id": "piranha", "count": 5, "school": "piranha_pack"},
			{"id": "african_catfish", "count": 1, "school": ""},
		],
	},
]

const TANK_SHAPES := ["圆角矩形展缸", "椭圆展缸", "L 形异形展缸"]
const TANK_SIZES := [
	{"name": "精景小礁缸 (6.5×4.0m)", "w": 6.5, "d": 4.0, "h": 2.5, "cam": 5.6},
	{"name": "中型自建缸 (12×7m)", "w": 12.0, "d": 7.0, "h": 4.2, "cam": 11.4},
	{"name": "主展缸 (20×11m)", "w": 20.0, "d": 11.0, "h": 5.2, "cam": 18.2},
	{"name": "巨型海洋缸 (26×14m)", "w": 26.0, "d": 14.0, "h": 6.2, "cam": 23.5},
	{"name": "黑潮巨洋主缸 (42×22m)", "w": 42.0, "d": 22.0, "h": 8.2, "cam": 34.5},
	{"name": "深海巨鲸穹顶馆 (115×62m)", "w": 115.0, "d": 62.0, "h": 22.0, "cam": 94.0},
]

var solver: RefCounted
var mega_solver: RefCounted
var factory: RefCounted
var profiles: Dictionary = {}
var all_species: Array[String] = []

var tank_root := Node3D.new()
var hall_root := Node3D.new()
var theater_canopy: Node3D
var fish_root := Node3D.new()
var mega_school_root := Node3D.new()
var mega_school_mats: Array[ShaderMaterial] = []
var prop_root := Node3D.new()
var hall_floor_mats: Array[ShaderMaterial] = []
var hall_env_enabled := true
var world_env: Environment
var sun_light: DirectionalLight3D
var fill_light: DirectionalLight3D
var passage_node: Node3D
var debug_mesh_inst := MeshInstance3D.new()
var debug_mesh := ImmediateMesh.new()
var marker_inst := MeshInstance3D.new()
var marker_timer := 0.0

var cam := Camera3D.new()
var view_mode := ViewMode.VISITOR_GALLERY
var fp_pos := Vector3(0.0, 1.65, 6.0)
var fp_yaw := 0.0
var fp_pitch := 0.06
var cam_target := Vector3(0.0, 1.15, 0.0)
var cam_yaw := 0.24
var cam_pitch := -0.26
var cam_dist := 5.6
var orbiting := false
var dragging_prop_idx := -1
var drag_plane := Plane(Vector3.UP, 0.0)

var tank_shape_idx := 0
var tank_size_idx := 0
var use_passage := false
var current_design: Dictionary = {}
var current_contour := PackedVector2Array()
var current_box := Rect2()
var current_waterline := 3.9
var current_sand_y := 0.14
var current_heights := PackedFloat32Array()
var current_bed: Dictionary = {}

var props: Array[Dictionary] = []
var swimmers: Array[Dictionary] = []
var interact_mode := InteractMode.ORBIT
var paused := false
var show_debug := false
var follow_inspected := false
var inspected_idx := 0

# Accepted underwater optics, FFT water surface, liquid-glass contact optics & PZ2 particle/wake-bubble suite
var water_renderer: Node3D
var water_particles: MultiMeshInstance3D
var water_surface_mat: ShaderMaterial
var water_surface_node: MeshInstance3D
var glass_wall_mat: ShaderMaterial
var bed_sand_mat: ShaderMaterial
var water_fx_enabled := true
var water_preset_idx := 0
var water_clarity_idx := 0
var water_glass_idx := 0
var current_water_cfg: Dictionary = WaterProfile.DEFAULT.duplicate(true)
var water_clock := 0.0

# UI controls
var hud_panel: PanelContainer
var mini_bar_btn: Button
var hud_visible := true
var view_mode_btn: OptionButton
var stats_label: Label
var inspect_label: Label
var mode_btn: OptionButton
var preset_btn: OptionButton
var shape_btn: OptionButton
var size_btn: OptionButton
var water_preset_btn: OptionButton
var water_clarity_btn: OptionButton
var water_glass_btn: OptionButton
var water_fx_check: CheckBox
var hall_env_check: CheckBox
var species_btn: OptionButton
var focus_fish_btn: OptionButton
var follow_check: CheckBox
var passage_check: CheckBox
var debug_check: CheckBox
var pause_btn: Button

func _ready() -> void:
	_position_window_macos_safe()
	_setup_environment()
	add_child(hall_root)
	add_child(tank_root)
	add_child(prop_root)
	add_child(fish_root)
	add_child(mega_school_root)

	water_renderer = WaterRendererScript.new()
	add_child(water_renderer)
	water_particles = WaterParticlesScript.new()
	add_child(water_particles)

	debug_mesh_inst.mesh = debug_mesh
	var dbg_mat := StandardMaterial3D.new()
	dbg_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	dbg_mat.vertex_color_use_as_albedo = true
	dbg_mat.no_depth_test = false
	debug_mesh_inst.material_override = dbg_mat
	debug_mesh_inst.visible = show_debug
	add_child(debug_mesh_inst)

	var sp := SphereMesh.new()
	sp.radius = 0.16
	sp.height = 0.32
	marker_inst.mesh = sp
	var m_mat := StandardMaterial3D.new()
	m_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m_mat.albedo_color = Color(1.0, 0.85, 0.2, 0.9)
	marker_inst.material_override = m_mat
	marker_inst.visible = false
	add_child(marker_inst)

	cam.fov = 58.0
	cam.near = 0.08
	cam.far = 600.0
	add_child(cam)
	_update_camera()

	factory = Factory.new()
	profiles = factory.load_profiles()
	for k in profiles.keys():
		all_species.append(str(k))
	all_species.sort()

	solver = PatrolSolver.new()
	mega_solver = MegaSchoolSolver.new()
	_build_ui()
	_rebuild_tank()
	_reset_default_props()
	_load_preset(0)

func _position_window_macos_safe() -> void:
	if DisplayServer.get_name() == "headless":
		return
	DisplayServer.window_set_title("鱼类巡游与群游审查 · 旗舰场馆 + 新水体实景")
	var screen := DisplayServer.SCREEN_PRIMARY
	var usable := DisplayServer.screen_get_usable_rect(screen)
	var dpr := maxf(1.0, DisplayServer.screen_get_scale(screen))
	if usable.size.x > 200 and usable.size.y > 200:
		var w := mini(int(1340.0 * dpr), int(usable.size.x * 0.88))
		var h := mini(int(840.0 * dpr), int(usable.size.y * 0.86))
		var pos := usable.position + Vector2i((usable.size.x - w) / 2, (usable.size.y - h) / 2)
		DisplayServer.window_set_size(Vector2i(w, h))
		DisplayServer.window_set_position(pos)

func _setup_environment() -> void:
	world_env = Environment.new()
	world_env.background_mode = Environment.BG_COLOR
	world_env.background_color = Color("#0c1c28")
	world_env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	world_env.ambient_light_color = Color("#6ca8c4")
	world_env.ambient_light_energy = 0.72
	world_env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	var we := WorldEnvironment.new()
	we.environment = world_env
	add_child(we)

	sun_light = DirectionalLight3D.new()
	sun_light.light_color = Color("#fff4df")
	sun_light.light_energy = 1.65
	sun_light.rotation_degrees = Vector3(-72.0, -22.0, 0.0)
	sun_light.shadow_enabled = true
	sun_light.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS
	sun_light.directional_shadow_max_distance = 160.0
	sun_light.directional_shadow_fade_start = 0.82
	sun_light.shadow_bias = 0.08
	sun_light.shadow_normal_bias = 1.2
	sun_light.shadow_blur = 1.65
	add_child(sun_light)

	fill_light = DirectionalLight3D.new()
	fill_light.light_color = Color("#58a4c8")
	fill_light.light_energy = 0.55
	fill_light.rotation_degrees = Vector3(32.0, -140.0, 0.0)
	add_child(fill_light)

func _sync_hall_lighting() -> void:
	if world_env == null or sun_light == null or fill_light == null:
		return
	var is_mega := tank_size_idx >= 4
	if is_mega:
		world_env.background_color = Color("#030812")
		world_env.ambient_light_color = Color("#24527a")
		world_env.ambient_light_energy = 0.30
		sun_light.light_color = Color("#f6f8ff")
		sun_light.light_energy = 2.15
		sun_light.rotation_degrees = Vector3(-74.0, -18.0, 0.0)
		fill_light.light_color = Color("#1d5f98")
		fill_light.light_energy = 0.36
	else:
		world_env.background_color = Color("#0c1c28")
		world_env.ambient_light_color = Color("#6ca8c4")
		world_env.ambient_light_energy = 0.72
		sun_light.light_color = Color("#fff4df")
		sun_light.light_energy = 1.65
		sun_light.rotation_degrees = Vector3(-72.0, -22.0, 0.0)
		fill_light.light_color = Color("#58a4c8")
		fill_light.light_energy = 0.55
	sun_light.directional_shadow_max_distance = clampf(maxf(45.0, current_box.size.x * 1.45), 45.0, 210.0)

func _build_ui() -> void:
	var canvas := CanvasLayer.new()
	add_child(canvas)

	hud_panel = PanelContainer.new()
	hud_panel.position = Vector2(14, 14)
	hud_panel.custom_minimum_size = Vector2(330, 0)
	var style := StyleBoxFlat.new()
	style.bg_color = Color(0.06, 0.11, 0.16, 0.86)
	style.border_color = Color(0.28, 0.56, 0.70, 0.7)
	style.set_border_width_all(1)
	style.set_corner_radius_all(8)
	style.set_content_margin_all(12)
	hud_panel.add_theme_stylebox_override("panel", style)
	canvas.add_child(hud_panel)

	mini_bar_btn = Button.new()
	mini_bar_btn.position = Vector2(14, 14)
	mini_bar_btn.text = "显示控制面板 [H] · 切视角 [V]"
	mini_bar_btn.visible = false
	var mini_style := StyleBoxFlat.new()
	mini_style.bg_color = Color(0.05, 0.10, 0.15, 0.68)
	mini_style.border_color = Color(0.32, 0.62, 0.78, 0.55)
	mini_style.set_border_width_all(1)
	mini_style.set_corner_radius_all(6)
	mini_style.set_content_margin_all(8)
	mini_bar_btn.add_theme_stylebox_override("normal", mini_style)
	mini_bar_btn.pressed.connect(func(): _set_hud_visible(true))
	canvas.add_child(mini_bar_btn)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 7)
	hud_panel.add_child(vb)

	var title_row := HBoxContainer.new()
	var title := Label.new()
	title.text = "84 鱼统一巡逻与动态避障审查台"
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title.add_theme_font_size_override("font_size", 15)
	title.add_theme_color_override("font_color", Color("#cceeff"))
	title_row.add_child(title)
	var hide_btn := Button.new()
	hide_btn.text = "藏面板(H)"
	hide_btn.pressed.connect(func(): _set_hud_visible(false))
	title_row.add_child(hide_btn)
	vb.add_child(title_row)

	var view_row := HBoxContainer.new()
	var view_lbl := Label.new()
	view_lbl.text = "视角(V):"
	view_lbl.add_theme_font_size_override("font_size", 12)
	view_row.add_child(view_lbl)
	view_mode_btn = OptionButton.new()
	view_mode_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for vn in VIEW_MODE_NAMES:
		view_mode_btn.add_item(vn)
	view_mode_btn.item_selected.connect(func(idx: int): _apply_view_mode(idx as ViewMode))
	view_row.add_child(view_mode_btn)
	vb.add_child(view_row)

	stats_label = Label.new()
	stats_label.text = "准备中..."
	stats_label.add_theme_font_size_override("font_size", 12)
	stats_label.add_theme_color_override("font_color", Color("#9ad4e8"))
	stats_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	vb.add_child(stats_label)

	vb.add_child(HSeparator.new())

	# Preset selector
	preset_btn = OptionButton.new()
	for p in PRESETS:
		preset_btn.add_item(p.name)
	preset_btn.item_selected.connect(func(idx: int): _load_preset(idx))
	vb.add_child(preset_btn)

	# Tank size selector
	size_btn = OptionButton.new()
	for sz in TANK_SIZES:
		size_btn.add_item(sz.name)
	size_btn.item_selected.connect(func(idx: int):
		tank_size_idx = idx
		_rebuild_tank()
		_reset_default_props()
		_apply_view_mode(view_mode)
	)
	vb.add_child(size_btn)

	# Tank shape + passage
	var shape_row := HBoxContainer.new()
	shape_btn = OptionButton.new()
	shape_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for s in TANK_SHAPES:
		shape_btn.add_item(s)
	shape_btn.item_selected.connect(func(idx: int):
		tank_shape_idx = idx
		_rebuild_tank()
		_sync_props_to_solver()
	)
	shape_row.add_child(shape_btn)
	passage_check = CheckBox.new()
	passage_check.text = "隧道"
	passage_check.button_pressed = use_passage
	passage_check.toggled.connect(func(on: bool):
		use_passage = on
		_rebuild_tank()
		_sync_props_to_solver()
	)
	shape_row.add_child(passage_check)
	vb.add_child(shape_row)

	# Water optics preset + toggle (uses accepted TankWaterProfile / TankWaterRenderer / FishUnderwaterOptics)
	var water_row := HBoxContainer.new()
	water_preset_btn = OptionButton.new()
	water_preset_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for wp in WaterProfile.PRESETS:
		water_preset_btn.add_item("水效: " + str(wp.name))
	water_preset_btn.item_selected.connect(func(idx: int):
		water_preset_idx = idx
		_apply_water_optics()
	)
	water_row.add_child(water_preset_btn)
	water_fx_check = CheckBox.new()
	water_fx_check.text = "水效"
	water_fx_check.button_pressed = water_fx_enabled
	water_fx_check.toggled.connect(func(on: bool):
		water_fx_enabled = on
		_apply_water_optics()
	)
	water_row.add_child(water_fx_check)
	hall_env_check = CheckBox.new()
	hall_env_check.text = "场馆"
	hall_env_check.button_pressed = hall_env_enabled
	hall_env_check.toggled.connect(func(on: bool):
		hall_env_enabled = on
		hall_root.visible = on
	)
	water_row.add_child(hall_env_check)
	vb.add_child(water_row)

	var clarity_row := HBoxContainer.new()
	water_clarity_btn = OptionButton.new()
	water_clarity_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	water_clarity_btn.add_item("通透: 预设默认")
	for cp in WaterProfile.CLARITY_PRESETS:
		water_clarity_btn.add_item("通透: " + str(cp.name))
	water_clarity_btn.item_selected.connect(func(idx: int):
		water_clarity_idx = idx
		_apply_water_optics()
	)
	clarity_row.add_child(water_clarity_btn)
	water_glass_btn = OptionButton.new()
	water_glass_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	water_glass_btn.add_item("玻璃: 预设默认")
	for gs in WaterProfile.GLASS_STYLES:
		water_glass_btn.add_item("玻璃: " + str(gs.name))
	water_glass_btn.item_selected.connect(func(idx: int):
		water_glass_idx = idx
		_apply_water_optics()
	)
	clarity_row.add_child(water_glass_btn)
	vb.add_child(clarity_row)

	# Species adder (all 84 species!)
	var sp_row := HBoxContainer.new()
	species_btn = OptionButton.new()
	species_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for sp in all_species:
		var dn := str(profiles[sp].get("locomotion_meta", {}).get("display_name", sp))
		species_btn.add_item(dn)
	sp_row.add_child(species_btn)
	var add1 := Button.new()
	add1.text = "+1"
	add1.pressed.connect(func(): _add_fish_species(all_species[species_btn.selected], 1, ""))
	sp_row.add_child(add1)
	var add5 := Button.new()
	add5.text = "+5群"
	add5.pressed.connect(func():
		var sp := all_species[species_btn.selected]
		_add_fish_species(sp, 5, "custom_" + sp)
	)
	sp_row.add_child(add5)
	vb.add_child(sp_row)

	# Interaction mode
	var mode_row := HBoxContainer.new()
	var mode_lbl := Label.new()
	mode_lbl.text = "左键模式:"
	mode_lbl.add_theme_font_size_override("font_size", 12)
	mode_row.add_child(mode_lbl)
	mode_btn = OptionButton.new()
	mode_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	mode_btn.add_item("旋转视角 (右键也可转)")
	mode_btn.add_item("拖拽造景 (实时避障)")
	mode_btn.add_item("点击投喂 (吸引游来)")
	mode_btn.add_item("点击惊鱼 (爆发闪避)")
	mode_btn.item_selected.connect(func(idx: int): interact_mode = idx as InteractMode)
	mode_row.add_child(mode_btn)
	vb.add_child(mode_row)

	# Prop & playback buttons
	var act_row := HBoxContainer.new()
	var add_rock := Button.new()
	add_rock.text = "+加礁石"
	add_rock.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	add_rock.pressed.connect(_add_random_rock)
	act_row.add_child(add_rock)
	var reset_props := Button.new()
	reset_props.text = "重置造景"
	reset_props.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	reset_props.pressed.connect(_reset_default_props)
	act_row.add_child(reset_props)
	pause_btn = Button.new()
	pause_btn.text = "暂停"
	pause_btn.pressed.connect(func():
		paused = not paused
		pause_btn.text = "继续" if paused else "暂停"
	)
	act_row.add_child(pause_btn)
	vb.add_child(act_row)

	# Debug toggles
	var dbg_row := HBoxContainer.new()
	debug_check = CheckBox.new()
	debug_check.text = "调试线框 (OBB/软群锚点/Context槽)"
	debug_check.button_pressed = show_debug
	debug_check.toggled.connect(func(on: bool):
		show_debug = on
		debug_mesh_inst.visible = on
	)
	dbg_row.add_child(debug_check)
	vb.add_child(dbg_row)

	var focus_row := HBoxContainer.new()
	focus_fish_btn = OptionButton.new()
	focus_fish_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	focus_fish_btn.item_selected.connect(func(idx: int):
		if idx >= 0 and idx < swimmers.size():
			inspected_idx = idx
			if _is_first_person_view():
				_aim_fp_at(swimmers[idx].root.position)
				_update_camera()
			elif not follow_inspected:
				cam_target = swimmers[idx].root.position
				cam_dist = clampf(float(swimmers[idx].length) * 4.5, 0.9, 45.0)
				_update_camera()
	)
	focus_row.add_child(focus_fish_btn)
	follow_check = CheckBox.new()
	follow_check.text = "跟随"
	follow_check.button_pressed = follow_inspected
	follow_check.toggled.connect(func(on: bool):
		follow_inspected = on
		if on and inspected_idx >= 0 and inspected_idx < swimmers.size():
			if _is_first_person_view():
				_aim_fp_at(swimmers[inspected_idx].root.position)
				_update_camera()
			else:
				cam_dist = clampf(float(swimmers[inspected_idx].length) * 4.5, 0.9, 45.0)
	)
	focus_row.add_child(follow_check)
	vb.add_child(focus_row)

	inspect_label = Label.new()
	inspect_label.text = ""
	inspect_label.add_theme_font_size_override("font_size", 11)
	inspect_label.add_theme_color_override("font_color", Color("#d8f0c8"))
	inspect_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	vb.add_child(inspect_label)

	var hint := Label.new()
	hint.text = "视角: V 切游客/贴窗/水下/鸟瞰 | H 隐藏面板 | 拖拽转头 | WASD+QE 走动升降 | 滚轮进退 | G 线框 | Space 暂停"
	hint.add_theme_font_size_override("font_size", 11)
	hint.add_theme_color_override("font_color", Color("#7ea6ba"))
	hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	vb.add_child(hint)

func _rebuild_tank() -> void:
	for c in tank_root.get_children():
		c.queue_free()
	if is_instance_valid(passage_node):
		passage_node.queue_free()
		passage_node = null

	var sz: Dictionary = TANK_SIZES[tank_size_idx]
	var tw: float = sz.w
	var td: float = sz.d
	var th: float = sz.h
	if tank_shape_idx == 0:
		var r := minf(1.0, td * 0.12)
		current_design = {"kind": "rect", "width": tw, "depth": td, "radii": [r, r, r, r], "height": th}
	elif tank_shape_idx == 1:
		current_design = {"kind": "ellipse", "width": tw, "depth": td * 1.05, "radii": [0.0, 0.0, 0.0, 0.0], "height": th}
	else:
		var hw := tw * 0.48
		var hd := td * 0.48
		current_design = {
			"kind": "custom",
			"height": th,
			"points": [[-hw, -hd], [hw, -hd], [hw, hd * 0.12], [hw * 0.14, hd * 0.12], [hw * 0.14, hd], [-hw, hd]],
		}

	current_contour = Design.contour(current_design)
	current_box = Interior.bounds(current_design)
	current_waterline = Interior.waterline(current_design.height)
	current_sand_y = 0.14

	# Build sculpted sand heightfield (flat central & foreground resting flats + gentle sculpted dunes near back/sides)
	var grid := Interior.GRID
	current_heights = PackedFloat32Array()
	current_heights.resize((grid + 1) * (grid + 1))
	for gz in grid + 1:
		for gx in grid + 1:
			var u := float(gx) / grid
			var v := float(gz) / grid
			var back_dune := smoothstep(0.42, 0.04, v) * 0.10 * (0.65 + 0.35 * sin(u * PI * 2.2))
			var side_dune := (smoothstep(0.24, 0.02, u) + smoothstep(0.76, 0.98, u)) * 0.065 * smoothstep(0.95, 0.35, v)
			current_heights[gz * (grid + 1) + gx] = clampf(back_dune + side_dune, 0.0, 0.24)
	var heights_arr: Array = []
	for hv in current_heights:
		heights_arr.append(hv)
	current_bed = {"substrate": "fine_sand", "depth_cm": 14, "heights": heights_arr}

	# Configure solver first so floor heightfield matches visible seabed 1:1
	solver.ConfigureTank(current_contour, current_waterline, current_sand_y, false, current_heights, grid, current_box)
	if mega_solver != null:
		mega_solver.ConfigureTank(current_box, current_waterline, current_sand_y, current_contour)
		var mega_aabb := AABB(
			Vector3(current_box.position.x - 4.0, 0.0, current_box.position.y - 4.0),
			Vector3(current_box.size.x + 8.0, current_waterline + 4.0, current_box.size.y + 8.0)
		)
		for mc in mega_school_root.get_children():
			if mc is MultiMeshInstance3D:
				(mc as MultiMeshInstance3D).custom_aabb = mega_aabb

	# Build production-grade contour-clipped 3D wettable sandbed (ShellSubstrateWet.gdshader) + thick perimeter walls + solid base & top rim.
	# Inset sand 5mm inside the outer glass/rim contour & start side walls above bottom plate so there is ZERO coplanar Z-fighting!
	var h: float = current_design.height
	var tris := Geometry2D.triangulate_polygon(current_contour)
	var inset_polys := Geometry2D.offset_polygon(current_contour, -0.005, Geometry2D.JOIN_ROUND)
	var sand_contour: PackedVector2Array = inset_polys[0] if not inset_polys.is_empty() and inset_polys[0].size() >= 3 else current_contour
	var bed_mesh := ImmediateMesh.new()
	bed_sand_mat = Finished.paint("fine_sand").duplicate() as ShaderMaterial
	var rim_mat: Material = Finished.paint("rim")
	var base_rim := 0.025
	ShellBed.draw(bed_mesh, sand_contour, current_box, current_bed, h, bed_sand_mat)
	ShellBed.edges(bed_mesh, sand_contour, current_box, current_bed, h, bed_sand_mat, 0.004)
	Finished.band(bed_mesh, current_contour, 0.0, base_rim, rim_mat)
	Finished.cap(bed_mesh, current_contour, tris, 0.0, rim_mat)
	Finished.band(bed_mesh, current_contour, h - 0.018, h, rim_mat)
	var floor_inst := MeshInstance3D.new()
	floor_inst.mesh = bed_mesh
	tank_root.add_child(floor_inst)

	# Build liquid-glass contact optics walls (render_priority=127 outside water volume & bubbles, smooth rounded-corner normals)
	glass_wall_mat = Finished.paint("glass").duplicate() as ShaderMaterial
	var glass_mesh := ImmediateMesh.new()
	Finished.band(glass_mesh, current_contour, base_rim, h - 0.018, glass_wall_mat)
	var glass_inst := MeshInstance3D.new()
	glass_inst.mesh = glass_mesh
	glass_inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	tank_root.add_child(glass_inst)

	# Water surface mesh with subdivided contour-clipped 3D rolling wave grid & liquid-mercury TIR underside
	water_surface_mat = Finished.paint("water").duplicate() as ShaderMaterial
	var surf_mesh := ImmediateMesh.new()
	Finished.water_cap_grid(surf_mesh, current_contour, current_box, current_waterline, water_surface_mat)
	water_surface_node = MeshInstance3D.new()
	water_surface_node.mesh = surf_mesh
	water_surface_node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	tank_root.add_child(water_surface_node)
	_rebuild_hall_environment()
	_apply_water_optics()

	# Optional central viewing tunnel passage (only on rect/ellipse)
	var seg_list: Array = []
	var room_list: Array = []
	if use_passage and tank_shape_idx != 2:
		var route := {
			"points": [[-2.0, -0.2], [2.0, -0.2]],
			"width": 2.0,
			"rooms": [{"node": 1, "radius": 1.55}],
		}
		passage_node = PassageView.new()
		tank_root.add_child(passage_node)
		passage_node.build(route, current_design, false, false)
		var pts := Passage.points(route)
		seg_list.append({
			"a": pts[0], "b": pts[1],
			"r_a": Passage.node_radius(route, 0),
			"r_b": Passage.segment_width(route, 0) * 0.5,
			"wall_height": Passage.WALL_HEIGHT,
		})
		room_list.append({"center": pts[1], "radius": 1.55, "wall_height": Passage.WALL_HEIGHT})
	solver.SetPassage(seg_list, room_list)

func _reset_default_props() -> void:
	for p in props:
		if is_instance_valid(p.root):
			p.root.queue_free()
	props.clear()

	# Place multi-layered reef structures scaled proportionally to tank size; for Kuroshio mega-ocean (>=40m),
	# tuck reef structures along the back ridge & flanks so giant pelagics/sharks/whales have an open pelagic highway!
	var bx := current_box.size.x * 0.5
	var bz := current_box.size.y * 0.5
	var sc := clampf(current_box.size.x / 16.0, 0.38, 1.55)
	var defaults := []
	if tank_size_idx >= 4:
		defaults = [
			{"id": "reef_pinnacle", "pos": Vector3(-bx * 0.66, current_sand_y, -bz * 0.68), "scale": Vector3(2.8, 3.2, 2.2) * sc, "rot_y": 0.4},
			{"id": "reef_shelf_terrace", "pos": Vector3(bx * 0.64, current_sand_y, -bz * 0.66), "scale": Vector3(3.0, 2.6, 2.3) * sc, "rot_y": -0.3},
			{"id": "reef_through_arch", "pos": Vector3(0.0, current_sand_y, -bz * 0.70), "scale": Vector3(3.2, 2.8, 2.4) * sc, "rot_y": 0.12},
			{"id": "reef_isolated_hummock", "pos": Vector3(-bx * 0.72, current_sand_y, bz * 0.58), "scale": Vector3(1.8, 1.4, 1.6) * sc, "rot_y": 0.8},
			{"id": "giant_kelp", "pos": Vector3(-bx * 0.84, current_sand_y, -bz * 0.10), "scale": Vector3(1.4, 3.8, 1.4) * sc, "rot_y": 0.2},
			{"id": "giant_kelp", "pos": Vector3(bx * 0.82, current_sand_y, -bz * 0.04), "scale": Vector3(1.4, 3.7, 1.4) * sc, "rot_y": -0.5},
		]
	else:
		defaults = [
			{"id": "reef_pinnacle", "pos": Vector3(-bx * 0.56, current_sand_y, -bz * 0.44), "scale": Vector3(2.3, 2.8, 1.9) * sc, "rot_y": 0.4},
			{"id": "reef_shelf_terrace", "pos": Vector3(bx * 0.54, current_sand_y, -bz * 0.42), "scale": Vector3(2.6, 2.3, 2.1) * sc, "rot_y": -0.3},
			{"id": "reef_through_arch", "pos": Vector3(0.0, current_sand_y, -bz * 0.48), "scale": Vector3(2.8, 2.5, 2.2) * sc, "rot_y": 0.12},
			{"id": "live_elkhorn_colony", "pos": Vector3(-bx * 0.28, current_sand_y, bz * 0.36), "scale": Vector3(1.5, 1.4, 1.5) * sc, "rot_y": 0.5},
			{"id": "live_massive_coral_colony", "pos": Vector3(bx * 0.32, current_sand_y, bz * 0.32), "scale": Vector3(1.5, 1.35, 1.5) * sc, "rot_y": -0.4},
			{"id": "reef_isolated_hummock", "pos": Vector3(-bx * 0.62, current_sand_y, bz * 0.46), "scale": Vector3(1.7, 1.4, 1.5) * sc, "rot_y": 0.8},
			{"id": "giant_kelp", "pos": Vector3(-bx * 0.80, current_sand_y, bz * 0.08), "scale": Vector3(1.3, 3.3, 1.3) * sc, "rot_y": 0.2},
			{"id": "giant_kelp", "pos": Vector3(bx * 0.78, current_sand_y, bz * 0.16), "scale": Vector3(1.3, 3.2, 1.3) * sc, "rot_y": -0.5},
		]
	for d in defaults:
		_spawn_prop(d.id, d.pos, d.scale, d.rot_y)
	_sync_props_to_solver()

func _add_random_rock() -> void:
	var rock_ids := ["reef_pinnacle", "reef_isolated_hummock", "reef_shelf_terrace", "reef_eroded_overhang"]
	var rid: String = rock_ids[props.size() % rock_ids.size()]
	var x := randf_range(current_box.position.x + 1.5, current_box.end.x - 1.5)
	var z := randf_range(current_box.position.y + 1.2, current_box.end.y - 1.2)
	_spawn_prop(rid, Vector3(x, current_sand_y, z), Vector3(1.5, 1.6, 1.4), randf_range(0.0, TAU))
	_sync_props_to_solver()

func _spawn_prop(asset_id: String, pos: Vector3, stretch: Vector3, rot_y: float) -> void:
	var assets := Interior.assets()
	var anchor := Node3D.new()
	prop_root.add_child(anchor)
	var bounds := AABB(Vector3(-0.5, 0.0, -0.5), Vector3.ONE)
	var is_soft := false
	if assets.has(asset_id):
		var asset: Dictionary = assets[asset_id]
		is_soft = asset.has("rooted_current")
		var model: Node3D = (load(asset.model) as PackedScene).instantiate()
		anchor.add_child(model)
		var box := AABB()
		var first := true
		var cur_spd := clampf(float(current_water_cfg.get("current_speed", 1.0)), 0.2, 2.5)
		for child: MeshInstance3D in model.find_children("*", "MeshInstance3D", true, false):
			if is_soft:
				RootedCurrent.apply(child, asset.rooted_current)
				child.set_instance_shader_parameter("current_speed", cur_spd)
			var extent: AABB = (anchor.global_transform.affine_inverse() * child.global_transform) * child.get_aabb()
			box = extent if first else box.merge(extent)
			first = false
		var factor := 1.0 / maxf(0.001, box.size[box.size.max_axis_index()])
		var orig := model.transform
		model.scale *= factor
		model.position -= Vector3(box.get_center().x, box.position.y, box.get_center().z) * factor
		bounds = (model.transform * orig.affine_inverse()) * box
	else:
		var m := MeshInstance3D.new()
		var bm := BoxMesh.new()
		m.mesh = bm
		m.position.y = 0.5
		anchor.add_child(m)

	var fy_prop: float = solver.FloorY(pos.x, pos.z)
	anchor.transform = Transform3D(Basis(Vector3.UP, rot_y).scaled_local(stretch), Vector3(pos.x, fy_prop, pos.z))
	props.append({"id": asset_id, "root": anchor, "bounds": bounds, "soft": is_soft, "scale": stretch, "rot_y": rot_y})

func _sync_props_to_solver() -> void:
	var arr: Array = []
	for p in props:
		arr.append({
			"transform": p.root.transform,
			"bounds": p.bounds,
			"soft": p.soft,
			"id": p.id,
		})
	solver.SetProps(arr)

func _apply_water_optics() -> void:
	var cfg: Dictionary = WaterProfile.preset(water_preset_idx)
	if water_clarity_idx > 0 and water_clarity_idx - 1 < WaterProfile.CLARITY_PRESETS.size():
		var cp: Dictionary = WaterProfile.CLARITY_PRESETS[water_clarity_idx - 1]
		cfg["strength"] = float(cp.strength)
		cfg["scatter_fog"] = float(cp.scatter_fog)
	elif tank_size_idx >= 5:
		# Deep Whale Dome (62m depth): stronger volumetric god rays & atmospheric deep-sea emergence haze
		cfg["visibility_m"] = maxf(float(cfg.get("visibility_m", 16.0)), 25.0)
		cfg["scatter_fog"] = maxf(float(cfg.get("scatter_fog", 0.34)), 0.42)
		cfg["shaft_strength"] = maxf(float(cfg.get("shaft_strength", 0.78)), 0.90)
		cfg["caustics"] = maxf(float(cfg.get("caustics", 0.60)), 0.72)
	if water_glass_idx > 0 and water_glass_idx - 1 < WaterProfile.GLASS_STYLES.size():
		var gs: Dictionary = WaterProfile.GLASS_STYLES[water_glass_idx - 1]
		cfg["glass_style"] = int(gs.style)
		cfg["glass_refraction"] = float(gs.glass_refraction)
		cfg["glass_edge_tint"] = float(gs.glass_edge_tint)
		cfg["meniscus_strength"] = float(gs.meniscus_strength)
	cfg["enabled"] = water_fx_enabled
	# Keep subtle ambient bubbles & motes on in sandbox review
	if float(cfg.get("bubble_curtain", 0.0)) < 0.12:
		cfg["bubble_curtain"] = 0.16
	current_water_cfg = WaterProfile.normalized(cfg)

	var tank_h: float = float(current_design.get("height", current_waterline + 0.09))
	if is_instance_valid(water_surface_node):
		water_surface_node.visible = water_fx_enabled
	if water_surface_mat != null:
		Finished.apply_glass_water_params(water_surface_mat, current_water_cfg, current_waterline, current_sand_y, -1.0, tank_h)
	if glass_wall_mat != null:
		Finished.apply_glass_water_params(glass_wall_mat, current_water_cfg, current_waterline, current_sand_y, -1.0, tank_h)
	if bed_sand_mat != null:
		Finished.apply_substrate_water_params(bed_sand_mat, current_water_cfg, current_waterline)

	if is_instance_valid(water_particles) and current_box.size.x > 0.1:
		var bounds_local := AABB(
			Vector3(current_box.position.x, current_sand_y, current_box.position.y),
			Vector3(current_box.size.x, maxf(0.2, current_waterline - current_sand_y), current_box.size.y)
		)
		water_particles.sync_config(bounds_local, current_water_cfg, tank_shape_idx == 1, [], 1.0, Color.WHITE, {"fish_wake": 0.55, "surface_ripples": 0.75, "iridescence": 0.35})

	var half_xz := Vector2(maxf(0.5, current_box.size.x * 0.5), maxf(0.5, current_box.size.y * 0.5))
	var tint_col := WaterProfile.as_color(current_water_cfg.tint)
	var shape_flag := 1.0 if tank_shape_idx == 1 else (0.5 if tank_shape_idx == 0 else 0.0)
	var t_rects := PackedVector4Array([Vector4(current_box.get_center().x, current_box.get_center().y, half_xz.x, half_xz.y)])
	var t_cols := PackedColorArray([Color(tint_col.r, tint_col.g, tint_col.b, shape_flag)])
	for fm in hall_floor_mats:
		if fm != null:
			fm.set_shader_parameter("tank_count", 1 if water_fx_enabled else 0)
			fm.set_shader_parameter("tank_rects", t_rects)
			fm.set_shader_parameter("tank_colors", t_cols)
			fm.set_shader_parameter("caustic_spill_strength", (1.12 if tank_size_idx >= 4 else 0.78) if water_fx_enabled else 0.0)

	var cur_spd := clampf(float(current_water_cfg.get("current_speed", 1.0)), 0.2, 2.5)
	for p in props:
		if p.get("soft", false) and is_instance_valid(p.root):
			for child: MeshInstance3D in p.root.find_children("*", "MeshInstance3D", true, false):
				child.set_instance_shader_parameter("current_speed", cur_spd)

	for entry in swimmers:
		if entry.has("optics"):
			FishOptics.sync_tank_water(entry.optics, current_water_cfg, current_waterline, current_sand_y, water_clock, tank_root.global_position, half_xz, Color("d8d0b8"), 1.0)
	_sync_mega_school_water()

func _sync_mega_school_water() -> void:
	var top_col := WaterProfile.as_color(current_water_cfg.get("shaft_color", "88ceff"))
	var deep_col := WaterProfile.as_color(current_water_cfg.get("deep_scatter", "052e8c"))
	var c_col := WaterProfile.as_color(current_water_cfg.get("caustic_color", "a4dcff"))
	var c_str := float(current_water_cfg.get("caustics", 0.62)) if water_fx_enabled else 0.0
	for sm in mega_school_mats:
		if sm != null:
			sm.set_shader_parameter("waterline", current_waterline)
			sm.set_shader_parameter("sand_y", current_sand_y)
			sm.set_shader_parameter("top_water_light", Vector3(top_col.r, top_col.g, top_col.b))
			sm.set_shader_parameter("side_water_ambient", Vector3(deep_col.r, deep_col.g, deep_col.b))
			sm.set_shader_parameter("caustic_color", Vector3(c_col.r, c_col.g, c_col.b))
			sm.set_shader_parameter("caustic_strength", c_str)

func _build_visitor_silhouette(height_m: float, mat: StandardMaterial3D, gaze_up_rad: float = 0.24, arm_point: bool = false) -> Node3D:
	var root := Node3D.new()
	var s := height_m / 1.72
	# Legs (two slim pillars slightly apart)
	for side in [-1.0, 1.0]:
		var leg := MeshInstance3D.new()
		var lm := CapsuleMesh.new()
		lm.radius = 0.068 * s
		lm.height = 0.84 * s
		leg.mesh = lm
		leg.material_override = mat
		leg.position = Vector3(side * 0.095 * s, 0.42 * s, 0.0)
		root.add_child(leg)
	# Torso & jacket
	var torso := MeshInstance3D.new()
	var tm := CapsuleMesh.new()
	tm.radius = 0.145 * s
	tm.height = 0.64 * s
	torso.mesh = tm
	torso.scale = Vector3(1.18, 1.0, 0.72)
	torso.material_override = mat
	torso.position = Vector3(0.0, 1.08 * s, 0.0)
	root.add_child(torso)
	# Arms (relaxed at sides, or one gently raised pointing toward whale)
	for side in [-1.0, 1.0]:
		var arm := MeshInstance3D.new()
		var am := CapsuleMesh.new()
		am.radius = 0.048 * s
		am.height = 0.56 * s
		arm.mesh = am
		arm.material_override = mat
		if arm_point and side > 0.0:
			arm.position = Vector3(0.22 * s, 1.38 * s, -0.18 * s)
			arm.rotation = Vector3(-1.05, 0.12, -0.25)
		else:
			arm.position = Vector3(side * 0.21 * s, 1.06 * s, 0.0)
			arm.rotation = Vector3(0.0, 0.0, side * 0.08)
		root.add_child(arm)
	# Neck & head tilted gently upward gazing at the giant ocean wall
	var head := MeshInstance3D.new()
	var hm := SphereMesh.new()
	hm.radius = 0.105 * s
	hm.height = 0.23 * s
	head.mesh = hm
	head.material_override = mat
	head.position = Vector3(0.0, 1.56 * s, -0.02 * s)
	head.rotation = Vector3(gaze_up_rad, 0.0, 0.0)
	root.add_child(head)
	return root

func _rebuild_hall_environment() -> void:
	for c in hall_root.get_children():
		c.queue_free()
	hall_floor_mats.clear()
	theater_canopy = null
	hall_root.visible = hall_env_enabled
	_sync_hall_lighting()
	if current_box.size.x < 0.5:
		return

	var bw := current_box.size.x
	var bd := current_box.size.y
	var bh: float = float(current_design.get("height", 4.0))
	var is_mega := tank_size_idx >= 4
	var visitor_dist := 13.5 if tank_size_idx >= 5 else (10.5 if tank_size_idx == 4 else clampf(maxf(bh * 1.15, bw * 0.34), 3.4, 24.0))
	var side_pad := clampf(bw * 0.25, 4.5, 18.0)
	var back_pad := clampf(bd * 0.25, 3.5, 10.0)
	var front_pad := maxf(clampf(bd * 0.65, 6.0, 30.0), visitor_dist + 6.5)
	var x0 := current_box.position.x - side_pad
	var x1 := current_box.end.x + side_pad
	var z0 := current_box.position.y - back_pad
	var z1 := current_box.end.y + front_pad
	var hall_w := x1 - x0
	var hall_d := z1 - z0
	var cx := (x0 + x1) * 0.5
	var cz := (z0 + z1) * 0.5
	var wall_h := maxf(bh + 3.0, 5.4)
	var h_bounds := Vector4(x0, z0, x1, z1)

	# 1. Production beveled stone tank pedestal & brushed gunmetal rim framing the exhibit contour
	var pedestal := TankFrame.build_for_design(current_design, "modern_stone")
	hall_root.add_child(pedestal)

	# 2. Silky coastal ice-stone museum floor with live aquatic caustic spill (HallFloorSmooth.gdshader)
	var stone_mat := ShaderMaterial.new()
	stone_mat.shader = FloorSmoothShader
	stone_mat.set_shader_parameter("floor_art", FLOOR_STONE_TEX)
	stone_mat.set_shader_parameter("uv_repeat", Vector2(2.4, 2.4))
	stone_mat.set_shader_parameter("floor_roughness", 0.28 if is_mega else 0.36)
	stone_mat.set_shader_parameter("floor_specular", 0.64 if is_mega else 0.54)
	stone_mat.set_shader_parameter("grout_bevel", 0.07)
	stone_mat.set_shader_parameter("hall_bounds", h_bounds)
	stone_mat.set_shader_parameter("edge_ao", 0.42 if is_mega else 0.28)
	hall_floor_mats.append(stone_mat)
	var floor_mi := MeshInstance3D.new()
	var floor_plane := PlaneMesh.new()
	floor_plane.size = Vector2(hall_w, hall_d)
	floor_mi.mesh = floor_plane
	floor_mi.material_override = stone_mat
	floor_mi.position = Vector3(cx, -0.006, cz)
	hall_root.add_child(floor_mi)

	# 3. Marine-indigo viewing promenade runner in front of the main viewing glass
	var runner_d := clampf(front_pad * 0.56, 2.8, 12.0)
	var runner_w := minf(hall_w - 2.4, bw + 3.2)
	var runner_z := current_box.end.y + 0.95 + runner_d * 0.5
	var runner_mat := ShaderMaterial.new()
	runner_mat.shader = FloorSmoothShader
	runner_mat.set_shader_parameter("floor_art", FLOOR_RUNNER_TEX)
	runner_mat.set_shader_parameter("uv_repeat", Vector2(2.0, 2.0))
	runner_mat.set_shader_parameter("floor_roughness", 0.42 if is_mega else 0.54)
	runner_mat.set_shader_parameter("floor_specular", 0.42 if is_mega else 0.32)
	runner_mat.set_shader_parameter("grout_bevel", 0.02)
	runner_mat.set_shader_parameter("hall_bounds", h_bounds)
	runner_mat.set_shader_parameter("edge_ao", 0.24 if is_mega else 0.14)
	hall_floor_mats.append(runner_mat)
	var runner_mi := MeshInstance3D.new()
	var runner_plane := PlaneMesh.new()
	runner_plane.size = Vector2(runner_w, runner_d)
	runner_mi.mesh = runner_plane
	runner_mi.material_override = runner_mat
	runner_mi.position = Vector3(cx, 0.002, runner_z)
	hall_root.add_child(runner_mi)

	# 4. Cutaway museum gallery back & side walls (darker cinema tone for mega-ocean halls)
	var wall_mat := StandardMaterial3D.new()
	wall_mat.albedo_texture = WALL_TEAL_TEX
	wall_mat.albedo_color = Color("#1c2d3d") if is_mega else Color("#b8cdd8")
	wall_mat.uv1_triplanar = true
	wall_mat.uv1_world_triplanar = true
	wall_mat.uv1_scale = Vector3.ONE * 0.32
	wall_mat.roughness = 0.82
	for wspec in [
		[Vector3(cx, wall_h * 0.5, z0 - 0.16), Vector3(hall_w + 0.64, wall_h, 0.32)],
		[Vector3(x0 - 0.16, wall_h * 0.5, cz), Vector3(0.32, wall_h, hall_d)],
		[Vector3(x1 + 0.16, wall_h * 0.5, cz), Vector3(0.32, wall_h, hall_d)],
	]:
		var wm := MeshInstance3D.new()
		var wb := BoxMesh.new()
		wb.size = wspec[1]
		wm.mesh = wb
		wm.material_override = wall_mat
		wm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		wm.position = wspec[0]
		hall_root.add_child(wm)

	# 4B. Mega-Ocean Dark Theater Ceiling & Monumental Panoramic Acrylic Window Framing (auto-hidden in AERIAL_ORBIT!)
	if is_mega:
		theater_canopy = Node3D.new()
		theater_canopy.name = "MegaTheaterCanopy"
		theater_canopy.visible = _is_first_person_view()
		hall_root.add_child(theater_canopy)

		var dark_arch_mat := StandardMaterial3D.new()
		dark_arch_mat.albedo_color = Color("#0c141d")
		dark_arch_mat.roughness = 0.86
		dark_arch_mat.metallic = 0.18

		var canopy_y := clampf(bh * 0.82, 6.8, 17.6)
		var win_half_w := clampf(bw * 0.25, 11.0, 17.0)
		var front_face_z := current_box.end.y + 0.18

		# Dark gallery ceiling overhanging ONLY the visitor viewing hall (never blocks overhead sunlight into tank!)
		var ceil_d := front_pad + 1.2
		var ceil_mi := MeshInstance3D.new()
		var ceil_box := BoxMesh.new()
		ceil_box.size = Vector3(hall_w + 0.8, 0.65, ceil_d)
		ceil_mi.mesh = ceil_box
		ceil_mi.material_override = dark_arch_mat
		ceil_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		ceil_mi.position = Vector3(cx, canopy_y + 0.32, current_box.end.y + ceil_d * 0.5 - 0.1)
		theater_canopy.add_child(ceil_mi)

		# Massive upper architectural fascia header framing the top of the panoramic acrylic window
		var head_h := maxf(1.2, (bh - canopy_y) + 1.4)
		var head_mi := MeshInstance3D.new()
		var head_box := BoxMesh.new()
		head_box.size = Vector3(hall_w + 0.8, head_h, 1.35)
		head_mi.mesh = head_box
		head_mi.material_override = dark_arch_mat
		head_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		head_mi.position = Vector3(cx, canopy_y + head_h * 0.5 - 0.15, front_face_z + 0.55)
		theater_canopy.add_child(head_mi)

		# Massive left & right flanking concrete piers carving the giant recessed panoramic ocean screen
		for p_sign: float in [-1.0, 1.0]:
			var inner_x: float = p_sign * win_half_w
			var outer_x: float = x1 if p_sign > 0.0 else x0
			var wing_w: float = maxf(1.6, absf(outer_x - inner_x))
			var wing_cx: float = (inner_x + outer_x) * 0.5
			var wing_mi := MeshInstance3D.new()
			var wing_box := BoxMesh.new()
			wing_box.size = Vector3(wing_w, canopy_y + 0.6, 1.45)
			wing_mi.mesh = wing_box
			wing_mi.material_override = dark_arch_mat
			wing_mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			wing_mi.position = Vector3(wing_cx, canopy_y * 0.5, front_face_z + 0.55)
			theater_canopy.add_child(wing_mi)

	# Warm museum pilaster sconces along back wall
	var sconce_n := clampi(int(hall_w / 7.0), 3, 6)
	for si in sconce_n:
		var sx := lerpf(x0 + 2.8, x1 - 2.8, float(si) / float(maxi(1, sconce_n - 1)))
		var sc := DetailKit.build_wall_pilaster_sconce(Vector3(sx, 0.0, z0 + 0.04), 0.0, minf(wall_h - 0.4, 4.6))
		hall_root.add_child(sc)

	# 5. Real Blender-sculpted museum gallery furniture & 1:1 human visitor silhouettes right in viewing sightline!
	var silhouette_mat := StandardMaterial3D.new()
	silhouette_mat.albedo_color = Color("#0c1622")
	silhouette_mat.roughness = 0.72
	silhouette_mat.rim_enabled = true
	silhouette_mat.rim = 0.52
	silhouette_mat.rim_tint = 0.85

	if is_mega:
		for rx in [-5.2, 5.2]:
			var rail := DetailKit.build_leaning_info_rail(4.2, "深海巨鲸全景幕", "1:1 真实成体尺度")
			rail.position = Vector3(rx, 0.0, current_box.end.y + 1.35)
			hall_root.add_child(rail)
		for bx in [-6.8, 6.8]:
			var bench := DetailKit.build_padded_viewing_bench(2.8)
			bench.position = Vector3(bx, 0.0, current_box.end.y + 6.4)
			hall_root.add_child(bench)
		for tx in [-7.6, 7.6]:
			var tier := DetailKit.build_viewing_tier_steps(5.2)
			tier.position = Vector3(tx, 0.0, current_box.end.y + 10.6)
			hall_root.add_child(tier)
		# 6 human-scale dark silhouettes (adults 1.66~1.78m + 1.15m child!) gazing up at the giant acrylic window
		var visitors := [
			{"x": -8.2, "z": 1.85, "h": 1.76, "point": false},
			{"x": -4.6, "z": 1.65, "h": 1.73, "point": true},
			{"x": -3.95, "z": 1.58, "h": 1.16, "point": false},
			{"x": 2.8, "z": 1.72, "h": 1.68, "point": false},
			{"x": 3.55, "z": 1.80, "h": 1.78, "point": false},
			{"x": 8.6, "z": 2.10, "h": 1.70, "point": true},
		]
		for v in visitors:
			var person := _build_visitor_silhouette(float(v.h), silhouette_mat, 0.30, bool(v.point))
			person.position = Vector3(float(v.x), 0.0, current_box.end.y + float(v.z))
			hall_root.add_child(person)
	else:
		var rail_w := clampf(bw * 0.36, 2.8, 5.2)
		var rail := DetailKit.build_leaning_info_rail(rail_w, "主海洋展缸", "84 物种行为与水体实景")
		rail.position = Vector3(0.0, 0.0, current_box.end.y + 1.35)
		hall_root.add_child(rail)

		var bench_z := current_box.end.y + clampf(front_pad * 0.46, 3.2, 10.5)
		var bench_xs := [-maxf(2.0, bw * 0.24), maxf(2.0, bw * 0.24)]
		for bx in bench_xs:
			var bench := DetailKit.build_padded_viewing_bench(2.6)
			bench.position = Vector3(bx, 0.0, bench_z)
			hall_root.add_child(bench)

		if tank_size_idx >= 1:
			var px := minf(bw * 0.32, 3.8)
			var p1 := _build_visitor_silhouette(1.72, silhouette_mat, 0.12, false)
			p1.position = Vector3(-px, 0.0, current_box.end.y + 1.55)
			hall_root.add_child(p1)

	for px_sign in [-1.0, 1.0]:
		var planter := DetailKit.build_indoor_planter(0.68, 5 if px_sign < 0.0 else 11)
		planter.position = Vector3(px_sign * (bw * 0.5 + 1.45), 0.0, current_box.end.y + 1.45)
		hall_root.add_child(planter)

var _spawn_school_slot := 0
var _spawn_giant_slot := 0

func _load_preset(preset_idx: int) -> void:
	var preset: Dictionary = PRESETS[preset_idx]
	var desired_water_id: String = str(preset.get("water_preset", "clear_stream"))
	var w_idx := WaterProfile.preset_index_by_id(desired_water_id)
	if w_idx >= 0:
		water_preset_idx = w_idx
		if water_preset_btn != null and water_preset_idx < water_preset_btn.item_count:
			water_preset_btn.select(water_preset_idx)
	var desired_size: int = int(preset.get("tank_size", tank_size_idx))
	if desired_size != tank_size_idx:
		tank_size_idx = desired_size
		if size_btn != null and tank_size_idx < size_btn.item_count:
			size_btn.select(tank_size_idx)
		_rebuild_tank()
		_reset_default_props()
		_apply_view_mode(view_mode)
	else:
		_apply_water_optics()
		_apply_view_mode(view_mode)

	for s in swimmers:
		if is_instance_valid(s.root):
			s.root.queue_free()
	swimmers.clear()
	solver.ClearFish()
	for mc in mega_school_root.get_children():
		mc.queue_free()
	mega_school_mats.clear()
	if mega_solver != null:
		mega_solver.ClearSchools()
	inspected_idx = 0
	_spawn_school_slot = 0
	_spawn_giant_slot = 0

	for spec in preset.fish:
		_add_fish_species(str(spec.id), int(spec.count), str(spec.school))
	if preset.has("mega_schools"):
		for mspec in preset.mega_schools:
			_add_mega_school(mspec)
		_sync_mega_school_water()
	# Silently settle initial spawn spacing, rock projections & context steering caches before Frame 1!
	if not swimmers.is_empty():
		for _w in 20:
			solver.Step(1.0 / 60.0)
		var init_positions: PackedVector3Array = solver.GetPositions()
		var init_vels: PackedVector3Array = solver.GetVelocities()
		var init_fwds: PackedVector3Array = solver.GetForwards()
		for entry in swimmers:
			var idx: int = entry.patrol_index
			if idx >= 0 and idx < init_positions.size():
				var v0: Vector3 = init_vels[idx] if init_vels[idx].length_squared() > 0.0001 else init_fwds[idx]
				var ad = MotionAdapter.new()
				if bool(ad.configure(entry.controller, v0).get("ok", false)):
					entry.adapter = ad
					entry.root.transform = Transform3D(ad.orientation(), ad.carrier_position(init_positions[idx]))
	_warmup_frames = 8
	_refresh_focus_dropdown()

func _refresh_focus_dropdown() -> void:
	if focus_fish_btn == null:
		return
	focus_fish_btn.clear()
	for i in swimmers.size():
		focus_fish_btn.add_item("#%d %s" % [i, swimmers[i].display_name])
	if not swimmers.is_empty():
		inspected_idx = clampi(inspected_idx, 0, swimmers.size() - 1)
		focus_fish_btn.select(inspected_idx)

func _measure_ventral_m(rig: Dictionary, length_m: float) -> float:
	var min_y := INF
	var inv_c: Transform3D = rig.carrier.global_transform.affine_inverse()
	for m: MeshInstance3D in rig.model.find_children("*", "MeshInstance3D", true, false):
		var a: AABB = (inv_c * m.global_transform) * m.get_aabb()
		min_y = minf(min_y, a.position.y)
	if not is_finite(min_y) or min_y >= 0.0:
		return maxf(0.025, length_m * 0.11)
	return clampf(-min_y * 0.94, 0.02, length_m * 0.35)

func _add_fish_species(species: String, count: int, group_id: String) -> void:
	if not profiles.has(species):
		return
	var prof: Dictionary = profiles[species]
	var lm: Dictionary = prof.get("locomotion_meta", {})
	var real_m := float(prof.get("real_length_cm", 25.0)) / 100.0
	var tank_len_cap := maxf(3.2, minf(current_box.size.x, current_box.size.y) * 0.42)
	var length_m := clampf(real_m, 0.04, tank_len_cap)
	var sp_bl := float(lm.get("speed_bl_s", {}).get("cruise", 0.85))
	var cruise_speed := clampf(sp_bl * length_m, 0.10, 2.2)

	var mx := clampf(maxf(1.2, length_m * 0.95 + 0.5), 0.4, current_box.size.x * 0.36)
	var mz := clampf(maxf(0.9, length_m * 0.95 + 0.5), 0.4, current_box.size.y * 0.36)
	var my_lo := minf(current_sand_y + maxf(0.35, length_m * 0.25), lerpf(current_sand_y, current_waterline, 0.45))
	var my_hi := maxf(my_lo + 0.15, current_waterline - maxf(0.35, length_m * 0.28))

	# Spawn cohesive schools in tight aligned 3D clusters (so schools look like real ocean baitballs from Frame 1!)
	var is_school := not group_id.is_empty() and count >= 2
	var school_center := Vector3.ZERO
	var school_yaw := 0.0
	var school_rxz := clampf(length_m * 2.2 + sqrt(float(count)) * length_m * 0.85, 0.55, 3.6)
	var school_ry := clampf(school_rxz * 0.46, 0.28, 1.85)
	if is_school:
		var slot := _spawn_school_slot
		_spawn_school_slot += 1
		if tank_size_idx >= 5:
			# Foreground-to-midground sunlit viewing corridor right in front of the 34m panoramic glass!
			var offsets := [
				Vector3(-9.5, 6.2, current_box.end.y - 9.5),
				Vector3(8.5, 9.2, current_box.end.y - 12.0),
				Vector3(0.5, 4.8, current_box.end.y - 15.5),
				Vector3(-14.5, 11.5, current_box.end.y - 17.5),
			]
			school_center = offsets[slot % offsets.size()]
			school_yaw = 0.08 if (slot % 2 == 0) else (PI - 0.10)
		else:
			school_center = Vector3(
				randf_range(current_box.position.x + mx + school_rxz, current_box.end.x - mx - school_rxz) if current_box.size.x > (mx + school_rxz) * 2.1 else current_box.get_center().x,
				randf_range(lerpf(my_lo, my_hi, 0.25), lerpf(my_lo, my_hi, 0.78)),
				randf_range(current_box.position.y + mz + school_rxz, current_box.end.y - mz - school_rxz) if current_box.size.y > (mz + school_rxz) * 2.1 else current_box.get_center().y
			)
			school_yaw = randf_range(0.0, TAU)

	for k in count:
		var idx := swimmers.size()
		var phase := fmod(idx * 2.17, TAU)
		var init_yaw := phase
		var init_pos := Vector3.ZERO
		if is_school:
			# Golden-angle 3D ellipsoid distribution so members start smoothly packed with natural personal space
			var frac := (float(k) + 0.5) / float(maxi(1, count))
			var rad := pow(frac, 0.42)
			var theta := float(k) * 2.39996323
			var elev_u := clampf(sin(float(k) * 1.618034) * 0.85, -1.0, 1.0)
			var local_off := Vector3(
				cos(theta) * rad * school_rxz,
				elev_u * rad * school_ry,
				sin(theta) * rad * school_rxz * 0.78
			)
			init_pos = Vector3(
				clampf(school_center.x + local_off.x, current_box.position.x + mx, current_box.end.x - mx),
				clampf(school_center.y + local_off.y, my_lo, my_hi),
				clampf(school_center.z + local_off.z, current_box.position.y + mz, current_box.end.y - mz)
			)
			init_yaw = school_yaw + randf_range(-0.16, 0.16)
		elif tank_size_idx >= 5 and length_m >= 6.0:
			# Stagger colossal giants cleanly across the front-mid panoramic window on Frame 1
			var gslot := _spawn_giant_slot
			_spawn_giant_slot += 1
			var g_lanes := [
				[Vector3(-18.0, 11.2, current_box.end.y - 16.5), 0.06],
				[Vector3(20.0, 8.2, current_box.end.y - 21.0), PI - 0.08],
				[Vector3(-6.0, 14.2, current_box.end.y - 26.5), 0.12],
				[Vector3(14.0, 6.4, current_box.end.y - 31.5), PI + 0.06],
				[Vector3(-24.0, 9.8, current_box.end.y - 36.0), -0.05],
			]
			var lane: Array = g_lanes[gslot % g_lanes.size()]
			var base_p: Vector3 = lane[0]
			init_pos = Vector3(
				clampf(base_p.x, current_box.position.x + mx, current_box.end.x - mx),
				clampf(base_p.y, my_lo, my_hi),
				clampf(base_p.z, current_box.position.y + mz, current_box.end.y - mz)
			)
			init_yaw = float(lane[1])
		else:
			init_pos = Vector3(
				randf_range(current_box.position.x + mx, current_box.end.x - mx),
				randf_range(my_lo, my_hi),
				randf_range(current_box.position.y + mz, current_box.end.y - mz)
			)

		var rig: Dictionary = factory.create_display(fish_root, species, length_m, prof, Vector3.ZERO, phase)
		if rig.is_empty():
			continue
		var ventral_m := _measure_ventral_m(rig, length_m)
		var adapter := MotionAdapter.new()
		var adapter_ok := bool(adapter.configure(rig.controller, Vector3(cos(init_yaw), 0.0, -sin(init_yaw))).get("ok", false))
		var axial: Vector3 = adapter.measure_axial_extents(length_m) if adapter_ok else Vector3(length_m * 0.10, length_m * 0.88, clampf(0.025 + length_m * 0.125, 0.032, 3.40))
		var solver_idx: int = solver.AddFish({
			"species": species,
			"length_m": length_m,
			"ventral_m": ventral_m,
			"nose_m": axial.x,
			"tail_m": axial.y,
			"half_width_m": axial.z,
			"pos": init_pos,
			"yaw": init_yaw,
			"group_id": group_id,
			"locomotion_meta": lm,
			"seed": 9001 + idx * 53,
		})
		var optics: Array[Dictionary] = FishOptics.wrap_model(rig.model, species, current_waterline, current_sand_y, bool(current_water_cfg.get("fish_translucency", true)))
		var half_xz := Vector2(maxf(0.5, current_box.size.x * 0.5), maxf(0.5, current_box.size.y * 0.5))
		FishOptics.sync_tank_water(optics, current_water_cfg, current_waterline, current_sand_y, water_clock, tank_root.global_position, half_xz, Color("d8d0b8"), 1.0)
		swimmers.append({
			"species": species,
			"display_name": str(lm.get("display_name", species)),
			"root": rig.carrier,
			"controller": rig.controller,
			"adapter": adapter if adapter_ok else null,
			"optics": optics,
			"sign": rig.profile.head_sign,
			"length": length_m,
			"half_width_m": axial.z,
			"ventral_m": ventral_m,
			"cruise_speed": cruise_speed,
			"patrol_index": solver_idx,
		})
	_refresh_focus_dropdown()

func _add_mega_school(spec: Dictionary) -> void:
	var species := str(spec.get("id", "sardine"))
	if not profiles.has(species) or mega_solver == null:
		return
	var prof: Dictionary = profiles[species]
	var file: String = factory.model_path(species)
	var rel = factory._release(file, species)
	var model: Node3D = factory._open(file, species, rel)
	if model == null:
		return
	factory._prepare_model(model, species, rel)
	var meshes := model.find_children("*", "MeshInstance3D", true, false)
	if meshes.is_empty():
		model.free()
		return
	var src_mi := meshes[0] as MeshInstance3D
	if src_mi == null or src_mi.mesh == null:
		model.free()
		return

	var mesh_copy: Mesh = src_mi.mesh.duplicate()
	var raw_len := maxf(0.05, mesh_copy.get_aabb().size.x)
	var mesh_scale := clampf(1.0 / raw_len, 0.05, 20.0)
	var orig_mat := src_mi.get_active_material(0) as BaseMaterial3D
	var sm := ShaderMaterial.new()
	sm.shader = MegaSchoolShader
	var head_sign := float(prof.get("head_sign", 1.0))
	sm.set_shader_parameter("head_sign", head_sign)
	if orig_mat != null:
		sm.set_shader_parameter("has_albedo_tex", orig_mat.albedo_texture != null)
		if orig_mat.albedo_texture != null:
			sm.set_shader_parameter("albedo_tex", orig_mat.albedo_texture)
		sm.set_shader_parameter("albedo_tint", orig_mat.albedo_color)
		var has_n := orig_mat.normal_enabled and orig_mat.normal_texture != null
		sm.set_shader_parameter("has_normal_tex", has_n)
		if has_n:
			sm.set_shader_parameter("normal_tex", orig_mat.normal_texture)
		var orm_tex: Texture2D = orig_mat.roughness_texture if orig_mat.roughness_texture != null else orig_mat.metallic_texture
		sm.set_shader_parameter("has_orm_tex", orm_tex != null)
		if orm_tex != null:
			sm.set_shader_parameter("orm_tex", orm_tex)
		if orig_mat.transparency == BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR:
			sm.set_shader_parameter("alpha_scissor", orig_mat.alpha_scissor_threshold)
	model.free()
	mega_school_mats.append(sm)

	var mm := MultiMesh.new()
	mm.mesh = mesh_copy
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	mmi.material_override = sm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	mmi.custom_aabb = AABB(
		Vector3(current_box.position.x - 4.0, 0.0, current_box.position.y - 4.0),
		Vector3(current_box.size.x + 8.0, current_waterline + 4.0, current_box.size.y + 8.0)
	)
	mega_school_root.add_child(mmi)

	var length_m := clampf(float(prof.get("real_length_cm", 22.0)) / 100.0, 0.08, 1.2)
	var off: Vector3 = spec.get("offset", Vector3(0.0, 7.0, -12.0))
	var center := Vector3(off.x, clampf(off.y, current_sand_y + 2.0, current_waterline - 2.0), current_box.end.y + off.z)
	var lm: Dictionary = prof.get("locomotion_meta", {})
	var sp_bl := float(lm.get("speed_bl_s", {}).get("cruise", 2.2))
	var cruise := clampf(sp_bl * length_m * 0.90, 0.48, 1.15)
	mega_solver.AddSchool({
		"species": species,
		"count": int(spec.get("count", 400)),
		"length_m": length_m,
		"mesh_scale": mesh_scale,
		"head_sign": head_sign,
		"cruise_speed": cruise,
		"style": str(spec.get("style", "baitball")),
		"center": center,
		"orbit_rx": float(spec.get("orbit_rx", 22.0)),
		"orbit_rz": float(spec.get("orbit_rz", 8.0)),
		"orbit_y_min": float(spec.get("y_min", 3.5)),
		"orbit_y_max": float(spec.get("y_max", 14.0)),
		"orbit_phase": float(spec.get("phase", 0.0)),
		"swirl_sign": float(spec.get("swirl", 1.0)),
		"multi_mesh": mm,
	})

func _is_first_person_view() -> bool:
	return view_mode != ViewMode.AERIAL_ORBIT

func _set_hud_visible(show_hud: bool) -> void:
	hud_visible = show_hud
	if hud_panel != null:
		hud_panel.visible = hud_visible
	if mini_bar_btn != null:
		mini_bar_btn.visible = not hud_visible
		mini_bar_btn.text = "显示控制面板 [H] · 切视角 [V] · %s" % VIEW_MODE_NAMES[int(view_mode)]

func _aim_fp_at(target_pos: Vector3) -> void:
	var d := target_pos - fp_pos
	if d.length_squared() < 1e-6:
		return
	d = d.normalized()
	fp_yaw = atan2(-d.x, -d.z)
	fp_pitch = clampf(asin(clampf(d.y, -0.98, 0.98)), -1.15, 1.28)

func _apply_view_mode(mode: ViewMode) -> void:
	view_mode = mode
	if view_mode_btn != null and int(mode) < view_mode_btn.item_count:
		view_mode_btn.select(int(mode))
	if mini_bar_btn != null:
		mini_bar_btn.text = "显示控制面板 [H] · 切视角 [V] · %s" % VIEW_MODE_NAMES[int(view_mode)]

	var bw := maxf(2.0, current_box.size.x)
	var bd := maxf(2.0, current_box.size.y)
	var bh := maxf(1.5, float(current_design.get("height", 4.0)))
	var front_z := current_box.end.y
	var center_z := current_box.get_center().y

	match view_mode:
		ViewMode.VISITOR_GALLERY:
			var visitor_dist := 13.5 if tank_size_idx >= 5 else (10.5 if tank_size_idx == 4 else clampf(maxf(bh * 1.15, bw * 0.34), 3.4, 24.0))
			var eye_y := 1.75 if tank_size_idx >= 4 else clampf(1.65, 1.45, bh * 0.62)
			fp_pos = Vector3(0.0, eye_y, front_z + visitor_dist)
			var look_y := 8.8 if tank_size_idx >= 5 else clampf(bh * 0.48, 0.9, bh * 0.58)
			var look_z := front_z - bd * 0.32 if tank_size_idx >= 4 else center_z
			_aim_fp_at(Vector3(0.0, look_y, look_z))
			cam.fov = 62.0 if tank_size_idx >= 5 else 58.0
		ViewMode.GLASS_CLOSEUP:
			var close_dist := 4.8 if tank_size_idx >= 5 else clampf(bh * 0.28, 1.8, 6.2)
			fp_pos = Vector3(0.0, 1.65, front_z + close_dist)
			var look_y := 12.2 if tank_size_idx >= 5 else clampf(bh * 0.56, 1.2, bh * 0.72)
			_aim_fp_at(Vector3(0.0, look_y, front_z - bd * 0.28))
			cam.fov = 68.0 if tank_size_idx >= 5 else 64.0
		ViewMode.UNDERWATER_DIVE:
			fp_pos = Vector3(bw * 0.24, clampf(bh * 0.36, 0.65, current_waterline - 0.8), front_z - bd * 0.24)
			_aim_fp_at(Vector3(-bw * 0.14, clampf(bh * 0.46, 0.8, current_waterline - 0.6), current_box.position.y + bd * 0.35))
			cam.fov = 60.0
		ViewMode.AERIAL_ORBIT:
			cam_dist = float(TANK_SIZES[tank_size_idx].cam)
			cam_target = Vector3(0.0, bh * 0.45, 0.0)
			cam_yaw = 0.24
			cam_pitch = -0.26
			cam.fov = 48.0
	if is_instance_valid(theater_canopy):
		theater_canopy.visible = _is_first_person_view()
	_update_camera()

func _update_camera() -> void:
	if _is_first_person_view():
		cam.position = fp_pos
		cam.rotation = Vector3(fp_pitch, fp_yaw, 0.0)
		return
	var offset := Vector3(
		cos(cam_pitch) * sin(cam_yaw),
		-sin(cam_pitch),
		cos(cam_pitch) * cos(cam_yaw)
	) * cam_dist
	cam.position = cam_target + offset
	cam.look_at(cam_target, Vector3.UP)

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_SPACE:
				paused = not paused
				pause_btn.text = "继续" if paused else "暂停"
			KEY_V:
				_apply_view_mode(((int(view_mode) + 1) % VIEW_MODE_NAMES.size()) as ViewMode)
			KEY_H:
				_set_hud_visible(not hud_visible)
			KEY_G:
				show_debug = not show_debug
				debug_check.button_pressed = show_debug
				debug_mesh_inst.visible = show_debug
			KEY_TAB:
				if not swimmers.is_empty():
					inspected_idx = (inspected_idx + 1) % swimmers.size()
					if focus_fish_btn != null and inspected_idx < focus_fish_btn.item_count:
						focus_fish_btn.select(inspected_idx)
					if _is_first_person_view():
						_aim_fp_at(swimmers[inspected_idx].root.position)
						_update_camera()
					elif follow_inspected:
						cam_dist = clampf(float(swimmers[inspected_idx].length) * 4.5, 0.9, 45.0)
			KEY_1:
				preset_btn.select(0); _load_preset(0)
			KEY_2:
				preset_btn.select(1); _load_preset(1)
			KEY_3:
				preset_btn.select(2); _load_preset(2)
			KEY_4:
				preset_btn.select(3); _load_preset(3)
			KEY_5:
				if preset_btn.item_count > 4:
					preset_btn.select(4); _load_preset(4)
			KEY_6:
				if preset_btn.item_count > 5:
					preset_btn.select(5); _load_preset(5)
			KEY_7:
				if preset_btn.item_count > 6:
					preset_btn.select(6); _load_preset(6)
			KEY_8:
				if preset_btn.item_count > 7:
					preset_btn.select(7); _load_preset(7)
			KEY_9:
				if preset_btn.item_count > 8:
					preset_btn.select(8); _load_preset(8)

	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_WHEEL_UP:
			if _is_first_person_view():
				var bh := maxf(1.5, float(current_design.get("height", 4.0)))
				var step := clampf(bh * 0.09, 0.35, 2.0)
				var fwd := -cam.global_basis.z
				if view_mode != ViewMode.UNDERWATER_DIVE:
					fwd.y = 0.0
					if fwd.length_squared() > 1e-5:
						fwd = fwd.normalized()
				fp_pos += fwd * step
				if view_mode != ViewMode.UNDERWATER_DIVE:
					fp_pos.z = maxf(fp_pos.z, current_box.end.y + 0.55)
				_update_camera()
			else:
				cam_dist = clampf(cam_dist * 0.9, 0.7, 160.0)
				_update_camera()
		elif event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			if _is_first_person_view():
				var bh := maxf(1.5, float(current_design.get("height", 4.0)))
				var step := clampf(bh * 0.09, 0.35, 2.0)
				var fwd := -cam.global_basis.z
				if view_mode != ViewMode.UNDERWATER_DIVE:
					fwd.y = 0.0
					if fwd.length_squared() > 1e-5:
						fwd = fwd.normalized()
				fp_pos -= fwd * step
				if view_mode != ViewMode.UNDERWATER_DIVE:
					fp_pos.z = maxf(fp_pos.z, current_box.end.y + 0.55)
				_update_camera()
			else:
				cam_dist = clampf(cam_dist * 1.11, 0.7, 160.0)
				_update_camera()
		elif event.button_index == MOUSE_BUTTON_RIGHT:
			orbiting = event.pressed
		elif event.button_index == MOUSE_BUTTON_LEFT:
			if event.pressed:
				var eff_mode := InteractMode.DRAG_PROP if event.shift_pressed else interact_mode
				if eff_mode == InteractMode.ORBIT:
					orbiting = true
				elif eff_mode == InteractMode.DRAG_PROP:
					_try_begin_prop_drag(event.position)
				elif eff_mode == InteractMode.FEED:
					_trigger_water_click(event.position, true)
				elif eff_mode == InteractMode.SCARE:
					_trigger_water_click(event.position, false)
			else:
				orbiting = false
				dragging_prop_idx = -1

	if event is InputEventMouseMotion:
		if orbiting:
			if _is_first_person_view():
				fp_yaw -= event.relative.x * 0.0045
				fp_pitch = clampf(fp_pitch - event.relative.y * 0.0040, -1.15, 1.28)
			else:
				cam_yaw -= event.relative.x * 0.0065
				cam_pitch = clampf(cam_pitch - event.relative.y * 0.0055, -1.35, 0.35)
			_update_camera()
		elif dragging_prop_idx >= 0 and dragging_prop_idx < props.size():
			var hit := _ray_plane(event.position, drag_plane)
			if hit.is_finite():
				var p: Dictionary = props[dragging_prop_idx]
				var clamped_x := clampf(hit.x, current_box.position.x + 0.6, current_box.end.x - 0.6)
				var clamped_z := clampf(hit.z, current_box.position.y + 0.6, current_box.end.y - 0.6)
				p.root.position = Vector3(clamped_x, solver.FloorY(clamped_x, clamped_z), clamped_z)
				_sync_props_to_solver()

func _ray_plane(screen_pos: Vector2, plane: Plane) -> Vector3:
	var origin := cam.project_ray_origin(screen_pos)
	var dir := cam.project_ray_normal(screen_pos)
	var res = plane.intersects_ray(origin, dir)
	return res if res != null else Vector3(INF, INF, INF)

func _try_begin_prop_drag(screen_pos: Vector2) -> void:
	var origin := cam.project_ray_origin(screen_pos)
	var dir := cam.project_ray_normal(screen_pos)
	var best_idx := -1
	var best_dist := INF
	for i in props.size():
		var p: Dictionary = props[i]
		var world_aabb: AABB = p.root.transform * p.bounds
		var hit = world_aabb.intersects_ray(origin, dir)
		if hit != null:
			var d := origin.distance_to(hit)
			if d < best_dist:
				best_dist = d
				best_idx = i
	if best_idx >= 0:
		dragging_prop_idx = best_idx
		drag_plane = Plane(Vector3.UP, current_sand_y)

func _trigger_water_click(screen_pos: Vector2, is_feed: bool) -> void:
	var mid_plane := Plane(Vector3.UP, lerpf(current_sand_y, current_waterline, 0.55))
	var hit := _ray_plane(screen_pos, mid_plane)
	if not hit.is_finite():
		return
	hit.x = clampf(hit.x, current_box.position.x + 0.5, current_box.end.x - 0.5)
	hit.z = clampf(hit.z, current_box.position.y + 0.5, current_box.end.y - 0.5)
	marker_inst.position = hit
	(marker_inst.material_override as StandardMaterial3D).albedo_color = Color(0.25, 1.0, 0.45, 0.9) if is_feed else Color(1.0, 0.25, 0.2, 0.9)
	marker_inst.visible = true
	marker_timer = 1.6
	if is_feed:
		solver.AddFoodAttract(hit, 7.5, 4.5)
		if mega_solver != null:
			mega_solver.AddFoodAttract(hit, 28.0, 6.0)
	else:
		solver.AddScareImpulse(hit, 6.0, 3.5, 1.8)
		if mega_solver != null:
			mega_solver.AddScareImpulse(hit, 24.0, 4.5, 2.2)

var _warmup_frames := 0

func _process(delta: float) -> void:
	var dt_cap := 0.020 if _warmup_frames > 0 else 0.05
	if _warmup_frames > 0:
		_warmup_frames -= 1
	var step_dt := minf(delta, dt_cap)
	# Keyboard camera walk / pan (WASD + Q/E elevation)
	var pan := Vector3.ZERO
	if Input.is_key_pressed(KEY_W): pan -= cam.global_basis.z
	if Input.is_key_pressed(KEY_S): pan += cam.global_basis.z
	if Input.is_key_pressed(KEY_A): pan -= cam.global_basis.x
	if Input.is_key_pressed(KEY_D): pan += cam.global_basis.x
	var bh_now := maxf(1.5, float(current_design.get("height", 4.0)))
	if _is_first_person_view():
		if view_mode != ViewMode.UNDERWATER_DIVE:
			pan.y = 0.0
		var elev := 0.0
		if Input.is_key_pressed(KEY_E): elev += 1.0
		if Input.is_key_pressed(KEY_Q): elev -= 1.0
		var move_spd := clampf(bh_now * 0.55, 2.8, 12.0)
		var moved := false
		if pan.length_squared() > 0.001:
			fp_pos += pan.normalized() * (step_dt * move_spd)
			moved = true
		if absf(elev) > 0.01:
			fp_pos.y += elev * step_dt * clampf(bh_now * 0.32, 1.6, 5.5)
			moved = true
		if moved:
			if view_mode != ViewMode.UNDERWATER_DIVE:
				fp_pos.y = clampf(fp_pos.y, 0.85, bh_now * 0.95)
				fp_pos.z = maxf(fp_pos.z, current_box.end.y + 0.55)
			else:
				fp_pos.y = clampf(fp_pos.y, current_sand_y + 0.35, current_waterline - 0.35)
			_update_camera()
	else:
		pan.y = 0.0
		if pan.length_squared() > 0.001:
			cam_target += pan.normalized() * (step_dt * clampf(cam_dist * 0.45, 4.5, 28.0))
			_update_camera()

	if marker_timer > 0.0:
		marker_timer -= delta
		if marker_timer <= 0.0:
			marker_inst.visible = false

	if not paused and not swimmers.is_empty():
		solver.Step(step_dt)

	if not paused:
		water_clock += step_dt * clampf(float(current_water_cfg.get("current_speed", 1.0)), 0.2, 2.5)
	if water_surface_mat != null:
		water_surface_mat.set_shader_parameter("wave_clock", water_clock)
	if glass_wall_mat != null:
		glass_wall_mat.set_shader_parameter("wave_clock", water_clock)
	if is_instance_valid(water_renderer):
		water_renderer.frozen = paused
		water_renderer.sync([{
			"data": {
				"kind": "shell",
				"id": "sandbox_tank",
				"design": current_design,
				"interior": {"water": current_water_cfg, "passage": {}},
			},
			"node": tank_root,
		}], step_dt)

	if swimmers.is_empty():
		if is_instance_valid(water_particles) and not paused:
			water_particles.advance(step_dt)
		if mega_solver != null and mega_solver.GetTotalFishCount() > 0:
			mega_solver.SetHeroObstacles(PackedVector3Array(), PackedVector3Array(), PackedFloat32Array(), PackedFloat32Array())
			if not paused:
				mega_solver.Step(step_dt)
			for sm in mega_school_mats:
				if sm != null:
					sm.set_shader_parameter("clock", water_clock)
			stats_label.text = "英雄鱼: 0 + 超级鱼群: %d 尾 | C# %.2f ms | FPS: %d" % [
				mega_solver.GetTotalFishCount(), mega_solver.GetLastStepMicroseconds() / 1000.0, Engine.get_frames_per_second()
			]
		return

	var positions: PackedVector3Array = solver.GetPositions()
	var velocities: PackedVector3Array = solver.GetVelocities()
	var forwards: PackedVector3Array = solver.GetForwards()
	var bank_rolls: PackedFloat32Array = solver.GetBankRolls()
	var gait_drives: PackedFloat32Array = solver.GetGaitDrives()
	var cruise_speeds: PackedFloat32Array = solver.GetCruiseSpeeds()
	var rest_factors: PackedFloat32Array = solver.GetRestFactors()
	var states: PackedInt32Array = solver.GetStates()

	if is_instance_valid(water_particles) and not paused:
		water_particles.emit_fish_wake_bubbles(swimmers, positions, velocities, forwards, bank_rolls, gait_drives, current_waterline, step_dt)
		water_particles.advance(step_dt)

	if mega_solver != null and mega_solver.GetTotalFishCount() > 0:
		var hero_lens := PackedFloat32Array()
		var hero_hws := PackedFloat32Array()
		hero_lens.resize(positions.size())
		hero_hws.resize(positions.size())
		for entry in swimmers:
			var hi: int = entry.patrol_index
			if hi >= 0 and hi < positions.size():
				hero_lens[hi] = float(entry.length)
				hero_hws[hi] = float(entry.get("half_width_m", float(entry.length) * 0.14))
		mega_solver.SetHeroObstacles(positions, forwards, hero_lens, hero_hws)
		if not paused:
			mega_solver.Step(step_dt)
		for sm in mega_school_mats:
			if sm != null:
				sm.set_shader_parameter("clock", water_clock)

	var state_counts := [0, 0, 0, 0, 0, 0]
	for entry in swimmers:
		if entry.has("optics"):
			FishOptics.set_clock(entry.optics, water_clock)
		var idx: int = entry.patrol_index
		if idx < 0 or idx >= positions.size():
			continue
		var pos := positions[idx]
		var vel := velocities[idx]
		var fwd := forwards[idx]
		var bank := bank_rolls[idx]
		var drive := gait_drives[idx]
		var true_cruise := cruise_speeds[idx] if idx < cruise_speeds.size() else float(entry.cruise_speed)
		var rest_f := rest_factors[idx] if idx < rest_factors.size() else 0.0
		var st := states[idx]
		if st >= 0 and st < state_counts.size():
			state_counts[st] += 1

		var adapter = entry.adapter
		if adapter != null:
			if not paused and step_dt > 0.0:
				var obs_vel := vel if vel.length_squared() > 0.0001 else fwd * 0.002
				adapter.observe(obs_vel, step_dt, bank, drive, true_cruise, rest_f)
				adapter.step(step_dt, 0.85)
			entry.root.transform = Transform3D(adapter.orientation(), adapter.carrier_position(pos))
		else:
			if not paused:
				entry.controller.step(step_dt)
			var right := fwd * float(entry.sign)
			var back := right.cross(Vector3.UP).normalized()
			var up := back.cross(right).normalized()
			entry.root.transform = Transform3D(Basis(right, up, back), pos)

	inspected_idx = clampi(inspected_idx, 0, swimmers.size() - 1)
	if follow_inspected and inspected_idx < positions.size():
		if _is_first_person_view():
			var d := positions[inspected_idx] - fp_pos
			if d.length_squared() > 1e-4:
				d = d.normalized()
				var ty := atan2(-d.x, -d.z)
				var tp := clampf(asin(clampf(d.y, -0.98, 0.98)), -1.15, 1.28)
				var alpha := clampf(delta * 4.0, 0.0, 1.0)
				fp_yaw = lerp_angle(fp_yaw, ty, alpha)
				fp_pitch = lerpf(fp_pitch, tp, alpha)
				_update_camera()
		else:
			cam_target = cam_target.lerp(positions[inspected_idx], clampf(delta * 4.5, 0.0, 1.0))
			_update_camera()

	var step_ms: float = solver.GetLastStepMicroseconds() / 1000.0
	var mega_cnt: int = mega_solver.GetTotalFishCount() if mega_solver != null else 0
	var mega_ms: float = (mega_solver.GetLastStepMicroseconds() / 1000.0) if mega_solver != null else 0.0
	if mega_cnt > 0:
		stats_label.text = "英雄鱼: %d + 超级鱼群: %d 尾 | C# %.2f+%.2f ms | FPS: %d\n巡航:%d  群游:%d  悬停:%d  歇底:%d  换气:%d  外部接管:%d" % [
			swimmers.size(), mega_cnt, step_ms, mega_ms, Engine.get_frames_per_second(),
			state_counts[0], state_counts[4], state_counts[1], state_counts[2], state_counts[3], state_counts[5]
		]
	else:
		stats_label.text = "鱼数: %d | C# 求解: %.3f ms/帧 | FPS: %d\n巡航:%d  群游:%d  悬停:%d  歇底:%d  换气:%d  外部接管:%d" % [
			swimmers.size(), step_ms, Engine.get_frames_per_second(),
			state_counts[0], state_counts[4], state_counts[1], state_counts[2], state_counts[3], state_counts[5]
		]

	inspected_idx = clampi(inspected_idx, 0, swimmers.size() - 1)
	var dbg: Dictionary = solver.GetDebugContextSlots(inspected_idx)
	if not dbg.is_empty():
		var sp_name: String = swimmers[inspected_idx].display_name
		var fy_here: float = solver.FloorY(dbg.pos.x, dbg.pos.z)
		var belly_gap: float = (dbg.pos.y - float(swimmers[inspected_idx].ventral_m)) - fy_here
		var reef_gap: float = solver.GetNearestHardPropDistance(dbg.pos)
		var unit_str := "整群单位(SchoolUnit)" if str(dbg.get("unit_type", "SoloUnit")) == "SchoolUnit" else "独立单体(SoloUnit)"
		var trophic_i := int(dbg.get("trophic", 1))
		var trophic_str := "温顺巨兽" if trophic_i < 0 else ("易惊小鱼" if trophic_i == 0 else ("中性" if trophic_i == 1 else ("伏击/中型掠食" if trophic_i == 2 else "顶级掠食")))
		var tags_arr: Array = dbg.get("tags", [])
		var tags_str := ", ".join(tags_arr) if not tags_arr.is_empty() else "none"
		var eff_flee := float(dbg.get("effective_flee_radius", 0.0))
		var yld_r := float(dbg.get("yield_radius", 0.0))
		var threat_str := ("FleeSphere:%.2fm" % eff_flee) if eff_flee > 0.01 else (("礼让圈:%.2fm" % yld_r) if yld_r > 0.01 else "无威慑圈")
		inspect_label.text = "当前观察 [#%d] %s | %s | %s\n标签: [%s]\n状态: %s | 速度: %.2f m/s | 压坡: %.1f° | 静息: %.0f%%\n视角圈: %.2fm (FOV %.0f°) | 避让: %.2fm | 碰撞: %.2fm | %s\n离沙: %.2f m | 距礁面: %.2f m" % [
			inspected_idx, sp_name, unit_str, trophic_str,
			tags_str,
			str(dbg.state_name), float(dbg.speed), float(dbg.bank_deg), float(dbg.get("rest_factor", 0.0)) * 100.0,
			float(dbg.get("vision_radius", 0.0)), float(dbg.get("fov_deg", 270.0)),
			float(dbg.get("avoid_radius", 0.0)), float(dbg.get("collision_radius", 0.0)), threat_str,
			belly_gap, reef_gap
		]

	if show_debug:
		_draw_debug_gizmos(positions, forwards, dbg)

func _draw_debug_gizmos(_positions: PackedVector3Array, _forwards: PackedVector3Array, dbg: Dictionary) -> void:
	debug_mesh.clear_surfaces()
	debug_mesh.surface_begin(Mesh.PRIMITIVE_LINES)

	# 1. Prop OBB wireframes (cyan = hard obstacle, green = soft swaying plant)
	for box_d in solver.GetDebugPropBoxes():
		var c: Vector3 = box_d.center
		var b: Basis = box_d.basis
		var he: Vector3 = box_d.half_extents
		var col := Color(0.25, 0.9, 0.45) if bool(box_d.soft) else Color(0.2, 0.85, 1.0)
		_draw_obb(c, b, he, col)

	# 2. Moving soft group anchors (yellow crosshairs)
	for anc in solver.GetDebugGroupAnchors():
		_draw_cross(anc, 0.24, Color(1.0, 0.9, 0.2))

	# 3. Active FleeSpheres (red) & Gentle Giant Yield Corridors (soft teal) for all threat/giant emitters in tank
	for td in solver.GetDebugThreatSpheres():
		var tp: Vector3 = td.pos
		var tf: Vector3 = td.forward
		var fr: float = float(td.flee_radius)
		var yr: float = float(td.yield_radius)
		if fr > 0.01:
			_draw_circle_xz(tp, fr, 28, Color(1.0, 0.22, 0.25))
			# Draw forward velocity-stretched FleeSphere nose arc
			var stretch := float(td.speed) * 0.95
			if stretch > 0.08:
				var nose := tp + tf * stretch
				_draw_circle_xz(nose, fr * 0.78, 20, Color(1.0, 0.35, 0.2))
		elif yr > 0.01:
			_draw_circle_xz(tp, yr, 28, Color(0.25, 0.88, 0.82))

	# 4. Inspected fish Unified Perception Rings + FOV Cone + 24-slot Context Steering
	if not dbg.is_empty():
		var p0: Vector3 = dbg.pos
		var fwd0: Vector3 = dbg.forward
		var vis_r: float = float(dbg.get("vision_radius", 1.5))
		var fov_deg: float = float(dbg.get("fov_deg", 270.0))
		var av_r: float = float(dbg.get("avoid_radius", 0.25))
		var col_r: float = float(dbg.get("collision_radius", 0.1))

		# Cyan: Vision Circle + FOV Cone (shows exact blind spot behind tail!)
		_draw_fov_arc_xz(p0, fwd0, vis_r, fov_deg, 32, Color(0.18, 0.92, 1.0))
		# Yellow: AvoidanceRadius (TTC & soft personal space)
		_draw_circle_xz(p0, av_r, 24, Color(1.0, 0.88, 0.22))
		# White: CollisionRadius (hard body skin envelope)
		_draw_circle_xz(p0, col_r, 18, Color(0.95, 0.98, 1.0))

		var dirs: PackedVector3Array = dbg.directions
		var inter: PackedFloat32Array = dbg.interest
		var dang: PackedFloat32Array = dbg.danger
		var ray_scale := clampf(float(dbg.length_m) * 1.15, 0.45, 1.4)
		for s in dirs.size():
			var d := dirs[s]
			if inter[s] > 0.08:
				debug_mesh.surface_set_color(Color(0.2, 1.0, 0.4))
				debug_mesh.surface_add_vertex(p0)
				debug_mesh.surface_add_vertex(p0 + d * (inter[s] * ray_scale))
			if dang[s] > 0.05:
				debug_mesh.surface_set_color(Color(1.0, 0.22, 0.2))
				debug_mesh.surface_add_vertex(p0)
				debug_mesh.surface_add_vertex(p0 + d * (minf(dang[s], 1.2) * ray_scale))
		debug_mesh.surface_set_color(Color(1.0, 0.95, 0.35))
		debug_mesh.surface_add_vertex(p0)
		debug_mesh.surface_add_vertex(dbg.wander_target)
		_draw_cross(dbg.wander_target, 0.14, Color(1.0, 0.95, 0.35))

	debug_mesh.surface_end()

func _draw_circle_xz(c: Vector3, r: float, segs: int, col: Color) -> void:
	debug_mesh.surface_set_color(col)
	for k in segs:
		var a0 := TAU * float(k) / float(segs)
		var a1 := TAU * float(k + 1) / float(segs)
		debug_mesh.surface_add_vertex(c + Vector3(cos(a0) * r, 0.0, sin(a0) * r))
		debug_mesh.surface_add_vertex(c + Vector3(cos(a1) * r, 0.0, sin(a1) * r))

func _draw_fov_arc_xz(c: Vector3, fwd: Vector3, r: float, fov_deg: float, segs: int, col: Color) -> void:
	var h_fwd := Vector2(fwd.x, fwd.z)
	if h_fwd.length_squared() < 1e-4:
		h_fwd = Vector2.RIGHT
	else:
		h_fwd = h_fwd.normalized()
	var base_ang := atan2(h_fwd.y, h_fwd.x)
	var half_rad := deg_to_rad(clampf(fov_deg, 30.0, 355.0) * 0.5)
	debug_mesh.surface_set_color(col)
	var start_ang := base_ang - half_rad
	var end_ang := base_ang + half_rad
	# Draw the two FOV cone boundary rays from fish center
	var p_start := c + Vector3(cos(start_ang) * r, 0.0, sin(start_ang) * r)
	var p_end := c + Vector3(cos(end_ang) * r, 0.0, sin(end_ang) * r)
	debug_mesh.surface_add_vertex(c); debug_mesh.surface_add_vertex(p_start)
	debug_mesh.surface_add_vertex(c); debug_mesh.surface_add_vertex(p_end)
	for k in segs:
		var t0 := float(k) / float(segs)
		var t1 := float(k + 1) / float(segs)
		var a0 := lerpf(start_ang, end_ang, t0)
		var a1 := lerpf(start_ang, end_ang, t1)
		debug_mesh.surface_add_vertex(c + Vector3(cos(a0) * r, 0.0, sin(a0) * r))
		debug_mesh.surface_add_vertex(c + Vector3(cos(a1) * r, 0.0, sin(a1) * r))

func _draw_cross(c: Vector3, r: float, col: Color) -> void:
	debug_mesh.surface_set_color(col)
	debug_mesh.surface_add_vertex(c - Vector3(r, 0, 0)); debug_mesh.surface_add_vertex(c + Vector3(r, 0, 0))
	debug_mesh.surface_add_vertex(c - Vector3(0, r, 0)); debug_mesh.surface_add_vertex(c + Vector3(0, r, 0))
	debug_mesh.surface_add_vertex(c - Vector3(0, 0, r)); debug_mesh.surface_add_vertex(c + Vector3(0, 0, r))

func _draw_obb(c: Vector3, b: Basis, he: Vector3, col: Color) -> void:
	var corners: Array[Vector3] = []
	for sx in [-1.0, 1.0]:
		for sy in [-1.0, 1.0]:
			for sz in [-1.0, 1.0]:
				corners.append(c + b.x * (sx * he.x) + b.y * (sy * he.y) + b.z * (sz * he.z))
	const EDGES := [
		[0, 1], [0, 2], [0, 4], [1, 3], [1, 5], [2, 3],
		[2, 6], [3, 7], [4, 5], [4, 6], [5, 7], [6, 7],
	]
	debug_mesh.surface_set_color(col)
	for e in EDGES:
		debug_mesh.surface_add_vertex(corners[e[0]])
		debug_mesh.surface_add_vertex(corners[e[1]])
