#!/usr/bin/env python3
"""Fetch a Xiaohongshu goods detail page through the web-access CDP proxy.

Outputs (under --out, default .work/goods):
  goods.json   page title / url / full visible text / image index with local files
  gNN.png      product images (main gallery `arkgoods/...` + detail `b/...`), deduped

The page needs the logged-in Chrome session, so plain curl / WebFetch usually
returns an empty shell; always go through the proxy.

Usage:
  python fetch_goods.py "https://www.xiaohongshu.com/goods-detail/<id>?xsec_token=..." --out .work/goods
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"

EXTRACT_JS = r"""
(() => {
  const imgs = Array.from(document.images)
    .map(i => i.currentSrc || i.src || '')
    .filter(u => /xhscdn\.com/.test(u) && /(arkgoods\/|\/b\/)/.test(u));
  return JSON.stringify({
    title: document.title,
    url: location.href,
    text: (document.body.innerText || '').trim(),
    images: Array.from(new Set(imgs))
  });
})()
"""


def asset_key(url):
    m = re.search(r"/arkgoods/([0-9a-zA-Z]+)", url)
    if m:
        return ("arkgoods", m.group(1))
    m = re.search(r"/b/([0-9a-fA-F-]{8,})", url)
    if m:
        return ("b", m.group(1))
    return None


def download(url, dest, timeout=40):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    if len(data) < 2000:
        raise ValueError("suspiciously small file (%d bytes)" % len(data))
    with open(dest, "wb") as fh:
        fh.write(data)
    return len(data)


def main():
    ap = argparse.ArgumentParser(description="Fetch Xiaohongshu goods page text + images via CDP.")
    ap.add_argument("url", help="goods-detail share url (keep xsec_token if present)")
    ap.add_argument("--out", default=".work/goods", help="output directory (default .work/goods)")
    ap.add_argument("--width", type=int, default=1600, help="requested image width (default 1600)")
    ap.add_argument("--keep-tab", action="store_true", help="leave the goods tab open for manual inspection")
    ap.add_argument("--json", action="store_true", help="machine-readable summary")
    args = ap.parse_args()

    try:
        cdp.require_connected()
    except cdp.ProxyError as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        raise SystemExit(2)

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    target = cdp.new_tab(args.url)
    try:
        # SPA: wait until visible text stops being an empty shell
        cdp.wait_for(target, "(document.body && document.body.innerText.trim().length > 120)", timeout=40, label="goods page text")
        time.sleep(2.0)  # let lazy images settle
        data = cdp.eval_json(target, EXTRACT_JS)
    finally:
        if not args.keep_tab:
            cdp.close_tab(target)

    if not data.get("text"):
        print("ERROR: page returned no text; open the url manually in the logged-in Chrome to check login/captcha", file=sys.stderr)
        raise SystemExit(1)

    # main gallery (arkgoods) first, detail images (b/) after; stable within each group
    ordered = sorted(data.get("images", []), key=lambda u: 0 if "/arkgoods/" in u else 1)
    seen, images = set(), []
    idx = 0
    for raw in ordered:
        key = asset_key(raw)
        if not key or key in seen:
            continue
        seen.add(key)
        idx += 1
        kind, aid = key
        dl = "https://mall-i8.xhscdn.com/%s/%s?imageView2/2/w/%d/q/90/format/png" % (kind, aid, args.width)
        fname = "g%02d.png" % idx
        fpath = os.path.join(out_dir, fname)
        entry = {"index": idx, "kind": kind, "asset": aid, "file": fname, "src": raw, "download": dl}
        try:
            entry["bytes"] = download(dl, fpath)
        except Exception as exc:  # fall back to the URL the page itself loaded
            try:
                entry["bytes"] = download(raw, fpath)
                entry["downloaded_via"] = "page-src"
            except Exception as exc2:
                entry["error"] = "%s | fallback: %s" % (exc, exc2)
        images.append(entry)

    payload = {
        "source_url": args.url,
        "final_url": data.get("url", ""),
        "page_title": data.get("title", ""),
        "fetched_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "page_text": data.get("text", ""),
        "images": images,
    }
    with open(os.path.join(out_dir, "goods.json"), "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)

    ok = [i for i in images if "bytes" in i]
    if args.json:
        print(json.dumps({"goods_json": os.path.join(out_dir, "goods.json"), "text_chars": len(payload["page_text"]),
                          "images_total": len(images), "images_downloaded": len(ok)}, ensure_ascii=False))
    else:
        print("标题: " + payload["page_title"])
        print("页面文字: %d 字 -> %s" % (len(payload["page_text"]), os.path.join(out_dir, "goods.json")))
        print("图片: 共 %d 张，成功下载 %d 张" % (len(images), len(ok)))
        for i in images:
            print("  %s  %s/%s  %s" % (i["file"], i["kind"], i["asset"][:16], ("%.0f KB" % (i["bytes"] / 1024)) if "bytes" in i else "FAILED " + i.get("error", "")))


if __name__ == "__main__":
    main()
