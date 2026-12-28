> built 2026-12-28 04:20 UTC from f5fd77a (master) · wads 0.2.153. Details: build_info.json

# index.html.md

# wads

wads creates, configures and publishes Python packages: a new project gets a Hatchling `pyproject.toml` and a five-line GitHub Actions stub that calls one shared reusable workflow, and every CI setting lives in `[tool.wads.ci]`. It also migrates legacy `setup.cfg` projects, wires CI secrets, and diagnoses CI failures.

*Still typing code with your own fingers? Skip to [For carbon-based contributors]().*

[![PyPI version](https://img.shields.io/pypi/v/wads.svg)](https://pypi.org/project/wads/)
[![Python versions](https://img.shields.io/pypi/pyversions/wads.svg)](https://pypi.org/project/wads/)

## For AI agents

**Skills.** Twelve agent skills ship inside the package, in `wads/data/skills/`: `setup-py-project`, `wads-migrate`, `wads-repo-doctor`, `wads-ci-health`, `wads-changelog`, `wads-docs-coverage`, `wads-docstring-render`, `wads-import-time`, `wads-pypi-polish`, `wads-skillify`, `wads-test-coverage` and `wads-type-coverage`. Enable them either way:

```bash
pip install "wads[create]" && wads-install-skills   # symlinks them into ~/.claude/skills/
gh skill install i2mint/wads wads-repo-doctor       # one skill, from GitHub
```

`wads-install-skills --list` prints the available names. In a clone of this repo, `.claude/skills/` links every skill for Claude Code, plus the maintainer skill `wads-dev-workflow` (in `skills/`), which covers changing wads itself.

**Project instructions.** [`.claude/CLAUDE.md`](.claude/CLAUDE.md) explains the architecture (pyproject as the single source of truth, the reusable workflow, the two-layer secrets model), the config sections, and the conventions.

**What an agent can do with wads:**

- Scaffold a package with `populate`, or a whole repo with the `setup-py-project` skill.
- Move a legacy repo to `pyproject.toml` and the CI stub with `wads-migrate`.
- Declare CI secrets and env vars with `wads-secrets add NAME`.
- Read or render a repo’s CI configuration from Python, as below.
- Run the CI plan locally with `wads ci-local`, and audit dependency licences with `wads-licence-check`.
- Diagnose a failed run with `wads-ci-debug owner/repo`.

A minimal example, runnable with only the light core (`pip install wads`):

```python
from wads.ci_config import CIConfig
from wads.migration import migrate_ci_to_stub

config = CIConfig(
    {
        "project": {"name": "mypkg", "optional-dependencies": {"dev": ["httpx"]}},
        "tool": {"wads": {"ci": {"testing": {"python_versions": ["3.12"]}}}},
    }
)
assert config.python_versions == ["3.12"]
assert config.project_name == "mypkg"
# A dev extra CI would never install (no [tool.wads.ci.install].extras):
assert config.uninstalled_test_extras == {"dev": ["httpx"]}

stub = migrate_ci_to_stub()  # the ci.yml a new repo gets
assert "uses: i2mint/wads/.github/workflows/uv-ci.yml@master" in stub
assert "PYPI_PASSWORD: ${{ secrets.PYPI_PASSWORD }}" in stub
```

## What is Wads?

Wads helps you:

- **Create new Python projects** with modern tooling (pyproject.toml, GitHub Actions)
- **Manage CI/CD workflows** with configuration-driven GitHub Actions
- **Handle system dependencies** declaratively in pyproject.toml
- **Migrate legacy projects** from setup.cfg to modern formats
- **Debug CI failures** with automated diagnostics

## Installation

```bash
pip install wads          # light core: config reading + templating engine
pip install wads[create]  # full project-creation / publishing toolchain
pip install wads[all]     # create + docs
```

`wads` ships a **light core** (just enough to read `[tool.wads.ci]` /
`package.json` config and run the templating engine — handy in CI) plus a
heavier `create` extra (`requests`, `build`, `wheel`, `ruamel.yaml`) for
scaffolding and publishing. Use `wads[create]` (or `wads[all]`) when running
`populate`/`pack` to create or publish projects.

## Quick Start

### Create a New Project

```bash
populate my-project --root-url https://github.com/user/my-project
cd my-project
```

This creates a complete project structure with:

- `pyproject.toml` (modern build configuration)
- `README.md`, `LICENSE`, `.gitignore`
- Package directory with `__init__.py`
- GitHub Actions CI/CD workflow (optional)

### Add a frontend component for JS/TS parts (optional)

Python projects often ship a frontend component (a widget, a browser UI, a
TypeScript library). `populate --frontend <profile>` adds a parametrized
**NPM CI** alongside the Python one, following the same
“config-file-driven, fixed-workflow” model. Pick one or more **profiles**:

| Profile       | Adds                                                                                        | Subdir   | CI                                          |
|---------------|---------------------------------------------------------------------------------------------|----------|---------------------------------------------|
| `js`          | `package.json` (npm)                                                                        | `js/`    | single-package `npm-ci.yml`                 |
| `ts`          | `package.json` + `tsconfig.json` + `src/index.ts` (tsup build, vitest)                      | `ts/`    | single-package `npm-ci.yml`                 |
| `ts-package`  | the `ts` files at the repo root, no Python project (`populate . -p ts-package`; Node >= 22) | `.`      | single-package `npm-ci.yml`, no path filter |
| `ts-monorepo` | pnpm workspace root + `turbo.json` + an example `packages/core`                             | `ts/`    | matrixed `npm-ci-monorepo.yml`              |

The package each profile scaffolds (`js/`, `ts/`, or the example `ts/packages/core/`) gets a copy of the repo’s root `LICENSE` (npm packs the one beside `package.json`), refreshed whenever the root one changes; a package you add to a monorepo later needs its own. The `ts` packages resolve types per condition (`.d.ts` for `import`, `.d.cts` for `require`) and type-check their tests separately (`tsconfig.test.json`, with Node types), so `src/` builds without Node globals.

The two CIs run on their own inputs. The Python `ci.yml` carries a `paths:` filter that leaves out each npm component and its workflow file, so a change only under `ts/` runs the npm CI alone and never cuts a PyPI release. The npm stub also watches the inputs it shares with the Python side: `fixtures/**` (the golden cases both test suites run) and `rust/**` when there is a Rust core; pass `watch_paths=` to `apply_frontend` for others. The filter is derived from the repo’s `npm-ci*.yml` stubs each time the Python stub is rendered (`populate`, `wads-migrate ci-to-stub`, the on-demand flip), so re-rendering keeps it; `populate --frontend` on a repo whose stub predates it says to re-render. A file under the npm component that the Python tests check (one the Python side generates, say) goes back in with `[tool.wads.ci.trigger] include_paths = ["ts/src/grammar.generated.ts"]`. A hand-written filter that differs from the derived one is reported as a customization a re-render would drop (so `ci-on-demand` refuses and `ci-to-stub` warns); move its extra entries into `include_paths` and run `wads-migrate ci-to-stub` once (the filter is compared entry by entry, in order). `wads-migrate fleet-stub` skips such a stub instead of stripping it. GitHub’s path filters have edges worth knowing: a workflow skipped by its filter leaves a *required* status check pending forever, so do not make the Python CI a required check in a polyglot repo; a diff of more than 300 files is judged on the first 300 only; tag pushes ignore the filter. The npm stub’s watch paths are written when the component is scaffolded (a `rust/` added later needs `rust/**` added to that stub by hand).

```bash
# A single TypeScript component:
populate my-project --root-url https://github.com/user/my-project --frontend ts

# Several components at once — each in its own subdir, no workflow collision:
populate my-project --root-url https://github.com/user/my-project --frontend js,ts
```

`--with-npm` is kept as a back-compat alias for `--frontend js`.

Each component gets:

- a `package.json` with a namespaced `"wads"` config block (`wads.ci.*`)
  controlling node versions, lint/test/build commands, and publishing —
  analogous to `[tool.wads.ci]` in `pyproject.toml`;
- a path-filtered `.github/workflows/npm-ci[-<subdir>].yml` stub calling wads’s
  reusable NPM workflow (the `js` component keeps the bare `npm-ci.yml`; every
  other component gets `npm-ci-<subdir>.yml`, so multiple components never
  collide).

**Validation runs on every push/PR; publishing is opt-in.** It publishes only
when `wads.ci.publish.enabled` is `true` **and** the commit message contains
the marker **`[publish-npm]`** (deliberately distinct from the Python side).
Publishing uses npm OIDC trusted publishing + provenance by default (no
long-lived token). For a single component, customize the subdirectory and
package name with `--npm-subdir` / `--npm-package-name`.

**Package manager: npm or pnpm.** The single-package reusable workflow drives
**npm** by default and **pnpm** when selected — either explicitly via
`wads.ci.packageManager` (or `populate --npm-package-manager pnpm`) or
auto-detected from a `pnpm-lock.yaml` in the package directory. pnpm consumers
should declare a `"packageManager": "pnpm@x.y.z"` field in their `package.json`
(pnpm’s own convention); the CI reads the pnpm version from there. Existing npm
consumers are unaffected (no `pnpm-lock.yaml` → npm). The `ts-monorepo` profile
is pnpm-based by design.

The profile set is extensible: register your own with
`wads.profiles.register_frontend_profile(...)`.

### Configure CI in pyproject.toml

Edit your `pyproject.toml` to configure CI behavior:

```toml
[tool.wads.ci.testing]
python_versions = ["3.10", "3.12"]
pytest_args = ["-v", "--tb=short"]
coverage_enabled = true
test_on_windows = true

[tool.wads.ci.quality.ruff]
enabled = true

[tool.wads.ci.build]
sdist = true
wheel = true

# Opt-in licence gate over the installed dependency closure (default: off).
# See "Licence Perimeter" under CI Configuration Reference.
[tool.wads.licence]
enabled = false
```

The default `ci.yml` is a small stub that calls wads’s reusable workflow
(`i2mint/wads/.github/workflows/uv-ci.yml@master`); all behavior is driven by
`[tool.wads.ci.*]` above. Publishing to PyPI happens automatically on your
repo’s **default branch** — but only when the Linux test matrix passes.

### Configure Secrets (CI environment variables)

If your tests need API keys or other secrets, declare them once and let wads
wire up both the GitHub Actions transport and the job environment:

```bash
wads-secrets add OPENAI_API_KEY            # env var == GitHub secret name
wads-secrets add HF_TOKEN HF_WRITE_TOKEN    # env var <- differently-named secret
wads-secrets add DATABASE_URL --kind required   # fail CI if the secret is unset
wads-secrets add TEST_LEVEL --variable      # non-sensitive value -> repo variable
pass show openai | wads-secrets add OPENAI_API_KEY --value -   # value from stdin
wads-secrets list                           # show what's configured
```

`wads-secrets add` (a) records the variable in `[tool.wads.ci.env]`, (b) adds its secret to the stub’s `secrets:` list, and (c) runs `gh secret set` (or `gh variable set` with `--variable`) if `gh` is installed (value taken from `$VAR_NAME`, or from stdin with `--value -`; it reaches `gh` on stdin, never on the command line). Under the hood there are two layers: a **transport**, where the stub passes secrets to the reusable workflow by name (`PYPI_PASSWORD`, each declared one, and `CARGO_REGISTRY_TOKEN` where `publish_crates` is set), and an **env policy** (`[tool.wads.ci.env]`: `required_envvars` / `test_envvars` / `extra_envvars` / `defaults` / `secret_aliases`) that decides which values become job env vars. Each declared name resolves against secrets first, then repository *variables* (the right home for non-sensitive values); committed constants can go straight into `[tool.wads.ci.env].defaults`. With `--variable`, the name is also recorded in `[tool.wads.ci.env].variables`, so stub rendering never counts it as a secret to transport. A named stub leaves out any name outside the wads secrets superset, with a note, instead of writing a line that would make the workflow unstartable. A `required` name that resolves to nothing fails the build; an undeclared secret is never written to the environment.

Named secrets must be in the superset in `wads.ci_secrets.DEFAULT_CI_SECRETS`, or GitHub rejects the workflow at parse time; `wads-secrets` and `wads-migrate` warn about such names, and the superset grows additively (adding a name never breaks a stub). The opt-in alternative, `wads-migrate ci-to-stub --transport json`, passes the repo’s whole secrets context as one `WADS_CI_SECRETS_JSON` secret, so any name works. It is not the default because it hands every secret the repo can read to the called workflow, and GitHub’s malicious-workflow scanner holds its runs: the run ends `action_required` with zero jobs and no log ([#74](https://github.com/i2mint/wads/issues/74), [#101](https://github.com/i2mint/wads/issues/101)). Re-rendering a stub (`wads-migrate ci-to-stub`, `ci-on-demand`, `fleet-stub`) writes the named transport, converting a JSON stub, unless `--transport json` is given or a declared name is outside the superset.

### Declare System Dependencies

Need ffmpeg, ODBC drivers, or other system packages in CI? Declare them in `pyproject.toml`:

```toml
[tool.wads.ops.ffmpeg]
description = "Multimedia framework for video/audio processing"
url = "https://ffmpeg.org/"

check.linux = "which ffmpeg"
check.macos = "which ffmpeg"
check.windows = "where ffmpeg"

install.linux = "sudo apt-get install -y ffmpeg"
install.macos = "brew install ffmpeg"
install.windows = "choco install ffmpeg -y"

note = "Required for audio processing features"
```

The `install-system-deps` action in your CI workflow will automatically install these. Declare a `check` for every platform you install on: it skips an install that is not needed, and it is re-run after the install, so a package manager that exits 0 without installing anything (Chocolatey does this when its feed is down) fails the step instead of letting the tests run without the dependency. A failed check triggers one re-install before the step fails. A dependency whose check only passes in a fresh shell can opt out with `verify_install = false`.

For ffmpeg on Linux, prefer the built-in recipe over apt. `apt-get install ffmpeg` pulls about 99 packages from the runner’s mirror, which sometimes crawls for 20+ minutes; the recipe installs a pinned, sha256-checked static `ffmpeg` + `ffprobe` build in seconds and falls back to apt (with a warning) only if the download, checksum or extraction fails. The static build is Linux x86_64 only: naming the recipe under another platform fails the dependency, and an arm64 Linux runner goes straight to apt. An unknown or mistyped recipe parameter fails the dependency, and overriding `url` requires its `sha256`:

```toml
[tool.wads.ops.ffmpeg]
check.linux = "ffmpeg -version && ffprobe -version"   # running both also catches a wrong-arch or corrupt binary; tests that need ffprobe skip silently without it
install.linux = "wads:static-ffmpeg"
install.macos = "brew install ffmpeg"

# Optional overrides: url, sha256, binaries, bin_dir, download_timeout, apt_fallback
# [tool.wads.ops.ffmpeg.recipe]
# url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/<month-end autobuild>/<asset>.tar.xz"
# sha256 = "<its sha256>"
```

## Core Features

### 1. Project Setup (`populate`)

Create new Python projects with modern best practices:

```bash
# Basic usage
populate my-project

# With custom settings
populate my-project \
  --root-url https://github.com/myorg/my-project \
  --description "My awesome project" \
  --author "Your Name" \
  --license apache
```

**Options:**

- `--root-url`: GitHub repository URL
- `--description`: Project description
- `--author`: Author name
- `--license`: License type (mit, apache, bsd, etc.)
- `--keywords`: Comma-separated keywords
- `--overwrite`: Files to overwrite if they exist

**Tip:** Configure defaults in `wads_configs.json` or use `WADS_CONFIGS_FILE` environment variable to point to your custom config.

### 2. Package and Publish (`pack`)

Build and publish packages to PyPI:

```bash
# See current configuration
pack current-configs

# Increment version and publish
pack go .

# Or step-by-step
pack increment-configs-version
pack run-setup
pack twine-upload-dist
```

`pack go` ends with a commit and a push of every file that is tracked or not ignored, without the dot files and dot folders at the root: commit those yourself.

### 3. Migration Tools (`wads-migrate`)

Migrate legacy projects to modern format:

```bash
# Migrate setup.cfg to pyproject.toml
wads-migrate setup-to-pyproject setup.cfg -o pyproject.toml

# Migrate old CI workflow to new format
wads-migrate ci-old-to-new .github/workflows/old-ci.yml -o .github/workflows/ci.yml
```

**Python API:**

```python
from wads.migration import migrate_setuptools_to_hatching, migrate_github_ci_old_to_new

# From setup.cfg file
pyproject_content = migrate_setuptools_to_hatching("setup.cfg")

# From setup.cfg dict
config = {"metadata": {"name": "myproject", "version": "1.0.0"}}
pyproject_content = migrate_setuptools_to_hatching(config)

# Migrate CI workflow
new_ci = migrate_github_ci_old_to_new(".github/workflows/ci.yml")
```

### 4. CI Debugging (`wads-ci-debug`)

Diagnose and fix GitHub Actions CI failures:

```bash
# Analyze latest failure
wads-ci-debug myorg/myrepo

# Analyze specific run
wads-ci-debug myorg/myrepo --run-id 1234567890

# Generate fix instructions
wads-ci-debug myorg/myrepo --fix --local-repo .
```

The tool will:

- Fetch CI logs from GitHub
- Parse test failures and errors
- Identify root causes
- Generate fix instructions with file locations and suggested changes

## Creating a repository

```bash
wads setup-project mypackage --description "Does X"            # private
wads setup-project mypackage --description "Does X" --public   # public from the first push
```

A repository’s first push is a publication: commits that were force-pushed away stay fetchable by SHA, and pull-request refs keep theirs. So `setup_project` and `create_github_repo` create **private** repositories unless you pass `public=True` (`--public`). When the history has been reviewed, make the repository public with one command:

```bash
gh repo edit OWNER/NAME --visibility public --accept-visibility-change-consequences
```

Private is not free: GitHub Actions minutes are metered on private repositories, GitHub Pages may need a paid plan (and the site is public all the same, so `setup_project` writes `[tool.wads.ci.docs] enabled = false`), and the first PyPI release will point at a repository that outsiders cannot open, so make the repository public before the first publish if it is meant to be. (Before this default changed, every repository created this way was public.)

### CI in the private repositories you create

By default a new private repository gets the same CI as a public one: every push and pull request, on GitHub’s runners. To have another way, say it once per owner in wads’ `preferences.toml` (`python -c "from wads.user_dirs import user_preferences_path as p; print(p())"` prints where it is):

```toml
[new_private_repo_ci]
my-user = "runner:my-label"   # on a self-hosted runner with this label
"*" = "on-demand"             # every other owner: only when asked, see below
```

A label says where jobs should go, not that a machine is there to take them. To have `setup-project` ask first, name a command of your own at the top of the file, **before any table** (`my-runner-check` is made up):

```toml
private_repo_ci_runner_check = "my-runner-check has-slot"
```

It is run without a shell, with `OWNER/NAME` added at the end. Exit status 0 keeps the runner; anything else (no such command, no answer within a minute) leaves CI on-demand, with the last line it printed (stdout, else stderr) as the reason and the warning `private_repo_ci_runner_not_ready`.

You can also say it for one repository: `wads setup-project mypackage --private-repo-ci on-demand` (a runner asked for this way is not checked). Without the setting nothing changes, and it never applies to a public repository or to one that exists already.

With `runner:my-label` the repository gets the full workflow instead of the stub that calls wads’ (GitHub [gives a called workflow your runners](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations#self-hosted-runners) only when both repositories have the same owner). Its Linux jobs run where the repository variable `CI_RUNS_ON` says, here `my-label`, and Windows tests are off, since they would still run on GitHub’s runners.

- Register the runner before the first push: until one with that label is online, jobs wait.
- Use a runner that starts clean for each job, or one under an account of its own, on an Ubuntu LTS: jobs install Python with `actions/setup-python` (which has no builds for Debian, among others) and the system packages you declare with `sudo apt-get`, and set git’s global name and email.
- `wads-migrate ci-to-stub` and `ci-on-demand` replace the full workflow with the stub, which runs on GitHub’s runners.
- `gh variable delete CI_RUNS_ON --repo OWNER/NAME` goes back to GitHub’s runners. In a public repository the variable is ignored, since anybody’s pull request would run code on your machine.

## On-demand CI

For repos that should not run CI on every push (Actions minutes are free on public repos but metered on private ones), set:

```toml
[tool.wads.ci.trigger]
mode = "on-demand"          # default "auto": every push and PR, as before
run_ci_marker = "[run ci]"  # the default marker
```

**Nothing runs unless asked.** CI runs only when the commit *subject* (its first line) contains the marker, or when someone starts it by hand (`gh workflow run ci.yml --ref <branch>`, or the Actions tab), which is always allowed. Tests, publishing and GitHub Pages all obey the same gate.

```bash
git commit -m "Fix the parser [run ci]"   # runs CI
git commit -m "Fix the parser"            # runs nothing
```

A marker quoted only in a squash-merged PR body does not count. The stub’s zero-cost pre-filter lets that run start (one short setup job), and the reusable workflow checks the extracted subject before running anything else.

Worth knowing before you flip:

- **The levels form a ladder**: `[run ci]` validates (lint, tests, build) and, while `run_ci_publishes = true` (the default), also releases from the default branch; `[run deploy]` (`deploy_marker`) validates then publishes / builds Pages, whatever `run_ci_publishes` says. Set `run_ci_publishes = false` to make `[run ci]` validate only: a cheap “did the tests pass?” that cannot ship. Publish and Pages `need:` validation, so a release never happens without it passing.
- **A manual run** takes a `level` input: `config` (default, as `run_ci_publishes` says: with the default it releases on the default branch), `validate`, or `deploy`. `wads ci-local --level validate|deploy` is the local equivalent.
- **The `[publish]` marker needs `[run ci]` or `[run deploy]` in the same subject** (and, with `run_ci_publishes = false`, `[run deploy]`: the publish job also needs the deploy verdict). This applies to repos with publishing disabled, where `[publish]` forces a release.
- **Re-render after upgrading.** A stub rendered before `deploy_marker` existed has no `[run deploy]` in its pre-filter, so that marker silently runs nothing until `wads-migrate ci-to-stub` re-renders it.
- **Only the pushed head commit’s subject counts,** not earlier commits in the same push.
- **On-demand stubs drop the `pull_request` trigger.** A branch-protection rule that requires CI status checks will block PRs until those checks are removed from the rule.

Flip a repo in one idempotent command. It sets on-demand, `python_versions = ["3.12"]` and `test_on_windows = false`, and re-renders the stub, keeping its pin (its secrets move to the named transport):

```bash
wads-migrate ci-on-demand --dry-run   # show the diff, write nothing
wads-migrate ci-on-demand --commit    # apply and commit; then `git push`
```

Do locally what CI would have done, from the same `[tool.wads.ci]` config:

```bash
wads ci-local             # lint (ruff), tests (a fresh uv venv per python_versions entry), npm components, build
wads ci-local --dry-run   # print the plan, run nothing
wads ci-local --publish   # instead of the plain build: format, bump version (isee), build, PyPI upload, commit, tag, push
```

In a polyglot repo, every `.github/workflows` stub that calls a wads `npm-ci*.yml` workflow (as `populate --frontend` writes them) also gets what that workflow’s validate job runs in its `package-dir`: the install (`npm ci` with a lockfile, else `npm install`; `pnpm install`, frozen with a lockfile), then `lintCommand`, `testCommand`, `buildCommand`. They run in a copy of the repo inside the temporary directory, so your tree is never touched. A missing bash, node or package manager fails the run with an install hint; `--no-npm` leaves the npm half out, and `--publish` does too, as CI’s PyPI publish does not wait on npm CI.

`--publish` refuses up front on a native (maturin) package (unless `native = false`), whose wheels for the other platforms only CI builds, on a dirty tree, off the default branch, behind origin, or without a PyPI token (`$PYPI_PASSWORD`, then `$UV_PUBLISH_TOKEN`, then `~/.pypirc` `[pypi]` with `username = __token__`). It fetches again right before the upload and stops, with the new commits named, when the branch moved on origin during the gate. `wads ci-local` needs [uv](https://docs.astral.sh/uv/getting-started/installation/) and git on `PATH`, and does not install `[tool.wads.ops.*]` system packages. Your shell environment reaches the steps, except PyPI credentials (only the upload sees them) the machine’s install pins (`UV_CONSTRAINT`, `UV_BUILD_CONSTRAINT`, `UV_OVERRIDE`, `PIP_CONSTRAINT`), and `PYTHONSAFEPATH` / `PYTHONPATH`, none of which hosted CI has; so fleet packages resolve from PyPI as they do in CI, ci-local works from a git worktree, and `python -m pytest` puts the repo on `sys.path` as in CI. Each leg’s tests run with its venv activated (`VIRTUAL_ENV`, its `bin` first on `PATH`), as `run-tests-uv` does.

To go back, set `mode = "auto"` and run `wads-migrate ci-to-stub`. Workflow files other than `ci.yml` (cron jobs, Pages, npm) are not governed by the trigger; `ci-on-demand` lists any that still run unasked.

## npm trusted publishing: `wads npm-trust`

npm trusted publishing (OIDC) needs, per package, a Trusted Publisher naming the repo and the *caller* workflow file. It also needs `repository.url` in each published `package.json` to name the GitHub repository, letter case included; the npm workflows warn when it does not and publishing is enabled. `wads npm-trust` finds them for you:

```bash
wads npm-trust                  # dry run: one row per (package, repo, workflow, environment) + the commands
wads npm-trust --fmt tsv        # the same rows as TSV (or --fmt json); --offline skips the npm lookups. TSV has a trailing `publishing-disabled` column (true/false), JSON a `publishing_disabled` key; the status keeps its "(publishing disabled)" suffix
wads npm-trust --apply          # run `npm trust github ...` for packages already on npm, then verify
```

It discovers publishing workflows (`npm publish`, `pnpm -r publish`, `changeset publish` / `changesets/action`, `pnpm release`-style scripts, callers of wads `npm-ci*.yml`) and the non-private packages each publishes (single package or `workspaces` / `pnpm-workspace.yaml`), with the job’s `environment`. Status is `first-publish-needed` (publish v1 by hand first), `on-npm`, `on-npm, publishers not read` (`npm trust list` could not be read, so `--apply` skips it and exits non-zero), or `trusted` (`npm trust list` names this publisher; it does not say whether one that never published has expired: see `wads npm-sitting`). The table has two more columns, from each `package.json` (JSON has them as keys, the TSV columns are unchanged):

- `repository`: `ok`, or what stands there when it does not name this GitHub repository. npm would refuse the trusted publish, so `--apply` attaches nothing to the package; the dry run prints the line to write. `git+https`, `https`, `git@` and the `owner/repo` short form count as the same; letter case counts.
- `version`: `(on npm already)` after it means there is nothing to release, so a publisher attached now would expire after two days.

`--apply` needs npm >= 11.15 and an owner login with 2FA; it continues past per-package failures and exits non-zero if one failed, or if a package was left out for another reason than not being on npm yet or a row it cannot resolve: npm gave no answer, its publishers could not be read, or `repository` does not match.

### Many packages in one sitting: `wads npm-sitting`

Two things need the npm account owner at a terminal with 2FA: the first upload of a new name, and attaching a Trusted Publisher. A publisher whose first publish does not succeed [within two days expires](https://docs.npmjs.com/trusted-publishers#trusted-publisher-configuration-expiry), so attach it only when a release follows. `wads npm-sitting` does both for a list of packages, then starts their releases:

```bash
wads npm-sitting plan.toml --dry-run          # what would happen, and how many 2FA approvals it takes
wads npm-sitting plan.toml                    # one npm login, then uploads, publishers, releases, and a table
wads npm-sitting plan.toml --check            # version and provenance on npm now; exits 0 once every release is out
wads npm-sitting owner/repo:path/plan.toml    # the plan read from GitHub
```

```toml
title = "January sitting"
report = "owner/private-repo#12"              # optional: the end table is posted there (private repositories only)

[[package]]
name = "@x/a"
repo = "o/r"
workflow = "npm-ci-ts.yml"                    # the caller's file name
dir = "ts"                                    # where its package.json is; default "."
version = "0.2.0"                             # out once npm serves this version or a later one
release = { how = "commit", subject = "Release a [publish-npm]", touch = "ts/README.md" }

[[package]]                                   # a name that is not on npm yet
name = "b"
repo = "o/b"
workflow = "ci.yml"
version = "0.1.0"
first = { version = "0.1.0-rc.0", build = ["npm ci", "npm run build"] }
release = { how = "rerun", run = 123456 }

[[left_out]]
name = "c"
why = "nothing to release"
```

- **Before any 2FA prompt** it leaves out, with the reason, a package whose release could not succeed: private repository, no publish job, publishing switched off, `repository.url` naming another repository (npm wants an exact match), or a sibling in the same repository that is not ready. First uploads are built and checked (licence, private paths, keys) before the login too.
- One release publishes a whole repository, so every package of a repository has the same `release`. `release.how`: `commit` (an empty release commit on the default branch; `touch` a file when the workflow has a `paths` filter), `rerun` (a workflow run), `github-release` (a `tag`), or `later` (`by` whom).
- A new name goes up as a release candidate, so that CI publishes the real version and that publish makes the publisher permanent. `--by-hand` uploads the real version instead and attaches nothing.
- A publisher that has published for the package from the same repository is kept. Any other is replaced, a matching one included: it may have expired, and npm does not say.
- Stop it whenever you like: a second run skips what is done, and one failed package does not stop the others.

## CI Configuration Reference

Wads uses `pyproject.toml` as a single source of truth for CI configuration. Here’s what you can configure:

### Install Extras

New projects default to installing the `dev` extra in CI (`.[dev]`), matching
the `dev` extra the template declares under `[project.optional-dependencies]`
– so test-time tooling (pytest, ruff, …) actually gets installed instead of
silently never running. Override or opt out explicitly:

```toml
[tool.wads.ci.install]
extras = "dev"          # or a list, e.g. ["dev", "test"]; "" installs core deps only
```

### Python Versions and Testing

```toml
[tool.wads.ci.testing]
python_versions = ["3.10", "3.11", "3.12"]  # Test matrix
pytest_args = ["-v", "--tb=short"]           # Pytest arguments
coverage_enabled = true                      # Enable coverage
coverage_threshold = 80                      # Minimum coverage %
exclude_paths = ["examples", "scrap"]        # Paths to exclude
test_on_windows = true                       # Run Windows tests
windows_blocking = false                     # true = a failing Windows leg reddens the run
job_timeout_minutes = 60                     # validation jobs stop after this (GitHub's default is 6 h)
package_doctests = false                     # true = also collect the package's own directory
# test_timeout_seconds = 300                 # a test that takes longer fails (unset: no limit)
```

`package_doctests = true` is for a repo whose `testpaths` names only `tests`: CI runs `pytest --doctest-modules` with no path, so there the package’s own doctests never run, and CI is green without them (the setup job warns about it). With it, CI collects the package’s directory next to what `testpaths` names, and gives each test a time limit through [`pytest-timeout`](https://pypi.org/project/pytest-timeout/), which it installs: `test_timeout_seconds`, else the limit in your pytest settings, else 300 (a `--timeout` in `pytest_args` wins). Your own `doctest_optionflags` are used, as always.

- A doctest that hangs then fails, and the others still run; on Windows the run stops there. What swallows the interruption (a bare `except:`, a thread pool that waits for its workers), a thread that keeps the process alive, or a module that hangs when it is imported is stopped by `job_timeout_minutes` only.
- Every module of the package gets imported. Try it with `wads ci-local` first; to leave a module out, add it to `exclude_paths`, next to the entries you have.
- The setup job fails with the reason where the setting could not work, for example when `pytest_args` names paths itself. Then name the package there, and set `test_timeout_seconds`, which also works alone.
- A pinned run with its own `pytest_args` keeps to those. The legacy 2025 template supports neither setting.

`job_timeout_minutes` (default 60) bounds the Linux validation matrix and the Windows job, so a stalled step (an apt mirror crawling, a hung test) fails within the hour instead of holding a runner for GitHub’s default six hours.

`windows_blocking` defaults to `false`: the Windows job is informational
(`continue-on-error`), which is how Windows-only defects — backslash path
separators, locale-decoded `read_text()` — merge behind a green tick. Set it to
`true` to make the run red. It reddens the **run**, not the release: `publish`
does not depend on the Windows job.

This knob only reaches the uv-based CI (`github_ci_uv.yml` / the reusable
`uv-ci.yml` workflow, the default for new projects). The legacy
`github_ci_publish_2025.yml` template and its `actions/windows-tests` action
still hardcode `continue-on-error: true` unconditionally — a failing Windows
leg there stays informational regardless of this setting. Repos on the legacy
template should migrate to the uv stub (`wads-migrate ci-to-stub`) to pick it
up (see i2mint/wads#90).

#### Pinned-dependency runs (oldest supported release)

To also test against an older release of a dependency (the oldest one you support, say), declare a pinned run:

```toml
[[tool.wads.ci.testing.pinned]]
name = "oldest-sdk"                                     # names the leg; letters, digits, . _ -
requirements = ["elevenlabs==2.58.0"]                   # PEP 508 requirements
pytest_args = ["voxy/tests/test_elevenlabs_model.py"]   # default: the repo's pytest_args
python_version = "3.10"                                 # default: the first python_versions entry
```

Each entry adds one leg to the Linux validation matrix, checked as `Validation (pinned <name>)`: the normal install (with `[tool.wads.ci.install].extras`), then the project and the requirements installed **in one resolve** followed by `uv pip check`, so a pin outside your package’s declared range fails instead of being silently overridden; then pytest with the entry’s `pytest_args` (coverage as configured). Lint, format, type check, licence and metrics run on the normal legs only. A pinned leg is a leg of `validation`, so a failing one **blocks publish**, like any other validation leg: a release must pass on the oldest dependency it claims to support. An invalid entry (no `requirements`, a requirement that is not PEP 508, a bad or repeated `name`, an unquoted `python_version`) turns the setup job red rather than being skipped. Repos that declare nothing keep exactly their legs and check names (`Validation (3.10)`, …). `wads ci-local` runs the same legs. The reusable `uv-ci.yml` workflow (the default stub) and the inline template both run them; an inline workflow copied before the template had them does not, until it is copied again.

### Code Quality Tools

```toml
[tool.wads.ci.quality.ruff]
enabled = true
# line_length = 88

[tool.wads.ci.quality.mypy]
enabled = false
# strict = true
```

### Custom Commands

```toml
[tool.wads.ci.commands]
pre_test = [
    "python scripts/setup_test_data.py",
]
post_test = [
    "python scripts/cleanup.py",
]
```

Each command runs under `bash -c` in the job’s activated venv: `pre_test` just before pytest, `post_test` right after it (also when the tests fail; a failing `post_test` fails the validation job, which blocks publish). They run once per test run, pinned-dependency legs included. `wads ci-local` does the same, except that it skips `post_test` when the tests fail.

### Build and Publish

```toml
[tool.wads.ci.build]
sdist = true
wheel = true

[tool.wads.ci.publish]
enabled = true  # Publish to PyPI on main/master
```

Without an `enabled` line CI releases a **public** repository only: a release on PyPI can be read by anybody even when its repository is private, so in a private or internal one (or when the visibility cannot be read) a missing setting means no. `enabled = true` is a yes everywhere, a marker in a commit subject is one in a public repository only, and the run’s summary says what was decided and why. The upload actions ask once more, right before they upload. `wads ci-local --publish` refuses likewise; `pack go` uploads what you tell it to and does not ask. A new project is written without the line.

**Documentation site.** On the default branch CI builds the docs and publishes them on GitHub Pages, in a **public** repository. A Pages site can be read by anybody even when its repository is private, so in a private or internal one CI publishes none, whatever `enabled` says, unless you ask for it:

```toml
[tool.wads.ci.docs]
enabled = true       # the default; false: no site, in any repository
public_site = true   # publish it although the repository is private (false: never publish)
```

The visibility is read at each run, so a repository that becomes private later stops publishing; one that cannot be read counts as private. The run’s summary says what was decided and why. CI does not take down a site that is already there: `gh api -X DELETE repos/OWNER/REPO/pages` does.

**Which merges does a release contain?** The publish job builds the commit its run checked out. When other PRs merged while it ran, its `**CI** ... Updated version to X` commit is replayed onto the newer branch tip and its subject says so: `... Updated version to X (built from <sha>) [skip ci]`. The tag is on that bump commit as it was before the replay, whose parent is the built commit; do not read “the first bump commit after a merge in `git log`” as the first release containing it. The authoritative answer is `git tag --contains <commit> --sort=v:refname | head -1`.

Commit-subject markers narrow what a default-branch push does. wads matches them against the commit *subject* (first line) only, case-insensitively, so a marker quoted in a squash-merged PR body does not count. The one exception is `[skip ci]` itself: GitHub skips the whole run when it appears *anywhere* in the pushed commit message, body included. This also means a PR whose title carries a marker skips that job on its own squash-merge, so keep markers out of PR titles unless you mean it.

| Marker (default)      | Validation          | Publish (PyPI)                                        | GitHub Pages   | Rename via                                                                                                                 |
|-----------------------|---------------------|-------------------------------------------------------|----------------|----------------------------------------------------------------------------------------------------------------------------|
| `[skip ci]`           | skipped (by GitHub) | skipped                                               | skipped        | `[tool.wads.ci.publish].skip_ci_marker` (renaming it moves only the publish and Pages gates; validation keeps `[skip ci]`) |
| `[skip publish]`      | runs                | skipped                                               | runs           | `[tool.wads.ci.publish].skip_publish_marker`                                                                               |
| `[skip github-pages]` | runs                | runs                                                  | skipped        | `[tool.wads.ci.docs].skip_marker`                                                                                          |
| `[publish]`           | runs                | forced when `enabled = false`, in a public repository | runs           | `[tool.wads.ci.publish].publish_marker`                                                                                    |

`[skip publish]` is the one for a docs- or comment-only change: it is tested, and no PyPI version number is burned. The skip markers win over `[publish]`.

#### One version for PyPI and npm

A repo that also publishes an npm twin (`populate --frontend ts`) can keep one version number on both registries:

```toml
[tool.wads.ci.version]
sync = ["ts/package.json"]   # manifests that carry [project].version too
```

The publish job writes each release’s bumped version into the listed `package.json` files (and the `package-lock.json` beside each, keeping their layout as `npm version` does), so the `**CI** ... Updated version` commit carries them all. The setup job fails when a listed file’s version differs from `[project].version`: set them equal by hand once when you turn this on. The version then moves only with a PyPI release, so a PR that bumps only the TS version turns setup red; leave the TS version alone and let the release write it. It needs a static `[project].version` (not `dynamic`, `setup.cfg` or a maturin-derived one); otherwise remove the `sync` key. A `package.json` or a `Cargo.toml` is accepted, and both need semver: a PEP 440 version such as `1.0rc1` fails the publish before anything is uploaded. List a `Cargo.toml` only for a crate that ships inside the Python package (a maturin binding crate): its `Cargo.lock` follows, and the wheels are built with the same version. A crate with its own releases on crates.io keeps its own version line.

On the npm side, npm-ci packs the commit that was pushed, which comes before the bump commit of a PyPI release cut by the same push. So when `sync` lists the npm package’s `package.json`, npm-ci refuses (before anything is installed or uploaded) a publish from a push that also releases the Python package and changes files outside the npm package directory: npm would get the previous release’s number with newer code. Publish npm from a commit that changes only that directory, or one whose subject carries the skip-publish marker. A release that orders npm after PyPI in one run is still open ([#210](https://github.com/i2mint/wads/issues/210)). A push carrying the npm publish marker that publishes nothing because every version is already on npm fails instead of staying green; a re-run passes only when npm already holds this run’s exact tarballs.

#### Native packages (Rust/PyO3 via maturin)

A package built with [maturin](https://www.maturin.rs/) (`build-backend = "maturin"`) gets the native path automatically: one abi3 wheel per platform plus an sdist, instead of one `uv build`.

**Scaffold one with `populate my_pkg --native maturin`** (combinable with `--frontend`). It writes the layout this path builds: a root Cargo workspace whose members are `rust/*`, with `rust/core` (pure Rust, `my-pkg-core`) and `rust/py` (the PyO3 binding, `my-pkg-py`, built as `my_pkg._core`, abi3), crates licensed like the package (the SPDX expression of `[project].license`, else of its `License ::` classifiers; a licence file is never guessed from, so without either the crates declare none and populate says so), a pinned `rust-toolchain.toml`, clippy and rustfmt configs, the Python facade `my_pkg/__init__.py` with its `_core.pyi` stub and a pure-Python `_reference.py` oracle, `tests/` (API and Hypothesis differential tests), and `Cargo.lock` when cargo and the pinned toolchain are installed (it never downloads a toolchain: otherwise it tells you to run `rustup toolchain install`). A new `pyproject.toml` gets the maturin `[build-system]`, `[tool.maturin]`, `[tool.uv] cache-keys` and pytest `testpaths` that include the package, so the facade’s doctests run. To add a Rust core to an existing package, run it in the repo: nothing existing is rewritten. Under “Needs attention” it prints the pyproject tables to add (`# Required`, then `# Recommended` for values you set otherwise) and, when your `__init__.py` is kept, the lines the template’s tests expect. The templates live in `wads/data/native/`; `wads.profiles.register_native_profile` adds a backend.

- **Validation** (every run) adds, before the install, the Rust toolchain components and a cargo cache (written only on the default branch), and after it `cargo fmt --check`, `cargo clippy -D warnings` and `cargo test` on the pure-Rust crates (every workspace crate but the binding one maturin builds, which is tested through Python), once, on the first Python version. `wads ci-local` runs the same checks.
- **Release** (default branch, publishing on; one at a time, from the version to the upload, so merges close together each get their own version): `native-version` computes the version once; `native-wheels` builds one wheel per target with that version (`PyO3/maturin-action`, `--release --locked`), imports it from outside the repo when the runner can run it, and uploads it; `publish-native` runs the publish job’s own steps with `uv build --sdist` plus those wheels in place of `uv build`, and refuses if a release made by hand meanwhile moved the version. macOS and Windows minutes (about 10x and 2x Linux) are spent only on this path, never on a PR.
- Default targets: `linux-x86_64`, `linux-aarch64` (native arm runner), `macos-arm64`, `macos-x86_64` (cross-compiled, not import-tested), `windows-x64`.

```toml
[tool.wads.ci.build]
native = false            # opt out (e.g. you release from your own workflow), or "maturin" to opt in

[tool.wads.ci.build.native]   # or the table form, for the details (all optional)
targets = ["linux-x86_64", "macos-arm64", { name = "linux-musl", runner = "ubuntu-latest", target = "x86_64-unknown-linux-musl", manylinux = "musllinux_1_2", smoke = false }]   # a musl wheel cannot import on the glibc runner
maturin_args = ["--release", "--locked"]
smoke_import = "mypkg._core"        # default: [tool.maturin].module-name
cargo_test_args = ["-p", "mypkg-core"]   # default: derived from cargo metadata; [] skips
```

`maturin_args` reach maturin joined by spaces, so an argument that holds a space is split and one that holds a quote loses it: use the keys of [`[tool.maturin]`](https://www.maturin.rs/config) (`features`, `config`, `rustc-args`…) instead. `linux-aarch64` builds on GitHub’s arm runner, which private repositories have too, metered like any other runner; to do without it, leave it out of `targets`, or try a cross-build (not covered by the self-test): `{ name = "linux-aarch64", runner = "ubuntu-latest", target = "aarch64", manylinux = "auto", smoke = false }`.

**Crates on crates.io.** `publish_crates` names the crates to upload, in publish order:

```toml
[tool.wads.ci.build.native]
publish_crates = ["mypkg-core"]   # default: none
crates_dir = "rust"               # the Cargo workspace; default: the manifest's dir
```

Every run then does a `cargo publish --dry-run`. A release uploads the crates before the wheels go to PyPI, with the `CARGO_REGISTRY_TOKEN` secret, and skips a crate version that crates.io already has. A crate keeps the version of its own `Cargo.toml`: raise it by hand.

Commit `Cargo.lock` (the default `--locked` refuses a build without it) and enable pyo3’s `abi3-py3X` feature (a non-abi3 wheel is refused). The Cargo workspace is found from `[tool.maturin].manifest-path`, so it may live below the repo root. If you release by hand while the wheels are building, `publish-native` refuses (the wheels carry the old number): re-run **all** jobs, not only the failed one. A setting that does not parse fails the setup job. A pure-Python repo runs exactly the jobs it ran before. The `native-selftest` workflow scaffolds a package with `populate --native maturin` and builds it through the same actions on every target whenever the native path or its templates change.

#### A second package in the same repository

A repository can hold a maturin package in a subdirectory, beside its root package, and release each on its own:

```toml
[[tool.wads.ci.packages]]
dir = "rust"                    # holds a pyproject.toml; required
release = "on-change"           # default; or "always": at every release run
tag_prefix = "mypkg-rust-v"     # tags are <tag_prefix><version>; default: "<name>-v"
```

The `pyproject.toml` in that directory configures it as it would a root package (`[tool.wads.ci.build.native]`, `[tool.maturin]`). With `on-change` it is released when a commit since its last tag changed files under `dir`, at the next patch version or at the version in its `pyproject.toml` when that one is higher. If the package is on PyPI already, tag its last release `<tag_prefix><version>` first: the release refuses otherwise, and prints the command. An inline workflow copied before the template had this job releases nothing, and CI warns about it.

### Licence Perimeter (`wads-licence-check`)

Fails the build when the **installed dependency closure** carries a licence the
project’s policy forbids — copyleft (GPL / AGPL / LGPL), or source-available /
non-commercial (SSPL, BUSL, Elastic-2.0, RAIL, CC-BY-NC).

It walks the *transitive* closure, not just the declared list, because that is
where the exposures actually hide, and it reads a distribution’s declaration
through a **precision ladder** — PEP 639 `License-Expression`, then the
`License ::` trove classifiers, then the **first line** of the free-text
`License` field. No single field is enough: `click` declares an expression and
no classifiers, `i2` declares neither and only a free-text field, and a
whole-field substring scan flags BSD-3-Clause numpy as copyleft because its
field carries an LGPL URL for a vendored notice.

Run it anywhere:

```bash
wads-licence-check                                    # this project
wads-licence-check path/to/project --json             # for a fleet sweep
wads-licence-check . --python .venv/bin/python        # read another env
```

The CI gate is **opt-in**. A repo that declares nothing sees no change:

```toml
[tool.wads.licence]
enabled = true                    # default false: opt in per repo
include-extras = []               # [] = hard deps only; ["*"] = every extra
unknown-is-failure = true         # a blank licence field is *unaudited*, not fine
unclassified-is-failure = false   # e.g. MPL-2.0: reported, does not fail

[tool.wads.licence.exceptions]
certifi = "MPL-2.0 — weak, file-level, over an unmodified CA bundle. Audited 2026-08."
```

That is the whole configuration most repos need. The `allowed` / `forbidden`
pattern lists are deliberately absent from it: **they REPLACE the defaults, they
do not extend them**, so writing them out by hand is a narrowing unless the list
is a superset of what ships. If you do set them, write them as TOML **literal**
strings — single quotes — because a basic string processes escapes and turns
`"\bGPL"` into a backspace character followed by `GPL`, which matches nothing:

```toml
[tool.wads.licence]
# Start from wads.licence_check.DFLT_FORBIDDEN and ADD, rather than replacing:
forbidden = [
  '\bAGPL',
  '\bAffero\b',
  '\bGPL(?![\w.+-]*\s+with\b)',
  '\bGNU General Public\b',
  '\bLGPL',
  '\bLesser General Public\b',
  '\bLibrary General Public\b',
  '\bNethack General Public\b',
  '\bEUPL\b',
  '\bBusiness Source\b',
  '\bBUSL\b',
  '\bSSPL\b',
  '\bElastic[- ]?(2\.0|License|v2)\b',
  '(?:\b|-)(?:open)?rail(?:-m)?\b',
  '\bCC[- ]BY[- ]NC\b',
  '\bNon[- ]?Commercial\b',
  '\bProprietary\b',
  '\bYourOwnAddition\b',   # the point: ADD to the defaults, never restate a subset
]
```

Exceptions take either the terse map above or an array-of-tables, which is the
shape to reach for when the decision needs a record behind it:

```toml
[[tool.wads.licence.exceptions]]
dependency = "PyGithub"
licence = "LGPL (classifier only; no SPDX expression published)"
scope = "core"
decided = "2026-08-30"
decided_in = "https://github.com/thorwhalen/hubcap/issues/10"
reason = """
Accepted, not removable: PyGithub's objects are this package's values, so there
is no honest "core without it" to install. Consumed by ordinary import, neither
vendored nor patched, so the LGPL relink freedom is intact.
"""
```

Note the table lives under `[tool.wads]`, not `[tool.wads.ci]`: the policy is a
fact about the package, and the tool is useful outside CI. Only `enabled` is a
CI concern.

Exit codes are `0` (holds), `1` (breached) and `2` (the tool could not run —
bad config, unreadable environment, a policy that cannot detect).

#### The self-check

Every run first proves the live policy still catches known-copyleft
declarations *and* still clears known-permissive ones, and refuses to report at
all if it cannot — a detector nobody has demonstrated is a detector nobody has
checked.

The bar is per licence FAMILY, caught whole or not at all. Permitting a family
outright is a coherent stance (LGPL for dynamically linked libraries is the
usual one) and stays expressible; it is then named in every run’s output, so
“PERIMETER HOLDS” is never read as “there is no LGPL in here”. Catching *part*
of a family is refused, because it is never a stance — it is the bug. A gate
whose LGPL pattern ended in `\b` caught the legacy `GNU Library or Lesser`
classifier and missed `LGPLv2`, `LGPLv2+`, `LGPLv3` and `LGPLv3+`, i.e. every
modern spelling, while reporting itself as working.

#### What counts as a failure

`forbidden` and a blank declaration (`unknown-is-failure`, default on) fail, and
so does a **declared dependency that is not installed** in the environment being
read: that is a piece of the perimeter nobody looked at, and it is the same
confident-green failure as reading the wrong environment. The one exception is a
requirement gated on an environment marker (`tomli; python_version < "3.11"`),
which is reported as `NOT APPLICABLE` and does not fail.

For the same reason the tool refuses to run at all on a project whose
`[project].dependencies` is absent or listed in `dynamic` — an empty closure it
could not read is not an empty closure. Write `dependencies = []` if a project
genuinely has none.

## System Dependencies

System dependencies are declared using the `[tool.wads.ops.*]` format and automatically installed in CI via the `install-system-deps` action.

**Format:**

```toml
[tool.wads.ops.{package-name}]
description = "Description of the package"
url = "https://package-homepage.com"

# Check if already installed (exit code 0 = present)
check.linux = "which package-name"
check.macos = "brew list package-name"
check.windows = "where package-name"

# Install commands (string or list of strings)
install.linux = "sudo apt-get install -y package-name"
install.macos = "brew install package-name"
install.windows = "choco install package-name -y"

# Optional metadata
note = "Additional installation notes"
alternatives = ["alternative-package"]
```

**Real-world example (ODBC drivers):**

```toml
[tool.wads.ops.unixodbc]
description = "ODBC driver interface for database connectivity"
url = "https://www.unixodbc.org/"

check.linux = "dpkg -s unixodbc || rpm -q unixODBC"
check.macos = "brew list unixodbc"

install.linux = [
    "sudo apt-get update",
    "sudo apt-get install -y unixodbc unixodbc-dev"
]
install.macos = "brew install unixodbc"

note = "On Alpine: apk add unixodbc unixodbc-dev"
alternatives = ["iodbc"]
```

See [misc/docs/SYSTEM_DEPENDENCIES.md](misc/docs/SYSTEM_DEPENDENCIES.md) for comprehensive examples.

## Documentation

- **[System Dependencies Guide](misc/docs/SYSTEM_DEPENDENCIES.md)** - `[tool.wads.ops.*]` format and examples
- **[Migration Guide](misc/docs/MIGRATION.md)** - Migrate from setup.cfg to pyproject.toml
- **[Utilities Reference](misc/docs/UTILITIES.md)** - CLI tools (`wads-ci-debug`, `wads-migrate`)
- **[.claude/CLAUDE.md](.claude/CLAUDE.md)** - AI agent guide for working with this project

## Troubleshooting

### Version Tag Misalignment

If PyPI publishing fails with “appears to already exist”:

```default
WARNING  Skipping mypackage-0.1.4-py3-none-any.whl because it appears to already exist
```

This means your git tags are misaligned with the version in `pyproject.toml`.

**Fix:**

1. Check the current PyPI version: https://pypi.org/project/your-package/
2. Update `version` in `pyproject.toml` to a higher number
3. Create and push git tag:
   ```bash
   git tag 0.1.5
   git push origin 0.1.5
   ```

### CI Failures

Use `wads-ci-debug` to analyze failures:

```bash
wads-ci-debug myorg/myrepo --fix
```

Common issues:

- Missing system dependencies → Add to `[tool.wads.ops.*]`
- Python version incompatibilities → Check `python_versions` in `[tool.wads.ci.testing]`
- Test failures → Review generated fix instructions

## For carbon-based contributors

Everything above is for users of wads, human or not. This part is for working on wads itself.

**Dev setup.** The test suite scaffolds and builds packages, so it needs the `create` extra:

```bash
uv venv && . .venv/bin/activate
uv pip install -e ".[create,docs,skills,test]"
```

**Run the tests the way CI does.** CI calls pytest with no path, so `testpaths = ["wads"]` collects both `wads/tests` and every doctest in the package:

```bash
python -m pytest --doctest-modules -o doctest_optionflags='ELLIPSIS IGNORE_EXCEPTION_DETAIL' --ignore=examples --ignore=scrap
```

CI tests Python 3.10 and 3.12; run 3.11 as well before merging, because a dataclass default once broke there and nowhere else ([#100](https://github.com/i2mint/wads/issues/100)).

**Build the docs** with `pip install -e ".[docs]"` and then `epythet build`.

**Why it is built this way.** wads is a foundation package. Its reusable workflow and actions run from `@master` in every wads-managed repo, and every merge to `master` publishes a release to PyPI. So changes to `.github/workflows/uv-ci.yml`, `actions/*` or the stub template are fleet-wide changes: they come with tests (the push-back script, for example, is exercised against real throwaway git repos), and the populate output is pinned by golden files. [`.claude/CLAUDE.md`](.claude/CLAUDE.md) has the design rationale, and the `wads-dev-workflow` skill has the maintainer checklist.

**Contributing and questions.** Open an issue or a pull request at [github.com/i2mint/wads](https://github.com/i2mint/wads/issues).

## License

Apache Software License 2.0

## Links

- **PyPI:** https://pypi.org/project/wads/
- **GitHub:** https://github.com/i2mint/wads
- **Issues:** https://github.com/i2mint/wads/issues


# api.html.md

# API reference

| [`wads`](_autosummary/wads.html.md#module-wads)   | Console Scripts   |
|---------------------------------------------------------------------|-------------------|


# _autosummary/wads.html.md

# wads

## Console Scripts

To see available commands

```default
wads --help
```

### Functions

| `pkg_join`(\*paths)   |    |
|-----------------------|----|
| `rjoin`(\*paths)      |    |

### Modules

| [`agents`](_autosummary/wads.agents.html.md#module-wads.agents)                           | Wads AI Agents                                                                                                                   |
|------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------|
| [`ci_config`](_autosummary/wads.ci_config.html.md#module-wads.ci_config)                     | Utilities for reading and applying CI configuration from pyproject.toml.                                                         |
| [`ci_local`](_autosummary/wads.ci_local.html.md#module-wads.ci_local)                       | Do locally what the wads CI would have done: the same `[tool.wads.ci]`, no Actions minutes.                                      |
| [`ci_secrets`](_autosummary/wads.ci_secrets.html.md#module-wads.ci_secrets)                   | Canonical registry of CI secret names for wads-managed projects.                                                                 |
| [`ci_trigger`](_autosummary/wads.ci_trigger.html.md#module-wads.ci_trigger)                   | On-demand CI: render a repo's caller stub from `[tool.wads.ci.trigger]`, and flip a repo to on-demand in one idempotent command. |
| [`config_comparison`](_autosummary/wads.config_comparison.html.md#module-wads.config_comparison)     | Compare project configuration files (pyproject.toml, setup.cfg, MANIFEST.in) against templates.                                  |
| [`docs_ignore`](_autosummary/wads.docs_ignore.html.md#module-wads.docs_ignore)                 | Remove the legacy `docs/*` line from a repo's `.gitignore` (i2mint/wads#249).                                                    |
| [`docs_redirects`](_autosummary/wads.docs_redirects.html.md#module-wads.docs_redirects)           | Redirect stubs for GitHub Pages sites whose project moved to another owner (i2mint/wads#248).                                    |
| [`fleet_migrate`](_autosummary/wads.fleet_migrate.html.md#module-wads.fleet_migrate)             | Batch migration helpers across the user's local Python ecosystem.                                                                |
| [`import_timing`](_autosummary/wads.import_timing.html.md#module-wads.import_timing)             | Time module imports warm, in a fresh interpreter (issue #207).                                                                   |
| [`install_skills`](_autosummary/wads.install_skills.html.md#module-wads.install_skills)           | Install wads Claude Code skills to ~/.claude/skills/ for global availability.                                                    |
| [`install_system_deps`](_autosummary/wads.install_system_deps.html.md#module-wads.install_system_deps) | Install system dependencies from [tool.wads.ops.\*] sections in pyproject.toml.                                                  |
| [`licence_check`](_autosummary/wads.licence_check.html.md#module-wads.licence_check)             | Audit the licence perimeter of a package's installed dependency closure.                                                         |
| [`licensing`](_autosummary/wads.licensing.html.md#module-wads.licensing)                     | Licensing                                                                                                                        |
| [`migration`](_autosummary/wads.migration.html.md#module-wads.migration)                     | Migration tools for converting old setuptools/CI configurations to modern formats.                                               |
| [`native_build`](_autosummary/wads.native_build.html.md#module-wads.native_build)               | Native (compiled-extension) builds: which repos get one, for which targets.                                                      |
| [`npm_config`](_autosummary/wads.npm_config.html.md#module-wads.npm_config)                   | Read NPM CI configuration from a `package.json` `wads.ci` block.                                                                 |
| [`npm_sitting`](_autosummary/wads.npm_sitting.html.md#module-wads.npm_sitting)                 | `wads npm-sitting PLAN`: everything npm wants the owner's hands for, in one sitting.                                             |
| [`npm_trust`](_autosummary/wads.npm_trust.html.md#module-wads.npm_trust)                     | `wads npm-trust`: find a repo's npm publishers and attach Trusted Publishers.                                                    |
| [`pack`](_autosummary/wads.pack.html.md#module-wads.pack)                               | Utils to package and publish.                                                                                                    |
| [`populate`](_autosummary/wads.populate.html.md#module-wads.populate)                       | Populate a package directory with useful packaging files.                                                                        |
| [`private_repo_ci`](_autosummary/wads.private_repo_ci.html.md#module-wads.private_repo_ci)         | How CI runs in the private repositories `setup_project` creates: a user setting.                                                 |
| [`profiles`](_autosummary/wads.profiles.html.md#module-wads.profiles)                       | Declarative generation *profiles* and *overlays* built on the engine.                                                            |
| [`project_setup`](_autosummary/wads.project_setup.html.md#module-wads.project_setup)             | Project setup utilities: name checking, GitHub operations, and orchestration.                                                    |
| [`repo_audit`](_autosummary/wads.repo_audit.html.md#module-wads.repo_audit)                   | Read-only health audit of a (wads-managed) Python repo.                                                                          |
| [`repo_visibility`](_autosummary/wads.repo_visibility.html.md#module-wads.repo_visibility)         | Who can read the repository a GitHub Actions run belongs to: public, private or unknown.                                         |
| [`scripts`](_autosummary/wads.scripts.html.md#module-wads.scripts)                         | CI and automation scripts for wads.                                                                                              |
| [`secrets_cli`](_autosummary/wads.secrets_cli.html.md#module-wads.secrets_cli)                 | `wads-secrets` — manage the CI secrets/env vars of a wads-managed repo.                                                          |
| [`setup_utils`](_autosummary/wads.setup_utils.html.md#module-wads.setup_utils)                 | Utilities for setting up packages based on pyproject.toml configuration.                                                         |
| [`subpackages`](_autosummary/wads.subpackages.html.md#module-wads.subpackages)                 | Release a second package that lives in a subdirectory of the repo (i2mint/wads#220).                                             |
| [`templating`](_autosummary/wads.templating.html.md#module-wads.templating)                   | Declarative, template-source-driven generation engine.                                                                           |
| [`toml_util`](_autosummary/wads.toml_util.html.md#module-wads.toml_util)                     | Utilities for reading and writing pyproject.toml files.                                                                          |
| [`undeclared_imports`](_autosummary/wads.undeclared_imports.html.md#module-wads.undeclared_imports)   | Find imports a project does not declare as dependencies, and prepare its `[tool.wads.ci]`.                                       |
| [`user_dirs`](_autosummary/wads.user_dirs.html.md#module-wads.user_dirs)                     | Platform-appropriate user directories for wads configuration and data.                                                           |
| [`util`](_autosummary/wads.util.html.md#module-wads.util)                               | wads util                                                                                                                        |
| [`version_sync`](_autosummary/wads.version_sync.html.md#module-wads.version_sync)               | One version number for a Python package and its npm twin (i2mint/wads#210).                                                      |
| [`workdirs`](_autosummary/wads.workdirs.html.md#module-wads.workdirs)                       | Temporary work directories that record their owner, and a sweep for the ones left behind.                                        |


# _autosummary/wads.agents.html.md

# wads.agents

Wads AI Agents

Autonomous agents for diagnosing and fixing common development issues.

Available Agents:

- ci_debug_agent: Analyzes failed CI runs and proposes fixes
- dependency_resolver: Analyzes import errors and missing dependencies
- test_analyzer: Analyzes pytest failures and categorizes them

### Functions

| [`diagnose_ci_failure`](_autosummary/wads.agents.html.md#wads.agents.diagnose_ci_failure)(repo[, run_id])       | Diagnose a CI failure.                            |
|--------------------------------------------------------------------------------------------|---------------------------------------------------|
| [`analyze_dependencies`](_autosummary/wads.agents.html.md#wads.agents.analyze_dependencies)(project_path[, ...]) | Analyze project dependencies and identify issues. |
| [`parse_pytest_output`](_autosummary/wads.agents.html.md#wads.agents.parse_pytest_output)(output)               | Parse pytest output and analyze failures.         |

### Classes

| [`CIDiagnosis`](_autosummary/wads.agents.html.md#wads.agents.CIDiagnosis)(failures, missing_system_deps, ...)   | Result of CI failure diagnosis.                 |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------|
| [`TestFailure`](_autosummary/wads.agents.html.md#wads.agents.TestFailure)(test_name, error_type, ...[, ...])    | Represents a single test failure.               |
| [`DependencyReport`](_autosummary/wads.agents.html.md#wads.agents.DependencyReport)(missing_packages, ...)           | Result of dependency analysis.                  |
| [`DependencyIssue`](_autosummary/wads.agents.html.md#wads.agents.DependencyIssue)(package_name, import_statement)   | Represents a missing or problematic dependency. |
| [`TestAnalysisReport`](_autosummary/wads.agents.html.md#wads.agents.TestAnalysisReport)(total_failures, ...)           | Result of test failure analysis.                |
| [`TestFailurePattern`](_autosummary/wads.agents.html.md#wads.agents.TestFailurePattern)(pattern_type, count, ...)      | Represents a pattern of test failures.          |

### *class* wads.agents.CIDiagnosis(failures, missing_system_deps, missing_python_deps, config_issues, proposed_fixes, confidence, warnings=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Result of CI failure diagnosis.

### *class* wads.agents.DependencyIssue(package_name, import_statement, file_path=None, line_number=None, suggested_package=None, error_message=None, is_installed=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Represents a missing or problematic dependency.

### *class* wads.agents.DependencyReport(missing_packages, unused_packages, version_conflicts, recommendations)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Result of dependency analysis.

### *class* wads.agents.TestAnalysisReport(total_failures, total_errors, failure_patterns, flaky_tests, slow_tests, recommendations)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Result of test failure analysis.

### *class* wads.agents.TestFailure(test_name, error_type, error_message, traceback, file_path=None, line_number=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Represents a single test failure.

### *class* wads.agents.TestFailurePattern(pattern_type, count, examples, suggested_fix, severity)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Represents a pattern of test failures.

### wads.agents.analyze_dependencies(project_path, error_logs=None, check_unused=True)

Analyze project dependencies and identify issues.

* **Parameters:**
  * **project_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to project directory
  * **error_logs** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Optional error logs to parse
  * **check_unused** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to check for unused dependencies
* **Return type:**
  [`DependencyReport`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.DependencyReport)
* **Returns:**
  DependencyReport with analysis results

### wads.agents.diagnose_ci_failure(repo, run_id=None)

Diagnose a CI failure.

* **Parameters:**
  * **repo** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Repository in format ‘owner/name’
  * **run_id** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]) – Specific run ID, or None for latest failed run
* **Return type:**
  [`CIDiagnosis`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.CIDiagnosis)
* **Returns:**
  CIDiagnosis with analysis results

### wads.agents.parse_pytest_output(output)

Parse pytest output and analyze failures.

* **Parameters:**
  **output** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Pytest output text
* **Return type:**
  [`TestAnalysisReport`](_autosummary/wads.agents.test_analyzer.html.md#wads.agents.test_analyzer.TestAnalysisReport)
* **Returns:**
  TestAnalysisReport with analysis

### Modules

| [`ci_debug_agent`](_autosummary/wads.agents.ci_debug_agent.html.md#module-wads.agents.ci_debug_agent)           | CI Debugging Agent for Wads   |
|-------------------------------------------------------------------------------------------------------------|-------------------------------|
| [`dependency_resolver`](_autosummary/wads.agents.dependency_resolver.html.md#module-wads.agents.dependency_resolver) | Dependency Resolver Agent     |
| [`test_analyzer`](_autosummary/wads.agents.test_analyzer.html.md#module-wads.agents.test_analyzer)             | Test Failure Analyzer Agent   |


# _autosummary/wads.agents.ci_debug_agent.html.md

# wads.agents.ci_debug_agent

CI Debugging Agent for Wads

This agent analyzes failed CI runs, diagnoses issues, and proposes fixes.
It can:

- Fetch GitHub Actions logs via API
- Parse test failures and error messages
- Analyze code context
- Diagnose root causes (missing deps, config issues, code bugs)
- Propose fixes (install commands, code changes, config updates)

Usage:

```default
python -m wads.ci_debug_agent <repo> [--run-id RUN_ID] [--fix]
```

### Functions

| [`diagnose_ci_failure`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.diagnose_ci_failure)(repo[, run_id])             | Diagnose a CI failure.                                    |
|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------|
| [`diagnose_missing_python_deps`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.diagnose_missing_python_deps)(failures)          | Identify missing Python dependencies from import errors.  |
| [`diagnose_missing_system_deps`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.diagnose_missing_system_deps)(failures, logs)    | Identify missing system dependencies from error messages. |
| [`fetch_workflow_logs`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.fetch_workflow_logs)(repo, run_id)               | Fetch logs for a specific workflow run.                   |
| [`fetch_workflow_runs`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.fetch_workflow_runs)(repo[, limit])              | Fetch recent workflow runs for a repository.              |
| [`generate_fix_instructions`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.generate_fix_instructions)(diagnosis, repo_path) | Generate detailed fix instructions.                       |
| [`get_github_token`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.get_github_token)()                              | Get GitHub token from environment.                        |
| [`main`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.main)()                                          | CLI entry point for wads CI debug agent.                  |
| [`parse_ci_warnings`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.parse_ci_warnings)(logs)                         | Parse CI warnings from logs that may indicate issues.     |
| [`parse_pytest_failures`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.parse_pytest_failures)(logs)                     | Parse pytest failures and collection errors from CI logs. |
| [`print_diagnosis`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.print_diagnosis)(diagnosis)                      | Print formatted diagnosis report.                         |

### Classes

| [`CIDiagnosis`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.CIDiagnosis)(failures, missing_system_deps, ...)   | Result of CI failure diagnosis.   |
|----------------------------------------------------------------------------------------------------|-----------------------------------|
| [`TestFailure`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.TestFailure)(test_name, error_type, ...[, ...])    | Represents a single test failure. |

### *class* wads.agents.ci_debug_agent.CIDiagnosis(failures, missing_system_deps, missing_python_deps, config_issues, proposed_fixes, confidence, warnings=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Result of CI failure diagnosis.

### *class* wads.agents.ci_debug_agent.TestFailure(test_name, error_type, error_message, traceback, file_path=None, line_number=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Represents a single test failure.

### wads.agents.ci_debug_agent.diagnose_ci_failure(repo, run_id=None)

Diagnose a CI failure.

* **Parameters:**
  * **repo** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Repository in format ‘owner/name’
  * **run_id** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]) – Specific run ID, or None for latest failed run
* **Return type:**
  [`CIDiagnosis`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.CIDiagnosis)
* **Returns:**
  CIDiagnosis with analysis results

### wads.agents.ci_debug_agent.diagnose_missing_python_deps(failures)

Identify missing Python dependencies from import errors.

* **Parameters:**
  **failures** ([`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`TestFailure`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.TestFailure)]) – List of test failures
* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  List of likely missing Python packages

### wads.agents.ci_debug_agent.diagnose_missing_system_deps(failures, logs)

Identify missing system dependencies from error messages.

* **Parameters:**
  * **failures** ([`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`TestFailure`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.TestFailure)]) – List of test failures
  * **logs** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Full CI logs
* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  List of likely missing system dependencies

### wads.agents.ci_debug_agent.fetch_workflow_logs(repo, run_id)

Fetch logs for a specific workflow run.

* **Parameters:**
  * **repo** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Repository in format ‘owner/name’
  * **run_id** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Workflow run ID
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  Log content as string

### wads.agents.ci_debug_agent.fetch_workflow_runs(repo, limit=5)

Fetch recent workflow runs for a repository.

* **Parameters:**
  * **repo** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Repository in format ‘owner/name’
  * **limit** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Number of runs to fetch
* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)]
* **Returns:**
  List of workflow run dictionaries

### wads.agents.ci_debug_agent.generate_fix_instructions(diagnosis, repo_path)

Generate detailed fix instructions.

* **Parameters:**
  * **diagnosis** ([`CIDiagnosis`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.CIDiagnosis)) – CIDiagnosis result
  * **repo_path** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Local path to repository
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  Formatted fix instructions

### wads.agents.ci_debug_agent.get_github_token()

Get GitHub token from environment.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.agents.ci_debug_agent.main()

CLI entry point for wads CI debug agent.

### wads.agents.ci_debug_agent.parse_ci_warnings(logs)

Parse CI warnings from logs that may indicate issues.

* **Parameters:**
  **logs** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Full CI logs
* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  List of warning messages

### wads.agents.ci_debug_agent.parse_pytest_failures(logs)

Parse pytest failures and collection errors from CI logs.

* **Parameters:**
  **logs** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – CI log content
* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`TestFailure`](_autosummary/wads.agents.ci_debug_agent.html.md#wads.agents.ci_debug_agent.TestFailure)]
* **Returns:**
  List of TestFailure objects

### wads.agents.ci_debug_agent.print_diagnosis(diagnosis)

Print formatted diagnosis report.


# _autosummary/wads.agents.dependency_resolver.html.md

# wads.agents.dependency_resolver

Dependency Resolver Agent

Automatically analyzes import errors, missing dependencies, and suggests fixes.
Can scan local code, analyze error messages, and propose dependency additions.

### Functions

| [`analyze_dependencies`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.analyze_dependencies)(project_path[, ...])   | Analyze project dependencies and identify issues.     |
|----------------------------------------------------------------------------------------------|-------------------------------------------------------|
| [`extract_imports_from_file`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.extract_imports_from_file)(file_path)        | Extract all import statements from a Python file.     |
| [`get_installed_packages`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.get_installed_packages)()                    | Get list of installed packages using pip.             |
| [`main`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.main)()                                      | CLI entry point for dependency resolver.              |
| [`parse_error_message`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.parse_error_message)(error_msg)              | Parse error messages to extract missing dependencies. |
| [`print_report`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.print_report)(report)                        | Print formatted dependency report.                    |
| [`read_project_dependencies`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.read_project_dependencies)(pyproject_path)   | Read declared dependencies from pyproject.toml.       |
| [`resolve_package_name`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.resolve_package_name)(import_name)           | Resolve import name to package name.                  |
| [`scan_project_imports`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.scan_project_imports)(project_path[, ...])   | Scan all Python files in a project for imports.       |

### Classes

| [`DependencyIssue`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.DependencyIssue)(package_name, import_statement)   | Represents a missing or problematic dependency.   |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------|
| [`DependencyReport`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.DependencyReport)(missing_packages, ...)           | Result of dependency analysis.                    |

### *class* wads.agents.dependency_resolver.DependencyIssue(package_name, import_statement, file_path=None, line_number=None, suggested_package=None, error_message=None, is_installed=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Represents a missing or problematic dependency.

### *class* wads.agents.dependency_resolver.DependencyReport(missing_packages, unused_packages, version_conflicts, recommendations)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Result of dependency analysis.

### wads.agents.dependency_resolver.analyze_dependencies(project_path, error_logs=None, check_unused=True)

Analyze project dependencies and identify issues.

* **Parameters:**
  * **project_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to project directory
  * **error_logs** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Optional error logs to parse
  * **check_unused** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to check for unused dependencies
* **Return type:**
  [`DependencyReport`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.DependencyReport)
* **Returns:**
  DependencyReport with analysis results

### wads.agents.dependency_resolver.extract_imports_from_file(file_path)

Extract all import statements from a Python file.

* **Parameters:**
  **file_path** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to Python file
* **Return type:**
  [`Set`](https://docs.python.org/3/library/typing.html#typing.Set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  Set of imported module names

### wads.agents.dependency_resolver.get_installed_packages()

Get list of installed packages using pip.

* **Return type:**
  [`Set`](https://docs.python.org/3/library/typing.html#typing.Set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  Set of installed package names (lowercase)

### wads.agents.dependency_resolver.main()

CLI entry point for dependency resolver.

### wads.agents.dependency_resolver.parse_error_message(error_msg)

Parse error messages to extract missing dependencies.

* **Parameters:**
  **error_msg** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Error message from Python/pytest
* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`DependencyIssue`](_autosummary/wads.agents.dependency_resolver.html.md#wads.agents.dependency_resolver.DependencyIssue)]
* **Returns:**
  List of DependencyIssue objects

### wads.agents.dependency_resolver.print_report(report)

Print formatted dependency report.

### wads.agents.dependency_resolver.read_project_dependencies(pyproject_path)

Read declared dependencies from pyproject.toml.

* **Parameters:**
  **pyproject_path** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml
* **Return type:**
  [`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`Set`](https://docs.python.org/3/library/typing.html#typing.Set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`Set`](https://docs.python.org/3/library/typing.html#typing.Set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
* **Returns:**
  Tuple of (main_dependencies, dev_dependencies)

### wads.agents.dependency_resolver.resolve_package_name(import_name)

Resolve import name to package name.

* **Parameters:**
  **import_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name used in import statement
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  Likely package name for pip install

### wads.agents.dependency_resolver.scan_project_imports(project_path, exclude_patterns=None)

Scan all Python files in a project for imports.

* **Parameters:**
  * **project_path** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Root path of project
  * **exclude_patterns** ([`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Patterns to exclude (e.g., ‘tests’, ‘venv’)
* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Set`](https://docs.python.org/3/library/typing.html#typing.Set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
* **Returns:**
  Dict mapping file paths to sets of imported modules


# _autosummary/wads.agents.test_analyzer.html.md

# wads.agents.test_analyzer

Test Failure Analyzer Agent

Analyzes pytest test failures, categorizes them, and suggests fixes.
Identifies patterns in failures and provides actionable recommendations.

### Functions

| [`categorize_failure`](_autosummary/wads.agents.test_analyzer.html.md#wads.agents.test_analyzer.categorize_failure)(error_type, error_message)   | Categorize test failure type.             |
|--------------------------------------------------------------------------------------------------|-------------------------------------------|
| [`main`](_autosummary/wads.agents.test_analyzer.html.md#wads.agents.test_analyzer.main)()                                          | CLI entry point for test analyzer.        |
| [`parse_pytest_output`](_autosummary/wads.agents.test_analyzer.html.md#wads.agents.test_analyzer.parse_pytest_output)(output)                     | Parse pytest output and analyze failures. |
| [`print_report`](_autosummary/wads.agents.test_analyzer.html.md#wads.agents.test_analyzer.print_report)(report)                            | Print formatted test analysis report.     |
| [`suggest_fix`](_autosummary/wads.agents.test_analyzer.html.md#wads.agents.test_analyzer.suggest_fix)(category, error_message)            | Suggest fix based on failure category.    |

### Classes

| [`TestAnalysisReport`](_autosummary/wads.agents.test_analyzer.html.md#wads.agents.test_analyzer.TestAnalysisReport)(total_failures, ...)      | Result of test failure analysis.       |
|-----------------------------------------------------------------------------------------------|----------------------------------------|
| [`TestFailurePattern`](_autosummary/wads.agents.test_analyzer.html.md#wads.agents.test_analyzer.TestFailurePattern)(pattern_type, count, ...) | Represents a pattern of test failures. |

### *class* wads.agents.test_analyzer.TestAnalysisReport(total_failures, total_errors, failure_patterns, flaky_tests, slow_tests, recommendations)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Result of test failure analysis.

### *class* wads.agents.test_analyzer.TestFailurePattern(pattern_type, count, examples, suggested_fix, severity)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Represents a pattern of test failures.

### wads.agents.test_analyzer.categorize_failure(error_type, error_message)

Categorize test failure type.

* **Parameters:**
  * **error_type** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Type of error (AssertionError, ValueError, etc.)
  * **error_message** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Error message
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  Category string

### wads.agents.test_analyzer.main()

CLI entry point for test analyzer.

### wads.agents.test_analyzer.parse_pytest_output(output)

Parse pytest output and analyze failures.

* **Parameters:**
  **output** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Pytest output text
* **Return type:**
  [`TestAnalysisReport`](_autosummary/wads.agents.test_analyzer.html.md#wads.agents.test_analyzer.TestAnalysisReport)
* **Returns:**
  TestAnalysisReport with analysis

### wads.agents.test_analyzer.print_report(report)

Print formatted test analysis report.

### wads.agents.test_analyzer.suggest_fix(category, error_message)

Suggest fix based on failure category.

* **Parameters:**
  * **category** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Failure category
  * **error_message** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Error message
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  Suggested fix description


# _autosummary/wads.ci_config.html.md

# wads.ci_config

Utilities for reading and applying CI configuration from pyproject.toml.

This module provides the infrastructure for using pyproject.toml as the single
source of truth for CI configuration, eliminating hardcoded project-specific
settings in CI workflow files.

### Module Attributes

| [`DFLT_JOB_TIMEOUT_MINUTES`](_autosummary/wads.ci_config.html.md#wads.ci_config.DFLT_JOB_TIMEOUT_MINUTES)      | Minutes a validation job (Linux matrix, Windows) may run before GitHub kills it.                                                                                      |
|--------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_TEST_TIMEOUT_SECONDS`](_autosummary/wads.ci_config.html.md#wads.ci_config.DFLT_TEST_TIMEOUT_SECONDS)     | Seconds one test may take where `[tool.wads.ci.testing].package_doctests` is on and neither `test_timeout_seconds` nor pytest's own `timeout` setting says otherwise. |
| [`PYTEST_FILES_BEFORE_PYPROJECT`](_autosummary/wads.ci_config.html.md#wads.ci_config.PYTEST_FILES_BEFORE_PYPROJECT) | pytest reads its settings from the first of these that exists, before pyproject.toml.                                                                                 |
| [`PYTEST_FILES_AFTER_PYPROJECT`](_autosummary/wads.ci_config.html.md#wads.ci_config.PYTEST_FILES_AFTER_PYPROJECT)  |                                                                                                                                                                       |
| [`PINNED_RUN_NAME_RE`](_autosummary/wads.ci_config.html.md#wads.ci_config.PINNED_RUN_NAME_RE)            | it names a CI check and a `wads ci-local` venv directory.                                                                                                             |
| [`PINNED_PYTHON_VERSION_RE`](_autosummary/wads.ci_config.html.md#wads.ci_config.PINNED_PYTHON_VERSION_RE)      | What a pinned run's `python_version` may contain (`3.11`, `3.13t`, `pypy3.10`): it reaches `setup-python-uv`, `uv venv --python` and a check name.                    |
| [`DFLT_DEPLOY_MARKER`](_autosummary/wads.ci_config.html.md#wads.ci_config.DFLT_DEPLOY_MARKER)            | validation, then the publish / Pages jobs.                                                                                                                            |
| [`TRIGGER_LEVELS`](_autosummary/wads.ci_config.html.md#wads.ci_config.TRIGGER_LEVELS)                | The levels a manual run (or `wads ci-local --level`) can ask for.                                                                                                     |
| [`DFLT_SKIP_PUBLISH_MARKER`](_autosummary/wads.ci_config.html.md#wads.ci_config.DFLT_SKIP_PUBLISH_MARKER)      | each suppresses one side-effecting job and nothing else.                                                                                                              |
| [`IGNORED_COMMAND_KEYS`](_autosummary/wads.ci_config.html.md#wads.ci_config.IGNORED_COMMAND_KEYS)          | `[tool.wads.ci.commands]` keys the reusable workflow never runs (issue #228): `pre_test` / `post_test` run (#203); these do not.                                      |
| [`CI_TABLE_SECTIONS`](_autosummary/wads.ci_config.html.md#wads.ci_config.CI_TABLE_SECTIONS)             | `[tool.wads.ci]` sections that must be tables (the properties read them with `.get`), checked once at construction so a typo names its key (#301).                    |
| [`CI_NESTED_TABLES`](_autosummary/wads.ci_config.html.md#wads.ci_config.CI_NESTED_TABLES)              | Nested tables of those sections that the properties also read with `.get`.                                                                                            |

### Functions

| [`doctests_hidden_by_testpaths`](_autosummary/wads.ci_config.html.md#wads.ci_config.doctests_hidden_by_testpaths)(data[, repo_dir])   | Package dirs holding doctests that `[tool.pytest.ini_options].testpaths` leaves uncollected.                                                                                                                                    |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`get_ci_config_or_defaults`](_autosummary/wads.ci_config.html.md#wads.ci_config.get_ci_config_or_defaults)(pyproject_path[, ...]) | Read CI configuration from pyproject.toml, using defaults if file doesn't exist.                                                                                                                                                |
| [`ignored_commands_message`](_autosummary/wads.ci_config.html.md#wads.ci_config.ignored_commands_message)(key, commands)          | The one sentence both `read_ci_config` and `wads ci-local` say about an ignored `[tool.wads.ci.commands]` key (single line: it goes in a workflow command).                                                                     |
| [`ignored_system_dependencies_message`](_autosummary/wads.ci_config.html.md#wads.ci_config.ignored_system_dependencies_message)(deps)        | The sentence both `read_ci_config` and `wads ci-local` say about a legacy `[tool.wads.ci.testing].system_dependencies` value, as listed by `CIConfig.ignored_system_dependencies` (single line: it goes in a workflow command). |
| [`overridden_testpaths`](_autosummary/wads.ci_config.html.md#wads.ci_config.overridden_testpaths)(data[, repo_dir])           | `testpaths` entries that a path in `[tool.wads.ci.testing].pytest_args` overrides.                                                                                                                                              |
| [`pytest_arg_paths`](_autosummary/wads.ci_config.html.md#wads.ci_config.pytest_arg_paths)(data[, repo_dir])               | Normalised test paths named in `[tool.wads.ci.testing].pytest_args`.                                                                                                                                                            |
| [`read_ci_config`](_autosummary/wads.ci_config.html.md#wads.ci_config.read_ci_config)(pyproject_path)                   | Read CI configuration from pyproject.toml.                                                                                                                                                                                      |
| [`render_minimal_env_placeholders`](_autosummary/wads.ci_config.html.md#wads.ci_config.render_minimal_env_placeholders)(...)             | Render the inline template's env placeholders without a [tool.wads.ci] config: workflow-level env gets PROJECT_NAME only, and the test-job placeholders render empty (there are no declared secret-backed vars).                |
| [`subpackages_without_reusable_workflow`](_autosummary/wads.ci_config.html.md#wads.ci_config.subpackages_without_reusable_workflow)(data)      | True when `[[tool.wads.ci.packages]]` is set but no workflow can release it.                                                                                                                                                    |

### Classes

| [`CIConfig`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig)(pyproject_data[, project_name, root])   | Represents CI configuration extracted from pyproject.toml.                                                                                                         |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`PinnedTestRun`](_autosummary/wads.ci_config.html.md#wads.ci_config.PinnedTestRun)(name, requirements, ...)           | One `[[tool.wads.ci.testing.pinned]]` entry: one more test leg of the validation job, with `requirements` resolved together with the project, on `python_version`. |

### Exceptions

| [`CIConfigError`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfigError)   | A `pyproject.toml` section is malformed; the message names it.   |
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

Defaults to `"[run deploy]"`. Same rules as [`run_ci_marker`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.run_ci_marker) (subject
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
[`wads.repo_visibility`](_autosummary/wads.repo_visibility.html.md#module-wads.repo_visibility)).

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
[`publish_skip_ci_marker`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.publish_skip_ci_marker), suppresses Pages too.)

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
  [`CIConfig`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig)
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
else falls back to [`DFLT_JOB_TIMEOUT_MINUTES`](_autosummary/wads.ci_config.html.md#wads.ci_config.DFLT_JOB_TIMEOUT_MINUTES), with a warning naming the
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
[`wads.licence_check`](_autosummary/wads.licence_check.html.md#module-wads.licence_check) is useful outside CI. Only the `enabled`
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

#### *property* pinned_test_runs *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)[[PinnedTestRun](_autosummary/wads.ci_config.html.md#wads.ci_config.PinnedTestRun)]*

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
commit *subject line* contains [`publish_skip_ci_marker`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.publish_skip_ci_marker). When
False, the publish job is skipped unless the commit *subject line*
contains [`publish_marker`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.publish_marker).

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
job, in a public repository ([`release_marker()`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.release_marker)). Defaults to `"[publish]"`.

#### *property* publish_skip_ci_marker *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Commit-subject substring that suppresses publishing.

Used when publishing is enabled: a commit whose *subject line* (the
first line of its message) contains this marker skips the publish job.
Defaults to `"[skip ci]"` (which GitHub also natively recognises to
skip the whole workflow).

#### *property* publish_skip_publish_marker *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Commit-subject substring that suppresses publishing only.

Narrower than [`publish_skip_ci_marker`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.publish_skip_ci_marker): a commit whose *subject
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
(`"public"`, `"private"` or `"unknown"`; see [`wads.repo_visibility`](_autosummary/wads.repo_visibility.html.md#module-wads.repo_visibility)).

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

[`publish_marker`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.publish_marker) in a public repository; None, no marker, in any other:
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
[`DFLT_TEST_TIMEOUT_SECONDS`](_autosummary/wads.ci_config.html.md#wads.ci_config.DFLT_TEST_TIMEOUT_SECONDS).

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
[`run_ci_marker`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.run_ci_marker), or on a manual `workflow_dispatch`.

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
[`TEST_EXTRA_NAMES`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.TEST_EXTRA_NAMES) whose packages go beyond
[`CI_PROVIDED_PACKAGES`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.CI_PROVIDED_PACKAGES) is silently missing from the test job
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
  [`PinnedTestRun`](_autosummary/wads.ci_config.html.md#wads.ci_config.PinnedTestRun)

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
  [`CIConfig`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig)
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
  [`CIConfig`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig)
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


# _autosummary/wads.ci_local.html.md

# wads.ci_local

Do locally what the wads CI would have done: the same `[tool.wads.ci]`, no Actions minutes.

`wads ci-local` reads the repo’s `pyproject.toml` through [`wads.ci_config.CIConfig`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig),
the object the reusable workflow’s setup job reads, and runs in order:

1. **lint**: `ruff format --check` (reported, never fatal: CI reformats in place and moves
   on), then `ruff check <project>`, both through `uvx` so the repo’s own `[tool.ruff]`
   applies exactly as in CI. Black and mypy too, when enabled.
2. **tests**: for each `python_versions` entry, a fresh `uv` venv in a temporary
   directory, `uv pip install -e .[extras]`, then pytest with the arguments
   `actions/run-tests-uv` builds (coverage, `--doctest-modules` and its option flags,
   one `--ignore` per excluded path, then `pytest_args`). Then one more such leg per
   `[[tool.wads.ci.testing.pinned]]` entry, the project and its pins installed in one
   resolve and checked with `uv pip check`, as the validation job’s pinned legs do.
3. **npm components** (polyglot repos only): for each `.github/workflows` stub that
   calls a wads `npm-ci*.yml` reusable workflow ([`wads.npm_config.npm_components()`](_autosummary/wads.npm_config.html.md#wads.npm_config.npm_components)),
   what that workflow’s validate job runs in its `package-dir`
   ([`wads.npm_config.npm_validate_commands()`](_autosummary/wads.npm_config.html.md#wads.npm_config.npm_validate_commands)): the install (`npm ci` with a
   lockfile, else `npm install`; `pnpm install`, frozen with a lockfile), then
   `lintCommand`, `testCommand` and `buildCommand`, each through `bash -e -c` as
   a `run:` step. They run in a copy of the repo’s files git does not ignore, inside the
   temporary directory, so the tree (`node_modules`, a new lockfile) is never touched;
   the commands are read from that copy, as CI reads its checkout. The copy has no
   `.git`, so an npm script that calls git sees no repository there. A
   missing tool (bash, node, the package manager) fails the step with an install hint;
   `npm=False` (`--no-npm`) leaves the npm half out. Not run with `publish=True`:
   CI’s PyPI publish does not wait on the npm workflow either.
4. **build**: `uv build` into the temporary directory, never the repo’s `dist/`, so a
   stale artifact can never be uploaded.

With `publish=True` it does what the publish job does in place of the plain build:
format in place, bump the version with `isee` (as CI does), build, `uv publish`,
commit, tag and push. Before any of that it refuses on a dirty tree, a branch other than
the default, a branch behind its remote, or missing PyPI credentials, and on a native
(maturin) root package, whose wheels for the other platforms only CI builds (unless
`[tool.wads.ci.build] native = false` opts out of that path). It releases the
root package alone, and says so when the repo has `[[tool.wads.ci.packages]]`.

Known differences from CI: the developer’s environment passes through to the commands
(minus PyPI credentials, which only the upload step sees, and minus what the dev shell has
and hosted CI does not: install pins such as `UV_CONSTRAINT`, and `PYTHONSAFEPATH`,
`PYTHONPATH`, `PYTHONHOME`, `PYTHONOPTIMIZE`; each leg’s tests run with its venv
activated, as CI’s are), where CI exports only the
variables `[tool.wads.ci.env]` declares; `[tool.wads.ops.*]` system packages are not
installed; lint runs on the tree as it is, where CI formats first; and an npm component
runs once, on the local node, where CI runs once per `nodeVersions` entry; and a
`post_test` command is skipped when the tests fail, where CI runs it regardless.

Each run works in a fresh `wads-ci-local-*` temporary directory that records its owner’s
PID ([`wads.workdirs`](_autosummary/wads.workdirs.html.md#module-wads.workdirs)), and gives pytest a private `--basetemp` inside it, so
concurrent runs never delete each other’s basetemp and the workdir’s removal takes the
basetemp with it. Before starting, a run removes the workdirs killed runs left behind
(older than a few hours, owner no longer running) and refuses, with a plain message, when
the temp filesystem lacks the space or the inodes for one venv per tested Python, rather
than failing partway with `No space left on device` (issue #159).

Every command goes through one `runner` seam. The default runs subprocesses; tests pass
a fake. The default also refuses upload and push steps while pytest is running, so no test
can ever spend or publish.

```pycon
>>> steps = plan_ci_local(".", config=CIConfig({"project": {"name": "pkg"}}))
>>> [s.name for s in steps][:3]
['format check (ruff)', 'lint (ruff)', 'python 3.10: venv']
```

### Module Attributes

| [`HOST_ONLY_VARS`](_autosummary/wads.ci_local.html.md#wads.ci_local.HOST_ONLY_VARS)            | Everything of the dev shell hosted CI does not have; every step runs without it, by default (`run_ci_local(host_only_vars=())` keeps it all).   |
|----------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------|
| [`WORKDIR_PREFIX`](_autosummary/wads.ci_local.html.md#wads.ci_local.WORKDIR_PREFIX)            | Prefix of the temporary work directory each run makes (and sweeps when left behind).                                                            |
| [`WORKDIR_BYTES_PER_PYTHON`](_autosummary/wads.ci_local.html.md#wads.ci_local.WORKDIR_BYTES_PER_PYTHON)  | one venv with the project's deps installed (0.5-0.7 GB for a mid-size package), plus headroom.                                                  |
| [`WORKDIR_INODES_PER_PYTHON`](_autosummary/wads.ci_local.html.md#wads.ci_local.WORKDIR_INODES_PER_PYTHON) | a workdir held ~22k and a pytest basetemp up to ~82k on a real tmpfs that ran out of inodes, not bytes (issue #159).                            |
| [`NPM_COMMAND_SHELL`](_autosummary/wads.ci_local.html.md#wads.ci_local.NPM_COMMAND_SHELL)         | as the npm workflows' `run:` steps, which set no `shell:`, so Actions runs them with `bash -e {0}` (no pipefail).                               |
| [`GIT_LS_FILES`](_autosummary/wads.ci_local.html.md#wads.ci_local.GIT_LS_FILES)              | tracked, plus untracked but not ignored.                                                                                                        |
| [`NPM_COPY_IGNORE`](_autosummary/wads.ci_local.html.md#wads.ci_local.NPM_COPY_IGNORE)           | Never copied for the npm half, even when git does not ignore them.                                                                              |
| [`NPM_STEP_KINDS`](_autosummary/wads.ci_local.html.md#wads.ci_local.NPM_STEP_KINDS)            | The npm validate job's commands, in order (fields of `NpmValidateCommands`).                                                                    |

### Functions

| [`ci_local`](_autosummary/wads.ci_local.html.md#wads.ci_local.ci_local)([repo, publish, dry_run, level, no_npm])   | Do locally what wads CI would have done, from the repo's [tool.wads.ci] config.                                               |
|------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------|
| [`plan_ci_local`](_autosummary/wads.ci_local.html.md#wads.ci_local.plan_ci_local)([repo, publish, config, ...])         | Everything `wads ci-local` would run for `repo`, in order, without running it.                                                |
| [`pytest_argv`](_autosummary/wads.ci_local.html.md#wads.ci_local.pytest_argv)(config, \*[, repo, pytest_args])        | The pytest arguments `actions/run-tests-uv` builds, in its order.                                                             |
| [`render_plan`](_autosummary/wads.ci_local.html.md#wads.ci_local.render_plan)(steps)                                  | The plan as numbered lines, flagging non-blocking and side-effecting steps.                                                   |
| [`resolve_pypi_token`](_autosummary/wads.ci_local.html.md#wads.ci_local.resolve_pypi_token)(\*[, environ, pypirc])           | Find a PyPI API token, most specific source first.                                                                            |
| [`run_ci_local`](_autosummary/wads.ci_local.html.md#wads.ci_local.run_ci_local)([repo, publish, config, ...])          | Run [`plan_ci_local()`](_autosummary/wads.ci_local.html.md#wads.ci_local.plan_ci_local)'s steps, stop at the first blocking failure, and report. |
| [`steps_env`](_autosummary/wads.ci_local.html.md#wads.ci_local.steps_env)(source_env, \*[, defaults, withheld])     | The environment the steps run in, and the names of `source_env` it left out.                                                  |
| [`subprocess_runner`](_autosummary/wads.ci_local.html.md#wads.ci_local.subprocess_runner)(argv, \*, cwd, env[, ...])        | The default runner: really run `argv`, streaming its output.                                                                  |
| [`tool_problems`](_autosummary/wads.ci_local.html.md#wads.ci_local.tool_problems)(tools, env, \*[, platform, which])    | Why `tools` cannot run with `env`'s `PATH` (the steps' own), with hints.                                                      |
| [`uv_build_args`](_autosummary/wads.ci_local.html.md#wads.ci_local.uv_build_args)(\*[, sdist, wheel])                   | `uv build` selection flags for `[tool.wads.ci.build]`.                                                                        |
| [`venv_python`](_autosummary/wads.ci_local.html.md#wads.ci_local.venv_python)(venv, \*[, platform])                   | Path of the interpreter inside a venv directory.                                                                              |

### Classes

| [`CILocalReport`](_autosummary/wads.ci_local.html.md#wads.ci_local.CILocalReport)(project, publish, ...[, ...])   | The outcome of a `wads ci-local` run, rendered the way CI would summarise it.   |
|------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`RunResult`](_autosummary/wads.ci_local.html.md#wads.ci_local.RunResult)(returncode[, stdout])               | What a runner reports back: the exit code, and stdout when it was captured.     |
| [`Step`](_autosummary/wads.ci_local.html.md#wads.ci_local.Step)(name[, argv, check, description, ...])   | One thing CI would do: a command (`argv`) or an in-process `check`.             |

### *class* wads.ci_local.CILocalReport(project, publish, trigger_mode, python_versions, outcomes=list(), notes=list(), values=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The outcome of a `wads ci-local` run, rendered the way CI would summarise it.

#### *property* failure *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[Step](_autosummary/wads.ci_local.html.md#wads.ci_local.Step)]*

The blocking step that failed, if any.

### wads.ci_local.GIT_LS_FILES *= ('git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard')*

tracked, plus untracked but not ignored.

* **Type:**
  Lists the files to copy for the npm half

### wads.ci_local.HOST_ONLY_VARS *= ('UV_CONSTRAINT', 'UV_BUILD_CONSTRAINT', 'UV_OVERRIDE', 'PIP_CONSTRAINT', 'PYTHONSAFEPATH', 'PYTHONPATH', 'PYTHONHOME', 'PYTHONOPTIMIZE')*

Everything of the dev shell hosted CI does not have; every step runs without it, by
default (`run_ci_local(host_only_vars=())` keeps it all).

### wads.ci_local.NPM_COMMAND_SHELL *= ('bash', '-e', '-c')*

as the npm workflows’ `run:` steps, which set
no `shell:`, so Actions runs them with `bash -e {0}` (no pipefail).

* **Type:**
  How an npm component’s commands run

### wads.ci_local.NPM_COPY_IGNORE *= ('.git', 'node_modules')*

Never copied for the npm half, even when git does not ignore them.

### wads.ci_local.NPM_STEP_KINDS *= ('install', 'lint', 'test', 'build')*

The npm validate job’s commands, in order (fields of `NpmValidateCommands`).

### *class* wads.ci_local.RunResult(returncode, stdout='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a runner reports back: the exit code, and stdout when it was captured.

### *class* wads.ci_local.Step(name, argv=(), check=None, description='', blocking=True, side_effect='', capture='', env=(), cwd='', requires=(), guard=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One thing CI would do: a command (`argv`) or an in-process `check`.

`argv` and `env` values may hold `<<workdir>>`, `<<version>>`,
`<<default_branch>>`, `<<pypi_token>>` or `<<host_path_suffix>>` (the run’s PATH
after a path separator, or nothing when it has none), filled in at run time. A non-`blocking`
failure is reported without stopping the run. `capture` names the context value that
receives the command’s last stdout line. A `check` takes the run context and returns
an error message, or `None` when it passes. `cwd` is the directory the command
runs in, relative to the repo (default: the repo); it may hold placeholders.
`requires` names tools that must be on the steps’ `PATH`: without one, the step
fails with an install hint, without running. `guard` is a check that is made just
before the step, and reported beside it: when it fails, the step does not run.

### wads.ci_local.WORKDIR_BYTES_PER_PYTHON *= 1000000000*

one venv
with the project’s deps installed (0.5-0.7 GB for a mid-size package), plus headroom.

* **Type:**
  Free space the temp filesystem needs per tested Python before a run starts

### wads.ci_local.WORKDIR_INODES_PER_PYTHON *= 100000*

a workdir held ~22k and a pytest basetemp up
to ~82k on a real tmpfs that ran out of inodes, not bytes (issue #159).

* **Type:**
  Free inodes it needs per tested Python

### wads.ci_local.WORKDIR_PREFIX *= 'wads-ci-local-'*

Prefix of the temporary work directory each run makes (and sweeps when left behind).

### wads.ci_local.ci_local(repo='.', `*`, publish=False, dry_run=False, level=None, no_npm=False)

Do locally what wads CI would have done, from the repo’s [tool.wads.ci] config.

Lint, tests (a fresh uv venv per configured Python), each npm component’s
install/lint/test/build (per npm-ci\*.yml stub; –no-npm skips them), and build. With
–publish, the
publish job instead: format, bump version, build, upload to PyPI, commit, tag and push,
refusing on a native (maturin) package, whose wheels CI builds, on a dirty tree, off
the default branch, or without PyPI credentials. With
–dry-run, print the plan and run nothing. `--level validate|deploy` names the same
choice as CI’s on-demand ladder (`deploy` is `--publish`).

### wads.ci_local.plan_ci_local(repo='.', `*`, publish=False, config=None, platform='posix', npm=True)

Everything `wads ci-local` would run for `repo`, in order, without running it.

`npm=False` leaves out the npm components’ validate steps.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Step`](_autosummary/wads.ci_local.html.md#wads.ci_local.Step)]

### wads.ci_local.pytest_argv(config, `*`, repo=None, pytest_args=None)

The pytest arguments `actions/run-tests-uv` builds, in its order.

The default `doctest_optionflags` are passed unless `repo`’s own pytest config
sets them (`repo=None`: not checked, defaults passed). `pytest_args` defaults
to the config’s (a pinned leg passes its own, issue #189).

```pycon
>>> pytest_argv(CIConfig({"project": {"name": "pkg"}}))
['--cov=pkg', '--cov-report=term-missing', '--doctest-modules',
 '-o', 'doctest_optionflags=ELLIPSIS IGNORE_EXCEPTION_DETAIL',
 '--ignore=examples', '--ignore=scrap', '-v', '--tb=short']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_local.render_plan(steps)

The plan as numbered lines, flagging non-blocking and side-effecting steps.

The header also says what [`run_ci_local()`](_autosummary/wads.ci_local.html.md#wads.ci_local.run_ci_local) does before the plan: sweep stale
workdirs and check the temp filesystem has room.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_local.resolve_pypi_token(`*`, environ=None, pypirc=None)

Find a PyPI API token, most specific source first. Returns `(token, source)`.

1. `$PYPI_PASSWORD`, the secret name CI reads;
2. `$UV_PUBLISH_TOKEN`, what `uv publish` itself reads;
3. `~/.pypirc`, section `[pypi]`: `password`, when `username` is `__token__`
   (or absent) or the password is a `pypi-` token.

Token-only, like CI. The token itself is never printed.

```pycon
>>> resolve_pypi_token(environ={"PYPI_PASSWORD": "pypi-x", "UV_PUBLISH_TOKEN": "pypi-y"})
('pypi-x', '$PYPI_PASSWORD')
>>> resolve_pypi_token(environ={}, pypirc="/nonexistent/.pypirc")
(None, '')
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_local.run_ci_local(repo='.', \*, publish=False, config=None, runner=<function subprocess_runner>, environ=None, out=None, keep_workdir=False, workdir_root=None, host_only_vars=('UV_CONSTRAINT', 'UV_BUILD_CONSTRAINT', 'UV_OVERRIDE', 'PIP_CONSTRAINT', 'PYTHONSAFEPATH', 'PYTHONPATH', 'PYTHONHOME', 'PYTHONOPTIMIZE'), npm=True)

Run [`plan_ci_local()`](_autosummary/wads.ci_local.html.md#wads.ci_local.plan_ci_local)’s steps, stop at the first blocking failure, and report.

The steps run in a fresh work directory under `workdir_root` (default: the system
temp directory), after removing the stale ones killed runs left there and checking
that the filesystem has room for this run (issue #159).

`environ` (default `os.environ`) reaches every step minus the PyPI credentials
(only the upload sees them) and minus `host_only_vars`, what the dev shell has and
hosted CI does not: install constraints (#191), `PYTHONSAFEPATH` / `PYTHONPATH`
(#194). Each leg’s tests run with its venv activated (`VIRTUAL_ENV`, its `bin`
first on `PATH`), as in CI. `npm=False` leaves out the npm components.

* **Return type:**
  [`CILocalReport`](_autosummary/wads.ci_local.html.md#wads.ci_local.CILocalReport)

### wads.ci_local.steps_env(source_env, `*`, defaults=(), withheld=('PYPI_PASSWORD', 'UV_PUBLISH_TOKEN', 'UV_PUBLISH_USERNAME', 'UV_PUBLISH_PASSWORD', 'UV_CONSTRAINT', 'UV_BUILD_CONSTRAINT', 'UV_OVERRIDE', 'PIP_CONSTRAINT', 'PYTHONSAFEPATH', 'PYTHONPATH', 'PYTHONHOME', 'PYTHONOPTIMIZE'))

The environment the steps run in, and the names of `source_env` it left out.

`source_env` minus `withheld`, then the committed `defaults`, which are
authoritative as in CI’s export-ci-env (so a withheld name a default sets is back,
and is not reported as left out).

```pycon
>>> steps_env({"HOME": "/h", "UV_CONSTRAINT": "/c.txt", "PYPI_PASSWORD": "t"})
({'HOME': '/h'}, ['PYPI_PASSWORD', 'UV_CONSTRAINT'])
>>> steps_env({"UV_CONSTRAINT": "/c.txt"}, defaults={"UV_CONSTRAINT": "/repo.txt"})
({'UV_CONSTRAINT': '/repo.txt'}, [])
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### wads.ci_local.subprocess_runner(argv, `*`, cwd, env, capture=False, side_effect='')

The default runner: really run `argv`, streaming its output.

Refuses outward side effects (upload, push) while pytest is running.

* **Return type:**
  [`RunResult`](_autosummary/wads.ci_local.html.md#wads.ci_local.RunResult)

### wads.ci_local.tool_problems(tools, env, \*, platform='posix', which=<function which>)

Why `tools` cannot run with `env`’s `PATH` (the steps’ own), with hints.

```pycon
>>> tool_problems(["bash"], {"PATH": "/x"}, which=lambda tool, path: "/bin/bash")
[]
>>> tool_problems(["pnpm"], {}, which=lambda tool, path: None)
['pnpm not on PATH: install pnpm: https://pnpm.io/installation']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_local.uv_build_args(`*`, sdist=True, wheel=True)

`uv build` selection flags for `[tool.wads.ci.build]`.

```pycon
>>> uv_build_args()
[]
>>> uv_build_args(sdist=False)
['--wheel']
>>> uv_build_args(wheel=False)
['--sdist']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_local.venv_python(venv, `*`, platform='posix')

Path of the interpreter inside a venv directory.

```pycon
>>> venv_python("v", platform="posix")
'v/bin/python'
>>> venv_python("v", platform="nt")
'v/Scripts/python.exe'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/wads.ci_secrets.html.md

# wads.ci_secrets

Canonical registry of CI secret names for wads-managed projects.

This module is the single source of truth for the *transport* layer of wads
CI secrets: what the reusable workflow (`uv-ci.yml`) declares in
`on.workflow_call.secrets` and what the caller stub passes.

## Transport: named by default, one JSON secret on request

A GitHub *reusable* workflow’s secret interface (`on.workflow_call.secrets`)
must be **static YAML** — it is parsed before any job runs and cannot be
parametrized from `pyproject.toml`. `secrets: inherit` is documented to
work only when caller and callee share an org/enterprise, so it is unusable
for personal-account repos calling an `i2mint`-owned workflow.

**Named (the default).** The workflow declares a *superset* of optional
secret names ([`DEFAULT_CI_SECRETS`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.DEFAULT_CI_SECRETS)), and each repo’s stub passes, by
name, only `PYPI_PASSWORD` plus the backing secret of each env var its
`[tool.wads.ci.env]` declares:

```default
secrets:
  PYPI_PASSWORD: ${{ secrets.PYPI_PASSWORD }}
  OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
```

The called workflow receives those secrets and nothing else, each masked by
GitHub on its own. The bundled stub template is named; `populate` and every
re-render (`wads-migrate ci-to-stub`, `ci-on-demand`, `fleet-stub`)
write a named stub, converting a JSON one, unless `--transport json` is
asked for.

A name outside the superset makes GitHub reject the workflow at parse time
with an opaque `startup_failure` (issue #63). The superset therefore grows
**additively**: adding a `required: false` name never breaks an existing
stub (removing one can). A named stub never passes an out-of-superset name: it
is left out with a note ([`named_transport_names()`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.named_transport_names), #107), and a
re-render with no explicit transport falls back to JSON for such a repo
rather than drop a real secret. A name recorded in
`[tool.wads.ci.env].variables` (`wads-secrets add NAME --variable`) is a
repository variable, needs no transport, and never triggers either.

**JSON (opt-in).** `wads-migrate ci-to-stub --transport json` passes one
statically-declared secret, `JSON_TRANSPORT_SECRET`
(`WADS_CI_SECRETS_JSON`), whose value is the caller’s whole `secrets`
context:

```default
secrets:
  WADS_CI_SECRETS_JSON: ${{ toJSON(toJSON(secrets)) }}
```

Any secret name then reaches the workflow — but so does every secret the repo
can read, org-level ones included, and serialising the whole `secrets`
context into a workflow in another repository is structurally what a
secret-exfiltration workflow looks like. GitHub’s malicious-workflow scanner
holds such runs (`action_required`, zero jobs, no log, and the REST approve
endpoint refuses them; issues #74, #88, #101). It was seen first on new
repositories and later on an existing one; switching to named made the next
push run every time. Two details of the JSON form, verified empirically
(issue #63):

* **Double encoding** (`toJSON(toJSON(...))`) makes the transported value a
  *single-line* JSON string. A multiline secret is masked per line, and the
  pretty-printed form’s `{` / `}` lines would become global masks that
  mangle every brace in the job log.
* **Re-masking**: values extracted from the blob are *not* automatically
  masked in the callee, so the `export-ci-env` action emits
  `::add-mask::` for each secret-sourced value before exporting it.

So there are two layers:

* **Transport** — named (default) or the JSON secret (opt-in), rendered into
  static YAML. Plumbing.
* **Env-assignment** — pyproject-driven, exact, per-repo: *which* transported
  secrets land in the job env, and which are required (see
  [`wads.ci_config`](_autosummary/wads.ci_config.html.md#module-wads.ci_config) and the `export-ci-env` action). Nothing is exported
  > unless declared there. The thing users tune.

Keeping the names here (Python) and *rendering* them into the YAML (with a
test pinning the YAML to this module) gives a single SSOT while respecting
GitHub’s parse-time-literal constraint.

### Module Attributes

| [`DEFAULT_CI_SECRETS`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.DEFAULT_CI_SECRETS)    | Ordered, de-duplicated superset of names a named-transport stub may pass (additive).   |
|------------------------------------------------------------------------|----------------------------------------------------------------------------------------|
| [`WORKFLOW_CALL_SECRETS`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.WORKFLOW_CALL_SECRETS) | the opt-in JSON transport secret + the superset.                                       |

### Functions

| [`is_valid_secret_name`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.is_valid_secret_name)(name)                        | Return `True` iff `name` is already a safe, valid secret name.              |
|----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`named_transport_names`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.named_transport_names)(names)                      | The `names` a named-transport stub can pass; the rest are left out, loudly. |
| [`normalize_secret_name`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.normalize_secret_name)(name)                       | Force `name` to a valid `UPPER_SNAKE` secret/env-var name.                  |
| [`render_stub_json_transport`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.render_stub_json_transport)(\*[, indent])          | Render the caller stub's JSON-transport `secrets:` line (opt-in).           |
| [`render_stub_secrets_passthrough`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.render_stub_secrets_passthrough)([names, indent])  | Render a caller stub's *named* `secrets:` pass-through block (the default). |
| [`render_workflow_call_secrets`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.render_workflow_call_secrets)([names, indent])     | Render the `on.workflow_call.secrets:` body for the reusable workflow.      |
| [`stub_transport`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.stub_transport)(stub)                              | The secrets transport of a stub's content: `"json"` or `"named"`.           |
| [`stub_with_named_transport`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.stub_with_named_transport)(stub, names)            | Rewrite a stub's secrets region to the named transport, passing `names`.    |
| [`stub_with_transport`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.stub_with_transport)(stub, \*[, transport, names]) | Rewrite a stub's secrets region to the given transport.                     |
| [`warn_names_outside_superset`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.warn_names_outside_superset)(names)                | Warn loudly for names a named-transport stub cannot legally pass.           |

### Exceptions

| [`InvalidSecretName`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.InvalidSecretName)   | Raised when a string cannot be a safe, valid secret/env-var name.   |
|----------------------------------------------------------------------|---------------------------------------------------------------------|

### wads.ci_secrets.DEFAULT_CI_SECRETS *= ('PYPI_PASSWORD', 'TEST_PYPI_PASSWORD', 'NPM_TOKEN', 'CARGO_REGISTRY_TOKEN', 'SSH_PRIVATE_KEY', 'CODECOV_TOKEN', 'DOCKERHUB_USERNAME', 'DOCKERHUB_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'DEEPSEEK_API_KEY', 'OPENROUTER_API_KEY', 'GROQ_API_KEY', 'MISTRAL_API_KEY', 'COHERE_API_KEY', 'PERPLEXITY_API_KEY', 'REPLICATE_API_TOKEN', 'TOGETHER_API_KEY', 'XAI_API_KEY', 'FAL_KEY', 'AZURE_OPENAI_API_KEY', 'AZURE_OPENAI_ENDPOINT', 'TAVILY_API_KEY', 'COMPOSIO_API_KEY', 'SKILLSDIRECTORY_API_KEY', 'NEWSDATA_API_KEY', 'LANGSMITH_API_KEY', 'HF_TOKEN', 'HF_WRITE_TOKEN', 'HUGGINGFACE_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY', 'WANDB_API_KEY', 'PINECONE_API_KEY', 'ELEVEN_API_KEY', 'ELEVENLABS_API_KEY', 'SUNO_API_KEY', 'SPOTIFY_API_CLIENT_ID', 'SPOTIFY_API_CLIENT_SECRET', 'SPOTIPY_CLIENT_ID', 'SPOTIPY_CLIENT_SECRET', 'ALPACA_API_KEY', 'ALPACA_SECRET_KEY', 'APCA_API_KEY_ID', 'APCA_API_SECRET_KEY', 'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN', 'GCP_SA_KEY', 'GOOGLE_APPLICATION_CREDENTIALS_JSON', 'SLACK_BOT_TOKEN', 'SLACK_WEBHOOK_URL', 'DISCORD_WEBHOOK_URL', 'TELEGRAM_BOT_TOKEN', 'TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'SENDGRID_API_KEY', 'STRIPE_SECRET_KEY', 'DATABASE_URL', 'MONGODB_URI', 'REDIS_URL')*

Ordered, de-duplicated superset of names a named-transport stub may pass (additive).

### *exception* wads.ci_secrets.InvalidSecretName

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

Raised when a string cannot be a safe, valid secret/env-var name.

### wads.ci_secrets.WORKFLOW_CALL_SECRETS *= ('WADS_CI_SECRETS_JSON', 'PYPI_PASSWORD', 'TEST_PYPI_PASSWORD', 'NPM_TOKEN', 'CARGO_REGISTRY_TOKEN', 'SSH_PRIVATE_KEY', 'CODECOV_TOKEN', 'DOCKERHUB_USERNAME', 'DOCKERHUB_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'DEEPSEEK_API_KEY', 'OPENROUTER_API_KEY', 'GROQ_API_KEY', 'MISTRAL_API_KEY', 'COHERE_API_KEY', 'PERPLEXITY_API_KEY', 'REPLICATE_API_TOKEN', 'TOGETHER_API_KEY', 'XAI_API_KEY', 'FAL_KEY', 'AZURE_OPENAI_API_KEY', 'AZURE_OPENAI_ENDPOINT', 'TAVILY_API_KEY', 'COMPOSIO_API_KEY', 'SKILLSDIRECTORY_API_KEY', 'NEWSDATA_API_KEY', 'LANGSMITH_API_KEY', 'HF_TOKEN', 'HF_WRITE_TOKEN', 'HUGGINGFACE_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY', 'WANDB_API_KEY', 'PINECONE_API_KEY', 'ELEVEN_API_KEY', 'ELEVENLABS_API_KEY', 'SUNO_API_KEY', 'SPOTIFY_API_CLIENT_ID', 'SPOTIFY_API_CLIENT_SECRET', 'SPOTIPY_CLIENT_ID', 'SPOTIPY_CLIENT_SECRET', 'ALPACA_API_KEY', 'ALPACA_SECRET_KEY', 'APCA_API_KEY_ID', 'APCA_API_SECRET_KEY', 'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN', 'GCP_SA_KEY', 'GOOGLE_APPLICATION_CREDENTIALS_JSON', 'SLACK_BOT_TOKEN', 'SLACK_WEBHOOK_URL', 'DISCORD_WEBHOOK_URL', 'TELEGRAM_BOT_TOKEN', 'TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'SENDGRID_API_KEY', 'STRIPE_SECRET_KEY', 'DATABASE_URL', 'MONGODB_URI', 'REDIS_URL')*

the opt-in JSON transport secret + the superset.

* **Type:**
  Every secret `uv-ci.yml` declares

### wads.ci_secrets.is_valid_secret_name(name)

Return `True` iff `name` is already a safe, valid secret name.

```pycon
>>> is_valid_secret_name("OPENAI_API_KEY")
True
>>> is_valid_secret_name("my-key")
False
>>> is_valid_secret_name("GITHUB_TOKEN")
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.ci_secrets.named_transport_names(names)

The `names` a named-transport stub can pass; the rest are left out, loudly.

A named stub may only pass names in the superset
([`DEFAULT_CI_SECRETS`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.DEFAULT_CI_SECRETS)): one more line and GitHub rejects the whole
workflow at parse time (issue #63). So a name outside it is *left out* of
the stub rather than written there. It can then reach CI only as a
repository variable (declared env vars fall back to `vars`). A note on
stderr lists what was left out and how to pass it (#107). Names recorded
in `[tool.wads.ci.env].variables` never get here: they are not secrets.
Order-preserving.

```pycon
>>> named_transport_names(["PYPI_PASSWORD", "HF_TOKEN"])
['PYPI_PASSWORD', 'HF_TOKEN']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.ci_secrets.normalize_secret_name(name)

Force `name` to a valid `UPPER_SNAKE` secret/env-var name.

Hyphens, dots and spaces become underscores; the result is upper-cased.
Inputs that look like a *value* rather than a *name* are rejected, to guard
against accidentally committing a secret value.

```pycon
>>> normalize_secret_name("my-api.key")
'MY_API_KEY'
>>> normalize_secret_name("OPENAI_API_KEY")
'OPENAI_API_KEY'
>>> normalize_secret_name("  hf token  ")
'HF_TOKEN'
```

Rejects value-looking and reserved inputs:

```pycon
>>> normalize_secret_name("sk-proj-aBc/123+xyz=")
Traceback (most recent call last):
InvalidSecretName: ...
>>> normalize_secret_name("GITHUB_TOKEN")
Traceback (most recent call last):
InvalidSecretName: ...
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_secrets.render_stub_json_transport(`*`, indent=6)

Render the caller stub’s JSON-transport `secrets:` line (opt-in).

```pycon
>>> print(render_stub_json_transport())
      WADS_CI_SECRETS_JSON: ${{ toJSON(toJSON(secrets)) }}
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_secrets.render_stub_secrets_passthrough(names=('PYPI_PASSWORD', 'TEST_PYPI_PASSWORD', 'NPM_TOKEN', 'CARGO_REGISTRY_TOKEN', 'SSH_PRIVATE_KEY', 'CODECOV_TOKEN', 'DOCKERHUB_USERNAME', 'DOCKERHUB_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'DEEPSEEK_API_KEY', 'OPENROUTER_API_KEY', 'GROQ_API_KEY', 'MISTRAL_API_KEY', 'COHERE_API_KEY', 'PERPLEXITY_API_KEY', 'REPLICATE_API_TOKEN', 'TOGETHER_API_KEY', 'XAI_API_KEY', 'FAL_KEY', 'AZURE_OPENAI_API_KEY', 'AZURE_OPENAI_ENDPOINT', 'TAVILY_API_KEY', 'COMPOSIO_API_KEY', 'SKILLSDIRECTORY_API_KEY', 'NEWSDATA_API_KEY', 'LANGSMITH_API_KEY', 'HF_TOKEN', 'HF_WRITE_TOKEN', 'HUGGINGFACE_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY', 'WANDB_API_KEY', 'PINECONE_API_KEY', 'ELEVEN_API_KEY', 'ELEVENLABS_API_KEY', 'SUNO_API_KEY', 'SPOTIFY_API_CLIENT_ID', 'SPOTIFY_API_CLIENT_SECRET', 'SPOTIPY_CLIENT_ID', 'SPOTIPY_CLIENT_SECRET', 'ALPACA_API_KEY', 'ALPACA_SECRET_KEY', 'APCA_API_KEY_ID', 'APCA_API_SECRET_KEY', 'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN', 'GCP_SA_KEY', 'GOOGLE_APPLICATION_CREDENTIALS_JSON', 'SLACK_BOT_TOKEN', 'SLACK_WEBHOOK_URL', 'DISCORD_WEBHOOK_URL', 'TELEGRAM_BOT_TOKEN', 'TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'SENDGRID_API_KEY', 'STRIPE_SECRET_KEY', 'DATABASE_URL', 'MONGODB_URI', 'REDIS_URL'), `*`, indent=6)

Render a caller stub’s *named* `secrets:` pass-through block (the default).

```pycon
>>> print(render_stub_secrets_passthrough(["PYPI_PASSWORD", "NPM_TOKEN"]))
      PYPI_PASSWORD: ${{ secrets.PYPI_PASSWORD }}
      NPM_TOKEN: ${{ secrets.NPM_TOKEN }}
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_secrets.render_workflow_call_secrets(names=('WADS_CI_SECRETS_JSON', 'PYPI_PASSWORD', 'TEST_PYPI_PASSWORD', 'NPM_TOKEN', 'CARGO_REGISTRY_TOKEN', 'SSH_PRIVATE_KEY', 'CODECOV_TOKEN', 'DOCKERHUB_USERNAME', 'DOCKERHUB_TOKEN', 'OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'GEMINI_API_KEY', 'GOOGLE_API_KEY', 'DEEPSEEK_API_KEY', 'OPENROUTER_API_KEY', 'GROQ_API_KEY', 'MISTRAL_API_KEY', 'COHERE_API_KEY', 'PERPLEXITY_API_KEY', 'REPLICATE_API_TOKEN', 'TOGETHER_API_KEY', 'XAI_API_KEY', 'FAL_KEY', 'AZURE_OPENAI_API_KEY', 'AZURE_OPENAI_ENDPOINT', 'TAVILY_API_KEY', 'COMPOSIO_API_KEY', 'SKILLSDIRECTORY_API_KEY', 'NEWSDATA_API_KEY', 'LANGSMITH_API_KEY', 'HF_TOKEN', 'HF_WRITE_TOKEN', 'HUGGINGFACE_TOKEN', 'KAGGLE_USERNAME', 'KAGGLE_KEY', 'WANDB_API_KEY', 'PINECONE_API_KEY', 'ELEVEN_API_KEY', 'ELEVENLABS_API_KEY', 'SUNO_API_KEY', 'SPOTIFY_API_CLIENT_ID', 'SPOTIFY_API_CLIENT_SECRET', 'SPOTIPY_CLIENT_ID', 'SPOTIPY_CLIENT_SECRET', 'ALPACA_API_KEY', 'ALPACA_SECRET_KEY', 'APCA_API_KEY_ID', 'APCA_API_SECRET_KEY', 'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY', 'AWS_SESSION_TOKEN', 'GCP_SA_KEY', 'GOOGLE_APPLICATION_CREDENTIALS_JSON', 'SLACK_BOT_TOKEN', 'SLACK_WEBHOOK_URL', 'DISCORD_WEBHOOK_URL', 'TELEGRAM_BOT_TOKEN', 'TWILIO_ACCOUNT_SID', 'TWILIO_AUTH_TOKEN', 'SENDGRID_API_KEY', 'STRIPE_SECRET_KEY', 'DATABASE_URL', 'MONGODB_URI', 'REDIS_URL'), `*`, indent=4)

Render the `on.workflow_call.secrets:` body for the reusable workflow.

Every secret is declared `required: false` — the publish job enforces
`PYPI_PASSWORD` at run time with a clear message, and the export action
enforces any repo-declared `required_envvars`.

```pycon
>>> print(render_workflow_call_secrets(["PYPI_PASSWORD", "OPENAI_API_KEY"]))
    PYPI_PASSWORD:
      required: false
    OPENAI_API_KEY:
      required: false
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_secrets.stub_transport(stub)

The secrets transport of a stub’s content: `"json"` or `"named"`.

```pycon
>>> stub_transport("    secrets:\n" + render_stub_json_transport() + "\n")
'json'
>>> stub_transport("    secrets:\n      PYPI_PASSWORD: ${{ secrets.PYPI_PASSWORD }}\n")
'named'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_secrets.stub_with_named_transport(stub, names)

Rewrite a stub’s secrets region to the named transport, passing `names`.

```pycon
>>> stub = "jobs:\n  ci:\n    secrets:\n" + render_stub_json_transport() + "\n"
>>> stub_with_named_transport(stub, ["PYPI_PASSWORD"]).endswith(
...     "      PYPI_PASSWORD: ${{ secrets.PYPI_PASSWORD }}\n")
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_secrets.stub_with_transport(stub, `*`, transport='named', names=('PYPI_PASSWORD',))

Rewrite a stub’s secrets region to the given transport.

Works on a stub of either transport, so it converts JSON to named, named
to JSON, and re-lists a named stub’s names; the comment lines directly
above `secrets:` are replaced too, so a stub never describes a transport
it does not use. `names` is used by the named transport only. A stub
whose `ci` job has no `secrets:` mapping block (`secrets: inherit`,
say) raises `ValueError`.

```pycon
>>> json_stub = (
...     "jobs:\n  ci:\n    uses: x\n    # Transport: whole context.\n"
...     "    secrets:\n" + render_stub_json_transport() + "\n"
... )
>>> named = stub_with_transport(json_stub, names=["PYPI_PASSWORD", "HF_TOKEN"])
>>> named.endswith("      HF_TOKEN: ${{ secrets.HF_TOKEN }}\n")
True
>>> "toJSON" in named, stub_transport(named)
(False, 'named')
>>> back = stub_with_transport(named, transport="json")
>>> stub_transport(back), "HF_TOKEN" in back
('json', False)
>>> stub_with_transport(back, names=["PYPI_PASSWORD"]) == stub_with_transport(
...     json_stub, names=["PYPI_PASSWORD"])
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_secrets.warn_names_outside_superset(names)

Warn loudly for names a named-transport stub cannot legally pass.

A caller may only pass secrets the reusable workflow declares. With
`transport="named"` that universe is the superset in
[`wads.ci_secrets.DEFAULT_CI_SECRETS`](_autosummary/wads.ci_secrets.html.md#wads.ci_secrets.DEFAULT_CI_SECRETS); a stub naming anything outside
it produces a workflow GitHub rejects at parse time — zero jobs, an opaque
`startup_failure` (issue #63). Returns the offending names.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)


# _autosummary/wads.ci_trigger.html.md

# wads.ci_trigger

On-demand CI: render a repo’s caller stub from `[tool.wads.ci.trigger]`, and flip
a repo to on-demand in one idempotent command.

`[tool.wads.ci.trigger].mode` decides whether CI runs at all:

- `"auto"` (the default): every push and pull request, as wads always has. The stub
  renders byte-identical to `wads/data/github_ci_uv_stub.yml`.
- `"on-demand"`: **nothing runs unless asked** – the commit subject carries
  `run_ci_marker` (default `"[run ci]"`) or `deploy_marker` (default
  `"[run deploy]"`), or someone starts a `workflow_dispatch`. The levels form a
  ladder: `run_ci_marker` validates (lint, tests, build) and, while
  `run_ci_publishes` is true (the default, wads’ historical behaviour), also
  deploys; with `run_ci_publishes = false` only `deploy_marker` (or a manual run
  with `level=deploy`) runs the publish / Pages jobs, which `need:` validation.

Two gates, because workflow expressions cannot split a string:

1. The stub’s job-level `if:` is a zero-cost pre-filter. An ordinary push schedules
   no runner at all, but the pre-filter can only ask whether a marker is *anywhere*
   in the commit message.
2. The reusable workflow’s setup job extracts the subject line and decides the level
   from the markers in *that*; every other job gates on the verdict (the TRIGGER GATE note in
   `.github/workflows/uv-ci.yml`). A marker quoted only in a squash-merged PR body
   passes gate 1, costs one setup job, and runs nothing else.

The flip ([`flip_to_on_demand()`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.flip_to_on_demand), CLI `wads-migrate ci-on-demand`) sets the mode
plus a cheap test matrix and re-renders the stub. Everything is computed in a shadow
copy of the repo first, so a dry run and a real run take the same path.

### Module Attributes

| [`WATCH_ALL`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.WATCH_ALL)      | The first entry of a rendered `paths:` filter; `!` entries then carve out.   |
|-----------------------------------------------------------------|------------------------------------------------------------------------------|
| [`ON_DEMAND_PUSH`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.ON_DEMAND_PUSH) | The on-demand header's trigger lines, which a paths filter is inserted into. |

### Functions

| [`calls_uv_ci`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.calls_uv_ci)(text)                               | Whether a workflow calls the reusable `uv-ci.yml`, wads' own or a copy of it.                                                                                     |
|--------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`classify_ci_workflow`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.classify_ci_workflow)(text)                      | Classify a `ci.yml`: `'missing'`, `'stub'`, `'inline-uv'` or `'other'`.                                                                                           |
| [`commit_paths`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.commit_paths)(repo, paths, \*, message)          | Commit exactly `paths` and return the new commit's short sha.                                                                                                     |
| [`flip_to_on_demand`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.flip_to_on_demand)([repo, python_versions, ...]) | Flip a repo to on-demand CI: pyproject settings plus a re-rendered stub.                                                                                          |
| [`inline_trigger_gate`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.inline_trigger_gate)(text)                       | Which trigger gate an inline workflow copy has: `"level"`, `"markers"` or `"none"`.                                                                               |
| [`parse_stub_if`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.parse_stub_if)(condition)                        | The markers a stub's pre-filter `if:` tests, or `None` if it is not that shape.                                                                                   |
| [`python_ci_paths`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.python_ci_paths)(repo_root, \*[, include])       | The `paths:` filter for the Python CI stub of `repo_root`; `[]` for none.                                                                                         |
| [`render_stub_inputs`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.render_stub_inputs)(stub, inputs)                | Add a `with:` block (the reusable workflow's inputs) under the stub's `uses:`.                                                                                    |
| [`render_stub_paths`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.render_stub_paths)(stub, paths)                  | Put a `paths:` filter on the push (and pull-request) trigger of a rendered stub.                                                                                  |
| [`render_stub_trigger`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.render_stub_trigger)(stub, \*[, mode, ...])      | Render the caller stub for a trigger mode.                                                                                                                        |
| [`repo_pyproject_for`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.repo_pyproject_for)(ci_path)                     | The `pyproject.toml` of the repo holding workflow file `ci_path`, if any.                                                                                         |
| [`repo_root_of_workflow`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.repo_root_of_workflow)(ci_path)                  | The repo holding `.github/workflows/<file>`: the nearest parent with `.git`, else the directory above `.github`.                                                  |
| [`run_ci_on_demand`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.run_ci_on_demand)([repo, dry_run, ...])          | `wads-migrate ci-on-demand`: flip, report, optionally commit.                                                                                                     |
| [`set_on_demand_in_pyproject`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.set_on_demand_in_pyproject)(text, \*[, ...])     | Return pyproject.toml `text` with the on-demand settings applied.                                                                                                 |
| [`stub_customizations`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.stub_customizations)(text, \*[, paths])          | Split what a stub holds beyond the template into `(with_inputs, dropped)`.                                                                                        |
| [`stub_if_expression`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.stub_if_expression)([run_ci_marker, ...])        | The on-demand stub's job-level pre-filter, as a workflow expression.                                                                                              |
| [`stub_inputs_of`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.stub_inputs_of)(ci_path)                         | The `with:` inputs an existing stub file passes; `{}` if none or not a stub.                                                                                      |
| [`stub_markers`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.stub_markers)(text)                              | The markers the pre-filter of the stub `text` tests; `[]` if it has none.                                                                                         |
| [`stub_paths_for_workflow`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.stub_paths_for_workflow)(ci_path)                | The `paths:` filter the Python stub at `ci_path` should carry.                                                                                                    |
| [`stub_shape`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.stub_shape)(ci_text)                             | The `pin` (which a re-render keeps) and secrets `transport` of a stub.                                                                                            |
| [`trigger_for_workflow`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.trigger_for_workflow)(ci_path)                   | The `(mode, run_ci_marker)` declared by the repo holding `ci_path`.                                                                                               |
| [`trigger_settings_for_workflow`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.trigger_settings_for_workflow)(ci_path)          | The `[tool.wads.ci.trigger]` settings of the repo holding `ci_path`, as [`render_stub_trigger()`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.render_stub_trigger) keyword arguments. |
| [`unasked_workflows`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.unasked_workflows)(repo, \*[, workflow])         | Other workflow files in `repo` that run without anyone asking (push, PR, cron).                                                                                   |
| [`uncommitted`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.uncommitted)(repo, paths)                        | Which of `paths` have uncommitted changes (`git status --porcelain` lines).                                                                                       |
| [`validate_trigger`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.validate_trigger)(mode, run_ci_marker)           | Validate a (mode, marker) pair with the same rules the CI setup job applies.                                                                                      |
| [`workflow_triggers`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.workflow_triggers)(workflow)                     | The `on:` of a workflow (its text or its parsed mapping).                                                                                                         |

### Classes

| [`FlipResult`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.FlipResult)(repo[, status, changes, notes])   | What [`flip_to_on_demand()`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.flip_to_on_demand) changed or, on a dry run, would change.   |
|-----------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------|

### *class* wads.ci_trigger.FlipResult(repo, status='unchanged', changes=dict(), notes=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`flip_to_on_demand()`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.flip_to_on_demand) changed or, on a dry run, would change.

`status` is `"changed"`, `"unchanged"` (already on-demand) or `"refused"`
(nothing written; `notes` says why). `changes` maps a repo-relative path to its
`(old, new)` text.

#### diff()

Unified diff of every change.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_trigger.ON_DEMAND_PUSH *= 'on:\\n  push:\\n  workflow_dispatch:\\n'*

The on-demand header’s trigger lines, which a paths filter is inserted into.

### wads.ci_trigger.WATCH_ALL *= '\*\*'*

The first entry of a rendered `paths:` filter; `!` entries then carve out.

### wads.ci_trigger.calls_uv_ci(text)

Whether a workflow calls the reusable `uv-ci.yml`, wads’ own or a copy of it.

The inline template names that file in its comments, and calls others.

```pycon
>>> calls_uv_ci("  uses: ./.github/workflows/uv-ci.yml")
True
>>> calls_uv_ci("  # as in i2mint/wads/.github/workflows/uv-ci.yml")
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.ci_trigger.classify_ci_workflow(text)

Classify a `ci.yml`: `'missing'`, `'stub'`, `'inline-uv'` or `'other'`.

```pycon
>>> classify_ci_workflow(None)
'missing'
>>> classify_ci_workflow("uses: i2mint/wads/.github/workflows/uv-ci.yml@master")
'stub'
>>> classify_ci_workflow("uses: i2mint/wads/actions/run-tests-uv@master")
'inline-uv'
>>> classify_ci_workflow("uses: actions/setup-python@v5")
'other'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_trigger.commit_paths(repo, paths, `*`, message)

Commit exactly `paths` and return the new commit’s short sha.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_trigger.flip_to_on_demand(repo='.', `*`, python_versions=('3.12',), test_on_windows=False, run_ci_marker=None, workflow='.github/workflows/ci.yml', dry_run=False)

Flip a repo to on-demand CI: pyproject settings plus a re-rendered stub.

- a **stub** `ci.yml` is re-rendered keeping its pin and `with:` inputs
  (secrets move to the named transport, as `wads-migrate ci-to-stub`
  does), or **refused** if it holds anything else a re-render would drop
  (extra jobs, custom triggers);
- an **inline uv** workflow becomes the stub, carrying its secret-backed env vars
  into `[tool.wads.ci.env]` first (as `wads-migrate ci-to-stub` does);
- **no** `ci.yml`: only pyproject changes (nothing runs on push anyway);
- anything else (2025/legacy/custom workflow) is **refused** and nothing is
  written, because it would ignore the setting and keep running on every push.

Idempotent: a second run reports `"unchanged"` and writes nothing.

* **Return type:**
  [`FlipResult`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.FlipResult)

### wads.ci_trigger.inline_trigger_gate(text)

Which trigger gate an inline workflow copy has: `"level"`, `"markers"` or `"none"`.

`"level"` is the current gate (`wads/data/github_ci_uv.yml`). `"markers"` is the
first one, which honours `run_ci_marker` but not `deploy_marker` or
`run_ci_publishes`. `"none"` ignores `[tool.wads.ci.trigger]` altogether.

```pycon
>>> inline_trigger_gate("- name: Decide trigger level")
'level'
>>> inline_trigger_gate("trigger-mode: ${{ x }}")
'markers'
>>> inline_trigger_gate("name: Continuous Integration (uv)")
'none'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_trigger.parse_stub_if(condition)

The markers a stub’s pre-filter `if:` tests, or `None` if it is not that shape.

The inverse of [`stub_if_expression()`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.stub_if_expression); `condition` is the decoded YAML scalar.

```pycon
>>> parse_stub_if(stub_if_expression("it's", "[go]"))
["it's", '[go]']
>>> parse_stub_if(stub_if_expression("a", "b") + " && github.actor == 'me'") is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### wads.ci_trigger.python_ci_paths(repo_root, `*`, include=())

The `paths:` filter for the Python CI stub of `repo_root`; `[]` for none.

Every npm component an `npm-ci*.yml` stub runs (its directory and its own
workflow file) is left out, so a change only there runs the npm CI alone and
never cuts a PyPI release. `include` re-adds paths after the exclusions
(`[tool.wads.ci.trigger].include_paths`), e.g. a file the Python tests
generate into the npm component. A component at the repo root cannot be
carved out and is skipped. Shared inputs (`fixtures/`, `rust/`) stay
watched, since both sides test them.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.ci_trigger.render_stub_inputs(stub, inputs)

Add a `with:` block (the reusable workflow’s inputs) under the stub’s `uses:`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_trigger.render_stub_paths(stub, paths)

Put a `paths:` filter on the push (and pull-request) trigger of a rendered stub.

`paths` empty returns `stub` unchanged. Works on both trigger modes.

```pycon
>>> print(render_stub_paths("on: [push, pull_request]\njobs:\n", ["**", "!ts/**"]), end="")
on:
  push:
    paths: ["**", "!ts/**"]
  pull_request:
    paths: ["**", "!ts/**"]
jobs:
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_trigger.render_stub_trigger(stub, `*`, mode='auto', run_ci_marker='[run ci]', deploy_marker='[run deploy]', run_ci_publishes=True)

Render the caller stub for a trigger mode.

`"auto"` returns `stub` unchanged. `"on-demand"` replaces the push/PR trigger
with push + `workflow_dispatch` (with its `level` input), puts the
plain-language explanation above it, and adds the pre-filter `if:` to the `ci`
job.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_trigger.repo_pyproject_for(ci_path)

The `pyproject.toml` of the repo holding workflow file `ci_path`, if any.

Walks up from the workflow, stopping at the first directory that holds a `.git`
so an enclosing project’s pyproject is never mistaken for this repo’s.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### wads.ci_trigger.repo_root_of_workflow(ci_path)

The repo holding `.github/workflows/<file>`: the nearest parent with `.git`,
else the directory above `.github`.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### wads.ci_trigger.run_ci_on_demand(repo='.', `*`, dry_run=False, python_versions=('3.12',), test_on_windows=False, run_ci_marker=None, workflow='.github/workflows/ci.yml', commit=False, out=None, err=None)

`wads-migrate ci-on-demand`: flip, report, optionally commit. Returns an exit code.

`0` changed or already on-demand, `2` refused (nothing written).

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### wads.ci_trigger.set_on_demand_in_pyproject(text, `*`, python_versions=('3.12',), test_on_windows=False, run_ci_marker=None)

Return pyproject.toml `text` with the on-demand settings applied.

Sets `[tool.wads.ci.trigger].mode = "on-demand"` (and `run_ci_marker` when
given), `[tool.wads.ci.testing].python_versions` and `test_on_windows`.
Comments and layout survive (tomlkit), and a key already holding its target value
is not touched, so applying this twice returns the first result unchanged.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_trigger.stub_customizations(text, `*`, paths=())

Split what a stub holds beyond the template into `(with_inputs, dropped)`.

`with_inputs` (a flat `with:` mapping, e.g. `project-name`) survives a
re-render; `dropped` names everything else a re-render would silently lose.
`paths` is the `paths:` filter the re-render will write
([`stub_paths_for_workflow()`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.stub_paths_for_workflow)); a different filter is reported as dropped.
Raises `yaml.YAMLError` when the text does not parse.

```pycon
>>> stub_customizations(
...     "on: [push, pull_request]\njobs:\n  ci:\n    uses: x\n"
...     "    with:\n      project-name: my_pkg\n"
... )
({'project-name': 'my_pkg'}, [])
>>> stub_customizations("on: [push]\njobs:\n  ci:\n    uses: x\n  lint:\n    runs-on: y\n")[1]
['`on: ["push"]`', 'job `lint`']
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### wads.ci_trigger.stub_if_expression(run_ci_marker='[run ci]', deploy_marker='[run deploy]')

The on-demand stub’s job-level pre-filter, as a workflow expression.

```pycon
>>> stub_if_expression("[run ci]", "[run deploy]")
"github.event_name == 'workflow_dispatch' || contains(github.event.head_commit.message, '[run ci]') || contains(github.event.head_commit.message, '[run deploy]')"
```

A quote in a marker is doubled, which is how workflow expressions escape it:

```pycon
>>> stub_if_expression("it's", "x")
"github.event_name == 'workflow_dispatch' || contains(github.event.head_commit.message, 'it''s') || contains(github.event.head_commit.message, 'x')"
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.ci_trigger.stub_inputs_of(ci_path)

The `with:` inputs an existing stub file passes; `{}` if none or not a stub.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.ci_trigger.stub_markers(text)

The markers the pre-filter of the stub `text` tests; `[]` if it has none.

```pycon
>>> stub = "jobs:\n  ci:\n    if: " + json.dumps(stub_if_expression('[say "hi"]', "[go]"))
>>> stub_markers(stub)
['[say "hi"]', '[go]']
>>> stub_markers("on: [push, pull_request]")
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_trigger.stub_paths_for_workflow(ci_path)

The `paths:` filter the Python stub at `ci_path` should carry.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.ci_trigger.stub_shape(ci_text)

The `pin` (which a re-render keeps) and secrets `transport` of a stub.

Defaults (`@master`, `named`) for anything that is not a stub. A
re-render writes the named transport whatever this reports
(i2mint/wads#74, #101); see [`wads.migration.migrate_ci_to_stub()`](_autosummary/wads.migration.html.md#wads.migration.migrate_ci_to_stub).

```pycon
>>> stub_shape("uses: i2mint/wads/.github/workflows/uv-ci.yml@0.2.30")
{'pin': '@0.2.30', 'transport': 'named'}
>>> stub_shape(None)
{'pin': '@master', 'transport': 'named'}
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.ci_trigger.trigger_for_workflow(ci_path)

The `(mode, run_ci_marker)` declared by the repo holding `ci_path`.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_trigger.trigger_settings_for_workflow(ci_path)

The `[tool.wads.ci.trigger]` settings of the repo holding `ci_path`, as
[`render_stub_trigger()`](_autosummary/wads.ci_trigger.html.md#wads.ci_trigger.render_stub_trigger) keyword arguments.

Defaults when there is no such file or no pyproject. An invalid trigger table
raises: a stub must never silently render `auto` for a repo that asked for
`on-demand`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.ci_trigger.unasked_workflows(repo, `*`, workflow='.github/workflows/ci.yml')

Other workflow files in `repo` that run without anyone asking (push, PR, cron).

The flip only governs `workflow`; these keep running and are worth knowing about.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_trigger.uncommitted(repo, paths)

Which of `paths` have uncommitted changes (`git status --porcelain` lines).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_trigger.validate_trigger(mode, run_ci_marker)

Validate a (mode, marker) pair with the same rules the CI setup job applies.

```pycon
>>> validate_trigger("on-demand", "[run ci]")
('on-demand', '[run ci]')
>>> validate_trigger("sometimes", "[run ci]")
Traceback (most recent call last):
  ...
ValueError: [tool.wads.ci.trigger].mode must be one of ('auto', 'on-demand'), got 'sometimes'
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.ci_trigger.workflow_triggers(workflow)

The `on:` of a workflow (its text or its parsed mapping).

PyYAML reads a bare `on:` key as `True`, so both keys are looked up.

```pycon
>>> workflow_triggers("on: [push]\njobs: {}\n")
['push']
```


# _autosummary/wads.config_comparison.html.md

# wads.config_comparison

Compare project configuration files (pyproject.toml, setup.cfg, MANIFEST.in) against templates.

This module provides tools to analyze project configurations and identify
differences from standard templates, helping users maintain up-to-date
project structures.

Key Functions:
: compare_pyproject_toml: Compare actual pyproject.toml against template
  compare_setup_cfg: Analyze setup.cfg and recommend migration
  compare_manifest_in: Analyze MANIFEST.in and recommend Hatchling migration
  summarize_config_status: Overall project config health check
  compare_ci_workflow: Compare CI workflow against template

### Example

```pycon
>>> from wads.config_comparison import summarize_config_status
>>> status = summarize_config_status('/path/to/project')
>>> if status['needs_attention']:
...     print(status['recommendations'])
```

### Functions

| [`compare_ci_workflow`](_autosummary/wads.config_comparison.html.md#wads.config_comparison.compare_ci_workflow)(actual_path[, ...])     | Compare CI workflow against modern template.                            |
|----------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`compare_manifest_in`](_autosummary/wads.config_comparison.html.md#wads.config_comparison.compare_manifest_in)(actual_path)            | Analyze MANIFEST.in and recommend migration to Hatchling configuration. |
| [`compare_pyproject_toml`](_autosummary/wads.config_comparison.html.md#wads.config_comparison.compare_pyproject_toml)(actual_path[, ...])  | Compare actual pyproject.toml against template.                         |
| [`compare_setup_cfg`](_autosummary/wads.config_comparison.html.md#wads.config_comparison.compare_setup_cfg)(actual_path, \*[, ...])   | Analyze setup.cfg and recommend migration to pyproject.toml.            |
| [`summarize_config_status`](_autosummary/wads.config_comparison.html.md#wads.config_comparison.summarize_config_status)(pkg_dir, \*[, ...]) | Check overall config status of a project.                               |

### wads.config_comparison.compare_ci_workflow(actual_path, template_path='/home/runner/work/wads/wads/wads/data/github_ci_publish_2025.yml', `*`, project_name=None)

Compare CI workflow against modern template.

* **Parameters:**
  * **actual_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to .github/workflows/ci.yml
  * **template_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to template CI workflow
  * **project_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Optional project name for placeholder replacement
* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]
* **Returns:**
  Dictionary with comparison results and recommendations

### Example

```pycon
>>> diff = compare_ci_workflow('.github/workflows/ci.yml')
>>> if diff['needs_attention']:
...     print("CI might be outdated")
```

### wads.config_comparison.compare_manifest_in(actual_path)

Analyze MANIFEST.in and recommend migration to Hatchling configuration.

* **Parameters:**
  **actual_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to MANIFEST.in file
* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]
* **Returns:**
  Dictionary with migration recommendations

### Example

```pycon
>>> analysis = compare_manifest_in('MANIFEST.in')
>>> if analysis['needs_migration']:
...     print(analysis['hatchling_config'])
```

### wads.config_comparison.compare_pyproject_toml(actual_path, template_path='/home/runner/work/wads/wads/wads/data/pyproject_toml_tpl.toml', `*`, ignore_keys=None, project_name=None)

Compare actual pyproject.toml against template.

* **Parameters:**
  * **actual_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to the project’s pyproject.toml
  * **template_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to template pyproject.toml
  * **ignore_keys** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Set`](https://docs.python.org/3/library/typing.html#typing.Set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – Keys to ignore in comparison (project-specific values)
  * **project_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Optional project name for contextual recommendations
* **Returns:**
  - ‘missing_sections’: sections in template but not in actual
  - ’outdated_sections’: sections in actual that might be outdated
  - ’recommendations’: suggested updates
  - ’needs_attention’: boolean flag
* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### Example

```pycon
>>> diff = compare_pyproject_toml('my_project/pyproject.toml')
>>> if diff['needs_attention']:
...     for rec in diff['recommendations']:
...         print(f"  - {rec}")
```

### wads.config_comparison.compare_setup_cfg(actual_path, `*`, warn_about_deprecation=True)

Analyze setup.cfg and recommend migration to pyproject.toml.

* **Parameters:**
  * **actual_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to setup.cfg file
  * **warn_about_deprecation** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to warn about using deprecated format
* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]
* **Returns:**
  Dictionary with migration recommendations

### Example

```pycon
>>> analysis = compare_setup_cfg('old_project/setup.cfg')
>>> if analysis['should_migrate']:
...     print(analysis['recommendations'])
```

### wads.config_comparison.summarize_config_status(pkg_dir, `*`, check_ci=True, project_name=None)

Check overall config status of a project.

Analyzes pyproject.toml, setup.cfg, CI workflows and returns a comprehensive
summary of what needs attention.

* **Parameters:**
  * **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to project directory
  * **check_ci** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to check CI workflow
  * **project_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Optional project name for contextual checks
* **Returns:**
  - ‘has_pyproject’: bool
  - ’has_setup_cfg’: bool
  - ’has_ci’: bool
  - ’needs_attention’: list of issues
  - ’recommendations’: list of recommendations
  - Details for each file type
* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### Example

```pycon
>>> status = summarize_config_status('/path/to/project')
>>> for issue in status['needs_attention']:
...     print(f"⚠️  {issue}")
```


# _autosummary/wads.docs_ignore.html.md

# wads.docs_ignore

Remove the legacy `docs/*` line from a repo’s `.gitignore` (i2mint/wads#249).

Old wads templates ignored the whole `docs/` directory, which silently drops
hand-written docs. [`fix_docs_ignore()`](_autosummary/wads.docs_ignore.html.md#wads.docs_ignore.fix_docs_ignore) deletes those lines, keeps build output
ignored with `docs/_build/`, and first checks that no file under `docs/` that is
ignored today would show up as untracked afterwards.

```pycon
>>> new_gitignore("*.pyc\ndocs/*\n")
'*.pyc\ndocs/_build/\n'
>>> new_gitignore("docs/*\ndocs/_build/\n")
'docs/_build/\n'
>>> new_gitignore("*.pyc\n") is None
True
```

### Module Attributes

| [`KEEP_IGNORED`](_autosummary/wads.docs_ignore.html.md#wads.docs_ignore.KEEP_IGNORED)   | build output stays ignored.   |
|-----------------------------------------------------------------|-------------------------------|

### Functions

| [`exposed_files`](_autosummary/wads.docs_ignore.html.md#wads.docs_ignore.exposed_files)(repo)                   | Files under `docs/` that are ignored now and would not stay ignored by `docs/_build/`.   |
|----------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| [`fix_docs_ignore`](_autosummary/wads.docs_ignore.html.md#wads.docs_ignore.fix_docs_ignore)([repo, apply, force]) | Plan (and with `apply=True` write) the removal of the legacy `docs/*` line.              |
| [`new_gitignore`](_autosummary/wads.docs_ignore.html.md#wads.docs_ignore.new_gitignore)(text)                   | `.gitignore` text without the legacy docs lines, or `None` if there are none.            |

### wads.docs_ignore.KEEP_IGNORED *= 'docs/_build/'*

build output stays ignored.

* **Type:**
  What replaces the legacy line

### wads.docs_ignore.exposed_files(repo)

Files under `docs/` that are ignored now and would not stay ignored by `docs/_build/`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.docs_ignore.fix_docs_ignore(repo='.', `*`, apply=False, force=False)

Plan (and with `apply=True` write) the removal of the legacy `docs/*` line.

Returns `{"status": ..., "exposed": [...]}` where status is `"clean"` (nothing to
do), `"blocked"` (files under `docs/` would be exposed; pass `force=True` to
proceed), `"planned"` or `"fixed"`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.docs_ignore.new_gitignore(text)

`.gitignore` text without the legacy docs lines, or `None` if there are none.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/wads.docs_redirects.html.md

# wads.docs_redirects

Redirect stubs for GitHub Pages sites whose project moved to another owner (i2mint/wads#248).

GitHub redirects repository URLs after a transfer, but not Pages: the old
`<old-owner>.github.io/<project>/` returns 404. A user site serves `/<project>/` only
where no project site of that name exists, so a user-site folder with one stub per moved
project is inert until each transfer and takes over the moment the old Pages site goes.

[`redirect_site()`](_autosummary/wads.docs_redirects.html.md#wads.docs_redirects.redirect_site) returns the files (relative path -> text), [`write_redirect_site()`](_autosummary/wads.docs_redirects.html.md#wads.docs_redirects.write_redirect_site)
writes them:

```default
write_redirect_site({"wads": "https://i2mint.github.io/wads/"}, "old-owner.github.io")
```

Each project gets `<name>/index.html` (meta refresh + canonical link), the root gets an
index listing them, and `404.html` forwards deep links (`/<name>/some/page.html`) for the
moved names only.

```pycon
>>> files = redirect_site({"pkg": "https://new.github.io/pkg/"})
>>> sorted(files)
['404.html', 'index.html', 'pkg/index.html']
>>> 'rel="canonical" href="https://new.github.io/pkg/"' in files["pkg/index.html"]
True
```

### Functions

| [`redirect_site`](_autosummary/wads.docs_redirects.html.md#wads.docs_redirects.redirect_site)(moved)                | The files of a user site that redirects each `name` to its new `url`.                                             |
|--------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| [`write_redirect_site`](_autosummary/wads.docs_redirects.html.md#wads.docs_redirects.write_redirect_site)(moved, out_dir) | Write [`redirect_site()`](_autosummary/wads.docs_redirects.html.md#wads.docs_redirects.redirect_site) under `out_dir`; return the paths written. |

### wads.docs_redirects.redirect_site(moved)

The files of a user site that redirects each `name` to its new `url`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.docs_redirects.write_redirect_site(moved, out_dir)

Write [`redirect_site()`](_autosummary/wads.docs_redirects.html.md#wads.docs_redirects.redirect_site) under `out_dir`; return the paths written.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]


# _autosummary/wads.fleet_migrate.html.md

# wads.fleet_migrate

Batch migration helpers across the user’s local Python ecosystem.

Single entry point: `fleet_stub` (also exposed as `wads-migrate fleet-stub`)
which converts a batch of repos to the SSOT stub CI workflow in one call.

Reads the candidate list from the wads-ci-sweep state file
(`~/Downloads/wads_ci_diagnosis.json`), selects by category, orders by
last-commit recency, and applies `migrate_ci_to_stub` to each. Per-repo
failures are isolated — the batch never aborts midway.

See: wads-ci-sweep skill at `~/.claude/skills/wads-ci-sweep/` for the
ecosystem inventory + state-tracking it relies on.

### Module Attributes

| [`LOCAL_REUSABLE_CALL`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.LOCAL_REUSABLE_CALL)   | How a repo that hosts the reusable workflow calls it at its own commit.   |
|------------------------------------------------------------------------|---------------------------------------------------------------------------|

### Functions

| [`fleet_stub`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.fleet_stub)(\*[, limit, select_category, ...])   | Stub-migrate up to `limit` repos, picked from the sweep state file.   |
|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| [`migrate_one_to_stub`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.migrate_one_to_stub)(repo_path, \*[, pin, ...])  | Stub-migrate one repo end-to-end: sync, rewrite, commit, push.        |
| [`read_sweep_state`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.read_sweep_state)([path])                        | Load the wads-ci-sweep state file.                                    |
| [`select_candidates`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.select_candidates)(state, \*[, category, ...])   | Pick which packages to migrate, in priority order.                    |

### Classes

| [`RepoResult`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.RepoResult)(name, path, status[, detail])   | Outcome of attempting to stub-migrate one repo.   |
|---------------------------------------------------------------------------------------------|---------------------------------------------------|

### wads.fleet_migrate.LOCAL_REUSABLE_CALL *= './.github/workflows/uv-ci.yml'*

How a repo that hosts the reusable workflow calls it at its own commit.

### *class* wads.fleet_migrate.RepoResult(name, path, status, detail='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Outcome of attempting to stub-migrate one repo.

### wads.fleet_migrate.fleet_stub(`*`, limit=20, select_category='uv_current', state_file=PosixPath('/home/runner/Downloads/wads_ci_diagnosis.json'), dry_run=False, pin='@master', commit_message='ci: switch to wads reusable workflow stub', order_by='git_recency')

Stub-migrate up to `limit` repos, picked from the sweep state file.

* **Parameters:**
  * **limit** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Max repos to migrate this run.
  * **select_category** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Only consider packages with this `category` in the
    sweep state file (default `"uv_current"`).
  * **state_file** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the wads-ci-sweep JSON. Default
    `~/Downloads/wads_ci_diagnosis.json`.
  * **dry_run** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, print candidates and exit without touching anything.
  * **pin** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Wads ref the stub points at (passed to `migrate_ci_to_stub`).
  * **commit_message** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Commit message for the per-repo stub-conversion commit.
  * **order_by** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Candidate ordering — `"git_recency"` or `"name"`.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`RepoResult`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.RepoResult)]
* **Returns:**
  List of [`RepoResult`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.RepoResult), one per attempted repo (empty for dry-run).

### wads.fleet_migrate.migrate_one_to_stub(repo_path, `*`, pin='@master', commit_message='ci: switch to wads reusable workflow stub', workflow_path='.github/workflows/ci.yml')

Stub-migrate one repo end-to-end: sync, rewrite, commit, push.

Idempotent: if the workflow is already on the latest stub template, returns
`status="noop"`.

* **Return type:**
  [`RepoResult`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.RepoResult)

### wads.fleet_migrate.read_sweep_state(path=PosixPath('/home/runner/Downloads/wads_ci_diagnosis.json'))

Load the wads-ci-sweep state file.

* **Raises:**
  [**FileNotFoundError**](https://docs.python.org/3/builtins/exceptions.html#FileNotFoundError) – if the state file does not exist (the caller likely
      needs to run `python ~/.claude/skills/wads-ci-sweep/sweep.py
      diagnose` to create it).
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.fleet_migrate.select_candidates(state, `*`, category='uv_current', limit=20, order_by='git_recency')

Pick which packages to migrate, in priority order.

* **Parameters:**
  * **state** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – Sweep state dict (from [`read_sweep_state()`](_autosummary/wads.fleet_migrate.html.md#wads.fleet_migrate.read_sweep_state)).
  * **category** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Only consider packages with this `category`. Default
    `"uv_current"` — repos already on inline uv-CI that can safely
    move to the stub. Other useful values: `"uv_stub"` (already
    done; useful for refresh sweeps after a stub-template change).
  * **limit** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Max number of repos to return.
  * **order_by** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"git_recency"` (default) sorts most-recently-committed
    first. `"name"` sorts alphabetically.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]
* **Returns:**
  List of package records (subset of `state['packages']`), in the
  chosen order.


# _autosummary/wads.import_timing.html.md

# wads.import_timing

Time module imports warm, in a fresh interpreter (issue #207).

[`time_imports()`](_autosummary/wads.import_timing.html.md#wads.import_timing.time_imports) answers “how long does `import X` take?” the way a cold start
would pay for it, without the noise that makes a naive timing lie:

- **A fresh child interpreter** per repeat, so nothing is already in `sys.modules`.
- **Warm, as a minimum over repeats.** The first run compiles `.pyc` files and fills
  the disk cache; the figure to quote is the fastest clean run (`repeats=2` is the
  smallest that is not a cold one).
- **An empty working directory**, so no module in the caller’s directory shadows the one
  being timed.
- **The result goes through a file**, never stdout, which an imported module may write to.
- **A failing import is a finding, not a crash**: it is reported under `'error'`, and
  only when no repeat imported cleanly.

The modules are imported in one interpreter, in the order given, so a dependency two of
them share is charged to the first (that is how a program that loads them pays for it).
For a per-module breakdown of one package’s own imports use the `wads-import-time`
skill’s `import_profile.py` (`python -X importtime`).

```pycon
>>> times = time_imports(["json", "no_such_module_xyz"], repeats=1)
>>> sorted(times)
['json', 'no_such_module_xyz']
>>> times["json"]["seconds"] >= 0 and "error" not in times["json"]
True
>>> times["no_such_module_xyz"]["error"].startswith("ModuleNotFoundError")
True
```

### Functions

| [`fastest_import`](_autosummary/wads.import_timing.html.md#wads.import_timing.fastest_import)(module, runs)                       | *module*'s result over *runs*: its fastest clean run, an error only if none was clean.   |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| [`time_imports`](_autosummary/wads.import_timing.html.md#wads.import_timing.time_imports)(modules, \*[, repeats, timeout, ...]) | `{module: {'seconds': s[, 'error': msg]}}`: each module's warm import time.              |
| [`time_imports_once`](_autosummary/wads.import_timing.html.md#wads.import_timing.time_imports_once)(modules, \*[, timeout, ...])     | One fresh interpreter: `{module: {'seconds': s[, 'error': msg]}}`.                       |

### wads.import_timing.fastest_import(module, runs)

*module*’s result over *runs*: its fastest clean run, an error only if none was clean.

```pycon
>>> runs = [{"m": {"seconds": 0.3}}, {"m": {"seconds": 0.1}}, {"m": {"seconds": 0.0, "error": "X: y"}}]
>>> fastest_import("m", runs)
{'seconds': 0.1}
>>> fastest_import("m", runs[2:])
{'seconds': 0.0, 'error': 'X: y'}
>>> fastest_import("absent", runs)
{'error': 'not measured'}
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.import_timing.time_imports(modules, `*`, repeats=2, timeout=30.0, python='/opt/hostedtoolcache/Python/3.12.16/x64/bin/python', env=None, preload=())

`{module: {'seconds': s[, 'error': msg]}}`: each module’s warm import time.

The minimum over `repeats` fresh interpreters (see the module docstring), measured
with `python` (default: this interpreter) under `env` (default: this process’s
environment). `env` *replaces* the environment, so build it from `os.environ`
(a Windows child needs `SystemRoot`); a pytest plugin timer passes
`preload=["pytest"]` and an `env` without the `PYTEST_*` load variables. A
module whose import failed in every repeat carries `'error'`. `timeout` bounds
each interpreter, so the worst case is `repeats * timeout`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.import_timing.time_imports_once(modules, `*`, timeout=30.0, python='/opt/hostedtoolcache/Python/3.12.16/x64/bin/python', env=None, preload=())

One fresh interpreter: `{module: {'seconds': s[, 'error': msg]}}`.

`preload` modules are imported first and not timed (what the timed ones are
always loaded alongside, like `pytest` for its plugins). Raises `RuntimeError`
when the interpreter died before writing a result, and
`subprocess.TimeoutExpired` past `timeout`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]


# _autosummary/wads.install_skills.html.md

# wads.install_skills

Install wads Claude Code skills to ~/.claude/skills/ for global availability.

Skills shipped with wads:

- setup-py-project: AI-assisted Python project creation
- wads-migrate: Migration to modern wads/uv setup

Usage:

```default
wads-install-skills          # Install all skills (symlinks by default)
wads-install-skills --list   # List available skills
wads-install-skills --force  # Overwrite existing skills
wads-install-skills --copy   # Copy files instead of symlinking
```

### Functions

| [`install_skills`](_autosummary/wads.install_skills.html.md#wads.install_skills.install_skills)(\*[, force, copy, verbose])   | Install wads Claude Code skills to ~/.claude/skills/.   |
|-----------------------------------------------------------------------------------------------|---------------------------------------------------------|
| [`list_available_skills`](_autosummary/wads.install_skills.html.md#wads.install_skills.list_available_skills)()                      | List skill names bundled with wads.                     |
| [`main`](_autosummary/wads.install_skills.html.md#wads.install_skills.main)()                                       | CLI entry point for wads-install-skills.                |

### wads.install_skills.install_skills(`*`, force=False, copy=False, verbose=True)

Install wads Claude Code skills to ~/.claude/skills/.

By default, creates symlinks so skills stay in sync with the wads package.
Use `copy=True` to copy files instead (not recommended — updates won’t
propagate, and the skills depend on wads being installed anyway).

* **Parameters:**
  * **force** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, overwrite existing skill entries.
  * **copy** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, copy files instead of creating symlinks.
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, print progress.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  List of installed skill names.

### wads.install_skills.list_available_skills()

List skill names bundled with wads.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.install_skills.main()

CLI entry point for wads-install-skills.


# _autosummary/wads.install_system_deps.html.md

# wads.install_system_deps

Install system dependencies from [tool.wads.ops.\*] sections in pyproject.toml.

This script reads system dependency configurations and installs them on the appropriate platform.
It can be used as a standalone CLI tool or imported as a module.

Each `[tool.wads.ops.<dep>]` section may declare an `install_timeout` (seconds)
to raise the per-command ceiling for a dependency that is slow but healthy — a
cold-cache `apt-get install ffmpeg` on a GitHub runner is the motivating case.
Without a declaration the timeout stays at `DFLT_INSTALL_TIMEOUT`:

```default
[tool.wads.ops.ffmpeg]
install_timeout = 900
install.linux = ["sudo apt-get update", "sudo apt-get install -y ffmpeg"]
```

The CLI’s `--install-timeout` sets the fallback for dependencies that declare
none; a declaration always wins over it.

A failed or timed-out install command is retried with exponential backoff
(`DFLT_INSTALL_RETRIES` extra attempts, `DFLT_INSTALL_BACKOFF` seconds
before the first retry, doubling), because the usual cause on a hosted runner is a
transient apt mirror timeout that a raised ceiling does not cure. A dependency may
declare `install_retries` (`0` disables retrying); the CLI’s `--install-retries`
sets the fallback. Worst case for a command that always fails is
`(retries + 1) * install_timeout` plus the backoff waits. Commands are retried one at a time, so a successful
`apt-get update` is not repeated when only the following install flaked.

An install command may name a wads recipe instead of spelling it out (issue #160):

```default
[tool.wads.ops.ffmpeg]
check.linux = "ffmpeg -version && ffprobe -version"
install.linux = "wads:static-ffmpeg"
```

expands to [`static_ffmpeg_commands()`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.static_ffmpeg_commands): a pinned, sha256-checked static build in
seconds instead of a crawling apt mirror, with apt as the fallback (Linux x86_64 only;
another architecture goes straight to apt). Override its parameters (`url`,
`sha256`, …) under `[tool.wads.ops.ffmpeg.recipe]`; an unknown or mistyped
parameter fails the dependency. Running the binaries in the check (rather than
`which`) also catches a wrong-architecture or corrupt download.

An install whose commands all exit 0 is not trusted on that alone: when the dependency
declares a `check.<platform>`, that check is re-run afterwards, and a dependency whose
check still fails is re-installed ([`DFLT_VERIFY_RETRIES`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.DFLT_VERIFY_RETRIES) more rounds, each after a
backoff wait that starts at `DFLT_INSTALL_BACKOFF` seconds and doubles) and then
reported as failed. Package managers do report success for installs that did nothing —
Chocolatey prints `installed 0/0 packages` and exits 0 when its feed returns a 5xx —
and a CI job would then run its tests without the dependency, red for the wrong reason
or green with the coverage silently skipped (issue #162). A dependency whose check
cannot pass in the installing process (one that only works in a new shell, say) opts
out with `verify_install = false`. A blank check counts as no check: not verified.

So the worst case for one dependency is `(verify_retries + 1)` full install rounds —
each up to `n_commands * (retries + 1) * install_timeout` plus its command backoffs,
followed by its checks (`n_checks * DFLT_CHECK_TIMEOUT`) — plus the backoff waits
between rounds: with the defaults, a failing verify roughly doubles the install time.

`check` and `install` take a string or a list. A list item is either a command line
or a command in argv form (a list of strings, e.g.
`check.linux = [["dpkg", "-s", "unixodbc"], ["rpm", "-q", "unixODBC"]]`), which is
quoted into one command line for the platform’s shell. Checks are OR-ed (any passing
one means installed); install commands are AND-ed (run in order, all must succeed).

### Module Attributes

| [`SLOW_DEP_INSTALL_TIMEOUTS`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.SLOW_DEP_INSTALL_TIMEOUTS)   | Dependencies with a big dependency tree get a longer ceiling than the global default (a cold-cache `apt-get install ffmpeg` outlasts 300s).                                                                        |
|------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`RECIPE_PREFIX`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.RECIPE_PREFIX)               | An install command of the form `wads:<name>` names a recipe here, expanded into the commands the recipe builds from its defaults overridden by the dependency's `[tool.wads.ops.<dep>.recipe]` table (issue #160). |
| [`STATIC_FFMPEG_DEFAULTS`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.STATIC_FFMPEG_DEFAULTS)      | Static ffmpeg + ffprobe for linux64 (x86_64), checked against its sha256.                                                                                                                                          |
| [`DFLT_APT_LOCK_TIMEOUT`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.DFLT_APT_LOCK_TIMEOUT)       | Seconds apt waits for the dpkg lock before giving up (`-o DPkg::Lock::Timeout`).                                                                                                                                   |
| [`DFLT_KILL_GRACE`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.DFLT_KILL_GRACE)             | Seconds between SIGTERM and SIGKILL when a timed-out install is stopped.                                                                                                                                           |
| [`DFLT_VERIFY_RETRIES`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.DFLT_VERIFY_RETRIES)         | Extra install rounds for a dependency whose commands succeeded but whose declared `check` still fails afterwards (a package manager that reported success for nothing — e.g. Chocolatey on a feed 5xx).            |
| [`UNIX_ONLY_CHECK_COMMANDS`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.UNIX_ONLY_CHECK_COMMANDS)    | Commands a `check.windows` cannot rely on, with what to use instead.                                                                                                                                               |
| [`INSTALL_RECIPES`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.INSTALL_RECIPES)             | Recipes `install.<platform> = "wads:<name>"` may name; extend by adding to it.                                                                                                                                     |

### Functions

| [`check_if_installed`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.check_if_installed)(dep_name, check_cmds[, ...])   | Check if dependency is already installed using check commands.                  |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`detect_platform`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.detect_platform)()                                 | Detect the current platform.                                                    |
| [`find_pyproject`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.find_pyproject)(path)                              | Find pyproject.toml file from path (file or directory).                         |
| [`install_and_verify`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.install_and_verify)(dep_name, install_cmds, ...)   | Install a dependency, then confirm it with its check commands.                  |
| [`install_dependency`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.install_dependency)(dep_name, install_cmds[, ...]) | Install a dependency using install commands.                                    |
| [`install_system_dependencies`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.install_system_dependencies)([...])                | Install system dependencies from pyproject.toml.                                |
| [`main`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.main)()                                            | CLI entry point.                                                                |
| [`read_system_deps`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.read_system_deps)(pyproject_path)                  | Read [tool.wads.ops.\*] sections from pyproject.toml.                           |
| [`static_ffmpeg_commands`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.static_ffmpeg_commands)(params)                    | Commands installing a static ffmpeg build: download, verify, extract, else apt. |
| [`unix_only_check_warnings`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.unix_only_check_warnings)(ops)                     | Warnings for `check.windows` commands that call a Unix-only command.            |
| [`with_apt_lock_timeout`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.with_apt_lock_timeout)(cmd, seconds)               | `cmd` with every `apt`/`apt-get` call told to wait `seconds` for the dpkg lock. |

### Classes

| [`InstallRecipe`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.InstallRecipe)(commands, defaults, platforms)   | A named install: builds commands from `defaults` overridden by parameters.   |
|-------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|

### wads.install_system_deps.DFLT_APT_LOCK_TIMEOUT *= 120*

Seconds apt waits for the dpkg lock before giving up (`-o DPkg::Lock::Timeout`).

### wads.install_system_deps.DFLT_KILL_GRACE *= 5*

Seconds between SIGTERM and SIGKILL when a timed-out install is stopped.

### wads.install_system_deps.DFLT_VERIFY_RETRIES *= 1*

Extra install rounds for a dependency whose commands succeeded but whose declared
`check` still fails afterwards (a package manager that reported success for
nothing — e.g. Chocolatey on a feed 5xx).

### wads.install_system_deps.INSTALL_RECIPES *= {'static-ffmpeg': InstallRecipe(commands=<function static_ffmpeg_commands>, defaults={'url': 'https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-09-30-13-08/ffmpeg-n8.1.3-9-g29e619e767-linux64-gpl-8.1.tar.xz', 'sha256': '97ce978979194b5cf7e06a5e68020dbdaa7a4f3294c5452b6a1bc347100dbb79', 'binaries': ['ffmpeg', 'ffprobe'], 'bin_dir': '/usr/local/bin', 'download_timeout': 120, 'apt_fallback': True}, platforms=('linux',), min_timeout=900)}*

Recipes `install.<platform> = "wads:<name>"` may name; extend by adding to it.

### *class* wads.install_system_deps.InstallRecipe(commands, defaults, platforms, min_timeout=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A named install: builds commands from `defaults` overridden by parameters.

`platforms` are the `install.<platform>` keys the recipe may be named under.
`min_timeout` (seconds) floors the per-command install timeout of a dependency
using the recipe unless it declares `install_timeout` itself, so the recipe’s
own worst case fits whatever the dependency is called (issue #181).

### wads.install_system_deps.RECIPE_PREFIX *= 'wads:'*

An install command of the form `wads:<name>` names a recipe here, expanded into
the commands the recipe builds from its defaults overridden by the dependency’s
`[tool.wads.ops.<dep>.recipe]` table (issue #160).

### wads.install_system_deps.SLOW_DEP_INSTALL_TIMEOUTS *= {'ffmpeg': 900}*

Dependencies with a big dependency tree get a longer ceiling than the global default
(a cold-cache `apt-get install ffmpeg` outlasts 300s). A declaration or an explicit
`default_install_timeout` still wins, except that a recipe’s `min_timeout`
floors the latter (only a per-dependency `install_timeout` goes below it).

### wads.install_system_deps.STATIC_FFMPEG_DEFAULTS *= {'apt_fallback': True, 'bin_dir': '/usr/local/bin', 'binaries': ['ffmpeg', 'ffprobe'], 'download_timeout': 120, 'sha256': '97ce978979194b5cf7e06a5e68020dbdaa7a4f3294c5452b6a1bc347100dbb79', 'url': 'https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-09-30-13-08/ffmpeg-n8.1.3-9-g29e619e767-linux64-gpl-8.1.tar.xz'}*

Static ffmpeg + ffprobe for linux64 (x86_64), checked against its sha256.
BtbN/FFmpeg-Builds keeps the last autobuild of each month for two years, so this
2026-09-30 pin expires around 2028-09: re-pin (url + sha256) before then.

### wads.install_system_deps.UNIX_ONLY_CHECK_COMMANDS *= {'which': '\`where <name>\` or \`<name> -version\`'}*

Commands a `check.windows` cannot rely on, with what to use instead. Checks run with
`shell=True`, which on Windows is cmd.exe: `which` exists there only when Git’s
`usr\bin` happens to be on PATH, so a good install reads as failed (issue #192).

### wads.install_system_deps.check_if_installed(dep_name, check_cmds, timeout=10)

Check if dependency is already installed using check commands.

* **Parameters:**
  * **dep_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of dependency
  * **check_cmds** (`any`) – Command(s) to check if installed (see `_as_commands()`)
  * **timeout** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Timeout in seconds for check commands
* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
* **Returns:**
  True if installed, False otherwise

### wads.install_system_deps.detect_platform()

Detect the current platform.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.install_system_deps.find_pyproject(path)

Find pyproject.toml file from path (file or directory).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### wads.install_system_deps.install_and_verify(dep_name, install_cmds, check_cmds, \*, verify_retries=1, backoff=5, sleep=None, is_installed=<function check_if_installed>, install=<function install_dependency>, \*\*install_kwargs)

Install a dependency, then confirm it with its check commands.

`install` runs `install_cmds` (with its own per-command retries); when it
reports success and `check_cmds` declares a command, `is_installed` must
agree, or the install is repeated up to `verify_retries` more times, after
`backoff` seconds (doubling), before failing. With no check declared the
install’s own exit status is all there is to go on. `backoff` and `sleep`
are also passed on to `install` for its per-command retries.

Returns `(success, error_message)` like [`install_dependency()`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.install_dependency).

* **Return type:**
  [`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### wads.install_system_deps.install_dependency(dep_name, install_cmds, timeout=300, `*`, retries=2, backoff=5, sleep=None, apt_lock_timeout=120)

Install a dependency using install commands.

* **Parameters:**
  * **dep_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of dependency
  * **install_cmds** (`any`) – Command(s) to install (see `_as_commands()`)
  * **timeout** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Timeout in seconds for each command
  * **retries** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Extra attempts for a command that fails or times out
  * **backoff** ([`float`](https://docs.python.org/3/builtins/functions.html#float)) – Seconds before the first retry; doubles for each further one
  * **sleep** – Wait function (default `time.sleep`; injectable for tests)
  * **apt_lock_timeout** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]) – Seconds each apt call waits for the dpkg lock (`None`: no flag)
* **Returns:**
  bool, error_message: Optional[str])
* **Return type:**
  [`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### wads.install_system_deps.install_system_dependencies(pyproject_path='.', platform=None, skip_check=False, verbose=True, `*`, default_install_timeout=None, default_install_retries=2, apt_lock_timeout=120, install=None, is_installed=None)

Install system dependencies from pyproject.toml.

* **Parameters:**
  * **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to pyproject.toml or directory containing it
  * **platform** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Platform to install for (linux/macos/windows), auto-detect if None
  * **skip_check** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Skip checking if dependencies are already installed
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Print detailed progress
  * **default_install_timeout** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]) – Per-command install timeout (seconds) for
    dependencies that declare no `install_timeout` of their own. `None`:
    [`SLOW_DEP_INSTALL_TIMEOUTS`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.SLOW_DEP_INSTALL_TIMEOUTS) for known-slow ones, else
    `DFLT_INSTALL_TIMEOUT`. Either way, a dependency using an install
    recipe gets at least the recipe’s `min_timeout`.
  * **apt_lock_timeout** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]) – Seconds each apt call waits for the dpkg lock (`None`: no flag).
  * **default_install_retries** ([`int`](https://docs.python.org/3/builtins/functions.html#int)) – Retries per failed install command for
    dependencies that declare no `install_retries` of their own.
  * **install** – Runs one dependency’s install commands (`None`:
    [`install_dependency()`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.install_dependency)).
  * **is_installed** – Runs one dependency’s check commands, before installing and to
    verify the install (`None`: [`check_if_installed()`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.check_if_installed)).
* **Return type:**
  [`Tuple`](https://docs.python.org/3/library/typing.html#typing.Tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int)]
* **Returns:**
  (installed_count, skipped_count, failed_count)

### wads.install_system_deps.main()

CLI entry point.

### wads.install_system_deps.read_system_deps(pyproject_path)

Read [tool.wads.ops.\*] sections from pyproject.toml.

* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.install_system_deps.static_ffmpeg_commands(params)

Commands installing a static ffmpeg build: download, verify, extract, else apt.

A static build takes seconds; `apt-get install ffmpeg` pulls ~99 packages from
a runner mirror that sometimes crawls for 20+ minutes, which no timeout or retry
cures (issue #160). `params` overrides [`STATIC_FFMPEG_DEFAULTS`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.STATIC_FFMPEG_DEFAULTS): `url`
and `sha256` of a `.tar.xz` whose `*/bin/` holds `binaries`, extracted
into `bin_dir`. The archive goes to `$RUNNER_TEMP` (else `/tmp`) and is
removed afterwards, whatever happened. On a machine that is not x86_64, or when
the download, the checksum or the extraction fails, the command fails, or, when
`apt_fallback` is true, removes any partly extracted `binaries` and installs
ffmpeg from apt (`--no-install-recommends`) with a warning.

```pycon
>>> [cmd] = static_ffmpeg_commands({"apt_fallback": False})
>>> "sha256sum -c -" in cmd and "'*/bin/ffprobe'" in cmd and "apt-get" not in cmd
True
```

* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.install_system_deps.unix_only_check_warnings(ops)

Warnings for `check.windows` commands that call a Unix-only command.

`ops` is the `[tool.wads.ops]` table (anything else declares nothing); the
commands and their suggested replacements are [`UNIX_ONLY_CHECK_COMMANDS`](_autosummary/wads.install_system_deps.html.md#wads.install_system_deps.UNIX_ONLY_CHECK_COMMANDS).
The commands are reported, not rewritten: they are the user’s.

```pycon
>>> unix_only_check_warnings({"ffmpeg": {"check": {"windows": "which ffmpeg"}}})
['check.windows for ffmpeg uses `which`, which cmd.exe lacks; use `where <name>` or `<name> -version` (`which ffmpeg`)']
>>> unix_only_check_warnings({"ffmpeg": {"check": {"windows": "where ffmpeg", "linux": "which ffmpeg"}}})
[]
```

* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.install_system_deps.with_apt_lock_timeout(cmd, seconds)

`cmd` with every `apt`/`apt-get` call told to wait `seconds` for the dpkg lock.

```pycon
>>> with_apt_lock_timeout("sudo apt-get update && sudo apt-get install -y ffmpeg", 60)
'sudo apt-get -o DPkg::Lock::Timeout=60 update && sudo apt-get -o DPkg::Lock::Timeout=60 install -y ffmpeg'
>>> with_apt_lock_timeout("apt install -y apt-utils", None)
'apt install -y apt-utils'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/wads.licence_check.html.md

# wads.licence_check

Audit the licence perimeter of a package’s installed dependency closure.

A licence rule nobody checks is a sentence, not a policy. This module walks the
**installed** metadata of everything a bare `pip install <pkg>` pulls in and
reports every distribution whose declared licence falls outside the perimeter.

Run it from the command line:

```default
wads-licence-check                      # the project in the current directory
wads-licence-check path/to/project
wads-licence-check . --python .venv/bin/python   # read ANOTHER environment
```

Exit code is `1` when the perimeter is breached, `0` when it holds.

Configure it in the audited project’s `pyproject.toml`:

```default
[tool.wads.licence]
enabled = true                # read by wads.ci_config for the CI gate
allowed = ["MIT", "BSD", "Apache-2.0", "ISC"]
forbidden = ["AGPL", "GPL", "LGPL", "SSPL", "BUSL", "Elastic-2.0", "RAIL"]
include-extras = []           # [] = hard deps only; ["*"] = every extra
unknown-is-failure = true
unclassified-is-failure = false

[tool.wads.licence.exceptions]
certifi = "MPL-2.0 - file-level weak copyleft over an unmodified CA bundle."
```

`allowed` and `forbidden` REPLACE the defaults, they do not extend them, so
a hand-written list is a narrowing unless it is a superset of
[`DFLT_ALLOWED`](_autosummary/wads.licence_check.html.md#wads.licence_check.DFLT_ALLOWED) / [`DFLT_FORBIDDEN`](_autosummary/wads.licence_check.html.md#wads.licence_check.DFLT_FORBIDDEN). [`self_check()`](_autosummary/wads.licence_check.html.md#wads.licence_check.self_check) refuses to run
a policy that has narrowed away a whole licence family, which is the guard that
makes this survivable – but the honest move is to start from the defaults.

Write patterns as TOML **literal** strings (single quotes):

```default
forbidden = ['\bGPL', '\bLGPL']      # right
forbidden = ["\bGPL", "\bLGPL"]      # WRONG: \b is a backspace character
```

TOML basic strings process escapes, so `"\bGPL"` reaches the regex engine as
`"\x08GPL"` and silently matches nothing at all.

Exit codes: `0` the perimeter holds, `1` it is breached, `2` the tool could
not run (bad config, unreadable environment, a policy that cannot detect).

Three properties are load-bearing, and each has a recorded failure behind it.

**1. The precision ladder** ([`declare()`](_autosummary/wads.licence_check.html.md#wads.licence_check.declare)). Read, in order, the PEP 639
`License-Expression`, then the `License ::` trove classifiers, and only then
the **first line** of the free-text `License` field. Never substring-scan that
field whole: numpy is BSD-3-Clause and its field carries an LGPL URL for a
vendored component’s notice, so a naive scan reports numpy as copyleft. A
one-field check is wrong in both directions: `click` declares a PEP 639
expression and **no** classifiers, `i2` declares neither and only a free-text
field, and Arize Phoenix declares Elastic-2.0 in the field with no classifier at
all – so a classifier-only gate sails straight past it.

**2. The transitive closure** ([`closure()`](_autosummary/wads.licence_check.html.md#wads.licence_check.closure)). A copyleft distribution three
levels down is exactly as much a part of what a downstream consumer inherits as
a declared one. This is how `html2text` (GPL-3.0-or-later) sat unnoticed. The
walk reads *installed* metadata, so its answer is a fact about the environment
it runs in, not about the package – [`LicenceReport.render()`](_autosummary/wads.licence_check.html.md#wads.licence_check.LicenceReport.render) says so out
loud rather than letting the number read as universal.

**3. A demonstrated true positive** ([`self_check()`](_autosummary/wads.licence_check.html.md#wads.licence_check.self_check)). A detector with no
demonstrated true positive is a detector nobody has checked: emptying the
forbidden patterns left the originating test suite entirely green, because every
other assertion only ever checked that *nothing* matched. So every run first
proves the live policy still catches known-copyleft declarations *and* still
clears known-permissive ones, and refuses to report at all if it cannot.

This module’s own file imports nothing outside the standard library (`tomli`
only on Python 3.10, where `tomllib` does not yet exist), so it adds no
dependency beyond wads’s own core and needs no toolchain of its own. That is a
claim about the file, not isolation: importing it runs `wads/__init__`, which
pulls wads’s core dependencies into `sys.modules` like any other import.

### Module Attributes

| [`DFLT_ALLOWED`](_autosummary/wads.licence_check.html.md#wads.licence_check.DFLT_ALLOWED)             | Permissive families, matched case-insensitively against the declaration.                                                                    |
|---------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_COPYLEFT`](_autosummary/wads.licence_check.html.md#wads.licence_check.DFLT_COPYLEFT)            | Reciprocal (copyleft) families.                                                                                                             |
| [`DFLT_NON_COMMERCIAL`](_autosummary/wads.licence_check.html.md#wads.licence_check.DFLT_NON_COMMERCIAL)      | Non-commercial / source-available families.                                                                                                 |
| [`DFLT_FORBIDDEN`](_autosummary/wads.licence_check.html.md#wads.licence_check.DFLT_FORBIDDEN)           | What a policy forbids unless it says otherwise.                                                                                             |
| [`UNKNOWN_DECLARATIONS`](_autosummary/wads.licence_check.html.md#wads.licence_check.UNKNOWN_DECLARATIONS)     | the terms may live in a repo file no scanner reads, which is exactly where LGPL and non-commercial model weights have been found hiding.    |
| [`LADDER`](_autosummary/wads.licence_check.html.md#wads.licence_check.LADDER)                   | The metadata fields the ladder reads, in decreasing order of precision.                                                                     |
| [`COPYLEFT_CANARIES`](_autosummary/wads.licence_check.html.md#wads.licence_check.COPYLEFT_CANARIES)        | Real declarations, copied from installed `dist-info` and from the official trove classifier list, that a policy is measured against.        |
| [`CANARY_FAMILIES`](_autosummary/wads.licence_check.html.md#wads.licence_check.CANARY_FAMILIES)          | The families [`COPYLEFT_CANARIES`](_autosummary/wads.licence_check.html.md#wads.licence_check.COPYLEFT_CANARIES) covers, in declaration order.                               |
| [`PERMISSIVE_CANARIES`](_autosummary/wads.licence_check.html.md#wads.licence_check.PERMISSIVE_CANARIES)      | Real declarations that any usable policy must still clear.                                                                                  |
| [`ALL_EXTRAS`](_autosummary/wads.licence_check.html.md#wads.licence_check.ALL_EXTRAS)               | `include_extras` value meaning "every optional-dependency group".                                                                           |
| [`POLICY_TOML_PATH`](_autosummary/wads.licence_check.html.md#wads.licence_check.POLICY_TOML_PATH)         | Where the policy lives in `pyproject.toml`.                                                                                                 |
| [`CLEAN_STATUSES`](_autosummary/wads.licence_check.html.md#wads.licence_check.CLEAN_STATUSES)           | Statuses that never fail a run.                                                                                                             |
| [`DEPENDENCIES_KEY`](_autosummary/wads.licence_check.html.md#wads.licence_check.DEPENDENCIES_KEY)         | `[project]` key holding the hard requirements.                                                                                              |
| [`POLICY_TOML_KEYS`](_autosummary/wads.licence_check.html.md#wads.licence_check.POLICY_TOML_KEYS)         | TOML keys accepted in `[tool.wads.licence]`.                                                                                                |
| [`LEGACY_POLICY_KEYS`](_autosummary/wads.licence_check.html.md#wads.licence_check.LEGACY_POLICY_KEYS)       | Keys from the earlier, hand-written table shape that shipped in a couple of repos before this module existed, mapped to what to do instead. |
| [`EXCEPTION_TABLE_NAME_KEY`](_autosummary/wads.licence_check.html.md#wads.licence_check.EXCEPTION_TABLE_NAME_KEY) | Keys read off an `[[tool.wads.licence.exceptions]]` array-of-tables entry.                                                                  |
| [`THIS_ENVIRONMENT`](_autosummary/wads.licence_check.html.md#wads.licence_check.THIS_ENVIRONMENT)         | Readers bound to the interpreter running this module.                                                                                       |
| [`EXIT_OK`](_autosummary/wads.licence_check.html.md#wads.licence_check.EXIT_OK)                  | Exit codes, so the CI step and a human read the same numbers.                                                                               |
| [`EXIT_BREACH`](_autosummary/wads.licence_check.html.md#wads.licence_check.EXIT_BREACH)              | Exit codes, so the CI step and a human read the same numbers.                                                                               |
| [`EXIT_ERROR`](_autosummary/wads.licence_check.html.md#wads.licence_check.EXIT_ERROR)               | Exit codes, so the CI step and a human read the same numbers.                                                                               |

### Functions

| [`check`](_autosummary/wads.licence_check.html.md#wads.licence_check.check)([pkg_dir, policy, readers])                  | Audit a project's installed dependency closure against its policy.                                                |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| [`closure`](_autosummary/wads.licence_check.html.md#wads.licence_check.closure)(names, /, \*[, read_requires, ...])        | `names` PLUS everything they pull in, as INSTALLED in this environment.                                           |
| [`declare`](_autosummary/wads.licence_check.html.md#wads.licence_check.declare)(dist_name, /, \*[, read_metadata])         | The DECLARATION, in order of precision -- never the licence document.                                             |
| [`declared_dependencies`](_autosummary/wads.licence_check.html.md#wads.licence_check.declared_dependencies)([pkg_dir, ...])              | Every distribution the project DECLARES, read from `pyproject.toml`.                                              |
| [`declared_licence`](_autosummary/wads.licence_check.html.md#wads.licence_check.declared_licence)(dist_name, /, \*[, ...])          | The declared licence text alone -- [`declare()`](_autosummary/wads.licence_check.html.md#wads.licence_check.declare) without the source. |
| [`declared_requirements`](_autosummary/wads.licence_check.html.md#wads.licence_check.declared_requirements)([pkg_dir, ...])              | Every REQUIREMENT STRING the project declares, markers and all.                                                   |
| [`has_environment_marker`](_autosummary/wads.licence_check.html.md#wads.licence_check.has_environment_marker)(requirement, /)             | Whether a requirement is gated on an ENVIRONMENT marker, not just an extra.                                       |
| [`main`](_autosummary/wads.licence_check.html.md#wads.licence_check.main)([argv])                                       | Console-script entry point.                                                                                       |
| [`normalise`](_autosummary/wads.licence_check.html.md#wads.licence_check.normalise)(name)                                    | PEP 503 normalisation, so `ruamel.yaml` and `ruamel-yaml` are one name.                                           |
| [`read_pyproject`](_autosummary/wads.licence_check.html.md#wads.licence_check.read_pyproject)([pkg_dir])                          | Parse `pyproject.toml` from a directory (or a direct path to the file).                                           |
| [`readers_for`](_autosummary/wads.licence_check.html.md#wads.licence_check.readers_for)(search_path, /)                        | Metadata readers that see the distributions installed on `search_path`.                                           |
| [`requirement_extra`](_autosummary/wads.licence_check.html.md#wads.licence_check.requirement_extra)(requirement)                     | The first extra a requirement is conditional on, or `''` if hard.                                                 |
| [`requirement_extras`](_autosummary/wads.licence_check.html.md#wads.licence_check.requirement_extras)(requirement)                    | The PEP 685 normalised extras requested on a requirement, in order.                                               |
| [`requirement_name`](_autosummary/wads.licence_check.html.md#wads.licence_check.requirement_name)(requirement)                      | The distribution name out of a `Requires-Dist` / requirement string.                                              |
| [`search_path_of`](_autosummary/wads.licence_check.html.md#wads.licence_check.search_path_of)(python_executable, /)               | The `sys.path` of ANOTHER interpreter, so its packages can be read.                                               |
| [`self_check`](_autosummary/wads.licence_check.html.md#wads.licence_check.self_check)(policy, /)                              | Prove the policy still detects, and still discriminates.                                                          |
| [`verdict`](_autosummary/wads.licence_check.html.md#wads.licence_check.verdict)(name, /, \*, policy[, read_metadata, ...]) | Judge one distribution against `policy`.                                                                          |
| [`walk_closure`](_autosummary/wads.licence_check.html.md#wads.licence_check.walk_closure)(requirements, /, \*[, ...])           | The closure of `requirements` (raw requirement strings), marked up.                                               |

### Classes

| [`Canary`](_autosummary/wads.licence_check.html.md#wads.licence_check.Canary)(family, label, declaration)               | One real licence declaration a policy is measured against.                                           |
|---------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------|
| [`ClosureWalk`](_autosummary/wads.licence_check.html.md#wads.licence_check.ClosureWalk)(names, conditional)                  | The closure, plus which of its members are reachable only conditionally.                             |
| [`Declaration`](_autosummary/wads.licence_check.html.md#wads.licence_check.Declaration)(text, source)                        | What a distribution declares, and *which field* said so.                                             |
| [`LicencePolicy`](_autosummary/wads.licence_check.html.md#wads.licence_check.LicencePolicy)([allowed, forbidden, ...])         | The rule set a perimeter check is run against.                                                       |
| [`LicenceReport`](_autosummary/wads.licence_check.html.md#wads.licence_check.LicenceReport)(policy, declared, verdicts[, ...]) | What a run found: the closure it walked, and a verdict for every member.                             |
| [`MetadataReaders`](_autosummary/wads.licence_check.html.md#wads.licence_check.MetadataReaders)(read_metadata, read_requires)    | The pair of readers [`check()`](_autosummary/wads.licence_check.html.md#wads.licence_check.check) walks the closure with. |
| [`SelfCheck`](_autosummary/wads.licence_check.html.md#wads.licence_check.SelfCheck)(caught, uncovered_families)            | What a policy proved about itself before it was allowed to report.                                   |
| [`Status`](_autosummary/wads.licence_check.html.md#wads.licence_check.Status)()                                         | The verdicts a distribution can receive.                                                             |
| [`Verdict`](_autosummary/wads.licence_check.html.md#wads.licence_check.Verdict)(name, status[, declaration, note])       | One distribution's standing against the policy.                                                      |

### Exceptions

| [`DetectorError`](_autosummary/wads.licence_check.html.md#wads.licence_check.DetectorError)   | The live policy cannot detect anything, so its green result means nothing.   |
|------------------------------------------------------------------|------------------------------------------------------------------------------|

### wads.licence_check.ALL_EXTRAS *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= '\*'*

`include_extras` value meaning “every optional-dependency group”.

### wads.licence_check.CANARY_FAMILIES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('LGPL', 'GPL', 'AGPL', 'Nethack')*

The families [`COPYLEFT_CANARIES`](_autosummary/wads.licence_check.html.md#wads.licence_check.COPYLEFT_CANARIES) covers, in declaration order.

### wads.licence_check.CLEAN_STATUSES *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'allowed', 'excepted', 'not-applicable'})*

Statuses that never fail a run. `NOT_INSTALLED` is deliberately absent:
a hard dependency the check could not read is the same confident-green
failure as reading the wrong environment. A dependency gated on an
environment marker gets `NOT_APPLICABLE` instead, which is clean.

### wads.licence_check.COPYLEFT_CANARIES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Canary](_autosummary/wads.licence_check.html.md#wads.licence_check.Canary), ...]* *= (('LGPL', 'argh / PyGithub (legacy LGPL classifier)', 'License :: OSI Approved :: GNU Library or Lesser General Public License (LGPL)'), ('LGPL', 'LGPLv2 classifier', 'License :: OSI Approved :: GNU Lesser General Public License v2 (LGPLv2)'), ('LGPL', 'LGPLv2+ classifier', 'License :: OSI Approved :: GNU Lesser General Public License v2 or later (LGPLv2+)'), ('LGPL', 'LGPLv3 classifier', 'License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)'), ('LGPL', 'LGPLv3+ classifier', 'License :: OSI Approved :: GNU Lesser General Public License v3 or later (LGPLv3+)'), ('LGPL', 'spelled-out LGPL', 'GNU Lesser General Public License'), ('LGPL', 'bare LGPLv3+', 'LGPLv3+'), ('LGPL', 'soxr', 'LGPL-2.1-or-later'), ('GPL', 'GPLv3 classifier', 'License :: OSI Approved :: GNU General Public License v3 (GPLv3)'), ('GPL', 'GPLv2+ classifier', 'License :: OSI Approved :: GNU General Public License v2 or later (GPLv2+)'), ('GPL', 'spelled-out GPL', 'GNU General Public License v2 or later'), ('GPL', 'html2text', 'GPL-3.0-or-later'), ('AGPL', 'AGPLv3+ classifier', 'License :: OSI Approved :: GNU Affero General Public License v3 or later (AGPLv3+)'), ('AGPL', 'AGPLv3 classifier', 'License :: OSI Approved :: GNU Affero General Public License v3'), ('AGPL', 'spelled-out AGPL', 'GNU Affero General Public License v3'), ('AGPL', 'bare AGPLv3', 'AGPLv3'), ('AGPL', 'ultralytics', 'AGPL-3.0'), ('Nethack', 'Nethack GPL classifier', 'License :: OSI Approved :: Nethack General Public License'))*

Real declarations, copied from installed `dist-info` and from the official
trove classifier list, that a policy is measured against. See
[`self_check()`](_autosummary/wads.licence_check.html.md#wads.licence_check.self_check), which requires each FAMILY to be caught whole or not at
all.

The list is deliberately wider than the acronyms: it was hand-picked from the
same mental model as the patterns once, and the four LGPL spellings that
escaped were exactly the ones nobody thought to write down. Every officially
published GPL-family trove classifier spelling is here, plus the bare
acronym-with-version and the fully-spelled-out prose forms.

### *class* wads.licence_check.Canary(family, label, declaration)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

One real licence declaration a policy is measured against.

`family` is what makes the measurement useful. Permitting a whole family
is a coherent stance somebody can take on purpose – LGPL for dynamically
linked libraries is the usual one. Catching *part* of a family is never a
stance: it means the author meant to catch it and the spelling got away.
[`self_check()`](_autosummary/wads.licence_check.html.md#wads.licence_check.self_check) allows the first and refuses the second.

#### declaration *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Alias for field number 2

#### family *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Alias for field number 0

#### label *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Alias for field number 1

### *class* wads.licence_check.ClosureWalk(names, conditional)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

The closure, plus which of its members are reachable only conditionally.

`conditional` is every name that could ONLY be reached by following a
requirement gated on an environment marker (`python_version`,
`sys_platform`, …). Those are the names whose absence from the
environment being read is expected rather than alarming; every other absence
means the check did not get to look at something the project genuinely
requires.

#### conditional *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]*

Alias for field number 1

#### names *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]*

Alias for field number 0

### wads.licence_check.DEPENDENCIES_KEY *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'dependencies'*

`[project]` key holding the hard requirements. Named because two different
absences of it mean two different things – see [`declared_requirements()`](_autosummary/wads.licence_check.html.md#wads.licence_check.declared_requirements).

### wads.licence_check.DFLT_ALLOWED *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('\\\\bMIT\\\\b', '\\\\bBSD\\\\b', '\\\\b0BSD\\\\b', '\\\\bApache[- ]?2', '\\\\bApache Software License\\\\b', '\\\\bISC\\\\b', '\\\\bPython Software Foundation\\\\b', '\\\\bPSF\\\\b', '\\\\bHPND\\\\b', '\\\\bUnlicense\\\\b', '\\\\bCC0\\\\b', '\\\\bZlib\\\\b', '\\\\bBoost Software License\\\\b', '\\\\bBSL[- ]?1\\\\.0\\\\b')*

Permissive families, matched case-insensitively against the declaration.
`\b0BSD\b` is its own entry because `\bBSD\b` cannot reach inside
`0BSD` – there is no word boundary between a digit and a letter – so the
SPDX id of one of the most permissive licences in existence would otherwise
land in UNCLASSIFIED.

### wads.licence_check.DFLT_COPYLEFT *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('\\\\bAGPL', '\\\\bAffero\\\\b', '\\\\bGPL(?![\\\\w.+-]\*\\\\s+with\\\\b)', '\\\\bGNU General Public\\\\b', '\\\\bLGPL', '\\\\bLesser General Public\\\\b', '\\\\bLibrary General Public\\\\b', '\\\\bNethack General Public\\\\b', '\\\\bEUPL\\\\b')*

Reciprocal (copyleft) families.

Every pattern here is anchored at its LEFT edge only, and that asymmetry is
the whole point. `\bGPL` cannot reach inside `LGPL` (there is no word
boundary between `L` and `G`), so LGPL and AGPL need their own entries –
but a TRAILING `\b` on those entries is a hole, not a safeguard: it cannot
match `LGPLv3`, `LGPLv2+` or `AGPLv3`, which is every modern trove
classifier and most SPDX-adjacent free text. A gate built to catch copyleft
spent its first life letting the four commonest LGPL spellings straight
through. [`COPYLEFT_CANARIES`](_autosummary/wads.licence_check.html.md#wads.licence_check.COPYLEFT_CANARIES) now pins all of them.

Every family carries a spelled-out pattern beside its acronym, because the
prose forms (“GNU General Public License v2 or later”) carry no acronym at
all. They are deliberately family-SPECIFIC rather than one broad `General
Public License`: a policy that permits one family and gates on the others is
a coherent stance, and a cross-family pattern makes it inexpressible –
[`self_check()`](_autosummary/wads.licence_check.html.md#wads.licence_check.self_check) would see a family caught in part and refuse to run.

The lookahead on `\bGPL` spares the SPDX `WITH <exception>` spellings
(`GPL-2.0-only WITH Classpath-exception-2.0`, `GPLv2 with linking
exception`) and nothing subtler; anything subtler belongs in `exceptions`,
with a written reason, rather than in a regex nobody will re-derive.

### wads.licence_check.DFLT_FORBIDDEN *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('\\\\bAGPL', '\\\\bAffero\\\\b', '\\\\bGPL(?![\\\\w.+-]\*\\\\s+with\\\\b)', '\\\\bGNU General Public\\\\b', '\\\\bLGPL', '\\\\bLesser General Public\\\\b', '\\\\bLibrary General Public\\\\b', '\\\\bNethack General Public\\\\b', '\\\\bEUPL\\\\b', '\\\\bBusiness Source\\\\b', '\\\\bBUSL\\\\b', '\\\\bSSPL\\\\b', '\\\\bElastic[- ]?(2\\\\.0|License|v2)\\\\b', '(?:\\\\b|-)(?:open)?rail(?:-m)?\\\\b', '\\\\bCC[- ]BY[- ]NC\\\\b', '\\\\bNon[- ]?Commercial\\\\b', '\\\\bProprietary\\\\b')*

What a policy forbids unless it says otherwise.

### wads.licence_check.DFLT_NON_COMMERCIAL *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('\\\\bBusiness Source\\\\b', '\\\\bBUSL\\\\b', '\\\\bSSPL\\\\b', '\\\\bElastic[- ]?(2\\\\.0|License|v2)\\\\b', '(?:\\\\b|-)(?:open)?rail(?:-m)?\\\\b', '\\\\bCC[- ]BY[- ]NC\\\\b', '\\\\bNon[- ]?Commercial\\\\b', '\\\\bProprietary\\\\b')*

Non-commercial / source-available families. These are not copyleft, but they
restrict redistribution or hosting, and a classifier-only gate cannot see
them: Arize Phoenix ships Elastic-2.0 in its `License` field with no trove
classifier at all.

### *class* wads.licence_check.Declaration(text, source)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

What a distribution declares, and *which field* said so.

Carrying the source is not decoration: it is the difference between “argh is
LGPL” and “argh is LGPL according to its trove classifier”, and only the
second is a claim a reader can go and check.

#### *property* is_blank *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

True when the distribution declared nothing usable.

#### source *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Alias for field number 1

#### text *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Alias for field number 0

### *exception* wads.licence_check.DetectorError

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

The live policy cannot detect anything, so its green result means nothing.

### wads.licence_check.EXCEPTION_TABLE_NAME_KEY *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'dependency'*

Keys read off an `[[tool.wads.licence.exceptions]]` array-of-tables entry.
`dependency` and `reason` are required; the rest are adjudication
provenance and are folded into the rendered reason so a reader sees when the
call was made and where to go and argue with it.

### wads.licence_check.EXIT_BREACH *= 1*

Exit codes, so the CI step and a human read the same numbers.

### wads.licence_check.EXIT_ERROR *= 2*

Exit codes, so the CI step and a human read the same numbers.

### wads.licence_check.EXIT_OK *= 0*

Exit codes, so the CI step and a human read the same numbers.

### wads.licence_check.LADDER *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('License-Expression', 'Classifier', 'License')*

The metadata fields the ladder reads, in decreasing order of precision.

### wads.licence_check.LEGACY_POLICY_KEYS *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= mappingproxy({'allow': 'rename it to \`allowed\` (it pairs with \`forbidden\`, where \`allow\` had no counterpart)', 'deny': 'rename it to \`forbidden\`', 'project_licence': "drop it -- the project's own licence is \`[project].license\`, and restating it here is a second source of truth that nothing reads", 'project-licence': "drop it -- the project's own licence is \`[project].license\`, and restating it here is a second source of truth that nothing reads"})*

Keys from the earlier, hand-written table shape that shipped in a couple of
repos before this module existed, mapped to what to do instead.

Two spellings of the same table is worse than either one: a repo written
against the other shape reads as configured and is not. These are rejected
rather than silently aliased – but rejected with the migration, not with a
bare “unknown key”, because the person hitting this did not choose it.

### *class* wads.licence_check.LicencePolicy(allowed=('\\\\bMIT\\\\b', '\\\\bBSD\\\\b', '\\\\b0BSD\\\\b', '\\\\bApache[- ]?2', '\\\\bApache Software License\\\\b', '\\\\bISC\\\\b', '\\\\bPython Software Foundation\\\\b', '\\\\bPSF\\\\b', '\\\\bHPND\\\\b', '\\\\bUnlicense\\\\b', '\\\\bCC0\\\\b', '\\\\bZlib\\\\b', '\\\\bBoost Software License\\\\b', '\\\\bBSL[- ]?1\\\\.0\\\\b'), forbidden=('\\\\bAGPL', '\\\\bAffero\\\\b', '\\\\bGPL(?![\\\\w.+-]\*\\\\s+with\\\\b)', '\\\\bGNU General Public\\\\b', '\\\\bLGPL', '\\\\bLesser General Public\\\\b', '\\\\bLibrary General Public\\\\b', '\\\\bNethack General Public\\\\b', '\\\\bEUPL\\\\b', '\\\\bBusiness Source\\\\b', '\\\\bBUSL\\\\b', '\\\\bSSPL\\\\b', '\\\\bElastic[- ]?(2\\\\.0|License|v2)\\\\b', '(?: \\\\b|-)(?:open)?rail(?:-m)?\\\\b', '\\\\bCC[- ]BY[- ]NC\\\\b', '\\\\bNon[- ]?Commercial\\\\b', '\\\\bProprietary\\\\b'), exceptions=<factory>, include_extras=(), unknown_is_failure=True, unclassified_is_failure=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The rule set a perimeter check is run against.

`exceptions` maps a distribution name to the WRITTEN reason it is
tolerated. Listing beats silence: a name here is a decision somebody made
and can be asked about, where a name quietly missing from `forbidden` is
not.

#### exception_for(name, `/`)

The recorded reason `name` is tolerated, or `''`.

Matched on the PEP 503 normalised name, so a policy written with
`typing_extensions` still clears the distribution installed metadata
calls `typing-extensions`. Getting this wrong is invisible: the
exception simply never applies and the report keeps flagging a name
somebody believes they already adjudicated.

```pycon
>>> LicencePolicy(exceptions={'Ruamel.YAML': 'audited'}).exception_for(
...     'ruamel-yaml')
'audited'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### *classmethod* from_mapping(config, `/`)

Build a policy from a `[tool.wads.licence]` table.

Accepts both TOML-style `include-extras` and Python-style
`include_extras`. An unrecognised key is an error rather than a
silently ignored typo – a misspelt `forbiden` would leave the
perimeter on its defaults while reading as configured.

Value TYPES are checked too, and for the same reason the key names are:
`allowed = "MIT"` used to become the three regexes `M`, `I`, `T`
without a word, and an `exceptions` array-of-tables used to collapse
into `{'dependency': 'reason'}`. Both read as configured. Neither was.

```pycon
>>> policy = LicencePolicy.from_mapping(
...     {'allowed': ['MIT'], 'include-extras': ['*'], 'unknown-is-failure': False}
... )
>>> policy.allowed, policy.include_extras, policy.unknown_is_failure
(('MIT',), ('*',), False)
>>> policy.forbidden == DFLT_FORBIDDEN  # untouched keys keep their defaults
True
```

`exceptions` takes either the terse map or the array-of-tables that
carries an adjudication record (see `_exceptions_mapping()`):

```pycon
>>> LicencePolicy.from_mapping({'exceptions': [
...     {'dependency': 'PyGithub', 'reason': 'Accepted.', 'decided': '2026-08-30'}
... ]}).exception_for('pygithub')
'Accepted. [decided: 2026-08-30]'
```

```pycon
>>> try:
...     LicencePolicy.from_mapping({'forbiden': ['GPL']})
... except ValueError as error:
...     print(error)
unknown [tool.wads.licence] key 'forbiden'; known keys are: allowed, enabled,
exceptions, forbidden, include-extras, unclassified-is-failure, unknown-is-failure
```

A key from the earlier hand-written table shape is rejected with the
migration rather than with a bare “unknown key”:

```pycon
>>> try:
...     LicencePolicy.from_mapping({'allow': ['MIT']})
... except ValueError as error:
...     print(error)
[tool.wads.licence] key 'allow' is from the earlier table shape: rename it to
`allowed` (it pairs with `forbidden`, where `allow` had no counterpart)
```

* **Return type:**
  [`LicencePolicy`](_autosummary/wads.licence_check.html.md#wads.licence_check.LicencePolicy)

#### *classmethod* from_pyproject(pkg_dir='.', `/`, `*`, pyproject=None)

The policy declared in `[tool.wads.licence]`, or the defaults.

* **Return type:**
  [`LicencePolicy`](_autosummary/wads.licence_check.html.md#wads.licence_check.LicencePolicy)

#### matched_allowed(declaration, `/`)

The first permissive pattern `declaration` matches, or `''`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### matched_forbidden(declaration, `/`)

The first forbidden pattern `declaration` matches, or `''`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### permissive_option(declaration, `/`)

A disjunct of `declaration` that is permissive and not forbidden.

SPDX’s `OR` is a genuine choice offered to the recipient, so a
declaration is only as restrictive as its most permissive option. Reading
the whole string as one blob gets that backwards – `marisa-trie`
declares `MIT AND (BSD-2-Clause OR LGPL-2.1-or-later)` and was failed on
the option nobody has to take:

```pycon
>>> LicencePolicy().permissive_option('MIT AND (BSD-2-Clause OR LGPL-2.1-or-later)')
'MIT AND (BSD-2-Clause'
```

When every option is restricted there is nothing to pick, and the
declaration stands as it is:

```pycon
>>> LicencePolicy().permissive_option('LGPL-2.1-only OR MPL-1.1')
''
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### *class* wads.licence_check.LicenceReport(policy, declared, verdicts, canaries=(), uncovered_families=(), pkg_dir='.')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a run found: the closure it walked, and a verdict for every member.

#### as_dict()

A JSON-serialisable view, for fleet-wide sweeps.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### *property* closure *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]*

Every distribution the walk reached.

#### *property* failures *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[Verdict](_autosummary/wads.licence_check.html.md#wads.licence_check.Verdict), ...]*

The verdicts that make this run fail, under this policy.

#### of_status(\*statuses)

Every verdict whose status is one of `statuses`.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Verdict`](_autosummary/wads.licence_check.html.md#wads.licence_check.Verdict), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

#### *property* ok *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the perimeter holds.

#### render()

A human-readable report, failures first.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### *property* stale_exceptions *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]*

Recorded exceptions for distributions the walk never reached.

An exception for a distribution that has left the tree is stale advice,
and one whose licence has since changed is worse: it reads as
adjudicated when nobody has looked at the current terms. Reported, not
failed – an extra is often the reason, and breaking a build over a
tidiness issue is how gates get switched off.

### *class* wads.licence_check.MetadataReaders(read_metadata, read_requires)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

The pair of readers [`check()`](_autosummary/wads.licence_check.html.md#wads.licence_check.check) walks the closure with.

#### read_metadata *: [Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[str](https://docs.python.org/3/builtins/stdtypes.html#str)], [Any](https://docs.python.org/3/library/typing.html#typing.Any)]*

Alias for field number 0

#### read_requires *: [Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[[str](https://docs.python.org/3/builtins/stdtypes.html#str)], [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[list](https://docs.python.org/3/builtins/stdtypes.html#list)]]*

Alias for field number 1

### wads.licence_check.PERMISSIVE_CANARIES *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('MIT', 'BSD-3-Clause', '0BSD', 'Apache-2.0', 'Apache Software License', 'ISC', 'BSL-1.0', 'License :: OSI Approved :: Boost Software License 1.0 (BSL-1.0)')*

Real declarations that any usable policy must still clear. A policy that
flags these is not strict, it is broken, and it would fail every repo.
`BSL-1.0` is the Boost Software License, permissive and OSI-approved –
it is here because a `\bBSL\b` pattern aimed at the Business Source
License (`BUSL-1.1`) flags it, and that pattern shipped once already.

### wads.licence_check.POLICY_TOML_KEYS *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('enabled', 'allowed', 'forbidden', 'exceptions', 'include-extras', 'unknown-is-failure', 'unclassified-is-failure')*

TOML keys accepted in `[tool.wads.licence]`. `enabled` is read by
[`wads.ci_config`](_autosummary/wads.ci_config.html.md#module-wads.ci_config) for the CI gate rather than by the policy itself.

### wads.licence_check.POLICY_TOML_PATH *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]* *= ('tool', 'wads', 'licence')*

Where the policy lives in `pyproject.toml`.

### *class* wads.licence_check.SelfCheck(caught, uncovered_families)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

What a policy proved about itself before it was allowed to report.

#### caught *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]*

Alias for field number 0

#### uncovered_families *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), ...]*

Alias for field number 1

### *class* wads.licence_check.Status

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The verdicts a distribution can receive. Not an Enum: these are printed.

### wads.licence_check.THIS_ENVIRONMENT *= (<function metadata>, <function requires>)*

Readers bound to the interpreter running this module.

### wads.licence_check.UNKNOWN_DECLARATIONS *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)[[str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= frozenset({'', 'NOASSERTION', 'NONE', 'UNKNOWN'})*

the
terms may live in a repo file no scanner reads, which is exactly where LGPL
and non-commercial model weights have been found hiding.

* **Type:**
  Declarations that say nothing. Blank is not “fine”, it is *unaudited*

### *class* wads.licence_check.Verdict(name, status, declaration=('', ''), note='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One distribution’s standing against the policy.

#### *property* is_clean *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether this verdict is one that never fails a run.

### wads.licence_check.check(pkg_dir='.', /, \*, policy=None, readers=(<function metadata>, <function requires>))

Audit a project’s installed dependency closure against its policy.

`policy=None` loads `[tool.wads.licence]` from the project’s
`pyproject.toml`, falling back to the module defaults.

Raises [`DetectorError`](_autosummary/wads.licence_check.html.md#wads.licence_check.DetectorError) before reading anything if the live policy
could not detect every known-copyleft canary declaration, if the project does
not declare its dependencies statically, and again if not one declared
dependency is installed – all states in which a green result would be a lie
rather than a finding.

A dependency that IS declared and is NOT installed here is a failure, not a
footnote: it is a piece of the perimeter nobody looked at, and the previous
all-or-nothing refusal let one installed survivor turn three unread copyleft
dependencies into a green. The one honest exception is a requirement gated on
an environment marker (`tomli; python_version < "3.11"`), which gets
`NOT_APPLICABLE` and is reported without failing.

* **Return type:**
  [`LicenceReport`](_autosummary/wads.licence_check.html.md#wads.licence_check.LicenceReport)

### wads.licence_check.closure(names, /, \*, read_requires=<function requires>, include_extras=())

`names` PLUS everything they pull in, as INSTALLED in this environment.

Checking only the declared names is a smaller claim than it reads as:
`pip install <pkg>` installs their transitive closure, and a copyleft
distribution three levels down is exactly as much a part of what a
downstream consumer inherits.

By default the walk skips requirements gated on `extra == "..."`, because
a bare install does not take them – unless a requirement explicitly asks
for that extra in brackets (e.g. `a[fast]`). `include_extras=('*',)`
takes all extras; a tuple of names takes those.

```pycon
>>> tree = {
...     'citeget': ['html2text', 'requests', 'pytest; extra == "test"'],
...     'html2text': [],
...     'requests': ['certifi'],
...     'certifi': [],
... }
>>> closure(['citeget'], read_requires=tree.get)
('certifi', 'citeget', 'html2text', 'requests')
>>> closure(['citeget[test]'], read_requires=tree.get)
('certifi', 'citeget', 'html2text', 'pytest', 'requests')
>>> closure(['citeget'], read_requires=tree.get, include_extras=('test',))
('certifi', 'citeget', 'html2text', 'pytest', 'requests')
```

An uninstalled name simply ends that branch – it is still reported by
[`check()`](_autosummary/wads.licence_check.html.md#wads.licence_check.check), but it cannot contribute requirements it does not have:

```pycon
>>> closure(['citeget', 'nowhere'], read_requires=tree.get)
('certifi', 'citeget', 'html2text', 'nowhere', 'requests')
```

[`walk_closure()`](_autosummary/wads.licence_check.html.md#wads.licence_check.walk_closure) is the same walk, and additionally says which members
are reachable only through an environment-marker-gated requirement.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### wads.licence_check.declare(dist_name, /, \*, read_metadata=<function metadata>)

The DECLARATION, in order of precision – never the licence document.

`read_metadata` is the seam onto the metadata source; it must return
something with `.get` / `.get_all`, which is what both
[`importlib.metadata.metadata()`](https://docs.python.org/3/library/importlib.metadata.html#importlib.metadata.metadata) and a parsed `METADATA` email message
give you.

```pycon
>>> from email import message_from_string
>>> def fake(name, records=None):
...     return message_from_string(records[name])
>>> import functools
>>> records = {
...     'click': 'License-Expression: BSD-3-Clause\n',
...     'argh': ('Classifier: License :: OSI Approved :: '
...              'GNU Library or Lesser General Public License (LGPL)\n'),
...     'i2': 'License: Apache Software License\n',
... }
>>> read = functools.partial(fake, records=records)
>>> declare('click', read_metadata=read)
Declaration(text='BSD-3-Clause', source='License-Expression')
>>> declare('i2', read_metadata=read)
Declaration(text='Apache Software License', source='License')
>>> declare('argh', read_metadata=read).source
'Classifier'
```

The free-text field is read ONE LINE deep. numpy’s field is the whole
48k-character licence document, and it contains an LGPL URL for a vendored
component’s notice – substring-scanning it reports BSD-3-Clause numpy as
copyleft:

```pycon
>>> numpy_field = 'Copyright (c) 2005-2024, NumPy Developers.\n  http://x/lgpl'
>>> read_numpy = functools.partial(fake, records={'numpy': f'License: {numpy_field}'})
>>> declare('numpy', read_metadata=read_numpy).text
'Copyright (c) 2005-2024, NumPy Developers.'
```

* **Return type:**
  [`Declaration`](_autosummary/wads.licence_check.html.md#wads.licence_check.Declaration)

### wads.licence_check.declared_dependencies(pkg_dir='.', `/`, `*`, include_extras=(), pyproject=None)

Every distribution the project DECLARES, read from `pyproject.toml`.

Derived, never restated: a dependency added to `pyproject.toml` and
forgotten in a hand-written list is a dependency the perimeter never looks
at, and the perimeter reads as green either way.

[`declared_requirements()`](_autosummary/wads.licence_check.html.md#wads.licence_check.declared_requirements) without the version specifiers and markers.

```pycon
>>> declared_dependencies(pyproject={'project': {
...     'dependencies': ['html2text', 'requests>=2'],
...     'optional-dependencies': {'test': ['pytest']},
... }})
('html2text', 'requests')
>>> declared_dependencies(include_extras=('test',), pyproject={'project': {
...     'dependencies': ['html2text'],
...     'optional-dependencies': {'test': ['pytest']},
... }})
('html2text', 'pytest')
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### wads.licence_check.declared_licence(dist_name, /, \*, read_metadata=<function metadata>)

The declared licence text alone – [`declare()`](_autosummary/wads.licence_check.html.md#wads.licence_check.declare) without the source.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.licence_check.declared_requirements(pkg_dir='.', `/`, `*`, include_extras=(), pyproject=None)

Every REQUIREMENT STRING the project declares, markers and all.

Requirement strings rather than bare names, because the marker is the
information: `tomli; python_version < "3.11"` being absent from a 3.12
environment is expected, and `html2text` being absent is the check not
having looked.

Parsed with a real TOML parser rather than scanned as text. That is not a
style preference: a text scan that ends the `dependencies` array at the
first `]` stops at the first requirement carrying an extra
(`"uvicorn[standard]"`) and silently drops every name below it – one line
disarming the whole check. A parser cannot have that bug.

An ABSENT `dependencies` key, or one listed in `dynamic`, is refused
rather than read as zero. `dependencies = []` is a project saying it has
none; a missing key is a project whose requirements live somewhere this
function cannot see (`setup.py`, `requirements.txt`), and reporting
“declared: 0 … PERIMETER HOLDS” over it is the confident-green failure this
module exists to stop.

```pycon
>>> declared_requirements(pyproject={'project': {
...     'dependencies': ['html2text', 'requests>=2'],
...     'optional-dependencies': {'test': ['pytest']},
... }})
('html2text', 'requests>=2')
>>> try:
...     declared_requirements(pyproject={'project': {
...         'name': 'x', 'dynamic': ['dependencies']}})
... except DetectorError as error:
...     print(str(error)[:58])
this project lists `dependencies` in [project].dynamic, so
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### wads.licence_check.has_environment_marker(requirement, `/`)

Whether a requirement is gated on an ENVIRONMENT marker, not just an extra.

This is the one honest reason a declared dependency can be missing from the
environment being read. The gate runs on one interpreter, on one OS, so a
dependency gated on `python_version < "3.11"` or `sys_platform ==
"win32"` is structurally invisible – and an absent-but-required
distribution is the same confident-green failure as reading the wrong
environment altogether. Telling the two apart is what lets one be a note and
the other a failure.

```pycon
>>> has_environment_marker('tomli>=1.0.0; python_version < "3.11"')
True
>>> has_environment_marker('pytest; extra == "test"')
False
>>> has_environment_marker('requests>=2')
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.licence_check.main(argv=None)

Console-script entry point. Returns the process exit code.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### wads.licence_check.normalise(name)

PEP 503 normalisation, so `ruamel.yaml` and `ruamel-yaml` are one name.

```pycon
>>> normalise('Ruamel.YAML')
'ruamel-yaml'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.licence_check.read_pyproject(pkg_dir='.')

Parse `pyproject.toml` from a directory (or a direct path to the file).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.licence_check.readers_for(search_path, `/`)

Metadata readers that see the distributions installed on `search_path`.

```pycon
>>> import sys
>>> readers = readers_for(sys.path)
>>> readers.read_metadata('wads')['Name']
'wads'
```

* **Return type:**
  [`MetadataReaders`](_autosummary/wads.licence_check.html.md#wads.licence_check.MetadataReaders)

### wads.licence_check.requirement_extra(requirement)

The first extra a requirement is conditional on, or `''` if hard.

```pycon
>>> requirement_extra('anthropic; extra == "vision"')
'vision'
>>> requirement_extra('pydantic>=2')
''
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.licence_check.requirement_extras(requirement)

The PEP 685 normalised extras requested on a requirement, in order.

```pycon
>>> requirement_extras('uvicorn[standard]>=0.20; python_version >= "3.9"')
('standard',)
>>> requirement_extras('httpx[http2, Socks_5]>=0.27')
('http2', 'socks-5')
>>> requirement_extras('requests>=2')
()
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### wads.licence_check.requirement_name(requirement)

The distribution name out of a `Requires-Dist` / requirement string.

```pycon
>>> requirement_name('uvicorn[standard]>=0.20; python_version >= "3.9"')
'uvicorn'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.licence_check.search_path_of(python_executable, `/`)

The `sys.path` of ANOTHER interpreter, so its packages can be read.

This is what lets the CI gate run the tool from an isolated `uvx`
environment while auditing the project’s own `.venv`. Without it the tool
would read *its own* dependencies and report a confident, wrong green.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis)]

### wads.licence_check.self_check(policy, `/`)

Prove the policy still detects, and still discriminates. Or refuse to run.

Three failure modes, all observed. A policy whose `forbidden` list has been
emptied reports every repo clean and nobody notices, because every other
assertion in a licence check only ever says that *nothing* matched. A policy
so broad it flags `MIT` fails every repo, which gets the gate switched off
within the day. And – the one that actually shipped – a policy that catches
*some* spellings of a family while missing the commonest ones reads as a pass
on the strength of the spellings it does catch.

So the bar is per FAMILY, caught whole or not at all. Permitting a family
outright is a stance somebody can take on purpose and defend; catching four
of a family’s nine spellings is never a stance, it is the bug. A family
nobody covers is reported rather than assumed – see
`LicenceReport.uncovered_families`, which puts it in every run’s output
so “we do not gate on GPL here” is a visible fact rather than an inference.

```pycon
>>> checked = self_check(LicencePolicy())
>>> len(checked.caught) == len(COPYLEFT_CANARIES), checked.uncovered_families
(True, ())
```

Dropping a whole family is allowed, and is then stated out loud:

```pycon
>>> lgpl_ok = LicencePolicy(forbidden=tuple(
...     p for p in DFLT_FORBIDDEN if 'LGPL' not in p and 'Lesser' not in p))
>>> self_check(lgpl_ok).uncovered_families
('LGPL',)
```

Catching only PART of a family is not. This is the shape of the real bug:
`\bLGPL\b` catches the legacy classifier and misses `LGPLv3`:

```pycon
>>> try:
...     self_check(LicencePolicy(forbidden=(r'\bAGPL', r'\bGNU Affero\b',
...                                        r'\bLGPL\b')))
... except DetectorError as error:
...     print('LGPLv3 classifier' in str(error))
True
```

A policy that detects nothing refuses to report:

```pycon
>>> try:
...     self_check(LicencePolicy(forbidden=()))
... except DetectorError as error:
...     print(str(error)[:52])
this policy's `forbidden` patterns catch none of the
```

And so does one broad enough to flag everything:

```pycon
>>> try:
...     self_check(LicencePolicy(forbidden=(r'\bAGPL', r'\bApache\b')))
... except DetectorError as error:
...     print('over-broad, and it names what it wrongly flagged:',
...           'Apache-2.0' in str(error))
over-broad, and it names what it wrongly flagged: True
```

* **Return type:**
  [`SelfCheck`](_autosummary/wads.licence_check.html.md#wads.licence_check.SelfCheck)

### wads.licence_check.verdict(name, /, \*, policy, read_metadata=<function metadata>, conditional=False)

Judge one distribution against `policy`.

An adjudicated exception wins over everything, including a forbidden match:
that is what recording one *means*, and the reason travels with it.

```pycon
>>> from email import message_from_string
>>> import functools
>>> records = {'html2text': 'License-Expression: GPL-3.0-or-later\n',
...            'requests': 'License-Expression: Apache-2.0\n',
...            'certifi': 'License-Expression: MPL-2.0\n',
...            'mystery': 'Name: mystery\n'}
>>> read = functools.partial(lambda n, r: message_from_string(r[n]), r=records)
>>> verdict('html2text', policy=LicencePolicy(), read_metadata=read).status
'forbidden'
>>> verdict('requests', policy=LicencePolicy(), read_metadata=read).status
'allowed'
```

MPL-2.0 is deliberately neither: it is file-level weak copyleft, so it is
not forbidden, and it matches no permissive family either. It surfaces as
`unclassified` – a decision to make, not a build to break.

```pycon
>>> verdict('certifi', policy=LicencePolicy(), read_metadata=read).status
'unclassified'
>>> verdict('mystery', policy=LicencePolicy(), read_metadata=read).status
'unknown'
```

A declaration matching a forbidden AND a permissive pattern is not simply
forbidden. Where SPDX’s `OR` says the recipient picks, the permissive pick
is taken; where the two spellings merely sit side by side – which is what
joining a distribution’s `License ::` classifiers produces – nobody knows
which applies to which file, so it becomes a question rather than a failure:

```pycon
>>> both = {'marisa-trie': ('License-Expression: '
...                         'MIT AND (BSD-2-Clause OR LGPL-2.1-or-later)\n'),
...         'docutils': ('Classifier: License :: Public Domain\n'
...                      'Classifier: License :: OSI Approved :: BSD License\n'
...                      'Classifier: License :: OSI Approved :: '
...                      'GNU General Public License (GPL)\n')}
>>> read_both = functools.partial(lambda n, r: message_from_string(r[n]), r=both)
>>> verdict('marisa-trie', policy=LicencePolicy(), read_metadata=read_both).status
'allowed'
>>> verdict('docutils', policy=LicencePolicy(), read_metadata=read_both).status
'unclassified'
```

* **Return type:**
  [`Verdict`](_autosummary/wads.licence_check.html.md#wads.licence_check.Verdict)

### wads.licence_check.walk_closure(requirements, /, \*, read_requires=<function requires>, include_extras=())

The closure of `requirements` (raw requirement strings), marked up.

```pycon
>>> tree = {'app': ['requests', 'tomli; python_version < "3.11"'],
...         'requests': ['certifi'], 'certifi': [], 'tomli': []}
>>> walk = walk_closure(['app'], read_requires=tree.get)
>>> walk.names
('app', 'certifi', 'requests', 'tomli')
>>> sorted(walk.conditional)
['tomli']
```

* **Return type:**
  [`ClosureWalk`](_autosummary/wads.licence_check.html.md#wads.licence_check.ClosureWalk)


# _autosummary/wads.licensing.html.md

# wads.licensing

Licensing

### Functions

| `get_licenses`([refresh])                                                                         |                                                                                                                             |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------|
| [`get_licenses_from_github`](_autosummary/wads.licensing.html.md#wads.licensing.get_licenses_from_github)()                       | get_licenses_json_from_github You need to have a github token placed in the right place for this! See pygithub for details. |
| `license_body`([license, ...])                                                                    |                                                                                                                             |
| `license_info`([license, ...])                                                                    |                                                                                                                             |
| `licenses_dict`([refresh])                                                                        |                                                                                                                             |
| [`require_license`](_autosummary/wads.licensing.html.md#wads.licensing.require_license)(license)                         | The `license_info` of `license`, or a `ValueError` naming the closest keys.                                                 |
| [`resolve_author`](_autosummary/wads.licensing.html.md#wads.licensing.resolve_author)([author, pyproject_authors, url]) | Resolve the author name following a priority chain.                                                                         |
| [`substitute_license_placeholders`](_autosummary/wads.licensing.html.md#wads.licensing.substitute_license_placeholders)(license_text)    | Replace placeholders in license text with actual values.                                                                    |

### wads.licensing.get_licenses_from_github()

get_licenses_json_from_github
You need to have a github token placed in the right place for this!
See pygithub for details.

```text
license_jsons = get_licenses_json_from_github()
```

### wads.licensing.require_license(license)

The `license_info` of `license`, or a `ValueError` naming the closest keys.

`license` is a key, name or SPDX id, in any case, or a name
[`wads.toml_util.pep639_license()`](_autosummary/wads.toml_util.html.md#wads.toml_util.pep639_license) knows (`Apache Software License`). An
unknown one used to print the key list and carry on to write an empty LICENSE
(issue #237).

```pycon
>>> require_license("mit")["spdx_id"], require_license("APACHE-2.0")["key"]
('MIT', 'apache-2.0')
>>> require_license("Apache Software License")["key"]
'apache-2.0'
>>> require_license("apach")
Traceback (most recent call last):
  ...
ValueError: 'apach' is not a valid licence key; closest: apache-2.0 (...
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.licensing.resolve_author(author=None, pyproject_authors=None, url=None)

Resolve the author name following a priority chain.

Priority order:

1. If author is explicitly provided, use it
2. If pyproject_authors is provided, use the first author’s name
3. If url is a GitHub URL, extract the org/user from it
4. If WADS_DFLT_AUTHOR env variable is set, use it
5. Return placeholder if nothing else works

* **Parameters:**
  * **author** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Explicitly provided author name
  * **pyproject_authors** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]) – List of author dicts from pyproject.toml
  * **url** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Project URL (e.g., GitHub URL)
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  Resolved author name or placeholder

```pycon
>>> resolve_author(author='John Doe')
'John Doe'
>>> resolve_author(pyproject_authors=[{'name': 'Jane Smith'}])
'Jane Smith'
>>> resolve_author(url='https://github.com/myorg/myrepo')
'myorg'
```

### wads.licensing.substitute_license_placeholders(license_text, author=None, year=None)

Replace placeholders in license text with actual values.

Common placeholders:

- [yyyy], [year] -> current year
- [fullname], [name of copyright owner] -> author name
- 1. -> © (optional enhancement)

* **Parameters:**
  * **license_text** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – License text with placeholders
  * **author** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Author/copyright owner name (if None, placeholder remains)
  * **year** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]) – Year for copyright (if None, uses current year)
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  License text with substituted values

```pycon
>>> text = "Copyright [yyyy] [fullname]"
>>> result = substitute_license_placeholders(text, author='John', year=2025)
>>> result
'Copyright 2025 John'
```


# _autosummary/wads.migration.html.md

# wads.migration

Migration tools for converting old setuptools/CI configurations to modern formats.

This module provides functions to migrate:

- setup.cfg files to pyproject.toml (hatching format)
- Old GitHub CI workflows to modern 2025 format

Key Functions:
: migrate_setuptools_to_hatching: Convert setup.cfg to pyproject.toml
  migrate_github_ci_old_to_new: Convert old CI scripts to new format

### Example

```pycon
>>> from wads.migration import migrate_setuptools_to_hatching
>>> # From a file (use actual file path)
>>> pyproject = migrate_setuptools_to_hatching('setup.cfg')
>>>
>>> # From a dict with complete metadata
>>> cfg = {
...     'metadata': {
...         'name': 'myproject',
...         'version': '0.1.0',
...         'description': 'A sample project',
...         'url': 'https://github.com/user/myproject',
...         'license': 'MIT'
...     }
... }
>>> result = migrate_setuptools_to_hatching(cfg)
>>> 'name = "myproject"' in result
True
```

### Functions

| [`analyze_manifest_in`](_autosummary/wads.migration.html.md#wads.migration.analyze_manifest_in)(manifest_path)                | Analyze MANIFEST.in file and provide migration guidance for Hatchling.                                             |
|----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------|
| [`carry_ci_env_into_pyproject`](_autosummary/wads.migration.html.md#wads.migration.carry_ci_env_into_pyproject)(ci_text, ...[, ...])  | Merge secret-backed env vars from `ci_text` into `[tool.wads.ci.env]`.                                             |
| [`dropped_infra_ci_env_vars`](_autosummary/wads.migration.html.md#wads.migration.dropped_infra_ci_env_vars)(ci_text)                | The `{ENV_VAR: SECRET_NAME}` entries [`extract_ci_env_vars()`](_autosummary/wads.migration.html.md#wads.migration.extract_ci_env_vars) drops. |
| [`extract_ci_env_vars`](_autosummary/wads.migration.html.md#wads.migration.extract_ci_env_vars)(ci_text)                      | Extract secret-backed env vars from a CI workflow's `env:` blocks.                                                 |
| [`extract_ci_variable_env_vars`](_autosummary/wads.migration.html.md#wads.migration.extract_ci_variable_env_vars)(ci_text)             | `{ENV_VAR: VARIABLE_NAME}` for `env:` entries read from `${{ vars.X }}`.                                           |
| [`git_remote_https_url`](_autosummary/wads.migration.html.md#wads.migration.git_remote_https_url)(project_dir)                 | The `origin` remote of *project_dir* as an `https://` URL, or `None`.                                              |
| [`main`](_autosummary/wads.migration.html.md#wads.migration.main)()                                            | CLI entry point for wads migration tools.                                                                          |
| [`migrate_ci_to_stub`](_autosummary/wads.migration.html.md#wads.migration.migrate_ci_to_stub)([old_ci, pin, transport, ...]) | Return the SSOT stub CI workflow that calls i2mint/wads's reusable uv-ci.                                          |
| [`migrate_ci_to_uv`](_autosummary/wads.migration.html.md#wads.migration.migrate_ci_to_uv)(old_ci, \*[, defaults])          | Migrate a CI workflow (old or 2025 format) to the uv-based template.                                               |
| [`migrate_github_ci_old_to_new`](_autosummary/wads.migration.html.md#wads.migration.migrate_github_ci_old_to_new)(old_ci[, defaults])  | Migrate old GitHub CI script to new 2025 format.                                                                   |
| [`migrate_setuptools_to_hatching`](_autosummary/wads.migration.html.md#wads.migration.migrate_setuptools_to_hatching)(setup_cfg[, ...])  | Migrate setup.cfg to pyproject.toml format using hatching.                                                         |
| [`stale_docsrc`](_autosummary/wads.migration.html.md#wads.migration.stale_docsrc)(project_dir)                         | Return `docsrc/` if its `conf.py` (old wads template) reads `setup.cfg`.                                           |

### Exceptions

| [`MigrationError`](_autosummary/wads.migration.html.md#wads.migration.MigrationError)   | Raised when migration cannot be completed due to missing or unmapped data.   |
|-------------------------------------------------------------------|------------------------------------------------------------------------------|

### *exception* wads.migration.MigrationError

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

Raised when migration cannot be completed due to missing or unmapped data.

### wads.migration.analyze_manifest_in(manifest_path)

Analyze MANIFEST.in file and provide migration guidance for Hatchling.

* **Parameters:**
  **manifest_path** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]) – Path to MANIFEST.in file
* **Returns:**
  - exists: bool - whether file exists
  - needs_migration: bool - whether migration is needed
  - directives: list of (command, pattern) tuples
  - recommendations: list of strings with migration guidance
  - hatchling_config: suggested pyproject.toml configuration
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### Example

```pycon
>>> # If MANIFEST.in doesn't exist
>>> result = analyze_manifest_in('nonexistent/MANIFEST.in')
>>> result['exists']
False
>>> result['needs_migration']
False
```

### wads.migration.carry_ci_env_into_pyproject(ci_text, pyproject_path, `*`, kind='extra', report_dropped=None)

Merge secret-backed env vars from `ci_text` into `[tool.wads.ci.env]`.

Adds only env vars not already declared (in any bucket), into the `kind`
bucket (default `extra` — available-if-set, never fails the build), and
records a `secret_aliases` entry when the env var name differs from the
backing secret. Returns the list of newly-added var names (`[]` if there
was nothing to carry). This is what makes `ci-to-stub` / `ci-to-uv`
*lossless*: secrets wired only in the old workflow YAML are preserved in
`pyproject.toml` instead of silently dropped.

Env vars read from a repository variable (`${{ vars.X }}`) are carried
the same way and also recorded in `[tool.wads.ci.env].variables`, so stub
rendering knows they need no secrets transport (#125, see #107).

Infra-secret-backed env vars (see [`extract_ci_env_vars()`](_autosummary/wads.migration.html.md#wads.migration.extract_ci_env_vars)) are the one
deliberate exception; `report_dropped` receives them as
`{ENV_VAR: SECRET_NAME}` (default: a note on stderr).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.migration.dropped_infra_ci_env_vars(ci_text)

The `{ENV_VAR: SECRET_NAME}` entries [`extract_ci_env_vars()`](_autosummary/wads.migration.html.md#wads.migration.extract_ci_env_vars) drops.

These are env vars backed by an infra secret (publish token, GitHub
token), under their own name or an alias. A migration reports them so a
dropped `UV_PUBLISH_TOKEN` is never a silent surprise (issue #110).

```pycon
>>> dropped_infra_ci_env_vars('''
... jobs:
...   publish:
...     steps:
...       - run: uv publish
...         env:
...           UV_PUBLISH_TOKEN: ${{ secrets.PYPI_PASSWORD }}
... ''')
{'UV_PUBLISH_TOKEN': 'PYPI_PASSWORD'}
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.migration.extract_ci_env_vars(ci_text)

Extract secret-backed env vars from a CI workflow’s `env:` blocks.

Returns a mapping `{ENV_VAR: SECRET_NAME}` for every workflow/job/step
`env:` entry whose value references `${{ secrets.X }}`. This is the
per-repo signal of which secrets the tests actually consume.

Deliberately excluded:

* Literal env vars (`PROJECT_NAME`, `LOG_LEVEL: DEBUG` …) — no secret ref.
* Infra secrets (`GITHUB_TOKEN`, `PYPI_PASSWORD`, `TEST_PYPI_PASSWORD`)
  and any other publish credential (`TWINE_PASSWORD`, `PYPI_API_TOKEN`
  …, see `wads.scripts.export_ci_env.is_publish_credential`), by env-var
  name *or* by backing secret, in any case: `UV_PUBLISH_TOKEN:
  ${{ secrets.PYPI_PASSWORD }}` in a publish step is dropped, since
  carrying it would hand the PyPI token to the test jobs (issue #110).
  [`dropped_infra_ci_env_vars()`](_autosummary/wads.migration.html.md#wads.migration.dropped_infra_ci_env_vars) lists what was dropped.
* Reusable-workflow `secrets:` pass-through blocks — that’s *transport*,
  not a signal of usage, and scanning it would re-introduce the very
  over-assignment the new model removes.

```pycon
>>> ci = '''
... env:
...   PROJECT_NAME: myproj
...   OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY || '' }}
...   HF_TOKEN: ${{ secrets.HF_WRITE_TOKEN }}
... jobs:
...   publish:
...     steps:
...       - uses: x
...         with:
...           pypi-token: ${{ secrets.PYPI_PASSWORD }}
...       - run: uv publish
...         env:
...           UV_PUBLISH_TOKEN: ${{ secrets.PYPI_PASSWORD }}
... '''
>>> extract_ci_env_vars(ci) == {
...     "OPENAI_API_KEY": "OPENAI_API_KEY", "HF_TOKEN": "HF_WRITE_TOKEN"}
True
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.migration.extract_ci_variable_env_vars(ci_text)

`{ENV_VAR: VARIABLE_NAME}` for `env:` entries read from `${{ vars.X }}`.

The repository-variable counterpart of [`extract_ci_env_vars()`](_autosummary/wads.migration.html.md#wads.migration.extract_ci_env_vars) (#125).
An entry that also reads a secret (`${{ secrets.X || vars.X }}`, either
order) counts as a secret there, not here, and so does a name that any
other `env:` block reads from a secret: recording it as a variable would
take the secret out of the stub’s transport. Infra names are dropped as
there.

```pycon
>>> extract_ci_variable_env_vars('''
... env:
...   COSMO_TEST_LEVEL: ${{ vars.COSMO_TEST_LEVEL }}
...   LEVEL: ${{ vars.OTHER_LEVEL || '1' }}
...   BOTH: ${{ secrets.BOTH || vars.BOTH }}
...   EITHER: ${{ vars.EITHER || secrets.EITHER }}
... ''') == {"COSMO_TEST_LEVEL": "COSMO_TEST_LEVEL", "LEVEL": "OTHER_LEVEL"}
True
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.migration.git_remote_https_url(project_dir)

The `origin` remote of *project_dir* as an `https://` URL, or `None`.

```pycon
>>> git_remote_https_url(None) is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.migration.main()

CLI entry point for wads migration tools.

### wads.migration.migrate_ci_to_stub(old_ci=None, `*`, pin='@master', transport=None, trigger_mode=None, run_ci_marker=None, paths=None, secret_names=None)

Return the SSOT stub CI workflow that calls i2mint/wads’s reusable uv-ci.

The stub is ~5 lines and replaces a repo’s full inline CI with a single
`uses:` of `i2mint/wads/.github/workflows/uv-ci.yml`. All per-repo
configuration continues to come from `[tool.wads.ci.*]` in
`pyproject.toml` — the reusable workflow reads it via the
`i2mint/wads/actions/read-ci-config` action.

* **Parameters:**
  * **old_ci** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]) – Optional path or content of the existing CI workflow. Used to
    locate a nearby pyproject.toml, whose `[tool.wads.ci.env]` decides
    which secrets the default named transport passes.
  * **pin** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The wads ref the stub points at. Defaults to `"@master"`
    (floats with wads). For release-sensitive repos, pin to a tag,
    e.g. `pin="@0.2.15"` (wads tags have no `v` prefix). With the
    JSON transport the pinned ref’s `uv-ci.yml` must declare
    `WADS_CI_SECRETS_JSON` (releases after 0.2.14) — pinning an
    older tag produces a workflow GitHub rejects at parse time, so a
    warning is emitted for any non-master JSON pin. Must start with
    `"@"`.
  * **transport** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – `None` (default) writes the named transport — converting
    a JSON-transport stub at `old_ci` — unless the repo declares
    secret names outside the wads superset, in which case it writes
    the JSON transport (a named stub passing them could not start)
    and says so on stderr. `"named"` passes an explicit subset
    (PYPI_PASSWORD + the [tool.wads.ci.env]-declared secrets); every
    name must be in the wads superset or GitHub rejects the workflow
    at parse time (issue #63), so out-of-superset names are left out
    of the stub with a note (#107). Names recorded in
    `[tool.wads.ci.env].variables` are repository variables and are
    never passed. `"json"` (opt-in) passes the repo’s whole secrets
    context as one `WADS_CI_SECRETS_JSON` secret, so any secret name
    works, but every secret the repo can read reaches the called
    workflow and GitHub’s malicious-workflow scanner may hold its runs
    (`action_required`, zero jobs; issues #74, #88, #101), which is
    why it is not the default.
  * **trigger_mode** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – `"auto"` or `"on-demand"`. `None` (default) takes
    `[tool.wads.ci.trigger].mode` from the pyproject.toml of the repo
    holding `old_ci` (`"auto"` when there is none). On-demand stubs
    run nothing unless the commit subject carries the run-ci marker or
    the run is a `workflow_dispatch`; see [`wads.ci_trigger`](_autosummary/wads.ci_trigger.html.md#module-wads.ci_trigger).
  * **run_ci_marker** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – The on-demand marker; `None` takes it from the same
    pyproject (default `"[run ci]"`).
  * **paths** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]) – The `paths:` filter that keeps the repo’s npm components out of
    the Python CI (i2mint/wads#209); `None` derives it from the repo
    holding `old_ci` (none when `old_ci` is not a file).
  * **secret_names** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]) – The secrets the repo needs (`CIConfig.stub_secret_names()`);
    `None` reads them from the repo holding `old_ci`.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  The stub workflow content as a string.

### Example

```pycon
>>> stub = migrate_ci_to_stub()
>>> 'i2mint/wads/.github/workflows/uv-ci.yml@master' in stub
True
>>> 'PYPI_PASSWORD: ${{ secrets.PYPI_PASSWORD }}' in stub
True
>>> 'toJSON(secrets)' in stub
False
>>> pinned = migrate_ci_to_stub(pin='@0.2.15')
>>> 'uv-ci.yml@0.2.15' in pinned
True
>>> as_json = migrate_ci_to_stub(transport='json')
>>> 'WADS_CI_SECRETS_JSON: ${{ toJSON(toJSON(secrets)) }}' in as_json
True
```

### wads.migration.migrate_ci_to_uv(old_ci, `*`, defaults=None)

Migrate a CI workflow (old or 2025 format) to the uv-based template.

Since the uv template reads all configuration from pyproject.toml
(via the read-ci-config action), the migration is straightforward:
replace the workflow file with the uv template.

* **Parameters:**
  * **old_ci** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]) – Path to the existing CI workflow file, or its content as a string.
  * **defaults** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]) – Optional dict with ‘project_name’ if it cannot be extracted
    from the old CI file.
* **Returns:**
  The uv CI template content as a string.

### Example

```pycon
>>> result = migrate_ci_to_uv('name: CI\non: push')
>>> 'astral-sh/setup-uv' in result
True
>>> 'build-dist-uv' in result
True
```

### wads.migration.migrate_github_ci_old_to_new(old_ci, defaults=None)

Migrate old GitHub CI script to new 2025 format.

* **Parameters:**
  * **old_ci** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]) – Path to old CI file or its content as string
  * **defaults** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]) – Default values for missing fields (e.g., {‘project_name’: ‘myproject’})
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  String content of the new CI script
* **Raises:**
  [**MigrationError**](_autosummary/wads.migration.html.md#wads.migration.MigrationError) – If unmapped elements exist or required fields are missing

#### NOTE
The 2025 CI template is fully config-driven via pyproject.toml.
Migration now primarily involves setting up proper [tool.wads.ci] configuration
rather than doing template substitution. For new projects, use populate_pkg_dir()
to generate proper configuration.

### Example

```pycon
>>> # Migration is now about configuration, not template substitution
>>> # For new projects, use populate_pkg_dir() instead
>>> # Old migration approach with placeholders is deprecated
>>> pass
```

### wads.migration.migrate_setuptools_to_hatching(setup_cfg, defaults=None, `*`, rules=None, project_dir=None)

Migrate setup.cfg to pyproject.toml format using hatching.

* **Parameters:**
  * **setup_cfg** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)]) – Either a file path, file content string, or dict of setup.cfg
  * **defaults** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]) – Default values to use for missing required fields
  * **rules** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]) – Custom transformation rules (defaults to setup_cfg_to_pyproject_toml_rules)
  * **project_dir** ([`Union`](https://docs.python.org/3/library/typing.html#typing.Union)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`None`](https://docs.python.org/3/builtins/constants.html#None)]) – The project directory, consulted only to pick `testpaths`: with no
    `tests/` there, they point at the package so CI collects its doctests
    and nothing else. Defaults to the directory of *setup_cfg* when it is a
    file path; `None` keeps the template’s `["tests"]`.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  String content of the generated pyproject.toml
* **Raises:**
  [**MigrationError**](_autosummary/wads.migration.html.md#wads.migration.MigrationError) – If required fields are missing or unmapped data exists

### Example

```pycon
>>> # From file path
>>> pyproject = migrate_setuptools_to_hatching('setup.cfg')
>>>
>>> # From dict with all required fields
>>> cfg = {
...     'metadata': {
...         'name': 'myproj',
...         'version': '0.1.0',
...         'description': 'My project',
...         'url': 'https://github.com/user/myproj',
...         'license': 'MIT'
...     }
... }
>>> result = migrate_setuptools_to_hatching(cfg)
>>> 'name = "myproj"' in result
True
>>>
>>> # With defaults for missing fields
>>> minimal = {'metadata': {'name': 'test', 'version': '1.0'}}
>>> result = migrate_setuptools_to_hatching(
...     minimal,
...     defaults={
...         'description': 'Test project',
...         'url': 'https://test.com',
...         'license': 'MIT'
...     }
... )
>>> 'name = "test"' in result
True
```

### wads.migration.stale_docsrc(project_dir)

Return `docsrc/` if its `conf.py` (old wads template) reads `setup.cfg`.

Migration removes `setup.cfg`, so such a conf.py makes the docs job fail with
`FileNotFoundError: setup.cfg`; epythet regenerates a working `docsrc` once
the directory is gone.

```pycon
>>> stale_docsrc('/nonexistent-dir') is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]


# _autosummary/wads.native_build.html.md

# wads.native_build

Native (compiled-extension) builds: which repos get one, for which targets.

A package built with [maturin](https://www.maturin.rs/) (a Rust/PyO3 extension) needs one
wheel per platform, built on that platform’s runner, where a pure-Python package needs one
`uv build`. The reusable workflow (`uv-ci.yml`) and the inline template have a native path for it (issue #166),
and every job on that path is gated on the setup job’s `native` output, so pure-Python
repos run exactly what they ran before.

The path is on when `[build-system].build-backend = "maturin"` (auto-detected) or when
`[tool.wads.ci.build].native` says so. `native` takes a backend name, `false`, or a
table for the details:

```default
[tool.wads.ci.build]
native = "maturin"            # or false: no native path even with a maturin backend

[tool.wads.ci.build.native]   # the table form (instead of the line above)
targets = ["linux-x86_64", "macos-arm64"]     # names from NATIVE_TARGETS, or tables
maturin_args = ["--release", "--locked"]
smoke_import = "mypkg._core"                  # default: [tool.maturin].module-name
cargo_test_args = ["-p", "mypkg-core"]        # default: derived from cargo metadata
publish_crates = ["mypkg-core"]               # crates.io, in publish order; default: none
crates_dir = "rust"                           # the Cargo workspace; default: the manifest's dir
deny = false                                  # skip `cargo deny check`; default "auto" (when deny.toml exists)
```

`publish_crates` adds a `crates-dry-run` job (`cargo publish --dry-run`, on every run) and
a `publish-crates` job on release (`cargo publish --locked`, skipping a crate version that is
already on crates.io, token from the `CARGO_REGISTRY_TOKEN` secret) that `native-release` waits
for: crates.io, then PyPI. A crate keeps its own `Cargo.toml` version; bump it by hand.

A target is a name from [`NATIVE_TARGETS`](_autosummary/wads.native_build.html.md#wads.native_build.NATIVE_TARGETS) or a table with the same keys (`name`,
`runner`, `target`, and optionally `manylinux`, `python_arch`, `smoke`), for a
platform the registry lacks (musllinux, Windows on ARM). Everything here is standard
library only: the setup job loads this file by path, without installing wads.

### Module Attributes

| [`NATIVE_BACKENDS`](_autosummary/wads.native_build.html.md#wads.native_build.NATIVE_BACKENDS)   | Build backends with a native path.   |
|--------------------------------------------------------------------|--------------------------------------|
| [`NATIVE_TARGETS`](_autosummary/wads.native_build.html.md#wads.native_build.NATIVE_TARGETS)    | the platforms the fleet's users run. |

### Functions

| [`cargo_test_args`](_autosummary/wads.native_build.html.md#wads.native_build.cargo_test_args)(metadata, \*, binding_manifest)   | `cargo test` arguments for every workspace crate except the binding one.                                       |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------|
| [`native_build_config`](_autosummary/wads.native_build.html.md#wads.native_build.native_build_config)(pyproject)                    | The repo's [`NativeBuild`](_autosummary/wads.native_build.html.md#wads.native_build.NativeBuild), or `None` when it has no native path. |

### Classes

| [`NativeBuild`](_autosummary/wads.native_build.html.md#wads.native_build.NativeBuild)(backend[, targets, ...])      | The resolved native-build settings of one repo.                       |
|--------------------------------------------------------------------------------------------|-----------------------------------------------------------------------|
| [`NativeTarget`](_autosummary/wads.native_build.html.md#wads.native_build.NativeTarget)(name, runner, target[, ...]) | One wheel to build: the runner it builds on and maturin's `--target`. |

### wads.native_build.NATIVE_BACKENDS *= {'maturin': 'maturin'}*

Build backends with a native path. The value is the backend’s `build-backend` string.

### wads.native_build.NATIVE_TARGETS *= {'linux-aarch64': NativeTarget(name='linux-aarch64', runner='ubuntu-24.04-arm', target='aarch64', manylinux='auto', python_arch='', smoke=True), 'linux-x86_64': NativeTarget(name='linux-x86_64', runner='ubuntu-latest', target='x86_64', manylinux='auto', python_arch='', smoke=True), 'macos-arm64': NativeTarget(name='macos-arm64', runner='macos-latest', target='aarch64', manylinux='', python_arch='', smoke=True), 'macos-x86_64': NativeTarget(name='macos-x86_64', runner='macos-latest', target='x86_64', manylinux='', python_arch='', smoke=False), 'windows-x64': NativeTarget(name='windows-x64', runner='windows-latest', target='x64', manylinux='', python_arch='x64', smoke=True)}*

the platforms the fleet’s users run. abi3 wheels, so one
build per platform covers every supported CPython.

* **Type:**
  The default wheel matrix

### *class* wads.native_build.NativeBuild(backend, targets=tuple(), maturin_args=('--release', '--locked'), smoke_import='', manifest_path='Cargo.toml', cargo_test_args=None, publish_crates=(), crates_dir='', deny='auto')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The resolved native-build settings of one repo.

#### cargo_test_args *: [Optional](https://docs.python.org/3/library/typing.html#typing.Optional)[[tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)]* *= None*

derive from cargo metadata (every crate but the binding one).

* **Type:**
  `None`

#### crates_dir *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= ''*

the manifest’s directory.

* **Type:**
  The Cargo workspace the crates are published from; `""`

#### deny *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'auto'*

`"auto"` (when the workspace has a
deny.toml) or `"false"` (#223).

* **Type:**
  `cargo deny check` in the Rust checks

#### manifest_path *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)* *= 'Cargo.toml'*

The binding crate’s Cargo.toml (`[tool.maturin].manifest-path`); cargo finds the
workspace from it.

#### matrix()

The `native-wheels` job’s `matrix.include`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

#### options()

Everything but the matrix, as the setup job’s `native-options` output.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

#### publish_crates *: [tuple](https://docs.python.org/3/builtins/stdtypes.html#tuple)* *= ()*

none.

* **Type:**
  Crates to publish to crates.io, in publish order (dependencies first). Empty

### *class* wads.native_build.NativeTarget(name, runner, target, manylinux='', python_arch='', smoke=True)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One wheel to build: the runner it builds on and maturin’s `--target`.

`smoke` says whether the runner can import the wheel it built (a cross-compiled
wheel, macOS x86_64 on an arm64 runner, cannot).

### wads.native_build.cargo_test_args(metadata, `*`, binding_manifest)

`cargo test` arguments for every workspace crate except the binding one.

The binding crate (the `cdylib` maturin builds, at `binding_manifest`) is tested
through Python: its own test binary needs libpython at link and load time. `metadata`
is `cargo metadata --no-deps --format-version 1`. An empty list means there is no
pure-Rust crate to test (a single-crate package).

```pycon
>>> meta = {"packages": [
...     {"name": "pkg-core", "manifest_path": "/r/rust/core/Cargo.toml"},
...     {"name": "pkg-py", "manifest_path": "/r/rust/py/Cargo.toml"},
... ]}
>>> cargo_test_args(meta, binding_manifest="/r/rust/py/Cargo.toml")
['--workspace', '--exclude', 'pkg-py']
>>> cargo_test_args({"packages": meta["packages"][1:]}, binding_manifest="/r/rust/py/Cargo.toml")
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.native_build.native_build_config(pyproject)

The repo’s [`NativeBuild`](_autosummary/wads.native_build.html.md#wads.native_build.NativeBuild), or `None` when it has no native path.

Raises `ValueError` on a setting that does not parse: only a repo that wrote native
settings can hit it, and a red setup job beats a release that silently builds
something else.

```pycon
>>> native_build_config({"build-system": {"build-backend": "hatchling.build"}}) is None
True
>>> nb = native_build_config({
...     "build-system": {"build-backend": "maturin"},
...     "tool": {"maturin": {"module-name": "pkg._core"}},
... })
>>> nb.backend, [t["name"] for t in nb.matrix()][:2], nb.smoke_import
('maturin', ['linux-x86_64', 'linux-aarch64'], 'pkg._core')
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`NativeBuild`](_autosummary/wads.native_build.html.md#wads.native_build.NativeBuild)]


# _autosummary/wads.npm_config.html.md

# wads.npm_config

Read NPM CI configuration from a `package.json` `wads.ci` block.

This is the NPM-side analog of [`wads.ci_config.CIConfig`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig) (which reads
`[tool.wads.ci]` from `pyproject.toml`). npm ignores unknown top-level keys,
so wads namespaces its config under a top-level `"wads"` key:

```json
{
  "name": "@scope/my-widget",
  "wads": {
    "ci": {
      "subdir": "js",
      "nodeVersions": ["20", "22", "24"],
      "publish": {"enabled": false, "marker": "[publish-npm]"}
    }
  }
}
```

The reusable workflow (`i2mint/wads/.github/workflows/npm-ci.yml`) parses the
same block in CI via `node`; this class is the parsing/validation surface used
from Python (tests, `populate` validation, inspection tooling).

[`npm_components()`](_autosummary/wads.npm_config.html.md#wads.npm_config.npm_components) finds a repo’s npm components the way CI does, from the
`.github/workflows` stubs that call a wads `npm-ci*.yml` reusable workflow, and
[`npm_validate_commands()`](_autosummary/wads.npm_config.html.md#wads.npm_config.npm_validate_commands) says what that workflow’s validate job runs in one of
them: `wads ci-local` runs exactly that.

### Module Attributes

| [`NPM_CI_DEFAULTS`](_autosummary/wads.npm_config.html.md#wads.npm_config.NPM_CI_DEFAULTS)               | Defaults applied when a field is absent from `wads.ci`.                       |
|--------------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`NPM_MONOREPO_COMMAND_DEFAULTS`](_autosummary/wads.npm_config.html.md#wads.npm_config.NPM_MONOREPO_COMMAND_DEFAULTS) | Command defaults of `npm-ci-monorepo.yml` (pnpm + turbo), which is pnpm-only. |
| [`PACKAGE_JSON`](_autosummary/wads.npm_config.html.md#wads.npm_config.PACKAGE_JSON)                  | The files the CI workflows look for in a component's directory.               |
| [`SUPPORTED_PACKAGE_MANAGERS`](_autosummary/wads.npm_config.html.md#wads.npm_config.SUPPORTED_PACKAGE_MANAGERS)    | Package managers the reusable npm CI workflow knows how to drive.             |
| [`NPM_PUBLISH_DEFAULTS`](_autosummary/wads.npm_config.html.md#wads.npm_config.NPM_PUBLISH_DEFAULTS)          | Defaults for the nested `wads.ci.publish` block.                              |
| [`TRIGGER_MODES`](_autosummary/wads.npm_config.html.md#wads.npm_config.TRIGGER_MODES)                 | `wads.ci.trigger.mode` values the reusable workflow understands.              |
| [`NPM_TRIGGER_DEFAULTS`](_autosummary/wads.npm_config.html.md#wads.npm_config.NPM_TRIGGER_DEFAULTS)          | Defaults for the nested `wads.ci.trigger` block.                              |

### Functions

| [`npm_components`](_autosummary/wads.npm_config.html.md#wads.npm_config.npm_components)([repo_root])                        | The repo's npm components, as CI finds them: sorted [`NpmComponent`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmComponent)s.            |
|-----------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|
| [`npm_validate_commands`](_autosummary/wads.npm_config.html.md#wads.npm_config.npm_validate_commands)(package_dir, \*[, monorepo]) | What the npm CI validate job runs in `package_dir`, read through [`NpmCIConfig`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmCIConfig). |

### Classes

| [`NpmCIConfig`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmCIConfig)(package_json_data, \*[, monorepo])   | Typed accessors over a `package.json` `wads.ci` configuration block.        |
|---------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`NpmComponent`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmComponent)(dir, workflow[, monorepo])          | An npm component CI validates: one caller of a wads `npm-ci*.yml` workflow. |
| [`NpmValidateCommands`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmValidateCommands)(package_manager, ...)        | The shell commands the npm validate job runs in a component, in order.      |

### wads.npm_config.NPM_CI_DEFAULTS *= {'buildCommand': 'npm run build --if-present', 'lintCommand': 'npm run lint --if-present', 'nodeVersions': ['20', '22', '24'], 'packageManager': 'npm', 'publishNode': '24', 'subdir': 'js', 'testCommand': 'npm test --if-present'}*

Defaults applied when a field is absent from `wads.ci`.

`packageManager` is `"npm"` here for the typed Python accessor, but in CI
an *absent* field triggers auto-detection (a `pnpm-lock.yaml` in the
package dir selects pnpm); an explicit value always wins. So existing npm
consumers — no field, no `pnpm-lock.yaml` — keep byte-identical behavior.

### wads.npm_config.NPM_MONOREPO_COMMAND_DEFAULTS *= {'buildCommand': 'pnpm turbo run build', 'lintCommand': 'pnpm turbo run lint', 'packageManager': 'pnpm', 'testCommand': 'pnpm turbo run test'}*

Command defaults of `npm-ci-monorepo.yml` (pnpm + turbo), which is pnpm-only.

### wads.npm_config.NPM_PUBLISH_DEFAULTS *= {'access': 'public', 'enabled': False, 'marker': '[publish-npm]', 'provenance': True, 'registry': 'https://registry.npmjs.org', 'trustedPublishing': True}*

Defaults for the nested `wads.ci.publish` block.

### wads.npm_config.NPM_TRIGGER_DEFAULTS *= {'mode': 'auto', 'runCiMarker': '[run ci]'}*

Defaults for the nested `wads.ci.trigger` block. Same values as the Python
side (`wads.ci_config.DFLT_TRIGGER_MODE` / `DFLT_RUN_CI_MARKER`) so a repo
with both a pyproject.toml and a package.json can use one marker convention.

### *class* wads.npm_config.NpmCIConfig(package_json_data, `*`, monorepo=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Typed accessors over a `package.json` `wads.ci` configuration block.

#### *classmethod* from_file(package_json_path, `*`, monorepo=False)

Build from a `package.json` file path (file or its directory).

* **Return type:**
  [`NpmCIConfig`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmCIConfig)

#### has_ci_config()

True if the package.json declares a `wads.ci` block.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

#### *property* package_manager *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

The package manager driving install/build (`"npm"` or `"pnpm"`).

Returns the explicit `wads.ci.packageManager` if set, else the default
(`"npm"`). Note the CI workflow additionally *auto-detects* pnpm from a
`pnpm-lock.yaml` when the field is absent — this accessor reports only
the declared value.

#### resolved_package_manager(package_dir)

The package manager CI’s install step uses in `package_dir`.

As the workflow: pnpm for a monorepo; else the declared `packageManager`,
else pnpm when a `pnpm-lock.yaml` is present, else npm; and anything but
pnpm takes the npm branch.

```pycon
>>> NpmCIConfig({}).resolved_package_manager("/nonexistent")
'npm'
>>> NpmCIConfig({"wads": {"ci": {"packageManager": "pnpm"}}}).resolved_package_manager(".")
'pnpm'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### *property* run_ci_marker *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

Commit-subject substring that runs CI in `"on-demand"` mode.

Defaults to `"[run ci]"` (same default as the Python side), also when
empty, as the workflows’ `runCiMarker || '[run ci]'` reads it. Must be a
single line, and not blank: a blank marker would match nearly every subject
and silently turn on-demand back into auto.

```pycon
>>> NpmCIConfig({"wads": {"ci": {"trigger": {"runCiMarker": ""}}}}).run_ci_marker
'[run ci]'
```

#### *property* trigger_mode *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

`"auto"` (default) or `"on-demand"`.

`"on-demand"` means nothing runs unless the commit *subject line*
contains [`run_ci_marker`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmCIConfig.run_ci_marker), or the run is a manual
`workflow_dispatch`. Raises `ValueError` on any other value.

```pycon
>>> NpmCIConfig({}).trigger_mode
'auto'
>>> NpmCIConfig({"wads": {"ci": {"trigger": {"mode": "on-demand"}}}}).trigger_mode
'on-demand'
```

* **Type:**
  When CI runs

### *class* wads.npm_config.NpmComponent(dir, workflow, monorepo=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

An npm component CI validates: one caller of a wads `npm-ci*.yml` workflow.

`dir` is repo-relative POSIX (`"."` for the repo root), `workflow` the
caller stub’s file name (e.g. `"npm-ci-ts.yml"`), `monorepo` whether it calls
`npm-ci-monorepo.yml` (pnpm + turbo) rather than `npm-ci.yml`.

### *class* wads.npm_config.NpmValidateCommands(package_manager, install, lint, test, build)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The shell commands the npm validate job runs in a component, in order.

### wads.npm_config.PACKAGE_JSON *= 'package.json'*

The files the CI workflows look for in a component’s directory.

### wads.npm_config.SUPPORTED_PACKAGE_MANAGERS *= ('npm', 'pnpm')*

Package managers the reusable npm CI workflow knows how to drive.

### wads.npm_config.TRIGGER_MODES *= ('auto', 'on-demand')*

`wads.ci.trigger.mode` values the reusable workflow understands. Mirrors
`wads.ci_config.TRIGGER_MODES` (the Python/pyproject.toml side).

### wads.npm_config.npm_components(repo_root='.')

The repo’s npm components, as CI finds them: sorted [`NpmComponent`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmComponent)s.

One per job, in a `.github/workflows/*.yml` (or `.yaml`) file, that calls a
wads `npm-ci*.yml` reusable workflow: its `package-dir` input, or the
reusable workflow’s default dir when absent ([`wads.npm_trust.wads_reusable_call()`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.wads_reusable_call)).
An unreadable or invalid workflow file is skipped, and so is a `package-dir`
holding a `${{ }}` expression (not a directory until Actions evaluates it).

Not deduplicated by dir: one entry per calling stub, so a dir two stubs call
appears twice (with their two `workflow` names).

```pycon
>>> import tempfile
>>> root = Path(tempfile.mkdtemp())
>>> (root / ".github/workflows").mkdir(parents=True)
>>> _ = (root / ".github/workflows/npm-ci-ts.yml").write_text(
...     "jobs:\n  npm-ci:\n"
...     "    uses: i2mint/wads/.github/workflows/npm-ci.yml@master\n"
...     "    with:\n      package-dir: ./ts/\n"
... )
>>> npm_components(root)
[NpmComponent(dir='ts', workflow='npm-ci-ts.yml', monorepo=False)]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.npm_config.npm_validate_commands(package_dir, `*`, monorepo=False)

What the npm CI validate job runs in `package_dir`, read through [`NpmCIConfig`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmCIConfig).

`monorepo`: as `npm-ci-monorepo.yml` (pnpm, turbo defaults), else as
`npm-ci.yml`. pnpm installs with a frozen lockfile when `pnpm-lock.yaml` is
present and without one otherwise. npm uses `npm ci` when a
`package-lock.json` is present, else `npm install`: the branch CI’s
`npm ci || npm install` ends up taking. The trigger block is validated as the
workflow’s setup job does, so an invalid config fails here as it fails CI
(`ValueError`; `OSError` / `ValueError` for a missing or broken file).

```pycon
>>> import tempfile
>>> d = Path(tempfile.mkdtemp())
>>> _ = (d / "package.json").write_text('{"wads": {"ci": {"testCommand": "vitest"}}}')
>>> npm_validate_commands(d)
NpmValidateCommands(package_manager='npm', install='npm install',
    lint='npm run lint --if-present', test='vitest',
    build='npm run build --if-present')
>>> _ = (d / "pnpm-lock.yaml").write_text("")
>>> npm_validate_commands(d).install
'pnpm install --frozen-lockfile'
```

* **Return type:**
  [`NpmValidateCommands`](_autosummary/wads.npm_config.html.md#wads.npm_config.NpmValidateCommands)


# _autosummary/wads.npm_sitting.html.md

# wads.npm_sitting

`wads npm-sitting PLAN`: everything npm wants the owner’s hands for, in one sitting.

npm lets a CI job publish without a token (trusted publishing), but two things need the
account owner at a terminal with 2FA: the *first* upload of a new package name, and
attaching a Trusted Publisher to a package. A publisher whose first publish does not
succeed within two days expires
([https://docs.npmjs.com/trusted-publishers#trusted-publisher-configuration-expiry](https://docs.npmjs.com/trusted-publishers#trusted-publisher-configuration-expiry)), so
attaching one is only worth it when a release follows. This module takes a *plan* (a TOML
file naming the packages, their workflow and how each release is started) and does the
owner’s share in one go:

1. **Look** (no login): what npm serves, and what the release will be made from
   ([`not_ready()`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.not_ready)): a package that could not be released is left out with the reason,
   before anything is attached to it.
2. **Prepare** (no login): build and check the tarball of each first upload.
3. **Say** how many 2FA prompts to expect ([`count_prompts()`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.count_prompts)), then log in once.
4. **Act**: first uploads, then per package: list its publishers, revoke the ones that do
   not match, attach the right one.
5. **Start** each repository’s release (re-run a job, push a release commit, create a
   GitHub release) or name who starts it, and end with a table and a deadline.

One failed package never stops the others, and a second run skips what is done: the
record of what was attached when is kept in the user’s data folder, because `npm trust
list` does not say whether a publisher has expired.

`--dry-run` stops after step 1 and asks for nothing. `--check` shows what npm serves now
(version and provenance) and exits 0 once every release is out. A new package goes up first as a release candidate, so
that CI publishes the real version and that publish keeps the publisher; `--by-hand`
uploads the real version instead and attaches nothing (new packages only).

The plan:

```default
title = "December sitting"
report = "owner/private-repo#12"       # optional: the end table goes there as a comment

[[package]]
name = "@x/a"
repo = "o/r"
workflow = "ci.yml"                    # the caller's file name
dir = "packages/a"                     # where its package.json is (default ".")
version = "0.2.0"                      # out once npm serves this version or a later one
release = { how = "commit", subject = "Release 0.2.0 [publish-npm]" }

[[left_out]]
name = "b"
why = "nothing to release"
```

`release.how` is `commit` (an empty commit with that subject on the default branch; when
the workflow only runs for changes in a folder, `touch` names a text file there, which gets
one blank line more or less at its end), `rerun` (`run`: the id of a workflow run), `github-release` (`tag`) or `later`
(`by`: who starts it). `first = { version = "0.1.0-rc.0", build = ["npm ci"] }` marks a
package that is not on npm yet.

```pycon
>>> count_prompts(uploads=2, attaches=3)
(3, 12)
```

### Module Attributes

| [`PUBLISHER_LIFETIME`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.PUBLISHER_LIFETIME)   | A publisher that has not published by then expires (npm's documentation, see above).   |
|-----------------------------------------------------------------------|----------------------------------------------------------------------------------------|
| [`TWO_FACTOR_GRACE`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.TWO_FACTOR_GRACE)     | npm offers to skip 2FA for this long after an approval.                                |
| [`RERUN_LIMIT`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.RERUN_LIMIT)          | GitHub refuses to re-run a workflow run older than this.                               |
| [`STAGE_STUB`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.STAGE_STUB)           | What npm shows for about two minutes after the first upload of a new name.             |
| [`SECONDS_PER_CALL`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.SECONDS_PER_CALL)     | Estimates behind the announced duration, in seconds.                                   |
| [`SECONDS_PER_PROMPT`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.SECONDS_PER_PROMPT)   | Estimates behind the announced duration, in seconds.                                   |
| [`SECONDS_PER_BUILD`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.SECONDS_PER_BUILD)    | Estimates behind the announced duration, in seconds.                                   |
| [`TRUST_PAUSE`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.TRUST_PAUSE)          | npm asks for this pause between two `npm trust` calls, in seconds.                     |
| [`MAX_UNANSWERED`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.MAX_UNANSWERED)       | nobody is there.                                                                       |
| [`RUN_APPEARS`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.RUN_APPEARS)          | a run after its commit, a version after its run.                                       |
| [`VERSION_APPEARS`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.VERSION_APPEARS)      | a run after its commit, a version after its run.                                       |
| [`PUBLISHER_MARGIN`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.PUBLISHER_MARGIN)     | What a publisher must still have to live, for a release to be worth starting.          |
| [`WIDTH`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.WIDTH)                | Columns of a small terminal, which everything printed fits in.                         |
| [`TROUBLE`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.TROUBLE)              | it fails one package, never the sitting.                                               |

### Functions

| [`ask_npm`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.ask_npm)(argv)                                    | Run `argv` on the owner's terminal and keep a copy of what it printed.                                                         |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|
| [`build_tarball`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.build_tarball)(package, version, workdir)         | Clone the repository, set `version`, build and pack; the checked tarball.                                                      |
| [`count_prompts`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.count_prompts)(\*, uploads, attaches)             | `(fewest, most)` browser approvals of a sitting, the login included.                                                           |
| [`describe`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.describe)(plan, items)                            | What will happen, what is left out, and what it costs the owner.                                                               |
| [`estimate_minutes`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.estimate_minutes)(\*, uploads, attaches)          | Rough length of the sitting, builds included and the 2FA box ticked.                                                           |
| [`fetch_package`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.fetch_package)(name)                              | npm's public document of a package, `None` when the name is not there.                                                         |
| [`look`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.look)(plan, \*[, run, fetch, by_hand])            | An [`Item`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Item) per package of the plan; nothing here needs an npm login.             |
| [`not_ready`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.not_ready)(package, source)                       | Why a release of `package` could not succeed now, else `""`.                                                                   |
| [`npm_problem`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.npm_problem)(result)                              | Why an npm call failed, in words; `""` when it did not.                                                                        |
| [`npm_sitting`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.npm_sitting)(plan, \*[, dry_run, check, by_hand]) | Do what npm needs its account owner for, in one sitting: first uploads and publishers.                                         |
| [`parse_plan`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.parse_plan)(text)                                 | The plan in a TOML text; a mistake in it is a `ValueError` naming the package.                                                 |
| [`plain_text`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.plain_text)(shown)                                | What a terminal was sent, without control sequences, spinner frames and returns.                                               |
| [`read_plan`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.read_plan)(source, \*[, run])                     | The plan at a local path, or at `owner/repo:path` on GitHub (read with `gh`).                                                  |
| [`read_sources`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.read_sources)(packages, \*[, run])                | [`Source`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Source) per package name, in one GraphQL call plus one per re-run.             |
| `record_path`(plan)                                                                               |                                                                                                                                |
| [`run_npm_sitting`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.run_npm_sitting)(plan, \*[, dry_run, check, ...]) | [`npm_sitting()`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.npm_sitting) with everything that touches the world injectable; exit status. |
| [`summarize`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.summarize)(items)                                 | The end table, and the time by which the releases must be out.                                                                 |
| [`tarball_problem`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.tarball_problem)(tarball, package, version)       | Why this tarball must not be uploaded, else `""`.                                                                              |
| [`version_key`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.version_key)(version)                             | A sort key for a version; a prerelease comes before its release, an unknown one first.                                         |

### Classes

| [`Item`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Item)(package, npm[, source, reason, ...])         | A package, what is known about it, and what happened to it.             |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`OnNpm`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.OnNpm)([versions, latest, provenance, ...])        | What npm serves for a package.                                          |
| [`Package`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Package)(name, repo, workflow, version, release)   | One package of the sitting (see the module docstring for the fields).   |
| [`Plan`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Plan)(title[, packages, left_out, report])         |                                                                         |
| [`Record`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Record)(path)                                      | What earlier runs attached and started, in a JSON file (atomic writes). |
| [`Sitting`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Sitting)(items, record[, run, ask, fetch, ...])    | The steps that change something.                                        |
| [`Source`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Source)([visibility, name, branch, workflow, ...]) | What a package's release will be made from, read from GitHub.           |

### Exceptions

| [`NobodyThere`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.NobodyThere)   | Several 2FA prompts in a row went unanswered.   |
|----------------------------------------------------------------|-------------------------------------------------|

### *class* wads.npm_sitting.Item(package, npm, source=Source(), reason='', attached_at=None, proven=False, by_hand=False, tarball=None, outcome='', failed=False, finished=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A package, what is known about it, and what happened to it.

#### *property* open *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether this run still has something to do for it.

#### *property* version *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

the repository’s version, now.

* **Type:**
  What the release will publish

### wads.npm_sitting.MAX_UNANSWERED *= 2*

nobody is there.

* **Type:**
  After this many unanswered 2FA prompts in a row, stop asking

### *exception* wads.npm_sitting.NobodyThere

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

Several 2FA prompts in a row went unanswered.

### *class* wads.npm_sitting.OnNpm(versions=(), latest='', provenance=False, publisher_ids=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What npm serves for a package.

### wads.npm_sitting.PUBLISHER_LIFETIME *= datetime.timedelta(days=2)*

A publisher that has not published by then expires (npm’s documentation, see above).

### wads.npm_sitting.PUBLISHER_MARGIN *= datetime.timedelta(seconds=21600)*

What a publisher must still have to live, for a release to be worth starting.

### *class* wads.npm_sitting.Package(name, repo, workflow, version, release, dir='.', environment='', first=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One package of the sitting (see the module docstring for the fields).

#### *property* is_candidate *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether its first upload is a release candidate.

### *class* wads.npm_sitting.Plan(title, packages=(), left_out=(), report='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### wads.npm_sitting.RERUN_LIMIT *= datetime.timedelta(days=30)*

GitHub refuses to re-run a workflow run older than this.

### wads.npm_sitting.RUN_APPEARS *= datetime.timedelta(seconds=600)*

a run after its commit, a version after its run.

* **Type:**
  How long a release may take to show

### *class* wads.npm_sitting.Record(path)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What earlier runs attached and started, in a JSON file (atomic writes).

#### attached_at(publisher, `*`, now)

When this very publisher was attached, if it lives long enough for a release.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`datetime`](https://docs.python.org/3/library/datetime.html#datetime.datetime)]

### wads.npm_sitting.SECONDS_PER_BUILD *= 30*

Estimates behind the announced duration, in seconds.

### wads.npm_sitting.SECONDS_PER_CALL *= 5*

Estimates behind the announced duration, in seconds.

### wads.npm_sitting.SECONDS_PER_PROMPT *= 20*

Estimates behind the announced duration, in seconds.

### wads.npm_sitting.STAGE_STUB *= '0.0.0-stage'*

What npm shows for about two minutes after the first upload of a new name.

### *class* wads.npm_sitting.Sitting(items, record, run=<function subprocess_run>, ask=<function ask_npm>, fetch=<function fetch_package>, out=<built-in function print>, sleep=<built-in function sleep>, clock=<function Sitting.<lambda>>, unanswered=0, keep_workdir=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The steps that change something. `run` is captured, `ask` has the terminal.

#### ask()

Run `argv` on the owner’s terminal and keep a copy of what it printed.

npm asks for 2FA only when its input *and* output are a terminal, so the output cannot
be piped: it goes through a pseudo-terminal. Ctrl-C stops the sitting.

* **Return type:**
  [`CompletedProcess`](https://docs.python.org/3/library/subprocess.html#subprocess.CompletedProcess)

#### attach()

The right publisher on every package that lacks a live one.

#### fetch()

npm’s public document of a package, `None` when the name is not there.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### npm(\*args)

`(problem, output)` of an npm call that may ask for 2FA.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### out(\*args, sep=' ', end='\\n', file=None, flush=False)

Prints the values to a stream, or to sys.stdout by default.

sep
: string inserted between values, default a space.

end
: string appended after the last value, default a newline.

file
: a file-like object (stream); defaults to the current sys.stdout.

flush
: whether to forcibly flush the stream.

#### prepare(workdir)

Build every first upload, before the login, so that its approvals sit together.

#### release()

Start each repository’s release once, if all of its packages are attached.

#### run()

The default `run`: captured, no stdin, time-limited; a missing tool is rc 127.

* **Return type:**
  [`CompletedProcess`](https://docs.python.org/3/library/subprocess.html#subprocess.CompletedProcess)

#### sleep(seconds)

Delay execution for a given number of seconds.  The argument may be
a floating-point number for subsecond precision.

### *class* wads.npm_sitting.Source(visibility='', name='', branch='', workflow=None, manifest=None, problem='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a package’s release will be made from, read from GitHub.

### wads.npm_sitting.TROUBLE *= (<class 'RuntimeError'>, <class 'OSError'>, <class 'ValueError'>, <class 'LookupError'>, <class 'http.client.HTTPException'>)*

it fails one package, never the sitting.

* **Type:**
  What a network, a tool or its answer can throw

### wads.npm_sitting.TRUST_PAUSE *= 2*

npm asks for this pause between two `npm trust` calls, in seconds.

### wads.npm_sitting.TWO_FACTOR_GRACE *= 300*

npm offers to skip 2FA for this long after an approval.

### wads.npm_sitting.VERSION_APPEARS *= datetime.timedelta(seconds=900)*

a run after its commit, a version after its run.

* **Type:**
  How long a release may take to show

### wads.npm_sitting.WIDTH *= 78*

Columns of a small terminal, which everything printed fits in.

### wads.npm_sitting.ask_npm(argv)

Run `argv` on the owner’s terminal and keep a copy of what it printed.

npm asks for 2FA only when its input *and* output are a terminal, so the output cannot
be piped: it goes through a pseudo-terminal. Ctrl-C stops the sitting.

* **Return type:**
  [`CompletedProcess`](https://docs.python.org/3/library/subprocess.html#subprocess.CompletedProcess)

### wads.npm_sitting.build_tarball(package, version, workdir)

Clone the repository, set `version`, build and pack; the checked tarball.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### wads.npm_sitting.count_prompts(`*`, uploads, attaches)

`(fewest, most)` browser approvals of a sitting, the login included.

The most is one per npm call (attaching is at most three: list, revoke, attach). The
fewest is with npm’s “skip for 5 minutes” box ticked every time: one for the uploads
and one per five minutes of attaching.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### wads.npm_sitting.describe(plan, items)

What will happen, what is left out, and what it costs the owner.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.estimate_minutes(`*`, uploads, attaches)

Rough length of the sitting, builds included and the 2FA box ticked.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### wads.npm_sitting.fetch_package(name)

npm’s public document of a package, `None` when the name is not there.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.npm_sitting.look(plan, \*, run=<function subprocess_run>, fetch=<function fetch_package>, record, now, by_hand=False)

An [`Item`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Item) per package of the plan; nothing here needs an npm login.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Item`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Item)]

### wads.npm_sitting.not_ready(package, source)

Why a release of `package` could not succeed now, else `""`.

Every reason here would otherwise show up as a failed CI publish after the publisher
was attached, with its two days running.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.npm_problem(result)

Why an npm call failed, in words; `""` when it did not.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.npm_sitting(plan, `*`, dry_run=False, check=False, by_hand=False)

Do what npm needs its account owner for, in one sitting: first uploads and publishers.

`plan` is a TOML file, or `owner/repo:path` to read it from GitHub. `--dry-run`
shows what would happen and how many 2FA approvals it takes, and asks for nothing.
`--check` shows what npm serves now and exits 0 once every release is out.
`--by-hand` uploads packages that are not on npm yet at their real version and
attaches no publisher to them.

### wads.npm_sitting.parse_plan(text)

The plan in a TOML text; a mistake in it is a `ValueError` naming the package.

* **Return type:**
  [`Plan`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Plan)

### wads.npm_sitting.plain_text(shown)

What a terminal was sent, without control sequences, spinner frames and returns.

```pycon
>>> plain_text("\u2839\x1b[1G\x1b[0Ktype: github\r\n")
'type: github\n'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.read_plan(source, \*, run=<function subprocess_run>)

The plan at a local path, or at `owner/repo:path` on GitHub (read with `gh`).

* **Return type:**
  [`Plan`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Plan)

### wads.npm_sitting.read_sources(packages, \*, run=<function subprocess_run>, now)

[`Source`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.Source) per package name, in one GraphQL call plus one per re-run.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.npm_sitting.run_npm_sitting(plan, \*, dry_run=False, check=False, by_hand=False, run=<function subprocess_run>, ask=<function ask_npm>, fetch=<function fetch_package>, out=<built-in function print>, sleep=<built-in function sleep>, clock=<function <lambda>>, interactive=None, record=None)

[`npm_sitting()`](_autosummary/wads.npm_sitting.html.md#wads.npm_sitting.npm_sitting) with everything that touches the world injectable; exit status.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### wads.npm_sitting.summarize(items)

The end table, and the time by which the releases must be out.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.tarball_problem(tarball, package, version)

Why this tarball must not be uploaded, else `""`. A first upload is public for good.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.version_key(version)

A sort key for a version; a prerelease comes before its release, an unknown one first.

```pycon
>>> sorted(["0.10.0", "0.9.1", "0.10.0-rc.0", ""], key=version_key)
['', '0.9.1', '0.10.0-rc.0', '0.10.0']
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)


# _autosummary/wads.npm_trust.html.md

# wads.npm_trust

`wads npm-trust`: find a repo’s npm publishers and attach Trusted Publishers.

npm trusted publishing (OIDC, see the `npm-publishing` skill) needs, per package,
one `npm trust github <pkg> --file <caller workflow> --repo <owner>/<repo> [--env E]
--allow-publish -y` (npm >= 11.15, an owner login with 2FA) and the package must already
exist on npm. Doing that by hand across a fleet means finding, for every package, the
workflow that publishes it. This module does the finding, reports it, and optionally
runs the commands:

1. **Discover** ([`discover()`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.discover)): the workflows under `.github/workflows` that publish
   (`npm publish`, `pnpm publish`, `pnpm -r publish`, `changeset publish`,
   `changesets/action` with a `publish:` command, a script such as `pnpm release`
   that runs one of those, or a caller of a wads `npm-ci*.yml` reusable workflow), and
   the non-private packages each publishes (the package in the working directory, every
   workspace member for `-r` / `--workspaces` / changesets, or the `--filter``ed
   ones), with the job's ``environment`. A `--dry-run`, a commented or `echo``ed
   line, or ``npm run publish:docs` is not a publish. For a reusable workflow npm checks
   the *caller’s* filename, which is the file found here.
2. **Report** ([`npm_trust()`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.npm_trust), the default): one row per (package, workflow,
   environment), saying whether the package is on npm or needs a first manual publish;
   a row whose name or environment cannot be resolved (`${{ ... }}`) or is unsafe to
   pass to npm says so and is never run.
3. **Apply** (`apply=True`): run `npm trust github` for each package that is on npm
   and whose publishers could be read, continue past per-package failures, and verify
   with `npm trust list`.

Everything that touches the world (`npm`, `git`) goes through one injectable
`run` callable, so the discovery and the plan are testable without a network.

```pycon
>>> trust_command(Publisher("@x/a", "o/r", "release.yml", "npm"))
['npm', 'trust', 'github', '@x/a', '--file', 'release.yml', '--repo', 'o/r', '--env', 'npm', '--allow-publish', '-y']
```

### Module Attributes

| [`CALL_TIMEOUT`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.CALL_TIMEOUT)              | Seconds one npm/git call may take (npm may wait on an OTP or a web login).         |
|----------------------------------------------------------------------------|------------------------------------------------------------------------------------|
| [`WADS_REUSABLE_DEFAULT_DIR`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.WADS_REUSABLE_DEFAULT_DIR) | What wads' reusable npm workflows publish when the caller passes no `package-dir`. |

### Functions

| [`apply_trust`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.apply_trust)(rows, \*[, run])                       | Attach each row's publisher; a failure on one package never stops the others.                                             |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| [`check_publisher`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.check_publisher)(publisher)                         | `publisher` with `problem` set if it must not be passed to `npm trust`.                                                   |
| [`discover`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.discover)([repo_dir, repo, run])                    | Every (package, workflow, environment) the repo's workflows publish to npm.                                               |
| [`github_slug`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.github_slug)([repo_dir, run])                       | `owner/name` of the `origin` remote of `repo_dir`, if it is a GitHub one.                                                 |
| [`glob_dirs`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.glob_dirs)(root, pattern, \*[, directories])        | Directories under `root` matching a workspace glob, never entering `node_modules`.                                        |
| [`has_trust`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.has_trust)(listing, publisher)                      | Whether an `npm trust list` text lists `publisher`, with the right to publish.                                            |
| [`is_monorepo_reusable`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.is_monorepo_reusable)(workflow)                     | Whether a wads reusable workflow is the pnpm + turbo monorepo one.                                                        |
| [`is_on_npm`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.is_on_npm)(package, \*[, run])                      | Whether `package` is published (`None`: could not tell, e.g. offline).                                                    |
| [`job_calls`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.job_calls)(job, scripts)                            | The publish calls of a workflow job: its `run` steps, changesets, a wads caller.                                          |
| [`matches`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.matches)(entry, publisher)                          | Whether a listed publisher is the one this workflow presents to npm.                                                      |
| [`npm_trust`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.npm_trust)([repo, apply, dry_run, ...])             | Find the npm packages `repo` publishes and attach Trusted Publishers (dry run by default).                                |
| [`npm_versions`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.npm_versions)(package, \*[, run])                   | `(is the package on npm, its versions there)`; `None` for what is not known.                                              |
| [`packages_of`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.packages_of)(root, call)                            | The non-private packages `call` publishes in the repo at `root`.                                                          |
| [`parse_trust_list`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.parse_trust_list)(text)                             | The publishers in the text of `npm trust list` (`key: value` lines).                                                      |
| [`preflight`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.preflight)(\*[, run])                               | Problems that would make every attach fail: no npm, not logged in.                                                        |
| [`publish_calls`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.publish_calls)(text[, scripts, directory, \_depth]) | The publish commands in a shell script text, following `cd` and package scripts.                                          |
| [`render_rows`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.render_rows)(rows[, fmt])                           | Rows as an aligned `table`, `tsv` (the fleet rollout's format) or `json`.                                                 |
| [`repository_fix`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.repository_fix)(publisher)                          | Where a [`Publisher.repository_problem`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Publisher.repository_problem) is, and what to write there.        |
| [`repository_slug`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.repository_slug)(manifest)                          | `owner/name` of a manifest's GitHub `repository`, else `""`.                                                              |
| `row_fields`(row)                                                                                   |                                                                                                                           |
| [`run_npm_trust`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.run_npm_trust)([repo, apply, dry_run, ...])         | [`npm_trust()`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.npm_trust) with injectable `run` (npm/git) and `out` (printing).        |
| [`select`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.select)(items, patterns, matches, \*, default_all)  | Items picked by `patterns`, where a `!` prefix subtracts its matches.                                                     |
| [`shared_packages`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.shared_packages)(publishers)                        | Packages that more than one workflow publishes, with those workflows.                                                     |
| [`slug_of_remote`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.slug_of_remote)(url)                                | `owner/name` of a github.com remote address, None for any other.                                                          |
| [`subprocess_run`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.subprocess_run)(argv)                               | The default `run`: captured, no stdin, time-limited; a missing tool is rc 127.                                            |
| [`survey`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.survey)(publishers, \*[, run, check_npm])           | [`Row`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Row) per publisher, asking npm once per package unless `check_npm=False`. |
| [`trust_command`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.trust_command)(publisher)                           | The `npm trust github` call that attaches this publisher.                                                                 |
| [`trust_listing`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.trust_listing)(package, \*[, run])                  | The text of `npm trust list <package>`, or `None` when it cannot be read.                                                 |
| [`wads_reusable_call`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.wads_reusable_call)(job)                            | `(reusable workflow, package dir)` when `job` calls a wads `npm-ci*.yml`.                                                 |
| [`workspace_globs`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.workspace_globs)(root)                              | The workspace patterns of the package at `root` (npm/yarn `workspaces` or pnpm).                                          |
| [`workspace_manifests`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.workspace_manifests)(root)                          | `(directory, package.json)` of `root` itself and its workspace members.                                                   |
| [`workspace_root_of`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.workspace_root_of)(repo, directory)                 | The nearest directory from `directory` up to `repo` that declares workspaces.                                             |

### Classes

| [`ManagerFlags`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.ManagerFlags)([filter, directory, recursive, ...])   | The flags of one package manager that change what a publish call covers.                                                |
|------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------|
| [`Outcome`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Outcome)(row, action[, detail, verified])            | What [`apply_trust()`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.apply_trust) did for one row.                                    |
| [`PublishCall`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.PublishCall)([directory, everything, ...])           | One publish command: where it runs and which workspace members it covers.                                               |
| [`Publisher`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Publisher)(package, repo, workflow[, ...])           | One package that one workflow job publishes: what `npm trust github` needs.                                             |
| [`Row`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Row)(publisher[, on_npm, trusted, released])         | A [`Publisher`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Publisher) plus what npm says about it (`None` = unknown / not read). |

### wads.npm_trust.CALL_TIMEOUT *= 60*

Seconds one npm/git call may take (npm may wait on an OTP or a web login).

### *class* wads.npm_trust.ManagerFlags(filter=frozenset({}), directory=frozenset({}), recursive=frozenset({}), root=frozenset({}), with_root=frozenset({}))

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The flags of one package manager that change what a publish call covers.

Each manager reads the same spelling differently (pnpm’s `-w` is the workspace
root and takes no value, npm’s `-w` names a member and takes one), so the flags
are per manager, never shared sets. Only `filter` and `directory` flags take a
value; every other flag is read as a switch.

#### *property* value *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)*

Flags that consume the next token.

### *class* wads.npm_trust.Outcome(row, action, detail='', verified=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`apply_trust()`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.apply_trust) did for one row.

### *class* wads.npm_trust.PublishCall(directory='.', everything=False, filters=(), workspace_root=False, include_root=False, script='', wads_caller=False, problem='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One publish command: where it runs and which workspace members it covers.

### *class* wads.npm_trust.Publisher(package, repo, workflow, environment='', problem='', publishing_disabled=False, manifest='', version='', repository='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One package that one workflow job publishes: what `npm trust github` needs.

`problem` is set when the row cannot be acted on (unresolved expression, name
npm would read as an option); such rows are reported, never run.

#### *property* repository_problem *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

What is wrong with `repository`, else `""` (also when nothing was read).

npm refuses a trusted publish unless it names the GitHub repository the job runs
in, letter case included.

```pycon
>>> read = Publisher("p", "o/r", "ci.yml", manifest="package.json")
>>> read.repository_problem, replace(read, repository="o/x").repository_problem
('is missing', "is 'o/x'")
>>> replace(read, repository="github:o/r").repository_problem
''
```

### *class* wads.npm_trust.Row(publisher, on_npm=None, trusted=None, released=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A [`Publisher`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Publisher) plus what npm says about it (`None` = unknown / not read).

#### *property* actionable *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether `--apply` would run `npm trust github` for this row.

#### *property* unread *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the package is on npm and its publishers could not be read.

### wads.npm_trust.WADS_REUSABLE_DEFAULT_DIR *= {'npm-ci-monorepo.yml': '.', 'npm-ci.yml': 'js'}*

What wads’ reusable npm workflows publish when the caller passes no `package-dir`.

### wads.npm_trust.apply_trust(rows, \*, run=<function subprocess_run>)

Attach each row’s publisher; a failure on one package never stops the others.

Rows with a problem, not on npm, whose `package.json` names another repository,
or of unknown state (including an unread publisher list) are skipped with the reason, rows that already carry the trust
are left alone, and a successful attach is verified with `npm trust list`
(leaving `verified=None` when the listing cannot be read).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Outcome`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Outcome)]

### wads.npm_trust.check_publisher(publisher)

`publisher` with `problem` set if it must not be passed to `npm trust`.

* **Return type:**
  [`Publisher`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Publisher)

### wads.npm_trust.discover(repo_dir='.', \*, repo=None, run=<function subprocess_run>)

Every (package, workflow, environment) the repo’s workflows publish to npm.

`repo` is the `owner/name` slug; `None` reads it from the `origin` remote
(see [`github_slug()`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.github_slug)), falling back to `'?/?'`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Publisher`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Publisher)]

### wads.npm_trust.github_slug(repo_dir='.', \*, run=<function subprocess_run>)

`owner/name` of the `origin` remote of `repo_dir`, if it is a GitHub one.

```pycon
>>> fake = lambda argv: subprocess.CompletedProcess(argv, 0, "git@github.com:i2mint/wads.git\n", "")
>>> github_slug(".", run=fake)
'i2mint/wads'
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.glob_dirs(root, pattern, `*`, directories=None)

Directories under `root` matching a workspace glob, never entering `node_modules`.

`directories` (from a previous walk) spares walking the tree again for each pattern.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### wads.npm_trust.has_trust(listing, publisher)

Whether an `npm trust list` text lists `publisher`, with the right to publish.

A publisher that npm let expire may still be listed: npm does not say which ones have.

```pycon
>>> p = Publisher("pkg", "o/r", "release.yml")
>>> has_trust("type: github\nfile: release.yml\nrepository: o/r\n", p)
True
>>> has_trust("type: github\nfile: release.yml.bak\nrepository: o/r\n", p)
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.npm_trust.is_monorepo_reusable(workflow)

Whether a wads reusable workflow is the pnpm + turbo monorepo one.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.npm_trust.is_on_npm(package, \*, run=<function subprocess_run>)

Whether `package` is published (`None`: could not tell, e.g. offline).

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool)]

### wads.npm_trust.job_calls(job, scripts)

The publish calls of a workflow job: its `run` steps, changesets, a wads caller.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`PublishCall`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.PublishCall)]

### wads.npm_trust.matches(entry, publisher)

Whether a listed publisher is the one this workflow presents to npm.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.npm_trust.npm_trust(repo='.', `*`, apply=False, dry_run=False, github_repo=None, offline=False, fmt='table')

Find the npm packages `repo` publishes and attach Trusted Publishers (dry run by default).

Prints one row per (package, workflow, environment) with whether the package is on npm
or needs a first manual publish, and the `npm trust github` call for each package
`--apply` would act on. Nothing changes unless `--apply` (`--dry-run` is the
explicit spelling of the default): then each package that is on npm gets its Trusted
Publisher (needs npm >= 11.15 and an owner login with 2FA), one npm
says nothing about, whose publishers cannot be read, or whose package.json names
another repository is skipped (exit status 1), failures are reported per package, and every attach is verified with `npm trust list`. `--offline` skips the
npm lookups; `--github-repo owner/name` overrides the origin remote.

### wads.npm_trust.npm_versions(package, \*, run=<function subprocess_run>)

`(is the package on npm, its versions there)`; `None` for what is not known.

```pycon
>>> def fake(argv):  # npm prints a lone version without the brackets
...     return subprocess.CompletedProcess(argv, 0, '"1.0.0"', "")
>>> npm_versions("a", run=fake)
(True, ['1.0.0'])
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool)], [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]

### wads.npm_trust.packages_of(root, call)

The non-private packages `call` publishes in the repo at `root`.

Each name with the directory of its `package.json` and what that file holds.

Filters, `-r` and `-w` are evaluated from the workspace root above
`call.directory` (as the package managers do), not from `call.directory`.

```pycon
>>> import tempfile
>>> with tempfile.TemporaryDirectory() as d:
...     _ = Path(d, "package.json").write_text('{"name": "solo"}')
...     list(packages_of(Path(d), PublishCall()))
['solo']
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]]

### wads.npm_trust.parse_trust_list(text)

The publishers in the text of `npm trust list` (`key: value` lines).

```pycon
>>> parse_trust_list("type: github\nid: 1\nfile: ci.yml\nrepository: o/r\n")
[{'type': 'github', 'id': '1', 'file': 'ci.yml', 'repository': 'o/r'}]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.npm_trust.preflight(\*, run=<function subprocess_run>)

Problems that would make every attach fail: no npm, not logged in.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.publish_calls(text, scripts=None, `*`, directory='.', \_depth=0)

The publish commands in a shell script text, following `cd` and package scripts.

```pycon
>>> publish_calls("pnpm -r publish --access public")[0].everything
True
>>> publish_calls("cd packages/a && npm publish")[0].directory
'packages/a'
>>> publish_calls("npm publish --dry-run\n# npm publish\necho npm publish")
[]
>>> publish_calls("pnpm release", {"release": "changeset publish"})[0].everything
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`PublishCall`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.PublishCall)]

### wads.npm_trust.render_rows(rows, fmt='table')

Rows as an aligned `table`, `tsv` (the fleet rollout’s format) or `json`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_trust.repository_fix(publisher)

Where a [`Publisher.repository_problem`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Publisher.repository_problem) is, and what to write there.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_trust.repository_slug(manifest)

`owner/name` of a manifest’s GitHub `repository`, else `""`.

```pycon
>>> repository_slug({"repository": {"url": "git+https://github.com/o/r.git"}})
'o/r'
>>> [repository_slug({"repository": r}) for r in ("github:o/r", "o/r", "gitlab:o/r")]
['o/r', 'o/r', '']
>>> repository_slug({})
''
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_trust.run_npm_trust(repo='.', \*, apply=False, dry_run=False, github_repo=None, offline=False, fmt='table', run=<function subprocess_run>, out=<built-in function print>, err=None)

[`npm_trust()`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.npm_trust) with injectable `run` (npm/git) and `out` (printing).

### wads.npm_trust.select(items, patterns, matches, `*`, default_all)

Items picked by `patterns`, where a `!` prefix subtracts its matches.

With no inclusive pattern the result is every item (`default_all`) or none, minus
the exclusions: `pnpm --filter '!b'` means “all but b”, a workspace list of only
`!x` globs means “no members”.

```pycon
>>> select("abc", ["a", "!b"], str.__eq__, default_all=True)
['a']
>>> select("abc", ["!b"], str.__eq__, default_all=True)
['a', 'c']
>>> select("abc", ["!b"], str.__eq__, default_all=False)
[]
```

### wads.npm_trust.shared_packages(publishers)

Packages that more than one workflow publishes, with those workflows.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### wads.npm_trust.slug_of_remote(url)

`owner/name` of a github.com remote address, None for any other.

```pycon
>>> slug_of_remote("ssh://git@github.com:22/i2mint/wads.git")
'i2mint/wads'
>>> slug_of_remote("https://example.com/github.com/i2mint/wads")
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.subprocess_run(argv)

The default `run`: captured, no stdin, time-limited; a missing tool is rc 127.

* **Return type:**
  [`CompletedProcess`](https://docs.python.org/3/library/subprocess.html#subprocess.CompletedProcess)

### wads.npm_trust.survey(publishers, \*, run=<function subprocess_run>, check_npm=True)

[`Row`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Row) per publisher, asking npm once per package unless `check_npm=False`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Row`](_autosummary/wads.npm_trust.html.md#wads.npm_trust.Row)]

### wads.npm_trust.trust_command(publisher)

The `npm trust github` call that attaches this publisher.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.trust_listing(package, \*, run=<function subprocess_run>)

The text of `npm trust list <package>`, or `None` when it cannot be read.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.wads_reusable_call(job)

`(reusable workflow, package dir)` when `job` calls a wads `npm-ci*.yml`.

The dir is the job’s `package-dir` input, else the reusable workflow’s default.

```pycon
>>> wads_reusable_call({"uses": "i2mint/wads/.github/workflows/npm-ci.yml@master"})
('npm-ci.yml', 'js')
>>> wads_reusable_call({"runs-on": "ubuntu-latest"}) is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### wads.npm_trust.workspace_globs(root)

The workspace patterns of the package at `root` (npm/yarn `workspaces` or pnpm).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.workspace_manifests(root)

`(directory, package.json)` of `root` itself and its workspace members.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]]

### wads.npm_trust.workspace_root_of(repo, directory)

The nearest directory from `directory` up to `repo` that declares workspaces.

Falls back to `directory` itself (a package that is no workspace’s member).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)


# _autosummary/wads.pack.html.md

# wads.pack

Utils to package and publish.

The typical sequence of the methodic and paranoid could be something like this:

```default
python pack.py current-configs  # see what you got
python pack.py increment-configs-version  # update (increment the version and write that in setup.cfg
python pack.py current-configs-version  # see that it worked
python pack.py current-configs  # ... if you really want to see the whole configs again (you're really paranoid)
python pack.py run-setup  # see that it worked
python pack.py twine-upload-dist  # publish
# and then go check things work...
```

If you’re crazy (or know what you’re doing) just do

```default
python pack.py go
```

### Module Attributes

| [`COMMANDS`](_autosummary/wads.pack.html.md#wads.pack.COMMANDS)   | The commands `pack` exposes, in the order they appear in `pack --help`.   |
|-------------------------------------------------------------|---------------------------------------------------------------------------|

### Functions

| [`check_in`](_autosummary/wads.pack.html.md#wads.pack.check_in)(commit_message, \*[, work_tree, ...])     | Validate, normalize, stage, commit and push your local changes to a remote repository.                                            |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------|
| `clog`(condition, \*args[, log_func])                                                               |                                                                                                                                   |
| `current_configs`(pkg_dir)                                                                          |                                                                                                                                   |
| `current_configs_version`(pkg_dir)                                                                  |                                                                                                                                   |
| [`current_pypi_version`](_autosummary/wads.pack.html.md#wads.pack.current_pypi_version)(pkg_dir, \*[, name, ...])     | Return version of package on pypi.python.org using json.                                                                          |
| `delete_pkg_directories`(pkg_dir[, verbose])                                                        |                                                                                                                                   |
| [`extract_pkg_dir_and_name`](_autosummary/wads.pack.html.md#wads.pack.extract_pkg_dir_and_name)(pkg_spec, \*[, validate]) | Extracts the pkg_dir and pkg_dirname from the input `pkg_spec`.                                                                   |
| [`folders_that_have_init_py_files`](_autosummary/wads.pack.html.md#wads.pack.folders_that_have_init_py_files)(pkg_dir)           | Get a list of folders in the package directory that have an \_\_init_\_.py file.                                                  |
| `generate_and_publish_docs`(pkg_dir, \*[, ...])                                                     |                                                                                                                                   |
| [`get_module_path`](_autosummary/wads.pack.html.md#wads.pack.get_module_path)(module)                            | Get the path to the directory containing the module's code file.                                                                  |
| [`get_name_from_configs`](_autosummary/wads.pack.html.md#wads.pack.get_name_from_configs)(pkg_dir, \*[, ...])          | Get name from local config file (pyproject.toml or setup.cfg)                                                                     |
| [`get_pkg_name`](_autosummary/wads.pack.html.md#wads.pack.get_pkg_name)(pkg_spec[, validate])                 | Get the name of the package from a package name, module object or path.                                                           |
| [`git_commit_and_push`](_autosummary/wads.pack.html.md#wads.pack.git_commit_and_push)(pkg_dir, \*[, version, ...])   | Stage, commit as `"{version}: {commit_message}"` and push the package's folder.                                                   |
| [`go`](_autosummary/wads.pack.html.md#wads.pack.go)(pkg_dir, \*[, version, publish_docs_to, ...])   | Update version, package and deploy: Runs in a sequence: increment_configs_version, update_setup_cfg, run_setup, twine_upload_dist |
| [`goo`](_autosummary/wads.pack.html.md#wads.pack.goo)(pkg_dir, commit_message, \*[, git_dir, ...])   | Validate, normalize, stage, commit and push your local changes to a remote repository.                                            |
| [`highest_pypi_version`](_autosummary/wads.pack.html.md#wads.pack.highest_pypi_version)(pkg_dir, \*[, name, ...])     | Return version of package on pypi.python.org using json.                                                                          |
| `highest_tag_version`(pkg_spec[, ...])                                                              |                                                                                                                                   |
| [`http_get_json`](_autosummary/wads.pack.html.md#wads.pack.http_get_json)(url[, use_requests])                 | Make ah http request to url and get json, and return as python dict                                                               |
| [`increment_configs_version`](_autosummary/wads.pack.html.md#wads.pack.increment_configs_version)(pkg_dir, \*[, version])  | Increment version in config file (pyproject.toml and/or setup.cfg).                                                               |
| `increment_version`(version_str)                                                                    |                                                                                                                                   |
| [`main`](_autosummary/wads.pack.html.md#wads.pack.main)()                                             | Entry point of the `pack` console script.                                                                                         |
| `next_version_for_package`(pkg_dir[, name, ...])                                                    |                                                                                                                                   |
| `pjoin`(\*p)                                                                                        |                                                                                                                                   |
| [`postprocess_ini_section_items`](_autosummary/wads.pack.html.md#wads.pack.postprocess_ini_section_items)(items)               | Transform newline-separated string values into actual list of strings (assuming that intent)                                      |
| [`preprocess_ini_section_items`](_autosummary/wads.pack.html.md#wads.pack.preprocess_ini_section_items)(items)                | Transform list values into newline-separated strings, in view of writing the value to a ini formatted section                     |
| [`process_missing_module_docstrings`](_autosummary/wads.pack.html.md#wads.pack.process_missing_module_docstrings)(\*, pkg_dir)     | Goes through modules of package, sees which ones don't have docstrings, and gives you the option to write one.                    |
| [`pyproject_toml_version`](_autosummary/wads.pack.html.md#wads.pack.pyproject_toml_version)(pkg_spec)                   | Get version from pyproject.toml file.                                                                                             |
| `raise_error`(msg[, error_type])                                                                    |                                                                                                                                   |
| [`read_and_resolve_setup_configs`](_autosummary/wads.pack.html.md#wads.pack.read_and_resolve_setup_configs)(pkg_dir, \*[, ...]) | make setup params and call setup                                                                                                  |
| `read_configs`(pkg_dir[, postproc, section, ...])                                                   |                                                                                                                                   |
| [`run_setup`](_autosummary/wads.pack.html.md#wads.pack.run_setup)(pkg_dir)                                 | Run `python -m build` (modern PEP 517 compliant build)                                                                            |
| [`set_version`](_autosummary/wads.pack.html.md#wads.pack.set_version)(pkg_dir, version)                      | Update version in config file (pyproject.toml and/or setup.cfg)                                                                   |
| [`setup_cfg_version`](_autosummary/wads.pack.html.md#wads.pack.setup_cfg_version)(pkg_spec)                        | Get version from setup.cfg file.                                                                                                  |
| [`sorted_versions`](_autosummary/wads.pack.html.md#wads.pack.sorted_versions)(strings[, version_patch_prefix])   | Filter out and return version strings in (versioning) descending order.                                                           |
| [`twine_upload_dist`](_autosummary/wads.pack.html.md#wads.pack.twine_upload_dist)(pkg_dir, \*[, options_str])      | Publish to pypi.                                                                                                                  |
| [`update_setup_cfg`](_autosummary/wads.pack.html.md#wads.pack.update_setup_cfg)(pkg_dir, \*[, new_deploy, ...])   | Update setup.cfg or pyproject.toml.                                                                                               |
| [`validate_package_name`](_autosummary/wads.pack.html.md#wads.pack.validate_package_name)(name[, raise_error])         | Validate that a package name follows PEP 508 naming conventions.                                                                  |
| [`validate_versions`](_autosummary/wads.pack.html.md#wads.pack.validate_versions)(versions[, ...])                 | Validate versions from different sources.                                                                                         |
| `versions_from_different_sources`(pkg_spec)                                                         |                                                                                                                                   |
| [`versions_from_pypi`](_autosummary/wads.pack.html.md#wads.pack.versions_from_pypi)(pkg_dir, \*[, name, ...])       | Return version of package on pypi.python.org using json.                                                                          |
| `versions_from_tags`(pkg_spec[, ...])                                                               |                                                                                                                                   |
| `write_configs`(pkg_dir, configs[, preproc, ...])                                                   |                                                                                                                                   |

### Exceptions

| [`UploadFailed`](_autosummary/wads.pack.html.md#wads.pack.UploadFailed)   | twine failed: not everything in `dist/` was uploaded.   |
|-----------------------------------------------------------------|---------------------------------------------------------|

### wads.pack.COMMANDS *= [<function generate_and_publish_docs>, <function current_configs>, <function increment_configs_version>, <function current_configs_version>, <function twine_upload_dist>, <function read_and_resolve_setup_configs>, <function update_setup_cfg>, <function go>, <function goo>, <function check_in>, <function get_name_from_configs>, <function run_setup>, <function current_pypi_version>, <function extract_pkg_dir_and_name>, <function git_commit_and_push>, <function process_missing_module_docstrings>]*

The commands `pack` exposes, in the order they appear in `pack --help`.

### *exception* wads.pack.UploadFailed

Bases: [`RuntimeError`](https://docs.python.org/3/builtins/exceptions.html#RuntimeError)

twine failed: not everything in `dist/` was uploaded.

### wads.pack.check_in(commit_message, `*`, work_tree='.', git_dir=None, auto_choose_default_action=False, bypass_docstring_validation=False, bypass_tests=False, bypass_code_formatting=False, verbose=False, pre_git_hooks=())

Validate, normalize, stage, commit and push your local changes to a remote repository.

* **Parameters:**
  * **commit_message** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Your commit message
  * **work_tree** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The relative or absolute path of the working directory. Defaults to ‘.’.
  * **git_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The relative or absolute path of the git directory. If None, it will be taken to be “{work_tree}/.git/”. Defaults to None.
  * **auto_choose_default_action** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Set to True if you don’t want to be prompted and automatically select the default action. Defaults to False.
  * **bypass_docstring_validation** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Set to True if you don’t want to check if a docstring exists for every module, class and function. Defaults to False.
  * **bypass_tests** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Set to True if you don’t want to run doctests and other tests. Defaults to False.
  * **bypass_code_formatting** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Set to True if you don’t want the code to be automatically formatted using axblack. Defaults to False.
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Set to True if you want to log extra information during the process. Defaults to False.
  * **pre_git_hooks** ([`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – A sequence of git commands to run before the git commit. Defaults to ().

### wads.pack.current_pypi_version(pkg_dir, `*`, name=None, use_requests=True)

Return version of package on pypi.python.org using json.

Routes through [`http_get_json()`](_autosummary/wads.pack.html.md#wads.pack.http_get_json), so it works whether or not the optional
`requests` dependency is installed (urllib fallback), and returns `None`
when the package isn’t on PyPI instead of raising.

```pycon
>>> current_pypi_version('wads')
'0.1.19'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.pack.extract_pkg_dir_and_name(pkg_spec, `*`, validate=True)

Extracts the pkg_dir and pkg_dirname from the input `pkg_spec`.
Optionally validates the pkg_dir is actually one (has a pkg_name/_\_init_\_.py file)

Also processes input to get a path from a pathlib.Path object, or a module object,
or a module/package name string.

`pkg_spec` can be an imported package (must be a locally developped package)
whose name and containing directory is the same):

```pycon
>>> import os, wads
>>> pkg_dir, pkg_name = extract_pkg_dir_and_name(wads)
>>> pkg_name
'wads'
>>> os.path.isfile(os.path.join(pkg_dir, pkg_name, '__init__.py'))
True
```

You can also just specify the name of the package (it will be imported):

```pycon
>>> extract_pkg_dir_and_name('wads')
('.../wads', 'wads')
```

Or you can specify the path to the package directory explicitly:

```pycon
>>> extract_pkg_dir_and_name('/home/user/projects/wads')
('/home/user/projects/wads', 'wads')
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.pack.folders_that_have_init_py_files(pkg_dir)

Get a list of folders in the package directory that have an \_\_init_\_.py file.

```pycon
>>> folders_that_have_init_py_files('/home/user/projects/wads')
['wads', 'wads/util', 'wads/pack', 'wads/docs_gen']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.pack.get_module_path(module)

Get the path to the directory containing the module’s code file.

```pycon
>>> import os
>>> get_module_path(os)
'/usr/lib/python3.8'
>>> import sklearn
>>> get_module_path(sklearn)
'/usr/local/lib/python3.8/dist-packages/sklearn'
>>> import local_package
>>> get_module_path(local_package)
'/home/user/projects/local_package/local_package'
```

Read more: [https://github.com/i2mint/wads/discussions/7#discussioncomment-9761632](https://github.com/i2mint/wads/discussions/7#discussioncomment-9761632)

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.pack.get_name_from_configs(pkg_dir, `*`, assert_exists=True, validate_name=True)

Get name from local config file (pyproject.toml or setup.cfg)

### wads.pack.get_pkg_name(pkg_spec, validate=True)

Get the name of the package from a package name, module object or path.
Optionally validates some naming rules.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.pack.git_commit_and_push(pkg_dir, `*`, version=None, verbose=True, answer_yes_to_all_prompts=False, commit_message='', what_to_add='\*')

Stage, commit as `"{version}: {commit_message}"` and push the package’s folder.

* **Parameters:**
  **what_to_add** – What `git add` gets. The default, `"*"`, is every file that is
  tracked or not ignored, deletions included, without the dot files and dot folders
  at the root (name those yourself: `git add .gitignore`). Any other string is
  split and expanded as a shell would; git refuses one that names an ignored file.

### wads.pack.go(pkg_dir, `*`, version=None, publish_docs_to=None, verbose=True, skip_git_commit=False, answer_yes_to_all_prompts=False, twine_upload_options_str='', keep_dist_pkgs=False, commit_message='')

Update version, package and deploy:
Runs in a sequence: increment_configs_version, update_setup_cfg, run_setup, twine_upload_dist

Raises UploadFailed when the upload fails: `dist/` is kept, nothing is committed.

* **Parameters:**
  * **version** – The desired version (if not given, will increment the current version
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to print stuff or not
  * **skip_git_commit** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to skip the git commit and push step
  * **answer_yes_to_all_prompts** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If you do git commit and push, whether to ask confirmation after showing status

### wads.pack.goo(pkg_dir, commit_message, `*`, git_dir=None, auto_choose_default_action=False, bypass_docstring_validation=False, bypass_tests=False, bypass_code_formatting=False, verbose=False)

Validate, normalize, stage, commit and push your local changes to a remote repository.

* **Parameters:**
  * **pkg_dir** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str) *,* *optional*) – The relative or absolute path of the working directory. Defaults to ‘.’.
  * **commit_message** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – Your commit message
  * **git_dir** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str) *,* *optional*) – The relative or absolute path of the git directory. If None, it will be taken to be “{work_tree}/.git/”. Defaults to None.
  * **auto_choose_default_action** ([*bool*](https://docs.python.org/3/builtins/functions.html#bool) *,* *optional*) – Set to True if you don’t want to be prompted and automatically select the default action. Defaults to False.
  * **bypass_docstring_validation** ([*bool*](https://docs.python.org/3/builtins/functions.html#bool) *,* *optional*) – Set to True if you don’t want to check if a docstring exists for every module, class and function. Defaults to False.
  * **bypass_tests** ([*bool*](https://docs.python.org/3/builtins/functions.html#bool) *,* *optional*) – Set to True if you don’t want to run doctests and other tests. Defaults to False.
  * **bypass_code_formatting** ([*bool*](https://docs.python.org/3/builtins/functions.html#bool) *,* *optional*) – Set to True if you don’t want the code to be automatically formatted using axblack. Defaults to False.
  * **verbose** ([*bool*](https://docs.python.org/3/builtins/functions.html#bool) *,* *optional*) – Set to True if you want to log extra information during the process. Defaults to False.

### wads.pack.highest_pypi_version(pkg_dir, `*`, name=None, use_requests=True)

Return version of package on pypi.python.org using json.

```pycon
>>> highest_pypi_version('wads')
'0.1.19'
```

* **Parameters:**
  **package** – Name of the package
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  A version (string) or None if there was an exception (usually means there

### wads.pack.http_get_json(url, use_requests=True)

Make ah http request to url and get json, and return as python dict

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.pack.increment_configs_version(pkg_dir, `*`, version=None)

Increment version in config file (pyproject.toml and/or setup.cfg).

### wads.pack.main()

Entry point of the `pack` console script.

### wads.pack.postprocess_ini_section_items(items)

Transform newline-separated string values into actual list of strings (assuming that intent)

```pycon
>>> section_from_ini = {
...     'name': 'wads',
...     'keywords': '\n\tpackaging\n\tpublishing'
... }
>>> section_for_python = dict(postprocess_ini_section_items(section_from_ini))
>>> section_for_python
{'name': 'wads', 'keywords': ['packaging', 'publishing']}
```

* **Return type:**
  [`Generator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Generator)

### wads.pack.preprocess_ini_section_items(items)

Transform list values into newline-separated strings, in view of writing the value to a ini formatted section

```pycon
>>> section = {
...     'name': 'wads',
...     'keywords': ['documentation', 'packaging', 'publishing']
... }
>>> for_ini = dict(preprocess_ini_section_items(section))
>>> print('keywords =' + for_ini['keywords'])
keywords =
    documentation
    packaging
    publishing
```

* **Return type:**
  [`Generator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Generator)

### wads.pack.process_missing_module_docstrings(`*`, pkg_dir, action='input', exceptions=(), docstr_template='"""\\n{user_input}\\n"""\\n')

Goes through modules of package, sees which ones don’t have docstrings,
and gives you the option to write one.

The function will go through all .py files (except those mentioned in exceptions),
check if there’s a module docstring (that is, that the first non-white characters are
triple-quotes (double or single)).

What happens with that depends on the `action` argument,

If `action='list'`, those modules missing docstrings will be listed.
If `action='count'`, the count of those modules missing docstrings will be returned.

If `action='input'`, for every module you’ll be given the option to enter a
SINGLE LINE module docstring (though you could include multi-lines with n).
Just type the docstring you want and hit enter to go to the next module with missing docstring.
Or, you can also:

> - type exit, or e: To exit this process
> - type skip, or s: To skip the module and go to the next
> - type funcs, or f: To see a print out of functions, classes, and methods
> - just hit enter, to get some lines of code (the first, then the next, etc.)
> - enter a number, or a number:number, to specify what lines you want to see printed

Printing lines helps you write an informed module docstring

:keyword module, docstr, docstrings, module doc strings

### wads.pack.pyproject_toml_version(pkg_spec)

Get version from pyproject.toml file.

### wads.pack.read_and_resolve_setup_configs(pkg_dir, `*`, new_deploy=False, version=None, assert_names=True)

make setup params and call setup

* **Parameters:**
  * **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Directory where the pkg is (which is also where the setup.cfg is)
  * **new_deploy** – whether this setup for a new deployment (publishing to pypi) or not
  * **version** – The version number to set this up as.
    If not given will look at setup.cfg[metadata] for one,
    and if not found there will use the current version (requesting pypi.org)
    and bump it if the new_deploy flag is on

### wads.pack.run_setup(pkg_dir)

Run `python -m build` (modern PEP 517 compliant build)

### wads.pack.set_version(pkg_dir, version)

Update version in config file (pyproject.toml and/or setup.cfg)

### wads.pack.setup_cfg_version(pkg_spec)

Get version from setup.cfg file.

### wads.pack.sorted_versions(strings, version_patch_prefix='')

Filter out and return version strings in (versioning) descending order.

### wads.pack.twine_upload_dist(pkg_dir, `*`, options_str=None)

Publish to pypi. Runs `python -m twine upload dist/*`

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### wads.pack.update_setup_cfg(pkg_dir, `*`, new_deploy=False, version=None, verbose=True)

Update setup.cfg or pyproject.toml.
If version is not given, will ask pypi (via http request) what the current version
is, and increment that.

### wads.pack.validate_package_name(name, raise_error=True)

Validate that a package name follows PEP 508 naming conventions.

Package names must:

- Begin and end with ASCII letters or digits
- Contain only ASCII letters, digits, underscores, hyphens, and periods

* **Parameters:**
  * **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The package name to validate
  * **raise_error** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, raises ValueError on invalid name. If False, returns bool.
* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
* **Returns:**
  True if valid, False if invalid (when raise_error=False)
* **Raises:**
  [**ValueError**](https://docs.python.org/3/builtins/exceptions.html#ValueError) – If name is invalid and raise_error=True

### Examples

```pycon
>>> validate_package_name('wads')
True
>>> validate_package_name('wads-test')
True
>>> validate_package_name('wads_test')
True
>>> validate_package_name('_wads_test', raise_error=False)
False
>>> validate_package_name('wads-test-', raise_error=False)
False
```

### wads.pack.validate_versions(versions, action_when_not_valid=<function raise_error>)

Validate versions from different sources.

You get the versions input from the `versions_from_different_sources` function.

* **Parameters:**
  * **versions** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – A dictionary with the versions from different sources
  * **action_when_not_valid** – A function that will be called when the versions are not valid
    Default is to raise a ValueError with the error message.
    Another option is to print the error message, log it, or issue a warning.
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
* **Returns:**
  The versions if they are valid

### wads.pack.versions_from_pypi(pkg_dir, `*`, name=None, use_requests=True)

Return version of package on pypi.python.org using json.

* **Parameters:**
  **package** – Name of the package
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)
* **Returns:**
  A version (string) or None if there was an exception (usually means there


# _autosummary/wads.populate.html.md

# wads.populate

Populate a package directory with useful packaging files.

Provides the `populate_pkg_dir` function to add standard files like
README.md, pyproject.toml, and .gitignore.

### Module Attributes

| [`FRONTEND_ONLY_KINDS`](_autosummary/wads.populate.html.md#wads.populate.FRONTEND_ONLY_KINDS)   | the frontend profiles that make up such a repo (issue #232).   |
|------------------------------------------------------------------------|----------------------------------------------------------------|
| [`PYTHON_PROJECT_TYPES`](_autosummary/wads.populate.html.md#wads.populate.PYTHON_PROJECT_TYPES)  | The `project_type` values of a Python project.                 |

### Functions

| [`cd`](_autosummary/wads.populate.html.md#wads.populate.cd)(newdir[, verbose])                            | Change your working directory, do stuff, and change back to the original         |
|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------|
| `clog`(\*args[, condition, log_func])                                                             |                                                                                  |
| `gen_readme_text`(name[, text])                                                                   |                                                                                  |
| [`get_github_project_description`](_autosummary/wads.populate.html.md#wads.populate.get_github_project_description)(repo[, ...])      | Get a project's description from GitHub, falling back to a default.              |
| [`main`](_autosummary/wads.populate.html.md#wads.populate.main)()                                           | Entry point of the `populate` console script.                                    |
| [`populate_pkg_dir`](_autosummary/wads.populate.html.md#wads.populate.populate_pkg_dir)(pkg_dir[, version, ...])        | Populate project directory root with useful packaging files, if they're missing. |
| [`populate_proj_from_url`](_autosummary/wads.populate.html.md#wads.populate.populate_proj_from_url)(url[, proj_rootdir, ...]) | git clone a repository and set the resulting folder up for packaging.            |
| [`update_pack_and_setup_py`](_autosummary/wads.populate.html.md#wads.populate.update_pack_and_setup_py)(target_pkg_dir[, ...])  | Just copy over setup.py and pack.py (moving the original to be prefixed by '_'   |
| [`write_pyproject_configs`](_autosummary/wads.populate.html.md#wads.populate.write_pyproject_configs)(pkg_dir, configs, \*)    | Write pyproject.toml file from template and configs.                             |

### Classes

| [`PopulateTracker`](_autosummary/wads.populate.html.md#wads.populate.PopulateTracker)()   | Track actions during populate for summary reporting.   |
|----------------------------------------------------------------------|--------------------------------------------------------|

### wads.populate.FRONTEND_ONLY_KINDS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)* *= {'ts-package': ('ts-package',)}*

the frontend profiles
that make up such a repo (issue #232). Every other `project_type` is a Python
project; add a kind here to add a repo type that has none.

* **Type:**
  Repo kinds that are not a Python project, by `project_type`

### wads.populate.PYTHON_PROJECT_TYPES *= ('lib', 'app')*

The `project_type` values of a Python project.

### *class* wads.populate.PopulateTracker

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Track actions during populate for summary reporting.

#### add(filename)

Record a file that was added.

#### attention(filename, reason=None)

Record a file that needs attention with optional reason.

#### error(filename, error)

Record a file operation that failed.

#### print_summary(verbose=True)

Print emoji-based summary of what happened.

#### skip(filename)

Record a file that was skipped (already exists).

### wads.populate.cd(newdir, verbose=True)

Change your working directory, do stuff, and change back to the original

### wads.populate.get_github_project_description(repo, default_factory=<function \_mk_default_project_description>, \*, token=None, use_gh_cli=True)

Get a project’s description from GitHub, falling back to a default.

Resolution order (each step is skipped when it yields nothing):

1. **GitHub REST API.** A token (the `token` argument, else the
   `GITHUB_TOKEN` / `GH_TOKEN` env var) is sent as a bearer token so
   private repositories you can access are reachable. Without a token the
   API only sees public repos – private repos return 404.
2. \*\*The `gh` CLI\*\* (`gh repo view`), if installed and authenticated –
   the easiest way to reach private repos without managing a token.
3. `default_factory(org/proj)` – a placeholder description.

Never raises on a fetch failure: a missing or unreachable description should
not block project creation (a genuinely missing repo surfaces clearly at the
subsequent `git clone`).

### wads.populate.main()

Entry point of the `populate` console script.

### wads.populate.populate_pkg_dir(pkg_dir, version='0.0.1', description='There is a bit of an air of mystery around this project...', `*`, root_url=None, author=None, license='mit', description_file='README.md', keywords=[], install_requires=[], long_description='file:README.md', long_description_content_type='text/markdown', include_pip_install_instruction_in_readme=True, verbose=True, overwrite=(), defaults_from=None, create_docsrc=False, skip_docsrc_gen=False, skip_ci_def_gen=False, migrate=False, create_gitattributes=True, create_setup_py=False, create_community_files=False, version_control_system=None, ci_def_path=None, ci_tpl_path=None, project_type='lib', frontend='', with_npm=False, npm_subdir='js', npm_package_name=None, npm_version=None, npm_package_manager='npm', create_tests=False, native='', \*\*configs)

Populate project directory root with useful packaging files, if they’re missing.

```pycon
>>> from wads.populate import populate_pkg_dir
>>> import os
>>> name = 'wads'
>>> pkg_dir = f'/path/to/projects/{name}'
>>> populate_pkg_dir(pkg_dir,
...                  description='Tools for packaging',
...                  root_url=f'https://github.com/i2mint',
...                  author='OtoSense')
```

* **Parameters:**
  * **pkg_dir** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str) *,* *optional*) – The relative or absolute path of the working directory. Defaults to ‘.’.
  * **version** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The desired version
  * **description** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Short description of project
  * **root_url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Root url of the code repository (not the url of the project, but one level up that!)
  * **author** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Author of the package
  * **license** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – License name for the package (should be recognized by pypi). Default is ‘mit’
  * **description_file** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – File name containing a description of the project. Default is ‘README.md’
  * **keywords** ([`list`](https://docs.python.org/3/builtins/stdtypes.html#list) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Keywords to include in pypi publication
  * **install_requires** ([`list`](https://docs.python.org/3/builtins/stdtypes.html#list) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – The (pip install) names of of the packages required to install the package we’re generating
  * **long_description** – Text of the long description. Default is “[file:README.md](file:README.md)” (takes contents of README.md)
  * **long_description_content_type** – How to parse the long_description. Default is “text/markdown”
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Set to True if you want to log extra information during the process. Defaults to False.
  * **default_from** – Name of field to look up in wads_configs to get defaults from,
    or ‘user_input’ to get it from user input.
  * **skip_docsrc_gen** – Skip the generation of documentation stuff
  * **create_docsrc** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, create and populate a `docsrc/` directory (overrides skip_docsrc_gen).
  * **skip_ci_def_gen** – Skip the generation of the CI stuff
  * **create_setup_py** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, create setup.py for backward compatibility (default: False, not needed with Hatchling).
  * **create_community_files** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, create community files (.editorconfig, issue/PR templates, dependabot.yml). Default: False.
  * **migrate** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, migrate existing setup.cfg to pyproject.toml and old CI to new CI format.
    Will fail if old CI has unmappable content.
  * **create_gitattributes** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True (default), create a .gitattributes file with ‘

    ```
    *
    ```

    .ipynb linguist-documentation’.
  * **version_control_system** – ‘github’ or ‘gitlab’ (will TRY to be resolved from root url if not given)
  * **ci_def_path** – Path of the CI definition
  * **ci_tpl_path** – Pater of the template definition
  * **project_type** – `lib` (default) or `app` for a Python project; or a repo kind
    with no Python project (`FRONTEND_ONLY_KINDS`): `ts-package`, a repo that is
    only a TypeScript package at its root (`-f ts-package` means the same).
  * **frontend** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Comma-separated list of frontend profiles to add (issue
    #39), e.g. `"ts"` or `"js,ts"`. Available profiles: `js` (the
    original npm overlay), `ts` (single-package TypeScript), and
    `ts-monorepo` (pnpm workspaces + turbo); `ts-package` (alias of
    `project_type='ts-package'`) makes the repo
    itself a TypeScript package, with no Python project. Each component lands in its
    own subdir with its own path-filtered workflow, so multiple profiles
    never collide. Empty by default. The single-component overrides below
    (`npm_subdir` / `npm_package_name` / `npm_package_manager`) apply
    only when exactly one profile is selected; with several, each profile
    uses its own defaults.
  * **with_npm** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Back-compat alias for `frontend="js"` (issue #32). If
    True, adds the `js` profile: a `<npm_subdir>/package.json` (with a
    `wads.ci` config block) and a `.github/workflows/npm-ci.yml` stub
    calling wads’s reusable NPM workflow. Off by default.
  * **npm_subdir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Subdirectory holding the JS/TS package (default `js`).
  * **npm_package_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – npm package name (defaults to the project name).
  * **npm_version** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – initial npm package version (default: the `[project].version`
    of the Python project’s `pyproject.toml`, else `0.0.1`).
  * **npm_package_manager** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – package manager for the JS/TS package —
    `"npm"` (default) or `"pnpm"`. pnpm consumers should also declare a
    `"packageManager": "pnpm@x.y.z"` field in package.json.
  * **create_tests** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, scaffold a `tests/` folder (`__init__.py`,
    a `test_<name>.py` smoke test, and a `tests/util.py` data accessor).
    Off by default so default output is unchanged.
  * **native** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Native backend for a compiled core (issue #214); `"maturin"` is
    the only one. Scaffolds a Cargo workspace (`rust/core` pure Rust, `rust/py`
    the PyO3 binding built as `<name>._core`, abi3), `rust-toolchain.toml`, a
    facade `<name>/__init__.py` with stub and reference, tests, and generates
    `Cargo.lock` when cargo is available: the layout wads’ native CI path builds.
    A new pyproject.toml gets the maturin build system and `[tool.maturin]`; an
    existing one is never rewritten, and the tables it lacks are reported under
    “Needs attention”. Existing files are skipped as usual. Empty by default.
  * **configs** – Extra configurations
* **Returns:**

### wads.populate.populate_proj_from_url(url, proj_rootdir=None, description=None, license='mit', \*\*kwargs)

git clone a repository and set the resulting folder up for packaging.

### wads.populate.update_pack_and_setup_py(target_pkg_dir, copy_files=('setup.py', 'wads/data/MANIFEST.in'))

Just copy over setup.py and pack.py (moving the original to be prefixed by ‘_’

### wads.populate.write_pyproject_configs(pkg_dir, configs, `*`, native='')

Write pyproject.toml file from template and configs.

* **Parameters:**
  * **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to package directory
  * **configs** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)) – Dictionary of configuration values
  * **native** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Native backend (e.g. `"maturin"`) whose pyproject tables replace the
    hatchling build system (`wads.profiles.merge_native_pyproject`); `""`
    (default) keeps the template’s hatchling setup.


# _autosummary/wads.private_repo_ci.html.md

# wads.private_repo_ci

How CI runs in the private repositories `setup_project` creates: a user setting.

GitHub Actions minutes are free on public repositories and metered on private ones, so a
new private repository may want something else than “every push and pull request, on
GitHub’s runners”. Say what, per owner, in the user preferences
([`wads.user_dirs.user_preferences_path()`](_autosummary/wads.user_dirs.html.md#wads.user_dirs.user_preferences_path)):

```default
[new_private_repo_ci]
my-user = "runner:my-label"   # on a self-hosted runner that has this label
"*" = "on-demand"             # every other owner
```

The ways:

- `"auto"` (the default): as wads always has.
- `"on-demand"`: CI runs only when asked ([`wads.ci_trigger`](_autosummary/wads.ci_trigger.html.md#module-wads.ci_trigger)).
- `"runner:LABEL"`: the Linux jobs run on a self-hosted runner. The repository gets the
  full workflow (`wads.github_ci_uv_path`) and not the stub that calls wads’, since
  GitHub gives a called workflow the caller’s runners only when both have the same owner.
  Its Linux jobs follow the repository variable [`RUNS_ON_VARIABLE`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.RUNS_ON_VARIABLE), set to `LABEL`,
  **in a private repository only**: in a public one anybody who opens a pull request would
  run code on that machine. Windows tests are switched off, as they would still run on
  GitHub’s metered runners. Registering the runner is yours to do: until one is online with
  that label, jobs wait.

A runner label says where jobs should go, not that a machine is there to take them. To ask
first, name a command of your own at the **top level** of the preferences, before any
table ([`RUNNER_CHECK_KEY`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.RUNNER_CHECK_KEY)):

```default
private_repo_ci_runner_check = "my-runner-check has-slot"
```

`setup_project` runs it, with the repository’s `OWNER/NAME` added at the end, before
it uses a runner that the preferences chose. It is not run through a shell. Exit status 0
keeps the runner. Anything else (no such command, no answer in time) leaves CI
on-demand, and the last line the command printed (on stdout, else on stderr) says why. A runner asked for by name, in
the `private_repo_ci` argument, is not checked.

With no such setting nothing changes. `setup_project(..., private_repo_ci=...)` and
`wads setup-project --private-repo-ci ...` say it for one repository.

### Module Attributes

| [`RUNNER_CHECK_KEY`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.RUNNER_CHECK_KEY)   | The top-level preference naming the command that says whether a runner is there.         |
|---------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| [`ANY_OWNER`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.ANY_OWNER)          | The key of the setting that answers for every owner without one of their own.            |
| [`RUNS_ON_VARIABLE`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.RUNS_ON_VARIABLE)   | The repository variable that the Linux jobs of the full workflow read their runner from. |

### Functions

| [`apply_way`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.apply_way)(way, \*, repo, pkg_dir)               | Make CI run `way` in the private `repo` (`OWNER/NAME`), whose `pkg_dir` was populated with the [`workflow_template()`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.workflow_template) of `way`.                                                                       |
|--------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`check_way`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.check_way)(way, \*[, source])                    | `way`, or `ValueError` when it is not one of the ways.                                                                                                                                                                                              |
| [`runner_label`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.runner_label)(way)                               | The label of a `"runner:LABEL"` way, None for the other ways.                                                                                                                                                                                       |
| [`way_for_owner`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.way_for_owner)(owner, preferences)               | How CI runs in a new private repository of `owner`, by the user's preferences.                                                                                                                                                                      |
| [`way_if_runner_ready`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.way_if_runner_ready)(way, \*, repo, preferences) | `(way, message)`: `"on-demand"` in place of a runner that the user's own check ([`RUNNER_CHECK_KEY`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.RUNNER_CHECK_KEY)) does not confirm for `repo`; without a check, or for another way, `way` as it is and no message. |
| [`workflow_template`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.workflow_template)(way)                          | The template of `ci.yml` that `way` needs, None for the usual one.                                                                                                                                                                                  |

### wads.private_repo_ci.ANY_OWNER *= '\*'*

The key of the setting that answers for every owner without one of their own.

### wads.private_repo_ci.RUNNER_CHECK_KEY *= 'private_repo_ci_runner_check'*

The top-level preference naming the command that says whether a runner is there.

### wads.private_repo_ci.RUNS_ON_VARIABLE *= 'CI_RUNS_ON'*

The repository variable that the Linux jobs of the full workflow read their runner from.

### wads.private_repo_ci.apply_way(way, `*`, repo, pkg_dir)

Make CI run `way` in the private `repo` (`OWNER/NAME`), whose `pkg_dir` was
populated with the [`workflow_template()`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.workflow_template) of `way`.

Returns `{"step": ..., "warning": ..., "message": ...}`: `step` when it was done,
`warning` when it was not (every push and pull request then runs CI on GitHub’s
runners), and one line for the user. A failure is reported, never raised: the repository exists by now.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.private_repo_ci.check_way(way, `*`, source='private_repo_ci')

`way`, or `ValueError` when it is not one of the ways.

```pycon
>>> check_way("on-demand")
'on-demand'
>>> check_way("on demand")
Traceback (most recent call last):
...
ValueError: private_repo_ci: 'on demand' is not "auto", "on-demand" or "runner:LABEL"
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.private_repo_ci.runner_label(way)

The label of a `"runner:LABEL"` way, None for the other ways.

```pycon
>>> runner_label("runner:my-label"), runner_label("on-demand")
('my-label', None)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.private_repo_ci.way_for_owner(owner, preferences)

How CI runs in a new private repository of `owner`, by the user’s preferences.

```pycon
>>> prefs = {"new_private_repo_ci": {"Me": "runner:mine", "*": "on-demand"}}
>>> way_for_owner("me", prefs), way_for_owner("an-org", prefs), way_for_owner("me", {})
('runner:mine', 'on-demand', 'auto')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.private_repo_ci.way_if_runner_ready(way, `*`, repo, preferences)

`(way, message)`: `"on-demand"` in place of a runner that the user’s own check
([`RUNNER_CHECK_KEY`](_autosummary/wads.private_repo_ci.html.md#wads.private_repo_ci.RUNNER_CHECK_KEY)) does not confirm for `repo`; without a check, or for
another way, `way` as it is and no message.

```pycon
>>> way_if_runner_ready("runner:my-label", repo="me/pkg", preferences={})
('runner:my-label', '')
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.private_repo_ci.workflow_template(way)

The template of `ci.yml` that `way` needs, None for the usual one.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/wads.profiles.html.md

# wads.profiles

Declarative generation *profiles* and *overlays* built on the engine.

A *profile* is a named declarative description of a project setup expressed as a
list of [`wads.templating.Artifact`](_autosummary/wads.templating.html.md#wads.templating.Artifact). The default profile (`python-lib`)
is produced by [`wads.populate`](_autosummary/wads.populate.html.md#module-wads.populate).

This module hosts two opt-in overlays added *on top of* an existing project:

- The **frontend profile registry** (issue #39): a small registry of
  language/toolchain profiles – `js` (the original #32 overlay, the
  back-compat anchor), `ts` (single-package TypeScript), and `ts-monorepo`
  (pnpm workspaces + turbo). A project may declare several frontend components
  (e.g. `js` *and* `ts`); each lives in its own subdir with its own
  path-filtered workflow, so they never collide. Selected via
  `populate --frontend <profile>[,<profile>]` (`--with-npm` stays as an
  alias for `--frontend js`). Profiles are extensible through
  [`register_frontend_profile()`](_autosummary/wads.profiles.html.md#wads.profiles.register_frontend_profile).
- The **tests-folder overlay** (issue #4): scaffolds a `tests/` package.
- The **native-core registry** (issue #214): a Rust core built by maturin behind
  a Python facade (`populate --native maturin`); see [`apply_native()`](_autosummary/wads.profiles.html.md#wads.profiles.apply_native).

Nothing here runs by default; the Python `populate` path and the
`name/name/` root layout are untouched.

### Module Attributes

| [`DFLT_SHARED_FIXTURES_DIR`](_autosummary/wads.profiles.html.md#wads.profiles.DFLT_SHARED_FIXTURES_DIR)   | Where a Python package and its npm twin keep the golden cases both test suites run (i2mint/wads#209).                                   |
|-----------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_RUST_DIR`](_autosummary/wads.profiles.html.md#wads.profiles.DFLT_RUST_DIR)              | Where a Rust core lives in the native (maturin) layout; when present, a change there runs the npm CI too (a wasm build may compile it). |
| [`ROOT_SUBDIR`](_autosummary/wads.profiles.html.md#wads.profiles.ROOT_SUBDIR)                | `subdir` of a component that is the repo root (a TypeScript-only package).                                                              |
| [`DFLT_VITEST_RANGE`](_autosummary/wads.profiles.html.md#wads.profiles.DFLT_VITEST_RANGE)          | vitest's semver range in the `ts` template.                                                                                             |
| [`DFLT_NODE_VERSIONS`](_autosummary/wads.profiles.html.md#wads.profiles.DFLT_NODE_VERSIONS)         | Node versions a component's CI matrix runs, unless its profile says otherwise.                                                          |
| [`EXAMPLE_PACKAGE_DIR`](_autosummary/wads.profiles.html.md#wads.profiles.EXAMPLE_PACKAGE_DIR)        | Where the `ts-monorepo` example package lives, relative to the workspace root.                                                          |
| [`LICENSE_FILENAMES`](_autosummary/wads.profiles.html.md#wads.profiles.LICENSE_FILENAMES)          | Root licence file names a frontend component copies, in order of preference.                                                            |
| [`FRONTEND_PROFILES`](_autosummary/wads.profiles.html.md#wads.profiles.FRONTEND_PROFILES)          | The frontend profile registry.                                                                                                          |
| [`NATIVE_PROFILES`](_autosummary/wads.profiles.html.md#wads.profiles.NATIVE_PROFILES)            | The native-backend registry.                                                                                                            |

### Functions

| [`apply_frontend`](_autosummary/wads.profiles.html.md#wads.profiles.apply_frontend)(pkg_dir, \*[, profile, ...])        | Apply one frontend profile component to an existing project directory.        |
|-----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`apply_native`](_autosummary/wads.profiles.html.md#wads.profiles.apply_native)(pkg_dir, \*[, backend, license, ...]) | Scaffold a native core (`backend`) into the project at `pkg_dir`.             |
| [`apply_npm_overlay`](_autosummary/wads.profiles.html.md#wads.profiles.apply_npm_overlay)(pkg_dir, \*, project_name)       | Deprecated alias for `apply_frontend(profile="js", ...)` (issue #32 surface). |
| [`apply_tests_overlay`](_autosummary/wads.profiles.html.md#wads.profiles.apply_tests_overlay)(pkg_dir, \*, project_name)     | Scaffold a `tests/` folder in an existing project (issue #4).                 |
| [`default_npm_watch_paths`](_autosummary/wads.profiles.html.md#wads.profiles.default_npm_watch_paths)([repo_dir])                | Inputs outside its subdir an npm component's CI should run on.                |
| [`find_license_file`](_autosummary/wads.profiles.html.md#wads.profiles.find_license_file)(repo_dir, \*[, names])           | `(file name, text)` of the repo's root licence, or `None` if it has none.     |
| [`frontend_context`](_autosummary/wads.profiles.html.md#wads.profiles.frontend_context)(\*, profile_name, project_name)   | Build the render context shared by all frontend-profile templates.            |
| [`get_frontend_profile`](_autosummary/wads.profiles.html.md#wads.profiles.get_frontend_profile)(name)                         | Look up a registered profile, with an informative error if unknown.           |
| [`get_native_profile`](_autosummary/wads.profiles.html.md#wads.profiles.get_native_profile)(name)                           | Look up a registered native profile, with an informative error if unknown.    |
| [`git_repository_url`](_autosummary/wads.profiles.html.md#wads.profiles.git_repository_url)(url)                            | `url` as the `git+https://....git` form package.json's `repository` takes.    |
| [`make_tests_overlay_artifacts`](_autosummary/wads.profiles.html.md#wads.profiles.make_tests_overlay_artifacts)(project_name, \*)     | Artifacts that scaffold a `tests/` folder for a project.                      |
| [`merge_native_pyproject`](_autosummary/wads.profiles.html.md#wads.profiles.merge_native_pyproject)(pyproject, fragment, \*)    | A copy of `pyproject` with a native `fragment` merged in (for a NEW package). |
| [`native_artifacts`](_autosummary/wads.profiles.html.md#wads.profiles.native_artifacts)(backend, project_name, \*[, ...]) | The `Artifact` list a native backend writes for `project_name`.               |
| [`native_facade_todo`](_autosummary/wads.profiles.html.md#wads.profiles.native_facade_todo)(pkg_dir, project_name, \*)      | The lines a kept (real) facade lacks for the template's tests ('' if none).   |
| [`native_licence`](_autosummary/wads.profiles.html.md#wads.profiles.native_licence)(pkg_dir)                            | The SPDX expression the package at `pkg_dir` declares, or `None`.             |
| [`native_names`](_autosummary/wads.profiles.html.md#wads.profiles.native_names)(project_name, \*[, license, backend]) | Map the template tokens to their values for `project_name`.                   |
| [`native_pyproject_fragment`](_autosummary/wads.profiles.html.md#wads.profiles.native_pyproject_fragment)(project_name, \*[, ...]) | The pyproject tables `backend` needs, for `project_name`.                     |
| [`native_pyproject_gaps`](_autosummary/wads.profiles.html.md#wads.profiles.native_pyproject_gaps)(pyproject, project_name, \*) | `(required, recommended)`: what an EXISTING pyproject lacks for `backend`.    |
| [`native_pyproject_todo`](_autosummary/wads.profiles.html.md#wads.profiles.native_pyproject_todo)(pyproject, project_name, \*) | What an EXISTING pyproject needs for `backend`, as TOML text ('' if nothing). |
| [`npm_overlay_artifacts`](_autosummary/wads.profiles.html.md#wads.profiles.npm_overlay_artifacts)([npm_subdir])                | Deprecated: the `js` overlay artifacts.                                       |
| [`npm_overlay_context`](_autosummary/wads.profiles.html.md#wads.profiles.npm_overlay_context)(\*, project_name[, ...])       | Deprecated: render context for the `js` overlay.                              |
| [`register_frontend_profile`](_autosummary/wads.profiles.html.md#wads.profiles.register_frontend_profile)(profile)                 | Register (or override) a frontend profile by name.                            |
| [`register_native_profile`](_autosummary/wads.profiles.html.md#wads.profiles.register_native_profile)(profile)                   | Register (or override) a native profile by name.                              |

### Classes

| [`FrontendProfile`](_autosummary/wads.profiles.html.md#wads.profiles.FrontendProfile)(name, default_subdir, ...[, ...])   | A declarative frontend language/toolchain profile.                           |
|------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------|
| [`NativeProfile`](_autosummary/wads.profiles.html.md#wads.profiles.NativeProfile)(name, template_dir, ...[, ...])       | A native (compiled-extension) backend that `populate --native` can scaffold. |

### wads.profiles.DFLT_NODE_VERSIONS *= ('20', '22', '24')*

Node versions a component’s CI matrix runs, unless its profile says otherwise.

### wads.profiles.DFLT_RUST_DIR *= 'rust'*

Where a Rust core lives in the native (maturin) layout; when present, a change
there runs the npm CI too (a wasm build may compile it).

### wads.profiles.DFLT_SHARED_FIXTURES_DIR *= 'fixtures'*

Where a Python package and its npm twin keep the golden cases both test suites
run (i2mint/wads#209). A change there runs the npm CI as well as the Python CI.

### wads.profiles.DFLT_VITEST_RANGE *= '^3'*

vitest’s semver range in the `ts` template. 3.x still installs on Node 20; 2.x has a
critical advisory (tinypool) and 4.x a moderate one (`@vitest/mocker`); 5.x needs
Node >= 22.12, so only a profile that sets a Node floor of 22 uses it.

### wads.profiles.EXAMPLE_PACKAGE_DIR *= 'packages/core'*

Where the `ts-monorepo` example package lives, relative to the workspace root.

### wads.profiles.FRONTEND_PROFILES *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)* *= {'js': FrontendProfile(name='js', default_subdir='js', default_package_manager='npm', artifacts=<function \_js_artifacts>, description='JavaScript single package (the original #32 overlay).', context_defaults={}), 'ts': FrontendProfile(name='ts', default_subdir='ts', default_package_manager='npm', artifacts=<function \_ts_artifacts>, description='TypeScript single package (tsconfig + tsup build + vitest).', context_defaults={}), 'ts-monorepo': FrontendProfile(name='ts-monorepo', default_subdir='ts', default_package_manager='pnpm', artifacts=<function \_ts_monorepo_artifacts>, description='TypeScript monorepo (pnpm workspaces + turbo).', context_defaults={}), 'ts-package': FrontendProfile(name='ts-package', default_subdir='.', default_package_manager='npm', artifacts=<function \_ts_artifacts>, description='A repo that is only a TypeScript package, at its root (no Python project; Node >= 22, CI on 22 and 24).', context_defaults={'node_versions': ('22', '24'), 'engines_node': '>=22.12', 'vitest_range': '^5'})}*

The frontend profile registry. Extend it via [`register_frontend_profile()`](_autosummary/wads.profiles.html.md#wads.profiles.register_frontend_profile).

### *class* wads.profiles.FrontendProfile(name, default_subdir, default_package_manager, artifacts, description='', context_defaults=dict())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A declarative frontend language/toolchain profile.

* **Parameters:**
  * **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – registry key (e.g. `"js"`, `"ts"`, `"ts-monorepo"`).
  * **default_subdir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – subdir the component lives in when unspecified.
  * **default_package_manager** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"npm"` or `"pnpm"`.
  * **artifacts** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]) – `context -> list[Artifact]` builder for this profile.
  * **description** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one-line human summary.
  * **context_defaults** ([`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)) – [`frontend_context()`](_autosummary/wads.profiles.html.md#wads.profiles.frontend_context) keyword defaults this profile
    sets (`node_versions`, `engines_node`, `vitest_range`).

### wads.profiles.LICENSE_FILENAMES *= ('LICENSE', 'LICENSE.md', 'LICENSE.txt', 'LICENCE', 'COPYING')*

Root licence file names a frontend component copies, in order of preference.

### wads.profiles.NATIVE_PROFILES *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)* *= {'maturin': NativeProfile(name='maturin', template_dir='/home/runner/work/wads/wads/wads/data/native/maturin', pyproject_fragment='/home/runner/work/wads/wads/wads/data/native/maturin_pyproject.toml', replaces=('build-system',), drops=('tool.hatch',), facade='tmpl_pkg/_\_init_\_.py', new_package_only=('tmpl_pkg/py.typed',), gitignore_patterns=('target', '\*.so'), lockfile='Cargo.lock', lockfile_command=('cargo', 'generate-lockfile', '--quiet'), lockfile_env=(('RUSTUP_AUTO_INSTALL', '0'),), missing_toolchain=('is not installed', 'rustup toolchain install'), toolchain_pin=('rust-toolchain.toml', 'toolchain', 'channel'), toolchain_list=('rustup', 'toolchain', 'list'), unlicensed=(('license = "tmpl-license"', '# license = "<SPDX id>"'), ('license.workspace = true', '# license.workspace = true')), description='Rust core (rust/core) + PyO3 binding (rust/py) built by maturin.')}*

The native-backend registry. Extend it via [`register_native_profile()`](_autosummary/wads.profiles.html.md#wads.profiles.register_native_profile).

### *class* wads.profiles.NativeProfile(name, template_dir, pyproject_fragment, replaces=(), drops=(), facade='', new_package_only=(), gitignore_patterns=(), lockfile='', lockfile_command=(), lockfile_env=(), missing_toolchain=(), toolchain_pin=(), toolchain_list=(), unlicensed=(), description='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A native (compiled-extension) backend that `populate --native` can scaffold.

Paths are template paths (with the tokens); pyproject tables are dotted
(`"tool.hatch"`).

* **Parameters:**
  * **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – registry key; also the backend name `wads.native_build` knows.
  * **template_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – folder of files written at their (token-substituted) paths.
  * **pyproject_fragment** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – TOML file of the pyproject tables the backend needs.
  * **replaces** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – fragment tables that replace the pyproject’s whole (rather than
    merge into it), e.g. `"build-system"`.
  * **drops** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – tables a NEW pyproject loses, because they configure what
    `replaces` replaced (e.g. `"tool.hatch"`); an existing one is told to.
  * **facade** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – the package’s `__init__.py` template. A missing or blank one is
    written; a real one is kept and the lines the template tests need are reported.
  * **new_package_only** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – files written only when the package is new (no real facade).
  * **gitignore_patterns** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – `.gitignore` entries the layout relies on.
  * **lockfile** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – lockfile the build needs (`--locked`), generated when missing.
  * **lockfile_command** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – command generating `lockfile`, run in the project root.
  * **lockfile_env** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – `(name, value)` pairs added to that command’s environment.
  * **missing_toolchain** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – `(marker, command)`: when the lockfile command’s stderr
    has `marker`, the pinned toolchain is missing and `command` installs it.
  * **toolchain_pin** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – `(file, table, key)` naming the pinned toolchain channel
    (checked against `toolchain_list` before the lockfile command runs).
  * **toolchain_list** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – command listing the installed toolchains, one per line.
  * **unlicensed** ([`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)) – `(text, replacement)` pairs applied to the templates when the
    package’s licence cannot be determined (the crates then declare none).
  * **description** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – one-line human summary.

### wads.profiles.ROOT_SUBDIR *= '.'*

`subdir` of a component that is the repo root (a TypeScript-only package).

### wads.profiles.apply_frontend(pkg_dir, `*`, profile='js', project_name, description='', license=None, subdir=None, package_name=None, version='0.0.1', package_manager=None, workspace_glob='packages/\*', example_package_name=None, watch_paths=None, repository_url=None, overwrite=(), on_add=None, on_skip=None)

Apply one frontend profile component to an existing project directory.

`subdir` and `package_manager` default to the selected profile’s
defaults. `watch_paths` are the inputs outside the subdir that also run the
component’s CI (default [`default_npm_watch_paths()`](_autosummary/wads.profiles.html.md#wads.profiles.default_npm_watch_paths) of `pkg_dir`).
Returns the [`wads.templating.GenerationResult`](_autosummary/wads.templating.html.md#wads.templating.GenerationResult).

```pycon
>>> import tempfile
>>> d = tempfile.mkdtemp()
>>> res = apply_frontend(d, profile="ts", project_name="widget")
>>> sorted(res.added)
['.github/workflows/npm-ci-ts.yml', 'ts/package.json', 'ts/src/index.test.ts',
 'ts/src/index.ts', 'ts/tsconfig.json', 'ts/tsconfig.test.json']
```

* **Return type:**
  [`GenerationResult`](_autosummary/wads.templating.html.md#wads.templating.GenerationResult)

### wads.profiles.apply_native(pkg_dir, \*, backend='maturin', project_name, license=None, overwrite=(), generate_lockfile=True, lockfile_timeout=300, on_add=None, on_skip=None, on_error=None, on_attention=<function \_warn_attention>)

Scaffold a native core (`backend`) into the project at `pkg_dir`.

Writes the backend’s template files that do not exist yet (`overwrite` names the
ones to replace). A missing or blank facade (`__init__.py`) is written; a real one
is kept, the files of a new package only (`py.typed`) are left out, and the lines
the template’s tests need are reported. `on_attention(filename, reason)` also gets
missing `.gitignore` entries and a lockfile it could not generate. pyproject.toml is
not touched here: `populate` merges [`native_pyproject_fragment()`](_autosummary/wads.profiles.html.md#wads.profiles.native_pyproject_fragment) into a new
one and reports [`native_pyproject_todo()`](_autosummary/wads.profiles.html.md#wads.profiles.native_pyproject_todo) for an existing one.

```pycon
>>> import tempfile
>>> d = tempfile.mkdtemp()
>>> res = apply_native(
...     d, project_name="fast_thing", generate_lockfile=False, on_attention=None
... )
>>> [t for t in res.added if t.startswith("rust/")]
['rust/core/Cargo.toml', 'rust/core/src/lib.rs', 'rust/py/Cargo.toml',
 'rust/py/src/lib.rs']
```

* **Return type:**
  [`GenerationResult`](_autosummary/wads.templating.html.md#wads.templating.GenerationResult)

### wads.profiles.apply_npm_overlay(pkg_dir, `*`, project_name, description='', license=None, npm_subdir='js', npm_package_name=None, npm_version='0.0.1', npm_package_manager='npm', overwrite=(), on_add=None, on_skip=None)

Deprecated alias for `apply_frontend(profile="js", ...)` (issue #32 surface).

Kept so existing callers and tests keep working; new code should call
[`apply_frontend()`](_autosummary/wads.profiles.html.md#wads.profiles.apply_frontend).

### wads.profiles.apply_tests_overlay(pkg_dir, `*`, project_name, with_data_util=True, overwrite=(), on_add=None, on_skip=None)

Scaffold a `tests/` folder in an existing project (issue #4).

### wads.profiles.default_npm_watch_paths(repo_dir=None)

Inputs outside its subdir an npm component’s CI should run on.

The shared fixtures directory always (a pattern that matches nothing costs
nothing), and the Rust core when `repo_dir` has one.

```pycon
>>> default_npm_watch_paths()
['fixtures/**']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.profiles.find_license_file(repo_dir, `*`, names=('LICENSE', 'LICENSE.md', 'LICENSE.txt', 'LICENCE', 'COPYING'))

`(file name, text)` of the repo’s root licence, or `None` if it has none.

```pycon
>>> import tempfile
>>> d = tempfile.mkdtemp()
>>> find_license_file(d) is None
True
>>> _ = open(os.path.join(d, "LICENSE.md"), "w").write("MIT")
>>> find_license_file(d)
('LICENSE.md', 'MIT')
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)]

### wads.profiles.frontend_context(`*`, profile_name, project_name, description='', license=None, subdir, package_name=None, version='0.0.1', package_manager='npm', workspace_glob='packages/\*', example_package_name=None, license_file=None, watch_paths=None, node_versions=('20', '22', '24'), engines_node=None, vitest_range='^3', repository_url=None)

Build the render context shared by all frontend-profile templates.

The returned mapping is a superset: it carries the keys every profile’s
templates may reference (single-package and monorepo). Unused keys are
harmless under Jinja `StrictUndefined` because that only errors on keys a
template *references* yet are missing.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.profiles.get_frontend_profile(name)

Look up a registered profile, with an informative error if unknown.

* **Return type:**
  [`FrontendProfile`](_autosummary/wads.profiles.html.md#wads.profiles.FrontendProfile)

### wads.profiles.get_native_profile(name)

Look up a registered native profile, with an informative error if unknown.

* **Return type:**
  [`NativeProfile`](_autosummary/wads.profiles.html.md#wads.profiles.NativeProfile)

### wads.profiles.git_repository_url(url)

`url` as the `git+https://....git` form package.json’s `repository` takes.

An ssh remote (`git@host:o/r`) becomes https, credentials in a url are dropped
(package.json is published), and a `git+` or shorthand (`github:o/r`) url
is kept as it is.

```pycon
>>> git_repository_url("https://github.com/thorwhalen/byok/")
'git+https://github.com/thorwhalen/byok.git'
>>> git_repository_url("git+https://github.com/o/r.git")
'git+https://github.com/o/r.git'
>>> git_repository_url("git@github.com:o/r.git")
'git+https://github.com/o/r.git'
>>> git_repository_url("https://user:tok@github.com/o/r")
'git+https://github.com/o/r.git'
>>> git_repository_url("github:o/r")
'github:o/r'
>>> git_repository_url(None) is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.profiles.make_tests_overlay_artifacts(project_name, `*`, with_data_util=True)

Artifacts that scaffold a `tests/` folder for a project.

Writes `tests/__init__.py`, `tests/test_<project_name>.py` (a smoke
test), and optionally `tests/util.py` (a `tests/data` accessor, per #4).
The smoke-test filename embeds the package name, so it is built here where
the name is known.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.profiles.merge_native_pyproject(pyproject, fragment, `*`, backend='maturin')

A copy of `pyproject` with a native `fragment` merged in (for a NEW package).

The profile’s `replaces` tables are replaced and its `drops` tables removed; the
other tables merge, lists gaining the items they lack.

```pycon
>>> new = merge_native_pyproject(
...     {"build-system": {"requires": ["hatchling"], "build-backend": "hatchling.build"},
...      "project": {"optional-dependencies": {"dev": ["pytest"]}},
...      "tool": {"hatch": {"build": {}}, "ruff": {}}},
...     native_pyproject_fragment("fast_thing"),
... )
>>> new["build-system"]["build-backend"], sorted(new["tool"])
('maturin', ['maturin', 'pytest', 'ruff', 'uv'])
>>> new["project"]["optional-dependencies"]["dev"]
['pytest', 'hypothesis']
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.profiles.native_artifacts(backend, project_name, `*`, license=None, skip=())

The `Artifact` list a native backend writes for `project_name`.

`skip` names template paths to leave out.

```pycon
>>> sorted(a.target for a in native_artifacts("maturin", "fast_thing"))[:3]
['Cargo.toml', 'clippy.toml', 'deny.toml']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.profiles.native_facade_todo(pkg_dir, project_name, `*`, backend='maturin', license=None)

The lines a kept (real) facade lacks for the template’s tests (’’ if none).

```pycon
>>> import tempfile
>>> d = tempfile.mkdtemp()
>>> os.makedirs(os.path.join(d, "fast_thing"))
>>> _ = open(os.path.join(d, "fast_thing", "__init__.py"), "w").write("X = 1\n")
>>> print(native_facade_todo(d, "fast_thing"))
from importlib.metadata import version as _version

from fast_thing import _core
...
def hamming(a: str, b: str) -> int:
...
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.profiles.native_licence(pkg_dir)

The SPDX expression the package at `pkg_dir` declares, or `None`.

Metadata only, never a guess from a licence document: `[project].license` as a
string or `{text = ...}`, canonicalised; else the `License ::` classifiers,
joined with `OR` (`None` if any is not recognised). `{file = ...}` or
`license-files` alone say no SPDX id, so `None`.

```pycon
>>> import tempfile
>>> d = tempfile.mkdtemp()
>>> native_licence(d) is None
True
>>> _ = open(os.path.join(d, "pyproject.toml"), "w").write(
...     '[project]\nclassifiers = ["License :: OSI Approved :: MIT License",'
...     ' "License :: OSI Approved :: Apache Software License"]\n'
... )
>>> native_licence(d)
'MIT OR Apache-2.0'
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.profiles.native_names(project_name, `*`, license=None, backend='maturin')

Map the template tokens to their values for `project_name`.

The project name is the import name (`populate` makes `<name>/<name>/`), so it
must be a lowercase identifier; Cargo package names are its kebab-case form.
`license` is the package’s SPDX id; without one the crates declare no licence
(the profile’s `unlicensed` edits) rather than a guessed one.

```pycon
>>> native_names("fast_thing", license="Apache-2.0")
{'tmpl_pkg': 'fast_thing', 'tmpl-pkg': 'fast-thing', 'tmpl-license': 'Apache-2.0'}
>>> native_names("fast_thing")['license = "tmpl-license"']
'# license = "<SPDX id>"'
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.profiles.native_pyproject_fragment(project_name, `*`, backend='maturin')

The pyproject tables `backend` needs, for `project_name`.

```pycon
>>> frag = native_pyproject_fragment("fast_thing")
>>> frag["build-system"]["build-backend"], frag["tool"]["maturin"]["module-name"]
('maturin', 'fast_thing._core')
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.profiles.native_pyproject_gaps(pyproject, project_name, `*`, backend='maturin')

`(required, recommended)`: what an EXISTING pyproject lacks for `backend`.

Required: absent keys and missing list items, and a `replaces` table whose
scalars differ (another build backend) or are absent, given whole. Recommended:
values set otherwise than the template’s (a deliberate choice stays yours), and a
`replaces` table that only lacks list items (e.g. an older `requires` pin).

```pycon
>>> required, recommended = native_pyproject_gaps(
...     {"build-system": {"requires": ["maturin>=1.9.4,<2"], "build-backend": "maturin"}},
...     "fast_thing",
... )
>>> "build-system" in required, recommended["build-system"]["build-backend"]
(False, 'maturin')
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### wads.profiles.native_pyproject_todo(pyproject, project_name, `*`, backend='maturin')

What an EXISTING pyproject needs for `backend`, as TOML text (’’ if nothing).

`populate` never rewrites an existing pyproject.toml; it reports this instead. Two
blocks, each valid TOML: `# Required` and `# Recommended`
([`native_pyproject_gaps()`](_autosummary/wads.profiles.html.md#wads.profiles.native_pyproject_gaps)).

```pycon
>>> print(native_pyproject_todo({}, "fast_thing"))
# Required: merge into pyproject.toml (lists: add the items shown).
# [build-system] replaces yours.
[build-system]
requires = [...]
build-backend = "maturin"
...
module-name = "fast_thing._core"
...
>>> pyproject = merge_native_pyproject({}, native_pyproject_fragment("fast_thing"))
>>> native_pyproject_todo(pyproject, "fast_thing")
''
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.profiles.npm_overlay_artifacts(npm_subdir='js')

Deprecated: the `js` overlay artifacts. Use the `js` frontend profile.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.profiles.npm_overlay_context(`*`, project_name, description='', license=None, npm_subdir='js', npm_package_name=None, npm_version='0.0.1', npm_package_manager='npm')

Deprecated: render context for the `js` overlay. Use [`apply_frontend()`](_autosummary/wads.profiles.html.md#wads.profiles.apply_frontend).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.profiles.register_frontend_profile(profile)

Register (or override) a frontend profile by name. Returns the profile.

Its `context_defaults` keys must be [`frontend_context()`](_autosummary/wads.profiles.html.md#wads.profiles.frontend_context) keywords, so a typo
fails here and not at the first `apply_frontend`.

* **Return type:**
  [`FrontendProfile`](_autosummary/wads.profiles.html.md#wads.profiles.FrontendProfile)

### wads.profiles.register_native_profile(profile)

Register (or override) a native profile by name. Returns the profile.

* **Return type:**
  [`NativeProfile`](_autosummary/wads.profiles.html.md#wads.profiles.NativeProfile)


# _autosummary/wads.project_setup.html.md

# wads.project_setup

Project setup utilities: name checking, GitHub operations, and orchestration.

This module provides the building blocks for AI-assisted project creation.
Each function is independently useful — they can be called from Python, CLI, or
a Claude skill.

Key capabilities:

- Check package name availability on PyPI and GitHub
- Manage name candidate files (pools of potential names)
- Create GitHub repositories via the gh CLI
- Orchestrate full project creation (repo → populate → commit/push)

### Functions

| [`check_name_availability`](_autosummary/wads.project_setup.html.md#wads.project_setup.check_name_availability)(name, \*[, org, npm, ...])   | Check a package name's validity and availability on PyPI (and optionally npm, GitHub).                                                                                                                                                          |
|-------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`check_names`](_autosummary/wads.project_setup.html.md#wads.project_setup.check_names)(names, \*[, org])                        | Check multiple names for availability (kwargs: `npm`, `github`, see `check_name_availability`).                                                                                                                                                 |
| [`create_github_repo`](_autosummary/wads.project_setup.html.md#wads.project_setup.create_github_repo)(name, \*[, org, ...])             | Create a GitHub repository via the `gh` CLI.                                                                                                                                                                                                    |
| [`create_misc_docs`](_autosummary/wads.project_setup.html.md#wads.project_setup.create_misc_docs)(pkg_dir, \*[, sections])            | Create misc/docs/ directory with template markdown files.                                                                                                                                                                                       |
| [`detect_github_username`](_autosummary/wads.project_setup.html.md#wads.project_setup.detect_github_username)()                             | Detect the current GitHub username.                                                                                                                                                                                                             |
| [`disable_docs`](_autosummary/wads.project_setup.html.md#wads.project_setup.disable_docs)(pyproject)                              | Set `enabled = false` in `[tool.wads.ci.docs]` of *pyproject*, as [`disable_publishing()`](_autosummary/wads.project_setup.html.md#wads.project_setup.disable_publishing) does for the releases: a GitHub Pages site is public even when its repository is not (i2mint/wads#338). |
| [`disable_publishing`](_autosummary/wads.project_setup.html.md#wads.project_setup.disable_publishing)(pyproject)                        | Set `enabled = false` in `[tool.wads.ci.publish]` of *pyproject*, keeping its comments.                                                                                                                                                         |
| [`ensure_pypi_secret`](_autosummary/wads.project_setup.html.md#wads.project_setup.ensure_pypi_secret)(repo, \*, pyproject[, ...])       | Give `repo` a `PYPI_PASSWORD` Actions secret when its CI will need one.                                                                                                                                                                         |
| [`github_repo_url`](_autosummary/wads.project_setup.html.md#wads.project_setup.github_repo_url)(name, \*[, org])                     | Return the GitHub repository URL for org/name.                                                                                                                                                                                                  |
| [`is_available_on_github`](_autosummary/wads.project_setup.html.md#wads.project_setup.is_available_on_github)(name, \*[, org])              | Check if a repository name is available on GitHub.                                                                                                                                                                                              |
| [`is_available_on_npm`](_autosummary/wads.project_setup.html.md#wads.project_setup.is_available_on_npm)(name, \*[, timeout])             | Check if a package name is unclaimed on the npm registry (HTTP 404 = free).                                                                                                                                                                     |
| [`is_available_on_pypi`](_autosummary/wads.project_setup.html.md#wads.project_setup.is_available_on_pypi)(name)                           | Check if a package name is unclaimed on PyPI.                                                                                                                                                                                                   |
| [`list_name_candidate_files`](_autosummary/wads.project_setup.html.md#wads.project_setup.list_name_candidate_files)()                          | List all name candidate files in the name_candidates directory.                                                                                                                                                                                 |
| [`load_name_candidates`](_autosummary/wads.project_setup.html.md#wads.project_setup.load_name_candidates)([filepath])                     | Load name candidates from a file or all files in the name_candidates directory.                                                                                                                                                                 |
| [`pypi_project_url`](_autosummary/wads.project_setup.html.md#wads.project_setup.pypi_project_url)(name)                               | Return the PyPI project page URL for a package name.                                                                                                                                                                                            |
| [`repo_exists`](_autosummary/wads.project_setup.html.md#wads.project_setup.repo_exists)(name, \*[, org])                         | Check if a GitHub repository exists at org/name.                                                                                                                                                                                                |
| [`setup_opsward_for_project`](_autosummary/wads.project_setup.html.md#wads.project_setup.setup_opsward_for_project)(pkg_dir)                   | Set up AI agent configuration using opsward, if available.                                                                                                                                                                                      |
| [`setup_project`](_autosummary/wads.project_setup.html.md#wads.project_setup.setup_project)(name, \*[, description, org, ...])     | Orchestrate full project creation.                                                                                                                                                                                                              |

### wads.project_setup.check_name_availability(name, `*`, org=None, npm=False, github=False)

Check a package name’s validity and availability on PyPI (and optionally npm, GitHub).

PyPI is always checked. Pass `npm=True` when the project also publishes to npm.
GitHub is checked only with `github=True` (explicit user request): GitHub
calls are rate limited, and PyPI/npm are what decide a package name.

Returns a dict with keys:
: name, valid_pep508, pypi_available, pypi_url,
  npm_available, npm_url, github_available, github_url

(keys of checks that were not run are None)

```pycon
>>> result = check_name_availability("wads")
>>> result["valid_pep508"]
True
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.project_setup.check_names(names, `*`, org=None, \*\*kwargs)

Check multiple names for availability (kwargs: `npm`, `github`, see
`check_name_availability`). Returns a list of result dicts.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.project_setup.create_github_repo(name, `*`, org=None, description='', public=False, clone=True, clone_dir=None)

Create a GitHub repository via the `gh` CLI.

* **Parameters:**
  * **name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Repository name.
  * **org** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – GitHub org or username. Detected if not provided.
  * **description** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Repository description.
  * **public** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, create a public repo. If False (the default), private: a first
    push is a publication, so a repository starts private and is made public
    after a review of its whole history (see [`setup_project()`](_autosummary/wads.project_setup.html.md#wads.project_setup.setup_project)).
  * **clone** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, clone the repo after creation.
  * **clone_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Directory to clone into. Defaults to current dir.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  The local path to the cloned/created repository.
* **Raises:**
  * [**EnvironmentError**](https://docs.python.org/3/builtins/exceptions.html#EnvironmentError) – If `gh` CLI is not available.
  * [**CalledProcessError**](https://docs.python.org/3/library/subprocess.html#subprocess.CalledProcessError) – If repo creation fails.

### wads.project_setup.create_misc_docs(pkg_dir, `*`, sections=None)

Create misc/docs/ directory with template markdown files.

* **Parameters:**
  * **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Project root directory.
  * **sections** ([`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – List of section names to create. Defaults to
    [“research”, “design”, “roadmap”].
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  List of created file paths.

### wads.project_setup.detect_github_username()

Detect the current GitHub username.

Tries `gh auth status` first, then falls back to `git config user.name`.
Returns None if detection fails.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.project_setup.disable_docs(pyproject)

Set `enabled = false` in `[tool.wads.ci.docs]` of *pyproject*, as
[`disable_publishing()`](_autosummary/wads.project_setup.html.md#wads.project_setup.disable_publishing) does for the releases: a GitHub Pages site is public even
when its repository is not (i2mint/wads#338).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.project_setup.disable_publishing(pyproject)

Set `enabled = false` in `[tool.wads.ci.publish]` of *pyproject*, keeping its comments.

Returns True when the file now says so (also when it already did), False when there is
no such file or section/key to edit. An org-level `PYPI_PASSWORD` secret is visible
to a new repo, so not setting the secret alone does not stop the first push publishing
(i2mint/wads#288).

```pycon
>>> import tempfile, os
>>> d = tempfile.mkdtemp(); p = os.path.join(d, 'pyproject.toml')
>>> _ = open(p, 'w').write('[tool.wads.ci.publish]\n# c\nenabled = true\nx = 1\n')
>>> disable_publishing(p), open(p).read().splitlines()[2]
(True, 'enabled = false  # private repository: set true when you make it public')
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.project_setup.ensure_pypi_secret(repo, `*`, pyproject, environ=None, pypirc=None, secret_name='PYPI_PASSWORD')

Give `repo` a `PYPI_PASSWORD` Actions secret when its CI will need one.

Org repos usually inherit an org secret; personal ones do not, and the first
merge’s publish job then fails with “Required CI values are missing” (#205).
The secret is set only if `[tool.wads.ci.publish].enabled` is true in
`pyproject` and the repo cannot already see one (its own, or an org secret
shared with it). If that cannot be established, nothing is set: a repo-level
copy would shadow an org secret. The token comes from
[`wads.ci_local.resolve_pypi_token()`](_autosummary/wads.ci_local.html.md#wads.ci_local.resolve_pypi_token) (`$PYPI_PASSWORD`,
`$UV_PUBLISH_TOKEN`, then `~/.pypirc` `[pypi]`) and reaches `gh` on
stdin via [`wads.secrets_cli.set_github_secret()`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.set_github_secret). It is never returned,
printed or put in a message.

Returns `{"status": ..., "message": ...}`; `status` is one of `set`,
`already_present`, `publish_disabled`, `no_token`, `no_pyproject`,
`unknown`, `failed`. `message` is a one-line account (the remedy, when
not `set`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.project_setup.github_repo_url(name, `*`, org=None)

Return the GitHub repository URL for org/name.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.project_setup.is_available_on_github(name, `*`, org=None)

Check if a repository name is available on GitHub.

Requires the `gh` CLI to be installed and authenticated.
Returns True if no repo exists at org/name.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.project_setup.is_available_on_npm(name, `*`, timeout=10)

Check if a package name is unclaimed on the npm registry (HTTP 404 = free).

Returns None when the registry could not give a definite answer.

```pycon
>>> is_available_on_npm("zzz-nonexistent-pkg-12345")
True
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.project_setup.is_available_on_pypi(name)

Check if a package name is unclaimed on PyPI.

Returns True if the name is available (no package exists with that name).

```pycon
>>> is_available_on_pypi("wads")
False
>>> is_available_on_pypi("zzz_nonexistent_pkg_12345")
True
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.project_setup.list_name_candidate_files()

List all name candidate files in the name_candidates directory.

Name candidate files are plain text files (one name per line).
Lines starting with # are comments; blank lines are ignored.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### wads.project_setup.load_name_candidates(filepath=None)

Load name candidates from a file or all files in the name_candidates directory.

* **Parameters:**
  **filepath** ([`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – Specific file to load from. If None, loads from all files
  in the name_candidates directory.
* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  List of candidate names (deduplicated, preserving order).

### wads.project_setup.pypi_project_url(name)

Return the PyPI project page URL for a package name.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.project_setup.repo_exists(name, `*`, org=None)

Check if a GitHub repository exists at org/name.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.project_setup.setup_opsward_for_project(pkg_dir)

Set up AI agent configuration using opsward, if available.

Returns True if opsward ran successfully, False if not available.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.project_setup.setup_project(name, `*`, description='', org=None, author=None, license='mit', root_url=None, proj_rootdir=None, create_repo=True, populate=True, create_devdocs=False, setup_opsward=False, set_pypi_secret=True, public=False, private_repo_ci=None, verbose=True)

Orchestrate full project creation.

Steps (each independently skippable via keyword args):

1. Validate name
2. Create GitHub repo (if create_repo)
3. Populate project files (if populate)
4. Create misc/docs/ (if create_devdocs)
5. Run opsward generate (if setup_opsward and opsward is available)
6. Set the `PYPI_PASSWORD` Actions secret (if this call created a *public* repo, and
   populate and set_pypi_secret, and publishing is enabled, and the repo cannot
   already see one; a pre-existing repo is left alone); see
   [`ensure_pypi_secret()`](_autosummary/wads.project_setup.html.md#wads.project_setup.ensure_pypi_secret). If no token is found, a warning with the
   > one-line remedy is returned and printed; project creation still succeeds.

`public` says whether the repository is created public. The default is private:
a repository’s first push is a publication (force-pushed commits stay fetchable by
SHA, and PR refs keep theirs), so review the whole history first, then make it public
with `gh repo edit OWNER/NAME --visibility public --accept-visibility-change-consequences`.
(Before issue #283 every repository created here was public.)

`private_repo_ci` says how CI runs in a repository this call creates private:
`"auto"` (every push and pull request), `"on-demand"` or `"runner:LABEL"`. Not
given, the user’s `[new_private_repo_ci]` preferences answer for the owner, and
without them it is `"auto"`; see [`wads.private_repo_ci`](_autosummary/wads.private_repo_ci.html.md#module-wads.private_repo_ci). A runner from the
preferences is first put to the `private_repo_ci_runner_check` command, if one is
named there.

Returns a summary dict with keys: path, steps_completed, warnings (a repository created
private is noted there as `repo_private:OWNER/NAME`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)


# _autosummary/wads.repo_audit.html.md

# wads.repo_audit

Read-only health audit of a (wads-managed) Python repo.

Checks every health dimension a repo doctor cares about — legacy packaging
leftovers, pyproject metadata shape, CI workflow generation (uv stub / inline
uv / 2025 / legacy / none), stale test paths, module docstring presence,
GitHub metadata drift (description / homepage / topics vs pyproject), Pages
status, latest CI run conclusion, and PyPI-vs-pyproject version sync — and
prints a prioritized report grouped HIGH / MEDIUM / LOW, each finding tagged
with the specialist skill (or CLI) that owns the fix.

This module is the **single source of truth** for the ecosystem’s “what is a
modern wads repo” classification. Import it:

```default
from wads.repo_audit import audit_repo
report = audit_repo("/path/to/repo", network=False)   # dict: facts + findings
```

or run it as a script / module:

```default
python -m wads.repo_audit [REPO_DIR] [--json] [--no-network]
```

REPO_DIR defaults to the current directory. `--json` emits the full
machine-readable report. `--no-network` skips everything that leaves the
machine (gh calls and the PyPI lookup); it also degrades gracefully when
`gh` is absent or offline.

Needs only wads’ core dependencies. Strictly read-only: never modifies the target repo or anything
else. The `wads-repo-doctor` skill ships a thin shim (`scripts/repo_audit.py`)
that defers to this module.

### Module Attributes

| [`PAGES_ACTIONS`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.PAGES_ACTIONS)    | Actions that push or upload a GitHub Pages site.                                          |
|-------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| [`PAGES_CONDITIONS`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.PAGES_CONDITIONS) | the output of `read-ci-config` that knows about the visibility, or the visibility itself. |
| [`RELEASE_ACTIONS`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.RELEASE_ACTIONS)  | Actions that release to PyPI and do not ask by themselves, and what releases in a `run`.  |

### Functions

| `audit_ci`(repo, rep)                                                                              |                                                                                           |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| `audit_files`(repo, rep)                                                                           |                                                                                           |
| `audit_git`(repo, rep)                                                                             |                                                                                           |
| [`audit_github`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.audit_github)(repo_slug, rep, project, ...[, ...]) | gh-based checks; every step degrades silently when gh/network fail.                       |
| [`audit_inline_old_shape`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.audit_inline_old_shape)(rep, text)                 | Flag an inline workflow copy that predates the `[skip publish]` marker (i2mint/wads#262). |
| [`audit_inline_trigger_gate`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.audit_inline_trigger_gate)(repo, rep, text)        | Flag an inline workflow copy that predates the trigger gate while pyproject is on-demand. |
| `audit_package`(repo, rep, project_name)                                                           |                                                                                           |
| `audit_pypi`(rep, project)                                                                         |                                                                                           |
| `audit_pyproject`(repo, rep)                                                                       |                                                                                           |
| [`audit_repo`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.audit_repo)([repo, network])                       | Audit a repo and return the machine-readable report dict.                                 |
| `audit_skills`(repo, rep, project_name)                                                            |                                                                                           |
| [`audit_staleness`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.audit_staleness)(repo, rep)                        | Fetch origin and flag a local checkout that is behind its upstream.                       |
| [`audit_trigger_drift`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.audit_trigger_drift)(repo, rep, stub_text)         | Flag a stub whose on-demand pre-filter markers differ from `[tool.wads.ci.trigger]`.      |
| [`audit_url_owners`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.audit_url_owners)(repo, rep, project, repo_slug)   | Flag URLs (pyproject urls, README) whose owner differs from the git remote's.             |
| [`classify_workflow`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.classify_workflow)(text)                           | Classify one workflow file's text into a wads CI generation.                              |
| `find_package_dir`(repo, project_name)                                                             |                                                                                           |
| `main`([argv])                                                                                     |                                                                                           |
| [`owner_mismatched_urls`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.owner_mismatched_urls)(text, repo_slug)            | GitHub / Pages URLs in *text* naming this repo under a different owner.                   |
| `read_pyproject`(repo)                                                                             |                                                                                           |
| `render_text`(rep)                                                                                 |                                                                                           |

### Classes

| [`Report`](_autosummary/wads.repo_audit.html.md#wads.repo_audit.Report)(repo)   | Accumulates facts and findings; renders text or JSON.   |
|-----------------------------------------------------------------|---------------------------------------------------------|

### wads.repo_audit.PAGES_ACTIONS *= ('publish-github-pages@', 'actions-gh-pages@', 'github-pages-deploy-action@', 'deploy-pages@')*

Actions that push or upload a GitHub Pages site.

### wads.repo_audit.PAGES_CONDITIONS *= ('docs-enabled', 'github.event.repository.visibility', 'github.event.repository.private')*

the output of
`read-ci-config` that knows about the visibility, or the visibility itself.

* **Type:**
  What a job’s conditions name when it asks before it publishes

### wads.repo_audit.RELEASE_ACTIONS *= ('isee/actions/publish@', 'gh-action-pypi-publish@')*

Actions that release to PyPI and do not ask by themselves, and what releases in a `run`.

### *class* wads.repo_audit.Report(repo)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Accumulates facts and findings; renders text or JSON.

### wads.repo_audit.audit_github(repo_slug, rep, project, docs_enabled, `*`, public_site=None, publish_enabled=None)

gh-based checks; every step degrades silently when gh/network fail.

`public_site` is `[tool.wads.ci.docs].public_site`: outside a public repository CI
publishes the docs only when it is true (`CIConfig.docs_site`). Likewise
`publish_enabled`, `[tool.wads.ci.publish].enabled`, for the releases.

### wads.repo_audit.audit_inline_old_shape(rep, text)

Flag an inline workflow copy that predates the `[skip publish]` marker (i2mint/wads#262).

Such a copy publishes whenever CI passes, so a merge sweep can hold a release back
only with `[skip ci]`. The check looks for the template’s own code (the env var the
skip-marker step reads), not the words, which a comment could carry.

### wads.repo_audit.audit_inline_trigger_gate(repo, rep, text)

Flag an inline workflow copy that predates the trigger gate while pyproject is on-demand.

The inline workflow reads the trigger at run time, so it cannot go stale on a marker;
but a copy without the gate ignores `mode = "on-demand"` and runs on every push.

### wads.repo_audit.audit_repo(repo='.', `*`, network=True)

Audit a repo and return the machine-readable report dict.

This is the importable entry point (the SSOT classifier). It returns the
same structure as `python -m wads.repo_audit <repo> --json`:

```default
{"repo": ..., "summary": {HIGH/MEDIUM/LOW counts},
 "findings": [...], "facts": {...}}
```

`network=False` skips everything that leaves the machine (`gh` + PyPI),
matching the `--no-network` CLI flag.

### wads.repo_audit.audit_staleness(repo, rep)

Fetch origin and flag a local checkout that is behind its upstream.

A stale checkout makes version and CI findings (e.g. “PyPI is ahead of
pyproject”) false alarms, so this runs before them. Only remote-tracking refs
are updated; the working tree is never touched.

### wads.repo_audit.audit_trigger_drift(repo, rep, stub_text)

Flag a stub whose on-demand pre-filter markers differ from `[tool.wads.ci.trigger]`.

A stale pre-filter silently runs nothing for a marker pyproject declares (the
workflow behind it is fine): the fix is always a re-render.

### wads.repo_audit.audit_url_owners(repo, rep, project, repo_slug)

Flag URLs (pyproject urls, README) whose owner differs from the git remote’s.

### wads.repo_audit.classify_workflow(text)

Classify one workflow file’s text into a wads CI generation.

### wads.repo_audit.owner_mismatched_urls(text, repo_slug)

GitHub / Pages URLs in *text* naming this repo under a different owner.

A repo transferred to another owner keeps the old one in generated URLs. Only
URLs whose repo name equals the remote’s are flagged, so links to unrelated
projects are left alone.

```pycon
>>> owner_mismatched_urls("https://github.com/old/pkg and https://github.com/x/y", "new/pkg")
['github.com/old/pkg']
>>> owner_mismatched_urls("https://old.github.io/pkg/", "new/pkg")
['old.github.io/pkg']
>>> owner_mismatched_urls("https://github.com/new/pkg", "new/pkg")
[]
```


# _autosummary/wads.repo_visibility.html.md

# wads.repo_visibility

Who can read the repository a GitHub Actions run belongs to: public, private or unknown.

What CI puts on a public site is public, whatever the repository is. So the defaults that
publish ([`wads.ci_config.CIConfig.docs_site()`](_autosummary/wads.ci_config.html.md#wads.ci_config.CIConfig.docs_site)) ask here first, and only
`PUBLIC` lets a default publish: `PRIVATE` (GitHub’s “internal” included) and
`UNKNOWN` do not.

Two readings, the newest wins:

- **live**: GitHub’s API, asked when the caller gives a token. Three short attempts.
- **the event** that started the run. It is a snapshot: a re-run gets the event of the
  first attempt, however long ago that was, so the event only answers for a first attempt.

It runs inside an action, from a checkout: the standard library only.

### Functions

| [`in_github_actions`](_autosummary/wads.repo_visibility.html.md#wads.repo_visibility.in_github_actions)([environ])                     | Whether this process is a step of a workflow run.                       |
|---------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`repository_visibility`](_autosummary/wads.repo_visibility.html.md#wads.repo_visibility.repository_visibility)([environ, token, ...])     | `PUBLIC`, `PRIVATE` or `UNKNOWN`, for the run `environ` describes.      |
| [`visibility_of`](_autosummary/wads.repo_visibility.html.md#wads.repo_visibility.visibility_of)(repository)                        | The visibility in a `repository` object of GitHub's API or of an event. |
| [`visibility_on_github`](_autosummary/wads.repo_visibility.html.md#wads.repo_visibility.visibility_on_github)(repo, \*[, token, api_url]) | The visibility of `repo` (`OWNER/NAME`) now, as GitHub's API tells it.  |

### wads.repo_visibility.in_github_actions(environ=environ({'SHELL': '/bin/bash', 'SELENIUM_JAR_PATH': '/usr/share/java/selenium-server.jar', 'GITHUB_WORKSPACE': '/home/runner/work/wads/wads', 'JAVA_HOME_11_X64': '/usr/lib/jvm/temurin-11-jdk-amd64', 'JAVA_HOME_25_X64': '/usr/lib/jvm/temurin-25-jdk-amd64', 'PROJECT_NAME': 'wads', 'PKG_CONFIG_PATH': '/opt/hostedtoolcache/Python/3.12.16/x64/lib/pkgconfig', 'GITHUB_PATH': '/home/runner/work/_temp/_runner_file_commands/add_path_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'GITHUB_ACTION': '_\_i2mint_epythet', 'JAVA_HOME': '/usr/lib/jvm/temurin-25-jdk-amd64', 'GITHUB_RUN_NUMBER': '1136', 'RUNNER_NAME': 'GitHub Actions 1000050329', 'GRADLE_HOME': '/usr/share/gradle-9.9.4', 'GITHUB_REPOSITORY_OWNER_ID': '47563785', 'ACTIONS_RUNNER_ACTION_ARCHIVE_CACHE': '/opt/actionarchivecache', 'XDG_CONFIG_HOME': '/home/runner/.config', 'Python_ROOT_DIR': '/opt/hostedtoolcache/Python/3.12.16/x64', 'MEMORY_PRESSURE_WRITE': 'c29tZSAyMDAwMDAgMjAwMDAwMAA=', 'DOTNET_SKIP_FIRST_TIME_EXPERIENCE': '1', 'ANT_HOME': '/usr/share/ant', 'GITHUB_TRIGGERING_ACTOR': 'thorwhalen', 'pythonLocation': '/opt/hostedtoolcache/Python/3.12.16/x64', 'GITHUB_REF_TYPE': 'branch', 'HOMEBREW_CLEANUP_PERIODIC_FULL_DAYS': '3650', 'ACTIONS_RUNNER_RETURN_JOB_RESULT_FOR_HOSTED': '1', 'ANDROID_NDK': '/usr/local/lib/android/sdk/ndk/27.3.13750724', 'BOOTSTRAP_HASKELL_NONINTERACTIVE': '1', 'PWD': '/home/runner/work/wads/wads', 'PIPX_BIN_DIR': '/opt/pipx_bin', 'LOGNAME': 'runner', 'GITHUB_ARTIFACTS_LIST': '/home/runner/work/_temp/_runner_file_commands/artifacts_list_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'GITHUB_REPOSITORY_ID': '302777703', 'GITHUB_ACTIONS': 'true', 'USE_BAZEL_FALLBACK_VERSION': 'silent:', 'ANDROID_NDK_LATEST_HOME': '/usr/local/lib/android/sdk/ndk/30.0.16248370', 'SYSTEMD_EXEC_PID': '2042', 'GITHUB_SHA': 'f5fd77a6d882ccf89937f78ff680891f808d53d5', 'GITHUB_WORKFLOW_REF': 'i2mint/wads/.github/workflows/ci.yml@refs/heads/master', 'POWERSHELL_DISTRIBUTION_CHANNEL': 'GitHub-Actions-Linux', 'RUNNER_ENVIRONMENT': 'github-hosted', 'DOTNET_MULTILEVEL_LOOKUP': '0', 'GOROOT_1_27_X64': '/opt/hostedtoolcache/go/1.27.5/x64', 'GITHUB_REF': 'refs/heads/master', 'RUNNER_OS': 'Linux', 'GITHUB_REF_PROTECTED': 'false', 'HOME': '/home/runner', 'GITHUB_API_URL': 'https://api.github.com', 'LANG': 'C.UTF-8', 'GOROOT_1_25_X64': '/opt/hostedtoolcache/go/1.25.14/x64', 'RUNNER_TRACKING_ID': 'github_00b335dd-4588-4d27-b534-cb90ba8b6827', 'RUNNER_ARCH': 'X64', 'MEMORY_PRESSURE_WATCH': '/sys/fs/cgroup/system.slice/hosted-compute-agent.service/memory.pressure', 'RUNNER_TEMP': '/home/runner/work/_temp', 'GITHUB_STATE': '/home/runner/work/_temp/_runner_file_commands/save_state_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'EDGEWEBDRIVER': '/usr/local/share/edge_driver', 'JAVA_HOME_21_X64': '/usr/lib/jvm/temurin-21-jdk-amd64', 'GITHUB_ENV': '/home/runner/work/_temp/_runner_file_commands/set_env_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'GITHUB_EVENT_PATH': '/home/runner/work/_temp/_github_workflow/event.json', 'INVOCATION_ID': '2fe428680e24480591bccc0c620fa1cf', 'GITHUB_EVENT_NAME': 'push', 'GITHUB_RUN_ID': '52222639336', 'JAVA_HOME_17_X64': '/usr/lib/jvm/temurin-17-jdk-amd64', 'ANDROID_NDK_HOME': '/usr/local/lib/android/sdk/ndk/27.3.13750724', 'GITHUB_STEP_SUMMARY': '/home/runner/work/_temp/_runner_file_commands/step_summary_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'HOMEBREW_NO_AUTO_UPDATE': '1', 'GITHUB_ACTOR': 'thorwhalen', 'NVM_DIR': '/home/runner/.nvm', 'SGX_AESM_ADDR': '1', 'GITHUB_RUN_ATTEMPT': '1', 'ANDROID_HOME': '/usr/local/lib/android/sdk', 'GITHUB_GRAPHQL_URL': 'https://api.github.com/graphql', 'ACCEPT_EULA': 'Y', 'USER': 'runner', 'PSModulePath': '/root/.local/share/powershell/Modules:/usr/local/share/powershell/Modules:/opt/microsoft/powershell/7/Modules:/usr/share/az_15.6.1', 'GITHUB_ACTION_PATH': '/home/runner/work/_actions/i2mint/epythet/master/actions/publish-github-pages', 'GITHUB_SERVER_URL': 'https://github.com', 'PIPX_HOME': '/opt/pipx', 'GECKOWEBDRIVER': '/usr/local/share/gecko_driver', 'CHROMEWEBDRIVER': '/usr/local/share/chromedriver-linux64', 'SHLVL': '1', 'ANDROID_SDK_ROOT': '/usr/local/lib/android/sdk', 'VCPKG_INSTALLATION_ROOT': '/usr/local/share/vcpkg', 'GITHUB_ACTOR_ID': '1906276', 'ACTIONS_ORCHESTRATION_ID': '53ee96c6-9671-822c-a7d0-40d09f8c059f.ci.github-pages._\_default', 'RUNNER_TOOL_CACHE': '/opt/hostedtoolcache', 'ImageVersion': '20261214.36.1', 'Python3_ROOT_DIR': '/opt/hostedtoolcache/Python/3.12.16/x64', 'DOTNET_NOLOGO': '1', 'GITHUB_ARTIFACTS': '/home/runner/work/_temp/_runner_file_commands/artifacts_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'GITHUB_WORKFLOW_SHA': 'f5fd77a6d882ccf89937f78ff680891f808d53d5', 'GITHUB_REF_NAME': 'master', 'GITHUB_JOB': 'github-pages', 'LD_LIBRARY_PATH': '/opt/hostedtoolcache/Python/3.12.16/x64/lib:/opt/hostedtoolcache/Python/3.11.18/x64/lib', 'XDG_RUNTIME_DIR': '/run/user/1001', 'AZURE_EXTENSION_DIR': '/opt/az/azcliextensions', 'GOROOT_1_26_X64': '/opt/hostedtoolcache/go/1.26.12/x64', 'GITHUB_REPOSITORY': 'i2mint/wads', 'Python2_ROOT_DIR': '/opt/hostedtoolcache/Python/3.12.16/x64', 'ANDROID_NDK_ROOT': '/usr/local/lib/android/sdk/ndk/27.3.13750724', 'CHROME_BIN': '/usr/bin/google-chrome', 'GITHUB_RETENTION_DAYS': '90', 'JOURNAL_STREAM': '10:15456', 'RUNNER_WORKSPACE': '/home/runner/work/wads', 'GITHUB_ACTION_REPOSITORY': '', 'HCA_CLOUD_PROVIDER': 'azure', 'PATH': '/opt/hostedtoolcache/Python/3.12.16/x64/bin:/opt/hostedtoolcache/Python/3.12.16/x64:/opt/hostedtoolcache/Python/3.11.18/x64/bin:/opt/hostedtoolcache/Python/3.11.18/x64:/snap/bin:/home/runner/.local/bin:/opt/pipx_bin:/home/runner/.cargo/bin:/home/runner/.config/composer/vendor/bin:/usr/local/.ghcup/bin:/home/runner/.dotnet/tools:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin', 'GITHUB_BASE_REF': '', 'GHCUP_INSTALL_BASE_PREFIX': '/usr/local', 'CI': 'true', 'SWIFT_PATH': '/usr/share/swift/usr/bin', 'ImageOS': 'ubuntu26', 'GITHUB_REPOSITORY_OWNER': 'i2mint', 'GITHUB_HEAD_REF': '', 'GITHUB_ACTION_REF': '', 'ENABLE_RUNNER_TRACING': 'true', 'GITHUB_WORKFLOW': 'Continuous Integration', 'DEBIAN_FRONTEND': 'noninteractive', 'GITHUB_OUTPUT': '/home/runner/work/_temp/_runner_file_commands/set_output_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'AGENT_TOOLSDIRECTORY': '/opt/hostedtoolcache', '_': '/opt/hostedtoolcache/Python/3.12.16/x64/bin/epythet', 'EPYTHET_PROJECT_DIR': '/home/runner/work/wads/wads', 'EPYTHET_OVERRIDES': '{"api_generator": "autosummary", "ignore": ["tests/", "scrap/", "examples/"]}', 'EPYTHET_BUILD_INFO': '{"schema_version": 1, "built_at": "2026-12-28T04:20:01Z", "package": {"name": "wads", "version": "0.2.153", "display_name": "wads", "source": "pyproject.toml"}, "git": {"available": true, "commit": "f5fd77a6d882ccf89937f78ff680891f808d53d5", "short_commit": "f5fd77a", "branch": "master", "tags": [], "dirty": false, "remote_url": "https://github.com/i2mint/wads", "commit_url": "https://github.com/i2mint/wads/commit/f5fd77a6d882ccf89937f78ff680891f808d53d5", "error": null}, "ci": {"provider": "github", "repository": "i2mint/wads", "sha": "f5fd77a6d882ccf89937f78ff680891f808d53d5", "sha_in_history": true, "ref": "refs/heads/master", "ref_name": "master", "run_id": "52222639336", "run_url": "https://github.com/i2mint/wads/actions/runs/52222639336", "server_url": "https://github.com"}, "tools": {"epythet": "0.2.36", "sphinx": "9.1.1", "docutils": "0.22.4", "python": "3.12.16"}, "config": {"theme": "auto", "html_theme": "furo", "accent": "#00648f", "mode": "auto", "api_generator": "autosummary", "ignore": ["tests/", "scrap/", "examples/"], "agent_outputs": true, "aggregates": ["md"], "ai_artifacts": true, "provenance": true, "docs_dir": "docsrc"}, "site": {"modules_documented": null, "objects_documented": null}, "pypi": {"checked": true, "latest": "0.2.154", "relation": "behind", "error": null}, "reproduce": "git clone https://github.com/i2mint/wads && cd wads\\\\ngit checkout f5fd77a6d882ccf89937f78ff680891f808d53d5\\\\npip install \\\\"epythet==0.2.36\\\\"\\\\nepythet quickstart . --ignore tests/ scrap/ examples/", "warnings": [], "alignment": {"aligned": false, "notes": ["The documented version (0.2.153) is behind the latest release on PyPI (0.2.154): \`pip install wads\` gives newer code than these docs describe."]}}', 'DOCUTILSCONFIG': '/home/runner/work/wads/wads/docsrc/docutils.conf', 'SPHINX_LLM_SUMMARY_EXTRA_BODY': '{"reasoning_effort": "none"}'}))

Whether this process is a step of a workflow run.

```pycon
>>> in_github_actions({"GITHUB_ACTIONS": "true"}), in_github_actions({})
(True, False)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.repo_visibility.repository_visibility(environ=environ({'SHELL': '/bin/bash', 'SELENIUM_JAR_PATH': '/usr/share/java/selenium-server.jar', 'GITHUB_WORKSPACE': '/home/runner/work/wads/wads', 'JAVA_HOME_11_X64': '/usr/lib/jvm/temurin-11-jdk-amd64', 'JAVA_HOME_25_X64': '/usr/lib/jvm/temurin-25-jdk-amd64', 'PROJECT_NAME': 'wads', 'PKG_CONFIG_PATH': '/opt/hostedtoolcache/Python/3.12.16/x64/lib/pkgconfig', 'GITHUB_PATH': '/home/runner/work/_temp/_runner_file_commands/add_path_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'GITHUB_ACTION': '_\_i2mint_epythet', 'JAVA_HOME': '/usr/lib/jvm/temurin-25-jdk-amd64', 'GITHUB_RUN_NUMBER': '1136', 'RUNNER_NAME': 'GitHub Actions 1000050329', 'GRADLE_HOME': '/usr/share/gradle-9.9.4', 'GITHUB_REPOSITORY_OWNER_ID': '47563785', 'ACTIONS_RUNNER_ACTION_ARCHIVE_CACHE': '/opt/actionarchivecache', 'XDG_CONFIG_HOME': '/home/runner/.config', 'Python_ROOT_DIR': '/opt/hostedtoolcache/Python/3.12.16/x64', 'MEMORY_PRESSURE_WRITE': 'c29tZSAyMDAwMDAgMjAwMDAwMAA=', 'DOTNET_SKIP_FIRST_TIME_EXPERIENCE': '1', 'ANT_HOME': '/usr/share/ant', 'GITHUB_TRIGGERING_ACTOR': 'thorwhalen', 'pythonLocation': '/opt/hostedtoolcache/Python/3.12.16/x64', 'GITHUB_REF_TYPE': 'branch', 'HOMEBREW_CLEANUP_PERIODIC_FULL_DAYS': '3650', 'ACTIONS_RUNNER_RETURN_JOB_RESULT_FOR_HOSTED': '1', 'ANDROID_NDK': '/usr/local/lib/android/sdk/ndk/27.3.13750724', 'BOOTSTRAP_HASKELL_NONINTERACTIVE': '1', 'PWD': '/home/runner/work/wads/wads', 'PIPX_BIN_DIR': '/opt/pipx_bin', 'LOGNAME': 'runner', 'GITHUB_ARTIFACTS_LIST': '/home/runner/work/_temp/_runner_file_commands/artifacts_list_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'GITHUB_REPOSITORY_ID': '302777703', 'GITHUB_ACTIONS': 'true', 'USE_BAZEL_FALLBACK_VERSION': 'silent:', 'ANDROID_NDK_LATEST_HOME': '/usr/local/lib/android/sdk/ndk/30.0.16248370', 'SYSTEMD_EXEC_PID': '2042', 'GITHUB_SHA': 'f5fd77a6d882ccf89937f78ff680891f808d53d5', 'GITHUB_WORKFLOW_REF': 'i2mint/wads/.github/workflows/ci.yml@refs/heads/master', 'POWERSHELL_DISTRIBUTION_CHANNEL': 'GitHub-Actions-Linux', 'RUNNER_ENVIRONMENT': 'github-hosted', 'DOTNET_MULTILEVEL_LOOKUP': '0', 'GOROOT_1_27_X64': '/opt/hostedtoolcache/go/1.27.5/x64', 'GITHUB_REF': 'refs/heads/master', 'RUNNER_OS': 'Linux', 'GITHUB_REF_PROTECTED': 'false', 'HOME': '/home/runner', 'GITHUB_API_URL': 'https://api.github.com', 'LANG': 'C.UTF-8', 'GOROOT_1_25_X64': '/opt/hostedtoolcache/go/1.25.14/x64', 'RUNNER_TRACKING_ID': 'github_00b335dd-4588-4d27-b534-cb90ba8b6827', 'RUNNER_ARCH': 'X64', 'MEMORY_PRESSURE_WATCH': '/sys/fs/cgroup/system.slice/hosted-compute-agent.service/memory.pressure', 'RUNNER_TEMP': '/home/runner/work/_temp', 'GITHUB_STATE': '/home/runner/work/_temp/_runner_file_commands/save_state_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'EDGEWEBDRIVER': '/usr/local/share/edge_driver', 'JAVA_HOME_21_X64': '/usr/lib/jvm/temurin-21-jdk-amd64', 'GITHUB_ENV': '/home/runner/work/_temp/_runner_file_commands/set_env_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'GITHUB_EVENT_PATH': '/home/runner/work/_temp/_github_workflow/event.json', 'INVOCATION_ID': '2fe428680e24480591bccc0c620fa1cf', 'GITHUB_EVENT_NAME': 'push', 'GITHUB_RUN_ID': '52222639336', 'JAVA_HOME_17_X64': '/usr/lib/jvm/temurin-17-jdk-amd64', 'ANDROID_NDK_HOME': '/usr/local/lib/android/sdk/ndk/27.3.13750724', 'GITHUB_STEP_SUMMARY': '/home/runner/work/_temp/_runner_file_commands/step_summary_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'HOMEBREW_NO_AUTO_UPDATE': '1', 'GITHUB_ACTOR': 'thorwhalen', 'NVM_DIR': '/home/runner/.nvm', 'SGX_AESM_ADDR': '1', 'GITHUB_RUN_ATTEMPT': '1', 'ANDROID_HOME': '/usr/local/lib/android/sdk', 'GITHUB_GRAPHQL_URL': 'https://api.github.com/graphql', 'ACCEPT_EULA': 'Y', 'USER': 'runner', 'PSModulePath': '/root/.local/share/powershell/Modules:/usr/local/share/powershell/Modules:/opt/microsoft/powershell/7/Modules:/usr/share/az_15.6.1', 'GITHUB_ACTION_PATH': '/home/runner/work/_actions/i2mint/epythet/master/actions/publish-github-pages', 'GITHUB_SERVER_URL': 'https://github.com', 'PIPX_HOME': '/opt/pipx', 'GECKOWEBDRIVER': '/usr/local/share/gecko_driver', 'CHROMEWEBDRIVER': '/usr/local/share/chromedriver-linux64', 'SHLVL': '1', 'ANDROID_SDK_ROOT': '/usr/local/lib/android/sdk', 'VCPKG_INSTALLATION_ROOT': '/usr/local/share/vcpkg', 'GITHUB_ACTOR_ID': '1906276', 'ACTIONS_ORCHESTRATION_ID': '53ee96c6-9671-822c-a7d0-40d09f8c059f.ci.github-pages._\_default', 'RUNNER_TOOL_CACHE': '/opt/hostedtoolcache', 'ImageVersion': '20261214.36.1', 'Python3_ROOT_DIR': '/opt/hostedtoolcache/Python/3.12.16/x64', 'DOTNET_NOLOGO': '1', 'GITHUB_ARTIFACTS': '/home/runner/work/_temp/_runner_file_commands/artifacts_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'GITHUB_WORKFLOW_SHA': 'f5fd77a6d882ccf89937f78ff680891f808d53d5', 'GITHUB_REF_NAME': 'master', 'GITHUB_JOB': 'github-pages', 'LD_LIBRARY_PATH': '/opt/hostedtoolcache/Python/3.12.16/x64/lib:/opt/hostedtoolcache/Python/3.11.18/x64/lib', 'XDG_RUNTIME_DIR': '/run/user/1001', 'AZURE_EXTENSION_DIR': '/opt/az/azcliextensions', 'GOROOT_1_26_X64': '/opt/hostedtoolcache/go/1.26.12/x64', 'GITHUB_REPOSITORY': 'i2mint/wads', 'Python2_ROOT_DIR': '/opt/hostedtoolcache/Python/3.12.16/x64', 'ANDROID_NDK_ROOT': '/usr/local/lib/android/sdk/ndk/27.3.13750724', 'CHROME_BIN': '/usr/bin/google-chrome', 'GITHUB_RETENTION_DAYS': '90', 'JOURNAL_STREAM': '10:15456', 'RUNNER_WORKSPACE': '/home/runner/work/wads', 'GITHUB_ACTION_REPOSITORY': '', 'HCA_CLOUD_PROVIDER': 'azure', 'PATH': '/opt/hostedtoolcache/Python/3.12.16/x64/bin:/opt/hostedtoolcache/Python/3.12.16/x64:/opt/hostedtoolcache/Python/3.11.18/x64/bin:/opt/hostedtoolcache/Python/3.11.18/x64:/snap/bin:/home/runner/.local/bin:/opt/pipx_bin:/home/runner/.cargo/bin:/home/runner/.config/composer/vendor/bin:/usr/local/.ghcup/bin:/home/runner/.dotnet/tools:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/usr/games:/usr/local/games:/snap/bin', 'GITHUB_BASE_REF': '', 'GHCUP_INSTALL_BASE_PREFIX': '/usr/local', 'CI': 'true', 'SWIFT_PATH': '/usr/share/swift/usr/bin', 'ImageOS': 'ubuntu26', 'GITHUB_REPOSITORY_OWNER': 'i2mint', 'GITHUB_HEAD_REF': '', 'GITHUB_ACTION_REF': '', 'ENABLE_RUNNER_TRACING': 'true', 'GITHUB_WORKFLOW': 'Continuous Integration', 'DEBIAN_FRONTEND': 'noninteractive', 'GITHUB_OUTPUT': '/home/runner/work/_temp/_runner_file_commands/set_output_f624f3c4-1339-43f1-9a90-60b1b434e1ed', 'AGENT_TOOLSDIRECTORY': '/opt/hostedtoolcache', '_': '/opt/hostedtoolcache/Python/3.12.16/x64/bin/epythet', 'EPYTHET_PROJECT_DIR': '/home/runner/work/wads/wads', 'EPYTHET_OVERRIDES': '{"api_generator": "autosummary", "ignore": ["tests/", "scrap/", "examples/"]}', 'EPYTHET_BUILD_INFO': '{"schema_version": 1, "built_at": "2026-12-28T04:20:01Z", "package": {"name": "wads", "version": "0.2.153", "display_name": "wads", "source": "pyproject.toml"}, "git": {"available": true, "commit": "f5fd77a6d882ccf89937f78ff680891f808d53d5", "short_commit": "f5fd77a", "branch": "master", "tags": [], "dirty": false, "remote_url": "https://github.com/i2mint/wads", "commit_url": "https://github.com/i2mint/wads/commit/f5fd77a6d882ccf89937f78ff680891f808d53d5", "error": null}, "ci": {"provider": "github", "repository": "i2mint/wads", "sha": "f5fd77a6d882ccf89937f78ff680891f808d53d5", "sha_in_history": true, "ref": "refs/heads/master", "ref_name": "master", "run_id": "52222639336", "run_url": "https://github.com/i2mint/wads/actions/runs/52222639336", "server_url": "https://github.com"}, "tools": {"epythet": "0.2.36", "sphinx": "9.1.1", "docutils": "0.22.4", "python": "3.12.16"}, "config": {"theme": "auto", "html_theme": "furo", "accent": "#00648f", "mode": "auto", "api_generator": "autosummary", "ignore": ["tests/", "scrap/", "examples/"], "agent_outputs": true, "aggregates": ["md"], "ai_artifacts": true, "provenance": true, "docs_dir": "docsrc"}, "site": {"modules_documented": null, "objects_documented": null}, "pypi": {"checked": true, "latest": "0.2.154", "relation": "behind", "error": null}, "reproduce": "git clone https://github.com/i2mint/wads && cd wads\\\\ngit checkout f5fd77a6d882ccf89937f78ff680891f808d53d5\\\\npip install \\\\"epythet==0.2.36\\\\"\\\\nepythet quickstart . --ignore tests/ scrap/ examples/", "warnings": [], "alignment": {"aligned": false, "notes": ["The documented version (0.2.153) is behind the latest release on PyPI (0.2.154): \`pip install wads\` gives newer code than these docs describe."]}}', 'DOCUTILSCONFIG': '/home/runner/work/wads/wads/docsrc/docutils.conf', 'SPHINX_LLM_SUMMARY_EXTRA_BODY': '{"reasoning_effort": "none"}'}), `*`, token='', read_live=None)

`PUBLIC`, `PRIVATE` or `UNKNOWN`, for the run `environ` describes.

`token` lets the API be asked; without one only the event answers.

```pycon
>>> live = lambda answer: lambda environ, token: answer
>>> repository_visibility({}, token="t", read_live=live("private"))
'private'
>>> repository_visibility({}, token="t", read_live=live("unknown"))
'unknown'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.repo_visibility.visibility_of(repository)

The visibility in a `repository` object of GitHub’s API or of an event.

Public only when nothing in it says otherwise; an “internal” repository is private.

```pycon
>>> visibility_of({"private": False, "visibility": "public"})
'public'
>>> visibility_of({"private": True, "visibility": "internal"})
'private'
>>> visibility_of({}), visibility_of(None), visibility_of({"private": None})
('unknown', 'unknown', 'unknown')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.repo_visibility.visibility_on_github(repo, `*`, token='', api_url='https://api.github.com')

The visibility of `repo` (`OWNER/NAME`) now, as GitHub’s API tells it.

Without a `token` a public repository is seen, and any other is `UNKNOWN`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/wads.scripts.html.md

# wads.scripts

CI and automation scripts for wads.

These scripts extract complex logic from GitHub Actions workflow files,
making them easier to test, maintain, and reuse.

Available scripts:

> - build_dist: Build Python distribution packages
> - install_deps: Install Python dependencies
> - read_ci_config: Read CI configuration from pyproject.toml
> - set_env_vars: Set environment variables from GitHub Secrets
> - validate_ci_env: Validate CI environment variables

### Modules

| [`build_dist`](_autosummary/wads.scripts.build_dist.html.md#module-wads.scripts.build_dist)                             | Build Python Distribution Packages                                                           |
|------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------|
| [`install_deps`](_autosummary/wads.scripts.install_deps.html.md#module-wads.scripts.install_deps)                         | Install Dependencies                                                                         |
| [`read_ci_config`](_autosummary/wads.scripts.read_ci_config.html.md#module-wads.scripts.read_ci_config)                     | Read CI Configuration and Export to GitHub Actions                                           |
| [`set_env_vars`](_autosummary/wads.scripts.set_env_vars.html.md#module-wads.scripts.set_env_vars)                         | Set Environment Variables from GitHub Secrets                                                |
| [`validate_ci_env`](_autosummary/wads.scripts.validate_ci_env.html.md#module-wads.scripts.validate_ci_env)                   | CI Environment Validation Script                                                             |
| [`cargo_test_args`](_autosummary/wads.scripts.cargo_test_args.html.md#module-wads.scripts.cargo_test_args)                   | Print the `cargo test` arguments for a maturin package (issue #166).                         |
| [`export_ci_env`](_autosummary/wads.scripts.export_ci_env.html.md#module-wads.scripts.export_ci_env)                       | Export the pyproject-declared CI environment to `$GITHUB_ENV`.                               |
| [`may_publish_docs`](_autosummary/wads.scripts.may_publish_docs.html.md#module-wads.scripts.may_publish_docs)                 | Whether the docs of this repository may go to a public site, for an action that pushes them. |
| [`may_release`](_autosummary/wads.scripts.may_release.html.md#module-wads.scripts.may_release)                           | Refuse an upload to a public index from a repository that did not ask for one.               |
| [`npm_publish_guard`](_autosummary/wads.scripts.npm_publish_guard.html.md#module-wads.scripts.npm_publish_guard)               | Refuse an npm publish that would reuse the previous PyPI release's number (i2mint/wads#210). |
| [`plan_subpackages`](_autosummary/wads.scripts.plan_subpackages.html.md#module-wads.scripts.plan_subpackages)                 | Decide which subpackages release now (`[[tool.wads.ci.packages]]`, i2mint/wads#220).         |
| [`pytest_doctest_flags`](_autosummary/wads.scripts.pytest_doctest_flags.html.md#module-wads.scripts.pytest_doctest_flags)         | Print the `-o doctest_optionflags=...` pytest argument CI should add, if any.                |
| [`run_ci_commands`](_autosummary/wads.scripts.run_ci_commands.html.md#module-wads.scripts.run_ci_commands)                   | Run the `[tool.wads.ci.commands]` `pre_test` / `post_test` lists in CI.                      |
| [`stamp_subpackage_version`](_autosummary/wads.scripts.stamp_subpackage_version.html.md#module-wads.scripts.stamp_subpackage_version) | Write a release version into a subpackage's `pyproject.toml` (i2mint/wads#220).              |
| [`sync_version`](_autosummary/wads.scripts.sync_version.html.md#module-wads.scripts.sync_version)                         | Write the release version into the manifests `[tool.wads.ci.version].sync` lists.            |


# _autosummary/wads.scripts.build_dist.html.md

# wads.scripts.build_dist

Build Python Distribution Packages

This script builds Python distribution packages (sdist and/or wheel) using
modern PEP 517 build tools.

Usage:

```default
python -m wads.scripts.build_dist [options]
```

* **param –output-dir PATH    Output directory for built distributions (default:**
  dist)
* **param –sdist             Build source distribution (default:**
  true)
* **param –wheel             Build wheel distribution (default:**
  true)
* **param –no-sdist          Skip building source distribution:**
* **param –no-wheel          Skip building wheel distribution:**

### Functions

| [`build_distributions`](_autosummary/wads.scripts.build_dist.html.md#wads.scripts.build_dist.build_distributions)([output_dir, ...])   | Build distribution packages.   |
|-------------------------------------------------------------------------------------------|--------------------------------|
| [`main`](_autosummary/wads.scripts.build_dist.html.md#wads.scripts.build_dist.main)()                                   | Main entry point.              |

### wads.scripts.build_dist.build_distributions(output_dir='dist', build_sdist=True, build_wheel=True)

Build distribution packages.

* **Parameters:**
  * **output_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Output directory for distributions
  * **build_sdist** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to build source distribution
  * **build_wheel** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Whether to build wheel distribution
* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)
* **Returns:**
  Exit code (0 for success, 1 for failure)

### wads.scripts.build_dist.main()

Main entry point.


# _autosummary/wads.scripts.install_deps.html.md

# wads.scripts.install_deps

Install Dependencies

This script installs Python dependencies from various sources including
pyproject.toml, requirements.txt, and direct package names.

Usage:

```default
python -m wads.scripts.install_deps [options]
```

* **param –pypi-packages PKG1 PKG2…  Python packages to install:**
* **param –dependency-files FILE1:**
* **param FILE2:**
* **param …  Dependency files to install from:**
* **param –extras EXTRA1:**
* **param EXTRA2:**
* **param …  Extras to install from pyproject.toml:**

### Functions

| [`install_from_dependency_files`](_autosummary/wads.scripts.install_deps.html.md#wads.scripts.install_deps.install_from_dependency_files)(files[, extras])   | Install from dependency files.   |
|---------------------------------------------------------------------------------------------------|----------------------------------|
| [`install_pypi_packages`](_autosummary/wads.scripts.install_deps.html.md#wads.scripts.install_deps.install_pypi_packages)(packages)                  | Install packages from PyPI.      |
| [`main`](_autosummary/wads.scripts.install_deps.html.md#wads.scripts.install_deps.main)()                                           | Main entry point.                |

### wads.scripts.install_deps.install_from_dependency_files(files, extras=None)

Install from dependency files.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.scripts.install_deps.install_pypi_packages(packages)

Install packages from PyPI.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.scripts.install_deps.main()

Main entry point.


# _autosummary/wads.scripts.read_ci_config.html.md

# wads.scripts.read_ci_config

Read CI Configuration and Export to GitHub Actions

This script reads CI configuration from pyproject.toml and exports it as
GitHub Actions outputs and environment variables.

Usage:

```default
python -m wads.scripts.read_ci_config [path_to_pyproject]
```

Environment:
: GITHUB_OUTPUT - Path to GitHub Actions output file
  GITHUB_ENV - Path to GitHub Actions environment file
  GITHUB_STEP_SUMMARY - Path to GitHub Actions step summary file

### Functions

| [`decided_here`](_autosummary/wads.scripts.read_ci_config.html.md#wads.scripts.read_ci_config.decided_here)(decide, visibility)            | `decide(visibility)`, a `(verdict, why)`, for the repository of this run.   |
|----------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`main`](_autosummary/wads.scripts.read_ci_config.html.md#wads.scripts.read_ci_config.main)()                                      | Main entry point.                                                           |
| [`pinned_runs_matrix_include`](_autosummary/wads.scripts.read_ci_config.html.md#wads.scripts.read_ci_config.pinned_runs_matrix_include)(config)          | The validation matrix's `include` entries, one per pinned run (issue #189). |
| [`read_and_export_ci_config`](_autosummary/wads.scripts.read_ci_config.html.md#wads.scripts.read_ci_config.read_and_export_ci_config)([pyproject_path]) | Read CI configuration and export to GitHub Actions.                         |

### wads.scripts.read_ci_config.decided_here(decide, visibility)

`decide(visibility)`, a `(verdict, why)`, for the repository of this run.

`visibility` is a function, called only when the answer depends on it. Outside a
workflow run nothing is published and there is no repository to ask about:
`pyproject.toml` alone answers.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### wads.scripts.read_ci_config.main()

Main entry point.

### wads.scripts.read_ci_config.pinned_runs_matrix_include(config)

The validation matrix’s `include` entries, one per pinned run (issue #189).

Each is self-contained, `{"python-version": ..., "pinned": {name, requirements,
pytest_args}}`: the `pinned` object overwrites the matrix’s base `pinned: false`,
so GitHub adds it as a new leg instead of merging it into an existing one.
`pytest_args` is joined, as `run-tests-uv` takes it. Invalid entries raise
(`CIConfig.pinned_test_runs` fails closed); nothing runs when tests are off.

```pycon
>>> from wads.ci_config import CIConfig
>>> pinned = [{"name": "old", "requirements": ["attrs==22.1.0"], "pytest_args": ["-x", "t"]}]
>>> config = CIConfig({"tool": {"wads": {"ci": {"testing": {"pinned": pinned}}}}})
>>> pinned_runs_matrix_include(config)
[{'python-version': '3.10',
  'pinned': {'name': 'old', 'requirements': ['attrs==22.1.0'], 'pytest_args': '-x t'}}]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.scripts.read_ci_config.read_and_export_ci_config(pyproject_path='.')

Read CI configuration and export to GitHub Actions.

* **Parameters:**
  **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml file or directory containing it
* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)
* **Returns:**
  Exit code (0 for success, 1 for failure)


# _autosummary/wads.scripts.set_env_vars.html.md

# wads.scripts.set_env_vars

Set Environment Variables from GitHub Secrets

This script reads the CI configuration from pyproject.toml and sets environment
variables from GitHub Secrets, validating required variables.

Usage:

```default
python -m wads.scripts.set_env_vars [path_to_pyproject]
```

Environment:
: SECRETS_CONTEXT - JSON string of all GitHub Secrets
  GITHUB_ENV - Path to GitHub Actions environment file
  GITHUB_STEP_SUMMARY - Path to GitHub Actions step summary file

### Functions

| [`main`](_autosummary/wads.scripts.set_env_vars.html.md#wads.scripts.set_env_vars.main)()                                      | Main entry point.                                                 |
|----------------------------------------------------------------------------------------------|-------------------------------------------------------------------|
| [`set_environment_variables`](_autosummary/wads.scripts.set_env_vars.html.md#wads.scripts.set_env_vars.set_environment_variables)([pyproject_path]) | Set environment variables from GitHub Secrets based on CI config. |

### wads.scripts.set_env_vars.main()

Main entry point.

### wads.scripts.set_env_vars.set_environment_variables(pyproject_path='.')

Set environment variables from GitHub Secrets based on CI config.

* **Parameters:**
  **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml file or directory containing it
* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)
* **Returns:**
  Exit code (0 for success, 1 for failure)


# _autosummary/wads.scripts.validate_ci_env.html.md

# wads.scripts.validate_ci_env

CI Environment Validation Script

This script validates that all required environment variables are set
based on configuration in pyproject.toml [tool.wads.ci.env].

Usage:
: python -m wads.scripts.validate_ci_env

Exit codes:
: 0 - All required environment variables are set
  1 - One or more required environment variables are missing

### Functions

| [`main`](_autosummary/wads.scripts.validate_ci_env.html.md#wads.scripts.validate_ci_env.main)()                                    | Main entry point for CI environment validation.              |
|--------------------------------------------------------------------------------------------|--------------------------------------------------------------|
| [`validate_ci_environment`](_autosummary/wads.scripts.validate_ci_env.html.md#wads.scripts.validate_ci_env.validate_ci_environment)([pyproject_path]) | Validate that all required CI environment variables are set. |

### wads.scripts.validate_ci_env.main()

Main entry point for CI environment validation.

### wads.scripts.validate_ci_env.validate_ci_environment(pyproject_path='.')

Validate that all required CI environment variables are set.

* **Parameters:**
  **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to directory containing pyproject.toml
* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
* **Returns:**
  Tuple of (success, missing_vars)


# _autosummary/wads.scripts.cargo_test_args.html.md

# wads.scripts.cargo_test_args

Print the `cargo test` arguments for a maturin package (issue #166).

Usage (as the rust-checks action runs it):

```default
cargo metadata --manifest-path M --no-deps --format-version 1 \
    | python3 -I cargo_test_args.py M
```

`M` is the binding crate’s `Cargo.toml` (`[tool.maturin].manifest-path`, resolved
by the setup job). Prints the arguments on one line, or nothing when there is no
pure-Rust crate to test. Standard library only: it runs from the action’s checkout
without installing wads.

### Functions

| `main`([argv])   |    |
|------------------|----|


# _autosummary/wads.scripts.export_ci_env.html.md

# wads.scripts.export_ci_env

Export the pyproject-declared CI environment to `$GITHUB_ENV`.

This is the run-time half of wads’ two-layer secret model (see
[`wads.ci_secrets`](_autosummary/wads.ci_secrets.html.md#module-wads.ci_secrets)). The reusable workflow receives the caller’s secrets
either as named pass-throughs (the default stub) or as one double-encoded JSON
blob under `WADS_CI_SECRETS_JSON` (opt-in JSON stubs); this script decides which
values actually become job environment variables, driven entirely by
`[tool.wads.ci.env]` in the consumer’s `pyproject.toml` (read via the
`read-ci-config` action):

* `defaults`  — literal `KEY=value` pairs, always written.
* `required_envvars` — must resolve non-empty, else CI **fails** with a
  precise message.
* `test_envvars` — exported if set; a **warning** is emitted if missing.
* `extra_envvars` — exported if set; silent if missing.
* `secret_aliases` — map `ENV_VAR -> SECRET_NAME` for the (rare) case where
  the env var the code reads differs from the GitHub secret name.

Each declared name resolves against **secrets first** (named ones merged with
the transport blob) and the caller’s **repository variables second** (the
`vars` context resolves to the caller’s repo in a reusable workflow) — so a
non-sensitive value like a test verbosity level can live in a repo variable
instead of being mis-classified as a secret.

Secret *values* are never printed. Values extracted from the transport blob
are not auto-masked by GitHub (only the blob as a whole is), so every
secret-sourced value is re-registered with `::add-mask::` (per line, the
documented form for multiline values) before being written to the job env.

### Functions

| [`export_ci_env`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.export_ci_env)(\*[, required, test, extra, ...])   | Compute the env assignments to write, plus any missing-required errors.             |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| [`is_publish_credential`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.is_publish_credential)(env_var[, secret])          | True when `env_var` (backed by `secret`) carries a PyPI publish credential.         |
| [`main`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.main)()                                            | Read inputs from env, write assignments to `$GITHUB_ENV`, fail if required missing. |
| [`merge_transported_secrets`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.merge_transported_secrets)(secrets)                | Flatten the secrets mapping, expanding the `WADS_CI_SECRETS_JSON` blob.             |

### Classes

| [`ExportPlan`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.ExportPlan)(assignments, exported, ...)   | What [`export_ci_env()`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.export_ci_env) decided, ready for [`main()`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.main) to apply.   |
|-------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------|

### *class* wads.scripts.export_ci_env.ExportPlan(assignments, exported, missing_required, missing_test, mask_values)

Bases: [`NamedTuple`](https://docs.python.org/3/library/typing.html#typing.NamedTuple)

What [`export_ci_env()`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.export_ci_env) decided, ready for [`main()`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.main) to apply.

#### assignments *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)*

Alias for field number 0

#### exported *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)*

Alias for field number 1

#### mask_values *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)*

Alias for field number 4

#### missing_required *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)*

Alias for field number 2

#### missing_test *: [list](https://docs.python.org/3/builtins/stdtypes.html#list)*

Alias for field number 3

### wads.scripts.export_ci_env.export_ci_env(\*, required=(), test=(), extra=(), defaults=None, aliases=None, secrets=None, vars_=None, withhold_publish=True, warn=<function <lambda>>)

Compute the env assignments to write, plus any missing-required errors.

Pure function (no I/O) so it can be unit-tested without GitHub. Each
declared name resolves secrets-first, then falls back to the caller’s
repository variables (`vars_`). Secret-sourced values are collected in
`mask_values` for re-masking; variable- and default-sourced values are
not masked (they are not sensitive by definition).

```pycon
>>> plan = export_ci_env(
...     required=["OPENAI_API_KEY"],
...     test=["TAVILY_API_KEY"],
...     extra=["UNSET_THING", "COSMO_TEST_LEVEL"],
...     defaults={"LOG_LEVEL": "DEBUG"},
...     secrets={"OPENAI_API_KEY": "sk-xxx", "TAVILY_API_KEY": ""},
...     vars_={"COSMO_TEST_LEVEL": "3"},
... )
>>> plan.exported
['LOG_LEVEL', 'OPENAI_API_KEY', 'COSMO_TEST_LEVEL']
>>> plan.missing_required
[]
>>> plan.missing_test
['TAVILY_API_KEY']
>>> plan.mask_values  # only the secret-sourced value
['sk-xxx']
```

A required var with no backing secret *or* variable is reported (caller
should fail CI):

```pycon
>>> export_ci_env(required=["OPENAI_API_KEY"], secrets={}).missing_required
[('OPENAI_API_KEY', 'OPENAI_API_KEY')]
```

Aliases let an env var read a differently-named secret:

```pycon
>>> plan = export_ci_env(
...     test=["HF_TOKEN"],
...     aliases={"HF_TOKEN": "HF_WRITE_TOKEN"},
...     secrets={"HF_WRITE_TOKEN": "hf_xxx"})
>>> plan.exported
['HF_TOKEN']
>>> plan.assignments
['HF_TOKEN=hf_xxx']
```

A publish credential (see [`is_publish_credential()`](_autosummary/wads.scripts.export_ci_env.html.md#wads.scripts.export_ci_env.is_publish_credential)) is never
exported, under any name, and never fails the job, unless
`withhold_publish=False` (the publish job). The token must not reach a
job that runs tests (issue #110):

```pycon
>>> plan = export_ci_env(
...     required=["PYPI_PASSWORD"],
...     extra=["UV_PUBLISH_TOKEN"],
...     aliases={"UV_PUBLISH_TOKEN": "PYPI_PASSWORD"},
...     secrets={"PYPI_PASSWORD": "pypi-xxx"},
...     warn=lambda msg: None)
>>> plan.exported, plan.missing_required, plan.mask_values
([], [], [])
```

### wads.scripts.export_ci_env.is_publish_credential(env_var, secret=None)

True when `env_var` (backed by `secret`) carries a PyPI publish credential.

Matches the publish env-var names tools read, the wads publish secrets, and
any other PyPI-ish credential name, case-insensitively (GitHub secret names
are case-insensitive).

```pycon
>>> is_publish_credential("UV_PUBLISH_TOKEN", "PYPI_PASSWORD")
True
>>> is_publish_credential("TWINE_PASSWORD", "WHATEVER")
True
>>> is_publish_credential("MY_TOKEN", "pypi_api_token")
True
>>> is_publish_credential("PYPI_USERNAME")
False
>>> is_publish_credential("OPENAI_API_KEY")
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.scripts.export_ci_env.main()

Read inputs from env, write assignments to `$GITHUB_ENV`, fail if required missing.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### wads.scripts.export_ci_env.merge_transported_secrets(secrets)

Flatten the secrets mapping, expanding the `WADS_CI_SECRETS_JSON` blob.

The blob is the caller’s whole secrets context, serialized by the stub with
`toJSON(toJSON(secrets))` (double-encoded => single-line). A
single-encoded blob is also accepted. Named entries win over blob entries
(they are the same caller values anyway), and non-exportable keys (the
blob itself, `github_token`) are dropped.

```pycon
>>> merged = merge_transported_secrets({
...     "WADS_CI_SECRETS_JSON": '"{\\n  \\"MY_KEY\\": \\"v1\\",\\n  \\"github_token\\": \\"t\\"\\n}"',
...     "OPENAI_API_KEY": "sk-named",
... })
>>> sorted(merged)
['MY_KEY', 'OPENAI_API_KEY']
>>> merged["MY_KEY"]
'v1'
```

Malformed blobs are ignored rather than fatal (the named layer still
works, and required-validation reports any name that failed to resolve):

```pycon
>>> merge_transported_secrets({"WADS_CI_SECRETS_JSON": "not json", "A": "x"})
{'A': 'x'}
```


# _autosummary/wads.scripts.may_publish_docs.html.md

# wads.scripts.may_publish_docs

Whether the docs of this repository may go to a public site, for an action that pushes them.

“This repository” is the one that the workflow runs in; its `pyproject.toml` is read at the
root of the workspace.

A GitHub Pages site can be read by anybody, also when its repository is private. wads’ own
workflows decide with `CIConfig.docs_site` before they call an action; this script is for
the action itself, which other workflows call too. It writes `publish=true` or
`publish=false` to the step’s outputs, and the reason to the log and the job’s summary:

- a public repository: true, unless its `pyproject.toml` says `public_site = false`
  under `[tool.wads.ci.docs]`;
- any other, or one whose visibility cannot be read: true only when the caller says so
  (`WADS_PUBLIC_SITE=true`) or `pyproject.toml` says `public_site = true`, and not
  `enabled = false`.

Run as `may_publish_docs.py [ROOT]`. Standard library only.

### Functions

| [`decide`](_autosummary/wads.scripts.may_publish_docs.html.md#wads.scripts.may_publish_docs.decide)(root, \*[, asked])   | `(publish, why)` for the repository checked out in `root`.   |
|------------------------------------------------------------------------------|--------------------------------------------------------------|
| `main`([root])                                                               |                                                              |

### wads.scripts.may_publish_docs.decide(root, `*`, asked=False)

`(publish, why)` for the repository checked out in `root`.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)


# _autosummary/wads.scripts.may_release.html.md

# wads.scripts.may_release

Refuse an upload to a public index from a repository that did not ask for one.

A release on PyPI or crates.io can be read by anybody. The setup job of a workflow decides
whether to release (`CIConfig.release`), but its answer may be old by the time of the
upload: jobs queue, and a re-run of one job keeps the answers of an earlier attempt. So the
upload actions ask again, with this script, right before they upload.

It passes when the repository is public now, or when the `pyproject.toml` at its root says
`enabled = true` under `[tool.wads.ci.publish]`. Run as `may_release.py [ROOT]`.
Standard library only.

### Functions

| [`ci_table`](_autosummary/wads.scripts.may_release.html.md#wads.scripts.may_release.ci_table)(root, name)   | `[tool.wads.ci.<name>]` of the `pyproject.toml` in `root`; empty when there is none, or it cannot be read.   |
|-------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------|
| `main`([root])                                                          |                                                                                                              |
| [`says_yes`](_autosummary/wads.scripts.may_release.html.md#wads.scripts.may_release.says_yes)(root)         | Whether `pyproject.toml` in `root` says `enabled = true` for releases.                                       |

### wads.scripts.may_release.ci_table(root, name)

`[tool.wads.ci.<name>]` of the `pyproject.toml` in `root`; empty when there is
none, or it cannot be read. `ImportError` when this Python reads no TOML.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.scripts.may_release.says_yes(root)

Whether `pyproject.toml` in `root` says `enabled = true` for releases.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/wads.scripts.npm_publish_guard.html.md

# wads.scripts.npm_publish_guard

Refuse an npm publish that would reuse the previous PyPI release’s number (i2mint/wads#210).

Run by the `npm-publish-guard` action in npm-ci’s pack job, before anything is
installed or uploaded. A no-op when the repo has no `pyproject.toml` or its
`[tool.wads.ci.version].sync` lists no manifest in the npm package; otherwise the
decision is `wads.version_sync.npm_publish_refusal`.

Usage:

```default
SUBJECT='<commit subject>' [WORKFLOW_REF=<github.workflow_ref>] \
    python3 -I npm_publish_guard.py PACKAGE_DIR CHANGED_FILES [REPO_DIR]
```

`CHANGED_FILES` holds the push’s changed paths, repo relative, NUL separated
(`git diff --name-only -z`). `WORKFLOW_REF` names the calling npm stub, whose
own file counts as part of the npm package.

### Functions

| [`main`](_autosummary/wads.scripts.npm_publish_guard.html.md#wads.scripts.npm_publish_guard.main)([argv])   | 0 when npm may publish, 1 with an error annotation when it must not.   |
|-----------------------------------------------------------------|------------------------------------------------------------------------|

### wads.scripts.npm_publish_guard.main(argv=None)

0 when npm may publish, 1 with an error annotation when it must not.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)


# _autosummary/wads.scripts.plan_subpackages.html.md

# wads.scripts.plan_subpackages

Decide which subpackages release now (`[[tool.wads.ci.packages]]`, i2mint/wads#220).

Run by the `plan-subpackages` action in subpackage-release.yml’s `sub-plan` job, in a checkout with the
full history and tags. Prints nothing but GitHub Actions outputs:

- `releases`: JSON list of `{package, dir, tag_prefix, version, manifest_path, cargo_test_args, deny, crates, crates_dir}`, one per subpackage
  that releases (`wads.subpackages.plan_release`);
- `wheel-matrix`: the `sub-wheels` matrix rows (one per release x target, each carrying
  its `version`).

With `--check-first-release` it refuses to plan when a package has no tag yet and PyPI has the
version it would release, or a higher one (`wads.subpackages.missing_first_tag`, i2mint/wads#256),
and a tagged package steps over a version PyPI has already
(`wads.subpackages.above_released`). Only the first plan of a run asks
for it: when `sub-publish` plans again, a release that was cut short after its upload is on
PyPI with no tag, and must still go through.

Usage:

```default
python3 -I plan_subpackages.py [REPO_DIR] [--check-first-release]
```

### Functions

| [`changed_since`](_autosummary/wads.scripts.plan_subpackages.html.md#wads.scripts.plan_subpackages.changed_since)(repo, tag, dir_)      | Whether `HEAD` has a change under `dir_`, made by a person, that `tag` has not.       |
|--------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| `main`([argv])                                                                       |                                                                                       |
| [`plan`](_autosummary/wads.scripts.plan_subpackages.html.md#wads.scripts.plan_subpackages.plan)(repo, \*[, released_versions]) | `(releases, wheel_matrix)` for the repo at `repo`.                                    |
| [`pypi_versions`](_autosummary/wads.scripts.plan_subpackages.html.md#wads.scripts.plan_subpackages.pypi_versions)(name, \*[, timeout])  | The versions of `name` on PyPI; none for a new package, or when PyPI cannot be asked. |

### wads.scripts.plan_subpackages.changed_since(repo, tag, dir_)

Whether `HEAD` has a change under `dir_`, made by a person, that `tag` has not.

The files alone do not say it. The tag is on the subpackage’s own bump commit, so they
also differ when the root’s release formatted them, when `HEAD` was merged before that
bump was pushed, or when `HEAD` is *older* than the tag; a release would then ship the
same code, or older code, as the newest version. When git cannot say, it is a change:
better a release too many than one missed. Two ways to undo a release have nothing new
either: a branch pushed back by force to before the tag, and one that merged the tag with
`-s ours`. Raise the version by hand to release those.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.scripts.plan_subpackages.plan(repo, \*, released_versions=<function <lambda>>)

`(releases, wheel_matrix)` for the repo at `repo`.

`released_versions(name)` gives the versions the index has, asked for each package that
would release. Every one with no tag that must be tagged first is named in one error, and
nothing is planned.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### wads.scripts.plan_subpackages.pypi_versions(name, `*`, timeout=20)

The versions of `name` on PyPI; none for a new package, or when PyPI cannot be asked.

A PyPI that does not answer is a warning and not a refusal: the upload checks again.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)


# _autosummary/wads.scripts.pytest_doctest_flags.html.md

# wads.scripts.pytest_doctest_flags

Print the `-o doctest_optionflags=...` pytest argument CI should add, if any.

CI used to pass `-o doctest_optionflags='ELLIPSIS IGNORE_EXCEPTION_DETAIL'`
unconditionally, which overrides the repo’s own pytest configuration (the wads
template ships `["NORMALIZE_WHITESPACE", "ELLIPSIS"]`), so doctests could pass
locally and fail in CI or the reverse. This script is the single source of the
default flags and of the rule: pass the default only when the repo’s pytest config
(`pytest.ini`, `pyproject.toml`, `tox.ini` or `setup.cfg`) does not set
`doctest_optionflags`. Prints the argument (`doctest_optionflags=...`) or
nothing; stdlib only. Used by
`actions/run-tests-uv` and, via `DOCTEST_OPTIONFLAGS`, by `wads ci-local` (which imports the functions).

### Functions

| [`doctest_optionflags_arg`](_autosummary/wads.scripts.pytest_doctest_flags.html.md#wads.scripts.pytest_doctest_flags.doctest_optionflags_arg)([repo, pytest_args])   | The `-o` value to pass, or `''` when the repo's own pytest config wins.               |
|-------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| `main`([argv])                                                                                  |                                                                                       |
| [`pytest_args_say`](_autosummary/wads.scripts.pytest_doctest_flags.html.md#wads.scripts.pytest_doctest_flags.pytest_args_say)(pytest_args)                   | What a pytest argument string says about the flags: `-o` / `--override-ini` and `-c`. |
| [`repo_sets_doctest_optionflags`](_autosummary/wads.scripts.pytest_doctest_flags.html.md#wads.scripts.pytest_doctest_flags.repo_sets_doctest_optionflags)([repo, ...])     | Whether the pytest config file pytest itself would pick sets `doctest_optionflags`.   |

### wads.scripts.pytest_doctest_flags.doctest_optionflags_arg(repo=None, `*`, pytest_args='')

The `-o` value to pass, or `''` when the repo’s own pytest config wins.

`repo=None` means “do not look”: the default flags are returned. `pytest_args`
(the extra arguments CI also passes) is honoured: an explicit `-o` /
`--override-ini doctest_optionflags=...` there wins and `-c FILE` names the
config file. `--rootdir` does not matter: pytest picks its config file from
`-c` and the test paths, never from the rootdir option.

```pycon
>>> doctest_optionflags_arg()
'doctest_optionflags=ELLIPSIS IGNORE_EXCEPTION_DETAIL'
>>> doctest_optionflags_arg(pytest_args="-o doctest_optionflags=ELLIPSIS")
''
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.scripts.pytest_doctest_flags.pytest_args_say(pytest_args)

What a pytest argument string says about the flags: `-o` / `--override-ini` and `-c`.

```pycon
>>> pytest_args_say("-x -c other.ini")
{'override': False, 'config_file': 'other.ini'}
>>> pytest_args_say("--override-ini=doctest_optionflags=ELLIPSIS")["override"]
True
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.scripts.pytest_doctest_flags.repo_sets_doctest_optionflags(repo='.', `*`, config_file=None)

Whether the pytest config file pytest itself would pick sets `doctest_optionflags`.

Mirrors pytest’s precedence (`pytest.ini`, `pyproject.toml`, `tox.ini`,
`setup.cfg`; the last three only with their pytest section), stdlib only so it
runs under any CI interpreter. `config_file` (`-c FILE`) replaces the search.

```pycon
>>> import tempfile
>>> def check(**files):
...     with tempfile.TemporaryDirectory() as d:
...         for name, text in files.items():
...             Path(d, name.replace("_", ".", 1) if name.startswith("pytest_") else name).write_text(text)
...         return repo_sets_doctest_optionflags(d)
>>> check()
False
>>> py = '[tool.pytest.ini_options]\ndoctest_optionflags = ["ELLIPSIS"]\n'
>>> check(**{"pyproject.toml": py})
True
>>> check(**{"pyproject.toml": "[tool.pytest.ini_options]\nx = 1\n", "setup.cfg": "[tool:pytest]\ndoctest_optionflags = ELLIPSIS\n"})
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)


# _autosummary/wads.scripts.run_ci_commands.html.md

# wads.scripts.run_ci_commands

Run the `[tool.wads.ci.commands]` `pre_test` / `post_test` lists in CI.

`read_ci_config` hands each list over as a JSON array (a GitHub Actions output); the
`run-tests-uv` action puts it in an environment variable and calls this script with
the variable’s name. Each command runs under `bash -c` (as `wads ci-local` runs it; Git Bash on Windows runners), in order, in the current
directory and environment (the venv is already activated), and the first failure stops
the run with its exit status. An empty or unset list does nothing. Stdlib only.

```pycon
>>> run_commands(["echo hi"], run=lambda cmd, **kw: 0)
+ echo hi
0
>>> run_commands('["false", "echo unreachable"]', run=lambda cmd, **kw: 1 if cmd == "false" else 0)
+ false
1
```

### Module Attributes

| [`BASH_ENV_VAR`](_autosummary/wads.scripts.run_ci_commands.html.md#wads.scripts.run_ci_commands.BASH_ENV_VAR)   | The environment variable naming the bash to use.   |
|-----------------------------------------------------------------|----------------------------------------------------|

### Functions

| [`main`](_autosummary/wads.scripts.run_ci_commands.html.md#wads.scripts.run_ci_commands.main)([argv])                      | `run_ci_commands.py ENV_VAR`: run the JSON list held in that variable.                             |
|------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| [`run_commands`](_autosummary/wads.scripts.run_ci_commands.html.md#wads.scripts.run_ci_commands.run_commands)(commands, \*[, run]) | Run `commands` (a list, or its JSON text) in order; return the first non-zero exit status, else 0. |

### wads.scripts.run_ci_commands.BASH_ENV_VAR *= 'WADS_BASH'*

The environment variable naming the bash to use. The action sets it from `$BASH`:
on Windows runners a bare `bash` resolves to System32’s WSL launcher, not Git Bash.

### wads.scripts.run_ci_commands.main(argv=None)

`run_ci_commands.py ENV_VAR`: run the JSON list held in that variable.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### wads.scripts.run_ci_commands.run_commands(commands, \*, run=<function \_default_run>)

Run `commands` (a list, or its JSON text) in order; return the first non-zero
exit status, else 0.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)


# _autosummary/wads.scripts.stamp_subpackage_version.html.md

# wads.scripts.stamp_subpackage_version

Write a release version into a subpackage’s `pyproject.toml` (i2mint/wads#220).

Usage:

```default
python3 -I stamp_subpackage_version.py PYPROJECT_PATH VERSION
```

### Functions

| `main`([argv])   |    |
|------------------|----|


# _autosummary/wads.scripts.sync_version.html.md

# wads.scripts.sync_version

Write the release version into the manifests `[tool.wads.ci.version].sync` lists.

Run by the `sync-version` action in uv-ci’s publish jobs, right after the version
bump, so the bump commit carries every manifest (i2mint/wads#210). The `--file`
form writes one `package.json`, `package-lock.json` or `Cargo.toml` (with its `Cargo.lock`); the `git-commit`
action’s push-back conflict resolver uses it to put this run’s version on top of
upstream’s file.

Usage:

```default
python3 -I sync_version.py VERSION FILES_JSON [REPO_DIR]
python3 -I sync_version.py --file PATH VERSION
```

### Functions

| [`main`](_autosummary/wads.scripts.sync_version.html.md#wads.scripts.sync_version.main)([argv])   | Sync `VERSION` into each file of `FILES_JSON`; 1 with an error annotation on failure.   |
|-----------------------------------------------------------------|-----------------------------------------------------------------------------------------|

### wads.scripts.sync_version.main(argv=None)

Sync `VERSION` into each file of `FILES_JSON`; 1 with an error annotation on failure.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)


# _autosummary/wads.secrets_cli.html.md

# wads.secrets_cli

`wads-secrets` — manage the CI secrets/env vars of a wads-managed repo.

A secret becomes usable in CI through two layers (see [`wads.ci_secrets`](_autosummary/wads.ci_secrets.html.md#module-wads.ci_secrets)
for the model):

1. **pyproject** `[tool.wads.ci.env]` — declares the env var (and whether it
   is required), so the reusable workflow exports it into the job environment.
2. **transport** — the repo’s `ci.yml` stub passes secrets to the reusable
   workflow. Named-transport stubs (the default for new stubs) list each
   secret explicitly, and every listed name must be in the wads
   superset; `add` inserts the line. Stubs on the opt-in JSON transport pass
   the whole secrets context as one `WADS_CI_SECRETS_JSON` secret, so *no
   per-secret stub edit is needed* there.

`wads-secrets add` performs the needed edits in one step, and can also set
the secret’s value on GitHub via `gh` — so a single command takes a secret
from “not configured” to “available in CI”. For values that are **not
sensitive** (a test verbosity level, a feature flag), use `--variable` to
store them as a GitHub repository *variable* instead of a secret — declared
env vars fall back to repo variables automatically, and committed constants
can simply live in `[tool.wads.ci.env].defaults`.

Examples:

```default
wads-secrets add OPENAI_API_KEY                 # var == secret name
wads-secrets add HF_TOKEN HF_WRITE_TOKEN         # env var <- aliased secret
wads-secrets add DB_URL --kind required          # fail CI if unset
wads-secrets add COSMO_TEST_LEVEL --variable     # non-sensitive: repo var
wads-secrets add OPENAI_API_KEY --no-github      # edit files only
pass show openai | wads-secrets add OPENAI_API_KEY --value -   # value on stdin
wads-secrets list                                # show configured env vars
```

Names are forced to `UPPER_SNAKE` and value-looking inputs are rejected, so
you can’t accidentally commit a secret *value* as a name.

### Functions

| [`add`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.add)(var_name[, secret_name, repo, kind, ...])   | Configure a CI value: declare it in pyproject, transport it, set its value.   |
|--------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`add_env_var_to_pyproject`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.add_env_var_to_pyproject)(pyproject_path, ...)   | Add `var_name` to `[tool.wads.ci.env]`; record alias if names differ.         |
| [`add_secret_to_stub`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.add_secret_to_stub)(ci_file, secret_name)        | Ensure the stub `ci.yml` passes `secret_name` to the reusable workflow.       |
| [`list_`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.list_)([pyproject])                              | List the env vars configured in `[tool.wads.ci.env]`.                         |
| [`main`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.main)([argv])                                    | `wads-secrets` CLI entry point (argparse-based).                              |
| [`set_github_secret`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.set_github_secret)(repo, secret_name, value, \*) | Set a secret (or, with `variable=True`, a repo variable) via `gh`.            |
| [`stub_transport_mode`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.stub_transport_mode)(ci_file)                    | Classify the repo's `ci.yml`: `'json'`, `'named'`, `'inline'`, or `None`.     |
| [`superset`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.superset)()                                      | Print the wads secret superset (names a stub may pass).                       |

### wads.secrets_cli.add(var_name, secret_name=None, `*`, repo=None, kind='extra', value=None, github=True, variable=False, pyproject='pyproject.toml', ci_file='.github/workflows/ci.yml')

Configure a CI value: declare it in pyproject, transport it, set its value.

* **Parameters:**
  * **var_name** – env-var name your code reads (forced to UPPER_SNAKE).
  * **secret_name** – GitHub secret backing it (default: same as var_name).
  * **repo** – `org/repo` to set the secret on (default: git origin here).
  * **kind** – `extra` (default), `test`, or `required`.
  * **value** – secret value to push to GitHub (default: `$VAR_NAME` in env).
    It reaches `gh` on stdin, never in argv (see [`set_github_secret()`](_autosummary/wads.secrets_cli.html.md#wads.secrets_cli.set_github_secret)).
  * **github** – also set the value on GitHub via `gh` (default True).
  * **variable** – store as a repository *variable* instead of a secret —
    for non-sensitive values (a test verbosity level, a flag). Variables
    need no transport at all: the reusable workflow reads the caller’s
    `vars` context directly and declared env vars fall back to it.

### wads.secrets_cli.add_env_var_to_pyproject(pyproject_path, var_name, secret_name, `*`, kind='extra', variable=False)

Add `var_name` to `[tool.wads.ci.env]`; record alias if names differ.

With `variable=True` the name is also recorded in `variables`, so stub
rendering knows it is a repository variable that needs no secrets transport
(#107). That record is added even when the var is already declared.

Returns `(changed, existing_bucket)`. If the var is already declared,
the declaration is unchanged and this returns `(False, <bucket>)`.

### wads.secrets_cli.add_secret_to_stub(ci_file, secret_name)

Ensure the stub `ci.yml` passes `secret_name` to the reusable workflow.

Returns `(changed, reason)`. `reason` explains no-ops (JSON transport
passes everything already, already present, not a stub, file missing).

### wads.secrets_cli.list_(pyproject='pyproject.toml')

List the env vars configured in `[tool.wads.ci.env]`.

### wads.secrets_cli.main(argv=None)

`wads-secrets` CLI entry point (argparse-based).

### wads.secrets_cli.set_github_secret(repo, secret_name, value, `*`, variable=False)

Set a secret (or, with `variable=True`, a repo variable) via `gh`.

The value goes to `gh` on **stdin** (`gh {secret,variable} set` reads
the body from stdin when `--body` is absent), never in argv: an argv
sits in the process table, readable by every local process with `ps`,
and ends up in any log that records the command (issue #190).

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.secrets_cli.stub_transport_mode(ci_file)

Classify the repo’s `ci.yml`: `'json'`, `'named'`, `'inline'`, or `None`.

`'inline'` means a workflow that does not call the reusable uv-ci (it
reads repo secrets directly and has no transport layer; it reads a repo
variable only for a name in `[tool.wads.ci.env].variables`, once
re-rendered with `ci-to-uv`, #127). `None` means no ci.yml at all.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.secrets_cli.superset()

Print the wads secret superset (names a stub may pass).


# _autosummary/wads.setup_utils.html.md

# wads.setup_utils

Utilities for setting up packages based on pyproject.toml configuration.

This module provides tools for users to:

- Install Python dependencies with various options
- Install system dependencies based on OS and toml specs
- Validate environment variables
- Diagnose missing dependencies and provide instructions

### Functions

| [`check_environment_variables`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.check_environment_variables)(pyproject_path)     | Check required environment variables from pyproject.toml.          |
|--------------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| [`check_system_dependency`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.check_system_dependency)(dep_name, dep_ops, ...) | Check if a system dependency is installed using check commands.    |
| [`diagnose_setup`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.diagnose_setup)(pyproject_path[, ...])           | Diagnose missing dependencies and configuration issues.            |
| [`get_current_platform`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.get_current_platform)()                          | Get current platform identifier (linux, macos, windows).           |
| [`get_installed_pip_packages`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.get_installed_pip_packages)()                    | Get set of installed pip package names.                            |
| [`install_python_dependencies`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.install_python_dependencies)(pyproject_path)     | Install Python dependencies from pyproject.toml.                   |
| [`install_system_dependencies`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.install_system_dependencies)(pyproject_path)     | Install system dependencies based on pyproject.toml configuration. |
| [`is_package_importable`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.is_package_importable)(package_name)             | Check if a Python package can be imported.                         |
| [`print_diagnostic_report`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.print_diagnostic_report)(result)                 | Print a formatted diagnostic report.                               |

### Classes

| [`DiagnosticResult`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.DiagnosticResult)(missing_python_deps, ...)    | Result of dependency diagnostics.   |
|------------------------------------------------------------------------------------------------|-------------------------------------|
| [`InstallResult`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.InstallResult)(success, package_name, message) | Result of an installation attempt.  |

### *class* wads.setup_utils.DiagnosticResult(missing_python_deps, missing_system_deps, missing_env_vars, warnings, recommendations)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Result of dependency diagnostics.

### *class* wads.setup_utils.InstallResult(success, package_name, message, command_executed=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Result of an installation attempt.

### wads.setup_utils.check_environment_variables(pyproject_path, verbose=True)

Check required environment variables from pyproject.toml.

* **Parameters:**
  * **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml or directory containing it
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Print warnings for missing variables
* **Return type:**
  [`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
* **Returns:**
  Dict mapping variable names to their values (None if missing)

### wads.setup_utils.check_system_dependency(dep_name, dep_ops, platform, verbose=True)

Check if a system dependency is installed using check commands.

* **Parameters:**
  * **dep_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Simplified dependency name
  * **dep_ops** ([`Dict`](https://docs.python.org/3/library/typing.html#typing.Dict)) – Operational metadata for the dependency
  * **platform** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Platform identifier (linux, macos, windows)
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Print check attempts
* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
* **Returns:**
  True if dependency is installed (or no check command available)

### wads.setup_utils.diagnose_setup(pyproject_path, check_python=True, check_system=True, check_env=True, platform=None)

Diagnose missing dependencies and configuration issues.

* **Parameters:**
  * **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml or directory containing it
  * **check_python** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Check Python dependencies
  * **check_system** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Check system dependencies
  * **check_env** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Check environment variables
  * **platform** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Platform identifier (auto-detected if None)
* **Return type:**
  [`DiagnosticResult`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.DiagnosticResult)
* **Returns:**
  DiagnosticResult with comprehensive analysis

### wads.setup_utils.get_current_platform()

Get current platform identifier (linux, macos, windows).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
* **Returns:**
  Platform string compatible with wads configuration

### wads.setup_utils.get_installed_pip_packages()

Get set of installed pip package names.

* **Return type:**
  [`Set`](https://docs.python.org/3/library/typing.html#typing.Set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  Set of installed package names (lowercase)

### wads.setup_utils.install_python_dependencies(pyproject_path, exclude=None, check_importable=True, upgrade=False, allow_downgrade=False, extras=None, dry_run=False, verbose=True)

Install Python dependencies from pyproject.toml.

* **Parameters:**
  * **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml or directory containing it
  * **exclude** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – List of package names to exclude from installation
  * **check_importable** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Only install if package is not already importable
  * **upgrade** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Pass –upgrade flag to pip
  * **allow_downgrade** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Allow pip to downgrade packages (adds –force-reinstall)
  * **extras** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – List of extras to install (e.g., [‘dev’, ‘test’])
  * **dry_run** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, only show what would be installed
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Print detailed progress information
* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`InstallResult`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.InstallResult)]
* **Returns:**
  List of InstallResult objects

### wads.setup_utils.install_system_dependencies(pyproject_path, platform=None, check_first=True, dry_run=False, verbose=True, interactive=True)

Install system dependencies based on pyproject.toml configuration.

This is a wrapper around wads.install_system_deps module.

* **Parameters:**
  * **pyproject_path** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)) – Path to pyproject.toml or directory containing it
  * **platform** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – Platform identifier (auto-detected if None)
  * **check_first** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Use check commands to verify if already installed (ignored in dry_run)
  * **dry_run** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – If True, only show what would be installed
  * **verbose** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Print detailed progress information
  * **interactive** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – Ask for confirmation before installing (not yet implemented)
* **Return type:**
  [`List`](https://docs.python.org/3/library/typing.html#typing.List)[[`InstallResult`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.InstallResult)]
* **Returns:**
  List of InstallResult objects

### wads.setup_utils.is_package_importable(package_name)

Check if a Python package can be imported.

* **Parameters:**
  **package_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Name of the package to check
* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
* **Returns:**
  True if the package is importable

### wads.setup_utils.print_diagnostic_report(result)

Print a formatted diagnostic report.

* **Parameters:**
  **result** ([`DiagnosticResult`](_autosummary/wads.setup_utils.html.md#wads.setup_utils.DiagnosticResult)) – DiagnosticResult to display


# _autosummary/wads.subpackages.html.md

# wads.subpackages

Release a second package that lives in a subdirectory of the repo (i2mint/wads#220).

A repo can hold a pure-Python root package plus a maturin package in a subdirectory
(`thorwhalen/equate`: the root is `equate`, `rust/` is `equate-rust`, which has its
own `pyproject.toml`). The root package keeps the ordinary `publish` job; each
subpackage listed here gets its own native release path:

```default
[[tool.wads.ci.packages]]
dir = "rust"                    # holds a pyproject.toml; required
release = "on-change"           # or "always": every release run
tag_prefix = "equate-rust-v"    # tags are <tag_prefix><version>; default "<name>-v"
```

The subpackage’s own `pyproject.toml` configures it exactly as a root package is
configured (`[tool.wads.ci.build.native]`, `[tool.maturin]`): [`subpackage_configs()`](_autosummary/wads.subpackages.html.md#wads.subpackages.subpackage_configs)
resolves it with [`wads.native_build.native_build_config()`](_autosummary/wads.native_build.html.md#wads.native_build.native_build_config). With no
`[[tool.wads.ci.packages]]` nothing changes.

Release rule ([`plan_release()`](_autosummary/wads.subpackages.html.md#wads.subpackages.plan_release)): `on-change` releases a package only when a commit
since its last tag, other than the release jobs’ own, changed files under its `dir` (never
tagged: it releases). The version is the next
patch after the last tag, or the version in the subpackage’s `pyproject.toml` when that is
higher, so a hand-raised minor or major is honoured and a stale one never goes backwards.
Tags are `<tag_prefix><version>`, so they do not collide with the root’s bare `X.Y.Z`.

Migrating a package that already releases from a hand-written workflow: tag its last release
`<tag_prefix><version>` first. Until then the plan refuses, with the command to run, when PyPI
has the version it would release or a higher one ([`missing_first_tag()`](_autosummary/wads.subpackages.html.md#wads.subpackages.missing_first_tag)). A tagged package
whose next version is on PyPI already, because an earlier run stopped before its tag, releases the
version after it ([`above_released()`](_autosummary/wads.subpackages.html.md#wads.subpackages.above_released)).

The Rust checks (fmt, clippy, cargo test) run for each releasing subpackage in the
`sub-rust-checks` job, ahead of its wheels. A subpackage’s own
`[tool.wads.ci.build.native]` `publish_crates` / `crates_dir` (relative to its dir) feed the `sub-crates-dry-run` and `sub-crates` jobs, which run
before that package’s `sub-publish` (crates.io, then PyPI). All these jobs are in
`subpackage-release.yml`, which `uv-ci.yml` calls as one queued job: a second merge plans
its releases once those of the first are out (i2mint/wads#306). The inline
`wads/data/github_ci_uv.yml` calls it too, since i2mint/wads#200; a copy made before has no
subpackage jobs, so `read-ci-config` warns when `[[tool.wads.ci.packages]]` is set and no
workflow calls either file (i2mint/wads#253).

Everything here is standard library only: the CI jobs load this file by path
(`wads/scripts/_checkout_import.py`), without installing wads.

### Module Attributes

| [`RELEASE_MODES`](_autosummary/wads.subpackages.html.md#wads.subpackages.RELEASE_MODES)   | when a subpackage is released.   |
|------------------------------------------------------------------|----------------------------------|

### Functions

| [`above_released`](_autosummary/wads.subpackages.html.md#wads.subpackages.above_released)(version, released)                 | `version`, or the first patch after it that the index (`released`) has not.                                |
|----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------|
| [`latest_tag_version`](_autosummary/wads.subpackages.html.md#wads.subpackages.latest_tag_version)(tags, tag_prefix)              | The highest version among `<tag_prefix>X.Y.Z` tags, or `None`.                                             |
| [`missing_first_tag`](_autosummary/wads.subpackages.html.md#wads.subpackages.missing_first_tag)(package, \*, ...)               | What is wrong with the first release of `package`, which has no tag, or `None`.                            |
| [`next_version`](_autosummary/wads.subpackages.html.md#wads.subpackages.next_version)(last_tag, committed)                 | The release version: next patch after the last tag, unless the file is higher.                             |
| [`parse_version`](_autosummary/wads.subpackages.html.md#wads.subpackages.parse_version)(text)                               | `(major, minor, patch)` of an `X.Y.Z` string, else `None`.                                                 |
| [`plan_release`](_autosummary/wads.subpackages.html.md#wads.subpackages.plan_release)(package, \*, tags, ...)              | The version to release for `package` now, or `None` when it does not release.                              |
| [`stamp_version`](_autosummary/wads.subpackages.html.md#wads.subpackages.stamp_version)(pyproject_text, version)            | `pyproject_text` with `[project].version` set to `version`.                                                |
| [`subpackage_configs`](_autosummary/wads.subpackages.html.md#wads.subpackages.subpackage_configs)(pyproject, \*, read_pyproject) | The repo's [`SubPackage`](_autosummary/wads.subpackages.html.md#wads.subpackages.SubPackage) list (empty when it declares none). |

### Classes

| [`SubPackage`](_autosummary/wads.subpackages.html.md#wads.subpackages.SubPackage)(dir, name, release, tag_prefix, ...)   | One entry of `[[tool.wads.ci.packages]]`, resolved against its own pyproject.   |
|----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|

### wads.subpackages.RELEASE_MODES *= ('on-change', 'always')*

when a subpackage is released.

* **Type:**
  `release` values

### *class* wads.subpackages.SubPackage(dir, name, release, tag_prefix, native)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One entry of `[[tool.wads.ci.packages]]`, resolved against its own pyproject.

#### wheel_matrix()

One `sub-wheels` matrix row per target, each carrying what the job needs.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### wads.subpackages.above_released(version, released)

`version`, or the first patch after it that the index (`released`) has not.

For a package with tags. A run that stopped during its upload, or after it and before
its tag, leaves `version` on the index with nothing in the repo to say so: every later
run would plan it again, with other files, and fail at the upload. When no tag can ever be
pushed (branch or tag protection), each run releases one more version.

```pycon
>>> above_released("0.1.2", ["0.1.1", "0.3.0"])
'0.1.2'
>>> above_released("0.1.2", ["0.1.1", "0.1.2", "0.1.3"])
'0.1.4'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.subpackages.latest_tag_version(tags, tag_prefix)

The highest version among `<tag_prefix>X.Y.Z` tags, or `None`.

```pycon
>>> latest_tag_version(["p-v0.1.2", "p-v0.1.10", "q-v9.0.0", "p-vx"], "p-v")
(0, 1, 10)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)]

### wads.subpackages.missing_first_tag(package, `*`, committed_version, released)

What is wrong with the first release of `package`, which has no tag, or `None`.

With no tag, the version in its `pyproject.toml` is what would be released. When the
index already has that version or a higher one (`released`), the package was released
before, elsewhere, and the upload would fail after every wheel was built. Only `X.Y.Z`
versions are compared.

```pycon
>>> from types import SimpleNamespace as NS
>>> p = NS(name="p", dir="rust", tag_prefix="p-v")
>>> print(missing_first_tag(p, committed_version="0.1.0", released=["0.0.9", "0.3.0"]))
...
p 0.3.0 is already on PyPI, but the repo has no p-vX.Y.Z tag. Tag the commit ...
>>> missing_first_tag(p, committed_version="0.1.0", released=["0.0.9"])
>>> missing_first_tag(p, committed_version="1.2", released=[])
>>> print(missing_first_tag(p, committed_version="1.2", released=["1.2"]))
p is already on PyPI, and version = "1.2" in rust/pyproject.toml is not X.Y.Z. Set it to an X.Y.Z version above those on PyPI.
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.subpackages.next_version(last_tag, committed)

The release version: next patch after the last tag, unless the file is higher.

```pycon
>>> next_version((0, 1, 2), (0, 1, 0))      # stale file: follow the tags
(0, 1, 3)
>>> next_version((0, 1, 2), (0, 2, 0))      # hand-raised minor: honoured
(0, 2, 0)
>>> next_version(None, (0, 1, 0))           # never tagged: release what the file says
(0, 1, 0)
>>> next_version(None, None)
(0, 0, 1)
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### wads.subpackages.parse_version(text)

`(major, minor, patch)` of an `X.Y.Z` string, else `None`.

```pycon
>>> parse_version("1.2.3"), parse_version("1.2"), parse_version("v1.2.3")
((1, 2, 3), None, None)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)]

### wads.subpackages.plan_release(package, `*`, tags, committed_version, changed_since)

The version to release for `package` now, or `None` when it does not release.

`changed_since(tag)` says whether a person changed files under the package’s dir since `tag`
(called only for `on-change` packages that have a tag).

```pycon
>>> from types import SimpleNamespace as NS
>>> p = NS(dir="rust", release="on-change", tag_prefix="p-v")
>>> plan_release(p, tags=["p-v0.1.0"], committed_version="0.1.0", changed_since=lambda t: False)
>>> plan_release(p, tags=["p-v0.1.0"], committed_version="0.1.0", changed_since=lambda t: True)
'0.1.1'
>>> plan_release(p, tags=[], committed_version="0.1.0", changed_since=lambda t: False)
'0.1.0'
>>> plan_release(NS(dir="r", release="always", tag_prefix="p-v"), tags=["p-v1.0.0"],
...              committed_version="0.1.0", changed_since=lambda t: False)
'1.0.1'
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.subpackages.stamp_version(pyproject_text, version)

`pyproject_text` with `[project].version` set to `version`.

```pycon
>>> stamp_version('[project]\nname = "p"\nversion = "0.1.0"\n[tool.x]\nversion = "9"\n', "0.2.0")
'[project]\nname = "p"\nversion = "0.2.0"\n[tool.x]\nversion = "9"\n'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.subpackages.subpackage_configs(pyproject, `*`, read_pyproject)

The repo’s [`SubPackage`](_autosummary/wads.subpackages.html.md#wads.subpackages.SubPackage) list (empty when it declares none).

`read_pyproject(dir)` returns the parsed `<dir>/pyproject.toml`. Raises
`ValueError` on an entry that does not parse, as `native_build_config()` does.

```pycon
>>> data = {"tool": {"wads": {"ci": {"packages": [{"dir": "rust"}]}}}}
>>> sub = {"project": {"name": "pkg-rust", "version": "0.1.0"}, "build-system": {"build-backend": "maturin"}}
>>> [(p.dir, p.name, p.release, p.tag_prefix)
...  for p in subpackage_configs(data, read_pyproject=lambda d: sub)]
[('rust', 'pkg-rust', 'on-change', 'pkg-rust-v')]
>>> subpackage_configs({}, read_pyproject=lambda d: sub)
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`SubPackage`](_autosummary/wads.subpackages.html.md#wads.subpackages.SubPackage)]


# _autosummary/wads.templating.html.md

# wads.templating

Declarative, template-source-driven generation engine.

The core idea (issue #32, originally #3): a *template source* is any
`Mapping[str, str]` mapping a relative path to template *content*. Three
concrete kinds are supported, exactly matching the original spec:

- an **in-memory mapping** – a plain `dict` (or one loaded from JSON/YAML),
- a **local filesystem folder** – [`FilesystemTemplateSource`](_autosummary/wads.templating.html.md#wads.templating.FilesystemTemplateSource),
- a **remote folder** hosted on GitHub – [`GithubTemplateSource`](_autosummary/wads.templating.html.md#wads.templating.GithubTemplateSource).

Because a template source is just a `Mapping`, any key-value store (including
`dol`-style stores) can be used as one without wads depending on it.

Rendering is a thin layer over Jinja2 using **custom delimiters** so template
markup never collides with GitHub Actions `${{ ... }}` expressions or shell
`${...}`:

| Jinja2 default   | wads delimiter   |
|------------------|------------------|
| `{{ var }}`      | `<< var >>`      |
| `{% block %}`    | `<% block %>`    |
| `{# comment #}`  | `<# comment #>`  |

A small set of *render strategies* lets the engine reproduce historical wads
output exactly: `copy` (verbatim), `jinja` (Jinja2 with the delimiters
above), and `placeholder` (legacy `#TOKEN#` substitution kept for old CI
templates).

An [`Artifact`](_autosummary/wads.templating.html.md#wads.templating.Artifact) declaratively describes one generated file: its target
path, how its content is produced, and an optional condition. A *profile* is
just a list of artifacts; [`generate()`](_autosummary/wads.templating.html.md#wads.templating.generate) walks one and writes the files,
honoring an `overwrite` set and recording actions on an optional tracker.

```pycon
>>> source = {"greeting.txt": "Hello << name >>!"}
>>> render(source["greeting.txt"], {"name": "world"})
'Hello world!'
```

### Module Attributes

| [`JINJA_DELIMITERS`](_autosummary/wads.templating.html.md#wads.templating.JINJA_DELIMITERS)   | Jinja2 delimiters chosen to avoid colliding with <br/><br/>```<br/>``<br/>```<br/><br/>${{ .   |
|---------------------------------------------------------------------|------------------------------------------------------------------------------------------------|

### Functions

| [`apply_placeholders`](_autosummary/wads.templating.html.md#wads.templating.apply_placeholders)(content, mapping)         | Legacy `#TOKEN#` substitution used by the older CI templates.                              |
|-----------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------|
| [`generate`](_autosummary/wads.templating.html.md#wads.templating.generate)(target_dir, artifacts, context, \*) | Apply a list of [`Artifact`](_autosummary/wads.templating.html.md#wads.templating.Artifact) to `target_dir`. |
| [`make_jinja_env`](_autosummary/wads.templating.html.md#wads.templating.make_jinja_env)(\*\*overrides)                | Build a Jinja2 environment with wads's custom delimiters.                                  |
| [`render`](_autosummary/wads.templating.html.md#wads.templating.render)(content, context, \*[, env])          | Render `content` as a Jinja2 template with wads delimiters.                                |

### Classes

| [`Artifact`](_autosummary/wads.templating.html.md#wads.templating.Artifact)(target, content[, when, binary])      | One file to generate within a project.                                  |
|-------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`FilesystemTemplateSource`](_autosummary/wads.templating.html.md#wads.templating.FilesystemTemplateSource)(root, \*[, encoding]) | A template source backed by a local folder.                             |
| [`GenerationResult`](_autosummary/wads.templating.html.md#wads.templating.GenerationResult)([added, skipped, errored])    | Outcome of [`generate()`](_autosummary/wads.templating.html.md#wads.templating.generate). |
| [`GithubTemplateSource`](_autosummary/wads.templating.html.md#wads.templating.GithubTemplateSource)(repo, \*[, ref, subdir])  | A template source backed by a folder in a GitHub repository.            |

### *class* wads.templating.Artifact(target, content, when=None, binary=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One file to generate within a project.

* **Parameters:**
  * **target** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – relative path of the file in the generated project.
  * **content** ([`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)], [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]) – a callable `context -> str | None` producing the file
    text (`None` to skip). Use the `from_*` constructors for the common
    `copy` / `jinja` / `placeholder` strategies.
  * **when** ([`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`Callable`](https://docs.python.org/3/library/typing.html#typing.Callable)[[[`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)], [`bool`](https://docs.python.org/3/builtins/functions.html#bool)]]) – optional predicate `context -> bool` gating generation.
  * **binary** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – if True, `content` returns `bytes` and is written binary.

#### *classmethod* from_copy(target, source_key, source, \*\*kw)

Artifact that copies `source[source_key]` verbatim.

#### *classmethod* from_jinja(target, source_key, source, \*\*kw)

Artifact that renders `source[source_key]` with Jinja2.

#### *classmethod* from_placeholder(target, source_key, source, placeholders, \*\*kw)

Artifact that applies `#TOKEN#` substitution to a template.

### *class* wads.templating.FilesystemTemplateSource(root, `*`, encoding='utf-8')

Bases: [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)

A template source backed by a local folder.

Keys are POSIX-style relative paths of the files under `root`; values are
the (text) file contents, read lazily on access.

```pycon
>>> import tempfile, os
>>> d = tempfile.mkdtemp()
>>> _ = open(os.path.join(d, "a.txt"), "w").write("A")
>>> src = FilesystemTemplateSource(d)
>>> src["a.txt"]
'A'
>>> list(src)
['a.txt']
```

### *class* wads.templating.GenerationResult(added=list(), skipped=list(), errored=list())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

Outcome of [`generate()`](_autosummary/wads.templating.html.md#wads.templating.generate).

### *class* wads.templating.GithubTemplateSource(repo, `*`, ref='master', subdir='')

Bases: [`Mapping`](https://docs.python.org/3/library/typing.html#typing.Mapping)

A template source backed by a folder in a GitHub repository.

Files are fetched lazily from `raw.githubusercontent.com`. Uses the
standard library only (no `requests` dependency) so it stays usable in a
light install.

* **Parameters:**
  * **repo** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – `"owner/name"` slug.
  * **ref** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – branch, tag, or commit (default `"master"`).
  * **subdir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – folder within the repo to treat as the template root.

Listing (`__iter__` / `__len__`) uses the GitHub trees API and is only
needed when enumerating; direct `source[key]` access does not list.

### wads.templating.JINJA_DELIMITERS *= {'block_end_string': '%>', 'block_start_string': '<%', 'comment_end_string': '#>', 'comment_start_string': '<#', 'variable_end_string': '>>', 'variable_start_string': '<<'}*

Jinja2 delimiters chosen to avoid colliding with `${{ ... }}` (GitHub
Actions) and `${...}` (shell).

### wads.templating.apply_placeholders(content, mapping)

Legacy `#TOKEN#` substitution used by the older CI templates.

```pycon
>>> apply_placeholders("name=#NAME#", {"#NAME#": "wads"})
'name=wads'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.templating.generate(target_dir, artifacts, context, `*`, overwrite=(), on_add=None, on_skip=None, on_error=None)

Apply a list of [`Artifact`](_autosummary/wads.templating.html.md#wads.templating.Artifact) to `target_dir`.

An artifact is written when its target does not exist *or* its target is in
`overwrite`. Parent directories are created as needed. Each action is
reported through the optional `on_*` callbacks and accumulated in the
returned [`GenerationResult`](_autosummary/wads.templating.html.md#wads.templating.GenerationResult).

* **Return type:**
  [`GenerationResult`](_autosummary/wads.templating.html.md#wads.templating.GenerationResult)

### wads.templating.make_jinja_env(\*\*overrides)

Build a Jinja2 environment with wads’s custom delimiters.

Extra keyword arguments override the defaults (e.g. `undefined`).

### wads.templating.render(content, context, `*`, env=None)

Render `content` as a Jinja2 template with wads delimiters.

```pycon
>>> render("v<< major >>.<< minor >>", {"major": 1, "minor": 2})
'v1.2'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/wads.toml_util.html.md

# wads.toml_util

Utilities for reading and writing pyproject.toml files.

### Functions

| [`get_project_metadata`](_autosummary/wads.toml_util.html.md#wads.toml_util.get_project_metadata)(pkg_dir)                | Get the [project] section from pyproject.toml.                           |
|-----------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| [`get_project_name`](_autosummary/wads.toml_util.html.md#wads.toml_util.get_project_name)(pkg_dir)                    | Get the project name from pyproject.toml.                                |
| [`get_project_version`](_autosummary/wads.toml_util.html.md#wads.toml_util.get_project_version)(pkg_dir)                 | Get the version from pyproject.toml.                                     |
| [`pep639_license`](_autosummary/wads.toml_util.html.md#wads.toml_util.pep639_license)(license_name)                 | The `[project].license` value for `license_name`, PEP 639 when possible. |
| [`read_pyproject_toml`](_autosummary/wads.toml_util.html.md#wads.toml_util.read_pyproject_toml)(pkg_dir)                 | Read pyproject.toml from the specified package directory.                |
| [`set_project_version`](_autosummary/wads.toml_util.html.md#wads.toml_util.set_project_version)(pkg_dir, version)        | Set the version in pyproject.toml.                                       |
| [`update_project_metadata`](_autosummary/wads.toml_util.html.md#wads.toml_util.update_project_metadata)(pkg_dir, \*\*kwargs) | Update project metadata in pyproject.toml.                               |
| [`update_project_url`](_autosummary/wads.toml_util.html.md#wads.toml_util.update_project_url)(pkg_dir, url[, url_key])  | Update or add a URL in the [project.urls] section of pyproject.toml.     |
| [`write_pyproject_toml`](_autosummary/wads.toml_util.html.md#wads.toml_util.write_pyproject_toml)(pkg_dir, data)          | Write data to pyproject.toml in the specified package directory.         |

### wads.toml_util.get_project_metadata(pkg_dir)

Get the [project] section from pyproject.toml.

* **Parameters:**
  **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the package directory
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]
* **Returns:**
  Dictionary containing project metadata

### wads.toml_util.get_project_name(pkg_dir)

Get the project name from pyproject.toml.

* **Parameters:**
  **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the package directory
* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  Project name or None if not found

### wads.toml_util.get_project_version(pkg_dir)

Get the version from pyproject.toml.

* **Parameters:**
  **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the package directory
* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
* **Returns:**
  Version string or None if not found

### wads.toml_util.pep639_license(license_name)

The `[project].license` value for `license_name`, PEP 639 when possible.

A name that canonicalizes to a valid SPDX expression becomes that string
(`license = "MIT"`). Anything else keeps the deprecated
`{"text": ...}` table, because Hatchling rejects a `license` string
that is not valid SPDX – so this never produces an unbuildable project.
Needs `packaging>=24.2` for SPDX support and falls back to the table
without it.

```pycon
>>> pep639_license("mit")
'MIT'
>>> pep639_license("Apache Software License")
'Apache-2.0'
>>> pep639_license("Proprietary")
{'text': 'Proprietary'}
```

The trove classifier `BSD License` names no variant (2-clause, 3-clause, 0BSD,
…), so it gives no SPDX id rather than a guess; set `[project].license`:

```pycon
>>> pep639_license("BSD License")
{'text': 'BSD License'}
>>> pep639_license("BSD-2-Clause")
'BSD-2-Clause'
```

### wads.toml_util.read_pyproject_toml(pkg_dir)

Read pyproject.toml from the specified package directory.

* **Parameters:**
  **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the package directory
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]
* **Returns:**
  Dictionary containing the parsed TOML data
* **Raises:**
  * [**ImportError**](https://docs.python.org/3/builtins/exceptions.html#ImportError) – If tomli/tomllib is not available
  * [**FileNotFoundError**](https://docs.python.org/3/builtins/exceptions.html#FileNotFoundError) – If pyproject.toml doesn’t exist

### wads.toml_util.set_project_version(pkg_dir, version)

Set the version in pyproject.toml.

* **Parameters:**
  * **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the package directory
  * **version** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – New version string
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.toml_util.update_project_metadata(pkg_dir, \*\*kwargs)

Update project metadata in pyproject.toml.

* **Parameters:**
  * **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the package directory
  * **\*\*kwargs** – Metadata fields to update
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.toml_util.update_project_url(pkg_dir, url, url_key='Homepage')

Update or add a URL in the [project.urls] section of pyproject.toml.

* **Parameters:**
  * **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the package directory
  * **url** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The URL to set
  * **url_key** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The key to use in the urls dict (default: “Homepage”)
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.toml_util.write_pyproject_toml(pkg_dir, data)

Write data to pyproject.toml in the specified package directory.

* **Parameters:**
  * **pkg_dir** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Path to the package directory
  * **data** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]) – Dictionary to write as TOML
* **Raises:**
  [**ImportError**](https://docs.python.org/3/builtins/exceptions.html#ImportError) – If tomli_w is not available
* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/wads.undeclared_imports.html.md

# wads.undeclared_imports

Find imports a project does not declare as dependencies, and prepare its `[tool.wads.ci]`.

Old `install_requires` lists were often incomplete (numpy, pandas, google- *, six…),
and the gap only surfaced at the first CI run. :func:\`undeclared_imports\` scans the
project’s source \*statically* (an AST walk: it never imports anything, so import-time side
effects such as downloads or credential reads cannot run) and reports the distributions
that are imported but not declared in `[project].dependencies` or any optional extra.

It is a *warning* aid, not a gate: a static scan misses dynamic imports and can over-report
(a conditional or optional import). Imports guarded by `try/except ImportError` and by
`if TYPE_CHECKING` are skipped for that reason.

[`ensure_ci_section()`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.ensure_ci_section) is the other half of `ci-to-uv`: a workflow on the uv template
needs `[tool.wads.ci]` (`project_name`, and `install.extras` when the tests need an
extra), so it adds the minimal section when the project has none.

### Module Attributes

| [`IMPORT_TO_DISTRIBUTION`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.IMPORT_TO_DISTRIBUTION)   | import name -> distribution name, where they differ and the installed metadata (`importlib.metadata.packages_distributions`) cannot say.   |
|---------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_SKIP_DIRS`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.DFLT_SKIP_DIRS)           | Folders whose code is not the installed package (tests, docs, examples, scratch).                                                          |

### Functions

| [`declared_distributions`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.declared_distributions)(pyproject)                | Normalized names of every dependency a parsed `pyproject.toml` declares.                                                  |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| [`ensure_ci_section`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.ensure_ci_section)(pyproject_path)                | Add a minimal `[tool.wads.ci]` to `pyproject_path` if it has none.                                                        |
| [`format_undeclared_imports`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.format_undeclared_imports)(found)                 | A one-paragraph warning for [`undeclared_imports()`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.undeclared_imports)'s result ('' if empty). |
| [`imported_top_level_names`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.imported_top_level_names)(source)                 | Top-level module names a source text imports, skipping optional/typing-only imports.                                      |
| [`normalize_distribution_name`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.normalize_distribution_name)(name)                | PEP 503 normalization: `Foo_Bar.baz` -> `foo-bar-baz`.                                                                    |
| [`undeclared_imports`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.undeclared_imports)(project_dir, \*[, skip_dirs]) | Imported-but-undeclared distributions of the project at `project_dir`.                                                    |

### wads.undeclared_imports.DFLT_SKIP_DIRS *= frozenset({'build', 'dist', 'docs', 'docsrc', 'examples', 'misc', 'scrap', 'test', 'tests'})*

Folders whose code is not the installed package (tests, docs, examples, scratch).

### wads.undeclared_imports.IMPORT_TO_DISTRIBUTION *: [Mapping](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [str](https://docs.python.org/3/builtins/stdtypes.html#str)]* *= {'PIL': 'pillow', 'attr': 'attrs', 'bs4': 'beautifulsoup4', 'cv2': 'opencv-python', 'dateutil': 'python-dateutil', 'dotenv': 'python-dotenv', 'google': 'google', 'serial': 'pyserial', 'sklearn': 'scikit-learn', 'yaml': 'pyyaml'}*

import name -> distribution name, where they differ and the installed metadata
(`importlib.metadata.packages_distributions`) cannot say. Extend freely.

### wads.undeclared_imports.declared_distributions(pyproject)

Normalized names of every dependency a parsed `pyproject.toml` declares.

Includes `[project].dependencies`, every `[project.optional-dependencies]` extra
and `[dependency-groups]` (an import needed only by an extra is declared, if
optional).

* **Return type:**
  [`set`](https://docs.python.org/3/builtins/stdtypes.html#set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.undeclared_imports.ensure_ci_section(pyproject_path)

Add a minimal `[tool.wads.ci]` to `pyproject_path` if it has none.

Writes `project_name` (from `[project].name`) and, when the project has a `test`
or `dev` extra, `[tool.wads.ci.install] extras` naming it, so CI installs what the
tests need. Never touches an existing `[tool.wads.ci]`. Returns the lines added
(`[]` when nothing was added), for the caller to report.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.undeclared_imports.format_undeclared_imports(found)

A one-paragraph warning for [`undeclared_imports()`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.undeclared_imports)’s result (’’ if empty).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.undeclared_imports.imported_top_level_names(source)

Top-level module names a source text imports, skipping optional/typing-only imports.

Relative imports, `try: ... except ImportError` bodies and `if TYPE_CHECKING`
bodies are skipped.

```pycon
>>> sorted(imported_top_level_names("import os, numpy.linalg\nfrom pandas import x\nfrom . import y"))
['numpy', 'os', 'pandas']
>>> imported_top_level_names("try:\n    import ujson\nexcept ImportError:\n    ujson = None")
set()
```

* **Return type:**
  [`set`](https://docs.python.org/3/builtins/stdtypes.html#set)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.undeclared_imports.normalize_distribution_name(name)

PEP 503 normalization: `Foo_Bar.baz` -> `foo-bar-baz`.

```pycon
>>> normalize_distribution_name("Foo_Bar.baz")
'foo-bar-baz'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.undeclared_imports.undeclared_imports(project_dir, `*`, skip_dirs=frozenset({'build', 'dist', 'docs', 'docsrc', 'examples', 'misc', 'scrap', 'test', 'tests'}))

Imported-but-undeclared distributions of the project at `project_dir`.

Returns `{import_name: [relative files that import it]}` for each third-party
top-level import whose distribution (by installed metadata, the
[`IMPORT_TO_DISTRIBUTION`](_autosummary/wads.undeclared_imports.html.md#wads.undeclared_imports.IMPORT_TO_DISTRIBUTION) table, or the import name itself) is not declared in
`pyproject.toml`. The project’s own top-level packages and the standard library are
never reported. `{}` when there is no `pyproject.toml` to compare against.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]


# _autosummary/wads.user_dirs.html.md

# wads.user_dirs

Platform-appropriate user directories for wads configuration and data.

Provides a facade for user-specific paths that follow platform conventions:

- macOS: ~/Library/Application Support/wads/ (config+data), ~/Library/Caches/wads/ (cache)
- Linux: ~/.config/wads/ (config), ~/.local/share/wads/ (data), ~/.cache/wads/ (cache)
- Windows: %APPDATA%/wads/ (config), %LOCALAPPDATA%/wads/ (data+cache)

User preferences are stored in TOML format at config_dir() / “preferences.toml”.
Name candidate files (plain text, one name per line) go in data_dir() / “name_candidates/”.

### Functions

| [`cache_dir`](_autosummary/wads.user_dirs.html.md#wads.user_dirs.cache_dir)()                   | User cache directory for wads.                                              |
|--------------------------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`config_dir`](_autosummary/wads.user_dirs.html.md#wads.user_dirs.config_dir)()                  | User configuration directory for wads.                                      |
| [`data_dir`](_autosummary/wads.user_dirs.html.md#wads.user_dirs.data_dir)()                    | User data directory for wads.                                               |
| [`name_candidates_dir`](_autosummary/wads.user_dirs.html.md#wads.user_dirs.name_candidates_dir)()         | Directory for name candidate files (plain text, one name per line).         |
| [`read_user_preferences`](_autosummary/wads.user_dirs.html.md#wads.user_dirs.read_user_preferences)()       | Read user preferences from preferences.toml.                                |
| [`user_preferences_path`](_autosummary/wads.user_dirs.html.md#wads.user_dirs.user_preferences_path)()       | Path to the user preferences TOML file.                                     |
| [`write_user_preferences`](_autosummary/wads.user_dirs.html.md#wads.user_dirs.write_user_preferences)(prefs) | Write user preferences to preferences.toml, creating directories as needed. |

### wads.user_dirs.cache_dir()

User cache directory for wads.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### wads.user_dirs.config_dir()

User configuration directory for wads.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### wads.user_dirs.data_dir()

User data directory for wads.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### wads.user_dirs.name_candidates_dir()

Directory for name candidate files (plain text, one name per line).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### wads.user_dirs.read_user_preferences()

Read user preferences from preferences.toml.

Returns an empty dict if the file doesn’t exist.

```pycon
>>> prefs = read_user_preferences()
>>> isinstance(prefs, dict)
True
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.user_dirs.user_preferences_path()

Path to the user preferences TOML file.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### wads.user_dirs.write_user_preferences(prefs)

Write user preferences to preferences.toml, creating directories as needed.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/wads.util.html.md

# wads.util

wads util

### Functions

| `clog`(condition[, func])                                                                         |                                                                                      |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| `ensure_no_slash_suffix`(s)                                                                       |                                                                                      |
| `ensure_slash_suffix`(s)                                                                          |                                                                                      |
| [`find_obj`](_autosummary/wads.util.html.md#wads.util.find_obj)(\*module_and_obj_names)                 | Find an object from specified modules, under specified names.                        |
| [`git`](_autosummary/wads.util.html.md#wads.util.git)([command, work_tree, git_dir])               | Launch git commands.                                                                 |
| [`highlight`](_autosummary/wads.util.html.md#wads.util.highlight)(string[, effect, beg_mark, ...])       | Interprets a string's highlight markers to be able to make highlights in the string. |
| [`import_obj`](_autosummary/wads.util.html.md#wads.util.import_obj)(module_name, obj_name)                | Import an object from a specified module.                                            |
| `is_standard_lib_path`(path)                                                                      |                                                                                      |
| `mk_conditional_logger`(condition[, func])                                                        |                                                                                      |
| [`mk_import_root_replacer`](_autosummary/wads.util.html.md#wads.util.mk_import_root_replacer)(from_to_dict)            | Make a function that does multiple import name replacements.                         |
| [`mk_replacer_from_dict`](_autosummary/wads.util.html.md#wads.util.mk_replacer_from_dict)(from_to_dict)              | Make a function that does multiple replacements (in a single pass).                  |
| [`replace_import_names`](_autosummary/wads.util.html.md#wads.util.replace_import_names)(source_store, from_to_dict) | Replace import names.                                                                |
| [`split_command`](_autosummary/wads.util.html.md#wads.util.split_command)(command, \*[, folder])             | Split a command into arguments at its spaces, minding quotes and file patterns.      |
| `standard_lib_module_names`([...])                                                                |                                                                                      |

### wads.util.find_obj(\*module_and_obj_names)

Find an object from specified modules, under specified names.

This function searches for a specified object in a list of specified modules.
It first tries to import the object from the first module specified, then the
second, and so on, until it finds the object. If the object is not found in any
of the specified modules, an ImportError is raised.

* **Parameters:**
  **\*module_and_obj_names** – A list of pairs of module names and object names.
  The first module specified is searched first, then the second, and so on,
  until the object is found. Each module and object pair is specified as a
  tuple containing two strings. The first string is the module name, and the
  second string is the object name. Alternatively, the module and object pair
  can be specified as a single string containing two space-separated strings,
  where the first string is the module name and the second string is the
  object name.
* **Returns:**
  The imported object.
* **Raises:**
  [**ImportError**](https://docs.python.org/3/builtins/exceptions.html#ImportError) – If the object cannot be found in any of the specified modules.

```pycon
>>> files = find_obj('importlib.resources files', 'importlib_resources files')
>>> callable(files)
True
>>> find_obj(
...     'importlib no_such_obj', 'no_such_pkg x', ['wave.no_such_module', 'y']
... )
Traceback (most recent call last):
...
ImportError: All of these import attempts failed:
    from importlib import no_such_obj
    from no_such_pkg import x
    from wave.no_such_module import y
```

See discussion: [https://github.com/i2mint/wads/discussions/10](https://github.com/i2mint/wads/discussions/10).

### wads.util.git(command='status', work_tree='.', git_dir=None)

Launch git commands.

git runs with a list of arguments and no shell. A string is split by
[`split_command()`](_autosummary/wads.util.html.md#wads.util.split_command) (quote a Windows path, for its backslashes; an unclosed quote
raises `ValueError`); pass a list when an argument is a variable.

* **Parameters:**
  * **command** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`Sequence`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Sequence)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]) – git command (e.g. ‘status’, ‘branch’, ‘commit -m “blah”’, ‘push’, etc.),
    or the list of its arguments (e.g. `["commit", "-m", message]`)
  * **work_tree** – The work_tree directory (i.e. where the project is)
  * **git_dir** – The .git directory (usually, and by default, will be taken to be “{work_tree}/.git/”
* **Returns:**
  What ever the command line returns (decoded to string)

### wads.util.highlight(string, effect='\\x1b[7m', beg_mark='[[', end_mark=']]', end_effect='\\x1b[0m')

Interprets a string’s highlight markers to be able to make highlights in the string.

This is meant for very simple situations. A more powerful and fast function could be made by
using regular expressions and a map to map “codes” to “effects”.

Try this:

```pycon
>>> print(highlight("This is [[the section]] that is [[highlighted]]."))
```

Above, “reverse” is used as the default effect.
But You can change that to bold blue ink on yellow background. That’s three effects:
1 (for bold), 34, for the blue foreground (ink), and 43 for the “yellow” (more like brown)
background (paper).

```pycon
>>> my_string = "This is [[the section]] that is [[highlighted]]."
>>> print(highlight(my_string, "\033[1;34;43m"))
```

033[whaaaa?!? Yeah… well, either you do it that has-no-life-outside-unicode way.
If so, Ansi help you!
See [this wiki section](https://en.wikipedia.org/wiki/ANSI_escape_code#SGR_parameters).
or [this tutorial](https://www.lihaoyi.com/post/BuildyourownCommandLinewithANSIescapecodes.html#rich-text).

If not, we’ve prepared a map between human language and effect codes in the form of the
`fc` variable of this module. It’s a dict (and if you have `py2store`, it’s a mapping containing
that dict and allowing you access through attributes too).

```pycon
>>> from wads.util import fc
>>> list(fc)[20:25]
['magenta', 'cyan', 'gray', 'dark_gray', 'dark_red']
```

* **Parameters:**
  * **string** – String with highlight formatting
  * **effect** – The effect to use for the highlighting (some unicode like “033[21m”)
  * **beg_mark** – String that marks the beginning of the highlight
  * **end_mark** – String that marks the end of the highlight
  * **end_effect** – The unicode to use to reset the effect
* **Returns:**

### wads.util.import_obj(module_name, obj_name)

Import an object from a specified module.

* **Parameters:**
  * **from** ([*str*](https://docs.python.org/3/builtins/stdtypes.html#str)) – The name of the module to import from.
  * **obj_name** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – The name of the object to import.
* **Returns:**
  The imported object.
* **Raises:**
  * [**ImportError**](https://docs.python.org/3/builtins/exceptions.html#ImportError) – If the module or object cannot be imported.
  * [**AttributeError**](https://docs.python.org/3/builtins/exceptions.html#AttributeError) – If the object does not exist in the module.

```pycon
>>> spec_finder = import_obj('importlib.util', 'find_spec')
>>> callable(spec_finder)
True
>>> spec_finder.__module__
'importlib.util'
```

### wads.util.mk_import_root_replacer(from_to_dict)

Make a function that does multiple import name replacements.

For a use case, see replace_import_names. This is just a helper function.

```pycon
>>> replace = mk_import_root_replacer({'foo': 'FOO', 'bar': 'BAR'})
>>>
>>> assert replace('from foo import BLAH') == 'from FOO import BLAH'
>>> assert replace('from foo.bar import BLAH') == 'from FOO.bar import BLAH'
>>> assert replace('import bar') == 'import BAR'
```

Partial matches are not replaced (that’s a good thing!):

```pycon
>>> assert replace('import barmitzvah as oy') == 'import barmitzvah as oy'
>>> assert replace('from foobar import hello') == 'from foobar import hello'
```

Yes, and it works with dotpaths:

```pycon
>>> replace = mk_import_root_replacer({'where.it.was': 'where.it.is.now'})
>>> replace('import where.it.was as here')
'import where.it.is.now as here'
```

* **Parameters:**
  **from_to_dict** – A dict of {to_find: to_replace_by,…} pairs
* **Returns:**
  A replacer function that you can apply to strings to carry out the replacements

### wads.util.mk_replacer_from_dict(from_to_dict)

Make a function that does multiple replacements (in a single pass).

```pycon
>>> r = mk_replacer_from_dict({'is': 'are', 'life': 'butterflies'})
>>> r("There is no life in the void.")
'There are no butterflies in the void.'
```

* **Parameters:**
  **from_to_dict** – A dict of {to_find: to_replace_by,…} pairs
* **Returns:**
  A replacer function that you can apply to strings to carry out the replacements

### wads.util.replace_import_names(source_store, from_to_dict, target_store=None, dryrun=True, verbose=True, replacer_factory=<function mk_import_root_replacer>, add_comment_at_the_end_of_lines_replaced=False)

Replace import names.

Use case: You’ve renamed something or moved some modules (remember UNIX? Same as move!) and have to go through
all your files and notebooks and replace those names.
Now, if you have a nice IDE, we suggest you use refactoring instead – as long as you have any uses in the scope.
But sometimes it’s not enough. You might have text/html documments, or jupyter notebooks, etc.
So you can use this instead.

Be warned though:

- You should look at the pattern that is used to match, and make sure it won’t create havoc.
- Backup your documents so you can revert!
- Print matches before you actually apply them all in bulk.
- Use at your own risk!

For examples, see the mk_import_root_replacer helper function.

* **Parameters:**
  * **source_store**
  * **from_to_dict** – A dict of {to_find: to_replace_by,…} pairs
  * **target_store** – The store
  * **dryrun**
  * **verbose**
  * **replacer_factory** – makes the replacer = replacer_factory(from_to_dict)
  * **add_comment_at_the_end_of_lines_replaced** – True/False or an actual string to add at the end of replaced lines
* **Returns:**

### wads.util.split_command(command, `*`, folder='.')

Split a command into arguments at its spaces, minding quotes and file patterns.

Quotes and backslashes work as in a shell. An unquoted pattern (`*`, `?`,
`[...]`) is replaced by the names it matches in `folder`, where a name that
starts with a dot needs a pattern that does too; one that matches nothing stays as
it is. A name that starts with `-` or `:` is given as `./name`, so that it is
not read as an option. On Windows patterns are left to the command, as cmd.exe does.
Nothing else is special: not `~`, `#`, `$NAME`, `&&`, `|` or `>`. So
`"\$"` keeps its backslash, which a shell drops there. A class (`[[:alpha:]]`) is
of ASCII characters; a bracket that holds a class badly written (`[[:x]`, or
`[a-[:digit:]]`) may match more than a shell’s. In a command that holds one of the
characters U+E000 to U+E007 patterns are left as they are.

```pycon
>>> split_command("commit -m 'all of *'")
['commit', '-m', 'all of *']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/wads.version_sync.html.md

# wads.version_sync

One version number for a Python package and its npm twin (i2mint/wads#210).

A repo that publishes the same code to PyPI and npm lists, in `pyproject.toml`,
the manifests that carry the Python version too:

```default
[tool.wads.ci.version]
sync = ["ts/package.json"]
```

Two things follow, both in uv-ci:

- **Release:** right after the publish job bumps `[project].version`, it writes
  that version into each listed manifest (and the `package-lock.json` beside
  it), so the bump commit carries all of them.
- **Check:** the setup job fails when a listed manifest’s version differs from
  `[project].version`, so a hand edit on one side shows up before a release.

And one in npm-ci: npm packs the commit that was pushed, which comes *before* the
bump commit of the Python release the same push cuts, so it would carry the
previous release’s number with newer code. [`npm_publish_refusal()`](_autosummary/wads.version_sync.html.md#wads.version_sync.npm_publish_refusal) refuses
that publish (see its docstring).

`package.json` (npm) and `Cargo.toml` (a crate that ships with the Python package, as a
maturin binding crate does) are supported. A Cargo manifest’s version is `[package].version`,
or `[workspace.package].version` when the crate inherits it; the `Cargo.lock` beside it,
or at the root of its workspace, follows (the crates that take the version: the manifest’s own, and the workspace members that inherit it), so
`cargo build --locked` still passes. A crate that has its own release line on crates.io
should not be listed. This module imports only the standard library (and `wads.ci_config`, which
does too), because the CI scripts load it by path from the wads checkout
(`wads/scripts/_checkout_import.py`).

### Module Attributes

| [`SYNCABLE_MANIFESTS`](_autosummary/wads.version_sync.html.md#wads.version_sync.SYNCABLE_MANIFESTS)   | Manifest file names `[tool.wads.ci.version].sync` may list.                        |
|-----------------------------------------------------------------------|------------------------------------------------------------------------------------|
| [`NPM_LOCKFILE`](_autosummary/wads.version_sync.html.md#wads.version_sync.NPM_LOCKFILE)         | The lockfile npm keeps beside a `package.json`; its own version fields follow.     |
| [`SEMVER`](_autosummary/wads.version_sync.html.md#wads.version_sync.SEMVER)               | A semver version, the only kind npm accepts (PEP 440 forms like `1.0rc1` are not). |

### Functions

| [`caller_workflow_path`](_autosummary/wads.version_sync.html.md#wads.version_sync.caller_workflow_path)(workflow_ref)              | The repo-relative workflow file in `github.workflow_ref`; `None` if there is none.   |
|--------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`cargo_version`](_autosummary/wads.version_sync.html.md#wads.version_sync.cargo_version)(text)                             | The version a `Cargo.toml`'s text declares (see `_cargo_version_line()`).            |
| [`check_versions_agree`](_autosummary/wads.version_sync.html.md#wads.version_sync.check_versions_agree)(repo_dir, pyproject_data)  | Raise `ValueError` naming every listed manifest whose version differs.               |
| [`npm_publish_refusal`](_autosummary/wads.version_sync.html.md#wads.version_sync.npm_publish_refusal)(pyproject_data, ...[, ...]) | Why npm-ci must not publish `package_dir` from this push, or `None` when it may.     |
| [`pypi_release_expected`](_autosummary/wads.version_sync.html.md#wads.version_sync.pypi_release_expected)(pyproject_data, subject)  | Whether uv-ci's publish job releases to PyPI for a push with this commit `subject`.  |
| [`set_cargo_version`](_autosummary/wads.version_sync.html.md#wads.version_sync.set_cargo_version)(path, version)                | Write `version` into a `Cargo.toml` (and into its `Cargo.lock`).                     |
| [`set_json_version`](_autosummary/wads.version_sync.html.md#wads.version_sync.set_json_version)(path, version)                 | Write `version` into one `package.json` or `package-lock.json`, as npm would.        |
| [`set_manifest_version`](_autosummary/wads.version_sync.html.md#wads.version_sync.set_manifest_version)(manifest, version)         | Write `version` into `manifest` and its lockfile (npm or Cargo).                     |
| [`static_project_version`](_autosummary/wads.version_sync.html.md#wads.version_sync.static_project_version)(pyproject_data)          | `[project].version`, which `sync` needs: CI bumps and copies that line.              |
| [`sync_files`](_autosummary/wads.version_sync.html.md#wads.version_sync.sync_files)(pyproject_data)                      | The manifests `[tool.wads.ci.version].sync` lists, validated.                        |
| [`sync_version`](_autosummary/wads.version_sync.html.md#wads.version_sync.sync_version)(repo_dir, files, version)          | Write `version` into every listed manifest under `repo_dir`.                         |
| [`version_mismatches`](_autosummary/wads.version_sync.html.md#wads.version_sync.version_mismatches)(repo_dir, pyproject_data)    | `(path, its version, [project].version)` for each listed manifest that differs.      |

### wads.version_sync.NPM_LOCKFILE *= 'package-lock.json'*

The lockfile npm keeps beside a `package.json`; its own version fields follow.

### wads.version_sync.SEMVER *= re.compile('^(0|[1-9]\\\\d\*)\\\\.(0|[1-9]\\\\d\*)\\\\.(0|[1-9]\\\\d\*)(?:-[0-9A-Za-z-]+(?:\\\\.[0-9A-Za-z-]+)\*)?(?:\\\\+[0-9A-Za-z-]+(?:\\\\.[0-9A-Za-z-]+)\*)?$')*

A semver version, the only kind npm accepts (PEP 440 forms like `1.0rc1` are not).

### wads.version_sync.SYNCABLE_MANIFESTS *= ('package.json', 'Cargo.toml')*

Manifest file names `[tool.wads.ci.version].sync` may list.

### wads.version_sync.caller_workflow_path(workflow_ref)

The repo-relative workflow file in `github.workflow_ref`; `None` if there is none.

In a reusable workflow, `github.workflow_ref` names the *caller’s* file
(`owner/repo/.github/workflows/npm-ci.yml@refs/heads/main`): the npm stub.

```pycon
>>> caller_workflow_path("i2mint/demo/.github/workflows/npm-ci.yml@refs/heads/main")
'.github/workflows/npm-ci.yml'
>>> caller_workflow_path("") is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.version_sync.cargo_version(text)

The version a `Cargo.toml`’s text declares (see `_cargo_version_line()`).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.version_sync.check_versions_agree(repo_dir, pyproject_data)

Raise `ValueError` naming every listed manifest whose version differs.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.version_sync.npm_publish_refusal(pyproject_data, package_dir, changed_files, subject, `*`, also_inside=())

Why npm-ci must not publish `package_dir` from this push, or `None` when it may.

It refuses only when all of these hold:

- `[tool.wads.ci.version].sync` lists a manifest inside `package_dir` (so
  its version comes from the Python release);
- this push also cuts a PyPI release ([`pypi_release_expected()`](_autosummary/wads.version_sync.html.md#wads.version_sync.pypi_release_expected)), whose
  bump commit comes after the commit npm packs;
- the push changes files outside `package_dir` (`changed_files`, repo
  relative). A push that changes only the npm package publishes the version
  the last Python release wrote. When the npm package is the repo root,
  every change counts as outside it. Files in `also_inside` (the npm stub’s
  own workflow file, which the Python stub’s paths filter ignores) count as
  inside.

```pycon
>>> data = {"project": {"version": "1.2.3"},
...         "tool": {"wads": {"ci": {"version": {"sync": ["ts/package.json"]}}}}}
>>> npm_publish_refusal(data, "ts", ["ts/src/a.ts"], "Release [publish-npm]") is None
True
>>> print(npm_publish_refusal(data, "ts", ["ts/src/a.ts", "pkg/b.py"], "Release [publish-npm]"))
This push also releases the Python package, so npm would get the previous release's number (1.2.3) with newer code: uv-ci writes the new number into ts/package.json in its bump commit, after this one. Publish npm from a commit that changes only ts/ (or carries the skip-publish marker '[skip publish]'). Changed outside ts/: pkg/b.py
>>> npm_publish_refusal(data, "ts", ["pkg/b.py"], "Release [publish-npm] [skip publish]") is None
True
>>> npm_publish_refusal({}, "ts", ["pkg/b.py"], "Release [publish-npm]") is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.version_sync.pypi_release_expected(pyproject_data, subject)

Whether uv-ci’s publish job releases to PyPI for a push with this commit `subject`.

Mirrors uv-ci’s gates (markers match the subject case-insensitively, like
GitHub’s `contains()`): the skip-ci and skip-publish markers suppress the
release; with `[tool.wads.ci.publish].enabled = false` only the publish
marker cuts one; in on-demand trigger mode only the deploy marker does, or
the run-ci marker when `run_ci_publishes` is on.

The repository’s visibility is not asked for: a missing `enabled` counts as a yes,
also where CI takes it for a no (`CIConfig.release`). Such a repository says
`enabled = false`.

```pycon
>>> pypi_release_expected({}, "Fix a typo")
True
>>> pypi_release_expected({}, "Fix a typo [Skip Publish]")
False
>>> off = {"tool": {"wads": {"ci": {"publish": {"enabled": False}}}}}
>>> pypi_release_expected(off, "Fix a typo"), pypi_release_expected(off, "Fix [publish]")
(False, True)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.version_sync.set_cargo_version(path, version)

Write `version` into a `Cargo.toml` (and into its `Cargo.lock`).

Returns the files written. Only the version line changes, in the file’s own layout.

```pycon
>>> import tempfile
>>> d = Path(tempfile.mkdtemp())
>>> _ = (d / "Cargo.toml").write_text('[package]\nname = "a"\nversion = "0.1.0"\n')
>>> _ = (d / "Cargo.lock").write_text('[[package]]\nname = "a"\nversion = "0.1.0"\n\n[[package]]\nname = "dep"\nversion = "0.1.0"\nsource = "registry+x"\n')
>>> [p.name for p in set_cargo_version(d / "Cargo.toml", "0.2.0")]
['Cargo.toml', 'Cargo.lock']
>>> (d / "Cargo.toml").read_text()
'[package]\nname = "a"\nversion = "0.2.0"\n'
>>> (d / "Cargo.lock").read_text().count('0.2.0'), (d / "Cargo.lock").read_text().count('0.1.0')
(1, 1)
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### wads.version_sync.set_json_version(path, version)

Write `version` into one `package.json` or `package-lock.json`, as npm would.

A lockfile carries the version twice: at the top and on its root package
(`packages[""]`); dependencies’ versions are left alone. Everything else in
the file, and its layout, is kept. Used by the release ([`set_manifest_version()`](_autosummary/wads.version_sync.html.md#wads.version_sync.set_manifest_version))
and by the git-commit action’s push-back conflict resolver.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### wads.version_sync.set_manifest_version(manifest, version)

Write `version` into `manifest` and its lockfile (npm or Cargo).

Returns the files written. Refuses a version npm would reject, before writing.

```pycon
>>> import tempfile
>>> d = Path(tempfile.mkdtemp())
>>> _ = (d / "package.json").write_text('{\n  "name": "x",\n  "version": "0.0.1"\n}\n')
>>> [p.name for p in set_manifest_version(d / "package.json", "0.0.2")]
['package.json']
>>> print((d / "package.json").read_text(), end="")
{
  "name": "x",
  "version": "0.0.2"
}
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### wads.version_sync.static_project_version(pyproject_data)

`[project].version`, which `sync` needs: CI bumps and copies that line.

```pycon
>>> static_project_version({"project": {"version": "1.2.3"}})
'1.2.3'
>>> static_project_version({"project": {"dynamic": ["version"]}})
Traceback (most recent call last):
  ...
ValueError: [tool.wads.ci.version].sync needs a static [project].version in pyproject.toml, and this project's version is dynamic. Make it static, or remove the sync key (and keep those versions by hand).
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.version_sync.sync_files(pyproject_data)

The manifests `[tool.wads.ci.version].sync` lists, validated.

```pycon
>>> sync_files({"tool": {"wads": {"ci": {"version": {"sync": ["ts/package.json"]}}}}})
['ts/package.json']
>>> sync_files({})
[]
>>> sync_files({"tool": {"wads": {"ci": {"version": {"sync": ["rust/core/setup.py"]}}}}})
Traceback (most recent call last):
  ...
ValueError: [tool.wads.ci.version].sync: 'rust/core/setup.py' is not one of ('package.json', 'Cargo.toml').
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.version_sync.sync_version(repo_dir, files, version)

Write `version` into every listed manifest under `repo_dir`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### wads.version_sync.version_mismatches(repo_dir, pyproject_data)

`(path, its version, [project].version)` for each listed manifest that differs.

A missing manifest counts as a mismatch (its version is `None`).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)]


# _autosummary/wads.workdirs.html.md

# wads.workdirs

Temporary work directories that record their owner, and a sweep for the ones left behind.

A tool that makes a big temporary directory (a venv, an install, a build) and removes it
in its own cleanup leaks the directory whenever it is killed before the cleanup runs: a
stopped background task, a session that ends mid-run. On a machine whose temp filesystem
is a small tmpfs those leftovers add up until a later run fails partway with
`No space left on device` (issue #159, `wads ci-local`).

[`make_workdir()`](_autosummary/wads.workdirs.html.md#wads.workdirs.make_workdir) creates the directory with an owner file holding the creating
process’s PID. [`sweep_stale_workdirs()`](_autosummary/wads.workdirs.html.md#wads.workdirs.sweep_stale_workdirs) removes directories with the same prefix that
are older than `min_age` seconds and whose owner is not running. A directory with no
owner file (made by an older version) is judged by age alone. Owner liveness is checked
with `os.kill(pid, 0)` on POSIX only; elsewhere age is the only test, because on
Windows `os.kill` with signal 0 terminates the process instead of probing it. On POSIX
the sweep also leaves alone directories another user owns: it could not remove them from
a shared `/tmp` anyway, and root should not age-sweep other users’ work.

[`room_shortfall()`](_autosummary/wads.workdirs.html.md#wads.workdirs.room_shortfall) says what a filesystem lacks (free bytes, and free inodes where
[`free_inodes()`](_autosummary/wads.workdirs.html.md#wads.workdirs.free_inodes) can report them) before a job needing that much room starts: a tmpfs
can run out of inodes with bytes to spare.

```pycon
>>> import tempfile
>>> root = tempfile.mkdtemp()
>>> d = make_workdir("demo-", root=root)
>>> import os; os.utime(d, (0, 0))  # make it old (a fresh mtime can lead the clock)
>>> sweep_stale_workdirs("demo-", root=root, min_age=60, is_alive=lambda pid: True)
[]
>>> sweep_stale_workdirs("demo-", root=root, min_age=60, is_alive=lambda pid: False) == [d]
True
>>> import shutil; shutil.rmtree(root)
```

### Module Attributes

| [`OWNER_FILE`](_autosummary/wads.workdirs.html.md#wads.workdirs.OWNER_FILE)     | Name of the file inside a work directory that holds its owner's PID.                                     |
|-----------------------------------------------------------------|----------------------------------------------------------------------------------------------------------|
| [`HOUR`](_autosummary/wads.workdirs.html.md#wads.workdirs.HOUR)           | Seconds in an hour.                                                                                      |
| [`DFLT_STALE_AGE`](_autosummary/wads.workdirs.html.md#wads.workdirs.DFLT_STALE_AGE) | A work directory younger than this (seconds) is never swept, whoever owns it.                            |
| [`BYTES_PER_GB`](_autosummary/wads.workdirs.html.md#wads.workdirs.BYTES_PER_GB)   | Bytes per GB, for the messages [`room_shortfall()`](_autosummary/wads.workdirs.html.md#wads.workdirs.room_shortfall) writes. |

### Functions

| [`free_inodes`](_autosummary/wads.workdirs.html.md#wads.workdirs.free_inodes)(path)                               | Inodes free to us on `path`'s filesystem; `None` where that is not reported.    |
|--------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| [`make_workdir`](_autosummary/wads.workdirs.html.md#wads.workdirs.make_workdir)(prefix, \*[, root])                | `tempfile.mkdtemp(prefix=prefix, dir=root)`, plus an owner file with our PID.   |
| [`pid_alive`](_autosummary/wads.workdirs.html.md#wads.workdirs.pid_alive)(pid)                                  | Whether process `pid` exists; `None` where that cannot be checked safely.       |
| [`room_shortfall`](_autosummary/wads.workdirs.html.md#wads.workdirs.room_shortfall)(path, \*, min_bytes, min_inodes) | What `path`'s filesystem lacks for a job needing that much room, or `None`.     |
| [`sweep_stale_workdirs`](_autosummary/wads.workdirs.html.md#wads.workdirs.sweep_stale_workdirs)(prefix, \*[, root, ...])   | Remove `<root>/<prefix>*` directories that are stale; return the removed paths. |

### wads.workdirs.BYTES_PER_GB *= 1000000000.0*

Bytes per GB, for the messages [`room_shortfall()`](_autosummary/wads.workdirs.html.md#wads.workdirs.room_shortfall) writes.

### wads.workdirs.DFLT_STALE_AGE *= 21600*

A work directory younger than this (seconds) is never swept, whoever owns it.

### wads.workdirs.HOUR *= 3600*

Seconds in an hour.

### wads.workdirs.OWNER_FILE *= '.owner-pid'*

Name of the file inside a work directory that holds its owner’s PID.

### wads.workdirs.free_inodes(path)

Inodes free to us on `path`’s filesystem; `None` where that is not reported.

`None` off POSIX (no `os.statvfs`) and on filesystems that do not track inodes
(`f_files == 0`: btrfs, an unlimited tmpfs).

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]

### wads.workdirs.make_workdir(prefix, `*`, root=None)

`tempfile.mkdtemp(prefix=prefix, dir=root)`, plus an owner file with our PID.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.workdirs.pid_alive(pid)

Whether process `pid` exists; `None` where that cannot be checked safely.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool)]

### wads.workdirs.room_shortfall(path, `*`, min_bytes, min_inodes)

What `path`’s filesystem lacks for a job needing that much room, or `None`.

Both bytes and inodes count: a tmpfs can run out of inodes with bytes to spare
(issue #159). Inodes are skipped where [`free_inodes()`](_autosummary/wads.workdirs.html.md#wads.workdirs.free_inodes) cannot report them.

```pycon
>>> import tempfile
>>> room_shortfall(tempfile.gettempdir(), min_bytes=0, min_inodes=0) is None
True
>>> room_shortfall(tempfile.gettempdir(), min_bytes=10**30, min_inodes=0)[:5]
'only '
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.workdirs.sweep_stale_workdirs(prefix, \*, root=None, min_age=21600, is_alive=<function pid_alive>)

Remove `<root>/<prefix>*` directories that are stale; return the removed paths.

Stale: owned by this user (POSIX), last modified at least `min_age` seconds ago, and
either no owner file or an owner that `is_alive` does not confirm running (`False`
or `None`). Symbolic links are never followed or removed. `root`
defaults to the system temp directory. Removal errors are ignored: a directory that
cannot be removed is not reported.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# ai-agents.html.md

# For AI agents

`wads` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `setup-py-project`

Use when the user wants to create a new Python project/package, name a project, set up a GitHub repo, or bootstrap a project from scratch. Triggers on requests like “help me set up a project”, “create a package”, “I need a name for…”, “new repo for…”.

```bash
gh skill install i2mint/wads setup-py-project --agent claude-code
```

Source: [`wads/data/skills/setup-py-project`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/setup-py-project) (bundled with the pip package).

### `wads-changelog`

Generate and maintain CHANGELOG.md for a wads-managed repo (one where CI auto-bumps the version and tags releases with bare version tags like 0.2.3) from git history. Diagnoses coverage (does a changelog exist, latest tag vs latest version covered, gap list), generates Keep-a-Changelog-style sections per version tag with CI noise filtered (bump commits, [skip ci] housekeeping, bare merges) and PR titles kept verbatim, and maintains the file idempotently: only inserts sections for missing versions, never rewrites hand-edits. Use for “generate a changelog”, “create CHANGELOG.md”, “update the changelog”, “is the changelog up to date”, “backfill the changelog”, “what changed in 0.2.3”, “release notes from git history”, “changelog is behind the releases”. Also trigger when wads-repo-doctor reports a missing/stale changelog. Does NOT add the [project.urls].Changelog link or polish PyPI metadata (wads-pypi-polish), and does NOT diagnose version-sync or CI problems (wads-ci-health).

```bash
gh skill install i2mint/wads wads-changelog --agent claude-code
```

Source: [`wads/data/skills/wads-changelog`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-changelog) (bundled with the pip package).

### `wads-ci-health`

Point-in-time CI health snapshot for a single wads-managed Python repo (one using the i2mint uv-ci stub or inline uv workflow). Checks five things and reports a checklist: is CI green, is ci.yml the current stub (and how it’s pinned), are the secrets wired correctly across the two layers, is the version in sync between pyproject/PyPI/git tags, and is docs publishing (Pages, Discussions) healthy. Use when the user asks “is CI green”, “check CI health”, “why didn’t it publish”, “is this repo’s CI up to date”, “are my CI secrets set up right”, “is PyPI in sync with pyproject”, “give me a CI snapshot”, or “health-check this repo’s CI”. Diagnosis only — fixes are delegated: format migration → wads-migrate, push-back/version-sync repair → wads-ci-fix, fleet/batch work → wads-ci-sweep, Pages repair → epythet-docs. Does NOT cover generic CI strategy or non-wads pipelines — use ci-advisor or ci-setup for those.

```bash
gh skill install i2mint/wads wads-ci-health --agent claude-code
```

Source: [`wads/data/skills/wads-ci-health`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-ci-health) (bundled with the pip package).

### `wads-docs-coverage`

Documentation coverage for a wads-managed Python repo: diagnose, align, complete. Measures docstring presence (every module, class, and function), executes the README’s code blocks to prove they still run, cross-checks README names and install lines against the live API, and detects signature↔docstring drift; then proposes removals for obsolete docs and writes missing Google-style docstrings (with doctests) and README sections. Use when the user says “audit the docs”, “docs coverage”, “what’s missing docstrings”, “write the missing docstrings”, “is the README up to date”, “check the README examples”, “the README mentions things that don’t exist”, or “docstring coverage report”. Also trigger after a refactor or rename that may have stranded docs, or when CI lint flags D1xx missing-docstring errors. Does NOT fix RST/Sphinx rendering mistakes (use wads-docstring-render), does NOT cover docs publishing, GitHub Pages, or 404s (use epythet-docs), and does NOT measure test coverage (use wads-test-coverage).

```bash
gh skill install i2mint/wads wads-docs-coverage --agent claude-code
```

Source: [`wads/data/skills/wads-docs-coverage`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-docs-coverage) (bundled with the pip package).

### `wads-docstring-render`

Find and fix docstrings that mis-render under epythet (Sphinx + RST + napoleon): single backticks showing as italics, doctests glued into paragraphs, literal “Returns:” or “:param” text, red asterisks from bare \*args, collapsed bullet lists, markdown fences, smartquote-corrupted code. Use for “fix my docstrings”, “the API docs render wrong”, “my doctest shows as plain text”, “why is this italic in the docs”, “red asterisks in the docs”, “Returns: shows literally on the page”, “audit docstring RST”, “make docstrings Sphinx-clean”, “the published module page looks mangled”. Also trigger after writing new docstrings or before a docs release. Does NOT cover docs publishing, GitHub Pages, or 404s (use epythet-docs), and does NOT measure docstring presence/coverage or README drift (use wads-docs-coverage).

```bash
gh skill install i2mint/wads wads-docstring-render --agent claude-code
```

Source: [`wads/data/skills/wads-docstring-render`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-docstring-render) (bundled with the pip package).

### `wads-import-time`

Audit and improve import time and import hygiene in a wads-managed Python repo. Measures `python -X importtime` (warm-cache, against the local checkout), ranks heavy modules and third-party offenders, verifies every module imports standalone (CI runs pytest –doctest-modules, which imports every module), cross-checks unguarded module-level imports of undeclared/extra-only packages, then makes imports lazy and clean (function-local imports, TYPE_CHECKING, PEP 562 module **getattr**, guarded optional deps). Use for “why is import so slow”, “speed up import”, “make imports lazy”, “audit imports”, “import hygiene check”, “this module breaks –doctest-modules”, “optional dependency breaks import”, “lighten the core install”. Also trigger when CI fails at collection with ImportError/ModuleNotFoundError before any test runs. Does NOT do full declared-vs-imported dependency drift (use the wads-deps CLI), measure test coverage (wads-test-coverage), or diagnose CI wiring (wads-ci-health).

```bash
gh skill install i2mint/wads wads-import-time --agent claude-code
```

Source: [`wads/data/skills/wads-import-time`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-import-time) (bundled with the pip package).

### `wads-migrate`

Use when migrating Python projects to modern wads setup (pyproject.toml + uv CI). Triggers on migration tasks, CI modernization, setup.cfg conversion, switching from pip to uv, or moving a repo from inline uv CI to the reusable-workflow stub.

```bash
gh skill install i2mint/wads wads-migrate --agent claude-code
```

Source: [`wads/data/skills/wads-migrate`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-migrate) (bundled with the pip package).

### `wads-pypi-polish`

Audit and improve a package’s pyproject.toml so its PyPI page looks professional, is discoverable in search, and signals quality. Use when the user wants to “polish pyproject.toml”, “make my PyPI page look professional”, “improve PyPI discoverability”, “add classifiers / keywords / project URLs”, “add badges”, “review my package metadata”, “why does my PyPI page look bare”, or prepare a package for publishing/release. Adds and validates description, readme, license (SPDX), requires-python, keywords, trove classifiers, and project.urls with PyPI-recognized labels; recommends README badges and quality signals (coverage, lint, typing). Does NOT change code, dependencies, or versions; CI/publishing state belongs to wads-ci-health, docs publishing (Pages/Sphinx) to epythet-docs.

```bash
gh skill install i2mint/wads wads-pypi-polish --agent claude-code
```

Source: [`wads/data/skills/wads-pypi-polish`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-pypi-polish) (bundled with the pip package).

### `wads-repo-doctor`

Full health diagnosis and improvement dispatch for a wads-managed Python repo (uv-ci stub, i2mint conventions). One read-only audit across every dimension — legacy packaging, CI generation and status, PyPI/pyproject version sync, PyPI metadata, tests, docstrings, docs publishing, GitHub metadata drift, type annotations/py.typed, import time, changelog, agent skills — then a prioritized health report and dispatch to specialist skills one dimension at a time. Use for “diagnose this repo”, “repo health check”, “what’s wrong with this repo”, “audit this package”, “doctor this repo”, “how healthy is this project”, “bring this repo up to standard”, “what should I improve here”. Also trigger when the user names a repo and wants a general improvement pass. Does NOT itself migrate, debug CI, write tests, or fix docstrings — it diagnoses, prioritizes, and routes to the owning specialist skills. Only GitHub metadata alignment is fixed inline.

```bash
gh skill install i2mint/wads wads-repo-doctor --agent claude-code
```

Source: [`wads/data/skills/wads-repo-doctor`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-repo-doctor) (bundled with the pip package).

### `wads-skillify`

The skills step of a wads repo-improvement pass: assess whether a repo warrants AI agent skills (baseline: a consumer + a dev skill) and dispatch the work. Layout, distribution, and spec compliance are DEFERRED to the canonical authority — the `skill-package-setup` skill in the `skill` package. Use when the user says “skillify this repo”, “does this repo need skills”, “set up skills for this project”, “where should skills live”, “restructure the skills layout”, “align/validate my skills”, “make skills gh-skill compatible”, or “why doesn’t Claude Code see this repo’s skills”. Also trigger as the skills step of a repo health pass (wads-repo-doctor). Does NOT author skill content (skill-build / skill-creator), write README docs (skill-docs), or fix content drift (skill-sync).

```bash
gh skill install i2mint/wads wads-skillify --agent claude-code
```

Source: [`wads/data/skills/wads-skillify`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-skillify) (bundled with the pip package).

### `wads-test-coverage`

Diagnose and close test-coverage gaps in a wads-managed Python repo (pytest + doctests + uv CI). Measures coverage exactly as CI does (doctests included), adds branch coverage and per-test contexts, buckets every public function/class as untested / doctest-only / test-covered, then writes the missing tests. Use for “what’s untested”, “check test coverage”, “coverage gaps”, “which functions have no tests”, “is this only covered by doctests”, “improve coverage”, “raise coverage”, “write tests for the uncovered parts”, “add tests for this module”. Also trigger when CI coverage numbers look wrong or a doctest-heavy package looks untested. Does NOT analyze failing-test output (pipe pytest output to the wads-test-analyze CLI), measure docstring presence (wads-docs-coverage), or check CI workflow health (wads-ci-health).

```bash
gh skill install i2mint/wads wads-test-coverage --agent claude-code
```

Source: [`wads/data/skills/wads-test-coverage`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-test-coverage) (bundled with the pip package).

### `wads-type-coverage`

Type-annotation coverage for a wads-managed Python repo: diagnose, complete, decide py.typed. Measures public-API type completeness with pyright –verifytypes (per-symbol score), produces an agent-actionable missing-annotation work list (ruff ANN rules, JSON), checks whether py.typed exists and actually ships in the wheel, then writes the missing annotations duck-typing-first (collections.abc, Protocol) and advises when adding py.typed is justified. Use for “type coverage”, “how typed is this package”, “add type annotations”, “annotate the public API”, “should I add py.typed”, “is this package typed”, “type completeness score”, “make this PEP 561 compliant”, “mypy strict cleanup”. Also trigger when downstream users report missing-stub or Unknown-type complaints about the package. Does NOT set the Typing :: Typed classifier or other PyPI metadata (wads-pypi-polish), measure test or docstring coverage (wads-test-coverage / wads-docs-coverage), or fix import-time slowness found along the way (wads-import-time).

```bash
gh skill install i2mint/wads wads-type-coverage --agent claude-code
```

Source: [`wads/data/skills/wads-type-coverage`](https://github.com/i2mint/wads/tree/HEAD/wads/data/skills/wads-type-coverage) (bundled with the pip package).

### `wads-dev-workflow`

How to change the wads package itself (i2mint/wads) safely: install the right extras, run the test suite exactly the way CI does (package doctests included, on Python 3.10/3.11/3.12), regenerate the populate goldens after an intended output change, exercise the git-commit push-back script, and keep the reusable workflow, actions, stub template and secrets superset in sync. Use when editing wads source, actions/\*, .github/workflows/uv-ci.yml, wads/data templates or the shipped skills, when a wads test fails, when “regenerate the goldens”, “run wads tests like CI”, or “is this wads change safe to merge” comes up. Every merge to master publishes wads to PyPI and goes live for every repo whose stub floats on @master. Not for USING wads in another repo (see wads-migrate, wads-ci-health, setup-py-project).

```bash
gh skill install i2mint/wads wads-dev-workflow --agent claude-code
```

Source: [`skills/wads-dev-workflow`](https://github.com/i2mint/wads/tree/HEAD/skills/wads-dev-workflow).

The bundled skills are also on disk after `pip install wads`, under the package’s `data/skills/` directory; link them into an agent without network access with `skill link-skills <that directory>`.

## Instruction files

Files agents read before working in this repository.

- [`.claude/CLAUDE.md`](https://github.com/i2mint/wads/tree/HEAD/.claude/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://i2mint.github.io/wads/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`wads.md`](https://i2mint.github.io/wads/wads.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://i2mint.github.io/wads/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)


# about-this-build.html.md

# About this build

This documentation was built on **2026-12-28 04:20 UTC** from commit f5fd77a on branch master, for **wads 0.2.153** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.153) is behind the latest release on PyPI (0.2.154): `pip install wads` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | f5fd77a6d882ccf89937f78ff680891f808d53d5 |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 52222639336                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | f5fd77a6d882ccf89937f78ff680891f808d53d5 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                           |
|---------------|---------------------------|
| theme         | auto (Sphinx theme furo)  |
| accent        | #00648f                   |
| api_generator | autosummary               |
| ignore        | tests/, scrap/, examples/ |
| agent_outputs | true                      |
| aggregates    | md                        |
| ai_artifacts  | true                      |

## Package on PyPI

Latest release: 0.2.154, newer than the documented version (0.2.153).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout f5fd77a6d882ccf89937f78ff680891f808d53d5
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).


