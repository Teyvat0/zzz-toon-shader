# ZZZ_Toon 着色器完整实现流程（v0.5.0 · Blender 5.3 原生 NPR）

本文档说明 `ZZZ_Toon`（面向 **官方普通分支 Blender 5.3 原生 NPR** 的《绝区零》风格卡通着色器节点库）的完整数据流、四阶段模块化拆分、关键数学公式，以及通过纯 Python 脚本重建与自检 `.blend` 的工程流程。

> **文档口径**：本文主体（四阶段拆解、13 个子组逐条公式、`_ZZZ_01`~`_ZZZ_13` 命名）描述的是 **v0.4.x（Goo Engine 4.4）** 实现；`v0.5.0` 已迁移到 Blender 5.3 原生 NPR，子组名为 `_ZZZ53_01_Entry` ~ `_ZZZ53_13_OutputAOV`，节点公式与端口以源码 `zzz_toon/toon_build.py` 及 `.blend` 实际结构为准，逐条重写待补。

---

## 一、整体架构与渲染管线流程图

整个着色器体系由 3 个对外公开的顶层节点组构成：

1. **`ZZZ_Toon_Maps`**：负责将游戏打包贴图（`LightTex` / `OtherData` / `OtherData2`）解码为标准物理/风格化标量与向量通道；
2. **`ZZZ_Toon_Core`**：核心渲染管线，内部按数据依赖划分为 **4 大阶段、13 个可独立查看的子节点组**（`_ZZZ_01_Entry` ~ `_ZZZ_13_OutputAOV`）；
3. **`ZZZ_Toon_Outline`**：配套外翻描边壳材质节点组，支持 5 档材质 ID 描边色与暗色表面收敛。

```mermaid
flowchart LR
    subgraph Input["贴图与外部参数"]
        TEX["LightTex / OtherData / OtherData2 / MainTex"]
        MAPS["ZZZ_Toon_Maps\n(法线重建 · MatCap UV · ID/金属/高光/AO)"]
        TEX --> MAPS
    end

    subgraph Core["ZZZ_Toon_Core (四阶段 13 子模块)"]
        direction LR
        subgraph S1["01 · Entry & Surface Prep"]
            N01["_ZZZ_01_Entry\n方向归一化与域判别"]
            N02["_ZZZ53_02_AlbedoPrep\n鼻尖线 · 提纯 · 丝袜透肉"]
            N03["_ZZZ53_03_ContactShadow\n近距离 AO 接触阴影"]
            N04["_ZZZ53_04_NormalBlend\n切线/几何法线混合"]
            N01 --> N02
            N01 --> N03
        end

        subgraph S2["02 · 5.3 Per-Light & Toon Bands"]
            N05["_ZZZ53_05_BodyLighting\nLightEvaluation + ShadowRaycast"]
            N06["_ZZZ53_06_FaceSDF\n对称 SDF + 3D 椭球兜底"]
            N07["_ZZZ53_07_ShadePalette\n距离保色相阴影色板"]
            N08A["_ZZZ53_08_ToonBands\n(Per-Light / Base / Preview / Face)"]
            N08B["_ZZZ53_08_ToonBands\n(Face 实例)"]
            MIX["Mix Body / Face\nLit & S2"]
            N05 --> N08A
            N06 --> N08B
            N07 --> N08A
            N07 --> N08B
            N08A --> MIX
            N08B --> MIX
        end

        subgraph S3["03 · Specular, Fresnel Rim & Reflection"]
            N09["_ZZZ53_09_Specular\nBody Spec + Face Spec 双路"]
            N10["_ZZZ53_10_FresnelRim\n视角菲涅尔剪影 Rim"]
            N11["_ZZZ53_11_MatCapChrome\n3 模式 MatCap + 黄金镀铬"]
            N09 --> N10 --> N11
        end

        subgraph S4["04 · Grade, Emission & LightAccumulation"]
            N12["_ZZZ53_12_GradeEmission\nACES + 饱和度 + 自发光"]
            N13["_ZZZ53_13_OutputAOV\nBase + LightAccumulation + Additive FX + AOV"]
            N12 --> N13
        end

        N01 --> N05
        N01 --> N06
        N01 --> N07
        N02 --> N05
        N03 --> N05
        N03 --> N06
        N04 --> N05
        N04 --> N09
        N04 --> N10
        MIX --> N10
        N06 --> N09
        N10 --> N13
    end

    OUT["Shader / Color / Avatar / AOV Normal / AOV Rim / Hair Front"]
    OL["ZZZ_Toon_Outline\n(5 槽材质色板 + 暗面压暗 + 受光因子)"]

    MAPS --> S1
    N13 --> OUT
    TEX --> OL
```

> **为什么拆为 4 阶段 13 子模块？**
> - 进入 `ZZZ_Toon_Core` 顶层只看到从左到右排列的 4 个彩色 Frame 与 14 块积木（`_ZZZ_08_ToonBands` 被身体与脸部复用），配合每阶段左侧的精简局部 `Group Input`（自动隐藏未连线端口），彻底消除跨屏长线；
> - 双击任意子模块，内部仅包含 8–35 个节点，按数据流自动排布且带中英双语标签，方便定位与修改公式。

---

## 二、贴图通道解包流程（`ZZZ_Toon_Maps`）

`ZZZ_Toon_Maps` 按三段式 Frame 组织：`01 · Texture Channel Split` → `02 · Tangent Normal & MatCap UV` → `03 · Shade Bias & Direct Channels`。

### 2.1 输入贴图通道定义

| 输入贴图 | R 通道 | G 通道 | B 通道 |
|---|---|---|---|
| `Light Tex` | 切线空间法线 X（`[0,1]` 编码） | 切线空间法线 Y（`[0,1]` 编码） | 明暗偏移 `Shade Bias`（`0.5` 为中性） |
| `Other Data` | 材质分段 ID（5 档区间查表） | 金属度 `Metal` | 高光遮罩 `Spec Mask` |
| `Other Data 2` | 环境光遮蔽 `AO`（预留端口） | 光滑度 `Smooth` | `MatCap Mask` / `Emission Mask` |

### 2.2 关键映射公式

1. **切线法线 Z 分量重建**：
   $$x = 2R - 1,\quad y = 2G - 1,\quad z = \sqrt{\operatorname{clamp}(1 - x^2 - y^2, 0, 1)}$$
   再重新压缩回 `[0, 1]` 并输入 `ShaderNodeNormalMap`（强度由 `Bump Scale` 控制），输出世界空间法线 `Normal`。
2. **MatCap 盘面 UV 映射**：
   将世界法线变换到相机空间 `vn`，使用缩略半径 `0.46` 映射避免边缘采样溢出产生黑圈：
   $$\text{MatCap UV} = \text{vn}_{xy} \times 0.46 + (0.5, 0.5)$$
3. **明暗偏移解码**：
   $$\text{Shade Bias} = (B - 0.5) \times 4.0 \in [-2, 2]$$

---

## 三、核心着色四阶段详解（`ZZZ_Toon_Core`）

### 阶段 1 · 输入归一化与表面准备（`01 · Entry & Surface Prep`）

| 子节点组 | 核心逻辑与数学公式 |
|---|---|
| **`_ZZZ_01_Entry`** | 保护 `Safe Scale = max(Model Scale, 1e-4)`；归一化 `Light Dir`、`Head Forward`、`Head Right`；若传入 `Face Light Dir` 长度 `> 0.5` 则使用独立面部主光，否则自动回退至 `Light Dir`；通过 `Domain`（1=脸，2=眼/眉，3=身体/头发）输出 `Is Face`、`Is Eye`、`Not Eye`。 |
| **`_ZZZ_02_AlbedoPrep`** | 1. **鼻尖线门控**：计算头部上方向 $\text{up} = \text{normalize}(\text{HeadRight} \times \text{HeadForward})$，依据视线俯仰角 `d_u` 在 `Nose Down`（0.62）与 `Nose Front`（0.92）间插值阈值，当正视程度超过阈值且贴图 Alpha 小于阈值时（`Nose Alpha < seen`），在脸部区域叠加 `Nose Color`。<br>2. **非皮肤反照率提纯**：对非皮肤（`1 - Skin Mask`）且非眼睛区域应用伽马提纯曲线 $\gamma = 1.4375 + 0.2875 \cdot L$（$L$ 为 Rec.709 亮度），提升材质色彩对比度而保持皮肤通透。 |
| **`_ZZZ_03_ContactShadow`** | 基于 Goo `ScreenspaceInfo`：沿相机空间光照方向偏移约 `0.01 * Model Scale` 米，比较自身深度 `View Z Depth` 与偏移处场景深度 `Scene Depth`，通过 `smoothstep(0.011*s, 0.015*s, gap)` 得到实时屏幕空间接触阴影 `Contact Shadow`。 |
| **`_ZZZ_04_NormalBlend`** | 检测传入 `Normal` 向量长度是否 `> 0.5`：若未连接贴图法线则自动退回几何法线；否则按 `Normal Blend` 混合并归一化输出。 |

### 阶段 2 · 光照、面部 SDF 与三段色带（`02 · Lighting & Toon Bands`）

| 子节点组 | 核心逻辑与数学公式 |
|---|---|
| **`_ZZZ_05_BodyLighting`** | 调用 Goo `ShaderNodeShaderInfo`：$\text{lit} = \text{CastShadows} \times (1 - \text{ContactShadow})$，经 `Receive Shadow` 门控后与 `Half-lambert` 相乘并加上 `Shade Bias`（眼睛域 `Is Eye=1` 时强制提亮为 `2.0`）。同时利用**纯几何法线 `ShaderInfo` 与贴图法线 `ShaderInfo` 的半兰伯特差值**，配合 `Detail Dark` 用伽马 `1 + 1.5·dd` 对微细凹陷处做暗部强化。 |
| **`_ZZZ_06_FaceSDF`** | 1. **UV SDF 路径（`Face Normal Mix = 0`）**：在头部局部坐标系计算水平方位角 $\theta = \operatorname{atan2}(L \cdot \text{Right},\ -L \cdot \text{Fwd}) / \pi$；依据 $\text{sign}(L \cdot \text{Right})$ 自动切换左/右镜像 `Face SDF` 与 `Face Edge`。对高绿通道区域（鼻梁/嘴唇）启用锐化除数 $(4 \cdot \text{soft} + 1)$ 并经 `Nose Shade` 插值；减去角度阈值 $(1 - |\theta|)\cdot\text{FaceShadow}$ 与 `0.5 * ReceiveShadow * ContactShadow`。<br>2. **3D 头部椭球兜底路径（`Face Normal Mix = 1`）**：在头心局部正交基 $(R, F, U)$ 中构造前突偏置的理想头部椭球法线 $N_{\text{ellip}} = \operatorname{norm}(R\, d_x + F\,(0.78 \max(d_y, 0) + 0.03\, S) + U\,(0.35\, d_z))$ 并与网格法线按 `Face Ellipsoid Blend` 混合；将 `Face Light Dir` 垂直分量衰减至 `0.30` 得 $L_{\text{flat}}$ 求半兰伯特并与 `Face Normal Mix` 混合两路结果。最终输出 `T Face`、`Face Soft Out` 与 `Face Region = Is Face * Face Mask`。 |
| **`_ZZZ_07_ShadePalette`** | 根据相机距离 $\text{clamp}((Z / \text{SafeScale}) \cdot 0.437, 0, 1)$ 在“去亮度纯色相（远景保持色彩识别）”与原设阴影色之间插值；分别乘以 `Shade Gain * 0.791`（浅阴影）与 `Shade Gain * 0.61`（深阴影），并用 `Lit Bleed` 生成亮部溢色基底 `Lit Base`。 |
| **`_ZZZ_08_ToonBands`** | **身体与脸部共用同一个子节点组**：以 `Light Edge ± Softness` 计算亮暗交界 `s1`，以 `Light Edge - Shadow Depth ± Softness` 计算浅深阴影交界 `s2`；当 `Is Face=1` 时仅在屏幕接触阴影处触发二段深阴影 $\max(s_2, 1 - \text{occ})$；在亮面边缘叠加 `2 * Softness` 宽度的暖色次表面终结线 `Terminator Glow`。顶层按 `Face Region` 混合 Body 与 Face 结果。 |

### 阶段 3 · 高光、屏幕边缘光与反射（`03 · Specular, Rim & Reflection`）

| 子节点组 | 核心逻辑与数学公式 |
|---|---|
| **`_ZZZ_09_Specular`** | 1. **头部球面发丝法线**：在 `Head Center` 半径 `Head Sphere * Safe Scale` 内平滑混合径向球面法线与真实法线，消除刘海碎面造成的条状高光断裂；<br>2. **双高光模型**：`Hair Spec <= 0.001` 时使用 `Glossy BSDF -> ShaderToRGB -> RGBToBW` 经 `[Spec Size, Spec Soft]` 阶梯阈值化得到躯体/金属硬边高光；`Hair Spec > 0` 时使用半角向量 $\mathbf{N}\cdot\mathbf{H}$ 衰减后叠加 `Spec Mask` 实现手绘发丝逐缕亮起；<br>3. **金属增亮与面部中心高光**：金属区域高光放大 $(1 + 4 \cdot \text{Metal})$ 倍；面部区域叠加基于 `Face Light Dir` 的 $(\mathbf{N}\cdot\mathbf{H})^{10} \cdot \text{FaceSpecMask}$ 柔和高光。 |
| **`_ZZZ_10_ScreenRim`** | 沿相机空间轮廓法线 `vn_xy` 外扩 `Rim Width * 0.009 * Safe Scale`，用 `ScreenspaceInfo` 对比场景深度差 `smoothstep(0.12*s, 0.30*s, diff)` 生成屏幕深度边缘光 `r`，仅落在浅亮部非眼区（`S2 * Not Eye`）并用 `Base Color * Rim Color` 着色。漫反射按 `1 - Metal * Metal Diffuse Darken` 压暗后与高光相加得到 `pre`，采用 **HDR 安全 Screen 混合**：$\text{pre} + \operatorname{clamp}(\text{rimc}, 0, 1) \cdot \max(1 - \text{pre}, 0)$，防止金属 HDR 高光（`>1`）被常规 Screen 公式反黑。 |
| **`_ZZZ_11_MatCapChrome`** | 1. **MatCap 三模式**：支持 `0 = Lerp`、`1 = Add`、`2 = Overlay`，并设置 `0.6 * tot` 最低亮度保底防止暗边死黑；<br>2. **金属镀铬与黄金色相门控**：当 `Metal > 0.6` 且 `Chrome > 0` 时启用强烈 MatCap 镜面反射；通过反照率饱和度 $(\max - \min)/\max$ 平滑门控，高饱和有色金属（如黄金）自动加深（`Hue=0.49, Sat=1.45, Val=0.87`），低饱和银白金属保留纯净高光反射，设 `0.8 * tot` 防过暗保底。 |

### 阶段 4 · 调色、自发光与输出 AOV（`04 · Grade, Emission & Output`）

| 子节点组 | 核心逻辑与数学公式 |
|---|---|
| **`_ZZZ_12_GradeEmission`** | 钳制负值并乘 `Exposure` 后计算 ACES RRT+ODT 曲线 $\frac{x(2.51x + 0.03)}{x(2.43x + 0.59) + 0.14}$，按 `Tone Curve` 混合再经过全局 `Saturation` 与皮肤微增艳（`+0.09 * Skin Mask`）；眼睛区域单独绕过色调压暗，使用未调色的颜色配合 `Eye Saturation` 保留清澈瞳色；最后叠加 `Emission Color * Emission Strength`（支持 HDR > 1 配合合成器 Bloom）。 |
| **`_ZZZ_13_OutputAOV`** | 支持正常 `Emission / Transparent` Alpha 混合与 `Multiply Mode` 正片叠底眼影透射；同时输出 4 路渲染与合成器辅助通道：<br>- `Avatar`：角色前景掩码 `1.0`；<br>- `AOV Normal`：相机空间几何法线；<br>- `AOV Rim`：仅在受光面（$\max(\mathbf{N}\cdot\mathbf{L}, 0)^2$）输出的屏幕边缘光基底；<br>- `Hair Front`：$\operatorname{smoothstep}(-0.02, 0.06, \frac{(\mathbf{P} - \text{HeadCenter})\cdot\text{HeadFwd}}{\text{SafeScale}})$，无需代理网格即可实时区分前刘海（1）与后脑勺/马尾（0）用于双层眼透合成。 |

---

## 四、描边壳着色流程（`ZZZ_Toon_Outline`）

`ZZZ_Toon_Outline` 内部划分为 `01 · Material ID Palette (5 Slots)` → `02 · Dark Surface Luma Clamp` → `03 · Lit-Side Dynamic Factor`：

1. **5 槽材质 ID 查表**：当 `Domain == 3`（身体/衣服/头发）时，按 `floor(clamp(OtherData.R * 5, 0, 4))` 匹配 5 组 `OutlineColor[1..5]`；脸部与眼睛域直接使用主 `OutlineColor`。
2. **暗色表面亮度收敛**：计算表层 `Base Color` 亮度与色板亮度的比值上限 `DARK_K = 0.35`，保证深色衣物/发丝的描边不会显得过亮突兀。
3. **受光动态因子**：读取模型顶点属性 `LightDirectionWS`，若存在有效主光方向，则按半兰伯特将迎光侧描边亮度自然提亮在 `[0.78, 1.0]` 区间（无属性时退化为 `1.0`）。

---

## 五、代码生成、自动排版与自检流程

本仓库完全不使用手工黑盒连线，所有节点网络均由纯 Python 脚本生成并自动排版：

### 5.1 源码模块职责

| 文件 | 职责 |
|---|---|
| `zzz_toon/toon_lib.py` | 节点构造封装 `G`、零偏移彩色 `NodeFrame`、局部 `sub_input`（自动隐藏未连线端口）、以及基于 Kahn 拓扑排序与分 Stage 无重叠网格的 `layout_group()` 自动排版器 |
| `zzz_toon/toon_core.py` | 定义 `ZZZ_Toon_Core` 对外 75 输入 / 6 输出接口契约与 9 个面板分组（含 `Stocking` / `Additive Mode`） |
| `zzz_toon/toon_build.py` | 构建 13 个内部子模块（`_ZZZ53_01_Entry` ~ `_ZZZ53_13_OutputAOV`）并组装四阶段顶层管道 |
| `zzz_toon/toon_maps.py` | 构建 `ZZZ_Toon_Maps`（三阶段 Frame 排版） |
| `zzz_toon/toon_outline.py` | 构建 `ZZZ_Toon_Outline`（三阶段 Frame 排版） |
| `zzz_toon/toon_surface.py` | 下游插件连接 `Core` / `Maps` / `MatCap` / `Emission` 的桥接层 |
| `export.py` | 校验 Blender 5.3 原生 NPR 节点类型、执行递归拓扑自检与无重叠排版检查，原子压缩导出 `ZZZ_Toon_Core.blend` |

### 5.2 重建与校验命令

在 **Blender 5.3**（官方普通分支）命令行中执行：

```bash
blender --factory-startup -b --python export.py
```

`export.py` 会自动完成以下全部检查，任意一项失败立即报错中断：
1. **5.3 原生节点检查**：`toon_build.ensure_npr53_nodes()` 校验 `NPR53_REQUIRED_NODES`（含 `ShaderNodeLightAccumulation` 等）齐备，缺类型直接报错；
2. **递归拓扑自检（`_verify_group`）**：覆盖 3 个顶层组与全部 13 个子组（共 16 个节点树），保证零 `NodeUndefined`、零未连接输出端口、零不可达死节点；
3. **递归无重叠检查（`_verify_no_overlap`）**：基于确定性节点宽高估算，验证每个节点树内任意两个节点包围盒均不相交，且各阶段 `NodeFrame` 彼此隔离不互踩；
4. **压缩原子导出**：以 `compress=True` 写出临时文件并原子替换 `ZZZ_Toon_Core.blend`。
