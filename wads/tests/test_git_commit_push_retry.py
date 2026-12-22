"""Behavioural tests for the ``git-commit`` action's push-back step.

The CI publish job uploads to PyPI and *then* pushes the version-bump commit
back to the default branch. When a second PR is merged while the run is in
flight, that push is rejected as non-fast-forward: the release is on PyPI but
its bump commit and tag never land, and the run goes red (i2mint/wads#81).

These tests take the ``Push Changes`` step's shell script straight out of
``actions/git-commit/action.yml`` and run it against throwaway local
repositories that reproduce the race, so the recovery is verified rather than
assumed. They cover the four paths that matter:

- nothing moved: exactly one push attempt, as before the fix;
- the branch moved: the bump commit is replayed on top and lands;
- retries disabled: the historical single-attempt failure is still available;
- the replay conflicts: it fails loudly and leaves no rebase in progress.

They need a POSIX shell, and skip where there is none — the publish job that
runs this step is ubuntu-only.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml


def _working_bash():
    """Path to a bash that can actually run a script, or None.

    Presence is not enough. On a Windows runner ``shutil.which("bash")`` finds
    WSL's stub in ``System32``, which answers every invocation with "Windows
    Subsystem for Linux has no installed distributions" and runs nothing — so
    the candidate is probed rather than trusted.
    """
    candidate = shutil.which("bash")
    if candidate is None:
        return None
    try:
        probe = subprocess.run(
            [candidate, "-c", "echo ok"], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return candidate if probe.stdout.strip() == "ok" else None


BASH = _working_bash()

# The step under test runs as `shell: bash` in the publish job, which is
# `runs-on: ubuntu-latest` — it never executes on Windows. Testing it under Git
# Bash would only add Windows path and quoting semantics that production never
# meets, so the Windows leg of the matrix skips rather than reports noise.
pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or BASH is None or shutil.which("git") is None,
    reason="needs a POSIX bash and git to exercise the push-back script",
)

DEFAULT_BRANCH = "main"
PUSH_STEP_NAME = "Push Changes"


def _repo_root() -> Path:
    """Directory holding the ``actions/`` tree (works from a checkout)."""
    return Path(__file__).resolve().parents[2]


def push_step_script() -> str:
    """The shell script of the action's push step, as CI would run it."""
    action = yaml.safe_load(
        (_repo_root() / "actions" / "git-commit" / "action.yml").read_text()
    )
    steps = action["runs"]["steps"]
    (step,) = [s for s in steps if s.get("name") == PUSH_STEP_NAME]
    return step["run"]


def _git(*args, cwd, check=True):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=check,
        capture_output=True,
        text=True,
    )


def _commit(path: Path, filename: str, content: str, message: str):
    (path / filename).write_text(content)
    _git("add", filename, cwd=path)
    _git("commit", "-m", message, cwd=path)


@pytest.fixture
def remote_and_clone(tmp_path, monkeypatch):
    """A bare 'origin' with one commit, plus a clone sitting on it.

    Returns ``(origin, clone)``. Git identity is set per-repository and the
    home directory is redirected, so the developer's own config cannot leak in.
    """
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "home" / "gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    (tmp_path / "home").mkdir()

    origin = tmp_path / "origin.git"
    _git("init", "--bare", "-b", DEFAULT_BRANCH, str(origin), cwd=tmp_path)

    seed = tmp_path / "seed"
    _git("clone", str(origin), str(seed), cwd=tmp_path)
    _configure(seed)
    _commit(seed, "pyproject.toml", 'version = "0.0.2"\n', "seed")
    _git("push", "-u", "origin", DEFAULT_BRANCH, cwd=seed)

    clone = tmp_path / "clone"
    _git("clone", str(origin), str(clone), cwd=tmp_path)
    _configure(clone)
    return origin, clone


def _configure(path: Path):
    _git("config", "user.email", "ci@example.invalid", cwd=path)
    _git("config", "user.name", "CI", cwd=path)


def run_push_step(
    clone: Path, *, retries: str = "3", branch: str = "", built_from: str = ""
):
    """Run the action's push step in ``clone``, as the composite action does."""
    return subprocess.run(
        [BASH, "-c", push_step_script()],
        cwd=clone,
        capture_output=True,
        text=True,
        env={
            **os.environ,
            "TARGET_BRANCH": branch,
            "REBASE_RETRIES": retries,
            "BUILT_FROM": built_from,
            # The runner sets it for a composite action: the JSON resolver runs
            # wads/scripts/sync_version.py from the action's own checkout.
            "GITHUB_ACTION_PATH": str(_repo_root() / "actions" / "git-commit"),
        },
    )


def _land_a_concurrent_merge(origin: Path, tmp_path: Path, *, filename="README.md"):
    """Push an unrelated commit to ``origin``, as a second merge would."""
    other = tmp_path / f"other-{filename}"
    _git("clone", str(origin), str(other), cwd=tmp_path)
    _configure(other)
    _commit(other, filename, "merged while the run was in flight\n", "another merge")
    _git("push", "origin", DEFAULT_BRANCH, cwd=other)


def _subjects(repo: Path, ref: str):
    out = _git("log", "--format=%s", ref, cwd=repo).stdout
    return out.split("\n")[:-1] if out else []


class TestPushBackRecovery:
    """The rejection path added for i2mint/wads#81."""

    def test_unmoved_branch_pushes_on_the_first_attempt(
        self, remote_and_clone, tmp_path
    ):
        """The normal case is unchanged: one push, no fetch, no rebase."""
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3")

        result = run_push_step(clone)

        assert result.returncode == 0, result.stderr
        assert "Rebasing onto it" not in result.stdout
        assert _subjects(origin, DEFAULT_BRANCH)[0] == "**CI** bump to 0.0.3"

    def test_bump_is_replayed_when_a_merge_lands_during_the_run(
        self, remote_and_clone, tmp_path
    ):
        """The reported failure: the bump lands on top instead of going red."""
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3")
        _land_a_concurrent_merge(origin, tmp_path)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        assert "Rebasing onto it and retrying (1/3)" in result.stdout
        # The bump ends up on top of the merge, and nothing is lost.
        assert _subjects(origin, DEFAULT_BRANCH)[:2] == [
            "**CI** bump to 0.0.3",
            "another merge",
        ]

    def test_a_replayed_bump_names_the_commit_it_was_built_from(
        self, remote_and_clone, tmp_path
    ):
        """#208: the replayed commit sits after merges it does not contain, and its
        subject says which commit the run built, so `git log` cannot be misread."""
        origin, clone = remote_and_clone
        built = _git("rev-parse", "--short", "HEAD", cwd=clone).stdout.strip()
        _commit(
            clone,
            "pyproject.toml",
            'version = "0.0.3"\n',
            "**CI** Formatted code + Updated version to 0.0.3 [skip ci]",
        )
        _land_a_concurrent_merge(origin, tmp_path)

        result = run_push_step(clone, built_from=built)

        assert result.returncode == 0, result.stdout + result.stderr
        assert _subjects(origin, DEFAULT_BRANCH)[:2] == [
            "**CI** Formatted code + Updated version to 0.0.3 "
            f"(built from {built}) [skip ci]",
            "another merge",
        ]

    def test_the_note_is_added_once_over_repeated_races(
        self, remote_and_clone, tmp_path
    ):
        """A merge lands again between the first replay and its push: two rebases, one note."""
        origin, clone = remote_and_clone
        built = _git("rev-parse", "--short", "HEAD", cwd=clone).stdout.strip()
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump [skip ci]")
        # A pre-push hook lands a merge on origin before each of the first two attempts.
        counter = tmp_path / "pushes"
        counter.write_text("0")
        hook = clone / ".git" / "hooks" / "pre-push"
        hook.write_text(
            "#!/bin/sh\n"
            f"n=$(cat {counter})\n"
            f"echo $((n + 1)) > {counter}\n"
            f'if [ "$n" -lt 2 ]; then\n'
            f"  d={tmp_path}/racer$n\n"
            f"  env -u GIT_DIR git clone -q {origin} $d\n"
            f"  cd $d && git config user.email a@b.c && git config user.name x\n"
            f"  echo $n > racer$n.txt && git add . && git commit -q -m \"merge $n\"\n"
            f"  git push -q origin {DEFAULT_BRANCH}\n"
            "fi\n"
        )
        hook.chmod(0o755)

        result = run_push_step(clone, built_from=built)

        assert result.returncode == 0, result.stdout + result.stderr
        assert "Rebasing onto it and retrying (2/3)" in result.stdout
        assert _subjects(origin, DEFAULT_BRANCH)[:3] == [
            f"**CI** bump (built from {built}) [skip ci]",
            "merge 1",
            "merge 0",
        ]

    def test_only_the_subject_line_of_a_multiline_message_is_annotated(
        self, remote_and_clone, tmp_path
    ):
        origin, clone = remote_and_clone
        _commit(
            clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump [skip ci]\n\nbody line"
        )
        _land_a_concurrent_merge(origin, tmp_path)
        assert run_push_step(clone, built_from="abc1234").returncode == 0
        full = _git("log", "-1", "--format=%B", DEFAULT_BRANCH, cwd=origin).stdout
        assert full.strip() == "**CI** bump (built from abc1234) [skip ci]\n\nbody line"

    def test_an_empty_replayed_commit_can_be_annotated(self, remote_and_clone, tmp_path):
        origin, clone = remote_and_clone
        _git("commit", "--allow-empty", "-q", "-m", "**CI** nothing [skip ci]", cwd=clone)
        _land_a_concurrent_merge(origin, tmp_path)
        result = run_push_step(clone, built_from="abc1234")
        assert result.returncode == 0, result.stdout + result.stderr
        assert _subjects(origin, DEFAULT_BRANCH)[0] == "**CI** nothing (built from abc1234) [skip ci]"

    def test_a_commit_upstream_already_holds_is_not_renamed(self, remote_and_clone, tmp_path):
        """The rebase drops our (identical) commit; HEAD is upstream's, which stays as is."""
        origin, clone = remote_and_clone
        _commit(clone, "same.txt", "x\n", "ours [skip ci]")
        other = tmp_path / "twin"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(other, "same.txt", "x\n", "theirs: the very same patch")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)
        result = run_push_step(clone, built_from="abc1234")
        assert result.returncode == 0, result.stdout + result.stderr
        assert _subjects(origin, DEFAULT_BRANCH)[0] == "theirs: the very same patch"

    def test_a_subject_without_the_skip_marker_gets_the_note_appended(
        self, remote_and_clone, tmp_path
    ):
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "release 0.0.3")
        _land_a_concurrent_merge(origin, tmp_path)
        assert run_push_step(clone, built_from="abc1234").returncode == 0
        assert _subjects(origin, DEFAULT_BRANCH)[0] == "release 0.0.3 (built from abc1234)"

    def test_an_unmoved_branch_keeps_the_subject_untouched(
        self, remote_and_clone, tmp_path
    ):
        """No replay, nothing to disambiguate: the subject is exactly what was committed."""
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump [skip ci]")
        assert run_push_step(clone, built_from="abc1234").returncode == 0
        assert _subjects(origin, DEFAULT_BRANCH)[0] == "**CI** bump [skip ci]"

    def test_the_commit_step_exports_what_the_run_built(self):
        action = yaml.safe_load((_repo_root() / "actions" / "git-commit" / "action.yml").read_text())
        assert "built-from" in action["outputs"]
        push = [s for s in action["runs"]["steps"] if s.get("name") == PUSH_STEP_NAME][0]
        assert push["env"]["BUILT_FROM"] == "${{ steps.commit.outputs.built-from }}"

    def test_repeated_races_are_retried_up_to_the_budget(
        self, remote_and_clone, tmp_path
    ):
        """Losing the race twice in a row still lands within the budget."""
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3")
        _land_a_concurrent_merge(origin, tmp_path, filename="a.md")
        _land_a_concurrent_merge(origin, tmp_path, filename="b.md")

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        assert _subjects(origin, DEFAULT_BRANCH)[0] == "**CI** bump to 0.0.3"

    def test_branch_that_moved_by_two_commits_is_replayed_over_both(
        self, remote_and_clone, tmp_path
    ):
        """One rejection, several commits behind: replay lands on the newest tip."""
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3")
        other = tmp_path / "two-merges"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(other, "a.md", "first\n", "merge one")
        _commit(other, "b.md", "second\n", "merge two")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        assert _subjects(origin, DEFAULT_BRANCH)[:3] == [
            "**CI** bump to 0.0.3",
            "merge two",
            "merge one",
        ]

    def test_replay_works_from_a_shallow_checkout(self, tmp_path, monkeypatch):
        """A depth-1 runner checkout must still be able to replay the bump.

        `actions/checkout` clones shallow unless asked otherwise (the publish
        jobs set `fetch-depth: 0`, but this action is generic). A shallow
        repository has no history to rebase against beyond its grafted
        boundary, so this is verified rather than assumed.
        """
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "home" / "gitconfig"))
        (tmp_path / "home").mkdir()

        origin = tmp_path / "origin.git"
        _git("init", "--bare", "-b", DEFAULT_BRANCH, str(origin), cwd=tmp_path)
        seed = tmp_path / "seed"
        _git("clone", str(origin), str(seed), cwd=tmp_path)
        _configure(seed)
        _commit(seed, "pyproject.toml", 'version = "0.0.2"\n', "seed")
        _commit(seed, "history.md", "older\n", "earlier work")
        _git("push", "-u", "origin", DEFAULT_BRANCH, cwd=seed)

        # `--depth` is ignored for a plain local path, so go through file://
        # to get a genuinely shallow clone, like a runner checkout.
        shallow = tmp_path / "shallow"
        _git("clone", "--depth", "1", origin.as_uri(), str(shallow), cwd=tmp_path)
        _configure(shallow)
        assert (shallow / ".git" / "shallow").exists(), "clone was not shallow"

        _commit(
            shallow, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3"
        )
        _land_a_concurrent_merge(origin, tmp_path)

        result = run_push_step(shallow)

        assert result.returncode == 0, result.stdout + result.stderr
        assert _subjects(origin, DEFAULT_BRANCH)[:2] == [
            "**CI** bump to 0.0.3",
            "another merge",
        ]

    def test_zero_retries_keeps_the_historical_failure(
        self, remote_and_clone, tmp_path
    ):
        """The retry is a knob, not a law: 0 restores the pre-fix behaviour."""
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3")
        _land_a_concurrent_merge(origin, tmp_path)

        result = run_push_step(clone, retries="0")

        assert result.returncode == 1
        assert "could not be replayed after 0 rebase attempt(s)" in result.stdout

    def test_conflicting_version_bumps_keep_the_replayed_version(
        self, remote_and_clone, tmp_path
    ):
        """Two releases in flight: the later bump lands on top of the earlier one.

        The concurrent commit is another CI bump of the same version line, which
        is exactly what a second release run leaves behind (i2mint/wads#83). The
        version this run just published to PyPI must still land in git even
        though the whole-file content resolves onto upstream (i2mint/wads#89).
        """
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.4"\n', "**CI** bump to 0.0.4")
        other = tmp_path / "earlier-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(other, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        assert "replaying only the version bump" in result.stdout
        assert _subjects(clone, f"origin/{DEFAULT_BRANCH}")[:2] == [
            "**CI** bump to 0.0.4",
            "**CI** bump to 0.0.3",
        ]
        shown = _git(
            "show", f"origin/{DEFAULT_BRANCH}:pyproject.toml", cwd=clone
        ).stdout
        assert shown == 'version = "0.0.4"\n'
        assert not (clone / ".git" / "rebase-merge").exists()

    def test_queued_releases_each_keep_their_changelog_section(
        self, remote_and_clone, tmp_path
    ):
        """Two queued runs add a CHANGELOG section at the same spot (i2mint/wads#289).

        The later run keeps upstream's file and re-adds only its own section, so
        the replay neither conflicts nor loses either release's entries.
        """
        origin, clone = remote_and_clone
        head = "# Changelog\n\n"
        old = "## [0.0.2] - 2026-01-01\n\n- init\n"
        _commit(clone, "CHANGELOG.md", head + old, "changelog")
        _git("push", "origin", DEFAULT_BRANCH, cwd=clone)
        (clone / "pyproject.toml").write_text('version = "0.0.4"\n')
        _git("add", "pyproject.toml", cwd=clone)
        _commit(
            clone,
            "CHANGELOG.md",
            head + "## [0.0.4] - 2026-01-03\n\n- second\n\n" + old,
            "**CI** bump to 0.0.4",
        )
        other = tmp_path / "earlier-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        (other / "pyproject.toml").write_text('version = "0.0.3"\n')
        _git("add", "pyproject.toml", cwd=other)
        _commit(
            other,
            "CHANGELOG.md",
            head + "## [0.0.3] - 2026-01-02\n\n- first\n\n" + old,
            "**CI** bump to 0.0.3",
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git(
            "show", f"origin/{DEFAULT_BRANCH}:CHANGELOG.md", cwd=clone
        ).stdout
        assert shown == (
            head
            + "## [0.0.4] - 2026-01-03\n\n- second\n\n"
            + "## [0.0.3] - 2026-01-02\n\n- first\n\n"
            + old
        )
        assert not (clone / ".git" / "rebase-merge").exists()

    def _changelog_race(self, origin, clone, tmp_path, upstream_text):
        """This run adds 0.0.4 above 0.0.2/0.0.1; upstream meanwhile commits ``upstream_text``
        (None = deletes the file)."""
        base = "# C\n\n## [0.0.2] - d\n\n- b\n\n## [0.0.1] - d\n\n- a\n"
        _commit(clone, "CHANGELOG.md", base, "changelog")
        _git("push", "origin", DEFAULT_BRANCH, cwd=clone)
        (clone / "pyproject.toml").write_text('version = "0.0.4"\n')
        _git("add", "pyproject.toml", cwd=clone)
        _commit(
            clone, "CHANGELOG.md",
            base.replace("## [0.0.2]", "## [0.0.4] - d\n\n- new\n\n## [0.0.2]"),
            "**CI** bump to 0.0.4",
        )
        other = tmp_path / "other"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        if upstream_text is None:
            _git("rm", "CHANGELOG.md", cwd=other)
            _git("commit", "-m", "drop changelog", cwd=other)
        else:
            _commit(other, "CHANGELOG.md", upstream_text, "hand edit")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)
        return run_push_step(clone)

    def test_a_section_deleted_upstream_is_not_resurrected(
        self, remote_and_clone, tmp_path
    ):
        origin, clone = remote_and_clone
        edited = "# C\n\n## [0.0.2] - d\n\n- b\n"  # a hand edit dropped 0.0.1
        result = self._changelog_race(origin, clone, tmp_path, edited)
        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git("show", f"origin/{DEFAULT_BRANCH}:CHANGELOG.md", cwd=clone).stdout
        assert "## [0.0.4]" in shown and "[0.0.1]" not in shown

    def test_a_changelog_deleted_upstream_does_not_fail_the_release(
        self, remote_and_clone, tmp_path
    ):
        origin, clone = remote_and_clone
        result = self._changelog_race(origin, clone, tmp_path, None)
        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git("show", f"origin/{DEFAULT_BRANCH}:pyproject.toml", cwd=clone).stdout
        assert shown == 'version = "0.0.4"\n'
        tree = _git("ls-tree", "--name-only", f"origin/{DEFAULT_BRANCH}", cwd=clone).stdout
        assert "CHANGELOG.md" not in tree

    def test_real_content_merged_concurrently_survives_the_version_bump_replay(
        self, remote_and_clone, tmp_path
    ):
        """i2mint/wads#89: a real PR merge racing the bump commit must not lose data.

        Reproduces the exact incident: a PR adds a whole new TOML table to
        ``pyproject.toml`` (here standing in for ``[tool.hatch.build]``) and
        merges to the default branch while this run's version-bump-and-format
        commit is in flight on the same file. The old ``checkout --theirs``
        resolution took the replayed commit's WHOLE file -- the version bump's
        pre-merge snapshot -- silently deleting the new table. The fix must keep
        the table (from upstream) AND still land the just-published version
        number (from the replayed commit) in the same conflict resolution.
        """
        origin, clone = remote_and_clone
        # This run's own bump commit: only the version line changes (0.0.2 seed
        # -> 0.0.3), no other content.
        _commit(
            clone,
            "pyproject.toml",
            'version = "0.0.3"\n',
            "**CI** bump to 0.0.3",
        )
        # A real, concurrently-merged PR: adds a whole new table, no version
        # bump (still 0.0.2, the seed version) -- exactly what #95 looked like
        # landing while a stale bump job was mid-flight.
        other = tmp_path / "real-merge"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(
            other,
            "pyproject.toml",
            'version = "0.0.2"\n\n[tool.hatch.build]\nskip-excluded-dirs = true\n',
            "feat: add tool.hatch.build",
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git(
            "show", f"origin/{DEFAULT_BRANCH}:pyproject.toml", cwd=clone
        ).stdout
        # Both properties at once: the real merge's table survives, AND the
        # version this run published lands (not the pre-merge "0.0.2").
        assert "[tool.hatch.build]" in shown
        assert "skip-excluded-dirs = true" in shown
        assert 'version = "0.0.3"' in shown
        assert not (clone / ".git" / "rebase-merge").exists()

    @pytest.mark.parametrize(
        "filename, template",
        [
            ("pyproject.toml", 'version="{}"\n'),  # valid TOML, no spaces
            ("pyproject.toml", "version = '{}'\n"),  # single-quoted literal
            ("pyproject.toml", '  version   =   "{}"\n'),  # indented, padded
            ("setup.cfg", "[metadata]\nversion={}\n"),
        ],
    )
    def test_version_bump_replay_tolerates_version_line_formatting(
        self, remote_and_clone, tmp_path, filename, template
    ):
        """i2mint/wads#98: a differently-formatted version line must still be bumped.

        The replay used to rewrite the version with a ``sed`` that matched only
        ``version = "X.Y.Z"`` (one space each side, double quotes). Any other
        valid spelling made it a silent no-op, so git kept the concurrent
        run's OLDER version while PyPI had this run's newer one (the #83
        desync, with no error logged). The rewrite must keep the file's own
        formatting and change only the version number.
        """
        origin, clone = remote_and_clone
        _commit(clone, filename, template.format("0.0.4"), "**CI** bump to 0.0.4")
        other = tmp_path / "earlier-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(other, filename, template.format("0.0.3"), "**CI** bump to 0.0.3")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git("show", f"origin/{DEFAULT_BRANCH}:{filename}", cwd=clone).stdout
        assert shown == template.format("0.0.4")
        assert _subjects(clone, f"origin/{DEFAULT_BRANCH}")[:2] == [
            "**CI** bump to 0.0.4",
            "**CI** bump to 0.0.3",
        ]
        assert not (clone / ".git" / "rebase-merge").exists()

    def test_only_the_first_version_line_is_rewritten(self, remote_and_clone, tmp_path):
        """Another table's ``version`` key (a tool's own setting) is left alone."""
        origin, clone = remote_and_clone
        tail = '\n[tool.other]\nversion = "9.9.9"\n'
        _commit(clone, "pyproject.toml", 'version = "0.0.4"\n' + tail, "**CI** bump")
        other = tmp_path / "earlier-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(
            other,
            "pyproject.toml",
            'version = "0.0.3"\n' + tail + "\n[tool.added]\nx = 1\n",
            "**CI** bump to 0.0.3, plus a merged table",
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git(
            "show", f"origin/{DEFAULT_BRANCH}:pyproject.toml", cwd=clone
        ).stdout
        assert shown == 'version = "0.0.4"\n' + tail + "\n[tool.added]\nx = 1\n"

    @pytest.mark.parametrize(
        "filename, template",
        [
            (
                "pyproject.toml",
                '[tool.other]\nversion = "9.9.9"\n\n[project]\nname = "p"\n'
                'version = "{}"\n\n[project.urls]\nHomepage = "x"\n',
            ),
            (
                "setup.cfg",
                "[bumpversion]\nversion = 9.9.9\n\n[metadata]\nversion = {}\n",
            ),
            (
                "pyproject.toml",
                '[[tool.a]]\nversion = "9.9.9"\n\n[ project ]  # the package\n'
                'name = "p"\nmatrix = [\n  ["x"],\n]\nversion = "{}"\n\n'
                '[[tool.b]]\nversion = "8.8.8"\n',
            ),
            (
                "setup.cfg",
                "[options]\nversion = 9.9.9\n\n[metadata] ; pkg\nversion = {}\n",
            ),
        ],
    )
    def test_the_project_version_is_bumped_even_after_another_tables_version(
        self, remote_and_clone, tmp_path, filename, template
    ):
        """Only [project] (pyproject) / [metadata] (setup.cfg) holds the version."""
        origin, clone = remote_and_clone
        _commit(clone, filename, template.format("0.0.4"), "**CI** bump to 0.0.4")
        other = tmp_path / "earlier-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(other, filename, template.format("0.0.3"), "**CI** bump to 0.0.3")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git("show", f"origin/{DEFAULT_BRANCH}:{filename}", cwd=clone).stdout
        assert shown == template.format("0.0.4")

    def test_a_version_that_cannot_be_written_back_fails_loudly(
        self, remote_and_clone, tmp_path
    ):
        """i2mint/wads#98: never push a replay that silently kept the old version.

        Upstream switched to a dynamic version (no ``version =`` line left), so
        there is nowhere to write the version this run published. Pushing
        anyway would record a version in git that disagrees with PyPI; the
        step must stop with an error that names the file and the version.
        """
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3")
        other = tmp_path / "went-dynamic"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(other, "pyproject.toml", 'dynamic = ["version"]\n', "go dynamic")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 1
        assert "::error::" in result.stdout
        assert "0.0.3" in result.stdout and "pyproject.toml" in result.stdout
        assert _subjects(clone, f"origin/{DEFAULT_BRANCH}")[0] == "go dynamic"
        assert not (clone / ".git" / "rebase-merge").exists()
        assert not (clone / ".git" / "rebase-apply").exists()

    def test_a_version_file_deleted_upstream_fails_with_a_readable_error(
        self, remote_and_clone, tmp_path
    ):
        """i2mint/wads#98 (UX note): modify/delete conflicts get the step's own error.

        ``git checkout --ours`` has no side to take when upstream deleted the
        file, and used to abort the step under ``set -e`` with git's bare
        "does not have our version", leaving a rebase in progress.
        """
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3")
        other = tmp_path / "deleted"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _git("rm", "-q", "pyproject.toml", cwd=other)
        _git("commit", "-m", "drop pyproject", cwd=other)
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 1
        assert "::error::" in result.stdout
        assert "pyproject.toml" in result.stdout
        assert not (clone / ".git" / "rebase-merge").exists()
        assert not (clone / ".git" / "rebase-apply").exists()

    @staticmethod
    def _npm_files(version, *, deps=None, eol="\n"):
        """A synced ts/package.json and its lockfile at ``version`` (i2mint/wads#210)."""
        manifest = {"name": "demo", "version": version}
        if deps:
            manifest["dependencies"] = deps
        lock = {
            "name": "demo",
            "version": version,
            "lockfileVersion": 3,
            "packages": {"": {"name": "demo", "version": version}},
        }
        dump = lambda d: (json.dumps(d, indent=2) + "\n").replace("\n", eol)
        return {"ts/package.json": dump(manifest), "ts/package-lock.json": dump(lock)}

    def _commit_files(self, repo: Path, files: dict, message: str):
        for rel, text in files.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_bytes(text.encode())
            _git("add", rel, cwd=repo)
        _git("commit", "-m", message, cwd=repo)

    @pytest.mark.parametrize("eol", ["\n", "\r\n"])
    def test_npm_manifests_take_the_replayed_version_too(
        self, remote_and_clone, tmp_path, eol
    ):
        """Two releases in flight under [tool.wads.ci.version].sync (i2mint/wads#210).

        The bump commit also writes ts/package.json and its lockfile, so a queued
        release conflicts on them as on pyproject.toml: they resolve the same way,
        upstream's file with this run's version, in the file's own layout.
        """
        origin, clone = remote_and_clone
        seed = tmp_path / "seed"
        self._commit_files(seed, self._npm_files("0.0.2", eol=eol), "add the npm twin")
        _git("push", "origin", DEFAULT_BRANCH, cwd=seed)
        _git("pull", "-q", "origin", DEFAULT_BRANCH, cwd=clone)

        self._commit_files(
            clone,
            {
                "pyproject.toml": 'version = "0.0.4"\n',
                **self._npm_files("0.0.4", eol=eol),
            },
            "**CI** bump to 0.0.4",
        )
        other = tmp_path / "earlier-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        self._commit_files(
            other,
            {
                "pyproject.toml": 'version = "0.0.3"\n',
                **self._npm_files("0.0.3", eol=eol),
            },
            "**CI** bump to 0.0.3",
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        assert "replaying only the version bump" in result.stdout
        assert _subjects(clone, f"origin/{DEFAULT_BRANCH}")[:2] == [
            "**CI** bump to 0.0.4",
            "**CI** bump to 0.0.3",
        ]
        for rel, expected in self._npm_files("0.0.4", eol=eol).items():
            shown = subprocess.run(
                ["git", "show", f"origin/{DEFAULT_BRANCH}:{rel}"],
                cwd=clone,
                check=True,
                capture_output=True,
            ).stdout
            assert shown == expected.encode(), rel
        assert not (clone / ".git" / "rebase-merge").exists()

    def test_a_subpackage_pyproject_bump_is_replayed_like_the_root_one(
        self, remote_and_clone, tmp_path
    ):
        """sub-publish (i2mint/wads#220) bumps rust/pyproject.toml; a queued run conflicts."""
        origin, clone = remote_and_clone
        seed = tmp_path / "seed"
        self._commit_files(
            seed, {"rust/pyproject.toml": '[project]\nversion = "0.1.0"\n'}, "add rust"
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=seed)
        _git("pull", "-q", "origin", DEFAULT_BRANCH, cwd=clone)
        self._commit_files(
            clone,
            {"rust/pyproject.toml": '[project]\nversion = "0.1.2"\n'},
            "**CI** rust 0.1.2 [skip ci]",
        )
        other = tmp_path / "earlier-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        self._commit_files(
            other,
            {"rust/pyproject.toml": '[project]\nversion = "0.1.1"\n'},
            "**CI** rust 0.1.1 [skip ci]",
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git(
            "show", f"origin/{DEFAULT_BRANCH}:rust/pyproject.toml", cwd=clone
        ).stdout
        assert shown == '[project]\nversion = "0.1.2"\n'

    def test_a_cargo_manifest_bump_is_replayed_with_its_lockfile(
        self, remote_and_clone, tmp_path
    ):
        """[tool.wads.ci.version].sync listing a Cargo.toml (i2mint/wads#210)."""
        origin, clone = remote_and_clone

        def files(v):
            return {
                "rust/Cargo.toml": f'[package]\nname = "a"\nversion = "{v}"\n',
                "rust/Cargo.lock": f'[[package]]\nname = "a"\nversion = "{v}"\n',
            }

        seed = tmp_path / "seed"
        self._commit_files(seed, files("0.1.0"), "add rust")
        _git("push", "origin", DEFAULT_BRANCH, cwd=seed)
        _git("pull", "-q", "origin", DEFAULT_BRANCH, cwd=clone)
        self._commit_files(clone, files("0.1.2"), "**CI** bump 0.1.2 [skip ci]")
        other = tmp_path / "earlier-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        self._commit_files(other, files("0.1.1"), "**CI** bump 0.1.1 [skip ci]")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        for rel, expected in files("0.1.2").items():
            shown = _git("show", f"origin/{DEFAULT_BRANCH}:{rel}", cwd=clone).stdout
            assert shown == expected, rel

    @pytest.mark.parametrize("member", ["rust/py", "Bind"])
    @pytest.mark.parametrize("lock_only", [False, True])
    @pytest.mark.parametrize("tracked", [True, False])
    def test_the_lockfile_of_a_workspace_follows_a_members_replayed_bump(
        self, remote_and_clone, tmp_path, member, lock_only, tracked
    ):
        """The lockfile is at the root: before ``rust/py`` in git's order, after ``Bind``."""
        origin, clone = remote_and_clone
        manifest = f"{member}/Cargo.toml"

        def files(v, *, note="", toml_version=None):
            found = {
                manifest: f'[package]\nname = "m"\nversion = "{toml_version or v}"\n',
                "Cargo.lock": f'[[package]]\nname = "m"\nversion = "{v}"\n{note}',
            }
            return found if tracked else {manifest: found[manifest]}

        seed = tmp_path / "seed"
        ignored = {} if tracked else {".gitignore": "Cargo.lock\n"}
        self._commit_files(seed, {**files("0.1.0"), **ignored}, "add a workspace")
        _git("push", "origin", DEFAULT_BRANCH, cwd=seed)
        _git("pull", "-q", "origin", DEFAULT_BRANCH, cwd=clone)
        self._commit_files(clone, files("0.1.2"), "**CI** bump 0.1.2 [skip ci]")
        if not tracked:
            (clone / "Cargo.lock").write_text('[[package]]\nname = "m"\nversion = "0"\n')
        other = tmp_path / "other"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        upstream = (
            files("0.1.0", note="# upstream\n") if lock_only else files("0.1.1")
        )
        if lock_only and not tracked:
            upstream = {"other.txt": "x"}
        self._commit_files(other, upstream, "upstream")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        at = f"origin/{DEFAULT_BRANCH}"
        assert '"0.1.2"' in _git("show", f"{at}:{manifest}", cwd=clone).stdout
        names = _git("ls-tree", "-r", "--name-only", at, cwd=clone).stdout.split()
        assert ("Cargo.lock" in names) is tracked
        if tracked:
            lock = _git("show", f"{at}:Cargo.lock", cwd=clone).stdout
            assert '"0.1.2"' in lock and "<<<<" not in lock
            assert ("# upstream" in lock) is lock_only

    def test_a_lock_only_conflict_still_gets_the_release_version(
        self, remote_and_clone, tmp_path
    ):
        """The manifest merges cleanly but both sides touched Cargo.lock."""
        origin, clone = remote_and_clone
        lock = lambda v, extra="": f'[[package]]\nname = "a"\nversion = "{v}"\n{extra}'
        toml = lambda v: f'[package]\nname = "a"\nversion = "{v}"\n'
        seed = tmp_path / "seed"
        self._commit_files(
            seed,
            {"rust/Cargo.toml": toml("0.1.0") + "\n# pad\n" * 3, "rust/Cargo.lock": lock("0.1.0")},
            "add rust",
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=seed)
        _git("pull", "-q", "origin", DEFAULT_BRANCH, cwd=clone)
        self._commit_files(
            clone,
            {"rust/Cargo.toml": toml("0.1.2") + "\n# pad\n" * 3, "rust/Cargo.lock": lock("0.1.2")},
            "**CI** bump 0.1.2 [skip ci]",
        )
        other = tmp_path / "other"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        self._commit_files(
            other, {"rust/Cargo.lock": lock("0.1.0", "# upstream\n")}, "upstream lock edit"
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git("show", f"origin/{DEFAULT_BRANCH}:rust/Cargo.lock", cwd=clone).stdout
        assert 'version = "0.1.2"' in shown and "# upstream" in shown

    def test_a_dependency_merged_into_package_json_survives_the_replay(
        self, remote_and_clone, tmp_path
    ):
        """i2mint/wads#89, npm side: upstream's new dependency is kept, our version lands."""
        origin, clone = remote_and_clone
        seed = tmp_path / "seed"
        self._commit_files(seed, self._npm_files("0.0.2"), "add the npm twin")
        _git("push", "origin", DEFAULT_BRANCH, cwd=seed)
        _git("pull", "-q", "origin", DEFAULT_BRANCH, cwd=clone)

        self._commit_files(clone, self._npm_files("0.0.3"), "**CI** bump to 0.0.3")
        other = tmp_path / "real-merge"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        self._commit_files(
            other,
            {
                "ts/package.json": self._npm_files("0.0.2", deps={"zod": "^3"})[
                    "ts/package.json"
                ]
            },
            "feat: depend on zod",
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 0, result.stdout + result.stderr
        shown = _git(
            "show", f"origin/{DEFAULT_BRANCH}:ts/package.json", cwd=clone
        ).stdout
        assert shown == self._npm_files("0.0.3", deps={"zod": "^3"})["ts/package.json"]

    def test_an_npm_conflict_this_commit_did_not_bump_still_aborts(
        self, remote_and_clone, tmp_path
    ):
        """An unsynced package.json touched by this commit but not bumped is a real conflict.

        Upstream released web/ at 1.1.0 while this commit changed another line of
        it at 1.0.0: resolving it as a version file would push 1.0.0 over 1.1.0.
        """
        origin, clone = remote_and_clone
        seed = tmp_path / "seed"
        web = {"name": "web", "version": "1.0.0", "private": True}
        dump = lambda d: json.dumps(d, indent=2) + "\n"
        self._commit_files(seed, {"web/package.json": dump(web)}, "add web")
        _git("push", "origin", DEFAULT_BRANCH, cwd=seed)
        _git("pull", "-q", "origin", DEFAULT_BRANCH, cwd=clone)

        self._commit_files(
            clone,
            {
                "pyproject.toml": 'version = "0.0.3"\n',
                "web/package.json": dump({**web, "private": False}),
            },
            "**CI** bump to 0.0.3",
        )
        other = tmp_path / "web-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        self._commit_files(
            other, {"web/package.json": dump({**web, "version": "1.1.0"})}, "web 1.1.0"
        )
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 1
        assert "conflict with it" in result.stdout
        shown = _git(
            "show", f"origin/{DEFAULT_BRANCH}:web/package.json", cwd=clone
        ).stdout
        assert json.loads(shown)["version"] == "1.1.0"
        assert not (clone / ".git" / "rebase-merge").exists()
        assert not (clone / ".git" / "rebase-apply").exists()

    def test_an_unwritable_npm_version_fails_loudly(self, remote_and_clone, tmp_path):
        """A version npm rejects is never pushed half-written: the rebase is aborted."""
        origin, clone = remote_and_clone
        seed = tmp_path / "seed"
        self._commit_files(seed, self._npm_files("0.0.2"), "add the npm twin")
        _git("push", "origin", DEFAULT_BRANCH, cwd=seed)
        _git("pull", "-q", "origin", DEFAULT_BRANCH, cwd=clone)

        manifest = '{\n  "name": "demo",\n  "version": "1.0rc1"\n}\n'
        self._commit_files(clone, {"ts/package.json": manifest}, "**CI** bump")
        other = tmp_path / "earlier-release"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        self._commit_files(other, self._npm_files("0.0.3"), "**CI** bump to 0.0.3")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 1
        assert "::error::Could not write version 1.0rc1" in result.stdout
        assert "ts/package.json" in result.stdout
        assert not (clone / ".git" / "rebase-merge").exists()
        assert not (clone / ".git" / "rebase-apply").exists()

    def test_conflicting_replay_fails_cleanly(self, remote_and_clone, tmp_path):
        """A conflict outside the version files aborts rather than wedging the repo.

        A formatter hunk replayed over a real change from the concurrent merge
        would silently drop that change, so nothing but version files is ever
        resolved automatically.
        """
        origin, clone = remote_and_clone
        _commit(clone, "README.md", "formatted by CI\n", "**CI** Formatted code")
        other = tmp_path / "conflicting"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(other, "README.md", "a real change\n", "a real change")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 1
        assert "conflict with it" in result.stdout
        # No rebase left in progress for a human to trip over.
        assert not (clone / ".git" / "rebase-merge").exists()
        assert not (clone / ".git" / "rebase-apply").exists()

    def test_a_version_conflict_mixed_with_another_still_aborts(
        self, remote_and_clone, tmp_path
    ):
        origin, clone = remote_and_clone
        _commit(clone, "pyproject.toml", 'version = "0.0.4"\n', "**CI** bump to 0.0.4")
        _commit(clone, "README.md", "formatted by CI\n", "**CI** Formatted code")
        other = tmp_path / "mixed"
        _git("clone", str(origin), str(other), cwd=tmp_path)
        _configure(other)
        _commit(other, "pyproject.toml", 'version = "0.0.3"\n', "**CI** bump to 0.0.3")
        _commit(other, "README.md", "a real change\n", "a real change")
        _git("push", "origin", DEFAULT_BRANCH, cwd=other)

        result = run_push_step(clone)

        assert result.returncode == 1
        assert not (clone / ".git" / "rebase-merge").exists()

    def test_pushing_another_branch_does_not_rebase_the_checked_out_one(
        self, remote_and_clone, tmp_path
    ):
        """An explicit, non-checked-out `branch` keeps single-attempt behaviour."""
        origin, clone = remote_and_clone
        _git("checkout", "-b", "side", cwd=clone)
        _commit(clone, "side.md", "side work\n", "side commit")
        _land_a_concurrent_merge(origin, tmp_path)

        result = run_push_step(clone, branch=DEFAULT_BRANCH)

        # `main` is not checked out here, so there is nothing safe to replay.
        assert result.returncode == 1
        assert "0 rebase attempt(s)" in result.stdout
        assert _subjects(clone, "side")[0] == "side commit"


class TestPushStepContract:
    """Guards on the shape of the step, for readers of the action file."""

    def test_retry_budget_is_an_input_not_a_literal(self):
        """No magic number: the budget is a documented, overridable input."""
        action = yaml.safe_load(
            (_repo_root() / "actions" / "git-commit" / "action.yml").read_text()
        )
        knob = action["inputs"]["push-rebase-retries"]
        assert knob["description"].strip()
        assert knob["default"] == "3"

    def test_step_reads_its_inputs_from_env(self):
        """Interpolating inputs into bash directly is how quoting bugs start."""
        action = yaml.safe_load(
            (_repo_root() / "actions" / "git-commit" / "action.yml").read_text()
        )
        (step,) = [
            s for s in action["runs"]["steps"] if s.get("name") == PUSH_STEP_NAME
        ]
        assert set(step["env"]) == {"TARGET_BRANCH", "REBASE_RETRIES", "BUILT_FROM"}
        assert "${{" not in step["run"]
