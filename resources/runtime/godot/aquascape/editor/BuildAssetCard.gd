extends Button
## Modern Aquarium Ceramic Studio Asset Card:
## airy sky-tint thumbnail stage + category micro-badge + crisp title + 1-line spec subtitle.
const Style = preload("../hall/HallInterfaceStyle.gd")
var asset: Dictionary = {}
var owner_palette: Control
var payload: Dictionary = {}
var preview: TextureRect
var caption_label: Label
var sub_label: Label
var badge_panel: PanelContainer
var stage: PanelContainer

const META_SPECS := {
	"shell_rect": ["自由定制", "拖边调尺寸与圆角"],
	"shell_ellipse": ["自由定制", "椭圆/圆弧景窗缸"],
	"tank_0": ["小型缸", "即放即用 · 紧凑展区"],
	"tank_1": ["中型缸", "即放即用 · 走廊主景"],
	"tank_2": ["标准缸", "即放即用 · 宽幅观赏"],
	"parcel": ["6×7m", "向外自由扩建地板"],
	"parcel_erase": ["拆除", "移除空闲区域地块"],
	"parcel_height": ["1–10层", "每块独立调挑高"],
	"finish_brush": ["自由画笔", "拖刷 8 款场馆地材"],
	"finish": ["矩形铺装", "拉框整片铺设地材"],
	"finish_erase": ["还原", "恢复默认水磨石"],
	"floor": ["二层楼板", "架设夹层观景平台"],
	"floor_erase": ["拆楼板", "打通上下挑高空间"],
	"stair": ["跨层楼梯", "连通不同楼层平台"],
	"ceiling": ["天花吊顶", "覆顶并附带筒灯光"],
	"ceiling_erase": ["露空挑顶", "打开开放式通高顶"],
	"wall": ["隔断墙", "实心建筑内部分隔"],
	"door": ["通行门洞", "展厅动线出入口"],
	"window": ["观景窗洞", "通透借景装饰窗"],
	"half_wall": ["1.2m半墙", "低矮护栏与视线分区"],
	"wall_wainscot": ["墙裙墙", "木饰墙裙 + 压顶线"],
	"wall_pilaster": ["壁柱墙", "古典分段立柱造型"],
	"wall_recessed": ["框格墙", "立体凹面展陈壁龛"],
	"wall_rock": ["立体岩壁", "自然洞窟造景石墙"],
	"column": ["结构方柱", "现代展馆承重立柱"],
	"column_round": ["经典圆柱", "圆润中庭支撑柱"],
	"bench": ["观景长凳", "供游客驻足赏鱼"],
	"plinth": ["展品基座", "标本与科普立牌台"],
}

func setup_content(compact: bool) -> void:
	custom_minimum_size = Vector2(132, 106) if compact else Vector2(154, 134)
	var p := Style.pal()
	var cat_col: Color = Style.CATEGORY_COLORS.get(str(asset.get("category", "全部")), p.primary)
	var accent: Color = p.primary if Style.active_theme_id in ["scifi_sonar", "zelda_obsidian"] else cat_col
	var spec: Array = META_SPECS.get(str(asset.get("id", "")), [str(asset.get("category", "素材")), "点击或拖入场馆放置"])

	var r: int = mini(14, int(p.r_card))
	var lip: int = int(p.lip_px)
	var norm := Style.tactile_box(p.card_inner, p.border, p.lip, r, 7, 7, lip, 4)
	var hov_bg: Color = p.btn_hover
	var hov := Style.tactile_box(hov_bg, accent, p.border if Style.active_theme_id == "pop_arcade" else accent.darkened(0.22), r, 7, 7, lip, 7)
	var prs_bg: Color = Color(accent.r, accent.g, accent.b, 0.24) if p.dark else accent.lightened(0.84)
	var prs := Style.tactile_box(prs_bg, accent, p.border if Style.active_theme_id == "pop_arcade" else accent.darkened(0.25), r, 7, 7, lip, 8)
	prs.border_width_left = 2
	prs.border_width_right = 2
	prs.border_width_top = 2
	add_theme_stylebox_override("normal", norm)
	add_theme_stylebox_override("hover", hov)
	add_theme_stylebox_override("pressed", prs)
	add_theme_stylebox_override("hover_pressed", prs)

	var body := VBoxContainer.new()
	body.mouse_filter = Control.MOUSE_FILTER_IGNORE
	body.add_theme_constant_override("separation", 4)
	add_child(body)
	body.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	body.offset_left = 7; body.offset_right = -7; body.offset_top = 7; body.offset_bottom = -7

	# Genre-aware Studio Thumbnail Stage
	stage = PanelContainer.new()
	stage.mouse_filter = Control.MOUSE_FILTER_IGNORE
	stage.size_flags_vertical = Control.SIZE_EXPAND_FILL
	stage.add_theme_stylebox_override("panel", Style.card_stage())
	body.add_child(stage)

	var stage_layer := Control.new()
	stage_layer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	stage_layer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	stage_layer.size_flags_vertical = Control.SIZE_EXPAND_FILL
	stage.add_child(stage_layer)

	preview = TextureRect.new()
	preview.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	preview.offset_top = 4 if not compact else 2
	preview.custom_minimum_size.y = 56 if compact else 72
	preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	preview.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	preview.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	preview.mouse_filter = Control.MOUSE_FILTER_IGNORE
	preview.texture = asset.get("preview")
	stage_layer.add_child(preview)

	if not compact:
		badge_panel = PanelContainer.new()
		badge_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
		badge_panel.position = Vector2(2, 2)
		var bsb := StyleBoxFlat.new()
		if Style.active_theme_id == "pop_arcade":
			bsb.bg_color = p.cta
			bsb.border_color = p.border
			bsb.set_border_width_all(1)
		else:
			bsb.bg_color = Color(accent.r, accent.g, accent.b, 0.22 if p.dark else 0.14)
			bsb.border_color = Color(accent.r, accent.g, accent.b, 0.55 if p.dark else 0.35)
			bsb.set_border_width_all(1)
		bsb.set_corner_radius_all(int(p.r_pill))
		bsb.content_margin_left = 6; bsb.content_margin_right = 6
		bsb.content_margin_top = 1; bsb.content_margin_bottom = 1
		badge_panel.add_theme_stylebox_override("panel", bsb)
		stage_layer.add_child(badge_panel)
		var blbl := Label.new()
		blbl.text = str(spec[0])
		blbl.add_theme_font_size_override("font_size", 10)
		blbl.add_theme_color_override("font_color", p.ink if Style.active_theme_id == "pop_arcade" else (p.glow if p.dark else accent.darkened(0.20)))
		blbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
		badge_panel.add_child(blbl)

	var footer := VBoxContainer.new()
	footer.mouse_filter = Control.MOUSE_FILTER_IGNORE
	footer.add_theme_constant_override("separation", 1)
	body.add_child(footer)

	caption_label = Label.new()
	caption_label.text = asset.label
	caption_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	caption_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	caption_label.add_theme_font_size_override("font_size", 13 if compact else 14)
	caption_label.add_theme_color_override("font_color", p.ink)
	caption_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	footer.add_child(caption_label)

	if not compact:
		sub_label = Label.new()
		sub_label.text = str(spec[1])
		sub_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		sub_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		sub_label.add_theme_font_size_override("font_size", 11)
		sub_label.add_theme_color_override("font_color", p.muted)
		sub_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
		footer.add_child(sub_label)

	toggled.connect(func(active: bool):
		var cp := Style.pal()
		caption_label.add_theme_color_override("font_color", (cp.glow if cp.dark else accent.darkened(0.20)) if active else cp.ink)
		if is_instance_valid(sub_label):
			sub_label.add_theme_color_override("font_color", cp.ink if active else cp.muted))


func _get_drag_data(_at: Vector2) -> Variant:
	var drag_preview := PanelContainer.new()
	drag_preview.add_theme_stylebox_override("panel", Style.museum_card(12, 8, 6))
	var box := VBoxContainer.new()
	drag_preview.add_child(box)
	var picture := TextureRect.new()
	picture.texture = preview.texture
	picture.custom_minimum_size = Vector2(116, 78)
	picture.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	picture.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	picture.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	box.add_child(picture)
	var label := Label.new()
	label.text = "＋ " + str(asset.label)
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.add_theme_color_override("font_color", Style.INK)
	box.add_child(label)
	set_drag_preview(drag_preview)
	payload = {"build_asset": asset.id, "scope": owner_palette.scope, "placed": false}
	owner_palette.drag_started.emit(asset.id)
	return payload


func _notification(what: int) -> void:
	if what == NOTIFICATION_DRAG_END and is_instance_valid(owner_palette) and not payload.is_empty():
		owner_palette.drag_finished.emit(payload.get("placed", false))
		payload = {}
