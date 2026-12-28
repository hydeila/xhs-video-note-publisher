#!/usr/bin/env python3
"""Shared constants for the xhs-note-pipeline scripts.

Every script resolves paths from this file's own location, so behavior is
independent of the caller's working directory. Platform limits below are
conservative internal values, NOT official platform rules.
"""

import re
from pathlib import Path

# ---- exit codes (uniform across all scripts) ----
EXIT_OK = 0
EXIT_VIOLATION = 1
EXIT_USAGE = 2


def script_dir():
    """Directory containing this script; safe from any working directory."""
    return Path(__file__).resolve().parent


def skill_root():
    """Skill package root (parent of the scripts directory)."""
    return script_dir().parent


# ---- conservative platform limits (internal values, not official rules) ----
TITLE_MAX_CHARS = 20
COVER_LINE_MAX_CHARS = 20
BODY_MAX_CHARS = 1000
TITLE_MIN_COUNT = 3
TAG_MIN = 5
TAG_MAX = 10
COVER_MIN_COUNT = 2
IMAGE_MIN_COUNT = 3
IMAGE_MAX_COUNT = 5

# ---- dedupe thresholds (AC5) ----
DEDUPE_NGRAM_SIZE = 3
DEDUPE_TITLE_SIMILARITY_MAX = 0.5
DEDUPE_TAG_OVERLAP_MAX = 0.8

# ---- style tolerances (AC7): emoji per 100 chars deviation and average
# sentence length deviation, both relative to the sample group mean ----
EMOJI_RATE_TOLERANCE = 0.5
SENTENCE_LEN_TOLERANCE = 0.3

# ---- placeholder token kept when required input is still missing (AC8) ----
PLACEHOLDER_RE = re.compile(r"【待补充：[^】]{1,40}】")

# ---- fixed section order of a finished note (C3 / AC4) ----
SECTION_ORDER = ["标题候选", "正文", "话题标签", "封面文案", "配图", "元信息"]

# ---- conservative signal words for the ending interaction prompt (AC4) ----
INTERACTION_SIGNALS = [
    "评论区", "评论", "留言", "告诉我", "想看", "关注", "收藏",
    "转发", "聊聊", "交流", "投票", "？", "?",
]

# ---- compliance baseline data file (D4) ----
BASELINE_JSON = "data/compliance-baseline.json"

# ---- metadata fields that must appear in the meta section (AC1) ----
META_REQUIRED_FIELDS = ["机型", "角度", "卖点", "风格", "数据来源"]

# ---- emoji detection (AC7) ----
EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F5FF"
    "\U0001F600-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F700-\U0001F77F"
    "\U0001F780-\U0001F7FF"
    "\U0001F800-\U0001F8FF"
    "\U0001F900-\U0001F9FF"
    "\U0001FA00-\U0001FAFF"
    "\U0001F3FB-\U0001F3FF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "\U00002B00-\U00002BFF"
    "\U0000FE0F"
    "\U00002764"
    "]"
)

# ---- shared note section parser ----
SECTION_HEADER_RE = re.compile(r"^##\s*(.+?)\s*$")


def parse_note(text):
    """Split a finished note into its fixed sections.

    Returns {"sections": {keyword: {"header", "lines", "start"}},
             "all_headers": [header texts in order]}.
    Only the first occurrence of each keyword is captured; later duplicates
    stay visible in "all_headers" so callers can flag them.
    """
    sections = {}
    all_headers = []
    current = None
    for idx, raw in enumerate(text.splitlines()):
        match = SECTION_HEADER_RE.match(raw)
        if match:
            header = match.group(1).strip()
            all_headers.append(header)
            current = None
            for keyword in SECTION_ORDER:
                if keyword in header and keyword not in sections:
                    current = keyword
                    sections[keyword] = {
                        "header": header,
                        "lines": [],
                        "start": idx,
                    }
                    break
            continue
        if current is not None:
            sections[current]["lines"].append(raw)
    return {"sections": sections, "all_headers": all_headers}
