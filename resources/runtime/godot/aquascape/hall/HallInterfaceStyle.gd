extends RefCounted
## Commercial tycoon UI theme: deep-ocean floating docks + tactile beveled warm-light data cards.
const OCEAN_DEEP := Color("#0e212d", 0.95)
const OCEAN_MID := Color("#173445", 0.96)
const OCEAN_RIM := Color("#306178")
const OCEAN_SHADOW := Color("#07131b")
const PAPER := Color("#f4f6f1")
const CARD_INNER := Color("#fbfcf8")
const INK := Color("#16343d")
const MUTED := Color("#547078")
const TEAL := Color("#17998d")
const TEAL_DARK := Color("#0f665e")
const CYAN_GLOW := Color("#45d0c4")
const GOLD := Color("#e59d2c")
const GOLD_DARK := Color("#996212")
const CORAL := Color("#de5d54")
const CORAL_DARK := Color("#98332c")

const CATEGORY_COLORS := {
    "全部": Color("#17998d"),
    "展缸": Color("#1aa4c2"),
    "模块展缸": Color("#2d84cc"),
    "墙和柱": Color("#d98034"),
    "地面": Color("#5d8499"),
    "楼梯楼板": Color("#c8912e"),
    "天花": Color("#6478cc"),
    "家具": Color("#30a16a"),
    "鱼类": Color("#de5d54"),
    "水草": Color("#30a16a"),
    "石头": Color("#6a808c"),
    "沉木": Color("#9c6a3e"),
    "珊瑚/海葵": Color("#d96588"),
    "摆件": Color("#3b86b0"),
}

static func box(fill: Color, stroke: Color, radius: int, x: int, y: int, bottom_lip := 1, lip_color := Color.TRANSPARENT) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = fill
    s.border_color = stroke
    s.border_width_left = 1
    s.border_width_right = 1
    s.border_width_top = 1
    s.border_width_bottom = maxi(1, bottom_lip)
    if lip_color != Color.TRANSPARENT and bottom_lip > 1:
        s.border_color = lip_color
    s.set_corner_radius_all(radius)
    s.content_margin_left = x
    s.content_margin_right = x
    s.content_margin_top = y
    s.content_margin_bottom = y
    return s

static func tactile_box(fill: Color, rim: Color, lip: Color, radius: int, x: int, y: int, lip_px := 3, shadow := 0) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = fill
    s.border_color = rim
    s.border_width_left = 1
    s.border_width_right = 1
    s.border_width_top = 1
    s.border_width_bottom = lip_px
    if lip_px >= 2:
        # Blend rim & lip cleanly by tinting the bottom border via shadow offset + strong edge.
        s.border_color = lip
    s.set_corner_radius_all(radius)
    s.content_margin_left = x
    s.content_margin_right = x
    s.content_margin_top = y
    s.content_margin_bottom = y
    if shadow > 0:
        s.shadow_size = shadow
        s.shadow_color = Color(0.02, 0.08, 0.12, 0.34)
        s.shadow_offset = Vector2(0, 3)
    return s

static func dark_pod(radius := 14, pad_x := 14, pad_y := 10) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = OCEAN_DEEP
    s.border_color = OCEAN_RIM
    s.border_width_left = 1
    s.border_width_right = 1
    s.border_width_top = 2
    s.border_width_bottom = 4
    s.set_corner_radius_all(radius)
    s.content_margin_left = pad_x
    s.content_margin_right = pad_x
    s.content_margin_top = pad_y
    s.content_margin_bottom = pad_y
    s.shadow_size = 10
    s.shadow_color = Color(0.01, 0.05, 0.09, 0.44)
    s.shadow_offset = Vector2(0, 4)
    return s

static func pill(fill: Color, stroke: Color, pad_x := 10, pad_y := 3) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = fill
    s.border_color = stroke
    s.set_border_width_all(1)
    s.set_corner_radius_all(99)
    s.content_margin_left = pad_x
    s.content_margin_right = pad_x
    s.content_margin_top = pad_y
    s.content_margin_bottom = pad_y
    return s

static func ribbon(accent: Color, radius := 10) -> StyleBoxFlat:
    var s := StyleBoxFlat.new()
    s.bg_color = accent
    s.border_color = accent.darkened(0.28)
    s.border_width_left = 1
    s.border_width_right = 1
    s.border_width_top = 1
    s.border_width_bottom = 3
    s.set_corner_radius_all(radius)
    s.content_margin_left = 12
    s.content_margin_right = 12
    s.content_margin_top = 9
    s.content_margin_bottom = 9
    return s

static func create() -> Theme:
    var t := Theme.new()
    t.default_font_size = 16
    var panel := tactile_box(PAPER, Color("#b6ccc8"), Color("#8ba7a4"), 14, 16, 14, 4, 8)
    for type in ["Panel", "PanelContainer", "PopupMenu"]:
        t.set_stylebox("panel", type, panel)
    var normal := tactile_box(Color("#e5efec"), Color("#bfd3cd"), Color("#a6bfb8"), 9, 12, 6, 3)
    var hover := tactile_box(Color("#cdeae2"), Color("#63beb3"), Color("#4ba59b"), 9, 12, 6, 3)
    var active := tactile_box(TEAL, TEAL, TEAL_DARK, 9, 12, 6, 3)
    var disabled := tactile_box(Color("#ebefe9"), Color("#d6dfda"), Color("#c8d2cc"), 9, 12, 6, 2)
    for type in ["Button", "OptionButton", "MenuButton"]:
        for pair in [["normal", normal], ["hover", hover], ["pressed", active], ["hover_pressed", active], ["disabled", disabled]]:
            t.set_stylebox(pair[0], type, pair[1])
        for pair in [["font_color", INK], ["font_hover_color", INK], ["font_pressed_color", Color.WHITE], ["font_hover_pressed_color", Color.WHITE], ["font_disabled_color", Color("#7c918f")]]:
            t.set_color(pair[0], type, pair[1])
    t.set_color("font_color", "Label", INK)
    t.set_color("font_color", "PopupMenu", INK)
    t.set_color("font_hover_color", "PopupMenu", INK)
    t.set_stylebox("hover", "PopupMenu", hover)
    t.set_constant("v_separation", "PopupMenu", 10)
    t.set_color("font_color", "CheckBox", INK)
    t.set_color("font_hover_color", "CheckBox", TEAL)
    t.set_color("font_pressed_color", "CheckBox", TEAL)
    t.set_color("font_color", "CheckButton", INK)
    t.set_color("font_hover_color", "CheckButton", TEAL)
    t.set_color("font_pressed_color", "CheckButton", TEAL)
    for type in ["LineEdit", "TabBar"]:
        t.set_color("font_color", type, INK)
    t.set_color("caret_color", "LineEdit", INK)
    t.set_color("font_placeholder_color", "LineEdit", MUTED)
    t.set_stylebox("normal", "LineEdit", tactile_box(Color("#ffffff"), Color("#b8cec9"), Color("#9fb9b3"), 8, 10, 5, 2))
    t.set_stylebox("focus", "LineEdit", tactile_box(Color("#ffffff"), CYAN_GLOW, TEAL, 8, 10, 5, 2))
    t.set_stylebox("tab_selected", "TabBar", active)
    t.set_stylebox("tab_unselected", "TabBar", tactile_box(Color("#e8efec"), Color("#ccdcd7"), Color("#b8ccc6"), 8, 12, 6, 2))
    t.set_stylebox("tab_hovered", "TabBar", hover)
    t.set_color("font_selected_color", "TabBar", Color.WHITE)
    t.set_color("font_unselected_color", "TabBar", MUTED)
    t.set_color("font_hovered_color", "TabBar", INK)
    t.set_stylebox("slider", "HSlider", box(Color("#c0d4ce"), Color("#a7bfb8"), 4, 0, 4))
    for key in ["grabber_area", "grabber_area_highlight"]:
        t.set_stylebox(key, "HSlider", box(TEAL, TEAL_DARK, 4, 0, 4))
    var knob := Image.create_empty(20, 20, false, Image.FORMAT_RGBA8)
    for y in 20:
        for x in 20:
            var distance := Vector2(x - 9.5, y - 9.5).length()
            if distance <= 9.2:
                if distance > 7.4:
                    knob.set_pixel(x, y, TEAL_DARK)
                elif distance > 5.0:
                    knob.set_pixel(x, y, TEAL)
                else:
                    knob.set_pixel(x, y, Color.WHITE)
    var grip := ImageTexture.create_from_image(knob)
    for key in ["grabber", "grabber_highlight"]:
        t.set_icon(key, "HSlider", grip)
    return t

static func primary(button: Button) -> void:
    var norm := tactile_box(TEAL, CYAN_GLOW, TEAL_DARK, 10, 15, 7, 3)
    var hov := tactile_box(Color("#1eb3a5"), CYAN_GLOW, TEAL_DARK, 10, 15, 7, 3)
    var prs := tactile_box(TEAL_DARK, TEAL_DARK, Color("#0a4741"), 10, 15, 7, 2)
    button.add_theme_stylebox_override("normal", norm)
    button.add_theme_stylebox_override("hover", hov)
    button.add_theme_stylebox_override("pressed", prs)
    button.add_theme_stylebox_override("hover_pressed", prs)
    for k in ["font_color", "font_hover_color", "font_pressed_color", "font_hover_pressed_color"]:
        button.add_theme_color_override(k, Color.WHITE)

static func cta_gold(button: Button) -> void:
    var norm := tactile_box(GOLD, Color("#ffda7a"), GOLD_DARK, 10, 16, 7, 3)
    var hov := tactile_box(Color("#f2ae3b"), Color("#ffe394"), GOLD_DARK, 10, 16, 7, 3)
    var prs := tactile_box(Color("#cc861c"), GOLD_DARK, Color("#7a4d0c"), 10, 16, 7, 2)
    button.add_theme_stylebox_override("normal", norm)
    button.add_theme_stylebox_override("hover", hov)
    button.add_theme_stylebox_override("pressed", prs)
    button.add_theme_stylebox_override("hover_pressed", prs)
    for k in ["font_color", "font_hover_color", "font_pressed_color", "font_hover_pressed_color"]:
        button.add_theme_color_override(k, Color("#182026"))

static func danger(button: Button) -> void:
    var norm := tactile_box(Color("#fbeae8"), Color("#e8aba5"), Color("#cf7971"), 9, 12, 6, 3)
    var hov := tactile_box(Color("#f7d6d2"), CORAL, CORAL_DARK, 9, 12, 6, 3)
    var prs := tactile_box(CORAL, CORAL, CORAL_DARK, 9, 12, 6, 2)
    button.add_theme_stylebox_override("normal", norm)
    button.add_theme_stylebox_override("hover", hov)
    button.add_theme_stylebox_override("pressed", prs)
    button.add_theme_color_override("font_color", CORAL_DARK)
    button.add_theme_color_override("font_hover_color", Color("#7c221b"))
    button.add_theme_color_override("font_pressed_color", Color.WHITE)

static func style_dark_button(button: BaseButton, accent := TEAL, radius := 10, pad_x := 11, pad_y := 6) -> void:
    var norm := tactile_box(Color("#1a384a"), Color("#2c586d"), Color("#0b1b25"), radius, pad_x, pad_y, 3)
    var hov := tactile_box(Color("#244c63"), CYAN_GLOW, Color("#112c3c"), radius, pad_x, pad_y, 3)
    var prs := tactile_box(accent, accent.lightened(0.25), accent.darkened(0.35), radius, pad_x, pad_y, 3)
    var dis := tactile_box(Color("#142834", 0.72), Color("#203b4a"), Color("#0b1821"), radius, pad_x, pad_y, 2)
    button.add_theme_stylebox_override("normal", norm)
    button.add_theme_stylebox_override("hover", hov)
    button.add_theme_stylebox_override("pressed", prs)
    button.add_theme_stylebox_override("hover_pressed", prs)
    button.add_theme_stylebox_override("disabled", dis)
    button.add_theme_color_override("font_color", Color("#e7f4f6"))
    button.add_theme_color_override("font_hover_color", Color.WHITE)
    button.add_theme_color_override("font_pressed_color", Color.WHITE)
    button.add_theme_color_override("font_hover_pressed_color", Color.WHITE)
    button.add_theme_color_override("font_disabled_color", Color("#648394"))

static func style_dock_button(button: Button, accent: Color) -> void:
    var norm := tactile_box(Color("#163242"), Color("#285166"), Color("#0a1922"), 11, 8, 6, 3)
    var hov := tactile_box(Color("#20475c"), accent.lightened(0.2), Color("#0e2533"), 11, 8, 6, 3)
    var prs := tactile_box(accent, accent.lightened(0.3), accent.darkened(0.35), 11, 8, 6, 4)
    button.add_theme_stylebox_override("normal", norm)
    button.add_theme_stylebox_override("hover", hov)
    button.add_theme_stylebox_override("pressed", prs)
    button.add_theme_stylebox_override("hover_pressed", prs)
    button.add_theme_color_override("font_color", Color("#dbeff2"))
    button.add_theme_color_override("font_hover_color", Color.WHITE)
    button.add_theme_color_override("font_pressed_color", Color.WHITE)
    button.add_theme_color_override("font_hover_pressed_color", Color.WHITE)
