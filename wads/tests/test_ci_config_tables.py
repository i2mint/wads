"""A ``[tool.wads.ci]`` section that is not a table is a named error (i2mint/wads#301)."""

import pytest

from wads.ci_config import CIConfig
from wads.ci_local import ci_local
from wads.install_system_deps import read_system_deps
from wads.scripts.read_ci_config import read_and_export_ci_config

HEAD = '[project]\nname = "demo"\nversion = "0.1.0"\n\n'


def _repo(tmp_path, toml):
    (tmp_path / "pyproject.toml").write_text(HEAD + toml)
    return tmp_path


@pytest.mark.parametrize(
    "toml, named",
    [
        ('[tool.wads.ci]\ntesting = "x"\n', "[tool.wads.ci.testing]"),
        ("[tool.wads.ci]\ncommands = [1]\n", "[tool.wads.ci.commands]"),
        ('[tool.wads]\nci = "x"\n', "[tool.wads.ci]"),
        ("[tool]\nwads = 3\n", "[tool.wads]"),
        ('[tool.wads.ci.quality]\nruff = "x"\n', "[tool.wads.ci.quality.ruff]"),
        ('[tool.wads.ci.env]\ndefaults = "x"\n', "[tool.wads.ci.env.defaults]"),
        ('[tool.wads]\nlicence = "x"\n', "[tool.wads.licence]"),
        ('[tool.wads]\nops = "x"\n', "[tool.wads.ops]"),
        ('[tool.wads.ci.env]\nsecret_aliases = 3\n', "[tool.wads.ci.env.secret_aliases]"),
        ('[tool.wads.ci.quality]\nblack = "x"\n', "[tool.wads.ci.quality.black]"),
        ('[tool.wads.ci]\nversion = "1.0"\n', "[tool.wads.ci.version]"),
    ],
)
def test_a_non_table_section_names_itself_everywhere(tmp_path, monkeypatch, capsys, toml, named):
    repo = _repo(tmp_path, toml)
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    monkeypatch.setenv("GITHUB_ENV", str(tmp_path / "env"))
    with pytest.raises(ValueError, match=r"^\[.*\] must be a table"):
        CIConfig.from_file(repo)
    assert read_and_export_ci_config(str(repo)) == 1
    out = capsys.readouterr()
    assert f"::error title=CI config::pyproject.toml: {named} must be a table" in out.out
    assert "Traceback" not in out.out + out.err
    with pytest.raises(SystemExit) as stop:
        ci_local(str(repo))
    assert named in str(stop.value) and "Traceback" not in str(stop.value)


@pytest.mark.parametrize(
    "toml",
    [
        "[tool.wads.ci.env]\ndefaults = []\n",
        "[tool.wads.ci.env]\nsecret_aliases = []\n",
        "[tool.wads]\nops = []\n",
    ],
)
def test_an_empty_list_that_says_none_is_no_error(tmp_path, monkeypatch, toml):
    repo = _repo(tmp_path, toml)
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    monkeypatch.setenv("GITHUB_ENV", str(tmp_path / "env"))
    config = CIConfig.from_file(repo)
    assert config.env_vars_defaults == config.env_secret_aliases == {}
    assert config.ops == read_system_deps(repo / "pyproject.toml") == {}
    assert read_and_export_ci_config(str(repo)) == 0


def test_valid_non_table_looking_sections_still_load(tmp_path):
    repo = _repo(
        tmp_path,
        '[tool.wads.ci]\nproject_name = "demo"\n\n'
        '[[tool.wads.ci.packages]]\ndir = "sub"\n\n'
        '[tool.wads.ci.version]\nsync = ["ts/package.json"]\n\n'
        '[[tool.wads.ci.testing.pinned]]\nname = "old"\nrequirements = ["x==1"]\n',
    )
    assert CIConfig.from_file(repo).project_name == "demo"


def test_an_unrelated_value_error_is_not_blamed_on_pyproject(tmp_path, monkeypatch):
    import wads.ci_local as module

    def boom(*args, **kwargs):
        raise ValueError("Expecting value: line 1 column 1 (char 0)")

    monkeypatch.setattr(module, "run_ci_local", boom)
    repo = _repo(tmp_path, "")
    with pytest.raises(ValueError, match="Expecting value"):
        module.ci_local(str(repo))
