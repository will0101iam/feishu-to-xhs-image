#!/bin/bash
#
# feishu2xhs.sh — 一键：飞书文档 → Markdown + 图片卡片
#
# 使用方式:
#   ./feishu2xhs.sh "https://my.feishu.cn/wiki/xxx"
#
# 前置条件:
#   1. export FEISHU_APP_ID=xxx && export FEISHU_APP_SECRET=xxx
#   2. pip install Pillow
#

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

if [ -z "$1" ]; then
    echo "用法: $0 <飞书文档URL>"
    echo ""
    echo "示例:"
    echo "  $0 'https://my.feishu.cn/wiki/xxx'"
    echo ""
    echo "环境变量:"
    echo "  FEISHU_APP_ID / FEISHU_APP_SECRET  飞书应用凭证"
    exit 1
fi

FEISHU_URL="$1"
WORK_DIR=$(mktemp -d /tmp/feishu2xhs.XXXXXX)
echo "📂 工作目录: $WORK_DIR"

echo ""
echo "━━━ Step 1/2: 读取飞书文档 ━━━"
python3 "$SCRIPT_DIR/fetch_feishu_doc.py" "$FEISHU_URL" --image-dir "$WORK_DIR/assets" > "$WORK_DIR/doc.md"
LINE_COUNT=$(wc -l < "$WORK_DIR/doc.md")
echo "✅ 文档已保存 ($LINE_COUNT 行)"

echo ""
echo "━━━ Step 2/2: 生成图片卡片 ━━━"
python3 "$SCRIPT_DIR/render_slides.py" "$WORK_DIR/doc.md" -o "$WORK_DIR/slides" --json > "$WORK_DIR/slides.json"
SLIDE_COUNT=$(python3 -c "import json; print(len(json.load(open('$WORK_DIR/slides.json'))))")
echo "✅ 已生成 $SLIDE_COUNT 张图片"

echo ""
echo "━━━ 🎉 完成 ━━━"
echo "📂 图片: $WORK_DIR/slides/"
echo "📝 Markdown: $WORK_DIR/doc.md"
echo "🖼️  素材: $WORK_DIR/assets/"
