extends Control
## Commercial tycoon HUD: four-corner floating deep-ocean pods + pixel-icon bottom dock.
const Style = preload("HallInterfaceStyle.gd")
const Icons = preload("HallPixelIcons.gd")
var architecture_ui: RefCounted
var wall_finish_picker: OptionButton
var exterior_picker: OptionButton
var exterior_material: OptionButton
var exterior_fields: VBoxContainer
var exterior_controls := {}
var exterior_dragging := false
var exterior_remembered := false
var atmosphere_picker: OptionButton
var atmosphere_advanced_toggle: Button
var atmosphere_fields: VBoxContainer
var atmosphere_darkness_slider: HSlider
var atmosphere_darkness_label: Label
var atmosphere_glow_box: CheckBox
var atmosphere_glow_slider: HSlider
var atmosphere_glow_label: Label
var atmosphere_dragging := false
var atmosphere_remembered := false
var water_panel
var side: PanelContainer
var status: Label
var status_pod: PanelContainer
var mode_button: Button
var mode_pill_label: Label
var mode_pill: PanelContainer
var size_spin: SpinBox
var fish_spin: SpinBox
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
var dirty_badge: PanelContainer
var settings: PanelContainer
var inspection_tools: PanelContainer
var walk_observe_pod: PanelContainer
var walk_observe: Button
var tank_tools: VBoxContainer
var size_row: HBoxContainer
var size_caption: Label
var feedback: Label
var feedback_pill: PanelContainer
var undo: Button
var redo: Button
var panel_sync := false
var statistics_clock := 0.0
var catalog_open := true

const DOCK_SPECS := [
    ["全部", "全部", "all"],
    ["展缸", "展缸", "tank"],
    ["模块展缸", "模块缸", "prefab_tank"],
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

func build(host: Control) -> void:
    name = "HallEditorPanel"
    theme = Style.create()
    set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    mouse_filter = Control.MOUSE_FILTER_IGNORE

    # 1. Top-Left Floating Venue Crest Pod
    var crest := PanelContainer.new()
    crest.name = "VenueCrest"
    crest.position = Vector2(18, 14)
    crest.add_theme_stylebox_override("panel", Style.dark_pod(14, 14, 9))
    add_child(crest)
    var crest_row := HBoxContainer.new()
    crest_row.add_theme_constant_override("separation", 11)
    crest.add_child(crest_row)
    var emblem := TextureRect.new()
    emblem.texture = Icons.get_icon("crest", 2)
    emblem.custom_minimum_size = Vector2(36, 36)
    emblem.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    emblem.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    crest_row.add_child(emblem)
    var crest_col := VBoxContainer.new()
    crest_col.add_theme_constant_override("separation", 2)
    crest_row.add_child(crest_col)
    var title_row := HBoxContainer.new()
    title_row.add_theme_constant_override("separation", 8)
    crest_col.add_child(title_row)
    var hall_name := label(title_row, "潮汐馆", 21)
    hall_name.add_theme_color_override("font_color", Color.WHITE)
    mode_pill = PanelContainer.new()
    mode_pill.add_theme_stylebox_override("panel", Style.pill(Color("#1aa4c2"), Color("#56d6ee"), 9, 1))
    title_row.add_child(mode_pill)
    mode_pill_label = label(mode_pill, "布展", 12)
    mode_pill_label.add_theme_color_override("font_color", Color.WHITE)
    dirty_badge = PanelContainer.new()
    dirty_badge.add_theme_stylebox_override("panel", Style.pill(Style.CORAL, Color("#ff9c94"), 8, 1))
    title_row.add_child(dirty_badge)
    var dirty_lbl := label(dirty_badge, "● 未保存", 12)
    dirty_lbl.add_theme_color_override("font_color", Color.WHITE)
    dirty_badge.hide()
    parcel_label = label(crest_col, "", 13)
    parcel_label.add_theme_color_override("font_color", Color("#9ec4cf"))

    # 2. Top-Right Floating Utility Pod
    var utility := PanelContainer.new()
    utility.name = "UtilityPod"
    utility.anchor_left = 1.0
    utility.anchor_right = 1.0
    utility.offset_top = 14
    utility.offset_right = -18
    utility.grow_horizontal = Control.GROW_DIRECTION_BEGIN
    utility.add_theme_stylebox_override("panel", Style.dark_pod(14, 12, 8))
    add_child(utility)
    var urow := HBoxContainer.new()
    urow.add_theme_constant_override("separation", 8)
    utility.add_child(urow)
    # Hidden compatibility handle (dock tabs control catalog_open directly)
    catalog_button = Button.new()
    catalog_button.toggle_mode = true
    catalog_button.button_pressed = true
    catalog_button.hide()
    catalog_button.pressed.connect(func(): catalog_open = not catalog_open)
    add_child(catalog_button)

    undo = _dark_icon_button(urow, "", "undo", host._undo, Style.TEAL, "撤销 (Ctrl/Cmd+Z)")
    redo = _dark_icon_button(urow, "", "redo", host._redo, Style.TEAL, "重做 (Ctrl/Cmd+Shift+Z)")
    eyedrop_button = _dark_icon_button(urow, "吸管", "eyedropper", func(): host.editor._set_tool("" if host.editor.pending_kind == "eyedropper" else "eyedropper"), Color("#1aa4c2"), "吸管 (I)：点墙/物件/展缸/地材取样")
    eyedrop_button.toggle_mode = true
    _dark_icon_button(urow, "场馆", "settings", func():
        var open := not settings.visible
        if open and host.editor.pending_kind in preload("HallArchitecture.gd").REGION_TOOLS:
            host.editor._set_tool("")
        settings.visible = open, Color("#5d8499"), "场馆设置（墙材、剧场氛围、外墙岩壁、游客）")
    var menu := MenuButton.new()
    menu.text = "菜单 ▾"
    menu.icon = Icons.get_icon("menu", 1)
    menu.focus_mode = Control.FOCUS_NONE
    menu.add_theme_font_size_override("font_size", 14)
    menu.add_theme_constant_override("h_separation", 6)
    Style.style_dark_button(menu, Style.TEAL, 10, 10, 6)
    urow.add_child(menu)
    for title in ["保存大厅", "读取大厅", "返回海岸"]:
        menu.get_popup().add_item(title)
    menu.get_popup().id_pressed.connect(func(id):
        if id == 0: host._save_layout()
        elif id == 1: host._load_layout(host.save_path)
        else: host._request_return())
    mode_button = Button.new()
    mode_button.text = "进入逛馆"
    mode_button.icon = Icons.get_icon("walk", 1)
    mode_button.focus_mode = Control.FOCUS_NONE
    mode_button.add_theme_font_size_override("font_size", 15)
    mode_button.add_theme_constant_override("h_separation", 6)
    mode_button.pressed.connect(func(): host._mode(not host.editing))
    Style.cta_gold(mode_button)
    urow.add_child(mode_button)

    # 3. Top-Center Subtle Status & Feedback Toast Pill
    status_pod = PanelContainer.new()
    status_pod.name = "StatusPill"
    status_pod.anchor_left = 0.5
    status_pod.anchor_right = 0.5
    status_pod.offset_top = 18
    status_pod.offset_left = -210
    status_pod.offset_right = 120
    status_pod.mouse_filter = Control.MOUSE_FILTER_IGNORE
    status_pod.add_theme_stylebox_override("panel", Style.pill(Color("#0c1d28", 0.84), Color("#264d61"), 14, 6))
    add_child(status_pod)
    var srow := HBoxContainer.new()
    srow.add_theme_constant_override("separation", 8)
    srow.mouse_filter = Control.MOUSE_FILTER_IGNORE
    status_pod.add_child(srow)
    status = label(srow, "", 13)
    status.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    status.add_theme_color_override("font_color", Color("#dceef2"))
    status.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    status.mouse_filter = Control.MOUSE_FILTER_IGNORE
    feedback_pill = PanelContainer.new()
    feedback_pill.add_theme_stylebox_override("panel", Style.pill(Style.TEAL, Style.CYAN_GLOW, 8, 1))
    feedback_pill.mouse_filter = Control.MOUSE_FILTER_IGNORE
    feedback_pill.hide()
    srow.add_child(feedback_pill)
    feedback = label(feedback_pill, "", 12)
    feedback.add_theme_color_override("font_color", Color.WHITE)
    feedback.mouse_filter = Control.MOUSE_FILTER_IGNORE

    # 4. Bottom-Left Primary Tycoon Dock (Big Pixel-Icon Category Tiles + Fish Roster)
    bottom_dock = PanelContainer.new()
    bottom_dock.name = "BottomDock"
    bottom_dock.anchor_left = 0.0
    bottom_dock.anchor_right = 0.0
    bottom_dock.anchor_top = 1.0
    bottom_dock.anchor_bottom = 1.0
    bottom_dock.offset_left = 18
    bottom_dock.offset_bottom = -14
    bottom_dock.grow_vertical = Control.GROW_DIRECTION_BEGIN
    bottom_dock.add_theme_stylebox_override("panel", Style.dark_pod(16, 12, 8))
    add_child(bottom_dock)
    var drow := HBoxContainer.new()
    drow.add_theme_constant_override("separation", 7)
    bottom_dock.add_child(drow)
    for spec in DOCK_SPECS:
        var cat_key: String = spec[0]
        var short_title: String = spec[1]
        var icon_id: String = spec[2]
        var accent: Color = Style.CATEGORY_COLORS.get(cat_key, Style.TEAL)
        var tile := _make_dock_tile(drow, short_title, icon_id, accent, true)
        tile.pressed.connect(func():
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
    var sep := VSeparator.new()
    sep.custom_minimum_size = Vector2(6, 48)
    drow.add_child(sep)
    fish_roster_button = _make_dock_tile(drow, "鱼类清单", "fish", Style.CORAL, false)
    fish_roster_button.tooltip_text = "管理全馆展缸与暂养区鱼只、编群与移缸"
    fish_roster_button.pressed.connect(func(): host.open_fish_management(""))

    # 5. Bottom-Right Camera & Floor Pod
    camera_pod = PanelContainer.new()
    camera_pod.name = "CameraPod"
    camera_pod.anchor_left = 1.0
    camera_pod.anchor_right = 1.0
    camera_pod.anchor_top = 1.0
    camera_pod.anchor_bottom = 1.0
    camera_pod.offset_right = -18
    camera_pod.offset_bottom = -14
    camera_pod.grow_horizontal = Control.GROW_DIRECTION_BEGIN
    camera_pod.grow_vertical = Control.GROW_DIRECTION_BEGIN
    camera_pod.add_theme_stylebox_override("panel", Style.dark_pod(14, 12, 8))
    add_child(camera_pod)
    floor_panel = HBoxContainer.new()
    floor_panel.add_theme_constant_override("separation", 6)
    camera_pod.add_child(floor_panel)
    floor_down = _dark_icon_button(floor_panel, "−", "all", func(): host.editor._change_level(-1), Style.TEAL, "下一层 (Page Down)")
    floor_down.icon = null
    floor_label = label(floor_panel, " 1 层 ", 15)
    floor_label.add_theme_color_override("font_color", Color("#ffdc7c"))
    floor_up = _dark_icon_button(floor_panel, "＋", "all", func(): host.editor._change_level(1), Style.TEAL, "上一层 (Page Up)")
    floor_up.icon = null
    _dark_icon_button(floor_panel, "俯视", "camera_top", func(): host.pitch = PI / 2; host.yaw = 0; host.editor._fit_hall(), Style.TEAL, "正俯视全馆")
    _dark_icon_button(floor_panel, "斜视", "camera_iso", func(): host.pitch = .83; host.yaw = .48; host.editor._fit_hall(), Style.TEAL, "经典斜视")
    _dark_icon_button(floor_panel, "平视", "eye", func(): host.pitch = .04; host.yaw = 0; host.editor._fit_hall(), Style.TEAL, "正面平视展缸")
    lower_life_tools = _dark_icon_button(floor_panel, "楼下", "eye", func(): host.editor._set_lower_life(lower_life_tools.button_pressed), Color("#1aa4c2"), "显示楼下游客与鱼")
    lower_life_tools.toggle_mode = true

    # Walk-mode observe floating pod (bottom-right when inspecting is available)
    walk_observe_pod = PanelContainer.new()
    walk_observe_pod.anchor_left = 1.0
    walk_observe_pod.anchor_right = 1.0
    walk_observe_pod.anchor_top = 1.0
    walk_observe_pod.anchor_bottom = 1.0
    walk_observe_pod.offset_right = -18
    walk_observe_pod.offset_bottom = -14
    walk_observe_pod.grow_horizontal = Control.GROW_DIRECTION_BEGIN
    walk_observe_pod.grow_vertical = Control.GROW_DIRECTION_BEGIN
    walk_observe_pod.add_theme_stylebox_override("panel", Style.dark_pod(14, 10, 8))
    walk_observe_pod.hide()
    add_child(walk_observe_pod)
    walk_observe = Button.new()
    walk_observe.text = "观察选中缸"
    walk_observe.icon = Icons.get_icon("eye", 1)
    walk_observe.focus_mode = Control.FOCUS_NONE
    walk_observe.pressed.connect(host.tank_session._start_inspection)
    Style.primary(walk_observe)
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
    inspection_tools.offset_bottom = -20
    inspection_tools.grow_horizontal = Control.GROW_DIRECTION_BOTH
    inspection_tools.grow_vertical = Control.GROW_DIRECTION_BEGIN
    inspection_tools.add_theme_stylebox_override("panel", Style.dark_pod(14, 12, 8))
    inspection_tools.hide()
    add_child(inspection_tools)
    var irow := HBoxContainer.new()
    irow.add_theme_constant_override("separation", 10)
    inspection_tools.add_child(irow)
    _dark_icon_button(irow, "巨幕全景", "camera_iso", func(): host.tank_session.set_inspection_mode("gallery"), Color("#1aa4c2"), "退至暗厅观众席平视整面视窗")
    _dark_icon_button(irow, "水下仰视", "eye", func(): host.tank_session.set_inspection_mode("underwater"), Color("#1aa4c2"), "潜入缸内仰视水面波光与全反射")
    _dark_icon_button(irow, "下一条鱼", "fish", host.tank_session.next_fish, Color("#1aa4c2"), "切换跟拍下一条鱼")
    var stop_btn := Button.new()
    stop_btn.text = "返回大厅视角 (Esc)"
    stop_btn.focus_mode = Control.FOCUS_NONE
    stop_btn.pressed.connect(host.tank_session._stop_inspection)
    Style.cta_gold(stop_btn)
    irow.add_child(stop_btn)

    water_panel = preload("../TankWaterPanel.gd").new()
    add_child(water_panel)
    water_panel.hide()
    water_panel.anchor_left = 1.0
    water_panel.anchor_right = 1.0
    water_panel.anchor_top = 0.0
    water_panel.anchor_bottom = 0.0
    water_panel.offset_left = -408
    water_panel.offset_right = -18
    water_panel.offset_top = 82
    water_panel.offset_bottom = 730
    water_panel.add_theme_stylebox_override("panel", theme.get_stylebox("panel", "PanelContainer"))
    water_panel.changed.connect(host.tank_session._water_changed)
    water_panel.preset_selected.connect(host.tank_session._water_preset)
    water_panel.interaction_started.connect(func(): if not host.tank_session.water_drag: host._remember(); host.tank_session.water_drag = true)
    water_panel.interaction_ended.connect(func(): host.tank_session.water_drag = false)

func _make_dock_tile(parent: Control, caption: String, icon_id: String, accent: Color, is_toggle: bool) -> Button:
    var b := Button.new()
    b.custom_minimum_size = Vector2(74, 58)
    b.focus_mode = Control.FOCUS_NONE
    b.toggle_mode = is_toggle
    Style.style_dock_button(b, accent)
    var vbox := VBoxContainer.new()
    vbox.mouse_filter = Control.MOUSE_FILTER_IGNORE
    vbox.alignment = BoxContainer.ALIGNMENT_CENTER
    vbox.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    vbox.offset_top = 4
    vbox.offset_bottom = -4
    vbox.add_theme_constant_override("separation", 2)
    b.add_child(vbox)
    var pic := TextureRect.new()
    pic.texture = Icons.get_icon(icon_id, 2)
    pic.custom_minimum_size = Vector2(28, 28)
    pic.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    pic.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    pic.mouse_filter = Control.MOUSE_FILTER_IGNORE
    vbox.add_child(pic)
    var txt := Label.new()
    txt.text = caption
    txt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    txt.add_theme_font_size_override("font_size", 12)
    txt.add_theme_color_override("font_color", Color("#e6f5f7"))
    txt.mouse_filter = Control.MOUSE_FILTER_IGNORE
    vbox.add_child(txt)
    parent.add_child(b)
    return b

func _sync_dock_highlight(host: Control) -> void:
    if host.build_editor == null or host.build_editor.palette == null: return
    var pal = host.build_editor.palette
    var active_cat: String = pal.tabs.get_tab_title(pal.tabs.current_tab) if pal.tabs.tab_count > 0 else "全部"
    for cat in dock_buttons:
        dock_buttons[cat].set_pressed_no_signal(catalog_open and cat == active_cat)

func _build_settings(host: Control) -> void:
    settings = PanelContainer.new()
    settings.position = Vector2(18, 92)
    settings.z_index = 4
    add_child(settings)
    settings.hide()
    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 10)
    settings.add_child(body)
    var head := PanelContainer.new()
    head.add_theme_stylebox_override("panel", Style.ribbon(Color("#25566c"), 10))
    body.add_child(head)
    var hrow := HBoxContainer.new()
    hrow.add_theme_constant_override("separation", 8)
    head.add_child(hrow)
    var gicon := TextureRect.new()
    gicon.texture = Icons.get_icon("settings", 1)
    gicon.custom_minimum_size = Vector2(20, 20)
    gicon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    gicon.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    hrow.add_child(gicon)
    var htitle := label(hrow, "场馆设置", 18)
    htitle.add_theme_color_override("font_color", Color.WHITE)
    htitle.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    var close_x := _dark_icon_button(hrow, "收起", "all", settings.hide, Style.TEAL)
    close_x.icon = null

    var finishes := HBoxContainer.new()
    body.add_child(finishes)
    button(finishes, "全馆地面配色", func(): host.editor._change_finish("floor_style"))
    button(finishes, "原有墙面配色", func(): host.editor._change_finish("wall_style"))
    var wall_row := HBoxContainer.new()
    body.add_child(wall_row)
    label(wall_row, "全馆墙面材质")
    wall_finish_picker = OptionButton.new()
    wall_row.add_child(wall_finish_picker)
    for entry in preload("HallArchitecture.gd").WALL_NAMES:
        wall_finish_picker.add_item(entry)
    wall_finish_picker.item_selected.connect(func(index): host._execute_build("style", {"key": "wall_finish", "value": index}))
    _build_exterior_settings(body, host)
    _build_atmosphere_settings(body, host)
    var quick_row := HBoxContainer.new()
    body.add_child(quick_row)
    button(quick_row, "分区铺地材…", func():
        settings.hide(); catalog_open = true; host.build_editor.palette.show_category("地面"); host.build_editor.choose("finish"))
    button(quick_row, "建造墙和柱…", func():
        settings.hide(); catalog_open = true; host.editor._set_tool(""); host.build_editor.palette.show_category("墙和柱"))
    var tip := label(body, "选中自建墙：右侧可独立调材质、造型、厚度与洞口。", 13)
    tip.add_theme_color_override("font_color", Style.MUTED)
    var visitors := HBoxContainer.new()
    body.add_child(visitors)
    label(visitors, "预览游客人数")
    visitor_spin = SpinBox.new()
    visitor_spin.max_value = 200
    visitor_spin.value = 24
    visitors.add_child(visitor_spin)
    visitor_spin.value_changed.connect(func(v): if is_instance_valid(host.visitor_crowd): host.visitor_crowd.set_visitor_count(int(v)))
    button(visitors, "清零", func(): visitor_spin.value = 0)

func _build_exterior_settings(body: VBoxContainer, host: Control) -> void:
    var row := HBoxContainer.new()
    body.add_child(row)
    label(row, "自动外墙造型")
    exterior_picker = OptionButton.new()
    row.add_child(exterior_picker)
    exterior_picker.add_item("普通平墙")
    exterior_picker.add_item("凹凸岩壁")
    exterior_picker.item_selected.connect(func(index): _patch_exterior(host, {"profile": "rock" if index == 1 else "plain"}))
    exterior_fields = VBoxContainer.new()
    body.add_child(exterior_fields)
    var material_row := HBoxContainer.new()
    exterior_fields.add_child(material_row)
    label(material_row, "外墙岩面材质")
    exterior_material = OptionButton.new()
    material_row.add_child(exterior_material)
    for entry in preload("HallArchitecture.gd").WALL_NAMES:
        exterior_material.add_item(entry)
    exterior_material.item_selected.connect(func(index): _patch_exterior(host, {"finish": index}))
    for spec in [["depth", "单侧凸出上限", .1, 1.2, .05], ["relief", "起伏程度", 0, 1, .05], ["size", "岩块大小", .6, 2, .1]]:
        var line := HBoxContainer.new()
        exterior_fields.add_child(line)
        var title := label(line, spec[1], 14)
        title.custom_minimum_size.x = 132
        var slider := HSlider.new()
        slider.min_value = spec[2]
        slider.max_value = spec[3]
        slider.step = spec[4]
        slider.custom_minimum_size = Vector2(150, 24)
        line.add_child(slider)
        var number := label(line, "", 14)
        number.custom_minimum_size.x = 60
        exterior_controls[spec[0]] = {"slider": slider, "label": number}
        slider.drag_started.connect(func(): exterior_dragging = true; exterior_remembered = false)
        slider.drag_ended.connect(func(_changed): exterior_dragging = false; exterior_remembered = false)
        slider.value_changed.connect(func(value): _patch_exterior(host, {spec[0]: value}))
    var note := label(exterior_fields, "凸出会占用馆内空间，游客自动绕开。", 13)
    note.add_theme_color_override("font_color", Style.MUTED)

func _patch_exterior(host: Control, fields: Dictionary) -> void:
    if panel_sync: return
    if host._execute_build("exterior", {"patch": fields}, not exterior_dragging or not exterior_remembered):
        if exterior_dragging: exterior_remembered = true
    else: host._sync_panel()

func _build_atmosphere_settings(body: VBoxContainer, host: Control) -> void:
    var lighting_cls = preload("../HallLighting.gd")
    body.add_child(HSeparator.new())
    var row := HBoxContainer.new()
    body.add_child(row)
    var caption := label(row, "展厅剧场氛围")
    caption.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    atmosphere_picker = OptionButton.new()
    atmosphere_picker.focus_mode = Control.FOCUS_NONE
    for p in lighting_cls.ATMOSPHERE_PRESETS:
        atmosphere_picker.add_item(p.name)
    atmosphere_picker.add_item("自定义")
    atmosphere_picker.set_item_disabled(lighting_cls.ATMOSPHERE_PRESETS.size(), true)
    row.add_child(atmosphere_picker)
    atmosphere_picker.item_selected.connect(func(index: int):
        if panel_sync or index < 0 or index >= lighting_cls.ATMOSPHERE_PRESETS.size():
            return
        var p: Dictionary = lighting_cls.ATMOSPHERE_PRESETS[index]
        _patch_atmosphere(host, {
            "theater_darkness": float(p.theater_darkness),
            "glow_enabled": bool(p.glow_enabled),
            "glow_intensity": float(p.glow_intensity),
        }))

    atmosphere_advanced_toggle = Button.new()
    atmosphere_advanced_toggle.text = "暗厅与辉光高级调教 ▸"
    atmosphere_advanced_toggle.toggle_mode = true
    atmosphere_advanced_toggle.focus_mode = Control.FOCUS_NONE
    atmosphere_advanced_toggle.alignment = HORIZONTAL_ALIGNMENT_LEFT
    body.add_child(atmosphere_advanced_toggle)

    atmosphere_fields = VBoxContainer.new()
    atmosphere_fields.add_theme_constant_override("separation", 6)
    atmosphere_fields.hide()
    body.add_child(atmosphere_fields)
    atmosphere_advanced_toggle.toggled.connect(func(open: bool):
        atmosphere_fields.visible = open
        atmosphere_advanced_toggle.text = "暗厅与辉光高级调教 ▾" if open else "暗厅与辉光高级调教 ▸")

    var dark_line := HBoxContainer.new()
    atmosphere_fields.add_child(dark_line)
    var dark_title := label(dark_line, "逛馆暗厅程度", 14)
    dark_title.custom_minimum_size.x = 120
    atmosphere_darkness_slider = HSlider.new()
    atmosphere_darkness_slider.min_value = 0.0
    atmosphere_darkness_slider.max_value = 1.0
    atmosphere_darkness_slider.step = 0.02
    atmosphere_darkness_slider.custom_minimum_size = Vector2(150, 24)
    atmosphere_darkness_slider.focus_mode = Control.FOCUS_NONE
    dark_line.add_child(atmosphere_darkness_slider)
    atmosphere_darkness_label = label(dark_line, "0%", 14)
    atmosphere_darkness_label.custom_minimum_size.x = 52
    atmosphere_darkness_slider.drag_started.connect(func(): atmosphere_dragging = true; atmosphere_remembered = false)
    atmosphere_darkness_slider.drag_ended.connect(func(_changed): atmosphere_dragging = false; atmosphere_remembered = false)
    atmosphere_darkness_slider.value_changed.connect(func(value: float):
        atmosphere_darkness_label.text = "%d%%" % roundi(value * 100.0)
        _patch_atmosphere(host, {"theater_darkness": value}))

    atmosphere_glow_box = CheckBox.new()
    atmosphere_glow_box.text = "开启高光辉光 (Glow / Filmic)"
    atmosphere_glow_box.focus_mode = Control.FOCUS_NONE
    atmosphere_glow_box.add_theme_font_size_override("font_size", 14)
    atmosphere_glow_box.add_theme_color_override("font_pressed_color", Color.WHITE)
    atmosphere_glow_box.add_theme_color_override("font_hover_pressed_color", Color.WHITE)
    atmosphere_fields.add_child(atmosphere_glow_box)
    atmosphere_glow_box.toggled.connect(func(v: bool):
        _patch_atmosphere(host, {"glow_enabled": v}))

    var glow_line := HBoxContainer.new()
    atmosphere_fields.add_child(glow_line)
    var glow_title := label(glow_line, "辉光强度", 14)
    glow_title.custom_minimum_size.x = 120
    atmosphere_glow_slider = HSlider.new()
    atmosphere_glow_slider.min_value = 0.0
    atmosphere_glow_slider.max_value = 1.0
    atmosphere_glow_slider.step = 0.02
    atmosphere_glow_slider.custom_minimum_size = Vector2(150, 24)
    atmosphere_glow_slider.focus_mode = Control.FOCUS_NONE
    glow_line.add_child(atmosphere_glow_slider)
    atmosphere_glow_label = label(glow_line, "56%", 14)
    atmosphere_glow_label.custom_minimum_size.x = 52
    atmosphere_glow_slider.drag_started.connect(func(): atmosphere_dragging = true; atmosphere_remembered = false)
    atmosphere_glow_slider.drag_ended.connect(func(_changed): atmosphere_dragging = false; atmosphere_remembered = false)
    atmosphere_glow_slider.value_changed.connect(func(value: float):
        atmosphere_glow_label.text = "%d%%" % roundi(value * 100.0)
        _patch_atmosphere(host, {"glow_intensity": value}))

    var atmo_note := label(atmosphere_fields, "布展保留 35% 暗度便于操作；进入逛馆或观察展缸时全效生效。", 12)
    atmo_note.add_theme_color_override("font_color", Style.MUTED)
    body.add_child(HSeparator.new())

func _patch_atmosphere(host: Control, fields: Dictionary) -> void:
    if panel_sync: return
    if host._execute_build("atmosphere", {"patch": fields}, not atmosphere_dragging or not atmosphere_remembered):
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
    tank_tools = VBoxContainer.new()
    body.add_child(tank_tools)
    var stock := HBoxContainer.new()
    tank_tools.add_child(stock)
    label(stock, "展示鱼数").size_flags_horizontal = Control.SIZE_EXPAND_FILL
    fish_spin = SpinBox.new()
    fish_spin.max_value = 15
    stock.add_child(fish_spin)
    fish_spin.value_changed.connect(func(v): if not panel_sync: host.editor._fish_count_changed(v))
    var tank_actions := HBoxContainer.new()
    tank_tools.add_child(tank_actions)
    button(tank_actions, "编辑造景", host.tank_session._open_content_editor)
    button(tank_actions, "水体", host.tank_session._open_water_panel)
    var obs := button(tank_actions, "观察", host.tank_session._start_inspection)
    obs.icon = Icons.get_icon("eye", 1)
    Style.primary(obs)

func sync(host: Control) -> void:
    if not is_instance_valid(side): return
    panel_sync = true
    wall_finish_picker.select(int(host._state().get("wall_finish", 0)))
    var exterior := preload("HallExteriorWall.gd").settings(host._state())
    exterior_picker.select(1 if exterior.profile == "rock" else 0)
    exterior_fields.visible = exterior.profile == "rock"
    exterior_material.select(int(exterior.finish))
    for key in exterior_controls:
        exterior_controls[key].slider.set_value_no_signal(float(exterior[key]))
        exterior_controls[key].label.text = "%.2f%s" % [exterior[key], "" if key == "relief" else " m"]
    var lighting_cls = preload("../HallLighting.gd")
    var atmo: Dictionary = lighting_cls.normalized_atmosphere(host._state().get("hall_atmosphere", {}))
    var matched_atmo := -1
    for i in lighting_cls.ATMOSPHERE_PRESETS.size():
        var p: Dictionary = lighting_cls.ATMOSPHERE_PRESETS[i]
        if absf(float(atmo.theater_darkness) - float(p.theater_darkness)) < 0.015 and bool(atmo.glow_enabled) == bool(p.glow_enabled) and (not bool(atmo.glow_enabled) or absf(float(atmo.glow_intensity) - float(p.glow_intensity)) < 0.015):
            matched_atmo = i
            break
    atmosphere_picker.select(matched_atmo if matched_atmo >= 0 else lighting_cls.ATMOSPHERE_PRESETS.size())
    atmosphere_darkness_slider.set_value_no_signal(float(atmo.theater_darkness))
    atmosphere_darkness_label.text = "%d%%" % roundi(float(atmo.theater_darkness) * 100.0)
    atmosphere_glow_box.set_pressed_no_signal(bool(atmo.glow_enabled))
    atmosphere_glow_slider.set_value_no_signal(float(atmo.glow_intensity))
    atmosphere_glow_slider.editable = bool(atmo.glow_enabled)
    atmosphere_glow_label.text = "%d%%" % roundi(float(atmo.glow_intensity) * 100.0)

    var tank_n := 0
    var fish_n := 0
    for row in host.objects:
        if row.data.kind in ["shell", "tank"]:
            tank_n += 1
            if row.data.kind == "shell":
                fish_n += row.data.get("interior", {}).get("fish", []).size()
            else:
                fish_n += int(row.data.get("fish_count", 0))
    parcel_label.text = "%s m²  ·  %d 展缸  ·  %d 条鱼" % [host.parcels.size() * 42, tank_n, fish_n]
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
    floor_label.text = " %d 层 " % (host.active_level + 1)
    floor_up.disabled = host.active_level >= host.highest_level
    floor_down.disabled = host.active_level == 0
    lower_life_tools.visible = host.active_level > 0
    var show_walk_obs: bool = not host.editing and not host.tank_session.inspecting and host.tank_session.can_inspect_selected()
    walk_observe_pod.visible = show_walk_obs
    walk_observe.visible = show_walk_obs
    undo.disabled = host.history.is_empty()
    redo.disabled = host.future.is_empty()
    eyedrop_button.visible = building
    eyedrop_button.set_pressed_no_signal(host.editor.pending_kind == "eyedropper")
    _sync_dock_highlight(host)

    if not host.editing:
        water_panel.hide()
    if host.selected >= 0 and host.selected < host.objects.size():
        var data: Dictionary = host.objects[host.selected].data
        size_row.visible = data.kind != "stair"
        size_caption.text = "墙段长度（米）" if data.kind == "wall" else "缩放倍率"
        size_spin.min_value = 3 if data.kind == "wall" and data.get("door", false) else (.5 if data.kind == "wall" else .4)
        size_spin.max_value = 18 if data.kind == "wall" else 1.3
        size_spin.step = .5 if data.kind == "wall" else .05
        size_spin.set_value_no_signal(float(data.length) if data.kind == "wall" else float(data.scale))
        tank_tools.visible = data.kind == "tank"
        fish_spin.set_value_no_signal(float(data.get("fish_count", 0)))
        if data.kind == "tank": water_panel.bind(data.water, data.name)
        else: water_panel.hide()
    else:
        water_panel.hide()
    panel_sync = false
    architecture_ui.sync()

func tick(delta: float, notice: String) -> void:
    statistics_clock += delta
    if statistics_clock > .12:
        statistics_clock = 0
        status.text = notice
        status_pod.visible = not notice.is_empty() or feedback_pill.visible

func choose_tank_size(host: Control, index: int) -> void:
    host.editor.set_tank_size(index)

func set_tool_feedback(_kind: String, allowed: bool) -> void:
    feedback.text = "可放置" if allowed else "不可放置"
    feedback_pill.add_theme_stylebox_override("panel", Style.pill(Style.TEAL if allowed else Style.CORAL, Style.CYAN_GLOW if allowed else Color("#ff9c94"), 8, 1))
    feedback_pill.show()
