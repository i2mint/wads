"""README blocks run with real annotations, not ones postponed by the runner's own __future__ import."""

import importlib.util
import signal
from pathlib import Path

import pytest

_PATH = (
    Path(__file__).parents[1]
    / "data/skills/wads-docs-coverage/scripts/readme_runner.py"
)


def _load():
    spec = importlib.util.spec_from_file_location("_readme_runner_under_test", _PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_exec_block_annotations_are_not_postponed():
    rr = _load()
    text = "```python\ndef f(x: int): ...\nassert f.__annotations__['x'] is int\n```\n"
    blocks = rr.extract_blocks(text)
    results = rr.run_blocks(blocks, "README.md", 10)
    assert [r["status"] for r in results] == ["PASS"], results


def test_future_import_in_earlier_block_is_honoured():
    rr = _load()
    text = (
        "```python\nfrom __future__ import annotations\n```\n\n"
        "```python\ndef g(x: Later): ...\nclass Later: ...\n```\n"
    )
    results = rr.run_blocks(rr.extract_blocks(text), "README.md", 10)
    assert [r["status"] for r in results] == ["PASS", "PASS"], results


def test_dataclass_with_string_annotations_runs_and_module_is_cleaned_up():
    import sys

    rr = _load()
    text = (
        "```python\nfrom dataclasses import dataclass\n\n@dataclass\nclass N:\n"
        "    nxt: 'N' = None\n```\n\n"
        "```python\n>>> N().nxt is None\nTrue\n```\n"
    )
    results = rr.run_blocks(rr.extract_blocks(text), "README.md", 10)
    assert [r["status"] for r in results] == ["PASS", "PASS"], results
    assert "__readme__" not in sys.modules


@pytest.mark.skipif(not hasattr(signal, "SIGALRM"), reason="timeouts are Unix-only")
def test_hanging_block_is_a_skip_with_reason():
    rr = _load()
    text = "```python\nimport time\ntime.sleep(5)\n```\n"
    results = rr.run_blocks(rr.extract_blocks(text), "README.md", 1)
    assert results[0]["status"] == "SKIP"
    assert "timeout" in results[0]["skip_reason"]


def test_project_python_prefers_the_repo_venv(tmp_path, monkeypatch):
    rr = _load()
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    assert rr.project_python(tmp_path) is None
    py = tmp_path / ".venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("")
    assert rr.project_python(tmp_path) == str(py)


def test_an_explicit_python_marks_the_rerun_as_a_child(tmp_path, monkeypatch):
    """#288: --python re-runs once; the child must not auto-detect the repo's .venv again."""
    import sys

    rr = _load()
    (tmp_path / "README.md").write_text("```python\nx = 1\n```\n")
    seen = {}

    def fake_call(cmd, env=None):
        seen["env"] = env["_README_RUNNER_CHILD"]
        return 0

    monkeypatch.delenv("_README_RUNNER_CHILD", raising=False)
    monkeypatch.setattr(rr.subprocess, "call", fake_call)
    other = tmp_path / "other-python"
    other.write_text("")
    assert rr.main([str(tmp_path), "--python", str(other)]) == 0
    assert seen["env"] == "1"
    monkeypatch.delenv("_README_RUNNER_CHILD", raising=False)


def test_the_child_never_reruns_again(tmp_path, monkeypatch):
    """A child (marker set) runs in place even when --python=... still names another interpreter."""
    rr = _load()
    (tmp_path / "README.md").write_text("```python\nx = 1\n```\n")
    monkeypatch.setenv("_README_RUNNER_CHILD", "1")
    monkeypatch.setattr(rr.subprocess, "call", lambda *a, **k: pytest.fail("looped"))
    assert rr.main([str(tmp_path), "--python=python3"]) in (0, 1)
