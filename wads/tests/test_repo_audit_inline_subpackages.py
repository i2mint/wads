"""An inline uv CI cannot release [[tool.wads.ci.packages]]; the audit says so (i2mint/wads#253)."""

from pathlib import Path

from wads import github_ci_uv_path, github_ci_uv_stub_path
from wads.repo_audit import audit_repo

_PYPROJECT = (
    '[project]\nname = "pkg"\nversion = "0.1.0"\n\n'
    '[[tool.wads.ci.packages]]\ndir = "rust"\n'
)


def _findings(tmp_path, workflow_path):
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text(
        Path(workflow_path).read_text()
    )
    (tmp_path / "pyproject.toml").write_text(_PYPROJECT)
    report = audit_repo(tmp_path, network=False)
    return [f for f in report["findings"] if "subpackage jobs" in f["summary"]]


def test_inline_ci_with_subpackages_is_flagged(tmp_path):
    (finding,) = _findings(tmp_path, github_ci_uv_path)
    assert finding["severity"] == "HIGH" and "rust" in finding["summary"]


def test_stub_with_subpackages_is_fine(tmp_path):
    assert _findings(tmp_path, github_ci_uv_stub_path) == []
