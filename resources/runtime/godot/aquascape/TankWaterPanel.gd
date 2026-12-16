extends PanelContainer
signal changed(key: String, value: Variant)
signal preset_selected(index: int)
signal interaction_started
signal interaction_ended

const Profile = preload("res://scripts/aquarium/TankWaterProfile.gd")

var embedded := false
var sliders: Dictionary = {}
var labels: Dictionary = {}
var color_buttons: Dictionary = {}
var preset_buttons: Array[Button] = []
var surface_buttons: Array[Button] = []
var clarity_buttons: Array[Button] = []
var glass_buttons: Array[Button] = []
var lining_coverage_buttons: Array[Button] = []
var lining_style_buttons: Array[Button] = []
var lighting_buttons: Array[Button] = []
var preset_picker: OptionButton
var enabled_box: CheckBox
var translucency_box: CheckBox
var back_lining_box: CheckBox
var lining_custom_box: CheckBox
var tint_button: ColorPickerButton
var advanced_toggle: Button
var advanced_box: VBoxContainer
var reset_button: Button
var title: Label
var current_preset_index := 1
var syncing := false

const SLIDER_META := {
	"water_level": {"caption": "缸内水位高度", "step": 0.01, "fmt": "pct"},
	"visibility_m": {"caption": "能见度（米）", "step": 0.5, "fmt": "m"},
	"strength": {"caption": "水体清澈蓝染（吸收）", "step": 0.01, "fmt": "pct"},
	"scatter_fog": {"caption": "水中散射雾感", "step": 0.01, "fmt": "pct"},
	"red_absorption": {"caption": "红光衰减深度", "step": 0.01, "fmt": "pct"},
	"blue_clarity": {"caption": "蓝光通透度", "step": 0.01, "fmt": "pct"},
	"vertical_decay": {"caption": "纵深变暗速率", "step": 0.01, "fmt": "f2"},
	"shaft_strength": {"caption": "光柱强度", "step": 0.01, "fmt": "pct"},
	"shaft_decay": {"caption": "光柱深度衰减", "step": 0.01, "fmt": "f2"},
	"light_tilt_x": {"caption": "顶光倾角 X", "step": 0.02, "fmt": "signed"},
	"light_tilt_z": {"caption": "顶光倾角 Z", "step": 0.02, "fmt": "signed"},
	"caustics": {"caption": "焦散光纹强度", "step": 0.01, "fmt": "pct"},
	"caustic_scale": {"caption": "焦散纹路疏密", "step": 0.02, "fmt": "x"},
	"surface_glow": {"caption": "天窗水面亮度", "step": 0.02, "fmt": "x"},
	"wave_amp": {"caption": "水面波浪高度", "step": 0.01, "fmt": "pct"},
	"ripple": {"caption": "细微波纹", "step": 0.01, "fmt": "pct"},
	"reflection": {"caption": "水面/玻璃反光", "step": 0.01, "fmt": "pct"},
	"meniscus_strength": {"caption": "水线弯月面", "step": 0.01, "fmt": "pct"},
	"particle_density": {"caption": "悬浮微粒密度", "step": 0.01, "fmt": "pct"},
	"bubble_curtain": {"caption": "微气泡幕墙", "step": 0.01, "fmt": "pct"},
	"current_speed": {"caption": "水流波动速度", "step": 0.05, "fmt": "x"},
	"fish_caustics_gain": {"caption": "鱼身焦散强度", "step": 0.02, "fmt": "pct"},
	"fish_fill_gain": {"caption": "鱼体水下补光", "step": 0.02, "fmt": "pct"},
	"lining_brightness": {"caption": "背板天光亮度", "step": 0.05, "fmt": "x"},
	"lining_vignette": {"caption": "背板暗角收边", "step": 0.02, "fmt": "pct"},
	"gallery_spill": {"caption": "缸前外溢蓝光", "step": 0.01, "fmt": "pct"},
	"wetness": {"caption": "水下浸润感（湿沙/湿岩）", "step": 0.01, "fmt": "pct"},
	"glass_refraction": {"caption": "玻璃折射与侧壁反光", "step": 0.01, "fmt": "pct"},
	"glass_edge_tint": {"caption": "玻璃切边青绿浓度", "step": 0.01, "fmt": "pct"},
	"edge_caustics": {"caption": "贴边焦散覆盖", "step": 0.01, "fmt": "pct"},
}

func _ready() -> void:
	var list := VBoxContainer.new()
	list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	list.add_theme_constant_override("separation", 7)

	if embedded:
		add_theme_stylebox_override("panel", StyleBoxEmpty.new())
		size_flags_horizontal = Control.SIZE_EXPAND_FILL
		add_child(list)
	else:
		position = Vector2(24, 130)
		size = Vector2(360, 680)
		var style := StyleBoxFlat.new()
		style.bg_color = Color("102734")
		style.border_color = Color("36596d")
		style.set_border_width_all(1)
		style.content_margin_left = 14
		style.content_margin_right = 14
		style.content_margin_top = 12
		style.content_margin_bottom = 12
		add_theme_stylebox_override("panel", style)
		var scroll := ScrollContainer.new()
		scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
		scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
		add_child(scroll)
		scroll.add_child(list)

		title = Label.new()
		title.add_theme_font_size_override("font_size", 19)
		list.add_child(title)
		var hint := Label.new()
		hint.text = "逐缸生态水体 · 一键预设或展开高级参数"
		hint.add_theme_font_size_override("font_size", 13)
		list.add_child(hint)

	# --- 水体预设（仅保留按钮网格；保留隐藏 preset_picker 以兼容旧测试/API） ---
	var preset_heading := Label.new()
	preset_heading.text = "二、水体效果（%d 套预设）" % Profile.PRESETS.size() if embedded else "生态水体预设（%d 套）" % Profile.PRESETS.size()
	preset_heading.add_theme_font_size_override("font_size", 14)
	list.add_child(preset_heading)

	preset_picker = OptionButton.new()
	preset_picker.focus_mode = Control.FOCUS_NONE
	for p in Profile.PRESETS:
		preset_picker.add_item(p.name)
	preset_picker.item_selected.connect(func(i: int):
		if not syncing:
			current_preset_index = i
			_highlight_preset_buttons(i)
			preset_selected.emit(i))
	preset_picker.hide()
	list.add_child(preset_picker)

	var grid := GridContainer.new()
	grid.columns = 2
	grid.add_theme_constant_override("h_separation", 5)
	grid.add_theme_constant_override("v_separation", 5)
	list.add_child(grid)
	preset_buttons.clear()
	for i in Profile.PRESETS.size():
		var p: Dictionary = Profile.PRESETS[i]
		var btn := Button.new()
		btn.text = p.name
		btn.tooltip_text = p.name
		btn.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		btn.clip_text = true
		btn.toggle_mode = true
		btn.focus_mode = Control.FOCUS_NONE
		btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		btn.add_theme_font_size_override("font_size", 11 if p.name.length() > 8 else 12)
		btn.pressed.connect(func():
			if not syncing:
				current_preset_index = i
				preset_picker.select(i)
				_highlight_preset_buttons(i)
				preset_selected.emit(i))
		grid.add_child(btn)
		preset_buttons.append(btn)

	# --- 水面形态 5 档快捷切换（对标 PZ2 镜面/微澜/涟漪/涌流/碎浪） ---
	var surf_heading := Label.new()
	surf_heading.text = "水面形态（%d 档）" % Profile.SURFACE_PRESETS.size()
	surf_heading.add_theme_font_size_override("font_size", 13)
	list.add_child(surf_heading)

	var surf_row := HBoxContainer.new()
	surf_row.add_theme_constant_override("separation", 4)
	list.add_child(surf_row)
	surface_buttons.clear()
	for i in Profile.SURFACE_PRESETS.size():
		var sp: Dictionary = Profile.SURFACE_PRESETS[i]
		var sbtn := Button.new()
		sbtn.text = sp.name
		sbtn.tooltip_text = sp.label
		sbtn.toggle_mode = true
		sbtn.focus_mode = Control.FOCUS_NONE
		sbtn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		sbtn.add_theme_font_size_override("font_size", 12)
		sbtn.pressed.connect(func():
			if syncing:
				return
			_highlight_surface_buttons(i)
			interaction_started.emit()
			for k in ["wave_amp", "ripple", "reflection", "current_speed", "meniscus_strength"]:
				changed.emit(k, sp[k])
			interaction_ended.emit())
		surf_row.add_child(sbtn)
		surface_buttons.append(sbtn)

	# --- 顶部灯型 3 档（仅在无独立多灯面板的成品缸弹窗中展示，避免与上方自定义灯光重复） ---
	lighting_buttons.clear()
	if not embedded:
		var light_heading := Label.new()
		light_heading.text = "顶部灯型（%d 种）" % Profile.LIGHTING_MODES.size()
		light_heading.add_theme_font_size_override("font_size", 13)
		list.add_child(light_heading)

		var light_row := HBoxContainer.new()
		light_row.add_theme_constant_override("separation", 4)
		list.add_child(light_row)
		for i in Profile.LIGHTING_MODES.size():
			var lm: Dictionary = Profile.LIGHTING_MODES[i]
			var lbtn := Button.new()
			lbtn.text = lm.name
			lbtn.tooltip_text = lm.label
			lbtn.toggle_mode = true
			lbtn.focus_mode = Control.FOCUS_NONE
			lbtn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			lbtn.add_theme_font_size_override("font_size", 12)
			lbtn.pressed.connect(func():
				if syncing:
					return
				_highlight_lighting_buttons(int(lm.mode))
				changed.emit("lighting_mode", int(lm.mode)))
			light_row.add_child(lbtn)
			lighting_buttons.append(lbtn)

	# --- 核心开关：水体启用 + 鱼体半透明 + 深海背板（紧凑一排，零重复） ---
	var toggles := HBoxContainer.new()
	toggles.add_theme_constant_override("separation", 6)
	list.add_child(toggles)

	enabled_box = CheckBox.new()
	enabled_box.text = "水体"
	enabled_box.focus_mode = Control.FOCUS_NONE
	enabled_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	enabled_box.add_theme_font_size_override("font_size", 12)
	enabled_box.add_theme_color_override("font_pressed_color", Color("#0e6b5a"))
	enabled_box.add_theme_color_override("font_hover_pressed_color", Color("#169a82"))
	enabled_box.toggled.connect(func(v: bool):
		if not syncing:
			changed.emit("enabled", v))
	toggles.add_child(enabled_box)

	translucency_box = CheckBox.new()
	translucency_box.text = "鱼体透明"
	translucency_box.tooltip_text = "启用 84 种鱼 6 档水下分级半透明渲染"
	translucency_box.focus_mode = Control.FOCUS_NONE
	translucency_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	translucency_box.add_theme_font_size_override("font_size", 12)
	translucency_box.add_theme_color_override("font_pressed_color", Color("#0e6b5a"))
	translucency_box.add_theme_color_override("font_hover_pressed_color", Color("#169a82"))
	translucency_box.toggled.connect(func(v: bool):
		if not syncing:
			changed.emit("fish_translucency", v))
	toggles.add_child(translucency_box)

	back_lining_box = CheckBox.new()
	back_lining_box.text = "深海背板"
	back_lining_box.tooltip_text = "为矩形大缸叠加无缝深海渐变内衬背板"
	back_lining_box.focus_mode = Control.FOCUS_NONE
	back_lining_box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	back_lining_box.add_theme_font_size_override("font_size", 12)
	back_lining_box.add_theme_color_override("font_pressed_color", Color("#0e6b5a"))
	back_lining_box.add_theme_color_override("font_hover_pressed_color", Color("#169a82"))
	back_lining_box.toggled.connect(func(v: bool):
		if not syncing:
			changed.emit("back_lining", v))
	toggles.add_child(back_lining_box)

	# --- 水体通透 3 档一键切换（纯空气清透 / 清雾宝石蓝 / 深海雾感蓝） ---
	var clarity_heading := Label.new()
	clarity_heading.text = "水体通透（3 档一键对比）"
	clarity_heading.add_theme_font_size_override("font_size", 13)
	list.add_child(clarity_heading)

	var clarity_row := HBoxContainer.new()
	clarity_row.add_theme_constant_override("separation", 4)
	list.add_child(clarity_row)
	clarity_buttons.clear()
	for i in Profile.CLARITY_PRESETS.size():
		var cp: Dictionary = Profile.CLARITY_PRESETS[i]
		var cbtn := Button.new()
		cbtn.text = cp.name
		cbtn.tooltip_text = cp.label
		cbtn.toggle_mode = true
		cbtn.focus_mode = Control.FOCUS_NONE
		cbtn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		cbtn.add_theme_font_size_override("font_size", 11)
		cbtn.pressed.connect(func():
			if syncing:
				return
			_highlight_clarity_buttons(i)
			interaction_started.emit()
			changed.emit("strength", float(cp.strength))
			changed.emit("scatter_fog", float(cp.scatter_fog))
			interaction_ended.emit())
		clarity_row.add_child(cbtn)
		clarity_buttons.append(cbtn)

	# --- 单面镜背板包覆（3 档：无背板 / 仅后背板 / 三面包覆） ---
	var cov_heading := Label.new()
	cov_heading.text = "单面镜背板（%d 档）" % Profile.LINING_COVERAGES.size()
	cov_heading.add_theme_font_size_override("font_size", 13)
	list.add_child(cov_heading)

	var cov_row := HBoxContainer.new()
	cov_row.add_theme_constant_override("separation", 4)
	list.add_child(cov_row)
	lining_coverage_buttons.clear()
	for i in Profile.LINING_COVERAGES.size():
		var lc: Dictionary = Profile.LINING_COVERAGES[i]
		var lbtn := Button.new()
		lbtn.text = lc.name
		lbtn.tooltip_text = lc.label
		lbtn.toggle_mode = true
		lbtn.focus_mode = Control.FOCUS_NONE
		lbtn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		lbtn.add_theme_font_size_override("font_size", 11)
		lbtn.pressed.connect(func():
			if syncing:
				return
			_highlight_lining_coverage_buttons(i)
			interaction_started.emit()
			changed.emit("back_lining", bool(lc.back_lining))
			changed.emit("lining_coverage", int(lc.lining_coverage))
			interaction_ended.emit())
		cov_row.add_child(lbtn)
		lining_coverage_buttons.append(lbtn)

	# --- 缸壁玻璃材质（4 档一键切换：超白无色 / 标准水族 / 厚亚克力 / 极简通透） ---
	var glass_heading := Label.new()
	glass_heading.text = "缸壁材质（%d 档）" % Profile.GLASS_STYLES.size()
	glass_heading.add_theme_font_size_override("font_size", 13)
	list.add_child(glass_heading)

	var glass_row := HBoxContainer.new()
	glass_row.add_theme_constant_override("separation", 4)
	list.add_child(glass_row)
	glass_buttons.clear()
	for i in Profile.GLASS_STYLES.size():
		var gs: Dictionary = Profile.GLASS_STYLES[i]
		var gbtn := Button.new()
		gbtn.text = gs.name
		gbtn.tooltip_text = gs.label
		gbtn.toggle_mode = true
		gbtn.focus_mode = Control.FOCUS_NONE
		gbtn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		gbtn.add_theme_font_size_override("font_size", 11)
		gbtn.pressed.connect(func():
			if syncing:
				return
			_highlight_glass_buttons(int(gs.style))
			interaction_started.emit()
			changed.emit("glass_style", int(gs.style))
			changed.emit("glass_refraction", float(gs.glass_refraction))
			changed.emit("glass_edge_tint", float(gs.glass_edge_tint))
			changed.emit("meniscus_strength", float(gs.meniscus_strength))
			interaction_ended.emit())
		glass_row.add_child(gbtn)
		glass_buttons.append(gbtn)

	# --- 高频滑条（水位高度、吸收蓝染、散射雾感与水下浸润独立可调） ---
	for key in ["water_level", "visibility_m", "strength", "scatter_fog", "wetness", "shaft_strength", "caustics"]:
		_add_slider(list, key)

	# --- 折叠区：水体高级微调（仅纯水体光学，不与上方灯光重复） ---
	advanced_toggle = Button.new()
	advanced_toggle.text = "水体高级微调 ▸"
	advanced_toggle.toggle_mode = true
	advanced_toggle.focus_mode = Control.FOCUS_NONE
	advanced_toggle.alignment = HORIZONTAL_ALIGNMENT_LEFT
	list.add_child(advanced_toggle)

	advanced_box = VBoxContainer.new()
	advanced_box.add_theme_constant_override("separation", 6)
	advanced_box.hide()
	list.add_child(advanced_box)

	advanced_toggle.toggled.connect(func(open: bool):
		advanced_box.visible = open
		advanced_toggle.text = "水体高级微调 ▾" if open else "水体高级微调 ▸")

	# 1. 水色与光谱吸收
	_add_group_header(advanced_box, "水色与吸收")
	tint_button = _add_color_row(advanced_box, "tint", "浅层水色")
	_add_color_row(advanced_box, "deep_scatter", "深层水色")
	_add_slider(advanced_box, "red_absorption")
	_add_slider(advanced_box, "blue_clarity")
	_add_slider(advanced_box, "vertical_decay")

	# 2. 光柱与焦散细节
	_add_group_header(advanced_box, "光柱与焦散细节")
	_add_color_row(advanced_box, "shaft_color", "光柱颜色")
	_add_slider(advanced_box, "shaft_decay")
	_add_color_row(advanced_box, "caustic_color", "焦散光色")
	_add_slider(advanced_box, "caustic_scale")
	if not embedded:
		_add_slider(advanced_box, "light_tilt_x")
		_add_slider(advanced_box, "light_tilt_z")

	# 3. 水面与水流微粒
	_add_group_header(advanced_box, "水面与水流微粒")
	if not embedded:
		_add_slider(advanced_box, "surface_glow")
	_add_slider(advanced_box, "wave_amp")
	_add_slider(advanced_box, "ripple")
	_add_slider(advanced_box, "reflection")
	_add_slider(advanced_box, "meniscus_strength")
	_add_slider(advanced_box, "glass_refraction")
	_add_slider(advanced_box, "glass_edge_tint")
	_add_slider(advanced_box, "edge_caustics")
	_add_slider(advanced_box, "current_speed")
	_add_slider(advanced_box, "particle_density")
	_add_slider(advanced_box, "bubble_curtain")

	# 4. 背板、外溢光与鱼体光学
	_add_group_header(advanced_box, "背板与鱼体光学")
	var lstyle_row := HBoxContainer.new()
	lstyle_row.add_theme_constant_override("separation", 4)
	advanced_box.add_child(lstyle_row)
	lining_style_buttons.clear()
	for i in Profile.LINING_STYLE_PRESETS.size():
		var ls: Dictionary = Profile.LINING_STYLE_PRESETS[i]
		var sbtn := Button.new()
		sbtn.text = ls.name
		sbtn.tooltip_text = ls.label
		sbtn.toggle_mode = true
		sbtn.focus_mode = Control.FOCUS_NONE
		sbtn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		sbtn.add_theme_font_size_override("font_size", 11)
		sbtn.pressed.connect(func():
			if syncing:
				return
			_highlight_lining_style_buttons(i)
			interaction_started.emit()
			var use_custom := bool(ls.lining_custom_color)
			if use_custom:
				changed.emit("back_lining", true)
			changed.emit("lining_custom_color", use_custom)
			for ck in ["lining_top_color", "lining_bottom_color", "lining_brightness", "lining_vignette"]:
				if ls.has(ck):
					changed.emit(ck, ls[ck])
			interaction_ended.emit())
		lstyle_row.add_child(sbtn)
		lining_style_buttons.append(sbtn)

	lining_custom_box = CheckBox.new()
	lining_custom_box.text = "背板使用独立自定义配色"
	lining_custom_box.tooltip_text = "关闭时自动跟随水体颜色与缸顶灯色；开启后使用下方顶部/底部自定义取色"
	lining_custom_box.focus_mode = Control.FOCUS_NONE
	lining_custom_box.add_theme_font_size_override("font_size", 12)
	lining_custom_box.toggled.connect(func(v: bool):
		if not syncing:
			interaction_started.emit()
			if v:
				changed.emit("back_lining", true)
			changed.emit("lining_custom_color", v)
			interaction_ended.emit())
	advanced_box.add_child(lining_custom_box)

	var top_picker := _add_color_row(advanced_box, "lining_top_color", "背板顶部色")
	var bot_picker := _add_color_row(advanced_box, "lining_bottom_color", "背板底部色")
	for lp: ColorPickerButton in [top_picker, bot_picker]:
		lp.color_changed.connect(func(_c: Color):
			if not syncing:
				changed.emit("back_lining", true)
				changed.emit("lining_custom_color", true))

	_add_slider(advanced_box, "lining_brightness")
	_add_slider(advanced_box, "lining_vignette")
	_add_slider(advanced_box, "gallery_spill")
	_add_slider(advanced_box, "fish_caustics_gain")
	_add_slider(advanced_box, "fish_fill_gain")

	reset_button = Button.new()
	reset_button.text = "重置当前预设"
	reset_button.focus_mode = Control.FOCUS_NONE
	reset_button.pressed.connect(func():
		if not syncing:
			preset_selected.emit(current_preset_index))
	advanced_box.add_child(reset_button)

	if not embedded:
		var close := Button.new()
		close.text = "收起水体面板"
		close.focus_mode = Control.FOCUS_NONE
		list.add_child(close)
		close.pressed.connect(hide)

func _add_group_header(parent: Control, caption: String) -> void:
	parent.add_child(HSeparator.new())
	var h := Label.new()
	h.text = caption
	h.add_theme_font_size_override("font_size", 13)
	parent.add_child(h)

func _add_color_row(parent: Control, key: String, caption: String) -> ColorPickerButton:
	var row := HBoxContainer.new()
	parent.add_child(row)
	var lbl := Label.new()
	lbl.text = caption
	lbl.add_theme_font_size_override("font_size", 13)
	lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(lbl)
	var picker := ColorPickerButton.new()
	picker.custom_minimum_size = Vector2(120, 26)
	picker.edit_alpha = false
	picker.focus_mode = Control.FOCUS_NONE
	row.add_child(picker)
	picker.pressed.connect(func(): interaction_started.emit())
	picker.popup_closed.connect(func(): interaction_ended.emit())
	picker.color_changed.connect(func(c: Color):
		if not syncing:
			changed.emit(key, c.to_html(false)))
	color_buttons[key] = picker
	return picker

func _add_slider(parent: Control, key: String) -> void:
	var meta: Dictionary = SLIDER_META[key]
	var label := Label.new()
	label.add_theme_font_size_override("font_size", 13)
	label.set_meta("caption", meta.caption)
	label.set_meta("fmt", meta.fmt)
	labels[key] = label
	parent.add_child(label)

	var slider := HSlider.new()
	slider.min_value = Profile.LIMITS[key][0]
	slider.max_value = Profile.LIMITS[key][1]
	slider.step = meta.step
	slider.custom_minimum_size.y = 20
	slider.focus_mode = Control.FOCUS_NONE
	sliders[key] = slider
	parent.add_child(slider)

	slider.drag_started.connect(func(): interaction_started.emit())
	slider.drag_ended.connect(func(_v): interaction_ended.emit())
	slider.value_changed.connect(func(value: float):
		_value_label(key, value)
		if not syncing:
			changed.emit(key, value))

func _value_label(key: String, value: float) -> void:
	var lbl: Label = labels[key]
	var cap: String = str(lbl.get_meta("caption"))
	var fmt: String = str(lbl.get_meta("fmt"))
	var num_str := ""
	match fmt:
		"m":
			num_str = "%.1f m" % value
		"x":
			num_str = "%.2f×" % value
		"signed":
			num_str = "%+.2f" % value
		"f2":
			num_str = "%.2f" % value
		_:
			num_str = "%d%%" % roundi(value * 100.0)
	lbl.text = "%s  %s" % [cap, num_str]

func _highlight_preset_buttons(active_idx: int) -> void:
	for i in preset_buttons.size():
		preset_buttons[i].set_pressed_no_signal(i == active_idx)

func _highlight_surface_buttons(active_idx: int) -> void:
	for i in surface_buttons.size():
		surface_buttons[i].set_pressed_no_signal(i == active_idx)

func _highlight_clarity_buttons(active_idx: int) -> void:
	for i in clarity_buttons.size():
		clarity_buttons[i].set_pressed_no_signal(i == active_idx)

func _highlight_glass_buttons(active_style: int) -> void:
	for i in glass_buttons.size():
		glass_buttons[i].set_pressed_no_signal(i == active_style)

func _highlight_lining_coverage_buttons(active_idx: int) -> void:
	for i in lining_coverage_buttons.size():
		lining_coverage_buttons[i].set_pressed_no_signal(i == active_idx)

func _highlight_lining_style_buttons(active_idx: int) -> void:
	for i in lining_style_buttons.size():
		lining_style_buttons[i].set_pressed_no_signal(i == active_idx)

func _match_lining_coverage(cfg: Dictionary) -> int:
	if not bool(cfg.get("back_lining", false)):
		return 0
	return 1 if clampi(int(round(float(cfg.get("lining_coverage", 1)))), 0, 1) == 0 else 2

func _match_lining_style(cfg: Dictionary) -> int:
	if not bool(cfg.get("lining_custom_color", false)):
		return 0
	var top_hex := str(cfg.get("lining_top_color", "")).to_lower()
	var bot_hex := str(cfg.get("lining_bottom_color", "")).to_lower()
	for i in range(1, Profile.LINING_STYLE_PRESETS.size()):
		var ls: Dictionary = Profile.LINING_STYLE_PRESETS[i]
		if top_hex == str(ls.get("lining_top_color", "")).to_lower() and bot_hex == str(ls.get("lining_bottom_color", "")).to_lower():
			return i
	return -1

func _highlight_lighting_buttons(active_mode: int) -> void:
	for i in lighting_buttons.size():
		lighting_buttons[i].set_pressed_no_signal(i == active_mode)

func _match_clarity_preset(cfg: Dictionary) -> int:
	var best := -1
	var best_err := 0.24
	var st := float(cfg.get("strength", 0.82))
	var fg := float(cfg.get("scatter_fog", 0.30))
	for i in Profile.CLARITY_PRESETS.size():
		var cp: Dictionary = Profile.CLARITY_PRESETS[i]
		var err := absf(st - float(cp.strength)) + absf(fg - float(cp.scatter_fog))
		if err < best_err:
			best_err = err
			best = i
	return best

func _match_surface_preset(cfg: Dictionary) -> int:
	var best := -1
	var best_err := 0.20
	for i in Profile.SURFACE_PRESETS.size():
		var sp: Dictionary = Profile.SURFACE_PRESETS[i]
		var err := absf(float(cfg.get("wave_amp", 0.22)) - float(sp.wave_amp)) + absf(float(cfg.get("ripple", 0.28)) - float(sp.ripple))
		if err < best_err:
			best_err = err
			best = i
	return best

func _match_preset(cfg: Dictionary) -> int:
	if cfg.has("preset"):
		var by_id := Profile.preset_index_by_id(str(cfg.preset))
		if by_id >= 0:
			return by_id
	for i in Profile.PRESETS.size():
		var p: Dictionary = Profile.PRESETS[i]
		if str(cfg.get("tint", "")).to_lower() == str(p.tint).to_lower() and absf(float(cfg.get("visibility_m", 0.0)) - float(p.visibility_m)) < 0.05:
			return i
	return -1

func bind(config: Dictionary, tank_name: String = "") -> void:
	syncing = true
	var cfg := Profile.normalized(config)
	if is_instance_valid(title):
		title.text = tank_name + " · 水体"
	enabled_box.set_pressed_no_signal(bool(cfg.enabled))
	translucency_box.set_pressed_no_signal(bool(cfg.fish_translucency))
	if is_instance_valid(back_lining_box):
		back_lining_box.set_pressed_no_signal(bool(cfg.back_lining))
	if is_instance_valid(lining_custom_box):
		lining_custom_box.set_pressed_no_signal(bool(cfg.get("lining_custom_color", false)))
	for key in color_buttons:
		(color_buttons[key] as ColorPickerButton).color = Color(str(cfg[key]))
	for key in sliders:
		var v := float(cfg[key])
		(sliders[key] as HSlider).set_value_no_signal(v)
		_value_label(key, v)
	var matched := _match_preset(cfg)
	if matched >= 0:
		current_preset_index = matched
		preset_picker.select(matched)
		_highlight_preset_buttons(matched)
	else:
		_highlight_preset_buttons(-1)
	_highlight_surface_buttons(_match_surface_preset(cfg))
	_highlight_clarity_buttons(_match_clarity_preset(cfg))
	_highlight_glass_buttons(clampi(int(round(float(cfg.get("glass_style", 1)))), 0, 3))
	_highlight_lining_coverage_buttons(_match_lining_coverage(cfg))
	_highlight_lining_style_buttons(_match_lining_style(cfg))
	_highlight_lighting_buttons(clampi(int(round(float(cfg.get("lighting_mode", 0)))), 0, 2))
	syncing = false
