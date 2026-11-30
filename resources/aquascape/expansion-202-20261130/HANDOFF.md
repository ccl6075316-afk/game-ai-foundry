# 造景扩建 102 → 202 正式交付（2026-11-30）

用户在 Godot 4.7.1 统一审查窗复核全部 100 件新增造景（含 15 件 P0/P1 返修）后确认入库提交。正式游戏资产安装至 `projects/fishing-2d/game/assets/aquascape-expansion-v2/`（游戏提交 `6182eb10`），并在 `ShellInterior.gd` 注册为第五张造景目录；当前正式造景总数为 **202 件**（原有 102 件 + 本次 100 件，零 ID 与二进制哈希冲突）。

## 交付构成

- **正式 GLB 与目录（游戏仓库）**：`projects/fishing-2d/game/assets/aquascape-expansion-v2/`（100 件 GLB、对应 `.glb.import`、`catalog.json`，全部保持最近邻 `9728`、无 mipmap 内嵌、`Roughness = 1.0`、`Metallic = 0.0`、`generate_lods = false`）。
- **可编辑 `.blend` 源（本仓库 LFS）**：`source/<id>/<id>.blend` 共 100 份打包源，哈希记录见 [release.json](release.json)。
- **15 件 P0/P1 返修**：按 [EXPANSION-202-REWORK-20261129.md](../EXPANSION-202-REWORK-20261129.md) 完成 `red_mangrove_root_wall`、`hanging_root_curtain`、`green_star_polyps_mat`、`zoanthid_garden_rock`、`mushroom_coral_cluster`、`sun_coral_overhang`、`christmas_tree_worm_rock`、`torch_coral_colony`、`hammer_coral_branch`、`tube_anemone_cluster`、`sea_grapes_caulerpa`、`seed_pod_botanical_cluster`、`anubias_coffeefolia`、`anubias_lanceolata`、`bucephalandra_brownie_ghost` 重构与复拍，对照见 [rework-before-after.webp](evidence/rework-before-after.webp)。
- **3 项集成前工程修复**：
  1. `ShellInterior.gd`（游戏与 `resources/runtime/godot/aquascape/tank_design/ShellInterior.gd` 同步）原生支持 `placement_anchor = "top_hang"`（锚定 `waterline - 4 mm`）。
  2. 全目录 100 件均写入整型 `triangles` 元数据。
  3. 并入第 100 件 `reef_stepped_buttress`（556 三角 / 600 硬上限）。

## 验证证据

- **预算与拓扑门禁**：[budget.validation.json](budget.validation.json)（100 / 100 `ok = true`，全部闭合流形、零开边/非流形边、严格低于硬上限）。
- **Godot 4.7.1 正式冷导入与 202 件展缸摆放回读**：[placement-202.validation.json](placement-202.validation.json)（通过 [placement_202_probe.gd](placement_202_probe.gd) 实测 202 / 202 加载、入缸包络、`top_hang` 1/1 对齐与 `HallLayoutStore` 临时存档变换回读，未动玩家存档）。
- **各批次实机总览**：[marine-plants.webp](evidence/marine-plants.webp) · [anemones-and-estuary.webp](evidence/anemones-and-estuary.webp) · [batch-2.webp](evidence/batch-2.webp) · [batch-3.webp](evidence/batch-3.webp) · [batch-4.webp](evidence/batch-4.webp)。
