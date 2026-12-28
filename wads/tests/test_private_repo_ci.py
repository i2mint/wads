"""How CI runs in a new private repository: the ``[new_private_repo_ci]`` preferences, and
the runner variable that the Linux jobs follow. A fake ``gh``: nothing is created."""

import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from wads import github_ci_uv_path, private_repo_ci, project_setup, user_dirs
from wads.ci_config import CIConfig
from wads.private_repo_ci import RUNS_ON_VARIABLE

ROUTED = "${{ github.event.repository.private && vars.CI_RUNS_ON || 'ubuntu-latest' }}"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """``setup(preferences, **options)``: a real populate around a fake GitHub.

    Returns the result, the ``CIConfig`` and ``ci.yml`` it wrote, and the ``gh`` calls."""
    calls, pkg = [], tmp_path / "pkg"
    real_run = subprocess.run

    def run(cmd, *args, **kwargs):
        if cmd[0] != "gh":
            return real_run(cmd, *args, **kwargs)
        calls.append(cmd)
        if setup.gh_fails:
            raise subprocess.CalledProcessError(1, cmd, stderr="no such scope")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def create(name, *, org, **_):
        real_run(["git", "init", "-q", str(pkg)], check=True)
        url = f"https://github.com/{org}/{name}"
        real_run(["git", "-C", str(pkg), "remote", "add", "origin", url], check=True)

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(project_setup, "create_github_repo", create)
    monkeypatch.setattr(
        project_setup,
        "ensure_pypi_secret",
        lambda *a, **k: {"status": "set", "message": ""},
    )
    path = tmp_path / "preferences.toml"
    monkeypatch.setattr(user_dirs, "user_preferences_path", lambda: path)

    def setup(preferences="", *, exists=False, **options):
        path.write_text(preferences)
        monkeypatch.setattr(project_setup, "repo_exists", lambda *a, **k: exists)
        if exists:
            create("pkg", org="Me")
        result = project_setup.setup_project(
            "pkg", org="Me", author="A", proj_rootdir=str(pkg), **options
        )
        config = CIConfig.from_file(pkg / "pyproject.toml")
        return result, config, (pkg / ".github/workflows/ci.yml").read_text(), calls

    setup.gh_fails = False
    return setup


def test_nothing_changes_without_the_setting(setup):
    result, config, stub, calls = setup()
    assert config.trigger_mode == "auto" and config.test_on_windows
    assert "pull_request" in stub and "uv-ci.yml@" in stub and not calls
    assert not [s for s in result["steps_completed"] if s.startswith("private_repo_ci")]


def test_the_owner_s_own_way_wins_over_the_one_for_everybody(setup):
    result, config, stub, calls = setup(
        '[new_private_repo_ci]\n"*" = "on-demand"\nme = "runner:my-label"\n'
    )
    assert calls == [
        [
            "gh",
            "variable",
            "set",
            RUNS_ON_VARIABLE,
            "--body",
            "my-label",
            "--repo",
            "Me/pkg",
        ]
    ]
    assert not config.test_on_windows and config.trigger_mode == "auto"
    # the full workflow, owned by the repository: a called one could not use its runners
    assert "uv-ci.yml@" not in stub and "pull_request" in stub
    assert yaml.safe_load(stub)["jobs"]["validation"]["runs-on"] == ROUTED
    assert "private_repo_ci:runner:my-label" in result["steps_completed"]


def test_on_demand_for_any_other_owner(setup):
    result, config, stub, calls = setup('[new_private_repo_ci]\n"*" = "on-demand"\n')
    assert config.trigger_mode == "on-demand" and not config.test_on_windows
    assert "pull_request" not in stub and "[run ci]" in stub and not calls
    assert not config.publish_enabled  # the private default still holds
    assert "private_repo_ci:on-demand" in result["steps_completed"]


def test_the_argument_wins_over_the_preferences(setup):
    _, config, _, calls = setup(
        '[new_private_repo_ci]\n"*" = "runner:x"\n', private_repo_ci="auto"
    )
    assert config.trigger_mode == "auto" and config.test_on_windows and not calls


@pytest.mark.parametrize("options", [{"public": True}, {"exists": True}])
def test_a_public_or_existing_repository_is_left_alone(setup, options):
    preferences = '[new_private_repo_ci]\n"*" = "runner:x"\n'
    result, config, stub, calls = setup(preferences, **options)
    assert config.test_on_windows and "uv-ci.yml@" in stub and not calls
    assert "private_repo_ci_ignored" not in result["warnings"]


def test_a_choice_that_cannot_apply_is_said(setup):
    result, config, _, _ = setup(public=True, private_repo_ci="on-demand")
    assert config.trigger_mode == "auto"
    assert "private_repo_ci_ignored" in result["warnings"]


@pytest.mark.parametrize("way", ['"sometimes"', '"runner:"', '"runner:a b"', "3"])
def test_a_mistyped_way_stops_before_anything_is_created(setup, tmp_path, way):
    with pytest.raises(ValueError, match="new_private_repo_ci"):
        setup(f'[new_private_repo_ci]\n"*" = {way}\n')
    assert not (tmp_path / "pkg").exists()


def test_a_failure_is_said_and_the_project_is_still_made(setup, capsys):
    setup.gh_fails = True
    result, *_ = setup('[new_private_repo_ci]\n"*" = "runner:x"\n')
    assert "private_repo_ci_not_set" in result["warnings"]
    out = capsys.readouterr().out
    assert "no such scope" in out and "gh variable set CI_RUNS_ON" in out
    assert "Every push will run it on GitHub's" in out


def test_the_command_takes_the_way(monkeypatch):
    from wads import __main__

    seen = {}
    monkeypatch.setattr(
        __main__._project_setup, "setup_project", lambda name, **kw: seen.update(kw)
    )
    __main__.setup_project("pkg")
    assert seen["private_repo_ci"] is None
    __main__.setup_project("pkg", private_repo_ci="on-demand")
    assert seen["private_repo_ci"] == "on-demand"


def test_a_mistyped_way_does_not_stop_a_call_it_cannot_concern(setup):
    result, *_ = setup('[new_private_repo_ci]\n"*" = "sometimes"\n', public=True)
    assert "populated" in result["steps_completed"]


def test_every_linux_job_follows_the_variable_of_a_private_repository_only():
    jobs = yaml.safe_load(Path(github_ci_uv_path).read_text())["jobs"]
    where = {name: job["runs-on"] for name, job in jobs.items() if "runs-on" in job}
    assert where.pop("windows-validation") == "windows-latest"
    assert where and set(where.values()) == {ROUTED}


def test_a_new_private_repository_is_written_without_a_docs_site(setup):
    result, config, *_ = setup()
    assert config.docs_enabled is False
    assert "docs_site_disabled_private" in result["steps_completed"]


def test_a_new_public_repository_keeps_its_docs_site(setup):
    result, config, *_ = setup(public=True)
    assert config.docs_enabled is True
    assert "docs_site_disabled_private" not in result["steps_completed"]


# The runner check: a command of the user's own, asked before a runner is used.

RUNNER = '[new_private_repo_ci]\n"*" = "runner:x"\n'


def _checked(check, preferences=RUNNER):
    """``preferences`` with ``check`` as the top-level runner check."""
    return f"private_repo_ci_runner_check = {json.dumps(check)}\n{preferences}"


def _command(tmp_path, body):
    """A check command that runs the Python ``body`` and records its arguments."""
    script, asked = tmp_path / "check.py", tmp_path / "asked"
    script.write_text(
        "import pathlib, sys, time\n"
        f"pathlib.Path({str(asked)!r}).write_text(' '.join(sys.argv[1:]))\n{body}\n"
    )
    return shlex.join([sys.executable, str(script)]), asked


def test_a_check_that_says_yes_keeps_the_runner(setup, tmp_path):
    check, asked = _command(tmp_path, "sys.exit(0)")
    result, _, _, calls = setup(_checked(f"{check} has-slot"))
    assert "private_repo_ci:runner:x" in result["steps_completed"]
    assert [c[1:4] for c in calls] == [["variable", "set", RUNS_ON_VARIABLE]]
    assert asked.read_text() == "has-slot Me/pkg"


@pytest.mark.parametrize("code", [1, 2])
def test_a_check_that_says_no_leaves_ci_on_demand(setup, tmp_path, capsys, code):
    check, _ = _command(tmp_path, f"print('first'); print('no slot'); sys.exit({code})")
    result, config, _, calls = setup(_checked(check))
    assert "private_repo_ci:on-demand" in result["steps_completed"]
    assert "private_repo_ci_runner_not_ready" in result["warnings"]
    assert config.trigger_mode == "on-demand"
    assert not calls
    assert "CI is on-demand: no slot" in capsys.readouterr().out


@pytest.mark.parametrize(
    "check", ["no-such-command-here", "", "   ", "unbalanced 'quote"]
)
def test_a_check_that_cannot_run_leaves_ci_on_demand(setup, check, capsys):
    result, _, _, calls = setup(_checked(check))
    assert "private_repo_ci:on-demand" in result["steps_completed"]
    assert "private_repo_ci_runner_not_ready" in result["warnings"]
    if not check.strip():
        assert "names no command" in capsys.readouterr().out
    assert not calls


def test_a_check_that_hangs_leaves_ci_on_demand(setup, tmp_path, monkeypatch):
    monkeypatch.setattr(private_repo_ci, "RUNNER_CHECK_TIMEOUT_SEC", 0.5)
    check, _ = _command(tmp_path, "time.sleep(30)")
    result, _, _, calls = setup(_checked(check))
    assert "private_repo_ci:on-demand" in result["steps_completed"]
    assert "private_repo_ci_runner_not_ready" in result["warnings"]
    assert not calls


@pytest.mark.parametrize("check", [["a", "list"], False])
def test_a_check_that_is_not_a_string_stops_before_anything_is_created(
    setup, tmp_path, check
):
    with pytest.raises(ValueError, match="one string"):
        setup(_checked(check))
    assert not (tmp_path / "pkg").exists()


@pytest.mark.parametrize(
    "preferences, options",
    [
        (RUNNER, {"private_repo_ci": "runner:x"}),
        (RUNNER, {"public": True}),
        (RUNNER, {"exists": True}),
        ('[new_private_repo_ci]\n"*" = "on-demand"\n', {}),
    ],
)
def test_the_check_is_asked_only_about_a_runner_from_the_preferences(
    setup, tmp_path, preferences, options
):
    check, asked = _command(tmp_path, "sys.exit(1)")
    setup(_checked(check, preferences), **options)
    assert not asked.exists()


def test_a_check_written_inside_the_table_is_refused(setup, tmp_path):
    with pytest.raises(ValueError, match="before any table"):
        setup(RUNNER + 'private_repo_ci_runner_check = "my-check"\n')
    assert not (tmp_path / "pkg").exists()
