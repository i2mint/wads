"""Least-privilege GITHUB_TOKEN in the uv workflows (issue #113).

Jobs that run the repo's code (tests, lint, installs) get a read-only token
and keep no git credentials on disk, so test code or a compromised dependency
cannot push. Only the jobs whose job is to push (publish, Pages) may write,
and the publish job does not restore the cache the test jobs write.
"""

from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = {
    "reusable": REPO_ROOT / ".github" / "workflows" / "uv-ci.yml",
    "inline": REPO_ROOT / "wads" / "data" / "github_ci_uv.yml",
}
#: Called by the reusable workflow's `native-release` and `subpackage-release` jobs.
NATIVE_RELEASE = REPO_ROOT / ".github" / "workflows" / "native-release.yml"
SUBPACKAGE_RELEASE = NATIVE_RELEASE.with_name("subpackage-release.yml")
READ_ONLY_JOBS = ("setup", "validation", "windows-validation")
WRITING_JOBS = {
    "publish",
    "native-release",
    "publish-native",
    "subpackage-release",
    "sub-publish",
    "github-pages",
}
#: The native (maturin) path's jobs that build, and must not push (issue #166).
NATIVE_READ_ONLY_JOBS = (
    "native-version",
    "native-wheels",
    "sub-plan",
    "sub-rust-checks",
    "sub-wheels",
    "sub-crates-dry-run",
    "sub-crates",
)


def _jobs(path):
    return yaml.safe_load(path.read_text())["jobs"]


def _checkouts(job):
    return [
        step
        for step in job.get("steps", [])
        if str(step.get("uses", "")).startswith("actions/checkout@")
    ]


@pytest.mark.parametrize("which", sorted(WORKFLOWS))
@pytest.mark.parametrize("job_name", READ_ONLY_JOBS)
def test_repo_code_jobs_are_read_only(which, job_name):
    job = _jobs(WORKFLOWS[which])[job_name]
    assert job.get("permissions") == {"contents": "read"}
    checkouts = _checkouts(job)
    assert checkouts, f"{job_name} has no checkout"
    for step in checkouts:
        assert (step.get("with") or {}).get("persist-credentials") is False


@pytest.mark.parametrize(
    "path",
    [*WORKFLOWS.values(), NATIVE_RELEASE, SUBPACKAGE_RELEASE],
    ids=lambda path: path.name,
)
def test_only_pushing_jobs_can_write(path):
    for name, job in _jobs(path).items():
        perms = job.get("permissions")
        assert perms is not None, f"{name} inherits the caller's permissions"
        writes = {scope for scope, level in perms.items() if level == "write"}
        if name not in WRITING_JOBS:
            assert not writes, f"{name} can write {writes}"


@pytest.mark.parametrize("which", sorted(WORKFLOWS))
def test_publish_job_does_not_restore_the_shared_uv_cache(which):
    steps = _jobs(WORKFLOWS[which])["publish"]["steps"]
    uv_setups = [
        s for s in steps if str(s.get("uses", "")).startswith("astral-sh/setup-uv@")
    ]
    assert uv_setups
    for step in uv_setups:
        assert (step.get("with") or {}).get("enable-cache") is False


@pytest.mark.parametrize("job_name", NATIVE_READ_ONLY_JOBS)
def test_native_build_jobs_are_read_only(job_name):
    job = {**_jobs(NATIVE_RELEASE), **_jobs(SUBPACKAGE_RELEASE)}[job_name]
    assert job.get("permissions") == {"contents": "read"}
    for step in _checkouts(job):
        assert (step.get("with") or {}).get("persist-credentials") is False


@pytest.mark.parametrize(
    "path, job",
    [(NATIVE_RELEASE, "publish-native"), (SUBPACKAGE_RELEASE, "sub-publish")],
    ids=["publish-native", "sub-publish"],
)
def test_a_native_publish_does_not_restore_the_shared_uv_cache(path, job):
    steps = _jobs(path)[job]["steps"]
    uv_setups = [
        s for s in steps if str(s.get("uses", "")).startswith("astral-sh/setup-uv@")
    ]
    assert uv_setups and all(s["with"]["enable-cache"] is False for s in uv_setups)
