"""What ``twine_upload_dist`` says when twine refused the metadata of what was built.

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
