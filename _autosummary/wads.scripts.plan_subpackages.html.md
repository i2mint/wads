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

| [`changed_since`](#wads.scripts.plan_subpackages.changed_since)(repo, tag, dir_)      | Whether `HEAD` has a change under `dir_`, made by a person, that `tag` has not.       |
|--------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| `main`([argv])                                                                       |                                                                                       |
| [`plan`](#wads.scripts.plan_subpackages.plan)(repo, \*[, released_versions]) | `(releases, wheel_matrix)` for the repo at `repo`.                                    |
| [`pypi_versions`](#wads.scripts.plan_subpackages.pypi_versions)(name, \*[, timeout])  | The versions of `name` on PyPI; none for a new package, or when PyPI cannot be asked. |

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
