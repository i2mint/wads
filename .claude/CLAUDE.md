# wads - Python Packaging & CI/CD Tools

## What This Project Does

Wads automates Python project setup, packaging, CI/CD, and migration. It provides:

1. **`populate`** - Create new Python projects with modern tooling (pyproject.toml + Hatchling)
2. **`pack`** - Build and publish packages to PyPI
3. **`wads-migrate`** - Migrate legacy projects (setup.cfg → pyproject.toml, old CI → new CI)
4. **CI Actions** - Reusable GitHub Actions in `actions/` directory
5. **AI Agents** - Diagnostic tools (`wads-ci-debug`, `wads-deps`, `wads-test-analyze`)

## Architecture: pyproject.toml as Single Source of Truth

The core design principle: **all project configuration lives in `pyproject.toml`**. The default CI is a small stub (`.github/workflows/ci.yml`) that calls the reusable workflow `i2mint/wads/.github/workflows/uv-ci.yml@master`, which reads configuration from `pyproject.toml` via the `read-ci-config` action — so projects don't hardcode settings in workflow files. (`github_ci_publish_2025.yml` is the legacy template; `github_ci_uv.yml` is the inline escape valve.)

### Key Configuration Sections

| Section | Purpose |
|---------|---------|
| `[project]` | Standard Python project metadata |
| `[tool.wads.ci.install]` | `extras` — package extras CI installs (`.[extras]`); empty = core deps only |
| `[tool.wads.ci.testing]` | Python versions, pytest args, coverage, Windows testing, `job_timeout_minutes` (validation jobs' `timeout-minutes`, default 60), `package_doctests` (default false; true = the package dir joins what pytest collects, `-o testpaths=...`, #56) and `test_timeout_seconds` (`-p timeout --timeout=N`; unset: with `package_doctests` the repo's own limit, else 300; without it none; `-p timeout` is what makes `run-tests-uv` install the plugin), both added by `CIConfig.pytest_args`, so they travel in the `pytest-args` output, `[[pinned]]` (extra validation-matrix leg per entry via `include` (`pinned-runs` output): project + `requirements` in one resolve, `uv pip check`, own `pytest_args`/`python_version`; gates publish; invalid entry fails setup; no pins = unchanged legs and check names) |
| `[tool.wads.ci.commands]` | Pre-test, test, post-test, lint, format commands |
| `[tool.wads.ci.env]` | Environment variables (required, test, extra, defaults) |
| `[tool.wads.ci.quality]` | Ruff/Black/Mypy settings |
| `[tool.wads.ci.build]` | sdist/wheel build settings; `native` (maturin wheel path, auto-detected from `build-backend = "maturin"`; `wads/native_build.py`, jobs `native-version` / `native-wheels` / `publish-native` of `native-release.yml`; `publish_crates = [...]` (+ `crates_dir`) adds `crates-dry-run` + `publish-crates` (action `publish-crates`, secret `CARGO_REGISTRY_TOKEN`, skips versions already on crates.io) ahead of `native-release` (#211), actions `setup-rust` / `rust-checks` (fmt, clippy, test, and `cargo deny check` when the workspace has a `deny.toml`, pinned prebuilt cargo-deny; #223; `populate --native maturin` writes one) / `build-native-wheel`, self-test `native-selftest.yml` on a fresh `populate --native maturin` scaffold); `populate --native maturin` scaffolds that layout (`NATIVE_PROFILES` + `apply_native` in `wads/profiles.py`, templates in `wads/data/native/`, tested in `test_populate_native.py`) |
| `[tool.wads.ci.version]` | `sync = ["ts/package.json", "rust/Cargo.toml"]` (#210): the publish bump writes the release version into each listed manifest (npm: + lockfile; Cargo: `[package]`/`[workspace.package]` version + `Cargo.lock` path crates), setup fails when they disagree; `wads/version_sync.py` |
| `[[tool.wads.ci.packages]]` | Native (maturin) subpackages in subdirectories of a repo whose root is pure Python (#220): `dir`, `release` (`on-change` default \| `always`), `tag_prefix` (default `<name>-v`); a package already on PyPI needs its last release tagged first, else `sub-plan` refuses (#256); a tagged one steps over a version already on PyPI; each has its own pyproject (`wads/subpackages.py`); job `subpackage-release` holds one queue for all of them (#306) and calls `subpackage-release.yml`: `sub-plan` → `sub-wheels` → `sub-publish`, tags `<tag_prefix><version>`, wheel artifacts `subwheels-*` |
| `[tool.wads.ci.publish]` | PyPI publishing settings. A missing `enabled` (the template writes none) is a yes in a public repository only (`CIConfig.release`), and `publish_marker` works there only (`release_marker`); `read_ci_config.py` and `wads ci-local --publish` apply it, and the upload actions (`pypi-publish-uv`, `pypi-upload`, `publish-crates`) call the action `may-release` (`wads/scripts/may_release.py`), which asks GitHub again right before the upload |
| `[tool.wads.ci.trigger]` | `mode = "auto"` (default) or `"on-demand"`: nothing runs unless the commit subject has `run_ci_marker` (default `[run ci]`: validate, and also deploy while `run_ci_publishes = true`, the default) or `deploy_marker` (default `[run deploy]`: validate then publish/Pages), or the run is a `workflow_dispatch` (`level` input `config`\|`validate`\|`deploy`; `config`, the default, follows `run_ci_publishes`). `run_ci_publishes = false` makes `[run ci]` validate only. The level is decided by the setup job's "Decide trigger level" step (`validate`/`deploy` outputs). Stub rendering + the `ci-on-demand` flip live in `wads/ci_trigger.py`; `wads ci-local` (`wads/ci_local.py`) runs the same config locally |
| user preference `[new_private_repo_ci]` (not pyproject) | owner = `"auto"` (default) \| `"on-demand"` \| `"runner:LABEL"`, `"*"` for any other owner: how CI runs in the private repositories `setup_project` creates (`wads/private_repo_ci.py`). a runner from the preferences is first put to the user's `private_repo_ci_runner_check` command, if one is named at the top level: anything but exit 0 leaves on-demand (`way_if_runner_ready`). `runner:` writes the inline template instead of the stub (GitHub gives a called workflow the caller's runners only when both have one owner) and sets the repository variable `CI_RUNS_ON`, which that template's Linux jobs follow **in private repositories only** |
| `[tool.wads.ci.docs]` | Documentation generation (epythet). The Pages site is public, so outside a public repository `enabled` is not enough: only `public_site = true` publishes there (`CIConfig.docs_site`, applied to the `docs-enabled` output by `read_ci_config.py`; `wads/repo_visibility.py` reads the visibility live, else from the event of a first attempt, and unknown counts as private; #338). A job that writes a Pages branch must read `docs-enabled` and ask again right before it pushes (`test_docs_site_visibility.py`); actions that push a site themselves ask with the action `may-publish-docs` (`wads/scripts/may_publish_docs.py`) |
| `[tool.wads.ci.metrics]` | Code metrics tracking (umpyre) |
| `[tool.wads.ops.*]` | System/OS-level dependencies (ffmpeg, ODBC, etc.); an install may name a recipe, e.g. `install.linux = "wads:static-ffmpeg"` (`INSTALL_RECIPES` in `install_system_deps.py`) |

## Project Structure

```
wads/
├── actions/              # Reusable GitHub Actions (composite actions)
│   ├── read-ci-config/   # Read [tool.wads.ci] from pyproject.toml
│   ├── install-system-deps/  # Install [tool.wads.ops.*] dependencies
│   ├── install-deps/     # Install Python dependencies
│   ├── run-tests/        # Run pytest with coverage
│   ├── ruff-format/      # Code formatting
│   ├── ruff-lint/        # Code linting
│   ├── build-dist/       # Build wheel/sdist
│   ├── pypi-upload/      # Upload to PyPI
│   ├── git-commit/       # Auto-commit (SSH)
│   └── git-tag/          # Create git tags
├── wads/                 # Main Python package
│   ├── populate.py       # Project creation (`populate` CLI; `--frontend` profiles)
│   ├── pack.py           # Package publishing (`pack` CLI)
│   ├── migration.py      # Migration tools (`wads-migrate` CLI)
│   ├── templating.py     # ★ Declarative engine: TemplateSource (dict/fs/github)
│   │                     #   + Jinja2 (<< >> delimiters) + Artifact/generate()
│   ├── profiles.py       # Frontend profile registry (js/ts/ts-monorepo) + apply_frontend
│   ├── ci_config.py      # CIConfig class - reads pyproject.toml CI config
│   ├── npm_config.py     # NpmCIConfig - reads package.json wads.ci block
│   ├── install_system_deps.py  # System dependency installer
│   ├── toml_util.py      # TOML read/write helpers
│   ├── util.py           # Git, logging, path utilities
│   ├── data/             # Templates
│   │   ├── pyproject_toml_tpl.toml       # Default pyproject.toml template
│   │   ├── github_ci_uv_stub.yml         # ★ SSOT stub (default for new projects) —
│   │   │                                 #   5 lines, calls the reusable workflow
│   │   ├── github_ci_uv.yml              # Inline uv workflow (escape valve / source
│   │   │                                 #   of truth that the reusable workflow mirrors)
│   │   ├── github_ci_npm_stub.yml        # Frontend CI stub (populate --frontend)
│   │   ├── package_json_tpl.json         # js package.json template w/ wads.ci block
│   │   ├── package_json_ts_tpl.json      # ts package.json (tsup build, vitest)
│   │   ├── tsconfig_tpl.json / ts_index_tpl.ts  # ts single-package scaffold
│   │   ├── *_monorepo_*_tpl / pnpm_workspace_tpl.yaml / turbo_tpl.json  # ts-monorepo
│   │   ├── github_ci_publish_2025.yml    # Legacy 2025 CI workflow template
│   │   └── (other templates)
│   ├── agents/           # AI diagnostic agents
│   ├── scripts/          # CI helper scripts
│   └── tests/            # Test suite
├── pyproject.toml        # Wads's own config
└── README.md
```

## How Default Setup Works

### Template Flow

1. **`populate my-project`** reads the template at `wads/data/pyproject_toml_tpl.toml`
2. Loads it as TOML, merges user-provided values (name, description, author, license, etc.)
3. Writes the resulting `pyproject.toml` with Hatchling build system
4. Renders `wads/data/github_ci_uv_stub.yml` → `.github/workflows/ci.yml` (5-line stub
   that calls the reusable workflow in `i2mint/wads/.github/workflows/uv-ci.yml@master`),
   switching its secrets block to the named transport (see "Secrets" below).
   For repos that need to customize CI beyond `[tool.wads.ci.*]`, drop the stub and
   copy `wads/data/github_ci_uv.yml` inline instead.
5. Creates README.md, LICENSE, .gitignore, .gitattributes, .editorconfig, package dir

### Reusable workflow (SSOT)

Since wads 0.1.82, new projects ship a 5-line `ci.yml` stub that calls the
**reusable workflow** hosted at `i2mint/wads/.github/workflows/uv-ci.yml`. Bug
fixes and improvements to the workflow land in one place and propagate to every
consumer on their next CI run — no per-repo edit, no `wads-migrate` sweep.

| Tradeoff | Pin strategy |
|---|---|
| Float with wads (default) | `@master` — convenient; bad wads merge breaks CI everywhere on next run, but never reaches PyPI (publish is gated on workflow success) |
| Freeze | `@0.2.15` (or any later tag; no `v` prefix) — set via `wads-migrate ci-to-stub --pin @0.2.15`; freezes the workflow, **not the actions it calls** (see below). A named-transport stub (the default) works with any tag whose uv-ci.yml declares every name it passes (the superset only grows); a JSON-transport stub needs a tag whose uv-ci.yml declares `WADS_CI_SECRETS_JSON` (releases after 0.2.14) |

**A pin freezes the job graph, not the actions.** The pinned `uv-ci.yml` still calls `i2mint/wads/actions/*@master`, `i2mint/isee/actions/bump-version-number@master`, `i2mint/umpyre/actions/track-metrics@master`, `i2mint/epythet/actions/publish-github-pages@master`, and `uvx --from wads` (latest release); wads' own actions call others at `@master` too (`bump-version-number` → `isee/actions/install-packages@master`). So action fixes and regressions still reach a pinned repo. Pinning wads' own actions in the release tag needs a workflows-scoped token, since `GITHUB_TOKEN` cannot push a commit that edits workflows (i2mint/wads#170, decision in i2mint/wads#187).

The "CI failure ≠ broken release" property is what makes `@master` safe by
default: a botched wads update blocks publication of all downstream packages
until the wads fix lands, but never causes a broken artifact to ship. Repos that
require absolutely-no-CI-downtime can pin.

**Escape valve.** If a repo needs to customize the workflow itself (rare —
most customization belongs in `[tool.wads.ci.*]`), it can replace the stub with
a copy of `wads/data/github_ci_uv.yml` inline. The repo then owns CI updates
manually, except the native and subpackage releases, which it calls at `@master`. Convert back to stub later with `wads-migrate ci-to-stub`.

### Secrets / CI env vars — two layers (issues #45, #63)

A reusable workflow's secret *interface* (`on.workflow_call.secrets`) must be
static YAML and `secrets: inherit` is unreliable cross-owner, so secrets are
handled in two decoupled layers:

1. **Transport** — the stub template is named, and every stub wads *writes*
   (`populate`, and every re-render: `ci-to-stub`, `ci-on-demand`,
   `fleet-stub`) passes secrets **by name**: `PYPI_PASSWORD` plus the backing
   secret of each `[tool.wads.ci.env]` var, and `CARGO_REGISTRY_TOKEN` where
   `publish_crates` is set (`wads.ci_secrets.stub_with_transport`
   rewrites a stub's secrets region either way). Names must be in the additive
   superset (`wads.ci_secrets.DEFAULT_CI_SECRETS`, declared in
   `uv-ci.yml`; a test in `test_ci_secrets.py` pins the YAML to
   `WORKFLOW_CALL_SECRETS` = JSON secret + superset), or the workflow is
   unstartable (issue #63), so the CLIs warn loudly on out-of-superset names.
   The **opt-in** JSON transport (`--transport json`) passes ONE secret,
   `WADS_CI_SECRETS_JSON: ${{ toJSON(toJSON(secrets)) }}` — the whole secrets
   context, double-encoded so the value is single-line (a multiline secret is
   masked per line). Any name works, but GitHub's malicious-workflow scanner
   holds its runs (`action_required`, zero jobs, no log; issues #74, #88,
   #101 — new repos first, then an existing one), which is why it is not the
   default. A re-render with no `--transport` converts a JSON stub to named,
   with one exception: when a named stub would pass a name outside the superset (so it could never start), the JSON transport is used instead, with a note on stderr.
2. **Env-assignment** — *which* values become job env vars (and which are
   required) is driven entirely by `[tool.wads.ci.env]` (`required_envvars`,
   `test_envvars`, `extra_envvars`, `defaults`, and `secret_aliases` for
   ENV_VAR≠SECRET_NAME). The `export-ci-env` action runs
   `wads/scripts/export_ci_env.py` from its own checkout with `python -I -S`
   (stdlib only; nothing is pip-installed in that step), reads these via `read-ci-config` outputs plus `toJSON(secrets)` /
   `toJSON(vars)`, resolves each declared name **secrets-first then repo
   variables** (the `vars` context resolves to the caller's repo in a reusable
   workflow — the right home for non-sensitive values like a test level),
   re-masks blob-sourced values with `::add-mask::`, writes exactly the
   declared vars to `$GITHUB_ENV`, and **fails fast** on a missing required
   value. An undeclared secret is never written to the environment — so no
   over-assignment, and no silent under-coverage. The publish job resolves
   `PYPI_PASSWORD` through the same step (`always-required` input) so either
   transport feeds it.

To use a secret: `wads-secrets add VAR_NAME [SECRET_NAME]` updates pyproject
(and, on named-transport stubs, the stub's pass-through) and can `gh secret set`
the value. For non-sensitive values use `wads-secrets add NAME --variable`
(repo variable; no transport, no masking) or put a literal in
`[tool.wads.ci.env].defaults`.

### CI Workflow Flow (uv-ci.yml — the reusable workflow)

The CI workflow has 4-5 jobs:

1. **setup** - Reads `[tool.wads.ci]` config (incl. `[tool.wads.ci.env]`), exports as outputs
2. **validation** - Matrix testing across python_versions:
   - Install system deps → Install Python deps → **export-ci-env** (write declared secrets to `$GITHUB_ENV`, fail on missing required) → Ruff format → Ruff lint → Pytest → Metrics
3. **windows-validation** (optional) - Same tests on Windows, `continue-on-error: true` (never blocks publish)
4. **publish** - Runs **only on the repo's default branch**, **only if `validation` succeeded** (the Linux matrix; the `if:` has no `!cancelled()`/`always()` escape hatch), not `[skip ci]`, and publishing enabled. Format → Bump version → Build → PyPI upload → Commit → Tag (push-back via `GITHUB_TOKEN`; the tag names the built bump commit even when the push had to replay it onto a moved branch, #161; its parent when GitHub refuses that commit because a workflow change landed meanwhile, #330)
5. **github-pages** (optional) - Publish docs via epythet (also default-branch-gated)
6. **native path** (maturin packages only, gated on setup's `native` output): Rust checks inside `validation`; on release the `native-release` job, which holds the publish queue (#200) and calls `native-release.yml`: `native-version` → `native-wheels` (matrix) → `publish-native` (the publish steps written out, pinned equal by `test_native_build.py`; sdist + downloaded wheels instead of `uv build`); `publish` carries `native != 'true'`

### Migration Flow

To migrate a legacy project:

1. Run `wads-migrate setup-to-pyproject setup.cfg -o pyproject.toml` (or use Python API)
2. Manually review and add `[tool.wads.ci]` section (use template as reference)
3. Replace `.github/workflows/ci.yml` with the 2025 template
4. Remove `setup.cfg` and `setup.py` (keep as backup if needed)
5. Verify with `pytest` and a push to a non-main branch

## Key Conventions

- **Build backend**: Hatchling (not setuptools)
- **Python version**: `>=3.10` default
- **Test matrix**: `["3.10", "3.12"]` default
- **Linting**: Ruff (replaces pylint, black, isort)
- **CI actions**: All from `i2mint/wads/actions/*@master`
- **Version bumping**: `i2mint/isee/actions/bump-version-number@master`
- **Docs**: epythet (GitHub Pages)
- **Metrics**: umpyre

### Declarative templating (since the #32 refactor)

- **Engine**: `wads/templating.py`. A *template source* is any `Mapping[str,str]`
  of relative-path → content (a `dict`, `FilesystemTemplateSource`, or
  `GithubTemplateSource`). Rendering is Jinja2 with **`<< >>` delimiters** (so
  templates don't collide with GitHub Actions `${{ }}` or shell `${}`).
  `Artifact` + `generate()` apply a declarative manifest with overwrite/skip
  semantics. `populate`'s static-file generation is driven by this engine.
- **Profiles/overlays**: `wads/profiles.py`. The default `populate` produces the
  python-lib profile (output unchanged — pinned by characterization tests in
  `wads/tests/test_populate_characterization.py`). The **frontend profile
  registry** (`FRONTEND_PROFILES` + `apply_frontend`) adds an opt-in JS/TS
  component per selected profile; see the section below.
- **Dependency extras**: light core (`jinja2`, `pyyaml`, `packaging`, `argh`,
  `tomli`/`-w`) for config-reading + templating; `wads[create]` adds the heavy
  creation/publish toolchain (`requests`, `build`, `wheel`, `ruamel.yaml`).
  `wads[all]` = create + docs. The light/`create` boundary is locked by
  `wads/tests/test_light_install.py`.

### Frontend profiles (opt-in, `populate --frontend <profile>[,<profile>]`)

A small **registry of language/toolchain profiles** (issue #39) over the
templating engine. Each profile = a `default_subdir`, a
`default_package_manager`, and an `artifacts(context) -> [Artifact]` builder,
registered in `FRONTEND_PROFILES` (extend via `register_frontend_profile`).
`apply_frontend(profile=..., ...)` applies one component; `populate --frontend`
applies a comma-separated list. `--with-npm` is a back-compat alias for
`--frontend js`.

Built-in profiles:

- **`js`** — the original #32 overlay. Back-compat anchor: `js`-alone output is
  **byte-identical** to pre-#39 (golden-pinned in
  `wads/tests/data/golden/frontend_js/`), plus, since #215, a copy of the root
  `LICENSE` in `js/` when the repo has one and, since #209, the shared-input
  watch paths (`fixtures/**`, `rust/**` when present) in its npm stub. Subdir `js/`, single-package
  `npm-ci.yml`.
- **`ts`** — single-package TypeScript: `tsconfig.json` + `src/index.ts`, tsup
  build + vitest, same `wads.ci` block + publish model. Subdir `ts/`.
- **`ts-package`** (#225) — a repo that is *only* a TypeScript package, at its root
  (`subdir "."`, `package-dir: .`, no path filter in the stub; Node >= 22, CI on 22/24,
  vitest 5). It is also a repo kind (`populate.FRONTEND_ONLY_KINDS`, #232):
  `populate -p ts-package` (or `-f ts-package`) writes no `pyproject.toml`, Python
  package or Python CI (just LICENSE, README, `.gitignore` and the `ts` files at the
  root). `FrontendProfile.context_defaults` carries its Node/vitest settings; the `ts`
  template itself keeps Node 20 and vitest `^3`.
- **`ts-monorepo`** — pnpm workspaces + turbo: workspace-root `package.json`
  (private), `pnpm-workspace.yaml`, `turbo.json`, `tsconfig.base.json`, and an
  example `packages/core` package. Calls the **monorepo** reusable workflow.

Shared model (mirrors the Python side): config lives in `<subdir>/package.json`
under a namespaced `"wads"` key (`wads.ci.*`); a path-filtered stub
(`wads/data/github_ci_npm_stub.yml`) calls a **reusable workflow**:

- single-package → `i2mint/wads/.github/workflows/npm-ci.yml` (npm by default;
  **pnpm** when `wads.ci.packageManager == "pnpm"` OR a `pnpm-lock.yaml` is
  present — conditional `pnpm/action-setup`, version from the package's
  `packageManager` field; lint/test/build + `npm publish` unchanged);
- monorepo → `i2mint/wads/.github/workflows/npm-ci-monorepo.yml` (pnpm + turbo;
  `setup` discovers workspace packages, `validate` runs turbo across them
  matrixed over node, `publish` iterates packages with a per-package
  version-exists guard).

**Validate always; publish opt-in**: publishes only when
`wads.ci.publish.enabled` is true AND the commit message contains `[publish-npm]`
(distinct from the Python publish trigger). Where it is enabled, the setup job of both workflows warns when a package's `repository` does not name the GitHub repository (`test_npm_repository_warning.py`). OIDC trusted publishing + provenance
by default; version-exists guard; no auto-bump.

**No collision**: the `js` component keeps the bare `npm-ci.yml`; every other
component gets `npm-ci-<subdir>.yml`, each path-filtered to its own subdir, so a
project can declare several components (e.g. `js` + `ts`) safely.

`NpmCIConfig` (`wads/npm_config.py`) is the Python-side reader of the `wads.ci`
block (`package_manager` property; `SUPPORTED_PACKAGE_MANAGERS`).

## CLI Reference

```bash
# Create a new project
populate my-project --root-url https://github.com/user/my-project

# Create a project that also has frontend components with opt-in NPM publishing
populate my-project --root-url https://github.com/user/my-project --frontend ts
populate my-project --root-url https://github.com/user/my-project --frontend js,ts
# (--with-npm is a back-compat alias for --frontend js)

# Build and publish
pack go .

# Migrate setup.cfg → pyproject.toml
wads-migrate setup-to-pyproject setup.cfg

# Migrate old CI → new CI
wads-migrate ci-old-to-new .github/workflows/ci.yml

# Configure a CI secret (declare in pyproject + pass in ci.yml + gh secret set)
wads-secrets add OPENAI_API_KEY                  # var == secret name
wads-secrets add HF_TOKEN HF_WRITE_TOKEN          # env var <- aliased secret
wads-secrets add DB_URL --kind required           # fail CI if unset
wads-secrets add OPENAI_API_KEY --no-github       # edit files only
pass show openai | wads-secrets add OPENAI_API_KEY --value -   # value from stdin
wads-secrets list                                 # show configured env vars
wads-secrets superset                             # names the stub may pass

# On-demand CI: nothing runs unless the commit subject has "[run ci]" (or workflow_dispatch)
wads-migrate ci-on-demand --dry-run               # diff: trigger + python 3.12 + no Windows + stub
wads-migrate ci-on-demand --commit                # apply and commit (idempotent), then git push
wads ci-local                                     # lint, tests, npm components' validate, build from [tool.wads.ci]
wads ci-local --publish                           # + bump, upload, commit, tag, push (refuses dirty/off-default)

# npm: what needs the account owner, for many packages in one go (wads/npm_sitting.py; plan = TOML)
wads npm-sitting plan.toml --dry-run              # then without --dry-run; --check once the releases should be out

# Debug CI failures
wads-ci-debug myorg/myrepo --fix

# Analyze dependencies
wads-deps scan .

# Analyze test failures
wads-test-analyze results.xml
```

## Testing

```bash
uv pip install -e ".[create,docs,skills,test]"   # the suite needs the create extra
python -m pytest --doctest-modules --ignore=examples --ignore=scrap
```

That is CI's exact command. With no path, `testpaths = ["wads"]` collects the tests in `wads/tests/` (not a top-level `tests/`) plus every package doctest; the root `conftest.py` keeps the `wads/data` templates out. CI passes `-o doctest_optionflags=...` (default `ELLIPSIS IGNORE_EXCEPTION_DETAIL`, from `wads/scripts/pytest_doctest_flags.py`) only when the repo's pytest config does not set it; wads sets its own, so its CI and plain `pytest` agree. CI tests 3.10 and 3.12; run 3.11 too before merging. The maintainer skill `skills/wads-dev-workflow` (linked from `.claude/skills/`) has the full checklist: goldens, the push-back test harness, what must change together, and the dependent (`i2mint/isee`) gate.

## Common Pitfalls

- The `[tool.wads.ci]` section is **not** standard TOML metadata - it's wads-specific
- `testpaths` in the template defaults to `["tests"]`; wads itself uses `["wads"]` so CI (which runs pytest with no path) also collects the package doctests (#56). The root `conftest.py` keeps `wads/data` templates out of collection
- The CI workflow uses `i2mint/wads/actions/*@master` - these must be on GitHub
- System deps in `[tool.wads.ops.*]` only run in CI, not locally
- Version bumping happens automatically in the publish job on main/master
