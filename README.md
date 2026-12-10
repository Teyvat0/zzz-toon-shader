# ZZZ_Toon · 绝区零风格卡通着色器（Blender 5.3）

一套可以直接追加（Append）进自己材质的卡通着色器节点组，做出《绝区零》那种「三段明暗 + 脸部阴影 + 发丝高光 + 描边」的效果。版本 **v0.5.1**，面向 **Blender 5.3 原生 NPR 管线**。

![ZZZ_Toon 渲染效果总览](docs/images/showcase_trio.jpg)

![面部 SDF 与边缘光特写](docs/images/showcase_closeup.jpg)

> 同人性质的非官方工程，与米哈游无关；仓库里没有角色模型、游戏贴图或游戏数据。Goo Engine 4.4 已不再维护，旧版见历史标签 `v0.4.1`。

如果不想手动连节点，可以用配套插件 [zzz-toon-plugin](https://github.com/Teyvat0/zzz-toon-plugin) 一键完成配置。

## 包里有什么

打开 `ZZZ_Toon_Core.blend`，会看到 3 个节点组（都开了防误删）：

| 节点组 | 作用 | 你要动它吗 |
|---|---|---|
| `ZZZ_Toon_Core` | 核心着色：78 个输入、6 个输出，内部按 4 个阶段、13 个子模块封装，走 5.3 原生「基底层 + 逐灯增量」双路光照，内置丝袜透肉、粒子加法叠层、鼻线肤色自适应、双面布料背面压暗与侧脸眼透衰减 | 不用拆内部；双击阶段模块可以看细节 |
| `ZZZ_Toon_Maps` | 贴图拆包：把游戏里红绿蓝黄混在一起的 `_N` / `_M` / `_A` 数据图，翻译成法线、金属、遮罩等 10 个通用口 | 不用动，连给 Core |
| `ZZZ_Toon_Outline` | 描边壳上色：按材质分区取 5 组描边色，迎光/背光自动调亮度 | 连到外层描边材质输出 |

## 接入步骤（4 步）

### 1. 追加节点

Blender 5.3 里「文件 → 追加」，选 `ZZZ_Toon_Core.blend` → `NodeTree`，把 3 个节点组追加进工程。

### 2. 贴图别设错色彩空间

**法线、数据、遮罩类贴图必须设成 `Non-Color`（非颜色）**。如果留成默认的 `sRGB`，法线会歪、阴影接缝发黑、金属度全乱。这是最常见的坑。

| 游戏贴图 | 接到哪 | 色彩空间 |
|---|---|---|
| `_D` / `_MainTex`（固有色） | `Core.Base Color`；脸部再把 Alpha 接 `Nose Alpha` | `sRGB` |
| 身体 `_N` / `_LightTex`（法线 + 阴影偏移） | `Maps.Light Tex` | `Non-Color` |
| 脸部 `_FaceMap` / 脸部 `_LightTex`（脸部阴影） | **不进 Maps**：单独拆 RGB，原图接 `Face SDF` / `Face Edge`，横向翻转 `(1-u, v)` 接 `Mirror` | `Non-Color` |
| `_M` / `_OtherDataTex`（分区 / 金属 / 高光） | `Maps.Other Data` | `Non-Color` |
| `_A` / `_OtherDataTex2`（光滑度 / MatCap 遮罩） | `Maps.Other Data 2` | `Non-Color` |
| `_MatCapTex`（环境球反光） | UV 接 `Maps.MatCap UV`，颜色接 `Core.MatCap` | `sRGB` |

### 3. 设置材质域和光照向量

1. 材质属性的渲染方法设为 `DITHERED`（粒子 / FX 等半透明叠层才用 `BLENDED`，普通身体材质别用，会穿帮）。
2. `Domain`（着色域）必填：
   - `1` = 脸部（走 SDF 光照和鼻尖线，按 Face Mask 在脖子处过渡回身体光照）
   - `2` = 眼睛 / 眉毛 / 牙齿（保持原图颜色，不被色调曲线压偏）
   - `3` = 身体 / 衣服 / 头发
3. 光照与头部向量（一般由几何节点或驱动器实时喂）：
   - `Light Dir`：世界空间里指向光源的方向；
   - `Head Center` / `Head Forward` / `Head Right`：头部位置、正前方向、右侧方向，只影响脸部阴影和发丝球面高光。

### 4. 连接输出

- `Core.Shader` → 材质输出 `Surface`。
- 要用双层合成（眼睛透过头发、屏幕空间边缘光）时，把 `Avatar`、`AOV Normal`、`AOV Rim`、`Hair Front` 接到对应的 `Output AOV` 节点。

## 贴图通道速查

| 贴图 | R | G | B | A |
|---|---|---|---|---|
| 身体 `_N` | 法线 X | 法线 Y | 阴影偏移（0.5 中性） | 未用 |
| 身体 `_M` | 材质分区 ID（0 / 0.2 / 0.4 / 0.6 / 0.8） | 金属度 | 高光遮罩 | 未用 |
| 身体 `_A` | 预留 AO（当前不乘入） | 光滑度 | MatCap / 自发光遮罩 | 未用 |
| 脸部 `_FaceMap` | 脸部阴影阈值 | 鼻梁/唇周锐化边界 | 忽略 | Face Mask（0 处退回身体阴影） |
| 脸部 `_D` | 底色 R | 底色 G | 底色 B | 小于 1 的像素画鼻尖线 |

## 常用参数

- **阴影**（Shade）：`Light Edge`（默认 0.665，越大阴影越多）、`Shadow Depth`（0.33）、`Softness`（0.03）、`Shallow Tint` / `Deep Tint`。脸部软硬看 `Face Soft`。
- **发丝高光**（Specular）：`Hair Spec` 大于 0 开启，越大越亮；`Hair Soft` 控制亮块边缘；`Head Sphere`（默认 0.28 米）是以头心为中心的球面法线半径，设 0 关闭。
- **金属**：`Metal = 1` 时高光可以超白；`Metal Diffuse Darken`（0.96）会按 MatCap 自动压暗，防止纯金属发黑。`Chrome` 和 `Chrome Tint` 是环境球反光比例和染色。
- **脸部**：`Face Light Dir` 是独立面部主光（不接就回退到 `Light Dir`）；没有脸部 SDF 的模型把 `Face Normal Mix` 设 1.0，用 3D 椭球法线代替。
- **边缘光 / 鼻尖线 / 自发光**：`Rim Strength`、`Rim Width` 控边缘光；`Nose Line` 开关鼻尖线（仰俯视角会自动判断，颜色会随肤色自适应，不发红发灰）；`Emission Color` / `Emission Strength` 接自发光，支持超白 HDR 给后期 Bloom。
- **双面布料与侧脸眼透**：非皮肤/非眼部的受光布料背面会自动温和压暗，裙摆和袖口内衬更有立体感；输出给合成器的 `Hair Front` 遮罩会随头骨朝向在侧脸自动淡出，避免侧面视角眼睛穿帮。
- **模型不是标准米制**：调 `Model Scale`，接触阴影距离、边缘光厚度、头部球半径都会按比例缩放。

## 从源码重新生成 .blend

节点全部由 `zzz_toon/` 下的 Python 脚本生成，没有手工黑盒连线。完整架构、公式和自检流程见 [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md)。

```bash
# 在 Blender 5.3 下重新导出压缩版 ZZZ_Toon_Core.blend（含拓扑与无重叠自检）
blender --factory-startup -b --python export.py
```

| 文件 | 用途 |
|---|---|
| `docs/IMPLEMENTATION.md` | 四阶段 13 子模块的管线图、公式、构建校验 |
| `docs/ROADMAP.md` | 迁到 5.3 原生 NPR 节点和丝袜 / 武器 / FX 的路线 |
| `zzz_toon/toon_core.py` | Core 的接口、面板分组、参数说明 |
| `zzz_toon/toon_build.py` | Core 的四阶段构建与顶层组装 |
| `zzz_toon/toon_maps.py` | Maps 贴图拆包节点组 |
| `zzz_toon/toon_outline.py` | Outline 描边材质与厚度 |
| `zzz_toon/toon_surface.py` | 插件侧连接 Core / Maps / MatCap 的桥接 |
| `zzz_toon/toon_lib.py` | 节点生成、局部入口隐藏、自动排版 |
| `export.py` | 校验 NPR 节点、拓扑自检、原子导出 |

## 许可

- Python 源码（`zzz_toon/*.py`、`export.py`）：**MIT**，见 [LICENSE-MIT.txt](LICENSE-MIT.txt)，可自由嵌入商业或开源项目（包括 GPL 项目）。
- 导出的节点资产（[ZZZ_Toon_Core.blend](ZZZ_Toon_Core.blend)）：**CC BY 4.0**，见 [LICENSE.txt](LICENSE.txt)。分发时请署名 `ZZZ_Toon by Teyvat0 (CC BY 4.0)`。

## 开发方式

代码、测试与文档由 [dsh（DeepSeek Harness）](https://github.com/deepseek-ai/deepseek-harness) 和 Antigravity（Gemini）驱动的 AI 编程代理协助完成，作者负责需求、方向与验收。
