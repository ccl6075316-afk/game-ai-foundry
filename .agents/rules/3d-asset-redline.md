---
trigger: always_on
---
# 3D 美术资产制作红线（本仓库持久规则）

1. **严禁程序硬拼低劣可见美术**：所有玩家直观可见的 3D 物件（展缸外饰散件、窗框/拱门、立柱、压顶/顶盖、展厅家具、外包岩石、缸内造景、地砖/墙板等），严禁用 Godot `BoxMesh` 拼接或无原画手写 Blender 几何体凑合交付。
2. **严格遵循原画驱动六面建模管线**：执行 `resources/skills/aquascape-production/SKILL.md` 与 `resources/aquascape/ORTHOGRAPHIC-METHOD.md`：
   - **先图后模（`validate before matting`）**：每件独立散件必须先生成 **3×2 六面纯白底正交原画**（正/背/左/右/俯/仰），先人工/用户看图核对六面比例、遮挡、结构点与真实贯通洞口，确认通过后再进 Blender 建灰模与贴图。
   - **按结构选管线**：实心块状走 `six_view_reef_relief`；带窗洞、框体、拱门、镂空走 `aperture_or_branching_structure`（必须具备真实几何穿洞与内壁厚度，严禁用黑洞贴图充洞）。
   - **像素质感红线**：保留原尺寸最近邻像素（`NEAREST 9728`）、`Roughness = 1.0`、硬朗折面体块；严禁对硬景/建筑散件套用鱼类 PBR 的平滑细分或线性平滑重烘。
   - **交付门禁**：闭合流形、严守面数预算、保留可编辑 `.blend` 源，并在 Godot 4.7.1 冷读多视角实机验收。
3. **散件化 + 对齐原版 UI**：展缸外观优先设计为可单独吸附到任意一面（支持四边全空纯玻璃）的独立散件库，套装仅作为可拆解微调的散件组合蓝图；编辑器直接复用原大厅右侧面板（`HallShellInspector`），避免另起割裂界面。
