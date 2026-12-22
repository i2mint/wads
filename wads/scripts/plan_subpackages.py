#!/usr/bin/env python3
"""Decide which subpackages release now (``[[tool.wads.ci.packages]]``, i2mint/wads#220).

Run by the ``plan-subpackages`` action in uv-ci's ``sub-plan`` job, in a checkout with the
full history and tags. Prints nothing but GitHub Actions outputs:

- ``releases``: JSON list of ``{package, dir, tag_prefix, version, manifest_path, cargo_test_args, deny, crates, crates_dir}``, one per subpackage
  that releases (``wads.subpackages.plan_release``);
- ``wheel-matrix``: the ``sub-wheels`` matrix rows (one per release x target, each carrying
  its ``version``).

With ``--check-first-release`` it refuses to plan a package that PyPI has and that has no tag
yet (``wads.subpackages.missing_first_tag``, i2mint/wads#256). Only the first plan of a run asks
for it: when ``sub-publish`` plans again, a release that was cut short after its upload is on
PyPI with no tag, and must still go through.

Usage:
    python3 -I plan_subpackages.py [REPO_DIR] [--check-first-release]
"""

import json
import os
import posixpath
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _checkout_import import load_wads_module  # noqa: E402


def _toml(path: Path) -> dict:
    try:
        import tomllib
    except ImportError:  # Python < 3.11
        import tomli as tomllib
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _git(repo: Path, *args: str, check=True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=check
    )


def pypi_versions(name: str, *, timeout: float = 20) -> list:
    """The versions of ``name`` on PyPI; none for a new package, or when PyPI cannot be asked.

    A PyPI that does not answer is a warning and not a refusal: the upload checks again.
    """
    url = f"https://pypi.org/pypi/{urllib.parse.quote(name, safe='')}/json"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return list(json.load(response)["releases"])
    except (OSError, ValueError, KeyError) as e:
        if not (isinstance(e, urllib.error.HTTPError) and e.code == 404):
            print(
                f"::warning::Could not ask PyPI which versions of {name} it has: {e}",
                file=sys.stderr,
            )
        return []


def plan(repo: Path, *, released_versions=lambda name: []) -> tuple[list, list]:
    """``(releases, wheel_matrix)`` for the repo at ``repo``.

    ``released_versions(name)`` gives the versions the index has: a package it knows and that
    has no tag here is refused.
    """
    sub = load_wads_module("subpackages")
    packages = sub.subpackage_configs(
        _toml(repo / "pyproject.toml"),
        read_pyproject=lambda d: _toml(repo / d / "pyproject.toml"),
    )
    tags = _git(repo, "tag", "--list").stdout.split()
    releases, matrix = [], []
    for package in packages:
        committed = _toml(repo / package.dir / "pyproject.toml")["project"].get(
            "version", ""
        )

        def changed_since(tag: str, *, _dir=package.dir) -> bool:
            # exit 1 = differences; any other failure: assume changed (release > skip)
            return (
                _git(
                    repo, "diff", "--quiet", tag, "HEAD", "--", _dir, check=False
                ).returncode
                != 0
            )

        version = sub.plan_release(
            package, tags=tags, committed_version=committed, changed_since=changed_since
        )
        if version is None:
            print(
                f"{package.name}: no change under {package.dir}/, not released",
                file=sys.stderr,
            )
            continue
        problem = sub.missing_first_tag(
            package,
            tags=tags,
            committed_version=committed,
            released=released_versions(package.name),
        )
        if problem:
            raise ValueError(problem)
        print(f"{package.name}: releasing {version}", file=sys.stderr)
        releases.append(
            {
                "package": package.name,
                "dir": package.dir,
                "tag_prefix": package.tag_prefix,
                "version": version,
                # what the sub-rust-checks job needs (relative to ``dir``)
                "manifest_path": package.native.manifest_path,
                "cargo_test_args": package.native.options()["cargo_test_args"],
                "deny": package.native.deny,
                # crates.io (wads#256): the crates this subpackage publishes, in order,
                # and their Cargo workspace relative to the repo root
                "crates": list(package.native.publish_crates),
                "crates_dir": posixpath.normpath(
                    posixpath.join(package.dir, package.native.options()["crates_dir"])
                ),
            }
        )
        matrix += [{**row, "version": version} for row in package.wheel_matrix()]
    return releases, matrix


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    check = "--check-first-release" in argv
    paths = [a for a in argv if a != "--check-first-release"]
    repo = Path(paths[0] if paths else ".").resolve()
    options = {"released_versions": pypi_versions} if check else {}
    try:
        releases, matrix = plan(repo, **options)
    except (ValueError, OSError, KeyError) as e:
        print(f"::error::Subpackage plan failed: {e}", file=sys.stderr)
        return 1
    out = os.environ.get("GITHUB_OUTPUT")
    lines = f"releases={json.dumps(releases)}\nwheel-matrix={json.dumps(matrix)}\n"
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(lines)
    else:
        print(lines, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
