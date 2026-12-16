extends PanelContainer
## Modern Ceramic White Studio Build Catalog Drawer.
## Clean integrated header + sky-studio showcase cards + contextual guidance.
const Style = preload("../hall/HallInterfaceStyle.gd")
const Icons = preload("../hall/HallPixelIcons.gd")
signal chosen(id: String)
signal drag_started(id: String)
signal drag_finished(placed: bool)
var scope := ""
var entries: Array = []
var category: OptionButton
var tabs: TabBar
var search: LineEdit
var cards: HBoxContainer
var hint: Label
var header: HBoxContainer
var ribbon_box: PanelContainer
var icon_badge: PanelContainer
var title_label: Label
var title_icon: TextureRect
var count_pill: PanelContainer
var count_label: Label
var subtitle_label: Label
var close_button: Button
var selected_asset := ""

const CAT_ICONS := {
	"全部": "all",
	"展缸": "tank",
	"模块展缸": "prefab_tank",
	"墙和柱": "wall",
	"地面": "floor",
	"楼梯楼板": "stairs",
	"天花": "ceiling",
	"家具": "furniture",
}

const CAT_TITLES := {
	"全部": "全部建造素材",
	"展缸": "自由定制展缸",
	"模块展缸": "模块成品展缸",
	"墙和柱": "隔墙与建筑立柱",
	"地面": "地面与地块扩建",
	"楼梯楼板": "楼层挑高与楼梯",
	"天花": "天花吊顶与天窗",
	"家具": "场馆休息与展陈家具",
}

const CAT_HINTS := {
	"全部": "点击卡片或直接拖入场馆放置，右键 / Esc 退出工具",
	"展缸": "放置后点击展缸，可用右侧彩色书签自由编辑形状、水光与造景",
	"模块展缸": "开箱即用的成品展缸，自带水体与展台，拖入场馆即可放鱼",
	"墙和柱": "拖动绘制建筑内墙、门洞与观景窗，支持 8 种墙体造型",
	"地面": "扩建 6×7m 场馆地块，或用自由画笔涂刷多款大理石/木纹地板",
	"楼梯楼板": "按区域独立调 1–10 层挑高，架设二层平台与跨层楼梯",
	"天花": "覆盖带暖光筒灯的吊顶，或局部打开露空挑高空间",
	"家具": "布置观景长凳与展品基座，提升游客停留观赏体验",
}

func setup(title_value: String, items: Array, scope_value: String) -> void:
	scope = scope_value
	entries = items.duplicate(true)
	var compact := scope == "tank"
	if compact:
		var style := StyleBoxFlat.new()
		style.bg_color = Color("122e39")
		style.border_color = Color("355563")
		style.set_border_width_all(1)
		style.content_margin_left = 14; style.content_margin_right = 14
		style.content_margin_top = 8; style.content_margin_bottom = 6
		add_theme_stylebox_override("panel", style)
	else:
		add_theme_stylebox_override("panel", Style.museum_card(18, 16, 12))

	var body := VBoxContainer.new()
	body.add_theme_constant_override("separation", 10)
	add_child(body)

	# Sleek integrated light studio header (NO screaming solid-color stripe!)
	ribbon_box = PanelContainer.new()
	var hsb := StyleBoxFlat.new()
	hsb.bg_color = Color(0, 0, 0, 0)
	hsb.border_color = Color("#e3eef7")
	hsb.border_width_bottom = 1 if not compact else 0
	hsb.content_margin_bottom = 8 if not compact else 0
	ribbon_box.add_theme_stylebox_override("panel", hsb)
	body.add_child(ribbon_box)

	header = HBoxContainer.new()
	header.add_theme_constant_override("separation", 10)
	header.alignment = BoxContainer.ALIGNMENT_CENTER
	ribbon_box.add_child(header)

	if not compact:
		icon_badge = PanelContainer.new()
		icon_badge.add_theme_stylebox_override("panel", Style.pill(Color("#e8f3ff"), Color("#c3def8"), 7, 5))
		header.add_child(icon_badge)
		title_icon = TextureRect.new()
		title_icon.texture = Icons.get_icon("all", 1)
		title_icon.custom_minimum_size = Vector2(18, 18)
		title_icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		title_icon.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		icon_badge.add_child(title_icon)

	title_label = Label.new()
	title_label.text = title_value
	title_label.add_theme_font_size_override("font_size", 17)
	title_label.add_theme_color_override("font_color", Color.WHITE if compact else Style.INK)
	header.add_child(title_label)

	count_pill = PanelContainer.new()
	count_pill.add_theme_stylebox_override("panel", Style.pill(Color("#edf5fd"), Color("#cfe2f5"), 9, 2))
	if compact:
		count_pill.hide()
	header.add_child(count_pill)
	count_label = Label.new()
	count_label.add_theme_font_size_override("font_size", 12)
	count_label.add_theme_color_override("font_color", Style.TEAL_DARK)
	count_pill.add_child(count_label)

	if not compact:
		subtitle_label = Label.new()
		subtitle_label.text = CAT_HINTS["全部"]
		subtitle_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		subtitle_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		subtitle_label.clip_text = true
		subtitle_label.add_theme_font_size_override("font_size", 12)
		subtitle_label.add_theme_color_override("font_color", Style.MUTED)
		header.add_child(subtitle_label)

	category = OptionButton.new()
	category.add_item("全部")
	category.hide()
	header.add_child(category)

	tabs = TabBar.new()
	tabs.tab_alignment = TabBar.ALIGNMENT_LEFT
	tabs.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	tabs.add_theme_font_size_override("font_size", 15)
	tabs.add_tab("全部")
	header.add_child(tabs)
	if not compact:
		tabs.hide()

	var groups: Array = []
	for item in entries:
		if item.category not in groups:
			groups.append(item.category)
			category.add_item(item.category)
			tabs.add_tab(item.category)
	tabs.tab_changed.connect(func(index): category.select(index); refresh())
	category.item_selected.connect(func(index): tabs.current_tab = index; refresh())

	search = LineEdit.new()
	search.placeholder_text = "搜索素材..."
	search.clear_button_enabled = true
	search.custom_minimum_size.x = 185 if compact else 200
	header.add_child(search)
	search.text_changed.connect(func(_s): refresh())

	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	body.add_child(scroll)

	cards = HBoxContainer.new()
	cards.add_theme_constant_override("separation", 10)
	scroll.add_child(cards)

	hint = Label.new()
	hint.text = "拖出卡片放入场景，或点击卡片后放置。选中物件后，在右侧调整属性。"
	hint.add_theme_font_size_override("font_size", 13)
	body.add_child(hint)
	if not compact:
		hint.hide()
	refresh()


func set_preview(id: String, texture: Texture2D) -> void:
	for item in entries:
		if item.id == id:
			item.preview = texture
	for card in cards.get_children():
		if card.asset.id == id:
			card.preview.texture = texture


func apply_theme_style() -> void:
	if scope == "tank":
		return
	var p := Style.pal()
	theme = Style.create()
	add_theme_stylebox_override("panel", Style.museum_card(int(p.r_card), 16, 12))
	if is_instance_valid(ribbon_box):
		var hsb := StyleBoxFlat.new()
		hsb.bg_color = Color(0, 0, 0, 0)
		hsb.border_color = Color(p.border.r, p.border.g, p.border.b, 0.55)
		hsb.border_width_bottom = 1 if Style.active_theme_id != "pop_arcade" else 2
		hsb.content_margin_bottom = 8
		ribbon_box.add_theme_stylebox_override("panel", hsb)
	if is_instance_valid(title_label):
		title_label.add_theme_color_override("font_color", p.ink)
	if is_instance_valid(subtitle_label):
		subtitle_label.add_theme_color_override("font_color", p.muted)
	if is_instance_valid(header):
		for child in header.get_children():
			if child is Button:
				if child.text.contains("异形缸"):
					Style.cta_gold(child)
				elif child.text == "收起":
					Style.style_capsule_chip(child, p.muted, 10, 4)
	refresh()


func refresh() -> void:
	(cards.get_parent() as ScrollContainer).scroll_horizontal = 0
	for child in cards.get_children():
		cards.remove_child(child)
		child.queue_free()
	var active_cat := category.get_item_text(category.selected) if category.selected >= 0 else "全部"
	if scope != "tank":
		var p := Style.pal()
		var accent: Color = p.primary if Style.active_theme_id in ["scifi_sonar", "zelda_obsidian"] else Style.CATEGORY_COLORS.get(active_cat, p.primary)
		title_label.text = str(CAT_TITLES.get(active_cat, active_cat))
		title_label.add_theme_color_override("font_color", p.ink)
		if is_instance_valid(subtitle_label):
			subtitle_label.text = str(CAT_HINTS.get(active_cat, ""))
			subtitle_label.add_theme_color_override("font_color", p.muted)
		if is_instance_valid(title_icon):
			title_icon.texture = Icons.get_icon(CAT_ICONS.get(active_cat, "all"), 1)
		if is_instance_valid(icon_badge):
			icon_badge.add_theme_stylebox_override("panel", Style.pill(Color(accent.r, accent.g, accent.b, 0.22 if p.dark else 0.14), Color(accent.r, accent.g, accent.b, 0.55 if p.dark else 0.35), 7, 5))
		if is_instance_valid(count_pill):
			var cbg: Color = p.cta if Style.active_theme_id == "pop_arcade" else Color(accent.r, accent.g, accent.b, 0.22 if p.dark else 0.12)
			var cbdr: Color = p.border if Style.active_theme_id == "pop_arcade" else Color(accent.r, accent.g, accent.b, 0.50 if p.dark else 0.30)
			count_pill.add_theme_stylebox_override("panel", Style.pill(cbg, cbdr, 9, 2))
			count_label.add_theme_color_override("font_color", p.ink if Style.active_theme_id == "pop_arcade" else (p.glow if p.dark else accent.darkened(0.20)))

	var card_group := ButtonGroup.new()
	var shown := 0
	for item in entries:
		if category.selected > 0 and category.get_item_text(category.selected) != item.category:
			continue
		if not search.text.is_empty() and not item.label.to_lower().contains(search.text.to_lower()):
			continue
		var b = preload("res://scripts/aquarium/editor/BuildAssetCard.gd").new()
		b.asset = item
		b.owner_palette = self
		b.setup_content(scope == "tank")
		b.tooltip_text = item.label + " · " + item.category + "\n点击或拖入场馆放置"
		b.focus_mode = Control.FOCUS_NONE
		b.toggle_mode = true
		b.button_group = card_group
		b.button_pressed = item.id == selected_asset
		b.pressed.connect(func(): selected_asset = item.id; chosen.emit(item.id))
		cards.add_child(b)
		shown += 1
	if is_instance_valid(count_label):
		count_label.text = "%d 项" % shown
	if scope != "tank" and is_instance_valid(search):
		search.visible = shown > 5 or not search.text.is_empty()


func show_category(title_text: String) -> void:
	search.clear()
	for index in tabs.tab_count:
		if tabs.get_tab_title(index) == title_text:
			tabs.current_tab = index
			category.select(index)
			refresh()
			return
