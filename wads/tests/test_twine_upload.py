"""What ``twine_upload_dist`` says when twine refused the metadata of what was built,
and what ``pack`` leaves alone when the upload failed.

Nothing is uploaded: the process that would run twine is a fake.
"""

import pathlib
import subprocess
import sys
import zipfile

import pytest

from wads import pack


@pytest.fixture
def built(tmp_path, monkeypatch):
    """``built(version, returncode)``: a package with one wheel, and twine's answer."""
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "pkg"

    def build(metadata_version, returncode):
        for name in ("dist", "pkg"):
            (folder / name).mkdir(parents=True)
        (folder / "pkg" / "__init__.py").touch()
        with zipfile.ZipFile(folder / "dist" / "pkg-1-py3-none-any.whl", "w") as z:
            text = f"Metadata-Version: {metadata_version}\nName: pkg\nVersion: 1\n"
            z.writestr("pkg-1.dist-info/METADATA", text)
        monkeypatch.setattr(
            pack.subprocess,
            "run",
            lambda command, **_: subprocess.CompletedProcess(command, returncode),
        )
        return str(folder)

    return build


def test_metadata_newer_than_packaging_says_what_to_upgrade(built, capsys):
    pack.twine_upload_dist(built("9.9", 1))
    said = capsys.readouterr().out
    assert "metadata version 9.9" in said and "pip install -U packaging" in said


@pytest.mark.parametrize("metadata_version, returncode", [("2.1", 1), ("9.9", 0)])
def test_another_failure_or_none_says_nothing_of_it(
    built, capsys, metadata_version, returncode
):
    pack.twine_upload_dist(built(metadata_version, returncode))
    assert "packaging" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "entries",
    [
        None,
        {},
        {"pkg-1.dist-info/METADATA": "Name: pkg\n"},
        {"pkg-1.dist-info/METADATA": "", "pkg/_vendor/x-1.dist-info/METADATA": ""},
    ],
    ids=["no archive", "no metadata", "no version", "one bundled"],
)
def test_a_wheel_that_says_nothing_hides_no_failure(built, capsys, entries):
    folder = pathlib.Path(built("9.9", 1))
    odd = folder / "dist" / "odd-1-py3-none-any.whl"
    if entries is None:
        odd.write_bytes(b"cut short")
    else:
        with zipfile.ZipFile(odd, "w") as archive:
            for name, text in entries.items():
                archive.writestr(name, text)
    pack.twine_upload_dist(str(folder))
    said = capsys.readouterr().out
    assert said.count("metadata version") == said.count("metadata version 9.9") == 1


def test_a_packaging_without_metadata_hides_no_failure(built, capsys, monkeypatch):
    monkeypatch.setitem(sys.modules, "packaging.metadata", None)
    pack.twine_upload_dist(built("9.9", 1))
    assert "metadata version" not in capsys.readouterr().out


def _git(folder, *arguments):
    return subprocess.check_output(["git", *arguments], cwd=folder, text=True)


@pytest.fixture
def released(tmp_path, monkeypatch):
    """``released(returncode, *arguments)``: runs ``pack`` on a package with a git remote.

    Building is a fake, and so is twine, which answers ``returncode``. Returns the folder.
    """
    for who in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{who}_NAME", "t")
        monkeypatch.setenv(f"GIT_{who}_EMAIL", "t@example.com")
    folder = tmp_path / "pkg"
    (folder / "pkg").mkdir(parents=True)
    (folder / "pkg" / "__init__.py").touch()
    (folder / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nversion = "0.1.0"\n'
        '[project.urls]\nHomepage = "https://example.com/pkg"\n'
    )
    (folder / ".gitignore").write_text("dist/\n")
    _git(tmp_path, "init", "-q", "--bare", "remote.git")
    _git(folder, "init", "-q", "-b", "main")
    _git(folder, "add", ".")
    _git(folder, "commit", "-q", "-m", "first")
    _git(folder, "remote", "add", "origin", str(tmp_path / "remote.git"))
    _git(folder, "push", "-q", "-u", "origin", "main")

    def build(pkg_dir):
        (folder / "dist").mkdir(exist_ok=True)
        (folder / "dist" / f"pkg-{pack.get_project_version(pkg_dir)}.tar.gz").touch()

    monkeypatch.setattr(pack, "run_setup", build)
    real_run = subprocess.run

    def make(returncode, *arguments):
        def run(command, **kwargs):
            if "twine" in command:
                files = sorted(p.name for p in (folder / "dist").glob("*"))
                make.uploads.append((command[command.index("upload") + 1 : -1], files))
                return subprocess.CompletedProcess(command, returncode)
            return real_run(command, **kwargs)

        monkeypatch.setattr(pack.subprocess, "run", run)
        monkeypatch.setattr(sys, "argv", ["pack", *arguments, str(folder)])
        pack.main()

    make.folder = folder
    make.uploads = []  # (options, files) of each call of twine
    return make


GO = ("go", "--publish-docs-to", "", "--answer-yes-to-all-prompts")


def _state(folder):
    """The subjects of the pushed commits, and whether what was built is still there."""
    subjects = _git(folder, "log", "--format=%s", "origin/main").splitlines()
    return subjects, (folder / "dist" / "pkg-0.1.1.tar.gz").exists()


def test_go_stops_at_a_failed_upload(released, monkeypatch):
    docs = []
    monkeypatch.setattr(pack, "generate_and_publish_docs", lambda *a: docs.append(a))
    with pytest.raises(SystemExit) as stopped:
        released(3, "go", "--answer-yes-to-all-prompts")
    said = stopped.value.code
    assert "exit code: 3" in said and "in the config file is now 0.1.1." in said
    assert "Nothing was committed" in said and "--options-str=--skip-existing" in said
    assert f"with: pack twine-upload-dist {released.folder}\nthen commit" in said
    assert _git(released.folder, "log", "--format=%s").splitlines() == ["first"]
    assert _state(released.folder) == (["first"], True)
    assert not docs


def test_go_commits_after_an_upload(released):
    with pytest.raises(SystemExit) as stopped:
        released(0, *GO)
    assert not stopped.value.code
    subjects, built = _state(released.folder)
    assert subjects == ["0.1.1:", "first"] and not built


def test_what_a_failed_upload_left_is_not_uploaded_with_the_next_version(released):
    for returncode in (1, 0):
        with pytest.raises(SystemExit):
            released(returncode, *GO)
    assert released.uploads == [([], ["pkg-0.1.1.tar.gz"]), ([], ["pkg-0.1.2.tar.gz"])]


def test_the_options_reach_twine_and_a_password_is_not_printed(released, capsys):
    options = "--repository testpypi -p hunter2"
    with pytest.raises(SystemExit) as stopped:
        released(1, *GO, f"--twine-upload-options-str={options}")
    assert released.uploads == [(options.split(), ["pkg-0.1.1.tar.gz"])]
    assert "--options-str=<the options given here>" in stopped.value.code
    said = capsys.readouterr()
    assert "hunter2" not in stopped.value.code + said.out + said.err


def test_keep_dist_pkgs_keeps_what_was_there(released):
    (released.folder / "dist").mkdir()
    (released.folder / "dist" / "pkg-0.1.0.tar.gz").touch()
    with pytest.raises(SystemExit):
        released(0, *GO, "--keep-dist-pkgs", "--skip-git-commit")
    assert len(list((released.folder / "dist").iterdir())) == 2


def test_go_called_from_python_raises(released, monkeypatch):
    monkeypatch.setattr(pack, "twine_upload_dist", lambda pkg_dir, **_: 1)
    with pytest.raises(pack.UploadFailed):
        pack.go(released.folder, publish_docs_to=None, verbose=False)


@pytest.mark.parametrize("returncode", [0, 3])
def test_the_upload_command_exits_with_an_error_when_twine_failed(
    released, capsys, returncode
):
    with pytest.raises(SystemExit) as stopped:
        released(returncode, "twine-upload-dist")
    assert bool(stopped.value.code) == bool(returncode)
    assert capsys.readouterr().out.count("\n") == 1  # the heading, and no "None" or "0"
