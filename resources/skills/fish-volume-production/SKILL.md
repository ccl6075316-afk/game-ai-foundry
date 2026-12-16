---
name: fish-volume-production
description: Build or repair 100% original, single-material PBR, rigged 3D fish and marine species in Game AI Foundry following authoritative SOP v4.7 (strictly zero external .obj mesh copying, art-locked 0.0mm eyes & mouth curves, pure 4-ortho + local-thickness paired-fin 2K UV with dorsal/ventral z-separation, Step B0 smooth cheek + zero folded-cheek gate, enforced 2x-grid lip/operculum gates, deterministic -t 1 cold export and Godot 4.7.1 QA). Use for fish production and its SOP maintenance; use aquascape-production for plants and scenery.
---

# 原画驱动的 3D 海洋生物生产（SOP v4.7）

定位实际 Foundry 根目录与目标游戏，先读根 `AGENTS.md` 与 [工具箱合同](../gamefactory-toolkit/SKILL.md)。代码路径相对 Foundry 根目录；仓库技能是唯一维护源。

## 唯一权威开工入口（SOP v4.7 · 2026-12-06 Track B 7 鲨 + Track C 3 须鲸 10/10 全过审定稿版）

- **唯一全流程权威生产 SOP（必读）**：[全新与返修海洋生物统一权威生产 SOP v4.7](references/new-fish-pbr-sop-v2.md)
  - **100% 原创清房拓扑 + 只读 BVH / 洁净体素 SDF 红线**：外部参考 `.glb`/`.obj` 仅限临时只读 `BVHTree` 与体素导向，提取后立刻 `read_factory_settings(use_empty=True)` 清场从零新建水密清房拓扑（所有 `*_from_obj.py` 已永久删除）；
  - **脚本级唇线/鳃盖硬门禁**：`prepare_body_first_donors.py`（已删 `detect_mouth()` 与旧单通道 `detect_real_gill_curve()`）、`build_body_first_fish.py` 与 `batch_precheck_and_audit.py` 强制执行 2× 头部网格 `head_lip_gill_grid_2x.png` 标定 4 曲线 `lip_bands` + `detect_operculum_multicue()` / `gill_ctrl_px`，缺失即报错中止；
  - **四轨 100% 原创建模**：Track A 硬骨鱼 / **Track B 软骨鱼鲨鱼（7/7 全过审）**（`build_original_shark.py` + `shark_mouth_v44.py`：张嘴参考先合颌 + 体素前内腔预封平 + Step B0 纯 Y 轴柔颊 + 0.0mm 原画锁眼 + 仰视实扫真嘴 + 外皮翻转面展开 `outer_inverted_cheek==0` + 纯 4 正交局部厚度成对鳍 2K UV + 背腹高度隔离）/ **Track C 巨型大口须鲸（3/3 全过审）**（`build_original_cetacean.py`：3D 分颌与 2D 贴图 1:1 共用原画口裂曲线 `f_mouth(x)` + 口角锁眼）/ Track D 鳗鱼与宽扁异形底栖种。
- **配套专册（按需查表）**：
  - 验收进度与待重建台账：[80 鱼返修验收台账](references/rework-80-13fish-acceptance-lessons-20261202.md)
  - 体长 × 形态复杂度预算：[display-length-budget.md](references/display-length-budget.md)（`cli/fish_budget.py`）
  - 5 大类群游动运动学标准：[lively-swim-kinematics-standard.md](references/lively-swim-kinematics-standard.md)
  - 参考索引与历史归档边界：[knowledge-index.md](references/knowledge-index.md)

## 现役脚本清单（`resources/scripts/fish-pbr-pipeline/`）

| 脚本 | 职责与硬门禁 |
|---|---|
| `prepare_body_first_donors.py` | 硬骨鱼供体切鳍、`.obj` 只读厚度/俯宽量测、`detect_operculum_multicue()`、`head_lip_gill_grid_2x.png`（支持 `--prep-grid-only` 预检），无 `lip_bands` 直接抛错阻断 |
| `build_body_first_fish.py` | Track A 硬骨鱼 100% 原创建模、外凸圆弧唇+中空口腔、48 角斜颊圆眼球、水密水翼鳍、PBR 烘焙与冷导出；无验证 `lip_bands` 直接抛错阻断 |
| `build_original_cetacean.py` | Track C 巨型须鲸 100% 原创清房多分区 BVH 贴面重拓扑（蓝鲸/真·座头鲸/长须鲸已过审），纯 Blender 5 + NumPy、`-t 1` 确定性冷导 |
| `build_original_shark.py` + `shark_mouth_v44.py` | Track B 软骨鱼/鲨鱼 SOP v4.6 100% 原创清房重拓扑（体素前内腔预封平 + 仰视实扫真嘴曲线 + 精准嘴角拆边 + 鳃帮子弹性肉膜/圆厚下唇 + 双半幅连续 UV + `trunk_hw`/尾柄平滑反荫蔽 + `mouth_curve_audit.json`） |
| `batch_precheck_and_audit.py` | 硬骨鱼头/腹/唇/鳃前检（缺 `lip_bands` 返回非零失败）与 `side_iou` 产后量化审计 |
| `audit_formal_species_sop.py` | 存量正式库 `.blend` 只读体检（水密、眼球弧度、`.obj 3×3` 鳍厚、多线索主鳃盖） |
| `upgrade_formal_batch_v35.py` / `upgrade_formal_f5_special.py` | 存量健康拓扑正式鱼的原位单材质 PBR / 实心鳍 / 形态键保活升级（不用于借用外部 `.obj`） |
| `fish_pbr_relief_core.py` | 共享 OpenGL 法线 / 缎面 ORM / 跨岛保护核心库 |
| `verify_80_gate.py` / `verify_fish_pbr_gate.gd` / `fish_pbr_source_gate.gd` | 自动化单材质 / 水密 / 冷导 SHA-256 / Godot 门禁校验 |

## 交付与边界铁律

1. **先亲眼审图再汇报**：每条新鱼必须渲染并亲自用 `read_file` 审过 8 视角对照图（含正底视、正顶视、左右侧视、闭嘴 0°、全开斜前 3/4 + 正面特写）及下位嘴物种专属 **1:1 仰视红绿曲线叠加图 `compare_ventral_<sp>.png`**；确认左/中/右三点误差 `<= 1.5mm`、零穿模、零双嘴/下巴凹洞、零硬边色差、零拉丝后才交用户看三窗审查器。
2. **macOS Godot 规则**：严禁与 Blender 并发；调用 `Godot_mono.app` 必设 `DOTNET_ROOT=$HOME/.gamefactory/toolchain/dotnet` 并加入 `PATH`；审查窗居中置底不抢焦。
3. **正式目录边界**：未获用户明确指令前，严禁修改 `projects/fishing-2d/` 内资产或执行 `git push`。
4. **知识收尾**：每轮沉淀的通用新方法只回写唯一权威 SOP [new-fish-pbr-sop-v2.md](references/new-fish-pbr-sop-v2.md)，不另建平行的零散 SOP 文档。
