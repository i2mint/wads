"""CI releases a public repository by default, any other only when ``pyproject.toml`` says
``[tool.wads.ci.publish] enabled = true``: a release on PyPI can be read by anybody.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import wads
from wads import ci_local
from wads.ci_config import CIConfig

ROOT = Path(wads.__file__).parent.parent
SCRIPT = Path(wads.__file__).parent / "scripts" / "read_ci_config.py"

PUBLIC = {"private": False, "visibility": "public"}
PRIVATE = {"private": True, "visibility": "private"}
INTERNAL = {"private": True, "visibility": "internal"}

NOT_SAID = ('', '[tool.wads.ci.publish]\nskip_ci_marker = "[skip ci]"\n')
YES = "[tool.wads.ci.publish]\nenabled = true\n"
NO = "[tool.wads.ci.publish]\nenabled = false\n"


@pytest.fixture
def read(tmp_path):
    """``read(publish_table, repository)`` -> (publish-enabled, step summary), or with
    ``output_name`` that output alone."""

    def read(publish_table, repository, *, output_name=None):
        (tmp_path / "pyproject.toml").write_text(
            f'[project]\nname = "x"\n\n{publish_table}', encoding="utf-8"
        )
        output, summary = tmp_path / "output", tmp_path / "summary"
        output.write_text("")
        summary.write_text("")
        event = tmp_path / "event.json"
        event.write_text(json.dumps({"repository": repository}))
        inherited = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
        inherited.pop("WADS_VISIBILITY_TOKEN", None)
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(tmp_path)],
            capture_output=True,
            text=True,
            env={
                **inherited,
                "GITHUB_ACTIONS": "true",
                "GITHUB_RUN_ATTEMPT": "1",
                "GITHUB_EVENT_PATH": str(event),
                "GITHUB_OUTPUT": str(output),
                "GITHUB_STEP_SUMMARY": str(summary),
            },
        )
        assert result.returncode == 0, result.stdout + result.stderr
        outputs = dict(
            line.split("=", 1) for line in output.read_text().splitlines() if "=" in line
        )
        if output_name:
            return outputs[output_name]
        return outputs["publish-enabled"], summary.read_text()

    return read


@pytest.mark.parametrize("publish_table", NOT_SAID)
@pytest.mark.parametrize("repository", [PRIVATE, INTERNAL, None])
def test_a_missing_setting_is_a_no_outside_a_public_repository(
    read, repository, publish_table
):
    enabled, summary = read(publish_table, repository)
    assert enabled == "false"
    assert "**Release to PyPI:** not released: the " in summary
    assert "write `enabled = true` under [tool.wads.ci.publish]" in summary


@pytest.mark.parametrize("publish_table", NOT_SAID)
def test_a_missing_setting_is_a_yes_in_a_public_repository(read, publish_table):
    enabled, summary = read(publish_table, PUBLIC)
    assert enabled == "true"
    assert "**Release to PyPI:** released: the repository is public" in summary


@pytest.mark.parametrize("repository", [PRIVATE, INTERNAL, None, PUBLIC])
@pytest.mark.parametrize("publish_table, expected", [(YES, "true"), (NO, "false")])
def test_a_written_setting_is_kept_everywhere(
    read, repository, publish_table, expected
):
    assert read(publish_table, repository)[0] == expected


def test_the_upload_of_the_2025_template_asks_outside_a_public_repository():
    action = yaml.safe_load(
        (ROOT / "actions" / "pypi-upload" / "action.yml").read_text(encoding="utf-8")
    )
    config, refuse, upload = action["runs"]["steps"]
    not_public = "github.event.repository.visibility != 'public'"
    assert config["if"] == not_public
    assert config["uses"] == "i2mint/wads/actions/read-ci-config@master"
    asked = f"steps.{config['id']}.outputs.publish-enabled"
    assert refuse["if"] == f"{not_public} && {asked} != 'true'"
    assert refuse["run"].rstrip().endswith("exit 1")
    assert "if" not in upload  # so a refusal, a failed step, stops it


def test_the_old_templates_do_not_release_a_private_repository_by_default():
    def publish_if(name):
        text = (Path(wads.data_dir) / name).read_text(encoding="utf-8")
        jobs = yaml.safe_load(text.replace(": #PROJECT_NAME#", ": x"))["jobs"]
        return jobs["publish"]["if"]

    assert "publish-enabled == 'true'" in publish_if("github_ci_publish_2025.yml")
    assert "repository.visibility == 'public'" in publish_if("github_ci_tpl_publish.yml")


# ----------------------------------------------------------------------------------------
# The marker in a commit subject


@pytest.mark.parametrize("publish_table", [*NOT_SAID, NO])
@pytest.mark.parametrize("repository", [PRIVATE, INTERNAL, None])
def test_no_commit_subject_releases_a_repository_that_is_not_public(
    read, repository, publish_table
):
    first, second = (
        read(publish_table, repository, output_name="publish-marker") for _ in "ab"
    )
    # `contains(subject, marker)` is true of an empty marker, and of one that can be guessed.
    assert first and second and first != second
    assert "[publish]" not in first


@pytest.mark.parametrize(
    "repository, publish_table",
    [(PUBLIC, NO), (PUBLIC, NOT_SAID[0]), (PUBLIC, YES), (PRIVATE, YES)],
)
def test_the_marker_is_kept_elsewhere(read, repository, publish_table):
    marker = read(publish_table, repository, output_name="publish-marker")
    assert marker == "[publish]"


# ----------------------------------------------------------------------------------------
# By hand: wads ci-local --publish


GITHUB = "git@github.com:me/x.git\n"


@pytest.mark.parametrize(
    "publish, remote, gh, anybody_sees, refused",
    [
        ({}, GITHUB, "public", None, None),
        ({}, GITHUB, "", "public", None),  # no gh here
        ({"enabled": False}, GITHUB, "public", None, None),  # that one is about CI
        ({}, GITHUB, "private", None, "does not say `enabled = true`"),
        ({}, GITHUB, "internal", None, "does not say `enabled = true`"),
        ({"enabled": False}, GITHUB, "private", None, "says enabled = false"),
        ({}, GITHUB, "", "unknown", "could not be read"),
        ({}, "", "", None, "could not be read"),
    ],
)
def test_ci_local_releases_a_private_repository_on_purpose_only(
    monkeypatch, tmp_path, publish, remote, gh, anybody_sees, refused
):
    def answer(argv, **_):
        if argv[0] == "git":
            return ci_local.RunResult(0 if remote else 2, remote)
        assert argv[:3] == ["gh", "api", "repos/me/x"]
        return ci_local.RunResult(0 if gh else 1, gh and gh + "\n")

    def seen_by_anybody(slug):
        assert slug == "me/x" and anybody_sees is not None
        return anybody_sees

    monkeypatch.setattr(ci_local, "visibility_on_github", seen_by_anybody)
    config = CIConfig({"tool": {"wads": {"ci": {"publish": publish}}}})
    step = ci_local._publish_preconditions(config)[-1]
    said = step.check(ci_local._Context(tmp_path, answer, {}, {}))
    if refused is None:
        assert said is None
    else:
        assert said.startswith("not released to PyPI: ") and refused in said


def test_ci_local_asks_nothing_when_the_config_says_yes():
    config = CIConfig({"tool": {"wads": {"ci": {"publish": {"enabled": True}}}}})
    names = [step.name for step in ci_local._publish_preconditions(config)]
    assert names[-1] == "PyPI credentials"


def test_a_new_project_is_written_without_a_yes():
    config = CIConfig.from_file(wads.pyproject_toml_tpl_path)
    assert "enabled" not in config.publish_config


def test_publishing_is_switched_off_where_the_line_is_missing(tmp_path):
    from wads.project_setup import disable_publishing

    path = tmp_path / "pyproject.toml"
    path.write_text("[tool.wads.ci.publish]\n# why\nskip_ci_marker = \"[x]\"\n")
    assert disable_publishing(str(path)) is True
    config = CIConfig.from_file(path)
    assert config.publish_enabled is False and config.publish_skip_ci_marker == "[x]"
    assert "# why" in path.read_text()
