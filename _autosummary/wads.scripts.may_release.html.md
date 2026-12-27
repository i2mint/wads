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

| [`ci_table`](#wads.scripts.may_release.ci_table)(root, name)   | `[tool.wads.ci.<name>]` of the `pyproject.toml` in `root`; empty when there is none, or it cannot be read.   |
|-------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------|
| `main`([root])                                                          |                                                                                                              |
| [`says_yes`](#wads.scripts.may_release.says_yes)(root)         | Whether `pyproject.toml` in `root` says `enabled = true` for releases.                                       |

### wads.scripts.may_release.ci_table(root, name)

`[tool.wads.ci.<name>]` of the `pyproject.toml` in `root`; empty when there is
none, or it cannot be read. `ImportError` when this Python reads no TOML.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.scripts.may_release.says_yes(root)

Whether `pyproject.toml` in `root` says `enabled = true` for releases.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
