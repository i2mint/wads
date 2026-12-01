"""fix_docs_ignore removes the legacy docs/* line safely (i2mint/wads#249)."""

import subprocess

from wads.docs_ignore import fix_docs_ignore


def _repo(tmp_path, gitignore):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text(gitignore)
    return tmp_path


def test_clean_repo_is_left_alone(tmp_path):
    assert fix_docs_ignore(_repo(tmp_path, "*.pyc\n"))["status"] == "clean"


def test_legacy_line_is_replaced_and_build_stays_ignored(tmp_path):
    repo = _repo(tmp_path, "*.pyc\ndocs/*\n")
    (repo / "docs" / "_build").mkdir(parents=True)
    (repo / "docs" / "_build" / "x.html").write_text("")
    assert fix_docs_ignore(repo)["status"] == "planned"
    assert (repo / ".gitignore").read_text() == "*.pyc\ndocs/*\n"  # plan only
    assert fix_docs_ignore(repo, apply=True)["status"] == "fixed"
    assert (repo / ".gitignore").read_text() == "*.pyc\ndocs/_build/\n"


def test_exposed_hand_written_docs_block_the_change(tmp_path):
    repo = _repo(tmp_path, "docs/*\n")
    (repo / "docs").mkdir()
    (repo / "docs" / "guide.md").write_text("hand-written")
    result = fix_docs_ignore(repo, apply=True)
    assert result["status"] == "blocked" and result["exposed"] == ["docs/guide.md"]
    assert (repo / ".gitignore").read_text() == "docs/*\n"
    assert fix_docs_ignore(repo, apply=True, force=True)["status"] == "fixed"
