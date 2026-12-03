"""Find imports a project does not declare as dependencies, and prepare its ``[tool.wads.ci]``.

Old ``install_requires`` lists were often incomplete (numpy, pandas, google-*, six...),
and the gap only surfaced at the first CI run. :func:`undeclared_imports` scans the
project's source *statically* (an AST walk: it never imports anything, so import-time side
effects such as downloads or credential reads cannot run) and reports the distributions
that are imported but not declared in ``[project].dependencies`` or any optional extra.

It is a *warning* aid, not a gate: a static scan misses dynamic imports and can over-report
(a conditional or optional import). Imports guarded by ``try/except ImportError`` and by
``if TYPE_CHECKING`` are skipped for that reason.

:func:`ensure_ci_section` is the other half of ``ci-to-uv``: a workflow on the uv template
needs ``[tool.wads.ci]`` (``project_name``, and ``install.extras`` when the tests need an
extra), so it adds the minimal section when the project has none.
"""

from __future__ import annotations

import ast
import re
import sys
import warnings
from collections import defaultdict
from collections.abc import Iterable, Mapping
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python < 3.11
    import tomli as tomllib

#: import name -> distribution name, where they differ and the installed metadata
#: (``importlib.metadata.packages_distributions``) cannot say. Extend freely.
IMPORT_TO_DISTRIBUTION: Mapping[str, str] = {
    "PIL": "pillow",
    "yaml": "pyyaml",
    "sklearn": "scikit-learn",
    "cv2": "opencv-python",
    "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil",
    "dotenv": "python-dotenv",
    "attr": "attrs",
    "serial": "pyserial",
    "google": "google",  # a namespace: reported, never auto-mapped
}

#: Folders whose code is not the installed package (tests, docs, examples, scratch).
DFLT_SKIP_DIRS = frozenset(
    {"tests", "test", "docs", "docsrc", "examples", "scrap", "misc", "build", "dist"}
)

_ESCAPE_NAME = re.compile(r"[-_.]+")


def normalize_distribution_name(name: str) -> str:
    """PEP 503 normalization: ``Foo_Bar.baz`` -> ``foo-bar-baz``.

    >>> normalize_distribution_name("Foo_Bar.baz")
    'foo-bar-baz'
    """
    return _ESCAPE_NAME.sub("-", name).lower()


def _requirement_name(requirement: str) -> str:
    """The distribution name of a PEP 508 requirement string.

    >>> _requirement_name("numpy>=1.2; python_version>'3.8'")
    'numpy'
    >>> _requirement_name("pkg[extra]==1")
    'pkg'
    """
    return normalize_distribution_name(re.split(r"[\s\[<>=!~;(@]", requirement, 1)[0])


def declared_distributions(pyproject: Mapping) -> set[str]:
    """Normalized names of every dependency a parsed ``pyproject.toml`` declares.

    Includes ``[project].dependencies``, every ``[project.optional-dependencies]`` extra
    and ``[dependency-groups]`` (an import needed only by an extra is declared, if
    optional).
    """
    project = pyproject.get("project", {})
    requirements: list[str] = list(project.get("dependencies", []))
    for extra in project.get("optional-dependencies", {}).values():
        requirements.extend(extra)
    for group in pyproject.get("dependency-groups", {}).values():
        requirements.extend(r for r in group if isinstance(r, str))
    return {_requirement_name(r) for r in requirements}


def _guards_import_error(node: ast.Try) -> bool:
    """Is ``node`` a ``try`` whose handlers catch ``ImportError`` (or a broad parent)?"""
    for handler in node.handlers:
        names = (
            [ast.unparse(e) for e in handler.type.elts]
            if isinstance(handler.type, ast.Tuple)
            else [ast.unparse(handler.type)]
            if handler.type is not None
            else ["BaseException"]
        )
        if any(
            n in ("ImportError", "ModuleNotFoundError", "Exception", "BaseException")
            for n in names
        ):
            return True
    return False


def _is_type_checking(node: ast.If) -> bool:
    return ast.unparse(node.test) in ("TYPE_CHECKING", "typing.TYPE_CHECKING")


def imported_top_level_names(source: str) -> set[str]:
    """Top-level module names a source text imports, skipping optional/typing-only imports.

    Relative imports, ``try: ... except ImportError`` bodies and ``if TYPE_CHECKING``
    bodies are skipped.

    >>> sorted(imported_top_level_names("import os, numpy.linalg\\nfrom pandas import x\\nfrom . import y"))
    ['numpy', 'os', 'pandas']
    >>> imported_top_level_names("try:\\n    import ujson\\nexcept ImportError:\\n    ujson = None")
    set()
    """
    found: set[str] = set()

    def visit(node: ast.AST) -> None:
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
        elif isinstance(node, ast.Try) and _guards_import_error(node):
            for child in (*node.orelse, *node.finalbody):
                visit(child)
            for handler in node.handlers:
                for child in handler.body:
                    visit(child)
            return  # the guarded body itself is optional
        elif isinstance(node, ast.If) and _is_type_checking(node):
            for child in node.orelse:
                visit(child)
            return
        for child in ast.iter_child_nodes(node):
            visit(child)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # the scanned code's own SyntaxWarnings
            tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return set()
    visit(tree)
    return found


def _distribution_names_for(
    import_name: str, installed: Mapping[str, list[str]]
) -> set[str]:
    """Candidate normalized distribution names providing ``import_name``."""
    names = {normalize_distribution_name(d) for d in installed.get(import_name, ())}
    if import_name in IMPORT_TO_DISTRIBUTION:
        names.add(normalize_distribution_name(IMPORT_TO_DISTRIBUTION[import_name]))
    names.add(normalize_distribution_name(import_name))
    return names


def _source_files(project_dir: Path, skip_dirs: Iterable[str]) -> Iterable[Path]:
    skip = set(skip_dirs)
    for path in sorted(project_dir.rglob("*.py")):
        parts = path.relative_to(project_dir).parts
        if any(p in skip or p.startswith(".") for p in parts[:-1]):
            continue
        if path.name.startswith("test_") or path.name == "conftest.py":
            continue
        yield path


def undeclared_imports(
    project_dir: str | Path, *, skip_dirs: Iterable[str] = DFLT_SKIP_DIRS
) -> dict[str, list[str]]:
    """Imported-but-undeclared distributions of the project at ``project_dir``.

    Returns ``{import_name: [relative files that import it]}`` for each third-party
    top-level import whose distribution (by installed metadata, the
    :data:`IMPORT_TO_DISTRIBUTION` table, or the import name itself) is not declared in
    ``pyproject.toml``. The project's own top-level packages and the standard library are
    never reported. ``{}`` when there is no ``pyproject.toml`` to compare against.
    """
    from importlib.metadata import packages_distributions

    project_dir = Path(project_dir)
    pyproject_path = project_dir / "pyproject.toml"
    if not pyproject_path.is_file():
        return {}
    pyproject = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
    declared = declared_distributions(pyproject)
    own = {
        p.name
        for p in project_dir.iterdir()
        if p.is_dir() and (p / "__init__.py").exists()
    } | {p.stem for p in project_dir.glob("*.py")}
    own.add(
        normalize_distribution_name(
            pyproject.get("project", {}).get("name", "")
        ).replace("-", "_")
    )
    installed = packages_distributions()
    stdlib = set(sys.stdlib_module_names)

    importers: dict[str, list[str]] = defaultdict(list)
    for path in _source_files(project_dir, skip_dirs):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for name in imported_top_level_names(text):
            if name in stdlib or name in own or name == "__future__":
                continue
            if _distribution_names_for(name, installed) & declared:
                continue
            importers[name].append(path.relative_to(project_dir).as_posix())
    return {name: files for name, files in sorted(importers.items())}


def format_undeclared_imports(found: Mapping[str, list[str]]) -> str:
    """A one-paragraph warning for :func:`undeclared_imports`'s result ('' if empty)."""
    if not found:
        return ""
    lines = [
        "Warning: these imports are not declared in pyproject.toml (a static scan: it can "
        "over-report conditional imports and misses dynamic ones). Declare the ones that "
        "are real dependencies, or the first CI run will fail on them:"
    ]
    for name, files in found.items():
        shown = ", ".join(files[:3]) + (" ..." if len(files) > 3 else "")
        lines.append(f"  - {name} ({shown})")
    return "\n".join(lines)


def ensure_ci_section(pyproject_path: str | Path) -> list[str]:
    """Add a minimal ``[tool.wads.ci]`` to ``pyproject_path`` if it has none.

    Writes ``project_name`` (from ``[project].name``) and, when the project has a ``test``
    or ``dev`` extra, ``[tool.wads.ci.install] extras`` naming it, so CI installs what the
    tests need. Never touches an existing ``[tool.wads.ci]``. Returns the lines added
    (``[]`` when nothing was added), for the caller to report.
    """
    path = Path(pyproject_path)
    text = path.read_text(encoding="utf-8")
    data = tomllib.loads(text)
    if "ci" in data.get("tool", {}).get("wads", {}):
        return []
    project = data.get("project", {})
    name = project.get("name")
    if not name:
        return []
    added = ["[tool.wads.ci]", f'project_name = "{name}"']
    extras = project.get("optional-dependencies", {})
    for candidate in ("test", "dev"):
        if candidate in extras:
            added += ["", "[tool.wads.ci.install]", f'extras = "{candidate}"']
            break
    path.write_text(
        text.rstrip("\n") + "\n\n" + "\n".join(added) + "\n", encoding="utf-8"
    )
    return added
