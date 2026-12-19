extends RefCounted
## Custom per-tank multi-light rig schema, validation, presets, and optical hotspot projection.
## Uses standard Unity-style light types: spot (聚光灯), point (点光源), area (面光源), directional (平行光).
## Stored as optional `interior["lights"]` (0..6 lamps). Empty/omitted = legacy water lighting_mode fallback.

const WaterProfile := preload("res://scripts/aquarium/TankWaterProfile.gd")
const MAX_LIGHTS := 6
const MAX_SHADOW_LIGHTS := 2

const KIND_LABELS := {
	"spot": "聚光灯",
	"point": "点光源",
	"area": "面光源",
	"directional": "平行光",
}

const KINDS := ["spot", "point", "area", "directional"]

const LEGACY_KIND_MAP := {
	"omni": "point",
	"flood": "area",
	"uplight": "spot",
}

const DEFAULT_LIGHT := {
	"kind": "spot",
	"u": 0.50,
	"v": 0.48,
	"y_frac": 1.24,
	"color": "dff6ff",
	"energy": 5.5,
	"angle": 54.0,
	"pitch": -82.0,
	"yaw": 0.0,
	"shadow": true,
	"enabled": true,
}

const LIMITS := {
	"u": [0.02, 0.98],
	"v": [0.02, 0.98],
	"y_frac": [0.04, 1.85],
	"energy": [0.0, 10.0],
	"angle": [14.0, 86.0],
	"pitch": [-180.0, 180.0],
	"yaw": [-180.0, 180.0],
}

const PRESETS := [
	{
		"id": "lights_off",
		"name": "全关灯（0盏）",
		"summary": "清空所有独立灯具（0盏），配合底光开关可验证纯灯具物理照明",
		"lights": [],
	},
	{
		"id": "ada_planted_daylight",
		"name": "ADA·自然草缸日光",
		"summary": "7000K 柔和双面光 + 中心聚光阴影，还原墨田水草/溪流自然通透感",
		"lights": [
			{"kind": "area", "u": 0.34, "v": 0.44, "y_frac": 1.20, "color": "f6fff2", "energy": 3.4, "angle": 76.0, "pitch": -84.0, "yaw": 0.0, "shadow": false, "enabled": true},
			{"kind": "area", "u": 0.70, "v": 0.46, "y_frac": 1.20, "color": "fff9ec", "energy": 3.2, "angle": 76.0, "pitch": -84.0, "yaw": 0.0, "shadow": false, "enabled": true},
			{"kind": "spot", "u": 0.48, "v": 0.48, "y_frac": 1.24, "color": "f8fffa", "energy": 3.0, "angle": 58.0, "pitch": -80.0, "yaw": -8.0, "shadow": true, "enabled": true},
		],
	},
	{
		"id": "tiffany_reef_14k",
		"name": "蒂芙尼·14000K珊瑚",
		"summary": "14000K 珊瑚礁清爽白蓝聚光 + 左右青白面光，配合浅海背板出蒂芙尼珊瑚馆效果",
		"lights": [
			{"kind": "spot", "u": 0.50, "v": 0.44, "y_frac": 1.22, "color": "f0fcff", "energy": 3.8, "angle": 58.0, "pitch": -82.0, "yaw": -8.0, "shadow": true, "enabled": true},
			{"kind": "area", "u": 0.26, "v": 0.46, "y_frac": 1.20, "color": "cff6ff", "energy": 3.4, "angle": 76.0, "pitch": -84.0, "yaw": 0.0, "shadow": false, "enabled": true},
			{"kind": "area", "u": 0.74, "v": 0.46, "y_frac": 1.20, "color": "daf9ff", "energy": 3.4, "angle": 76.0, "pitch": -84.0, "yaw": 0.0, "shadow": false, "enabled": true},
		],
	},
	{
		"id": "kuroshio_skylight",
		"name": "冲绳黑潮·巨幕天窗",
		"summary": "中央强日光天窗光柱 + 两侧柔蓝补光，靠真实水深自然拉出深海蓝渐变",
		"lights": [
			{"kind": "spot", "u": 0.50, "v": 0.44, "y_frac": 1.24, "color": "f0fcff", "energy": 4.2, "angle": 52.0, "pitch": -84.0, "yaw": -6.0, "shadow": true, "enabled": true},
			{"kind": "area", "u": 0.26, "v": 0.46, "y_frac": 1.22, "color": "c4eeff", "energy": 3.0, "angle": 72.0, "pitch": -82.0, "yaw": 8.0, "shadow": false, "enabled": true},
			{"kind": "area", "u": 0.74, "v": 0.46, "y_frac": 1.22, "color": "c4eeff", "energy": 3.0, "angle": 72.0, "pitch": -82.0, "yaw": -8.0, "shadow": false, "enabled": true},
		],
	},
	{
		"id": "amazon_canopy_warm",
		"name": "亚马逊·暖金穿林光",
		"summary": "3800K 暖金穿透林冠双聚光 + 柔和暖琥珀漫射，衬托黑水沉木与南美鱼",
		"lights": [
			{"kind": "spot", "u": 0.32, "v": 0.44, "y_frac": 1.20, "color": "ffd084", "energy": 4.6, "angle": 52.0, "pitch": -80.0, "yaw": 6.0, "shadow": true, "enabled": true},
			{"kind": "spot", "u": 0.72, "v": 0.48, "y_frac": 1.20, "color": "ffe2ac", "energy": 4.0, "angle": 56.0, "pitch": -82.0, "yaw": -6.0, "shadow": false, "enabled": true},
			{"kind": "area", "u": 0.50, "v": 0.52, "y_frac": 1.24, "color": "f6c278", "energy": 3.2, "angle": 76.0, "pitch": -86.0, "yaw": 0.0, "shadow": false, "enabled": true},
		],
	},
	{
		"id": "abyss_nocturnal_uplight",
		"name": "深海暗夜·冷暖底射",
		"summary": "顶部微弱深海月光 + 缸底青蓝/琥珀双底射聚光，勾勒暗礁与荧光珊瑚戏剧轮廓",
		"lights": [
			{"kind": "spot", "u": 0.50, "v": 0.44, "y_frac": 1.22, "color": "56b2ff", "energy": 3.6, "angle": 60.0, "pitch": -84.0, "yaw": 0.0, "shadow": true, "enabled": true},
			{"kind": "spot", "u": 0.28, "v": 0.46, "y_frac": 0.10, "color": "38f0ff", "energy": 4.4, "angle": 54.0, "pitch": 62.0, "yaw": 16.0, "shadow": false, "enabled": true},
			{"kind": "spot", "u": 0.72, "v": 0.46, "y_frac": 0.10, "color": "ffae58", "energy": 4.2, "angle": 54.0, "pitch": 62.0, "yaw": -16.0, "shadow": false, "enabled": true},
		],
	},
]

static func _canonical_kind(raw: Variant) -> String:
	var s := str(raw)
	if s in KINDS:
		return s
	return str(LEGACY_KIND_MAP.get(s, ""))

static func valid_light(item: Variant) -> bool:
	if not item is Dictionary:
		return false
	var kind: Variant = item.get("kind", "spot")
	if not (kind is String) or _canonical_kind(kind).is_empty():
		return false
	if item.has("color") and not WaterProfile.valid_hex(item["color"]):
		return false
	for bkey in ["shadow", "enabled"]:
		if item.has(bkey) and not (item[bkey] is bool):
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
	if value.size() > MAX_LIGHTS:
		return false
	for item in value:
		if not valid_light(item):
			return false
	return true

static func normalized_light(item: Dictionary = {}) -> Dictionary:
	var result := DEFAULT_LIGHT.duplicate(true)
	if not valid_light(item):
		return result
	for key in DEFAULT_LIGHT:
		if item.has(key):
			result[key] = _canonical_kind(item[key]) if key == "kind" else item[key]
	return result

static func normalized_list(value: Variant) -> Array:
	var out: Array = []
	if not valid_list(value):
		return out
	for item in value:
		out.append(normalized_light(item))
	return out

static func make_default(kind: String = "spot", u: float = 0.50, v: float = 0.48) -> Dictionary:
	var item := DEFAULT_LIGHT.duplicate(true)
	var ck := _canonical_kind(kind)
	item["kind"] = ck if not ck.is_empty() else "spot"
	item["u"] = clampf(u, LIMITS["u"][0], LIMITS["u"][1])
	item["v"] = clampf(v, LIMITS["v"][0], LIMITS["v"][1])
	match item["kind"]:
		"area":
			item["y_frac"] = 1.32
			item["angle"] = 78.0
			item["pitch"] = -86.0
			item["energy"] = 5.8
			item["color"] = "e8fbff"
		"point":
			item["y_frac"] = 0.55
			item["energy"] = 5.2
			item["color"] = "7ce4ff"
			item["shadow"] = false
		"directional":
			item["y_frac"] = 1.42
			item["pitch"] = -76.0
			item["yaw"] = -14.0
			item["energy"] = 6.2
			item["color"] = "eafcff"
			item["shadow"] = true
		_:
			item["y_frac"] = 1.24
			item["angle"] = 48.0
			item["pitch"] = -82.0
			item["energy"] = 6.0
			item["color"] = "dff6ff"
	return item

static func preset_lights(index: int) -> Array:
	var idx := clampi(index, 0, PRESETS.size() - 1)
	var out: Array = []
	for raw in PRESETS[idx].lights:
		out.append(normalized_light(raw))
	return out

static func preset_index_by_id(id: String) -> int:
	for i in PRESETS.size():
		if PRESETS[i].id == id:
			return i
	return -1

static func local_y(y_frac: float, height: float) -> float:
	var yf := clampf(y_frac, LIMITS["y_frac"][0], LIMITS["y_frac"][1])
	var h := maxf(height, 0.4)
	# Overhead fixtures (y_frac > 1.0) hang cleanly above the tank rim without floating 7m+ away on mega-tanks,
	# while underwater fixtures (y_frac <= 1.0) keep exact fractional depth inside the tank.
	return (h + (yf - 1.0) * clampf(h * 0.55, 2.4, 8.0)) if yf > 1.0 else (yf * h)

static func local_position(item: Dictionary, box: Rect2, height: float) -> Vector3:
	var uv := Vector2(clampf(float(item.get("u", 0.5)), 0.02, 0.98), clampf(float(item.get("v", 0.5)), 0.02, 0.98))
	var xz := box.position + box.size * uv
	var y := local_y(float(item.get("y_frac", 1.24)), height)
	return Vector3(xz.x, y, xz.y)

## Perceptual single-lamp response curve (0..10 slider -> strictly monotonic 0.0..1.0 perceptual intensity)
static func perceptual_energy(raw_energy: float) -> float:
	var n := clampf(raw_energy / 10.0, 0.0, 1.0)
	return pow(n, 1.55)

## High-dynamic-range physical energy curve for 3D Light3D & volumetric shaders:
## 50% (~0.22) = clean balanced lighting, 80% (~0.62) = strong theatrical punch, 100% (1.0) = blazing whiteout!
static func physical_energy(raw_energy: float) -> float:
	var n := clampf(raw_energy / 10.0, 0.0, 1.0)
	return pow(n, 2.15)

## Standard default 2-lamp daylight fixture array for newly created tanks whose `lights` key is omitted.
static func default_lights() -> Array:
	return [
		{"kind": "spot", "u": 0.50, "v": 0.46, "y_frac": 1.24, "color": "f4fcff", "energy": 3.8, "angle": 58.0, "pitch": -82.0, "yaw": -8.0, "shadow": true, "enabled": true},
		{"kind": "area", "u": 0.50, "v": 0.50, "y_frac": 1.20, "color": "e6f7ff", "energy": 3.0, "angle": 78.0, "pitch": -86.0, "yaw": 0.0, "shadow": false, "enabled": true},
	]

## Resolves the active fixture array for any tank bed:
## - Explicit `bed["lights"]` Array (including `[]` = 0 lights / pure dark!) is always honored directly.
## - Omitted `lights` key falls back cleanly to `default_lights()` (never invisible legacy lamps).
static func resolved_lights(bed: Dictionary) -> Array:
	if bed.has("lights") and bed["lights"] is Array:
		return normalized_list(bed["lights"])
	return normalized_list(default_lights())

## Packs up to 6 custom lights in tank-local meters for TankWaterVolumeBox, TankLiningBackdrop, and WaterParticles.
static func pack_custom_lights(bed: Dictionary, box: Rect2, height: float, is_hdr: bool) -> Dictionary:
	var l_pos := PackedVector4Array()
	var l_dir := PackedVector4Array()
	var l_col := PackedVector4Array()
	var l_cone := PackedVector4Array()
	var count := 0
	var raw_lights := resolved_lights(bed)
	var span_xz := maxf(box.size.x, box.size.y)
	var base_bright := clampf(float(bed.get("brightness", 1.0)), 0.0, 3.0)
	var hdr_e := 1.0 if is_hdr else 1.25
	if not raw_lights.is_empty():
		for i in mini(raw_lights.size(), 6):
			var item: Dictionary = raw_lights[i]
			var kind := str(item.kind)
			var p_e := physical_energy(float(item.energy))
			var on := bool(item.enabled) and p_e > 0.00001 and base_bright > 0.005
			var pos := Vector3(box.get_center().x, local_y(float(item.y_frac), height), box.get_center().y) if kind == "directional" else local_position(item, box, height)
			var eff_h := maxf(pos.y, height)
			var basis := Basis.from_euler(Vector3(deg_to_rad(float(item.pitch)), deg_to_rad(float(item.yaw)), 0.0))
			var fwd := (-basis.z).normalized()
			var ltype := 0.0
			var range_m := eff_h + height * 1.15 + span_xz * 0.95 + 4.5
			var ang := clampf(float(item.angle), 14.0, 86.0)
			var cos_outer := cos(deg_to_rad(ang))
			var cos_inner := cos(deg_to_rad(clampf(ang * 0.52, 5.0, 78.0)))
			var atten_p := 0.62
			var kind_boost := 3.4
			if kind == "point":
				ltype = 1.0
				range_m = clampf(maxf(height * 0.95, span_xz * 0.58), 3.0, 18.0)
				atten_p = 1.15
				kind_boost = 2.8
			elif kind == "area":
				ltype = 2.0
				cos_inner = cos(deg_to_rad(clampf(ang * 0.18, 4.0, 68.0)))
				atten_p = 0.34
				kind_boost = 1.65
			elif kind == "directional":
				ltype = 3.0
				kind_boost = 1.75
			var c := Color(str(item.color))
			if is_hdr:
				c = c.srgb_to_linear()
			l_pos.append(Vector4(pos.x, pos.y, pos.z, ltype))
			l_dir.append(Vector4(fwd.x, fwd.y, fwd.z, range_m))
			l_col.append(Vector4(c.r, c.g, c.b, (p_e * kind_boost * base_bright * hdr_e) if on else 0.0))
			l_cone.append(Vector4(cos_outer, cos_inner, atten_p, 0.0))
			count += 1
	while l_pos.size() < 6:
		l_pos.append(Vector4.ZERO)
		l_dir.append(Vector4(0.0, -1.0, 0.0, 10.0))
		l_col.append(Vector4.ZERO)
		l_cone.append(Vector4(0.5, 0.85, 0.5, 0.0))
	return {"count": count, "pos": l_pos, "dir": l_dir, "col": l_col, "cone": l_cone}

## Computes weighted optical center (normalized tank XZ in -1..1), effective beam spread, and active flag.
## IMPORTANT: When custom `lights` is non-empty, keeps `active = 1.0` even at energy = 0 so TankWaterVolume
## NEVER jumps back to the bright default skylight envelope when dragging energy from 1% down to 0%!
static func optical_focus(lights: Array) -> Vector4:
	if lights.is_empty():
		return Vector4(0.0, 0.0, 1.0, 0.0)
	var sum_w := 0.0
	var sum_nx := 0.0
	var sum_nz := 0.0
	var sum_spread := 0.0
	var min_u := 1.0
	var max_u := 0.0
	var min_v := 1.0
	var max_v := 0.0
	var fallback_nx := 0.0
	var fallback_nz := 0.0
	var fallback_spread := 0.55
	var fallback_n := 0
	for raw in lights:
		if not raw is Dictionary:
			continue
		var kind := _canonical_kind(raw.get("kind", "spot"))
		var u := clampf(float(raw.get("u", 0.5)), 0.02, 0.98)
		var v := clampf(float(raw.get("v", 0.5)), 0.02, 0.98)
		var nx := 0.0 if kind == "directional" else (u * 2.0 - 1.0)
		var nz := 0.0 if kind == "directional" else (v * 2.0 - 1.0)
		var ang := clampf(float(raw.get("angle", 54.0)), 14.0, 86.0)
		var sp := lerpf(0.30, 1.12, (ang - 14.0) / 72.0)
		if kind == "directional":
			sp = 1.75
		elif kind == "area":
			sp *= 1.28
		fallback_nx += nx
		fallback_nz += nz
		fallback_spread += sp
		fallback_n += 1
		if not bool(raw.get("enabled", true)):
			continue
		var p := perceptual_energy(maxf(float(raw.get("energy", 0.0)), 0.0))
		if p <= 0.0001:
			continue
		var kind_w := 1.0 if kind in ["spot", "area", "directional"] else 0.45
		var w := p * kind_w
		sum_w += w
		sum_nx += nx * w
		sum_nz += nz * w
		sum_spread += sp * w
		min_u = minf(min_u, u)
		max_u = maxf(max_u, u)
		min_v = minf(min_v, v)
		max_v = maxf(max_v, v)
	if sum_w <= 0.0001:
		var fn := maxf(float(fallback_n), 1.0)
		return Vector4(clampf(fallback_nx / fn, -0.96, 0.96), clampf(fallback_nz / fn, -0.96, 0.96), clampf(fallback_spread / fn, 0.28, 1.85), 1.0)
	var span_bonus := maxf(max_u - min_u, max_v - min_v) * 0.95
	var avg_spread := clampf((sum_spread / sum_w) + span_bonus, 0.26, 1.90)
	return Vector4(clampf(sum_nx / sum_w, -0.96, 0.96), clampf(sum_nz / sum_w, -0.96, 0.96), avg_spread, 1.0)

static func has_explicit_lights(bed: Dictionary) -> bool:
	return bed.has("lights") and bed["lights"] is Array

static func base_light_enabled(bed: Dictionary) -> bool:
	if bed.has("base_light") and bed["base_light"] is bool:
		return bool(bed["base_light"])
	return false

## Computes strictly monotonic overall effective tank light gain (0.0 = dark, ~0.85..1.10 = nominal, ~1.85 = blazing peak)
## so 0% < 1% < 25% < 50% < 75% < 100% NEVER jumps upward when dropping to 0%!
static func effective_illumination(bed: Dictionary) -> Dictionary:
	var base_bright := clampf(float(bed.get("brightness", 1.0)), 0.0, 3.0)
	var base_curve := pow(clampf(base_bright / 1.5, 0.0, 2.0), 1.25) * 1.12
	var raw_lights := resolved_lights(bed)
	if raw_lights.is_empty():
		return {"gain": 0.0, "has_custom": true, "avg_color": Color.WHITE}
	var sum_p := 0.0
	var sum_r := 0.0
	var sum_g := 0.0
	var sum_b := 0.0
	var total_enabled := 0
	for raw in raw_lights:
		if not (raw is Dictionary) or not bool(raw.get("enabled", true)):
			continue
		total_enabled += 1
		var e := maxf(float(raw.get("energy", 0.0)), 0.0)
		var p := perceptual_energy(e)
		if p <= 0.00001:
			continue
		var c := Color(str(raw.get("color", "dff6ff")))
		sum_p += p
		sum_r += c.r * p
		sum_g += c.g * p
		sum_b += c.b * p
	if sum_p <= 0.00001 or base_bright <= 0.001 or total_enabled == 0:
		return {"gain": 0.0, "has_custom": true, "avg_color": Color.WHITE}
	# Divide by total_enabled (NOT active_n > 0) so dropping one lamp from 1% to 0% is 100% strictly monotonic!
	var avg_p := sum_p / float(total_enabled)
	var count_boost := 0.80 + 0.24 * sqrt(float(total_enabled))
	var gain := clampf(avg_p * count_boost * 1.85 * base_curve, 0.0, 2.15)
	var avg_c := Color(sum_r / sum_p, sum_g / sum_p, sum_b / sum_p)
	return {"gain": gain, "has_custom": true, "avg_color": avg_c}
