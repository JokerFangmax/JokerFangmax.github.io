#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为 WM 01–27（不含已单独处理的 WM 04）批量补充论文图与中文阅读引导。

依赖: pip install requests beautifulsoup4 pillow pymupdf
使用: python augment_world_memory_series.py --repo /path/to/site --check
      python augment_world_memory_series.py --repo /path/to/site --write
      python augment_world_memory_series.py --repo /path/to/site --write --only WM_02_vmem,WM_23_memoryvla
      python augment_world_memory_series.py --repo /path/to/site --undo

默认只从论文原始 HTML/PDF 拿图，匹配不到可靠图就跳过，绝不以相似论文图代替。
WM 01/17 无对应论文，插入作者自绘 SVG 概念图。
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from urllib.parse import urljoin

BEGIN = '<!-- WMFIGS:BEGIN '
END = '<!-- WMFIGS:END '
BLOCK_RE = re.compile(r'\n?<!-- WMFIGS:BEGIN ([a-z]+) -->\n.*?<!-- WMFIGS:END \1 -->\n?', re.S)
SLOT_ORDER = ("overview", "mechanism", "result")
SLOT_META = {
    "overview": {"title": "论文方法总览", "keywords": ["overview", "framework", "approach", "architecture", "pipeline", "system", "model", "method", "proposed", "design"], "prefer": (1, 2, 3), "threshold": 2.5},
    "mechanism": {"title": "关键技术机制", "keywords": ["architecture", "module", "model", "memory", "detail", "mechanism", "design", "retrieval", "training"], "prefer": (2, 3, 4, 5), "threshold": 3.3},
    "result": {"title": "实验现象与对比", "keywords": ["qualitative", "comparison", "evaluation", "ablation", "results", "visual", "bench", "quantitative", "performance", "example"], "prefer": (3, 4, 5, 6, 7, 8), "threshold": 3.0},
}
HEAD_DEFAULT = {"overview": r'^##\s+3\.', "mechanism": r'^##\s+4\.', "result": r'^##\s+6\.'}
FIG_RE = re.compile(r'^\s*(?:Figure|Fig\.?|FIGURE)\s*([0-9]{1,2})\s*[:.\-–]', re.I)
USER_AGENT = "WM-ResearchBlog/1.0 (+academic figure excerpt; reference to original paper)"


@dataclass
class Figure:
    label: str
    caption: str
    number: int | None
    origin: str                 # arxiv HTML or paper PDF URL
    format: str                 # html or pdf
    image_urls: tuple[str, ...] = ()
    pdf_page: int = -1
    pdf_box: tuple[float, float, float, float] = ()
    score: float = 0.0


class SourceError(RuntimeError):
    pass


def required_deps():
    try:
        import requests
        from bs4 import BeautifulSoup
        from PIL import Image, ImageOps, ImageDraw
        import fitz
    except ImportError as exc:
        raise SourceError("缺少依赖。执行 pip install -r requirements-wmfigs.txt") from exc
    return requests, BeautifulSoup, Image, ImageOps, ImageDraw, fitz


def clean(s: str) -> str:
    return re.sub(r'\s+', ' ', s).strip()


def paper_url(spec: dict) -> str:
    return f"https://arxiv.org/abs/{spec['arxiv']}" if spec.get("arxiv") else spec.get("pdf_url", "")


def fetch(session, url: str, limit: int = 50_000_000) -> bytes:
    try:
        res = session.get(url, timeout=(12, 45), headers={"User-Agent": USER_AGENT}, stream=True)
        res.raise_for_status()
        chunks, total = [], 0
        for block in res.iter_content(chunk_size=262144):
            total += len(block)
            if total > limit:
                raise SourceError(f"响应过大（>{limit} bytes）：{url}")
            chunks.append(block)
        return b''.join(chunks)
    except Exception as exc:
        raise SourceError(f"请求失败：{url}: {exc}") from exc


def html_figures(session, spec: dict, bs4, debug: bool = False) -> list[Figure]:
    pid = spec['arxiv']
    versions = spec.get('html_versions', [])
    urls = [f'https://arxiv.org/html/{pid}'] + [f'https://arxiv.org/html/{pid}{v}' for v in versions] + [f'https://arxiv.org/html/{pid}v1']
    error = []
    for url in dict.fromkeys(urls):
        try:
            payload = fetch(session, url, 30_000_000)
            if b'<html' not in payload[:4000].lower() and b'<!doctype html' not in payload[:4000].lower():
                continue
            doc = bs4(payload, 'html.parser')
            found = []
            # arXiv HTML/LaTeXML <figure class="ltx_figure"> and standard HTML <figure>
            nodes = doc.select('figure.ltx_figure, figure')
            for node in nodes:
                # for nested subfigures, prefer outer group to avoid mismatched labels
                if node.find_parent('figure') is not None:
                    continue
                cap = node.select_one('figcaption, .ltx_caption')
                if not cap:
                    continue
                caption = clean(cap.get_text(' ', strip=True))
                m = FIG_RE.match(caption)
                if not m:
                    # arxiv captions often start "Figure 1." but label is separate element
                    lm = re.search(r'^(?:Figure|Fig\.?)[\s\u00a0]*([0-9]{1,2})\b', caption, re.I)
                    if not lm:
                        continue
                    m = lm
                num = int(m.group(1))
                # Caption often includes multiple images or subfigures: preserve together.
                urls_img = []
                for img in node.find_all('img'):
                    src = img.get('src') or img.get('data-src') or ''
                    if src and not src.startswith('data:'):
                        resolved = urljoin(url, src)
                        if resolved.startswith('https://'):
                            urls_img.append(resolved)
                if urls_img:
                    found.append(Figure(label=f'Fig. {num}', caption=caption, number=num, origin=url,
                                        format='html', image_urls=tuple(dict.fromkeys(urls_img))))
            if found:
                if debug: print(f'    HTML 解析成功：{len(found)} 个有图片的 Figure，{url}')
                return list({(f.number, f.caption[:65]): f for f in found}.values())
            error.append(url + '（没有可提取的 Figure）')
        except SourceError as exc:
            error.append(str(exc))
    if debug:
        print('    HTML 不可用，将尝试 PDF：' + '; '.join(error)[:200])
    return []


def pdf_figures(doc, origin: str, debug: bool = False) -> list[Figure]:
    found = []
    # Locate actual labeled Figure captions in original PDF, not arbitrary image assets.
    for pageno in range(len(doc)):
        page = doc[pageno]
        blocks = [b for b in page.get_text('blocks') if len(b) > 4 and isinstance(b[4], str)]
        for k, block in enumerate(blocks):
            caption = clean(block[4])
            match = FIG_RE.match(caption)
            if not match or len(caption) > 1100:
                continue
            num = int(match.group(1))
            if not 1 <= num <= 30:
                continue
            # Gather one extra same-column line if caption starts in a short block.
            if len(caption) < 110 and k + 1 < len(blocks):
                nxt = blocks[k + 1]
                if 0 < nxt[1] - block[3] < 18 and abs(nxt[0] - block[0]) < 25:
                    caption += ' ' + clean(nxt[4])[:250]
            bbox = tuple(float(x) for x in block[:4]);
            found.append(Figure(label=f'Fig. {num}', caption=caption, number=num,
                                origin=origin, format='pdf', pdf_page=pageno, pdf_box=bbox))
    if debug: print(f'    PDF 检测到 {len(found)} 个带编号的 Figure captions')
    return list({(f.number, f.caption[:70]): f for f in found}.values())


def score_figure(fig: Figure, slot: str, spec: dict) -> float:
    norm = fig.caption.lower()
    tokens = SLOT_META[slot]['keywords']
    # Match stems intentionally (retriev, equivarian, ...) with boundary at left.
    score = sum(2.0 if re.search(r'(?<![a-z])' + re.escape(t), norm) else 0.0 for t in tokens)
    spec_keywords = spec.get('terms', {}).get(slot, [])
    score += sum(3.4 if re.search(r'(?<![a-z])' + re.escape(t), norm) else 0.0 for t in spec_keywords)
    if fig.number in SLOT_META[slot]['prefer']:
        score += 1.0
    if slot == 'overview' and fig.number == 1:
        score += 0.4
    if slot == 'result' and fig.number == 1:
        score -= 1.5
    if re.search(r'(supplement|appendix|hyperparameter|training loss)', norm):
        score -= 2.0
    # Avoid false semantic matches of bibliography figures with no available media.
    if not fig.image_urls and fig.format == 'html':
        score = -100
    return score


def select_figures(figures: list[Figure], spec: dict, max_num: int = 3, debug: bool = False) -> dict[str, Figure]:
    """Greedy global assignment. One source figure can only be used in one slot."""
    scored = []
    for slot in SLOT_ORDER[:max_num]:
        for f in figures:
            s = score_figure(f, slot, spec)
            if s >= SLOT_META[slot]['threshold']:
                scored.append((s, slot, f))
    scored.sort(key=lambda x: x[0], reverse=True)
    selected, used = {}, set()
    for score, slot, f in scored:
        identity = (f.format, f.origin, f.number, f.pdf_page)  # avoid reuse in different sections
        if slot not in selected and identity not in used:
            selected[slot] = f
            f.score = score
            used.add(identity)
    if debug:
        print('    图像选择：' + ', '.join(f'{k}={v.label}({v.score:g})' for k,v in selected.items()))
    return selected


def load_pdf(session, spec: dict, cache: Path, fitz, pdf_dir: Path | None, debug: bool = False):
    pid = spec['arxiv']
    paths = []
    if pdf_dir:
        paths += [pdf_dir / (pid + '.pdf'), pdf_dir / (pid.replace('.', '') + '.pdf'), pdf_dir / f'{pid}v1.pdf', pdf_dir / f'{pid}v2.pdf', pdf_dir / f'{pid}v3.pdf']
    paths.append(cache / 'pdf' / (pid + '.pdf'))
    for path in paths:
        if path.is_file() and path.stat().st_size > 1000:
            try:
                return fitz.open(str(path)), str(path)
            except Exception:
                continue
    if session is None:
        return None, ''
    sources = [f'https://arxiv.org/pdf/{pid}']
    if spec.get('pdf_url'):
        sources.append(spec['pdf_url'])
    for url in sources:
        try:
            data = fetch(session, url, 100_000_000)
            if not data.startswith(b'%PDF'):
                raise SourceError('下载内容不是 PDF')
            dest = cache / 'pdf' / (pid + '.pdf')
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            return fitz.open(stream=data, filetype='pdf'), url
        except (SourceError, RuntimeError) as exc:
            if debug: print(f'    PDF 下载失败：{url}: {exc}')
    return None, ''


def render_html_figure(session, f: Figure, Image, ImageOps, ImageDraw) -> bytes:
    frames = []
    for u in f.image_urls[:8]:
        try:
            b = fetch(session, u, 25_000_000)
            image = Image.open(io.BytesIO(b))
            image.load()
            if image.width < 120 or image.height < 70:
                continue
            if image.mode in ('RGBA','LA'):
                bground = Image.new('RGBA', image.size, '#ffffff')
                bground.alpha_composite(image.convert('RGBA'))
                image = bground.convert('RGB')
            else:
                image = image.convert('RGB')
            frames.append(image)
        except Exception:
            continue
    if not frames:
        raise SourceError(f'{f.label} 的 HTML 图像无法读取，须切换 PDF')
    # Prevent multi-panel figures from accidentally becoming a stitched page 10K pixels long.
    max_w, max_h = 1700, 1500
    if len(frames) == 1:
        im = frames[0]
        im.thumbnail((2100, 1900))
    else:
        frames = frames[:6]
        cols = 2 if len(frames) > 2 else len(frames)
        tile_w = max_w // cols
        tile_h = max_h // ((len(frames) + cols - 1)//cols)
        thumbed = []
        for im0 in frames:
            im0.thumbnail((tile_w-12, tile_h-12))
            thumbed.append(im0)
        rows = (len(frames)+cols-1)//cols
        im = Image.new('RGB', (max_w, max_h if rows > 1 else max_h//2), '#ffffff')
        cell_h = im.height//rows
        for idx, tile in enumerate(thumbed):
            x = (idx%cols)*tile_w + (tile_w-tile.width)//2
            y = (idx//cols)*cell_h + (cell_h-tile.height)//2
            im.paste(tile,(x,y))
    buf = io.BytesIO(); im.save(buf, format='PNG', optimize=True)
    return buf.getvalue()


def render_pdf_figure(doc, f: Figure, fitz) -> bytes:
    page = doc[f.pdf_page]
    x0, y0, x1, y1 = f.pdf_box
    rect = page.rect
    # For PDF fallback we preserve the source Figure label and caption in the crop.
    # Most ACM/arXiv papers are two-column: a caption can be below a one-column or full-width image.
    cap_w = x1 - x0
    if cap_w > rect.width * .6:
        left, right = 24, rect.width - 24
    else:
        left = max(15, x0 - 5)
        right = min(rect.width - 15, max(x1 + 8, x0 + rect.width / 2 - 22))
    top = max(38, y0 - min(350, (y0 - 38)))
    # Use nearby raster-image regions, when possible, to avoid unrelated text above the Figure.
    infos = page.get_image_info()
    boxes = [fitz.Rect(info['bbox']) for info in infos
             if info['bbox'][3] <= y0 + 6 and info['bbox'][1] >= max(30, y0-440)
             and fitz.Rect(info['bbox']).intersects(fitz.Rect(left, 0, right, y0))
             and (info['bbox'][2]-info['bbox'][0]) > 85 and (info['bbox'][3]-info['bbox'][1]) > 48]
    if boxes:
        top = max(25, min(b.y0 for b in boxes) - 8)
    bottom = min(rect.height - 12, y1 + 20)
    if bottom - top < 110:
        top = max(30, bottom-300)
    clip = fitz.Rect(left, top, right, bottom)
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False, clip=clip)
    return pix.tobytes('png')


def discover_figures(session, spec: dict, cache: Path, pdf_dir: Path | None, modules, debug: bool = False, offline: bool = False):
    _, bs4, Image, ImageOps, ImageDraw, fitz = modules
    # If a local PDF is explicitly provided, read that first; --offline never requests the web.
    local_pdf = any(p.is_file() for p in ([pdf_dir / (spec["arxiv"] + ".pdf"), pdf_dir / (spec["arxiv"] + "v1.pdf")] if pdf_dir else []))
    figs = [] if (offline or local_pdf) else html_figures(session, spec, bs4, debug=debug)
    pdf, pdf_source = None, ''
    if len(figs) < 2:
        pdf, pdf_source = load_pdf(None if offline else session, spec, cache, fitz, pdf_dir, debug)
        if pdf:
            figs = pdf_figures(pdf, pdf_source, debug) or figs
    return figs, pdf, pdf_source


def article_sections(text: str) -> list[tuple[str,str]]:
    return [(m.group(0), m.group(0).strip()) for m in re.finditer(r'^#{2,3}\s+.+$', text, re.M)]


def section_anchor(text: str, spec: dict, slot: str) -> str | None:
    custom = spec.get('anchors', {}).get(slot)
    if custom:
        expression = re.compile(custom, re.M | re.I)
        matches = expression.findall(text)
        if matches:
            match = expression.search(text)
            if match:
                return text[match.start():text.find('\n', match.start())]
    # Dynamic selection: usual WM blog template, with fallbacks for papers that label training as §4.
    patterns = [HEAD_DEFAULT[slot]]
    if slot == 'mechanism':
        patterns += [r'^###\s+3\.[1-9]', r'^##\s+3\.']
    elif slot == 'result':
        patterns += [r'^##\s+(?:5|7)\.']
    for p in patterns:
        m = re.search(p + r'[^\n]*', text, re.M)
        if m:
            return m.group(0)
    return None


def find_insertion_offset(text: str, anchor: str) -> int:
    lines = text.splitlines(keepends=True)
    ids = [i for i, l in enumerate(lines) if l.rstrip('\r\n') == anchor]
    if len(ids) != 1:
        raise SourceError(f'锚点匹配 {len(ids)} 次：{anchor}')
    i = ids[0] + 1
    # Insert after the first prose paragraph when safe; do not break tables, blocks or folding sections.
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines):
        return len(text)
    if lines[i].lstrip().startswith(('|', '-', '*', '#', '>', '<', '```', '$$', '!', '1. ')):
        return sum(map(len, lines[:ids[0]+1]))
    j = i
    while j < len(lines) and lines[j].strip() and not lines[j].startswith('#'):
        j += 1
    return sum(map(len, lines[:j]))


def fig_markdown(slot: str, f: Figure, spec: dict, local: str) -> str:
    note = spec['readings'][slot]
    # Keep a brief real caption excerpt; avoid asserting unverified figure contents.
    excerpt = clean(f.caption)
    if len(excerpt) > 220:
        excerpt = excerpt[:216].rstrip(' .,;') + '…'
    source = paper_url(spec)
    label = f.label.replace(' ', ' ')
    display = SLOT_META[slot]['title']
    return (f'\n\n{BEGIN}{slot} -->\n'
            f'![{spec["slug"]} · 原论文{label} · {display}]({local})\n\n'
            f'*图｜**{display}（原论文 {label}）。** 读图重点：{note} '
            f'原论文图注摘录：「{excerpt}」。来源：[原论文]({source})。*\n'
            f'{END}{slot} -->\n\n')


def atomic_write(dest: Path, data: str | bytes):
    dest.parent.mkdir(parents=True, exist_ok=True)
    raw = data.encode('utf-8') if isinstance(data, str) else data
    with tempfile.NamedTemporaryFile('wb', dir=dest.parent, prefix='.wmfig-', delete=False) as fd:
        tmp = Path(fd.name)
        fd.write(raw)
    os.replace(tmp, dest)


def validate_png(data: bytes) -> bool:
    return data.startswith(b'\x89PNG\r\n\x1a\n') and len(data) > 1000


def pick_and_make_images(session, spec: dict, cache: Path, pdf_dir: Path | None, modules, debug: bool, offline: bool = False):
    _, _, Image, ImageOps, ImageDraw, fitz = modules
    figures, pdf, _ = discover_figures(session, spec, cache, pdf_dir, modules, debug, offline=offline)
    if not figures:
        if pdf:
            pdf.close()
        return {}, ['源论文未能提取出带编号的图（HTML/PDF 可能未开放）']
    selected = select_figures(figures, spec, debug=debug)
    if not selected:
        if pdf:
            pdf.close()
        return {}, ['图注语义未达到可信阈值，已跳过（避免乱配图）']
    outputs, warnings = {}, []
    for slot in SLOT_ORDER:
        f = selected.get(slot)
        if not f: continue
        try:
            if f.format == 'html':
                img = render_html_figure(session, f, Image, ImageOps, ImageDraw)
            else:
                if not pdf:
                    pdf, _ = load_pdf(None if offline else session, spec, cache, fitz, pdf_dir, debug)
                if not pdf:
                    raise SourceError('无可用 PDF')
                img = render_pdf_figure(pdf, f, fitz)
            if not validate_png(img):
                raise SourceError('渲染结果不是有效 PNG')
            outputs[slot] = (f, img)
        except (SourceError, ValueError, OSError) as exc:
            warnings.append(f'{slot}／{f.label}: {exc}')
    # When HTML source uses unsupported formats/broken assets, retry missing slots from PDF.
    if figures and figures[0].format == 'html' and len(outputs) < 2:
        pdf_extra, pdf_url = load_pdf(None if offline else session, spec, cache, fitz, pdf_dir, debug)
        if pdf_extra:
            by_pdf = select_figures(pdf_figures(pdf_extra, pdf_url, debug), spec, debug=debug)
            used_numbers = {f.number for f, _ in outputs.values()}
            for slot in SLOT_ORDER:
                if slot in outputs: continue
                f = by_pdf.get(slot)
                if not f or f.number in used_numbers: continue
                try:
                    img = render_pdf_figure(pdf_extra, f, fitz)
                    if validate_png(img):
                        outputs[slot] = (f, img)
                        used_numbers.add(f.number)
                except Exception as exc:
                    warnings.append(f'{slot} PDF fallback 失败：{exc}')
            pdf_extra.close()
    if pdf:
        pdf.close()
    return outputs, warnings


def svg_illustrations(slug: str) -> list[tuple[str, str, str, str]]:
    # SVG content is original educational artwork; not taken from a third-party paper.
    header = '<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="390" viewBox="0 0 1100 390"><style>text{font-family:-apple-system,BlinkMacSystemFont,"Noto Sans CJK SC","Microsoft YaHei",sans-serif} .title{fill:#17293d;font-size:27px;font-weight:700} .body{fill:#293748;font-size:21px} .box{fill:#f1f5f9;stroke:#9bb0c8;stroke-width:2;rx:15} .arrow{fill:none;stroke:#516c8d;stroke-width:4;marker-end:url(#arrow)} .hint{fill:#496179;font-size:18px}</style><defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0 0 L9 3 L0 6" fill="none" stroke="#516c8d" stroke-width="2"/></marker></defs>'
    def rect(x,y,w,h,top,btm):
        return f'<rect class="box" x="{x}" y="{y}" width="{w}" height="{h}"/><text class="title" x="{x+w/2}" y="{y+42}" text-anchor="middle">{top}</text><text class="body" x="{x+w/2}" y="{y+78}" text-anchor="middle">{btm}</text>'
    def arrow(x1,y1,x2,y2): return f'<path class="arrow" d="M{x1} {y1} L{x2} {y2}"/>'
    def title(t): return f'<text class="title" x="42" y="58">{t}</text>'
    pieces = []
    if slug == 'WM_01_why_memory':
        a = header+title('世界模型：状态演化 ≠ 观察渲染')
        a += rect(50,108,265,112,'世界状态 sₜ','可见 + 不可见')+rect(417,108,265,112,'状态更新 f','动作 aₜ + 动力学')+rect(785,108,265,112,'下一状态 sₜ₊₁','世界继续变化')+arrow(315,165,417,165)+arrow(682,165,785,165)
        a += '<text class="hint" x="550" y="287" text-anchor="middle">当前相机 cₜ 决定看到什么：oₜ = r(sₜ, cₜ)；不决定世界是否继续变化。</text>'
        a += '</svg>'
        pieces.append(('question','## 1.', 'wmfig_state_vs_observation.svg', a))
        b = header+title('记忆的四个设计位置')
        b += rect(40,120,235,112,'① 观测/帧','近期 + 检索历史')+rect(305,120,235,112,'② 隐空间','压缩 KV / latent')+rect(570,120,235,112,'③ 显式状态','对象 / 规则 / 引擎')+rect(835,120,235,112,'④ 结构先验','对象槽 / 等变图')
        b += '<text class="hint" x="550" y="315" text-anchor="middle">载体解决「存在哪里」，动力学解决「看不见时会不会继续变化」。</text></svg>'
        pieces.append(('map','## 3.', 'wmfig_memory_positions.svg', b))
    elif slug == 'WM_17_summary':
        a = header+title('世界记忆研究：三个互相独立的设计轴')
        a += rect(38,118,320,122,'存在哪里','视图 / KV / 显式状态')+rect(393,118,320,122,'存什么','外观 / 动态变量 / 规则')+rect(748,118,320,122,'怎么演化','冻结 / 预测 / 状态机')
        a += '<text class="hint" x="550" y="325" text-anchor="middle">长程一致性不能只看记忆容量：还要问状态是否被正确推进。</text></svg>'
        pieces.append(('axes','## 2.', 'wmfig_three_axes.svg', a))
        b = header+title('从回放记忆走向状态演化')
        b += rect(52,120,285,112,'检索式','取回过去的观测')+rect(407,120,285,112,'演化式','维护更新后的状态')+rect(762,120,285,112,'渲染式','按当前相机生成观测')+arrow(337,176,407,176)+arrow(692,176,762,176)
        b += '<text class="hint" x="550" y="318" text-anchor="middle">回放 ≠ 模拟：即使检索到了正确地点的旧帧，也不能证明隐期状态正确。</text></svg>'
        pieces.append(('evolution','## 3.', 'wmfig_replay_to_evolution.svg', b))
    return pieces


def insert_block(md: str, anchor: str, block: str) -> str:
    off = find_insertion_offset(md, anchor)
    return md[:off].rstrip('\n') + block + md[off:].lstrip('\n')


def add_svg_post(slug: str, md: str, article_dir: Path) -> tuple[str, dict[Path, bytes], list[str]]:
    images, warnings = {}, []
    for slot, hint, name, svg in svg_illustrations(slug):
        if f'{BEGIN}{slot} -->' in md:
            continue
        matcher = re.search('^'+re.escape(hint)+r'[^\n]*', md, re.M)
        if not matcher:
            warnings.append(f'{slug}: 缺少章节 {hint}')
            continue
        anchor = matcher.group(0)
        block = (f'\n\n{BEGIN}{slot} -->\n![原创概念图：{slug}](images/{name})\n\n'
                 f'*图｜原创整理示意图（非论文原图）：用于理解本系列的状态、记忆与演化关系。*\n'
                 f'{END}{slot} -->\n\n')
        md = insert_block(md, anchor, block)
        images[article_dir/'images'/name] = svg.encode('utf8')
    return md, images, warnings


def apply_paper_post(spec: dict, md: str, article_dir: Path, results, warnlist: list[str]):
    imgs: dict[Path,bytes] = {}
    for slot in SLOT_ORDER:
        if f'{BEGIN}{slot} -->' in md:
            continue
        v = results.get(slot)
        if not v:
            continue
        anchor = section_anchor(md, spec, slot)
        if not anchor:
            warnlist.append(f'{slot}: 找不到可插图的章节（跳过该图）')
            continue
        f, content = v
        filename = f'wmfig_{slot}_{f.number or 0:02d}.png'
        relative = f'images/{filename}'
        block = fig_markdown(slot, f, spec, relative)
        md = insert_block(md, anchor, block)
        imgs[article_dir/'images'/filename] = content
    return md, imgs


def verify(md: str, article: str):
    start = re.findall(r'<!-- WMFIGS:BEGIN ([a-z]+) -->', md)
    end = re.findall(r'<!-- WMFIGS:END ([a-z]+) -->', md)
    if sorted(start) != sorted(end):
        raise SourceError(f'{article}: WMFIGS 注释标记不平衡，拒绝写入')
    if len(start) != len(set(start)):
        raise SourceError(f'{article}: 同一 slot 存在重复插图标记')


def backup_file(original: Path, repo: Path, cache: Path):
    relative = original.relative_to(repo)
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    dest = cache / 'backups' / stamp / relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(original, dest)
    return dest


def undo(md: str, image_paths: set[Path], delete_images: bool):
    cleaned, count = BLOCK_RE.subn('\n', md)
    # Only remove images generated by this tool, and only when --delete-images is explicitly requested.
    if delete_images:
        for img in image_paths:
            if img.name.startswith('wmfig_') and img.suffix.lower() in ('.png','.svg') and img.exists():
                img.unlink()
    return cleaned, count


def main():
    ap = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--repo', default='.', help='Hugo 仓库根目录（默认当前目录）')
    ap.add_argument('--manifest', default=str(Path(__file__).with_name('world_memory_figures.json')))
    ap.add_argument('--only', help='只处理指定目录，多个用逗号分隔，例如 WM_02_vmem,WM_23_memoryvla')
    ap.add_argument('--pdf-dir', help='已有原始论文 PDF 的目录（可离线优先使用，以 arXiv ID.pdf 命名）')
    ap.add_argument('--cache-dir', default=str(Path.home()/'.cache'/'world-memory-figures'))
    ap.add_argument('--report', help='审计报告 JSON 输出路径；默认缓存目录/last_run.json')
    ap.add_argument('--debug', action='store_true', help='打印来源发现与图注匹配分数')
    ap.add_argument('--offline', action='store_true', help='不访问网络，只使用 --pdf-dir 中的论文或已缓存 PDF')
    ap.add_argument('--delete-images', action='store_true', help='仅用于 --undo，删除工具创建的 wmfig_ 图片')
    modes=ap.add_mutually_exclusive_group(required=True)
    modes.add_argument('--check', action='store_true', help='只检查要处理的文件和插图位置，不联网不修改')
    modes.add_argument('--write', action='store_true', help='下载论文原图到页面 images/ 并写回 Markdown')
    modes.add_argument('--undo', action='store_true', help='撤销所有本工具标记的图片引用（默认不删资源文件）')
    args=ap.parse_args()
    if args.offline and args.write and not args.pdf_dir:
        print('提示：--offline 未指定 --pdf-dir，只会使用历史缓存中的 PDF。')
    if args.delete_images and not args.undo:
        ap.error('--delete-images 只能与 --undo 组合')
    repo=Path(args.repo).expanduser().resolve()
    root=repo/'content'/'post'/'world_memory'
    if not root.is_dir():
        ap.error(f'找不到 {root}，请从 Hugo 项目根目录运行，或 --repo 指向项目目录')
    manifest=json.loads(Path(args.manifest).read_text('utf-8'))
    paper_specs={x['slug']:x for x in manifest['papers']}
    all_slugs=['WM_01_why_memory']+list(paper_specs)+['WM_17_summary']
    if args.only:
        wanted={s.strip() for s in args.only.split(',') if s.strip()}
        invalid=wanted-set(all_slugs)
        if invalid: ap.error('未知文章目录：'+', '.join(sorted(invalid)))
        slugs=[s for s in all_slugs if s in wanted]
    else:
        slugs=all_slugs
    cache=Path(args.cache_dir).expanduser().resolve()
    pdf_dir=Path(args.pdf_dir).expanduser().resolve() if args.pdf_dir else None
    session=modules=None
    if args.write:
        modules=required_deps()
        requests=modules[0]
        session=requests.Session()
        session.headers.update({'User-Agent':USER_AGENT})
    stats={"articles":0,"inserted":0,"unchanged":0,"missing":0,"warnings":[]}
    audit=[]
    for slug in slugs:
        path=root/slug/'index.md'
        if not path.is_file():
            stats['missing']+=1
            print(f'[SKIP] {slug}: 文件不存在')
            continue
        original=path.read_text(encoding='utf8')
        try: verify(original, slug)
        except SourceError as e:
            stats['warnings'].append(str(e)); print('[ERROR]',e); continue
        markers=len(re.findall(r'<!-- WMFIGS:BEGIN ',original))
        if args.check:
            print(f'[CHECK] {slug}: {len(original.splitlines())} 行；已有本工具图片 {markers} 张；目标 {2 if slug in ("WM_01_why_memory","WM_17_summary") else 3} 张')
            spec=paper_specs.get(slug)
            if spec:
                print('        论文:', paper_url(spec))
                for slot in SLOT_ORDER:
                    anchor=section_anchor(original,spec,slot)
                    print(f'        {slot:9s} → {anchor or "[章节不存在，运行时跳过]"}')
            continue
        if args.undo:
            imgs=set((path.parent/'images').glob('wmfig_*')) if (path.parent/'images').exists() else set()
            modified,n=undo(original,imgs,False)
            if n:
                backup=backup_file(path,repo,cache)
                atomic_write(path,modified)
                if args.delete_images:
                    undo(original,imgs,True)
            print(f'[UNDO] {slug}: 撤销 {n} 个图片块'+(f'，备份在 {backup}' if n else ''))
            stats['inserted']+=n
            continue
        if slug in ('WM_01_why_memory','WM_17_summary'):
            modified, images, warns=add_svg_post(slug,original,path.parent)
            selected_for_audit={}
        else:
            if markers>=3:
                print(f'[OK] {slug}: 已含 3 张工具图片，无需修改')
                stats['unchanged']+=1
                continue
            spec=paper_specs[slug]
            print(f'[FETCH] {slug} → {paper_url(spec)}',flush=True)
            imgs, warns=pick_and_make_images(session,spec,cache,pdf_dir,modules,args.debug,offline=args.offline)
            selected_for_audit=imgs
            modified, images=apply_paper_post(spec,original,path.parent,imgs,warns)
        try: verify(modified,slug)
        except SourceError as exc:
            print(f'[ERROR] {exc}')
            stats['warnings'].append(str(exc))
            continue
        changed=len(re.findall(r'<!-- WMFIGS:BEGIN ',modified))-markers
        if changed:
            backup=backup_file(path,repo,cache)
            # Download/prepare complete images before editing the Markdown.
            try:
                for img_path,data in images.items():
                    atomic_write(img_path,data)
                atomic_write(path,modified)
            except Exception as exc:
                # Back up any successful write to avoid partial Markdown patches.
                shutil.copy2(backup,path)
                stats['warnings'].append(f'{slug}: 写入失败 {exc}')
                print(f'[ERROR] {slug}: {exc}')
                continue
            stats['inserted']+=changed
            stats['articles']+=1
            for slot,(fig,png) in selected_for_audit.items():
                if f'{BEGIN}{slot} -->' not in modified or f'{BEGIN}{slot} -->' in original:
                    continue
                audit.append({'post':slug,'slot':slot,'source_figure':fig.label,'source_caption':fig.caption,
                              'source_file':fig.origin,'paper':paper_url(spec),'relevance_score':fig.score,
                              'asset':f'images/wmfig_{slot}_{fig.number or 0:02d}.png'})
            if slug in ('WM_01_why_memory','WM_17_summary'):
                audit.extend({'post':slug,'slot':'original_svg','asset':str(k.relative_to(path.parent)),
                              'source_file':'原创教育示意图；非论文原图'} for k in images)
            print(f'[DONE] {slug}: 新增 {changed} 张；原文已备份到 {backup}')
        else:
            stats['unchanged']+=1
            print(f'[SKIP] {slug}: 没有可信可插入的原论文图片（保持原文不变）')
        for w in warns:
            stats['warnings'].append(f'{slug}: {w}')
            if args.debug:print('    [WARN]',w)
    print('\n摘要:',json.dumps(stats,ensure_ascii=False,indent=2))
    if args.write:
        report_path=Path(args.report).expanduser().resolve() if args.report else cache/'last_run.json'
        atomic_write(report_path,json.dumps({'generated_at':datetime.now().isoformat(),
                    'copyright_notice':'转载原论文图片可能需征得权利人许可；发布前请逐篇核查许可证。',
                    'records':audit,'summary':stats},ensure_ascii=False,indent=2)+'\n')
        print('审计报告:',report_path)
        print('请运行 git diff --check、git diff --stat 和 Hugo 本地预览；发表前逐张检查图/图注/授权。')
        print('下载失败或论文未公开 HTML/PDF 的文章不会插入错误图片。')
    return 0


if __name__=='__main__':
    try:
        raise SystemExit(main())
    except SourceError as exc:
        print('[ERROR]',exc,file=sys.stderr)
        raise SystemExit(2)
