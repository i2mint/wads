"""``wads.import_timing.time_imports`` (issue #207): warm, isolated, error-tolerant."""

import os
import subprocess

import pytest

from wads.import_timing import fastest_import, time_imports, time_imports_once


def test_a_clean_module_gets_seconds_and_a_broken_one_an_error():
    times = time_imports(["json", "no_such_module_xyz"], repeats=2)
    assert "error" not in times["json"] and times["json"]["seconds"] >= 0
    assert times["no_such_module_xyz"]["error"].startswith("ModuleNotFoundError")


def test_nothing_to_time_runs_nothing():
    assert time_imports([]) == {}


def test_the_working_directory_is_empty_so_nothing_shadows_a_module(
    tmp_path, monkeypatch
):
    (tmp_path / "json.py").write_text("raise RuntimeError('shadowed')\n")
    monkeypatch.chdir(tmp_path)
    assert "error" not in time_imports(["json"], repeats=1)["json"]


def test_a_module_that_prints_cannot_corrupt_the_result(tmp_path):
    pkg = tmp_path / "noisy_mod_207.py"
    pkg.write_text("print('{not json')\n")
    env = {**os.environ, "PYTHONPATH": str(tmp_path)}
    assert (
        "error"
        not in time_imports(["noisy_mod_207"], repeats=1, env=env)["noisy_mod_207"]
    )


#: What importing ``shared_dep_207`` costs, in seconds: more than ``DFLT_TIMEOUT``, so no
#: pause of the machine can be taken for it.
_SHARED_COST = 1000


def test_preload_is_not_charged_and_shared_dependencies_go_to_the_first(tmp_path):
    """The dependency moves the child's clock forward rather than sleep (#309)."""
    (tmp_path / "shared_dep_207.py").write_text(
        "import time\n"
        "clock = time.perf_counter\n"
        f"time.perf_counter = lambda: clock() + {_SHARED_COST}\n"
    )
    (tmp_path / "a_207.py").write_text("import shared_dep_207\n")
    (tmp_path / "b_207.py").write_text("import shared_dep_207\n")
    env = {**os.environ, "PYTHONPATH": str(tmp_path)}
    both = time_imports_once(["a_207", "b_207"], env=env)
    assert both["a_207"]["seconds"] >= _SHARED_COST > both["b_207"]["seconds"]
    pre = time_imports_once(["a_207"], env=env, preload=["shared_dep_207"])
    assert pre["a_207"]["seconds"] < _SHARED_COST
    # the public function passes preload through too
    warm = time_imports(["a_207"], repeats=1, env=env, preload=["shared_dep_207"])
    assert warm["a_207"]["seconds"] < _SHARED_COST


def test_fastest_import_takes_the_minimum_clean_run_and_an_error_only_when_none_is_clean():
    runs = [
        {"m": {"seconds": 0.3}},
        {"m": {"seconds": 0.1}},
        {"m": {"seconds": 0.0, "error": "X: y"}},
    ]
    assert fastest_import("m", runs) == {"seconds": 0.1}
    assert fastest_import("m", runs[2:]) == {"seconds": 0.0, "error": "X: y"}


def test_an_interpreter_that_dies_without_a_result_raises():
    with pytest.raises(RuntimeError, match="without writing a result"):
        # a preload that cannot import kills the child before it writes anything
        time_imports_once(["json"], preload=["no_such_preload_xyz"])


def test_a_hung_import_times_out(tmp_path):
    (tmp_path / "hang_207.py").write_text("import time; time.sleep(30)\n")
    with pytest.raises(subprocess.TimeoutExpired):
        time_imports(
            ["hang_207"],
            repeats=1,
            timeout=1,
            env={**os.environ, "PYTHONPATH": str(tmp_path)},
        )
