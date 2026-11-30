extends SceneTree

const Interior = preload("res://scripts/aquarium/tank_design/ShellInterior.gd")
const Design = preload("res://scripts/aquarium/tank_design/ShellDesign.gd")
const Contents = preload("res://scripts/aquarium/tank_design/ShellContentsView.gd")
const Store = preload("res://scripts/aquarium/hall/HallLayoutStore.gd")
const Rules = preload("res://scripts/aquarium/hall/HallLayoutRules.gd")

func _initialize() -> void:
	call_deferred("_audit")

func _audit() -> void:
	var catalogs: Array = []
	for path in [
		"res://assets/aquascape-v5/catalog.json",
		"res://assets/aquascape-decor-v1/catalog.json",
		"res://assets/aquascape-reef-foundation-v1/catalog.json",
		"res://assets/aquascape-expansion-v1/catalog.json",
		"res://assets/aquascape-expansion-v2/catalog.json",
	]:
		if not FileAccess.file_exists(path):
			push_error("Missing catalog: " + path)
			quit(1)
			return
		var doc: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(path))
		catalogs.append(doc.assets)

	var items: Array = []
	var expected_ids: Array = []
	var native_rows: Dictionary = {}
	var total_expected := 0
	for c: Array in catalogs:
		total_expected += c.size()
	var cols := 15
	var grid_rows := ceili(float(total_expected) / float(cols))
	for catalog: Array in catalogs:
		for row: Dictionary in catalog:
			var id: String = row.id
			var index := items.size()
			expected_ids.append(id)
			var packed := load(row.model) as PackedScene
			native_rows[id] = {
				"packed_scene_loadable": packed != null,
				"model": row.model,
			}
			var u := (float(index % cols) + 0.5) / float(cols)
			var v := (float(floori(float(index) / float(cols))) + 0.5) / float(grid_rows)
			var item: Dictionary = {"id": id, "u": u, "v": v}
			if row.has("planting_depth_m"):
				item["lift_m"] = -float(row.planting_depth_m)
			items.append(item)

	var design := {"kind": "rect", "width": 15.0, "depth": 8.0, "height": 5.1, "radii": [0, 0, 0, 0]}
	var selection := {"substrate": "fine_sand", "depth_cm": 14.0, "props": items}
	var report_path: String = OS.get_cmdline_user_args()[0]
	var snapshot_path := report_path.get_base_dir().path_join("temporary-placement-202.json")
	var exhibit := {"id": "aquascape-202-probe", "kind": "shell", "name": "202 造景目录全量验证", "at": [0, 0], "yaw": 0, "scale": 1, "design": design, "interior": selection}
	var layout := {"schema_version": 1, "floor_style": 0, "wall_style": 0, "objects": [exhibit]}
	var rules := Rules.new()
	var saved := Store.write_layout(snapshot_path, layout, rules)
	var loaded: Variant = Store.read_layout(snapshot_path, rules)
	if saved:
		DirAccess.remove_absolute(snapshot_path)
	var readback: Dictionary = loaded.objects[0].interior if loaded is Dictionary else {}
	var selection_valid := Interior.valid(selection)
	var restored_valid := loaded is Dictionary and Interior.valid(readback)
	var registry_order := Interior.assets().keys() == expected_ids

	var base := MeshInstance3D.new()
	var primary := Contents.new()
	var restored := Contents.new()
	root.add_child(base)
	base.add_child(primary)
	base.add_child(restored)
	primary.sync({"design": design}, selection)
	restored.sync({"design": design}, readback)

	var fits_count := 0
	var attached_count := 0
	var restored_count := 0
	var top_anchored_count := 0
	var placed_top_anchored := 0
	var top_hang_count := 0
	var placed_top_hang := 0
	var failures: Array = []
	var contour := Design.contour(design)

	for i: int in primary.props.size():
		var entry: Dictionary = primary.props[i]
		var node: Node3D = entry.root
		var extent: AABB = entry.bounds
		var id: String = entry.item.id
		var fits: bool = Interior.prop_fits(node.transform, extent, contour, design.height)
		var attached := absf(extent.position.y) < 0.0001
		var anchor: String = str(Interior.assets()[id].get("placement_anchor", "bottom"))
		if anchor in ["water_surface", "top_hang"]:
			top_anchored_count += 1
			var world_bounds: AABB = node.transform * extent
			var aligned := absf(world_bounds.end.y - (Interior.waterline(design.height) - 0.004)) < 0.0005
			placed_top_anchored += int(aligned)
			if anchor == "top_hang":
				top_hang_count += 1
				placed_top_hang += int(aligned)
			if not aligned:
				failures.append("anchor_misaligned:" + id)
		var matched: bool = restored.props.size() > i and restored.props[i].item.id == id and restored.props[i].root.transform.is_equal_approx(node.transform)
		fits_count += int(fits)
		attached_count += int(attached)
		restored_count += int(matched)
		if not fits:
			failures.append("not_fits:" + id)
		if not attached:
			failures.append("not_attached:" + id)
		if not matched:
			failures.append("not_restored:" + id)
		native_rows[id].merge({
			"fits_tank": fits,
			"normalized_base": attached,
			"restored_same_transform": matched,
			"placement_anchor": anchor,
		})

	var count := items.size()
	var ok := (
		count == 202
		and saved
		and registry_order
		and selection_valid
		and restored_valid
		and count == primary.props.size()
		and count == restored_count
		and count == attached_count
		and count == fits_count
		and top_anchored_count == placed_top_anchored
		and top_hang_count == 1
		and placed_top_hang == 1
	)
	var result := {
		"command": "aquascape.exhibit-prop-registry-202",
		"ok": ok,
		"status": "done" if ok else "failed",
		"catalog_count": count,
		"registry_order_matches_source": registry_order,
		"save_ok": saved,
		"valid_input": selection_valid,
		"valid_readback": restored_valid,
		"created": primary.props.size(),
		"contained": fits_count,
		"normalized_base": attached_count,
		"top_anchored_total": top_anchored_count,
		"top_anchored_aligned": placed_top_anchored,
		"top_hang_total": top_hang_count,
		"top_hang_aligned": placed_top_hang,
		"restored_same_transform": restored_count,
		"failures": failures,
		"scope": "Headless formal placement of all 202 catalog assets (102 existing + 100 expansion-v2) through ShellContentsView and temporary HallLayoutStore save/reload; no player save accessed.",
		"rows": native_rows,
	}
	var out := FileAccess.open(report_path, FileAccess.WRITE)
	out.store_string(JSON.stringify(result, "  ") + "\n")
	out.close()
	print("PLACEMENT_202_RESULT ok=", ok, " count=", count, " created=", primary.props.size(), " fits=", fits_count, " top_hang=", placed_top_hang, "/", top_hang_count, " failures=", failures)
	base.free()
	quit(0 if ok else 1)
