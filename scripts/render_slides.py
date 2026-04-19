#!/usr/bin/env python3
"""
feishu-to-xhs — 飞书文档 → 小红书图片卡片
更偏原始 Markdown 源码感：白底、黑字、朴素、粗粝、尽量流式分页。
"""

import argparse
import copy
import json
import os
import re
import ssl
import sys
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

CANVAS_W = 1080
CANVAS_H = 1440
BG = "#ffffff"
FG = "#111111"
FG_LIGHT = "#6b7280"
BORDER = "#d4d4d8"
CODE_BG = "#f5f5f5"
QUOTE_BORDER = "#a1a1aa"
QUOTE_FG = "#3f3f46"

PAD_L = 72
PAD_R = 72
PAD_T = 72
PAD_B = 104
CONTENT_W = CANVAS_W - PAD_L - PAD_R
CONTENT_H = CANVAS_H - PAD_T - PAD_B
MIN_IMAGE_FILL = 200
MAX_IMAGE_H = 600

FONT_CANDIDATES = [
    ("/System/Library/Fonts/STHeiti Light.ttc", "/System/Library/Fonts/STHeiti Medium.ttc", 0, 0),
    ("/System/Library/Fonts/Hiragino Sans GB.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc", 0, 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 2, 2),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc", 2, 2),
    ("/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf", 0, 0),
    ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf", 0, 0),
]


def _pick_font_paths():
    for regular, bold, regular_idx, bold_idx in FONT_CANDIDATES:
        if os.path.exists(regular) and os.path.exists(bold):
            return regular, bold, regular_idx, bold_idx
    raise OSError("No compatible CJK font found on this machine.")


FONT_REGULAR, FONT_BOLD, FONT_REGULAR_IDX, FONT_BOLD_IDX = _pick_font_paths()


def _f(path, size, idx=0):
    return ImageFont.truetype(path, size, index=idx)


F_H1 = _f(FONT_BOLD, 28, FONT_BOLD_IDX)
F_H2 = _f(FONT_BOLD, 27, FONT_BOLD_IDX)
F_H3 = _f(FONT_BOLD, 26, FONT_BOLD_IDX)
F_H4 = _f(FONT_BOLD, 25, FONT_BOLD_IDX)
F_H5 = _f(FONT_BOLD, 24, FONT_BOLD_IDX)
F_H6 = _f(FONT_BOLD, 23, FONT_BOLD_IDX)
F_BODY = _f(FONT_REGULAR, 23, FONT_REGULAR_IDX)
F_BOLD = _f(FONT_BOLD, 23, FONT_BOLD_IDX)
F_CODE = _f(FONT_REGULAR, 21, FONT_REGULAR_IDX)
F_QUOTE = _f(FONT_REGULAR, 23, FONT_REGULAR_IDX)
F_SMALL = _f(FONT_REGULAR, 17, FONT_REGULAR_IDX)

LH_H1, LH_H2, LH_H3 = 40, 39, 38
LH_H4, LH_H5, LH_H6 = 37, 36, 35
LH_BODY, LH_CODE, LH_QUOTE = 38, 32, 36
HEADING_KINDS = {"h1", "h2", "h3", "h4", "h5", "h6"}
TEXT_KINDS = HEADING_KINDS | {"body", "bold", "bullet", "numbered", "quote", "code"}
HEADING_PREFIX = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "h5": "##### ", "h6": "###### "}


@dataclass
class Block:
    kind: str
    text: str = ""
    indent: int = 0
    index: int = 0
    image: Optional[Image.Image] = field(default=None, repr=False)
    image_h: int = 0


@dataclass
class PageBlock:
    kind: str
    lines: List[str] = field(default_factory=list)
    indent: int = 0
    index: int = 0
    image: Optional[Image.Image] = field(default=None, repr=False)
    image_h: int = 0
    image_margin_top: int = 10
    after_gap: int = 0
    draw_rule: bool = False
    prefix: str = ""
    prefix_w: int = 0


def _style(kind: str):
    if kind == "h1":
        return F_H1, LH_H1, FG
    if kind == "h2":
        return F_H2, LH_H2, FG
    if kind == "h3":
        return F_H3, LH_H3, FG
    if kind == "h4":
        return F_H4, LH_H4, FG
    if kind == "h5":
        return F_H5, LH_H5, FG
    if kind == "h6":
        return F_H6, LH_H6, FG
    if kind == "bold":
        return F_BOLD, LH_BODY, FG
    if kind == "quote":
        return F_QUOTE, LH_QUOTE, QUOTE_FG
    if kind == "code":
        return F_CODE, LH_CODE, FG_LIGHT
    return F_BODY, LH_BODY, FG


_img_cache: Dict[str, Optional[Image.Image]] = {}


def _download_image(url: str) -> Optional[Image.Image]:
    if url in _img_cache:
        return _img_cache[url]
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            from io import BytesIO

            img = Image.open(BytesIO(resp.read())).convert("RGB")
            _img_cache[url] = img
            return img
    except Exception as e:
        print(f"[warn] 图片下载失败: {url} ({e})", file=sys.stderr)
        _img_cache[url] = None
        return None


def _load_local_image(path: str, base_dir: str = ".") -> Optional[Image.Image]:
    if not os.path.isabs(path):
        path = os.path.join(base_dir, path)
    try:
        return Image.open(path).convert("RGB")
    except Exception as e:
        print(f"[warn] 本地图片加载失败: {path} ({e})", file=sys.stderr)
        return None


def _fit_image(img: Image.Image, max_w: int, max_h: int = MAX_IMAGE_H) -> Tuple[Image.Image, int, int]:
    w, h = img.size
    scale = min(max_w / w, max_h / h, 1.0)
    nw, nh = max(int(w * scale), 1), max(int(h * scale), 1)
    return img.resize((nw, nh), Image.LANCZOS), nw, nh


def _resize_to_height(img: Image.Image, max_w: int, target_h: int) -> Tuple[Image.Image, int]:
    w, h = img.size
    scale = min(max_w / w, target_h / h, 1.0)
    nw, nh = max(int(w * scale), 1), max(int(h * scale), 1)
    return img.resize((nw, nh), Image.LANCZOS), nh


def parse_md(text: str, base_dir: str = ".") -> List[Block]:
    blocks: List[Block] = []
    in_code = False
    code_buf: List[str] = []

    for raw in text.splitlines():
        line = raw.rstrip()

        if line.startswith("```"):
            if in_code:
                blocks.append(Block("code", "\n".join(code_buf)))
                code_buf = []
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_buf.append(line)
            continue

        if not line.strip():
            if blocks and blocks[-1].kind != "spacer":
                blocks.append(Block("spacer"))
            continue

        img_m = re.match(r'^!\[([^\]]*)\]\(([^)]+)\)\s*$', line.strip())
        if img_m:
            alt, src = img_m.group(1), img_m.group(2)
            pil_img = _download_image(src) if src.startswith(("http://", "https://")) else _load_local_image(src, base_dir)
            if pil_img:
                fitted, _, fh = _fit_image(pil_img, CONTENT_W, max_h=MAX_IMAGE_H)
                blocks.append(Block("image", text=alt, image=fitted, image_h=fh + 24))
            else:
                blocks.append(Block("body", f"[图片: {alt}]" if alt else "[图片]"))
            continue

        inline_img = re.search(r'!\[([^\]]*)\]\(([^)]+)\)', line)
        if inline_img:
            before = line[:inline_img.start()].strip()
            after = line[inline_img.end():].strip()
            if before:
                blocks.append(Block("body", before))
            alt, src = inline_img.group(1), inline_img.group(2)
            pil_img = _download_image(src) if src.startswith(("http://", "https://")) else _load_local_image(src, base_dir)
            if pil_img:
                fitted, _, fh = _fit_image(pil_img, CONTENT_W, max_h=MAX_IMAGE_H)
                blocks.append(Block("image", text=alt, image=fitted, image_h=fh + 24))
            else:
                blocks.append(Block("body", f"[图片: {alt}]" if alt else "[图片]"))
            if after:
                blocks.append(Block("body", after))
            continue

        heading_match = re.match(r'^(#{1,6})\s+(.+)$', line)
        if heading_match:
            blocks.append(Block(f"h{len(heading_match.group(1))}", heading_match.group(2).strip()))
            continue

        if re.match(r'^-{3,}$|^\*{3,}$|^_{3,}$', line.strip()):
            blocks.append(Block("hr"))
            continue

        if line.startswith("> "):
            blocks.append(Block("quote", line[2:].strip()))
            continue

        bullet = re.match(r'^(\s*)[*\-+]\s+(.+)', line)
        if bullet:
            blocks.append(Block("bullet", bullet.group(2).strip(), indent=len(bullet.group(1)) // 2))
            continue

        numbered = re.match(r'^(\s*)(\d+)[.)]\s+(.+)', line)
        if numbered:
            blocks.append(Block("numbered", numbered.group(3).strip(), indent=len(numbered.group(1)) // 2, index=int(numbered.group(2))))
            continue

        if line.startswith("**") and line.endswith("**") and len(line) > 4:
            blocks.append(Block("bold", line[2:-2]))
            continue

        blocks.append(Block("body", line))

    if code_buf:
        blocks.append(Block("code", "\n".join(code_buf)))
    while blocks and blocks[-1].kind == "spacer":
        blocks.pop()
    return blocks


def wrap(text: str, font, max_w: int) -> List[str]:
    lines, cur = [], ""
    for ch in text:
        trial = cur + ch
        if font.getbbox(trial)[2] > max_w:
            if cur:
                lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines or [""]


def _indent_px(block: Block) -> int:
    return block.indent * 24


def _prefix(block: Block, font) -> Tuple[str, int]:
    if block.kind in HEADING_PREFIX:
        prefix = HEADING_PREFIX[block.kind]
        return prefix, font.getbbox(prefix)[2]
    if block.kind == "bullet":
        prefix = "- "
        return prefix, font.getbbox(prefix)[2]
    if block.kind == "numbered":
        prefix = f"{block.index}. "
        return prefix, font.getbbox(prefix)[2]
    if block.kind == "quote":
        prefix = "> "
        return prefix, font.getbbox(prefix)[2]
    return "", 0


def block_lines(block: Block) -> List[str]:
    if block.kind not in TEXT_KINDS:
        return []
    font, _, _ = _style(block.kind)
    indent_px = _indent_px(block)
    prefix, prefix_w = _prefix(block, font)
    width = CONTENT_W - indent_px - prefix_w
    if block.kind == "code":
        width = CONTENT_W - 40
    width = max(width, 100)
    if block.kind == "code":
        lines: List[str] = []
        for raw in block.text.split("\n"):
            lines.extend(wrap(raw or " ", font, width))
        return lines
    return wrap(block.text, font, width)


def lines_height(kind: str, lines: List[str]) -> int:
    _, lh, _ = _style(kind)
    return len(lines) * lh


def block_after_gap(kind: str) -> int:
    return {
        "h1": 12,
        "h2": 10,
        "h3": 8,
        "h4": 6,
        "h5": 4,
        "h6": 4,
        "body": 0,
        "bold": 2,
        "bullet": 0,
        "numbered": 0,
        "quote": 8,
        "code": 10,
        "spacer": 20,
        "hr": 30,
        "image": 24,
    }.get(kind, 0)


def page_block_height(pb: PageBlock) -> int:
    if pb.kind == "spacer":
        return pb.after_gap
    if pb.kind == "hr":
        return 30
    if pb.kind == "image":
        return pb.image_h
    total = lines_height(pb.kind, pb.lines) + pb.after_gap
    if pb.kind == "quote":
        total += 8
    if pb.kind == "code":
        total += 28
    return total


def _make_page_block(block: Block, lines: List[str], draw_rule: bool = False) -> PageBlock:
    font, _, _ = _style(block.kind)
    prefix, prefix_w = _prefix(block, font)
    return PageBlock(
        kind=block.kind,
        lines=lines,
        indent=block.indent,
        index=block.index,
        after_gap=block_after_gap(block.kind),
        draw_rule=draw_rule,
        prefix=prefix,
        prefix_w=prefix_w,
    )


def _make_image_block(img: Image.Image, image_h: int) -> PageBlock:
    return PageBlock(kind="image", image=img, image_h=image_h, after_gap=0)


def _min_follow_height(blocks: List[Block], start: int) -> int:
    for idx in range(start, len(blocks)):
        b = blocks[idx]
        if b.kind == "spacer":
            continue
        if b.kind == "image":
            return min(b.image_h, 280)
        if b.kind in TEXT_KINDS:
            lines = block_lines(b)
            if not lines:
                return 0
            _, lh, _ = _style(b.kind)
            return min(max(2, len(lines)), 4) * lh
        if b.kind == "hr":
            return 30
    return 0


def paginate(blocks: List[Block]) -> List[List[PageBlock]]:
    pages: List[List[PageBlock]] = []
    page: List[PageBlock] = []
    used = 0
    i = 0

    def flush_page():
        nonlocal page, used
        while page and page[-1].kind == "spacer":
            page.pop()
        if page:
            pages.append(page)
        page = []
        used = 0

    while i < len(blocks):
        block = blocks[i]
        remaining = CONTENT_H - used

        if block.kind == "spacer":
            if page and page[-1].kind not in HEADING_KINDS:
                gap = min(block_after_gap("spacer"), max(0, remaining))
                if gap > 0:
                    page.append(PageBlock(kind="spacer", after_gap=gap))
                    used += gap
            i += 1
            continue

        if block.kind == "hr":
            if remaining < 30 and page:
                flush_page()
                continue
            page.append(PageBlock(kind="hr"))
            used += 30
            i += 1
            continue

        if block.kind == "image" and block.image:
            if block.image_h <= remaining:
                page.append(_make_image_block(block.image, block.image_h))
                used += block.image_h
                i += 1
                continue
            if remaining >= MIN_IMAGE_FILL:
                target_h = remaining - 8
                resized, nh = _resize_to_height(block.image, CONTENT_W, target_h - 14)
                page.append(_make_image_block(resized, nh + 14))
                used += nh + 14
                i += 1
                continue
            if page:
                flush_page()
                continue
            page.append(_make_image_block(block.image, block.image_h))
            used += block.image_h
            i += 1
            continue

        lines = block_lines(block)
        if not lines:
            i += 1
            continue

        font, lh, _ = _style(block.kind)
        required_follow = _min_follow_height(blocks, i + 1) if block.kind in HEADING_KINDS else 0
        if block.kind in HEADING_KINDS:
            needed = lines_height(block.kind, lines) + block_after_gap(block.kind) + required_follow
            if page and remaining < needed:
                flush_page()
                continue

        if block.kind == "code":
            box_padding = 28
            available_lines = max((remaining - box_padding - block_after_gap("code")) // lh, 0)
        elif block.kind == "quote":
            available_lines = max((remaining - 8 - block_after_gap("quote")) // lh, 0)
        else:
            available_lines = max((remaining - block_after_gap(block.kind)) // lh, 0)

        if available_lines <= 0:
            if page:
                flush_page()
                continue
            available_lines = len(lines)

        if block.kind in HEADING_KINDS or len(lines) <= available_lines:
            pb = _make_page_block(block, lines, draw_rule=False)
            page.append(pb)
            used += page_block_height(pb)
            i += 1
            continue

        take = max(available_lines, 1)
        head_lines = lines[:take]
        tail_lines = lines[take:]
        pb = _make_page_block(block, head_lines)
        page.append(pb)
        used += page_block_height(pb)
        blocks[i] = copy.copy(block)
        blocks[i].text = "\n".join(tail_lines) if block.kind == "code" else "".join(tail_lines)
        if page:
            flush_page()

    flush_page()
    return pages or [[PageBlock(kind="body", lines=["(空文档)"])]]


def render(page_blocks: List[PageBlock], page: int, total: int) -> Image.Image:
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), BG)
    d = ImageDraw.Draw(img)
    y = PAD_T

    for pb in page_blocks:
        font, lh, fg = _style(pb.kind)
        x0 = PAD_L

        if pb.kind == "spacer":
            y += pb.after_gap
            continue

        if pb.kind == "hr":
            d.line([(x0, y + 15), (CANVAS_W - PAD_R, y + 15)], fill=BORDER, width=1)
            y += 30
            continue

        if pb.kind == "image" and pb.image:
            iw, _ = pb.image.size
            ix = x0 + (CONTENT_W - iw) // 2
            img.paste(pb.image, (ix, y + pb.image_margin_top))
            y += pb.image_h
            continue

        if pb.kind == "code":
            th = lines_height(pb.kind, pb.lines) + 28
            d.rounded_rectangle([x0, y, CANVAS_W - PAD_R, y + th], radius=4, fill=CODE_BG, outline=BORDER, width=1)
            ty = y + 14
            for line in pb.lines:
                d.text((x0 + 16, ty), line, fill=fg, font=font)
                ty += lh
            y += th + pb.after_gap
            continue

        indent_px = pb.indent * 24
        text_x = x0 + indent_px + pb.prefix_w
        for idx, line in enumerate(pb.lines):
            if idx == 0 and pb.prefix:
                d.text((x0 + indent_px, y), pb.prefix, fill=fg, font=font)
            elif pb.prefix and pb.kind == "quote":
                d.text((x0 + indent_px, y), "> ", fill=fg, font=font)
            d.text((text_x, y), line, fill=fg, font=font)
            y += lh
        y += pb.after_gap

    if total > 1:
        pt = f"{page}/{total}"
        pw = F_SMALL.getbbox(pt)[2]
        d.text(((CANVAS_W - pw) // 2, CANVAS_H - PAD_B + 48), pt, fill=FG_LIGHT, font=F_SMALL)
    return img


def render_slides(md, out_dir=".", prefix="slide", base_dir="."):
    os.makedirs(out_dir, exist_ok=True)
    blocks = parse_md(md, base_dir)
    pages = paginate(blocks)
    paths = []
    total = len(pages)
    for i, pg in enumerate(pages, start=1):
        fp = os.path.join(out_dir, f"{prefix}_{i:02d}.png")
        render(pg, i, total).save(fp, "PNG")
        paths.append(fp)
    return paths


def main():
    ap = argparse.ArgumentParser(description="Markdown → 小红书极简图片")
    ap.add_argument("input", help="Markdown 文件或 '-' 读 stdin")
    ap.add_argument("-o", "--output-dir", default=".")
    ap.add_argument("--prefix", default="slide")
    ap.add_argument("--base-dir", default=None, help="图片相对路径的基准目录")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.input == "-":
        md = sys.stdin.read()
        base_dir = args.base_dir or "."
    else:
        p = Path(args.input)
        md = p.read_text("utf-8")
        base_dir = args.base_dir or str(p.parent)

    paths = render_slides(md, args.output_dir, args.prefix, base_dir)
    if args.json:
        print(json.dumps(paths, ensure_ascii=False))
    else:
        for out_path in paths:
            print(f"✓ {out_path}")
        print(f"\n共 {len(paths)} 页")


if __name__ == "__main__":
    main()
