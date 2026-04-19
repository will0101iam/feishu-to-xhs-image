---
name: feishu-to-xhs
description: |
  将飞书文档或 Markdown 文本转为竖版极简图片卡片（1080×1440）。
  用户扔一个飞书文档 URL，自动读取内容、抽取图片、按接近 Markdown 源码的原始文档风格排版并渲染成一组图片。
  也支持直接传入 Markdown 文本。
  支持 Markdown 中的内嵌图片 ![alt](url)，会自动下载并嵌入卡片。
  当用户提到以下任何情况时使用此 Skill：
  - "转成图片"、"文档生成图片"、"飞书文档转图片"
  - "小红书卡片"、"竖版卡片"、"文章做成图片"
  - 任何飞书文档 URL + 想要生成图片的意图
  即使用户没有明确说"小红书"，只要意图是把文字内容排版成竖版图片卡片，也应该触发。
---

# Feishu to XHS — 飞书文档 / Markdown → 竖版图片卡片

## Language

Match user's language.

## Script

Determine this SKILL.md directory as `{baseDir}`.

| Script | Purpose |
|--------|---------|
| `scripts/fetch_feishu_doc.py` | 飞书文档 URL → Markdown，并下载文档中的图片到本地 |
| `scripts/render_slides.py` | Markdown → 竖版图片渲染（Python 3 + Pillow） |
| `scripts/feishu2xhs.sh` | 一键：飞书文档 → Markdown + 图片卡片输出目录 |

## Workflow

### Step 1: 获取内容

**飞书文档 URL**：

```bash
python3.11 {baseDir}/scripts/fetch_feishu_doc.py "<feishu_url>" --image-dir <output_dir>/assets > <output_dir>/doc.md
```

说明：

- 需要 `FEISHU_APP_ID` + `FEISHU_APP_SECRET`，或 `FEISHU_TOKEN`
- 文档中的飞书原生图片会下载到 `assets/`
- Markdown 中会写入相对路径图片，供后续渲染使用

**直接 Markdown**：用户直接粘贴的文本，跳过读取步骤。

### Step 2: 渲染图片

```bash
python3.11 {baseDir}/scripts/render_slides.py <input.md> -o <output_dir> --prefix slide
```

或从 stdin：

```bash
echo "<markdown_content>" | python3.11 {baseDir}/scripts/render_slides.py - -o <output_dir>
```

如果 Markdown 中包含相对路径图片引用，使用 `--base-dir` 参数指定基础目录：

```bash
python3.11 {baseDir}/scripts/render_slides.py <input.md> -o <output_dir> --base-dir /path/to/images
```

### Step 3: 交付结果

- 返回生成的 PNG 文件路径
- 如有需要，将生成的图片复制到用户指定目录
- 不负责上传到小红书或任何发布平台

## Current Render Behavior

这一版已经做过以下优化：

- 飞书内容先解析成结构块：标题、正文、列表、引用、代码、图片
- 分页时不是整块硬切，而是正文、列表、引用、代码按“行”流式续页
- 标题会尽量和后续内容绑定，避免标题单独落到页尾
- 当当前页空白高度较大（大于约 200px）且下一块是图片时，会把图片按比例缩小填入当前页
- 图片从飞书文档下载到本地后再嵌入，尽量保持原始位置顺序

## Design Spec

- **尺寸**: 1080×1440 (3:4 竖版)
- **风格**: 白底黑字、粗粝、接近 Markdown 源码 / 原始技术文档
- **排版**: 左对齐，弱化装饰，更像纯文本手册而不是海报设计
- **分页**: 流式续页，优先把当前页尽量填满
- **标题**: 显示 `#` / `##` / `###` 等前缀，缩小层级差异
- **字体**: 优先使用系统可用的中文黑体，若无则自动降级
- **元素支持**: h1-h6、正文、粗体、无序列表、有序列表、引用块、代码块、分隔线、内嵌图片
- **图片处理**: 图片按比例缩放适配宽度，默认单张最大高度 600px；必要时会缩小以填补当前页剩余空白
- **页码**: 底部居中小字 `1/N`

## Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `-o` | `.` | 输出目录 |
| `--prefix` | `slide` | 文件名前缀 |
| `--base-dir` | 输入文件目录 | 解析相对路径图片的基础目录 |
| `--json` | false | 输出 JSON 路径列表 |
| `--image-dir` | none | 仅 `fetch_feishu_doc.py` 使用，下载飞书文档图片的目录 |

## Notes

- 脚本依赖 Pillow 和本机可用中文字体
- 内嵌图片支持 HTTP/HTTPS URL 和本地文件路径
- 图片下载失败时会静默跳过，不影响其他内容渲染
- 如果文档页数过多，可提醒用户精简正文或拆分主题
- 当前渲染器不是浏览器 HTML/CSS 截图，而是自定义 Markdown 语义绘制
