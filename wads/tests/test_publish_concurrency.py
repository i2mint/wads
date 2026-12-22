"""Publish runs are queued per repo and branch, never run side by side (issue #174).

Two merges seconds apart ran their publish jobs concurrently, both bumped to the
same next version, and the second upload was refused (a red run on master). A
job-level ``concurrency`` group with ``queue: max`` on ``publish`` queues them
(FIFO); only ``publish`` is grouped, so every merge is still validated in parallel.

A native (maturin) release is three jobs, and the first computes the version, so the job
that calls all three (``native-release``) is the one queued (issue #200).
"""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = pytest.mark.parametrize(
    "workflow", [".github/workflows/uv-ci.yml", "wads/data/github_ci_uv.yml"]
)


def _jobs(workflow):
    return yaml.safe_load((ROOT / workflow).read_text())["jobs"]


@WORKFLOWS
def test_publish_is_queued_per_repo_and_branch(workflow):
    concurrency = _jobs(workflow)["publish"]["concurrency"]
    assert concurrency == {
        "group": "wads-publish-${{ github.repository }}-${{ github.ref }}",
        # Keep every waiting run: with the default single pending slot, a later
        # *arrival* (not a later merge) replaces the waiting run.
        "queue": "max",
    }
    # cancel-in-progress may not be combined with queue: max (validation error),
    # and its default (false) is what a running upload needs.
    assert "cancel-in-progress" not in concurrency


@WORKFLOWS
def test_only_publish_is_serialized(workflow):
    jobs = _jobs(workflow)
    grouped = sorted(name for name, job in jobs.items() if "concurrency" in job)
    # native-release (#166, reusable workflow only) shares publish's queue; sub-publish
    # (#220) queues per subpackage, in a group of its own, so it never blocks the root.
    assert grouped in (
        ["publish"],
        ["native-release", "publish", "sub-publish"],
    )
    for name in grouped:
        if name == "sub-publish":
            group = jobs[name]["concurrency"]["group"]
            assert group.startswith(jobs["publish"]["concurrency"]["group"] + "-")
            assert (
                "matrix.package" in group
                and jobs[name]["concurrency"]["queue"] == "max"
            )
        else:
            assert jobs[name]["concurrency"] == jobs["publish"]["concurrency"]
    assert "concurrency" not in yaml.safe_load((ROOT / workflow).read_text())


def test_a_native_release_holds_the_queue_from_its_version_to_its_upload():
    """The version is computed first, so it too must wait for the previous release (#200)."""
    jobs = _jobs(".github/workflows/uv-ci.yml")
    caller = jobs["native-release"]
    assert caller["concurrency"] == jobs["publish"]["concurrency"]
    called = _jobs(caller["uses"].removeprefix("./"))
    assert set(called) == {"native-version", "native-wheels", "publish-native"}
    assert not set(called) & set(jobs)
    # A job in the caller's own group would wait for its caller, for ever.
    assert not any("concurrency" in job for job in called.values())
