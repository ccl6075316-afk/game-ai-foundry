extends SceneTree
## Full 84-species end-to-end game runtime gate (2026-12-08):
## Verifies on ALL 84 species through real game classes:
##   1) FishDisplayCatalog.SPECIES & LABELS (84/84)
##   2) FishInstanceFactory.create_display() first load + FishAppearanceCache second load
##   3) FishMeshLod.apply() LOD1-3 injection on GLB ArrayMesh
##   4) 4-action switching (Swim/Turn/Ascend/Dive) + JawAction step
##   5) FishInstanceFactory.create_fishing() + FishingVolumeFish.bind_upper_lip()
##   6) ShellInterior.length_m() > 0

const Catalog := preload("res://scripts/aquarium/FishDisplayCatalog.gd")
const Factory := preload("res://scripts/aquarium/FishInstanceFactory.gd")
const Cache := preload("res://scripts/aquarium/FishAppearanceCache.gd")
const FishLod := preload("res://scripts/aquarium/FishMeshLod.gd")
const FishingFish := preload("res://scripts/screens/FishingVolumeFish.gd")
const Interior := preload("res://scripts/aquarium/tank_design/ShellInterior.gd")
const Data := preload("res://scripts/aquarium/FishRuntimeData.gd")

func _initialize():
    call_deferred("_run")

func _run():
    Data.begin_entry()
    Cache.clear()
    var factory := Factory.new()
    var profiles: Dictionary = factory.load_profiles()
    var host := Node3D.new()
    root.add_child(host)

    var sps: Array = Catalog.SPECIES
    var failures := []
    var ok_display := 0
    var ok_cached := 0
    var ok_lod := 0
    var ok_actions := 0
    var ok_fishing := 0
    var ok_jaw := 0

    if sps.size() != 84:
        failures.append("Expected 84 SPECIES, got %d" % sps.size())

    for sp in sps:
        if not Catalog.LABELS.has(sp) or str(Catalog.LABELS[sp]).is_empty():
            failures.append(sp + ": missing label")
        if not profiles.has(sp):
            failures.append(sp + ": missing motion profile")
            continue
        if Interior.length_m(sp) <= 0.0:
            failures.append(sp + ": ShellInterior.length_m <= 0")

        var prof: Dictionary = profiles[sp]
        var len_m := float(prof.real_length_cm) * 0.01

        # 1) First display load
        var e1: Dictionary = factory.create_display(host, sp, len_m, prof, Vector3.ZERO, 0.0)
        if e1.is_empty():
            failures.append(sp + ": create_display(first) failed")
            continue
        ok_display += 1

        # Verify LODs present on mesh surface
        var mi := e1.model.find_children("*", "MeshInstance3D", true, false)[0] as MeshInstance3D
        var surfs: Array = (mi.mesh as ArrayMesh).get("_surfaces")
        var lods: Array = surfs[0].get("lods", [])
        if lods.size() >= 2:
            ok_lod += 1
        else:
            failures.append(sp + ": FishMeshLod not applied (lods=%d)" % lods.size())

        # 2) Four actions + step + jaw action
        var ctrl = e1.controller
        var act_ok := true
        for act in ["Swim", "Turn", "Ascend", "Dive"]:
            if not ctrl.set_action(act, true):
                act_ok = false
            ctrl.step(0.12)
        if act_ok:
            ok_actions += 1
        else:
            failures.append(sp + ": 4-action switch failed")
        if ctrl.has_method("play_jaw_action"):
            ctrl.play_jaw_action()
            ctrl.step(0.4)
            ok_jaw += 1

        # 3) Second cached display load
        var e2: Dictionary = factory.create_display(host, sp, len_m, prof, Vector3(1.0, 0.0, 0.0), 0.5)
        if not e2.is_empty() and bool(e2.loading.get("reused_appearance", false)):
            ok_cached += 1
        else:
            failures.append(sp + ": cached display load failed")

        # 4) Fishing load + exact upper-lip vertex recipe binding
        var ef: Dictionary = factory.create_fishing(host, sp)
        if ef.is_empty() or ef.get("mouth_recipe", {}).is_empty():
            failures.append(sp + ": create_fishing failed")
        else:
            var fv := FishingFish.new()
            var bound := fv.bind_upper_lip(ef.model, ef.skeleton, ef.mouth_recipe)
            if bound:
                ok_fishing += 1
            else:
                failures.append(sp + ": FishingVolumeFish.bind_upper_lip failed")
            fv.free()

        e1.carrier.free()
        if not e2.is_empty():
            e2.carrier.free()
        if not ef.is_empty():
            ef.carrier.free()

    Cache.clear()
    host.free()
    print("VERIFY_84_RUNTIME: total=%d display=%d cached=%d lod=%d actions=%d jaw=%d fishing=%d failures=%d" % [
        sps.size(), ok_display, ok_cached, ok_lod, ok_actions, ok_jaw, ok_fishing, failures.size()
    ])
    for f in failures:
        print("  FAIL: ", f)
    quit(0 if failures.is_empty() else 1)
