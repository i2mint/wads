---
name: wads-dev-workflow
description: >-
  How to change the wads package itself (i2mint/wads) safely: install the right
  extras, run the test suite exactly the way CI does (package doctests
  included, on Python 3.10/3.11/3.12), regenerate the populate goldens after an
  intended output change, exercise the git-commit push-back script, and keep
  the reusable workflow, actions, stub template and secrets superset in sync.
  Use when editing wads source, actions/*, .github/workflows/uv-ci.yml,
  wads/data templates or the shipped skills, when a wads test fails, when
  "regenerate the goldens", "run wads tests like CI", or "is this wads change
  safe to merge" comes up. Every merge to master publishes wads to PyPI and
  goes live for every repo whose stub floats on @master. Not for USING wads in
  another repo (see wads-migrate, wads-ci-health, setup-py-project).
metadata:
  audience: developers
---

# Working on wads itself

wads is a foundation package: its reusable workflow (`.github/workflows/uv-ci.yml`) and composite actions (`actions/*`) run from `@master` in every wads-managed repo, and a merge to `master` publishes to PyPI. Treat any change to a workflow, action, or stub template as a fleet-wide change.

## Setup

```bash
uv venv -q .venv && . .venv/bin/activate
uv pip install -e ".[create,docs,skills,test]" pytest pip
```

The default `.[test,dev]` is not enough: the suite builds and scaffolds packages, which needs the `create` extra (`requests`, `build`, `ruamel.yaml`, `tomlkit`).

## Run the tests the way CI does

CI (`actions/run-tests-uv`) runs pytest with **no path**, so `[tool.pytest.ini_options].testpaths = ["wads"]` decides what is collected: `wads/tests` plus every package doctest. The root `conftest.py` keeps the `wads/data` templates out.

```bash
python -m pytest --doctest-modules -o doctest_optionflags='ELLIPSIS IGNORE_EXCEPTION_DETAIL' --ignore=examples --ignore=scrap -q
```

- The `-o doctest_optionflags=...` **replaces** the repo's `NORMALIZE_WHITESPACE`, so a doctest whose expected output wraps across lines needs an inline `# doctest: +NORMALIZE_WHITESPACE`.
- The CI matrix is 3.10 and 3.12, but users run 3.11 too. Before a merge, run the command on all three (`uv venv -p python3.10 …`); 3.11 alone rejects unhashable dataclass defaults, and 3.10's `mock.patch` resolves dotted paths by attribute, which catches `sys.modules` leaks between tests.
- `wads/tests/test_collection_scope.py` pins that package doctests stay collected.

## Goldens: intended output changes

`wads/tests/test_populate_characterization.py` compares a default `populate` byte-for-byte with `wads/tests/data/golden/python_lib/`. When you change default output on purpose, regenerate from the real output and review the diff:

```python
import subprocess, tempfile, shutil
from pathlib import Path
from wads.populate import populate_pkg_dir

with tempfile.TemporaryDirectory() as d:
    pkg = Path(d) / "mypkg"
    pkg.mkdir()
    for cmd in (
        ["git", "init", "-q"],
        ["git", "config", "user.email", "t@e.com"],
        ["git", "config", "user.name", "t"],
        ["git", "remote", "add", "origin", "https://github.com/myorg/mypkg"],
    ):
        subprocess.run(cmd, cwd=pkg, check=True)
    populate_pkg_dir(
        str(pkg),
        description="Test package",
        root_url="https://github.com/myorg",
        author="John Doe",
        version="1.2.3",
        verbose=False,
    )
    for rel in ("pyproject.toml", ".github/workflows/ci.yml"):
        shutil.copy(pkg / rel, Path("wads/tests/data/golden/python_lib") / rel)
```

`git diff wads/tests/data/golden/` must show only the change you meant. The `frontend_js` golden is byte-identical by contract; don't regenerate it casually.

## The push-back script (`actions/git-commit`)

`wads/tests/test_git_commit_push_retry.py` runs the action's real "Push Changes" bash step (read out of `action.yml`) against throwaway bare repos, including concurrent version-bump races (issues #81, #83, #89, #98). Add a case there for any change to that step. Keep the script portable: no `sed -i` (GNU and BSD differ), POSIX `awk` only (`ubuntu-latest` has mawk).

## Things that move together

- **Reusable workflow vs inline template**: `.github/workflows/uv-ci.yml` and `wads/data/github_ci_uv.yml` mirror each other; change both. The native and subpackage releases are in workflows of their own, which both call. Copies of the inline template call those two at `@master` and are never updated: do not rename the files, remove an input or a secret, or make one required, and let a new key of `config` be missing.
- **`publish` vs `publish-native`**: the steps of `uv-ci.yml`'s `publish` are written out in `.github/workflows/native-release.yml` (anchors do not cross files), and its first steps and the token step in `sub-publish` of `subpackage-release.yml`; change all three, `test_native_build.py` pins them equal.
- **Secrets interface**: `on.workflow_call.secrets` in `uv-ci.yml` is pinned to `wads.ci_secrets.WORKFLOW_CALL_SECRETS` by `test_ci_secrets.py`; the named superset grows additively (adding a `required: false` name is safe; removing one breaks stubs that pass it).
- **Stub template** `wads/data/github_ci_uv_stub.yml` is the named stub and carries `wads.ci_secrets.NAMED_TRANSPORT_COMMENT` verbatim; `stub_with_transport` rewrites that region to either transport (issues #74, #101). The populate golden equals the template byte for byte.
- **`export-ci-env`** runs `wads/scripts/export_ci_env.py` from the action's own checkout with `python -I -S`: keep that script standard-library only.
- **A new `read-ci-config` output** is empty for a caller that pins an older action (the action runs the code of its own checkout, so at `@master` it goes live at merge, with `uv-ci.yml`). Guard new `if:` clauses against an empty output.

## Exercising a workflow or action change before merge

wads' own `ci.yml` calls `./.github/workflows/uv-ci.yml`, so a PR that edits the reusable workflow runs it in PR CI. The actions it calls are still `i2mint/wads/actions/*@master`, so a PR that edits an action is not exercised by its own CI (i2mint/wads#198). For that, push a throwaway branch (never merged, deleted after) whose `uv-ci.yml` (and `native-release.yml`, `subpackage-release.yml`) has every `i2mint/wads/actions/<name>@master` rewritten to `./actions/<name>` (`re.sub(r"i2mint/wads/actions/([\w-]+)@master", r"./actions/\1", text)`). Its push-triggered run exercises the branch's workflow and actions on wads itself; publish and Pages are default-branch-gated, so nothing ships. `test_export_ci_env.py::test_publish_job_exports_only_the_pypi_token` fails there by construction (it looks for the `i2mint/wads/actions/export-ci-env@` ref). Run `uvx --from actionlint-py actionlint -shellcheck= .github/workflows/uv-ci.yml .github/workflows/native-release.yml .github/workflows/subpackage-release.yml` too (only `queue: max` is expected: actionlint lags that key). The native (maturin) path has its own harness, `native-selftest.yml`, which scaffolds a package with `populate --native maturin` at the PR's commit and builds it with `./actions/*` on every target, so a template, overlay or action change is compiled before it lands. It does not run `native-release.yml` or `subpackage-release.yml`: to exercise one of them, call a throwaway copy without the upload, commit and tag steps from a scaffolded package on a throwaway branch.

## Before merging

1. The CI-exact command passes on 3.10, 3.11 and 3.12.
2. `uvx ruff check .` and `uvx ruff format --check .` pass (CI formats on publish, but keep diffs clean).
3. If packaging changed, build from tracked files only and run `twine check` (a stray local venv leaks into a local sdist).
4. Run the dependent `i2mint/isee` tests with this checkout installed editable over it.
5. Do not merge a PR that edits `.github/workflows/` while a release runs (`gh run list --branch master --limit 3`): `GITHUB_TOKEN` may not push the tag of the built commit then. `git-tag` falls back to the commit the release was built from, with a warning; that path has only run in the test harness, so look at the tag if it happens.
6. Never write CI markers (the publish or skip markers) in commit messages or PR text; they are directives.
