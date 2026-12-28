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

**Which merges does a release contain?** The publish job builds the commit its run checked out. When other PRs merged while it ran, its `**CI** ... Updated version to X` commit is replayed onto the newer branch tip and its subject says so: `... Updated version to X (built from <sha>) [skip ci]`. The tag is on that bump commit as it was before the replay, whose parent is the built commit (when a change to `.github/workflows/` landed meanwhile, GitHub refuses that commit, so the tag is on the built commit itself, whose files still name the previous version, with a warning in the run); do not read “the first bump commit after a merge in `git log`” as the first release containing it. The authoritative answer is `git tag --contains <commit> --sort=v:refname | head -1`.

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
