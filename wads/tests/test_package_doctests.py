"""``[tool.wads.ci.testing].package_doctests`` and ``test_timeout_seconds`` (i2mint/wads#56).

A repository that opts in has its own package collected, with a time limit per test, so
that a doctest that hangs fails instead of holding the job. One that sets neither gets the
arguments, and the steps, it had before.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from wads.ci_config import (
    DFLT_TEST_TIMEOUT_SECONDS,
    CIConfig,
    CIConfigError,
    doctests_hidden_by_testpaths,
)
from wads.ci_local import plan_ci_local, pytest_argv

WADS_ROOT = Path(__file__).resolve().parents[2]
ACTION = WADS_ROOT / "actions" / "run-tests-uv" / "action.yml"
READER = WADS_ROOT / "wads" / "scripts" / "read_ci_config.py"
PLUGIN = ["-p", "timeout"]
LIMIT = f"--timeout={DFLT_TEST_TIMEOUT_SECONDS}"
ON = "package_doctests = true"
DFLT_ARGS = ["-v", "--tb=short"]


def _repo(root, *, testing="", pytest_table='testpaths = ["tests"]', pkg="my_pkg"):
    """A repository whose package holds one doctest, and whose tests/ holds one test."""
    (root / pkg).mkdir(parents=True)
    (root / pkg / "__init__.py").write_text("")
    (root / pkg / "m.py").write_text('"""\n>>> 1 + 1\n2\n"""\n')
    (root / "tests").mkdir()
    (root / "tests" / "test_it.py").write_text("def test_it():\n    pass\n")
    (root / "pyproject.toml").write_text(
        '[project]\nname = "my-pkg"\nversion = "0.0.1"\n'
        f"[tool.pytest.ini_options]\n{pytest_table}\n"
        f"[tool.wads.ci.testing]\ncoverage_enabled = false\n{testing}\n"
    )
    return root


def _args(root, **options) -> list:
    """The arguments as the action's shell splits them."""
    config = CIConfig.from_file(_repo(root, **options))
    return shlex.split(" ".join(config.pytest_args))


# --------------------------------------------------------------------------------------
# A repository that sets nothing


@pytest.mark.parametrize(
    "testing, expected",
    [
        ("", DFLT_ARGS),
        ("package_doctests = false", DFLT_ARGS),
        ('pytest_args = ["-x", "tests"]', ["-x", "tests"]),
        ("pytest_args = []", []),
        ('pytest_args = ["--timeout=60"]', ["--timeout=60"]),  # its own affair
        ("package_doctests = true\nenabled = false", DFLT_ARGS),  # no tests at all
    ],
)
def test_without_the_opt_in_the_arguments_are_the_repositorys_own(
    tmp_path, testing, expected
):
    config = CIConfig.from_file(_repo(tmp_path, testing=testing))
    assert config.pytest_args == expected
    assert "timeout" not in pytest_argv(config, repo=tmp_path)
    steps = plan_ci_local(tmp_path, config=config)
    assert not any("pytest-timeout" in step.argv for step in steps if step.argv)


def test_the_plugin_step_is_the_only_new_one_and_needs_the_marker():
    steps = yaml.safe_load(ACTION.read_text(encoding="utf-8"))["runs"]["steps"]
    assert [s["name"] for s in steps if "timeout" in str(s)] == [
        "Install pytest-timeout"
    ]
    (step,) = [s for s in steps if s["name"] == "Install pytest-timeout"]
    assert step["if"] == "${{ contains(inputs.pytest-args, '-p timeout') }}"


# --------------------------------------------------------------------------------------
# What the opt-in adds


@pytest.mark.parametrize(
    "entries, testpaths",
    [
        (["tests"], "tests my_pkg"),
        ("tests other", "tests other my_pkg"),
        (["tests", "my_pkg/tests"], "tests my_pkg"),  # inside: once
        (["my_pkg_tests"], "my_pkg_tests my_pkg"),  # not inside
        (["my_pkg"], None),
        (["./my_pkg/", "tests"], None),
        (["."], None),
        ([], None),  # pytest collects the whole repository
        # pytest 8 loses the package where the repository's own entries overlap
        (["my_pkg/tests", "my_pkg"], "my_pkg"),
        (["tests", "."], "."),
    ],
)
def test_the_package_joins_the_paths_pytest_collects(tmp_path, entries, testpaths):
    table = f"testpaths = {json.dumps(entries)}"
    root = _repo(tmp_path, testing=ON, pytest_table=table)
    for entry in entries.split() if isinstance(entries, str) else entries:
        (root / entry).mkdir(exist_ok=True)
    args = shlex.split(" ".join(CIConfig.from_file(root).pytest_args))
    added = ["-o", f"testpaths={testpaths}"] if testpaths else []
    assert args == [*added, *PLUGIN, LIMIT, *DFLT_ARGS]


def test_an_entry_that_does_not_exist_is_as_pytest_takes_it(tmp_path):
    """pytest skips one, and collects the whole repository when none exists."""
    some = _args(
        tmp_path / "a", testing=ON, pytest_table='testpaths = ["gone", "tests"]'
    )
    assert some[:2] == ["-o", "testpaths=tests my_pkg"]
    none = _args(tmp_path / "b", testing=ON, pytest_table='testpaths = ["gone"]')
    assert none == [*PLUGIN, LIMIT, *DFLT_ARGS]


@pytest.mark.parametrize(
    "pytest_args, pytest_table",
    [
        (["-x", "tests"], ""),
        (["-v tests"], ""),
        (["tests/test_*.py"], ""),
        (["tests/test_it.py::test_it"], ""),
        (["-c", "other.ini"], ""),
        (["-cother.ini"], ""),
        (["--config-file=other.ini"], ""),
        (["-o testpaths=tests"], ""),
        (["-otestpaths=tests"], ""),
        (["test_gone.py"], ""),
        (["--pyargs", "my_pkg.tests"], ""),
        (["@list.txt"], ""),
        (["$(echo tests)"], ""),
        (["--override-ini=testpaths=tests"], ""),
        ([], 'addopts = "-v tests"'),
        ([], 'addopts = ["-v", "tests"]'),
        ([], 'testpaths = ["my tests"]'),  # these go through a shell
        ([], 'testpaths = ["te*"]'),
        ([], 'testpaths = ["$HOME"]'),
        ([], 'testpaths = ["my_pkg/m.py"]'),
        ([], 'testpaths = ["my_pkg", "my tests"]'),
        ([], 'testpaths = ["", "tests"]'),
        # these would be taken for another path than pytest takes them for
        ([], 'testpaths = ["my_pkg/../tests"]'),
        ([], 'testpaths = ["/tests"]'),
        ([], 'testpaths = ["tests/test_it.py/"]'),
        # pytest does not go into the package, or into an entry inside it
        ([], 'norecursedirs = ["my_*"]'),
        ([], 'testpaths = ["."]\nnorecursedirs = "my_pkg other"'),
        ([], 'testpaths = ["my_pkg/sub"]\nnorecursedirs = ["sub"]'),
        ([], 'testpaths = ["my_pkg/build"]'),  # one of pytest's own defaults
        (["--ignore=my_pkg"], ""),
        (["--ignore", "./my_pkg/"], ""),
        (["--ignore-glob=my_pkg/*"], ""),
        ([], 'addopts = "--ignore=my_pkg"'),
    ],
)
def test_the_opt_in_is_refused_where_it_might_do_nothing(
    tmp_path, pytest_args, pytest_table
):
    testing = f"{ON}\npytest_args = {json.dumps(pytest_args)}"
    root = _repo(tmp_path, testing=testing, pytest_table=pytest_table)
    for inner in ("sub", "build"):
        (root / "my_pkg" / inner).mkdir()
    with pytest.raises(CIConfigError, match="package_doctests: .*test_timeout_seconds"):
        CIConfig.from_file(root).pytest_args


def test_the_opt_in_is_refused_where_exclude_paths_has_the_package(tmp_path):
    root = _repo(tmp_path, testing=f'{ON}\nexclude_paths = ["scrap", "my_pkg"]')
    with pytest.raises(CIConfigError, match="package_doctests: .*my_pkg.* is ignored"):
        CIConfig.from_file(root).pytest_args


def test_what_pytest_skips_elsewhere_does_not_matter(tmp_path):
    testing = f'{ON}\npytest_args = ["--ignore=my_pkg/old", "--ignore-glob=*_x.py"]'
    table = 'testpaths = ["tests"]\nnorecursedirs = ["my_pkg", "tests"]'
    args = _args(tmp_path, testing=testing, pytest_table=table)
    assert args[:2] == ["-o", "testpaths=tests my_pkg"]  # named, so gone into


def test_options_and_their_values_are_not_paths(tmp_path):
    testing = f'{ON}\npytest_args = ["-k", "tests", "-n", "2", "--cov=my_pkg", "-rs"]'
    table = 'testpaths = ["tests"]\naddopts = "-m tests --ignore tests/x.py"'
    args = _args(tmp_path, testing=testing, pytest_table=table)
    assert args[:2] == ["-o", "testpaths=tests my_pkg"]


def test_a_src_layout_and_a_named_package_are_found(tmp_path):
    on = "package_doctests = true"
    args = _args(tmp_path / "a", testing=on, pkg="src/my_pkg")
    assert args[:2] == ["-o", "testpaths=tests src/my_pkg"]
    root = _repo(tmp_path / "b", testing=on, pkg="other")
    toml = root / "pyproject.toml"
    toml.write_text(toml.read_text() + '[tool.wads.ci]\nproject_name = "other"\n')
    assert "testpaths=tests other" in shlex.split(
        " ".join(CIConfig.from_file(root).pytest_args)
    )


@pytest.mark.parametrize(
    "testing, pytest_table, limits",
    [
        ("test_timeout_seconds = 20", "", ["--timeout=20"]),  # without the doctests
        (f"{ON}\ntest_timeout_seconds = 20", "", ["--timeout=20"]),
        (f"{ON}\ntest_timeout_seconds = 20", "timeout = 9", ["--timeout=20"]),
        # unset, a limit the repository's own pytest settings have is kept
        (ON, "timeout = 9", []),
        (ON, "timeout = 0", []),
        (ON, 'addopts = "--timeout 9"', []),
        (f'{ON}\npytest_args = ["--timeout=5"]', "", ["--timeout=5"]),
        (ON, "", ["--timeout=300"]),
        (f'{ON}\npytest_args = ["--timeout-method=thread"]', "", [LIMIT]),
    ],
)
def test_the_time_limit(tmp_path, testing, pytest_table, limits):
    args = _args(tmp_path, testing=testing, pytest_table=pytest_table)
    assert [a for a in args if a.startswith("--timeout=")] == limits
    assert args[args.index("-p") :][:2] == PLUGIN


@pytest.mark.parametrize(
    "testing, says",
    [
        ('package_doctests = "true"', "package_doctests"),
        ("package_doctests = 1", "package_doctests"),
        ("test_timeout_seconds = 0", "test_timeout_seconds"),
        ("test_timeout_seconds = true", "test_timeout_seconds"),
        ('test_timeout_seconds = "60"', "test_timeout_seconds"),
    ],
)
def test_an_invalid_setting_is_refused(tmp_path, testing, says):
    config = CIConfig.from_file(_repo(tmp_path, testing=testing))
    with pytest.raises(CIConfigError, match=says):
        config.pytest_args


def test_the_opt_in_is_refused_where_it_could_not_work(tmp_path):
    on = "package_doctests = true"
    no_package = _repo(tmp_path / "a", testing=on, pkg="elsewhere")
    with pytest.raises(CIConfigError, match="my-pkg.*project_name"):
        CIConfig.from_file(no_package).pytest_args
    testing = {"testing": {"package_doctests": True}}
    with pytest.raises(CIConfigError, match="no package directory ''"):
        CIConfig({"tool": {"wads": {"ci": testing}}}, root=tmp_path).pytest_args


@pytest.mark.parametrize(
    "name, text, in_pyproject, refused",
    [
        ("pytest.toml", "", True, True),
        ("pytest.ini", "", True, True),  # read before pyproject.toml, even empty
        (".pytest.ini", "[pytest]\n", True, True),
        ("tox.ini", "[pytest]\ntestpaths = tests\n", False, True),
        ("setup.cfg", "[tool:pytest]\ntestpaths = tests\n", False, True),
        ("setup.cfg", "[tool:pytest]\ntestpaths = tests\n", True, False),
        ("tox.ini", "[tox]\n", False, False),
    ],
)
def test_the_opt_in_is_refused_where_pytest_reads_another_file(
    tmp_path, name, text, in_pyproject, refused
):
    root = _repo(tmp_path, testing="package_doctests = true")
    (root / name).write_text(text)
    config = CIConfig.from_file(root)
    if not in_pyproject:
        del config.data["tool"]["pytest"]
    if refused:
        with pytest.raises(CIConfigError, match=re.escape(name)):
            config.pytest_args
    else:
        assert LIMIT in config.pytest_args


def test_the_opt_in_is_refused_with_pytests_own_toml_table(tmp_path):
    root = _repo(tmp_path, testing="package_doctests = true")
    toml = root / "pyproject.toml"
    toml.write_text(
        toml.read_text().replace("[tool.pytest.ini_options]", "[tool.pytest]")
    )
    with pytest.raises(CIConfigError, match=r"\[tool\.pytest\]"):
        CIConfig.from_file(root).pytest_args


def test_the_warning_names_the_opt_in_and_stops_with_it(tmp_path):
    def read(root):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
        env["GITHUB_OUTPUT"] = str(root / "out")
        done = subprocess.run(
            [sys.executable, str(READER), str(root)],
            capture_output=True,
            text=True,
            env=env,
        )
        assert done.returncode == 0, done.stderr
        outputs = (root / "out").read_text().splitlines()
        (args,) = [l for l in outputs if l.startswith("pytest-args=")]
        return "package_doctests = true" in done.stdout, args

    assert read(_repo(tmp_path / "off")) == (True, "pytest-args=-v --tb=short")
    assert read(_repo(tmp_path / "on", testing="package_doctests = true")) == (
        False,
        f"pytest-args=-o 'testpaths=tests my_pkg' -p timeout {LIMIT} -v --tb=short",
    )


def test_a_pinned_run_takes_the_same_arguments_unless_it_names_its_own(tmp_path):
    pinned = "[[tool.wads.ci.testing.pinned]]\nrequirements = ['a==1']\n"
    testing = f"package_doctests = true\n{pinned}{pinned}pytest_args = ['tests']"
    config = CIConfig.from_file(_repo(tmp_path, testing=testing))
    first, second = config.pinned_test_runs
    assert list(first.pytest_args) == config.pytest_args
    assert second.pytest_args == ("tests",)


def test_ci_local_installs_the_plugin_and_passes_the_same_arguments(tmp_path):
    config = CIConfig.from_file(_repo(tmp_path, testing="package_doctests = true"))
    steps = {s.name: s for s in plan_ci_local(tmp_path, config=config)}
    install = next(s for n, s in steps.items() if n.endswith("install pytest"))
    tests = next(s for n, s in steps.items() if n.endswith(": tests"))
    assert "pytest-timeout" in install.argv
    assert "testpaths=tests my_pkg" in tests.argv and LIMIT in tests.argv


@pytest.mark.parametrize(
    "own, plugin", [("", True), ("pytest_args = ['tests']", False)]
)
def test_ci_local_resolves_the_plugin_together_with_the_pins(tmp_path, own, plugin):
    """An old pinned pytest is not replaced by the one a new plugin wants."""
    pinned = (
        f"[[tool.wads.ci.testing.pinned]]\nname = 'old'\nrequirements = ['a==1']\n{own}"
    )
    root = _repo(tmp_path, testing=f"{ON}\n{pinned}")
    steps = plan_ci_local(root, config=CIConfig.from_file(root))
    (install,) = [s for s in steps if s.argv and "a==1" in s.argv]
    assert ("pytest-timeout" in install.argv) is plugin


@pytest.mark.skipif(os.name == "nt", reason="fake uv is a bash script")
def test_the_action_adds_the_plugin_to_the_pytest_that_is_there(tmp_path):
    steps = yaml.safe_load(ACTION.read_text(encoding="utf-8"))["runs"]["steps"]
    (script,) = [s["run"] for s in steps if s["name"] == "Install pytest-timeout"]
    bin_dir = tmp_path / ".venv" / "bin"
    bin_dir.mkdir(parents=True)
    (bin_dir / "activate").write_text(f'PATH="{bin_dir}:$PATH"\n')
    (bin_dir / "uv").write_text('#!/bin/bash\necho "$@" > uv.log\n')
    (bin_dir / "python").write_text("#!/bin/bash\necho 6.2.5\n")
    for tool in bin_dir.glob("[up]*"):
        tool.chmod(0o755)
    subprocess.run(["bash", "-e", "-c", script], cwd=tmp_path, check=True)
    log = (tmp_path / "uv.log").read_text()
    assert log == "pip install pytest-timeout pytest==6.2.5\n"


# --------------------------------------------------------------------------------------
# The action's own script, with a real pytest


def _run_action(root):
    """Run the action's "Run Tests" script on ``root``, as the workflow calls it."""
    steps = yaml.safe_load(ACTION.read_text(encoding="utf-8"))["runs"]["steps"]
    (script,) = [s["run"] for s in steps if s["name"] == "Run Tests"]
    config = CIConfig.from_file(root)
    inputs = {
        "root-dir": config.project_name,
        "pytest-args": " ".join(config.pytest_args),
        "exclude-paths": ",".join(config.exclude_paths),
        "coverage": "false",
    }
    for name, value in inputs.items():
        script = script.replace("${{ inputs.%s }}" % name, value)
    assert "${{" not in script
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    env.update(VIRTUAL_ENV=sys.prefix, GITHUB_ACTION_PATH=str(ACTION.parent))
    return subprocess.run(
        ["bash", "-c", script],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=100,
    )


posix = pytest.mark.skipif(os.name == "nt", reason="runs the action's bash script")


@posix
def test_the_action_collects_the_package_only_after_the_opt_in(tmp_path):
    before = _run_action(_repo(tmp_path / "off"))
    assert before.returncode == 0 and "1 passed" in before.stdout, before.stdout
    after = _run_action(_repo(tmp_path / "on", testing="package_doctests = true"))
    assert after.returncode == 0 and "2 passed" in after.stdout, after.stdout
    assert "my_pkg/m.py::my_pkg.m PASSED" in after.stdout


@posix
@pytest.mark.parametrize("entries", [["gone"], ["my_pkg/tests", "my_pkg"]])
def test_the_opt_in_never_collects_less(tmp_path, entries):
    root = _repo(
        tmp_path, testing=ON, pytest_table=f"testpaths = {json.dumps(entries)}"
    )
    (root / "my_pkg" / "tests").mkdir()
    (root / "my_pkg" / "tests" / "test_in.py").write_text("def test_in():\n    pass\n")
    done = _run_action(root)
    assert "my_pkg/m.py::my_pkg.m PASSED" in done.stdout, done.stdout
    assert "test_in.py::test_in PASSED" in done.stdout
    assert ("test_it.py::test_it PASSED" in done.stdout) is (entries == ["gone"])


@posix
def test_a_doctest_that_hangs_fails_and_the_others_still_run(tmp_path):
    testing = "package_doctests = true\ntest_timeout_seconds = 2"
    root = _repo(tmp_path, testing=testing)
    (root / "my_pkg" / "a_hangs.py").write_text(
        '"""\n>>> import threading\n>>> threading.Event().wait(90)\n"""\n'
    )
    done = _run_action(root)
    assert done.returncode == 1, done.stdout
    assert "Timeout" in done.stdout and "1 failed, 2 passed" in done.stdout


@posix
@pytest.mark.parametrize("own", [False, True])
def test_the_repositorys_own_doctest_flags_are_kept(tmp_path, own):
    flags = '\ndoctest_optionflags = ["NORMALIZE_WHITESPACE"]' if own else ""
    root = _repo(
        tmp_path,
        testing="package_doctests = true",
        pytest_table='testpaths = ["tests"]' + flags,
    )
    # passes with NORMALIZE_WHITESPACE only, which is not among wads' default flags
    (root / "my_pkg" / "m.py").write_text('"""\n>>> print("a  b")\na b\n"""\n')
    result = "PASSED" if own else "FAILED"
    assert f"my_pkg/m.py::my_pkg.m {result}" in _run_action(root).stdout


@posix
def test_a_doctest_file_can_be_left_out(tmp_path):
    testing = 'package_doctests = true\nexclude_paths = ["my_pkg/broken.py"]'
    root = _repo(tmp_path, testing=testing)
    (root / "my_pkg" / "broken.py").write_text("import nothing_like_it\n")
    done = _run_action(root)
    assert done.returncode == 0 and "2 passed" in done.stdout, done.stdout


def test_the_hidden_doctests_are_not_reported_to_who_opted_in(tmp_path):
    root = _repo(tmp_path, testing="package_doctests = true")
    config = CIConfig.from_file(root)
    assert doctests_hidden_by_testpaths(config.data, root) == []
    config.data["tool"]["wads"]["ci"]["testing"]["package_doctests"] = False
    assert doctests_hidden_by_testpaths(config.data, root) == ["my_pkg"]
