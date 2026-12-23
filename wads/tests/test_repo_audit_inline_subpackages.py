"""An old copy of the inline uv CI cannot release [[tool.wads.ci.packages]]; the audit says so
(i2mint/wads#253). Today's template can (i2mint/wads#200)."""

from pathlib import Path

from wads import github_ci_uv_path, github_ci_uv_stub_path
from wads.repo_audit import audit_repo

_PYPROJECT = (
    '[project]\nname = "pkg"\nversion = "0.1.0"\n\n'
    '[[tool.wads.ci.packages]]\ndir = "rust"\n'
)


def _findings(tmp_path, workflow_path, *, edit=lambda text: text):
    (tmp_path / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text(
        edit(Path(workflow_path).read_text())
    )
    (tmp_path / "pyproject.toml").write_text(_PYPROJECT)
    report = audit_repo(tmp_path, network=False)
    return [f for f in report["findings"] if "subpackage jobs" in f["summary"]]


def test_an_old_inline_ci_with_subpackages_is_flagged(tmp_path):
    def before(text):
        start = text.index("  subpackage-release:")
        return text[:start] + text[text.index("  github-pages:") :]

    (finding,) = _findings(tmp_path, github_ci_uv_path, edit=before)
    assert finding["severity"] == "HIGH" and "rust" in finding["summary"]


def test_an_old_inline_ci_beside_a_workflow_that_releases_them_is_fine(tmp_path):
    def before(text):
        return text.replace("/subpackage-release.yml@", "/other.yml@")

    folder = tmp_path / ".github" / "workflows"
    assert len(_findings(tmp_path, github_ci_uv_path, edit=before)) == 1
    call = "uses: i2mint/wads/.github/workflows/subpackage-release.yml@master"
    (folder / "a_folder.yml").mkdir()  # which nothing can read
    (folder / "rust.yml").write_text(
        f"jobs:\n  rust:\n    {call}\n".replace("i2mint", "me")
    )
    assert len(_findings(tmp_path, github_ci_uv_path, edit=before)) == 1
    (folder / "rust.yml").write_text(f"jobs:\n  rust:\n    {call}\n")
    assert _findings(tmp_path, github_ci_uv_path, edit=before) == []


def test_todays_inline_ci_with_subpackages_is_fine(tmp_path):
    assert _findings(tmp_path, github_ci_uv_path) == []


def test_stub_with_subpackages_is_fine(tmp_path):
    assert _findings(tmp_path, github_ci_uv_stub_path) == []
