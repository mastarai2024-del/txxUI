#!/usr/bin/env python3
"""Lint visible text in standalone HTML interactive prototypes.

Parses HTML with the Python standard library HTMLParser, excludes non-visible
code containers (<script>, <style>) and HTML comments, and inspects all
user-visible text nodes (including hidden-by-CSS modal/screen DOM states and
<template> fragments that become visible on click) plus user-visible form
attributes (placeholder, title, aria-label, button/submit values).

Exit codes:
  0 - All checked files passed with 0 violations.
  1 - One or more lint violations were found.
  2 - Usage error or unreadable input file.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from typing import Iterable, Sequence

SKIP_TAGS = frozenset({"script", "style"})
VISIBLE_INPUT_TYPES = frozenset({"button", "submit", "reset"})
VISIBLE_ATTRS = ("placeholder", "title", "aria-label")


@dataclass(frozen=True)
class VisibleSegment:
    line: int
    source_kind: str
    tag: str
    text: str


@dataclass(frozen=True)
class LintFinding:
    file: str
    line: int
    rule: str
    match: str
    snippet: str
    source_kind: str


@dataclass(frozen=True)
class LintRule:
    name: str
    description: str
    pattern: re.Pattern[str]


DEFAULT_RULES: tuple[LintRule, ...] = (
    LintRule(
        name="internal_code",
        description="可见界面禁止出现内部状态或待办编码（如 S01、M01、D08）",
        pattern=re.compile(r"(?<![A-Za-z0-9_])[SPCMDFQ]\d{2}(?![A-Za-z0-9_])"),
    ),
    LintRule(
        name="internal_process_term",
        description="可见界面禁止泄露内部补画、参照或流程说明词",
        pattern=re.compile(
            r"(无独立画板|参照|补画|按需求文档|需求补充状态|原只读画板|同源渲染|可编辑图层|桌面全量预览包)"
        ),
    ),
    LintRule(
        name="ai_meta_term",
        description="可见界面禁止泄露 AI、技能名或工具流程词",
        pattern=re.compile(
            r"((?<![A-Za-z])AI(?![A-Za-z])|(?<![A-Za-z])[Ss][Kk][Ii][Ll][Ll][Ss]?(?![A-Za-z])|(?<![A-Za-z])[Aa][Gg][Ee][Nn][Tt][Ss]?(?![A-Za-z])|[Tt][Xx][Xx][Pp][Rr][Dd]|[Tt][Xx][Xx][Uu][Ii])"
        ),
    ),
    LintRule(
        name="demo_chrome_term",
        description="可见界面禁止塞入冗余评审条件或功能演示栏控件文案",
        pattern=re.compile(r"(评审条件|功能演示|演示栏|评审演示|评审开关)"),
    ),
)


class _VisibleTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_stack: list[str] = []
        self._tag_stack: list[str] = []
        self.segments: list[VisibleSegment] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        self._tag_stack.append(lower)
        if lower in SKIP_TAGS:
            self._skip_stack.append(lower)
            return
        if self._skip_stack:
            return
        self._record_visible_attrs(lower, attrs)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in SKIP_TAGS or self._skip_stack:
            return
        self._record_visible_attrs(lower, attrs)

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if self._skip_stack and self._skip_stack[-1] == lower:
            self._skip_stack.pop()
        elif lower in self._skip_stack:
            idx = len(self._skip_stack) - 1 - self._skip_stack[::-1].index(lower)
            del self._skip_stack[idx:]

        if self._tag_stack and self._tag_stack[-1] == lower:
            self._tag_stack.pop()
        elif lower in self._tag_stack:
            idx = len(self._tag_stack) - 1 - self._tag_stack[::-1].index(lower)
            del self._tag_stack[idx:]

    def handle_data(self, data: str) -> None:
        if self._skip_stack:
            return
        if not data or not data.strip():
            return
        line = self.getpos()[0]
        tag = self._tag_stack[-1] if self._tag_stack else "document"
        for offset, part in enumerate(data.splitlines()):
            cleaned = part.strip()
            if cleaned:
                self.segments.append(
                    VisibleSegment(
                        line=line + offset,
                        source_kind="text",
                        tag=tag,
                        text=cleaned,
                    )
                )

    def _record_visible_attrs(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        attr_map = {k.lower(): v for k, v in attrs if k}
        line = self.getpos()[0]
        for attr_name in VISIBLE_ATTRS:
            val = attr_map.get(attr_name)
            if val and val.strip():
                self.segments.append(
                    VisibleSegment(
                        line=line,
                        source_kind=f"attr:{attr_name}",
                        tag=tag,
                        text=val.strip(),
                    )
                )
        if tag == "input":
            input_type = (attr_map.get("type") or "text").strip().lower()
            if input_type in VISIBLE_INPUT_TYPES:
                val = attr_map.get("value")
                if val and val.strip():
                    self.segments.append(
                        VisibleSegment(
                            line=line,
                            source_kind="attr:value",
                            tag=tag,
                            text=val.strip(),
                        )
                    )


def extract_visible_segments(html_text: str) -> list[VisibleSegment]:
    """Return user-visible text segments extracted from an HTML document."""
    parser = _VisibleTextExtractor()
    parser.feed(html_text)
    parser.close()
    return parser.segments


def _make_snippet(text: str, start: int, end: int, radius: int = 24) -> str:
    left = max(0, start - radius)
    right = min(len(text), end + radius)
    prefix = "…" if left > 0 else ""
    suffix = "…" if right < len(text) else ""
    return f"{prefix}{text[left:right]}{suffix}"


def lint_html_text(
    html_text: str,
    source: str = "<string>",
    *,
    rules: Sequence[LintRule] = DEFAULT_RULES,
    ignore_terms: Iterable[str] = (),
) -> list[LintFinding]:
    """Lint extracted visible text from HTML content and return findings."""
    ignored = {term.strip() for term in ignore_terms if term.strip()}
    findings: list[LintFinding] = []
    for segment in extract_visible_segments(html_text):
        for rule in rules:
            for match in rule.pattern.finditer(segment.text):
                matched = match.group(0)
                if matched in ignored:
                    continue
                findings.append(
                    LintFinding(
                        file=source,
                        line=segment.line,
                        rule=rule.name,
                        match=matched,
                        snippet=_make_snippet(segment.text, match.start(), match.end()),
                        source_kind=segment.source_kind,
                    )
                )
    return findings


def lint_file(
    path: str | Path,
    *,
    rules: Sequence[LintRule] = DEFAULT_RULES,
    ignore_terms: Iterable[str] = (),
) -> list[LintFinding]:
    """Read an HTML file as UTF-8 and lint its visible text."""
    file_path = Path(path)
    content = file_path.read_text(encoding="utf-8")
    return lint_html_text(
        content,
        source=str(file_path),
        rules=rules,
        ignore_terms=ignore_terms,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "检查交互原型 HTML 的可见文本，拦截内部状态编码（如 S01/M01）、"
            "内部过程词、AI/工具元词及冗余评审演示栏文案。"
        )
    )
    parser.add_argument(
        "files",
        nargs="+",
        help="待检查的 HTML 文件路径（支持多个文件）",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="以 JSON 格式输出检查结果",
    )
    parser.add_argument(
        "--ignore-term",
        action="append",
        default=[],
        help="显式豁免某个命中的词（仅在产品本身业务文案确需出现时按需传入，可重复指定）",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    all_findings: list[LintFinding] = []
    checked_files: list[str] = []

    for raw_path in args.files:
        file_path = Path(raw_path)
        if not file_path.is_file():
            sys.stderr.write(f"ERROR: 文件不存在或不可读：{raw_path}\n")
            return 2
        try:
            findings = lint_file(file_path, ignore_terms=args.ignore_term)
        except OSError as exc:
            sys.stderr.write(f"ERROR: 读取文件失败 {raw_path}: {exc}\n")
            return 2
        except UnicodeDecodeError as exc:
            sys.stderr.write(f"ERROR: 文件不是有效的 UTF-8 文本 {raw_path}: {exc}\n")
            return 2
        checked_files.append(str(file_path))
        all_findings.extend(findings)

    passed = len(all_findings) == 0
    if args.json:
        payload = {
            "status": "PASS" if passed else "FAIL",
            "checked_files": checked_files,
            "violation_count": len(all_findings),
            "findings": [asdict(item) for item in all_findings],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        if passed:
            print(f"PASS: 共检查 {len(checked_files)} 个 HTML 文件，0 项可见文本违规。")
        else:
            print(
                f"FAIL: 共检查 {len(checked_files)} 个 HTML 文件，发现 {len(all_findings)} 项违规："
            )
            for item in all_findings:
                print(
                    f"  - {item.file}:{item.line} [{item.rule}] "
                    f"命中「{item.match}」({item.source_kind}) | {item.snippet}"
                )

    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
