"""The repo audit flags an inline uv CI that predates the [skip publish] marker (i2mint/wads#262)."""

from pathlib import Path

from wads import github_ci_uv_path
from wads.repo_audit import audit_repo

INLINE = Path(github_ci_uv_path).read_text()


def _flagged(tmp_path, text):
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text(text)
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nversion = "0.1.0"\n'
    )
    report = audit_repo(tmp_path, network=False)
    return [f for f in report["findings"] if "[skip publish]` marker" in f["summary"]]


def test_the_current_inline_template_is_not_old_shape(tmp_path):
    assert _flagged(tmp_path, INLINE) == []


def test_an_inline_copy_without_the_skip_marker_step_is_flagged(tmp_path):
    old = INLINE.replace("SKIP_PUBLISH_MARKER", "SOMETHING_ELSE")
    assert len(_flagged(tmp_path, old)) == 1


def test_a_comment_mentioning_the_marker_does_not_hide_the_old_shape(tmp_path):
    old = INLINE.replace("SKIP_PUBLISH_MARKER", "SOMETHING_ELSE")
    assert len(_flagged(tmp_path, old + "\n# SKIP_PUBLISH_MARKER: ${{ todo }}\n")) == 1


def test_a_hand_written_uv_workflow_is_not_a_wads_copy(tmp_path):
    hand = (
        "name: ci\non: [push]\njobs:\n  t:\n    runs-on: ubuntu-latest\n    steps:\n"
        "      - uses: actions/checkout@v4\n      - uses: astral-sh/setup-uv@v6\n"
        "      - run: uv run pytest\n"
    )
    assert _flagged(tmp_path, hand) == []
