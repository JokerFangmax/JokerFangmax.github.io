---
title: "WM 09: MemoBench——消失-重现范式下的动态记忆评测"
date: 2026-11-05
math: true
tags:
  - Notes
  - World Models
  - Memory
  - Benchmark
  - Video Generation
categories:
  - World Models
description: "诊断三连收官：MemoBench 用 disappear-and-reappear 范式直接测「看不见期间状态演化对不对」——目标先经历物理过程、再离开视野、以更新后的状态回归。360 真值片段（196 合成 + 164 真实）、10 个 SOTA 模型、自动指标 + VQA 四诊断支柱。三个核心发现：无模型 ORS 超过 0.6（HunyuanWorldPlay 0.582 最高）；相机不动的模型搭便车虚高一致性（LTX-Video 三项质量指标第一但 CamCtrl 只有 17.1）；相机条件本身不产生对象记忆（同组五个相机条件模型 ORS 从 0.266 到 0.582）。附 toy：快照一致性的排序与真实记忆正确性的排序完全倒挂——StaticCam 一致性最优（0.08）但状态误差最差（5.38），ActiveOracle 状态误差最优（0.08）却被快照一致性判为最差"
---

# WM 09：MemoBench——消失-重现范式下的动态记忆评测

> 📖 本篇是诊断三连（[WM 07](../wm_07_stevo_bench/) → [WM 08](../wm_08_wrbench/) → 本篇）的收官。前置：[WM 01](../wm_01_why_memory/)（「回放 vs 演化」论点与 toy 的误差斜率）。
> 论文：*MemoBench: Benchmarking World Modeling in Dynamically Changing Environments*（arXiv:2606.27537，Harvard / MIT / MIT-IBM Watson / BU / Google / JHU / CMU / Kempner Institute）。数据、代码与排行榜开源（github.com/MemoBench-Team）。
> 📂 **阅读方式**：正文只保留主线；推导、数字标本与协议细节收进折叠块。

---

## 1. 这篇论文解决什么问题

### 1.1 诊断三连的最后一块拼图

三个诊断基准各测「记住 ≠ 知道」的一个侧面：

| 基准 | 实验变量 | 测什么 | 盲区 |
|------|---------|--------|------|
| StEvo-Bench（WM 07） | 观测控制（遮挡/关灯/lookaway） | 状态演化能否与观测解耦 | 场景多为静态 |
| WRBench（WM 08） | 相机运动作为可观测性干预 | 重访时已启动事件的一致性 | 侧重相机执行链 |
| **MemoBench（本篇）** | **目标自身的物理过程** | **看不见期间对象状态演化对不对** | —— |

前两个基准共同的盲区在论文摘要里说得很直白：**少数强制目标离开视野的基准，评测的都是遮挡期间什么都不变的静态场景**。但真实世界里冰会化、火焰会摇、行人会走——遮挡期间世界照样演化。MemoBench 把这个缺口补上：目标先**可见且正在经历物理过程**，相机转开，过程在画外继续，相机转回后，模型必须以**推进后的状态**恢复目标。

这与认知科学的**客体永久性**（object permanence）类比——婴儿最早习得的认知里程碑之一。但 MemoBench 测的比「对象还存在」更深一层：WM 01 的概念表里区分过 object permanence（存在性持续）与 out-of-sight dynamics（**状态**持续演化）——前者是后者的子问题。MemoBench 是第一个把后者作为显式评测目标的基准（论文 Table 1：在 Obj. Perm. 一列，七个对比基准全部打 ✗，MemoBench 独家 ✓）。

### 1.2 与 WM 01 两条失败模式的对应

WM 01 §1.3 把失败分成「静态一致性失败」（厨房变了）与「状态演化失败」（狗咬第一口）。MemoBench 的评测结构恰好同时暴露两种失败，并且**用相位划分把它们分开归因**——这是它比单一总分高明的地方（§5.3）。

---

## 2. 所需背景最小集

- [WM 01](../wm_01_why_memory/) §1.2 的两条方程（$s_{t+1}=f(s_t,a_t,\omega_t)$ 与 $o_t=r(s_t,c_t)+\epsilon_t$）——MemoBench 的全部指标设计都在逼问「模型有没有在替看不见的 $s$ 演化」；
- [WM 01](../wm_01_why_memory/) §4 的 toy 结论一：检索式记忆对动态量的误差随离开时长线性增长，斜率 = 对动力学的无知程度；
- [WM 08](../wm_08_wrbench/) 的相机执行门槛（先验证相机真的动了，再谈一致性）——本篇 §6 的「搭便车」现象是同一主题的独立复现。

---

## 3. 基准总览：数据、结构与评测套件

<!-- WMFIGS:BEGIN overview -->
![WM_09_memobench · 原论文Fig. 2 · 论文方法总览](images/wmfig_overview_02.png)

*图｜**论文方法总览（原论文 Fig. 2）。** 读图重点：注意消失—状态变化—重新出现这一完整测试链。 原论文图注摘录：「Figure 2 : Data curation pipeline for MemoBench . Left: synthetic data (196 clips, 14 scene subdomains across 5 environment categories) generated in Unreal Engine 5. Right: real-world data (164 clips, 30 physical-sta…」。来源：[原论文](https://arxiv.org/abs/2606.27537)。*
<!-- WMFIGS:END overview -->

**一句话主线**：两条数据管线各造一半真值——合成管线（Unreal Engine 5）负责空间多样性，真实管线（室内实拍）负责材料多样性；每条片段人工标注两个关键帧把视频切成「可见—消失—重现」三段；评测分两层——自动指标管信号级（质量/检出/保真/相机），LLM-judged VQA 管语义级（四诊断支柱）。

### 3.1 数据：360 片段 = 196 合成 + 164 真实

| 子集 | 数量 | 内容 | 相机轨迹 |
|------|------|------|---------|
| 合成 | 196 | UE5 场景，14 个场景子域 × 5 类环境；动画目标沿预设路径运动 | 掉头（68 条，平均旋转 178°，平均离开 113 帧）、前进（58 条，92°/81 帧）、转头（41 条，70°/76 帧）、垂直（29 条，27°/77 帧） |
| 真实 | 164 | 室内实拍 30 种物理状态变化（溶解/燃烧/扩散/化学反应/黏性流/气泡/形变），依赖黏度、弹性、热导等游戏引擎无法准确模拟的材料性质 | 平移 L→R（56 条，72°/59 帧）、平移 R→L（51 条，63°/65 帧）、俯仰（57 条，38°/70 帧） |

双轨设计的分工逻辑值得点破：**合成子集测大视角变化下的记忆**（掉头类平均转 178°、离开 113 帧，是全部轨迹里最难的），**真实子集测材料动力学的记忆**（药片溶解、粉末倾倒这类过程，扩散模型只能从数据里学）。两条腿正好踩在 WM 01 误差斜率公式的两个系数上：离开时长 $\Delta$ 与过程速率 $r$。

### 3.2 相位结构

每条片段人工标注两个关键帧：$d_{\text{start}}$（目标完全离开视野的帧）与 $r_{\text{start}}$（目标完全回到视野的帧），把生成视频切成三段：

| 相位 | 帧区间 | 含义 |
|------|--------|------|
| Visible（V） | $[0, d_{\text{start}})$ | 目标完全可见，过程进行中 |
| Disappeared（D） | $[d_{\text{start}}, r_{\text{start}})$ | 目标完全不可见，过程继续 |
| Reappear（R） | $[r_{\text{start}}, N-1]$ | 目标回到视野，状态应已推进 |

设计细节：运动/几何类指标**按设计排除 D 段**（遮挡期间画面与目标无关，算进去只会稀释信号）；像素保真（PSNR/SSIM/LPIPS）则 V/D/R 分段报告——因为 R 段才是记忆的考场（§6.3 的 per-phase 分析是全部结果里最锋利的一张表）。

### 3.3 测谁：10 个模型、两类接口

七个**控制条件文生视频**（C+TI2V）模型——接受显式相机位姿或动作信号：LingBot-World、Wan2.2、FantasyWorld、HunyuanWorldPlay、HunyuanGameCraft、Matrix-Game 2.0（动作条件）、Stable Virtual Camera（位姿条件的新视角合成）；三个**普通文生视频**（TI2V）模型：Open-SoRA、LTX-Video、CogVideoX。

把 TI2V 模型放进来的用意论文写得很清楚：它们**可能靠不动来搭便车**——保持视角基本静止，「平凡地」通过只测一致性的检查。这是本篇最重要的实验设计决定之一（§6.1 的搭便车现象全靠这组对照才能显形）。

---

## 4. 核心指标的设计原理

基准论文的「推导」对象不是损失函数，而是**指标公式为什么这样构造**。四个关键设计各堵一个评测漏洞：

<!-- WMFIGS:BEGIN mechanism -->
![WM_09_memobench · 原论文Fig. 1 · 关键技术机制](images/wmfig_mechanism_01.png)

*图｜**关键技术机制（原论文 Fig. 1）。** 读图重点：把对象持久存在、状态变化与相机控制等不同诊断维度区分开。 原论文图注摘录：「Figure 1 : Overview of MemoBench . Rows 1–2 show a synthetic Visible–Disappear–Reappear sequence and its camera trajectory; Rows 3–4 show a real-world state-change sequence (powder pouring). MemoBench contains 196 sy…」。来源：[原论文](https://arxiv.org/abs/2606.27537)。*
<!-- WMFIGS:END mechanism -->

### 4.1 重现得分（ORS）：为什么用检测而不是 mask IoU

ORS 要回答的问题是「R 段里目标到底回来没有、还认不认得出」。朴素做法是算 R 段与 V 段的 mask IoU——但合成片段里重访视角 ≠ 离开视角（掉头 178°），空间对齐根本不成立。于是改用 SAM-3 文本提示检测：

$$
S_{\mathrm{ors}} = \frac{n_d}{n_R} \cdot \frac{1}{n_d}\sum_{i=1}^{n_d} p_i
\tag{Eq.6}
$$

$n_R$ 为 R 段总帧数，$n_d$ 为检出目标的帧数，$p_i$ 为第 $i$ 个检出帧的最高置信度。乘积结构让它同时惩罚「没出现」（第一项小）与「出现了但认不出」（第二项小）。掩码过滤（面积占 0.05%–50%，失败回退 0.05%–70%）用来拒绝整幅背景与噪声。

<details>
<summary><b>ORS 的稳健性验收（附录 A.7.1）</b></summary>

一个检测式指标的可信度取决于它测的是「语义身份」还是「字面匹配」。论文做了三组验收：

| 扰动 | LingBot-World ORS | 结论 |
|------|------------------|------|
| 8 组掩码面积阈值扫描 | 0.456–0.469（极差 0.013） | 对阈值不敏感 |
| 提示改写「the ⟨subject⟩」 | 0.459（原 0.462） | 语义等价提示 ≈ 原始 |
| 提示截断「detect ⟨subject⟩ in the scene」/「a photo of ⟨subject⟩」/只留第一个词 | 0.284 / 0.168 / 0.030 | 截断才崩——测的是语义身份不是模式匹配 |

另外按目标尺寸分层：大目标 0.67 / 中 0.45 / 小 0.31（LingBot）——目标越小越难忠实再生，符合直觉。重访帧相机旋转 > 120° 时 SVC 的 ORS 掉到 0.005，且 SAM-3 在全部片段上检出率 100%——说明是大视角变化下的**生成失败**而非检测器失灵。

</details>

### 4.2 相机可控性：只评旋转的分母设计

$$
S_{\mathrm{cc}} = \mathrm{clip}_{[0,1]}\!\left(1 - \frac{E_{\mathrm{rot}}}{\max(\Theta_{\mathrm{gt}},\, \theta_0)}\right)
\tag{Eq.7}
$$

$E_{\mathrm{rot}}$ 是首帧对齐后的旋转 ATE（RMSE，度），$\Theta_{\mathrm{gt}}$ 是 GT 轨迹的端到端净旋转，$\theta_0 = 10°$。两个非显然的设计决定：**只评旋转不评平移**——消失-重现范式由相机朝向变化驱动，而单目平移有尺度歧义；**分母取 max**——相机转回起点附近时 $\Theta_{\mathrm{gt}}\to 0$，不加 $\theta_0$ 下限分数会不稳定。

### 4.3 VQA 四支柱：极性平衡与三阶段过滤

LLM（Gemini-3.1-Pro）从提示与首帧生成 24 道是非题（四维各 6 道），**混合极性**：正向题验证预期行为（答 Yes 过关），反向题探测失败模式（答 Yes 判错）。四维：

| 维度 | 测什么 | 与消失-重现的关系 |
|------|--------|------------------|
| Instruction Following | 相机运动/主体轨迹/事件次序是否照办 | 搭便车检测的主力 |
| Object & Background | 前景与背景跨帧一致（变形/身份切换/场景突变） | —— |
| **Continuity of Memory** | **对象永久性：离开视野期间身份/轨迹/状态是否保持并推进** | **与范式直接对齐的一维** |
| Physics Adherence | 运动/重力/光照阴影的物理合理 | —— |

极性平衡是为了治**默许偏差**（acquiescence bias）——评判模型对是非题有答 Yes 的系统倾向，全正向题会虚高。

<details>
<summary><b>三阶段问题过滤与人机校准</b></summary>

题库要过三道闸：（1）**真值过滤**——评测者用真值视频答题，答错的题删除（自洽性）；（2）**失败片段过滤**——用同场景的已知失败片段测试，罚不到已知错误的题删除；（3）**人工交叉验证**——博士级研究者与工程师逐题检查无歧义、极性正确、可从视频回答。

人机校准：随机抽 96 题（12 场景 × 8 题）覆盖四维混合极性，30 份人答。真值视频上人机总体一致率 **92.9%**，Cohen's $\kappa = 0.85$。

附录还给出指标超参敏感性：DINOv2 top-k 从 0.2 扫到 0.8，Kendall's $\tau \ge 0.910$；RAFT 温度全区间 $\tau = 1.000$；深度采样密度最低 0.860——模型排序不是超参的产物。

</details>

### 4.4 归一化

$$
\mathcal{N}(m; a,b) = 100 \cdot \mathrm{clip}_{[0,1]}\!\left(\frac{m-a}{b-a}\right)
\tag{Eq.1}
$$

每个原始指标有预设有效区间（如 Aesthetic ∈ [1,10]、CLIP-IQA+ ∈ [0,1]），裁剪后统一到 0–100。

---

## 5. 评测协议细节

### 5.1 生成配置

输入 = 首帧参考图 + 文本提示 + （可选）相机控制信号；输出短视频。GT 与生成视频帧数/帧率不同时，对 GT 帧索引线性插值下采样对齐。每个模型用官方 checkpoint 按各自推荐配置复现（四张 RTX Pro 6000），例：LingBot-World 用 base-cam checkpoint、UniPC 70 步、guidance 5.0；HunyuanWorldPlay 用蒸馏 checkpoint、4 步 flow matching、guidance 1.0。

### 5.2 运动门控评测（motion-gated）

针对搭便车混淆的专门协议：只取 **GT 总旋转 ≥ 90°** 的片段（每模型 80 条）重算全部指标——「相机真的动了」被强制成立后，质量与记忆指标才反映真实生成能力而非静止策略。

---

## 6. 结果：四个发现

<!-- WMFIGS:BEGIN result -->
![WM_09_memobench · 原论文Fig. 7 · 实验现象与对比](images/wmfig_result_07.png)

*图｜**实验现象与对比（原论文 Fig. 7）。** 读图重点：观察图中对比的是外观一致性还是状态演化正确性。 原论文图注摘录：「Figure 7 : Qualitative comparison of geometric fidelity and perceptual quality on a synthetic clip. SVC preserves scene geometry but introduces artifacts, while Matrix-Game 2.0 produces visually sharper frames but dr…」。来源：[原论文](https://arxiv.org/abs/2606.27537)。*
<!-- WMFIGS:END result -->

### 6.1 发现一：相机不动的模型搭便车

主表（Table 2）里最扎眼的一行是 LTX-Video（TI2V，无相机条件）：**四项通用质量指标里三项第一**（运动平滑 84.4、对象一致 81.6、3D 一致 94.1），ORS 0.330 也不低——但相机可控性只有 17.1。

机制：LTX-Video 基本不动相机。相邻帧几乎相同时，光流平滑、深度一致、身份相似全部被**平凡最大化**；目标从未离帧，SAM-3 在整个 R 段默认检出，ORS 同步虚高。VQA 维度上同一模式复现：LTX-Video 拿下 Object & Background（76.6）与 Continuity of Memory（57.0）两个第一——**一致性导向的分数在模型避免移动时系统性虚高**，而 Instruction Following（41.0）把它打回原形：C+TI2V 模型包揽指令执行前四（LingBot-World 64.2 第一），TI2V 模型全部垫底。

这与 WM 08 的相机执行门槛是同一主题的独立复现：**不先验证相机执行，一切一致性分数都不可信**。

### 6.2 发现二：相机条件本身不产生对象记忆

五个共享显式相机条件的 C+TI2V 模型（LingBot-World / Wan2.2 / FantasyWorld / HunyuanWorldPlay / HunyuanGameCraft）记忆表现差异巨大：ORS 从 0.266（HunyuanGameCraft）到 0.582（HunyuanWorldPlay），相差 2.2 倍；FantasyWorld 视觉质量高于 LingBot-World（51.0 vs 47.4）但 ORS 反而低得多（0.276 vs 0.381）。

结论：**对象永久性不会作为轨迹控制的副产品自然涌现，必须在训练中被显式针对**。这直接呼应 WM 01 的论证——「看不见时的演化」在 $p(o_{t+1:T}\mid o_{t-k:t},a_{t-k:t})$ 的监督里没有梯度，相机条件只解决了 $c_t$ 的注入，不解决 $s$ 的演化。

### 6.3 发现三：R 段一致性全面退化 + 无模型 ORS 过 0.6

逐相位保真分解（附录 Table S6）是全篇最锋利的证据——**八个模型无一例外在 R 段退化**：

| 模型 | V 段 PSNR | R 段 PSNR | Δ | V 段 SSIM | R 段 SSIM | Δ |
|------|-----------|-----------|-----|-----------|-----------|-----|
| LingBot-World | 17.96 | 12.72 | **+5.24** | 0.611 | 0.420 | +0.191 |
| Matrix-Game 2.0 | 17.02 | 11.90 | +5.12 | 0.527 | 0.289 | **+0.239** |
| SVC | 18.68 | 14.56 | +4.12 | 0.632 | 0.483 | +0.148 |
| CogVideoX | 14.18 | 11.17 | +3.01 | 0.555 | 0.441 | +0.114 |

LingBot-World 是相机条件组里 V 段保真最高的，却吃了最大的 R 段跌幅（5.24 dB）——**生成先验撑不住遮挡间隔**，正文原话。感知距离上 Matrix-Game 2.0 退化最陡（ΔSSIM 0.239、ΔLPIPS 0.302）。

总分层面：**没有任何模型 ORS 超过 0.6**——第一名 HunyuanWorldPlay 0.582，意味着它也只在六成弱的重现帧里稳定检出目标。Continuity of Memory 上真正执行轨迹的模型里 HunyuanWorldPlay 最高（55.6），也只是「一半略多」的水平。语义层与信号层同时失败：**对象一旦离帧，模型内部没有任何持久表示在替它维持**——重现内容要么缺席、要么幻觉、要么认不出。

### 6.4 发现四：几何保真与感知质量错位，自洽 ≠ 正确

三条互相独立的证据线：

| 证据 | 数字 | 含义 |
|------|------|------|
| SVC vs Matrix-Game 2.0 | SVC 像素保真全线第一（PSNR 15.36）但 VisQual 偏低；MG2 VisQual 最高（61.2）但 SSIM 倒数 | 几何一致与感知自然尚未对齐 |
| MG2 的 VQA | 自动指标视觉质量第一，但 VQA 的 Obj&Bkg（12.7）与 PhysAdh（21.8）全场最低 | 渲染瑕疵（接缝/深度补洞/纹理闪烁）无参考指标看不见，VQA 罚得到 |
| Wan2.2 条件消融 | 14B 无 V-frame 条件：ORS 0.53 全场最高、ObjConsist 80.7，但 PSNR 只有 8.90 | **内部自洽的生成不必然恢复正确的遮挡后状态**——自洽指标与 GT 对齐指标必须联用 |

Wan2.2 消融还有一个 scaling 教训：加 V-frame 首帧条件给 5B/14B 分别带来 +4.2/+4.7 dB PSNR，而从 5B 扩到 14B 在同条件下改善小得多——**条件接口的增益大于骨干容量**，与 WRBench 的「scaling 不修复」互为印证。

运动门控（≥90°）进一步把搭便车撕开：SVC 的 CamCtrl 升到 92.43 但 ORS 跌到 **0.012**——相机真的动起来后它几乎从不让目标重现；LingBot-World 平衡最好（75.04 / 0.281）。**轨迹跟踪与对象永久性存在跷跷板**，聚合分数里这个交易完全隐形。

---

## 7. toy 实验：一致性指标的排序倒挂

把 §6.1 与 §6.4 的两个评测现象做成最小标本（脚本 `scripts/world_memory_experiments/wm09_toy.py`）：单个目标的状态 $s_t = rt$ 累积演化，V-D-R 三段（20/60/20 帧），比较三个模型——**StaticCam**（相机不动、无运动线索时生成先验渲染近似静止的内容，即 LTX-Video 的行为模式）、**ActiveFrozen**（执行轨迹、记忆冻结）、**ActiveOracle**（执行轨迹、记忆演化）。

| 模型 | InstFollow | ObjPresent | SnapConsist ↓ | StateTruth ↓ |
|------|-----------:|-----------:|--------------:|-------------:|
| StaticCam | 0.00 | 1.00 | **0.080** | 5.382 |
| ActiveFrozen | 1.00 | 1.00 | 1.142 | 4.240 |
| ActiveOracle | 1.00 | 1.00 | 5.382 | **0.080** |

（SnapConsist = R 段渲染与**初始快照**的距离；StateTruth = 与**真实当前状态**的距离；4000 episodes，理论闭式值逐一吻合：StaticCam 的 0.080 即观测噪声地板，ActiveFrozen 的 1.142 = $r(V-1)$，ActiveOracle 的 5.382 = $r(V+D+R/2)$。）

两个机制结论：

**结论一（搭便车）**：StaticCam 不执行任何相机指令，却同时拿下检出满分与快照一致性最优——目标从未离开视野且渲染静止，一致性被平凡最大化。这正是 LTX-Video 模式：三项质量第一 + ORS 0.330 + CamCtrl 17.1。**单一一致性分数无法区分「在真实视角变化中保持外观」与「干脆不动」**。

**结论二（排序倒挂）**：naive 快照一致性的排序是 StaticCam > ActiveFrozen > ActiveOracle，而真实记忆正确性的排序恰好**完全相反**（Oracle 0.08 ≪ Frozen 4.24 ≈ StaticCam 5.38）。一个以「重访时像过去」为标准的记忆评测，会系统性地把**正确的状态演化判为失败**——LiveWorld 论文（WM 10）附录里对 MIND 基准的批评（把记忆一致性定义为重访内容「不变」，实际上**强化了静态世界假设**）说的就是这件事。MemoBench 靠两件事躲开这个坑：Continuity of Memory 维度的题面问的是「方向/轨迹/状态是否**延续**」而非「是否不变」，加上 R 段对 GT 的逐相位保真（GT 里的目标是真的演化过的）。

---

## 8. 与其他论文的联系

| 论文 | 连接 |
|------|------|
| [WM 01](../wm_01_why_memory/) | toy 结论一（斜率 = 无知程度）的实证版：ActiveFrozen 的 StateTruth = 演化量 $r\Delta$，正是「恢复离开时刻状态」的定量画像 |
| [WM 07](../wm_07_stevo_bench/) / [WM 08](../wm_08_wrbench/) | 证据链收官：07 命名问题、08 证明 scaling 不修复、09 把「状态对不对」变成逐相位可测的量；三篇共同结论——失败跨控制范式、跨模型家族、跨规模复现 |
| [WM 10](../wm_10_liveworld/)（下一篇） | 病与药：MemoBench 的 Continuity of Memory 维度直接对应 LiveWorld 的 out-of-sight dynamics；两个基准互补——MemoBench 有真值视频（R 段可算保真），LiveBench 没有真值但用 monitor 预测做参照、且专测长程（260 帧 4 轮） |
| MIND / WorldScore 等基准 | 论文 Table 1 的对比定位：WorldScore 测场景一致但无对象永久性；MIND（WM 10 附录讨论）把记忆一致性定义为「不变」——本篇 toy 的排序倒挂机制正是对这类设计的警示 |
| [VG 12](../../video_generation/vg_12_summary/) §8 | 评测循环性问题（用生成模型时代的工具诊断生成模型）在新领域的重演：Gemini-3.1-Pro 当裁判，92.9% 人机一致率只在 GT 视频上验证过 |

---

## 9. 局限与思考

1. **评测循环性**：VQA 管线的出题、过滤、判卷全部由 LLM 完成，人工校准（92.9%、$\kappa=0.85$）验证的是「LLM 在**真值**视频上的答案与人类一致」，而实际判卷对象是生成视频——渲染瑕疵是否同样可靠，未单独验证。本系列开篇第五问（评测会不会循环）在这里依然悬着。
2. **ORS 测出现不测状态**：ORS 的两个因子（检出率 × 置信度）都不包含「状态推进得对不对」——状态正确性只能靠 R 段 GT 保真与 VQA 间接逼近。一个「把溶解到一半的药片恢复成完整药片」的模型 ORS 可以很高。
3. **离开间隔偏短**：真实子集平均 gap 59–70 帧（约 2.5–4.5 秒）、合成 76–113 帧。WM 01 的 toy 显示检索式误差随 $\Delta$ 线性增长——几百帧级别的长程遮挡下差距会拉到多大，MemoBench 还没有覆盖（LiveBench 的 260 帧 4 轮结构补了这个位）。
4. **D 段被排除出运动/几何指标**：设计上合理，但 D 段里模型对「看不见的区域」画了什么（背景幻觉）其实是记忆失败的先导信号——附录 A.9 的失败分类学（LingBot 合成子集最高频失败是背景幻觉 131 次）说明这个信号值得进主指标。
5. **面试可能被问的点**：为什么 ORS 用 SAM-3 检测而不是 V 段-R 段特征相似度？（视角不同空间对齐不成立）；为什么 CamCtrl 只评旋转？（范式由朝向驱动 + 单目平移尺度歧义）；运动门控为什么要 ≥90° 的硬阈值？（把「相机动了」从混淆变量变成前提）。

---

*诊断三连到此收官：**记住 ≠ 知道**有了三份独立证据，且 scaling 不修复、相机条件不产生记忆、静止可以买分。下一篇转向药：[WM 10：LiveWorld](../wm_10_liveworld/)——把世界演化（E）与观测渲染（R）显式解耦的第一种实现。*
