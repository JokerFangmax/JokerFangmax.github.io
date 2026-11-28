#!/usr/bin/env python3
"""为 Hugo 博客 WM_04_relic 插入带出处与阅读引导的 RELIC 论文原图。

在博客仓库根目录执行：
    python3 augment_relic_figures.py --check   # 只检查，不改文件
    python3 augment_relic_figures.py --write   # 应用修改（引用论文在线图片）
    python3 augment_relic_figures.py --write --local-images  # 下载论文原图并引用本地图片

默认使用官方项目/论文 arXiv HTML 的远程原图链接；加 --local-images 会在你本机下载原论文图到 Hugo 页面资源目录。
"""

from __future__ import annotations

import argparse
import difflib
from pathlib import Path
import sys
import urllib.request

RELATIVE_PATH = Path("content/post/world_memory/WM_04_relic/index.md")
MARKERS = [
    "https://arxiv.org/html/2512.04040v1/exp_mem_comparisons.png",
    "https://relic-worldmodel.github.io/figures/overview.png",
    "https://arxiv.org/html/2512.04040v1/model_pipeline.png",
    "https://arxiv.org/html/2512.04040v1/ode_crop.png",
    "https://arxiv.org/html/2512.04040v1/data_pipeline.png",
]
LOCAL_ASSET_NAMES = [
    "relic_fig09_memory.png",
    "relic_fig06_overview.png",
    "relic_fig04_action_pose.png",
    "relic_fig05_hybrid_forcing.png",
    "relic_fig03_dataset.png",
]
LOCAL_MARKERS = ["images/" + name for name in LOCAL_ASSET_NAMES]

# 每个锚点只出现一次才写入，防止写到不相关的段落或重复配图。
INSERTS = [
    (
        "论文开篇一句话点破矛盾的根源：",
        """![RELIC 原论文 Fig. 9：三种模型回访同一场景时的内容保持对比](https://arxiv.org/html/2512.04040v1/exp_mem_comparisons.png)

*图 1｜**为什么需要长程空间记忆？** 原论文 Fig. 9（从上到下：RELIC、Hunyuan-GameCraft、Matrix-Game-2.0）展示了相同场景下的重访对比。留意黄色虚线框标出的长椅：RELIC 在镜头转开后仍能恢复它，其他方法出现物体遗忘或画面偏离。**这是一组定性示例，不是总体记忆准确率的统计。** 来源：[RELIC 论文 Fig. 9](https://arxiv.org/html/2512.04040v1#S5.F9)。*

""",
    ),
    (
        "学生的记忆结构（§4.2 展开）：",
        """![RELIC 官方架构总图：压缩记忆、20 秒教师蒸馏与分块重放反向传播](https://relic-worldmodel.github.io/figures/overview.png)

*图 2｜**RELIC 方法总览，原论文 Fig. 6。** 建议按「下方 → 中间 → 上方」读：下方的 KV cache 把较早历史存成压缩记忆、最近帧保留完整分辨率；中间先让学生无梯度生成整段，再用教师和 critic 得到分数差；上方每次只对一小块重跑可导前向并累积梯度。**压缩缓存解决推理期记忆预算，replayed back-propagation 解决训练期计算图显存**，是两项不同的技术。来源：[RELIC 官方项目页](https://relic-worldmodel.github.io/)及[论文 Fig. 6](https://arxiv.org/html/2512.04040v1#S4.F6)。*

""",
    ),
    (
        "**注入位置是本节的题眼**",
        """![RELIC 原论文 Fig. 4：相对动作与绝对相机位姿在 DiT 中的两条注入路径](https://arxiv.org/html/2512.04040v1/model_pipeline.png)

*图 3｜**动作控制和空间检索为什么分两条路？** 原论文 Fig. 4。先看图右侧 DiT Block：Camera Encoder 的输出进入自注意力的 **Q / K**（使注意力匹配具有位姿信息），Action Encoder 的输出在**自注意力之后**加到特征上（控制下一步怎么运动）。不要把「位姿辅助注意力检索」误读成「根据位姿直接查询外部 3D 地图」。来源：[RELIC 论文 Fig. 4](https://arxiv.org/html/2512.04040v1#S4.F4)。*

""",
    ),
    (
        "<details>\n<summary><b>ODE 初始化：teacher forcing 与 diffusion forcing 为什么各用一半",
        """![RELIC 原论文 Fig. 5：混合 Teacher Forcing 和 Diffusion Forcing 的 ODE 初始化](https://arxiv.org/html/2512.04040v1/ode_crop.png)

*图 4｜**混合 forcing 究竟怎么混？** 原论文 Fig. 5。左侧：教师提供 ODE 轨迹作为回归目标；右侧：因果注意力掩码里，**白色是干净压缩的历史记忆、绿色是带噪未压缩的近期块、灰色是不可见位置**。这一步是 **self-forcing / DMD 蒸馏之前的学生初始化**，不要和图 2 的 replayed back-propagation 混淆。来源：[RELIC 论文 Fig. 5](https://arxiv.org/html/2512.04040v1#S4.F5)。*

""",
    ),
    (
        "数据设计的三个针对性（对照真实数据集的三个缺陷）：",
        """![RELIC 原论文 Fig. 3：UE 场景渲染、轨迹过滤、动作标注与时间反转增广](https://arxiv.org/html/2512.04040v1/data_pipeline.png)

*图 5｜**长程重访能力为什么首先是数据问题？** 原论文 Fig. 3。从左到右是 UE 场景及相机轨迹采集 → 运动/视角/曝光/渲染过滤 → 位姿、动作和文本标注 → 动作重平衡与 time-reverse 增广。尤其看**右下角前进后倒放的轨迹**：这会让同一处场景在一个训练样本里被再次看到，显式提供记忆召回的监督。来源：[RELIC 论文 Fig. 3](https://arxiv.org/html/2512.04040v1#S3.F3)。*

""",
    ),
]


def augment(original: str) -> str:
    # 支持重跑：如果五张图已经全部在文中就不再插图。
    existing = [(remote in original) or (local in original) for remote, local in zip(MARKERS, LOCAL_MARKERS)]
    if all(existing):
        return original
    if any(existing):
        raise ValueError("文档中只检测到部分新增图片，可能被人工修改过；请手动检查再重试，避免重复插入。")
    modified = original
    for anchor, block in INSERTS:
        n = modified.count(anchor)
        if n != 1:
            raise ValueError(f"锚点匹配次数应为 1，实际为 {n}：{anchor[:100]}")
        modified = modified.replace(anchor, block + anchor, 1)
    if sum(url in modified for url in MARKERS) != 5:
        raise RuntimeError("图片链接插入数量检查失败")
    return modified



def localize_markdown(markdown: str) -> str:
    for remote, local in zip(MARKERS, LOCAL_MARKERS):
        markdown = markdown.replace(remote, local)
    return markdown


def download_figures(image_dir: Path) -> None:
    """在用户本机有网环境下载原图；全部成功后再由调用者写入 Markdown。"""
    image_dir.mkdir(parents=True, exist_ok=True)
    for url, filename in zip(MARKERS, LOCAL_ASSET_NAMES):
        dest = image_dir / filename
        if dest.exists() and dest.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n":
            continue
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; academic-reading/1.0)",
                "Referer": "https://arxiv.org/html/2512.04040v1",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = resp.read()
        except Exception as exc:
            raise OSError(f"{url} -> {exc}") from exc
        if not data.startswith(b"\x89PNG\r\n\x1a\n") or len(data) < 2000:
            raise ValueError(f"论文图片并非有效 PNG：{url}")
        dest.write_bytes(data)
        print(f"已保存原论文图：{dest} ({len(data)} bytes)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="博客仓库根目录，默认当前目录")
    parser.add_argument("--local-images", action="store_true", help="--write 时下载 5 张论文原图至页面 images/ 目录，并改用本地相对路径")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="只校验并打印变更概况")
    mode.add_argument("--write", action="store_true", help="将修改写入 Markdown 文件")
    args = parser.parse_args()

    path = (Path(args.repo).resolve() / RELATIVE_PATH)
    if not path.is_file():
        print(f"找不到博客：{path}\n请切换到项目根目录执行，或指定 --repo /path/to/repo", file=sys.stderr)
        return 2
    original = path.read_text(encoding="utf-8")
    try:
        modified = augment(original)
    except ValueError as exc:
        print(f"停止修改：{exc}", file=sys.stderr)
        return 3
    if args.local_images:
        modified = localize_markdown(modified)
    if modified == original:
        print("博客已经包含全部 5 张图，文件无需修改。")
        return 0

    changes = list(difflib.unified_diff(
        original.splitlines(keepends=True), modified.splitlines(keepends=True),
        fromfile=str(RELATIVE_PATH), tofile=str(RELATIVE_PATH), n=2,
    ))
    print(f"确认锚点全部匹配：将在 {RELATIVE_PATH} 插入 5 张原论文图片、中文图注及阅读引导。")
    print(f"预计新增 {modified.count(chr(10)) - original.count(chr(10))} 行，不删改原文。")
    if args.check:
        print("\n".join([line.strip() for line in changes if line.startswith("@@")]))
        print("当前为 --check，尚未写入。")
    else:
        if args.local_images:
            try:
                download_figures(path.parent / "images")
            except (OSError, ValueError) as exc:
                print(f"无法下载论文图片，Markdown 未修改：{exc}", file=sys.stderr)
                print("可以去掉 --local-images 重试，先使用论文官方网站的图片链接。", file=sys.stderr)
                return 4
        path.write_text(modified, encoding="utf-8")
        print("已写入。请执行 git diff --check 和 git diff 查看改动，再运行 Hugo 本地预览。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
