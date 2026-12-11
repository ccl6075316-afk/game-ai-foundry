extends RefCounted
## Customizable per-tank 3D bubble emitter schema, validation, and presets.
## Stored as optional `interior["bubbles"]` (0..6 emitters) and `interior["bubble_fx"]`.
## 100% backward compatible with legacy saves.

const WaterProfile := preload("res://scripts/aquarium/TankWaterProfile.gd")

const MAX_EMITTERS := 6

const KINDS := ["column", "curtain", "mist", "plume"]

const KIND_LABELS := {
	"column": "气石泡柱",
	"curtain": "气泡幕墙",
	"mist": "微泡薄雾",
	"plume": "间歇喷涌",
}

const MODELS := ["stone_disc", "air_bar", "reef_vent", "hidden"]

const MODEL_LABELS := {
	"stone_disc": "圆盘气石",
	"air_bar": "不锈钢气泡管",
	"reef_vent": "礁石气缝",
	"hidden": "隐藏（仅出泡）",
}

const DEFAULT_EMITTER := {
	"kind": "column",
	"model": "stone_disc",
	"u": 0.50,
	"v": 0.32,
	"y_frac": 0.03,
	"width": 0.24,
	"yaw": 0.0,
	"density": 0.72,
	"size": 0.65,
	"speed": 1.0,
	"color": "dff8ff",
	"enabled": true,
}

const DEFAULT_FX := {
	"fish_wake": 0.65,
	"surface_ripples": 0.80,
	"iridescence": 0.35,
}

const FX_LIMITS := {
	"fish_wake": [0.0, 1.0],
	"surface_ripples": [0.0, 1.0],
	"iridescence": [0.0, 1.0],
}

const LIMITS := {
	"u": [0.03, 0.97],
	"v": [0.03, 0.97],
	"y_frac": [0.0, 0.85],
	"width": [0.04, 0.94],
	"yaw": [-180.0, 180.0],
	"density": [0.0, 1.0],
	"size": [0.15, 1.60],
	"speed": [0.25, 2.50],
}

const PRESETS := [
	{
		"id": "none",
		"name": "关闭自定义泡泡",
		"summary": "清空所有气泡发生器，保持静谧通透水体",
		"bubbles": [],
	},
	{
		"id": "twin_columns",
		"name": "双侧气石泡柱",
		"summary": "左右礁石旁各置一柱活力上升的珍珠气泡柱",
		"bubbles": [
			{"kind": "column", "u": 0.17, "v": 0.34, "y_frac": 0.03, "width": 0.10, "yaw": 0.0, "density": 0.78, "size": 0.72, "speed": 1.05, "color": "e2f9ff", "enabled": true},
			{"kind": "column", "u": 0.83, "v": 0.34, "y_frac": 0.03, "width": 0.10, "yaw": 0.0, "density": 0.78, "size": 0.72, "speed": 1.00, "color": "e2f9ff", "enabled": true},
		],
	},
	{
		"id": "back_curtain",
		"name": "巨幕气泡幕墙",
		"summary": "贴后墙铺设宽幅闪亮气泡幕墙，经典大型海洋馆景深效果",
		"bubbles": [
			{"kind": "curtain", "u": 0.50, "v": 0.14, "y_frac": 0.03, "width": 0.78, "yaw": 0.0, "density": 0.85, "size": 0.62, "speed": 0.95, "color": "d8f6ff", "enabled": true},
		],
	},
	{
		"id": "reef_champagne",
		"name": "珊瑚微泡香槟雾",
		"summary": "细密璀璨的香槟微泡穿过珊瑚礁缓慢升腾，极具水下梦幻感",
		"bubbles": [
			{"kind": "mist", "u": 0.24, "v": 0.36, "y_frac": 0.04, "width": 0.34, "yaw": 0.0, "density": 0.82, "size": 0.38, "speed": 0.68, "color": "ecfcff", "enabled": true},
			{"kind": "mist", "u": 0.76, "v": 0.36, "y_frac": 0.04, "width": 0.34, "yaw": 0.0, "density": 0.82, "size": 0.38, "speed": 0.72, "color": "ecfcff", "enabled": true},
		],
	},
	{
		"id": "geyser_bursts",
		"name": "礁缝间歇喷涌",
		"summary": "两处海底礁缝周期性喷发成团大泡与尾随微泡，充满生命动态",
		"bubbles": [
			{"kind": "plume", "u": 0.22, "v": 0.32, "y_frac": 0.05, "width": 0.14, "yaw": 0.0, "density": 0.86, "size": 0.95, "speed": 1.25, "color": "dff8ff", "enabled": true},
			{"kind": "plume", "u": 0.78, "v": 0.32, "y_frac": 0.05, "width": 0.14, "yaw": 0.0, "density": 0.86, "size": 0.95, "speed": 1.18, "color": "dff8ff", "enabled": true},
		],
	},
	{
		"id": "ocean_theater_combo",
		"name": "大洋馆经典组合",
		"summary": "后景宽幅气泡幕墙 + 前景双侧气石泡柱，层次丰富饱满",
		"bubbles": [
			{"kind": "curtain", "u": 0.50, "v": 0.12, "y_frac": 0.03, "width": 0.72, "yaw": 0.0, "density": 0.68, "size": 0.52, "speed": 0.88, "color": "d4f4ff", "enabled": true},
			{"kind": "column", "u": 0.16, "v": 0.40, "y_frac": 0.03, "width": 0.09, "yaw": 0.0, "density": 0.76, "size": 0.78, "speed": 1.12, "color": "e8fbff", "enabled": true},
			{"kind": "column", "u": 0.84, "v": 0.40, "y_frac": 0.03, "width": 0.09, "yaw": 0.0, "density": 0.76, "size": 0.78, "speed": 1.08, "color": "e8fbff", "enabled": true},
		],
	},
]

static func default_model_for_kind(kind: String) -> String:
	match kind:
		"curtain":
			return "air_bar"
		"mist", "plume":
			return "reef_vent"
		_:
			return "stone_disc"

static func valid_emitter(item: Variant) -> bool:
	if not item is Dictionary:
		return false
	var kind: Variant = item.get("kind", "column")
	if not (kind is String) or str(kind) not in KINDS:
		return false
	if item.has("model"):
		var mdl: Variant = item["model"]
		if not (mdl is String) or str(mdl) not in MODELS:
			return false
	if item.has("color") and not WaterProfile.valid_hex(item["color"]):
		return false
	if item.has("enabled") and not (item["enabled"] is bool):
		return false
	for key in LIMITS:
		if item.has(key):
			var n: Variant = item[key]
			if not (n is float or n is int) or not is_finite(float(n)) or float(n) < LIMITS[key][0] or float(n) > LIMITS[key][1]:
				return false
	return true

static func valid_list(value: Variant) -> bool:
	if not value is Array:
		return false
	if value.size() > MAX_EMITTERS:
		return false
	for item in value:
		if not valid_emitter(item):
			return false
	return true

static func valid_fx(value: Variant) -> bool:
	if not value is Dictionary:
		return false
	for key in value:
		if key not in FX_LIMITS:
			return false
		var n: Variant = value[key]
		if not (n is float or n is int) or not is_finite(float(n)) or float(n) < FX_LIMITS[key][0] or float(n) > FX_LIMITS[key][1]:
			return false
	return true

static func normalized_fx(value: Variant = {}) -> Dictionary:
	var out := DEFAULT_FX.duplicate(true)
	if not valid_fx(value):
		return out
	var d: Dictionary = value
	for key in DEFAULT_FX:
		if d.has(key):
			out[key] = clampf(float(d[key]), FX_LIMITS[key][0], FX_LIMITS[key][1])
	return out

static func normalized_emitter(item: Dictionary = {}) -> Dictionary:
	var result := DEFAULT_EMITTER.duplicate(true)
	if not valid_emitter(item):
		return result
	for key in DEFAULT_EMITTER:
		if item.has(key):
			result[key] = item[key]
	if not item.has("model"):
		result["model"] = default_model_for_kind(str(result["kind"]))
	return result

static func normalized_list(value: Variant) -> Array:
	var out: Array = []
	if not valid_list(value):
		return out
	for item in value:
		out.append(normalized_emitter(item))
	return out

static func make_default(kind: String = "column", u: float = 0.50, v: float = 0.34) -> Dictionary:
	var item := DEFAULT_EMITTER.duplicate(true)
	item["kind"] = kind if kind in KINDS else "column"
	item["model"] = default_model_for_kind(str(item["kind"]))
	item["u"] = clampf(u, LIMITS["u"][0], LIMITS["u"][1])
	item["v"] = clampf(v, LIMITS["v"][0], LIMITS["v"][1])
	match item["kind"]:
		"curtain":
			item["v"] = clampf(v, 0.08, 0.88)
			item["width"] = 0.68
			item["density"] = 0.82
			item["size"] = 0.58
			item["speed"] = 0.95
		"mist":
			item["width"] = 0.38
			item["density"] = 0.84
			item["size"] = 0.36
			item["speed"] = 0.68
		"plume":
			item["width"] = 0.14
			item["density"] = 0.86
			item["size"] = 0.96
			item["speed"] = 1.22
		_:
			item["width"] = 0.10
			item["density"] = 0.78
			item["size"] = 0.72
			item["speed"] = 1.05
	return item

static func preset_bubbles(index: int) -> Array:
	var idx := clampi(index, 0, PRESETS.size() - 1)
	var out: Array = []
	for raw in PRESETS[idx].bubbles:
		out.append(normalized_emitter(raw))
	return out

static func preset_index_by_id(id: String) -> int:
	for i in PRESETS.size():
		if PRESETS[i].id == id:
			return i
	return -1

static func kind_to_id(kind: String) -> float:
	match kind:
		"curtain":
			return 1.0
		"mist":
			return 2.0
		"plume":
			return 3.0
		_:
			return 0.0

static func local_position(item: Dictionary, box: Rect2, sand_y: float, waterline: float) -> Vector3:
	var uv := Vector2(clampf(float(item.get("u", 0.5)), 0.03, 0.97), clampf(float(item.get("v", 0.34)), 0.03, 0.97))
	var xz := box.position + box.size * uv
	var span_y := maxf(waterline - sand_y - 0.12, 0.15)
	var y := sand_y + 0.03 + clampf(float(item.get("y_frac", 0.03)), 0.0, 0.85) * span_y
	return Vector3(xz.x, y, xz.y)
