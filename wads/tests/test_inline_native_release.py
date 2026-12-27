"""The inline workflow template releases native and sub packages as the reusable one does
(i2mint/wads#200): by calling the same two workflows."""

import re
from pathlib import Path

import pytest
import yaml

from wads import github_ci_uv_path
from wads.secrets_cli import add_secret_to_stub, stub_transport_mode

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
#: From another repository, the called files are named in full.
IN_FULL = "i2mint/wads/.github/workflows/"
#: The opt-in transport of the caller stub: an inline workflow has the secrets themselves.
STUB_ONLY_SECRET = "WADS_CI_SECRETS_JSON"

RELEASE_JOBS = (
    "crates-dry-run",
    "publish-crates",
    "native-release",
    "subpackage-release",
)


def _jobs(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))["jobs"]


@pytest.mark.parametrize("name", RELEASE_JOBS)
def test_the_release_jobs_are_those_of_the_reusable_workflow(name):
    inline, reusable = (
        _jobs(p)[name] for p in (github_ci_uv_path, WORKFLOWS / "uv-ci.yml")
    )
    if "uses" in reusable:
        called = reusable["uses"].removeprefix("./.github/workflows/")
        assert inline.pop("uses") == f"{IN_FULL}{called}@master"
        del reusable["uses"]
        del reusable["secrets"][STUB_ONLY_SECRET]
    else:
        # The one difference: the inline copy can be given a runner of its owner's.
        assert "vars.CI_RUNS_ON ||" in inline["runs-on"]
        assert repr(reusable.pop("runs-on")) in inline.pop("runs-on")
    assert inline == reusable


@pytest.mark.parametrize("called", ["native-release.yml", "subpackage-release.yml"])
def test_the_inline_setup_gives_every_output_the_called_workflows_read(called):
    text = (WORKFLOWS / called).read_text(encoding="utf-8")
    read = set(re.findall(r"fromJson\(inputs\.config\)\.([\w-]+)", text, re.IGNORECASE))
    assert read
    assert read <= set(_jobs(github_ci_uv_path)["setup"]["outputs"])


def test_the_inline_template_reads_only_outputs_its_setup_gives():
    """One that is missing reads as empty, and the job it switches on never runs."""
    text = Path(github_ci_uv_path).read_text(encoding="utf-8")
    read = set(re.findall(r"needs\.setup\.outputs\.([\w-]+)", text))
    assert {"native", "subpackages"} <= read
    inline, reusable = (
        _jobs(p)["setup"]["outputs"]
        for p in (github_ci_uv_path, WORKFLOWS / "uv-ci.yml")
    )
    assert read <= set(inline)
    assert {k: inline[k] for k in read} == {k: reusable[k] for k in read}


def test_a_secret_is_not_added_to_the_call_of_a_release_workflow(tmp_path):
    """GitHub refuses to start a workflow that passes a secret its callee does not declare."""
    ci_file = tmp_path / "ci.yml"
    ci_file.write_bytes(Path(github_ci_uv_path).read_bytes())
    changed, reason = add_secret_to_stub(ci_file, "OPENAI_API_KEY")
    assert not changed and "inline" in reason
    assert ci_file.read_bytes() == Path(github_ci_uv_path).read_bytes()
    assert stub_transport_mode(ci_file) == "inline"


@pytest.mark.parametrize("name", ["Set up Rust", "Rust Checks"])
def test_the_inline_validation_builds_and_checks_the_rust_too(name):
    def step(path):
        steps = _jobs(path)["validation"]["steps"]
        (found,) = (s for s in steps if s.get("name") == name)
        after = [s.get("name") for s in steps[steps.index(found) :]]
        return found, after

    inline, after = step(github_ci_uv_path)
    reusable, _ = step(WORKFLOWS / "uv-ci.yml")
    assert inline == reusable
    if name == "Set up Rust":
        assert "Install Dependencies" in after  # which compiles the extension
