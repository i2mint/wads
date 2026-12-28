"""The release tag names the commit that was built, not a later branch tip (issue #161).

Merges landing minutes apart: each publish run builds its own merge commit plus the
version bump, but when the branch moved during the run, ``git-commit`` replays the bump
onto the new tip before pushing. Tagging HEAD after that put tag ``0.0.97`` on a tree
holding code the ``0.0.97`` wheel did not. ``git-commit`` now outputs the sha it
committed (before any replay), and ``git-tag`` tags that ``ref``.

The steps' shell scripts are taken straight out of ``actions/*/action.yml`` and run
against throwaway repositories, as in ``test_git_commit_push_retry``.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from wads.tests.test_git_commit_push_retry import (
    BASH,
    DEFAULT_BRANCH,
    _commit,
    _git,
    _land_a_concurrent_merge,
    remote_and_clone,  # noqa: F401 (fixture)
    run_push_step,
)

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or BASH is None or shutil.which("git") is None,
    reason="needs a POSIX bash and git to exercise the action scripts",
)

ROOT = Path(__file__).resolve().parents[2]
TAG, MESSAGE = "0.0.3", "Release version 0.0.3"


def _step(action: str, name: str) -> str:
    spec = yaml.safe_load((ROOT / "actions" / action / "action.yml").read_text())
    (step,) = [s for s in spec["runs"]["steps"] if s.get("name") == name]
    return step["run"]


def _bash(script: str, cwd: Path, **env):
    return subprocess.run(
        [BASH, "-c", script],
        cwd=cwd,
        capture_output=True,
        text=True,
        env={**os.environ, **env},
    )


def _commit_step(clone: Path, tmp_path: Path, *, message="**CI** bump to 0.0.3"):
    """Run git-commit's ``Commit Changes`` step; return (result, its commit-sha output)."""
    out = tmp_path / "github_output"
    out.write_text("")
    res = _bash(
        _step("git-commit", "Commit Changes"),
        clone,
        COMMIT_MESSAGE=message,
        ADD_PATTERN=".",
        ALLOW_EMPTY="false",
        GITHUB_OUTPUT=str(out),
    )
    outputs = dict(line.split("=", 1) for line in out.read_text().splitlines())
    return res, outputs.get("commit-sha")


def _create_tag(clone: Path, *, ref: str):
    return _bash(
        _step("git-tag", "Create Tag"),
        clone,
        TAG=TAG,
        TAG_MESSAGE=MESSAGE,
        FORCE="false",
        REF=ref,
    )


def _head(repo: Path, ref="HEAD") -> str:
    return _git("rev-parse", ref, cwd=repo).stdout.strip()


def test_commit_step_outputs_the_commit_it_made(remote_and_clone, tmp_path):
    _, clone = remote_and_clone
    (clone / "pyproject.toml").write_text('version = "0.0.3"\n')
    res, sha = _commit_step(clone, tmp_path)
    assert res.returncode == 0, res.stderr
    assert sha == _head(clone)
    assert _git("log", "-1", "--format=%s", cwd=clone).stdout.strip() == (
        "**CI** bump to 0.0.3"
    )


def test_commit_step_outputs_head_when_there_is_nothing_to_commit(
    remote_and_clone, tmp_path
):
    _, clone = remote_and_clone
    before = _head(clone)
    res, sha = _commit_step(clone, tmp_path)
    assert res.returncode == 0 and "No changes to commit" in res.stdout
    assert sha == before == _head(clone)


def test_the_tag_names_the_built_commit_after_a_replay(remote_and_clone, tmp_path):
    """The reported failure, end to end: bump, concurrent merge, replay, tag."""
    origin, clone = remote_and_clone
    (clone / "pyproject.toml").write_text('version = "0.0.3"\n')
    _, built = _commit_step(clone, tmp_path)
    _land_a_concurrent_merge(origin, tmp_path)  # lands README.md on main
    pushed = run_push_step(clone)
    assert pushed.returncode == 0, pushed.stdout + pushed.stderr
    assert _head(clone) != built, "the bump was replayed onto the moved branch"

    res = _create_tag(clone, ref=built)
    assert res.returncode == 0, res.stderr
    assert f"::notice::Tag {TAG} names the built commit {built}" in res.stdout
    assert _head(clone, f"{TAG}^{{commit}}") == built
    # The tag's tree is the built tree: the bump, without the concurrent merge.
    files = _git("ls-tree", "--name-only", TAG, cwd=clone).stdout.split()
    assert "README.md" not in files
    assert _git("show", f"{TAG}:pyproject.toml", cwd=clone).stdout == (
        'version = "0.0.3"\n'
    )
    # ...and the real Push Tag step lands it although no branch contains that commit.
    pushed_tag = _bash(
        _step("git-tag", "Push Tag"),
        clone,
        TAG=TAG,
        TAG_MESSAGE=MESSAGE,
        FORCE="false",
        PUSH_RETRIES="0",
        PUSH_RETRY_DELAY="0",
    )
    assert pushed_tag.returncode == 0, pushed_tag.stdout + pushed_tag.stderr
    assert _head(origin, f"{TAG}^{{commit}}") == built
    assert _head(origin, DEFAULT_BRANCH) != built


def test_without_a_race_the_built_commit_is_the_tip(remote_and_clone, tmp_path):
    _, clone = remote_and_clone
    (clone / "pyproject.toml").write_text('version = "0.0.3"\n')
    _, built = _commit_step(clone, tmp_path)
    assert run_push_step(clone).returncode == 0
    res = _create_tag(clone, ref=built)
    assert res.returncode == 0 and "::notice::" not in res.stdout
    assert _head(clone, f"{TAG}^{{commit}}") == built == _head(clone)


@pytest.mark.parametrize("message", [MESSAGE, ""])
def test_an_empty_ref_tags_head_as_before(remote_and_clone, message):
    _, clone = remote_and_clone
    res = _bash(
        _step("git-tag", "Create Tag"),
        clone,
        TAG=TAG,
        TAG_MESSAGE=message,
        FORCE="false",
        REF="",
    )
    assert res.returncode == 0, res.stderr
    assert _head(clone, f"{TAG}^{{commit}}") == _head(clone)
    kind = _git("cat-file", "-t", TAG, cwd=clone).stdout.strip()
    assert kind == ("tag" if message else "commit")


@pytest.mark.parametrize(
    "workflow", [".github/workflows/uv-ci.yml", "wads/data/github_ci_uv.yml"]
)
def test_the_publish_job_tags_the_bump_commit_output(workflow):
    jobs = yaml.safe_load((ROOT / workflow).read_text())["jobs"]
    steps = {s.get("name"): s for s in jobs["publish"]["steps"]}
    commit_id = steps["Commit Changes"]["id"]
    ref = steps["Tag Repository"]["with"]["ref"]
    assert ref == f"${{{{ steps.{commit_id}.outputs.commit-sha }}}}"


def test_the_commit_action_exposes_its_commit_step_output():
    """Renaming the step id would empty the output and silently tag HEAD again."""
    spec = yaml.safe_load((ROOT / "actions" / "git-commit" / "action.yml").read_text())
    (step,) = [s for s in spec["runs"]["steps"] if s.get("name") == "Commit Changes"]
    assert spec["outputs"]["commit-sha"]["value"] == (
        f"${{{{ steps.{step['id']}.outputs.commit-sha }}}}"
    )
    assert 'echo "commit-sha=' in step["run"]


def test_a_failed_tag_push_after_a_replay_names_the_commit_it_was_built_from(
    remote_and_clone, tmp_path
):
    """The built commit is only on the runner, so the clone-restore hint must say so."""
    from wads.tests.test_git_tag_push_retry import REJECTING_HOOK

    origin, clone = remote_and_clone
    (clone / "pyproject.toml").write_text('version = "0.0.3"\n')
    _, built = _commit_step(clone, tmp_path)
    _land_a_concurrent_merge(origin, tmp_path)
    assert run_push_step(clone).returncode == 0
    assert _create_tag(clone, ref=built).returncode == 0
    hook = origin / "hooks" / "pre-receive"
    hook.write_text(REJECTING_HOOK)
    hook.chmod(0o755)
    res = _bash(
        _step("git-tag", "Push Tag"),
        clone,
        TAG=TAG,
        TAG_MESSAGE=MESSAGE,
        FORCE="false",
        PUSH_RETRIES="0",
        PUSH_RETRY_DELAY="0",
        REJECTIONS="99",
        COUNTER=str(tmp_path / "pushes"),
    )
    assert res.returncode == 1
    assert f"Commit {built} (what was built) exists only on this runner" in res.stdout
    built_from = _git("rev-parse", f"{built}^", cwd=clone).stdout.strip()
    assert f"Tag the commit it was built from instead, {built_from}." in res.stdout
    assert _head(clone) not in res.stdout  # it holds the concurrent merge, unreleased


#: Refuses, in GitHub's words, a commit that is not on the branch and whose workflow
#: files differ from the branch's; with $REFUSE_ALL, every commit.
WORKFLOWS_HOOK = f"""#!/bin/sh
while read -r old new ref; do
  echo "$ref" >> "$PUSHES"
  commit=$(git rev-parse "$new^{{commit}}")
  if [ -z "$REFUSE_ALL" ]; then
    git merge-base --is-ancestor "$commit" {DEFAULT_BRANCH} && continue
    git diff --quiet {DEFAULT_BRANCH} "$commit" -- .github/workflows && continue
  fi
  echo "refusing to allow a GitHub App to create or update workflow" \\
    "\\`.github/workflows/ci.yml\\` without \\`workflows\\` permission" >&2
  exit 1
done
"""


def _release_while_a_workflow_change_lands(remote_and_clone, tmp_path, *, landing):
    """Bump, a concurrent merge of the file ``landing``, replay; the built commit."""
    origin, clone = remote_and_clone
    # Some history: the commit built from has a parent, which must never be tagged.
    _commit(clone, "code.py", "x = 1\n", "the released merge")
    _git("push", "origin", DEFAULT_BRANCH, cwd=clone)
    (clone / "pyproject.toml").write_text('version = "0.0.3"\n')
    _, built = _commit_step(clone, tmp_path)
    other = tmp_path / "other"
    _git("clone", str(origin), str(other), cwd=tmp_path)
    _git("config", "user.email", "ci@example.invalid", cwd=other)
    _git("config", "user.name", "CI", cwd=other)
    (other / landing).parent.mkdir(parents=True, exist_ok=True)
    _commit(other, landing, "on: push\n", "another merge")
    _git("push", "origin", DEFAULT_BRANCH, cwd=other)
    hook = origin / "hooks" / "pre-receive"
    hook.write_text(WORKFLOWS_HOOK)
    hook.chmod(0o755)
    return built


def _push_tag(clone: Path, tmp_path: Path, *, message=MESSAGE, refuse_all=""):
    return _bash(
        _step("git-tag", "Push Tag"),
        clone,
        TAG=TAG,
        TAG_MESSAGE=message,
        FORCE="false",
        PUSH_RETRIES="2",
        PUSH_RETRY_DELAY="0",
        PUSHES=str(tmp_path / "pushes"),
        REFUSE_ALL=refuse_all,
    )


@pytest.mark.parametrize("message", [MESSAGE, ""])
def test_a_workflow_change_during_the_release_tags_the_source_commit(
    remote_and_clone, tmp_path, monkeypatch, message
):
    """Such a refusal is final for the built commit: tag what it was built from (#330)."""
    monkeypatch.setenv("PUSHES", str(tmp_path / "pushes"))
    origin, clone = remote_and_clone
    built = _release_while_a_workflow_change_lands(
        remote_and_clone, tmp_path, landing=".github/workflows/ci.yml"
    )
    built_from = _head(clone, f"{built}^")
    pushed = run_push_step(clone)
    assert pushed.returncode == 0, pushed.stdout + pushed.stderr
    args = ["-a", TAG, "-m", message] if message else [TAG]
    _git("tag", *args, built, cwd=clone)

    res = _push_tag(clone, tmp_path, message=message)
    assert res.returncode == 0, res.stdout + res.stderr
    assert f"::warning::Tag {TAG} names {built_from}" in res.stdout
    assert "::error::" not in res.stdout
    assert _head(origin, f"{TAG}^{{commit}}") == built_from
    kind = _git("cat-file", "-t", TAG, cwd=origin).stdout.strip()
    assert kind == ("tag" if message else "commit")
    # One refusal, then the source commit: a retry could not have helped.
    assert (tmp_path / "pushes").read_text().split().count(f"refs/tags/{TAG}") == 2


def test_another_change_during_the_release_still_tags_the_built_commit(
    remote_and_clone, tmp_path, monkeypatch
):
    monkeypatch.setenv("PUSHES", str(tmp_path / "pushes"))
    origin, clone = remote_and_clone
    built = _release_while_a_workflow_change_lands(
        remote_and_clone, tmp_path, landing="README.md"
    )
    assert run_push_step(clone).returncode == 0
    assert _create_tag(clone, ref=built).returncode == 0
    res = _push_tag(clone, tmp_path)
    assert res.returncode == 0 and "::warning::" not in res.stdout
    assert _head(origin, f"{TAG}^{{commit}}") == built


def test_a_source_commit_refused_too_ends_in_the_error(
    remote_and_clone, tmp_path, monkeypatch
):
    """No endless loop, and the run is red: the release has no tag."""
    monkeypatch.setenv("PUSHES", str(tmp_path / "pushes"))
    origin, clone = remote_and_clone
    built = _release_while_a_workflow_change_lands(
        remote_and_clone, tmp_path, landing=".github/workflows/ci.yml"
    )
    built_from = _head(clone, f"{built}^")
    assert run_push_step(clone).returncode == 0
    assert _create_tag(clone, ref=built).returncode == 0
    res = _push_tag(clone, tmp_path, refuse_all="yes")
    assert res.returncode == 1
    assert f"git tag -a {TAG} {built_from} -m" in res.stdout
    assert _git("tag", "--list", TAG, cwd=origin).stdout.strip() == ""
    assert "Do not re-run this job" in res.stdout
    assert "refusing to allow a GitHub App" in res.stdout  # what GitHub said is shown
    assert "::warning::" not in res.stdout  # nothing names the source commit: no tag
    pushes = (tmp_path / "pushes").read_text().split()
    assert (
        pushes.count(f"refs/tags/{TAG}") == 1 + 3
    )  # the built one, then 1 + 2 retries


def test_a_commit_that_edits_a_workflow_itself_is_not_replaced_by_its_parent(
    remote_and_clone, tmp_path, monkeypatch
):
    """The parent does not hold what such a commit adds: refuse, as before."""
    monkeypatch.setenv("PUSHES", str(tmp_path / "pushes"))
    origin, clone = remote_and_clone
    hook = origin / "hooks" / "pre-receive"
    hook.write_text(WORKFLOWS_HOOK)
    hook.chmod(0o755)
    _git("checkout", "-q", "--detach", cwd=clone)
    (clone / ".github" / "workflows").mkdir(parents=True)
    _commit(clone, ".github/workflows/ci.yml", "on: push\n", "off the branch")
    edited = _head(clone)
    _git("checkout", "-q", DEFAULT_BRANCH, cwd=clone)
    assert _create_tag(clone, ref=edited).returncode == 0
    res = _push_tag(clone, tmp_path)
    assert res.returncode == 1 and "::warning::" not in res.stdout
    assert _git("tag", "--list", TAG, cwd=origin).stdout.strip() == ""


def test_a_parent_that_is_not_on_the_branch_is_not_tagged(
    remote_and_clone, tmp_path, monkeypatch
):
    monkeypatch.setenv("PUSHES", str(tmp_path / "pushes"))
    origin, clone = remote_and_clone
    built = _release_while_a_workflow_change_lands(
        remote_and_clone, tmp_path, landing=".github/workflows/ci.yml"
    )
    _commit(clone, "more.py", "y = 1\n", "a second commit off the branch")
    second = _head(clone)
    _git("reset", "-q", "--hard", built, cwd=clone)
    assert run_push_step(clone).returncode == 0
    assert _create_tag(clone, ref=second).returncode == 0
    res = _push_tag(clone, tmp_path)
    assert res.returncode == 1 and "::warning::" not in res.stdout
    assert _git("tag", "--list", TAG, cwd=origin).stdout.strip() == ""
