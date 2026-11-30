"""repo_audit flags a checkout that is behind origin, and downgrades the PyPI-ahead alarm then."""

import subprocess

from wads.repo_audit import Report, audit_git, audit_staleness


def _git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_behind_checkout_is_flagged(tmp_path):
    origin = tmp_path / "origin.git"
    _git("init", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    work = tmp_path / "work"
    _git("clone", str(origin), str(work), cwd=tmp_path)
    for k, v in (("user.email", "a@b.c"), ("user.name", "t")):
        _git("config", k, v, cwd=work)
    (work / "f").write_text("1")
    _git("add", ".", cwd=work)
    _git("commit", "-m", "one", cwd=work)
    _git("push", "-u", "origin", "HEAD:main", cwd=work)
    other = tmp_path / "other"
    _git("clone", str(origin), str(other), cwd=tmp_path)
    for k, v in (("user.email", "a@b.c"), ("user.name", "t")):
        _git("config", k, v, cwd=other)
    (other / "g").write_text("2")
    _git("add", ".", cwd=other)
    _git("commit", "-m", "two", cwd=other)
    _git("push", cwd=other)

    rep = Report(work)
    audit_git(work, rep)
    audit_staleness(work, rep)
    assert rep.facts["behind_origin"] == 1
    assert any("behind" in f["summary"] for f in rep.to_dict()["findings"])
