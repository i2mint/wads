# wads.ci_config

Utilities for reading and applying CI configuration from pyproject.toml.

This module provides the infrastructure for using pyproject.toml as the single
source of truth for CI configuration, eliminating hardcoded project-specific
settings in CI workflow files.

### Module Attributes

| [`DFLT_JOB_TIMEOUT_MINUTES`](#wads.ci_config.DFLT_JOB_TIMEOUT_MINUTES)      | Minutes a validation job (Linux matrix, Windows) may run before GitHub kills it.                                                                                      |
|--------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_TEST_TIMEOUT_SECONDS`](#wads.ci_config.DFLT_TEST_TIMEOUT_SECONDS)     | Seconds one test may take where `[tool.wads.ci.testing].package_doctests` is on and neither `test_timeout_seconds` nor pytest's own `timeout` setting says otherwise. |
| [`PYTEST_FILES_BEFORE_PYPROJECT`](#wads.ci_config.PYTEST_FILES_BEFORE_PYPROJECT) | pytest reads its settings from the first of these that exists, before pyproject.toml.                                                                                 |
| [`PYTEST_FILES_AFTER_PYPROJECT`](#wads.ci_config.PYTEST_FILES_AFTER_PYPROJECT)  |                                                                                                                                                                       |
| [`PINNED_RUN_NAME_RE`](#wads.ci_config.PINNED_RUN_NAME_RE)            | it names a CI check and a `wads ci-local` venv directory.                                                                                                             |
| [`PINNED_PYTHON_VERSION_RE`](#wads.ci_config.PINNED_PYTHON_VERSION_RE)      | What a pinned run's `python_version` may contain (`3.11`, `3.13t`, `pypy3.10`): it reaches `setup-python-uv`, `uv venv --python` and a check name.                    |
| [`DFLT_DEPLOY_MARKER`](#wads.ci_config.DFLT_DEPLOY_MARKER)            | validation, then the publish / Pages jobs.                                                                                                                            |
| [`TRIGGER_LEVELS`](#wads.ci_config.TRIGGER_LEVELS)                | The levels a manual run (or `wads ci-local --level`) can ask for.                                                                                                     |
| [`DFLT_SKIP_PUBLISH_MARKER`](#wads.ci_config.DFLT_SKIP_PUBLISH_MARKER)      | each suppresses one side-effecting job and nothing else.                                                                                                              |
| [`IGNORED_COMMAND_KEYS`](#wads.ci_config.IGNORED_COMMAND_KEYS)          | `[tool.wads.ci.commands]` keys the reusable workflow never runs (issue #228): `pre_test` / `post_test` run (#203); these do not.                                      |
| [`CI_TABLE_SECTIONS`](#wads.ci_config.CI_TABLE_SECTIONS)             | `[tool.wads.ci]` sections that must be tables (the properties read them with `.get`), checked once at construction so a typo names its key (#301).                    |
| [`CI_NESTED_TABLES`](#wads.ci_config.CI_NESTED_TABLES)              | Nested tables of those sections that the properties also read with `.get`.                                                                                            |

### Functions

| [`doctests_hidden_by_testpaths`](#wads.ci_config.doctests_hidden_by_testpaths)(data[, repo_dir])   | Package dirs holding doctests that `[tool.pytest.ini_options].testpaths` leaves uncollected.                                                                                                                                    |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`get_ci_config_or_defaults`](#wads.ci_config.get_ci_config_or_defaults)(pyproject_path[, ...]) | Read CI configuration from pyproject.toml, using defaults if file doesn't exist.                                                                                                                                                |
| [`ignored_commands_message`](#wads.ci_config.ignored_commands_message)(key, commands)          | The one sentence both `read_ci_config` and `wads ci-local` say about an ignored `[tool.wads.ci.commands]` key (single line: it goes in a workflow command).                                                                     |
| [`ignored_system_dependencies_message`](#wads.ci_config.ignored_system_dependencies_message)(deps)        | The sentence both `read_ci_config` and `wads ci-local` say about a legacy `[tool.wads.ci.testing].system_dependencies` value, as listed by `CIConfig.ignored_system_dependencies` (single line: it goes in a workflow command). |
| [`overridden_testpaths`](#wads.ci_config.overridden_testpaths)(data[, repo_dir])           | `testpaths` entries that a path in `[tool.wads.ci.testing].pytest_args` overrides.                                                                                                                                              |
| [`pytest_arg_paths`](#wads.ci_config.pytest_arg_paths)(data[, repo_dir])               | Normalised test paths named in `[tool.wads.ci.testing].pytest_args`.                                                                                                                                                            |
| [`read_ci_config`](#wads.ci_config.read_ci_config)(pyproject_path)                   | Read CI configuration from pyproject.toml.                                                                                                                                                                                      |
| [`render_minimal_env_placeholders`](#wads.ci_config.render_minimal_env_placeholders)(...)             | Render the inline template's env placeholders without a [tool.wads.ci] config: workflow-level env gets PROJECT_NAME only, and the test-job placeholders render empty (there are no declared secret-backed vars).                |
| [`subpackages_without_reusable_workflow`](#wads.ci_config.subpackages_without_reusable_workflow)(data)      | True when `[[tool.wads.ci.packages]]` is set but no workflow can release it.                                                                                                                                                    |

### Classes

| [`CIConfig`](#wads.ci_config.CIConfig)(pyproject_data[, project_name, root])   | Represents CI configuration extracted from pyproject.toml.                                                                                                         |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`PinnedTestRun`](#wads.ci_config.PinnedTestRun)(name, requirements, ...)           | One `[[tool.wads.ci.testing.pinned]]` entry: one more test leg of the validation job, with `requirements` resolved together with the project, on `python_version`. |

### Exceptions

| [`CIConfigError`](#wads.ci_config.CIConfigError)   | A `pyproject.toml` section is malformed; the message names it.   |
|------------------------------------------------------------------|------------------------------------------------------------------|

### *class* wads.ci_config.CIConfig(pyproject_data, project_name=None, `*`, root=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Represents CI configuration extracted from pyproject.toml.

#### CI_PROVIDED_PACKAGES *= ('pytest', 'pytest-cov', 'coverage', 'ruff')*

run-tests-uv installs pytest and
pytest-cov (which pulls coverage); ruff comes from the ruff actions.

* **Type:**
  Packages CI provides without any extra

#### TEST_EXTRA_NAMES *= ('dev', 'test', 'tests', 'testing', 'ci')*

Extra names that conventionally hold test-time tooling (i2mint/wads#59).

#### *property* build_config *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Get build configuration.

#### *property* build_sdist *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if source distribution should be built.

#### *property* build_wheel *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if wheel should be built.

#### *property* commands_format *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get format commands. CI does not run them (#228).

#### *property* commands_lint *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get lint commands. CI does not run them (#228).

#### *property* commands_post_test *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get post-test commands.

#### *property* commands_pre_test *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get pre-test setup commands.

#### *property* commands_test *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get test commands (defaults to [‘pytest’]). CI does not run them (#228).

#### *property* coverage_enabled *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if coverage is enabled.

#### *property* coverage_threshold *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Get minimum coverage threshold (0 = no enforcement).

#### *property* deploy_marker *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Commit-subject substring that validates **and** deploys in `"on-demand"` mode.

Defaults to `"[run deploy]"`. Same rules as [`run_ci_marker`](#wads.ci_config.CIConfig.run_ci_marker) (subject
line only, non-empty, single line) and it must differ from it.

```pycon
>>> CIConfig({}).deploy_marker
'[run deploy]'
```

#### *property* docs_builder *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Get documentation builder name.

#### *property* docs_config *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Get documentation configuration.

#### *property* docs_enabled *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if documentation generation is enabled.

#### *property* docs_ignore_paths *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get paths to ignore during documentation generation.

#### *property* docs_public_site *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[bool](https://docs.python.org/3/builtins/functions.html#bool)]*

may CI publish the docs on a public site?

Not set (None): in a public repository only. `true`: in a private one too.
`false`: nowhere. `enabled = false` wins over it.

```pycon
>>> CIConfig({"tool": {"wads": {"ci": {"docs": {"public_site": "yes"}}}}}).docs_public_site
Traceback (most recent call last):
  ...
ValueError: [tool.wads.ci.docs].public_site must be true or false, got 'yes'
```

* **Type:**
  `[tool.wads.ci.docs].public_site`

#### docs_site(visibility)

`(enabled, why)`: whether CI publishes the docs site of a repository that is
`visibility` (`"public"`, `"private"` or `"unknown"`; see
[`wads.repo_visibility`](wads.repo_visibility.html.md#module-wads.repo_visibility)).

A GitHub Pages site is public even when its repository is not, and every
pyproject.toml that wads writes says `enabled = true`. So outside a public
repository only `public_site = true` publishes one.

```pycon
>>> CIConfig({}).docs_site("public")
(True, 'the repository is public')
>>> CIConfig({}).docs_site("private")[0], CIConfig({}).docs_site("unknown")[0]
(False, False)
>>> asked = CIConfig({"tool": {"wads": {"ci": {"docs": {"public_site": True}}}}})
>>> asked.docs_site("private")
(True, '[tool.wads.ci.docs].public_site is true')
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

#### *property* docs_skip_marker *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Commit-subject substring that suppresses the GitHub Pages push only.

A commit whose *subject line* contains it runs everything else but does
not push to `gh-pages`. Defaults to `"[skip github-pages]"`. Set via
`[tool.wads.ci.docs].skip_marker`. (The skip-ci marker,
[`publish_skip_ci_marker`](#wads.ci_config.CIConfig.publish_skip_ci_marker), suppresses Pages too.)

#### *property* env_secret_aliases *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Map of env-var name -> backing GitHub *secret* name.

Lets a repo expose a secret under a different env-var name in CI, e.g.
read `secrets.HF_WRITE_TOKEN` but expose it to tests as `HF_TOKEN`:

```default
[tool.wads.ci.env.secret_aliases]
HF_TOKEN = "HF_WRITE_TOKEN"
```

Env-var names not listed here are backed by an identically-named secret.

#### *property* env_vars_all *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get all environment variable names (required + test + extra).

#### *property* env_vars_defaults *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get default environment variables.

#### *property* env_vars_extra *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get extra/optional environment variable names (no warning if missing).

#### *property* env_vars_required *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get required environment variable names (CI fails if not in secrets).

#### *property* env_vars_test *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get test environment variable names (CI warns if not in secrets).

#### *property* env_vars_variables *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Declared env vars backed by a repository *variable*, not a secret.

`[tool.wads.ci.env].variables` (written by `wads-secrets add NAME
--variable`). The reusable workflow reads these from the caller’s
`vars` context, so they need no secrets transport (#107).

#### *property* exclude_paths *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get test paths to exclude.

#### *classmethod* from_file(pyproject_path)

Load CI configuration from a pyproject.toml file.

* **Parameters:**
  **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml file or directory containing it
* **Return type:**
  [`CIConfig`](#wads.ci_config.CIConfig)
* **Returns:**
  CIConfig instance

#### generate_env_block()

Generate the workflow-level YAML env block for GitHub Actions.

Contains ONLY non-secret values:

- PROJECT_NAME (from config)
- Literal defaults from [tool.wads.ci.env.defaults]

Secret-backed vars are deliberately NOT emitted at workflow level: a
workflow-level secret is in scope for the setup job too, and GitHub
refuses to emit any job OUTPUT containing a secret’s value — a short
value (e.g. a test level of “3”) silently blanks `python-versions`
and empties the test matrix (issue #61). Secret-backed vars are
scoped to the jobs that run tests via generate_test_env_block /
generate_test_env_vars.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  YAML string for the workflow-level env section

#### generate_env_vars_yaml()

Generate YAML lines for all environment variables to be set from secrets.
This is used in the #ENV_VARS# placeholder in CI templates.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  YAML string with conditional env var assignments

#### generate_github_pages_job()

Generate YAML for GitHub Pages job.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  YAML string for GitHub Pages job, or empty string if disabled

#### generate_stub_secrets_block()

Render the caller-stub `secrets:` pass-through for this repo.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### generate_test_env_block()

Generate a whole job-level `env:` block for the validation job.

Returns ‘’ when no secret-backed vars are left to emit, so the
rendered job simply has no `env:` key (an empty `env:` mapping is
invalid).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### generate_test_env_vars(`*`, indent=6, exclude=())

Generate job-level env entry lines for secret-backed vars.

One `VAR: ${{ secrets.NAME || '' }}` line per name declared in
required_envvars / test_envvars / extra_envvars, honoring
[tool.wads.ci.env.secret_aliases] (env-var name -> backing secret
name). A name listed in [tool.wads.ci.env].variables is a repository
*variable*, so it renders `VAR: ${{ vars.NAME || '' }}` instead: an
inline workflow reads the vars context directly, and reading it from
a secret of that name would leave it silently empty (#127). An unset
secret or variable renders as an empty string. Returns ‘’ when
nothing is left to emit.

Names also present in [tool.wads.ci.env].defaults are skipped: the
committed default is authoritative (matching the reusable workflow’s
export-ci-env), and it already reaches every job from workflow level
— re-emitting `${{ secrets.X || '' }}` at job level would override
the default with ‘’ in exactly the jobs that run tests.

Publish credentials (`UV_PUBLISH_TOKEN -> PYPI_PASSWORD` and the
like; see `wads.scripts.export_ci_env.is_publish_credential`) are
never rendered into a test job, with a note on stderr (issue #110).

* **Parameters:**
  * **indent** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – leading spaces per line (6 = entries of a job-level
    `env:` block)
  * **exclude** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – additional names to skip (e.g. keys the target job
    already sets literally)
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### generate_windows_validation_job()

Generate YAML for Windows validation job.

Supports legacy system_dependencies format.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  YAML string for Windows job, or empty string if disabled

#### has_ci_config()

Check if any CI configuration is present.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### *property* ignored_commands *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]]*

The `[tool.wads.ci.commands]` entries CI ignores, by key.

`test` counts only when it is not plain `["pytest"]`, which is what CI runs
anyway. A malformed value is reported as its `repr` rather than raising: this
is a diagnostic, and the keys are not read by anything that would fail on it.

```pycon
>>> cfg = lambda cmds: CIConfig({"tool": {"wads": {"ci": {"commands": cmds}}}})
>>> cfg({"test": ["pytest"], "lint": []}).ignored_commands
{}
>>> cfg({"test": ["tox"], "lint": ["ruff check ."]}).ignored_commands
{'test': ['tox'], 'lint': ['ruff check .']}
>>> cfg({"lint": 3}).ignored_commands
{'lint': ['3']}
```

#### *property* ignored_system_dependencies *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

The legacy `[tool.wads.ci.testing].system_dependencies` entries as a flat
list of strings (`platform: package` for the dict form), `[]` when unset.

CI never installs them (it reads `[tool.wads.ops.*]`). This is a diagnostic,
so it never raises: a malformed value is reported as its `repr`.

```pycon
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
```

#### *property* install_extras *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Extras to install in CI, as a comma-separated string for pip’s
`.[extras]` syntax.

Read from `[tool.wads.ci.install].extras` (accepts a list or a
comma-separated string). Returns `""` when unset, in which case CI
installs only the package’s core dependencies. Example: a project whose
tests need its heavier extra can set `extras = "create"` so the CI job
installs `.[create]`.

#### *property* installer *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Get the package installer to use in CI (‘uv’ or ‘pip’).

#### is_black_enabled()

Check if Black formatter is enabled.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### is_mypy_enabled()

Check if Mypy type checker is enabled.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### is_ruff_enabled()

Check if Ruff linter is enabled.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### *property* job_timeout_minutes *: [int](https://docs.python.org/3/builtins/functions.html#int)*

Minutes a validation job may run before GitHub stops it (`timeout-minutes`).

`[tool.wads.ci.testing].job_timeout_minutes`, a positive integer; anything
else falls back to [`DFLT_JOB_TIMEOUT_MINUTES`](#wads.ci_config.DFLT_JOB_TIMEOUT_MINUTES), with a warning naming the
ignored value. Applied to the Linux `validation` matrix and to
`windows-validation` in the uv workflows.

```pycon
>>> CIConfig({}).job_timeout_minutes == DFLT_JOB_TIMEOUT_MINUTES
True
>>> CIConfig({"tool": {"wads": {"ci": {"testing": {"job_timeout_minutes": 15}}}}}).job_timeout_minutes
15
```

#### *property* licence_config *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

The `[tool.wads.licence]` table.

Note it sits under `[tool.wads]`, NOT under `[tool.wads.ci]`: the
policy is a fact about the package’s dependency perimeter, and
[`wads.licence_check`](wads.licence_check.html.md#module-wads.licence_check) is useful outside CI. Only the `enabled`
flag below is a CI concern.

#### *property* licence_enabled *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether CI should run the licence-perimeter gate.

Defaults to **False**. This one is opt-in rather than opt-out, unlike
every other gate here, and deliberately so: the reusable workflow is
called by the whole fleet, and turning a new failing check on for all
of them at once reddens every caller’s CI in one merge. Set
`[tool.wads.licence].enabled = true` per repo, once its exposures are
resolved.

#### *property* metrics_config *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Get code metrics configuration.

#### *property* metrics_config_path *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Get path to umpyre config file.

#### *property* metrics_enabled *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if code metrics tracking is enabled.

#### *property* metrics_force_run *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if metrics should run even on workflow failure.

#### *property* metrics_python_version *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Get Python version for metrics collection.

#### *property* metrics_storage_branch *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Get git branch to store metrics data.

#### *property* ops *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Get system dependencies configuration from [tool.wads.ops.\*] sections.

* **Returns:**
  Dictionary mapping dependency names to their configuration

#### *property* package_doctests *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether CI also collects the package’s own directory (i2mint/wads#56).

Off by default: CI then collects what `testpaths` names, and nothing else.

#### *property* pinned_test_runs *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[PinnedTestRun](#wads.ci_config.PinnedTestRun)]*

Extra test legs with some dependencies pinned (`[[tool.wads.ci.testing.pinned]]`).

Each entry is one more leg of the Linux validation matrix: the normal install,
then the project reinstalled together with `requirements` in one resolve (so a
pin outside the package’s declared range fails instead of being overridden),
`uv pip check`, then pytest with the entry’s `pytest_args` (default: the
repo’s) on its `python_version` (default: the first `python_versions`
entry). Use it to test the oldest supported release of a dependency next to the
latest one (issue #189):

```default
[[tool.wads.ci.testing.pinned]]
name = "oldest-sdk"
requirements = ["elevenlabs==2.58.0"]
pytest_args = ["voxy/tests/test_elevenlabs_model.py"]
```

Fails closed: an invalid entry, a repeated `name`, or a `pinned` that is not
an array of tables raises `ValueError`, which turns the CI setup job red.

```pycon
>>> CIConfig({}).pinned_test_runs
[]
>>> pinned = [{"requirements": "attrs==22.1.0"}]
>>> CIConfig({"tool": {"wads": {"ci": {"testing": {"pinned": pinned}}}}}).pinned_test_runs
...
[PinnedTestRun(name='pinned-1', requirements=('attrs==22.1.0',),
               pytest_args=('-v', '--tb=short'), python_version='3.10')]
```

#### *property* project_name *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Get the project name for CI.

#### *property* publish_config *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Get publish configuration.

#### *property* publish_enabled *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if publishing is enabled.

When True (the default), the publish job runs on main/master unless the
commit *subject line* contains [`publish_skip_ci_marker`](#wads.ci_config.CIConfig.publish_skip_ci_marker). When
False, the publish job is skipped unless the commit *subject line*
contains [`publish_marker`](#wads.ci_config.CIConfig.publish_marker).

Both markers are matched against the first line of the commit message
only. A squash-merge folds the entire PR body into the squash commit
message, so a full-message match fires on a PR that merely writes
about a marker.

Must be a boolean: a string such as `"false"` would be true here while
the workflow, which compares its text, reads it as false.

```pycon
>>> CIConfig({"tool": {"wads": {"ci": {"publish": {"enabled": "false"}}}}}).publish_enabled
Traceback (most recent call last):
  ...
ValueError: [tool.wads.ci.publish].enabled must be true or false, got 'false'
```

#### *property* publish_marker *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Commit-subject substring that forces publishing.

Used when publishing is disabled: a commit whose *subject line* (the
first line of its message) contains this marker still runs the publish
job, in a public repository ([`release_marker()`](#wads.ci_config.CIConfig.release_marker)). Defaults to `"[publish]"`.

#### *property* publish_skip_ci_marker *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Commit-subject substring that suppresses publishing.

Used when publishing is enabled: a commit whose *subject line* (the
first line of its message) contains this marker skips the publish job.
Defaults to `"[skip ci]"` (which GitHub also natively recognises to
skip the whole workflow).

#### *property* publish_skip_publish_marker *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Commit-subject substring that suppresses publishing only.

Narrower than [`publish_skip_ci_marker`](#wads.ci_config.CIConfig.publish_skip_ci_marker): a commit whose *subject
line* contains it still runs validation (and GitHub Pages) but does not
release to PyPI, so a docs- or comment-only change on the default branch
is tested without burning a version number. Defaults to
`"[skip publish]"`. Set via `[tool.wads.ci.publish].skip_publish_marker`.

#### *property* publishes_crates *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the package, or one of its subpackages, uploads to crates.io.

Read without checking the rest of the native settings: the CI jobs do that. A
subpackage whose `pyproject.toml` cannot be read counts for nothing.

```pycon
>>> native = {"build": {"native": {"publish_crates": ["pkg-core"]}}}
>>> CIConfig({"tool": {"wads": {"ci": native}}}).publishes_crates
True
>>> CIConfig({}).publishes_crates
False
```

#### *property* pytest_args *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

the repo’s `pytest_args`, after what its
`package_doctests` and `test_timeout_seconds` add (nothing by default).

Each one is a piece of shell text: CI joins them with spaces and evaluates them.
`-p timeout` is what tells `run-tests-uv` to install `pytest-timeout`.

```pycon
>>> cfg = lambda t: CIConfig({"tool": {"wads": {"ci": {"testing": t}}}})
>>> cfg({}).pytest_args
['-v', '--tb=short']
>>> cfg({"test_timeout_seconds": 60, "pytest_args": ["-x"]}).pytest_args
['-p timeout', '--timeout=60', '-x']
```

* **Type:**
  The pytest arguments

#### *property* python_versions *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Get Python versions to test against.

#### *property* quality_config *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Get code quality tool configuration.

#### release(visibility)

`(released, why)`: whether CI releases a repository that is `visibility`
(`"public"`, `"private"` or `"unknown"`; see [`wads.repo_visibility`](wads.repo_visibility.html.md#module-wads.repo_visibility)).

A release on PyPI is public even when its repository is not, so outside a public
repository a missing `enabled` means no. `enabled = true` is a yes everywhere.

```pycon
>>> CIConfig({}).release("public")
(True, 'the repository is public')
>>> CIConfig({}).release("private")[0], CIConfig({}).release("unknown")[0]
(False, False)
>>> asked = CIConfig({"tool": {"wads": {"ci": {"publish": {"enabled": True}}}}})
>>> asked.release("private")
(True, 'its pyproject.toml says enabled = true under [tool.wads.ci.publish]')
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

#### release_marker(visibility)

[`publish_marker`](#wads.ci_config.CIConfig.publish_marker) in a public repository; None, no marker, in any other:
there only `enabled = true` releases, never the words of a commit subject.

```pycon
>>> CIConfig({}).release_marker("public"), CIConfig({}).release_marker("private")
('[publish]', None)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### *property* run_ci_marker *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Commit-subject substring that runs CI in `"on-demand"` mode.

Defaults to `"[run ci]"`. Matched against the first line of the
commit message only (a squash-merge folds the PR body into the rest).
Must be a non-empty single line: an empty marker would match every
subject and silently turn on-demand back into auto.

#### *property* run_ci_publishes *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the run-ci marker also releases (the default, as wads always did).

`false` opts in to the ladder: `run_ci_marker` validates only and
`deploy_marker` (or a manual run with `level=deploy`) ships.

```pycon
>>> CIConfig({}).run_ci_publishes
True
>>> CIConfig({"tool": {"wads": {"ci": {"trigger": {"run_ci_publishes": False}}}}}).run_ci_publishes
False
```

#### stub_secret_names(`*`, always=('PYPI_PASSWORD',))

GitHub *secret* names the caller stub should pass to the reusable workflow.

This is the per-repo transport list (kept small): `PYPI_PASSWORD` (for
the publish job) plus the backing secret of every env var the repo
declares in `[tool.wads.ci.env]` (required/test/extra), resolved
through `secret_aliases`, except those listed in `variables`, which
are repository variables and need no transport. `CARGO_REGISTRY_TOKEN`
too when the package, or one of its `[[tool.wads.ci.packages]]`, sets
`publish_crates`: without it those jobs have no token. Order-preserving,
de-duplicated.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### *property* subpackage_dirs *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

The `dir` of each `[[tool.wads.ci.packages]]` entry.

```pycon
>>> CIConfig({"tool": {"wads": {"ci": {"packages": ["rust"]}}}}).subpackage_dirs
Traceback (most recent call last):
...
wads.ci_config.CIConfigError: [[tool.wads.ci.packages]] entries are tables with a dir, got 'rust'
```

#### *property* system_dependencies *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict) | [list](https://docs.python.org/3/builtins/stdtypes.html#list)*

Get system dependencies for CI environments (DEPRECATED).

DEPRECATED: Use [tool.wads.ops.\*] format with install-system-deps action instead.
This property is maintained for backward compatibility with legacy format.

Returns either:

- A list of package names (Ubuntu only)
- A dict with platform keys: ubuntu, macos, windows

#### *property* test_on_windows *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if Windows testing is enabled.

#### *property* test_timeout_seconds *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[int](https://docs.python.org/3/builtins/functions.html#int)]*

unset.

Unset, there is no limit, except with `package_doctests`: then the repo’s own
(`timeout` or `--timeout` in its pytest settings), else
[`DFLT_TEST_TIMEOUT_SECONDS`](#wads.ci_config.DFLT_TEST_TIMEOUT_SECONDS).

* **Type:**
  Seconds one test may take before it fails (`pytest-timeout`); `None`

#### *property* testing_config *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Get testing configuration.

#### *property* tests_enabled *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Check if the CI test step should run.

Defaults to True. Set `[tool.wads.ci.testing].enabled = false` to skip
the pytest/doctest step entirely — useful for apps or repos that have
no real test suite and whose modules are not import-clean.

#### to_ci_env_block()

Generate YAML env block for GitHub Actions.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  YAML string for env section

#### to_ci_template_substitutions()

Generate all template substitutions for CI workflow generation.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  Dictionary mapping placeholder names to their values

#### *property* trigger_config *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)*

Get the `[tool.wads.ci.trigger]` table.

#### *property* trigger_include_paths *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)*

Paths the Python CI watches although an npm component holds them (#209).

`[tool.wads.ci.trigger].include_paths`: re-added after the stub’s
exclusions, e.g. a TypeScript file the Python side generates and its tests
check. Default `[]`.

#### *property* trigger_mode *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

`"auto"` (the default) or `"on-demand"`.

`"auto"` runs on every push and pull request, as wads always has.
`"on-demand"` means **nothing runs unless asked**: every job (tests,
publish, Pages) runs only when the commit *subject line* contains
[`run_ci_marker`](#wads.ci_config.CIConfig.run_ci_marker), or on a manual `workflow_dispatch`.

Raises `ValueError` on any other value, so a typo fails the CI setup
job loudly rather than silently choosing a mode.

```pycon
>>> CIConfig({}).trigger_mode
'auto'
>>> CIConfig({"tool": {"wads": {"ci": {"trigger": {"mode": "on-demand"}}}}}).trigger_mode
'on-demand'
```

* **Type:**
  When CI runs

#### *property* uninstalled_test_extras *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]]*

Test-looking extras CI will not install, mapped to what they would add.

Non-empty only when `[tool.wads.ci.install].extras` is absent: CI then
installs core dependencies only, so an extra named like
[`TEST_EXTRA_NAMES`](#wads.ci_config.CIConfig.TEST_EXTRA_NAMES) whose packages go beyond
[`CI_PROVIDED_PACKAGES`](#wads.ci_config.CIConfig.CI_PROVIDED_PACKAGES) is silently missing from the test job
(i2mint/wads#59). Any explicit `extras` value, including `""`, is
a decision and silences this.

```pycon
>>> config = CIConfig({'project': {'name': 'p', 'optional-dependencies': {
...     'dev': ['pytest', 'httpx>=0.27'], 'docs': ['sphinx']}}})
>>> config.uninstalled_test_extras
{'dev': ['httpx']}
```

#### *property* windows_blocking *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether a failing Windows leg should turn the CI run red.

Defaults to False — the historical behaviour, where the Windows job is
informational (`continue-on-error`) and a Windows-only defect merges
behind a green tick. Opt in with `windows_blocking = true` under
`[tool.wads.ci.testing]`.

Takes effect in the uv workflows (the reusable
`.github/workflows/uv-ci.yml` and its `wads/data/github_ci_uv.yml`
mirror), via the `windows-blocking` output of the read-ci-config
action. It makes the RUN red; it does not gate publication —
`publish` does not depend on the Windows job.

### *exception* wads.ci_config.CIConfigError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

A `pyproject.toml` section is malformed; the message names it.

Callers that report a bad config (`read_ci_config`, `wads ci-local`) catch this
and nothing broader, so another `ValueError` keeps its traceback.

### wads.ci_config.CI_NESTED_TABLES *= (('quality', 'ruff'), ('quality', 'black'), ('quality', 'mypy'), ('env', 'defaults'), ('env', 'secret_aliases'))*

Nested tables of those sections that the properties also read with `.get`.

### wads.ci_config.CI_TABLE_SECTIONS *= ('install', 'commands', 'env', 'quality', 'testing', 'build', 'publish', 'trigger', 'docs', 'metrics', 'version')*

`[tool.wads.ci]` sections that must be tables (the properties read them with
`.get`), checked once at construction so a typo names its key (#301).

### wads.ci_config.DFLT_DEPLOY_MARKER *= '[run deploy]'*

validation, then the
publish / Pages jobs. `run_ci_publishes` keeps today’s behaviour by default
(the run-ci marker also releases); `false` makes it validate only.

* **Type:**
  The deploy rung of the on-demand ladder (i2mint/wads#131)

### wads.ci_config.DFLT_JOB_TIMEOUT_MINUTES *= 60*

Minutes a validation job (Linux matrix, Windows) may run before GitHub kills it.
GitHub’s own default is 360, which lets one stalled step (an apt mirror crawling,
a hung test) hold a runner for six hours (issue #160). High enough that no
healthy run should hit it; lower it per repo with
`[tool.wads.ci.testing].job_timeout_minutes`.

### wads.ci_config.DFLT_SKIP_PUBLISH_MARKER *= '[skip publish]'*

each suppresses one side-effecting job
and nothing else. The reusable workflow falls back to these same literals when
read-ci-config’s wads is too old to emit them.

* **Type:**
  Narrow skip markers (i2mint/wads#62)

### wads.ci_config.DFLT_TEST_TIMEOUT_SECONDS *= 300*

Seconds one test may take where `[tool.wads.ci.testing].package_doctests` is on and
neither `test_timeout_seconds` nor pytest’s own `timeout` setting says otherwise.

### wads.ci_config.IGNORED_COMMAND_KEYS *= ('test', 'lint', 'format')*

`[tool.wads.ci.commands]` keys the reusable workflow never runs (issue #228):
`pre_test` / `post_test` run (#203); these do not.

### wads.ci_config.PINNED_PYTHON_VERSION_RE *= re.compile('[A-Za-z0-9][A-Za-z0-9.+-]\*')*

What a pinned run’s `python_version` may contain (`3.11`, `3.13t`, `pypy3.10`):
it reaches `setup-python-uv`, `uv venv --python` and a check name.

### wads.ci_config.PINNED_RUN_NAME_RE *= re.compile('[A-Za-z0-9][A-Za-z0-9._-]\*')*

it names a CI check and
a `wads ci-local` venv directory.

* **Type:**
  What a `[[tool.wads.ci.testing.pinned]]` name may contain

### wads.ci_config.PYTEST_FILES_AFTER_PYPROJECT *= {'setup.cfg': 'tool:pytest', 'tox.ini': 'pytest'}*

… and from these, by section, when pyproject.toml has no pytest settings.

### wads.ci_config.PYTEST_FILES_BEFORE_PYPROJECT *= ('pytest.toml', '.pytest.toml', 'pytest.ini', '.pytest.ini')*

pytest reads its settings from the first of these that exists, before pyproject.toml.

### *class* wads.ci_config.PinnedTestRun(name, requirements, pytest_args, python_version)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One `[[tool.wads.ci.testing.pinned]]` entry: one more test leg of the validation
job, with `requirements` resolved together with the project, on `python_version`.

#### *classmethod* from_entry(entry, `*`, default_name, pytest_args, python_version)

Validate one declared entry, filling the defaults it leaves out.

`pytest_args` and `python_version` are the repo’s, used when the entry has
none (an empty `pytest_args` list counts as none, as it does in CI).

```pycon
>>> PinnedTestRun.from_entry(
...     {"requirements": []}, default_name="p", pytest_args=[], python_version="3.12"
... )
Traceback (most recent call last):
  ...
ValueError: requirements is empty
```

* **Return type:**
  [`PinnedTestRun`](#wads.ci_config.PinnedTestRun)

### wads.ci_config.TRIGGER_LEVELS *= ('validate', 'deploy')*

The levels a manual run (or `wads ci-local --level`) can ask for.

### wads.ci_config.doctests_hidden_by_testpaths(data, repo_dir='.')

Package dirs holding doctests that `[tool.pytest.ini_options].testpaths` leaves uncollected.

`run-tests-uv` runs `pytest --doctest-modules` with no path, so `testpaths` alone
decides what is collected: with `testpaths = ["tests"]` the package’s own doctests
never run while CI stays green (i2mint/wads#56). Returns the package directories (as
paths relative to *repo_dir*) that contain `>>>` lines but are neither named by a
testpath nor below one. Empty when `testpaths` is unset (pytest then collects from the
rootdir), with `[tool.wads.ci.testing].package_doctests` on, or when the package dir
cannot be found.

```pycon
>>> import tempfile, pathlib
>>> with tempfile.TemporaryDirectory() as d:
...     _ = (pathlib.Path(d) / 'my_pkg').mkdir()
...     _ = (pathlib.Path(d) / 'my_pkg' / 'm.py').write_text('# >>> 1\n')
...     data = {'project': {'name': 'my-pkg'}}
...     hidden = doctests_hidden_by_testpaths(
...         {**data, 'tool': {'pytest': {'ini_options': {'testpaths': ['tests']}}}}, d)
...     covered = doctests_hidden_by_testpaths(
...         {**data, 'tool': {'pytest': {'ini_options': {'testpaths': ['my_pkg']}}}}, d)
>>> hidden, covered
(['my_pkg'], [])
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_config.get_ci_config_or_defaults(pyproject_path, project_name=None)

Read CI configuration from pyproject.toml, using defaults if file doesn’t exist.

* **Parameters:**
  * **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml file or directory containing it
  * **project_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Default project name if not found in config
* **Return type:**
  [`CIConfig`](#wads.ci_config.CIConfig)
* **Returns:**
  CIConfig instance with defaults if file doesn’t exist

### wads.ci_config.ignored_commands_message(key, commands)

The one sentence both `read_ci_config` and `wads ci-local` say about an
ignored `[tool.wads.ci.commands]` key (single line: it goes in a workflow command).

```pycon
>>> ignored_commands_message("lint", ["ruff check ."])
'[tool.wads.ci.commands].lint (ruff check .) is not run by CI: only pre_test and post_test are. CI runs pytest, ruff and the formatter from [tool.wads.ci.testing] and [tool.wads.ci.quality].'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_config.ignored_system_dependencies_message(deps)

The sentence both `read_ci_config` and `wads ci-local` say about a legacy
`[tool.wads.ci.testing].system_dependencies` value, as listed by
`CIConfig.ignored_system_dependencies` (single line: it goes in a workflow command).

```pycon
>>> ignored_system_dependencies_message(["ffmpeg", "libsndfile1"])
'[tool.wads.ci.testing].system_dependencies (ffmpeg, libsndfile1) is not installed by CI: declare the packages under [tool.wads.ops.*] instead.'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_config.overridden_testpaths(data, repo_dir='.')

`testpaths` entries that a path in `[tool.wads.ci.testing].pytest_args` overrides.

pytest uses `testpaths` only when no path is given on the command line, so a path in
`pytest_args` (`["--doctest-modules", "mypkg"]`) silently stops `tests/` being
collected while CI stays green (i2mint/wads#287). Returns the `testpaths` entries
that no such path equals or contains. An argument counts as a path when it names (before
any `::`) something that exists under *repo_dir*, which keeps option values (`-k expr`)
out. Empty when there are no testpaths or no path argument.

```pycon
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
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_config.pytest_arg_paths(data, repo_dir='.')

Normalised test paths named in `[tool.wads.ci.testing].pytest_args`.

An argument counts as a path when it is not an option or an option’s value and names
(before any `::`) something that exists under *repo_dir*; absolute paths inside the
repo are made relative to it.

```pycon
>>> import tempfile, pathlib
>>> with tempfile.TemporaryDirectory() as d:
...     _ = (pathlib.Path(d) / 'pkg').mkdir()
...     args = ['-p', 'pkg', '--doctest-modules', 'pkg::t', '--cov=pkg']
...     pytest_arg_paths({'tool': {'wads': {'ci': {'testing': {'pytest_args': args}}}}}, d)
['pkg']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_config.read_ci_config(pyproject_path)

Read CI configuration from pyproject.toml.

* **Parameters:**
  **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml file or directory containing it
* **Return type:**
  [`CIConfig`](#wads.ci_config.CIConfig)
* **Returns:**
  CIConfig instance with project configuration

Usage:

```default
config = read_ci_config("path/to/project")
print(config.project_name)        # Project name from pyproject.toml
print(config.python_versions)     # Python versions to test
```

### wads.ci_config.render_minimal_env_placeholders(template_text, project_name)

Render the inline template’s env placeholders without a [tool.wads.ci]
config: workflow-level env gets PROJECT_NAME only, and the test-job
placeholders render empty (there are no declared secret-backed vars).

Used by the no-pyproject fallbacks in migration and populate so a shipped
workflow never carries literal placeholder lines.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_config.subpackages_without_reusable_workflow(data, repo_dir='.')

True when `[[tool.wads.ci.packages]]` is set but no workflow can release it.

The `sub-plan` / `sub-wheels` / `sub-publish` jobs are in `subpackage-release.yml`.
The reusable workflow `uv-ci.yml` calls it, and so does the inline `github_ci_uv.yml`
since i2mint/wads#200: a repo with an older copy of the inline one reads the config and
releases nothing (i2mint/wads#253). A workflow file under `.github/workflows` that
calls either (any pin, the second in i2mint/wads only) or defines `sub-plan` satisfies it (an org wrapper that calls it
indirectly still warns); with no workflow files at all there is nothing to judge (False).

```pycon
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
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
