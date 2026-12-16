# 3D 鱼生产知识索引（SOP v4.7 · 2026-12-06 更新）

> **唯一生产标准**：全部新建、重建与原位整修统一执行 **[SOP v4.7（new-fish-pbr-sop-v2.md）](new-fish-pbr-sop-v2.md)**。此前零散的多套旧版方法卡、控制笼重建卡、旧版借用 `.obj` 脚本与旧指令文档均已清理删除，杜绝冲突与流程回退。

## 一、现役权威文档（仅 4 份）

| 文档 | 职责 |
|---|---|
| [new-fish-pbr-sop-v2.md](new-fish-pbr-sop-v2.md) | **唯一全流程权威生产 SOP（v4.7）**：100% 原创清房拓扑、原画 0.0mm 自动锁眼与口裂曲线、纯 4 正交+局部厚度成对鳍 2K UV 与背腹高度隔离、Step B0 纯 Y 轴柔颊与外皮翻转面展开、体素前合颌/封洞 + 仰视真嘴实扫、多分区只读 BVH 贴面、四轨拓扑规范、`-t 1` 确定性冷导、10 项自检门禁与 Stage 6 正式装载 |
| [display-length-budget.md](display-length-budget.md) | 面向 5 万鱼同屏的「体长 × 形态复杂度（`anatomical_group`）」LOD0 预算与 `cli/fish_budget.py` 对应关系 |
| [lively-swim-kinematics-standard.md](lively-swim-kinematics-standard.md) | **唯一游动与转向运动学权威 SOP（v2.3 · 2026-12-07，已验收 25 物种）**：一鱼一档实证立档、Midline-IK 实证中线逆解、5 态运动套件（循迹跟随掉头 + 须鲸压坡滚转）、资产/寻路分层与 `locomotion_meta.json`、4 大常态游动嘴部呼吸与活体四元数 `JawOpen`、独立眼球-眼窝锁重防放大缩小、6 节尾/中点父骨/C¹ 颈部蒙皮四大避坑与 10 项自动化体检门禁 |
| [rework-80-13fish-acceptance-lessons-20261202.md](rework-80-13fish-acceptance-lessons-20261202.md) | 80 鱼返修验收台账（含 Batch 8 历史 `.obj` 雕塑物种待原创建模清单） |

## 二、独立专题与只读历史归档（不再用于新鱼生产）

以下文档因被根 `AGENTS.md`、`docs/3D-ASSET-KNOWLEDGE.md` 或旧 `cli/volume_sop.py` 哈希快照引用而保留为只读历史溯源，**严禁作为新鱼生产的替代 SOP**：

- **独立肢体专题**：[octopus-motion-lessons-20261123.md](octopus-motion-lessons-20261123.md)（章鱼软体多腕运动专项）
- **旧时代主 SOP 与导出归档（2026-10/11）**：[production-sop.md](production-sop.md)（含历史第 8 节游动衔接参考）、[final-asset-export.md](final-asset-export.md)、[production-workflow-gates.md](production-workflow-gates.md)、[single-material-source-finalization.md](single-material-source-finalization.md)、[accepted-fish-retention-20261105.md](accepted-fish-retention-20261105.md)
- **旧时代单点记录归档（供历史交接追溯）**：[fin-types-thickness-tail.md](fin-types-thickness-tail.md)、[fin-source-shape.md](fin-source-shape.md)、[source-surface-repair.md](source-surface-repair.md)、[mouth-first-review.md](mouth-first-review.md)、[mouth-material-continuity.md](mouth-material-continuity.md)、[mouth-repair.md](mouth-repair.md)、[mouth-repair-lessons-20261031.md](mouth-repair-lessons-20261031.md)、[eye-volume.md](eye-volume.md)、[performance-audit.md](performance-audit.md)、[command-rejection-recovery.md](command-rejection-recovery.md)、[portable-finalization-tools.md](portable-finalization-tools.md)、[portable-material-lessons-20261030.md](portable-material-lessons-20261030.md)、[portable-production-lessons-20261030.md](portable-production-lessons-20261030.md)、[four-fish-lessons-20261031.md](four-fish-lessons-20261031.md)、[red-seabream-lowpoly-trial-lessons-20261101.md](red-seabream-lowpoly-trial-lessons-20261101.md)、[library-aligned-head-finite-roots-20261106.md](library-aligned-head-finite-roots-20261106.md)、[static-merge-secondary-model.md](static-merge-secondary-model.md)
