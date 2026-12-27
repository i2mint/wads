"""CI releases a public repository by default, any other only when ``pyproject.toml`` says
``[tool.wads.ci.publish] enabled = true``: a release on PyPI can be read by anybody.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

import wads
from wads import ci_local, repo_audit
from wads.ci_config import CIConfig
from wads.project_setup import disable_publishing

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
    assert "**Release to PyPI:** off: the " in summary
    assert "write `enabled = true` under [tool.wads.ci.publish]" in summary


@pytest.mark.parametrize("publish_table", NOT_SAID)
def test_a_missing_setting_is_a_yes_in_a_public_repository(read, publish_table):
    enabled, summary = read(publish_table, PUBLIC)
    assert enabled == "true"
    assert "**Release to PyPI:** on: the repository is public" in summary


@pytest.mark.parametrize("repository", [PRIVATE, INTERNAL, None, PUBLIC])
@pytest.mark.parametrize("publish_table, expected", [(YES, "true"), (NO, "false")])
def test_a_written_setting_is_kept_everywhere(
    read, repository, publish_table, expected
):
    assert read(publish_table, repository)[0] == expected


def _steps(action):
    path = ROOT / "actions" / action / "action.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))["runs"]["steps"]


@pytest.mark.parametrize("action", ["pypi-publish-uv", "pypi-upload", "publish-crates"])
def test_every_upload_action_asks_right_before_it_uploads(action):
    ask, upload = _steps(action)
    assert ask["uses"] == "i2mint/wads/actions/may-release@master"
    uploads = "inputs.dry-run != 'true'" if action == "publish-crates" else None
    assert ask.get("if") == uploads
    assert "if" not in upload and "continue-on-error" not in ask


def test_the_oldest_template_asks_right_before_it_uploads():
    text = (Path(wads.data_dir) / "github_ci_tpl_publish.yml").read_text("utf-8")
    jobs = yaml.safe_load(text.replace(": #PROJECT_NAME#", ": x"))["jobs"]
    uses = [step.get("uses") for step in jobs["publish"]["steps"]]
    upload = uses.index("i2mint/isee/actions/publish@master")
    assert uses[upload - 1] == "i2mint/wads/actions/may-release@master"


@pytest.fixture
def may_release(tmp_path):
    """``may_release(pyproject, repository, **env)`` -> the result of the action's step."""
    (step,) = _steps("may-release")
    assert step["env"] == {"WADS_VISIBILITY_TOKEN": "${{ github.token }}"}
    assert step["run"] == (
        'python3 -I "$GITHUB_ACTION_PATH/../../wads/scripts/may_release.py" '
        '"$GITHUB_WORKSPACE"'
    )

    def may_release(pyproject, repository, **env):
        root, event = tmp_path / "root", tmp_path / "event.json"
        root.mkdir()
        event.write_text(json.dumps({"repository": repository}))
        if pyproject is not None:
            (root / "pyproject.toml").write_text(pyproject)
        script = ROOT / "wads" / "scripts" / "may_release.py"
        kept = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("GITHUB_") and k != "WADS_VISIBILITY_TOKEN"
        }
        return subprocess.run(
            [sys.executable, "-I", str(script), str(root)],
            capture_output=True,
            text=True,
            env={
                **kept,
                "GITHUB_ACTIONS": "true",
                "GITHUB_RUN_ATTEMPT": "1",
                "GITHUB_REPOSITORY": "me/x",
                "GITHUB_EVENT_PATH": str(event),
                **env,
            },
        )

    return may_release


@pytest.mark.parametrize("pyproject", [None, "[broken", *NOT_SAID, NO, YES])
def test_an_upload_from_a_public_repository_goes_through(may_release, pyproject):
    # `enabled = false` too: a marker in the commit subject may have asked for it.
    result = may_release(pyproject, PUBLIC)
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize("repository", [PRIVATE, INTERNAL, None])
@pytest.mark.parametrize(
    "pyproject, goes",
    [
        (YES, True),
        (NO, False),
        *((table, False) for table in NOT_SAID),
        (YES.replace("true", '"true"'), False),
        (YES.replace("true", "1"), False),
        ("[broken", False),
        (None, False),
    ],
)
def test_an_upload_from_any_other_needs_a_yes(may_release, repository, pyproject, goes):
    result = may_release(pyproject, repository)
    assert result.returncode == (0 if goes else 1), result.stdout + result.stderr
    assert goes or result.stdout.startswith("::error title=Not released::")


@pytest.mark.parametrize("attempt", ["1", "2"])
@pytest.mark.parametrize("now, code", [(PUBLIC, 0), (PRIVATE, 1)])
def test_what_github_says_now_decides_the_upload(may_release, api, now, code, attempt):
    env, asked = api(200, now)
    then = PRIVATE if now is PUBLIC else PUBLIC
    result = may_release(NOT_SAID[0], then, GITHUB_RUN_ATTEMPT=attempt, **env)
    assert result.returncode == code, result.stdout + result.stderr
    assert asked == [("/repos/me/x", "Bearer t")]


@pytest.mark.parametrize("visibility, code", [("public", 0), ("private", 1)])
def test_a_python_that_reads_no_toml(monkeypatch, tmp_path, capsys, visibility, code):
    from wads import repo_visibility
    from wads.scripts import may_release

    def no_toml():
        raise ImportError

    (tmp_path / "pyproject.toml").write_text(YES)
    monkeypatch.setattr(may_release, "_toml", no_toml)
    monkeypatch.setattr(may_release, "load_wads_module", lambda name: repo_visibility)
    monkeypatch.setattr(
        repo_visibility, "repository_visibility", lambda **_: visibility
    )
    assert may_release.main(tmp_path) == code
    assert ("cannot read pyproject.toml" in capsys.readouterr().out) == bool(code)


def test_an_upload_in_a_re_run_does_not_go_by_the_event(may_release):
    result = may_release(NOT_SAID[0], PUBLIC, GITHUB_RUN_ATTEMPT="2")
    assert result.returncode == 1 and "run this job again" in result.stdout


@pytest.mark.parametrize(
    "path",
    [
        ROOT / ".github" / "workflows" / "uv-ci.yml",
        *(Path(wads.data_dir) / f"github_ci_{n}.yml" for n in ("uv", "publish_2025")),
    ],
    ids=lambda path: path.name,
)
def test_what_the_jobs_read_of_the_setup_is_declared(path):
    # An undeclared output is empty, and `contains(subject, '')` is true.
    text = path.read_text(encoding="utf-8")
    declared = yaml.safe_load(text)["jobs"]["setup"]["outputs"]
    read = set(re.findall(r"needs\.setup\.outputs\.([\w-]+)", text))
    assert "publish-marker" in read and read <= set(declared)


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
        ({}, GITHUB, "", "unknown", "gh auth login"),
        ({}, "", "", None, "not a github.com address"),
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


@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_publishing_is_switched_off_where_the_line_is_missing(tmp_path, eol):
    path = tmp_path / "pyproject.toml"
    text = '[tool.wads.ci.publish]\n# why\nskip_ci_marker = "[x]"\n'
    path.write_bytes(text.replace("\n", eol).encode())
    assert disable_publishing(str(path)) is True
    config = CIConfig.from_file(path)
    assert config.publish_enabled is False and config.publish_skip_ci_marker == "[x]"
    line = "enabled = false  # private repository: set true when you make it public\n"
    written = text.replace("\n", "\n" + line, 1).replace("\n", eol).encode()
    assert path.read_bytes() == written


def test_the_summary_of_a_public_repository_says_what_holds_there(read):
    enabled, summary = read(NO, PUBLIC)
    assert enabled == "false" and "is private" not in summary
    assert "its pyproject.toml says enabled = false" in summary


@pytest.mark.parametrize(
    "remote",
    [
        "ssh://git@github.com:22/me/x.git",
        "ssh://git@ssh.github.com:443/me/x.git",
        "ssh://git@github.com/me/x",
        "https://github.com/me/x/",
        "https://github.com/me/x.git",
        "git@github.com:me/x.git",
        "https://GitHub.com/me/x",
    ],
)
def test_the_forms_of_a_github_remote(remote):
    assert ci_local.slug_of_remote(remote) == "me/x"


@pytest.mark.parametrize(
    "remote",
    [
        "https://notgithub.com/me/x.git",
        "https://gitlab.com/mirror/github.com/me/x",
        "/srv/github.com/me/x",
        "git@github.com.example.org:me/x.git",
        "https://github.com@example.org/me/x",
        "",
    ],
)
def test_what_is_no_github_remote(remote):
    assert ci_local.slug_of_remote(remote) is None


@pytest.mark.parametrize("pushed_to", ["private", "public"])
def test_ci_local_looks_at_where_origin_is_pushed_too(tmp_path, pushed_to):
    def answer(argv, **_):
        if argv[0] == "git":
            return ci_local.RunResult(0, f"git@github.com:me/{'--push' in argv}.git\n")
        return ci_local.RunResult(0, pushed_to if argv[2] == "repos/me/True" else "public")

    step = ci_local._release_on_purpose_step(CIConfig({}))
    said = step.check(ci_local._Context(tmp_path, answer, {}, {}))
    assert (said is None) == (pushed_to == "public")


def test_ci_local_looks_at_every_address_of_origin(tmp_path):
    def answer(argv, **_):
        if argv[0] == "git":
            second = "git@github.com:me/b.git\n" if "--all" in argv else ""
            return ci_local.RunResult(0, "git@github.com:me/a.git\n" + second)
        return ci_local.RunResult(0, "private" if argv[2] == "repos/me/b" else "public")

    step = ci_local._release_on_purpose_step(CIConfig({}))
    said = step.check(ci_local._Context(tmp_path, answer, {}, {}))
    assert said and "is private" in said


def test_a_switch_inside_a_string_is_not_the_switch(tmp_path):
    path = tmp_path / "pyproject.toml"
    path.write_text(
        '[tool.wads.ci.publish]\nenabled = true\nx = """\nenabled = false\n"""\n'
    )
    before = path.read_text()
    assert disable_publishing(str(path)) is False and path.read_text() == before


@pytest.mark.parametrize(
    "table, handed_on",
    [
        ("[tool.wads.ci.publish]\nenabled = true\n", True),
        ("[tool.wads.ci]\npublish = true\ndocs = 3\n", None),
        ("[[tool.wads.ci.publish]]\nenabled = true\n", None),
    ],
)
def test_the_audit_hands_on_the_publish_setting(monkeypatch, tmp_path, table, handed_on):
    (tmp_path / "pyproject.toml").write_text(f'[project]\nname = "x"\n\n{table}')
    handed = {}
    for name in ("audit_staleness", "audit_pypi"):
        monkeypatch.setattr(repo_audit, name, lambda *a, **k: None)
    monkeypatch.setattr(repo_audit, "audit_github", lambda *a, **k: handed.update(k))
    repo_audit.audit_repo(tmp_path)
    assert handed["publish_enabled"] is handed_on


@pytest.mark.parametrize("line", ['"enabled" = true', "enabled = 1", "enabled.x = true"])
def test_a_line_that_cannot_be_switched_off_leaves_the_file_alone(tmp_path, line):
    path = tmp_path / "pyproject.toml"
    path.write_text(f"[tool.wads.ci.publish]\n{line}\n")
    before = path.read_text()
    assert disable_publishing(str(path)) is False
    assert path.read_text() == before


@pytest.mark.parametrize(
    "visibility, step, condition, asked, expected",
    [
        ("PRIVATE", "uses: i2mint/isee/actions/publish@master", "true", None, 1),
        ("PRIVATE", "run: twine upload dist/*", "true", False, 1),
        *(
            ("PRIVATE", f"run: {command} --x", "true", None, 1)
            for command in repo_audit.RELEASE_COMMANDS
        ),
        ("PRIVATE", "run: maturin publish", "true", None, 1),
        ("PRIVATE", "run: uv publish dist/*", "true", True, 0),
        ("PUBLIC", "run: uv publish dist/*", "true", None, 0),
        ("PRIVATE", "run: uv publish dist/*", "needs.s.outputs.publish-enabled", None, 0),
        ("PRIVATE", "uses: i2mint/wads/actions/pypi-upload@master", "true", None, 0),
    ],
)
def test_the_audit_names_a_workflow_that_releases_unasked(
    monkeypatch, tmp_path, visibility, step, condition, asked, expected
):
    folder = tmp_path / ".github" / "workflows"
    folder.mkdir(parents=True)
    (folder / "ci.yml").write_text(
        f"jobs:\n  p:\n    if: {condition}\n    steps:\n      - {step}\n"
    )
    monkeypatch.setattr(repo_audit, "_run", lambda *a, **k: (0, ""))
    answers = {"repo": {"visibility": visibility}}
    monkeypatch.setattr(repo_audit, "_gh_json", lambda args: answers.get(args[0]))
    report = repo_audit.Report(tmp_path)
    repo_audit.audit_github("me/x", report, {}, False, publish_enabled=asked)
    found = [f for f in report.findings if f["dimension"] == "publishing"]
    assert [f["severity"] for f in found] == ["HIGH"] * expected
