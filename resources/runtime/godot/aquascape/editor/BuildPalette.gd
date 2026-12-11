extends PanelContainer
## Expandable tycoon asset drawer paired with the bottom icon dock.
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
var title_label: Label
var title_icon: TextureRect
var count_label: Label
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
        add_theme_stylebox_override("panel", Style.dark_pod(16, 12, 10))

    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 8)
    add_child(body)

    ribbon_box = PanelContainer.new()
    if not compact:
        ribbon_box.add_theme_stylebox_override("panel", Style.ribbon(Style.TEAL, 10))
    else:
        ribbon_box.add_theme_stylebox_override("panel", StyleBoxEmpty.new())
    body.add_child(ribbon_box)

    header = HBoxContainer.new()
    header.add_theme_constant_override("separation", 10)
    ribbon_box.add_child(header)

    if not compact:
        title_icon = TextureRect.new()
        title_icon.texture = Icons.get_icon("all", 1)
        title_icon.custom_minimum_size = Vector2(20, 20)
        title_icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
        title_icon.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
        header.add_child(title_icon)

    title_label = Label.new()
    title_label.text = title_value
    title_label.add_theme_font_size_override("font_size", 18 if compact else 17)
    title_label.add_theme_color_override("font_color", Color.WHITE)
    header.add_child(title_label)

    count_label = Label.new()
    count_label.add_theme_font_size_override("font_size", 13)
    count_label.add_theme_color_override("font_color", Color("#dbf5f0"))
    if compact:
        count_label.hide()
    header.add_child(count_label)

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
        # Category navigation lives on BottomDock in hall mode; keep tabs hidden & synced for API/QA.
        tabs.hide()
        var spacer := Control.new()
        spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
        header.add_child(spacer)

    var groups: Array = []
    for item in entries:
        if item.category not in groups:
            groups.append(item.category)
            category.add_item(item.category)
            tabs.add_tab(item.category)
    tabs.tab_changed.connect(func(index): category.select(index); refresh())
    category.item_selected.connect(func(index): tabs.current_tab = index; refresh())

    search = LineEdit.new()
    search.placeholder_text = "搜索物件..."
    search.clear_button_enabled = true
    search.custom_minimum_size.x = 190 if compact else 210
    header.add_child(search)
    search.text_changed.connect(func(_s): refresh())

    var scroll := ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    body.add_child(scroll)

    cards = HBoxContainer.new()
    cards.add_theme_constant_override("separation", 8)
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

func refresh() -> void:
    (cards.get_parent() as ScrollContainer).scroll_horizontal = 0
    for child in cards.get_children():
        cards.remove_child(child)
        child.queue_free()
    var active_cat := category.get_item_text(category.selected) if category.selected >= 0 else "全部"
    if scope != "tank" and is_instance_valid(ribbon_box):
        var accent: Color = Style.CATEGORY_COLORS.get(active_cat, Style.TEAL)
        ribbon_box.add_theme_stylebox_override("panel", Style.ribbon(accent, 10))
        title_label.text = "全部建造素材" if active_cat == "全部" else active_cat
        if is_instance_valid(title_icon):
            title_icon.texture = Icons.get_icon(CAT_ICONS.get(active_cat, "all"), 1)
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
        b.tooltip_text = item.label + " · " + item.category + "\n拖入场景或点击放置"
        b.focus_mode = Control.FOCUS_NONE
        b.toggle_mode = true
        b.button_group = card_group
        b.button_pressed = item.id == selected_asset
        b.pressed.connect(func(): selected_asset = item.id; chosen.emit(item.id))
        cards.add_child(b)
        shown += 1
    if is_instance_valid(count_label):
        count_label.text = "·  %d 项" % shown

func show_category(title_text: String) -> void:
    search.clear()
    for index in tabs.tab_count:
        if tabs.get_tab_title(index) == title_text:
            tabs.current_tab = index
            category.select(index)
            refresh()
            return
