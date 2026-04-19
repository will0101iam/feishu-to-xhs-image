#!/usr/bin/env python3
"""
generate_tags.py — 根据文章内容生成小红书话题标签

核心思路不是"提取文章关键词"，而是：
    1. 判断谁最可能是这篇文章的读者
    2. 这些读者平时在小红书搜什么、刷什么
    3. 小红书会给他们推什么标签的内容
    4. 你的标签就应该是那些词

输出: 逗号分隔的标签列表（可直接传给 publish_to_xhs.py --tags）

使用方式:
    # 独立使用（需要 OpenAI 兼容 API）
    python3 generate_tags.py doc.md

    # 或从 stdin 读
    cat doc.md | python3 generate_tags.py -

    # 指定数量
    python3 generate_tags.py doc.md --count 8

注意: 在 OpenCode/Claude Code 等 LLM 环境中，建议直接让 LLM 生成标签，
不需要调用本脚本。本脚本适用于纯命令行自动化场景。
"""

import argparse
import sys
from pathlib import Path

PROMPT_TEMPLATE = """你是一个小红书内容运营专家。给定一篇文章内容，你需要生成小红书话题标签（#标签）。

## 你的思考过程（不要输出思考过程，只输出最终标签）

1. **目标读者画像**：这篇文章谁会看？他们的职业、兴趣、关注点是什么？
2. **读者浏览习惯**：这些人平时在小红书搜什么、刷什么？他们的信息流里常出现什么话题？
3. **平台推荐逻辑**：小红书会给这类用户推什么标签的内容？
4. **标签策略**：
   - 大流量泛标签（1-2个）：如"AI"、"程序员"、"互联网" — 争取曝光
   - 精准领域标签（2-3个）：如"Claude Code"、"AI编程" — 精准触达目标用户
   - 热点/趋势标签（1-2个）：如"AI产品经理"、"提效工具" — 蹭当下热度
   - 场景标签（1-2个）：如"效率提升"、"副业" — 匹配用户搜索意图

## 规则

- 输出 {count} 个标签，用逗号分隔
- 每个标签是短词（2-6个字），不要加 #
- 不要输出解释，只输出逗号分隔的标签
- 标签要像真实小红书用户会搜索或点击的那种

## 文章内容

{content}

## 输出格式

标签1,标签2,标签3,...
"""


def generate_tags_prompt(content: str, count: int = 8) -> str:
    """生成用于 LLM 的标签生成 prompt"""
    # 截断过长内容
    if len(content) > 5000:
        content = content[:5000] + "\n\n[... 内容已截断 ...]"
    
    return PROMPT_TEMPLATE.format(content=content, count=count)


def main():
    parser = argparse.ArgumentParser(description="生成小红书话题标签")
    parser.add_argument("input", help="Markdown 文件或 '-' 读 stdin")
    parser.add_argument("--count", type=int, default=8, help="标签数量（默认 8）")
    parser.add_argument("--prompt-only", action="store_true",
                        help="只输出 prompt，不调用 API（用于手动给 LLM）")
    args = parser.parse_args()

    if args.input == "-":
        content = sys.stdin.read()
    else:
        content = Path(args.input).read_text("utf-8")

    prompt = generate_tags_prompt(content, args.count)

    if args.prompt_only:
        print(prompt)
        return

    # 尝试调用 API（支持 OpenAI 兼容接口）
    import os
    api_key = os.environ.get("OPENAI_API_KEY", "")
    api_base = os.environ.get("OPENAI_API_BASE", "https://api.openai.com/v1")
    model = os.environ.get("TAG_MODEL", "gpt-4o-mini")

    if not api_key:
        # 没有 API key，输出 prompt 让用户手动用
        print("[信息] 未设置 OPENAI_API_KEY，输出 prompt 供手动使用：", file=sys.stderr)
        print(prompt)
        return

    import json
    import urllib.request

    req = urllib.request.Request(
        f"{api_base}/chat/completions",
        data=json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
            "max_tokens": 200,
        }).encode(),
        method="POST"
    )
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", f"Bearer {api_key}")

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read())
            tags = result["choices"][0]["message"]["content"].strip()
            print(tags)
    except Exception as e:
        print(f"[错误] API 调用失败: {e}", file=sys.stderr)
        print("[信息] 输出 prompt 供手动使用：", file=sys.stderr)
        print(prompt)


if __name__ == "__main__":
    main()
