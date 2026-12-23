#!/usr/bin/env python3
"""Decide which subpackages release now (``[[tool.wads.ci.packages]]``, i2mint/wads#220).

Run by the ``plan-subpackages`` action in subpackage-release.yml's ``sub-plan`` job, in a checkout with the
full history and tags. Prints nothing but GitHub Actions outputs:

- ``releases``: JSON list of ``{package, dir, tag_prefix, version, manifest_path, cargo_test_args, deny, crates, crates_dir}``, one per subpackage
  that releases (``wads.subpackages.plan_release``);
- ``wheel-matrix``: the ``sub-wheels`` matrix rows (one per release x target, each carrying
  its ``version``).

With ``--check-first-release`` it refuses to plan when a package has no tag yet and PyPI has the
version it would release, or a higher one (``wads.subpackages.missing_first_tag``, i2mint/wads#256),
and a tagged package steps over a version PyPI has already
(``wads.subpackages.above_released``). Only the first plan of a run asks
for it: when ``sub-publish`` plans again, a release that was cut short after its upload is on
PyPI with no tag, and must still go through.

Usage:
    python3 -I plan_subpackages.py [REPO_DIR] [--check-first-release]
"""

import http.client
import json
import os
import posixpath
import re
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


#: The subject of a commit the release jobs made: the root's, or a subpackage's.
_CI_COMMIT_RE = re.compile(
    r"\*\*CI\*\* (Formatted code \+ Updated version .*|\S+ version \d+\.\d+\.\d+( \(built from \w+\))?)"
    r" \[skip ci\]"
)


def changed_since(repo: Path, tag: str, dir_: str) -> bool:
    """Whether ``HEAD`` has a change under ``dir_``, made by a person, that ``tag`` has not.

    The files alone do not say it. The tag is on the subpackage's own bump commit, so they
    also differ when the root's release formatted them, when ``HEAD`` was merged before that
    bump was pushed, or when ``HEAD`` is *older* than the tag; a release would then ship the
    same code, or older code, as the newest version. When git cannot say, it is a change:
    better a release too many than one missed. Two ways to undo a release have nothing new
    either: a branch pushed back by force to before the tag, and one that merged the tag with
    ``-s ours``. Raise the version by hand to release those.
    """
    # From the tag, then from where HEAD left it (`...`): a merge commit of a branch cut
    # before the tag is listed below, though it brings nothing of its own.
    for since in ([tag, "HEAD"], [f"{tag}...HEAD"]):
        diff = _git(repo, "diff", "--quiet", *since, "--", dir_, check=False)
        if diff.returncode == 0:
            return False
    # Along the first parents too: a merge that takes a side whole is in no other list.
    for along in ([], ["--first-parent"]):
        log = _git(
            repo, "log", *along, "--format=%s", f"{tag}..HEAD", "--", dir_, check=False
        )
        if log.returncode != 0:
            return True
        if any(not _CI_COMMIT_RE.fullmatch(s) for s in log.stdout.splitlines()):
            return True
    return False


def pypi_versions(name: str, *, timeout: float = 20) -> list:
    """The versions of ``name`` on PyPI; none for a new package, or when PyPI cannot be asked.

    A PyPI that does not answer is a warning and not a refusal: the upload checks again.
    """
    request = urllib.request.Request(
        f"https://pypi.org/simple/{urllib.parse.quote(name, safe='')}/",
        headers={"Accept": "application/vnd.pypi.simple.v1+json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return [str(version) for version in json.load(response)["versions"]]
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
        if not (isinstance(e, urllib.error.HTTPError) and e.code == 404):
            print(
                f"::warning::Could not ask PyPI which versions of {name} it has: {e!r}",
                file=sys.stderr,
            )
        return []


def plan(repo: Path, *, released_versions=lambda name: []) -> tuple[list, list]:
    """``(releases, wheel_matrix)`` for the repo at ``repo``.

    ``released_versions(name)`` gives the versions the index has, asked for each package that
    would release. Every one with no tag that must be tagged first is named in one error, and
    nothing is planned.
    """
    sub = load_wads_module("subpackages")
    packages = sub.subpackage_configs(
        _toml(repo / "pyproject.toml"),
        read_pyproject=lambda d: _toml(repo / d / "pyproject.toml"),
    )
    tags = _git(repo, "tag", "--list").stdout.split()
    releases, matrix, problems = [], [], []
    for package in packages:
        committed = _toml(repo / package.dir / "pyproject.toml")["project"].get(
            "version", ""
        )

        version = sub.plan_release(
            package,
            tags=tags,
            committed_version=committed,
            changed_since=lambda tag, dir_=package.dir: changed_since(repo, tag, dir_),
        )
        if version is None:
            print(
                f"{package.name}: no change under {package.dir}/ since its last tag, but "
                "for the release jobs' own commits: not released",
                file=sys.stderr,
            )
            continue
        released = released_versions(package.name)
        if sub.latest_tag_version(tags, package.tag_prefix) is None:
            problem = sub.missing_first_tag(
                package, committed_version=committed, released=released
            )
            if problem:
                problems.append(problem)
                continue
        elif (free := sub.above_released(version, released)) != version:
            print(
                f"::notice::{package.name} {version} is on PyPI, but the repo has no "
                f"{package.tag_prefix}{version} tag: an earlier run stopped during or "
                f"after its upload. Releasing {free} instead. If this repeats, the job "
                "cannot push its version commit or its tag: see to that first, since every "
                "run uploads a new version.",
                file=sys.stderr,
            )
            version = free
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
    if problems:
        raise ValueError("\n".join(problems))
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
        for problem in str(e).splitlines() or [repr(e)]:
            print(f"::error::Subpackage plan failed: {problem}", file=sys.stderr)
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
