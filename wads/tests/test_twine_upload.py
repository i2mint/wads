"""What ``twine_upload_dist`` says when twine refused the metadata of what was built.

Nothing is uploaded: the process that would run twine is a fake.
"""

import subprocess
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
