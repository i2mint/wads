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

| [`decide`](#wads.scripts.may_publish_docs.decide)(root, \*[, asked])   | `(publish, why)` for the repository checked out in `root`.   |
|------------------------------------------------------------------------------|--------------------------------------------------------------|
| `main`([root])                                                               |                                                              |

### wads.scripts.may_publish_docs.decide(root, `*`, asked=False)

`(publish, why)` for the repository checked out in `root`.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)
