#!/usr/bin/env python3
"""Check a project guide (导读) for structural and link problems.

Usage:
    python check_guide.py "导读-项目名.md"

Checks:
  - exactly one H1 and no heading-level jumps
  - H2 numbering is sequential when using "## N."
  - code fences are balanced
  - local Markdown links resolve
  - mermaid blocks are non-empty and start with a known diagram type
  - leftover placeholders such as TODO / TBD / <项目名>

Exit code 0 when there are no errors; 1 otherwise.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

KNOWN_MERMAID = {
    "flowchart",
    "graph",
    "sequencediagram",
    "classdiagram",
    "statediagram",
    "erdiagram",
    "gantt",
    "pie",
    "mindmap",
    "timeline",
    "gitgraph",
    "journey",
    "quadrantchart",
    "xychart-beta",
    "block-beta",
    "architecture-beta",
}

FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
H2_NUM_RE = re.compile(r"^##\s+(\d+)\.\s")
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
PLACEHOLDERS = ("TODO", "TBD", "FIXME", "<项目名>", "<project-name>", "XXX")


def strip_target(raw: str) -> str:
    target = raw.strip()
    if target.startswith("<") and ">" in target:
        target = target[1 : target.index(">")]
    if target.startswith(("http://", "https://", "mailto:", "tel:", "data:")):
        return ""
    if target.startswith("#"):
        return ""
    target = target.split("#", 1)[0].split("?", 1)[0]
    return unquote(target.strip())


def check(path: Path) -> int:
    if not path.exists():
        print(f"[ERROR] 文件不存在: {path}")
        return 1

    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    base = path.parent

    errors: list[str] = []
    warns: list[str] = []

    # ---- code fences (also mark which lines are inside code) ----
    code_line = [False] * len(lines)
    open_marker: str | None = None
    open_line = 0
    open_info = ""
    mermaid_blocks: list[tuple[int, list[str]]] = []
    current: list[str] = []
    for i, line in enumerate(lines, 1):
        m = FENCE_RE.match(line)
        if open_marker is None:
            if m:
                open_marker = m.group(2)
                open_line = i
                open_info = (
                    m.group(3).strip().split()[0].lower()
                    if m.group(3).strip()
                    else ""
                )
                code_line[i - 1] = True
                current = []
            continue

        code_line[i - 1] = True
        if m and m.group(2)[0] == open_marker[0] and len(m.group(2)) >= len(open_marker):
            if open_info == "mermaid":
                mermaid_blocks.append((open_line, current))
            open_marker = None
            open_info = ""
            current = []
        else:
            current.append(line)

    if open_marker is not None:
        errors.append(f"代码围栏未闭合: 从 L{open_line} 开始")

    # ---- headings ----
    headings: list[tuple[int, str, int]] = []
    for i, line in enumerate(lines, 1):
        if code_line[i - 1]:
            continue
        m = HEADING_RE.match(line)
        if m:
            headings.append((len(m.group(1)), m.group(2), i))

    h1 = [h for h in headings if h[0] == 1]
    if len(h1) != 1:
        errors.append(f"应恰好有 1 个 H1，实际 {len(h1)} 个")
    for prev, cur in zip(headings, headings[1:]):
        if cur[0] - prev[0] > 1:
            errors.append(
                f"标题层级跳级: L{prev[2]} {prev[1]!r} -> L{cur[2]} {cur[1]!r}"
            )

    h2_nums: list[tuple[int, int]] = []
    for level, title, lineno in headings:
        if level == 2:
            m = H2_NUM_RE.match(f"## {title}")
            if m:
                h2_nums.append((int(m.group(1)), lineno))
    for (a, la), (b, lb) in zip(h2_nums, h2_nums[1:]):
        if b != a + 1:
            warns.append(f"H2 编号不连续: L{la} 第 {a} 节 -> L{lb} 第 {b} 节")

    for lineno, body in mermaid_blocks:
        non_empty = [x.strip() for x in body if x.strip()]
        if not non_empty:
            errors.append(f"Mermaid 块为空: L{lineno}")
            continue
        first = non_empty[0].split()[0].lower()
        if first not in KNOWN_MERMAID:
            warns.append(f"Mermaid 起始关键字未知: L{lineno} {first!r}")

    # ---- local links ----
    for i, line in enumerate(lines, 1):
        if code_line[i - 1]:
            continue
        for m in LINK_RE.finditer(line):
            target = strip_target(m.group(1))
            if not target:
                continue
            if target.startswith("/"):
                resolved = Path(target)
            else:
                resolved = (base / target).resolve()
            if not resolved.exists():
                errors.append(f"本地链接不存在: L{i} -> {m.group(1)}")

    # ---- placeholders ----
    for i, line in enumerate(lines, 1):
        if code_line[i - 1]:
            continue
        for token in PLACEHOLDERS:
            if token in line:
                warns.append(f"可能的占位符 {token!r}: L{i}")
                break

    # ---- report ----
    print(f"== 导读检查: {path} ==")
    print(f"行数: {len(lines)}  标题: {len(headings)}  代码块: {len(mermaid_blocks)} 个 Mermaid")
    for w in warns:
        print(f"[WARN] {w}")
    for e in errors:
        print(f"[ERROR] {e}")

    if errors:
        print(f"\n结果: 失败（{len(errors)} 个错误，{len(warns)} 个警告）")
        return 1

    print(f"\n结果: 通过（{len(warns)} 个警告）")
    return 0


def main() -> int:
    if len(sys.argv) != 2:
        print("用法: python check_guide.py <导读文件.md>")
        return 2
    return check(Path(sys.argv[1]))


if __name__ == "__main__":
    raise SystemExit(main())
