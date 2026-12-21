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

[`ensure_ci_section()`](#wads.undeclared_imports.ensure_ci_section) is the other half of `ci-to-uv`: a workflow on the uv template
needs `[tool.wads.ci]` (`project_name`, and `install.extras` when the tests need an
extra), so it adds the minimal section when the project has none.

### Module Attributes

| [`IMPORT_TO_DISTRIBUTION`](#wads.undeclared_imports.IMPORT_TO_DISTRIBUTION)   | import name -> distribution name, where they differ and the installed metadata (`importlib.metadata.packages_distributions`) cannot say.   |
|---------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------|
| [`DFLT_SKIP_DIRS`](#wads.undeclared_imports.DFLT_SKIP_DIRS)           | Folders whose code is not the installed package (tests, docs, examples, scratch).                                                          |

### Functions

| [`declared_distributions`](#wads.undeclared_imports.declared_distributions)(pyproject)                | Normalized names of every dependency a parsed `pyproject.toml` declares.                                                  |
|---------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| [`ensure_ci_section`](#wads.undeclared_imports.ensure_ci_section)(pyproject_path)                | Add a minimal `[tool.wads.ci]` to `pyproject_path` if it has none.                                                        |
| [`format_undeclared_imports`](#wads.undeclared_imports.format_undeclared_imports)(found)                 | A one-paragraph warning for [`undeclared_imports()`](#wads.undeclared_imports.undeclared_imports)'s result ('' if empty). |
| [`imported_top_level_names`](#wads.undeclared_imports.imported_top_level_names)(source)                 | Top-level module names a source text imports, skipping optional/typing-only imports.                                      |
| [`normalize_distribution_name`](#wads.undeclared_imports.normalize_distribution_name)(name)                | PEP 503 normalization: `Foo_Bar.baz` -> `foo-bar-baz`.                                                                    |
| [`undeclared_imports`](#wads.undeclared_imports.undeclared_imports)(project_dir, \*[, skip_dirs]) | Imported-but-undeclared distributions of the project at `project_dir`.                                                    |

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

A one-paragraph warning for [`undeclared_imports()`](#wads.undeclared_imports.undeclared_imports)’s result (’’ if empty).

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
[`IMPORT_TO_DISTRIBUTION`](#wads.undeclared_imports.IMPORT_TO_DISTRIBUTION) table, or the import name itself) is not declared in
`pyproject.toml`. The project’s own top-level packages and the standard library are
never reported. `{}` when there is no `pyproject.toml` to compare against.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]
