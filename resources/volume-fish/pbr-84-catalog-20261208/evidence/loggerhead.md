# Loggerhead Sea Turtle (*Caretta caretta*, 红海龟 / 蠵龟) — 游动实证资料

## 1. 物种与生态定位
- **学名**：*Caretta caretta*（海龟科 Cheloniidae，大洋与近海洄游型大型肺呼吸海洋爬行动物）
- **常见甲长**：`80–110 cm`
- **推进分类**：**水下“8 字形”前肢同步动力飞行（Subaqueous Foreflipper Power-Stroke Flight）**

## 2. 实证速度、摆频与守位能力
- **经典生物力学实证**：Davenport et al. (1984 *Proc. R. Soc. B*)、Wyneken (1997) 与 Rivera et al. (2011 *J. Exp. Biol.*) 实测海龟游动机制：
  - 硬质背甲保持刚性稳定，**双侧前鳍肢（`Shoulder` + `Foreflipper`）同步作倾斜“8 字形”大幅上下与前后划动**，并在下划（产升力+推力）与上划（高攻角羽化产前推）之间大幅翻转攻角（`±32°` 弦向扭转），鳍尖弹性滞后约 `0.70 rad`；
  - **后鳍肢（`Hindflipper`）在常规巡航时收拢于尾后作流线型水平尾舵/升降舵**，转弯时内侧后鳍展开制动转向，上浮/下潜时作俯仰舵面；
  - 常规巡航 `0.35–0.70 BL/s`（拍频 `0.35–0.45 Hz`，周期 `~2.6 s`），逃逸爆发可达 `2.5 BL/s`。
- **能否守位及条件**：**能（`can_station_hold = true`，`benthic_rest_or_slow_tread`）**。常静卧礁床休息或缓慢划水驻留，并需周期性上浮水面换气。
- **呼吸与嘴型**：肺呼吸动物，水下常态角质喙部紧闭（`air_breather_closed_beak`），保留 `JawOpen` 啃咬动作。

## 3. 动画参数映射（SOP v2.3）
- 周期 `2.60 s`（`0.38 Hz`），前鳍 8 字形动力翼拍 + 弹性翼尖滞后 + 后鳍舵面控制 + 头部稳像与闭喙，完整 5 态 + 四元数 `JawOpen`。
