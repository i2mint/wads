"""CIConfig.project_name defaults to the import package directory, not the distribution name."""

from wads.ci_config import CIConfig

_DATA = {"project": {"name": "heed-feedback"}}


def _pkg(root, name):
    (root / name).mkdir(parents=True)
    (root / name / "__init__.py").write_text("")


def test_dist_name_maps_to_underscore_package(tmp_path):
    _pkg(tmp_path, "heed_feedback")
    assert CIConfig(_DATA, root=tmp_path).project_name == "heed_feedback"


def test_src_layout(tmp_path):
    _pkg(tmp_path / "src", "heed_feedback")
    assert CIConfig(_DATA, root=tmp_path).project_name == "src/heed_feedback"


def test_explicit_setting_wins(tmp_path):
    _pkg(tmp_path, "heed_feedback")
    data = {**_DATA, "tool": {"wads": {"ci": {"project_name": "heed"}}}}
    assert CIConfig(data, root=tmp_path).project_name == "heed"


def test_no_matching_dir_falls_back_to_dist_name(tmp_path):
    assert CIConfig(_DATA, root=tmp_path).project_name == "heed-feedback"
    assert CIConfig(_DATA).project_name == "heed-feedback"


def test_from_file(tmp_path):
    _pkg(tmp_path, "heed_feedback")
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "heed-feedback"\n')
    assert CIConfig.from_file(tmp_path).project_name == "heed_feedback"
