"""The inline CI template reads the settings that the reusable workflow reads (i2mint/wads#318).

``wads/data/github_ci_uv.yml`` is what a repository copies when it does not call
``uv-ci.yml``. A setting that only one of the two reads is silently ignored by the other.
"""

import re
from pathlib import Path

import pytest
import yaml

import wads

REUSABLE = Path(wads.__file__).parent.parent / ".github" / "workflows" / "uv-ci.yml"
INLINE = Path(wads.data_dir) / "github_ci_uv.yml"

#: What the inline template does not have: the pinned-dependency legs (i2mint/wads#189).
NOT_INLINE = {"pinned-runs"}
#: What it does otherwise: ``wads-migrate`` writes the variables of
#: ``[tool.wads.ci.env]`` into the file itself, where the reusable workflow reads them in
#: each run (``env-aliases`` too, but for the PyPI token, which both look up).
WRITTEN_INTO_THE_FILE = {"env-required", "env-test", "env-extra", "env-defaults"}
ALIASES_OF_THE_TESTS = {
    ("validation", "env-aliases"),
    ("windows-validation", "env-aliases"),
}

pytestmark = pytest.mark.skipif(
    not REUSABLE.exists(),
    reason="needs a checkout of wads (the workflow is not packaged)",
)


def _jobs(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]


def _read_by_job(path):
    """The ``(job, output of setup)`` pairs a workflow reads."""
    return {
        (job, output)
        for job, body in _jobs(path).items()
        for output in re.findall(
            r"needs\.setup\.outputs\.([\w-]+)", yaml.safe_dump(body, width=10**6)
        )
    }


def test_each_job_reads_the_same_settings():
    reusable = {
        pair
        for pair in _read_by_job(REUSABLE) - ALIASES_OF_THE_TESTS
        if pair[1] not in WRITTEN_INTO_THE_FILE | NOT_INLINE
    }
    assert _read_by_job(INLINE) == reusable


def test_setup_passes_on_the_same_settings():
    outputs = {path: _jobs(path)["setup"]["outputs"] for path in (REUSABLE, INLINE)}
    expected = {
        k: v
        for k, v in outputs[REUSABLE].items()
        if k not in WRITTEN_INTO_THE_FILE | NOT_INLINE
    }
    assert outputs[INLINE] == expected


@pytest.mark.parametrize(
    "job", ["setup", "validation", "windows-validation", "publish", "github-pages"]
)
def test_the_jobs_have_the_same_steps_and_permissions(job):
    of_the_secrets = {"Export CI Environment", "Resolve PyPI token"}
    of_the_pinned_legs = {"Install Pinned Requirements"}

    def shape(path):
        body = _jobs(path)[job]
        steps = [
            (
                step.get("name") or step.get("uses"),
                (step.get("if") or "").replace(" && !matrix.pinned", ""),
            )
            for step in body["steps"]
            if step.get("name") not in of_the_secrets | of_the_pinned_legs
        ]
        return steps, body.get("permissions")

    assert shape(INLINE) == shape(REUSABLE)
