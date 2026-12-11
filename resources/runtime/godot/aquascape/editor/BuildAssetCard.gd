extends Button
## Tactile tycoon asset card: dark marine thumbnail frame + crisp cream footer.
const Style = preload("../hall/HallInterfaceStyle.gd")
var asset: Dictionary = {}
var owner_palette: Control
var payload: Dictionary = {}
var preview: TextureRect
var caption_label: Label
var stage: PanelContainer

func setup_content(compact: bool) -> void:
    custom_minimum_size = Vector2(130, 102) if compact else Vector2(128, 114)
    var norm := Style.tactile_box(Color("#f7f9f5"), Color("#bfd3ce"), Color("#9cb6b0"), 11, 5, 5, 3)
    var hov := Style.tactile_box(Color("#eefaf7"), Style.CYAN_GLOW, Style.TEAL, 11, 5, 5, 3)
    var prs := Style.tactile_box(Style.TEAL, Style.CYAN_GLOW, Style.TEAL_DARK, 11, 5, 5, 3)
    add_theme_stylebox_override("normal", norm)
    add_theme_stylebox_override("hover", hov)
    add_theme_stylebox_override("pressed", prs)
    add_theme_stylebox_override("hover_pressed", prs)

    var body := VBoxContainer.new()
    body.mouse_filter = Control.MOUSE_FILTER_IGNORE
    body.add_theme_constant_override("separation", 4)
    add_child(body)
    body.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
    body.offset_left = 6; body.offset_right = -6; body.offset_top = 6; body.offset_bottom = -6

    stage = PanelContainer.new()
    stage.mouse_filter = Control.MOUSE_FILTER_IGNORE
    stage.size_flags_vertical = Control.SIZE_EXPAND_FILL
    stage.add_theme_stylebox_override("panel", Style.box(Color("#14313f"), Color("#295367"), 7, 3, 3))
    body.add_child(stage)

    preview = TextureRect.new()
    preview.custom_minimum_size.y = 58 if compact else 68
    preview.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
    preview.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    preview.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    preview.mouse_filter = Control.MOUSE_FILTER_IGNORE
    preview.texture = asset.get("preview")
    stage.add_child(preview)

    caption_label = Label.new()
    caption_label.text = asset.label
    caption_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    caption_label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
    caption_label.add_theme_font_size_override("font_size", 13 if compact else 14)
    caption_label.add_theme_color_override("font_color", Style.INK)
    caption_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
    body.add_child(caption_label)

    toggled.connect(func(active: bool):
        caption_label.add_theme_color_override("font_color", Color.WHITE if active else Style.INK))

func _get_drag_data(_at: Vector2) -> Variant:
    var drag_preview := PanelContainer.new()
    drag_preview.add_theme_stylebox_override("panel", Style.dark_pod(10, 8, 6))
    var box := VBoxContainer.new()
    drag_preview.add_child(box)
    var picture := TextureRect.new()
    picture.texture = preview.texture
    picture.custom_minimum_size = Vector2(110, 74)
    picture.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
    picture.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
    picture.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
    box.add_child(picture)
    var label := Label.new()
    label.text = "＋ " + str(asset.label)
    label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    label.add_theme_color_override("font_color", Color.WHITE)
    box.add_child(label)
    set_drag_preview(drag_preview)
    payload = {"build_asset": asset.id, "scope": owner_palette.scope, "placed": false}
    owner_palette.drag_started.emit(asset.id)
    return payload

func _notification(what: int) -> void:
    if what == NOTIFICATION_DRAG_END and is_instance_valid(owner_palette) and not payload.is_empty():
        owner_palette.drag_finished.emit(payload.get("placed", false))
        payload = {}
