# World Memory 系列批量配图补丁（WM 01–27，排除 WM 04 RELIC）

## 适用范围和预期结果

- 扫描 Hugo 博客仓库 `content/post/world_memory/` 下的 **26 篇文章**：WM 01–03、WM 05–27；**跳过 WM 04**，因为 RELIC 已有独立脚本。
- **24 篇论文精读**：每篇*最多*三张原论文配图（方法总览、关键技术机制、实验对比），总上限 72 张。来源首先选 [arXiv HTML](https://arxiv.org/) 中实际存在的原论文 Figure（含编号和 caption）；如原文没有可用 HTML 图，则从 arXiv 原论文 PDF 依据真正的 `Figure N:` 图注裁剪。只有语义匹配达到阈值才插，**不保证每篇都有 3 张**。
- **WM 01 / WM 17 两篇综述**：各添加两张*原创 SVG 概念图*，不是论文原图；总计 4 张。
- 最多**76 张图**。实际添加张数取决于论文是否可下载、图注可解析、图像能否读取、章节锚点能否找到。
- 在相应 `index.md` 对应章节插图，配中文阅读重点、检测到的真实图编号、原论文 caption 摘录、论文来源链接，不删除原有正文。

**重要：这是一套可审计的半自动系统，而不是 24 篇论文逐幅人工核验的配图集。** 自动匹配虽能减少手工劳动，但相邻概念可能造成配图不够贴切，部分 PDF 双栏版式可能裁剪不完整。务必在发布前打开网站逐张检查。审计报告会列出实际选取了哪张原论文图。

## 文件组成

| 文件 | 用途 |
|---|---|
| `augment_world_memory_series.py` | 批量修改主程序，Python 3.10+ |
| `world_memory_figures.json` | 24 篇论文清单（arXiv ID、每篇关注点、图注检索词、中文读图提示和少量章节定制） |
| `requirements-wmfigs.txt` | Python 依赖 |
| `test_wmfigs.py` | 全本地的模拟测试，不下载论文；测试插入、幂等、撤销 |

## 1. 准备

将 ZIP 解压，将其中这四个文件放在博客仓库**根目录**（与 `content/` 平级）。macOS 终端：

```bash
cd /你的博客仓库路径
python3 -m pip install -r requirements-wmfigs.txt
```

**建议先创建 Git 分支并确认当前没有未提交的改动**：

```bash
git checkout -b docs/world-memory-figures
git status --short
```

## 2. 预检查（不联网、不写文件）

```bash
python3 augment_world_memory_series.py --check
```

会逐篇显示目标章节（如 §3 方法、§4 机制、§6 实验）及论文来源，不会下载或修改图片。文章目录缺失会跳过。

## 3. 正式批量修改

```bash
python3 augment_world_memory_series.py --write
```

程序会：

1. 从每篇原论文的 arXiv HTML 中解析 `Figure N` 与图片地址；无可提取原图时 fallback 到 PDF；
2. 用每篇 JSON 中的关键词和通用分段语义匹配，选定不重复的配图；
3. 将图片本地化到对应 `WM_XX_slug/images/wmfig_*.png`；
4. 按章节在 `index.md` 中插入 `<!-- WMFIGS:BEGIN ... -->` 到 `<!-- WMFIGS:END ... -->` 的独立图片块；
5. 写 Markdown 前备份原文到 `~/.cache/world-memory-figures/backups/...`；
6. 输出 `~/.cache/world-memory-figures/last_run.json`（每张图的原始英文 caption、来源、得分及图片路径）。

下载时需要网络；整套 24 篇论文可能较大（许多 PDF）。遇到缺图只跳过，不会给文章插错误论文的图。论文与版权元数据需你自行复核。

### 只处理指定文章（建议第一次先这样做）

```bash
python3 augment_world_memory_series.py --write --only WM_02_vmem,WM_03_memory_forcing,WM_05_worldplay
```

## 4. 使用已下载的论文 PDF（离线执行）

适合你之前下载了整批原论文 PDF 的情况。把文件按 arXiv ID 命名，例如 `2506.18903.pdf`、`2508.19236.pdf`，放到同一个文件夹。也支持 `2506.18903v1.pdf` 这种命名。

```bash
python3 augment_world_memory_series.py \
    --write --offline \
    --pdf-dir "/path/to/papers"
```

离线时跳过网络调用。未找到 PDF 的文章会跳过。如果设置了 `--pdf-dir` 且找到同 ID 文件，优先使用本地 PDF（不先请求 HTML）。**注意：PDF 图裁剪通常不如 HTML 原图完整，双栏排版需要重点检查。**

## 5. 检查、回滚与重复运行

```bash
# 运行前后核查内容：
git diff --check
git diff --stat
hugo server

# 重新运行不会重复给同一个章节配图：
python3 augment_world_memory_series.py --write

# 撤销本程序增加的所有 Markdown 图片块，保留本地资源文件：
python3 augment_world_memory_series.py --undo

# 确定不再需要生成的图片时，附带删除本工具文件名 wmfig_ 开头的图片：
python3 augment_world_memory_series.py --undo --delete-images
```

只撤销 `WMFIGS` 明确标记的块，不会删除其他图片或段落；**WM 04 不受影响**。另外，任何一次操作前原文都有单独备份在缓存目录。

## 6. 定制图的选择（重点）

`world_memory_figures.json` 中每篇包含：

```json
{
  "slug": "WM_23_memoryvla",
  "arxiv": "2508.19236",
  "focus": "perceptual-cognitive memory bank",
  "readings": {
    "overview": "认清感知记忆、认知记忆、动作策略三条信息流。",
    "mechanism": "观察两种 memory bank 怎样编码、检索、门控融合与整合。",
    "result": "特别关注长时程任务和双流/单流消融。"
  },
  "terms": {"mechanism": ["perceptual", "cognitive", "memory bank", "retriev", "fusion"]}
}
```

可自行增删 `terms` 关键词、修改 `readings`。例如针对某篇把关键机制限定为 `temporal reframing`，调低其他不相关词权重；若希望修改配图位置，加入：

```json
"anchors": {"mechanism": "^### 4\\.2\\b"}
```

默认安排是：方法总览→§3；关键机制→§4；实验对比→§6。找不到时有部分回退；脚本**不会**把图片插进 LaTeX 数学块或 Markdown 表格内部。如现有图片块已生成，需先 `--undo --only WM_XX_slug` 再调整 JSON 后重做；或手工修改已标记图块。

## 7. 关于版权与学术准确性

- 所有原论文图片都明确指向原论文图号和来源。**引用来源不自动等于获得转载许可**。arXiv 的公开可访问性不能替代对图片授权、论文许可证（如 CC BY）和第三方素材版权的核查。公开发表前请核实对应论文或项目图片的转载条件。
- 自动识别的图号、caption 和所在章节**不保证完全正确**；特别是 PDF fallback 会按照图注坐标自动裁剪，可能包括相邻文字或漏掉分图。根据 `last_run.json` 的真实图号人工复核。
- 这里使用图注的短摘录为定位依据，不对论文结论本身做额外未经核实的断言，也不会把 toy 图冒充论文原图。
- WM 01 和 WM 17 的 SVG 明确标为自制示意，避免错误归属。
- 原有 RELIC 专用配图脚本 `augment_relic_figures.py` 不被覆盖。可独立使用。

## 8. 离线测试

```bash
python3 test_wmfigs.py
```

会临时创建一份伪博客及测试 PDF，模拟一键加图、二次运行幂等和 `--undo`，不访问 GitHub/arXiv，也不碰你的实际项目文件。
