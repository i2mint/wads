"""i2mint/wads#287: warn when a path in ``pytest_args`` replaces ``testpaths``."""

import pytest

from wads.ci_config import overridden_testpaths
from wads.scripts.read_ci_config import read_and_export_ci_config


def _data(args, testpaths=("tests",)):
    return {
        "tool": {
            "pytest": {"ini_options": {"testpaths": list(testpaths)}},
            "wads": {"ci": {"testing": {"pytest_args": args}}},
        }
    }


@pytest.fixture
def repo(tmp_path):
    for name in ("tests", "pkg", "tests/unit"):
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
    return tmp_path


@pytest.mark.parametrize(
    "args, expected",
    [
        (["-v", "--doctest-modules", "pkg"], ["tests"]),  # the mergeset shape
        (["--doctest-modules", "pkg", "tests"], []),  # both named
        (["pkg", "."], []),  # the root covers everything
        (["tests/unit"], ["tests"]),  # a part of a testpath is not all of it
        (["-k", "pkg_like_expr", "-v"], []),  # no path: testpaths still applies
        (["pkg::test_x"], ["tests"]),  # a node id is a path
        ("--doctest-modules pkg", ["tests"]),  # a string of args
    ],
)
def test_paths_in_pytest_args_hide_testpaths(repo, args, expected):
    assert overridden_testpaths(_data(args), repo) == expected


def test_nothing_is_reported_without_testpaths_or_args(repo):
    assert overridden_testpaths(_data(["pkg"], testpaths=()), repo) == []
    assert overridden_testpaths({"tool": {}}, repo) == []


def test_read_ci_config_prints_a_github_warning(repo, monkeypatch, capsys):
    for var in ("GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_STEP_SUMMARY"):
        monkeypatch.delenv(var, raising=False)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nversion = "0.1.0"\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
        '[tool.wads.ci.testing]\npytest_args = ["--doctest-modules", "pkg"]\n'
    )
    assert read_and_export_ci_config(repo) == 0
    warnings_ = [l for l in capsys.readouterr().out.splitlines() if "testpaths overridden" in l]
    assert len(warnings_) == 1 and '"tests"' in warnings_[0]


@pytest.mark.parametrize(
    "args, expected",
    [
        (["--cov", "pkg"], []),  # an option's value is not a path
        (["-p", "pkg", "-c", "tests"], []),
        (["--rootdir", ".", "pkg"], ["tests"]),
        (["--ignore", "tests/unit", "pkg"], ["tests"]),
        (["--doctest-modules", "pkg", "-k", "x"], ["tests"]),
    ],
)
def test_option_values_are_not_paths(repo, args, expected):
    assert overridden_testpaths(_data(args), repo) == expected


def test_an_absolute_path_inside_the_repo_counts(repo):
    assert overridden_testpaths(_data([str(repo / "tests"), "pkg"]), repo) == []


def test_an_unbalanced_quote_never_raises(repo):
    assert overridden_testpaths(_data("pkg 'oops"), repo) == ["tests"]


def test_the_doctest_warning_does_not_contradict(repo, monkeypatch, capsys):
    """The mergeset shape: pkg has doctests and is collected, so only one warning prints."""
    for var in ("GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_STEP_SUMMARY"):
        monkeypatch.delenv(var, raising=False)
    (repo / "pkg" / "m.py").write_text("# >>> 1\n")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nversion = "0.1.0"\n'
        '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
        '[tool.wads.ci.testing]\npytest_args = ["--doctest-modules", "pkg"]\n'
    )
    assert read_and_export_ci_config(repo) == 0
    out = capsys.readouterr().out
    assert "Doctests not collected" not in out and "testpaths overridden" in out
