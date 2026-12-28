"""How CI runs in the private repositories ``setup_project`` creates: a user setting.

GitHub Actions minutes are free on public repositories and metered on private ones, so a
new private repository may want something else than "every push and pull request, on
GitHub's runners". Say what, per owner, in the user preferences
(:func:`wads.user_dirs.user_preferences_path`)::

    [new_private_repo_ci]
    my-user = "runner:my-label"   # on a self-hosted runner that has this label
    "*" = "on-demand"             # every other owner

The ways:

- ``"auto"`` (the default): as wads always has.
- ``"on-demand"``: CI runs only when asked (:mod:`wads.ci_trigger`).
- ``"runner:LABEL"``: the Linux jobs run on a self-hosted runner. The repository gets the
  full workflow (:data:`wads.github_ci_uv_path`) and not the stub that calls wads', since
  GitHub gives a called workflow the caller's runners only when both have the same owner.
  Its Linux jobs follow the repository variable :data:`RUNS_ON_VARIABLE`, set to ``LABEL``,
  **in a private repository only**: in a public one anybody who opens a pull request would
  run code on that machine. Windows tests are switched off, as they would still run on
  GitHub's metered runners. Registering the runner is yours to do: until one is online with
  that label, jobs wait.

A runner label says where jobs should go, not that a machine is there to take them. To ask
first, name a command of your own at the **top level** of the preferences, before any
table (:data:`RUNNER_CHECK_KEY`)::

    private_repo_ci_runner_check = "my-runner-check has-slot"

``setup_project`` runs it, with the repository's ``OWNER/NAME`` added at the end, before
it uses a runner that the preferences chose. It is not run through a shell. Exit status 0
keeps the runner. Anything else (no such command, no answer in time) leaves CI
on-demand, and the last line the command printed (on stdout, else on stderr) says why. A runner asked for by name, in
the ``private_repo_ci`` argument, is not checked.

With no such setting nothing changes. ``setup_project(..., private_repo_ci=...)`` and
``wads setup-project --private-repo-ci ...`` say it for one repository.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Mapping, Optional

PREFERENCE_KEY = "new_private_repo_ci"
#: The top-level preference naming the command that says whether a runner is there.
RUNNER_CHECK_KEY = "private_repo_ci_runner_check"
RUNNER_CHECK_TIMEOUT_SEC = 60
#: The key of the setting that answers for every owner without one of their own.
ANY_OWNER = "*"

AUTO = "auto"
ON_DEMAND = "on-demand"
RUNNER_PREFIX = "runner:"

#: The repository variable that the Linux jobs of the full workflow read their runner from.
RUNS_ON_VARIABLE = "CI_RUNS_ON"

GH_TIMEOUT_SEC = 60

_LABEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def runner_label(way: str) -> Optional[str]:
    """The label of a ``"runner:LABEL"`` way, None for the other ways.

    >>> runner_label("runner:my-label"), runner_label("on-demand")
    ('my-label', None)
    """
    return way[len(RUNNER_PREFIX) :] if way.startswith(RUNNER_PREFIX) else None


def check_way(way, *, source: str = "private_repo_ci") -> str:
    """``way``, or ``ValueError`` when it is not one of the ways.

    >>> check_way("on-demand")
    'on-demand'
    >>> check_way("on demand")
    Traceback (most recent call last):
    ...
    ValueError: private_repo_ci: 'on demand' is not "auto", "on-demand" or "runner:LABEL"
    """
    if isinstance(way, str):
        label = runner_label(way)
        if way in (AUTO, ON_DEMAND) or (label and _LABEL_RE.fullmatch(label)):
            return way
    raise ValueError(
        f'{source}: {way!r} is not "{AUTO}", "{ON_DEMAND}" or "{RUNNER_PREFIX}LABEL"'
    )


def way_for_owner(owner: str, preferences: Mapping) -> str:
    """How CI runs in a new private repository of ``owner``, by the user's preferences.

    >>> prefs = {"new_private_repo_ci": {"Me": "runner:mine", "*": "on-demand"}}
    >>> way_for_owner("me", prefs), way_for_owner("an-org", prefs), way_for_owner("me", {})
    ('runner:mine', 'on-demand', 'auto')
    """
    ways = preferences.get(PREFERENCE_KEY, {})
    if not isinstance(ways, Mapping):
        raise ValueError(
            f"[{PREFERENCE_KEY}] in the preferences must be a table, owner = way"
        )
    # TOML puts a key that follows a table header inside that table: ignored, the check
    # would let every runner through.
    if RUNNER_CHECK_KEY in ways:
        raise ValueError(
            f"{RUNNER_CHECK_KEY} is inside [{PREFERENCE_KEY}] in the preferences: "
            "move it to the top of the file, before any table"
        )
    if not isinstance(preferences.get(RUNNER_CHECK_KEY, ""), str):
        raise ValueError(f"{RUNNER_CHECK_KEY} in the preferences must be one string")
    # GitHub logins are case-insensitive.
    by_owner = {str(name).lower(): way for name, way in ways.items()}
    way = by_owner.get(owner.lower(), by_owner.get(ANY_OWNER, AUTO))
    return check_way(way, source=f"[{PREFERENCE_KEY}] in the preferences")


def way_if_runner_ready(
    way: str, *, repo: str, preferences: Mapping
) -> tuple[str, str]:
    """``(way, message)``: ``"on-demand"`` in place of a runner that the user's own check
    (:data:`RUNNER_CHECK_KEY`) does not confirm for ``repo``; without a check, or for
    another way, ``way`` as it is and no message.

    >>> way_if_runner_ready("runner:my-label", repo="me/pkg", preferences={})
    ('runner:my-label', '')
    """
    check = preferences.get(RUNNER_CHECK_KEY)
    if runner_label(way) is None or check is None:
        return way, ""
    try:
        command = shlex.split(str(check))
        if not command:  # the repository's name would be run as the command
            raise ValueError(f"{RUNNER_CHECK_KEY} names no command")
        done = subprocess.run(
            [*command, repo],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=RUNNER_CHECK_TIMEOUT_SEC,
        )
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return (
            ON_DEMAND,
            f"CI is on-demand: could not ask whether {repo} has a runner ({exc})",
        )
    if done.returncode == 0:
        return way, ""
    said = done.stdout.strip() or done.stderr.strip() or f"`{check}` said no"
    return ON_DEMAND, f"CI is on-demand: {said.splitlines()[-1]}"


def workflow_template(way: str) -> Optional[str]:
    """The template of ``ci.yml`` that ``way`` needs, None for the usual one."""
    from wads import github_ci_uv_path

    return None if runner_label(way) is None else str(github_ci_uv_path)


def apply_way(way: str, *, repo: str, pkg_dir) -> dict:
    """Make CI run ``way`` in the private ``repo`` (``OWNER/NAME``), whose ``pkg_dir`` was
    populated with the :func:`workflow_template` of ``way``.

    Returns ``{"step": ..., "warning": ..., "message": ...}``: ``step`` when it was done,
    ``warning`` when it was not (every push and pull request then runs CI on GitHub's
    runners), and one line for the user. A failure is reported, never raised: the repository exists by now.
    """
    label = runner_label(check_way(way))
    if way == AUTO:
        return {"step": None, "warning": None, "message": ""}
    apply = _apply_on_demand if label is None else _apply_runner
    try:
        message = apply(repo=repo, pkg_dir=Path(pkg_dir), label=label)
    except Exception as exc:  # noqa: BLE001 - the repository is created: finish and say it
        why = (getattr(exc, "stderr", None) or f"{type(exc).__name__}: {exc}").strip()
        return {
            "step": None,
            "warning": "private_repo_ci_not_set",
            "message": f"WARNING: could not set CI to {way!r} ({why}). "
            "Every push will run it on GitHub's runners. Before pushing, set it by hand: "
            + _by_hand(way, repo=repo, pkg_dir=pkg_dir),
        }
    return {"step": f"private_repo_ci:{way}", "warning": None, "message": message}


def _by_hand(way: str, *, repo: str, pkg_dir) -> str:
    """The command that does what ``way`` asks for.

    >>> _by_hand("runner:my-label", repo="me/pkg", pkg_dir="pkg")
    'gh variable set CI_RUNS_ON --body my-label --repo me/pkg'
    >>> _by_hand("on-demand", repo="me/pkg", pkg_dir="my pkg")
    "wads-migrate ci-on-demand 'my pkg'"
    """
    label = runner_label(way)
    if label is None:
        return f"wads-migrate ci-on-demand {shlex.quote(str(pkg_dir))}"
    return f"gh variable set {RUNS_ON_VARIABLE} --body {label} --repo {repo}"


def _apply_on_demand(*, repo: str, pkg_dir: Path, label: None) -> str:
    from wads.ci_trigger import flip_to_on_demand

    result = flip_to_on_demand(pkg_dir)
    if result.status == "refused":
        raise RuntimeError("; ".join(result.notes))
    return "CI is on-demand: put [run ci] in a commit subject to run it."


def _apply_runner(*, repo: str, pkg_dir: Path, label: str) -> str:
    # pyproject first: should `gh` fail, a repository without Windows tests is no harm.
    _switch_off_windows_tests(pkg_dir / "pyproject.toml")
    subprocess.run(
        ["gh", "variable", "set", RUNS_ON_VARIABLE, "--body", label, "--repo", repo],
        check=True,
        capture_output=True,
        text=True,
        timeout=GH_TIMEOUT_SEC,
    )
    return (
        f"CI runs on your own runner ({RUNS_ON_VARIABLE}={label}). Until one with that "
        "label is registered and online for this repository, its jobs wait. To go back to "
        f"GitHub's runners: gh variable delete {RUNS_ON_VARIABLE} --repo {repo}"
    )


def _switch_off_windows_tests(pyproject: Path) -> None:
    from wads.ci_trigger import _assign, _import_tomlkit, _table_at

    tomlkit = _import_tomlkit()
    # Bytes in and out: the file keeps its line endings.
    text = pyproject.read_bytes().decode("utf-8")
    doc = tomlkit.parse(text)
    _assign(
        _table_at(tomlkit, doc, ("tool", "wads", "ci", "testing")),
        "test_on_windows",
        False,
    )
    new_text = tomlkit.dumps(doc)
    if new_text != text:
        tmp = pyproject.with_name(pyproject.name + ".tmp")
        tmp.write_bytes(new_text.encode("utf-8"))
        os.replace(tmp, pyproject)
