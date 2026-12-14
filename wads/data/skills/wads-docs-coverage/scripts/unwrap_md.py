#!/usr/bin/env python3
"""Unwrap hard-wrapped prose in Markdown: one line per paragraph or list item.

Usage: ``python unwrap_md.py FILE.md [FILE2.md ...] [--check]`` rewrites each file in
place (``--check`` rewrites nothing and exits 1 when a file would change). As a library:
``unwrap_md(text) -> text``.

Only plain paragraphs and the continuation lines of list items are joined. Left alone:
fenced code, indented code and output blocks, tables, headings, block quotes, HTML
blocks and comments, link-reference definitions, horizontal rules, front matter, and
setext headings, lines that end in a hard break (two spaces or a backslash).

>>> print(unwrap_md("A long\\nsentence that\\nwraps.\\n\\n- an item\\n  that wraps\\n- two\\n"))
A long sentence that wraps.
<BLANKLINE>
- an item that wraps
- two
<BLANKLINE>
>>> unwrap_md("```\\nkeep\\nthis\\n```\\n")
'```\\nkeep\\nthis\\n```\\n'
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")  # any indent: a list item may hold a fence
_HEADING = re.compile(r"^\s{0,3}#{1,6}(\s|$)")
_LIST = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+")
_SETEXT = re.compile(r"^\s{0,3}=+\s*$")  # underline of a setext heading
_RULE = re.compile(r"^\s{0,3}([-*_])(\s*\1){2,}\s*$")
_TABLE = re.compile(r"^\s*\|")
_QUOTE = re.compile(r"^\s{0,3}>")
_HTML = re.compile(r"^\s{0,3}<(/?[A-Za-z!]|!--)")
_REFDEF = re.compile(r"^\s{0,3}\[[^\]]+\]:\s")
_INDENTED_CODE = re.compile(r"^( {4}|\t)")


def _is_block_start(line: str) -> bool:
    """A line that cannot continue a paragraph."""
    return bool(
        not line.strip()
        or _FENCE.match(line)
        or _HEADING.match(line)
        or _RULE.match(line)
        or _SETEXT.match(line)
        or _TABLE.match(line)
        or _QUOTE.match(line)
        or _HTML.match(line)
        or _REFDEF.match(line)
    )


def _hard_break(line: str) -> bool:
    return line.endswith("  ") or line.endswith("\\")


def _mixed_endings(text: str) -> bool:
    return 0 < text.count("\r\n") != text.count("\n")


def unwrap_md(text: str) -> str:
    """``text`` with the hard-wrapped prose joined; everything else byte-identical.

    A CRLF file stays CRLF. A file that mixes endings is returned unchanged:
    there is no single ending to join with, and it must not be rewritten.

    >>> unwrap_md("a\\r\\nb\\r\\n\\r\\nc\\r\\n")
    'a b\\r\\n\\r\\nc\\r\\n'
    """
    if "\r\n" not in text:
        return _unwrap_lf(text)
    if _mixed_endings(text):
        return text
    return _unwrap_lf(text.replace("\r\n", "\n")).replace("\n", "\r\n")


def _unwrap_lf(text: str) -> str:
    lines = text.split("\n")
    out: list[str] = []
    i, n = 0, len(lines)
    if lines and lines[0].strip() == "---":  # front matter
        j = next((k for k in range(1, n) if lines[k].strip() == "---"), None)
        if j is not None:
            out.extend(lines[: j + 1])
            i = j + 1
    fence = None  # (char, length) of the open fence
    in_list = False  # the last text outside a fence belonged to a list item
    while i < n:
        line = lines[i]
        m = _FENCE.match(line)
        if fence is not None:
            out.append(line)
            # a closer: same char, at least as long, no info string
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1] and not line.strip().strip(fence[0]):
                fence = None
            i += 1
            continue
        if m and (len(line) - len(line.lstrip()) < 4 or in_list):
            fence = (m.group(1)[0], len(m.group(1)))
            in_list = in_list and len(line) - len(line.lstrip()) >= 4  # a fence ends a list's reach
            out.append(line)
            i += 1
            continue
        if _LIST.match(line) and len(line) - len(line.lstrip()) < 4:
            in_list = True
        elif line.strip() and not line.startswith((" ", "\t")):
            in_list = False
        list_item = _LIST.match(line)
        starts_text = not _is_block_start(line) and (
            list_item or not _INDENTED_CODE.match(line)
        )
        if not starts_text:
            out.append(line)
            i += 1
            continue
        # Join the continuation lines of this paragraph or list item.
        current = line
        i += 1
        while i < n and not _hard_break(current):
            nxt = lines[i]
            if _is_block_start(nxt) or _LIST.match(nxt):
                break
            if _INDENTED_CODE.match(nxt) and not list_item:
                break  # an indented block after a paragraph is code or output
            current = current.rstrip() + " " + nxt.strip()
            i += 1
        out.append(current)
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    check = "--check" in args
    paths = [a for a in args if a != "--check"]
    if not paths:
        print(__doc__.split("\n\n")[0], file=sys.stderr)
        return 2
    changed = 0
    for name in paths:
        path = Path(name)
        with open(path, encoding="utf-8", newline="") as f:  # keep CRLF as is
            old = f.read()
        new = unwrap_md(old)
        if new == old and _mixed_endings(old):
            print(f"skipped (mixed line endings): {path}", file=sys.stderr)
        if new != old:
            changed += 1
            print(f"{'would unwrap' if check else 'unwrapped'}: {path}")
            if not check:
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(new)
    return 1 if check and changed else 0


if __name__ == "__main__":
    sys.exit(main())
