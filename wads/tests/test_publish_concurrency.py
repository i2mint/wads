"""Publish runs are queued per repo and branch, never run side by side (issue #174).

Two merges seconds apart ran their publish jobs concurrently, both bumped to the
same next version, and the second upload was refused (a red run on master). A
job-level ``concurrency`` group with ``queue: max`` on ``publish`` queues them
(FIFO); only ``publish`` is grouped, so every merge is still validated in parallel.

A native (maturin) release is three jobs, and the first computes the version, so the job
that calls all three (``native-release``) is the one queued (issue #200). So are the releases
of a repository's subpackages, all in one queue (``subpackage-release``, issue #306).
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
    # native-release (#166, reusable workflow only) shares publish's queue; the subpackages
    # (#220) have one of their own, so their wheels never block the root.
    assert grouped in (
        ["publish"],
        ["native-release", "publish", "subpackage-release"],
    )
    for name in grouped:
        if name == "subpackage-release":
            root = jobs["publish"]["concurrency"]
            assert jobs[name]["concurrency"] == {
                **root,
                "group": root["group"] + "-subpackages",
            }
        else:
            assert jobs[name]["concurrency"] == jobs["publish"]["concurrency"]
    assert "concurrency" not in yaml.safe_load((ROOT / workflow).read_text())


@pytest.mark.parametrize(
    "caller, first, last",
    [
        ("native-release", "native-version", "publish-native"),
        ("subpackage-release", "sub-plan", "sub-publish"),
    ],
)
def test_a_release_holds_the_queue_from_its_version_to_its_upload(caller, first, last):
    """The version is picked first, so it too must wait for the previous release (#200, #306)."""
    jobs = _jobs(".github/workflows/uv-ci.yml")
    assert "concurrency" in jobs[caller]
    called_file = jobs[caller]["uses"].removeprefix("./")
    called = _jobs(called_file)
    assert [name for name, job in called.items() if "needs" not in job] == [first]
    assert first in called[last]["needs"]
    assert not set(called) & set(jobs)
    # In the caller's own group it, or a job of it, would wait for its caller, for ever.
    whole = yaml.safe_load((ROOT / called_file).read_text(encoding="utf-8"))
    assert not any("concurrency" in level for level in (whole, *called.values()))
