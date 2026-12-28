#!/usr/bin/env python3
"""Minimal stdlib client for the web-access CDP proxy (default http://localhost:3456).

Every network step in this skill (goods page, creator publish page) goes through
this proxy, which drives the user's already-logged-in local Chrome. Start it with
`node <web-access>/scripts/check-deps.mjs` before using this module.

Only the endpoints used by this skill are wrapped:
  /health  /new  /close  /info  /eval  /setFiles  /screenshot  /clickXY
"""
import json
import os
import time
import urllib.parse
import urllib.request

BASE = os.environ.get("WEB_ACCESS_PROXY", "http://localhost:3456").rstrip("/")


class ProxyError(RuntimeError):
    pass


def _request(method, path, body=None, timeout=60):
    url = BASE + path
    data = body.encode("utf-8") if isinstance(body, str) else body
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        raise ProxyError("HTTP %s %s -> %s" % (exc.code, path, raw[:400]))
    except Exception as exc:  # connection refused, timeout, ...
        raise ProxyError("proxy request failed: %s %s (%s)" % (method, path, exc))
    try:
        return json.loads(raw)
    except ValueError:
        return {"raw": raw}


def health():
    return _request("GET", "/health", timeout=10)


def require_connected():
    h = health()
    if not h.get("connected"):
        raise ProxyError(
            "web-access proxy is not connected to Chrome (health=%s). "
            "Run `node <web-access>/scripts/check-deps.mjs` first." % json.dumps(h, ensure_ascii=False)
        )
    return h


def new_tab(url, timeout=90):
    """Open a background tab and return its targetId."""
    res = _request("POST", "/new", body=url, timeout=timeout)
    if not res.get("targetId"):
        raise ProxyError("failed to open tab: %s" % json.dumps(res, ensure_ascii=False))
    return res["targetId"]


def close_tab(target):
    try:
        return _request("GET", "/close?target=" + urllib.parse.quote(target), timeout=20)
    except ProxyError:
        return {"closed": False}


def info(target):
    return _request("GET", "/info?target=" + urllib.parse.quote(target), timeout=20)


def evaljs(target, js, timeout=60):
    """Evaluate JS (promises are awaited by the proxy; CDP limit is 30s per call)."""
    res = _request("POST", "/eval?target=" + urllib.parse.quote(target), body=js, timeout=timeout)
    if "error" in res and "value" not in res:
        raise ProxyError("eval failed: %s" % res["error"])
    return res.get("value")


def eval_json(target, js, timeout=60):
    """Evaluate JS that returns JSON.stringify(...) and parse it back."""
    val = evaljs(target, js, timeout=timeout)
    if isinstance(val, str):
        try:
            return json.loads(val)
        except ValueError:
            return {"raw": val}
    return val


def set_files(target, selector, files, timeout=90):
    payload = json.dumps({"selector": selector, "files": [os.path.abspath(f).replace("\\", "/") for f in files]}, ensure_ascii=False)
    res = _request("POST", "/setFiles?target=" + urllib.parse.quote(target), body=payload, timeout=timeout)
    if not res.get("success"):
        raise ProxyError("setFiles failed: %s" % json.dumps(res, ensure_ascii=False))
    return res


def screenshot(target, out_file, timeout=90):
    q = "/screenshot?target=%s&file=%s" % (urllib.parse.quote(target), urllib.parse.quote(os.path.abspath(out_file).replace("\\", "/")))
    res = _request("GET", q, timeout=timeout)
    if "saved" not in res:
        raise ProxyError("screenshot failed: %s" % json.dumps(res, ensure_ascii=False))
    return res["saved"]


def click_xy(target, x, y, timeout=20):
    q = "/clickXY?target=%s&x=%s&y=%s" % (urllib.parse.quote(target), x, y)
    return _request("GET", q, timeout=timeout)


def wait_for(target, predicate_js, timeout=30, interval=0.5, label="condition"):
    """Poll predicate_js (must evaluate truthy) until timeout; returns last value."""
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = evaljs(target, predicate_js)
        except ProxyError:
            last = None
        if last:
            return last
        time.sleep(interval)
    raise ProxyError("timeout waiting for %s after %ss (last=%r)" % (label, timeout, last))


if __name__ == "__main__":
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else "health"
    if cmd == "health":
        print(json.dumps(health(), ensure_ascii=False, indent=2))
    else:
        print("usage: python cdp.py health")
