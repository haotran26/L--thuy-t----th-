import asyncio
import re
import json
import pandas as pd
from typing import Dict, Any, Optional
from playwright.async_api import async_playwright, Page

# ---------- Helpers ----------
def parse_int_like(s: str) -> Optional[int]:
    if not s:
        return None
    s = s.strip().lower().replace(",", "")
    m = re.match(r"^([\d\.]+)\s*([kmb])?$", s)
    if m:
        num = float(m.group(1))
        suf = m.group(2)
        if suf == "k": num *= 1_000
        elif suf == "m": num *= 1_000_000
        elif suf == "b": num *= 1_000_000_000
        return int(num)
    digits = re.sub(r"\D+", "", s)
    return int(digits) if digits else None

def extract_hashtags_from_text(text: str) -> str:
    if not text: return ""
    tags = re.findall(r"#\w+", text)
    seen, out = set(), []
    for t in tags:
        if t not in seen:
            seen.add(t)
            out.append(t)
    return " ".join(out)

async def safe_inner_text(page: Page, selector: str) -> str:
    try:
        el = await page.query_selector(selector)
        if el:
            txt = await el.inner_text()
            return txt.strip()
    except Exception:
        pass
    return ""

async def first_attr(page: Page, selector: str, attr: str) -> str:
    try:
        el = await page.query_selector(selector)
        if el:
            val = await el.get_attribute(attr)
            return (val or "").strip()
    except Exception:
        pass
    return ""

async def get_meta(page: Page, name: str) -> str:
    v = await first_attr(page, f'meta[property="{name}"]', "content")
    if v: return v
    return await first_attr(page, f'meta[name="{name}"]', "content")

async def eval_counts(page: Page) -> Dict[str, Optional[int]]:
    data = {"likes": None, "comments": None, "shares": None, "views": None}
    selectors = {
        "likes": [
            '[data-e2e="like-count"]','strong[data-e2e="like-count"]',
            'button[aria-label*="likes"] span','button[aria-label*="thích"] span'
        ],
        "comments": [
            '[data-e2e="comment-count"]','strong[data-e2e="comment-count"]',
            'button[aria-label*="comments"] span','button[aria-label*="bình luận"] span'
        ],
        "shares": [
            '[data-e2e="share-count"]','strong[data-e2e="share-count"]',
            'button[aria-label*="shares"] span','button[aria-label*="chia sẻ"] span'
        ],
        "views": [
            '[data-e2e="video-views"]','strong[data-e2e="video-views"]',
            'span[aria-label*="views"]','span[aria-label*="lượt xem"]'
        ]
    }
    for key, sels in selectors.items():
        for sel in sels:
            txt = await safe_inner_text(page, sel)
            if txt:
                data[key] = parse_int_like(txt)
                break
    return data

# ---------- Main Extraction ----------
async def extract_video_info(page: Page, url: str) -> Dict[str, Any]:
    await page.goto(url, timeout=60_000)
    await page.wait_for_timeout(1500)

    og_title = await get_meta(page, "og:title")
    og_desc  = await get_meta(page, "og:description")
    caption  = await safe_inner_text(page, '[data-e2e="video-desc"]') or og_desc or ""
    counts   = await eval_counts(page)

    hashtags = extract_hashtags_from_text(caption or "") or extract_hashtags_from_text(og_desc or "")
    return {
        "video_url": url,
        "title": og_title or "",
        "caption": caption or "",
        "hashtags": hashtags,
        "views": counts["views"] or 0,
        "likes": counts["likes"] or 0,
        "comments": counts["comments"] or 0,
        "shares": counts["shares"] or 0,
    }

# ---------- Main Runner ----------
async def main():
    links = []
    print("Nhập link TikTok (gõ 'done' khi xong):")
    while True:
        s = input("> ").strip()
        if s.lower() == "done":
            break
        if s:
            links.append(s)
    if not links:
        print("Không có link nào, kết thúc.")
        return

    results = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            locale="vi-VN",
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        )
        page = await context.new_page()

        for url in links:
            print(f"→ Đang lấy dữ liệu: {url}")
            try:
                data = await extract_video_info(page, url)
                results.append(data)
            except Exception as e:
                print(f"  ❌ Lỗi: {e}")
                results.append({
                    "video_url": url, "title": "", "caption": "", "hashtags": "",
                    "views": 0, "likes": 0, "comments": 0, "shares": 0
                })

        await browser.close()

    df = pd.DataFrame(results)
    df.to_excel("tiktok_data.xlsx", index=False)
    print("\n✅ Đã lưu dữ liệu vào tiktok_data.xlsx")

if __name__ == "__main__":
    asyncio.run(main())
