# wads.scripts.plan_subpackages

Decide which subpackages release now (`[[tool.wads.ci.packages]]`, i2mint/wads#220).

Run by the `plan-subpackages` action in uv-ci’s `sub-plan` job, in a checkout with the
full history and tags. Prints nothing but GitHub Actions outputs:

- `releases`: JSON list of `{package, dir, tag_prefix, version, manifest_path, cargo_test_args, deny, crates, crates_dir}`, one per subpackage
  that releases (`wads.subpackages.plan_release`);
- `wheel-matrix`: the `sub-wheels` matrix rows (one per release x target, each carrying
  its `version`).

With `--check-first-release` it refuses to plan when a package has no tag yet and PyPI has the
version it would release, or a higher one (`wads.subpackages.missing_first_tag`, i2mint/wads#256). Only the first plan of a run asks
for it: when `sub-publish` plans again, a release that was cut short after its upload is on
PyPI with no tag, and must still go through.

Usage:

```default
python3 -I plan_subpackages.py [REPO_DIR] [--check-first-release]
```

### Functions

| `main`([argv])                                                                       |                                                                                       |
|--------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------|
| [`plan`](#wads.scripts.plan_subpackages.plan)(repo, \*[, released_versions]) | `(releases, wheel_matrix)` for the repo at `repo`.                                    |
| [`pypi_versions`](#wads.scripts.plan_subpackages.pypi_versions)(name, \*[, timeout])  | The versions of `name` on PyPI; none for a new package, or when PyPI cannot be asked. |

### wads.scripts.plan_subpackages.plan(repo, \*, released_versions=<function <lambda>>)

`(releases, wheel_matrix)` for the repo at `repo`.

`released_versions(name)` gives the versions the index has, asked for a package with no
tag. Every package that must be tagged first is named in one error, and nothing is planned.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]

### wads.scripts.plan_subpackages.pypi_versions(name, `*`, timeout=20)

The versions of `name` on PyPI; none for a new package, or when PyPI cannot be asked.

A PyPI that does not answer is a warning and not a refusal: the upload checks again.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)
