extends Control
## Commercial tycoon HUD: four-corner floating deep-ocean pods + pixel-icon bottom dock.
const Style = preload("HallInterfaceStyle.gd")
const Icons = preload("HallPixelIcons.gd")
var architecture_ui: RefCounted
var theme_card_buttons: Array[Dictionary] = []
var floor_swatch_buttons: Array[Dictionary] = []
var wall_swatch_buttons: Array[Dictionary] = []
var shield_count_label: Label
var quick_tool_buttons: Dictionary = {}
var venue_settings_btn: Button
var projection_button: Button
var exterior_fields: VBoxContainer
var exterior_controls := {}
var exterior_dragging := false
var exterior_remembered := false

const UNIFIED_FLOOR_SPECS := [
    {"label": "美术馆淡灰石", "finish": 24, "tex": "res://assets/hall-pbr-v1/textures/smooth_gal_terrazzo.png"},
    {"label": "墨田暖灰石", "finish": 27, "tex": "res://assets/hall-pbr-v1/textures/smooth_sumida_stone.png"},
    {"label": "深海丝滑板岩", "finish": 28, "tex": "res://assets/hall-pbr-v1/textures/smooth_abyss_slate.png"},
    {"label": "珊瑚暖米洞石", "finish": 30, "tex": "res://assets/hall-pbr-v1/textures/smooth_coral_limestone.png"},
    {"label": "热带柚木甲板", "finish": 29, "tex": "res://assets/hall-pbr-v1/textures/smooth_trop_teak.png"},
    {"label": "北欧白水磨石", "finish": 31, "tex": "res://assets/hall-pbr-v1/textures/smooth_nordic_terrazzo.png"},
    {"label": "玄武岩火山石", "finish": 32, "tex": "res://assets/hall-pbr-v1/textures/smooth_basalt_hex.png"},
    {"label": "丝滑冰蓝石", "finish": 21, "tex": "res://assets/hall-pbr-v1/textures/smooth_aq_ice_stone.png"},
    {"label": "美术馆浅白蜡木", "finish": 26, "tex": "res://assets/hall-pbr-v1/textures/smooth_gal_oak.png"},
    {"label": "丝滑焦糖橡木", "finish": 23, "tex": "res://assets/hall-pbr-v1/textures/smooth_aq_warm_wood.png"},
    {"label": "美术馆静雾带", "finish": 25, "tex": "res://assets/hall-pbr-v1/textures/smooth_gal_runner.png"},
    {"label": "深海蓝走道", "finish": 22, "tex": "res://assets/hall-pbr-v1/textures/smooth_aq_indigo_runner.png"},
]

const UNIFIED_WALL_SPECS := [
    {"label": "素白微水泥", "profile": "plain", "wall_finish": 13, "tex": "res://assets/hall-pbr-v1/textures/smooth_plain_cream.png"},
    {"label": "深灰剧场素墙", "profile": "plain", "wall_finish": 14, "tex": "res://assets/hall-pbr-v1/textures/smooth_plain_charcoal.png"},
    {"label": "海雾浅灰青", "profile": "plain", "wall_finish": 15, "tex": "res://assets/hall-pbr-v1/textures/smooth_plain_mist.png"},
    {"label": "现代美术馆", "profile": "smooth_gallery", "theme": "smooth_gallery", "wall_finish": 9, "tex": "res://assets/hall-pbr-v1/textures/smooth_gal_terrazzo.png"},
    {"label": "墨田暖木格栅", "profile": "smooth_sumida", "theme": "smooth_sumida", "wall_finish": 11, "tex": "res://assets/hall-pbr-v1/textures/smooth_sumida_wood.png"},
    {"label": "深海琉璃", "profile": "smooth_abyss", "theme": "smooth_abyss", "wall_finish": 10, "tex": "res://assets/hall-pbr-v1/textures/smooth_abyss_slate.png"},
    {"label": "珊瑚洞石", "profile": "smooth_gallery", "theme": "mh_coral", "wall_finish": 9, "tex": "res://assets/hall-pbr-v1/textures/smooth_coral_limestone.png"},
    {"label": "雨林柚木", "profile": "smooth_sumida", "theme": "mh_bamboo", "wall_finish": 11, "tex": "res://assets/hall-pbr-v1/textures/smooth_trop_teak.png"},
    {"label": "清水混凝土", "profile": "modern", "theme": "mh_concrete", "wall_finish": 12, "tex": "res://assets/hall-pbr-v1/textures/smooth_arch_concrete.png"},
    {"label": "黄铜潜艇", "profile": "smooth_abyss", "theme": "mh_nautilus", "wall_finish": 10, "tex": "res://assets/hall-pbr-v1/textures/smooth_basalt_hex.png"},
    {"label": "海滨圆角厚墙", "profile": "smooth_coastal", "theme": "smooth_coastal", "wall_finish": 9, "tex": "res://assets/hall-pbr-v1/textures/smooth_aq_ice_stone.png"},
]
var atmosphere_picker: OptionButton
var atmosphere_advanced_toggle: Button
var atmosphere_fields: VBoxContainer
var atmosphere_darkness_slider: HSlider
var atmosphere_darkness_label: Label
var atmosphere_temp_slider: HSlider
var atmosphere_temp_label: Label
var atmosphere_gloss_slider: HSlider
var atmosphere_gloss_label: Label
var atmosphere_spill_slider: HSlider
var atmosphere_spill_label: Label
var atmosphere_outdoor_box: CheckBox
var atmosphere_wash_btns: Dictionary = {}
var atmosphere_glow_box: CheckBox
var atmosphere_glow_slider: HSlider
var atmosphere_glow_label: Label
var atmosphere_dragging := false
var atmosphere_remembered := false
var side: PanelContainer
var status: Label
var status_pod: PanelContainer
var mode_button: Button
var mode_pill_label: Label
var mode_pill: PanelContainer
var size_spin: SpinBox
var visitor_spin: SpinBox
var parcel_label: Label
var floor_panel: HBoxContainer
var camera_pod: PanelContainer
var floor_label: Label
var floor_up: Button
var floor_down: Button
var lower_life_tools: Button
var catalog_button: Button
var bottom_dock: PanelContainer
var dock_buttons: Dictionary = {}
var eyedrop_button: Button
var fish_roster_button: Button
var tank_list_button: Button
var tank_list_panel: PanelContainer
var tank_list_rows: VBoxContainer
var _tank_list_digest := ""
var _inspect_title_lbl: Label
var _inspect_base_light_btn: Button
var _inspect_lights_btn: Button
var observe_light_panel: PanelContainer
var observe_light_editor: VBoxContainer
var observe_water_editor: PanelContainer
var _observe_substrate_box: VBoxContainer
var _observe_substrate_btns: Dictionary = {}
var _observe_sub_mode := "lights"
var _observe_light_tank_id := ""
var dirty_badge: PanelContainer
var settings: PanelContainer
var inspection_tools: PanelContainer
var walk_observe_pod: PanelContainer
var walk_observe: Button
var size_row: HBoxContainer
var size_caption: Label
var feedback: Label
var feedback_pill: PanelContainer
var undo: Button
var redo: Button
var panel_sync := false
var statistics_clock := 0.0
var catalog_open := true
var _wave_bg: Control
var _menu_btn: MenuButton
var _shield_panel: PanelContainer
var _shield_top_lbl: Label
var _crest_panel: PanelContainer
var _new_tank_btn: Button
var _stop_inspect_btn: Button
var _medallions: Array[Dictionary] = []
var _wave_chips: Array[Dictionary] = []
var _dock_caps: Array[PanelContainer] = []
var _capsule_btns: Array[Dictionary] = []
var _swatch_cards: Array[Dictionary] = []

const DOCK_SPECS := [
    ["全部", "全部", "all"],
    ["展缸", "展缸", "tank"],
    ["墙和柱", "墙柱", "wall"],
    ["地面", "地面", "floor"],
    ["楼梯楼板", "楼层", "stairs"],
    ["天花", "天花", "ceiling"],
    ["家具", "家具", "furniture"],
]

func label(parent: Control, caption: String, points := 16) -> Label:
    var item := Label.new()
    item.text = caption
    item.add_theme_font_size_override("font_size", points)
    parent.add_child(item)
    return item

func button(parent: Control, caption: String, action: Callable) -> Button:
    var item := Button.new()
    item.text = caption
    item.focus_mode = Control.FOCUS_NONE
    parent.add_child(item)
    item.pressed.connect(action)
    return item

func _dark_icon_button(parent: Control, caption: String, icon_id: String, action: Callable, accent := Style.TEAL, tip := "") -> Button:
    var item := Button.new()
    item.text = caption
    item.icon = Icons.get_icon(icon_id, 1 if caption.length() > 0 else 2)
    item.expand_icon = false
    item.focus_mode = Control.FOCUS_NONE
    item.tooltip_text = tip if not tip.is_empty() else caption
    item.add_theme_font_size_override("font_size", 14)
    item.add_theme_constant_override("h_separation", 6)
    Style.style_dark_button(item, accent, 10, 10 if caption.length() > 0 else 8, 6)
    parent.add_child(item)
    item.pressed.connect(action)
    return item

class WaveStripBg extends Control:
    func _draw() -> void:
        var p := Style.pal()
        var r := Rect2(Vector2.ZERO, size)
        draw_rect(r, p.bar_bg)
        var mode: String = str(p.wave_mode)
        if mode == "sonar":
            # Sci-Fi Subnautica / Death Stranding tactical sonar scanline bar
            draw_line(Vector2(0, 1), Vector2(size.x, 1), Color(p.bar_accent.r, p.bar_accent.g, p.bar_accent.b, 0.85), 2.0)
            var x := 0.0
            while x <= size.x:
                var tall := int(x) % 80 == 0
                draw_line(Vector2(x, 2), Vector2(x, 9 if tall else 5), Color(p.bar_accent.r, p.bar_accent.g, p.bar_accent.b, 0.32 if tall else 0.14), 1.0)
                x += 20.0
            draw_line(Vector2(0, size.y * 0.55), Vector2(size.x, size.y * 0.55), Color(p.bar_wave.r, p.bar_wave.g, p.bar_wave.b, 0.12), 1.0)
        elif mode == "wood":
            # Cozy Animal Crossing / Stardew carved timber gallery rail
            draw_line(Vector2(0, 2), Vector2(size.x, 2), p.bar_accent, 3.0)
            draw_line(Vector2(0, 5), Vector2(size.x, 5), Color("#26160c", 0.7), 1.5)
            for row_i in 3:
                var yy := 11.0 + float(row_i) * 9.0
                draw_line(Vector2(0, yy), Vector2(size.x, yy), Color(p.bar_wave.r, p.bar_wave.g, p.bar_wave.b, 0.16), 1.4)
        elif mode == "obsidian":
            # Zelda BOTW / TOTK whisper-quiet obsidian glass + champagne gold hairline
            draw_line(Vector2(0, 1), Vector2(size.x, 1), Color(p.bar_accent.r, p.bar_accent.g, p.bar_accent.b, 0.78), 1.2)
            draw_line(Vector2(0, 4), Vector2(size.x, 4), Color(p.bar_accent.r, p.bar_accent.g, p.bar_accent.b, 0.18), 1.0)
            var gx := 40.0
            while gx < size.x:
                draw_rect(Rect2(gx, 1, 3, 3), Color(p.bar_accent.r, p.bar_accent.g, p.bar_accent.b, 0.45))
                gx += 120.0
        elif mode == "pop":
            # Dave the Diver / Splatoon / Persona bold comic chevron bar
            draw_rect(Rect2(0, 0, size.x, 4), p.bar_accent)
            var sx := -20.0
            while sx < size.x + 40.0:
                draw_line(Vector2(sx, 6), Vector2(sx + 24.0, size.y), Color(p.bar_wave.r, p.bar_wave.g, p.bar_wave.b, 0.55), 10.0)
                sx += 48.0
        else:
            # Modern Aquarium sapphire glass + ocean wave contours
            draw_line(Vector2(0, 1), Vector2(size.x, 1), Color(p.bar_accent.r, p.bar_accent.g, p.bar_accent.b, 0.65), 1.6)
            for layer in 3:
                var pts := PackedVector2Array()
                var base_y := size.y * (0.40 + float(layer) * 0.22)
                var amp := 2.4 + float(layer) * 0.9
                var freq := 0.011 + float(layer) * 0.004
                var phase := float(layer) * 1.9
                var step := 22.0
                var x := 0.0
                while x <= size.x + step:
                    pts.append(Vector2(x, base_y + sin(x * freq + phase) * amp))
                    x += step
                draw_polyline(pts, Color(p.bar_wave.r, p.bar_wave.g, p.bar_wave.b, 0.14 + float(layer) * 0.05), 1.6, true)

func _round_medallion(parent: Control, icon_id: String, action: Callable, accent := Style.TEAL, tip := "", is_toggle := false) -> Button:
    var b := Button.new()
    b.icon = Icons.get_icon(icon_id, 1)
    b.icon_alignment = HORIZONTAL_ALIGNMENT_CENTER
    b.expand_icon = false
    b.custom_minimum_size = Vector2(38, 38)
    b.focus_mode = Control.FOCUS_NONE
    b.toggle_mode = is_toggle
    b.tooltip_text = tip
    Style.style_round_medallion(b, accent)
    parent.add_child(b)
    b.pressed.connect(action)
    _medallions.append({"btn": b, "accent": accent})
    return b

func _wave_chip_button(parent: Control, caption: String, action: Callable, accent := Style.TEAL, tip := "", is_toggle := false) -> Button:
    var b := Button.new()
    b.text = caption
    b.focus_mode = Control.FOCUS_NONE
    b.toggle_mode = is_toggle
    b.tooltip_text = tip if not tip.is_empty() else caption
    b.add_theme_font_size_override("font_size", 12)
    Style.style_wave_chip(b, accent)
    parent.add_child(b)
    b.pressed.connect(action)
    _wave_chips.append({"btn": b, "accent": accent})
    return b

func build(host: Control) -> void:
    name = "HallEditorPanel"
    theme = Style.create()
    set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    mouse_filter = Control.MOUSE_FILTER_IGNORE

    # Hidden compatibility handle (dock tabs control catalog_open directly)
    catalog_button = Button.new()
    catalog_button.toggle_mode = true
    catalog_button.button_pressed = true
    catalog_button.hide()
    catalog_button.pressed.connect(func(): catalog_open = not catalog_open)
    add_child(catalog_button)

    # 1. TOP-LEFT: Planet Zoo Floating Round Ivory Medallions (ZERO heavy dark box!)
    var tl_row := HBoxContainer.new()
    tl_row.name = "TopLeftMedallions"
    tl_row.position = Vector2(18, 16)
    tl_row.add_theme_constant_override("separation", 8)
    add_child(tl_row)
    undo = _round_medallion(tl_row, "undo", host._undo, Style.TEAL, "撤销 (Ctrl/Cmd+Z)")
    redo = _round_medallion(tl_row, "redo", host._redo, Style.TEAL, "重做 (Ctrl/Cmd+Shift+Z)")
    eyedrop_button = _round_medallion(tl_row, "eyedropper", func():
        host.editor._set_tool("" if host.editor.pending_kind == "eyedropper" else "eyedropper"),
        Style.OCEAN_BLUE, "吸管 (I)：点墙/物件/展缸/地材取样", true)
    var menu := MenuButton.new()
    _menu_btn = menu
    menu.flat = false
    menu.icon = Icons.get_icon("menu", 1)
    menu.icon_alignment = HORIZONTAL_ALIGNMENT_CENTER
    menu.custom_minimum_size = Vector2(38, 38)
    menu.focus_mode = Control.FOCUS_NONE
    menu.tooltip_text = "存档与返回菜单"
    Style.style_round_medallion(menu, Style.GOLD)
    tl_row.add_child(menu)
    _medallions.append({"btn": menu, "accent": Style.GOLD})
    for title in ["保存大厅", "读取大厅", "返回海岸"]:
        menu.get_popup().add_item(title)
    menu.get_popup().id_pressed.connect(func(id):
        if id == 0: host._save_layout()
        elif id == 1: host._load_layout(host.save_path)
        else: host._request_return())

    # 2. TOP-RIGHT: Two Point Museum Gold-Shield Curator Crest + Mode Switch CTA
    var tr_row := HBoxContainer.new()
    tr_row.name = "CuratorTopRight"
    tr_row.anchor_left = 1.0
    tr_row.anchor_right = 1.0
    tr_row.offset_top = 14
    tr_row.offset_right = -18
    tr_row.grow_horizontal = Control.GROW_DIRECTION_BEGIN
    tr_row.add_theme_constant_override("separation", 8)
    add_child(tr_row)

    # Curator Museum Shield Emblem
    var shield := PanelContainer.new()
    _shield_panel = shield
    shield.name = "GoldMuseumShield"
    var sp := Style.pal()
    shield.add_theme_stylebox_override("panel", Style.tactile_box(sp.shield_bg, sp.shield_rim, sp.shield_lip, mini(14, int(sp.r_card)), 12, 6, int(sp.lip_px), 8))
    tr_row.add_child(shield)
    var sh_col := VBoxContainer.new()
    sh_col.alignment = BoxContainer.ALIGNMENT_CENTER
    sh_col.add_theme_constant_override("separation", 0)
    shield.add_child(sh_col)
    var sh_top := label(sh_col, "潮汐馆", 14)
    _shield_top_lbl = sh_top
    sh_top.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    sh_top.add_theme_color_override("font_color", sp.shield_title)
    shield_count_label = label(sh_col, "0 展缸", 11)
    shield_count_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    shield_count_label.add_theme_color_override("font_color", sp.shield_sub)

    # Stats Pod
    var crest := PanelContainer.new()
    _crest_panel = crest
    crest.name = "VenueCrest"
    crest.add_theme_stylebox_override("panel", Style.museum_card(int(sp.r_card), 12, 6))
    tr_row.add_child(crest)
    var crest_col := VBoxContainer.new()
    crest_col.alignment = BoxContainer.ALIGNMENT_CENTER
    crest_col.add_theme_constant_override("separation", 2)
    crest.add_child(crest_col)
    var title_row := HBoxContainer.new()
    title_row.add_theme_constant_override("separation", 6)
    crest_col.add_child(title_row)
    mode_pill = PanelContainer.new()
    mode_pill.add_theme_stylebox_override("panel", Style.pill(Style.TEAL, Style.CYAN_GLOW, 8, 1))
    title_row.add_child(mode_pill)
    mode_pill_label = label(mode_pill, "布展中", 11)
    mode_pill_label.add_theme_color_override("font_color", Color.WHITE)
    dirty_badge = PanelContainer.new()
    dirty_badge.add_theme_stylebox_override("panel", Style.pill(Style.CORAL, Color("#ff9c94"), 7, 1))
    title_row.add_child(dirty_badge)
    var dirty_lbl := label(dirty_badge, "● 未保存", 11)
    dirty_lbl.add_theme_color_override("font_color", Color.WHITE)
    dirty_badge.hide()
    parcel_label = label(crest_col, "", 12)
    parcel_label.add_theme_color_override("font_color", Style.INK)

    # Primary Mode Switch CTA (Enter Walk / Back to Build)
    mode_button = Button.new()
    mode_button.text = "进入逛馆"
    mode_button.icon = Icons.get_icon("walk", 1)
    mode_button.focus_mode = Control.FOCUS_NONE
    mode_button.custom_minimum_size = Vector2(0, 46)
    mode_button.add_theme_font_size_override("font_size", 15)
    mode_button.add_theme_constant_override("h_separation", 6)
    mode_button.pressed.connect(func(): host._mode(not host.editing))
    Style.cta_gold(mode_button)
    tr_row.add_child(mode_button)

    # 3. BOTTOM TIER 1: Full-Width Planet Zoo Deep Ocean Wave Telemetry Strip (camera_pod + status_pod!)
    camera_pod = PanelContainer.new()
    camera_pod.name = "PlanetZooWaveStrip"
    camera_pod.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
    camera_pod.offset_top = -38
    camera_pod.offset_bottom = 0
    camera_pod.add_theme_stylebox_override("panel", StyleBoxEmpty.new())
    add_child(camera_pod)
    var wave_bg := WaveStripBg.new()
    _wave_bg = wave_bg
    wave_bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    wave_bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
    camera_pod.add_child(wave_bg)

    var wave_margin := MarginContainer.new()
    wave_margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    wave_margin.add_theme_constant_override("margin_left", 16)
    wave_margin.add_theme_constant_override("margin_right", 16)
    wave_margin.add_theme_constant_override("margin_top", 4)
    wave_margin.add_theme_constant_override("margin_bottom", 4)
    camera_pod.add_child(wave_margin)
    var wave_row := HBoxContainer.new()
    wave_row.add_theme_constant_override("separation", 10)
    wave_row.alignment = BoxContainer.ALIGNMENT_CENTER
    wave_margin.add_child(wave_row)

    # Left side of wave strip: live status notice + placement feedback pill
    status_pod = PanelContainer.new()
    status_pod.name = "StatusPill"
    status_pod.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    status_pod.mouse_filter = Control.MOUSE_FILTER_IGNORE
    status_pod.add_theme_stylebox_override("panel", StyleBoxEmpty.new())
    wave_row.add_child(status_pod)
    var srow := HBoxContainer.new()
    srow.add_theme_constant_override("separation", 8)
    srow.mouse_filter = Control.MOUSE_FILTER_IGNORE
    status_pod.add_child(srow)
    feedback_pill = PanelContainer.new()
    feedback_pill.add_theme_stylebox_override("panel", Style.pill(Style.TEAL, Style.CYAN_GLOW, 8, 1))
    feedback_pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
    feedback_pill.hide()
    srow.add_child(feedback_pill)
    feedback = label(feedback_pill, "", 11)
    feedback.add_theme_color_override("font_color", Color.WHITE)
    feedback.mouse_filter = Control.MOUSE_FILTER_IGNORE
    status = label(srow, "", 12)
    status.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    status.add_theme_color_override("font_color", Color("#cde4e8"))
    status.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    status.mouse_filter = Control.MOUSE_FILTER_IGNORE

    # Right side of wave strip: Multi-Storey Floor Stepper + Camera Presets
    floor_panel = HBoxContainer.new()
    floor_panel.add_theme_constant_override("separation", 5)
    wave_row.add_child(floor_panel)
    floor_down = _wave_chip_button(floor_panel, "−", func(): host.editor._change_level(-1), Style.TEAL, "下一层 (Page Down)")
    floor_label = label(floor_panel, " 1 层 ", 13)
    floor_label.add_theme_color_override("font_color", Color("#ffdf85"))
    floor_up = _wave_chip_button(floor_panel, "＋", func(): host.editor._change_level(1), Style.TEAL, "上一层 (Page Up)")
    var fsep := VSeparator.new()
    fsep.custom_minimum_size = Vector2(4, 18)
    floor_panel.add_child(fsep)
    _wave_chip_button(floor_panel, "俯视", func(): host.pitch = PI / 2; host.yaw = 0; host.editor._fit_hall(), Style.TEAL, "正俯视全馆")
    _wave_chip_button(floor_panel, "斜视", func(): host.pitch = .83; host.yaw = .48; host.editor._fit_hall(), Style.TEAL, "经典斜视")
    _wave_chip_button(floor_panel, "平视", func(): host.pitch = .04; host.yaw = 0; host.editor._fit_hall(), Style.TEAL, "正面平视展缸")
    projection_button = _wave_chip_button(floor_panel, "透视", func():
        if host.has_method("set_perspective_mode"):
            host.set_perspective_mode(projection_button.button_pressed), Style.GOLD, "切换微缩透视镜头 / 工程正交镜头", true)
    projection_button.button_pressed = true
    lower_life_tools = _wave_chip_button(floor_panel, "楼下", func(): host.editor._set_lower_life(lower_life_tools.button_pressed), Style.OCEAN_BLUE, "显示楼下游客与鱼", true)

    # 4. BOTTOM TIER 2: Planet Zoo Floating Segmented Ivory/Sandstone Capsules perched above the Wave Strip!
    bottom_dock = PanelContainer.new()
    bottom_dock.name = "BottomDock"
    bottom_dock.set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
    bottom_dock.offset_left = 18
    bottom_dock.offset_right = -18
    bottom_dock.offset_top = -84
    bottom_dock.offset_bottom = -44
    bottom_dock.mouse_filter = Control.MOUSE_FILTER_IGNORE
    bottom_dock.add_theme_stylebox_override("panel", StyleBoxEmpty.new())
    add_child(bottom_dock)

    var tier2_row := HBoxContainer.new()
    tier2_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
    tier2_row.add_theme_constant_override("separation", 12)
    bottom_dock.add_child(tier2_row)

    # Left White Capsule: Curator Management (Venue Style / Fish Roster / Floor Brush)
    var left_cap := PanelContainer.new()
    left_cap.add_theme_stylebox_override("panel", Style.white_capsule_shell(6, 3))
    _dock_caps.append(left_cap)
    tier2_row.add_child(left_cap)
    var left_row := HBoxContainer.new()
    left_row.add_theme_constant_override("separation", 3)
    left_cap.add_child(left_row)

    venue_settings_btn = _make_capsule_btn(left_row, "场馆风格", "settings", Style.GOLD, true, func():
        var open := not settings.visible
        if open and host.editor.pending_kind in preload("HallArchitecture.gd").REGION_TOOLS:
            host.editor._set_tool("")
        settings.visible = open)
    venue_settings_btn.tooltip_text = "切换 10 套建筑墙面、一键主题、全馆地面、剧场光影与游客"
    fish_roster_button = _make_capsule_btn(left_row, "鱼类清单", "fish", Style.CORAL, false, func():
        host.open_fish_management(""))
    fish_roster_button.tooltip_text = "管理全馆展缸与暂养区鱼只、编群与移缸（含每个缸的观察入口）"
    tank_list_button = _make_capsule_btn(left_row, "展缸清单", "eye", Style.OCEAN_BLUE, true, func():
        if is_instance_valid(tank_list_panel):
            tank_list_panel.visible = not tank_list_panel.visible
            if tank_list_panel.visible:
                _refresh_tank_list(host)
            tank_list_button.set_pressed_no_signal(tank_list_panel.visible))
    tank_list_button.tooltip_text = "打开全馆展缸清单，一键近景观察任意展缸"
    quick_tool_buttons["finish_brush"] = _make_capsule_btn(left_row, "涂刷地板", "floor", Color("#d68432"), true, func():
        settings.hide(); catalog_open = false
        var already: bool = host.editor.pending_kind in ["finish", "finish_brush", "finish_brush_erase", "finish_erase"]
        host.editor._set_tool("" if already else "finish_brush"))

    var sp_left := Control.new()
    sp_left.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    sp_left.mouse_filter = Control.MOUSE_FILTER_IGNORE
    tier2_row.add_child(sp_left)

    # Center White Capsule: Planet Zoo Segmented Build Category Bar!
    var mid_cap := PanelContainer.new()
    mid_cap.add_theme_stylebox_override("panel", Style.white_capsule_shell(8, 3))
    _dock_caps.append(mid_cap)
    tier2_row.add_child(mid_cap)
    var drow := HBoxContainer.new()
    drow.add_theme_constant_override("separation", 3)
    mid_cap.add_child(drow)
    for spec in DOCK_SPECS:
        var cat_key: String = spec[0]
        var short_title: String = spec[1]
        var icon_id: String = spec[2]
        var accent: Color = Style.CATEGORY_COLORS.get(cat_key, Style.TEAL)
        var tile := _make_capsule_btn(drow, short_title, icon_id, accent, true, func():
            if host.build_editor == null: return
            var pal = host.build_editor.palette
            var current_title: String = pal.tabs.get_tab_title(pal.tabs.current_tab) if pal.tabs.tab_count > 0 else "全部"
            if catalog_open and current_title == cat_key:
                catalog_open = false
            else:
                catalog_open = true
                pal.show_category(cat_key)
            _sync_dock_highlight(host))
        dock_buttons[cat_key] = tile

    var sp_right := Control.new()
    sp_right.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    sp_right.mouse_filter = Control.MOUSE_FILTER_IGNORE
    tier2_row.add_child(sp_right)

    # Right White Capsule: Dynamic Multi-Height Hall Quick Tools (Expand / 1-10F Height / Wall / Custom Tank)
    var right_cap := PanelContainer.new()
    right_cap.add_theme_stylebox_override("panel", Style.white_capsule_shell(6, 3))
    _dock_caps.append(right_cap)
    tier2_row.add_child(right_cap)
    var right_row := HBoxContainer.new()
    right_row.add_theme_constant_override("separation", 3)
    right_cap.add_child(right_row)
    quick_tool_buttons["parcel"] = _make_capsule_btn(right_row, "扩建", "floor", Style.TEAL, true, func():
        settings.hide(); catalog_open = false
        var already: bool = host.editor.pending_kind in ["parcel", "parcel_erase"]
        host.editor._set_tool("" if already else "parcel"))
    quick_tool_buttons["parcel_height"] = _make_capsule_btn(right_row, "层高", "stairs", Style.OCEAN_BLUE, true, func():
        settings.hide(); catalog_open = false
        host.editor._set_tool("" if host.editor.pending_kind == "parcel_height" else "parcel_height"))
    quick_tool_buttons["wall"] = _make_capsule_btn(right_row, "隔墙", "wall", Style.VIOLET, true, func():
        settings.hide(); catalog_open = false
        var already: bool = host.editor.pending_kind in ["wall", "column"]
        host.editor._set_tool("" if already else "wall"))
    var new_tank_btn := Button.new()
    _new_tank_btn = new_tank_btn
    new_tank_btn.text = "＋异形缸"
    new_tank_btn.focus_mode = Control.FOCUS_NONE
    new_tank_btn.add_theme_font_size_override("font_size", 12)
    Style.cta_gold(new_tank_btn)
    new_tank_btn.pressed.connect(func():
        if host.build_editor != null and host.build_editor.shells != null:
            host.build_editor.shells.open_workshop())
    right_row.add_child(new_tank_btn)

    # Walk-mode observe floating pod (above wave strip when inspecting is available)
    walk_observe_pod = PanelContainer.new()
    walk_observe_pod.anchor_left = 1.0
    walk_observe_pod.anchor_right = 1.0
    walk_observe_pod.anchor_top = 1.0
    walk_observe_pod.anchor_bottom = 1.0
    walk_observe_pod.offset_right = -18
    walk_observe_pod.offset_bottom = -48
    walk_observe_pod.grow_horizontal = Control.GROW_DIRECTION_BEGIN
    walk_observe_pod.grow_vertical = Control.GROW_DIRECTION_BEGIN
    walk_observe_pod.add_theme_stylebox_override("panel", Style.white_capsule_shell(8, 5))
    walk_observe_pod.hide()
    add_child(walk_observe_pod)
    walk_observe = Button.new()
    walk_observe.text = "观察选中缸"
    walk_observe.icon = Icons.get_icon("eye", 1)
    walk_observe.focus_mode = Control.FOCUS_NONE
    walk_observe.pressed.connect(func():
        if host.tank_session.can_inspect_selected():
            host.tank_session._start_inspection()
        elif is_instance_valid(tank_list_panel):
            tank_list_panel.visible = not tank_list_panel.visible
            if tank_list_panel.visible:
                _refresh_tank_list(host))
    Style.cta_gold(walk_observe)
    walk_observe_pod.add_child(walk_observe)

    _build_settings(host)
    _build_object_actions(host)
    architecture_ui = preload("HallArchitecturePanel.gd").new()
    architecture_ui.setup(host)

    # Close-up inspection floating bar (bottom-center)
    inspection_tools = PanelContainer.new()
    inspection_tools.anchor_left = 0.5
    inspection_tools.anchor_right = 0.5
    inspection_tools.anchor_top = 1.0
    inspection_tools.anchor_bottom = 1.0
    inspection_tools.offset_bottom = -18
    inspection_tools.grow_horizontal = Control.GROW_DIRECTION_BOTH
    inspection_tools.grow_vertical = Control.GROW_DIRECTION_BEGIN
    inspection_tools.add_theme_stylebox_override("panel", Style.white_capsule_shell(10, 6))
    inspection_tools.hide()
    add_child(inspection_tools)
    var irow := HBoxContainer.new()
    irow.add_theme_constant_override("separation", 6)
    inspection_tools.add_child(irow)
    _make_capsule_btn(irow, "◀ 上一缸", "eye", Style.OCEAN_BLUE, false, func(): host.tank_session.step_tank(-1))
    _make_capsule_btn(irow, "展缸清单", "tank", Style.TEAL, false, func():
        if is_instance_valid(tank_list_panel):
            tank_list_panel.visible = not tank_list_panel.visible
            if tank_list_panel.visible:
                _refresh_tank_list(host))
    _make_capsule_btn(irow, "下一缸 ▶", "eye", Style.OCEAN_BLUE, false, func(): host.tank_session.step_tank(1))
    _inspect_title_lbl = label(irow, "", 12)
    _inspect_title_lbl.add_theme_color_override("font_color", Style.INK)
    _inspect_title_lbl.custom_minimum_size.x = 110
    _inspect_base_light_btn = _make_capsule_btn(irow, "底光: 关", "atmosphere", Style.GOLD, true, func():
        host.tank_session.toggle_current_base_light())
    _inspect_lights_btn = _make_capsule_btn(irow, "灯光 / 水质", "atmosphere", Style.TEAL, true, func():
        if is_instance_valid(observe_light_panel):
            observe_light_panel.visible = not observe_light_panel.visible
            _sync_observe_light_panel(host))
    _make_capsule_btn(irow, "巨幕全景", "camera_iso", Style.OCEAN_BLUE, false, func(): host.tank_session.set_inspection_mode("gallery"))
    _make_capsule_btn(irow, "水下仰视", "eye", Style.TEAL, false, func(): host.tank_session.set_inspection_mode("underwater"))
    _make_capsule_btn(irow, "下一条鱼", "fish", Style.CORAL, false, host.tank_session.next_fish)
    var stop_btn := Button.new()
    _stop_inspect_btn = stop_btn
    stop_btn.text = "返回大厅 (Esc)"
    stop_btn.focus_mode = Control.FOCUS_NONE
    stop_btn.pressed.connect(host.tank_session._stop_inspection)
    Style.cta_gold(stop_btn)
    irow.add_child(stop_btn)

    _build_tank_list_panel(host)
    _build_observe_light_panel(host)

func _build_tank_list_panel(host: Control) -> void:
    tank_list_panel = PanelContainer.new()
    tank_list_panel.anchor_left = 0.0
    tank_list_panel.anchor_right = 0.0
    tank_list_panel.anchor_top = 0.0
    tank_list_panel.anchor_bottom = 1.0
    tank_list_panel.offset_left = 14
    tank_list_panel.offset_right = 382
    tank_list_panel.offset_top = 86
    tank_list_panel.offset_bottom = -96
    tank_list_panel.add_theme_stylebox_override("panel", Style.dark_pod(14, 12, 12))
    tank_list_panel.hide()
    add_child(tank_list_panel)

    var col := VBoxContainer.new()
    col.add_theme_constant_override("separation", 8)
    tank_list_panel.add_child(col)

    var hdr := HBoxContainer.new()
    hdr.add_theme_constant_override("separation", 8)
    col.add_child(hdr)
    var title_lbl := label(hdr, "全馆展缸清单 · 快速观察", 15)
    title_lbl.add_theme_color_override("font_color", Color("#eaf6ff"))
    title_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    var close_btn := Button.new()
    close_btn.text = "收起"
    close_btn.focus_mode = Control.FOCUS_NONE
    close_btn.add_theme_font_size_override("font_size", 12)
    Style.style_dark_button(close_btn, Style.TEAL, 8, 8, 4)
    close_btn.pressed.connect(func():
        tank_list_panel.hide()
        if is_instance_valid(tank_list_button):
            tank_list_button.set_pressed_no_signal(false))
    hdr.add_child(close_btn)

    var hint_lbl := label(col, "点任意展缸右侧「观察」立即切近景；观察中可用 [ / ] 快速切缸", 11)
    hint_lbl.add_theme_color_override("font_color", Color("#9ec4da"))
    hint_lbl.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART

    var scroll := ScrollContainer.new()
    scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    col.add_child(scroll)

    tank_list_rows = VBoxContainer.new()
    tank_list_rows.add_theme_constant_override("separation", 6)
    tank_list_rows.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(tank_list_rows)

func _refresh_tank_list(host: Control) -> void:
    if not is_instance_valid(tank_list_rows):
        return
    var shells: Array[Dictionary] = host.tank_session.shell_rows()
    var cur_id: String = str(host.tank_session.inspection_tank_id) if host.tank_session.inspecting else ""
    var sig := cur_id + "|" + str(shells.size())
    for item in shells:
        var idata: Dictionary = item.row.data
        var iint: Dictionary = idata.get("interior", {})
        sig += "|%s:%s:%d:%d" % [
            str(idata.id),
            str(idata.get("name", "")),
            (iint.get("fish", []) as Array).size(),
            (iint.get("lights", []) as Array).size()
        ]
    if sig == _tank_list_digest and tank_list_rows.get_child_count() > 0:
        return
    _tank_list_digest = sig
    for ch in tank_list_rows.get_children():
        tank_list_rows.remove_child(ch)
        ch.queue_free()
    for si in shells.size():
        var data: Dictionary = shells[si].row.data
        var tid: String = str(data.id)
        var lvl := int(data.get("level", 0)) + 1
        var d: Dictionary = data.get("design", {})
        var w := float(d.get("width", 0.0))
        var dep := float(d.get("depth", 0.0))
        var h := float(d.get("height", 0.0))
        var fish_cnt: int = (data.get("interior", {}).get("fish", []) as Array).size()
        var light_cnt: int = (data.get("interior", {}).get("lights", []) as Array).size()
        var is_cur := (tid == cur_id)

        var card := PanelContainer.new()
        var bg := Color("#164b64") if is_cur else Color("#0e2534")
        var rim := Color("#4fd8f2") if is_cur else Color("#254a60")
        card.add_theme_stylebox_override("panel", Style.tactile_box(bg, rim, rim, 9, 8, 6, 1))
        tank_list_rows.add_child(card)

        var r := HBoxContainer.new()
        r.add_theme_constant_override("separation", 8)
        card.add_child(r)

        var info := VBoxContainer.new()
        info.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        info.add_theme_constant_override("separation", 2)
        r.add_child(info)

        var nm := Label.new()
        nm.text = "%02d. %s" % [si + 1, str(data.get("name", tid))]
        nm.clip_text = true
        nm.add_theme_font_size_override("font_size", 12)
        nm.add_theme_color_override("font_color", Color.WHITE if is_cur else Color("#e2f1fa"))
        info.add_child(nm)

        var meta := Label.new()
        meta.text = "%dF · %.1f×%.1f×%.1fm · %d 尾鱼 · %d 盏灯" % [lvl, w, dep, h, fish_cnt, light_cnt]
        meta.add_theme_font_size_override("font_size", 11)
        meta.add_theme_color_override("font_color", Color("#93d8ea") if is_cur else Color("#89aebf"))
        info.add_child(meta)

        var obs := Button.new()
        obs.text = "当前" if is_cur else "观察"
        obs.focus_mode = Control.FOCUS_NONE
        obs.add_theme_font_size_override("font_size", 12)
        if is_cur:
            Style.style_dark_button(obs, Style.TEAL, 8, 10, 5)
        else:
            Style.cta_gold(obs)
        obs.pressed.connect(func():
            host.tank_session.inspect_tank_by_id(tid)
            _refresh_tank_list(host))
        r.add_child(obs)

func _build_observe_light_panel(host: Control) -> void:
    observe_light_panel = PanelContainer.new()
    observe_light_panel.anchor_left = 1.0
    observe_light_panel.anchor_right = 1.0
    observe_light_panel.anchor_top = 0.0
    observe_light_panel.anchor_bottom = 1.0
    observe_light_panel.offset_left = -356
    observe_light_panel.offset_right = -14
    observe_light_panel.offset_top = 86
    observe_light_panel.offset_bottom = -96
    observe_light_panel.add_theme_stylebox_override("panel", Style.museum_card(14, 12, 12))
    observe_light_panel.hide()
    add_child(observe_light_panel)

    var col := VBoxContainer.new()
    col.add_theme_constant_override("separation", 8)
    observe_light_panel.add_child(col)

    var hdr := HBoxContainer.new()
    hdr.add_theme_constant_override("separation", 8)
    col.add_child(hdr)
    var title_lbl := label(hdr, "缸内灯光与真实水质", 14)
    title_lbl.add_theme_color_override("font_color", Style.INK)
    title_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    var close_btn := Button.new()
    close_btn.text = "收起"
    close_btn.focus_mode = Control.FOCUS_NONE
    close_btn.add_theme_font_size_override("font_size", 12)
    Style.primary(close_btn)
    close_btn.pressed.connect(func():
        observe_light_panel.hide()
        if is_instance_valid(_inspect_lights_btn):
            _inspect_lights_btn.set_pressed_no_signal(false))
    hdr.add_child(close_btn)

    var sub_row := HBoxContainer.new()
    sub_row.add_theme_constant_override("separation", 6)
    col.add_child(sub_row)
    var sub_grp := ButtonGroup.new()
    for spec in [["独立灯光", "lights"], ["真实水质 · 背板", "water"]]:
        var sb := Button.new()
        sb.text = spec[0]
        sb.toggle_mode = true
        sb.button_group = sub_grp
        sb.focus_mode = Control.FOCUS_NONE
        sb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        sb.add_theme_font_size_override("font_size", 12)
        var smode: String = spec[1]
        sb.button_pressed = (smode == _observe_sub_mode)
        sb.pressed.connect(func():
            _observe_sub_mode = smode
            _sync_observe_light_panel(host))
        sub_row.add_child(sb)

    var scroll := ScrollContainer.new()
    scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    col.add_child(scroll)

    var content_box := VBoxContainer.new()
    content_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    scroll.add_child(content_box)

    observe_light_editor = preload("../tank_design/ShellLightPanel.gd").new()
    observe_light_editor.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    observe_light_editor.setup(host.tank_session.light_proxy, null)
    content_box.add_child(observe_light_editor)

    var finished_cls := preload("../tank_design/FinishedShell.gd")
    _observe_substrate_box = VBoxContainer.new()
    _observe_substrate_box.visible = false
    _observe_substrate_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _observe_substrate_box.add_theme_constant_override("separation", 5)
    var sub_lbl := label(_observe_substrate_box, "底床沙种（实时切换 · 含白沙与新海洋沙种）", 12)
    sub_lbl.add_theme_color_override("font_color", Style.INK)
    var sub_grid := GridContainer.new()
    sub_grid.columns = 2
    sub_grid.add_theme_constant_override("h_separation", 5)
    sub_grid.add_theme_constant_override("v_separation", 5)
    sub_grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _observe_substrate_box.add_child(sub_grid)
    _observe_substrate_btns.clear()
    for sid in finished_cls.BEDS:
        var sb := Button.new()
        sb.text = str(finished_cls.BEDS[sid][0])
        sb.toggle_mode = true
        sb.focus_mode = Control.FOCUS_NONE
        sb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        sb.add_theme_font_size_override("font_size", 11)
        var bed_id: String = str(sid)
        sb.pressed.connect(func():
            var row: Dictionary = host.tank_session.current_tank_row()
            if row.is_empty(): return
            var cur_bed: Dictionary = row.data.get("interior", {})
            var patch: Dictionary = {"substrate": bed_id}
            if bed_id == "bare":
                patch["depth_cm"] = 0
                patch["heights"] = []
            elif int(cur_bed.get("depth_cm", 0)) <= 0:
                patch["depth_cm"] = 12
            host.tank_session.update_current_tank_bed(patch, true))
        sub_grid.add_child(sb)
        _observe_substrate_btns[bed_id] = sb
    content_box.add_child(_observe_substrate_box)

    var water_profile_cls := preload("../TankWaterProfile.gd")
    observe_water_editor = preload("../TankWaterPanel.gd").new()
    observe_water_editor.embedded = true
    observe_water_editor.visible = false
    observe_water_editor.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    observe_water_editor.changed.connect(func(key: String, val: Variant):
        var row: Dictionary = host.tank_session.current_tank_row()
        if row.is_empty(): return
        var cfg: Dictionary = water_profile_cls.from_shell_interior(row.data.get("interior", {}))
        cfg[key] = val
        host.tank_session.update_current_tank_bed({"water": cfg}, true))
    observe_water_editor.preset_selected.connect(func(idx: int):
        var row: Dictionary = host.tank_session.current_tank_row()
        if row.is_empty(): return
        var cur: Dictionary = water_profile_cls.from_shell_interior(row.data.get("interior", {}))
        var cfg: Dictionary = water_profile_cls.apply_preset_to(cur, idx)
        host.tank_session.update_current_tank_bed({"water": cfg}, true))
    content_box.add_child(observe_water_editor)

func _sync_observe_light_panel(host: Control) -> void:
    if not is_instance_valid(observe_light_panel) or not is_instance_valid(observe_light_editor):
        return
    if not host.tank_session.inspecting:
        observe_light_panel.hide()
        if is_instance_valid(_inspect_lights_btn):
            _inspect_lights_btn.set_pressed_no_signal(false)
        return
    if is_instance_valid(_inspect_lights_btn):
        _inspect_lights_btn.set_pressed_no_signal(observe_light_panel.visible)
    if observe_light_panel.visible:
        observe_light_editor.visible = (_observe_sub_mode == "lights")
        if is_instance_valid(_observe_substrate_box):
            _observe_substrate_box.visible = (_observe_sub_mode == "water")
        if is_instance_valid(observe_water_editor):
            observe_water_editor.visible = (_observe_sub_mode == "water")
        var row: Dictionary = host.tank_session.current_tank_row()
        if not row.is_empty():
            var tid := str(row.data.id)
            if tid != _observe_light_tank_id:
                _observe_light_tank_id = tid
                observe_light_editor.selected_index = -1
            var bed: Dictionary = row.data.get("interior", {})
            observe_light_editor.sync(bed)
            if is_instance_valid(_observe_substrate_box) and _observe_substrate_box.visible:
                var cur_sub := str(bed.get("substrate", "fine_sand"))
                for sid in _observe_substrate_btns:
                    var btn: Button = _observe_substrate_btns[sid]
                    if is_instance_valid(btn):
                        btn.set_pressed_no_signal(sid == cur_sub)
            if is_instance_valid(observe_water_editor) and observe_water_editor.visible:
                var water_profile_cls := preload("../TankWaterProfile.gd")
                observe_water_editor.bind(water_profile_cls.from_shell_interior(bed), "")

func _make_capsule_btn(parent: Control, caption: String, icon_id: String, accent: Color, is_toggle: bool, action: Callable) -> Button:
    var b := Button.new()
    b.text = caption
    b.icon = Icons.get_icon(icon_id, 1)
    b.expand_icon = false
    b.focus_mode = Control.FOCUS_NONE
    b.toggle_mode = is_toggle
    b.add_theme_font_size_override("font_size", 13)
    b.add_theme_constant_override("h_separation", 5)
    Style.style_capsule_chip(b, accent, 10, 5)
    b.pressed.connect(action)
    parent.add_child(b)
    _capsule_btns.append({"btn": b, "accent": accent})
    return b

func apply_theme_style() -> void:
    var p := Style.pal()
    theme = Style.create()
    for row in _medallions:
        if is_instance_valid(row.btn):
            Style.style_round_medallion(row.btn, row.accent)
    if is_instance_valid(_shield_panel):
        _shield_panel.add_theme_stylebox_override("panel", Style.tactile_box(p.shield_bg, p.shield_rim, p.shield_lip, mini(14, int(p.r_card)), 12, 6, int(p.lip_px), 8))
    if is_instance_valid(_shield_top_lbl):
        _shield_top_lbl.add_theme_color_override("font_color", p.shield_title)
    if is_instance_valid(shield_count_label):
        shield_count_label.add_theme_color_override("font_color", p.shield_sub)
    if is_instance_valid(_crest_panel):
        _crest_panel.add_theme_stylebox_override("panel", Style.museum_card(int(p.r_card), 12, 6))
    if is_instance_valid(parcel_label):
        parcel_label.add_theme_color_override("font_color", p.ink)
    if is_instance_valid(mode_pill):
        mode_pill.add_theme_stylebox_override("panel", Style.pill(p.primary, p.glow, 8, 1))
    if is_instance_valid(mode_pill_label):
        mode_pill_label.add_theme_color_override("font_color", p.primary_text)
    if is_instance_valid(mode_button):
        Style.cta_gold(mode_button)
    if is_instance_valid(_wave_bg):
        _wave_bg.queue_redraw()
    if is_instance_valid(floor_label):
        floor_label.add_theme_color_override("font_color", p.bar_accent)
    for row in _wave_chips:
        if is_instance_valid(row.btn):
            Style.style_wave_chip(row.btn, row.accent)
    for cap in _dock_caps:
        if is_instance_valid(cap):
            cap.add_theme_stylebox_override("panel", Style.white_capsule_shell(6, 3))
    for row in _capsule_btns:
        if is_instance_valid(row.btn):
            Style.style_capsule_chip(row.btn, row.accent, 10, 5)
    if is_instance_valid(_new_tank_btn):
        Style.cta_gold(_new_tank_btn)
    if is_instance_valid(walk_observe_pod):
        walk_observe_pod.add_theme_stylebox_override("panel", Style.white_capsule_shell(8, 5))
    if is_instance_valid(walk_observe):
        Style.cta_gold(walk_observe)
    if is_instance_valid(inspection_tools):
        inspection_tools.add_theme_stylebox_override("panel", Style.white_capsule_shell(10, 6))
    if is_instance_valid(_stop_inspect_btn):
        Style.cta_gold(_stop_inspect_btn)
    if is_instance_valid(settings):
        settings.theme = theme
        settings.add_theme_stylebox_override("panel", theme.get_stylebox("panel", "PanelContainer"))
    if architecture_ui != null:
        if is_instance_valid(architecture_ui.region_panel):
            architecture_ui.region_panel.theme = theme
            architecture_ui.region_panel.add_theme_stylebox_override("panel", theme.get_stylebox("panel", "PanelContainer"))
        if is_instance_valid(architecture_ui.tool_panel):
            architecture_ui.tool_panel.theme = theme
            architecture_ui.tool_panel.add_theme_stylebox_override("panel", theme.get_stylebox("panel", "PanelContainer"))
    for row in _swatch_cards:
        if is_instance_valid(row.btn):
            var r: int = mini(9, int(p.r_btn))
            row.btn.add_theme_stylebox_override("normal", Style.tactile_box(p.card_inner, p.border, p.lip, r, 0, 0, int(p.lip_px)))
            row.btn.add_theme_stylebox_override("hover", Style.tactile_box(p.btn_hover, p.cta, p.cta_dark, r, 0, 0, int(p.lip_px)))
            row.btn.add_theme_stylebox_override("pressed", Style.tactile_box(p.primary, p.glow, p.primary_dark, r, 0, 0, int(p.lip_px)))
            row.btn.add_theme_stylebox_override("hover_pressed", Style.tactile_box(p.primary, p.glow, p.primary_dark, r, 0, 0, int(p.lip_px)))
            if is_instance_valid(row.txt):
                row.txt.add_theme_color_override("font_color", p.primary_text if row.btn.button_pressed else p.ink)

func _sync_dock_highlight(host: Control) -> void:
    if host.build_editor == null or host.build_editor.palette == null: return
    var pal = host.build_editor.palette
    var active_cat: String = pal.tabs.get_tab_title(pal.tabs.current_tab) if pal.tabs.tab_count > 0 else "全部"
    for cat in dock_buttons:
        var btn: Button = dock_buttons[cat]
        btn.set_pressed_no_signal(catalog_open and cat == active_cat)
    if is_instance_valid(venue_settings_btn):
        venue_settings_btn.set_pressed_no_signal(is_instance_valid(settings) and settings.visible)
    var cur_tool: String = host.editor.pending_kind if host.editor != null else ""
    for tk in quick_tool_buttons:
        var qb: Button = quick_tool_buttons[tk]
        var on := false
        if tk == "finish_brush": on = cur_tool in ["finish", "finish_brush", "finish_brush_erase", "finish_erase"]
        elif tk == "parcel": on = cur_tool in ["parcel", "parcel_erase"]
        elif tk == "wall": on = cur_tool in ["wall", "column"]
        else: on = cur_tool == tk
        qb.set_pressed_no_signal(on)

func _make_swatch_card(parent: Control, caption: String, tex_path: String, card_size: Vector2, action: Callable) -> Button:
    var b := Button.new()
    b.custom_minimum_size = card_size
    b.toggle_mode = true
    b.focus_mode = Control.FOCUS_NONE
    b.clip_contents = true
    var normal_sb := Style.tactile_box(Style.CARD_INNER, Style.SAND_BORDER, Style.SAND_LIP, 9, 0, 0, 3)
    var hover_sb := Style.tactile_box(Color("#fffaf0"), Style.GOLD, Style.GOLD_DARK, 9, 0, 0, 3)
    var pressed_sb := Style.tactile_box(Style.TEAL, Style.CYAN_GLOW, Style.TEAL_DARK, 9, 0, 0, 3)
    b.add_theme_stylebox_override("normal", normal_sb)
    b.add_theme_stylebox_override("hover", hover_sb)
    b.add_theme_stylebox_override("pressed", pressed_sb)
    b.add_theme_stylebox_override("hover_pressed", pressed_sb)

    var vbox := VBoxContainer.new()
    vbox.mouse_filter = Control.MOUSE_FILTER_IGNORE
    vbox.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    vbox.offset_left = 4; vbox.offset_right = -4; vbox.offset_top = 4; vbox.offset_bottom = -4
    vbox.add_theme_constant_override("separation", 3)
    b.add_child(vbox)

    var pic := TextureRect.new()
    pic.texture = load(tex_path)
    pic.size_flags_vertical = Control.SIZE_EXPAND_FILL
    pic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
    pic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
    pic.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    pic.mouse_filter = Control.MOUSE_FILTER_IGNORE
    vbox.add_child(pic)

    var txt := Label.new()
    txt.text = caption
    txt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    txt.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    txt.add_theme_font_size_override("font_size", 11)
    txt.add_theme_color_override("font_color", Style.pal().ink)
    txt.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _swatch_cards.append({"btn": b, "txt": txt})
    vbox.add_child(txt)
    b.set_meta("swatch_txt", txt)
    b.toggled.connect(func(on: bool):
        txt.add_theme_color_override("font_color", Color.WHITE if on else Style.INK))

    b.pressed.connect(action)
    parent.add_child(b)
    return b

func _build_settings(host: Control) -> void:
    settings = PanelContainer.new()
    settings.position = Vector2(18, 92)
    settings.custom_minimum_size = Vector2(394, 0)
    settings.z_index = 4
    add_child(settings)
    settings.hide()
    var outer := VBoxContainer.new()
    outer.add_theme_constant_override("separation", 8)
    settings.add_child(outer)

    var head := PanelContainer.new()
    head.add_theme_stylebox_override("panel", Style.ribbon(Style.CURATOR_HEAD, 11))
    outer.add_child(head)
    var hrow := HBoxContainer.new()
    hrow.add_theme_constant_override("separation", 8)
    head.add_child(hrow)
    var gicon := TextureRect.new()
    gicon.texture = Icons.get_icon("settings", 1)
    gicon.custom_minimum_size = Vector2(20, 20)
    gicon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    gicon.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    hrow.add_child(gicon)
    var htitle := label(hrow, "场馆风格与氛围总控", 16)
    htitle.add_theme_color_override("font_color", Color("#fffbf0"))
    htitle.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    var close_x := _dark_icon_button(hrow, "收起", "all", settings.hide, Style.GOLD)
    close_x.icon = null

    # Two Point Museum 3-tab curator drawer: 主题与墙面 / 全馆地面 / 光影与游客 (zero endless scrolling!)
    var tabs := TabContainer.new()
    tabs.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    tabs.add_theme_stylebox_override("panel", Style.box(Style.PAPER, Style.SAND_BORDER, 10, 6, 8))
    tabs.add_theme_stylebox_override("tab_selected", Style.tactile_box(Style.GOLD, Color("#ffe394"), Style.GOLD_DARK, 9, 10, 5, 3))
    tabs.add_theme_stylebox_override("tab_unselected", Style.tactile_box(Style.SANDSTONE, Style.SAND_BORDER, Style.SAND_LIP, 9, 10, 5, 2))
    tabs.add_theme_color_override("font_selected_color", Color("#1a2226"))
    tabs.add_theme_color_override("font_unselected_color", Style.MUTED)
    tabs.add_theme_color_override("font_hovered_color", Style.INK)
    tabs.add_theme_font_size_override("font_size", 13)
    outer.add_child(tabs)

    var tab_walls_scroll := ScrollContainer.new()
    tab_walls_scroll.name = "主题与墙面"
    tab_walls_scroll.custom_minimum_size = Vector2(364, 490)
    tab_walls_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    tabs.add_child(tab_walls_scroll)
    var body_walls := VBoxContainer.new()
    body_walls.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body_walls.add_theme_constant_override("separation", 8)
    tab_walls_scroll.add_child(body_walls)

    var tab_floor_scroll := ScrollContainer.new()
    tab_floor_scroll.name = "全馆地面"
    tab_floor_scroll.custom_minimum_size = Vector2(364, 490)
    tab_floor_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    tabs.add_child(tab_floor_scroll)
    var body_floor := VBoxContainer.new()
    body_floor.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body_floor.add_theme_constant_override("separation", 8)
    tab_floor_scroll.add_child(body_floor)

    var tab_atmo_scroll := ScrollContainer.new()
    tab_atmo_scroll.name = "光影与游客"
    tab_atmo_scroll.custom_minimum_size = Vector2(364, 490)
    tab_atmo_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    tabs.add_child(tab_atmo_scroll)
    var body_atmo := VBoxContainer.new()
    body_atmo.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body_atmo.add_theme_constant_override("separation", 8)
    tab_atmo_scroll.add_child(body_atmo)

    # 0. One-Click Flagship Hall Themes (Atomic Floor + Wall + Lighting + Reflections!)
    var thead := HBoxContainer.new()
    body_walls.add_child(thead)
    var tlbl := label(thead, "一键展馆主题（整套材质 + 光影）", 14)
    tlbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL

    theme_card_buttons.clear()
    var tgrid := GridContainer.new()
    tgrid.columns = 2
    tgrid.add_theme_constant_override("h_separation", 6)
    tgrid.add_theme_constant_override("v_separation", 6)
    body_walls.add_child(tgrid)
    var lighting_cls_top = preload("../HallLighting.gd")
    for preset in lighting_cls_top.HALL_THEME_PRESETS:
        var p_copy: Dictionary = preset
        var tbtn := _make_swatch_card(tgrid, str(p_copy.name), str(p_copy.tex), Vector2(170, 68), func():
            if panel_sync: return
            host._execute_build("hall_theme", {
                "base_floor_finish": int(p_copy.base_floor_finish),
                "wall_finish": int(p_copy.wall_finish),
                "exterior_wall": (p_copy.exterior_wall as Dictionary).duplicate(true),
                "hall_atmosphere": (p_copy.hall_atmosphere as Dictionary).duplicate(true),
            }))
        tbtn.tooltip_text = str(p_copy.desc)
        theme_card_buttons.append({"btn": tbtn, "id": str(p_copy.id)})

    body_walls.add_child(HSeparator.new())

    # 2. Unified Wall Swatch Grid (Museum + Plain all in ONE clean picker!)
    var whead := HBoxContainer.new()
    body_walls.add_child(whead)
    var wlbl := label(whead, "全馆墙面", 14)
    wlbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    var wbuild := button(whead, "建造隔墙与立柱…", func():
        settings.hide(); catalog_open = true; host.editor._set_tool(""); host.build_editor.palette.show_category("墙和柱"))
    wbuild.add_theme_font_size_override("font_size", 12)

    wall_swatch_buttons.clear()
    var wgrid := GridContainer.new()
    wgrid.columns = 3
    wgrid.add_theme_constant_override("h_separation", 6)
    wgrid.add_theme_constant_override("v_separation", 6)
    body_walls.add_child(wgrid)
    for spec in UNIFIED_WALL_SPECS:
        var s_copy: Dictionary = spec
        var btn := _make_swatch_card(wgrid, str(s_copy.label), str(s_copy.tex), Vector2(111, 66), func():
            if panel_sync: return
            var ext_patch: Dictionary = {"profile": str(s_copy.profile)}
            if s_copy.has("theme"):
                ext_patch["theme"] = str(s_copy.theme)
            if s_copy.has("rock_finish"):
                ext_patch["finish"] = int(s_copy.rock_finish)
            if not host._execute_build("exterior", {"patch": ext_patch, "wall_finish": int(s_copy.wall_finish)}):
                host._sync_panel())
        wall_swatch_buttons.append({"btn": btn, "spec": s_copy})

    _build_exterior_settings(body_walls, host)

    # 1. Unified Floor Swatch Grid (Tab 2)
    var fhead := HBoxContainer.new()
    body_floor.add_child(fhead)
    var flbl := label(fhead, "全馆基础地面（12 种丝滑石/木材质）", 14)
    flbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    var fbrush := button(fhead, "自由刷涂…", func():
        settings.hide(); catalog_open = false; host.build_editor.choose("finish_brush"))
    fbrush.add_theme_font_size_override("font_size", 12)
    Style.primary(fbrush)

    floor_swatch_buttons.clear()
    var fgrid := GridContainer.new()
    fgrid.columns = 3
    fgrid.add_theme_constant_override("h_separation", 6)
    fgrid.add_theme_constant_override("v_separation", 6)
    body_floor.add_child(fgrid)
    for spec in UNIFIED_FLOOR_SPECS:
        var fin_id: int = int(spec.finish)
        var btn := _make_swatch_card(fgrid, str(spec.label), str(spec.tex), Vector2(111, 68), func():
            if panel_sync: return
            host._execute_build("style", {"key": "base_floor_finish", "value": fin_id}))
        floor_swatch_buttons.append({"btn": btn, "finish": fin_id})

    # 3. Atmosphere & Visitors (Tab 3)
    _build_atmosphere_settings(body_atmo, host)

    var visitors := HBoxContainer.new()
    body_atmo.add_child(visitors)
    var vlbl := label(visitors, "预览游客人数", 14)
    vlbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    visitor_spin = SpinBox.new()
    visitor_spin.max_value = 200
    visitor_spin.value = 24
    visitors.add_child(visitor_spin)
    visitor_spin.value_changed.connect(func(v): if is_instance_valid(host.visitor_crowd): host.visitor_crowd.set_visitor_count(int(v)))
    button(visitors, "清零", func(): visitor_spin.value = 0)

func _build_exterior_settings(body: VBoxContainer, host: Control) -> void:
    # Shown ONLY when a 3D rock wall is selected; keeps exterior_controls intact for QA & rock sculpting.
    exterior_fields = VBoxContainer.new()
    exterior_fields.add_theme_constant_override("separation", 4)
    body.add_child(exterior_fields)
    var rtitle := label(exterior_fields, "岩壁起伏微调", 13)
    rtitle.add_theme_color_override("font_color", Style.MUTED)
    for spec in [["depth", "凸出厚度", .1, 1.2, .05], ["relief", "起伏程度", 0, 1, .05], ["size", "岩块大小", .6, 2, .1]]:
        var line := HBoxContainer.new()
        exterior_fields.add_child(line)
        var title := label(line, spec[1], 13)
        title.custom_minimum_size.x = 76
        var slider := HSlider.new()
        slider.min_value = spec[2]
        slider.max_value = spec[3]
        slider.step = spec[4]
        slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        slider.custom_minimum_size = Vector2(140, 22)
        line.add_child(slider)
        var number := label(line, "", 13)
        number.custom_minimum_size.x = 54
        number.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
        exterior_controls[spec[0]] = {"slider": slider, "label": number}
        slider.drag_started.connect(func(): exterior_dragging = true; exterior_remembered = false)
        slider.drag_ended.connect(func(_changed): exterior_dragging = false; exterior_remembered = false)
        slider.value_changed.connect(func(value): _patch_exterior(host, {spec[0]: value}))
    var note := label(exterior_fields, "岩壁凸出会占用馆内空间，游客自动绕开。", 12)
    note.add_theme_color_override("font_color", Style.MUTED)

func _patch_exterior(host: Control, fields: Dictionary) -> void:
    if panel_sync: return
    if host._execute_build("exterior", {"patch": fields}, not exterior_dragging or not exterior_remembered):
        if exterior_dragging: exterior_remembered = true
    else: host._sync_panel()

func _make_atmo_slider_row(parent: Control, title_text: String, mn: float, mx: float, step: float, host: Control, on_change: Callable) -> Dictionary:
    var line := HBoxContainer.new()
    line.add_theme_constant_override("separation", 6)
    parent.add_child(line)
    var lbl := label(line, title_text, 13)
    lbl.custom_minimum_size.x = 84
    var slider := HSlider.new()
    slider.min_value = mn
    slider.max_value = mx
    slider.step = step
    slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    slider.custom_minimum_size = Vector2(148, 22)
    slider.focus_mode = Control.FOCUS_NONE
    line.add_child(slider)
    var val_lbl := label(line, "", 13)
    val_lbl.custom_minimum_size.x = 58
    val_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
    slider.drag_started.connect(func(): atmosphere_dragging = true; atmosphere_remembered = false)
    slider.drag_ended.connect(func(_changed): atmosphere_dragging = false; atmosphere_remembered = false)
    slider.value_changed.connect(func(v: float): on_change.call(v, val_lbl, host))
    return {"slider": slider, "label": val_lbl}

func _build_atmosphere_settings(body: VBoxContainer, host: Control) -> void:
    var lighting_cls = preload("../HallLighting.gd")
    body.add_child(HSeparator.new())
    var row := HBoxContainer.new()
    body.add_child(row)
    var caption := label(row, "展厅灯效与氛围", 15)
    caption.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    atmosphere_picker = OptionButton.new()
    atmosphere_picker.focus_mode = Control.FOCUS_NONE
    for p in lighting_cls.LIGHTING_PRESETS:
        atmosphere_picker.add_item(p.name)
    atmosphere_picker.add_item("自定义")
    atmosphere_picker.set_item_disabled(lighting_cls.LIGHTING_PRESETS.size(), true)
    row.add_child(atmosphere_picker)
    atmosphere_picker.item_selected.connect(func(index: int):
        if panel_sync or index < 0 or index >= lighting_cls.LIGHTING_PRESETS.size():
            return
        var p: Dictionary = lighting_cls.LIGHTING_PRESETS[index]
        _patch_atmosphere(host, {
            "theme": str(p.theme),
            "theater_darkness": float(p.theater_darkness),
            "light_temp": float(p.light_temp),
            "floor_gloss": float(p.floor_gloss),
            "tank_spill": float(p.tank_spill),
            "outdoor_visible": bool(p.outdoor_visible),
            "wall_wash_mode": str(p.wall_wash_mode),
            "glow_enabled": bool(p.glow_enabled),
            "glow_intensity": float(p.glow_intensity),
        }))

    atmosphere_advanced_toggle = Button.new()
    atmosphere_advanced_toggle.text = "自由调光与材质光泽 ▾"
    atmosphere_advanced_toggle.toggle_mode = true
    atmosphere_advanced_toggle.button_pressed = true
    atmosphere_advanced_toggle.focus_mode = Control.FOCUS_NONE
    atmosphere_advanced_toggle.alignment = HORIZONTAL_ALIGNMENT_LEFT
    body.add_child(atmosphere_advanced_toggle)

    atmosphere_fields = VBoxContainer.new()
    atmosphere_fields.add_theme_constant_override("separation", 6)
    atmosphere_fields.show()
    body.add_child(atmosphere_fields)
    atmosphere_advanced_toggle.toggled.connect(func(open: bool):
        atmosphere_fields.visible = open
        atmosphere_advanced_toggle.text = "自由调光与材质光泽 ▾" if open else "自由调光与材质光泽 ▸")

    var r_dark := _make_atmo_slider_row(atmosphere_fields, "展馆明暗", 0.0, 1.0, 0.02, host, func(v: float, vl: Label, h: Control):
        vl.text = "%d%%" % roundi(v * 100.0)
        _patch_atmosphere(h, {"theater_darkness": v}))
    atmosphere_darkness_slider = r_dark.slider
    atmosphere_darkness_label = r_dark.label

    var r_temp := _make_atmo_slider_row(atmosphere_fields, "灯光色温", -1.0, 1.0, 0.04, host, func(v: float, vl: Label, h: Control):
        vl.text = _format_light_temp(v)
        _patch_atmosphere(h, {"light_temp": v}))
    atmosphere_temp_slider = r_temp.slider
    atmosphere_temp_label = r_temp.label

    var r_gloss := _make_atmo_slider_row(atmosphere_fields, "地面光泽", 0.0, 1.0, 0.02, host, func(v: float, vl: Label, h: Control):
        vl.text = "%d%%" % roundi(v * 100.0)
        _patch_atmosphere(h, {"floor_gloss": v}))
    atmosphere_gloss_slider = r_gloss.slider
    atmosphere_gloss_label = r_gloss.label

    var r_spill := _make_atmo_slider_row(atmosphere_fields, "缸光映照", 0.0, 1.5, 0.04, host, func(v: float, vl: Label, h: Control):
        vl.text = "%d%%" % roundi(v * 100.0)
        _patch_atmosphere(h, {"tank_spill": v}))
    atmosphere_spill_slider = r_spill.slider
    atmosphere_spill_label = r_spill.label

    var wash_row := HBoxContainer.new()
    wash_row.add_theme_constant_override("separation", 4)
    atmosphere_fields.add_child(wash_row)
    var wlbl := label(wash_row, "洗墙射灯", 13)
    wlbl.custom_minimum_size.x = 84
    atmosphere_wash_btns.clear()
    for wspec in [["auto", "跟随"], ["warm", "暖金"], ["cool", "深海蓝"], ["off", "关闭"]]:
        var wid: String = str(wspec[0])
        var wb := Button.new()
        wb.text = str(wspec[1])
        wb.toggle_mode = true
        wb.focus_mode = Control.FOCUS_NONE
        wb.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        wb.add_theme_font_size_override("font_size", 12)
        wb.pressed.connect(func():
            if panel_sync: return
            _patch_atmosphere(host, {"wall_wash_mode": wid}))
        wash_row.add_child(wb)
        atmosphere_wash_btns[wid] = wb

    atmosphere_outdoor_box = CheckBox.new()
    atmosphere_outdoor_box.text = "显示窗外海滨广场与海面"
    atmosphere_outdoor_box.focus_mode = Control.FOCUS_NONE
    atmosphere_outdoor_box.add_theme_font_size_override("font_size", 13)
    atmosphere_outdoor_box.add_theme_color_override("font_pressed_color", Style.TEAL_DARK)
    atmosphere_outdoor_box.add_theme_color_override("font_hover_pressed_color", Style.TEAL)
    atmosphere_fields.add_child(atmosphere_outdoor_box)
    atmosphere_outdoor_box.toggled.connect(func(v: bool):
        _patch_atmosphere(host, {"outdoor_visible": v}))

    atmosphere_glow_box = CheckBox.new()
    atmosphere_glow_box.text = "开启柔和光晕"
    atmosphere_glow_box.focus_mode = Control.FOCUS_NONE
    atmosphere_glow_box.add_theme_font_size_override("font_size", 13)
    atmosphere_glow_box.add_theme_color_override("font_pressed_color", Style.TEAL_DARK)
    atmosphere_glow_box.add_theme_color_override("font_hover_pressed_color", Style.TEAL)
    atmosphere_fields.add_child(atmosphere_glow_box)
    atmosphere_glow_box.toggled.connect(func(v: bool):
        _patch_atmosphere(host, {"glow_enabled": v}))

    var r_glow := _make_atmo_slider_row(atmosphere_fields, "光晕强度", 0.0, 1.0, 0.02, host, func(v: float, vl: Label, h: Control):
        vl.text = "%d%%" % roundi(v * 100.0)
        _patch_atmosphere(h, {"glow_intensity": v}))
    atmosphere_glow_slider = r_glow.slider
    atmosphere_glow_label = r_glow.label

    var atmo_note := label(atmosphere_fields, "可先点选模板打底，再自由拉动各项滑块组合专属展厅光影。", 12)
    atmo_note.add_theme_color_override("font_color", Style.MUTED)
    body.add_child(HSeparator.new())

func _format_light_temp(v: float) -> String:
    if v <= -0.15:
        return "冷 %d" % roundi(absf(v) * 100.0)
    if v >= 0.15:
        return "暖 %d" % roundi(v * 100.0)
    return "自然白"

func _patch_atmosphere(host: Control, fields: Dictionary) -> void:
    if panel_sync: return
    var merged := fields.duplicate(true)
    if not merged.has("theme"):
        merged["theme"] = "custom"
    if host._execute_build("atmosphere", {"patch": merged}, not atmosphere_dragging or not atmosphere_remembered):
        if atmosphere_dragging: atmosphere_remembered = true
    else: host._sync_panel()

func _build_object_actions(host: Control) -> void:
    side = PanelContainer.new()
    add_child(side)
    side.size.x = 390
    var body := VBoxContainer.new()
    side.add_child(body)
    body.add_theme_constant_override("separation", 9)
    var actions := HBoxContainer.new()
    body.add_child(actions)
    button(actions, "左转", func(): host.editor._rotate_selected(-1))
    button(actions, "右转", func(): host.editor._rotate_selected(1))
    var dup_btn := button(actions, "复制", host.editor._duplicate_selected)
    dup_btn.icon = Icons.get_icon("duplicate", 1)
    var del_btn := button(actions, "删除", host.editor._delete_selected)
    Style.danger(del_btn)
    size_row = HBoxContainer.new()
    body.add_child(size_row)
    size_caption = label(size_row, "缩放倍率")
    size_caption.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    size_spin = SpinBox.new()
    size_row.add_child(size_spin)
    size_spin.value_changed.connect(func(v): if not panel_sync: host.editor._resize_selected(v))

func sync_camera_projection(is_persp: bool) -> void:
    if is_instance_valid(projection_button):
        projection_button.set_pressed_no_signal(is_persp)
        projection_button.text = "透视" if is_persp else "正交"

func sync(host: Control) -> void:
    if not is_instance_valid(side): return
    panel_sync = true
    var state_snap: Dictionary = host._state()
    var lighting_cls = preload("../HallLighting.gd")
    var atmo_top: Dictionary = lighting_cls.normalized_atmosphere(state_snap.get("hall_atmosphere", {}))
    var active_tid: String = str(atmo_top.get("theme", ""))
    var ext_cls = preload("HallExteriorWall.gd")
    var exterior: Dictionary = ext_cls.settings(state_snap)
    var ext_prof: String = str(exterior.profile)
    var ext_theme: String = ext_cls.theme(state_snap)
    var wf: int = int(state_snap.get("wall_finish", 0))
    var bff: int = int(state_snap.get("base_floor_finish", -1))
    for item in theme_card_buttons:
        var tb: Button = item.btn
        var matched_preset: Dictionary = {}
        for p in lighting_cls.HALL_THEME_PRESETS:
            if str(p.id) == str(item.id):
                matched_preset = p; break
        var is_exact := str(item.id) == active_tid
        if is_exact and not matched_preset.is_empty():
            var p_ext: Dictionary = matched_preset.get("exterior_wall", {})
            is_exact = int(matched_preset.get("base_floor_finish", -1)) == bff \
                and str(p_ext.get("profile", "")) == ext_prof \
                and str(p_ext.get("theme", ext_theme)) == ext_theme
        tb.set_pressed_no_signal(is_exact)
        if tb.has_meta("swatch_txt"): (tb.get_meta("swatch_txt") as Label).add_theme_color_override("font_color", Color.WHITE if is_exact else Style.INK)
    for item in floor_swatch_buttons:
        var fb: Button = item.btn
        var f_on: bool = int(item.finish) == bff
        fb.set_pressed_no_signal(f_on)
        if fb.has_meta("swatch_txt"): (fb.get_meta("swatch_txt") as Label).add_theme_color_override("font_color", Color.WHITE if f_on else Style.INK)
    for item in wall_swatch_buttons:
        var wb: Button = item.btn
        var sp: Dictionary = item.spec
        var active := false
        if str(sp.profile) == ext_prof:
            if ext_prof in ["museum", "modern", "smooth_gallery", "smooth_sumida", "smooth_abyss"]:
                active = str(sp.get("theme", "")) == ext_theme
            elif ext_prof in ["smooth_coastal", "coastal", "acnh"]:
                active = true
            elif ext_prof == "rock":
                active = int(sp.get("rock_finish", -1)) == int(exterior.finish)
            else:
                active = int(sp.get("wall_finish", -1)) == wf
        wb.set_pressed_no_signal(active)
        if wb.has_meta("swatch_txt"): (wb.get_meta("swatch_txt") as Label).add_theme_color_override("font_color", Color.WHITE if active else Style.INK)
    if is_instance_valid(host.editor_camera):
        sync_camera_projection(host.editor_camera.projection == Camera3D.PROJECTION_PERSPECTIVE)
    exterior_fields.visible = ext_prof == "rock"
    for key in exterior_controls:
        exterior_controls[key].slider.set_value_no_signal(float(exterior[key]))
        exterior_controls[key].label.text = "%.2f%s" % [exterior[key], "" if key == "relief" else " m"]
    var atmo: Dictionary = lighting_cls.normalized_atmosphere(state_snap.get("hall_atmosphere", {}))
    var matched_atmo := -1
    var cur_tid := str(atmo.get("theme", ""))
    for i in lighting_cls.LIGHTING_PRESETS.size():
        var p: Dictionary = lighting_cls.LIGHTING_PRESETS[i]
        if cur_tid == str(p.theme):
            matched_atmo = i
            break
    atmosphere_picker.select(matched_atmo if matched_atmo >= 0 else lighting_cls.LIGHTING_PRESETS.size())
    atmosphere_darkness_slider.set_value_no_signal(float(atmo.theater_darkness))
    atmosphere_darkness_label.text = "%d%%" % roundi(float(atmo.theater_darkness) * 100.0)
    atmosphere_temp_slider.set_value_no_signal(float(atmo.light_temp))
    atmosphere_temp_label.text = _format_light_temp(float(atmo.light_temp))
    atmosphere_gloss_slider.set_value_no_signal(float(atmo.floor_gloss))
    atmosphere_gloss_label.text = "%d%%" % roundi(float(atmo.floor_gloss) * 100.0)
    atmosphere_spill_slider.set_value_no_signal(float(atmo.tank_spill))
    atmosphere_spill_label.text = "%d%%" % roundi(float(atmo.tank_spill) * 100.0)
    var cur_wash := str(atmo.get("wall_wash_mode", "auto"))
    for wid in atmosphere_wash_btns:
        (atmosphere_wash_btns[wid] as Button).set_pressed_no_signal(str(wid) == cur_wash)
    atmosphere_outdoor_box.set_pressed_no_signal(bool(atmo.outdoor_visible))
    atmosphere_glow_box.set_pressed_no_signal(bool(atmo.glow_enabled))
    atmosphere_glow_slider.set_value_no_signal(float(atmo.glow_intensity))
    atmosphere_glow_slider.editable = bool(atmo.glow_enabled)
    atmosphere_glow_label.text = "%d%%" % roundi(float(atmo.glow_intensity) * 100.0)

    var tank_n := 0
    var fish_n := 0
    for row in host.objects:
        if row.data.kind == "shell":
            tank_n += 1
            fish_n += row.data.get("interior", {}).get("fish", []).size()
    if is_instance_valid(shield_count_label):
        shield_count_label.text = "%d 展缸" % tank_n
    if is_instance_valid(_inspect_title_lbl):
        _inspect_title_lbl.text = host.tank_session.current_tank_label() if host.tank_session.inspecting else ""
    if is_instance_valid(_inspect_base_light_btn) and host.tank_session.inspecting:
        var bl_on: bool = host.tank_session.current_base_light()
        _inspect_base_light_btn.text = "底光: 开" if bl_on else "底光: 关"
        _inspect_base_light_btn.set_pressed_no_signal(bl_on)
    _sync_observe_light_panel(host)
    if is_instance_valid(tank_list_panel) and tank_list_panel.visible:
        _refresh_tank_list(host)
    if is_instance_valid(tank_list_button) and is_instance_valid(tank_list_panel):
        tank_list_button.set_pressed_no_signal(tank_list_panel.visible)
    parcel_label.text = "%s m²  ·  %d 条鱼" % [host.parcels.size() * 42, fish_n]
    mode_pill_label.text = "布展中" if host.editing else "逛馆中"
    mode_pill.add_theme_stylebox_override("panel", Style.pill(Color("#1aa4c2") if host.editing else Style.GOLD, Color("#56d6ee") if host.editing else Color("#ffdf85"), 9, 1))
    mode_pill_label.add_theme_color_override("font_color", Color.WHITE if host.editing else Color("#182026"))
    dirty_badge.visible = not host.read_only and not host.saved_digest.is_empty() and JSON.stringify(host._state()).sha256_text() != host.saved_digest

    mode_button.text = "进入逛馆" if host.editing else "返回布展"
    mode_button.icon = Icons.get_icon("walk" if host.editing else "build", 1)
    if host.editing:
        Style.cta_gold(mode_button)
    else:
        Style.primary(mode_button)

    var building: bool = host.editing and not host.tank_session.inspecting
    camera_pod.visible = building
    floor_panel.visible = building
    bottom_dock.visible = building
    if is_instance_valid(inspection_tools):
        inspection_tools.visible = host.tank_session.inspecting
    floor_label.text = " %d 层 " % (host.active_level + 1)
    floor_up.disabled = host.active_level >= host.highest_level
    floor_down.disabled = host.active_level == 0
    lower_life_tools.visible = host.active_level > 0
    var show_walk_obs: bool = not host.editing and not host.tank_session.inspecting
    walk_observe_pod.visible = show_walk_obs
    walk_observe.visible = show_walk_obs
    walk_observe.text = "观察选中缸" if host.tank_session.can_inspect_selected() else "展缸清单 · 观察"
    undo.disabled = host.history.is_empty()
    redo.disabled = host.future.is_empty()
    eyedrop_button.visible = building
    eyedrop_button.set_pressed_no_signal(host.editor.pending_kind == "eyedropper")
    _sync_dock_highlight(host)

    if host.selected >= 0 and host.selected < host.objects.size():
        var data: Dictionary = host.objects[host.selected].data
        size_row.visible = data.kind != "stair"
        size_caption.text = "墙段长度（米）" if data.kind == "wall" else "缩放倍率"
        size_spin.min_value = 3 if data.kind == "wall" and data.get("door", false) else (.5 if data.kind == "wall" else .4)
        size_spin.max_value = 18 if data.kind == "wall" else 1.3
        size_spin.step = .5 if data.kind == "wall" else .05
        size_spin.set_value_no_signal(float(data.length) if data.kind == "wall" else float(data.scale))
    panel_sync = false
    architecture_ui.sync()

func tick(delta: float, notice: String) -> void:
    statistics_clock += delta
    if statistics_clock > .12:
        statistics_clock = 0
        status.text = notice
        status_pod.visible = true

func set_tool_feedback(_kind: String, allowed: bool) -> void:
    feedback.text = "可放置" if allowed else "不可放置"
    feedback_pill.add_theme_stylebox_override("panel", Style.pill(Style.TEAL if allowed else Style.CORAL, Style.CYAN_GLOW if allowed else Color("#ff9c94"), 8, 1))
    feedback_pill.show()
