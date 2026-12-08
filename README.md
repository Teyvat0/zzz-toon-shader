# ZZZ_Toon（绝区零风格卡通着色器节点组）

> **一句话介绍**：一套为 **Blender 5.3 原生 NPR 管线**编写的《绝区零》风格卡通着色器节点组（`v0.5.0`）。你可以直接把 `ZZZ_Toon_Core.blend` 里的节点组追加（Append）到任何材质中使用；内部结构、公式与重建规范详见 **[着色器完整实现流程（docs/IMPLEMENTATION.md）](docs/IMPLEMENTATION.md)**；配套自动化插件请看 [Teyvat0/zzz-toon-plugin](https://github.com/Teyvat0/zzz-toon-plugin)。

![ZZZ_Toon 渲染效果总览](docs/images/showcase_trio.jpg)

![面部 SDF 与边缘光特写](docs/images/showcase_closeup.jpg)

*以上均为 Blender 5.3 原生 NPR 管线使用 ZZZ_Toon 节点组直出效果（仓库不含角色模型与贴图）。Goo Engine 4.4 已不再维护，旧版见历史标签 `v0.4.1`。*

> [!IMPORTANT]
> **声明**：非官方同人工程，与米哈游（miHoYo / HoYoverse）无关。仓库中不含任何游戏贴图、角色模型或游戏数值资产。

---

## 一、包里有什么（三个核心节点组）

打开或追加 [ZZZ_Toon_Core.blend](ZZZ_Toon_Core.blend) 时，你会看到 3 个已开启防误删（Fake User）的节点组：

| 节点组名称 | 作用 | 普通使用需不需要动里面 |
|---|---|---|
| **`ZZZ_Toon_Core`** | **核心渲染节点（v0.5.0）**：77 个输入 / 6 个输出（输入按 `Surface` / `Shade` / `Specular` / `Rim` / `Face` / `MatCap` / `Grade` / `Emission` / `Stocking` 九个面板分组，输出为 `Shader` / `Color` / `Avatar` / `AOV Normal` / `AOV Rim` / `Hair Front`）。顶层按 **4 大彩色阶段、13 个清晰子节点组** 模块化封装，采用 Blender 5.3 原生「基底层 + `LightAccumulation` 逐灯增量」双路架构，新增丝袜菲涅尔透肉模型（`Stocking`）与粒子/特效加色模式（`Additive Mode`）。 | 不用拆开改内部；双击任意阶段模块可清晰查看或微调 |
| **`ZZZ_Toon_Maps`** | **游戏贴图拆包器**：三阶段分区排版，把游戏里红绿蓝黄杂糅在一起的 `_N` / `_M` / `_A` 数据贴图，自动翻译成插件能直接读懂的 `Normal`、`Metal`、`Spec Mask`、`Emission Mask` 等 10 个通用端口。 | 不用动，直接连给 `ZZZ_Toon_Core` |
| **`ZZZ_Toon_Outline`** | **描边壳材质节点**：给加厚外翻的描边壳上色，按材质 ID 自动取 5 组描边色、深色表面收敛并在迎/背光侧动态调整亮度。 | 连到外层描边材质的输出即可 |

---

## 二、4 步快速接入任何模型材质

### 第 1 步：准备环境与追加节点
1. 请使用 **Blender 5.3+**（`ZZZ_Toon v0.5.0` 基于 Blender 5.3 原生 EEVEE NPR 节点 `LightEvaluation` / `ShadowRaycast` / `LightInfo` / `LightAccumulation` 构建；Goo Engine 4.4 冻结版本见 `v0.4.1` 历史标签）。
2. 在菜单栏点击 **文件 → 追加 (Append)**，选中 `ZZZ_Toon_Core.blend` → `NodeTree`，把上述 3 个节点组追加进你的工程。

### 第 2 步：正确设置贴图色彩空间（最容易踩坑！）

> [!WARNING]
> **千万注意色彩空间！**
> 所有**法线 / 数据 / 遮罩类贴图**在 Blender Image Texture 节点上**必须选 `Non-Color`（非颜色）**！如果误留成默认的 `sRGB`，法线会歪、阴影接缝会变黑、金属度也会全乱！

| 常见游戏贴图后缀 | 应该接哪里 | 色彩空间设置 |
|---|---|---|
| `_D` / `_MainTex`（固有色主图） | `ZZZ_Toon_Core.Base Color`（颜色）<br>脸部另外把它的 Alpha 连给 `Nose Alpha` | **`sRGB`** |
| `_N` / `_LightTex`（身体法线+阴影偏移） | `ZZZ_Toon_Maps.Light Tex` | **`Non-Color`** |
| `_FaceMap` / 脸部 `_LightTex`（脸部阴影） | **不进 Maps！** 单独 Split RGB：<br>原图连 `Face SDF`/`Face Edge`，横向翻转 `(1-u, v)` 采样连 `Mirror` | **`Non-Color`** |
| `_M` / `_OtherDataTex`（ID / 金属 / 高光） | `ZZZ_Toon_Maps.Other Data` | **`Non-Color`** |
| `_A` / `_OtherDataTex2`（光滑度 / MatCap 遮罩） | `ZZZ_Toon_Maps.Other Data 2` | **`Non-Color`** |
| `_MatCapTex`（环境球反光贴图） | UV 输入接 `ZZZ_Toon_Maps.MatCap UV`，颜色连 `ZZZ_Toon_Core.MatCap` | **`sRGB`** |

### 第 3 步：设置材质域和必填向量
1. 将材质属性中的 **渲染方法（Surface Render Method）** 设为 **`DITHERED`**（或 `BLENDED`，仅粒子/FX 等半透明叠层使用；避免普通身体材质误用 `BLENDED` 导致排序穿帮）。
2. **`Domain`（着色域）必填**：
   - `1` = 脸部（走 SDF 光照和鼻尖线，自动按 `Face Mask` 在脖子和下颌过渡回身体光照）
   - `2` = 眼睛 / 眉毛 / 牙齿（保持原图纯净色，不受色调曲线压偏）
   - `3` = 身体 / 衣服 / 头发
3. **光照与头部坐标向量**（建议由几何节点 / 驱动实时喂给材质）：
   - **`Light Dir`**：世界空间中**指向光源**的方向向量；
   - **`Head Center`、`Head Forward`、`Head Right`**：仅脸部阴影和发丝球面高光用到，分别是头部世界位置、面朝正前方的向量、头部右侧向量。

### 第 4 步：连接输出
- 将 `ZZZ_Toon_Core` 的 **`Shader`** 连接到材质输出节点的 **`Surface`**。
- 若使用双层合成（眼睛透过头发 / 屏幕空间加宽边缘光），可将 **`Avatar`**、**`AOV Normal`**、**`AOV Rim`**、**`Hair Front`**（前刘海定向眼透遮罩）连向对应的 `Output AOV` 节点。

---

## 三、贴图颜色通道速查表

当你手动调试材质时，这张表能帮你一眼看懂每一张怪异的红红绿绿贴图各在管什么：

| 贴图 | R（红）通道 | G（绿）通道 | B（蓝）通道 | A（透明）通道 |
|---|---|---|---|---|
| **身体 `_N` (`LightTex`)** | 切线空间法线 X | 切线空间法线 Y | 阴影偏移 `Shade Bias`（0.5 为中性） | 未使用 |
| **身体 `_M` (`OtherData`)** | 材质分区 ID（`0 / 0.2 / 0.4 / 0.6 / 0.8` 共 5 档） | 金属度 `Metal` | 高光遮罩 `Spec Mask` | 未使用 |
| **身体 `_A` (`OtherData2`)** | 预留 AO（当前暂不乘入光照） | 光滑度 `Smooth` | MatCap 遮罩 `MatCap Mask` / 自发光遮罩 `Emission Mask` | 未使用（前刘海眼透改由 `Hair Front` 驱动） |
| **脸部 `_FaceMap`** | 脸部阴影分布阈值（SDF） | 鼻梁/唇周锐化边界 `Face Edge` | **忽略**（勿接入 `Shade Bias`） | `Face Mask`（0 处退回身体阴影） |
| **脸部 `_D` (`MainTex`)** | 脸部基础颜色 R | 脸部基础颜色 G | 脸部基础颜色 B | `< 1` 的像素标记绘出的鼻尖线 |

---

## 四、常用调参指南

1. **调阴影位置与深浅**（`Shade` 面板）
   - `Light Edge`（默认 `0.665`）：亮部与阴影的交界线，越大阴影面积越大。
   - `Shadow Depth`（`0.33`）：浅阴影与最深阴影之间的跨度。
   - `Softness`（`0.03`）：身体阴影边缘柔和度；脸部软硬单独看 `Face Soft`。
   - `Shallow Tint` / `Deep Tint`：浅影和深影染色；`Shade Gain` 控制阴影整体明暗。
   - `AO`：当前版本作为**预留接口**保留插槽以维持既有出图曲线，不直接改变暗部亮度。
2. **调头发丝高光与发箍球面范围**（`Specular` 面板）
   - `Hair Spec`：大于 `0` 时自动启用《绝区零》式发丝高光模型（数值越大越亮）。
   - `Hair Soft`（`0.01 ~ 1.0`，默认 `0.5`）：发丝亮块边缘柔和度。
   - `Head Sphere`（`0 ~ 2.0`，默认 **`0.28`**）：以 **`Head Center`** 为中心、按 `Model Scale` 缩放的球面法线半径（单位：米）。`0.28m` 刚好温柔包住头部和前刘海避免碎法线闪烁，设 `0` 则完全关闭球面法线。
3. **调金属质感与高光细节**（`Specular` / `Surface` 面板）
   - `Metal = 1` 时高光强度可超白（内置安全混合不会因高光过亮出现边缘黑斑），`Metal Diffuse Darken`（默认 `0.96`）会按 `MatCap Alpha` 自动缩放（无 MatCap 贴图时自动柔和衰减压暗力度，防止纯金属发黑），配合 `Chrome`（1.0）与 `Chrome Tint`（1.0）可让金色或冷金属自带环境球反光。
   - `Glossiness` × `Smooth`、`Spec Size`（默认固定 `0.6`，避免 `_HighlightShape` 开关误置熄灭高光）与 `Spec Soft`（`_ShapeSoftness`）支持随材质贴图或 JSON 逐材质 ID 动态驱动；`_SkinMatId` 按 5 段材质 ID 准确映射 `Skin Mask`，非皮肤区域可用 `Albedo Purify` 增强反照率色彩纯度。
4. **调脸部独立光照、边缘光、自发光与眼睛染色**（`Face` / `Rim` / `Emission` 面板）
   - **`Face Light Dir`**：可选独立面部主光向量，未连接时自动回退到 `Light Dir`；`Face Spec Mask` 与 `Face Spec Strength` 控制面部中心柔和微高光；对于没有 Face SDF 贴图的模型，将 **`Face Normal Mix`** 设为 `1.0` 即可启用 UV 无关的 3D 头部椭球平滑法线（混合权重 **`Face Ellipsoid Blend`** 默认 `0.88`）。
   - `Rim Strength` / `Rim Width`：材质自带的屏幕空间深度边缘光，宽度与深度阈值会随 `Model Scale` 等比例缩放。
   - `Nose Line`（`1` 开 `0` 关）：平视门槛 `Nose Front`（`0.92`）、俯视门槛 `Nose Down`（`0.62`），仰俯视角和距离都会正确触发。
   - **`Emission Color` / `Emission Strength`**：接入自发光通道（支持超白 HDR 输出给后期多级 Bloom）；`toon_surface.py` 支持将 `_EyeColorMap`（`Eye_E`）以乘法模式叠加到眼睛底色上。
5. **模型不是 1:1 标准米制怎么办？**
   - 调节 `Surface` 面板的 **`Model Scale`**，所有接触阴影距离、边缘光厚度和 `Head Sphere` 球半径都会按比例自适应。

---

## 五、从 Python 源码重新生成 `.blend`、实现文档与开源许可

本着色器全部节点完全由 `zzz_toon/` 下的纯 Python 脚本生成，不包含任何手工黑盒连线；完整的管线架构图、数学公式与自检流程请参阅 **[docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md)**：

```bash
# 在 Blender 5.3 下重新导出压缩版 ZZZ_Toon_Core.blend（自动执行递归拓扑与无重叠自检）
blender --factory-startup -b --python export.py
```

| 文件 | 用途 |
|---|---|
| `docs/IMPLEMENTATION.md` | 四阶段 13 子模块渲染管线流程图、数学公式与构建校验详解 |
| `docs/ROADMAP.md` | 迁移至官方 Blender 5.3 原生 NPR 节点与丝袜/武器/特效接口的演进路线图 |
| `zzz_toon/toon_core.py` | `ZZZ_Toon_Core` 接口定义、面板分组与参数提示 |
| `zzz_toon/toon_build.py` | `ZZZ_Toon_Core` 四阶段 13 子模块构建与顶层管线组装 |
| `zzz_toon/toon_maps.py` | `ZZZ_Toon_Maps` 贴图通道解包节点组 |
| `zzz_toon/toon_outline.py` | `ZZZ_Toon_Outline` 描边材质与厚度常量 |
| `zzz_toon/toon_surface.py` | 下游插件连接 `Core` / `Maps` / `MatCap` 的公共桥接模块 |
| `zzz_toon/toon_lib.py` | 节点生成、局部入口隐藏与拓扑无重叠自动排版工具 |
| `export.py` | 校验 Blender 5.3 原生 NPR 节点类型、递归拓扑/无重叠自检及压缩原子导出脚本 |

### 双重开源许可说明

- **Python 源代码**（`zzz_toon/*.py` 与 `export.py`）：采用 **MIT License**（见 [LICENSE-MIT.txt](LICENSE-MIT.txt)），可自由嵌入商业或开源插件（包括 GPL-3.0 项目）。
- **导出的 Blender 节点资产**（[ZZZ_Toon_Core.blend](ZZZ_Toon_Core.blend)）：采用 **CC BY 4.0**（见 [LICENSE.txt](LICENSE.txt)），可自由使用、修改与商用，分发 `.blend` 资产时请署名 `ZZZ_Toon by Teyvat0 (CC BY 4.0)`。

### 开发方式

本项目的代码、测试与文档由 [dsh（DeepSeek Harness）](https://github.com/deepseek-ai/deepseek-harness) 及 Antigravity（Gemini）驱动的 AI 编程代理协助完成，参与的模型包括 Opus 5.5、Sonnet 5.5、GPT 6.1 Sol、DeepSeek V4.1 Flash 与 Gemini。作者负责需求、方向与验收。
