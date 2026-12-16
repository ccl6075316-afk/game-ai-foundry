extends PanelContainer
## Right-side inspector with category-colored header ribbon and pixel icon badge.
const Style = preload("../hall/HallInterfaceStyle.gd")
const Icons = preload("../hall/HallPixelIcons.gd")
signal mode_changed(value: String)
var ribbon_panel: PanelContainer
var icon_rect: TextureRect
var title: Label
var details: Label
var measurements: Label
var hint: Label
var modes: Dictionary = {}

const TYPE_STYLE := {
    "展缸": ["tank", Color("#1aa4c2")],
    "隔墙": ["wall", Color("#d98034")],
    "建筑柱": ["wall", Color("#d98034")],
    "家具": ["furniture", Color("#30a16a")],
    "展示台": ["furniture", Color("#30a16a")],
    "楼梯": ["stairs", Color("#c8912e")],
}

func setup() -> void:
    add_theme_stylebox_override("panel", Style.museum_card(14, 14, 12))
    var body := VBoxContainer.new()
    body.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    body.add_theme_constant_override("separation", 8)
    add_child(body)

    ribbon_panel = PanelContainer.new()
    ribbon_panel.add_theme_stylebox_override("panel", Style.ribbon(Style.CURATOR_HEAD, 11))
    body.add_child(ribbon_panel)
    var hrow := HBoxContainer.new()
    hrow.add_theme_constant_override("separation", 10)
    ribbon_panel.add_child(hrow)

    icon_rect = TextureRect.new()
    icon_rect.texture = Icons.get_icon("all", 2)
    icon_rect.custom_minimum_size = Vector2(32, 32)
    icon_rect.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    icon_rect.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    hrow.add_child(icon_rect)

    var tcol := VBoxContainer.new()
    tcol.add_theme_constant_override("separation", 1)
    tcol.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    tcol.clip_contents = true
    hrow.add_child(tcol)
    title = Label.new()
    title.add_theme_font_size_override("font_size", 18)
    title.add_theme_color_override("font_color", Color("#fffbf0"))
    title.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    title.clip_text = true
    tcol.add_child(title)
    details = Label.new()
    details.add_theme_font_size_override("font_size", 13)
    details.add_theme_color_override("font_color", Color("#cdebe4"))
    tcol.add_child(details)

    var tools := HBoxContainer.new()
    tools.add_theme_constant_override("separation", 6)
    body.add_child(tools)
    for pair in [["move", "移动 W"], ["rotate", "旋转 E"], ["scale", "缩放 R"]]:
        var b := Button.new()
        b.text = pair[1]
        b.toggle_mode = true
        b.focus_mode = Control.FOCUS_NONE
        b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        tools.add_child(b)
        modes[pair[0]] = b
        b.pressed.connect(func(): set_mode(pair[0]); mode_changed.emit(pair[0]))

    var stats_card := PanelContainer.new()
    stats_card.add_theme_stylebox_override("panel", Style.metric_tile(9, 10, 7))
    body.add_child(stats_card)
    var sbox := VBoxContainer.new()
    sbox.add_theme_constant_override("separation", 2)
    stats_card.add_child(sbox)
    measurements = Label.new()
    measurements.add_theme_font_size_override("font_size", 14)
    measurements.add_theme_color_override("font_color", Style.INK)
    sbox.add_child(measurements)
    hint = Label.new()
    hint.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
    hint.add_theme_font_size_override("font_size", 13)
    hint.add_theme_color_override("font_color", Style.MUTED)
    sbox.add_child(hint)
    set_mode("move")

func set_mode(value: String) -> void:
    for key in modes:
        modes[key].button_pressed = key == value

func bind_object(name_value: String, type_value: String, node: Node3D, box: AABB, planar: bool, metric_scale := 1.0) -> void:
    title.text = name_value if node != null else "未选中物件"
    details.text = type_value if node != null else "点击场景物件查看和调整属性"
    var style_info: Array = TYPE_STYLE.get(type_value, ["all", Color("#25566c")])
    icon_rect.texture = Icons.get_icon(style_info[0], 2)
    ribbon_panel.add_theme_stylebox_override("panel", Style.ribbon(style_info[1], 10))
    for button in modes.values():
        button.disabled = node == null
    if node == null:
        measurements.text = ""
        hint.text = "从底部建造坞选择素材，右侧调整选中物件。"
        return
    if planar:
        var span := box.size * node.scale * metric_scale
        measurements.text = "尺寸  %.2f × %.2f × %.2f m" % [span.x, span.z, span.y]
        hint.text = "坐标  X %.2f   Z %.2f m" % [node.position.x, node.position.z]
        return
    var p := node.position * metric_scale
    var r := node.rotation_degrees
    var s := node.scale
    for axis in 3:
        if absf(r[axis]) < .5: r[axis] = 0
    measurements.text = "位置  X %.2f   Y %.2f   Z %.2f\n旋转  X %.0f°   Y %.0f°   Z %.0f°\n缩放  X %.2f   Y %.2f   Z %.2f" % [p.x, p.y, p.z, r.x, r.y, r.z, s.x, s.y, s.z]
    var dimensions := (node.transform * box).size * metric_scale
    hint.text = "占用尺寸  %.2f × %.2f × %.2f m\n" % [dimensions.x, dimensions.y, dimensions.z]
    hint.text += "世界轴移动与旋转 · 局部轴缩放\nEsc 取消拖动；完成后应用回大厅。"
