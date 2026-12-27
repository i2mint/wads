#!/usr/bin/env python3
"""
Read CI Configuration and Export to GitHub Actions

This script reads CI configuration from pyproject.toml and exports it as
GitHub Actions outputs and environment variables.

Usage:
    python -m wads.scripts.read_ci_config [path_to_pyproject]

Environment:
    GITHUB_OUTPUT - Path to GitHub Actions output file
    GITHUB_ENV - Path to GitHub Actions environment file
    GITHUB_STEP_SUMMARY - Path to GitHub Actions step summary file
"""

import functools
import json
import os
import secrets
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also under `-m`
from _checkout_import import load_wads_module  # noqa: E402


def _set_output(name: str, value):
    """Set GitHub Actions output."""
    output_file = os.environ.get("GITHUB_OUTPUT")
    if not output_file:
        print(
            f"Warning: GITHUB_OUTPUT not set, skipping output: {name}", file=sys.stderr
        )
        return

    with open(output_file, "a") as f:
        # Handle multiline values
        if isinstance(value, (list, dict)):
            value = json.dumps(value)
        elif isinstance(value, bool):
            value = str(value).lower()
        f.write(f"{name}={value}\n")


def _set_env(name: str, value):
    """Set GitHub Actions environment variable."""
    env_file = os.environ.get("GITHUB_ENV")
    if not env_file:
        print(f"Warning: GITHUB_ENV not set, skipping env var: {name}", file=sys.stderr)
        return

    with open(env_file, "a") as f:
        if isinstance(value, (list, dict)):
            value = json.dumps(value)
        elif isinstance(value, bool):
            value = str(value).lower()
        f.write(f"{name}={value}\n")


def _project_dir(pyproject_path: str | Path) -> Path:
    path = Path(pyproject_path)
    return path if path.is_dir() else path.parent


def _read_toml(path: Path) -> dict:
    try:
        import tomllib
    except ImportError:  # Python < 3.11
        import tomli as tomllib
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ValueError(f"cannot read {path}: {e}") from None


def pinned_runs_matrix_include(config) -> list[dict]:
    """The validation matrix's ``include`` entries, one per pinned run (issue #189).

    Each is self-contained, ``{"python-version": ..., "pinned": {name, requirements,
    pytest_args}}``: the ``pinned`` object overwrites the matrix's base ``pinned: false``,
    so GitHub adds it as a new leg instead of merging it into an existing one.
    ``pytest_args`` is joined, as ``run-tests-uv`` takes it. Invalid entries raise
    (``CIConfig.pinned_test_runs`` fails closed); nothing runs when tests are off.

    >>> from wads.ci_config import CIConfig
    >>> pinned = [{"name": "old", "requirements": ["attrs==22.1.0"], "pytest_args": ["-x", "t"]}]
    >>> config = CIConfig({"tool": {"wads": {"ci": {"testing": {"pinned": pinned}}}}})
    >>> pinned_runs_matrix_include(config)  # doctest: +NORMALIZE_WHITESPACE
    [{'python-version': '3.10',
      'pinned': {'name': 'old', 'requirements': ['attrs==22.1.0'], 'pytest_args': '-x t'}}]
    """
    runs = config.pinned_test_runs  # validated even when tests are off: fail closed
    if not config.tests_enabled:
        return []
    return [
        {
            "python-version": run.python_version,
            "pinned": {
                "name": run.name,
                "requirements": list(run.requirements),
                "pytest_args": " ".join(run.pytest_args),
            },
        }
        for run in runs
    ]


def decided_here(decide, visibility) -> tuple:
    """``decide(visibility)``, a ``(verdict, why)``, for the repository of this run.

    ``visibility`` is a function, called only when the answer depends on it. Outside a
    workflow run nothing is published and there is no repository to ask about:
    ``pyproject.toml`` alone answers.
    """
    known = load_wads_module("repo_visibility")
    if not known.in_github_actions():
        return decide(known.PUBLIC)[0], "not in a workflow run"
    if (a_yes_everywhere := decide(known.PRIVATE))[0]:
        return a_yes_everywhere
    if not (a_no_everywhere := decide(known.PUBLIC))[0]:
        return a_no_everywhere
    return decide(visibility())


@functools.lru_cache(maxsize=None)
def _visibility_now() -> str:
    known = load_wads_module("repo_visibility")
    token = os.environ.get("WADS_VISIBILITY_TOKEN", "")
    now = known.repository_visibility(token=token)
    if now == known.UNKNOWN:
        print(
            "::warning title=Repository visibility::It could not be read, so this run "
            "takes the repository for a private one: no docs site and no release, unless "
            "pyproject.toml asks for them. If the repository is public, run it again."
        )
    return now


def _publish_marker_here(config) -> str:
    """The marker that releases a commit here. Where none does, words nobody can write in
    a commit subject: the workflows ask ``contains(subject, marker)``, which is true of an
    empty marker."""
    marker = config.publish_marker  # validated wherever this runs
    if config.release("private")[0]:
        return marker  # released in any repository: nothing to ask
    kept, _ = decided_here(
        lambda visibility: (config.release_marker(visibility) is not None, ""),
        _visibility_now,
    )
    if kept:
        return marker
    return f"no marker releases this repository {secrets.token_hex(16)}"


def read_and_export_ci_config(pyproject_path: str | Path = ".") -> int:
    """
    Read CI configuration and export to GitHub Actions.

    Args:
        pyproject_path: Path to pyproject.toml file or directory containing it

    Returns:
        Exit code (0 for success, 1 for failure)
    """
    try:
        ci_config_module = load_wads_module("ci_config")
        read_ci_config = ci_config_module.read_ci_config
        doctests_hidden_by_testpaths = ci_config_module.doctests_hidden_by_testpaths
        overridden_testpaths = ci_config_module.overridden_testpaths
        subpackages_without_reusable_workflow = (
            ci_config_module.subpackages_without_reusable_workflow
        )

        # Read configuration
        config = read_ci_config(pyproject_path)
        _visibility_now.cache_clear()  # one reading per run of this function

        # Export as outputs and environment variables

        # Project metadata
        _set_output("project-name", config.project_name)
        _set_env("PROJECT_NAME", config.project_name)

        # Testing configuration
        _set_output("python-versions", config.python_versions)
        _set_output("pytest-args", " ".join(config.pytest_args))
        _set_output("coverage-enabled", config.coverage_enabled)
        _set_output("exclude-paths", ",".join(config.exclude_paths))
        _set_output("test-on-windows", config.test_on_windows)
        _set_output("windows-blocking", config.windows_blocking)
        _set_output("job-timeout-minutes", config.job_timeout_minutes)
        _set_output("tests-enabled", config.tests_enabled)
        # [tool.wads.ci.commands] pre_test / post_test, as JSON lists (issue #203)
        _set_output("pre-test-commands", list(config.commands_pre_test))
        _set_output("post-test-commands", list(config.commands_post_test))
        _set_output("pinned-runs", pinned_runs_matrix_include(config))

        # Native (maturin) builds (i2mint/wads#166). An invalid native setting raises:
        # the setup job goes red rather than release something else.
        native = load_wads_module("native_build").native_build_config(config.data)
        _set_output("native", native is not None)
        _set_output("native-targets", native.matrix() if native else [])
        _set_output("native-options", native.options() if native else {})

        # Native subpackages (i2mint/wads#220): [[tool.wads.ci.packages]]. Invalid
        # entries raise, as an invalid native setting does.
        subpackages = load_wads_module("subpackages").subpackage_configs(
            config.data,
            read_pyproject=lambda d: _read_toml(
                _project_dir(pyproject_path) / d / "pyproject.toml"
            ),
        )
        _set_output(
            "subpackages",
            [
                {
                    "name": p.name,
                    "dir": p.dir,
                    "release": p.release,
                    "tag_prefix": p.tag_prefix,
                }
                for p in subpackages
            ],
        )

        # One version across PyPI and npm (i2mint/wads#210): the manifests the
        # publish job writes the bumped version into. Versions that already
        # disagree fail here, before any release.
        version_sync = load_wads_module("version_sync")
        _set_output("version-sync", version_sync.sync_files(config.data))
        version_sync.check_versions_agree(_project_dir(pyproject_path), config.data)

        # Build configuration
        _set_output("build-sdist", config.build_sdist)
        _set_output("build-wheel", config.build_wheel)

        # Installer configuration
        _set_output("installer", config.installer)
        _set_output("install-extras", config.install_extras)

        # Metrics configuration
        _set_output("metrics-enabled", config.metrics_enabled)
        _set_output("metrics-config-path", config.metrics_config_path)
        _set_output("metrics-storage-branch", config.metrics_storage_branch)
        _set_output("metrics-python-version", config.metrics_python_version)
        _set_output("metrics-force-run", config.metrics_force_run)

        # Quality / docs gates (consumed by template `if:` conditions)
        _set_output("ruff-enabled", config.is_ruff_enabled())
        _set_output("black-enabled", config.is_black_enabled())
        _set_output("mypy-enabled", config.is_mypy_enabled())
        docs_enabled, docs_why = decided_here(config.docs_site, _visibility_now)
        _set_output("docs-enabled", docs_enabled)

        # Licence perimeter gate. Opt-in (default false) so adding it to the
        # reusable workflow cannot redden the CI of every caller at once.
        _set_output("licence-enabled", config.licence_enabled)

        # Publish gate + commit-message markers (consumed by the publish job)
        publish_enabled, publish_why = decided_here(config.release, _visibility_now)
        _set_output("publish-enabled", publish_enabled)
        _set_output("skip-ci-marker", config.publish_skip_ci_marker)
        _set_output("publish-marker", _publish_marker_here(config))
        _set_output("skip-publish-marker", config.publish_skip_publish_marker)
        _set_output("skip-pages-marker", config.docs_skip_marker)

        # Trigger gate (consumed by every job after setup): in on-demand mode
        # a job runs only on workflow_dispatch or a commit subject carrying
        # the run-ci marker.
        _set_output("trigger-mode", config.trigger_mode)
        _set_output("run-ci-marker", config.run_ci_marker)
        # The deploy rung of the on-demand ladder (i2mint/wads#131).
        _set_output("deploy-marker", config.deploy_marker)
        _set_output("run-ci-publishes", config.run_ci_publishes)

        # Environment-variable policy (consumed by the export-ci-env action).
        # These decide which secrets are written into the job environment and
        # which are mandatory; the transport superset lives in the workflow YAML.
        _set_output("env-required", config.env_vars_required)
        _set_output("env-test", config.env_vars_test)
        _set_output("env-extra", config.env_vars_extra)
        _set_output("env-defaults", config.env_vars_defaults)
        _set_output("env-aliases", config.env_secret_aliases)

        # Declared test tooling that CI will not install (i2mint/wads#59).
        # A warning only: installing it automatically would change what every
        # repo without an explicit `extras` setting runs.
        try:
            uninstalled = config.uninstalled_test_extras
        except Exception:  # a diagnostic must never fail the setup job
            uninstalled = {}
        for extra, packages in uninstalled.items():
            print(
                f"::warning title=Test extra not installed::The '{extra}' extra "
                f"({', '.join(packages)}) is not installed in CI, because "
                f"[tool.wads.ci.install].extras is unset (CI installs core "
                f'dependencies only). Set extras = "{extra}" to install it, '
                f'or extras = "" to keep core-only and silence this warning.'
            )

        # [tool.wads.ci.commands] keys CI never runs (i2mint/wads#228): warn instead of
        # letting a repo believe its `test`/`lint`/`format` commands guard anything.
        try:
            ignored = config.ignored_commands
        except Exception:  # a diagnostic must never fail the setup job
            ignored = {}
        for key, commands in ignored.items():
            print(
                f"::warning title=CI commands ignored::"
                f"{ci_config_module.ignored_commands_message(key, commands)}"
            )

        # Legacy [tool.wads.ci.testing].system_dependencies (i2mint/wads#298): CI never
        # installs it; only [tool.wads.ops.*] is read.
        try:
            legacy_deps = config.ignored_system_dependencies
        except Exception:  # a diagnostic must never fail the setup job
            legacy_deps = []
        if legacy_deps:
            print(
                f"::warning title=system_dependencies ignored::"
                f"{ci_config_module.ignored_system_dependencies_message(legacy_deps)}"
            )

        # testpaths that leave the package's doctests uncollected (i2mint/wads#56).
        # A warning only: it never reddens a run that is green today.
        try:
            hidden = doctests_hidden_by_testpaths(
                config.data, _project_dir(pyproject_path)
            )
        except Exception:  # a diagnostic must never fail the setup job
            hidden = []
        for package_dir in hidden:
            print(
                f"::warning title=Doctests not collected::{package_dir}/ has doctests "
                f"but [tool.pytest.ini_options].testpaths does not include it, so CI "
                f"(pytest --doctest-modules, no path) never runs them. Add "
                f'"{package_dir}" to testpaths, or (uv-based CI) set '
                f"[tool.wads.ci.testing].package_doctests = true, which also puts a "
                f"time limit on each test (see i2mint/wads#56)."
            )

        # testpaths overridden by a path in pytest_args (i2mint/wads#287). A warning only.
        try:
            overridden = overridden_testpaths(config.data, _project_dir(pyproject_path))
        except Exception:  # a diagnostic must never fail the setup job
            overridden = []
        for testpath in overridden:
            print(
                f"::warning title=testpaths overridden::[tool.pytest.ini_options].testpaths "
                f'names "{testpath}", but a path in [tool.wads.ci.testing].pytest_args '
                f'replaces testpaths, so CI never collects it. Add "{testpath}" to '
                f"pytest_args (see i2mint/wads#287)."
            )

        # [[tool.wads.ci.packages]] needs a job that releases them (i2mint/wads#253).
        try:
            inline_ci = subpackages_without_reusable_workflow(
                config.data, _project_dir(pyproject_path)
            )
        except Exception:  # a diagnostic must never fail the setup job
            inline_ci = False
        if inline_ci:
            print(
                "::warning title=Subpackages not released::[[tool.wads.ci.packages]] is "
                "set, but no workflow calls the reusable uv-ci.yml or "
                "subpackage-release.yml (an inline copy that predates it), so nothing is "
                "released from those directories. Convert with `wads-migrate ci-to-stub`, "
                "or copy wads/data/github_ci_uv.yml again (see i2mint/wads#253)."
            )

        # check.windows commands cmd.exe cannot run, e.g. `which` (i2mint/wads#192),
        # when a Windows job will run them. Reported, never rewritten.
        unix_only = []
        if config.test_on_windows:
            try:
                deps_module = load_wads_module("install_system_deps")
                ops = config.data.get("tool", {}).get("wads", {}).get("ops") or {}
                unix_only = deps_module.unix_only_check_warnings(ops)
            except Exception:  # a diagnostic must never fail the setup job
                pass
        for warning in unix_only:
            print(f"::warning title=Unix-only Windows check::{warning}")

        # Print summary
        print("[OK] CI configuration loaded successfully")
        print(f"   Project: {config.project_name}")
        print(f"   Python versions: {config.python_versions}")
        print(f"   Coverage: {config.coverage_enabled}")
        print(f"   Test on Windows: {config.test_on_windows}")
        release_verdict = "released" if publish_enabled else "not released"
        print(f"   Release to PyPI: {release_verdict} ({publish_why})")
        docs_verdict = "published" if docs_enabled else "not published"
        print(f"   Docs site: {docs_verdict} ({docs_why})")

        # Add to GitHub Actions step summary if available
        summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary_file:
            with open(summary_file, "a") as f:
                f.write("## CI Configuration\n\n")
                f.write(f"- **Project:** {config.project_name}\n")
                f.write(f"- **Python Versions:** {config.python_versions}\n")
                f.write(f"- **Coverage Enabled:** {config.coverage_enabled}\n")
                f.write(f"- **Test on Windows:** {config.test_on_windows}\n")
                f.write(f"- **Release to PyPI:** {release_verdict}: {publish_why}\n")
                f.write(f"- **Docs site:** {docs_verdict}: {docs_why}\n")
                f.write("\n")

        return 0

    except FileNotFoundError:
        print("[ERROR] pyproject.toml not found", file=sys.stderr)
        return 1
    except Exception as e:
        if type(e).__name__ == "CIConfigError":  # the module is loaded by path
            # A malformed pyproject.toml section (CIConfig names it): no traceback.
            print(f"::error title=CI config::pyproject.toml: {e}")
            print(f"[ERROR] pyproject.toml: {e}", file=sys.stderr)
            return 1
        print(f"[ERROR] Error reading CI config: {e}", file=sys.stderr)
        import traceback

        traceback.print_exc()
        return 1


def _warning_as_annotation(message, category, filename, lineno, file=None, line=None):
    """Print a warning as a GitHub Actions ``::warning::``, so it shows in the run summary.

    A config value the reader ignores (an invalid ``job_timeout_minutes``, say) would
    otherwise go to plain stderr in the setup job, where nobody looks (issue #181).
    """
    print(f"::warning::{message}", file=sys.stderr)


def main():
    """Main entry point."""
    warnings.showwarning = _warning_as_annotation
    pyproject_path = sys.argv[1] if len(sys.argv) > 1 else "."
    sys.exit(read_and_export_ci_config(pyproject_path))


if __name__ == "__main__":
    main()
