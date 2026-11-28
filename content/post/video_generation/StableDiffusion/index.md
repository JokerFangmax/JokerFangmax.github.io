---
title: "从 Stable Diffusion 到 Stable Video Diffusion 与 DiT：扩散模型的架构、注意力机制和去噪原理"

date: 2026-10-23

math: true

diagram: true

tags:

  - Notes

  - Video Generation

  - Diffusion Model

categories:

  - Video Generation

description: "Latent Diffusion 潜空间扩散的动机（512×512 像素 vs 4×64×64 潜变量）、前向加噪与去噪网络目标、U-Net 作为去噪骨干的原理（Down/Upsampling、跳跃连接、为何用 Cross-Attention 注入文本）、Self/Cross/Spatial/Temporal 四种注意力的统一公式与张量操作、Stable Video Diffusion 的时空 U-Net 架构与图生视频流程、DiT 用 Transformer 替代 U-Net（Patchify、位置编码、adaLN-Zero 条件注入）、U-Net 与 DiT 的优劣对比及决策表、SD3 MMDiT 的改进，以及对视频世界模型与 Ctrl-World 的启发"
---
# 从 Stable Diffusion 到 Stable Video Diffusion 与 DiT：扩散模型的架构、注意力机制和去噪原理
> 本文系统梳理 Latent Diffusion、Stable Diffusion、Stable Video Diffusion 和 Diffusion Transformer 的技术关系，重点解释 U-Net 为什么能作为去噪网络、Self/Cross/Spatial/Temporal Attention 各自的作用、SVD 的时空架构，以及 DiT 与 U-Net 的差异和适用场景。

> 文中的结构图均为根据论文和开源实现重新整理的 Mermaid 示意图，不是论文原图。张量尺寸以指定的模型和分辨率为例。
---
## 1. Stable Diffusion 系列的技术演进
### 1.1 核心论文
| 论文/模型 | 时间 | 核心贡献 |
|---|---|---|
| [Latent Diffusion Models](https://arxiv.org/abs/2112.10752) | CVPR 2022 | 潜空间扩散、U-Net、Cross-Attention 条件注入 |
| Stable Diffusion 1.x | 2022 | 基于 LDM 的文生图模型 |
| Stable Diffusion 2.x | 2022 | 改进训练、文本编码器与分辨率等 |
| [Align Your Latents / Video LDM](https://arxiv.org/abs/2304.08818) | CVPR 2023 | 将图像 LDM 扩展到视频，加入时间层 |
| [Stable Diffusion XL](https://arxiv.org/abs/2307.01952) | 2023 | 更大的 U-Net、双文本编码器、多尺度条件 |
| [Stable Video Diffusion](https://arxiv.org/abs/2311.15127) | 2023 | 大规模视频训练、数据筛选、图生视频 |
| [Scalable Diffusion Models with Transformers（DiT）](https://arxiv.org/abs/2212.09748) | ICCV 2023 | 使用 Transformer 替代 U-Net 作为去噪网络 |
| [Stable Diffusion 3（MMDiT）](https://arxiv.org/abs/2403.03206) | 2024 | 多模态 Transformer、Rectified Flow |
| Stable Diffusion 3.5 | 2024 | 基于 SD3 技术路线的后续模型系列 |

注意：DiT 并非 Stable Diffusion 官方版本中的一代，而是一条独立发展的扩散模型架构路线，后来影响了包括 SD3 在内的生成模型。

### 1.2 技术演进图
{{< diagram >}}

flowchart TD

    A["Latent Diffusion Model<br/>LDM 2022"]

    A --> B["Stable Diffusion 1.x / 2.x<br/>2D U-Net"]

    B --> C["SDXL<br/>更大的 U-Net"]

    B --> D["Video LDM<br/>加入时间建模"]

    D --> E["Stable Video Diffusion<br/>视频预训练与微调"]

    E --> F["Ctrl-World<br/>加入机器人动作条件"]

    A --> G["DiT<br/>Transformer 去噪骨干"]

    G --> H["SD3 / MMDiT<br/>多模态注意力与 Flow Matching"]

{{< /diagram >}}

这张图展示的是技术关系，并不表示每个后续模型都由上一模型的权重直接微调得到。

其中与 SVD 和 Ctrl-World 最相关的学习路径是：

**LDM → Stable Diffusion 2.x → Video LDM → SVD → Ctrl-World。**

而 DiT / SD3 则代表另一种去噪网络架构。
---
## 2. 扩散模型的基本工作原理
在讨论 U-Net 和 DiT 之前，需要先明确扩散模型究竟在做什么。

### 2.1 Latent Diffusion：为什么要在潜空间生成图像？
传统像素空间扩散直接对 RGB 图像进行去噪。假设分辨率为 512×512，则每张图片包含：

$$3\times512\times512=786432$$

个数值。

LDM 使用预训练 VAE 将图像压缩到低维潜空间：

$$z_0=E_{\mathrm{VAE}}(x_0)$$

例如：

$$x_0\in\mathbb R^{3\times512\times512}$$

$$z_0\in\mathbb R^{4\times64\times64}$$

潜空间中的数值数量显著减少，使扩散训练和推理的计算成本降低。

生成结束后再通过 VAE Decoder：

$$\hat x_0=D_{\mathrm{VAE}}(\hat z_0)$$

恢复 RGB 图像。

### 2.2 前向扩散：往图像潜变量加噪声
经典扩散过程可以表示为：

$$\boxed{ z_t=\alpha_tz_0+\sigma_t\epsilon }$$

其中：

- $z_0$：干净图像潜变量

- $z_t$：带噪潜变量

- $\epsilon\sim\mathcal N(0,I)$：高斯噪声

- $t$：扩散时间步

- $\alpha_t,\sigma_t$：对应时间步的信号和噪声系数

随着噪声增加，$z_t$ 中的图像信息越来越难以辨认。

### 2.3 去噪网络的作用
模型学习：

$$\boxed{ \hat\epsilon=\epsilon_\theta(z_t,t,c) }$$

输入为带噪潜变量、噪声时间步及条件 $c$，输出为预测噪声。

以经典噪声预测训练为例，目标函数为：

$$\mathcal L = \mathbb E_{z_0,t,\epsilon} \left[ \|\epsilon-\epsilon_\theta(z_t,t,c)\|_2^2 \right]$$

实际不同模型也可能使用 $v$-prediction、$x_0$-prediction 或其他参数化方式。

因此：

**扩散模型并不规定去噪网络必须是 U-Net。只要网络可以根据带噪输入和条件预测训练目标，就能够担任去噪模型。**

U-Net 和 DiT 都是对这个函数 $\epsilon_\theta$ 的不同实现。

### 2.4 一次去噪网络调用与完整采样的区别
{{< diagram >}}

flowchart TD

    A["随机高斯噪声 z_T"]

    A --> B["去噪网络<br/>U-Net 或 DiT"]

    C["扩散时间步 t"] --> B

    D["条件 c"] --> B

    B --> E["预测噪声或其他参数化输出"]

    E --> F["Scheduler / Sampler"]

    F --> G{"是否完成采样?"}

    G -->|否| B

    G -->|是| H["最终 Latent"]

    H --> I["VAE Decoder"]

    I --> J["生成 RGB 图像"]

{{< /diagram >}}

这里需要区分：

1. **Forward**：去噪网络对当前 $z_t$ 执行一次预测。

2. **Sampling**：Scheduler 多次调用去噪网络，根据预测逐步更新 Latent。

3. **VAE Decoding**：最终将 Latent 恢复为 RGB 图像。

如果完整采样需要 25 步，就意味着通常需要多次执行 U-Net 或 DiT 的 Forward，而不是一个 Forward 内执行 25 次去噪。

<details>

<summary><b>展开：为什么是「25 次独立 Forward」而不是「一个 Forward 内去噪 25 次」</b></summary>

核心一句话：**去噪网络是一个无状态的单步预测器，25 步去噪是 25 次独立的函数调用**。

一次 Forward 只做一件事——解一个回归问题：

$$\hat\epsilon = \epsilon_\theta(z_t, t, c)$$

网络内部没有任何循环或递归：U-Net / DiT 是纯前馈计算图，一次 Forward 就是把这条静态图走一遍，输出**一个**噪声预测，到此为止。剩下的循环由 Scheduler 在网络**外面**维持：拿走 $\hat\epsilon$、按逆推公式算出 $z_{t-1}$（以 DDPM 为例）：

$$z_{t-1} = \frac{\alpha_{t-1}}{\alpha_t}\big(z_t-\sigma_t\hat\epsilon\big)+\sigma_{t-1}\epsilon,\qquad \epsilon\sim\mathcal N(0,I)$$

然后**拿着新的 $z_{t-1}$ 和新的 $t$，重新调用一次网络**：

```text

z_T ──UNet(t=T)──▶ scheduler ──▶ z_{T-1} ──UNet(t=T-1)──▶ scheduler ──▶ ... ──▶ z_0

     第 1 次 Forward                     第 2 次 Forward               第 25 次

```

关键在数据流：**每一步的输入依赖上一步的输出**；$t$ 不是网络内部自己递减的，而是每次调用从外部传入。两种理解的本质差异：

| 维度 | 25 次独立 Forward（实际机制） | 一个 Forward 内去噪 25 次（假设） |
|---|---|---|
| 网络结构 | 纯前馈图，无循环 | 需要内部 25 次迭代结构并维护内部状态 |
| 时间步 $t$ | 每次调用从外部传入不同值 | 网络内部自己递减 |
| $z_{t-1}$ 的计算 | Scheduler 在外部完成 | 必须烧进网络权重里 |
| 训练方式 | 每张图随机采一个 $t$、单步监督 $\hat\epsilon\approx\epsilon$ | 训练时从未见过连续轨迹，权重里没有跨步记忆 |
| 可替换性 | 同一 checkpoint 可换 DDPM/DDIM/Euler、改步数 | 采样策略与网络耦合死 |

其中「训练方式」一行是本质：训练时网络见到的每个样本都是「一个 $z_t$ → 一个 $\hat\epsilon$」，从未接收过连续轨迹的序列输入——权重里不存在任何「知道上一步发生了什么」的机制，自然无法在一个 Forward 里迭代。一个精确的类比：这是 **ODE 求解器的结构**——去噪网络相当于微分方程的右端函数 $f(z,t)$（回答「在这一点，指向干净数据的方向是什么」），Scheduler 是 Euler 法的循环外皮；循环是求解器的职责，不会折进 $f$ 里。

**读推理代码时的实际影响：**

| 影响 | 说明 |
|---|---|
| 推理成本 = 步数 × 单次 Forward | 25 步 = 25 次串行调用；开 CFG（条件 + 无条件两路）时实际 50 次——扩散推理慢的根源 |
| 显存不随步数翻倍 | 步与步之间只传递 $4\times64\times64$ 的 latent，激活值每次释放——与[训练系列](../../deep_learning_training/)里「梯度累积用顺序计算换显存」是同一种结构 |
| 步数是运行时自由度 | `num_inference_steps` 从 25 改到 50 只是外层循环多跑几圈，网络权重一字不改 |

「调用次数」与「单次调用质量」是两个独立的自由度——蒸馏技术（LCM、一致性模型）做的正是把 25 次压缩到 1–4 次：让单次 Forward 直接输出更接近 $z_0$ 的预测。这从反面印证了默认机制里网络每次只走一小步。

</details>
---
## 3. U-Net 作为去噪网络的原理
### 3.1 U-Net 并不只是一个编码器
U-Net 的核心结构是：

**下采样编码器 → 中间瓶颈层 → 上采样解码器。**

同时，通过 Skip Connection 保留并传递浅层空间信息。

以 Stable Diffusion 1.x 的典型架构为例：

{{< diagram >}}

flowchart TD

    A["输入 z_t<br/>B x 4 x 64 x 64"]

    A --> B["Input Conv<br/>320 x 64 x 64"]

    B --> C["Down Block<br/>640 x 32 x 32"]

    C --> D["Down Block<br/>1280 x 16 x 16"]

    D --> E["Down Block<br/>1280 x 8 x 8"]

    E --> M["Middle Block"]

    M --> F["Up Block<br/>16 x 16"]

    F --> G["Up Block<br/>32 x 32"]

    G --> H["Up Block<br/>64 x 64"]

    H --> I["Output Conv<br/>4 x 64 x 64"]

    B -.->|"Skip Connection"| H

    C -.->|"Skip Connection"| G

    D -.->|"Skip Connection"| F

{{< /diagram >}}

这只是多尺度结构的简化图。真实 U-Net 有多个 ResBlock、Transformer Block，并且保留多组中间特征用于跳跃连接。

### 3.2 Downsampling 在做什么？
下采样让特征图的空间分辨率降低，同时通常增加通道数。

例如：

$$64\times64\times320 \rightarrow 32\times32\times640 \rightarrow 16\times16\times1280$$

在较小的空间尺度下，单个特征位置能够整合更大范围的原图上下文。

用更精确的术语把这句直觉拆开：

| 变化 | 直觉说法 | 精确说法 |
|---|---|---|
| $H$、$W$ 变小 | 单个位置「代表更大范围」 | 单个特征位置的**感受野**（receptive field）变大——它汇集的原图区域更大 |
| $C$ 变大 | 保存该范围的「更多不同特征」 | 同一区域可以用更多**互相独立的通道**同时表达：纹理、材质、部件、语义等不同性质各占若干通道 |

两层变化合起来是一次「**空间换语义**」的交易：空间维度做压缩（丢弃精确到像素的位置细节），通道维度做扩展（把「这一带是什么」编码得更丰富）。算一笔具体的账：

| 尺寸 | 位置数（$H\times W$） | 通道数 $C$ | 数值总量 |
|---|---|---|---|
| $64\times64\times320$ | 4096 | 320 | 约 131 万 |
| $32\times32\times640$ | 1024 | 640 | 约 66 万 |
| $16\times16\times1280$ | 256 | 1280 | 约 33 万 |

空间 4 倍压缩、通道 2 倍扩展，**净效果是每层总量减半**——Downsampling 不是无损重排，而是每层一次「有损压缩 + 特征提炼」：拿位置精度换语义丰富度。代价是空间定位精度逐层下降，这正是 §3.3 的 Skip Connection 要解决的问题——高分辨率细节从旁路绕过低分辨率瓶颈。

两个需要修正直觉的地方：

- 「代表更大范围」不是取平均或固定池化——下采样由**可学习的卷积**完成，每个通道从大范围里提取什么由训练决定，是数据驱动的特征提炼而非固定规则。

- 通道里「装的是什么」没有人为规定（不存在「第 401 号通道 = 狗鼻子」这种事）——通道语义是训练中自发形成的，本节末尾「不能严格认为浅层只负责纹理、深层只负责语义」的提醒正是这个意思。

因此深层特征可以更方便地处理：

- 整体场景布局

- 不同物体之间的相对位置

- 长距离的空间关系

- 对去噪有帮助的全局结构

但不能严格认为浅层只负责纹理、深层只负责语义。它们的作用是数据驱动学习出来的。

### 3.3 Upsampling 在做什么？
上采样逐步恢复空间分辨率，同时融合下采样路径中保存的特征。

Skip Connection 可以保留较高分辨率的空间信息，避免所有细节都必须经过低分辨率瓶颈。

因此，U-Net 能够同时利用多尺度上下文和局部细节。

### 3.4 为什么不直接让加噪 Latent 和文本做 Cross-Attention？
假设输入是：

$$z_t\in\mathbb R^{B\times4\times64\times64}$$

直接拿 $z_t$ 计算 Query 在数学上是可行的：

$$Q=z_tW_Q$$

但原始 Latent 只有 4 个通道，而且包含噪声。它是 VAE 压缩得到的局部表示，未必是适合直接与文本语义匹配的特征。

U-Net 先经过卷积、残差块等操作：

$$h_i=\phi_i(z_t,t)$$

生成中间特征：

$$h_i\in\mathbb R^{B\times C_i\times H_i\times W_i}$$

再让这些中间特征读取文本信息：

$$Q=h_iW_Q$$

这样做有三个优点：

1. Query 来自经过上下文整合的可学习特征，而不只是原始带噪潜变量。

2. 可以在不同空间尺度注入文本条件。

3. 可以在多个网络层反复融合文本信息，而不是仅在网络入口执行一次。

需要注意，Cross-Attention **嵌在 U-Net 内部**。并不是先执行完整个 U-Net，再执行 Cross-Attention。
---
## 4. Attention 机制：Self、Cross、Spatial、Temporal
### 4.1 Attention 统一公式
所有这些注意力机制，都可以从同一个公式理解：

$$\boxed{ \operatorname{Attention}(Q,K,V) = \operatorname{Softmax} \left( \frac{QK^\top}{\sqrt{d_k}} \right)V }$$

其中：

- Query：当前特征希望读取什么信息

- Key：候选信息用于匹配的表示

- Value：匹配后真正被读取的内容

Q 和 K 的点积决定相关性；Softmax 将相关性转成权重；权重再用于聚合 V。

Q、K、V 都来自可学习的线性投影，并不是预先规定了物体语义的三个变量。

### 4.2 Self-Attention：同一组特征互相读取
对于图像特征：

$$X\in\mathbb R^{B\times N\times C}$$

其中 $N=H\times W$。

Self-Attention 使用：

$$Q=XW_Q,\quad K=XW_K,\quad V=XW_V$$

得到：

$$A\in\mathbb R^{B\times N\times N}$$

表示同一组 $N$ 个 Token 之间的关联。

它可以帮助两个空间距离较远的位置交换信息，例如人物左右手、一个物体的不同部分等。

### 4.3 Cross-Attention：图像特征读取文本信息
假设输入文本：

**A red ball on a wooden table.**

文本经过 CLIP Text Encoder 得到：

$$E\in\mathbb R^{B\times77\times768}$$

这里使用 SD 1.x 作为例子。77 是文本序列长度上限，不代表一定有 77 个单词。

某层 U-Net 图像特征：

$$X\in\mathbb R^{B\times256\times1280}$$

通过 Cross-Attention：

$$Q=XW_Q$$

$$K=EW_K,\quad V=EW_V$$

假设单个注意力头的维度为 64：

$$Q\in\mathbb R^{B\times256\times64}$$

$$K,V\in\mathbb R^{B\times77\times64}$$

注意力权重矩阵：

$$A\in\mathbb R^{B\times256\times77}$$

这意味着：

**256 个图像特征位置，各自可以从 77 个文本 Token 中选择信息。**

{{< diagram >}}

flowchart TD

    X["图像中间特征 X<br/>B x 256 x 1280"]

    E["文本特征 E<br/>B x 77 x 768"]

    X --> Q["Linear Wq<br/>Q: B x 256 x 64"]

    E --> K["Linear Wk<br/>K: B x 77 x 64"]

    E --> V["Linear Wv<br/>V: B x 77 x 64"]

    Q --> A["QK^T / sqrt(d)<br/>B x 256 x 77"]

    K --> A

    A --> S["Softmax"]

    S --> O["Attention Weights x V"]

    V --> O

    O --> Y["输出条件特征<br/>B x 256 x 64"]

{{< /diagram >}}

例如模型可能学习让球所在的特征位置更多地读取 `red`、`ball` 相关的信息，而桌子区域更多地读取 `wooden`、`table`。

但 Attention 不会直接把颜色画到图像上。它只是改变中间特征，后续网络再利用这些特征进行去噪预测。

### 4.4 Spatial 与 Temporal Attention 是另一种分类维度
需要区分两组概念：

- Self / Cross：Q、K、V 来自同一组特征还是不同的信息来源。

- Spatial / Temporal：特征沿着空间还是时间维度交互。

| 类型 | 交互对象 | 作用 |
|---|---|---|
| Spatial Self-Attention | 同一帧中的空间位置 | 建模场景和物体各部分关系 |
| Spatial Cross-Attention | 空间特征与外部条件 | 将文本、图像等条件注入 |
| Temporal Self-Attention | 不同视频帧的时间特征 | 建模帧间关系 |
| Temporal Cross-Attention | 时间特征与外部条件 | 让时间特征读取控制信息 |

因此，Spatial Attention 不等于 Self-Attention，Temporal Attention 也不等于 Cross-Attention。

### 4.5 Temporal Self-Attention 的张量操作
给定视频特征：

$$X\in\mathbb R^{B\times T\times C\times H\times W}$$

时间注意力可以通过重新排列张量实现：

$$X_t\in\mathbb R^{(BHW)\times T\times C}$$

此时每个空间位置拥有一个长度为 $T$ 的时间序列。

注意力矩阵为：

$$A_t\in\mathbb R^{(BHW)\times T\times T}$$

因此，同一空间位置的不同时间帧可以相互读取特征。

但是物体发生移动时，同一空间位置未必始终对应同一物体。Temporal Attention 并不是一个天然精确的物体跟踪器。

### 4.6 Temporal Convolution 与 Temporal Attention
| 维度 | Temporal Conv | Temporal Attention |
|---|---|---|
| 交互范围 | 局部时间邻域 | 可以覆盖整个时间片段 |
| 机制 | 学习卷积核 | 特征相似度决定注意力权重 |
| 优点 | 局部建模高效 | 容易建立较远时间位置的直接关联 |
| 局限 | 单层时间感受野有限 | 时间长度增加时计算和显存成本上升 |

两者并不矛盾，可以共同使用。
---
## 5. Stable Video Diffusion：从图像 U-Net 到时空 U-Net
SVD 的主要思想是：

**保留 Stable Diffusion 的空间生成能力，再增加时间建模模块，将二维图像扩散推广到联合视频扩散。**

SVD 论文强调三个训练阶段：

1. 图像预训练

2. 大规模视频预训练

3. 高质量视频微调

论文尤其强调高质量视频数据筛选对最终生成效果的重要性。

### 5.1 Stable Diffusion 与 SVD 的比较
| | Stable Diffusion 2.x | Stable Video Diffusion |
|---|---|---|
| 任务 | 图像生成 | 视频生成 |
| 输入潜变量 | $B,C,H,W$ | $B,T,C,H,W$ |
| 主干 | 2D U-Net | Spatio-Temporal U-Net |
| 空间卷积 | 有 | 有 |
| 时间卷积 | 无 | 新增 |
| 空间注意力 | 有 | 有 |
| 时间注意力 | 无 | 新增 |
| 输出 | 一张图像 | 一段视频 |
| 条件 | 主要是文本 | 图生视频版使用图像条件及附加运动条件 |

SVD 没有完全抛弃 SD 的架构，而是在原有空间模块上引入新的时间分支，并对整个时空网络训练。

### 5.2 SVD 图生视频完整架构
下面以图生视频版本为例，重建其完整推理架构：

{{< diagram >}}
flowchart TD
  I["条件图像 I"] --> CLIP["冻结 CLIP Image Encoder"]
  CLIP --> CCLIP["全局图像条件<br/>B x 1 x 1024"]
  I --> AUG["输入图像噪声增强 sigma_aug"]
  AUG --> VAE["冻结 VAE Encoder"]
  VAE --> ZC["条件图像潜变量<br/>B x 4 x h x w"]
  ZC --> COPY["在视频时间轴复制 T 份<br/>B x T x 4 x h x w"]
  INIT["初始化整个 T 帧带噪视频 Z_sigma<br/>B x T x 4 x h x w"] --> CAT["通道拼接<br/>4 + 4 = 8"]
  COPY --> CAT
  CAT --> INPUT["8 通道输入张量<br/>B x T x 8 x h x w"]
  INPUT --> NET["唯一的 Spatio-Temporal U-Net"]
  CCLIP -->|"Cross-Attention 的条件"| NET
  AUX["fps / motion_bucket / noise_aug"] --> EMB["附加条件嵌入"]
  SIG["扩散时间步 / sigma"] --> EMB
  EMB --> NET
  NET --> PRED["预测 4 通道视频去噪量"]
  PRED --> SOLVER["Scheduler / Solver"]
  SOLVER --> CHECK{"采样完成？"}
  CHECK -->|"否：更新 Z_sigma，条件图像不变"| CAT
  CHECK -->|"是"| DEC["Video VAE Decoder"]
  DEC --> OUT["输出 T 帧 RGB 视频"]
{{< /diagram >}}

其中图像条件有两条不同路径。

**第一条：CLIP 全局图像特征**

$$c_{\mathrm{img}}=\operatorname{CLIP}(I)$$

通过 Cross-Attention 提供图像内容条件。

**第二条：VAE 空间潜变量**

$$z_{\mathrm{cond}} = E_{\mathrm{VAE}}(I+\epsilon_{\mathrm{aug}})$$

沿时间维复制：

$$Z_{\mathrm{cond}} = \operatorname{Repeat}_T(z_{\mathrm{cond}})$$

然后与带噪视频潜变量拼接：

$$Z_{\mathrm{input}} = \operatorname{Concat}_C (Z_{\sigma},Z_{\mathrm{cond}})$$

因此 SVD 图生视频模型 U-Net 的输入从原来的 4 个通道变成了 8 个通道，但输出仍是 4 通道视频潜变量的去噪预测。

#### 5.2.1 逐箭头解释架构图：实际上只有一个 U-Net

这张图有三类模块：**条件编码器**（CLIP、VAE）、**唯一的生成骨干**（Spatio-Temporal U-Net）和**外部采样器**（Scheduler）。图中“U-Net 输入”不是一个独立的 U-Net，它只是输入张量的标签；`UNetSpatioTemporalConditionModel` 才是执行去噪的模型。如果把本图与第 3 章的普通图像 U-Net 对比，看见的是**SD 2D U-Net 与 SVD 带时间模块的 U-Net 的两个不同版本**，不是 SVD 内并列运行了两个生成 U-Net。

沿图逐步阅读：

1. **输入原始图像 $I$**：同一张条件帧被送往两套不同的冻结编码器。CLIP 得到全局图像表征；VAE 得到保留二维空间布局的潜变量。
2. **CLIP 分支**：图像经过相应预处理（如缩放到 CLIP 的输入尺寸）后，由图像编码器生成 `image_embeddings`，典型形状为 `(B,1,1024)`；它以 `encoder_hidden_states` 的形式进入 U-Net 内部的 Cross-Attention。
3. **VAE 分支**：先在**条件图像**上做少量噪声增强 $I'=I+\sigma_{\mathrm{aug}}\eta$，再编码得到 $z_c\in\mathbb R^{B\times4\times h\times w}$。将同一 $z_c$ 复制 $T$ 份，得到 `(B,T,4,h,w)`。
4. **视频潜变量分支**：在推理的起点对 *整个 T 帧视频* 初始化噪声 $Z_{\sigma}$，形状是 `(B,T,4,h,w)`。注意它不是条件图像的噪声增强结果。
5. **通道拼接**：$[Z_\sigma;\operatorname{Repeat}_T(z_c)]$ 得到 `(B,T,8,h,w)`。这里是在通道轴上拼接，不是在视频帧轴上添加一帧，因此原来的 `T` 不变。
6. **条件嵌入**：扩散噪声水平与额外的 `fps_id`、`motion_bucket_id`、`noise_aug_strength` 通过相应的嵌入方式参与 U-Net 内部计算；不要把扩散时间步误当作视频帧号。
7. **唯一的时空 U-Net**：在当前扩散噪声水平下**同时**接收 T 帧带噪视频，输出形状为 `(B,T,4,h,w)` 的去噪预测。SVD 的原始 EDM 模型及不同代码封装会使用预条件化输出，因此“预测噪声”是一种抽象说法，并不是所有实现都直接输出 DDPM 式的 $\epsilon$。
8. **Scheduler**：根据本轮 U-Net 的预测和当前噪声水平计算下一步的 `Z_sigma`。新的带噪视频再次与**不变的**图像条件 $z_c$ 拼接。这里循环的是**采样过程**，不表示 U-Net 内部有两个网络。
9. **视频解码器**：完成全部去噪步数后，使用 VAE 视频解码器将最终视频 Latent 还原为 T 帧 RGB 图像。

> 注意：在图生视频 SVD 中，条件图像是**生成条件**，并不等于“将第 0 帧硬性复制到输出视频中”。SVD 的生成片段是联合预测的，条件图像用于约束其内容和运动起点，而不是一个不可更改的已知输出帧。

**对应 Diffusers 推理关键代码：**

```python
# 条件编码（简化示意）
image_embeddings = self._encode_image(image, ...)
image_latents = self._encode_vae_image(noise_augmented_image, ...)
image_latents = image_latents.unsqueeze(1).repeat(1, num_frames, 1, 1, 1)

for t in timesteps:
    model_latents = scheduler.scale_model_input(latents, t)
    model_input = torch.cat([model_latents, image_latents], dim=2)
    pred = unet(model_input, t,
                encoder_hidden_states=image_embeddings,
                added_time_ids=added_time_ids).sample
    latents = scheduler.step(pred, t, latents).prev_sample
```

这是为了展示主要变量关系而整理的**伪代码**，省略了无条件引导（CFG）、维度处理、精度转换和不同 Scheduler 的实现差异，不能直接替代仓库源码。

#### 5.2.2 为什么同一张图像需要 CLIP 和 VAE 两路编码？

**CLIP 给“内容的全局表征”，VAE 给“空间对齐的具体外观”。** 这只是描述各自更擅长的角色，两者并不是严格的“语义/纹理二分”。

| 对比 | CLIP 图像特征 | VAE 图像潜变量 |
|---|---|---|
| 典型形状 | `(B,1,1024)` | `(B,4,h,w)` |
| 空间布局 | 已汇聚为全局 Token，不保留逐格二维坐标 | 每个 $(u,v)$ 都对应二维潜空间位置 |
| 进入 U-Net 的方法 | `encoder_hidden_states` / Cross-Attention | 在输入通道维与带噪视频拼接 |
| 提供什么信息 | 场景内容、外观和高层概念的全局约束 | 构图、具体颜色/纹理、物体位置与背景等细节 |
| 如果只留一路 | 仅用 CLIP 容易缺少精确的空间条件 | 仅用 VAE 缺少专门的全局图像表示通路 |

在标准 SVD 图生视频配置中，CLIP 条件通常只有**一个**全局图像 Token；它的 Cross-Attention 对单个 Key 的 softmax 恒为 1，所以这一支更像给中间特征广播全局条件。VAE 的 `(h,w)` 网格则为不同位置提供不同的直接输入特征。两者组合可以同时提供全局提示和局部布局条件。这是架构设计的作用解释，**不等于论文通过了“仅 CLIP / 仅 VAE”消融并证明某一路必不可少**。

特别注意**第三种不同的噪声**：$\sigma_{\mathrm{aug}}$ 是加入条件图像的轻微噪声；$\sigma$ 是扩散采样中对待生成视频施加的主要噪声水平。这两个值可能同属于 U-Net 的条件，但完全不是一个变量。CLIP 分支通常读取未经这一步噪声增强的条件图像，而 VAE 分支处理经过增强的条件图像。

#### 5.2.3 “两个 U-Net”问题的精确答案

如果比较的是**第 3 章普通 SD U-Net 图**和**第 5 章 SVD U-Net 图**：前者一次处理单张图像 Latent `(B,4,h,w)`，后者一次处理视频 Latent `(B,T,8,h,w)`，并在各尺度内部插入时间卷积/时间注意力；输出视频去噪结果 `(B,T,4,h,w)`。

如果比较的是**5.2 架构图中的“U-Net 输入”和“Spatio-Temporal U-Net”两个方框**：前者是一个 8 通道张量，不是神经网络；后者才是真正执行 Forward 的唯一 U-Net。

如果比较的是**采样流程图中的 U-Net 与内部结构图中的 U-Net**：它们是同一个模型的外部接口与内部展开，而不是两个级联模型。采样器在不同 $\sigma$ 下重复调用**同一套权重**。

### 5.3 SVD 张量尺寸
以 576×1024、14 帧视频为例：

| 数据 | 形状 |
|---|---|
| 输入 RGB 图像 | `(B,3,576,1024)` |
| CLIP 全局图像特征 | `(B,1,1024)` |
| 条件图像 VAE Latent | `(B,4,72,128)` |
| 复制到 14 帧后 | `(B,14,4,72,128)` |
| 带噪视频 Latent | `(B,14,4,72,128)` |
| U-Net 输入 | `(B,14,8,72,128)` |
| U-Net 输出 | `(B,14,4,72,128)` |
| RGB 视频 | `(B,14,3,576,1024)` |

基础 SVD 常见为 14 帧，SVD-XT 则为 25 帧。

### 5.4 SVD U-Net 内部的时空模块
原始 SD 的基础空间模块为：

$$\text{Spatial ResBlock}$$

$$\text{Spatial Transformer}$$

SVD 将其扩展成包含时间操作的结构：

{{< diagram >}}

flowchart TD

    X["输入视频中间特征"]

    X --> A["Spatial ResBlock"]

    A --> B["Temporal ResBlock / Conv"]

    B --> C["时空特征融合"]

    C --> D["Spatial Transformer<br/>空间 Self/Cross-Attention"]

    D --> E["Temporal Transformer<br/>时间注意力"]

    E --> F["时空特征融合"]

    F --> Y["输出视频特征"]

{{< /diagram >}}

实际代码中，这些操作分布在 `VideoResBlock`、`SpatialVideoTransformer` 等模块内，采用残差结构和 `AlphaBlender` 融合空间、时间分支，而不是简单地串联所有操作。

#### 5.4.1 为什么宏观 U-Net 和内部时空模块看起来“对不上”？

实际上它们描述的是**两个嵌套层级**：

- **宏观拓扑**：`Input Conv → Down Blocks → Mid Block → Up Blocks → Output Conv`，决定特征在不同空间尺度间如何流动、如何下采样/上采样以及如何通过 Skip Connection 融合。
- **微观算子**：每个适用的 Down/Mid/Up Block 里还包含若干 `VideoResBlock` 和 `SpatialVideoTransformer`，决定同一尺度的特征如何经过逐帧空间计算和跨帧时间计算。并不是所有尺度都有完全相同的注意力配置。

SVD 对图像 U-Net 的拓展不是抛弃 U 形拓扑，而是把原先各尺度内部的纯空间模块扩展为能够融合时间信息的模块。官方实现 `VideoUNet` 与 Diffusers 的 `UNetSpatioTemporalConditionModel` 都保留 Down/Mid/Up 结构。

{{< diagram >}}
flowchart LR
  I["输入 B x T x 8 x 72 x 128"] --> C["Input Conv"]
  C --> D0["Down 0<br/>320 x 72 x 128"]
  D0 --> D1["Down 1<br/>640 x 36 x 64"]
  D1 --> D2["Down 2<br/>1280 x 18 x 32"]
  D2 --> D3["Down 3<br/>1280 x 9 x 16"]
  D3 --> M["Mid Block"]
  M --> U3["Up 3"] --> U2["Up 2"] --> U1["Up 1"] --> U0["Up 0"]
  U0 --> O["Output Conv<br/>B x T x 4 x 72 x 128"]
  D0 -.->|"Skip"| U0
  D1 -.->|"Skip"| U1
  D2 -.->|"Skip"| U2
  D3 -.->|"Skip"| U3
{{< /diagram >}}

此图的 `320/640/1280/1280` 是对应尺度的主干通道数；真实 Up Block 在拼接 Skip 特征时会暂时改变输入通道数。时间轴 $T$ 在上述主要空间缩放路径中保留。不同实现对分组和某层的 Attention 使用方式有所区别。

**为什么把时间模块插入各尺度？** 浅层分辨率较高，更适合局部运动细节；深层拥有更广的空间感受野，更适合跨区域的整体结构变化。分层融合时间信息可以同时利用这些尺度，而不必把所有视频体素在最开始就做一次昂贵的全局时空注意力。

#### 5.4.2 ResBlock 到底做什么？它与 Skip Connection 的区别

普通空间 ResBlock 可简写为：

$$y = S(x) + F_{\mathrm{spatial}}(x,e_\sigma)$$

其中 $F_{\mathrm{spatial}}$ 通常包含 `GroupNorm → SiLU → Conv2D → 时间/条件嵌入注入 → GroupNorm → SiLU → Conv2D`；$S(x)$ 是恒等连接或用于对齐通道的 $1\times1$ 投影。这个**块内短残差**帮助网络学习特征修正、稳定训练。

它和宏观的 **U-Net Skip Connection** 不是一回事：后者将编码器高分辨率特征直接送到对应的上采样阶段，跨越整个网络的瓶颈。前者在单个残差块内部相加，跨度很短。

SVD 的 `VideoResBlock` 则大致做：

$$h_s=\operatorname{SpatialResBlock}(x,e_\sigma)$$


$$h_t=\operatorname{TemporalResBlock}(h_s,e_\sigma)$$


$$h_{out}=\alpha h_s+(1-\alpha)h_t$$

**时空融合并非把两路简单沿通道拼接，也不是额外预测一张视频。** 它是对空间处理后的候选特征 $h_s$ 与进一步经过时间处理后的候选特征 $h_t$ 做加权融合。实际 `AlphaBlender` 的 `alpha` 可以是可学习参数：`alpha = sigmoid(mix_factor)`；当设为 `learned_with_images` 且当前输入标记为纯图像时，`alpha=1`，优先走空间路径。这有助于兼容图像/视频混合训练和图像预训练权重。

**Temporal ResBlock 内部仍然有残差结构。** 官方视频实现使用带时间维的卷积（例如核 `(3,1,1)`，沿时间轴覆盖邻近 3 帧、空间核为 $1\times1$），而非把视频帧压成一个向量。假设中间特征为 `(B,T,320,72,128)`，空间块通常临时整理成 `(B*T,320,72,128)`；时间块整理成 `(B,320,T,72,128)`，沿时间轴卷积并把形状变回去。

{{< diagram >}}
flowchart TD
  X["同尺度输入视频特征 X"] --> S["逐帧 Spatial ResBlock<br/>(B*T,C,H,W)"]
  S --> HS["空间结果 h_s"]
  HS --> RESHAPE["Reshape<br/>(B,C,T,H,W)"]
  RESHAPE --> TR["Temporal ResBlock<br/>时间卷积与短残差"]
  TR --> HT["时间结果 h_t"]
  HS --> MIX["AlphaBlender<br/>alpha*h_s + (1-alpha)*h_t"]
  HT --> MIX
  MIX --> Y["融合输出 h_out"]
{{< /diagram >}}

#### 5.4.3 Spatial / Temporal Transformer 与 ResBlock 有什么不同？

ResBlock 主要通过卷积整合特征：空间卷积处理邻域；时间卷积处理相邻帧。Transformer 用 Attention 根据内容动态加权其他位置，因此适合更灵活的长距离交互。

`SpatialVideoTransformer` 的典型内部计算顺序是：

1. 对每一帧的 `(H,W)` 位置做 Spatial Transformer，包含空间 Self-Attention 和可能的图像条件 Cross-Attention。
2. 保存当前空间特征 $h_s$；再加**视频帧位置嵌入**，明确当前 Token 来自第 0、1、2……帧。
3. 把特征组织成 `(B*H*W,T,C)`，通过 Temporal Transformer 进行跨帧注意力；根据配置也可能有时间 Cross-Attention。
4. 使用第二个 `AlphaBlender` 将空间特征与时间特征融合，再经输出投影及残差返回。

视频帧位置嵌入 $e_{frame}(j)$ 和扩散噪声时间步嵌入 $e_{diff}(\sigma)$ **不是同一个东西**：前者表示帧序列的位置，后者表示本次 U-Net 调用要处理的噪声强度。

#### 5.4.4 如果交换 Spatial 和 Temporal 顺序，会发生什么？

这里有两类不同的“打乱”，都需要区分。

**A. 改网络算子执行顺序：先 Temporal、后 Spatial。** 这在架构上可行，并不是数学上不允许的操作；有些视频网络使用不同的时空算子排列。但一般而言：

$$F_{temp}(F_{spat}(x))\neq F_{spat}(F_{temp}(x))$$

因为真实模块中包含非线性、归一化、可学习投影、残差与条件嵌入。**不能仅仅交换两个模块的调用顺序就指望原始预训练权重保持效果。** 若改变顺序，需要重新训练或微调，并进行消融验证。在非常特殊的线性可分离操作情况下可能出现交换后等价，但不能作为实际网络默认性质。

SVD 采用空间优先有很自然的初始化优势：预训练图像模型可以继续使用原有的空间模块，再学习时间增强分支。如果换为时间先行，时间分支读到的特征分布就会变化，而且所有下游权重对输入分布的预期也会被打乱。

**B. 不改网络，只把视频帧顺序打乱，例如 `[0,1,2,3] → [0,2,1,3]`。** 这通常更严重：时间卷积原本看到的相邻帧被替换了，帧位置嵌入与真实事件顺序不再匹配，可能出现运动反复、事件逆序等错误。即使使用没有时间位置编码的纯 Self-Attention，其数学结构对于某些帧置换具有等变性，也**不等于**整个 SVD 可以任意交换时间帧：时间卷积与帧位置编码都会打破这种简单性质。

同理，任意打乱空间像素/位置后，也会破坏卷积邻域、空间几何布局。交换算子顺序、打乱时间帧顺序与更改视频播放帧率，是三种完全不同的操作。

### 5.5 SVD 中 Cross-Attention 的特殊性
这是理解 SVD 很重要的一点。

SD 1.x 的文本编码通常是：

$$E_{\mathrm{text}}\in\mathbb R^{B\times77\times768}$$

而 SVD 图生视频版使用的全局 CLIP 图像嵌入通常为：

$$E_{\mathrm{image}}\in\mathbb R^{B\times1\times1024}$$

因此，在仅使用这一个条件 Token 的 Cross-Attention 中，Key 长度为 1。

假设不存在额外注意力掩码：

$$QK^\top\in\mathbb R^{N\times1}$$

对于单个 Key：

$$\operatorname{Softmax}([s])=[1]$$

于是这个注意力头对 V 的加权结果与 Query 无关。

这意味着 SVD 的这条全局图像条件通路，并不像多 Token 文本 Cross-Attention 那样，对不同语义词做选择。

它更接近于把一份经过变换的全局图像表示送到各个空间特征位置。

不过每个位置还拥有不同的原始特征、残差以及后续网络操作，因此最终生成结果仍然可以在空间上不同。

**SVD 对图像空间布局的约束很大一部分还来自 VAE 条件 Latent 的通道拼接路径。**

### 5.6 SVD 的其他条件
SVD 还引入：

$$c_{\mathrm{aux}}= [\mathrm{fps\_id}, \mathrm{motion\_bucket\_id}, \mathrm{noise\_aug\_strength}]$$

它们分别提供帧率、粗粒度运动强度和条件图像噪声增强水平的信息。

这些数值经过嵌入网络注入 U-Net，并不是直接作为图像 Cross-Attention 的文本 Token。

此外，SVD 使用 EDM 风格的连续噪声水平及预条件化机制，对输入、输出和模型预测进行尺度处理。这里的扩散噪声时间与视频帧时间是两种不同概念。

对于 Ctrl-World，这也是理解 `_get_add_time_ids()`、噪声预条件化和 SVD 前向计算的基础。
---

#### 5.6.1 扩散噪声时间与视频帧时间为什么不是一个概念？

首先请避免把两个都叫做 `t`。更清楚的记号是：

- **视频帧索引 $j\in\{0,\ldots,T-1\}$**：描述视频中物体、相机和世界状态的变化顺序。它决定“第几帧”，与实际时间间隔（如 $1/7$ 秒）和 `fps` 有关。
- **扩散时间/噪声水平 $k$ 或 $\sigma_k$**：描述**对整段视频**当前加入了多少随机噪声，也就是“当前采样处于第几次去噪”。它是生成算法的内部迭代坐标，不是物理世界经过了几秒。
- **训练/推理时的 `fps_id`**：告诉模型视频按什么帧率对应现实动作，并不表示第几次扩散去噪。

视频潜变量应写作 $Z_{\sigma}^{(j)}$，同时有**两个索引**：一个是视频帧号 $j$，另一个是扩散噪声级 $\sigma$。

例如希望输出 **14 帧**、采用 **25 个去噪采样步**。则每一次 U-Net Forward 都接收：

$$Z_{\sigma_k}\in\mathbb R^{B\times14\times4\times72\times128}$$

第 1 次 Forward 联合去噪整段 **14 帧**；第 2 次 Forward 对更新后的同样 **14 帧**再去噪；如此执行 25 次，最后仍然只得到 **14 帧**，不会变成 350 帧。

| 问题 | 视频时间轴 | 扩散时间轴 |
|---|---|---|
| 所描述的变化 | 门从关闭到打开、人的位置移动 | Latent 从随机噪声逐步变清晰 |
| 常见索引 | $j=0,1,\ldots,13$ | $k=24,23,\ldots,0$（示意） |
| 维度 | $T=14$ | 25 次外部 Forward 调用 |
| 是否对应物理秒数 | 结合 fps 可以换算 | 不对应任何视频物理秒数 |
| 主要处理模块 | Temporal Conv / Temporal Attention | Scheduler 和噪声级条件嵌入 |

下面的二维示意可以帮助区分横轴是视频时间，纵轴是扩散过程：

```text
                 视频帧索引 j →
              j=0   j=1   j=2   ...  j=13
高噪声 σ_24    [噪]  [噪]  [噪]        [噪]
       ↓          │     │     │          │
  噪声 σ_12    [半清][半清][半清]      [半清]
       ↓          │     │     │          │
低噪声 σ_0     [清]  [清]  [清]  ...   [清]
       ↓
   完成采样    输出一个连续的 14 帧视频
```

视频时间轴用于网络内部的跨帧建模，扩散时间轴用于网络外部的反复去噪。两种时间轴在计算中相互作用：**同一次去噪需要通过 Temporal Attention 利用多个视频帧的信息**，但仍然是两个数学维度。

在 EDM 风格的 SVD 训练中，常写：

$$Z_\sigma=Z_0+\sigma\epsilon$$

其中整个视频的 $Z_0$ 包含 $T$ 帧，而 $\sigma$ 表示这次训练样本的扩散噪声水平。噪声张量 $\epsilon$ 在每个帧/位置/通道通常有独立随机分量；**所有帧使用同一个噪声水平不代表所有帧加了同一幅噪声图**。

此外，别把 **条件图像的噪声增强 $\sigma_{aug}$** 混进来。它只是为了提高条件鲁棒性，在推理中通常可固定较小数值，并在多轮扩散去噪中保持不变。SVD 至少出现三种容易混淆的量：$j$（帧号）、$\sigma$（扩散噪声）、$\sigma_{aug}$（输入条件增强）；还另外有 `fps` 表示帧率。

代码中它们出现的位置也不同：

```python
# t / sigma：外部去噪循环的当前扩散时间
for t in scheduler.timesteps:
    noise_pred = unet(..., timestep=t, ...)

# T / num_frames：一次调用联合处理多少帧
latents.shape == (B, T, 4, h, w)

# 视频帧位置：Temporal Transformer 内部的时间位置编码
frame_indices = torch.arange(T)

# fps：描述输出视频的时序间隔；作为附加条件输入
added_time_ids = [fps_id, motion_bucket_id, noise_aug_strength]
```

更具体的代码链接：[SVD 官方 `VideoResBlock` / `VideoUNet`](https://github.com/Stability-AI/generative-models/blob/main/sgm/modules/diffusionmodules/video_model.py)、[`SpatialVideoTransformer`](https://github.com/Stability-AI/generative-models/blob/main/sgm/modules/video_attention.py)、[Diffusers SVD Pipeline](https://github.com/huggingface/diffusers/blob/main/src/diffusers/pipelines/stable_video_diffusion/pipeline_stable_video_diffusion.py)，论文依据是 [SVD Appendix D.4](https://stability.ai/s/stable_video_diffusion.pdf)。

---

## 6. DiT：使用 Transformer 替代 U-Net 去噪
原始 DiT 论文：

[Scalable Diffusion Models with Transformers](https://arxiv.org/abs/2212.09748)，ICCV 2023。

官方代码：

[facebookresearch/DiT](https://github.com/facebookresearch/DiT)

DiT 的核心思想并不是修改扩散模型的数学目标，而是**使用 Transformer 来参数化去噪网络**。

原本：

$$\hat\epsilon = \operatorname{UNet}_\theta(z_t,t,c)$$

改为：

$$\boxed{ \hat\epsilon = \operatorname{DiT}_\theta(z_t,t,c) }$$

这里的 $c$ 在原始 DiT 中主要是类别标签，而不是文本 Prompt。

### 6.1 DiT 完整架构
{{< diagram >}}

flowchart TD

    X["加噪 Latent z_t<br/>B x 4 x 32 x 32"]

    X --> PATCH["Patchify<br/>Patch Size = 2"]

    PATCH --> TOK["256 个 Patch Tokens"]

    TOK --> PROJ["Linear Projection<br/>B x 256 x D"]

    PROJ --> POS["添加位置编码"]

    T["Diffusion Timestep"] --> TE["Timestep Embedding"]

    Y["Class Label"] --> YE["Label Embedding"]

    TE --> ADD["相加得到条件向量 c"]

    YE --> ADD

    POS --> BLOCK["DiT Block x N<br/>Self-Attention + MLP"]

    ADD -->|"adaLN-Zero 调制"| BLOCK

    BLOCK --> FINAL["Final Layer<br/>Linear Projection"]

    ADD --> FINAL

    FINAL --> UNPATCH["Unpatchify"]

    UNPATCH --> OUT["预测噪声与方差参数<br/>B x 8 x 32 x 32"]

{{< /diagram >}}

上图采用原始 DiT 在 256×256 图像上的典型输入配置，启用了 `learn_sigma=True`，因此输出 8 个通道，而不是只有 4 个。

### 6.2 第一步：Patchify
假设 VAE 把一张 256×256 图像压缩成：

$$z_t\in\mathbb R^{B\times4\times32\times32}$$

选择 Patch Size $p=2$。

每个 Patch 包含：

$$2\times2\times4=16$$

个数值。

Patch 数量：

$$N=\frac{32}{2}\times\frac{32}{2}=256$$

所以 Patchify 后：

$$X_{\mathrm{patch}} \in\mathbb R^{B\times256\times16}$$

经过线性投影到 Transformer 隐藏维度 $D$：

$$X_{\mathrm{token}} \in\mathbb R^{B\times256\times D}$$

如果采用 DiT-XL/2：

$$D=1152$$

模型就将 256 个图像 Patch 作为 Token 进行处理。

### 6.3 第二步：位置编码
与普通序列 Transformer 一样，Self-Attention 本身不能仅从 Token 内容知道各自的图像坐标。

因此 DiT 使用二维位置编码：

$$X_0=X_{\mathrm{token}}+E_{\mathrm{pos}}$$

原始实现采用固定的二维正弦余弦位置编码。

这样网络可以利用各个 Patch 的空间位置。

### 6.4 第三步：DiT Block
每个 DiT Block 主要包含：

1. LayerNorm

2. Multi-Head Self-Attention

3. Residual Connection

4. LayerNorm

5. Feed-Forward MLP

6. Residual Connection

与普通 ViT 很接近。

但 DiT 还需要处理扩散时间步和条件，因此在标准 Transformer Block 上增加了条件调制。

### 6.5 Self-Attention 如何实现图像去噪？
输入：

$$X\in\mathbb R^{B\times256\times D}$$

对于每个 Transformer Block：

$$Q=XW_Q,\quad K=XW_K,\quad V=XW_V$$

所有 Patch 可以相互计算注意力：

$$A\in\mathbb R^{B\times256\times256}$$

因此，每个图像 Patch 都能读取其他 Patch 的特征。

例如，一个 Patch 可能只包含猫耳朵的一部分，但它可以通过 Attention 获取图像中猫头、猫身体及背景的相关信息。

经过多个 Transformer Block，网络学习到适合噪声预测的特征表示。

**但要注意，DiT 并不是一个已经知道图像里有什么物体的语义识别器，而是在扩散训练目标下学习如何通过 Token 交互预测噪声。**

### 6.6 第四步：adaLN-Zero 如何注入条件？
这是原始 DiT 很重要的创新设计。

扩散网络需要知道：

- 当前噪声时间步 $t$

- 目标类别 $y$

原始 DiT 将两者的嵌入相加：

$$c=E_t(t)+E_y(y)$$

再通过一个 MLP，预测各个 Transformer Block 所需要的条件调制参数。

普通 LayerNorm 可以写成：

$$\operatorname{LN}(x) = \frac{x-\mu(x)} {\sqrt{\operatorname{Var}(x)+\epsilon}}$$

adaLN 在归一化后的结果上使用条件相关的缩放和平移：

$$\boxed{ \operatorname{adaLN}(x,c) = (1+\gamma(c))\odot\operatorname{LN}(x) +\beta(c) }$$

也就是说，不同的时间步和类别条件，可以让 Transformer 使用不同的特征缩放与偏移。

adaLN-Zero 进一步增加残差门控。

{{< diagram >}}

flowchart TD

    C["条件向量 c<br/>timestep + class"]

    C --> M["Modulation MLP"]

    M --> P["生成 6 组参数<br/>shift / scale / gate x 2"]

    X["输入 Token X"] --> N1["LayerNorm"]

    P --> N1

    N1 --> A["Multi-Head Self-Attention"]

    A --> G1["Gate 1"]

    X --> R1["Residual Add"]

    G1 --> R1

    R1 --> N2["LayerNorm"]

    P --> N2

    N2 --> FF["Feed-Forward MLP"]

    FF --> G2["Gate 2"]

    R1 --> R2["Residual Add"]

    G2 --> R2

    R2 --> OUT["输出 Token"]

{{< /diagram >}}

用数学表达：

$$h=x+\alpha_1(c)\odot \operatorname{MSA} \left( (1+\gamma_1(c))\odot\operatorname{LN}(x) +\beta_1(c) \right)$$

$$x'=h+\alpha_2(c)\odot \operatorname{MLP} \left( (1+\gamma_2(c))\odot\operatorname{LN}(h) +\beta_2(c) \right)$$

其中 $\alpha_1,\alpha_2$ 是门控向量。

Zero 的含义是：调制 MLP 的输出层进行零初始化，使初始状态下：

$$\alpha_1=\alpha_2=0$$

因此：

$$x'=x$$

整个 DiT Block 在初始化时近似恒等映射，能够从较稳定的初始状态开始训练。

相比单纯添加类别 Token 或 Cross-Attention，原始 DiT 论文实验中的 adaLN-Zero 获得了更好的生成质量与计算效率。

但是，这个结论建立在论文测试的类别条件 ImageNet 设置上，不能直接推广为“adaLN-Zero 总是比文本 Cross-Attention 更好”。

### 6.7 第五步：输出预测噪声
最后，DiT 使用线性层将各个 Patch Token 映射回对应的潜空间 Patch。

例如，对于 Patch Size 为 2、输入通道为 4、同时预测噪声和方差参数的模型，每个 Token 的输出维度为：

$$2\times2\times8=32$$

所以：

$$(B,256,D)\rightarrow(B,256,32)$$

再执行 Unpatchify：

$$(B,256,32) \rightarrow (B,8,32,32)$$

其中前 4 个通道用于噪声预测，另外 4 个通道用于学习的方差相关参数。

如果不启用方差预测，输出通道就可以与输入一样为 4。

最后仍然通过扩散采样器更新 Latent，再使用 VAE Decoder 恢复图像。

因此 DiT 与 U-Net 在完整生成流水线中的位置是相同的。
---
## 7. U-Net 和 DiT 的主要区别
### 7.1 架构对比
| 维度 | U-Net 去噪模型 | DiT 去噪模型 |
|---|---|---|
| 核心骨干 | 卷积、残差块和注意力 | Transformer Block |
| 输入表示 | 二维潜空间特征图 | Patch Tokens |
| 特征尺度 | 多尺度，下采样与上采样 | 原始 DiT 主要保持固定 Token 网格 |
| 局部信息 | 卷积直接提供局部归纳偏置 | 依赖 Patch Embedding 与学习 |
| 全局信息 | 深层特征与注意力 | Self-Attention 直接交互 |
| 条件注入 | 时间步嵌入、Cross-Attention 等 | 原始 DiT 主要为 adaLN-Zero |
| 输出 | 噪声或其他去噪目标 | 噪声或其他去噪目标 |
| 代表模型 | SD 1.x/2.x、SDXL、SVD | DiT、SD3 的 Transformer 路线 |

### 7.2 U-Net 的主要优势
**优势一：图像结构先验强。**

卷积天然具有局部性和参数共享特性，通常适合图像这样的网格数据。

**优势二：多尺度结构适合图像重建。**

高分辨率浅层特征、低分辨率深层特征能够配合处理局部细节与大范围上下文。

**优势三：在有限训练资源下容易利用已有预训练权重。**

例如可以直接基于 SVD U-Net 微调视频模型，避免重新训练一个庞大的视频 Transformer。

但这些优势并不意味着 U-Net 在所有任务下都更省显存或具有更好的收敛速度。

### 7.3 U-Net 的局限
**局限一：架构较复杂。**

不同分辨率的 Down/Up Blocks、卷积、Skip Connections 和 Attention 交织在一起，扩展时需要考虑多个尺度的设计。

**局限二：跨长距离的信息交互不完全统一。**

卷积主要处理局部结构，远距离关联需要依靠较深层网络或注意力。

**局限三：多模态及大规模模型扩展需要专门设计。**

这并不是说 U-Net 不能扩展，而是 Transformer 提供了更统一的 Token 处理框架。

### 7.4 DiT 的主要优势
**优势一：全局特征交互更加直接。**

在原始全局 Self-Attention 中，每个 Patch Token 都可以与所有其他 Patch Token 交互。

**优势二：架构统一。**

可以通过 Transformer 深度、宽度、头数、Patch 大小等参数调整模型规模。

**优势三：大规模模型训练具有良好的可扩展性。**

原始 DiT 论文展示了较强的规模扩展趋势：

模型计算量增大，FID 等生成质量指标通常得到改善。

**优势四：容易发展出不同的多模态与时空 Token 架构。**

例如可以把图像、视频、文本、动作或状态编码成不同 Token，再设计其交互方式。

但这里的“容易”主要是从架构表达能力和统一性角度而言，并不意味着计算成本一定更低。

### 7.5 DiT 的局限
**局限一：全局 Attention 的计算与显存开销。**

假设 Token 数量是 $N$，标准 Self-Attention 的注意力交互复杂度与：

$$O(N^2)$$

相关。

对图像：

$$N=\frac{HW}{p^2}$$

对于视频，如果把所有时空 Patch 展平成同一序列：

$$N=\frac{THW}{p^2}$$

当时间长度、空间分辨率增加时，完整时空 Attention 的成本可能迅速增长。

因此现代视频 Transformer 经常使用分解式、窗口式、稀疏式或其他更高效的注意力结构，而不总是直接进行全局时空 Attention。

**局限二：对图像局部性没有 U-Net 那样强的内置归纳偏置。**

这种灵活性在大规模数据下可能成为优势，但在有限数据场景下，训练效果需要具体比较。

**局限三：并不天然减少采样步数。**

DiT 是网络骨干；DDPM、DDIM、EDM、Flow Matching、Consistency Model 等是噪声过程、训练目标或采样范式中的不同设计。

一个模型需要多少步生成，并不能单纯根据它使用 U-Net 还是 Transformer 来判断。

### 7.6 简化决策表
| 场景 | 优先考虑 | 原因 |
|---|---|---|
| 基于已有 SVD 做小规模微调 | U-Net | 可直接继承已有视频预训练权重 |
| 训练资源有限、数据较少 | 先考虑预训练 U-Net | 复用权重和图像归纳偏置通常更实际 |
| 大规模从头训练生成骨干 | DiT 值得优先研究 | 架构统一，规模扩展表现良好 |
| 长视频、大分辨率 | 需特别设计高效注意力 | 不能直接使用不受约束的全局时空 Attention |
| 动作、状态、图像联合生成 | Transformer 具有吸引力 | 不同模态可以统一成 Token |
| 在现有 Ctrl-World 上快速验证研究假设 | 保留 SVD U-Net | 降低实验成本和不必要的结构改动 |

需要特别强调，这张表表达的是研究与工程决策倾向，不是对两个架构绝对性能的排序。
---
## 8. SD3 的 MMDiT 与原始 DiT 有什么不同？
这一点不能混淆。

**原始 DiT 是类别条件图像生成模型；SD3 的 MMDiT 则针对文本与图像的联合建模进行了新的设计。**

原始 DiT 的主要条件注入方式是：

$$c=E_t(t)+E_y(y)$$

然后通过 adaLN-Zero 调制网络。

对于复杂文本：

**A red ball on a wooden table.**

仅通过一个汇总向量可能不能充分表达多个文本 Token 与多个图像区域之间的细粒度关系。

因此，现代文生图 DiT 可以使用 Cross-Attention 或多模态联合注意力。

SD3 采用 MMDiT：

- 文本 Token 和图像 Token 使用不同的特征投影权重。

- 两种模态的 Token 在 Attention 操作中进行联合交互。

- 文本与图像特征可以双向交换信息。

概念化表示：

$$Q=[Q_{\mathrm{image}};Q_{\mathrm{text}}]$$

$$K=[K_{\mathrm{image}};K_{\mathrm{text}}]$$

$$V=[V_{\mathrm{image}};V_{\mathrm{text}}]$$

随后：

$$Y=\operatorname{Attention}(Q,K,V)$$

并分别更新图像和文本分支特征。

{{< diagram >}}

flowchart TD

    I["图像 Latent Patches"] --> IE["Image Token Embedding"]

    T["文本 Prompt"] --> TE["Text Encoder"]

    TE --> TT["Text Token Embedding"]

    IE --> IP["图像模态投影"]

    TT --> TP["文本模态投影"]

    IP --> JOIN["Joint Multi-Modal Attention"]

    TP --> JOIN

    JOIN --> IM["更新 Image Tokens"]

    JOIN --> TM["更新 Text Tokens"]

    IM --> NEXT["后续 MMDiT Blocks"]

    TM --> NEXT

    NEXT --> OUT["生成目标预测"]

{{< /diagram >}}

同时要区分两种改动：

1. **DiT / MMDiT：改变去噪网络架构。**

2. **Rectified Flow / Flow Matching：改变生成路径及训练目标。**

两者可以结合，但并不是同一个概念。
---
## 9. 对视频世界模型与 Ctrl-World 的启发
最后把这些网络机制与视频世界模型联系起来。

SVD 的生成过程可以简化为：

$$p_\theta(x_{1:T}\mid I_0,c)$$

它通过时空 U-Net 建模视频帧之间的关联。

Ctrl-World 在此基础上增加机器人控制条件，使模型能够根据初始观测和动作预测未来视频。

但是：

**无论使用 U-Net 还是 DiT，都不能仅凭骨干架构保证物理状态一致性、长期记忆或正确的动作执行结果。**

原因在于：

- Attention 建立特征之间的联系。

- 生成模型学习训练分布中的变化规律。

- 但显式状态变量、状态更新规则和长期记忆并不会自动出现。

例如机器人开锁任务，需要理解：

$$s_{t+1}=f(s_t,a_t)$$

其中 $s_t$ 应包含对预测有用的世界状态，如锁的状态、门的位置、机器人姿态等。

如果使用动态记忆，可以设想：

$$m_{t+1}=U(m_t,o_t,a_t)$$

$$\hat x_{t+1:t+H} = G(o_t,m_t,a_{t:t+H})$$

其中：

- $m_t$：历史状态记忆

- $o_t$：当前观测

- $a_t$：机器人动作

- $U$：记忆更新模块

- $G$：视频生成或预测模块

而 Attention 可以作为读取记忆的一种机制：

$$Q=W_Qh_{\mathrm{current}}$$

$$K=W_Km_t,\quad V=W_Vm_t$$

$$h'=\operatorname{CrossAttn}(Q,K,V)$$

但是即使引入这种 Cross-Attention，也仍需解决记忆中保存什么、如何更新，以及如何将记忆约束到未来视频预测等问题。

因此，对实际研究来说，以下三个层次需要分开设计：

1. **生成骨干**：U-Net / DiT，处理带噪特征并预测生成目标。

2. **条件融合**：Cross-Attention、adaLN 或其他机制，决定如何读取动作和状态条件。

3. **世界状态建模**：显式或隐式记忆、状态更新、动力学预测与一致性约束。

这三个部分可以组合，但并不互相替代。
---
## 10. 常见误区总结
| 常见理解 | 更准确的说法 |
|---|---|
| Cross-Attention 用于直接生成图像 | 它负责向中间特征注入条件，完整去噪由整个网络完成 |
| U-Net 先生成图像特征，再单独执行 Cross-Attention | Cross-Attention 嵌在 U-Net 的多个内部层中 |
| DiT 不需要特征提取 | DiT 通过 Patch Embedding、Attention 和 MLP 学习特征 |
| DiT 就是把 U-Net 卷积全部替换为 Cross-Attention | 原始 DiT 主要使用 Self-Attention 和 adaLN-Zero |
| DiT 一定比 U-Net 快 | 速度取决于模型规模、Token 数、算子和硬件 |
| DiT 一定比 U-Net 生成效果好 | 必须在匹配数据、模型规模、算力和采样设置下比较 |
| Temporal Attention 能保证物理一致性 | 它只能提供特征交互能力，不保证动力学正确 |
| SVD 的图像 Cross-Attention 与 SD 文本 Cross-Attention 完全相同 | SVD 图像条件常使用单个全局 CLIP Token，作用不同 |
| DiT 必须使用 DDPM | DiT 是网络骨干，可与不同生成过程和训练目标结合 |
| SD3 就是原始 DiT 加上文本 Cross-Attention | SD3 使用专门设计的 MMDiT 与 Rectified Flow |
---
## 11. 推荐阅读顺序与代码
建议按以下顺序阅读论文及实现：

1. **Latent Diffusion Models**：理解潜空间、U-Net、Cross-Attention。

   - [论文](https://arxiv.org/abs/2112.10752)

   - [代码](https://github.com/CompVis/latent-diffusion)

2. **Align Your Latents / Video LDM**：理解如何从图像网络添加时间模块。

   - [论文](https://arxiv.org/abs/2304.08818)

3. **Stable Video Diffusion**：理解视频训练策略、双路图像条件和时空 U-Net。

   - [论文](https://arxiv.org/abs/2311.15127)

   - [官方 SVD 配置](https://github.com/Stability-AI/generative-models/blob/main/configs/inference/svd.yaml)

4. **Scalable Diffusion Models with Transformers**：理解 Patchify、DiT Block、adaLN-Zero 及 Transformer 去噪。

   - [论文](https://arxiv.org/abs/2212.09748)

   - [官方 DiT 源码](https://github.com/facebookresearch/DiT/blob/main/models.py)

5. **Stable Diffusion 3 / MMDiT**：理解现代文本、图像联合 Token 注意力与 Flow Matching。

   - [论文](https://arxiv.org/abs/2403.03206)

6. **Ctrl-World**：理解如何将机器人动作控制注入 SVD 视频生成网络。

   - [项目代码](https://github.com/Robert-gyj/Ctrl-World)

## 12. 总结
整条技术路线可以归结为三个问题。

**第一：在哪里生成？**

LDM 通过 VAE 把高维图像压缩到低维潜空间，在潜空间中进行扩散建模。

**第二：使用什么网络生成？**

早期 Stable Diffusion 使用多尺度 U-Net；SVD 在此基础上增加时间建模；DiT 则使用 Transformer 直接处理潜变量 Patch Token。

**第三：如何让生成受条件控制？**

经典 SD 使用文本 Cross-Attention；SVD 使用图像特征、VAE 潜变量及附加时间条件；原始 DiT 使用 adaLN-Zero 注入类别及扩散时间步；SD3 进一步采用多模态联合注意力。

最重要的结论是：

> **扩散模型定义学习什么生成过程；U-Net 和 DiT 决定如何参数化去噪函数；Attention 和条件调制决定如何交换与注入信息。**

> 对视频世界模型而言，这些机制提供了生成和条件建模能力，但物理状态演化、长期记忆和交互一致性仍需要专门研究。

