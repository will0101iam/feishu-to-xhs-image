#!/usr/bin/env python3
"""
publish_to_xhs.py — 自动上传图片到小红书创作者中心，填写标题/描述/标签，存草稿

使用方式:
    # 先启动 Chrome（一次性）:
    # macOS:
    #   /Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222
    # Linux:
    #   google-chrome --remote-debugging-port=9222
    # Windows:
    #   "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222
    
    # 然后运行脚本:
    python3 publish_to_xhs.py --title "标题" --desc "描述" --tags "标签1,标签2" --images output/*.png

依赖: pip install playwright && playwright install chromium
"""

import argparse
import asyncio
import glob
import os
import random
import sys
import time
from pathlib import Path


def check_dependencies():
    try:
        from playwright.async_api import async_playwright
        return True
    except ImportError:
        print("[错误] 请先安装 playwright:", file=sys.stderr)
        print("  pip install playwright", file=sys.stderr)
        print("  playwright install chromium", file=sys.stderr)
        sys.exit(1)


async def random_delay(min_s=1.0, max_s=3.0):
    """模拟人的随机操作间隔"""
    await asyncio.sleep(random.uniform(min_s, max_s))


async def connect_to_chrome(p, port=9222):
    """连接到已打开的 Chrome 浏览器（CDP 模式）"""
    cdp_url = f"http://127.0.0.1:{port}"
    try:
        browser = await p.chromium.connect_over_cdp(cdp_url)
        print(f"[信息] 已连接到本地 Chrome (port {port})")
        return browser
    except Exception as e:
        print(f"[错误] 无法连接到 Chrome (port {port})", file=sys.stderr)
        print(f"  错误信息: {e}", file=sys.stderr)
        print(f"", file=sys.stderr)
        print(f"  请先启动 Chrome 并开启调试端口:", file=sys.stderr)
        print(f"", file=sys.stderr)
        print(f"  macOS:", file=sys.stderr)
        print(f'    /Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome --remote-debugging-port={port}', file=sys.stderr)
        print(f"", file=sys.stderr)
        print(f"  Linux:", file=sys.stderr)
        print(f'    google-chrome --remote-debugging-port={port}', file=sys.stderr)
        print(f"", file=sys.stderr)
        print(f"  Windows:", file=sys.stderr)
        print(f'    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" --remote-debugging-port={port}', file=sys.stderr)
        print(f"", file=sys.stderr)
        print(f"  或者加 --standalone 参数使用独立 Chromium（不连接你的 Chrome）", file=sys.stderr)
        sys.exit(1)


async def main(args):
    from playwright.async_api import async_playwright

    print(f"[信息] 图片: {len(args.images)} 张")
    print(f"[信息] 标题: {args.title}")
    if args.desc:
        print(f"[信息] 描述: {args.desc[:80]}..." if len(args.desc) > 80 else f"[信息] 描述: {args.desc}")
    if args.tags:
        print(f"[信息] 标签: {', '.join(args.tags)}")
    print()

    async with async_playwright() as p:
        # ── 连接浏览器 ──────────────────────────────────
        if args.standalone:
            # 独立模式：启动新的 Chromium
            user_data_dir = os.path.expanduser("~/.xhs-publisher-profile")
            print("[信息] 正在启动独立 Chromium...")
            context = await p.chromium.launch_persistent_context(
                user_data_dir,
                headless=False,
                viewport={"width": 1440, "height": 900},
                args=["--disable-blink-features=AutomationControlled"],
            )
            page = context.pages[0] if context.pages else await context.new_page()
            browser = None
        else:
            # CDP 模式（默认）：连接你已打开的 Chrome
            browser = await connect_to_chrome(p, args.port)
            context = browser.contexts[0]
            page = await context.new_page()

        # ── 打开小红书创作者中心 ────────────────────────
        print("[信息] 正在打开小红书创作者中心...")
        await page.goto(
            "https://creator.xiaohongshu.com/publish/publish?source=official",
            wait_until="networkidle",
            timeout=30000
        )
        await random_delay(2, 4)

        # 检查是否需要登录
        current_url = page.url
        if "login" in current_url.lower():
            if args.standalone:
                print()
                print("=" * 60)
                print("  请在浏览器中扫码登录小红书")
                print("  登录成功后会自动继续...")
                print("=" * 60)
                print()
                try:
                    await page.wait_for_url("**/publish/**", timeout=120000)
                    print("[信息] 登录成功！")
                    await random_delay(2, 3)
                except:
                    print("[错误] 登录超时", file=sys.stderr)
                    await cleanup(browser, context, args.standalone)
                    return
            else:
                print("[错误] 小红书未登录。请先在 Chrome 中手动登录 creator.xiaohongshu.com",
                      file=sys.stderr)
                await cleanup(browser, context, args.standalone)
                return

        # ── 1. 上传图片 ──────────────────────────────────
        print(f"\n[Step 1/4] 上传 {len(args.images)} 张图片...")

        upload_input = page.locator('input[type="file"]').first
        abs_paths = [os.path.abspath(img) for img in args.images]
        await upload_input.set_input_files(abs_paths)

        # 等待上传完成
        print("[信息] 等待图片上传...")
        upload_done = False
        for attempt in range(45):  # 最多等 90 秒
            await asyncio.sleep(2)
            # 检测各种可能的图片容器选择器
            for selector in [
                '.img-container',
                '.upload-item',
                '[class*="image-item"]',
                '[class*="coverImg"]',
                '[class*="img-item"]',
                '.c-image',
            ]:
                try:
                    count = await page.locator(selector).count()
                    if count >= len(args.images):
                        print(f"[信息] ✅ 图片上传完成 ({count} 张)")
                        upload_done = True
                        break
                except:
                    pass
            if upload_done:
                break
            if attempt % 5 == 4:
                print(f"[信息] 还在上传中... ({attempt * 2}s)")
        
        if not upload_done:
            print("[警告] 无法确认上传状态，继续后续操作...")

        await random_delay(1, 2)

        # ── 2. 填写标题 ──────────────────────────────────
        print(f"\n[Step 2/4] 填写标题: {args.title}")

        title_filled = False
        # 尝试多种标题输入方式
        title_selectors = [
            '[placeholder*="标题"]',
            'input.c-input_inner',
            '#title-input',
            '[class*="title"] input',
            'input[maxlength="20"]',
        ]
        for sel in title_selectors:
            try:
                el = page.locator(sel).first
                if await el.is_visible(timeout=1000):
                    await el.click()
                    await random_delay(0.3, 0.6)
                    await el.fill("")
                    await el.press_sequentially(args.title, delay=random.randint(80, 180))
                    title_filled = True
                    print("[信息] ✅ 标题已填写")
                    break
            except:
                continue

        if not title_filled:
            # 最后尝试：点击包含"标题"文字的元素
            try:
                await page.click('text="填写标题"', timeout=2000)
                await page.keyboard.type(args.title, delay=random.randint(80, 180))
                title_filled = True
                print("[信息] ✅ 标题已填写（点击文本方式）")
            except:
                print("[警告] ⚠️ 标题自动填写失败，请手动输入")

        await random_delay(1, 2)

        # ── 3. 填写描述 + 标签 ───────────────────────────
        desc_text = args.desc or ""
        print(f"\n[Step 3/4] 填写描述和标签...")

        desc_filled = False
        desc_selectors = [
            '.ql-editor',
            '[contenteditable="true"]',
            '[placeholder*="正文"]',
            '[placeholder*="描述"]',
            '#post-textarea',
        ]
        for sel in desc_selectors:
            try:
                el = page.locator(sel).first
                if await el.is_visible(timeout=1000):
                    await el.click()
                    await random_delay(0.3, 0.6)
                    
                    # 输入描述
                    if desc_text:
                        await page.keyboard.type(desc_text, delay=random.randint(20, 60))
                        await random_delay(0.5, 1.0)
                    
                    # 输入标签
                    if args.tags:
                        for tag in args.tags:
                            await page.keyboard.type(f" #{tag}", delay=random.randint(80, 150))
                            await random_delay(1.5, 2.5)
                            
                            # 尝试点击话题推荐列表的第一个
                            topic_clicked = False
                            topic_selectors = [
                                '[class*="topic-item"]',
                                '[class*="suggest-item"]',
                                '[class*="hash-tag-item"]',
                                '[class*="topic-list"] li',
                                '[class*="publish-topic"] [class*="item"]',
                            ]
                            for ts in topic_selectors:
                                try:
                                    first_topic = page.locator(ts).first
                                    if await first_topic.is_visible(timeout=2000):
                                        await first_topic.click()
                                        topic_clicked = True
                                        print(f"[信息] ✅ 已添加标签: #{tag}")
                                        break
                                except:
                                    continue
                            
                            if not topic_clicked:
                                # 没找到下拉列表，按回车确认
                                print(f"[信息] 标签 #{tag} 已输入（未匹配到推荐话题）")
                            
                            await random_delay(0.5, 1.0)
                    
                    desc_filled = True
                    print("[信息] ✅ 描述已填写")
                    break
            except:
                continue

        if not desc_filled:
            print("[警告] ⚠️ 描述自动填写失败，请手动输入")

        await random_delay(1, 2)

        # ── 4. 存草稿 ───────────────────────────────────
        action = "发布" if args.publish else "存草稿"
        print(f"\n[Step 4/4] {action}...")

        saved = False
        btn_selectors = [
            f'button:has-text("{action}")',
            f'[class*="btn"]:has-text("{action}")',
            f'text="{action}"',
        ]
        
        # 如果是存草稿，还可能是"保存草稿"
        if not args.publish:
            btn_selectors.extend([
                'button:has-text("保存草稿")',
                '[class*="btn"]:has-text("保存")',
                'button:has-text("草稿")',
            ])

        for sel in btn_selectors:
            try:
                btn = page.locator(sel).first
                if await btn.is_visible(timeout=2000):
                    await btn.click()
                    saved = True
                    await random_delay(2, 4)
                    print(f"[信息] ✅ {action}成功！")
                    break
            except:
                continue

        if not saved:
            print(f"[警告] ⚠️ 未能自动点击「{action}」按钮，请手动操作")

        # ── 结束 ────────────────────────────────────────
        if args.wait > 0:
            print(f"\n[信息] 浏览器页面将在 {args.wait} 秒后关闭...")
            await asyncio.sleep(args.wait)
            await page.close()
        else:
            print(f"\n[信息] 操作完成。页面保持打开，你可以检查和手动调整。")
            # CDP 模式下不关闭页面，让用户自己看
        
        # 清理
        if browser:
            browser.close  # CDP 模式下不真正关闭浏览器
        elif not args.standalone:
            pass
        else:
            await context.close()
        
        print("[信息] 🎉 完成！")


async def cleanup(browser, context, standalone):
    if standalone:
        await context.close()


def parse_args():
    parser = argparse.ArgumentParser(
        description="自动上传图片到小红书创作者中心并存草稿",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 先启动带调试端口的 Chrome（macOS）:
  /Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome --remote-debugging-port=9222

  # 然后运行:
  python3 publish_to_xhs.py --title "标题" --desc "描述" --tags "AI,Claude" --images output/*.png

  # 或使用独立 Chromium（不连接你的 Chrome）:
  python3 publish_to_xhs.py --standalone --title "标题" --images output/*.png
"""
    )
    parser.add_argument("--title", required=True, help="笔记标题")
    parser.add_argument("--desc", default="", help="笔记描述/正文")
    parser.add_argument("--tags", default="", help="话题标签，逗号分隔（如 'AI,Claude Code,产品经理'）")
    parser.add_argument("--images", nargs="+", required=True, help="图片文件路径")
    parser.add_argument("--publish", action="store_true", help="直接发布（默认存草稿）")
    parser.add_argument("--wait", type=int, default=0,
                        help="操作完成后等待N秒再关闭页面（0=不自动关闭）")
    parser.add_argument("--port", type=int, default=9222,
                        help="Chrome 调试端口（默认 9222）")
    parser.add_argument("--standalone", action="store_true",
                        help="使用独立 Chromium 而非连接本地 Chrome")
    args = parser.parse_args()

    # 展开通配符
    expanded = []
    for pattern in args.images:
        matches = sorted(glob.glob(pattern))
        expanded.extend(matches if matches else [pattern])
    args.images = expanded

    for img in args.images:
        if not os.path.isfile(img):
            print(f"[错误] 图片不存在: {img}", file=sys.stderr)
            sys.exit(1)

    if len(args.images) > 18:
        print(f"[错误] 小红书最多 18 张图，当前 {len(args.images)} 张", file=sys.stderr)
        sys.exit(1)

    args.tags = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else []
    return args


if __name__ == "__main__":
    check_dependencies()
    args = parse_args()
    asyncio.run(main(args))
