"""Static undeclared-import check and minimal ``[tool.wads.ci]`` for ``wads-migrate`` (#259)."""

try:
    import tomllib
except ImportError:  # Python < 3.11
    import tomli as tomllib

from wads.undeclared_imports import (
    ensure_ci_section,
    format_undeclared_imports,
    imported_top_level_names,
    undeclared_imports,
)

PYPROJECT = """
[project]
name = "my-pkg"
version = "0.1"
dependencies = ["numpy>=1", "PyYAML"]
[project.optional-dependencies]
dev = ["pytest", "requests"]
"""


def _project(tmp_path, source, pyproject=PYPROJECT):
    (tmp_path / "pyproject.toml").write_text(pyproject)
    pkg = tmp_path / "my_pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text(source)
    return tmp_path


def test_reports_only_undeclared_third_party_imports(tmp_path):
    src = (
        "import os, numpy, yaml, pandas\nimport my_pkg.sub\nfrom requests import get\n"
    )
    found = undeclared_imports(_project(tmp_path, src))
    assert found == {"pandas": ["my_pkg/__init__.py"]}  # alias yaml->PyYAML, extras ok


def test_optional_and_typing_only_imports_are_skipped():
    src = (
        "from typing import TYPE_CHECKING\n"
        "if TYPE_CHECKING:\n    import pandas\n"
        "try:\n    import ujson\nexcept ImportError:\n    ujson = None\n"
    )
    assert imported_top_level_names(src) == {"typing"}


def test_tests_and_docs_are_not_scanned(tmp_path):
    root = _project(tmp_path, "import numpy\n")
    (root / "tests").mkdir()
    (root / "tests" / "x.py").write_text("import pandas\n")
    (root / "my_pkg" / "test_a.py").write_text("import scipy\n")
    assert undeclared_imports(root) == {}


def test_no_pyproject_means_nothing_to_compare(tmp_path):
    assert undeclared_imports(tmp_path) == {}


def test_format_is_empty_for_nothing_and_names_the_imports():
    assert format_undeclared_imports({}) == ""
    assert "pandas (a.py)" in format_undeclared_imports({"pandas": ["a.py"]})


def test_ensure_ci_section_adds_name_and_extras(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text(PYPROJECT)
    assert ensure_ci_section(path)
    ci = tomllib.loads(path.read_text())["tool"]["wads"]["ci"]
    assert ci["project_name"] == "my-pkg"
    assert ci["install"]["extras"] == "dev"


def test_ensure_ci_section_leaves_an_existing_section_alone(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text(PYPROJECT + '\n[tool.wads.ci]\nproject_name = "mine"\n')
    before = path.read_text()
    assert ensure_ci_section(path) == []
    assert path.read_text() == before
