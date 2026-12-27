"""
Utilities for reading and applying CI configuration from pyproject.toml.

This module provides the infrastructure for using pyproject.toml as the single
source of truth for CI configuration, eliminating hardcoded project-specific
settings in CI workflow files.
"""

from dataclasses import dataclass
from collections.abc import Mapping
from fnmatch import fnmatch
from typing import Any, Optional
from pathlib import Path
import json
import math
import sys
import shlex
import warnings
import re

if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomli as tomllib
    except ImportError:
        raise ImportError("tomli package required for Python < 3.11")

# Env keys the inline template's windows-validation job sets literally
# (data/github_ci_uv.yml). The #TEST_ENV_VARS# substitution must not re-emit
# them: a duplicate key in one YAML mapping fails the workflow at parse time.
WINDOWS_JOB_LITERAL_ENV = ("PYTHONUTF8", "PYTHONIOENCODING")

# [tool.wads.ci.trigger]: WHEN CI runs at all. "auto" runs on every push/PR
# (the historical behaviour); "on-demand" runs nothing unless asked — a commit
# subject carrying the run-ci marker, or a manual workflow_dispatch.
TRIGGER_MODES = ("auto", "on-demand")
DFLT_TRIGGER_MODE = "auto"
#: Minutes a validation job (Linux matrix, Windows) may run before GitHub kills it.
#: GitHub's own default is 360, which lets one stalled step (an apt mirror crawling,
#: a hung test) hold a runner for six hours (issue #160). High enough that no
#: healthy run should hit it; lower it per repo with
#: ``[tool.wads.ci.testing].job_timeout_minutes``.
DFLT_JOB_TIMEOUT_MINUTES = 60
#: Seconds one test may take where ``[tool.wads.ci.testing].package_doctests`` is on and
#: neither ``test_timeout_seconds`` nor pytest's own ``timeout`` setting says otherwise.
DFLT_TEST_TIMEOUT_SECONDS = 300
#: pytest reads its settings from the first of these that exists, before pyproject.toml.
PYTEST_FILES_BEFORE_PYPROJECT = (
    "pytest.toml",
    ".pytest.toml",
    "pytest.ini",
    ".pytest.ini",
)
#: ... and from these, by section, when pyproject.toml has no pytest settings.
PYTEST_FILES_AFTER_PYPROJECT = {"tox.ini": "pytest", "setup.cfg": "tool:pytest"}
#: What a ``[[tool.wads.ci.testing.pinned]]`` name may contain: it names a CI check and
#: a ``wads ci-local`` venv directory.
PINNED_RUN_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
#: What a pinned run's ``python_version`` may contain (``3.11``, ``3.13t``, ``pypy3.10``):
#: it reaches ``setup-python-uv``, ``uv venv --python`` and a check name.
PINNED_PYTHON_VERSION_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+-]*")
DFLT_RUN_CI_MARKER = "[run ci]"
#: The deploy rung of the on-demand ladder (i2mint/wads#131): validation, then the
#: publish / Pages jobs. ``run_ci_publishes`` keeps today's behaviour by default
#: (the run-ci marker also releases); ``false`` makes it validate only.
DFLT_DEPLOY_MARKER = "[run deploy]"
DFLT_RUN_CI_PUBLISHES = True
#: The levels a manual run (or ``wads ci-local --level``) can ask for.
TRIGGER_LEVELS = ("validate", "deploy")
#: Narrow skip markers (i2mint/wads#62): each suppresses one side-effecting job
#: and nothing else. The reusable workflow falls back to these same literals when
#: read-ci-config's wads is too old to emit them.
DFLT_SKIP_PUBLISH_MARKER = "[skip publish]"
DFLT_SKIP_PAGES_MARKER = "[skip github-pages]"


def _marker(table_config: dict, key: str, default: str, *, table: str) -> str:
    """A commit-subject marker from *table_config*, refused unless a non-empty string.

    A non-string (``skip_marker = false``) would otherwise reach the workflow as the
    substring ``"false"`` and fire on any subject containing that word.
    """
    marker = table_config.get(key, default)
    if not isinstance(marker, str) or not marker.strip():
        raise ValueError(
            f"{table}.{key} must be a non-empty, non-blank string; got {marker!r}"
        )
    return marker


def _not_public(visibility: str) -> str:
    """The first half of the sentence that says why a default does not publish."""
    if visibility == "private":
        return "the repository is private"
    return "the visibility of the repository could not be read, so it counts as private"


def render_minimal_env_placeholders(template_text: str, project_name: str) -> str:
    """Render the inline template's env placeholders without a [tool.wads.ci]
    config: workflow-level env gets PROJECT_NAME only, and the test-job
    placeholders render empty (there are no declared secret-backed vars).

    Used by the no-pyproject fallbacks in migration and populate so a shipped
    workflow never carries literal placeholder lines.
    """
    return (
        template_text.replace("#ENV_BLOCK#", f"  PROJECT_NAME: {project_name}")
        .replace("#TEST_ENV_BLOCK#\n", "")
        .replace("#TEST_ENV_VARS#\n", "")
    )


def _yaml_scalar(value) -> str:
    """Render a TOML value as a YAML flow scalar with the same meaning.

    JSON is a subset of YAML's flow style, so a string becomes a double-quoted
    scalar and a bool or finite number keeps its type. Anything else (a TOML
    date, ``inf``, ``nan``) is rendered as its string. Characters YAML forbids
    raw or folds to a space (DEL, C1 controls, line separators) are escaped.

    >>> _yaml_scalar("yes"), _yaml_scalar(True), _yaml_scalar(3)
    ('"yes"', 'true', '3')
    >>> _yaml_scalar("a\\x7fb")
    '"a\\\\u007fb"'
    """
    if isinstance(value, float) and not math.isfinite(value):
        value = str(value)
    elif not isinstance(value, (str, bool, int, float)):
        value = str(value)
    return "".join(
        ch
        if ch.isprintable()
        else (f"\\u{ord(ch):04x}" if ord(ch) <= 0xFFFF else f"\\U{ord(ch):08x}")
        for ch in json.dumps(value, ensure_ascii=False)
    )


def _single_line_marker(trigger: dict, key: str, default: str) -> str:
    marker = trigger.get(key, default)
    if not isinstance(marker, str) or not marker.strip() or "\n" in marker:
        raise ValueError(
            f"[tool.wads.ci.trigger].{key} must be a non-empty, "
            f"single-line string, got {marker!r}"
        )
    return marker


def _str_list(value, *, field: str) -> tuple:
    """``value`` as a tuple of non-blank strings (a lone string is a list of one)."""
    items = [value] if isinstance(value, str) else value
    if not isinstance(items, list) or not all(isinstance(i, str) for i in items):
        raise ValueError(
            f"{field} must be a string or a list of strings, got {value!r}"
        )
    return tuple(i.strip() for i in items if i.strip())


def _requirement(text: str) -> str:
    """``text`` if it is one PEP 508 requirement, else ``ValueError``.

    The value reaches ``uv pip install`` as an argument, so an option (``--index-url``,
    ``-e``) or a path is refused here rather than read by uv.

    >>> _requirement("attrs>=22,<23")
    'attrs>=22,<23'
    >>> _requirement("--index-url=https://example.com")
    Traceback (most recent call last):
      ...
    ValueError: requirements: '--index-url=https://example.com' is not a PEP 508 requirement
    """
    from packaging.requirements import InvalidRequirement, Requirement

    try:
        requirement = Requirement(text)
    except InvalidRequirement:
        raise ValueError(
            f"requirements: {text!r} is not a PEP 508 requirement"
        ) from None
    if requirement.marker is not None:
        # uv would skip it where the marker is false, leaving the leg silently unpinned;
        # a pinned run picks its Python with python_version instead.
        raise ValueError(
            f"requirements: {text!r} has an environment marker; use the entry's "
            "python_version instead"
        )
    return text


@dataclass(frozen=True)
class PinnedTestRun:
    """One ``[[tool.wads.ci.testing.pinned]]`` entry: one more test leg of the validation
    job, with ``requirements`` resolved together with the project, on ``python_version``.
    """

    name: str
    requirements: tuple
    pytest_args: tuple
    python_version: str

    @classmethod
    def from_entry(
        cls, entry, *, default_name: str, pytest_args, python_version: str
    ) -> "PinnedTestRun":
        """Validate one declared entry, filling the defaults it leaves out.

        ``pytest_args`` and ``python_version`` are the repo's, used when the entry has
        none (an empty ``pytest_args`` list counts as none, as it does in CI).

        >>> PinnedTestRun.from_entry(
        ...     {"requirements": []}, default_name="p", pytest_args=[], python_version="3.12"
        ... )
        Traceback (most recent call last):
          ...
        ValueError: requirements is empty
        """
        if not isinstance(entry, dict):
            raise ValueError(f"want a table, got {entry!r}")
        name = entry.get("name", default_name)
        if not isinstance(name, str) or not PINNED_RUN_NAME_RE.fullmatch(name):
            raise ValueError(
                f"name must match {PINNED_RUN_NAME_RE.pattern} (it names a CI check "
                f"and a directory), got {name!r}"
            )
        requirements = _str_list(entry.get("requirements"), field="requirements")
        if not requirements:
            raise ValueError("requirements is empty")
        requirements = tuple(_requirement(r) for r in requirements)
        args = entry.get("pytest_args")
        args = () if args is None else _str_list(args, field="pytest_args")
        version = entry.get("python_version", python_version)
        if not isinstance(version, str) or not PINNED_PYTHON_VERSION_RE.fullmatch(
            version
        ):
            raise ValueError(
                f'python_version must be a string such as "3.11" (quote it in TOML), '
                f"got {version!r}"
            )
        return cls(
            name=name,
            requirements=requirements,
            pytest_args=args or tuple(pytest_args),
            python_version=version,
        )


#: ``[tool.wads.ci.commands]`` keys the reusable workflow never runs (issue #228):
#: ``pre_test`` / ``post_test`` run (#203); these do not.
IGNORED_COMMAND_KEYS = ("test", "lint", "format")


#: ``[tool.wads.ci]`` sections that must be tables (the properties read them with
#: ``.get``), checked once at construction so a typo names its key (#301).
CI_TABLE_SECTIONS = (
    "install",
    "commands",
    "env",
    "quality",
    "testing",
    "build",
    "publish",
    "trigger",
    "docs",
    "metrics",
    "version",
)


#: Nested tables of those sections that the properties also read with ``.get``.
CI_NESTED_TABLES = (
    ("quality", "ruff"),
    ("quality", "black"),
    ("quality", "mypy"),
    ("env", "defaults"),
    ("env", "secret_aliases"),
)


def _is_empty_list(data: Mapping, *keys: str) -> bool:
    """Whether ``keys`` ends at ``[]``, which says "none" where a table was meant.

    >>> _is_empty_list({"env": {"defaults": []}}, "env", "defaults")
    True
    >>> _is_empty_list({"env": {}}, "env", "defaults")
    False
    """
    for key in keys:
        data = data.get(key, {}) if isinstance(data, Mapping) else {}
    return data == []


class CIConfigError(ValueError):
    """A ``pyproject.toml`` section is malformed; the message names it.

    Callers that report a bad config (``read_ci_config``, ``wads ci-local``) catch this
    and nothing broader, so another ``ValueError`` keeps its traceback.
    """


def _table_at(data, *keys: str, path: str = "") -> Mapping:
    """``data`` followed down ``keys``; ``{}`` where a level is absent.

    A level that is present but not a table raises a ``ValueError`` naming it,
    instead of an ``AttributeError`` deep inside a property.

    >>> _table_at({"tool": {"wads": {"ci": {"a": 1}}}}, "tool", "wads", "ci")
    {'a': 1}
    >>> _table_at({}, "tool", "wads")
    {}
    >>> _table_at({"tool": {"wads": "x"}}, "tool", "wads")
    Traceback (most recent call last):
    ...
    wads.ci_config.CIConfigError: [tool.wads] must be a table, got str 'x'
    """
    node = data
    for key in keys:
        node = node.get(key, {})
        path = f"{path}.{key}" if path else key
        if not isinstance(node, Mapping):
            raise CIConfigError(
                f"[{path}] must be a table, got {type(node).__name__} {node!r}"
            )
    return node


def ignored_commands_message(key: str, commands) -> str:
    """The one sentence both ``read_ci_config`` and ``wads ci-local`` say about an
    ignored ``[tool.wads.ci.commands]`` key (single line: it goes in a workflow command).

    >>> ignored_commands_message("lint", ["ruff check ."])
    '[tool.wads.ci.commands].lint (ruff check .) is not run by CI: only pre_test and post_test are. CI runs pytest, ruff and the formatter from [tool.wads.ci.testing] and [tool.wads.ci.quality].'
    """
    shown = "; ".join(" ".join(str(c).split()) for c in commands)
    return (
        f"[tool.wads.ci.commands].{key} ({shown}) is not run by CI: only pre_test "
        f"and post_test are. CI runs pytest, ruff and the formatter from "
        f"[tool.wads.ci.testing] and [tool.wads.ci.quality]."
    )


def ignored_system_dependencies_message(deps) -> str:
    """The sentence both ``read_ci_config`` and ``wads ci-local`` say about a legacy
    ``[tool.wads.ci.testing].system_dependencies`` value, as listed by
    ``CIConfig.ignored_system_dependencies`` (single line: it goes in a workflow command).

    >>> ignored_system_dependencies_message(["ffmpeg", "libsndfile1"])
    '[tool.wads.ci.testing].system_dependencies (ffmpeg, libsndfile1) is not installed by CI: declare the packages under [tool.wads.ops.*] instead.'
    """
    shown = ", ".join(" ".join(str(d).split()) for d in deps)
    return (
        f"[tool.wads.ci.testing].system_dependencies ({shown}) is not installed by "
        f"CI: declare the packages under [tool.wads.ops.*] instead."
    )


def _package_dir_name(root, dist_name: str) -> str:
    """Name of the package directory for a distribution name, else the name itself.

    >>> _package_dir_name(None, "heed-feedback")
    'heed-feedback'
    """
    if root is None or not dist_name:
        return dist_name
    root = Path(root)
    for base in (root, root / "src"):
        for cand in dict.fromkeys(
            (dist_name, dist_name.replace("-", "_"), dist_name.replace(".", "_"))
        ):
            if (base / cand / "__init__.py").exists():
                return cand if base == root else f"src/{cand}"
    return dist_name


class CIConfig:
    """Represents CI configuration extracted from pyproject.toml."""

    def __init__(
        self,
        pyproject_data: dict,
        project_name: str = None,
        *,
        root: str | Path | None = None,
    ):
        """
        Initialize CI configuration from pyproject.toml data.

        Args:
            pyproject_data: Parsed TOML data from pyproject.toml
            project_name: Project name (defaults to project.name from pyproject)
            root: Repo root. When given and ``project_name`` is not set explicitly
                (argument or ``[tool.wads.ci] project_name``), the default is the
                import package directory under it that ``[project].name`` maps to
                (``heed-feedback`` -> ``heed_feedback``), since CI lints, type-checks
                and measures coverage on that directory.
        """
        self.data = pyproject_data
        self._root = None if root is None else Path(root)
        self.ci_config = _table_at(pyproject_data, "tool", "wads", "ci")
        for section in CI_TABLE_SECTIONS:
            _table_at(self.ci_config, section, path="tool.wads.ci")
        for nested in CI_NESTED_TABLES:
            if nested[0] == "env" and _is_empty_list(self.ci_config, *nested):
                continue  # read as "none" until #303, and it does no harm
            _table_at(self.ci_config, *nested, path="tool.wads.ci")
        for keys in (
            ("project",),
            ("build-system",),
            ("tool", "wads", "licence"),
        ):
            _table_at(pyproject_data, *keys)
        if not _is_empty_list(pyproject_data, "tool", "wads", "ops"):
            _table_at(pyproject_data, "tool", "wads", "ops")
        dist_name = pyproject_data.get("project", {}).get("name", "")
        self._project_name = (
            project_name
            or self.ci_config.get("project_name")
            or _package_dir_name(root, dist_name)
        )

    @classmethod
    def from_file(cls, pyproject_path: str | Path) -> "CIConfig":
        """
        Load CI configuration from a pyproject.toml file.

        Args:
            pyproject_path: Path to pyproject.toml file or directory containing it

        Returns:
            CIConfig instance
        """
        pyproject_path = Path(pyproject_path)
        if pyproject_path.is_dir():
            pyproject_path = pyproject_path / "pyproject.toml"

        with open(pyproject_path, "rb") as f:
            data = tomllib.load(f)

        return cls(data, root=pyproject_path.parent)

    @property
    def project_name(self) -> str:
        """Get the project name for CI."""
        return self._project_name

    # 🔧 INSTALLER CONFIGURATION
    @property
    def installer(self) -> str:
        """Get the package installer to use in CI ('uv' or 'pip')."""
        return self.ci_config.get("installer", "uv")

    @property
    def install_extras(self) -> str:
        """Extras to install in CI, as a comma-separated string for pip's
        ``.[extras]`` syntax.

        Read from ``[tool.wads.ci.install].extras`` (accepts a list or a
        comma-separated string). Returns ``""`` when unset, in which case CI
        installs only the package's core dependencies. Example: a project whose
        tests need its heavier extra can set ``extras = "create"`` so the CI job
        installs ``.[create]``.
        """
        extras = self.ci_config.get("install", {}).get("extras", "")
        if isinstance(extras, str):
            items = [e.strip() for e in extras.split(",") if e.strip()]
        else:
            items = [str(e).strip() for e in extras if str(e).strip()]
        return ",".join(items)

    #: Extra names that conventionally hold test-time tooling (i2mint/wads#59).
    TEST_EXTRA_NAMES = ("dev", "test", "tests", "testing", "ci")
    #: Packages CI provides without any extra: run-tests-uv installs pytest and
    #: pytest-cov (which pulls coverage); ruff comes from the ruff actions.
    CI_PROVIDED_PACKAGES = ("pytest", "pytest-cov", "coverage", "ruff")

    @property
    def uninstalled_test_extras(self) -> dict[str, list[str]]:
        """Test-looking extras CI will not install, mapped to what they would add.

        Non-empty only when ``[tool.wads.ci.install].extras`` is absent: CI then
        installs core dependencies only, so an extra named like
        :attr:`TEST_EXTRA_NAMES` whose packages go beyond
        :attr:`CI_PROVIDED_PACKAGES` is silently missing from the test job
        (i2mint/wads#59). Any explicit ``extras`` value, including ``""``, is
        a decision and silences this.

        >>> config = CIConfig({'project': {'name': 'p', 'optional-dependencies': {
        ...     'dev': ['pytest', 'httpx>=0.27'], 'docs': ['sphinx']}}})
        >>> config.uninstalled_test_extras
        {'dev': ['httpx']}
        """
        if "extras" in self.ci_config.get("install", {}):
            return {}
        from packaging.requirements import Requirement
        from packaging.utils import canonicalize_name

        own_name = canonicalize_name(self.project_name or "")
        provided = {canonicalize_name(n) for n in self.CI_PROVIDED_PACKAGES}
        optional = (self.data.get("project") or {}).get("optional-dependencies")
        if not isinstance(optional, dict):
            return {}
        missing = {}
        for extra, requirements in optional.items():
            if not isinstance(extra, str) or extra.lower() not in self.TEST_EXTRA_NAMES:
                continue
            if not isinstance(requirements, list):
                continue
            names = []
            for requirement in requirements:
                if not isinstance(requirement, str):
                    continue
                try:
                    parsed = Requirement(requirement)
                    if parsed.marker is not None and not parsed.marker.evaluate(
                        {"extra": extra}
                    ):
                        continue  # does not apply to this interpreter/platform
                except Exception:  # invalid requirement or marker: not ours to judge
                    continue
                if canonicalize_name(parsed.name) not in provided | {own_name}:
                    names.append(parsed.name)
            if names:
                missing[extra] = names
        return missing

    # ⚙️ EXECUTION FLOW AND COMMANDS
    def _command_list(self, key: str) -> list[str]:
        """``[tool.wads.ci.commands].<key>`` as a list of shell commands.

        A single string is one command (not one per character); anything else that is
        not a list of strings is an error naming the key.
        """
        value = self.ci_config.get("commands", {}).get(key, [])
        if isinstance(value, str):
            return [value] if value.strip() else []
        if not isinstance(value, (list, tuple)) or not all(
            isinstance(c, str) for c in value
        ):
            raise ValueError(
                f"[tool.wads.ci.commands].{key} must be a command string or a list "
                f"of command strings, got {value!r}"
            )
        return list(value)

    @property
    def commands_pre_test(self) -> list[str]:
        """Get pre-test setup commands."""
        return self._command_list("pre_test")

    @property
    def commands_test(self) -> list[str]:
        """Get test commands (defaults to ['pytest']). CI does not run them (#228)."""
        return self.ci_config.get("commands", {}).get("test", ["pytest"])

    @property
    def commands_post_test(self) -> list[str]:
        """Get post-test commands."""
        return self._command_list("post_test")

    @property
    def commands_lint(self) -> list[str]:
        """Get lint commands. CI does not run them (#228)."""
        return self.ci_config.get("commands", {}).get("lint", [])

    @property
    def ignored_commands(self) -> dict[str, list[str]]:
        """The ``[tool.wads.ci.commands]`` entries CI ignores, by key.

        ``test`` counts only when it is not plain ``["pytest"]``, which is what CI runs
        anyway. A malformed value is reported as its ``repr`` rather than raising: this
        is a diagnostic, and the keys are not read by anything that would fail on it.

        >>> cfg = lambda cmds: CIConfig({"tool": {"wads": {"ci": {"commands": cmds}}}})
        >>> cfg({"test": ["pytest"], "lint": []}).ignored_commands
        {}
        >>> cfg({"test": ["tox"], "lint": ["ruff check ."]}).ignored_commands
        {'test': ['tox'], 'lint': ['ruff check .']}
        >>> cfg({"lint": 3}).ignored_commands
        {'lint': ['3']}
        """
        ignored = {}
        for key in IGNORED_COMMAND_KEYS:
            try:
                value = self._command_list(key)
            except ValueError:
                value = [repr(self.ci_config.get("commands", {}).get(key))]
            if value and not (key == "test" and value == ["pytest"]):
                ignored[key] = value
        return ignored

    @property
    def ignored_system_dependencies(self) -> list[str]:
        """The legacy ``[tool.wads.ci.testing].system_dependencies`` entries as a flat
        list of strings (``platform: package`` for the dict form), ``[]`` when unset.

        CI never installs them (it reads ``[tool.wads.ops.*]``). This is a diagnostic,
        so it never raises: a malformed value is reported as its ``repr``.

        >>> cfg = lambda t: CIConfig({"tool": {"wads": {"ci": {"testing": t}}}})
        >>> cfg({"system_dependencies": ["ffmpeg"]}).ignored_system_dependencies
        ['ffmpeg']
        >>> cfg({"system_dependencies": {"ubuntu": ["ffmpeg"], "macos": "sox"}}).ignored_system_dependencies
        ['ubuntu: ffmpeg', 'macos: sox']
        >>> cfg({"system_dependencies": {"ubuntu": 3}}).ignored_system_dependencies
        ['ubuntu: 3']
        >>> cfg({"system_dependencies": "ffmpeg libsndfile1"}).ignored_system_dependencies
        ['ffmpeg libsndfile1']
        >>> cfg({}).ignored_system_dependencies
        []
        """

        def as_list(value):
            if not value:
                return []
            if isinstance(value, (list, tuple)):
                return [str(v) for v in value]
            return [str(value)]

        deps = self.testing_config.get("system_dependencies", [])
        if isinstance(deps, dict):
            return [
                f"{platform}: {pkg}"
                for platform, pkgs in deps.items()
                for pkg in as_list(pkgs)
            ]
        return as_list(deps)

    @property
    def commands_format(self) -> list[str]:
        """Get format commands. CI does not run them (#228)."""
        return self.ci_config.get("commands", {}).get("format", [])

    # 🌍 ENVIRONMENT VARIABLES
    @property
    def env_vars_required(self) -> list[str]:
        """Get required environment variable names (CI fails if not in secrets)."""
        return self.ci_config.get("env", {}).get("required_envvars", [])

    @property
    def env_vars_test(self) -> list[str]:
        """Get test environment variable names (CI warns if not in secrets)."""
        return self.ci_config.get("env", {}).get("test_envvars", [])

    @property
    def env_vars_extra(self) -> list[str]:
        """Get extra/optional environment variable names (no warning if missing)."""
        return self.ci_config.get("env", {}).get("extra_envvars", [])

    @property
    def env_vars_all(self) -> list[str]:
        """Get all environment variable names (required + test + extra)."""
        return self.env_vars_required + self.env_vars_test + self.env_vars_extra

    @property
    def env_vars_defaults(self) -> dict[str, str]:
        """Get default environment variables."""
        return self.ci_config.get("env", {}).get("defaults") or {}

    @property
    def env_vars_variables(self) -> list[str]:
        """Declared env vars backed by a repository *variable*, not a secret.

        ``[tool.wads.ci.env].variables`` (written by ``wads-secrets add NAME
        --variable``). The reusable workflow reads these from the caller's
        ``vars`` context, so they need no secrets transport (#107).
        """
        variables = self.ci_config.get("env", {}).get("variables", [])
        if not isinstance(variables, list):
            raise ValueError(
                "[tool.wads.ci.env].variables must be a list of env-var names, "
                f"got {variables!r}"
            )
        return variables

    def stub_secret_names(self, *, always=("PYPI_PASSWORD",)) -> list[str]:
        """GitHub *secret* names the caller stub should pass to the reusable workflow.

        This is the per-repo transport list (kept small): ``PYPI_PASSWORD`` (for
        the publish job) plus the backing secret of every env var the repo
        declares in ``[tool.wads.ci.env]`` (required/test/extra), resolved
        through ``secret_aliases``, except those listed in ``variables``, which
        are repository variables and need no transport. ``CARGO_REGISTRY_TOKEN``
        too when the package, or one of its ``[[tool.wads.ci.packages]]``, sets
        ``publish_crates``: without it those jobs have no token. Order-preserving,
        de-duplicated.
        """
        from wads.ci_secrets import _dedupe_preserving_order

        aliases = self.env_secret_aliases
        variables = set(self.env_vars_variables)
        names = list(always)
        if self.publishes_crates:
            names.append("CARGO_REGISTRY_TOKEN")
        for var in self.env_vars_all:
            if var not in variables:
                names.append(aliases.get(var, var))
        return list(_dedupe_preserving_order(names))

    @property
    def subpackage_dirs(self) -> list[str]:
        """The ``dir`` of each ``[[tool.wads.ci.packages]]`` entry.

        >>> CIConfig({"tool": {"wads": {"ci": {"packages": ["rust"]}}}}).subpackage_dirs
        Traceback (most recent call last):
        ...
        wads.ci_config.CIConfigError: [[tool.wads.ci.packages]] entries are tables with a dir, got 'rust'
        """
        packages = self.ci_config.get("packages") or []
        for entry in packages if isinstance(packages, list) else [packages]:
            if not (isinstance(entry, Mapping) and isinstance(entry.get("dir"), str)):
                raise CIConfigError(
                    f"[[tool.wads.ci.packages]] entries are tables with a dir, got {entry!r}"
                )
        if not isinstance(packages, list):
            raise CIConfigError(
                "[tool.wads.ci.packages] must be an array of tables "
                "([[tool.wads.ci.packages]])"
            )
        return [entry["dir"] for entry in packages]

    @property
    def publishes_crates(self) -> bool:
        """Whether the package, or one of its subpackages, uploads to crates.io.

        Read without checking the rest of the native settings: the CI jobs do that. A
        subpackage whose ``pyproject.toml`` cannot be read counts for nothing.

        >>> native = {"build": {"native": {"publish_crates": ["pkg-core"]}}}
        >>> CIConfig({"tool": {"wads": {"ci": native}}}).publishes_crates
        True
        >>> CIConfig({}).publishes_crates
        False
        """

        def publishes(data) -> bool:
            for key in ("tool", "wads", "ci", "build", "native", "publish_crates"):
                data = data.get(key) if isinstance(data, Mapping) else None
            return bool(data)

        if publishes(self.data):
            return True
        packages = self.ci_config.get("packages")
        if self._root is None or not isinstance(packages, list):
            return False
        for entry in packages:
            dir_ = entry.get("dir") if isinstance(entry, Mapping) else None
            if not isinstance(dir_, str):
                continue
            try:
                text = (self._root / dir_ / "pyproject.toml").read_text(
                    encoding="utf-8"
                )
                if publishes(tomllib.loads(text)):
                    return True
            except (OSError, ValueError):
                continue
        return False

    def generate_stub_secrets_block(self) -> str:
        """Render the caller-stub ``secrets:`` pass-through for this repo."""
        from wads.ci_secrets import render_stub_secrets_passthrough

        return render_stub_secrets_passthrough(self.stub_secret_names())

    @property
    def env_secret_aliases(self) -> dict[str, str]:
        """Map of env-var name -> backing GitHub *secret* name.

        Lets a repo expose a secret under a different env-var name in CI, e.g.
        read ``secrets.HF_WRITE_TOKEN`` but expose it to tests as ``HF_TOKEN``::

            [tool.wads.ci.env.secret_aliases]
            HF_TOKEN = "HF_WRITE_TOKEN"

        Env-var names not listed here are backed by an identically-named secret.
        """
        return self.ci_config.get("env", {}).get("secret_aliases") or {}

    # ✅ CODE QUALITY AND FORMATTING
    @property
    def quality_config(self) -> dict:
        """Get code quality tool configuration."""
        return self.ci_config.get("quality", {})

    def is_ruff_enabled(self) -> bool:
        """Check if Ruff linter is enabled."""
        return self.quality_config.get("ruff", {}).get("enabled", True)

    def is_black_enabled(self) -> bool:
        """Check if Black formatter is enabled."""
        return self.quality_config.get("black", {}).get("enabled", False)

    def is_mypy_enabled(self) -> bool:
        """Check if Mypy type checker is enabled."""
        return self.quality_config.get("mypy", {}).get("enabled", False)

    # 🧪 TEST CONFIGURATION
    @property
    def testing_config(self) -> dict:
        """Get testing configuration."""
        return self.ci_config.get("testing", {})

    @property
    def tests_enabled(self) -> bool:
        """Check if the CI test step should run.

        Defaults to True. Set ``[tool.wads.ci.testing].enabled = false`` to skip
        the pytest/doctest step entirely — useful for apps or repos that have
        no real test suite and whose modules are not import-clean.
        """
        return self.testing_config.get("enabled", True)

    @property
    def python_versions(self) -> list[str]:
        """Get Python versions to test against."""
        return self.testing_config.get("python_versions", ["3.10", "3.12"])

    @property
    def pytest_args(self) -> list[str]:
        """The pytest arguments: the repo's ``pytest_args``, after what its
        ``package_doctests`` and ``test_timeout_seconds`` add (nothing by default).

        Each one is a piece of shell text: CI joins them with spaces and evaluates them.
        ``-p timeout`` is what tells ``run-tests-uv`` to install ``pytest-timeout``.

        >>> cfg = lambda t: CIConfig({"tool": {"wads": {"ci": {"testing": t}}}})
        >>> cfg({}).pytest_args
        ['-v', '--tb=short']
        >>> cfg({"test_timeout_seconds": 60, "pytest_args": ["-x"]}).pytest_args
        ['-p timeout', '--timeout=60', '-x']
        """
        own = self.testing_config.get("pytest_args", ["-v", "--tb=short"])
        limit, doctests = self.test_timeout_seconds, self.package_doctests
        if not self.tests_enabled or not (limit or doctests):
            return own
        given = _pytest_tokens(self.data, own)
        added = self._package_testpaths(given) if doctests else []
        added.append("-p timeout")
        has_limit = _pytest_ini(self.data).get("timeout") is not None or any(
            token.split("=")[0] == "--timeout" for token in given
        )
        if limit or not has_limit:
            added.append(f"--timeout={limit or DFLT_TEST_TIMEOUT_SECONDS}")
        return [*added, *own]

    @property
    def package_doctests(self) -> bool:
        """Whether CI also collects the package's own directory (i2mint/wads#56).

        Off by default: CI then collects what ``testpaths`` names, and nothing else.
        """
        value = self.testing_config.get("package_doctests", False)
        if not isinstance(value, bool):
            raise CIConfigError(
                "[tool.wads.ci.testing].package_doctests must be true or false, "
                f"got {value!r}"
            )
        return value

    @property
    def test_timeout_seconds(self) -> Optional[int]:
        """Seconds one test may take before it fails (``pytest-timeout``); ``None``: unset.

        Unset, there is no limit, except with ``package_doctests``: then the repo's own
        (``timeout`` or ``--timeout`` in its pytest settings), else
        :data:`DFLT_TEST_TIMEOUT_SECONDS`.
        """
        value = self.testing_config.get("test_timeout_seconds")
        if value is not None and (type(value) is not int or value <= 0):
            raise CIConfigError(
                "[tool.wads.ci.testing].test_timeout_seconds must be a positive "
                f"integer, got {value!r}"
            )
        return value

    def _package_testpaths(self, given: list[str]) -> list[str]:
        """The ``testpaths`` override that adds the package to the repo's own entries.

        Raises where the override would not, or not surely, have the package collected
        next to all that is collected now; ``given`` is what else pytest is told.
        """

        def refuse(why: str):
            raise CIConfigError(
                f"[tool.wads.ci.testing].package_doctests: {why}. Remove it, and instead "
                "name the package where pytest gets its paths and set "
                "test_timeout_seconds"
            )

        root = self._root or Path(".")
        if elsewhere := _pytest_settings_elsewhere(self.data, root):
            refuse(f"pytest reads {elsewhere}, not [tool.pytest.ini_options]")
        package = _norm_path(self.project_name)
        if not package or not (root / package).is_dir():
            refuse(
                f"no package directory {self.project_name!r} (another name goes in "
                "[tool.wads.ci].project_name)"
            )
        for token in given:
            if re.match(
                r"-c|--config-file\b|--pyargs|@|(-o|--override-ini=)?testpaths=", token
            ):
                refuse(f"the pytest arguments have {token!r}")
        for path in _positional_args(given):
            if (root / path.split("::")[0]).exists() or re.search(
                r"[/*$`]|\.py$", path
            ):
                refuse(
                    f"the pytest arguments name a path, {path!r} (if it is an option's "
                    "value, write --option=value)"
                )
        text = " ".join(given)
        ignored = [*self.exclude_paths, *re.findall(r"--ignore[= ](\S+)", text)]
        globs = re.findall(r"--ignore-glob[= ](\S+)", text)
        if any(path and _is_under(package, path) for path in ignored) or any(
            fnmatch(path, glob) for glob in globs for path in (package, f"{package}/x")
        ):
            refuse(f"{package!r} is ignored (exclude_paths, or an --ignore option)")
        testpaths = _testpaths(self.data)
        for path in (*testpaths, package):
            if (
                not re.fullmatch(r"[\w.-][\w./-]*", path)  # it goes through a shell
                or ".." in path.split("/")
                or (path.endswith("/") and (root / path.rstrip("/")).is_file())
            ):
                refuse(
                    f"{path!r} is not a plain path inside the repository (letters, "
                    "digits and _ . / -)"
                )
        existing = [_norm_path(path) for path in testpaths if (root / path).exists()]
        # with no entry that exists, pytest collects the whole repository
        paths = list(dict.fromkeys([*(existing or [""]), package]))
        # overlapping paths: pytest 8 collects one of them in part
        outer = [p for p in paths if not any(p != q and _is_under(p, q) for q in paths)]
        for path in (path for path in paths if path not in outer):
            if (root / path).is_file():
                refuse(f"testpaths names a file inside another entry, {path!r}")
            if _is_skipped(path, outer, _pytest_ini(self.data).get("norecursedirs")):
                refuse(f"pytest does not go into {path!r} by itself (norecursedirs)")
        if outer == (existing or [""]):
            return []
        return [f"-o 'testpaths={' '.join(path or '.' for path in outer)}'"]

    @property
    def coverage_enabled(self) -> bool:
        """Check if coverage is enabled."""
        return self.testing_config.get("coverage_enabled", True)

    @property
    def coverage_threshold(self) -> int:
        """Get minimum coverage threshold (0 = no enforcement)."""
        return self.testing_config.get("coverage_threshold", 0)

    @property
    def exclude_paths(self) -> list[str]:
        """Get test paths to exclude."""
        return self.testing_config.get("exclude_paths", ["examples", "scrap"])

    @property
    def test_on_windows(self) -> bool:
        """Check if Windows testing is enabled."""
        return self.testing_config.get("test_on_windows", True)

    @property
    def windows_blocking(self) -> bool:
        """Whether a failing Windows leg should turn the CI run red.

        Defaults to False — the historical behaviour, where the Windows job is
        informational (``continue-on-error``) and a Windows-only defect merges
        behind a green tick. Opt in with ``windows_blocking = true`` under
        ``[tool.wads.ci.testing]``.

        Takes effect in the uv workflows (the reusable
        ``.github/workflows/uv-ci.yml`` and its ``wads/data/github_ci_uv.yml``
        mirror), via the ``windows-blocking`` output of the read-ci-config
        action. It makes the RUN red; it does not gate publication —
        ``publish`` does not depend on the Windows job.
        """
        return self.testing_config.get("windows_blocking", False)

    @property
    def job_timeout_minutes(self) -> int:
        """Minutes a validation job may run before GitHub stops it (``timeout-minutes``).

        ``[tool.wads.ci.testing].job_timeout_minutes``, a positive integer; anything
        else falls back to :data:`DFLT_JOB_TIMEOUT_MINUTES`, with a warning naming the
        ignored value. Applied to the Linux ``validation`` matrix and to
        ``windows-validation`` in the uv workflows.

        >>> CIConfig({}).job_timeout_minutes == DFLT_JOB_TIMEOUT_MINUTES
        True
        >>> CIConfig({"tool": {"wads": {"ci": {"testing": {"job_timeout_minutes": 15}}}}}).job_timeout_minutes
        15
        """
        value = self.testing_config.get("job_timeout_minutes", DFLT_JOB_TIMEOUT_MINUTES)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            warnings.warn(
                f"ignoring invalid [tool.wads.ci.testing].job_timeout_minutes="
                f"{value!r} (want a positive integer); using "
                f"{DFLT_JOB_TIMEOUT_MINUTES}",
                stacklevel=2,
            )
            return DFLT_JOB_TIMEOUT_MINUTES
        return value

    @property
    def pinned_test_runs(self) -> list["PinnedTestRun"]:
        """Extra test legs with some dependencies pinned (``[[tool.wads.ci.testing.pinned]]``).

        Each entry is one more leg of the Linux validation matrix: the normal install,
        then the project reinstalled together with ``requirements`` in one resolve (so a
        pin outside the package's declared range fails instead of being overridden),
        ``uv pip check``, then pytest with the entry's ``pytest_args`` (default: the
        repo's) on its ``python_version`` (default: the first ``python_versions``
        entry). Use it to test the oldest supported release of a dependency next to the
        latest one (issue #189)::

            [[tool.wads.ci.testing.pinned]]
            name = "oldest-sdk"
            requirements = ["elevenlabs==2.58.0"]
            pytest_args = ["voxy/tests/test_elevenlabs_model.py"]

        Fails closed: an invalid entry, a repeated ``name``, or a ``pinned`` that is not
        an array of tables raises ``ValueError``, which turns the CI setup job red.

        >>> CIConfig({}).pinned_test_runs
        []
        >>> pinned = [{"requirements": "attrs==22.1.0"}]
        >>> CIConfig({"tool": {"wads": {"ci": {"testing": {"pinned": pinned}}}}}).pinned_test_runs
        ... # doctest: +NORMALIZE_WHITESPACE
        [PinnedTestRun(name='pinned-1', requirements=('attrs==22.1.0',),
                       pytest_args=('-v', '--tb=short'), python_version='3.10')]
        """
        where = "[[tool.wads.ci.testing.pinned]]"
        entries = self.testing_config.get("pinned", [])
        if not isinstance(entries, list):
            raise ValueError(f"{where} must be an array of tables, got {entries!r}")
        versions = self.python_versions
        default_version = versions[0] if versions else ""
        runs = []
        for index, entry in enumerate(entries, 1):
            try:
                run = PinnedTestRun.from_entry(
                    entry,
                    default_name=f"pinned-{index}",
                    pytest_args=self.pytest_args,
                    python_version=default_version,
                )
            except ValueError as e:
                raise ValueError(f"{where} entry {index}: {e}") from None
            if any(run.name == seen.name for seen in runs):
                raise ValueError(
                    f"{where} entry {index}: the name {run.name!r} is already used"
                )
            runs.append(run)
        return runs

    @property
    def system_dependencies(self) -> dict | list:
        """Get system dependencies for CI environments (DEPRECATED).

        DEPRECATED: Use [tool.wads.ops.*] format with install-system-deps action instead.
        This property is maintained for backward compatibility with legacy format.

        Returns either:
        - A list of package names (Ubuntu only)
        - A dict with platform keys: ubuntu, macos, windows
        """
        return self.testing_config.get("system_dependencies", [])

    # 📦 BUILD AND PUBLISH SETTINGS
    @property
    def build_config(self) -> dict:
        """Get build configuration."""
        return self.ci_config.get("build", {})

    @property
    def build_sdist(self) -> bool:
        """Check if source distribution should be built."""
        return self.build_config.get("sdist", True)

    @property
    def build_wheel(self) -> bool:
        """Check if wheel should be built."""
        return self.build_config.get("wheel", True)

    @property
    def publish_config(self) -> dict:
        """Get publish configuration."""
        return self.ci_config.get("publish", {})

    @property
    def publish_enabled(self) -> bool:
        """Check if publishing is enabled.

        When True (the default), the publish job runs on main/master unless the
        commit *subject line* contains :attr:`publish_skip_ci_marker`. When
        False, the publish job is skipped unless the commit *subject line*
        contains :attr:`publish_marker`.

        Both markers are matched against the first line of the commit message
        only. A squash-merge folds the entire PR body into the squash commit
        message, so a full-message match fires on a PR that merely writes
        about a marker.

        Must be a boolean: a string such as ``"false"`` would be true here while
        the workflow, which compares its text, reads it as false.

        >>> CIConfig({"tool": {"wads": {"ci": {"publish": {"enabled": "false"}}}}}).publish_enabled
        Traceback (most recent call last):
          ...
        ValueError: [tool.wads.ci.publish].enabled must be true or false, got 'false'
        """
        enabled = self.publish_config.get("enabled", True)
        if not isinstance(enabled, bool):
            raise ValueError(
                f"[tool.wads.ci.publish].enabled must be true or false, got {enabled!r}"
            )
        return enabled

    def release(self, visibility: str) -> tuple:
        """``(released, why)``: whether CI releases a repository that is ``visibility``
        (``"public"``, ``"private"`` or ``"unknown"``; see :mod:`wads.repo_visibility`).

        A release on PyPI is public even when its repository is not, so outside a public
        repository a missing ``enabled`` means no. ``enabled = true`` is a yes everywhere.

        >>> CIConfig({}).release("public")
        (True, 'the repository is public')
        >>> CIConfig({}).release("private")[0], CIConfig({}).release("unknown")[0]
        (False, False)
        >>> asked = CIConfig({"tool": {"wads": {"ci": {"publish": {"enabled": True}}}}})
        >>> asked.release("private")
        (True, 'its pyproject.toml says enabled = true under [tool.wads.ci.publish]')
        """
        table = "[tool.wads.ci.publish]"
        written = "enabled" in self.publish_config
        if written and self.publish_enabled:
            return True, f"its pyproject.toml says enabled = true under {table}"
        if visibility == "public":
            if written:
                return False, f"its pyproject.toml says enabled = false under {table}"
            return True, "the repository is public"
        says = "says enabled = false" if written else "does not say `enabled = true`"
        return False, (
            f"{_not_public(visibility)} and its pyproject.toml {says} under {table}. To "
            f"release it on purpose, write `enabled = true` under {table} in its "
            "pyproject.toml"
        )

    def release_marker(self, visibility: str) -> Optional[str]:
        """:attr:`publish_marker` in a public repository; None, no marker, in any other:
        there only ``enabled = true`` releases, never the words of a commit subject.

        >>> CIConfig({}).release_marker("public"), CIConfig({}).release_marker("private")
        ('[publish]', None)
        """
        return self.publish_marker if visibility == "public" else None

    @property
    def publish_skip_ci_marker(self) -> str:
        """Commit-subject substring that suppresses publishing.

        Used when publishing is enabled: a commit whose *subject line* (the
        first line of its message) contains this marker skips the publish job.
        Defaults to ``"[skip ci]"`` (which GitHub also natively recognises to
        skip the whole workflow).
        """
        return _marker(
            self.publish_config,
            "skip_ci_marker",
            "[skip ci]",
            table="[tool.wads.ci.publish]",
        )

    @property
    def publish_marker(self) -> str:
        """Commit-subject substring that forces publishing.

        Used when publishing is disabled: a commit whose *subject line* (the
        first line of its message) contains this marker still runs the publish
        job, in a public repository (:meth:`release_marker`). Defaults to ``"[publish]"``.
        """
        return _marker(
            self.publish_config,
            "publish_marker",
            "[publish]",
            table="[tool.wads.ci.publish]",
        )

    @property
    def publish_skip_publish_marker(self) -> str:
        """Commit-subject substring that suppresses publishing only.

        Narrower than :attr:`publish_skip_ci_marker`: a commit whose *subject
        line* contains it still runs validation (and GitHub Pages) but does not
        release to PyPI, so a docs- or comment-only change on the default branch
        is tested without burning a version number. Defaults to
        ``"[skip publish]"``. Set via ``[tool.wads.ci.publish].skip_publish_marker``.
        """
        return _marker(
            self.publish_config,
            "skip_publish_marker",
            DFLT_SKIP_PUBLISH_MARKER,
            table="[tool.wads.ci.publish]",
        )

    # 🚦 TRIGGER (whether CI runs at all)
    @property
    def trigger_config(self) -> dict:
        """Get the ``[tool.wads.ci.trigger]`` table."""
        return self.ci_config.get("trigger", {})

    @property
    def trigger_mode(self) -> str:
        """When CI runs: ``"auto"`` (the default) or ``"on-demand"``.

        ``"auto"`` runs on every push and pull request, as wads always has.
        ``"on-demand"`` means **nothing runs unless asked**: every job (tests,
        publish, Pages) runs only when the commit *subject line* contains
        :attr:`run_ci_marker`, or on a manual ``workflow_dispatch``.

        Raises ``ValueError`` on any other value, so a typo fails the CI setup
        job loudly rather than silently choosing a mode.

        >>> CIConfig({}).trigger_mode
        'auto'
        >>> CIConfig({"tool": {"wads": {"ci": {"trigger": {"mode": "on-demand"}}}}}).trigger_mode
        'on-demand'
        """
        mode = self.trigger_config.get("mode", DFLT_TRIGGER_MODE)
        if mode not in TRIGGER_MODES:
            raise ValueError(
                f"[tool.wads.ci.trigger].mode must be one of {TRIGGER_MODES}, "
                f"got {mode!r}"
            )
        return mode

    @property
    def trigger_include_paths(self) -> list:
        """Paths the Python CI watches although an npm component holds them (#209).

        ``[tool.wads.ci.trigger].include_paths``: re-added after the stub's
        exclusions, e.g. a TypeScript file the Python side generates and its tests
        check. Default ``[]``.
        """
        paths = self.trigger_config.get("include_paths", [])
        if not isinstance(paths, (list, tuple)) or not all(
            isinstance(p, str) for p in paths
        ):
            raise ValueError(
                "[tool.wads.ci.trigger].include_paths must be a list of path "
                f"patterns, got {paths!r}"
            )
        return list(paths)

    @property
    def run_ci_marker(self) -> str:
        """Commit-subject substring that runs CI in ``"on-demand"`` mode.

        Defaults to ``"[run ci]"``. Matched against the first line of the
        commit message only (a squash-merge folds the PR body into the rest).
        Must be a non-empty single line: an empty marker would match every
        subject and silently turn on-demand back into auto.
        """
        return _single_line_marker(
            self.trigger_config, "run_ci_marker", DFLT_RUN_CI_MARKER
        )

    @property
    def deploy_marker(self) -> str:
        """Commit-subject substring that validates **and** deploys in ``"on-demand"`` mode.

        Defaults to ``"[run deploy]"``. Same rules as :attr:`run_ci_marker` (subject
        line only, non-empty, single line) and it must differ from it.

        >>> CIConfig({}).deploy_marker
        '[run deploy]'
        """
        marker = _single_line_marker(
            self.trigger_config, "deploy_marker", DFLT_DEPLOY_MARKER
        )
        run_ci, deploy = self.run_ci_marker.lower(), marker.lower()
        if run_ci in deploy or deploy in run_ci:
            raise ValueError(
                "[tool.wads.ci.trigger].run_ci_marker and deploy_marker must differ, "
                "and neither may contain the other (matching is case-insensitive "
                "substring, so the overlap would deploy on the wrong marker): "
                f"got {self.run_ci_marker!r} and {marker!r} (set deploy_marker "
                "explicitly if the clash is with the default)"
            )
        return marker

    @property
    def run_ci_publishes(self) -> bool:
        """Whether the run-ci marker also releases (the default, as wads always did).

        ``false`` opts in to the ladder: ``run_ci_marker`` validates only and
        ``deploy_marker`` (or a manual run with ``level=deploy``) ships.

        >>> CIConfig({}).run_ci_publishes
        True
        >>> CIConfig({"tool": {"wads": {"ci": {"trigger": {"run_ci_publishes": False}}}}}).run_ci_publishes
        False
        """
        value = self.trigger_config.get("run_ci_publishes", DFLT_RUN_CI_PUBLISHES)
        if not isinstance(value, bool):
            raise ValueError(
                f"[tool.wads.ci.trigger].run_ci_publishes must be a boolean, got {value!r}"
            )
        return value

    # 📄 DOCUMENTATION SETTINGS
    @property
    def docs_config(self) -> dict:
        """Get documentation configuration."""
        return self.ci_config.get("docs", {})

    @property
    def docs_enabled(self) -> bool:
        """Check if documentation generation is enabled."""
        return self.docs_config.get("enabled", True)

    @property
    def docs_public_site(self) -> Optional[bool]:
        """``[tool.wads.ci.docs].public_site``: may CI publish the docs on a public site?

        Not set (None): in a public repository only. ``true``: in a private one too.
        ``false``: nowhere. ``enabled = false`` wins over it.

        >>> CIConfig({"tool": {"wads": {"ci": {"docs": {"public_site": "yes"}}}}}).docs_public_site
        Traceback (most recent call last):
          ...
        ValueError: [tool.wads.ci.docs].public_site must be true or false, got 'yes'
        """
        value = self.docs_config.get("public_site")
        if value is not None and not isinstance(value, bool):
            raise ValueError(
                f"[tool.wads.ci.docs].public_site must be true or false, got {value!r}"
            )
        return value

    def docs_site(self, visibility: str) -> tuple:
        """``(enabled, why)``: whether CI publishes the docs site of a repository that is
        ``visibility`` (``"public"``, ``"private"`` or ``"unknown"``; see
        :mod:`wads.repo_visibility`).

        A GitHub Pages site is public even when its repository is not, and every
        pyproject.toml that wads writes says ``enabled = true``. So outside a public
        repository only ``public_site = true`` publishes one.

        >>> CIConfig({}).docs_site("public")
        (True, 'the repository is public')
        >>> CIConfig({}).docs_site("private")[0], CIConfig({}).docs_site("unknown")[0]
        (False, False)
        >>> asked = CIConfig({"tool": {"wads": {"ci": {"docs": {"public_site": True}}}}})
        >>> asked.docs_site("private")
        (True, '[tool.wads.ci.docs].public_site is true')
        """
        public_site = self.docs_public_site
        # Any other value has always meant yes: the workflows compared its text.
        if str(self.docs_enabled).lower() == "false":
            return False, "[tool.wads.ci.docs].enabled is false"
        if public_site is False:
            return False, "[tool.wads.ci.docs].public_site is false"
        if public_site:
            return True, "[tool.wads.ci.docs].public_site is true"
        if visibility == "public":
            return True, "the repository is public"
        return False, (
            f"{_not_public(visibility)}, and a GitHub Pages site can be read by anybody. To publish it all "
            "the same, set public_site = true in [tool.wads.ci.docs]"
        )

    @property
    def docs_skip_marker(self) -> str:
        """Commit-subject substring that suppresses the GitHub Pages push only.

        A commit whose *subject line* contains it runs everything else but does
        not push to ``gh-pages``. Defaults to ``"[skip github-pages]"``. Set via
        ``[tool.wads.ci.docs].skip_marker``. (The skip-ci marker,
        :attr:`publish_skip_ci_marker`, suppresses Pages too.)
        """
        return _marker(
            self.docs_config,
            "skip_marker",
            DFLT_SKIP_PAGES_MARKER,
            table="[tool.wads.ci.docs]",
        )

    @property
    def docs_builder(self) -> str:
        """Get documentation builder name."""
        return self.docs_config.get("builder", "epythet")

    @property
    def docs_ignore_paths(self) -> list[str]:
        """Get paths to ignore during documentation generation."""
        return self.docs_config.get("ignore_paths", ["tests/", "scrap/", "examples/"])

    # 📊 CODE METRICS SETTINGS
    @property
    def metrics_config(self) -> dict:
        """Get code metrics configuration."""
        return self.ci_config.get("metrics", {})

    @property
    def metrics_enabled(self) -> bool:
        """Check if code metrics tracking is enabled."""
        return self.metrics_config.get("enabled", True)

    @property
    def metrics_config_path(self) -> str:
        """Get path to umpyre config file."""
        return self.metrics_config.get("config_path", ".github/umpyre-config.yml")

    @property
    def metrics_storage_branch(self) -> str:
        """Get git branch to store metrics data."""
        return self.metrics_config.get("storage_branch", "code-metrics")

    @property
    def metrics_python_version(self) -> str:
        """Get Python version for metrics collection."""
        return self.metrics_config.get("python_version", "3.10")

    @property
    def metrics_force_run(self) -> bool:
        """Check if metrics should run even on workflow failure."""
        return self.metrics_config.get("force_run", False)

    # ⚖️ LICENCE PERIMETER
    @property
    def licence_config(self) -> dict:
        """The ``[tool.wads.licence]`` table.

        Note it sits under ``[tool.wads]``, NOT under ``[tool.wads.ci]``: the
        policy is a fact about the package's dependency perimeter, and
        :mod:`wads.licence_check` is useful outside CI. Only the ``enabled``
        flag below is a CI concern.
        """
        return self.data.get("tool", {}).get("wads", {}).get("licence", {})

    @property
    def licence_enabled(self) -> bool:
        """Whether CI should run the licence-perimeter gate.

        Defaults to **False**. This one is opt-in rather than opt-out, unlike
        every other gate here, and deliberately so: the reusable workflow is
        called by the whole fleet, and turning a new failing check on for all
        of them at once reddens every caller's CI in one merge. Set
        ``[tool.wads.licence].enabled = true`` per repo, once its exposures are
        resolved.
        """
        return self.licence_config.get("enabled", False)

    @property
    def ops(self) -> dict:
        """Get system dependencies configuration from [tool.wads.ops.*] sections.

        Returns:
            Dictionary mapping dependency names to their configuration
        """
        return self.data.get("tool", {}).get("wads", {}).get("ops") or {}

    def to_ci_env_block(self) -> str:
        """
        Generate YAML env block for GitHub Actions.

        Returns:
            YAML string for env section
        """
        lines = ["env:"]
        lines.append(f"  PROJECT_NAME: {self.project_name}")

        # Add default environment variables
        for key, value in self.env_vars_defaults.items():
            lines.append(f"  {key}: {value}")

        return "\n".join(lines)

    def has_ci_config(self) -> bool:
        """Check if any CI configuration is present."""
        return bool(self.ci_config)

    def _normalize_system_deps(self) -> dict[str, list[str]]:
        """Normalize system_dependencies to platform dict.

        Returns:
            Dict with keys: ubuntu, macos, windows
        """
        deps = self.system_dependencies
        if isinstance(deps, list):
            # Simple list means ubuntu-only
            return {"ubuntu": deps, "macos": [], "windows": []}
        elif isinstance(deps, dict):
            return {
                "ubuntu": deps.get("ubuntu", []),
                "macos": deps.get("macos", []),
                "windows": deps.get("windows", []),
            }
        return {"ubuntu": [], "macos": [], "windows": []}

    def generate_env_block(self) -> str:
        """
        Generate the workflow-level YAML env block for GitHub Actions.

        Contains ONLY non-secret values:
        - PROJECT_NAME (from config)
        - Literal defaults from [tool.wads.ci.env.defaults]

        Secret-backed vars are deliberately NOT emitted at workflow level: a
        workflow-level secret is in scope for the setup job too, and GitHub
        refuses to emit any job OUTPUT containing a secret's value — a short
        value (e.g. a test level of "3") silently blanks `python-versions`
        and empties the test matrix (issue #61). Secret-backed vars are
        scoped to the jobs that run tests via generate_test_env_block /
        generate_test_env_vars.

        Returns:
            YAML string for the workflow-level env section
        """
        lines = [f"  PROJECT_NAME: {self.project_name}"]

        # Add default environment variables (literal values, not secrets —
        # literals never become log masks, so workflow level is safe). Each
        # value is rendered as a YAML flow scalar, so a string such as `yes`,
        # `#x` or `a: b` stays the string the repo committed.
        for key, value in self.env_vars_defaults.items():
            lines.append(f"  {key}: {_yaml_scalar(value)}")

        return "\n".join(lines)

    def generate_test_env_vars(self, *, indent: int = 6, exclude: tuple = ()) -> str:
        """
        Generate job-level env entry lines for secret-backed vars.

        One `VAR: ${{ secrets.NAME || '' }}` line per name declared in
        required_envvars / test_envvars / extra_envvars, honoring
        [tool.wads.ci.env.secret_aliases] (env-var name -> backing secret
        name). A name listed in [tool.wads.ci.env].variables is a repository
        *variable*, so it renders `VAR: ${{ vars.NAME || '' }}` instead: an
        inline workflow reads the vars context directly, and reading it from
        a secret of that name would leave it silently empty (#127). An unset
        secret or variable renders as an empty string. Returns '' when
        nothing is left to emit.

        Names also present in [tool.wads.ci.env].defaults are skipped: the
        committed default is authoritative (matching the reusable workflow's
        export-ci-env), and it already reaches every job from workflow level
        — re-emitting `${{ secrets.X || '' }}` at job level would override
        the default with '' in exactly the jobs that run tests.

        Publish credentials (``UV_PUBLISH_TOKEN -> PYPI_PASSWORD`` and the
        like; see ``wads.scripts.export_ci_env.is_publish_credential``) are
        never rendered into a test job, with a note on stderr (issue #110).

        Args:
            indent: leading spaces per line (6 = entries of a job-level
                `env:` block)
            exclude: additional names to skip (e.g. keys the target job
                already sets literally)
        """
        from wads.scripts.export_ci_env import is_publish_credential

        aliases = self.env_secret_aliases
        variables = set(self.env_vars_variables)
        skip = set(exclude) | set(self.env_vars_defaults)
        pad = " " * indent
        lines = []
        for var_name in self.env_vars_all:
            if var_name in skip:
                continue
            secret = aliases.get(var_name, var_name)
            if is_publish_credential(var_name, secret):
                print(
                    f"Not rendering {var_name} (secret {secret}) into the test "
                    "jobs: it is a publish credential. Remove it from "
                    "[tool.wads.ci.env] in pyproject.toml.",
                    file=sys.stderr,
                )
                continue
            context = "vars" if var_name in variables else "secrets"
            lines.append(f"{pad}{var_name}: ${{{{ {context}.{secret} || '' }}}}")
        return "\n".join(lines)

    def generate_test_env_block(self) -> str:
        """
        Generate a whole job-level `env:` block for the validation job.

        Returns '' when no secret-backed vars are left to emit, so the
        rendered job simply has no `env:` key (an empty `env:` mapping is
        invalid).
        """
        entries = self.generate_test_env_vars()
        if not entries:
            return ""
        return "    env:\n" + entries

    def generate_env_vars_yaml(self) -> str:
        """
        Generate YAML lines for all environment variables to be set from secrets.
        This is used in the #ENV_VARS# placeholder in CI templates.

        Returns:
            YAML string with conditional env var assignments
        """
        lines = []

        # Add env vars that come from secrets (using conditional syntax)
        # These are set conditionally only if the secret exists
        # Names in [tool.wads.ci.env].variables are repository variables, read
        # from the vars context (#127).
        variables = set(self.env_vars_variables)
        aliases = self.env_secret_aliases
        for var_name in self.env_vars_all:
            context = "vars" if var_name in variables else "secrets"
            source = aliases.get(var_name, var_name) if context == "vars" else var_name
            lines.append(f"  {var_name}: ${{{{ {context}.{source} || '' }}}}")

        return "\n".join(lines) if lines else "  # No additional env vars configured"

    def generate_windows_validation_job(self) -> str:
        """
        Generate YAML for Windows validation job.

        Supports legacy system_dependencies format.

        Returns:
            YAML string for Windows job, or empty string if disabled
        """
        if not self.test_on_windows:
            return ""

        install_commands = []

        # ---- LEGACY: Parse system_dependencies (DEPRECATED) ----
        legacy_deps = self._normalize_system_deps()
        windows_packages = legacy_deps.get("windows", [])

        if windows_packages:
            warnings.warn(
                f"Using deprecated [tool.wads.ci.testing.system_dependencies]. "
                f"Please migrate to [tool.wads.ops.*] format with install-system-deps action",
                DeprecationWarning,
                stacklevel=2,
            )
            # For Windows, use chocolatey
            install_commands.append(f"choco install -y {' '.join(windows_packages)}")

        # Build system dependencies step if needed
        system_deps_step = ""
        if install_commands:
            system_deps_step = "      - name: Install System Dependencies\n"
            system_deps_step += "        run: |\n"
            for cmd in install_commands:
                system_deps_step += f"          {cmd}\n"
            system_deps_step += "\n"

        template = """
  windows-validation:
    name: Windows Tests (Informational)
    if: "!contains(github.event.head_commit.message, '[skip ci]')"
    runs-on: windows-latest
    continue-on-error: true  # Don't fail the entire workflow if Windows tests fail

    steps:
      - uses: actions/checkout@v4

      - name: Set up Python 3.10
        uses: actions/setup-python@v6
        with:
          python-version: "3.10"
{system_deps_step}
      - name: Install Dependencies
        uses: i2mint/wads/actions/install-deps@master
        with:
          dependency-files: pyproject.toml
          extras: dev,test

      - name: Run Windows Tests
        uses: i2mint/wads/actions/windows-tests@master
        with:
          root-dir: ${{{{ env.PROJECT_NAME }}}}
          exclude: {exclude}
          pytest-args: {pytest_args}
"""
        exclude = ",".join(self.exclude_paths)
        pytest_args = " ".join(self.pytest_args)
        return template.format(
            exclude=exclude, pytest_args=pytest_args, system_deps_step=system_deps_step
        )

    def generate_github_pages_job(self) -> str:
        """
        Generate YAML for GitHub Pages job.

        Returns:
            YAML string for GitHub Pages job, or empty string if disabled
        """
        if not self.docs_enabled or self.docs_public_site is False:
            return ""

        # The file outlives today's visibility, so the job itself looks at it (docs_site).
        public_only = (
            ""
            if self.docs_public_site
            else " && github.event.repository.visibility == 'public'"
            " && github.run_attempt == 1"  # a re-run gets the event of the first attempt
        )
        ignore_paths = ",".join(self.docs_ignore_paths)
        template = f"""
  github-pages:
    name: Publish GitHub Pages

    permissions:
      contents: write
      pages: write
      id-token: write

    if: "!contains(github.event.head_commit.message, '[skip ci]') && github.ref == format('refs/heads/{{0}}', github.event.repository.default_branch){public_only}"
    needs: publish
    runs-on: ubuntu-latest

    steps:
      - uses: i2mint/epythet/actions/publish-github-pages@master
        with:
          github-token: ${{{{ secrets.GITHUB_TOKEN }}}}
          ignore: "{ignore_paths}"
"""
        return template

    def to_ci_template_substitutions(self) -> dict[str, str]:
        """
        Generate all template substitutions for CI workflow generation.

        Returns:
            Dictionary mapping placeholder names to their values
        """
        import json

        return {
            "#ENV_BLOCK#": self.generate_env_block(),
            "#TEST_ENV_BLOCK#": self.generate_test_env_block(),
            # The windows-validation job sets these literally in the template;
            # re-emitting a declared var of the same name would be a duplicate
            # key in one mapping, which fails the whole workflow at parse time.
            "#TEST_ENV_VARS#": self.generate_test_env_vars(
                exclude=WINDOWS_JOB_LITERAL_ENV
            ),
            "#ENV_VARS#": self.generate_env_vars_yaml(),
            "#SECRETS_BLOCK#": self.generate_stub_secrets_block(),
            "#PYTHON_VERSIONS#": json.dumps(self.python_versions),
            "#EXCLUDE_PATHS#": ",".join(self.exclude_paths),
            "#COVERAGE_ENABLED#": str(self.coverage_enabled).lower(),
            "#PYTEST_ARGS#": " ".join(self.pytest_args),
            "#WINDOWS_VALIDATION_JOB#": self.generate_windows_validation_job(),
            "#GITHUB_PAGES_JOB#": self.generate_github_pages_job(),
            "#BUILD_SDIST#": str(self.build_sdist).lower(),
            "#BUILD_WHEEL#": str(self.build_wheel).lower(),
            "#PROJECT_NAME#": self.project_name,
        }

    def __repr__(self) -> str:
        return f"CIConfig(project_name={self.project_name!r}, has_config={self.has_ci_config()})"


def _pytest_ini(data: dict) -> dict:
    """The ``[tool.pytest.ini_options]`` table, ``{}`` when absent."""
    return ((data.get("tool") or {}).get("pytest") or {}).get("ini_options") or {}


def _pytest_settings_elsewhere(data: dict, root: Path) -> str:
    """Where pytest reads its settings when not from ``[tool.pytest.ini_options]``, or ``""``."""
    for name in PYTEST_FILES_BEFORE_PYPROJECT:
        if (root / name).is_file():
            return name
    table = (data.get("tool") or {}).get("pytest") or {}
    if table:
        return "" if "ini_options" in table else "[tool.pytest]"
    for name, section in PYTEST_FILES_AFTER_PYPROJECT.items():
        if (path := root / name).is_file():
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            if any(line.strip() == f"[{section}]" for line in lines):
                return name
    return ""


def _testpaths(data: dict) -> list[str]:
    """The entries of ``[tool.pytest.ini_options].testpaths`` (a list, or one string)."""
    testpaths = _pytest_ini(data).get("testpaths")
    if isinstance(testpaths, str):
        return testpaths.split()
    return [str(t) for t in testpaths] if isinstance(testpaths, list) else []


def _pytest_tokens(data: dict, pytest_args) -> list[str]:
    """Every argument pytest gets from the repo: its ``addopts``, then ``pytest_args``."""
    tokens = []
    for args in (_pytest_ini(data).get("addopts") or [], pytest_args):
        text = args if isinstance(args, str) else " ".join(map(str, args))
        try:
            tokens += shlex.split(text)
        except ValueError:  # unbalanced quotes
            tokens += text.split()
    return tokens


def _positional_args(args) -> list[str]:
    """The arguments that are neither a pytest option nor an option's value.

    >>> _positional_args(["-v", "-k", "expr", "tests", "--cov=pkg", 3])
    ['tests']
    """
    found, skip_next = [], False
    for arg in args:
        if skip_next:
            skip_next = False
        elif isinstance(arg, str):
            if arg.startswith("-"):
                skip_next = arg in _PYTEST_VALUE_OPTIONS
            else:
                found.append(arg)
    return found


def _is_under(path: str, parent: str) -> bool:
    """Whether ``path`` is ``parent`` or inside it, both relative to the repo.

    >>> [_is_under("pkg/tests", p) for p in ("pkg", "./pkg/", ".", "pk", "tests")]
    [True, True, True, False, False]
    """
    path, parent = _norm_path(path), _norm_path(parent)
    return not parent or path == parent or path.startswith(parent + "/")


def _is_skipped(path: str, collected: list[str], norecursedirs) -> bool:
    """Whether pytest, collecting ``collected``, skips a directory on its way to ``path``.

    ``norecursedirs`` is the repo's setting (``None``: pytest's own default).

    >>> _is_skipped("pkg/build/x", ["pkg"], None), _is_skipped("build/x", ["build"], None)
    (True, False)
    >>> _is_skipped("src/pkg", [""], "src docs"), _is_skipped("src/pkg", [""], ["a/src"])
    (True, False)
    """
    if norecursedirs is None:
        norecursedirs = "*.egg .* _darcs build CVS dist node_modules venv {arch}"
    if isinstance(norecursedirs, str):
        norecursedirs = norecursedirs.split()
    start = next(parent for parent in collected if _is_under(path, parent))
    parts, first = path.split("/"), len(Path(start).parts)
    return any(
        fnmatch("/" + "/".join(parts[: i + 1]), "*/" + pattern)
        if "/" in pattern
        else fnmatch(parts[i], pattern)
        for i in range(first, len(parts))
        for pattern in norecursedirs
    )


def doctests_hidden_by_testpaths(data: dict, repo_dir: str | Path = ".") -> list[str]:
    """Package dirs holding doctests that ``[tool.pytest.ini_options].testpaths`` leaves uncollected.

    ``run-tests-uv`` runs ``pytest --doctest-modules`` with no path, so ``testpaths`` alone
    decides what is collected: with ``testpaths = ["tests"]`` the package's own doctests
    never run while CI stays green (i2mint/wads#56). Returns the package directories (as
    paths relative to *repo_dir*) that contain ``>>>`` lines but are neither named by a
    testpath nor below one. Empty when ``testpaths`` is unset (pytest then collects from the
    rootdir), with ``[tool.wads.ci.testing].package_doctests`` on, or when the package dir
    cannot be found.

    >>> import tempfile, pathlib
    >>> with tempfile.TemporaryDirectory() as d:
    ...     _ = (pathlib.Path(d) / 'my_pkg').mkdir()
    ...     _ = (pathlib.Path(d) / 'my_pkg' / 'm.py').write_text('# >>> 1\\n')
    ...     data = {'project': {'name': 'my-pkg'}}
    ...     hidden = doctests_hidden_by_testpaths(
    ...         {**data, 'tool': {'pytest': {'ini_options': {'testpaths': ['tests']}}}}, d)
    ...     covered = doctests_hidden_by_testpaths(
    ...         {**data, 'tool': {'pytest': {'ini_options': {'testpaths': ['my_pkg']}}}}, d)
    >>> hidden, covered
    (['my_pkg'], [])
    """
    repo = Path(repo_dir)
    testpaths = _testpaths(data)
    testing = _table_at(data, "tool", "wads", "ci", "testing")
    if not testpaths or testing.get("package_doctests") is True:
        return []
    # a path in pytest_args replaces testpaths (i2mint/wads#287): it is what CI collects
    covers = pytest_arg_paths(data, repo) or testpaths
    name = ((data.get("project") or {}).get("name") or "").replace("-", "_")
    hidden = []
    for candidate in (repo / name, repo / "src" / name):
        if not name or not candidate.is_dir():
            continue
        rel = candidate.relative_to(repo).as_posix()
        if any(_is_under(rel, str(c)) for c in covers):
            continue
        has_doctests = any(
            ">>>" in f.read_text(encoding="utf-8", errors="ignore")
            for f in candidate.rglob("*.py")
        )
        if has_doctests:
            hidden.append(rel)
    return hidden


def overridden_testpaths(data: dict, repo_dir: str | Path = ".") -> list[str]:
    """``testpaths`` entries that a path in ``[tool.wads.ci.testing].pytest_args`` overrides.

    pytest uses ``testpaths`` only when no path is given on the command line, so a path in
    ``pytest_args`` (``["--doctest-modules", "mypkg"]``) silently stops ``tests/`` being
    collected while CI stays green (i2mint/wads#287). Returns the ``testpaths`` entries
    that no such path equals or contains. An argument counts as a path when it names (before
    any ``::``) something that exists under *repo_dir*, which keeps option values (``-k expr``)
    out. Empty when there are no testpaths or no path argument.

    >>> import tempfile, pathlib
    >>> with tempfile.TemporaryDirectory() as d:
    ...     for n in ('tests', 'pkg'): (pathlib.Path(d) / n).mkdir()
    ...     def check(args):
    ...         data = {'tool': {'pytest': {'ini_options': {'testpaths': ['tests']}},
    ...                          'wads': {'ci': {'testing': {'pytest_args': args}}}}}
    ...         return overridden_testpaths(data, d)
    ...     result = [check(['-v', 'pkg']), check(['-v', 'tests', 'pkg']), check(['-k', 'x'])]
    >>> result
    [['tests'], [], []]
    """
    repo = Path(repo_dir)
    testpaths = _testpaths(data)
    given = pytest_arg_paths(data, repo)
    if not testpaths or not given:
        return []

    return [str(t) for t in testpaths if not any(_is_under(str(t), g) for g in given)]


#: pytest options whose value is the *next* argument (``-k expr``, ``-p xdist``, ...): that
#: argument is not a test path even when it names an existing directory.
_PYTEST_VALUE_OPTIONS = frozenset(
    "-k -m -p -c -o -n --rootdir --ignore --ignore-glob --deselect --cov --cov-report "
    "--cov-config --basetemp --confcutdir --junitxml --maxfail --durations -W --import-mode "
    "--override-ini --tb --color --log-level --cache-dir".split()
)


def _norm_path(path: str) -> str:
    n = Path(path.replace("\\", "/")).as_posix().strip("/").removeprefix("./")
    return "" if n == "." else n


def pytest_arg_paths(data: dict, repo_dir: str | Path = ".") -> list[str]:
    """Normalised test paths named in ``[tool.wads.ci.testing].pytest_args``.

    An argument counts as a path when it is not an option or an option's value and names
    (before any ``::``) something that exists under *repo_dir*; absolute paths inside the
    repo are made relative to it.

    >>> import tempfile, pathlib
    >>> with tempfile.TemporaryDirectory() as d:
    ...     _ = (pathlib.Path(d) / 'pkg').mkdir()
    ...     args = ['-p', 'pkg', '--doctest-modules', 'pkg::t', '--cov=pkg']
    ...     pytest_arg_paths({'tool': {'wads': {'ci': {'testing': {'pytest_args': args}}}}}, d)
    ['pkg']
    """
    repo = Path(repo_dir)
    args = (
        (((data.get("tool") or {}).get("wads") or {}).get("ci") or {}).get("testing")
        or {}
    ).get("pytest_args")
    if isinstance(args, str):
        try:
            args = shlex.split(args)
        except ValueError:  # unbalanced quotes: fall back as pytest_doctest_flags does
            args = args.split()
    paths = []
    for arg in _positional_args(args if isinstance(args, list) else []):
        target = arg.split("::")[0].replace("\\", "/")
        full = repo / target
        if not full.exists():
            continue
        try:
            target = full.resolve().relative_to(repo.resolve()).as_posix()
        except ValueError:
            continue
        paths.append(_norm_path(target))
    return paths


#: A ``uses:`` line calling the reusable workflow (any pin, or a repo's own copy), or wads'
#: workflow it releases subpackages with, or a hand-mirrored ``sub-plan:`` job. Matches the
#: call, not the name: the inline template mentions ``uv-ci.yml`` in a comment.
_REUSABLE_CALL_RE = re.compile(
    r"""^[ \t-]*(?:uses:\s*\S*(?:\.github/workflows/uv-ci
        |i2mint/wads/\.github/workflows/subpackage-release)\.yml(?=[@\s'"]|$)
        |sub-plan:)""",
    re.MULTILINE | re.VERBOSE,
)


def subpackages_without_reusable_workflow(
    data: dict, repo_dir: str | Path = "."
) -> bool:
    """True when ``[[tool.wads.ci.packages]]`` is set but no workflow can release it.

    The ``sub-plan`` / ``sub-wheels`` / ``sub-publish`` jobs are in ``subpackage-release.yml``.
    The reusable workflow ``uv-ci.yml`` calls it, and so does the inline ``github_ci_uv.yml``
    since i2mint/wads#200: a repo with an older copy of the inline one reads the config and
    releases nothing (i2mint/wads#253). A workflow file under ``.github/workflows`` that
    calls either (any pin, the second in i2mint/wads only) or defines ``sub-plan`` satisfies it (an org wrapper that calls it
    indirectly still warns); with no workflow files at all there is nothing to judge (False).

    >>> import tempfile, pathlib
    >>> d = pathlib.Path(tempfile.mkdtemp()); (d / '.github' / 'workflows').mkdir(parents=True)
    >>> data = {'tool': {'wads': {'ci': {'packages': [{'dir': 'rust'}]}}}}
    >>> _ = (d / '.github' / 'workflows' / 'ci.yml').write_text('jobs: {setup: {}}')
    >>> subpackages_without_reusable_workflow(data, d)
    True
    >>> _ = (d / '.github' / 'workflows' / 'ci.yml').write_text(
    ...     'uses: i2mint/wads/.github/workflows/uv-ci.yml@master')
    >>> subpackages_without_reusable_workflow(data, d)
    False
    """
    packages = (((data.get("tool") or {}).get("wads") or {}).get("ci") or {}).get(
        "packages"
    )
    if not packages:
        return False
    workflows = list((Path(repo_dir) / ".github" / "workflows").glob("*.y*ml"))
    if not workflows:
        return False
    for workflow in workflows:
        try:
            text = workflow.read_text(encoding="utf-8", errors="ignore")
        except OSError:  # a folder, or a link to nothing
            continue
        if _REUSABLE_CALL_RE.search(text):
            return False
    return True


def read_ci_config(pyproject_path: str | Path) -> CIConfig:
    """
    Read CI configuration from pyproject.toml.

    Args:
        pyproject_path: Path to pyproject.toml file or directory containing it

    Returns:
        CIConfig instance with project configuration

    Usage::

        config = read_ci_config("path/to/project")
        print(config.project_name)        # Project name from pyproject.toml
        print(config.python_versions)     # Python versions to test
    """
    return CIConfig.from_file(pyproject_path)


def get_ci_config_or_defaults(
    pyproject_path: str | Path, project_name: str = None
) -> CIConfig:
    """
    Read CI configuration from pyproject.toml, using defaults if file doesn't exist.

    Args:
        pyproject_path: Path to pyproject.toml file or directory containing it
        project_name: Default project name if not found in config

    Returns:
        CIConfig instance with defaults if file doesn't exist
    """
    pyproject_path = Path(pyproject_path)
    if pyproject_path.is_dir():
        pyproject_path = pyproject_path / "pyproject.toml"

    if not pyproject_path.exists():
        # Return empty config with defaults
        return CIConfig({"project": {"name": project_name or ""}}, project_name)

    return read_ci_config(pyproject_path)
