"""i2mint/wads#253: warn when [[tool.wads.ci.packages]] meets an inline CI workflow."""

from wads.ci_config import subpackages_without_reusable_workflow
from wads.scripts.read_ci_config import read_and_export_ci_config

PYPROJECT = (
    '[project]\nname = "pkg"\nversion = "0.1.0"\n'
    '[[tool.wads.ci.packages]]\ndir = "rust"\n'
)


def _repo(tmp_path, workflow=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "pyproject.toml").write_text(PYPROJECT)
    (tmp_path / "rust").mkdir()
    (tmp_path / "rust" / "pyproject.toml").write_text(
        '[project]\nname = "pkg-rust"\nversion = "0.1.0"\n'
        '[build-system]\nrequires = ["maturin>=1,<2"]\nbuild-backend = "maturin"\n'
    )
    if workflow is not None:
        wf = tmp_path / ".github" / "workflows"
        wf.mkdir(parents=True)
        (wf / "ci.yml").write_text(workflow)
    return tmp_path


def _warnings(repo, monkeypatch, capsys):
    for var in ("GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_STEP_SUMMARY"):
        monkeypatch.delenv(var, raising=False)
    assert read_and_export_ci_config(repo) == 0
    return [l for l in capsys.readouterr().out.splitlines() if "Subpackages not released" in l]


def test_an_inline_workflow_warns(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path, "jobs:\n  validation: {}\n")
    assert len(_warnings(repo, monkeypatch, capsys)) == 1


def test_the_stub_is_quiet(tmp_path, monkeypatch, capsys):
    repo = _repo(tmp_path, "jobs:\n  ci:\n    uses: i2mint/wads/.github/workflows/uv-ci.yml@master\n")
    assert _warnings(repo, monkeypatch, capsys) == []


def test_no_workflow_files_or_no_packages_is_quiet(tmp_path):
    assert subpackages_without_reusable_workflow({"tool": {"wads": {"ci": {"packages": [{}]}}}}, tmp_path) is False
    assert subpackages_without_reusable_workflow({}, tmp_path) is False


def test_the_shipped_templates_are_quiet_and_a_name_in_a_comment_is_not_a_call(
    tmp_path, monkeypatch, capsys
):
    import wads

    data = __import__("pathlib").Path(wads.__file__).parent / "data"
    inline = (data / "github_ci_uv.yml").read_text()
    stub = (data / "github_ci_uv_stub.yml").read_text().replace("@master", "@0.2.15")
    old = "".join(
        line
        for line in inline.splitlines(keepends=True)
        if "uses: i2mint/wads/.github/workflows/" not in line
    )
    assert "uv-ci.yml" in old and "subpackage-release.yml" in old
    assert len(_warnings(_repo(tmp_path / "old", old), monkeypatch, capsys)) == 1
    assert _warnings(_repo(tmp_path / "a", inline), monkeypatch, capsys) == []
    assert _warnings(_repo(tmp_path / "b", stub), monkeypatch, capsys) == []
