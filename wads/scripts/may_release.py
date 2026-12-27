#!/usr/bin/env python3
"""Refuse an upload to a public index from a repository that did not ask for one.

A release on PyPI or crates.io can be read by anybody. The setup job of a workflow decides
whether to release (``CIConfig.release``), but its answer may be old by the time of the
upload: jobs queue, and a re-run of one job keeps the answers of an earlier attempt. So the
upload actions ask again, with this script, right before they upload.

It passes when the repository is public now, or when the ``pyproject.toml`` at its root says
``enabled = true`` under ``[tool.wads.ci.publish]``. Run as ``may_release.py [ROOT]``.
Standard library only.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also under `-m`
from _checkout_import import load_wads_module  # noqa: E402


def _toml():
    try:
        import tomllib
    except ImportError:  # Python < 3.11: tomli, or the copy that pip carries
        try:
            import tomli as tomllib
        except ImportError:
            from pip._vendor import tomli as tomllib
    return tomllib


def ci_table(root: Path, name: str) -> dict:
    """``[tool.wads.ci.<name>]`` of the ``pyproject.toml`` in ``root``; empty when there is
    none, or it cannot be read. ``ImportError`` when this Python reads no TOML."""
    try:
        data = _toml().loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        table = data["tool"]["wads"]["ci"][name]
    except (OSError, ValueError, LookupError, TypeError, RecursionError):
        return {}
    return table if isinstance(table, dict) else {}


def says_yes(root: Path) -> bool:
    """Whether ``pyproject.toml`` in ``root`` says ``enabled = true`` for releases."""
    return ci_table(root, "publish").get("enabled") is True


def main(root=".") -> int:
    known = load_wads_module("repo_visibility")
    token = os.environ.get("WADS_VISIBILITY_TOKEN", "")
    visibility = known.repository_visibility(token=token)
    if visibility == known.PUBLIC:
        return 0
    why, hint = "the repository is private", ""
    if visibility == known.UNKNOWN:
        why = "the visibility of the repository could not be read"
        hint = " If the repository is public, run this job again."
    try:
        if says_yes(Path(root)):
            return 0
    except ImportError:
        print(
            f"::error title=Not released::Nothing was uploaded: {why} and this Python "
            f"cannot read pyproject.toml. Use Python 3.11 or later, or install tomli.{hint}"
        )
        return 1
    print(
        f"::error title=Not released::Nothing was uploaded: {why} and its pyproject.toml "
        "does not say `enabled = true` under [tool.wads.ci.publish]. To release it on "
        f"purpose, write `enabled = true` there.{hint}"
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:2]))
