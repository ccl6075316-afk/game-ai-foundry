# Grass Carp (*Ctenopharyngodon idella*, 草鱼) — 游动实证资料

## 1. 物种与生态定位
- **学名**：*Ctenopharyngodon idella*（鲤科 Cyprinidae，江河湖泊中下层大型草食性鱼类）
- **常见体长**：`45–90 cm`
- **推进分类**：**流线纺锤亚鲹科型（Subcarangiform-Cyprinid）**

## 2. 实证速度、摆频与守位能力
- **日常巡航与泳道实证**：Cai et al. (2014 *Fish Physiol. Biochem.*) 与 Xiong et al. (2014) 泳道测定草鱼临界游速 `U_crit ≈ 3.8–5.0 BL/s`，日常巡航 `0.5–1.3 BL/s`，爆发冲刺可达 `6.2 BL/s`。
- **步长与推进波**：相比高体的鲤鱼/鲫鱼，草鱼身体更修长圆筒，步长更大（`0.60 BL/次`）、波长更舒展（`λ ≈ 0.94 BL`），游姿沉稳流畅，转向半径略宽（`0.98 BL`）。
- **能否守位及条件**：**能（`can_station_hold = true`，`river_current_hold`）**。常在缓流岸边水草区顶流或缓游守位啃食水草。
- **呼吸与常态嘴型**：**颊泵呼吸（`buccal_pump`）**，常闭（`0.6°`）+ 沉稳颊泵呼吸（`+3.4°`）。

## 3. 动画参数映射（SOP v2.3）
- 周期 `1.90 s`（`0.53 Hz`），波长 `0.94 BL`，弯转半径 `0.98 BL`，内倾 `11°`，5 态循环 + 四元数 `JawOpen`（`10°`）。
