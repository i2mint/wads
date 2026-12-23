"""The npm workflows warn when a package does not name its GitHub repository.

npm refuses a trusted publish whose ``repository.url`` does not match, which otherwise
shows only at the first release. The step's own script is run here, with node.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[2] / ".github" / "workflows"
pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or not (shutil.which("node") and shutil.which("bash")),
    reason="runs the step as the Linux runner does",
)


def _step(workflow):
    doc = yaml.safe_load((WORKFLOWS / workflow).read_text(encoding="utf-8"))
    steps = doc["jobs"]["setup"]["steps"]
    return next(s for s in steps if "names another repository" in s.get("name", ""))


def _warnings(folder, workflow="npm-ci-monorepo.yml", **manifests):
    subprocess.run(["git", "init", "-q", folder], check=True)
    for where, manifest in manifests.items():
        path = folder / where.replace("__", "/") / "package.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(manifest), encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=folder, check=True)
    step = _step(workflow)
    env = {**os.environ, **step["env"], "GITHUB_REPOSITORY": "o/r"}
    done = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        cwd=folder,
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


def _package(repository=None, **more):
    return {"name": "a", "version": "1.0.0", "repository": repository, **more}


@pytest.mark.parametrize(
    "repository",
    [
        {"type": "git", "url": "git+https://github.com/o/r.git"},
        {"type": "git", "url": "https://github.com/o/r"},
        {"url": "git@github.com:o/r.git"},
        "github:o/r",
        "o/r",
    ],
)
def test_the_right_repository_is_silent(tmp_path, repository):
    assert _warnings(tmp_path, packages__a=_package(repository)) == []


@pytest.mark.parametrize(
    "repository, says",
    [
        (None, "is missing"),
        ({"url": "git+https://github.com/before/r.git"}, "before/r"),
        ({"url": "https://github.com/o/r-more"}, "o/r-more"),
    ],
)
def test_another_repository_is_warned_about(tmp_path, repository, says):
    root = {"name": "root", "private": True}
    lines = _warnings(tmp_path, **{".": root, "packages__a": _package(repository)})
    assert len(lines) == 1 and says in lines[0]
    assert lines[0].startswith("::warning::packages/a/package.json: ")
    assert lines[0].endswith("git+https://github.com/o/r.git")


def test_packages_at_every_depth_are_looked_at(tmp_path):
    packages = {w: _package(None) for w in (".", "js", "packages__a", "x__y__z")}
    assert len(_warnings(tmp_path, **packages)) == 4


def test_the_single_package_workflow_looks_at_its_own_package_only(tmp_path):
    packages = {".": _package("o/r"), "examples__b": _package(None)}
    assert _warnings(tmp_path, "npm-ci.yml", **packages) == []


def test_both_workflows_run_the_same_check():
    assert _step("npm-ci.yml")["run"] == _step("npm-ci-monorepo.yml")["run"]
