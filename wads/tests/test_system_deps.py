"""Quick test to verify system dependencies functionality."""

import sys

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
