#!/usr/bin/env python3
"""Fill a finished short video into the Xiaohongshu creator VIDEO publish page.

STRICTLY STOPS BEFORE PUBLISHING by default. It:
  1. opens the video publish page in a background tab (does not touch user's tabs)
  2. uploads the MP4 through `input.upload-input` and waits for the editor
  3. opens the cover modal (`编辑封面`), uploads a custom 3:4 cover image, clicks `完成`
  4. sets the title (native setter), inserts the body into the tiptap editor
  5. adds real topic tags one by one (suggestion panel -> `a.tiptap-topic[data-topic]`)
  6. reads everything back, saves screenshots and prints a summary; the tab stays open

Publishing only happens when the user has confirmed and you pass
`--click-only <target> --publish --xy X,Y` (X,Y = red 发布 button centre read off
the screenshot).

Video note markdown (same six sections as the image-note skill):
  ## 标题候选 / ## 正文 / ## 话题标签 / ## 封面文案 / ## 配图与拍摄脚本 / ## 元信息
`## 配图与拍摄脚本` first image `图1（path/to/cover.jpg）` is used as the cover.

Examples:
  python upload_video.py --video out/redbull.mp4 --cover out/cover.jpg --note 发布文案.md
  python upload_video.py --video v.mp4 --cover c.jpg --note n.md --dry-run
  python upload_video.py --note n.md --tags F1 红牛车队 维斯塔潘 --title "标题"
  python upload_video.py --note n.md --click-only <target> --publish --xy 774,627
"""
import argparse
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cdp  # noqa: E402
import constants as C  # noqa: E402

PUBLISH_URL = "https://creator.xiaohongshu.com/publish/publish?from=homepage&target=video"
TITLE_SELECTOR = 'input[placeholder="填写标题会有更多赞哦"]'
EDITOR_SELECTOR = ".tiptap.ProseMirror"
IMAGE_INPUT_SELECTOR = 'input.upload-input[accept*="image"]'


# ----------------------------------------------------------------------------- parsing
def parse_note(text):
    parsed = C.parse_note(text)
    secs = parsed["sections"]

    def lines_of(key):
        return [ln.strip() for ln in secs.get(key, {}).get("lines", [])]

    title_candidates = []
    for ln in lines_of("标题候选"):
        m = re.match(r"^(?:[-*+]|\d+[.、)])\s*(.+)$", ln)
        if m and m.group(1).strip():
            title_candidates.append(m.group(1).strip())

    body_lines = [ln.strip() for ln in secs.get("正文", {}).get("lines", [])]
    while body_lines and not body_lines[0]:
        body_lines.pop(0)
    while body_lines and not body_lines[-1]:
        body_lines.pop()
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(body_lines)).strip()

    tags = []
    for ln in lines_of("话题标签"):
        for t in re.findall(r"#\s*([^\s#]+)", ln):
            if t not in tags:
                tags.append(t)

    images = []
    for ln in lines_of("配图"):
        for m in re.finditer(r"图\s*(\d+)\s*[（(]\s*([^）)]+?\.(?:png|jpe?g|webp))\s*[）)]", ln, re.IGNORECASE):
            images.append((int(m.group(1)), m.group(2).strip()))
    images = [p for _, p in sorted(images)]

    return {
        "title_candidates": title_candidates,
        "title": title_candidates[0] if title_candidates else None,
        "body": body,
        "tags": tags,
        "images": images,
    }


# ----------------------------------------------------------------------------- JS payloads
PAGE_READY_JS = "!!document.querySelector('input.upload-input')"

AFTER_UPLOAD_JS = r"""
(() => {
  const ed = document.querySelector('.tiptap.ProseMirror');
  const ti = document.querySelector('input[placeholder="填写标题会有更多赞哦"]');
  const t = document.body.innerText || '';
  const fail = /上传失败|上传出错|视频上传失败|格式不支持|文件过大/.test(t);
  const busy = /上传中|转码中/.test(t);
  return JSON.stringify({ ok: !!(ed && ti) && !busy && !fail, fail, busy, hasEditor: !!ed });
})()
"""

COVER_OPEN_JS = r"""
(() => {
  const e = document.querySelector('.cover-edit-entry');
  if (!e) return JSON.stringify({ ok: false, reason: 'no .cover-edit-entry' });
  e.click();
  return JSON.stringify({ ok: true });
})()
"""

COVER_MODAL_JS = r"""
(() => {
  const m = document.querySelector('.d-modal');
  if (!m || !m.offsetParent) return JSON.stringify({ open: false });
  const t = m.innerText || '';
  return JSON.stringify({ open: true, ready: t.includes('设置封面') && t.includes('完成'), hasDone: Array.from(m.querySelectorAll('button, .d-button')).some(x => (x.innerText || '').trim() === '完成') });
})()
"""

COVER_DONE_JS = r"""
(() => {
  const m = document.querySelector('.d-modal');
  if (!m) return 'no-modal';
  const b = Array.from(m.querySelectorAll('button, .d-button')).find(x => (x.innerText || '').trim() === '完成' && x.offsetParent);
  if (!b) return 'no-done-button';
  b.click();
  return 'clicked';
})()
"""

COVER_STATE_JS = r"""
(() => {
  const t = document.body.innerText || '';
  const m = t.match(/封面(效果评估[^\n]{0,24}|[^\n]{0,10}问题[^\n]{0,16})/);
  const modal = document.querySelector('.d-modal');
  return JSON.stringify({ hint: m ? m[0] : null, modalInDom: !!modal });
})()
"""

def js_set_title(title):
    return (
        "(() => { const el = document.querySelector(%s); if (!el) return JSON.stringify({ok:false,reason:'no title input'});"
        " const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;"
        " setter.call(el, %s); el.dispatchEvent(new Event('input', {bubbles:true})); el.dispatchEvent(new Event('change', {bubbles:true}));"
        " return JSON.stringify({ok:true, value: el.value, len: el.value.length}); })()"
    ) % (json.dumps(TITLE_SELECTOR), json.dumps(title, ensure_ascii=False))


def js_set_body(body):
    return (
        "(() => { const ed = document.querySelector('%s'); if (!ed) return JSON.stringify({ok:false,reason:'no editor'});"
        " ed.focus(); const sel = window.getSelection(); const r = document.createRange();"
        " r.selectNodeContents(ed); r.collapse(false); sel.removeAllRanges(); sel.addRange(r);"
        " const ok = document.execCommand('insertText', false, %s);"
        " return JSON.stringify({ok: ok, len: (ed.innerText||'').replace(/\\s+/g,'').length}); })()"
    ) % (EDITOR_SELECTOR, json.dumps(body, ensure_ascii=False))


CURRENT_JS = r"""
(() => {
  const ed = document.querySelector('.tiptap.ProseMirror');
  const ti = document.querySelector('input[placeholder="填写标题会有更多赞哦"]');
  const topics = ed ? Array.from(ed.querySelectorAll('.tiptap-topic')).length : 0;
  const txt = ed ? (ed.innerText || '').replace(/\u00a0/g, ' ').trim() : '';
  return JSON.stringify({ titleVal: ti ? ti.value : null, edLen: txt.length, topics });
})()
"""

ED_STATE = r"""(() => { const ed=document.querySelector('.tiptap.ProseMirror'); return JSON.stringify({tail:(ed.innerText||'').slice(-70), n: ed.querySelectorAll('.tiptap-topic').length}); })()"""

TAG_INSERT = r"""(() => { const ed=document.querySelector('.tiptap.ProseMirror'); if(!ed) return 'no-editor'; ed.focus(); const r=document.createRange(); r.selectNodeContents(ed); r.collapse(false); const s=window.getSelection(); s.removeAllRanges(); s.addRange(r); document.execCommand('insertText', false, ' #' + __KW__); return 'ok'; })()"""

TAG_PANEL = r"""(() => { const items=Array.from(document.querySelectorAll('.item')).map(it => { const n=it.querySelector('.name'); return n ? (n.innerText||'').trim() : (it.innerText||'').trim().split('\n')[0]; }); return JSON.stringify({names:Array.from(new Set(items)).slice(0,40)}); })()"""

TAG_CLICK = r"""(() => { const want = __WANT__; const items=Array.from(document.querySelectorAll('.item')); const it = items.find(i => { const n=i.querySelector('.name'); return n && (n.innerText||'').trim().toLowerCase() === want.toLowerCase(); }); if (!it) return 'not-found'; const n = it.querySelector('.name'); (n || it).click(); return 'clicked:' + (n ? n.innerText.trim() : ''); })()"""

TAG_DELETE_BACK = r"""(() => { const ed=document.querySelector('.tiptap.ProseMirror'); if(!ed) return 'no-editor'; ed.focus(); const r=document.createRange(); r.selectNodeContents(ed); r.collapse(false); const s=window.getSelection(); s.removeAllRanges(); s.addRange(r); const k = __N__; for (let i=0;i<k;i++) document.execCommand('delete'); return 'deleted'; })()"""

BLUR_TOP_JS = r"""(() => { const ed=document.querySelector('.tiptap.ProseMirror'); if (ed) ed.blur(); const el=document.querySelector('.publish-page'); if (el) el.scrollTop=0; window.scrollTo(0,0); return 'ok'; })()"""

SCROLL_JS = r"""(() => { const el=document.querySelector('.publish-page') || document.scrollingElement; el.scrollTop = 560; window.scrollTo(0, 560); return el.scrollTop; })()"""

VERIFY_JS = r"""
(() => {
  const ti = document.querySelector('input[placeholder="填写标题会有更多赞哦"]');
  const ed = document.querySelector('.tiptap.ProseMirror');
  if (!ed) return JSON.stringify({ error: 'no editor' });
  const topics = Array.from(ed.querySelectorAll('.tiptap-topic')).map(a => {
    let d = {};
    try { d = JSON.parse(a.getAttribute('data-topic') || '{}'); } catch (e) {}
    return { name: d.name || (a.innerText || '').replace('[话题]#', ''), id: d.id || '', link: d.link || '' };
  });
  const paras = Array.from(ed.querySelectorAll('p')).map(p => (p.innerText || '').trim());
  const plain = paras.filter(Boolean).join('').replace(/#[^#\s]+\[话题\]#/g, '').replace(/\s+/g, '');
  const counter = (document.body.innerText.match(/\d+\s*\/\s*1000/) || [null])[0];
  return JSON.stringify({
    url: location.href,
    title: ti ? ti.value : null,
    titleLen: ti ? ti.value.length : null,
    paras,
    bodyCharsNoSpace: plain.length,
    counter: counter ? counter.replace(/\s+/g, '') : null,
    topics
  });
})()
"""


# ----------------------------------------------------------------------------- steps
def state(target):
    return cdp.eval_json(target, ED_STATE)


def upload_and_wait(target, video, timeout=240):
    """Upload the MP4 through the page file input and wait until the editor exists."""
    cdp.set_files(target, "input.upload-input", [video], timeout=180)
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        time.sleep(1.5)
        try:
            last = cdp.eval_json(target, AFTER_UPLOAD_JS)
        except cdp.ProxyError:
            continue
        if last.get("ok"):
            return last
        if last.get("fail"):
            raise cdp.ProxyError("upload reported failure on page: %s" % json.dumps(last, ensure_ascii=False))
    raise cdp.ProxyError("timeout waiting for video upload/processing (%ss), last=%s" % (timeout, json.dumps(last, ensure_ascii=False)))


def set_cover(target, cover_path, wait=20.0):
    """Open the cover modal, upload a custom cover image, click 完成."""
    res = {"ok": False, "path": cover_path}
    if not os.path.isfile(cover_path):
        res["reason"] = "cover file not found"
        return res
    r = cdp.eval_json(target, COVER_OPEN_JS)
    if not r.get("ok"):
        res["reason"] = r.get("reason") or "cannot open cover modal"
        return res
    deadline = time.time() + wait
    modal = None
    while time.time() < deadline:
        time.sleep(0.6)
        modal = cdp.eval_json(target, COVER_MODAL_JS)
        if modal.get("open") and modal.get("hasDone"):
            break
    else:
        res["reason"] = "cover modal did not open / no 完成 button"
        return res
    time.sleep(0.6)
    cdp.set_files(target, IMAGE_INPUT_SELECTOR, [cover_path], timeout=60)
    time.sleep(2.8)                      # let the editor load the uploaded image
    clicked = cdp.evaljs(target, COVER_DONE_JS)
    res["done_click"] = clicked
    if clicked != "clicked":
        res["reason"] = "完成 click failed: %s" % clicked
        return res
    # Success signal: the cover card reports an evaluation hint ("封面效果评估中/通过…")
    # or the modal node is gone from the DOM. (offsetParent is unreliable here: the
    # modal is removed asynchronously and may briefly linger.)
    deadline = time.time() + wait
    while time.time() < deadline:
        time.sleep(0.7)
        try:
            st = cdp.eval_json(target, COVER_STATE_JS)
        except cdp.ProxyError:
            continue
        hint = st.get("hint") or ""
        if hint and ("评估" in hint or "通过" in hint or "问题" in hint):
            res["ok"] = True
            res["page_hint"] = hint
            break
        if not st.get("modalInDom"):
            res["ok"] = True
            break
    if not res["ok"]:
        res["reason"] = "cover modal did not close / no '封面效果评估' hint after 完成"
    return res


def add_tag(target, kw, timeout=20.0, verbose=False):
    """Add one real topic tag. Never deletes editor text it did not insert."""
    st0 = state(target)
    before = st0["n"]
    inserted = False
    for _ in range(2):
        cdp.evaljs(target, TAG_INSERT.replace("__KW__", json.dumps(kw, ensure_ascii=False)))
        time.sleep(0.9)
        st = state(target)
        if kw in st["tail"] and st["n"] == before:
            inserted = True
            break
        time.sleep(0.8)
    if not inserted:
        return {"ok": False, "kw": kw, "reason": "insert did not land", "tail": st["tail"][-40:]}

    t0 = time.time()
    seen = []
    hit = False
    while time.time() - t0 < timeout:
        try:
            p = cdp.eval_json(target, TAG_PANEL)
        except cdp.ProxyError:
            p = {"names": []}
        seen = p.get("names", [])
        if ("#" + kw).lower() in [s.lower() for s in seen]:
            hit = True
            break
        time.sleep(0.8)
    if not hit:
        st = state(target)
        if st["tail"].rstrip().endswith("#" + kw) and st["n"] == before:   # only remove what we verified
            cdp.evaljs(target, TAG_DELETE_BACK.replace("__N__", str(len(kw) + 2)))
        return {"ok": False, "kw": kw, "reason": "no exact suggestion", "seen": seen[:25]}

    click = cdp.evaljs(target, TAG_CLICK.replace("__WANT__", json.dumps("#" + kw, ensure_ascii=False)))
    t1 = time.time()
    after = before
    while time.time() - t1 < 8:
        time.sleep(0.5)
        after = state(target)["n"]
        if after > before:
            break
    if verbose:
        print("  tag %-14s %s" % (kw, "ok" if after > before else "FAILED click=%s" % click), file=sys.stderr)
    return {"ok": after > before, "kw": kw, "before": before, "after": after, "click": click}


def fill(target, note, video=None, cover=None, do_cover=True, force=False, tag_timeout=20.0, verbose=True):
    result = {"target": target, "steps": {}, "failed_tags": [], "skipped_tags": []}

    if video:
        result["steps"]["video"] = upload_and_wait(target, video)
    else:
        cdp.wait_for(target, "!!document.querySelector('.tiptap.ProseMirror')", timeout=60, interval=1.0, label="video editor")

    if cover and do_cover:
        result["steps"]["cover"] = set_cover(target, cover)
        if verbose:
            c = result["steps"]["cover"]
            print("  cover: %s %s" % ("ok" if c.get("ok") else "FAILED", c.get("reason") or c.get("page_hint") or ""), file=sys.stderr)

    cur = cdp.eval_json(target, CURRENT_JS)
    # title
    if force or not (cur.get("titleVal") or "").strip():
        res_title = cdp.eval_json(target, js_set_title(note["title"]))
        result["steps"]["title"] = res_title
        if not res_title.get("ok"):
            raise cdp.ProxyError("title not set: %s" % res_title)
    else:
        result["steps"]["title"] = {"ok": True, "skipped": True, "value": cur.get("titleVal")}

    # body
    cur = cdp.eval_json(target, CURRENT_JS)
    if force or cur.get("edLen", 0) == 0:
        if cur.get("edLen", 0) > 0:      # force replace: clear first
            cdp.evaljs(target, "(() => { const ed=document.querySelector('.tiptap.ProseMirror'); ed.focus(); const r=document.createRange(); r.selectNodeContents(ed); const s=window.getSelection(); s.removeAllRanges(); s.addRange(r); document.execCommand('delete'); return 'ok'; })()")
            time.sleep(0.6)
        res_body = cdp.eval_json(target, js_set_body(note["body"]))
        result["steps"]["body"] = res_body
        if not res_body.get("ok"):
            raise cdp.ProxyError("body not set: %s" % res_body)
    else:
        result["steps"]["body"] = {"ok": True, "skipped": True, "len": cur.get("edLen")}

    # tags
    existing = {t["name"] for t in cdp.eval_json(target, VERIFY_JS).get("topics", [])}
    tag_results = []
    for kw in note["tags"]:
        if kw in existing:
            result["skipped_tags"].append(kw)
            continue
        try:
            r = add_tag(target, kw, timeout=tag_timeout, verbose=verbose)
        except cdp.ProxyError as exc:
            r = {"ok": False, "kw": kw, "reason": str(exc)[:120]}
        tag_results.append(r)
        if verbose and not r.get("ok"):
            print("  tag %-14s FAILED %s" % (kw, r.get("reason") or r.get("seen")), file=sys.stderr)
        if not r.get("ok"):
            result["failed_tags"].append({"kw": kw, "reason": r.get("reason"), "seen": (r.get("seen") or [])[:15]})
        time.sleep(0.6)
    result["steps"]["tags"] = tag_results
    return result


def publish(target, xy, timeout=45):
    x, y = xy
    cdp.click_xy(target, x, y)
    deadline = time.time() + timeout
    url, body_ok = "", False
    while time.time() < deadline:
        time.sleep(1.5)
        try:
            url = cdp.evaljs(target, "location.href") or ""
            body_ok = bool(cdp.evaljs(target, "/发布成功|发布完成/.test(document.body.innerText||'')"))
        except cdp.ProxyError:
            continue
        if "/publish/success" in url or "published=true" in url or body_ok:
            return {"published": True, "url": url, "body_ok": body_ok}
    return {"published": False, "url": url, "body_ok": body_ok}


def screenshot_retry(target, out, tries=4, pause=2.5):
    for _ in range(tries):
        try:
            return cdp.screenshot(target, out)
        except cdp.ProxyError:
            time.sleep(pause)
    return None


def main():
    ap = argparse.ArgumentParser(description="Fill a video note into the XHS video publish page; never publishes unless --publish.")
    ap.add_argument("--video", default=None, help="path to the MP4/MOV to upload")
    ap.add_argument("--cover", default=None, help="custom cover image (3:4). Default: first image of the note md")
    ap.add_argument("--note", default=None, help="note md (six-section format); optional when only --publish/--click-only")
    ap.add_argument("--title", default=None, help="override title (default: first 标题候选)")
    ap.add_argument("--title-index", type=int, default=1, help="1-based title candidate to use")
    ap.add_argument("--tags", nargs="*", default=None, help="override tag list (without #)")
    ap.add_argument("--target", default=None, help="fill into this existing tab instead of opening a new one (skips video/cover steps)")
    ap.add_argument("--no-cover", action="store_true", help="do not touch the cover (keep the default first frame)")
    ap.add_argument("--force", action="store_true", help="overwrite title/body/tags already present in the tab")
    ap.add_argument("--tag-timeout", type=float, default=20.0, help="seconds to wait for each tag suggestion (default 20)")
    ap.add_argument("--shot-prefix", default=None, help="screenshot prefix (default: <note dir>/publish-video-preview)")
    ap.add_argument("--no-shot-body", action="store_true", help="skip the second screenshot of the title/body area")
    ap.add_argument("--dry-run", action="store_true", help="only parse and print, touch no browser")
    ap.add_argument("--publish", action="store_true", help="REAL PUBLISH: click the red 发布 button (needs --xy, only after user confirmation)")
    ap.add_argument("--xy", default=None, help="viewport coordinates 'x,y' of the red 发布 button")
    ap.add_argument("--click-only", default=None, metavar="TARGET", help="skip filling; only click publish on an already-filled tab (needs --publish --xy)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if a.click_only:
        if not (a.publish and a.xy):
            sys.stderr.write("ERROR: --click-only needs --publish --xy X,Y\n")
            raise SystemExit(2)
        try:
            cdp.require_connected()
        except cdp.ProxyError as exc:
            sys.stderr.write("ERROR: %s\n" % exc)
            raise SystemExit(2)
        x, y = (int(v) for v in a.xy.split(","))
        res = publish(a.click_only, (x, y))
        print(json.dumps(res, ensure_ascii=False))
        raise SystemExit(0 if res.get("published") else 1)

    if not a.note:
        sys.stderr.write("ERROR: --note is required\n")
        raise SystemExit(2)
    note_path = os.path.abspath(a.note)
    note_dir = os.path.dirname(note_path)
    with open(note_path, "r", encoding="utf-8") as fh:
        note = parse_note(fh.read())
    if a.title:
        note["title"] = a.title
    elif a.title_index and 1 <= a.title_index <= len(note["title_candidates"]):
        note["title"] = note["title_candidates"][a.title_index - 1]
    if a.tags:
        note["tags"] = [t.lstrip("#") for t in a.tags]

    def from_cwd(p):
        """CLI paths are relative to the current directory (like every other CLI arg)."""
        return os.path.abspath(os.path.expanduser(p)) if p else None

    def from_note(p):
        """Paths written inside the note md are relative to the note file."""
        if not p:
            return None
        p = os.path.expanduser(p)
        return p if os.path.isabs(p) else os.path.abspath(os.path.join(note_dir, p))

    video = from_cwd(a.video)
    cover = from_cwd(a.cover) if a.cover else (from_note(note["images"][0]) if note["images"] else None)

    problems = []
    if not note["title"]:
        problems.append("missing title (标题候选 is empty)")
    elif len(note["title"]) > C.TITLE_MAX_CHARS:
        problems.append("title longer than %d chars: %s" % (C.TITLE_MAX_CHARS, note["title"]))
    if not note["body"]:
        problems.append("missing body (正文 is empty)")
    if not note["tags"]:
        problems.append("missing tags (话题标签 is empty)")
    if a.target is None:
        if not video:
            problems.append("--video is required when opening a new tab")
        elif not os.path.isfile(video):
            problems.append("video not found: %s" % video)
        if cover and not os.path.isfile(cover):
            problems.append("cover not found: %s" % cover)
    if a.json:
        print(json.dumps({"title": note["title"], "body": note["body"], "tags": note["tags"], "video": video, "cover": cover}, ensure_ascii=False, indent=2))
    if problems:
        sys.stderr.write("ERROR: " + "; ".join(problems) + "\n")
        raise SystemExit(2)
    if a.dry_run:
        if not a.json:
            print("DRY RUN OK")
            print("title (%d): %s" % (len(note["title"]), note["title"]))
            print("video: %s" % (video or "(existing tab)"))
            print("cover: %s" % (cover or "(none / keep default)"))
            print("tags (%d): %s" % (len(note["tags"]), " ".join("#" + t for t in note["tags"])))
            print("body (%d chars no-space):" % len(re.sub(r"\s+", "", note["body"])))
            print(note["body"])
        raise SystemExit(0)

    try:
        cdp.require_connected()
    except cdp.ProxyError as exc:
        sys.stderr.write("ERROR: %s\n" % exc)
        raise SystemExit(2)

    target = a.target or cdp.new_tab(PUBLISH_URL)
    if not a.target:
        cdp.wait_for(target, PAGE_READY_JS, timeout=40, interval=0.8, label="publish page file input")
    raw = fill(target, note, video=None if a.target else video, cover=cover, do_cover=not a.no_cover, force=a.force, tag_timeout=a.tag_timeout)

    time.sleep(1.0)
    cdp.evaljs(target, BLUR_TOP_JS)
    time.sleep(0.9)
    prefix = a.shot_prefix or os.path.join(note_dir, "publish-video-preview")
    verify = cdp.eval_json(target, VERIFY_JS)
    shot1 = screenshot_retry(target, prefix + ".png")
    shot2 = None
    if not a.no_shot_body:
        cdp.evaljs(target, SCROLL_JS)
        time.sleep(1.4)
        shot2 = screenshot_retry(target, prefix + "-body.png")
        cdp.evaljs(target, BLUR_TOP_JS)

    summary = {
        "target": target,
        "note": note_path,
        "video": video,
        "cover": (raw["steps"].get("cover") or {}),
        "title": verify.get("title"),
        "title_len": verify.get("titleLen"),
        "body_chars": verify.get("bodyCharsNoSpace"),
        "counter": verify.get("counter"),
        "paragraphs": len([p for p in verify.get("paras", []) if p]),
        "topics": [t["name"] for t in verify.get("topics", [])],
        "topics_missing_id": [t["name"] for t in verify.get("topics", []) if not t.get("id")],
        "failed_tags": raw.get("failed_tags", []),
        "skipped_tags": raw.get("skipped_tags", []),
        "screenshots": [s for s in (shot1, shot2) if s],
        "published": False,
        "next": "filled but NOT published: show the summary + screenshots to the user; after confirmation run --click-only <target> --publish --xy X,Y",
    }
    if a.publish:
        if not a.xy:
            sys.stderr.write("ERROR: --publish needs --xy X,Y (read it off the screenshot)\n")
            raise SystemExit(2)
        x, y = (int(v) for v in a.xy.split(","))
        summary["publish"] = publish(target, (x, y))
        summary["published"] = bool(summary["publish"].get("published"))

    if a.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        c = summary["cover"]
        print("target: %s" % target)
        print("视频: %s" % (video or "(existing tab)"))
        print("封面: %s" % ("已设置 " + str(c.get("page_hint") or "") if c.get("ok") else ("未设置 / 跳过" if a.no_cover else "设置失败: %s" % (c.get("reason") or "unknown"))))
        print("标题(%d字): %s" % (len(summary["title"] or ""), summary["title"]))
        print("正文: %d 字（不含话题），%d 段  计数器: %s" % (summary["body_chars"] or 0, summary["paragraphs"], summary["counter"]))
        print("话题(%d): %s" % (len(summary["topics"]), " ".join("#" + t for t in summary["topics"])))
        if summary["failed_tags"]:
            print("未生成的话题: %s" % ", ".join("%s(%s)" % (f["kw"], f.get("reason")) for f in summary["failed_tags"]))
        if summary["topics_missing_id"]:
            print("提示: 以下话题无 id: %s" % ", ".join(summary["topics_missing_id"]))
        for s in summary["screenshots"]:
            print("截图: %s" % s)
        print("状态: 已填入，未发布（等待用户确认）" if not summary["published"] else "状态: 已点击发布，请到笔记管理页核对")
    raise SystemExit(0 if not summary["failed_tags"] else 1)


if __name__ == "__main__":
    main()
