# 造景与水草扩充计划（102 → 202 件）

机读任务总表：[expansion-202-backlog.json](expansion-202-backlog.json)  
执行规范：[SKILL.md](../skills/aquascape-production/SKILL.md) · [production-sop.md](../skills/aquascape-production/references/production-sop.md) · [geometry-budgets.json](geometry-budgets.json)

## 1. 数量与结构配比

- **当前正式存量**：102 件（`aquascape-v5` 37 + `aquascape-decor-v1` 13 + `aquascape-reef-foundation-v1` 6 + `aquascape-expansion-v1` 46）
- **本次新增目标**：**100 件**（已校验与现有 102 件零 ID 冲突；其中 `reef_stepped_buttress` 与 `red_tiger_lotus` 已在 `work/` 完成从零试作）
- **合并总计**：**202 件**

| 大类 | 现有 | 新增 | 合并后 | 说明 |
|---|---:|---:|---:|---|
| A. 淡水水草 | 28 | +22 | 50 | 焦点红草/斑纹莲座、彩色有茎、附生/草皮/莫丝球、浮水与挺水 |
| B. 海洋海草与高耸海藻 | 7 | +18 | 25 | 含 4 种海洋游戏标志性「高茎短叶/长绳」竖向海藻林（鹅毛巨藻、高茎铜藻、公牛巨藻、长绳藻） |
| C. 珊瑚、海葵与固着生物 | 16 | +18 | 34 | 从 0 补齐 5 种海葵 + 7 种亮色软珊瑚/LPS + 3 种硬珊瑚 + 大砗磲/管虫/藤壶 |
| D. 岩石与礁体硬景 | 25 | +16 | 41 | 青龙/太湖/木化石、海蚀阶梯礁/双拱礁桥/转角崖、底床碎石过渡堆、特色地貌 |
| E. 沉木、红树与自然落叶 | 13 | +10 | 23 | 红树支柱根拱门/岸壁、缸顶垂吊根幕、盆景木、黑水枯叶/果壳 |
| F. 人文摆件与人工鱼礁 | 13 | +16 | 29 | 航海沉船、东方古韵、古代遗迹、写实人工生态鱼礁/消波块/涵管/木栈桥 |
| **总计** | **102** | **+100** | **202** | — |

## 2. 四批次执行顺序

| 批次 | 优先级 | 件数 | 核心主题 |
|---|---|---:|---|
| `batch-1` | **P0** | 28 | 海洋海草 + 4 种高耸海藻林 + 海葵零突破（5）+ 红树河口（4）+ 海蚀阶梯礁（已试作） |
| `batch-2` | **P1** | 25 | 淡水焦点红草/有茎/浮水（17，含已试作 `red_tiger_lotus`）+ 亮色 LPS/软珊瑚（5）+ 大砗磲/管虫/藤壶（3） |
| `batch-3` | **P1** | 26 | 经典淡水石/海洋礁骨架/特色地貌（15）+ 黑水沉木/垂根/枯叶（6）+ 莫丝球/草皮/附生蕨（5） |
| `batch-4` | **P2** | 21 | 全部人文摆件与人工生态鱼礁（16）+ 剩余高辨识度珊瑚（5） |

## 3. 流水线与硬性红线（GPT 必读）

1. **像素质感红线**：全部保持高密度最近邻像素画风（`minFilter=9728, magFilter=9728`、`Roughness=1.0`、无 mipmap 内嵌导入）；**严禁对石/木/摆件套用鱼类 PBR 的 Catmull-Clark 圆润细分或线性平滑重烘**。
2. **四条构建路由（与 JSON `pipeline` 字段一一对应）**：
   - `six_view_reef_relief`（32 件）：3×2 六面纯白底原画 → `slice_six_view_sheet.py`（核对 LEFT/RIGHT 端视防重复）→ `rock-shapes.json` → `build_reef_relief_set.py` → `blender_reef_mesh.py --editable-dir` 打包 `.blend`。
   - `rooted_broadleaf_plant`（31 件）：3×2 整簇六面图 + 4 片无重叠分离单叶图 → `build_rooted_plant.py` + `blender_rooted_plant.py` → 自动反索引、`COLOR_0` float32、NEAREST `9728`、`MASK 0.5`、打包 `.blend` 与 `RootedCurrent` 校验。
   - `rooted_ribbon_or_tube_plant`（16 件，含高茎海藻/海草/海葵/触手 LPS）：参考 `marine-d/model.py` + `freshwater-e/build_plants.py` 构建闭合实心管/丝带壳并输出可编辑 `.blend` 与 `RootedCurrent` GLB（注意避免 64×64 糊块，优先高清晰像素贴图）。
   - `aperture_or_branching_structure`（21 件，含太湖石、双跨礁桥、红树拱门、沉船肋骨、人工鱼礁等）：必须具备真实贯通洞口或清晰分支空隙与内壁厚度，严禁用黑洞贴图冒充几何洞，并按 `build_decor_ten.py` / `reef_through_arch` 思路过穿洞射线检验。
3. **交付门禁**：每件必须严格低于 `geometry-budgets.json` 对应档位 `hard_limit`，闭合流形（`open_edges=0, nonmanifold_edges=0`），在 Godot 4.7.1 实机完成多视角/灰模/水中摆动冷读验收后再由用户确认入库。
