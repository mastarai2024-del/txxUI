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
CSS_SYSTEM_FONTS = frozenset(
    {"caption", "icon", "menu", "message-box", "small-caption", "status-bar"}
)
CSS_FONT_SIZE_RE = re.compile(
    r"^(?:(?:\d+(?:\.\d+)?|\.\d+)(?:px|rem|em|pt|pc|in|cm|mm|ex|ch|vw|vh|vmin|vmax|%)"
    r"|xx-small|x-small|small|medium|large|x-large|xx-large|xxx-large|smaller|larger"
    r"|(?:clamp|min|max|calc)\()"
    r"(?:/|$)",
    re.IGNORECASE,
)
IMPORTANT_RE = re.compile(r"\s*!important\s*$", re.IGNORECASE)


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
        self._active_style_tag: tuple[int, list[str]] | None = None
        self.segments: list[VisibleSegment] = []
        self.style_tag_blocks: list[tuple[int, str]] = []
        self.inline_styles: list[tuple[int, str]] = []

    def close(self) -> None:
        super().close()
        if self._active_style_tag is not None:
            start_line, chunks = self._active_style_tag
            self.style_tag_blocks.append((start_line, "".join(chunks)))
            self._active_style_tag = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        self._tag_stack.append(lower)
        if lower in SKIP_TAGS:
            self._skip_stack.append(lower)
            if lower == "style" and len(self._skip_stack) == 1:
                self._active_style_tag = (self.getpos()[0], [])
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
            if lower == "style" and not self._skip_stack and self._active_style_tag is not None:
                start_line, chunks = self._active_style_tag
                self.style_tag_blocks.append((start_line, "".join(chunks)))
                self._active_style_tag = None
        elif lower in self._skip_stack:
            idx = len(self._skip_stack) - 1 - self._skip_stack[::-1].index(lower)
            del self._skip_stack[idx:]
            if "style" not in self._skip_stack and self._active_style_tag is not None:
                start_line, chunks = self._active_style_tag
                self.style_tag_blocks.append((start_line, "".join(chunks)))
                self._active_style_tag = None

        if self._tag_stack and self._tag_stack[-1] == lower:
            self._tag_stack.pop()
        elif lower in self._tag_stack:
            idx = len(self._tag_stack) - 1 - self._tag_stack[::-1].index(lower)
            del self._tag_stack[idx:]

    def handle_data(self, data: str) -> None:
        if self._skip_stack:
            if self._active_style_tag is not None and self._skip_stack[-1] == "style":
                self._active_style_tag[1].append(data)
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
        style_val = attr_map.get("style")
        if style_val and style_val.strip():
            self.inline_styles.append((line, style_val.strip()))


def extract_visible_segments(html_text: str) -> list[VisibleSegment]:
    """Return user-visible text segments extracted from an HTML document."""
    parser = _VisibleTextExtractor()
    parser.feed(html_text)
    parser.close()
    return parser.segments


def _extract_html_parts(html_text: str) -> _VisibleTextExtractor:
    parser = _VisibleTextExtractor()
    parser.feed(html_text)
    parser.close()
    return parser


def _strip_css_comments(css: str) -> str:
    return re.sub(
        r"/\*.*?\*/",
        lambda m: "".join("\n" if ch == "\n" else " " for ch in m.group(0)),
        css,
        flags=re.DOTALL,
    )


def _iter_css_rule_blocks(css: str, base_line: int) -> list[tuple[int, str]]:
    """Extract CSS declaration blocks while preserving exact starting line numbers."""
    blocks: list[tuple[int, str]] = []
    stack: list[tuple[int, list[str]]] = []
    line = base_line
    quote: str | None = None
    escaped = False

    for ch in css:
        if quote is not None:
            if stack:
                stack[-1][1].append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
                if stack:
                    stack[-1][1].append(ch)
            elif ch == "{":
                stack.append((line, []))
            elif ch == "}":
                if stack:
                    blk_line, blk_chars = stack.pop()
                    blocks.append((blk_line, "".join(blk_chars)))
            elif stack:
                stack[-1][1].append(ch)
        if ch == "\n":
            line += 1
    return blocks


def _split_css_top_level(text: str, sep: str) -> list[str]:
    """Split CSS text on sep outside single/double quotes and parentheses."""
    parts: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    escaped = False
    paren_depth = 0

    for ch in text:
        if quote is not None:
            buf.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
        else:
            if ch in ("'", '"'):
                quote = ch
                buf.append(ch)
            elif ch == "(":
                paren_depth += 1
                buf.append(ch)
            elif ch == ")" and paren_depth > 0:
                paren_depth -= 1
                buf.append(ch)
            elif ch == sep and paren_depth == 0:
                parts.append("".join(buf))
                buf = []
            else:
                buf.append(ch)
    parts.append("".join(buf))
    return parts


def _strip_important(val: str) -> str:
    return IMPORTANT_RE.sub("", val).strip()


def _extract_font_families(raw_family: str) -> list[str]:
    clean = _strip_important(raw_family)
    families: list[str] = []
    for part in _split_css_top_level(clean, ","):
        item = part.strip()
        if len(item) >= 2 and item[0] == item[-1] and item[0] in ("'", '"'):
            item = item[1:-1].strip()
        if item:
            families.append(item)
    return families


def _is_bold_weight(raw_weight: str) -> bool:
    weight = _strip_important(raw_weight).casefold()
    if weight in {"bold", "bolder"}:
        return True
    if weight in {"normal", "lighter"}:
        return False
    try:
        numeric = float(weight)
    except ValueError:
        return False
    return 500 <= numeric <= 1000


def _tokenize_css_ws(text: str) -> list[tuple[str, int, int]]:
    """Tokenize CSS value by whitespace outside quotes and parentheses."""
    tokens: list[tuple[str, int, int]] = []
    n = len(text)
    i = 0
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        start = i
        quote: str | None = None
        escaped = False
        paren_depth = 0
        while i < n:
            ch = text[i]
            if quote is not None:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == quote:
                    quote = None
            else:
                if ch in ("'", '"'):
                    quote = ch
                elif ch == "(":
                    paren_depth += 1
                elif ch == ")" and paren_depth > 0:
                    paren_depth -= 1
                elif ch.isspace() and paren_depth == 0:
                    break
            i += 1
        tokens.append((text[start:i], start, i))
    return tokens


def _parse_font_shorthand(value: str) -> tuple[str | None, str | None]:
    clean = _strip_important(value)
    if clean.casefold() in CSS_SYSTEM_FONTS:
        return (None, None)
    tokens = _tokenize_css_ws(clean)
    for idx, (tok, _start, end) in enumerate(tokens):
        if CSS_FONT_SIZE_RE.match(tok):
            family_part = clean[end:].strip()
            if not family_part:
                return (None, None)
            weight_tok = "normal"
            for prev, _, _ in tokens[:idx]:
                low = prev.casefold()
                if low in {"bold", "bolder"}:
                    weight_tok = prev
                else:
                    try:
                        num = float(low)
                    except ValueError:
                        continue
                    if 1 <= num <= 1000:
                        weight_tok = prev
            return (weight_tok, family_part)
    return (None, None)


def _check_single_weight_bold_in_block(
    block_text: str,
    block_line: int,
    source: str,
    source_kind: str,
    target_fonts: dict[str, str],
    ignored_fold: set[str],
) -> list[LintFinding]:
    families: list[str] = []
    weight_raw: str | None = None

    for decl in _split_css_top_level(block_text, ";"):
        if ":" not in decl:
            continue
        prop, val = decl.split(":", 1)
        prop_name = prop.strip().casefold()
        val_clean = val.strip()
        if not val_clean:
            continue
        if prop_name == "font-family":
            families = _extract_font_families(val_clean)
        elif prop_name == "font-weight":
            weight_raw = _strip_important(val_clean)
        elif prop_name == "font":
            sh_weight, sh_family = _parse_font_shorthand(val_clean)
            if sh_family is not None:
                families = _extract_font_families(sh_family)
                weight_raw = sh_weight

    if weight_raw is None or not families or not _is_bold_weight(weight_raw):
        return []

    findings: list[LintFinding] = []
    seen_fonts: set[str] = set()
    compact_block = re.sub(r"\s+", " ", block_text).strip()
    snippet = _make_snippet(compact_block, 0, len(compact_block), radius=48)
    for fam in families:
        fold = fam.casefold()
        if fold not in target_fonts or fold in seen_fonts or fold in ignored_fold:
            continue
        seen_fonts.add(fold)
        findings.append(
            LintFinding(
                file=source,
                line=block_line,
                rule="single_weight_faux_bold",
                match=f"{fam} ({weight_raw})",
                snippet=snippet,
                source_kind=source_kind,
            )
        )
    return findings


def _mask_ignored_terms(
    text: str, ignored_sorted: Sequence[str]
) -> tuple[str, list[tuple[int, int]]]:
    if not ignored_sorted:
        return text, []
    chars = list(text)
    ranges: list[tuple[int, int]] = []
    for term in ignored_sorted:
        pattern = re.compile(re.escape(term), re.IGNORECASE)
        current = "".join(chars)
        for match in pattern.finditer(current):
            start, end = match.span()
            ranges.append((start, end))
            for idx in range(start, end):
                chars[idx] = " "
    return "".join(chars), ranges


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
    ban_terms: Iterable[str] = (),
    single_weight_fonts: Iterable[str] = (),
) -> list[LintFinding]:
    """Lint extracted visible text and CSS font weights from HTML content."""
    ignored_list = [term.strip() for term in ignore_terms if term.strip()]
    ignored_exact = set(ignored_list)
    ignored_fold = {term.casefold() for term in ignored_list}
    ignored_sorted: list[str] = []
    seen_ignored: set[str] = set()
    for term in sorted(ignored_list, key=len, reverse=True):
        fold = term.casefold()
        if fold not in seen_ignored:
            seen_ignored.add(fold)
            ignored_sorted.append(term)

    ban_patterns: list[re.Pattern[str]] = []
    seen_ban: set[str] = set()
    for term in ban_terms:
        cleaned = term.strip()
        if not cleaned:
            continue
        fold = cleaned.casefold()
        if fold in seen_ban:
            continue
        seen_ban.add(fold)
        ban_patterns.append(re.compile(re.escape(cleaned), re.IGNORECASE))

    target_fonts: dict[str, str] = {}
    for font in single_weight_fonts:
        cleaned = font.strip()
        if cleaned:
            target_fonts.setdefault(cleaned.casefold(), cleaned)

    extractor = _extract_html_parts(html_text)
    findings: list[LintFinding] = []
    for segment in extractor.segments:
        masked_text, exempt_ranges = _mask_ignored_terms(segment.text, ignored_sorted)
        for rule in rules:
            for match in rule.pattern.finditer(segment.text):
                matched = match.group(0)
                if (
                    matched in ignored_exact
                    or matched.casefold() in ignored_fold
                    or any(
                        ex_start <= match.start() and match.end() <= ex_end
                        for ex_start, ex_end in exempt_ranges
                    )
                ):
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
        for pattern in ban_patterns:
            for match in pattern.finditer(masked_text):
                matched = segment.text[match.start() : match.end()]
                findings.append(
                    LintFinding(
                        file=source,
                        line=segment.line,
                        rule="banned_term",
                        match=matched,
                        snippet=_make_snippet(segment.text, match.start(), match.end()),
                        source_kind=segment.source_kind,
                    )
                )

    if target_fonts:
        for style_line, raw_css in extractor.style_tag_blocks:
            stripped_css = _strip_css_comments(raw_css)
            for blk_line, blk_text in _iter_css_rule_blocks(stripped_css, style_line):
                findings.extend(
                    _check_single_weight_bold_in_block(
                        blk_text,
                        blk_line,
                        source,
                        "style-rule",
                        target_fonts,
                        ignored_fold,
                    )
                )
        for attr_line, style_val in extractor.inline_styles:
            stripped_inline = _strip_css_comments(style_val)
            findings.extend(
                _check_single_weight_bold_in_block(
                    stripped_inline,
                    attr_line,
                    source,
                    "attr:style",
                    target_fonts,
                    ignored_fold,
                )
            )
    return findings


def lint_file(
    path: str | Path,
    *,
    rules: Sequence[LintRule] = DEFAULT_RULES,
    ignore_terms: Iterable[str] = (),
    ban_terms: Iterable[str] = (),
    single_weight_fonts: Iterable[str] = (),
) -> list[LintFinding]:
    """Read an HTML file as UTF-8 and lint its visible text and styles."""
    file_path = Path(path)
    content = file_path.read_text(encoding="utf-8")
    return lint_html_text(
        content,
        source=str(file_path),
        rules=rules,
        ignore_terms=ignore_terms,
        ban_terms=ban_terms,
        single_weight_fonts=single_weight_fonts,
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
        "--ban-term",
        action="append",
        default=[],
        help="额外拦截的项目禁用词（大小写不敏感，仅扫描可见文本与可见属性，可重复指定）",
    )
    parser.add_argument(
        "--ignore-term",
        action="append",
        default=[],
        help="显式豁免某个命中词或短语/URL（大小写不敏感，仅在确需出现时按需传入，可重复指定）",
    )
    parser.add_argument(
        "--check-single-weight-bold",
        action="append",
        default=[],
        help="检查单字重字体（如展示字体）在 <style> 或 inline style 中是否误设 bold/bolder/weight>=500（可重复指定）",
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
            findings = lint_file(
                file_path,
                ignore_terms=args.ignore_term,
                ban_terms=args.ban_term,
                single_weight_fonts=args.check_single_weight_bold,
            )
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
