# Mahi-Mahi (*Coryphaena hippurus*, 鲯鳅 / 鬼头刀) — 游动实证资料

## 1. 物种与生态定位
- **学名**：*Coryphaena hippurus*（鲯鳅科 Coryphaenidae，热带与亚热带远洋表层高速掠食鱼）
- **常见体长**：`70–130 cm`
- **推进分类**：**高速鲹科型（Carangiform-Pelagic）** + 通体长背鳍稳定滑行

## 2. 实证速度、摆频与守位能力
- **日常巡航与泳道实证**：Mager et al. (2014 *Env. Sci. Technol.*) 与 Stieglitz et al. (2016 *Sci. Rep.*) 泳道测定鲯鳅临界游速 `U_crit ≈ 4.5–5.5 BL/s`，海洋巡航 `1.0–2.0 BL/s`，追捕飞鱼短时冲刺可达 `10.0 BL/s`。
- **能否守位及条件**：**不能（`can_station_hold = false`，`none_obligate_ram`）**。属于专性冲压呼吸高速远洋鱼，需持续向前游动维持鳃流换氧。
- **呼吸与常态嘴型**：**专性冲压呼吸（`obligate_ram`）**，巡航维持稳定流线型微张口隙（`3.5° ± 0.6°`）。

## 3. 动画参数映射（SOP v2.3）
- 周期 `1.60 s`（`0.62 Hz`），波长 `1.04 BL`，弯转半径 `1.22 BL`，内倾 `15°`，长背鳍顺躯干波平滑滞后摆动。
