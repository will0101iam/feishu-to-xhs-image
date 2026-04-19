#!/usr/bin/env python3
"""
fetch_feishu_doc.py — 通过飞书开放 API 读取文档纯文本内容

使用方式:
    python3 fetch_feishu_doc.py "https://xxx.larkoffice.com/docx/xxx"
    python3 fetch_feishu_doc.py "https://xxx.larkoffice.com/wiki/xxx"

环境变量（二选一）:
    FEISHU_APP_ID + FEISHU_APP_SECRET    — 自动获取 tenant_access_token
    FEISHU_TOKEN                          — 直接指定 tenant_access_token

输出: 文档纯文本内容到 stdout，可管道给 render_slides.py

依赖: 纯 Python 标准库，零依赖
"""

import json
import mimetypes
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API_BASE = "https://open.feishu.cn/open-apis"
IMAGE_EXT_BY_TYPE = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
    "image/svg+xml": ".svg",
}


SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def _req(method: str, url: str, headers: dict | None = None, body: dict | None = None) -> dict:
    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json; charset=utf-8")
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=30, context=SSL_CTX) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        print(f"[错误] HTTP {e.code}: {err_body}", file=sys.stderr)
        sys.exit(1)


def _download_binary(url: str, headers: dict | None = None) -> tuple[bytes, object]:
    req = urllib.request.Request(url, method="GET")
    if headers:
        for k, v in headers.items():
            req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=30, context=SSL_CTX) as resp:
        return resp.read(), resp.headers


def get_tenant_token(app_id: str, app_secret: str) -> str:
    url = f"{API_BASE}/auth/v3/tenant_access_token/internal"
    resp = _req("POST", url, body={"app_id": app_id, "app_secret": app_secret})
    if resp.get("code", -1) != 0:
        print(f"[错误] 获取 token 失败: {resp}", file=sys.stderr)
        sys.exit(1)
    return resp["tenant_access_token"]


def parse_feishu_url(url: str) -> tuple[str, str]:
    url = url.strip().rstrip("/")

    m = re.search(r"/wiki/([A-Za-z0-9]+)", url)
    if m:
        return ("wiki", m.group(1))

    m = re.search(r"/(?:docx|docs)/([A-Za-z0-9]+)", url)
    if m:
        return ("docx", m.group(1))

    print(f"[错误] 无法解析 URL: {url}", file=sys.stderr)
    print("支持的格式: /docx/TOKEN, /docs/TOKEN, /wiki/TOKEN", file=sys.stderr)
    sys.exit(1)


def resolve_wiki_to_docx(token: str, headers: dict) -> str:
    url = f"{API_BASE}/wiki/v2/spaces/get_node?token={token}"
    resp = _req("GET", url, headers=headers)
    if resp.get("code", -1) != 0:
        print(f"[错误] 解析 wiki 节点失败: {resp.get('msg', resp)}", file=sys.stderr)
        sys.exit(1)
    node = resp.get("data", {}).get("node", {})
    obj_type = node.get("obj_type", "")
    obj_token = node.get("obj_token", "")
    title = node.get("title", "")

    if obj_type not in ("docx", "doc"):
        print(f"[警告] Wiki 节点类型为 {obj_type}（标题: {title}），仅支持 docx/doc 类型", file=sys.stderr)

    print(f"[信息] Wiki 节点: {title} (type={obj_type}, token={obj_token})", file=sys.stderr)
    return obj_token


def get_doc_raw_content(document_id: str, headers: dict) -> str:
    url = f"{API_BASE}/docx/v1/documents/{document_id}/raw_content"
    resp = _req("GET", url, headers=headers)
    if resp.get("code", -1) != 0:
        msg = resp.get("msg", "")
        print(f"[错误] 获取文档内容失败 (code={resp.get('code')}): {msg}", file=sys.stderr)
        if "forbidden" in msg.lower() or resp.get("code") == 1770032:
            print("\n可能的原因:", file=sys.stderr)
            print("  1. 应用未获得文档权限 → 给应用添加 docx:document:readonly 权限", file=sys.stderr)
            print("  2. 文档未对应用开放 → 文档分享设置中添加应用为协作者", file=sys.stderr)
            print("  3. 应用未发布上线 → 飞书开放平台提交发布并审批", file=sys.stderr)
        sys.exit(1)
    return resp.get("data", {}).get("content", "")


def get_doc_blocks(document_id: str, headers: dict) -> list:
    blocks = []
    page_token = ""
    while True:
        url = f"{API_BASE}/docx/v1/documents/{document_id}/blocks?page_size=500"
        if page_token:
            url += f"&page_token={page_token}"
        resp = _req("GET", url, headers=headers)
        if resp.get("code", -1) != 0:
            print(f"[错误] 获取文档块失败: {resp.get('msg', resp)}", file=sys.stderr)
            sys.exit(1)
        data = resp.get("data", {})
        blocks.extend(data.get("items", []))
        if not data.get("has_more", False):
            break
        page_token = data.get("page_token", "")
    return blocks


def _guess_image_ext(headers) -> str:
    content_type = (headers.get_content_type() or "").lower()
    if content_type in IMAGE_EXT_BY_TYPE:
        return IMAGE_EXT_BY_TYPE[content_type]
    guessed = mimetypes.guess_extension(content_type) or ".png"
    return ".jpg" if guessed == ".jpe" else guessed


def download_doc_image(file_token: str, headers: dict, image_dir: str, index: int) -> str | None:
    url = f"{API_BASE}/drive/v1/medias/{file_token}/download"
    try:
        data, resp_headers = _download_binary(url, headers=headers)
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        print(f"[警告] 下载图片失败 {file_token}: HTTP {e.code} {err_body}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"[警告] 下载图片失败 {file_token}: {e}", file=sys.stderr)
        return None

    out_dir = Path(image_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = _guess_image_ext(resp_headers)
    filename = f"image_{index:03d}{ext}"
    out_path = out_dir / filename
    out_path.write_bytes(data)
    return out_path.name


def blocks_to_markdown(blocks: list, headers: dict | None = None, image_dir: str | None = None) -> str:
    lines: list[str] = []
    image_index = 0
    ordered_counters: dict[int, int] = {}
    block_map = {block.get("block_id"): block for block in blocks}

    def _extract_text(elements: list) -> str:
        parts = []
        for el in elements:
            if "text_run" in el:
                tr = el["text_run"]
                content = tr.get("content", "")
                style = tr.get("text_element_style", {})
                if style.get("bold"):
                    content = f"**{content}**"
                if style.get("italic"):
                    content = f"*{content}*"
                if style.get("strikethrough"):
                    content = f"~~{content}~~"
                if style.get("inline_code"):
                    content = f"`{content}`"
                link = style.get("link", {})
                if link.get("url"):
                    url = urllib.parse.unquote(link["url"])
                    content = f"[{content}]({url})"
                parts.append(content)
            elif "mention_doc" in el:
                url = el["mention_doc"].get("url", "")
                parts.append(f"[文档链接]({url})")
            elif "equation" in el:
                parts.append(f"${el['equation'].get('content', '')}$")
        return "".join(parts)

    def _append_line(line: str, blank_before: bool = False, blank_after: bool = False):
        if blank_before and lines and lines[-1] != "":
            lines.append("")
        lines.append(line)
        if blank_after:
            lines.append("")

    def _indent_level(block: dict) -> int:
        for key in ("bullet", "ordered"):
            style = block.get(key, {}).get("style", {})
            if isinstance(style, dict):
                for field in ("indent_level", "level"):
                    value = style.get(field)
                    if isinstance(value, int):
                        return max(value, 0)
        return 0

    prev_type = None
    for block in blocks:
        bt = block.get("block_type", 0)
        parent = block_map.get(block.get("parent_id"))
        in_quote = bool(parent and "quote_container" in parent)
        if "ordered" not in block:
            ordered_counters = {}

        if bt == 1:
            continue

        if "text" in block:
            text = _extract_text(block.get("text", {}).get("elements", []))
            text = text if text.strip() else ""
            _append_line(f"> {text}" if in_quote and text else text)

        elif any(key.startswith("heading") for key in block.keys()):
            level = 3
            heading_data = {}
            for hkey in [f"heading{level}", "heading1", "heading2", "heading3", "heading4", "heading5", "heading6"]:
                if hkey in block:
                    heading_data = block[hkey]
                    if hkey.startswith("heading") and hkey[7:].isdigit():
                        level = int(hkey[7:])
                    break
            text = _extract_text(heading_data.get("elements", []))
            _append_line(f"{'#' * level} {text}", blank_before=True, blank_after=True)

        elif "bullet" in block:
            text = _extract_text(block.get("bullet", {}).get("elements", []))
            indent = "  " * _indent_level(block)
            _append_line(f"{indent}- {text}")

        elif "ordered" in block:
            text = _extract_text(block.get("ordered", {}).get("elements", []))
            level = _indent_level(block)
            ordered_counters = {k: v for k, v in ordered_counters.items() if k <= level}
            style = block.get("ordered", {}).get("style", {})
            sequence = style.get("sequence")
            try:
                ordered_counters[level] = int(sequence)
            except (TypeError, ValueError):
                ordered_counters[level] = ordered_counters.get(level, 0) + 1
            indent = "  " * level
            _append_line(f"{indent}{ordered_counters[level]}. {text}")

        elif "code" in block:
            code_data = block.get("code", {})
            text = _extract_text(code_data.get("elements", []))
            lang = code_data.get("style", {}).get("language", "")
            lang_map = {
                1: "python", 2: "java", 3: "javascript", 4: "go", 5: "c", 6: "cpp",
                7: "csharp", 8: "ruby", 9: "swift", 10: "kotlin", 11: "rust",
                12: "typescript", 13: "bash", 14: "sql", 15: "html", 16: "css",
                17: "json", 18: "yaml", 19: "xml", 20: "markdown", 22: "php",
            }
            _append_line(f"```{lang_map.get(lang, '')}", blank_before=True)
            _append_line(text)
            _append_line("```", blank_after=True)

        elif "quote" in block:
            text = _extract_text(block.get("quote", {}).get("elements", []))
            _append_line(f"> {text}")

        elif bt == 34 or "quote_container" in block:
            pass

        elif "divider" in block or bt == 13:
            _append_line("---", blank_before=True, blank_after=True)

        elif "image" in block:
            img_token = block.get("image", {}).get("token", "")
            image_index += 1
            if img_token and headers and image_dir:
                local_name = download_doc_image(img_token, headers, image_dir, image_index)
                if local_name:
                    rel_path = f"{Path(image_dir).name}/{local_name}"
                    _append_line(f"![image]({rel_path})", blank_before=prev_type != 14, blank_after=True)
                    prev_type = bt
                    continue
            if img_token:
                _append_line(f"![image]({img_token})", blank_before=prev_type != 14, blank_after=True)

        elif bt == 17:
            todo = block.get("todo", {})
            text = _extract_text(todo.get("elements", []))
            done = todo.get("style", {}).get("done", False)
            check = "x" if done else " "
            _append_line(f"- [{check}] {text}")

        prev_type = bt

    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="通过飞书开放 API 读取文档内容",
        epilog="示例: python3 fetch_feishu_doc.py https://xxx.larkoffice.com/wiki/xxx",
    )
    parser.add_argument("url", help="飞书文档 URL")
    parser.add_argument("--raw", action="store_true", help="输出纯文本（默认输出 Markdown）")
    parser.add_argument("--app-id", default=None, help="App ID (或设 FEISHU_APP_ID 环境变量)")
    parser.add_argument("--app-secret", default=None, help="App Secret (或设 FEISHU_APP_SECRET 环境变量)")
    parser.add_argument("--token", default=None, help="直接指定 tenant_access_token (或设 FEISHU_TOKEN 环境变量)")
    parser.add_argument("--image-dir", default=None, help="下载飞书文档中的图片到指定目录，并在 Markdown 中写入相对路径")
    args = parser.parse_args()

    token = args.token or os.environ.get("FEISHU_TOKEN", "")
    if not token:
        app_id = args.app_id or os.environ.get("FEISHU_APP_ID", "")
        app_secret = args.app_secret or os.environ.get("FEISHU_APP_SECRET", "")
        if not app_id or not app_secret:
            print("[错误] 请设置环境变量 FEISHU_APP_ID + FEISHU_APP_SECRET，或 FEISHU_TOKEN", file=sys.stderr)
            print("\n例:", file=sys.stderr)
            print("  export FEISHU_APP_ID=cli_xxx", file=sys.stderr)
            print("  export FEISHU_APP_SECRET=xxx", file=sys.stderr)
            sys.exit(1)
        print("[信息] 正在获取 tenant_access_token...", file=sys.stderr)
        token = get_tenant_token(app_id, app_secret)
        print("[信息] token 获取成功", file=sys.stderr)

    headers = {"Authorization": f"Bearer {token}"}
    doc_type, doc_token = parse_feishu_url(args.url)
    print(f"[信息] 文档类型: {doc_type}, token: {doc_token}", file=sys.stderr)

    document_id = resolve_wiki_to_docx(doc_token, headers) if doc_type == "wiki" else doc_token

    if args.raw:
        print(get_doc_raw_content(document_id, headers))
        return

    print("[信息] 正在获取文档块...", file=sys.stderr)
    blocks = get_doc_blocks(document_id, headers)
    print(f"[信息] 共 {len(blocks)} 个块", file=sys.stderr)
    print(blocks_to_markdown(blocks, headers=headers, image_dir=args.image_dir))


if __name__ == "__main__":
    main()
