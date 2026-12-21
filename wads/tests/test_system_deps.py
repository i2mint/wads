"""Quick test to verify system dependencies functionality."""

import sys

import pytest

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

from wads.ci_config import CIConfig


def test_system_deps_list():
    """Test system dependencies as a simple list (Ubuntu only)."""
    pyproject_data = {
        "project": {"name": "test-project"},
        "tool": {
            "wads": {
                "ci": {"testing": {"system_dependencies": ["ffmpeg", "libsndfile1"]}}
            }
        },
    }

    config = CIConfig(pyproject_data)

    # Check property
    assert config.system_dependencies == ["ffmpeg", "libsndfile1"]

    # Check normalization
    normalized = config._normalize_system_deps()
    assert normalized == {
        "ubuntu": ["ffmpeg", "libsndfile1"],
        "macos": [],
        "windows": [],
    }

    print("✅ test_system_deps_list passed")


def test_system_deps_dict():
    """Test system dependencies as a platform-specific dict."""
    pyproject_data = {
        "project": {"name": "test-project"},
        "tool": {
            "wads": {
                "ci": {
                    "testing": {
                        "system_dependencies": {
                            "ubuntu": ["ffmpeg", "libsndfile1"],
                            "macos": ["ffmpeg", "libsndfile"],
                            "windows": ["ffmpeg"],
                        }
                    }
                }
            }
        },
    }

    config = CIConfig(pyproject_data)

    # Check normalization
    normalized = config._normalize_system_deps()
    assert normalized == {
        "ubuntu": ["ffmpeg", "libsndfile1"],
        "macos": ["ffmpeg", "libsndfile"],
        "windows": ["ffmpeg"],
    }

    # Check Windows validation job
    windows_job = config.generate_windows_validation_job()
    assert "choco install -y ffmpeg" in windows_job

    print("✅ test_system_deps_dict passed")


def test_no_system_deps():
    """Test that no system deps means an empty list and no Windows job steps."""
    pyproject_data = {
        "project": {"name": "test-project"},
        "tool": {"wads": {"ci": {"testing": {}}}},
    }

    config = CIConfig(pyproject_data)

    assert config.system_dependencies == []

    print("✅ test_no_system_deps passed")


def test_ci_template_substitutions():
    """Test the template substitutions: no legacy pre-test placeholder, Python versions render."""
    pyproject_data = {
        "project": {"name": "test-project"},
        "tool": {
            "wads": {
                "ci": {
                    "testing": {
                        "system_dependencies": ["ffmpeg"],
                        "python_versions": ["3.10", "3.12"],
                    }
                }
            }
        },
    }

    config = CIConfig(pyproject_data)
    substitutions = config.to_ci_template_substitutions()

    # The legacy #PRE_TEST_STEPS# placeholder is gone: run-tests-uv runs pre_test (#203/#227)
    assert "#PRE_TEST_STEPS#" not in substitutions
    assert substitutions["#PYTHON_VERSIONS#"] == '["3.10", "3.12"]'

    print("✅ test_ci_template_substitutions passed")


if __name__ == "__main__":
    test_system_deps_list()
    test_system_deps_dict()
    test_no_system_deps()
    test_ci_template_substitutions()

    print("\n" + "=" * 60)
    print("✅ All tests passed!")
    print("=" * 60)


@pytest.mark.parametrize(
    "value, shown",
    [
        ('["ffmpeg"]', "(ffmpeg)"),
        ('{ubuntu = ["ffmpeg"], macos = "sox"}', "(ubuntu: ffmpeg, macos: sox)"),
        ('{ubuntu = 3}', "(ubuntu: 3)"),
        ('"ffmpeg libsndfile1"', "(ffmpeg libsndfile1)"),
        ("true", "(True)"),
    ],
)
def test_legacy_system_dependencies_are_reported_never_fatal(
    tmp_path, monkeypatch, capsys, value, shown
):
    """#298: CI never installs [tool.wads.ci.testing].system_dependencies; say so, and
    never fail the setup job or ``wads ci-local`` over a diagnostic."""
    import io

    from wads.ci_local import RunResult, run_ci_local
    from wads.scripts.read_ci_config import read_and_export_ci_config

    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "demo"\nversion = "0.1.0"\n\n'
        f"[tool.wads.ci.testing]\nsystem_dependencies = {value}\n"
    )
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    monkeypatch.setenv("GITHUB_ENV", str(tmp_path / "env"))
    assert read_and_export_ci_config(str(tmp_path)) == 0
    lines = [
        line
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("::warning title=system_dependencies ignored::")
    ]
    assert len(lines) == 1 and f"system_dependencies {shown} is not installed" in lines[0]
    out = io.StringIO()
    run_ci_local(tmp_path, runner=lambda argv, **kw: RunResult(0), environ={}, out=out)
    assert f"system_dependencies {shown} is not installed by CI" in out.getvalue()
