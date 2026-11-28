---
title: "WM 21: WorldPack——4 帧的预算，22 帧的记忆：压缩率由 3D 空间相关性决定"
date: 2026-11-29
math: true
tags:
  - Notes
  - World Models
  - Memory
  - Long-Context Video Generation
categories:
  - World Models
description: "WorldPack（UTokyo + Google DeepMind，TMLR 2026.09，arXiv:2512.02473）精读：把「选哪些帧」（检索）与「每帧占多少预算」（压缩）合成一个问题——trajectory packing 用层级压缩（Eq. 4/5，λ=2，2 帧@1×+4@4×+16@16×）把 22 帧塞进 4 帧上下文预算（5.5 倍帧数，推理时间 +16%、显存 +12%），geometric selection 用 FoV 重叠（Eq. 6，1 万次 Monte Carlo）加时间惩罚（Eq. 7，w_o=1.0、w_t=0.2）决定谁拿高分辨率。Table 3 四路消融：Baseline FVD 1847 → Nearest Frame Packing 1683 → Memory Retrieval 1694 → WorldPack 1510（ABA-5）；Table 13 全 144 条轨迹 FVD：872/846/676/608；Table 12：压得太狠会崩（+Temporal Packing 296 帧 DreamSim 0.32 反超 Baseline 0.31）。附 toy：等 4 帧单位预算下 worldpack-22 总体 MAE 0.107、长程段 0.289，优于 retrieval-4（0.123/0.365）与 temporal-pack-22（0.224/1.000）；压缩深度扫描 L2（22 帧）是甜点，L4（256 帧）回升到 0.310"
---

# WM 21：WorldPack——4 帧的预算，22 帧的记忆

> 📖 **WorldPack: Dynamic Frame Compression for Long-context Video World Modeling**（Yuta Oshima, Yusuke Iwasawa, Masahiro Suzuki, Yutaka Matsuo（东大松尾研），Hiroki Furuta（Google DeepMind，advisory role），TMLR 2026 年 9 月刊，arXiv:2512.02473v3）。
> 系列第二辑第四篇（WM 18–22 视频世界模型记忆组）：[WM 20（Context as Memory）](../wm_20_context_memory/) 的直接后继——那篇问「检索哪些帧」，本篇改问「每帧值得花多少预算」；两篇合起来是「压缩-覆盖」权衡线的两端。
> 阅读前提：[WM 01](../wm_01_why_memory/) 的设计位置表（本篇横跨位置 ①②：显式几何评分 + 帧级压缩）；[WM 04（RELIC）](../wm_04_relic/) 压缩 KV 篇（同一权衡的隐空间付法）；[WM 20](../wm_20_context_memory/) 检索篇（本篇把它的检索复刻成消融基线）；[VG 01（扩散模型基础）](../../video_generation/vg_01_diffusion_basics/)。
>
> 📂 **阅读方式**：正文只留主线；算术核对、消融标本与超参细节收进折叠块（点击展开）。

---

## 1. 这一篇解决什么问题

视频世界模型的内存账单：自回归 rollout 要条件于历史帧，但上下文长度是硬约束。论文开篇点名两条现有路线各自的死结：

| 路线 | 代表 | 机制 | 死结 |
|------|------|------|------|
| 动态压缩 | FramePack | 过去帧按「时间近邻 / 帧相似度 / 混合」以不同压缩率塞进定长上下文 | 压缩率不由 3D 空间相关性决定——重访时最该高清的帧可能因为「太老」被压没了 |
| 空间检索 | WorldMem、[Context as Memory（WM 20）](../wm_20_context_memory/) | 按 FoV 重叠挑最相关的几帧 | 固定窗口：选进来几帧，其余帧**整个丢弃**——空间相关的远处帧要以丢弃其他可能有用的观测为代价 |

论文的一句话诊断值得原样记住：检索方法 choose which frames to include, but cannot increase the total number of frames accessible to the model——**「选谁进来」和「总共能看到多少」被绑死了**。Trade-off between spatial relevance and historical coverage remains unresolved。

WorldPack 的答案是**空间感知的压缩记忆（spatially-aware compressed memory）**：把选择与压缩合成一个机制——

1. **Trajectory packing（轨迹打包，TP）**：层级帧压缩，让固定预算装下多得多的历史帧（4 帧预算 → 22 帧可见）；
2. **Geometric selection（几何选择，GS）**：用相机位姿算 FoV 重叠，**空间上相关的帧拿低压缩率（高分辨率），不相关的拿高压缩率——但没有帧被整个扔掉**。

一句话总结：**WorldPack = FramePack 的压缩架构 + Context as Memory 的几何评分，压缩率不再由时间远近决定，而由「这帧与当前视点的 3D 共可见程度」决定；4 帧的预算、22 帧的视野、+16% 的推理时间**。

---

## 2. 背景最小集

三块前置。

**[WM 01 §3](../wm_01_why_memory/) 的设计位置。** 位置 ①（像素侧检索）与位置 ②（隐空间 KV）共享同一个核心约束：上下文预算有限时，「谁进来」是零和的。本篇第一次把「谁进来」改写成「谁以什么分辨率进来」——预算还是那么多 token，但历史不再被二值地保留/丢弃。

**压缩换覆盖的权衡线。** [WM 04（RELIC）](../wm_04_relic/) 在 KV cache 里存高度压缩的 latent token，压缩率由位置编码的 schedule 锁死；FramePack 在像素/latent 侧按时间近邻分层压缩。两者都承认「全历史不压缩放不下」，分歧只在压缩率怎么定。本篇是这条线上第一次**把压缩率交给 3D 几何**的尝试。

**动作条件世界模型。** 底座 NWM（Navigation World Model，Bar et al. 2024）：CDiT 骨干 + 导航动作条件，预测下一帧。它与 Oasis / MineWorld / DIAMOND 一样是「条件于过去帧 + 动作」家族——区别在 NWM 本来就带相机位姿条件，这为 FoV 评分提供了现成的位姿来源（与 [WM 20](../wm_20_context_memory/) 的「位姿标注是相机控制的副产品」同一便利）。

---

## 3. 方法总览

整个推理循环用文字过一遍（论文 Fig. 1 / Algorithm 1）：

**每一帧生成前**：① **打分**——拿当前相机位姿与窗口内全部历史帧的位姿算 FoV 重叠 $o_i$，加上时间惩罚得到分数 $s_i$；② **分配**——按 $s_i$ 降序排序，前 $S{=}2$ 帧进不压缩槽（1× 分辨率），接下来 4 帧拿 4× 压缩、再 16 帧拿 16× 压缩，共 22 帧；窗口内排不进前 22 的帧这次不进上下文（但仍在历史里，下轮可能翻身）；③ **打包**——22 帧按各自的压缩率过对应的输入投影层，拼成总长恰为 $4L_f$ 的 packed context；④ **生成**——CDiT 用 cross-attention 读 packed context 与动作 $a_t$，去噪出下一帧。帧推进，分数重算，压缩率逐帧动态变化。

与两条前驱路线的机制级差异一览：

| | FramePack | Context as Memory | **WorldPack** |
|---|---|---|---|
| 上下文帧数 | 22（按时间近邻压进 4 帧预算） | 20（固定） | 22（预算仍是 4 帧） |
| 谁拿高分辨率 | 时间上最近的 | 被检索选中的 | **FoV 重叠最大的** |
| 没选上的帧 | 高压缩保留 | **整个丢弃** | 高压缩保留 |

即：WorldPack 对 FramePack 换掉「时间定压缩率」，对 CaM 换掉「选不上就丢弃」——两个改动共用同一个几何分数 $s_i$。

---

## 4. 核心原理

<!-- WMFIGS:BEGIN mechanism -->
![WM_21_worldpack · 原论文Fig. 3 · 关键技术机制](images/wmfig_mechanism_03.png)

*图｜**关键技术机制（原论文 Fig. 3）。** 读图重点：对比近期高分辨率与远期低分辨率的分配，理解压缩率与覆盖时长权衡。 原论文图注摘录：「Figure 3: Qualitative comparison of rollouts. We compare Ground Truth, Nearest Frame Packing, Memory Retrieval, and WorldPack. WorldPack preserves the environment’s spatial structure more consistently than the other…」。来源：[原论文](https://arxiv.org/abs/2512.02473)。*
<!-- WMFIGS:END mechanism -->

### 4.1 从全序列到动作条件自回归（Eq. 1–3）

先立三层数学底座。全序列视频扩散把整段 latent $z_{0:T}$ 一起去噪：

$$
p_\theta\!\left(z^{k-1}_{0:T} \,\Big|\, z^{k}_{0:T}\right) = \mathcal{N}\!\left(z^{k-1}_{0:T};\, \mu_\theta(z^{k}_{0:T}, k),\, \sigma^2_k I\right)
\tag{Eq. 1}
$$

全局引导好，但序列长度被训练长度锁死。自回归化：只条件最近 $m$ 个 latent 帧、预测下一个：

$$
p_\theta\left(z_{t+1} \mid z_{t-m+1:t}\right)
\tag{Eq. 2}
$$

再加动作 $a_t$，得到随机转移模型（世界模型本体）：

$$
z_{t+1} \sim F_\theta\left(z_{t+1} \mid z_{t-m:t},\, a_t\right)
\tag{Eq. 3}
$$

$F_\theta$ 用 CDiT 实现。关键架构事实：标准 DiT 的全注意力是 $O(m^2 n^2 d)$（$m$ 帧、每帧 $n$ 个 token），**对上下文长度平方增长**；CDiT 把去噪目标帧的 self-attention 与对历史帧的 **cross-attention** 分开，后者复杂度 $O(m n^2 d)$——**对上下文长度线性**。这是整个方案的成本地基：帧数从 4 到 22，推理时间只涨 16%（Table 5），靠的就是这根线性。RoPE 时间位置编码保证「记忆帧出现在任意时间距离」时嵌入一致——与 [WM 20](../wm_20_context_memory/) §4.2 的「给上下文帧发新位置」是同一问题的两种 RoPE 用法。

### 4.2 Trajectory packing：预算的算术（Eq. 4–5）

patchify 之后，第 $i$ 帧的**有效上下文长度**：

$$
\ell_i = \frac{L_f}{\lambda^{d_i}}
\tag{Eq. 4}
$$

$L_f$ 是不压缩帧的基础长度，$\lambda > 1$ 控制压缩强度，$d_i$ 是**优先级指数**——$d_i$ 越小优先级越高、token 越多、保真度越高。总打包长度：

$$
L_{\text{pack}} = \sum_{i=0}^{S-1} L_f + \sum_{i=S}^{N-1} \ell_i
\tag{Eq. 5}
$$

前 $S$ 帧不压缩（各占满 $L_f$），其余按各自 $\ell_i$ 累加。

<details>
<summary><b>展开：22 帧 = 4 帧预算的完整算术</b></summary>

实际配置：$\lambda = 2$，压缩率取 $2^0, 2^2, 2^4$（即 $d_i \in \{0, 2, 4\}$），槽位分配 $S = 2$ 帧@1×、4 帧@4×、16 帧@16×。代入 Eq. 5：

$$
L_{\text{pack}} = 2L_f + \frac{4}{4}L_f + \frac{16}{16}L_f = 2L_f + L_f + L_f = 4L_f
$$

即 22 帧的总 token 数恰等于 4 个不压缩帧（Baseline 的上下文预算），可见帧数 **5.5×**（22/4）。

$L_f$ 的推导（NWM 输入配置）：图像 224×224 → Stable Diffusion VAE → 28×28 latent 网格 → CDiT-B/2 的 2×2 patchify → $L_f = (28/2)^2 = 196$ 个视觉 token/帧。于是 4 帧预算 = 784 token，其中 22 帧分享：2 帧各 196、4 帧各 49、16 帧各 12.25——注意 $196/16 = 12.25$ 不是整数，论文未说明 16× 档如何取整（4× 档 $196/4=49$ 是整数）；如实记录：这是实现细节里论文含糊的一处。

每个压缩率配一个**独立的输入投影层**，用预训练 patchify 层（kernel 4×4）插值初始化——压缩不是简单下采样像素，而是让模型在训练里学会读低分辨率 token。

</details>

### 4.3 Geometric selection：压缩率该给谁（Eq. 6–7）

现在只剩 $d_i$ 怎么定。每个相机位姿 $p$ 诱导一个截断视锥 $V(p) \subset \mathbb{R}^3$（由 FOV 角与近/远深度范围决定）。历史帧 $i$ 的**FoV 重叠**：

$$
o_i = \frac{\mathrm{Vol}\left(V(p_i) \cap V(p_t)\right)}{\mathrm{Vol}\left(V(p_t)\right)} \in [0, 1]
\tag{Eq. 6}
$$

直觉：分子是「这帧与当前视点共同看见的 3D 空间」占「当前视点要看的空间」的比例——正是重建当前帧最需要的信息覆盖率。实现用 Monte Carlo：在 $V(p_t)$ 里撒 1 万个点，数有多少也落在 $V(p_i)$ 里。

FoV 重叠打平时需要 tie-breaker——时间上更近的帧位姿漂移更少、生成伪影累积更少，于是加一个轻度时间惩罚：

$$
s_i = w_o\, o_i - w_t\, \Delta t_i, \qquad \Delta t_i = \frac{t - i}{t}, \qquad w_o > w_t > 0
\tag{Eq. 7}
$$

实验取 $w_o = 1.0$、$w_t = 0.2$（沿用 WorldMem 设置）。因为 $\Delta t_i \in [0, 1]$，时间项最多扣 0.2——**一帧 FoV 重叠只要比别人高 0.2 以上，多老都会赢**；它的作用主要是在 FoV 分数接近时偏向新帧。这是与 FramePack 的本质区别：spatially critical frames are preserved at high resolution regardless of $\Delta t_i$。

注意 Eq. 6 与 [WM 20](../wm_20_context_memory/) 四射线求交的关系：同一个量（FoV 重叠）的两种估计——CaM 在 2D 平面用解析求交（O(1) 但只适用平面运动），WorldPack 在 3D 视锥上用 Monte Carlo 采样（通用但要 1 万次采样、每对候选约几毫秒，Table 6 给了实测：50 候选 0.05 s、1,600 候选 0.26 s，近似线性）。

<details>
<summary><b>展开：排序即分配——为什么不需要求解优化问题</b></summary>

Eq. 5 的预算约束 + Eq. 7 的分数，形式上像「带约束的预算分配」优化问题（给每帧选一个压缩档、总长 ≤ $4L_f$、最大化总收益）。但实现只是**按 $s_i$ 降序排序、依次填槽**（Algorithm 1 第 6–8 行）：前 2 名进 1×，3–6 名进 4×，7–22 名进 16×，其余出局。

排序填充是贪心，不是最优——它隐含假设「分数高的帧在 1× 档的边际收益一定高于分数低的帧」，这在压缩损失非线性时未必成立（两帧 4× 可能优于一帧 1× + 一帧出局）。论文没有讨论这个 gap；toy 实验（§6.1）的 L1–L4 扫描侧面回答了「档位结构本身」的敏感性，但「最优分配 vs 贪心分配」没被消融。如实记录。

另一个未展开的点：Eq. 7 的 $\Delta t_i = (t-i)/t$ 用**从 episode 开头起算的归一化时间**，分母是 $t$ 而不是固定的窗口长度——同一个 $\Delta t$ 在长 rollout 里对应的绝对间隔更大（t=600 时的 $\Delta t{=}0.1$ 是 60 帧前，t=60 时是 6 帧前）。这是论文公式与直觉之间一个微妙的不一致，值得注意但影响温和（惩罚上限仍是 0.2）。

</details>

---

## 5. 训练与推理细节

| 项 | 值 |
|---|---|
| 骨干 | CDiT-B/2（NWM 配置），224×224，Stable Diffusion VAE（sd-vae-ft-ema） |
| 扩散 | 1,000 步、线性噪声表、AdamW lr 8e-5、batch 8、bf16、EMA 0.9999 |
| 训练量（LoopNav） | Baseline 从零训 1,000,000 步；三个变体各从 Baseline 微调 +200,000 步 |
| 硬件 | 4×H100 |
| 打包配置 | 2@1× + 4@4× + 16@16× = 22 帧，预算 4L_f；三档独立输入投影 |
| FoV 评分 | 1 万 Monte Carlo 样点；$w_o = 1.0$，$w_t = 0.2$ |

**数据**：LoopNav（Minecraft 环游导航基准），官方 train/test 切分，训练用 **17,280 条轨迹**；评测 **144 条**（任务类型 ABA/ABCA × 导航范围 {5, 15, 30, 50} × 各 18 条），rollout 最长 **630 帧**——比 MineWorld（1,000 条 × 16 帧）和 WorldMem（300 条 × 100 帧）少而长（Table 7）。真实域用 RECON（机器人导航数据，训练 9,468 条轨迹；评测取前 80 帧为上下文自回归续生成，**64 条里只有 15 条超过 80 帧**——评测集很小，论文未强调这一点）。

<details>
<summary><b>展开：LoopNav 的两个任务为什么是「检索」与「推理」的分岔口</b></summary>

- **ABA（空间记忆检索）**：agent 走 A→B，返程 B→A 要重建早先看过的区域。GT 已在上下文里出现过——考的是「能不能复现已见信息」，检索任务的理想形态；
- **ABCA（空间推理）**：A→B→C 探索，C→A 返程重建。返程跨过多个不同视角、不同时间观测的区域，且论文特别指出：重要性在 rollout **后段**才最大化（返程末段离 A 最远）——考的是「能不能跨记忆拼接推理」。

导航范围 5/15/30/50 控制难度：范围越大，A 到 B 的距离越长，「看过 A」的帧在返程时越老、越可能已被挤出或压碎。这正是压缩率由几何而非时间决定时应该占优的区间——Table 1/2 的结果（§6）验证了这个预测，ABCA-50 上差距最大。

</details>

---

## 6. 实验与消融

<!-- WMFIGS:BEGIN result -->
![WM_21_worldpack · 原论文Fig. 4 · 实验现象与对比](images/wmfig_result_04.png)

*图｜**实验现象与对比（原论文 Fig. 4）。** 读图重点：寻找过度压缩导致质量回退的拐点，避免只看最大历史帧数。 原论文图注摘录：「Figure 4: Prediction performance on the terminal frames of trajectories with different navigation ranges. Top: 301 frames rollout in ABA-50. Bottom: 301 frames rollout in ABCA-50. WorldPack not only accesses task-rel…」。来源：[原论文](https://arxiv.org/abs/2512.02473)。*
<!-- WMFIGS:END result -->

**主对比（Table 1，LoopNav，LPIPS ↓，ABA / ABCA）**——四个导航范围的 WorldPack vs 上下文 32 帧的基线们：

| 范围 | Oasis | DIAMOND | NWM | **WorldPack（22 帧）** |
|------|-------|---------|-----|----------------------|
| 5 | 0.76 / 0.82 | 0.75 / 0.79 | 0.64 / 0.67 | **0.50 / 0.48** |
| 15 | 0.82 / 0.81 | 0.78 / 0.79 | 0.67 / 0.65 | **0.55 / 0.51** |
| 30 | 0.86 / 0.85 | 0.81 / 0.81 | 0.69 / 0.71 | **0.62 / 0.57** |
| 50 | 0.86 / 0.83 | 0.83 / 0.81 | 0.72 / 0.65 | **0.57 / 0.57** |

（Oasis/Mineworld/DIAMOND/NWM 的数字引自 LoopNav 原文。）三个读数：**（i）上下文 22 帧 < 32 帧**的 WorldPack 在 LPIPS 上一致领先，且 ABCA（推理任务）上优势普遍更大——0.48 vs 次优 0.67（范围 5）；**（ii）SSIM 优势不决定性**（如范围 30 的 ABA 上 WorldPack 0.33 与 Oasis 0.33 持平）——论文自己解释：失真类指标偏爱模糊化的平均预测，与 Lian et al. 的观察一致；**（iii）Table 2 的 PSNR/DreamSim/FVD 全面占优**，且范围越大差距越大（ABA PSNR：范围 50 上 NWM 8.7 vs WorldPack 11.9）——导航范围越大，几何分配压缩率的价值越显。

**四路消融（Table 3，ABA-5，预算统一 4 帧）**——本篇最有信息量的一张表：

| 方法 | TP | GS | DreamSim ↓ | LPIPS ↓ | PSNR ↑ | FVD ↓ |
|------|----|----|-----------|---------|--------|-------|
| Baseline（最近 4 帧不压缩） | – | – | 0.31 | 0.53 | 12.2 | 1847 |
| Nearest Frame Packing（仅 TP） | ✓ | – | 0.28 | 0.51 | 13.0 | 1683 |
| Memory Retrieval（仅 GS，= WorldMem/CaM 的检索） | – | ✓ | 0.30 | 0.51 | 12.8 | 1694 |
| **WorldPack（TP + GS）** | ✓ | ✓ | **0.27** | **0.50** | **13.3** | **1510** |

两个 isolate 读数：NFP → WorldPack 的差 = **GS 的贡献**（FVD 1683 → 1510）；MR → WorldPack 的差 = **TP 的贡献**（1694 → 1510）。ABA-5（最小范围）上 TP 的边际贡献略大——小环游里时间近邻本来就大体够用，多塞帧的收益先兑现；而 **Table 13（FVD 联合 144 条轨迹）把顺序反过来**：Baseline 872 / NFP 846 / **MR 676** / WorldPack **608**——大范围上 GS 的贡献反超（676 vs 846），几何评分才是长程的主力。两个组件互补，缺一掉一截。

**Fig. 4 的逐帧曲线**还给了机制级证据：Nearest Frame Packing 在 rollout **前段**偶尔领先（上下文大、近期观测拿得久），但随着生成推进、旧观测被挤出窗口，指标**单调恶化**；Memory Retrieval 靠 3D 评分止住一部分发散，但被固定上下文长度卡死；WorldPack 两头都要——曲线后段（ABCA-50 尤其）最平。

**真实域（Table 4，RECON）**：Baseline（4 帧）DreamSim 0.25 / FVD 822 → WorldPack（22 帧）**0.17 / 694**，LPIPS 0.48→0.44、PSNR 12.9→13.7——开放域机器人导航数据上同样成立（注意：只有 15 条评测轨迹，样本很小）。

**成本（Table 5/6）**：单步推理 0.255 s → 0.296 s（**+16%**），显存 22.7 GB → 25.4 GB（**+12%**）——换来 5.5× 的可见帧数，CDiT 线性复杂度的兑现。FoV 选择本身：50 候选 0.05 s、1,600 候选 0.26 s，近似线性——历史很长时检索费会涨，但几百候选内可忽略。

**附录 E 的两个补充消融**：去掉 Plücker 相机位姿嵌入，FVD 2067 vs Memory Retrieval 的 1694（Table 11）——显式空间信息本身就有大贡献；**Table 12 的压缩深度扫描**是最反直觉的一组：+时间压缩（16 帧）改善（DreamSim 0.29 vs Baseline 0.31）、+Nearest Frame Packing（88 帧）0.30、但 **+Temporal Packing（296 帧）恶化到 0.32、FVD 1899 甚至差于 Baseline 的 1847**——too much compression collapses world modeling，表示密度与上下文长度之间存在临界权衡。

### 6.1 toy 实验：等预算下「选谁」与「压谁」的分离

把整个机制缩成最小模型（`scripts/world_memory_experiments/wm21_toy.py`）：56×56 网格世界、52.67° FOV 楔形视野、以 A 为锚点的环游导航（A→近/远锚点→A，制造不同重访间隔 Δ）——LoopNav 的 ABA 结构。协可见度 $o_i$ 用可见格集合的交**精确**计算（论文 Eq. 6 用 1 万次 Monte Carlo 估计，toy 直接离散化）；分数 $s_i = 1.0\,o_i - 0.2\,\Delta t_i$ 原样照搬 Eq. 7。误差模型：格被某选中帧覆盖 → 取「覆盖它的选中帧中保真度最高者」的压缩损失 $\sigma(r)$（1×=0.05、4×=0.15、16×=0.35，模拟 cross-attention 倾向于最匹配的 token），未覆盖 → 幻觉 1.0；预算恒为 4 个未压缩帧单位。

| 策略（预算 4 单位） | 总体 MAE ↓ | 长程段（Δ≥80）MAE ↓ |
|--------------------|-----------|--------------------|
| baseline-4（最近 4 帧不压缩） | 0.245 | 1.000 |
| temporal-pack-22（仅 TP：2@1×+4@4×+16@16× 按时间近邻） | 0.224 | 1.000 |
| retrieval-4（仅 GS：FoV 分数 top-4 不压缩 = CaM 检索） | 0.123 | 0.365 |
| **worldpack-22（TP+GS：22 帧按几何分数分级）** | **0.107** | **0.289** |
| floor-all-raw（窗口内全帧不压缩，超预算地板） | 0.094 | 0.227 |

与 Table 3 的四路消融逐一对上：

1. **两轴分离干净**：仅 TP（temporal-pack-22）在长程段崩到 1.000——时间近邻的 22 帧覆盖不了环游返程（对应 Fig. 4 里 NFP 后段单调恶化）；仅 GS（retrieval-4）好很多但被 4 帧容量卡住（0.123/0.365）；合体（worldpack-22）同时拿到「选得对」与「装得多」，逼近全帧不压缩的地板（0.094/0.227）。toy 里 GS 的边际贡献大于 TP——对应 Table 13 大范围 regime，而非 Table 3 的 ABA-5 小范围 regime。
2. **压缩档位不是越深越好**（Part 2，全按几何分数分级、预算恒 4 单位）：L1（4 帧）0.123 / L2（22 帧）**0.107** / L3（85 帧）0.112 / L4（256 帧）0.113（总体 MAE；长程段 L2 0.289 最优、L3/L4 回升到 0.302/0.310）——**甜点在 L2，L3/L4 的「帧数收益」被「压缩损失」吃掉**，正是 Table 12「296 帧 DreamSim 反超 Baseline」的机制版：预算恒定时帧数越多、单帧分辨率越低，$\sigma(r)$ 的增长终将压过覆盖率的收益。
3. **worldpack-22 打不过 floor-all-raw**（0.107 vs 0.094）——压缩有真实的信息代价，「全部保留但分级」不是「全部保留不压缩」的等价物；论文的立场是这笔代价换 4× 的算力节省是划算的，toy 把代价本身定量出来了。

> 写入端理想化的说明：toy 假设每格误差只取决于覆盖它的最高保真度帧的 $\sigma(r)$（无遮挡、无 token 级匹配噪声），只隔离「哪些帧进上下文、各占多少预算」这一个变量。脚本教训三条，都值得记：**（i）** 几何排序 `np.argsort(-s)` 返回的是窗口内**相对**索引，直接当全局帧索引用——t < 窗口长度时两者恰好相等（数值全对），t 越过窗口后 retrieval-4 的覆盖率悄悄掉到 0.2–0.3；「坐标系混用」在边界条件下静默，和 [WM 02](../wm_02_vmem/) toy 的教训同型（看到反常先查坐标系再查逻辑）。**（ii）** 分母计数器放在了 ladder 循环**内**，每个查询被计 4 次，Part 2 的 MAE 被静默除以 4——多方法共享分母的统计代码，先手工验一行再信输出（[WM 01](../wm_01_why_memory/) toy 栽过同一个坑）。**（iii）** 首版转向速率太慢（±0.10 rad/步），世界根本不产生 Δ∈(5,25] 的快速「转走-转回」区间，temporal-pack-22 与 baseline-4 数值完全简并——**策略对比成立的前提是世界的动力学真的生成区分性 regime**，调参（±0.35 rad/步）后才看到 LoopNav ABA-5 那种小环游区间。

---

## 7. 与其他论文的联系

| 对照 | WorldPack | 对方 | 分歧点 |
|------|-----------|------|--------|
| [WM 20 Context as Memory](../wm_20_context_memory/) | FoV 分数管压缩率，22 帧全保留 | FoV 过滤管选择，20 帧之外丢弃 | 论文亲手复刻 CaM 检索为 Memory Retrieval 消融（Table 3/13）：检索与压缩互补——CaM 的「窗口外不存在」被「低分辨率在场」替代；CaM 用 2D 射线求交 O(1)，本篇用 3D Monte Carlo 通用但要采样 |
| [WM 04 RELIC](../wm_04_relic/) | 帧级、显式几何评分、压缩率逐帧动态 | KV 级、隐式注意力检索、压缩率由位置编码 schedule 锁定 | 「压缩-覆盖」权衡的两种付法：WorldPack 压帧（可解释、可与检索共享分数），RELIC 压 token（全历史都在 KV 里但表示更失真）；[WM 01](../wm_01_why_memory/) 位置 ①→② 的连续谱上各占一段 |
| FramePack | 压缩率 = 3D 空间相关性 | 压缩率 = 时间近邻/帧相似度 | 论文的出发点：时间近邻不是 3D 相关性的 proxy——重访时最需要高清的帧恰恰是时间上最远的；Table 3 NFP vs WorldPack 隔离了这个差 |
| [WM 02 VMem](../wm_02_vmem/) | FoV 重叠（3D 视锥 Monte Carlo） | surfel 索引 + splat 渲染投票 | 同为几何检索键，VMem 带遮挡推理但索引结构重；本篇的键更粗（无遮挡），但把键从「选帧」升级成「定压缩率」——粗键的新用法 |
| [WM 19](../wm_19_spatial_memory/) / WorldMem | Eq. 7 的 $w_o=1.0, w_t=0.2$ 沿用 WorldMem | WorldMem 固定窗口 cross-attention 注入 | 权重同源、机制不同：WorldMem 的分数只决定谁进窗口，本篇的分数决定整个压缩率梯度 |
| [Forcing 19（Sparse Forcing）](../../forcing_19/) | 帧级压缩换上下文（像素侧） | KV 压缩换上下文（隐空间侧） | 同一预算账单的另一侧付款：sparse attention 压的是每帧 token 的注意力开销，本篇压的是帧本身——两条线互补而非竞争 |
| [Forcing 11（Deep Forcing）](../../forcing_11/) | 上下文扩容走压缩路线 | sink token 走「保留少量锚 token」路线 | 长上下文的两种省法：sink 靠「少而精的锚」，packing 靠「多而分级的帧」——Table 12 的崩塌点说明 packing 也有密度下限 |
| [WM 22（World-T3）](../wm_22_world_t3/) | 记忆在上下文里（每帧都要占预算） | 记忆在参数里（测试时训练持续写入，零上下文开销） | 上下文记忆 vs 参数记忆的分岔：压缩-覆盖权衡是上下文路线的固有税，参数路线用梯度更新换掉这张账单 |
| [VG 01](../../video_generation/vg_01_diffusion_basics/) | CDiT + latent 扩散 + RoPE | — | 生成侧全部标准件；CDiT 的 cross-attention 线性复杂度是本篇成本论证的支点 |

在 [WM 01](../wm_01_why_memory/) 的地图上，本篇站在位置 ①（显式几何检索键）与位置 ②（压缩表示换覆盖）的**接缝**上：它证明了同一个几何分数既能当检索键用、也能当压缩率分配器用——把 [WM 20](../wm_20_context_memory/) 留下的「窗口外丢弃」缺口用 FramePack 的架构补上。

---

## 8. 局限与个人评价

**论文自认的四条**：FoV 评分重度依赖 3D 位姿信息，遮挡复杂的场景会欠表现（引 WorldMem 自己的观察）；只评了场景生成（仿真能力），没碰策略学习/规划；FoV 重叠假设当前与历史帧的相机位姿都已知——真实场景要靠 SLAM/VIO 估计，**位姿噪声对帧优先级的影响没有评估**（作者列为 future work）；压得太狠会崩（Table 12）。

**顺着系列主线能看出的三条**：

1. **评分函数是全家共用的软肋**。$s_i$ 这个 FoV 重叠分数在 WorldMem、[WM 20](../wm_20_context_memory/)、本篇里是同一个东西（本篇连权重都沿用 WorldMem），而它不带遮挡推理——复杂室内环境里「视锥重叠 ≠ 内容可见」。三篇论文共享一个已知短板的检索键，说明这条线已经到了「键本身」需要升级的节点：带遮挡的共可见估计、或学习出来的相关性分数，是下一个显然的增量。
2. **甜点很窄，且没有理论**。Table 12 里 16–88 帧改善、296 帧崩塌；toy 的 L2–L4 同型。为什么甜点恰好在 22 帧（4× 预算）附近？论文没有给任何分析——预算、压缩档数、各档槽位数三个自由度全是手工调的。压缩-覆盖权衡线（FramePack → [RELIC](../wm_04_relic/) → 本篇）走到现在，缺的是一张「给定预算与场景重访统计，最优档位结构」的理论账——toy 的 $\sigma(r)$ 曲线给了这条账的最小模型，但真实模型的压缩损失远非线性。
3. **静态世界的又一次胜利，动态世界的又一次缺席**。整篇的机制（FoV 重叠、压缩率分配）全部假设「世界是静态的画布」——agent 动、世界不动。[WM 01](../wm_01_why_memory/) 的诊断在这里原样适用：检索/压缩只能回放存过的东西，对离开视野期间演化的对象，22 帧的高分辨率记忆和 4 帧的没有本质区别。压缩-覆盖权衡解决的是「记住多少」，不是「知道多少」——后者要等状态内核线（WM 10–14）或参数记忆线（[WM 22](../wm_22_world_t3/)）。

一句话评价：这是「压缩-覆盖」权衡线迄今最完整的一次结账——把 FramePack 的打包架构、CaM/WorldMem 的几何评分、NWM 的 CDiT 底座三个现成件拼成一个自洽机制，并用四路消融 + 全轨迹 FVD 把「两个组件各自买到了什么」算得干干净净。它的贡献不在任何单个组件，而在**证明选择与压缩可以共享同一个分数**——这个统一视角比 22 这个数字本身更可能留下来。

---

*下一篇 [WM 22：World-T3](../wm_22_world_t3/) 彻底换掉这张预算账单：记忆不放在上下文里，放在参数里——测试时训练让模型在推理过程中持续把新观测写进权重，「看不见时继续演化」第一次由梯度而不是检索实现。*
