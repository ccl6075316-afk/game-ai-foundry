extends PanelContainer
## Categorized, searchable visual catalog for all 202 aquascape props inside a shell tank.
signal prop_chosen(id: String)

const Style = preload("../hall/HallInterfaceStyle.gd")
const Icons = preload("../hall/HallPixelIcons.gd")
const Interior = preload("ShellInterior.gd")

const GROUPS := ["全部", "水草", "石头", "沉木", "珊瑚/海葵", "摆件"]
const GROUP_ICONS := ["all", "plant", "rock", "wood", "coral", "decor"]
const ENV_FILTERS := ["全部水域", "淡水", "海水", "水面顶挂"]

static var _thumb_cache: Dictionary = {}
static var _placeholder_cache: Dictionary = {}

var ribbon_box: PanelContainer
var title_icon: TextureRect
var title_label: Label
var tabs: TabBar
var group_buttons: Array[Button] = []
var env_filter: OptionButton
var search: LineEdit
var scroll: ScrollContainer
var cards: HBoxContainer
var selected_id := ""
var entries: Array = []
var card_by_id: Dictionary = {}

var _thumb_vp: SubViewport
var _thumb_world: Node3D
var _thumb_cam: Camera3D
var _render_queue: Array[String] = []
var _render_active_id := ""
var _render_active_node: Node3D
var _render_wait := 0


static func group_of(asset: Dictionary) -> String:
    var cat := str(asset.get("category", "decor"))
    match cat:
        "plant":
            return "水草"
        "rock", "gravel":
            return "石头"
        "wood":
            return "沉木"
        "scleractinian", "octocoral", "anemone", "sponge", "invertebrate":
            return "珊瑚/海葵"
        _:
            return "摆件"


static func is_marine(asset: Dictionary) -> bool:
    if str(asset.get("environment", "")) == "marine":
        return true
    return str(asset.get("category", "")) in ["scleractinian", "octocoral", "anemone", "sponge", "invertebrate"]


static func is_top_anchor(asset: Dictionary) -> bool:
    return str(asset.get("placement_anchor", "")) in ["water_surface", "top_hang"]


static func _placeholder_for(group: String) -> Texture2D:
    if _placeholder_cache.has(group):
        return _placeholder_cache[group]
    var palette := {
        "水草": Color("#3c8c68"),
        "石头": Color("#6d7b80"),
        "沉木": Color("#7c5d41"),
        "珊瑚/海葵": Color("#b76678"),
        "摆件": Color("#4e7688"),
    }
    var fill: Color = palette.get(group, Color("#4e7688"))
    var img := Image.create_empty(64, 48, false, Image.FORMAT_RGBA8)
    img.fill(Color("#193842"))
    for y in range(8, 40):
        for x in range(14, 50):
            if (x - 32) * (x - 32) / 280.0 + (y - 24) * (y - 24) / 220.0 <= 1.0:
                img.set_pixel(x, y, fill)
    var tex := ImageTexture.create_from_image(img)
    _placeholder_cache[group] = tex
    return tex


func _ready() -> void:
    name = "ShellPropPalette"
    theme = Style.create()
    add_theme_stylebox_override("panel", Style.museum_card(16, 12, 10))
    set_anchors_and_offsets_preset(Control.PRESET_BOTTOM_WIDE)
    offset_left = 18
    offset_right = -468
    offset_top = -302
    offset_bottom = -96
    grow_vertical = Control.GROW_DIRECTION_BEGIN
    var body := VBoxContainer.new()
    body.add_theme_constant_override("separation", 8)
    add_child(body)

    ribbon_box = PanelContainer.new()
    ribbon_box.add_theme_stylebox_override("panel", Style.ribbon(Style.TEAL, 10))
    body.add_child(ribbon_box)

    var header := HBoxContainer.new()
    header.add_theme_constant_override("separation", 8)
    ribbon_box.add_child(header)

    title_icon = TextureRect.new()
    title_icon.texture = Icons.get_icon("plant", 1)
    title_icon.custom_minimum_size = Vector2(20, 20)
    title_icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    title_icon.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    header.add_child(title_icon)

    title_label = Label.new()
    title_label.text = "造景目录"
    title_label.add_theme_font_size_override("font_size", 16)
    title_label.add_theme_color_override("font_color", Color.WHITE)
    header.add_child(title_label)

    # Keep TabBar hidden & synced for QA/API compatibility; show crisp pixel-icon category buttons.
    tabs = TabBar.new()
    tabs.hide()
    for g in GROUPS:
        tabs.add_tab(g)
    tabs.tab_changed.connect(func(_i): refresh())
    header.add_child(tabs)

    var btn_row := HBoxContainer.new()
    btn_row.add_theme_constant_override("separation", 5)
    btn_row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    header.add_child(btn_row)
    for idx in GROUPS.size():
        var g: String = GROUPS[idx]
        var b := Button.new()
        b.text = g
        b.icon = Icons.get_icon(GROUP_ICONS[idx], 1)
        b.toggle_mode = true
        b.focus_mode = Control.FOCUS_NONE
        b.add_theme_font_size_override("font_size", 13)
        b.add_theme_constant_override("h_separation", 4)
        Style.style_dark_button(b, Style.CATEGORY_COLORS.get(g, Style.TEAL), 8, 8, 4)
        var target_idx := idx
        b.pressed.connect(func(): tabs.current_tab = target_idx)
        btn_row.add_child(b)
        group_buttons.append(b)

    env_filter = OptionButton.new()
    env_filter.add_theme_font_size_override("font_size", 13)
    for item in ENV_FILTERS:
        env_filter.add_item(item)
    env_filter.item_selected.connect(func(_i): refresh())
    header.add_child(env_filter)

    search = LineEdit.new()
    search.placeholder_text = "搜索造景 / ID"
    search.clear_button_enabled = true
    search.custom_minimum_size.x = 165
    search.text_changed.connect(func(_s): refresh())
    header.add_child(search)

    scroll = ScrollContainer.new()
    scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
    scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
    body.add_child(scroll)

    cards = HBoxContainer.new()
    cards.add_theme_constant_override("separation", 8)
    scroll.add_child(cards)

    _load_entries()
    refresh()
    hide()


func _load_entries() -> void:
    entries.clear()
    var assets := Interior.assets()
    for id in assets:
        var item: Dictionary = assets[id]
        entries.append({
            "id": id,
            "name_zh": str(item.get("name_zh", id)),
            "scientific_name": str(item.get("scientific_name", "")),
            "group": group_of(item),
            "env": str(item.get("environment", "")),
            "marine": is_marine(item),
            "top_anchor": is_top_anchor(item),
            "algae": Interior.supports_algae(id),
            "material_dir": str(item.get("material_dir", "")),
            "model": str(item.get("model", "")),
        })
    if selected_id.is_empty() and not entries.is_empty():
        selected_id = entries[0].id


func set_selected(id: String) -> void:
    selected_id = id
    for key in card_by_id:
        var btn: Button = card_by_id[key]
        if is_instance_valid(btn):
            btn.set_pressed_no_signal(key == selected_id)


func refresh() -> void:
    if cards == null:
        return
    scroll.scroll_horizontal = 0
    for child in cards.get_children():
        cards.remove_child(child)
        child.queue_free()
    card_by_id.clear()
    _render_queue.clear()

    var active_group: String = GROUPS[tabs.current_tab]
    if is_instance_valid(ribbon_box):
        ribbon_box.add_theme_stylebox_override("panel", Style.ribbon(Style.CATEGORY_COLORS.get(active_group, Style.TEAL), 10))
    if is_instance_valid(title_icon):
        title_icon.texture = Icons.get_icon(GROUP_ICONS[tabs.current_tab], 1)
    for idx in group_buttons.size():
        group_buttons[idx].set_pressed_no_signal(idx == tabs.current_tab)
    var env_idx := env_filter.selected
    var term := search.text.strip_edges().to_lower()
    var group := ButtonGroup.new()
    var shown := 0

    for item in entries:
        if active_group != "全部" and item.group != active_group:
            continue
        if env_idx == 1 and (item.env != "freshwater" and item.marine):
            continue
        if env_idx == 2 and not item.marine:
            continue
        if env_idx == 3 and not item.top_anchor:
            continue
        if not term.is_empty():
            var hay: String = (str(item.name_zh) + " " + str(item.id) + " " + str(item.scientific_name)).to_lower()
            if not hay.contains(term):
                continue

        var btn := Button.new()
        btn.custom_minimum_size = Vector2(128, 126)
        btn.toggle_mode = true
        btn.button_group = group
        btn.focus_mode = Control.FOCUS_NONE
        btn.set_pressed_no_signal(item.id == selected_id)
        btn.add_theme_stylebox_override("normal", Style.tactile_box(Style.CARD_INNER, Style.SAND_BORDER, Style.SAND_LIP, 11, 5, 5, 3))
        btn.add_theme_stylebox_override("hover", Style.tactile_box(Color("#fffaf0"), Style.GOLD, Style.GOLD_DARK, 11, 5, 5, 3))
        btn.add_theme_stylebox_override("pressed", Style.tactile_box(Style.TEAL, Style.CYAN_GLOW, Style.TEAL_DARK, 11, 5, 5, 3))
        btn.add_theme_stylebox_override("hover_pressed", Style.tactile_box(Style.TEAL, Style.CYAN_GLOW, Style.TEAL_DARK, 11, 5, 5, 3))
        var tags: Array[String] = [item.group]
        if item.top_anchor:
            tags.append("水面顶挂")
        elif item.marine:
            tags.append("海水")
        elif item.env == "freshwater":
            tags.append("淡水")
        if item.algae:
            tags.append("可生藻")
        btn.tooltip_text = "%s (%s)\n%s" % [item.name_zh, item.id, " · ".join(tags)]

        var vbox := VBoxContainer.new()
        vbox.mouse_filter = Control.MOUSE_FILTER_IGNORE
        vbox.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
        vbox.offset_left = 6
        vbox.offset_right = -6
        vbox.offset_top = 6
        vbox.offset_bottom = -6
        vbox.add_theme_constant_override("separation", 3)
        btn.add_child(vbox)

        var stage := PanelContainer.new()
        stage.mouse_filter = Control.MOUSE_FILTER_IGNORE
        stage.add_theme_stylebox_override("panel", Style.box(Color("#14313f"), Color("#295367"), 7, 3, 3))
        vbox.add_child(stage)

        var preview := TextureRect.new()
        preview.custom_minimum_size = Vector2(108, 66)
        preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
        preview.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
        preview.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
        preview.mouse_filter = Control.MOUSE_FILTER_IGNORE
        preview.texture = _initial_thumbnail(item)
        stage.add_child(preview)
        btn.set_meta("preview", preview)

        var lbl := Label.new()
        lbl.text = item.name_zh
        lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
        lbl.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
        lbl.add_theme_font_size_override("font_size", 13)
        lbl.add_theme_color_override("font_color", Style.INK)
        lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
        vbox.add_child(lbl)

        var sub := Label.new()
        sub.text = "顶挂" if item.top_anchor else ("海水" if item.marine else ("淡水" if item.env == "freshwater" else item.group))
        sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
        sub.add_theme_font_size_override("font_size", 11)
        sub.add_theme_color_override("font_color", Style.MUTED)
        sub.mouse_filter = Control.MOUSE_FILTER_IGNORE
        vbox.add_child(sub)

        btn.toggled.connect(func(active: bool):
            lbl.add_theme_color_override("font_color", Color.WHITE if active else Style.INK)
            sub.add_theme_color_override("font_color", Color("#cde9de") if active else Style.MUTED)
        )
        if item.id == selected_id:
            lbl.add_theme_color_override("font_color", Color.WHITE)
            sub.add_theme_color_override("font_color", Color("#cde9de"))

        var asset_id: String = item.id
        btn.pressed.connect(func():
            selected_id = asset_id
            prop_chosen.emit(asset_id)
        )
        cards.add_child(btn)
        card_by_id[asset_id] = btn
        shown += 1

        if not _thumb_cache.has(asset_id):
            _render_queue.append(asset_id)

    title_label.text = "造景目录 · %d / %d" % [shown, entries.size()]


func _initial_thumbnail(item: Dictionary) -> Texture2D:
    if _thumb_cache.has(item.id):
        return _thumb_cache[item.id]
    if not item.material_dir.is_empty():
        var front_path: String = item.material_dir + "/" + item.id + "-front.png"
        if ResourceLoader.exists(front_path):
            var tex: Variant = load(front_path)
            if tex is Texture2D:
                _thumb_cache[item.id] = tex
                return tex
    return _placeholder_for(item.group)


func _ensure_thumb_rig() -> void:
    if is_instance_valid(_thumb_vp):
        return
    _thumb_vp = SubViewport.new()
    _thumb_vp.size = Vector2i(128, 96)
    _thumb_vp.own_world_3d = true
    _thumb_vp.transparent_bg = false
    _thumb_vp.render_target_update_mode = SubViewport.UPDATE_DISABLED
    add_child(_thumb_vp)

    _thumb_world = Node3D.new()
    _thumb_vp.add_child(_thumb_world)

    var env := WorldEnvironment.new()
    env.environment = Environment.new()
    env.environment.background_mode = Environment.BG_COLOR
    env.environment.background_color = Color("#1b3f4a")
    env.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.environment.ambient_light_color = Color("#d7eceb")
    env.environment.ambient_light_energy = 0.85
    _thumb_world.add_child(env)

    var key_light := DirectionalLight3D.new()
    key_light.rotation_degrees = Vector3(-42, 32, 0)
    key_light.light_energy = 0.95
    _thumb_world.add_child(key_light)

    _thumb_cam = Camera3D.new()
    _thumb_cam.projection = Camera3D.PROJECTION_ORTHOGONAL
    _thumb_cam.near = 0.01
    _thumb_cam.far = 60.0
    _thumb_world.add_child(_thumb_cam)


func _process(_delta: float) -> void:
    if not visible or DisplayServer.get_name() == "headless":
        return
    if not _render_active_id.is_empty():
        _render_wait -= 1
        if _render_wait > 0:
            return
        if is_instance_valid(_thumb_vp):
            var img: Image = _thumb_vp.get_texture().get_image()
            if img != null and not img.is_empty():
                var tex := ImageTexture.create_from_image(img)
                _thumb_cache[_render_active_id] = tex
                if card_by_id.has(_render_active_id) and is_instance_valid(card_by_id[_render_active_id]):
                    var preview: TextureRect = card_by_id[_render_active_id].get_meta("preview")
                    if is_instance_valid(preview):
                        preview.texture = tex
            _thumb_vp.render_target_update_mode = SubViewport.UPDATE_DISABLED
        if is_instance_valid(_render_active_node):
            _render_active_node.queue_free()
        _render_active_node = null
        _render_active_id = ""
        return

    if _render_queue.is_empty():
        return
    var next_id := _pick_visible_queued_id()
    if next_id.is_empty():
        return
    if _thumb_cache.has(next_id):
        return
    var asset: Dictionary = Interior.assets().get(next_id, {})
    var model_path := str(asset.get("model", ""))
    if model_path.is_empty() or not ResourceLoader.exists(model_path):
        return
    var scene := load(model_path) as PackedScene
    if scene == null:
        return
    _ensure_thumb_rig()
    var instance := scene.instantiate() as Node3D
    if instance == null:
        return
    _thumb_world.add_child(instance)
    var box := _compute_bounds(instance)
    var center := box.get_center()
    var span := maxf(maxf(box.size.x, box.size.y), maxf(box.size.z, 0.05))
    _thumb_cam.size = span * 1.45
    _thumb_cam.position = center + Vector3(span * 1.6, span * 0.9, span * 2.1)
    _thumb_cam.look_at(center, Vector3.UP)
    _thumb_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
    _render_active_id = next_id
    _render_active_node = instance
    _render_wait = 2


func _pick_visible_queued_id() -> String:
    var view_left := float(scroll.scroll_horizontal) - 160.0
    var view_right := float(scroll.scroll_horizontal) + scroll.size.x + 320.0
    for i in _render_queue.size():
        var id := _render_queue[i]
        if card_by_id.has(id) and is_instance_valid(card_by_id[id]):
            var x: float = card_by_id[id].position.x
            if x >= view_left and x <= view_right:
                _render_queue.remove_at(i)
                return id
    return _render_queue.pop_front()


func _compute_bounds(root: Node3D) -> AABB:
    var box := AABB()
    var first := true
    for child: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false):
        var local := child.get_aabb()
        var xform := root.global_transform.affine_inverse() * child.global_transform
        var transformed := xform * local
        box = transformed if first else box.merge(transformed)
        first = false
    return box if not first else AABB(Vector3(-0.25, 0, -0.25), Vector3(0.5, 0.5, 0.5))


func _exit_tree() -> void:
    if is_instance_valid(_render_active_node):
        _render_active_node.queue_free()
    if is_instance_valid(_thumb_vp):
        _thumb_vp.queue_free()
