"""The action ``may-publish-docs``: a public repository's docs go out, any other's on purpose."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import wads

ROOT = Path(wads.__file__).parent.parent
PUBLIC = {"private": False, "visibility": "public"}
PRIVATE = {"private": True, "visibility": "private"}
INTERNAL = {"private": True, "visibility": "internal"}
TABLE = "[tool.wads.ci.docs]\n"
AS_THE_TEMPLATE = TABLE + "enabled = true\n"
ASKED = TABLE + "public_site = true\n"
OFF = TABLE + "enabled = false\n"
OFF_BUT_ASKED = TABLE + "enabled = false\npublic_site = true\n"
REFUSED = TABLE + "public_site = false\n"


@pytest.fixture
def step():
    path = ROOT / "actions" / "may-publish-docs" / "action.yml"
    action = yaml.safe_load(path.read_text(encoding="utf-8"))
    (step,) = action["runs"]["steps"]
    published = action["outputs"]["publish"]["value"]
    assert published == "${{ steps.%s.outputs.publish }}" % step["id"]
    return step


@pytest.fixture
def decide(tmp_path, step):
    """``decide(pyproject, repository, public_site, **env)`` -> (publish, summary, log)."""
    assert step["run"] == (
        'python3 -I "$GITHUB_ACTION_PATH/../../wads/scripts/may_publish_docs.py" '
        '"$GITHUB_WORKSPACE"'
    )
    assert step["env"] == {
        "WADS_VISIBILITY_TOKEN": "${{ github.token }}",
        "WADS_PUBLIC_SITE": "${{ inputs.public-site }}",
    }

    def decide(pyproject, repository, public_site="", **env):
        if pyproject is not None:
            (tmp_path / "pyproject.toml").write_text(pyproject)
        event, output, summary = (tmp_path / n for n in ("event", "output", "summary"))
        event.write_text(json.dumps({"repository": repository}))
        kept = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
        kept.pop("WADS_VISIBILITY_TOKEN", None)
        script = ROOT / "wads" / "scripts" / "may_publish_docs.py"
        result = subprocess.run(
            [sys.executable, "-I", str(script), str(tmp_path)],
            capture_output=True,
            text=True,
            env={
                **kept,
                "GITHUB_ACTIONS": "true",
                "GITHUB_RUN_ATTEMPT": "1",
                "GITHUB_REPOSITORY": "me/x",
                "GITHUB_EVENT_PATH": str(event),
                "GITHUB_OUTPUT": str(output),
                "GITHUB_STEP_SUMMARY": str(summary),
                "WADS_PUBLIC_SITE": public_site,
                **env,
            },
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return output.read_text(), summary.read_text(), result.stdout

    return decide


@pytest.mark.parametrize("pyproject", [None, "", "[broken", AS_THE_TEMPLATE, ASKED, OFF])
def test_a_public_repository_publishes_whatever_its_config_says(decide, pyproject):
    # `enabled` is for the workflow that calls: a direct call has always published.
    publish, summary, log = decide(pyproject, PUBLIC)
    assert publish == "publish=true\n"
    assert "may be published: the repository is public" in summary and "::" not in log


@pytest.mark.parametrize("repository", [PRIVATE, INTERNAL, None])
@pytest.mark.parametrize(
    "pyproject, public_site, expected",
    [
        (None, "", "false"),
        ("", "", "false"),
        ("[broken", "", "false"),
        ("x = " + "[" * 100_000, "", "false"),
        (AS_THE_TEMPLATE, "", "false"),
        (AS_THE_TEMPLATE, "false", "false"),
        (TABLE + 'public_site = "true"\n', "", "false"),
        ("[tool.wads.ci]\ndocs = true\n", "", "false"),
        (ASKED, "", "true"),
        (None, "true", "true"),
        (OFF_BUT_ASKED, "", "false"),
        (OFF, "true", "false"),
    ],
)
def test_any_other_publishes_on_purpose_only(
    decide, repository, pyproject, public_site, expected
):
    publish, summary, log = decide(pyproject, repository, public_site)
    assert publish == f"publish={expected}\n"
    if pyproject == AS_THE_TEMPLATE:
        assert "write `public_site = true` under [tool.wads.ci.docs]" in summary
        assert ("::warning" in log) == (repository is None)


@pytest.mark.parametrize("repository", [PUBLIC, PRIVATE])
def test_a_no_is_a_no_everywhere(decide, repository):
    assert decide(REFUSED, repository, "true")[0] == "publish=false\n"


@pytest.mark.parametrize("attempt", ["1", "2"])
@pytest.mark.parametrize("now, then", [(PUBLIC, PRIVATE), (PRIVATE, PUBLIC)])
def test_what_github_says_now_decides(decide, api, now, then, attempt):
    env, asked = api(200, now)
    publish, *_ = decide(AS_THE_TEMPLATE, then, GITHUB_RUN_ATTEMPT=attempt, **env)
    assert publish == f"publish={str(now is PUBLIC).lower()}\n"
    assert asked == [("/repos/me/x", "Bearer t")]


def test_a_re_run_does_not_go_by_the_event(decide):
    assert decide(None, PUBLIC, GITHUB_RUN_ATTEMPT="2")[0] == "publish=false\n"


@pytest.mark.parametrize(
    "visibility, publish", [("public", True), ("private", False), ("unknown", False)]
)
def test_a_python_that_reads_no_toml(monkeypatch, tmp_path, capsys, visibility, publish):
    from wads import repo_visibility
    from wads.scripts import may_publish_docs, may_release

    def no_toml():
        raise ImportError

    (tmp_path / "pyproject.toml").write_text(ASKED)
    monkeypatch.setattr(may_release, "_toml", no_toml)
    monkeypatch.setattr(may_publish_docs, "ci_table", may_release.ci_table)
    monkeypatch.setattr(may_publish_docs, "load_wads_module", lambda name: repo_visibility)
    monkeypatch.setattr(
        repo_visibility, "repository_visibility", lambda **_: visibility
    )
    answer, why = may_publish_docs.decide(tmp_path, asked=True)
    assert answer is publish
    assert ("cannot read" in why) == (not publish)
    assert "::warning" in capsys.readouterr().out
