"""The publish job writes the release's CHANGELOG.md section (i2mint/wads#289).

Covers the generator's release mode and its two fixed flaws (only wads' own
``**CI**`` bump commits are dropped; only a subject's trailing ``(#N)`` links as a
pull request), and that both workflows run the step before the bump commit.
"""

import importlib.util
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
GEN = (
    ROOT / "wads" / "data" / "skills" / "wads-changelog" / "scripts" / "changelog_gen.py"
)
UV_WORKFLOWS = [
    ROOT / ".github" / "workflows" / "uv-ci.yml",
    ROOT / "wads" / "data" / "github_ci_uv.yml",
]
NATIVE_RELEASE = ROOT / ".github" / "workflows" / "native-release.yml"
GH = "https://github.com/acme/widget"


def _load():
    spec = importlib.util.spec_from_file_location("changelog_gen", GEN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gen = _load()


def _git(repo, *args):
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@x", *args],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def repo(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "remote", "add", "origin", f"{GH}.git")

    def commit(subject):
        _git(tmp_path, "commit", "-q", "--allow-empty", "-m", subject)

    commit("first feature")
    commit("**CI** Formatted code + Updated version to 0.1.1 [skip ci]")
    _git(tmp_path, "tag", "0.1.1")
    commit("Update project URLs after the move (#70) [skip ci]")
    commit("Fix the thing (closes #86) (#90)")
    commit("**CI** Formatted code + Updated version to 0.1.2 [skip ci]")
    return tmp_path


def _entries(repo, spec):
    return gen.commit_entries(repo, spec)


def test_only_ci_bump_commits_are_dropped(repo):
    entries = _entries(repo, "0.1.1..HEAD")
    assert "Update project URLs after the move (#70) [skip ci]" in entries
    assert not any(e.startswith("**CI**") for e in entries)


def test_trailing_pr_links_as_pull_and_other_refs_as_issues():
    link = gen.link_pr_refs
    assert (
        link("Fix it (closes #86) (#90)", GH)
        == f"Fix it (closes [#86]({GH}/issues/86)) ([#90]({GH}/pull/90))"
    )
    assert link("Do it (#7) (#9) [skip ci]", GH) == (
        f"Do it ([#7]({GH}/issues/7)) ([#9]({GH}/pull/9)) [skip ci]"
    )
    assert link("closes #5", GH) == f"closes [#5]({GH}/issues/5)"
    assert link("closes #5", None) == "closes #5"


def test_release_mode_inserts_only_the_pending_version(repo):
    (repo / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [0.1.1] - 2026-01-01\n\n- first feature\n"
    )
    assert gen.main([str(repo), "--release", "0.1.2", "--date", "2026-02-02", "--write"]) == 0
    text = (repo / "CHANGELOG.md").read_text()
    new, old = text.index("## [0.1.2] - 2026-02-02"), text.index("## [0.1.1]")
    assert new < old
    section = text[new:old]
    assert "Update project URLs" in section and "closes [#86]" in section
    assert "**CI**" not in section
    assert text[old:].startswith("## [0.1.1] - 2026-01-01\n\n- first feature\n")


def test_release_mode_is_idempotent_and_never_backfills(repo):
    (repo / "CHANGELOG.md").write_text("# Changelog\n")  # 0.1.1 is missing too
    args = [str(repo), "--release", "0.1.2", "--date", "2026-02-02", "--write"]
    assert gen.main(args) == 0
    once = (repo / "CHANGELOG.md").read_text()
    assert "## [0.1.1]" not in once
    assert gen.main(args) == 0
    assert (repo / "CHANGELOG.md").read_text() == once


@pytest.mark.parametrize("path", UV_WORKFLOWS, ids=lambda p: p.name)
def test_the_publish_job_writes_the_section_before_the_bump_commit(path):
    steps = yaml.safe_load(path.read_text())["jobs"]["publish"]["steps"]
    names = [s.get("name") for s in steps]
    assert names.index("Update Version Number") < names.index("Write the CHANGELOG section")
    assert names.index("Write the CHANGELOG section") < names.index("Commit Changes")
    step = steps[names.index("Write the CHANGELOG section")]
    assert step["uses"] == "i2mint/wads/actions/sync-changelog@master"


def test_the_action_is_a_noop_without_a_changelog():
    action = yaml.safe_load((ROOT / "actions" / "sync-changelog" / "action.yml").read_text())
    run = action["runs"]["steps"][0]["run"]
    assert "[ ! -f CHANGELOG.md ]" in run and "--release" in run


def test_publish_native_writes_the_section_too():
    steps = yaml.safe_load(NATIVE_RELEASE.read_text())["jobs"]["publish-native"]["steps"]
    assert "Write the CHANGELOG section" in [s.get("name") for s in steps]


def test_insert_from_adds_only_missing_sections_and_keeps_crlf(tmp_path):
    (tmp_path / "CHANGELOG.md").write_bytes(b"# C\r\n\r\n## [0.1.0] - d\r\n\r\n- a\r\n")
    other = "# C\n\n## [0.1.1] - d\n\n- b\n\n## [0.1.0] - d\n\n- a\n"
    assert gen.insert_sections_from(tmp_path, other).startswith("Inserted 1")
    text = (tmp_path / "CHANGELOG.md").read_bytes().decode()
    assert text.index("0.1.1") < text.index("0.1.0")
    assert "\r\n- a\r\n" in text  # existing lines untouched
    assert "## [0.1.1] - d\r\n\r\n- b\r\n" in text  # inserted lines match
    assert gen.insert_sections_from(tmp_path, other).startswith("CHANGELOG.md already")


def test_a_failing_generator_only_warns(tmp_path):
    import os, shutil, subprocess as sp
    bash = shutil.which("bash")
    if bash is None or os.name == "nt":
        pytest.skip("bash step")
    action = yaml.safe_load((ROOT / "actions" / "sync-changelog" / "action.yml").read_text())
    (tmp_path / "CHANGELOG.md").write_text("# C\n")  # not a git repo: the generator fails
    r = sp.run(
        [bash, "-c", action["runs"]["steps"][0]["run"]],
        cwd=tmp_path, capture_output=True, text=True,
        env={**os.environ, "VERSION": "0.1.2", "GITHUB_ACTION_PATH": str(ROOT / "actions" / "sync-changelog")},
    )
    assert r.returncode == 0 and "::warning::" in r.stdout
