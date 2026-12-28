#!/usr/bin/env python3
"""Compliance scan over baseline + user wordlist (C4 / AC3 / D4 / D5).

Scans the input text against the built-in conservative baseline wordlist
(data/compliance-baseline.json) and an optional user wordlist (one word per
line, union semantics). Also covers diversion, promo, and price-number
patterns shipped in the baseline.

Wordlist hits are candidate signals with ZERO missed baseline terms; whether
a hit is a real violation is decided by LLM semantic review, not this script.

Exit codes: 0 = no hit, 1 = hits found, 2 = usage or IO error.
"""

import argparse
import json
import re
import sys
from pathlib import Path

_EXIT_USAGE = 2

try:
    import constants as C
except ImportError:
    sys.stderr.write("error: constants.py must sit next to this script\n")
    raise SystemExit(_EXIT_USAGE)

CONTEXT_RADIUS = 12
USER_COMMENT_PREFIX = "#"


def fail(message):
    sys.stderr.write("error: " + message + "\n")
    raise SystemExit(_EXIT_USAGE)


def load_baseline():
    path = C.skill_root() / C.BASELINE_JSON
    if not path.is_file():
        fail("baseline wordlist missing: " + str(path))
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        fail("baseline wordlist unreadable (" + str(exc) + "): " + str(path))


def load_user_words(path_arg):
    if not path_arg:
        return []
    path = Path(path_arg)
    if not path.is_file():
        fail("user wordlist file not found: " + path_arg)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        fail("user wordlist is not valid UTF-8: " + path_arg)
    return [
        line.strip() for line in lines
        if line.strip() and not line.strip().startswith(USER_COMMENT_PREFIX)
    ]


def make_hit(text, match, category, source, term, note):
    start = max(0, match.start() - CONTEXT_RADIUS)
    end = min(len(text), match.end() + CONTEXT_RADIUS)
    fragment = text[start:end].replace("\n", " ").strip()
    return {
        "position": match.start(),
        "line": text.count("\n", 0, match.start()) + 1,
        "fragment": fragment,
        "matched": match.group(0),
        "term": term,
        "category": category,
        "source": source,
        "note": note,
    }


def scan(text, baseline, user_words):
    hits = []
    for category in baseline.get("categories", []):
        label = category.get("label", category.get("id", "未分类"))
        if category.get("match") == "words":
            for term in category.get("items", []):
                pattern = re.compile(re.escape(term), re.IGNORECASE)
                for match in pattern.finditer(text):
                    hits.append(
                        make_hit(text, match, label, "baseline", term, "")
                    )
        else:
            for item in category.get("items", []):
                if isinstance(item, dict):
                    pattern_text = item.get("pattern", "")
                    note = item.get("note", "")
                else:
                    pattern_text, note = item, ""
                if not pattern_text:
                    continue
                try:
                    pattern = re.compile(pattern_text)
                except re.error as exc:
                    fail("invalid pattern in baseline (" + str(exc) + "): " + pattern_text)
                for match in pattern.finditer(text):
                    hits.append(
                        make_hit(text, match, label, "baseline-pattern",
                                 pattern_text, note)
                    )
    for word in user_words:
        pattern = re.compile(re.escape(word), re.IGNORECASE)
        for match in pattern.finditer(text):
            hits.append(
                make_hit(text, match, "用户自定义禁用词", "user", word, "")
            )
    hits.sort(key=lambda h: h["position"])
    return hits


def main():
    parser = argparse.ArgumentParser(
        description="Scan text against baseline + user wordlist and diversion/promo/price patterns."
    )
    parser.add_argument(
        "file", nargs="?", default=None,
        help="text file to scan, or stdin when omitted or '-'",
    )
    parser.add_argument(
        "--user-words", default=None,
        help="optional user wordlist file, one word per line; union with baseline",
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args()

    if args.file and args.file != "-":
        path = Path(args.file)
        if not path.is_file():
            fail("file not found: " + args.file)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            fail("file is not valid UTF-8: " + args.file)
        source = str(path)
    else:
        if sys.stdin.isatty():
            fail("no input: pass a file path or pipe text via stdin")
        text, source = sys.stdin.read(), "<stdin>"

    baseline = load_baseline()
    user_words = load_user_words(args.user_words)
    hits = scan(text, baseline, user_words)

    if args.json:
        payload = {
            "file": source,
            "baseline_version": baseline.get("version", "unknown"),
            "baseline_updated": baseline.get("updated", "unknown"),
            "user_word_count": len(user_words),
            "hit_count": len(hits),
            "hits": hits,
            "disclaimer": baseline.get("positioning", ""),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("扫描对象：" + source)
        print("基线词表版本：%s（%s）" % (
            baseline.get("version", "unknown"),
            baseline.get("positioning", ""),
        ))
        print("用户词表：%d 词" % len(user_words))
        if hits:
            print("命中 %d 处（候选信号，需语义复核）：" % len(hits))
            for hit in hits:
                print("  - 行 %d | %s | 来源 %s | 片段：%s"
                      % (hit["line"], hit["category"], hit["source"], hit["fragment"]))
        else:
            print("未命中：基线与用户词表均无命中（词表外风险仍需语义复核）")
    raise SystemExit(1 if hits else 0)


if __name__ == "__main__":
    main()
