---
name: wads-migrate
description: Use when migrating Python projects to modern wads setup (pyproject.toml + uv CI). Triggers on migration tasks, CI modernization, setup.cfg conversion, switching from pip to uv, or moving a repo from inline uv CI to the reusable-workflow stub.
---

# Wads Project Migration

## Overview

Wads manages Python project packaging and CI/CD. Projects exist in four formats:

| Format | pyproject? | `.github/workflows/ci.yml` | Migration command |
|---|---|---|---|
| **Old** | no — `setup.cfg` | old template | `setup-to-pyproject` then `ci-to-uv` |
| **2025** | yes | `github_ci_publish_2025.yml` (inline) | `ci-to-uv` |
| **Modern uv (inline)** | yes | `github_ci_uv.yml` (inline) | `ci-to-stub` |
| **Modern uv (stub)** ★ | yes | 5-line stub → `i2mint/wads/.github/workflows/uv-ci.yml` | done |

The current default for new projects is the **stub**. The inline form is kept
as an escape valve for repos that need to customize CI beyond `[tool.wads.ci.*]`.

### Why the stub

- One file to fix bugs in across ~180 wads-managed repos.
- `pyproject.toml` is the SSOT for project config; the stub makes CI's *vehicle* SSOT too.
- Visible customization: a non-stub `ci.yml` immediately reads as "this repo customizes CI."

### Cons and how to mitigate

| Con | Mitigation |
|---|---|
| Bad wads merge breaks CI everywhere on next run | Wads's own CI runs the reusable workflow first — canary catches obvious breaks. **Crucially: broken CI ≠ broken release.** Publish is gated on workflow success, so a bad wads change blocks publication for downstream consumers until wads is fixed, but never ships a broken artifact. This is what makes floating `@master` safe by default. |
| Floating `@master` means consumers can't pin a known-good wads state | `wads-migrate ci-to-stub --pin @0.2.15` writes the stub with a tag pin instead of `@master` (i2mint tags are bare versions — **no `v` prefix**; `@v0.2.15` would reference a nonexistent ref). A default (named-transport) stub works with any tag whose `uv-ci.yml` declares every name it passes (the superset only grows, so older tags may lack a newer name); an opt-in JSON-transport stub needs a tag from a release **after 0.2.14** — older tags don't declare `WADS_CI_SECRETS_JSON` and the workflow is rejected at parse time (the CLI warns loudly if you try). The pin freezes the workflow (job graph), not the actions it calls: those still run at `@master` (i2mint/wads#170), so a pinned repo still picks up action changes. Use for release-sensitive repos that need a stable job graph. |
| A secret your tests need isn't reaching CI | Run `wads-secrets add VAR_NAME` (see "Secrets" below). It declares the var in `[tool.wads.ci.env]` and, on the default *named* transport, adds the stub's pass-through line — refusing names outside the wads superset (`wads.ci_secrets.DEFAULT_CI_SECRETS`), since passing one would make the workflow fail to start. With `--variable` the name is stored as a repo variable and recorded in `[tool.wads.ci.env].variables`, so no stub ever passes it. A re-render leaves any out-of-superset name out of a named stub, with a note. A stub on the opt-in JSON transport needs no stub edit (every repo secret is passed automatically). |
| Secrets must reach a reusable workflow owned by a different account | The stub passes secrets **explicitly** (NOT `secrets: inherit`, which is unreliable cross-owner). The default is the *named* transport: the stub lists each name, generated from `[tool.wads.ci.env]` at migrate time and extended by `wads-secrets add`. The opt-in JSON transport (`--transport json`) serializes the whole `secrets` context into the one declared secret `WADS_CI_SECRETS_JSON`, but GitHub's malicious-workflow scanner holds its runs on new repos (`action_required`, zero jobs, no log; wads#74). |

## Detecting Current Format

1. Check for `setup.cfg` → **Old format**
2. Check `.github/workflows/ci.yml` for `setup-python` without `setup-uv` → **2025 format**
3. Check `.github/workflows/ci.yml` for `astral-sh/setup-uv` and `i2mint/wads/actions/run-tests-uv` → **Modern uv (inline)**
4. Check `.github/workflows/ci.yml` for `i2mint/wads/.github/workflows/uv-ci.yml` → **Modern uv (stub)** ★

## Migration: Old → Modern uv (inline)

```bash
# Step 1: Convert setup.cfg to pyproject.toml
wads-migrate setup-to-pyproject setup.cfg -o pyproject.toml

# Step 2: Review pyproject.toml, add [tool.wads.ci] section if needed

# Step 3: Replace CI workflow
wads-migrate ci-to-uv .github/workflows/ci.yml -o .github/workflows/ci.yml

# Step 4: Remove old files (use git rm)
git rm setup.cfg setup.py  # after verifying pyproject.toml is correct
```

⚠️ **Review the generated pyproject before committing** — `setup-to-pyproject`
currently has three rough edges you must fix by hand (verified on a real
migration):

- it emits the **deprecated `[project.license] text = ...` table** — replace
  with the SPDX string form: `license = "Apache-2.0"` under `[project]`;
- it leaves **`project_name = ""`** in `[tool.wads.ci]` — set it to the
  package name (an empty string can break the CI's `--cov` target);
- it writes **`testpaths = ["tests"]` unconditionally** — if the repo has no
  top-level `tests/` dir (doctest-only suites are common, as are in-package
  `pkg/tests/`), point it at the package dir instead (e.g. `["titbit"]`) so CI
  collects the doctests (and any in-package tests) rather than falling back to
  rootdir-wide collection;
- it **carries an `[options.extras_require]` test extra into
  `[project.optional-dependencies]` but does NOT wire it into CI** — if the old
  `testing`/`tests` extra holds test-time deps (e.g. `pytest-asyncio`), CI won't
  install them and the affected tests error on a missing import/marker. Add
  `[tool.wads.ci.install]` with `extras = "testing"` (the extra's name) so the
  reusable workflow installs `.[testing]`.

⚠️ **A test-time-dependency gap like the extras one above will NOT be caught by
the local `priv test-dependents` gate** — your local env already has the dep
installed, so it passes locally and fails only in CI's clean env. For any
migration that touches test dependencies, **push to a throwaway branch and
watch CI before merging to the default branch** (a green local gate is
necessary but not sufficient here).

Then push, watch CI, and once it's green, **also run `ci-to-stub`** to land
on the SSOT default.

## Migration: 2025 → Modern uv (inline)

```bash
# Replace the CI workflow with the inline uv template.
wads-migrate ci-to-uv .github/workflows/ci.yml -o .github/workflows/ci.yml
```

Then push, watch CI, and once green, run `ci-to-stub`.

## Migration: Modern uv (inline) → Modern uv (stub) ★

After the repo is on the inline uv CI **and CI is green**, convert to the stub:

```bash
# Default: pin @master (floats with wads)
wads-migrate ci-to-stub

# Or freeze to a specific wads tag (for release-sensitive repos):
wads-migrate ci-to-stub --pin @0.1.81   # bare tag — i2mint tags have no v prefix
```

`ci-to-stub` refuses to convert workflows that aren't already on uv-CI — run
`ci-to-uv` first so the per-repo `[tool.wads.ci]` audit happens before the
inline workflow disappears.

**Secrets are carried over automatically.** Both `ci-to-uv` and `ci-to-stub`
(and `fleet-stub`) scan the *existing* workflow's `env:` blocks for
`${{ secrets.X }}` references and inject any not-yet-declared ones into
`[tool.wads.ci.env].extra_envvars` (recording a `secret_aliases` entry when the
env-var name differs from the secret name). So a migration is **lossless** — you
don't lose secrets that were wired only in the old YAML. The command prints what
it carried; review them afterward and promote to `required`/`test` if a test
truly depends on one. Use `wads-secrets add` only for secrets the old workflow
did **not** already reference (e.g. a brand-new dependency).

## On-demand CI (repos that must not run CI on every push)

`[tool.wads.ci.trigger] mode = "on-demand"` makes CI run only for a commit **subject** containing `run_ci_marker` (default `[run ci]`) or a manual `workflow_dispatch`; publish and Pages obey the same gate. The default `mode = "auto"` is unchanged behaviour, and its stub renders byte-identical to the template.

Detect it: an on-demand stub has `on: push` + `workflow_dispatch` (no `pull_request`), a top comment "ON-DEMAND CI: NOTHING RUNS UNLESS ASKED", and a job-level `if:` naming the marker.

Flip one repo (idempotent, one command):

```bash
wads-migrate ci-on-demand --dry-run    # print the diff, write nothing
wads-migrate ci-on-demand --commit     # write + commit exactly pyproject.toml and ci.yml
git push                               # the pushed commit carries the on-demand stub, so the push itself runs nothing
wads ci-local                          # what CI would have run: lint, tests, npm components (per npm-ci*.yml stub; --no-npm skips), build
```

What it does per `ci.yml` shape: **stub** → re-rendered, keeping its pin (a JSON-transport stub becomes named, i2mint/wads#101); **inline uv** → converted to the stub, carrying secret-backed env vars into `[tool.wads.ci.env]` first; **2025/legacy/custom** → refused with exit 2 and nothing written (run `ci-to-uv` first); **no ci.yml** → pyproject only. It sets `python_versions = ["3.12"]` and `test_on_windows = false` (override with `--python-versions 3.11,3.12` / `--test-on-windows`; `--run-ci-marker` sets a custom marker). Notes go to stderr: env vars carried, a non-`@master` pin (only a uv-ci.yml with the i2mint/wads#85 job gates keeps a marker quoted in a PR body from running the whole CI), and other workflow files that still run on push, PR or cron.

`ci-to-stub` and `fleet-stub` read `[tool.wads.ci.trigger]`, so a refresh sweep never reverts an on-demand repo. `ci-to-stub` keeps the existing stub's pin and `with:` inputs unless `--pin` is given, writes the named secrets transport (converting a JSON stub) unless `--transport json` is given or a declared name is outside the superset, and warns about anything else it drops. The flip instead refuses a stub with other customizations (extra jobs, custom triggers), or a pyproject layout tomlkit cannot edit safely, and prints the hand edit. The levels are a ladder: `[run ci]` validates and (while `run_ci_publishes = true`, the default) releases; `[run deploy]` (`deploy_marker`) validates then releases; with `run_ci_publishes = false` `[run ci]` only validates. A manual `workflow_dispatch` takes a `level` input (`config`, `validate`, `deploy`; `config` follows `run_ci_publishes`). A stub rendered before `deploy_marker` existed does not pre-filter `[run deploy]`: re-render with `ci-to-stub`. The `[publish]` marker needs `[run ci]` or `[run deploy]` in the same subject (`[run deploy]` when `run_ci_publishes = false`). To go back: set `mode = "auto"`, then `wads-migrate ci-to-stub`.

`wads ci-local --publish` is the local release path for on-demand repos: format, bump version with isee (as CI), build, `uv publish`, commit, tag, push. It releases the root package only: a native (maturin) root is refused (unless `[tool.wads.ci.build] native = false`), since only CI builds its wheels for every platform, and `[[tool.wads.ci.packages]]` subpackages are left, with a note, to the next release CI runs. It also refuses on a dirty tree, off the default branch, behind origin, or without a token (`$PYPI_PASSWORD` → `$UV_PUBLISH_TOKEN` → `~/.pypirc`). `wads ci-local --dry-run` prints the plan.

## New Project

```bash
populate my-project --root-url https://github.com/user/my-project
# Automatically ships the 5-line stub (since wads 0.1.82).
# To opt in to the inline template instead, copy
# wads/data/github_ci_uv.yml over the generated stub afterwards.
```

## PyPI Auth Requirement

The uv template (and reusable workflow) uses token-only auth. Ensure:
- `PYPI_PASSWORD` GitHub secret is a PyPI API token (starts with `pypi-`)
- `PYPI_USERNAME` secret is no longer needed

## Key Files in Wads

- Reusable workflow (SSOT): `.github/workflows/uv-ci.yml` in i2mint/wads
- Stub template: `wads/data/github_ci_uv_stub.yml`
- Inline template (escape valve): `wads/data/github_ci_uv.yml`
- Config reader: `wads/ci_config.py` (`CIConfig` class)
- Migration: `wads/migration.py` (`migrate_ci_to_uv`, `migrate_ci_to_stub`)
- Project creation: `wads/populate.py` (`populate_pkg_dir`)
- pyproject template: `wads/data/pyproject_toml_tpl.toml`

## pyproject.toml CI Config Reference

```toml
[tool.wads.ci]
installer = "uv"  # or "pip" for legacy

[tool.wads.ci.testing]
python_versions = ["3.10", "3.12"]
pytest_args = ["-v", "--tb=short"]
coverage_enabled = true
exclude_paths = ["examples", "scrap"]
test_on_windows = true

[tool.wads.ci.build]
sdist = true
wheel = true

[tool.wads.ci.env]
# Secrets that CI MUST have; workflow fails if missing
required_envvars = []
# Secrets CI should have; tests needing them are skipped/may fail, CI continues
# This is where things like OPENAI_API_KEY, GITHUB_TOKEN go for packages whose
# modules read those env vars at import time
test_envvars = ["OPENAI_API_KEY"]
# Optional secrets; no warnings if missing
extra_envvars = []

[tool.wads.ci.env.defaults]
# LITERAL env values (NOT secrets) injected at workflow level
# Example: PYTHONUNBUFFERED = "1"
```

### Wiring third-party secrets (OPENAI_API_KEY etc.)

If a package's source modules read env vars at *import* time (e.g.
`config2py.get_config("OPENAI_API_KEY")` at module load), the uv CI's wider
pytest collection will fail during import.

**For inline-CI repos**: add the var name to `[tool.wads.ci.env.test_envvars]`
in pyproject.toml, then `wads-migrate ci-to-uv` to re-render the workflow —
secret-backed vars are wired as `${{ secrets.X || '' }}` (names in
`[tool.wads.ci.env].variables` as `${{ vars.X || '' }}`) into the `env:` of the
jobs that run tests, never at workflow level (a workflow-level secret is in
scope for the config job, and GitHub then refuses to emit any job output
containing its value — a short value silently blanks `python-versions` and
empties the test matrix, issue #61). Set the GitHub secret.

**For stub repos** (the default since wads 0.1.82): the simplest path is

```bash
wads-secrets add OPENAI_API_KEY          # VAR == secret name
wads-secrets add HF_TOKEN HF_WRITE_TOKEN  # env var <- aliased secret
wads-secrets add DB_URL --kind required   # fail CI if unset
```

This (a) declares the var in `[tool.wads.ci.env]` so the `export-ci-env` step
writes it into the job environment, (b) adds the pass-through line to the stub's
`secrets:` block so the secret is transported to the reusable workflow, and (c)
`gh secret set`s the value if `gh` is installed (value from `$VAR_NAME` or
`--value`). See the **Secrets** section below for the full model. Superset
limits apply to stubs on the default *named* transport (the CLI refuses an
edit that would make such a stub fail to start); the opt-in JSON transport
accepts any secret name.

Do NOT hand-edit job-level `env:` blocks in ci.yml. Declare via
`[tool.wads.ci.env]` (or `wads-secrets add`, which is the safe way to do both).

**Not actually sensitive?** A value that is just configuration — a test level,
a flag, a region — belongs in a repository **variable**, not a secret:
`wads-secrets add VAR_NAME --variable`. Declared env names fall back to the
`vars` context automatically on stub repos; an inline workflow reads a name
listed in `[tool.wads.ci.env].variables` as `${{ vars.X || '' }}` once
re-rendered with `wads-migrate ci-to-uv` (a committed literal in
`[tool.wads.ci.env].defaults` also works there).
Storing such values as secrets has real costs: GitHub masks every occurrence
of a secret's value in the logs of each job that receives it, so a short value
garbles logs — and on inline workflows rendered before the issue-#61 fix, it
can blank the config job's outputs and silently empty the test matrix.
When it has the value in hand (via `--value` or `$VAR_NAME`), `wads-secrets
add` warns if it is short enough to be a mask hazard, with advice matched to
the repo's CI shape.

## Secrets (two-layer model)

Secrets reach a stub repo's CI through two coordinated layers:

1. **Transport** — the stub's `secrets:` block *passes* secrets to the
   reusable workflow. The default is the **named transport**: each secret by
   name (`PYPI_PASSWORD` plus the `[tool.wads.ci.env]`-declared ones, and
   `CARGO_REGISTRY_TOKEN` where `publish_crates` is set), limited
   to the superset declared in the wads-side `uv-ci.yml`
   (`on.workflow_call.secrets`, generated from
   `wads.ci_secrets.DEFAULT_CI_SECRETS`) — a stub naming anything outside it
   fails at parse time (issue #63). The opt-in **JSON transport**
   (`wads-migrate ci-to-stub --transport json`) serializes the whole `secrets`
   context into the one declared secret
   `WADS_CI_SECRETS_JSON: ${{ toJSON(toJSON(secrets)) }}`, so any name works,
   but GitHub's malicious-workflow scanner holds its runs: the run ends
   `action_required` with zero jobs and no log (wads#74, #88, #101 — new repos
   first, then an existing one). Re-rendering a stub (`ci-to-stub`,
   `ci-on-demand`, `fleet-stub`) converts a JSON stub to named. Either way, explicit
   pass-through is used, NOT `secrets: inherit` (unreliable across GitHub
   accounts).
2. **Env-assignment** — `[tool.wads.ci.env]` (`required_envvars`,
   `test_envvars`, `extra_envvars`, `defaults`, and `secret_aliases` for
   ENV_VAR≠SECRET_NAME) decides which passed secrets become job env vars. The
   `export-ci-env` action writes exactly those to `$GITHUB_ENV` and **fails the
   build** if a `required` secret is unset. A passed-but-undeclared secret is
   never written to the env (no over-assignment).

**`wads-secrets add VAR_NAME [SECRET_NAME]`** does both layers (+ `gh secret set`)
in one step — the recommended way. `wads-secrets list` shows what's configured;
`wads-secrets superset` prints the names a *named*-transport stub may pass
(irrelevant on the opt-in JSON transport). For a named-transport repo needing
a name outside the superset: use `--variable` if the value isn't sensitive,
PR `wads.ci_secrets.DEFAULT_CI_SECRETS` (additions are safe for every stub and
benefit all repos), or regenerate with the JSON transport (`wads-migrate
ci-to-stub --transport json`) knowing GitHub may hold its runs.

Publishing runs only on the repo's **default branch**, when validation passes,
when the commit isn't `[skip ci]`, and when `[tool.wads.ci.publish].enabled` (missing: yes in a public repository only).

## Post-Migration: GitHub Pages + Discussions

A migrated repo's CI publishes docs to the `gh-pages` branch via epythet, so —
just like on a fresh `populate` — make sure GitHub Pages is serving from
`gh-pages` and that Discussions is on. **Requires the `gh` CLI**; if `gh` isn't
installed, skip this and note the user can run `epythet configure-pages ORG/REPO` (public repositories only)
(or set Pages manually) later. `ORG/REPO` is the repo's `owner/name`.

**A private or internal repository gets no Pages site by default**: the site can be read by anybody. Check first (`gh repo view ORG/REPO --json visibility`), and unless it prints `PUBLIC` or the user explicitly asks for a public site (`[tool.wads.ci.docs] public_site = true`, which CI needs too), skip the Pages steps below: neither enable Pages nor create a `gh-pages` branch.

**GitHub Pages — target is source branch `gh-pages`, folder `/ (root)`.** Read
the current config, then follow the decision tree:

```bash
gh api repos/ORG/REPO/pages --jq '{branch:.source.branch, path:.source.path, build_type:.build_type}' 2>/dev/null
```

- **Empty / 404 → Pages not enabled (GitHub's default).** Enable it
  automatically (no need to ask):
  ```bash
  gh api repos/ORG/REPO/pages -X POST -f 'source[branch]=gh-pages' -f 'source[path]=/'
  ```
  If the POST fails because the `gh-pages` branch doesn't exist yet (CI hasn't
  run since the migration), create it from the default branch first, then retry:
  ```bash
  DEF=$(gh api repos/ORG/REPO --jq '.default_branch')
  gh api repos/ORG/REPO/git/refs -X POST \
    -f ref="refs/heads/gh-pages" \
    -f sha="$(gh api repos/ORG/REPO/git/ref/heads/$DEF --jq '.object.sha')"
  ```
- **Already `branch=gh-pages, path=/` → nothing to do.**
- **Anything else** (a different branch, a non-root path, or `build_type=workflow`
  — the "GitHub Actions" source) → a *particular situation*; do NOT silently
  change it. Check whether `gh-pages` even exists:
  ```bash
  gh api repos/ORG/REPO/branches/gh-pages --jq '.name' 2>/dev/null
  ```
  Then show the user the current setting (and whether `gh-pages` exists) and
  **ask for confirmation** before switching. If confirmed, update with `PUT`
  (Pages already exists, so `POST` would 409):
  ```bash
  gh api repos/ORG/REPO/pages -X PUT -f 'source[branch]=gh-pages' -f 'source[path]=/'
  ```

**GitHub Discussions — enable by default** unless the user explicitly opted out:

```bash
gh api repos/ORG/REPO --jq '.has_discussions'   # true / false
gh repo edit ORG/REPO --enable-discussions       # enable when false
```

## Checklist After Migration

- [ ] `pyproject.toml` has correct metadata (name, version, dependencies)
- [ ] `[tool.wads.ci]` section present (or defaults are acceptable)
- [ ] Secrets the code needs are configured via `wads-secrets add` (declares
      in `[tool.wads.ci.env]`; on a named-transport stub it also adds the
      pass-through line — the opt-in JSON transport needs none)
- [ ] `.github/workflows/ci.yml` is the stub (calls `uv-ci.yml@master`) OR the
      inline `github_ci_uv.yml` escape valve
- [ ] `PYPI_PASSWORD` secret is a PyPI API token
- [ ] `setup.cfg` and `setup.py` removed (if migrated from old format)
- [ ] Push to non-main branch to test CI before merging
- [ ] Public repository: GitHub Pages serves from `gh-pages` / `/ (root)` (see Post-Migration above). Private or internal: no Pages site, unless the user asked for a public one
- [ ] GitHub Discussions enabled (default, unless the user opted out)
