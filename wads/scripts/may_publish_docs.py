#!/usr/bin/env python3
"""Whether the docs of this repository may go to a public site, for an action that pushes them.

"This repository" is the one that the workflow runs in; its ``pyproject.toml`` is read at the
root of the workspace.

A GitHub Pages site can be read by anybody, also when its repository is private. wads' own
workflows decide with ``CIConfig.docs_site`` before they call an action; this script is for
the action itself, which other workflows call too. It writes ``publish=true`` or
``publish=false`` to the step's outputs, and the reason to the log and the job's summary:

- a public repository: true, unless its ``pyproject.toml`` says ``public_site = false``
  under ``[tool.wads.ci.docs]``;
- any other, or one whose visibility cannot be read: true only when the caller says so
  (``WADS_PUBLIC_SITE=true``) or ``pyproject.toml`` says ``public_site = true``, and not
  ``enabled = false``.

Run as ``may_publish_docs.py [ROOT]``. Standard library only.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also under `-m`
from _checkout_import import load_wads_module  # noqa: E402
from may_release import ci_table  # noqa: E402

HOW = "`public_site = true` under [tool.wads.ci.docs] in its pyproject.toml"


def decide(root: Path, *, asked: bool = False) -> tuple:
    """``(publish, why)`` for the repository checked out in ``root``."""
    known = load_wads_module("repo_visibility")
    token = os.environ.get("WADS_VISIBILITY_TOKEN", "")
    visibility = known.repository_visibility(token=token)
    try:
        docs = ci_table(root, "docs")
    except ImportError:
        if visibility == known.PUBLIC:
            print(
                "::warning title=pyproject.toml not read::This Python cannot read it, so a "
                "`public_site = false` there is not seen. Use Python 3.11 or later, or "
                "install tomli."
            )
            return True, "the repository is public"
        why = (
            "the repository is not known to be public, and this Python cannot read what "
            "its pyproject.toml says. Use Python 3.11 or later, or install tomli"
        )
        print(f"::warning title=Docs not published::{why}")
        return False, why
    if docs.get("public_site") is False:
        return False, "its pyproject.toml says public_site = false"
    if visibility == known.PUBLIC:
        return True, "the repository is public"
    if docs.get("enabled") is False:
        return (
            False,
            "its pyproject.toml says enabled = false under [tool.wads.ci.docs]",
        )
    if asked or docs.get("public_site") is True:
        return True, "a public site was asked for"
    why = "the repository is private"
    if visibility == known.UNKNOWN:
        why = "the visibility of the repository could not be read"
        print(
            "::warning title=Docs not published::It could not be read whether the "
            "repository is public. If it is, run this job again."
        )
    return False, (
        f"{why}, and a GitHub Pages site can be read by anybody. To publish it on "
        f"purpose, write {HOW}"
    )


def main(root=".") -> int:
    asked = os.environ.get("WADS_PUBLIC_SITE", "").strip().lower() == "true"
    publish, why = decide(Path(root), asked=asked)
    said = f"{'may be published' if publish else 'not published'}: {why}"
    print(f"Docs site: {said}")
    for name, line in (
        ("GITHUB_OUTPUT", f"publish={str(publish).lower()}"),
        ("GITHUB_STEP_SUMMARY", f"**Docs site** {said}"),
    ):
        if os.environ.get(name):
            with open(os.environ[name], "a", encoding="utf-8") as f:
                f.write(line + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:2]))
