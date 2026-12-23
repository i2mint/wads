"""``wads npm-sitting PLAN``: everything npm wants the owner's hands for, in one sitting.

npm lets a CI job publish without a token (trusted publishing), but two things need the
account owner at a terminal with 2FA: the *first* upload of a new package name, and
attaching a Trusted Publisher to a package. A publisher whose first publish does not
succeed within two days expires
(https://docs.npmjs.com/trusted-publishers#trusted-publisher-configuration-expiry), so
attaching one is only worth it when a release follows. This module takes a *plan* (a TOML
file naming the packages, their workflow and how each release is started) and does the
owner's share in one go:

1. **Look** (no login): what npm serves, and what the release will be made from
   (:func:`not_ready`): a package that could not be released is left out with the reason,
   before anything is attached to it.
2. **Prepare** (no login): build and check the tarball of each first upload.
3. **Say** how many 2FA prompts to expect (:func:`count_prompts`), then log in once.
4. **Act**: first uploads, then per package: list its publishers, revoke the ones that do
   not match, attach the right one.
5. **Start** each repository's release (re-run a job, push a release commit, create a
   GitHub release) or name who starts it, and end with a table and a deadline.

One failed package never stops the others, and a second run skips what is done: the
record of what was attached when is kept in the user's data folder, because ``npm trust
list`` does not say whether a publisher has expired.

``--dry-run`` stops after step 1 and asks for nothing. ``--check`` shows what npm serves now
(version and provenance) and exits 0 once every release is out. A new package goes up first as a release candidate, so
that CI publishes the real version and that publish keeps the publisher; ``--by-hand``
uploads the real version instead and attaches nothing (new packages only).

The plan::

    title = "December sitting"
    report = "owner/private-repo#12"       # optional: the end table goes there as a comment

    [[package]]
    name = "@x/a"
    repo = "o/r"
    workflow = "ci.yml"                    # the caller's file name
    dir = "packages/a"                     # where its package.json is (default ".")
    version = "0.2.0"                      # out once npm serves this version or a later one
    release = { how = "commit", subject = "Release 0.2.0 [publish-npm]" }

    [[left_out]]
    name = "b"
    why = "nothing to release"

``release.how`` is ``commit`` (an empty commit with that subject on the default branch; when
the workflow only runs for changes in a folder, ``touch`` names a text file there, which gets
one blank line more or less at its end), ``rerun`` (``run``: the id of a workflow run), ``github-release`` (``tag``) or ``later``
(``by``: who starts it). ``first = { version = "0.1.0-rc.0", build = ["npm ci"] }`` marks a
package that is not on npm yet.

>>> count_prompts(uploads=2, attaches=3)
(3, 12)
"""

from __future__ import annotations

import base64
import http.client
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional, Sequence

import yaml

from wads.npm_trust import (
    WORKFLOWS_DIR,
    Publisher,
    check_publisher,
    subprocess_run,
    trust_command,
)
from wads.toml_util import tomllib

REGISTRY = "https://registry.npmjs.org"
#: A publisher that has not published by then expires (npm's documentation, see above).
PUBLISHER_LIFETIME = timedelta(days=2)
#: npm offers to skip 2FA for this long after an approval.
TWO_FACTOR_GRACE = 300
#: GitHub refuses to re-run a workflow run older than this.
RERUN_LIMIT = timedelta(days=30)
#: What npm shows for about two minutes after the first upload of a new name.
STAGE_STUB = "0.0.0-stage"
#: Estimates behind the announced duration, in seconds.
SECONDS_PER_CALL, SECONDS_PER_PROMPT, SECONDS_PER_BUILD = 5, 20, 30
#: npm asks for this pause between two ``npm trust`` calls, in seconds.
TRUST_PAUSE = 2
#: After this many unanswered 2FA prompts in a row, stop asking: nobody is there.
MAX_UNANSWERED = 2
#: How long a release may take to show: a run after its commit, a version after its run.
RUN_APPEARS, VERSION_APPEARS = timedelta(minutes=10), timedelta(minutes=15)
#: What a publisher must still have to live, for a release to be worth starting.
PUBLISHER_MARGIN = timedelta(hours=6)
#: Columns of a small terminal, which everything printed fits in.
WIDTH = 78
MIN_NPM = (11, 15)  # the first with `npm trust`
RELEASE_KINDS = {
    "commit": "subject",
    "rerun": "run",
    "github-release": "tag",
    "later": "by",
}
_PUBLISHES_RE = re.compile(r"npm-ci[\w-]*\.yml|\bpublish\b")
_PRIVATE_TEXT_RE = re.compile(
    rb"/Users/[A-Za-z]|/home/(?!runner/)[a-z]|npm_[A-Za-z0-9]{30}|gh[pousr]_[A-Za-z0-9]{30}"
    rb"|sk-[A-Za-z0-9_-]{30}|-----BEGIN [A-Z ]*PRIVATE KEY"
)

Ask = Callable[[Sequence[str]], "subprocess.CompletedProcess"]
#: What a network, a tool or its answer can throw: it fails one package, never the sitting.
TROUBLE = (RuntimeError, OSError, ValueError, LookupError, http.client.HTTPException)


# --------------------------------------------------------------------------------------
# The plan


@dataclass(frozen=True)
class Package:
    """One package of the sitting (see the module docstring for the fields)."""

    name: str
    repo: str
    workflow: str
    version: str
    release: dict
    dir: str = "."
    environment: str = ""
    first: Optional[dict] = None

    @property
    def publisher(self) -> Publisher:
        return Publisher(self.name, self.repo, self.workflow, self.environment)

    @property
    def is_candidate(self) -> bool:
        """Whether its first upload is a release candidate."""
        return bool(self.first) and "-" in self.first["version"]


@dataclass(frozen=True)
class Plan:
    title: str
    packages: tuple = ()
    left_out: tuple = ()
    report: str = ""


def parse_plan(text: str) -> Plan:
    """The plan in a TOML text; a mistake in it is a ``ValueError`` naming the package."""
    data = tomllib.loads(text)
    packages = []
    for entry in data.get("package", []):
        name = entry.get("name", "?")
        try:
            package = Package(**entry)
        except TypeError as e:
            raise ValueError(f"{name}: {e}") from None
        how = package.release.get("how")
        if how not in RELEASE_KINDS or not package.release.get(RELEASE_KINDS[how]):
            raise ValueError(
                f"{name}: release needs how = one of {', '.join(RELEASE_KINDS)}, with "
                f"its field ({', '.join(RELEASE_KINDS.values())})"
            )
        if "-" in package.version:
            raise ValueError(f"{name}: version must not be a prerelease")
        problem = _first_problem(package)
        if problem:
            raise ValueError(f"{name}: {problem}")
        problem = check_publisher(package.publisher).problem
        if problem:
            raise ValueError(f"{name}: {problem}")
        packages.append(package)
    doubled = [n for n, k in Counter(p.name for p in packages).items() if k > 1]
    if doubled:
        raise ValueError(f"named twice: {', '.join(doubled)}")
    releases = {}
    for p in packages:
        if releases.setdefault(p.repo, p.release) != p.release:
            raise ValueError(
                f"{p.name}: every package of {p.repo} needs the same release"
            )
    return Plan(
        title=data.get("title", "npm sitting"),
        packages=tuple(packages),
        left_out=tuple(data.get("left_out", [])),
        report=data.get("report", ""),
    )


def _first_problem(package: Package) -> str:
    """Why the plan's first upload cannot be followed by CI's release, else ``""``."""
    if package.first is None:
        return ""
    first = package.first.get("version", "")
    if version_key(first) >= version_key(package.version) or not first:
        return "first needs a version before the released one (0.1.0-rc.0 for 0.1.0)"
    if "-" in first and first.split("-")[0] != package.version:
        return f"first must be a candidate of {package.version}"
    return ""


def read_plan(source: str, *, run=subprocess_run) -> Plan:
    """The plan at a local path, or at ``owner/repo:path`` on GitHub (read with ``gh``)."""
    remote = re.fullmatch(r"([\w.-]+/[\w.-]+):(.+)", source)
    if not remote:
        return parse_plan(Path(source).expanduser().read_text(encoding="utf-8"))
    repo, path = remote.groups()
    result = run(
        [
            "gh",
            "api",
            "-H",
            "Accept: application/vnd.github.raw",
            f"repos/{repo}/contents/{path}",
        ]
    )
    if result.returncode:
        raise ValueError(f"cannot read {source}: {result.stderr.strip()}")
    return parse_plan(result.stdout)


# --------------------------------------------------------------------------------------
# What npm and GitHub know


def fetch_package(name: str) -> Optional[dict]:
    """npm's public document of a package, ``None`` when the name is not there."""
    url = f"{REGISTRY}/{urllib.parse.quote(name, safe='@')}"
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


@dataclass(frozen=True)
class OnNpm:
    """What npm serves for a package."""

    versions: tuple = ()
    latest: str = ""
    provenance: bool = False  # of the latest version
    publisher_ids: tuple = ()  # publishers that have published: these never expire

    @classmethod
    def of(cls, document: Optional[dict]) -> "OnNpm":
        document = document or {}
        versions = {
            v: m for v, m in document.get("versions", {}).items() if v != STAGE_STUB
        }
        ids = [
            ((m.get("_npmUser") or {}).get("trustedPublisher") or {}).get(
                "oidcConfigId"
            )
            for m in versions.values()
        ]
        latest = document.get("dist-tags", {}).get("latest", "")
        dist = versions.get(latest, {}).get("dist") or {}
        return cls(
            versions=tuple(versions),
            latest=latest if latest in versions else "",
            provenance=bool((dist.get("attestations") or {}).get("provenance")),
            publisher_ids=tuple(dict.fromkeys(i for i in ids if i)),
        )


def version_key(version: str) -> tuple:
    """A sort key for a version; a prerelease comes before its release, an unknown one first.

    >>> sorted(["0.10.0", "0.9.1", "0.10.0-rc.0", ""], key=version_key)
    ['', '0.9.1', '0.10.0-rc.0', '0.10.0']
    """
    match = re.match(r"(\d+)\.(\d+)\.(\d+)(-)?", version)
    if not match:
        return (-1, 0, 0, False)
    return (*map(int, match.groups()[:3]), match.group(4) is None)


@dataclass(frozen=True)
class Source:
    """What a package's release will be made from, read from GitHub."""

    visibility: str = ""
    name: str = ""  # what the repository is called now
    branch: str = ""
    workflow: Optional[str] = None
    manifest: Optional[dict] = None
    problem: str = ""


def _gh_json(run, *args: str):
    result = run(["gh", "api", *args])
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip() or "gh api failed")
    return json.loads(result.stdout)


def read_sources(
    packages: Sequence[Package], *, run=subprocess_run, now: datetime
) -> dict:
    """:class:`Source` per package name, in one GraphQL call plus one per re-run."""
    refs, problems = {}, {}
    for p in packages:
        refs[p.name] = "HEAD"
        if p.release["how"] != "rerun":
            continue
        try:
            found = _gh_json(run, f"repos/{p.repo}/actions/runs/{p.release['run']}")
        except RuntimeError as e:
            problems[p.name] = f"run {p.release['run']} cannot be read: {e}"
            continue
        refs[p.name] = found["head_sha"]
        if now - _time(found["created_at"]) > RERUN_LIMIT:
            problems[p.name] = "its workflow run is over 30 days old: too old to re-run"
    if not packages:
        return {}
    parts = []
    for i, p in enumerate(packages):
        owner, repo = p.repo.split("/")
        manifest = "package.json" if p.dir == "." else f"{p.dir}/package.json"
        ref = refs[p.name]
        parts.append(
            f"p{i}: repository(owner: {json.dumps(owner)}, name: {json.dumps(repo)}) "
            "{ visibility nameWithOwner defaultBranchRef { name } "
            f"workflow: object(expression: {json.dumps(f'{ref}:{WORKFLOWS_DIR}/{p.workflow}')}) "
            "{ ... on Blob { text } } "
            f"manifest: object(expression: {json.dumps(f'{ref}:{manifest}')}) "
            "{ ... on Blob { text } } }"
        )
    # gh fails when one repository cannot be read, and still prints the others
    answer = run(["gh", "api", "graphql", "-f", "query={ " + " ".join(parts) + " }"])
    try:
        data = json.loads(answer.stdout)["data"]
    except (ValueError, LookupError):
        raise RuntimeError(f"GitHub cannot be read: {answer.stderr.strip()}") from None
    sources = {}
    for i, p in enumerate(packages):
        found = data.get(f"p{i}") or {}
        branch = found.get("defaultBranchRef") or {}
        text = (found.get("manifest") or {}).get("text")
        sources[p.name] = Source(
            visibility=found.get("visibility", ""),
            name=found.get("nameWithOwner", ""),
            branch=branch.get("name", ""),
            workflow=(found.get("workflow") or {}).get("text"),
            manifest=json.loads(text) if text else None,
            problem=problems.get(p.name, ""),
        )
    return sources


def repository_slug(manifest: dict) -> str:
    """``owner/name`` of a manifest's GitHub ``repository``, else ``""``.

    >>> repository_slug({"repository": {"url": "git+https://github.com/o/r.git"}})
    'o/r'
    >>> repository_slug({"repository": "github:o/r"})
    'o/r'
    >>> repository_slug({})
    ''
    """
    value = manifest.get("repository") or ""
    url = value.get("url", "") if isinstance(value, dict) else value
    match = re.search(
        r"(?:github\.com[/:]|^github:|^)([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url
    )
    return match.group(1) if match else ""


def _runs_only_for_paths(workflow: str) -> bool:
    """Whether a workflow's ``push`` trigger is limited to some paths."""
    try:
        document = yaml.safe_load(workflow)
    except yaml.YAMLError:
        return False
    triggers = (
        document.get("on", document.get(True)) if isinstance(document, dict) else None
    )
    push = triggers.get("push") if isinstance(triggers, dict) else None
    return isinstance(push, dict) and "paths" in push


def not_ready(package: Package, source: Source) -> str:
    """Why a release of ``package`` could not succeed now, else ``""``.

    Every reason here would otherwise show up as a failed CI publish after the publisher
    was attached, with its two days running.
    """
    if source.problem:
        return source.problem
    if not source.name:
        return f"{package.repo} cannot be read on GitHub"
    if source.name != package.repo:
        return f"{package.repo} is now called {source.name}"
    if source.visibility != "PUBLIC":
        return f"{package.repo} is not public"
    if source.workflow is None:
        return f"{package.repo} has no {WORKFLOWS_DIR}/{package.workflow}"
    if not _PUBLISHES_RE.search(source.workflow):
        return f"{package.workflow} has no publish job"
    manifest = source.manifest
    if manifest is None:
        return f"no package.json in {package.dir}"
    if manifest.get("name") != package.name:
        return f"the package.json in {package.dir} names {manifest.get('name')}"
    if manifest.get("private"):
        return "package.json says private"
    if version_key(manifest.get("version", "")) < version_key(package.version):
        return f"the repository is at {manifest.get('version')}, not yet at {package.version}"
    # npm compares it with the repository the CI job runs in, letter for letter
    if repository_slug(manifest) != package.repo:
        named = repository_slug(manifest) or "no repository"
        return f"package.json names {named}, npm wants {package.repo}"
    if "wads/.github/workflows/npm-ci" in source.workflow:
        publish = manifest.get("wads", {}).get("ci", {}).get("publish", {})
        if publish.get("enabled") is not True:
            return "publishing is switched off in package.json (wads.ci.publish)"
    release = package.release
    if release["how"] == "commit" and not release.get("touch"):
        if _runs_only_for_paths(source.workflow):
            return f"{package.workflow} runs only for changes in some paths: the plan needs touch"
    return ""


# --------------------------------------------------------------------------------------
# What is left to do


def _time(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class Record:
    """What earlier runs attached and started, in a JSON file (atomic writes)."""

    def __init__(self, path: Path):
        self.path = path
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        self.data = data if isinstance(data, dict) else {}

    def get(self, name: str) -> dict:
        return self.data.get(name, {})

    def attached_at(self, publisher: Publisher, *, now: datetime) -> Optional[datetime]:
        """When this very publisher was attached, if it lives long enough for a release."""
        found = self.get(publisher.package)
        if found.get("publisher") != asdict(publisher):
            return None
        at = _time(found["attached_at"])
        useful = PUBLISHER_LIFETIME - PUBLISHER_MARGIN
        lives = found.get("proven") or timedelta(0) <= now - at < useful
        return at if lives else None

    def update(self, name: str, **values):
        self.data[name] = {**self.get(name), **values}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        scratch = self.path.with_suffix(".tmp")
        scratch.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        scratch.replace(self.path)


def record_path(plan: Plan) -> Path:
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    slug = re.sub(r"[^a-z0-9]+", "-", plan.title.lower()).strip("-") or "sitting"
    return Path(base) / "wads" / "npm-sitting" / f"{slug}.json"


@dataclass
class Item:
    """A package, what is known about it, and what happened to it."""

    package: Package
    npm: OnNpm
    source: Source = field(default_factory=Source)
    reason: str = ""  # why it is not ready
    attached_at: Optional[datetime] = None  # still alive
    proven: bool = False  # its publisher has published before: it does not expire
    by_hand: bool = False  # --by-hand: the real version by hand, no publisher
    tarball: Optional[Path] = None
    outcome: str = ""
    failed: bool = False
    finished: bool = False  # nothing of it is left for a second run

    @property
    def done(self) -> bool:
        return version_key(self.npm.latest) >= version_key(self.package.version)

    @property
    def version(self) -> str:
        """What the release will publish: the repository's version, now."""
        return (self.source.manifest or {}).get("version") or self.package.version

    @property
    def needs_upload(self) -> bool:
        return not self.done and bool(self.package.first) and not self.npm.versions

    @property
    def upload_version(self) -> str:
        return self.version if self.by_hand else (self.package.first or {})["version"]

    @property
    def needs_publisher(self) -> bool:
        return not self.done and self.attached_at is None and not self.by_hand

    def fail(self, outcome: str):
        self.outcome, self.failed = outcome, True

    @property
    def open(self) -> bool:
        """Whether this run still has something to do for it."""
        return not (self.done or self.reason or self.failed)


def _on_npm(plan: Plan, fetch) -> list[Item]:
    def item(package: Package) -> Item:
        for _ in range(3):
            try:
                return Item(package, OnNpm.of(fetch(package.name)))
            except TROUBLE as e:
                problem = f"npm cannot be read: {e}"
        return Item(package, OnNpm(), reason=problem)

    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(item, plan.packages))


def look(
    plan: Plan,
    *,
    run=subprocess_run,
    fetch=fetch_package,
    record: Record,
    now: datetime,
    by_hand: bool = False,
) -> list[Item]:
    """An :class:`Item` per package of the plan; nothing here needs an npm login."""
    items = _on_npm(plan, fetch)
    for item in items:
        uploaded = record.get(item.package.name).get("uploaded")
        if uploaded and not item.npm.versions:  # npm does not show it yet
            item.npm = OnNpm(versions=(uploaded,), latest=uploaded)
            item.reason = ""
    pending = [i for i in items if not i.done]
    sources = read_sources([i.package for i in pending], run=run, now=now)
    for item in pending:
        package = item.package
        item.source = sources[package.name]
        item.by_hand = by_hand and package.is_candidate and not item.npm.versions
        item.reason = item.reason or not_ready(package, item.source)
        if not item.reason and not item.npm.versions and not package.first:
            item.reason = "not on npm, and the plan has no first upload for it"
        item.attached_at = record.attached_at(package.publisher, now=now)
        item.proven = bool(record.get(package.name).get("proven"))
    _hold_incomplete_repositories(items)
    return items


def _hold_incomplete_repositories(items: Sequence[Item]):
    """Leave out every package of a repository when one of them is not ready.

    One release publishes a whole repository, so a sibling npm refuses fails it for all.
    """
    blockers = {}  # listed first, so that each names the culprit and not a sibling
    for item in items:
        if (item.reason or item.failed) and not item.done:
            why = "failed" if item.failed else "is not ready"
            blockers.setdefault(item.package.repo, f"{item.package.name}, which {why}")
    for item in items:
        if item.open and not item.finished and item.package.repo in blockers:
            item.reason = f"released together with {blockers[item.package.repo]}"


def count_prompts(*, uploads: int, attaches: int) -> tuple[int, int]:
    """``(fewest, most)`` browser approvals of a sitting, the login included.

    The most is one per npm call (attaching is at most three: list, revoke, attach). The
    fewest is with npm's "skip for 5 minutes" box ticked every time: one for the uploads
    and one per five minutes of attaching.
    """
    if not uploads + attaches:
        return 0, 0
    windows = math.ceil(3 * attaches * SECONDS_PER_CALL / TWO_FACTOR_GRACE)
    return 1 + bool(uploads) + windows, 1 + uploads + 3 * attaches


def estimate_minutes(*, uploads: int, attaches: int) -> int:
    """Rough length of the sitting, builds included and the 2FA box ticked."""
    prompts, _ = count_prompts(uploads=uploads, attaches=attaches)
    seconds = (
        uploads * SECONDS_PER_BUILD
        + (uploads + 3 * attaches) * SECONDS_PER_CALL
        + prompts * SECONDS_PER_PROMPT
        + (120 if uploads else 0)  # npm takes about two minutes to show a new name
    )
    return math.ceil(seconds / 60)


# --------------------------------------------------------------------------------------
# First uploads


@contextmanager
def _inside(directory: Path):
    before = Path.cwd()
    os.chdir(directory)
    try:
        yield
    finally:
        os.chdir(before)


def _build_env() -> dict:
    """The environment a build sees: no keys or tokens of the owner's shell."""
    keep = ("PATH", "HOME", "LANG", "TMPDIR", "SSH_AUTH_SOCK")
    return {k: os.environ[k] for k in keep if k in os.environ} | {"CI": "1"}


def build_tarball(package: Package, version: str, workdir: Path) -> Path:
    """Clone the repository, set ``version``, build and pack; the checked tarball."""
    first = package.first or {}
    clone = workdir / "repo"
    log = workdir / "build.log"

    def step(argv, cwd=None):
        with log.open("ab") as out:
            done = subprocess.run(
                argv,
                cwd=cwd,
                env=_build_env(),
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
            )
        if done.returncode:
            raise RuntimeError(f"`{' '.join(argv)}` failed, see {log}")

    step(["git", "clone", "-q", f"https://github.com/{package.repo}.git", str(clone)])
    if first.get("commit"):
        step(["git", "checkout", "-q", first["commit"]], clone)
    folder = clone / package.dir
    manifest = folder / "package.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["version"] = version
    manifest.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    for command in first.get("build", ["npm ci", "npm run build"]):
        step(["sh", "-c", command], folder)
    packs = workdir / "pack"
    packs.mkdir()
    packer = "pnpm" if first.get("manager") == "pnpm" else "npm"
    step([packer, "pack", "--pack-destination", str(packs)], folder)
    (tarball,) = packs.glob("*.tgz")
    problem = tarball_problem(tarball, package, version)
    if problem:
        raise RuntimeError(problem)
    return tarball


def tarball_problem(tarball: Path, package: Package, version: str) -> str:
    """Why this tarball must not be uploaded, else ``""``. A first upload is public for good."""
    with tarfile.open(tarball) as archive:
        files = {
            m.name.removeprefix("package/"): archive.extractfile(m).read()
            for m in archive.getmembers()
            if m.isfile()
        }
    manifest = json.loads(files.get("package.json", b"{}"))
    if (manifest.get("name"), manifest.get("version")) != (package.name, version):
        return f"the tarball is {manifest.get('name')}@{manifest.get('version')}"
    if repository_slug(manifest) != package.repo:
        return f"the tarball's repository is not {package.repo}"
    if not any(re.match(r"licen[sc]e", name, re.I) for name in files):
        return "the tarball has no licence file"
    for name, content in files.items():
        if Path(name).name.startswith(".env") or _PRIVATE_TEXT_RE.search(content):
            return f"{name} in the tarball holds a private path or a key"
    return ""


# --------------------------------------------------------------------------------------
# npm, with the owner at the terminal


def ask_npm(argv: Sequence[str]) -> "subprocess.CompletedProcess":
    """Run ``argv`` on the owner's terminal and keep a copy of what it printed.

    npm asks for 2FA only when its input *and* output are a terminal, so the output cannot
    be piped: it goes through a pseudo-terminal. Ctrl-C stops the sitting.
    """
    import pty

    kept, stopped = [], []

    def read_output(fd):
        data = os.read(fd, 4096)
        kept.append(data)
        return data

    def read_keys(fd):
        data = os.read(fd, 4096)
        if b"\x03" in data:
            stopped.append(True)
        return data

    sys.stdout.flush()
    with tempfile.TemporaryDirectory() as empty, _inside(Path(empty)):
        # away from any package.json, which npm trust would compare with its arguments
        status = pty.spawn(
            # a new pseudo-terminal has no width, which npm's prompt needs
            [
                "env",
                "NO_COLOR=1",
                "npm_config_color=false",
                "npm_config_progress=false",
                "sh",
                "-c",
                'stty cols 100 rows 30; exec "$@"',
                "sh",
                *argv,
            ],
            read_output,
            read_keys,
        )
    if stopped:
        raise KeyboardInterrupt
    return subprocess.CompletedProcess(
        list(argv),
        os.waitstatus_to_exitcode(status),
        plain_text(b"".join(kept).decode("utf-8", "replace")),
        "",
    )


def plain_text(shown: str) -> str:
    """What a terminal was sent, without control sequences, spinner frames and returns.

    >>> plain_text("\\u2839\\x1b[1G\\x1b[0Ktype: github\\r\\n")
    'type: github\\n'
    """
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|[\u2800-\u28ff]|\r", "", shown)


def npm_problem(result: "subprocess.CompletedProcess") -> str:
    """Why an npm call failed, in words; ``""`` when it did not."""
    if result.returncode == 0:
        return ""
    text = f"{result.stdout}\n{result.stderr}"
    if "EOTP" in text or "/-/v1/done" in text or "one-time pass" in text:
        return "2FA was not approved in time"
    if "E401" in text or "ENEEDAUTH" in text:
        return "npm says you are not logged in"
    if "E403" in text:
        return "npm says this account may not change the package"
    lines = [ln.strip() for ln in text.splitlines() if "npm error" in ln]
    lines = [ln for ln in lines if not ln.startswith("npm error code")]
    return lines[0].removeprefix("npm error").strip() if lines else "npm failed"


def parse_trust_list(text: str) -> list[dict]:
    """The publishers in the text of ``npm trust list`` (``key: value`` lines).

    >>> parse_trust_list("type: github\\nid: 1\\nfile: ci.yml\\nrepository: o/r\\n")
    [{'type': 'github', 'id': '1', 'file': 'ci.yml', 'repository': 'o/r'}]
    """
    found = []
    for line in text.splitlines():
        match = re.match(
            r"^(type|id|file|repository|environment|permissions): (.+)$", line
        )
        if not match:
            continue
        key, value = match.groups()
        if key == "type":
            found.append({})
        if found:
            found[-1][key] = value.strip()
    return found


def matches(entry: dict, publisher: Publisher) -> bool:
    """Whether a listed publisher is the one this workflow presents to npm."""
    return (
        entry.get("type") == "github"
        and entry.get("repository") == publisher.repo
        and entry.get("file") == publisher.workflow
        and entry.get("environment", "") == publisher.environment
        and "publish" in entry.get("permissions", "publish").split(", ")
    )


class NobodyThere(Exception):
    """Several 2FA prompts in a row went unanswered."""


@dataclass
class Sitting:
    """The steps that change something. ``run`` is captured, ``ask`` has the terminal."""

    items: list
    record: Record
    run: Callable = subprocess_run
    ask: Ask = ask_npm
    fetch: Callable = fetch_package
    out: Callable = print
    sleep: Callable = time.sleep
    clock: Callable = lambda: datetime.now(timezone.utc)
    unanswered: int = 0
    keep_workdir: bool = False

    def npm(self, *args: str) -> tuple[str, str]:
        """``(problem, output)`` of an npm call that may ask for 2FA."""
        result = self.ask(["npm", *args])
        problem = npm_problem(result)
        self.unanswered = self.unanswered + 1 if problem.startswith("2FA") else 0
        if self.unanswered >= MAX_UNANSWERED:
            raise NobodyThere
        return problem, result.stdout

    def login(self):
        if self.run(["npm", "whoami"]).returncode == 0:
            return
        self.out("Logging in to npm: approve it in the browser.")
        self.ask(["npm", "login"])
        if self.run(["npm", "whoami"]).returncode:
            raise SystemExit(
                "The npm login did not work. Nothing was changed: run it again."
            )

    def prepare(self, workdir: Path):
        """Build every first upload, before the login, so that its approvals sit together."""
        todo = [i for i in self.items if i.open and i.needs_upload]
        for n, item in enumerate(todo, 1):
            self.out(
                f"[{n}/{len(todo)}] building {item.package.name}, about half a minute"
            )
            folder = workdir / str(n)
            folder.mkdir()
            try:
                item.tarball = build_tarball(item.package, item.upload_version, folder)
            except TROUBLE as e:
                item.fail(f"not built: {e}")
                self.keep_workdir = True  # its log is in there
        _hold_incomplete_repositories(self.items)

    def upload(self):
        try:
            for item in [i for i in self.items if i.open and i.needs_upload]:
                self._try(item, self._upload_one)
        finally:  # no approval, and no two days, for what cannot be released now
            _hold_incomplete_repositories(self.items)

    def _try(self, item: Item, step: Callable):
        """Run one step of one package: what goes wrong stays with that package."""
        try:
            step(item)
        except NobodyThere:
            item.fail("2FA was not approved in time")
            raise
        except TROUBLE as e:
            item.fail(f"{type(e).__name__}: {e}")

    def _upload_one(self, item: Item):
        name, version = item.package.name, item.upload_version
        self.out(f"\n{name}: uploading {version}")
        tag = "next" if "-" in version else "latest"
        problem, text = self.npm(
            "publish", str(item.tarball), "--access", "public", "--tag", tag,
            "--ignore-scripts", "--provenance=false",
        )  # fmt: skip
        if problem and "previously published" not in text:
            item.fail(f"not uploaded: {problem}")
            return
        self.record.update(name, uploaded=version)
        item.npm = OnNpm(versions=(version,))
        item.outcome = f"{version} uploaded"
        item.finished = item.by_hand

    def _wait_for(self, name: str, *, tries: int = 30, pause: int = 10) -> bool:
        """Whether npm shows a real version of a package it was just given."""
        for attempt in range(tries):
            try:
                if OnNpm.of(self.fetch(name)).versions:
                    return True
            except TROUBLE:
                pass  # the network: ask again
            if not attempt:
                self.out(f"{name}: waiting for npm to show it, about two minutes")
            self.sleep(pause)
        return False

    def attach(self):
        """The right publisher on every package that lacks a live one."""
        todo = [i for i in self.items if i.open and i.needs_publisher]
        # new names last: npm needs a moment before it knows them
        for n, item in enumerate(sorted(todo, key=lambda i: bool(i.package.first)), 1):
            self.out(f"\n[{n}/{len(todo)}] {item.package.name}: its trusted publisher")
            self._try(item, self._attach_one)

    def _trust(self, *args: str) -> tuple[str, str]:
        self.sleep(TRUST_PAUSE)
        return self.npm("trust", *args)

    def _attach_one(self, item: Item):
        name, publisher = item.package.name, item.package.publisher
        if item.package.first and not self._wait_for(name):
            item.fail("npm does not show the upload yet")
            return
        problem, text = self._trust("list", name)
        if problem:
            item.fail(f"publishers not read: {problem}")
            return
        listed = parse_trust_list(text)
        proven = [
            e for e in listed
            if e.get("id") in item.npm.publisher_ids
            and e.get("repository") == publisher.repo
        ]  # fmt: skip
        item.proven = any(matches(e, publisher) for e in proven)
        old = [e for e in listed if e not in proven]
        if not item.proven:
            if any(matches(e, publisher) for e in old) and self._is_running(item):
                item.fail("its workflow is running just now, perhaps to release it")
                return
            if not self._replace(item, old):
                for e in proven:
                    item.outcome += (
                        f". It has one that works, {e.get('file')}: "
                        "name that one in the plan, or remove it on npm"
                    )
                return
        item.attached_at = self.clock()
        item.outcome = "attached"
        self.record.update(
            name,
            publisher=asdict(publisher),
            attached_at=item.attached_at.isoformat(),
            proven=item.proven,
        )

    def _replace(self, item: Item, old: Sequence[dict]) -> bool:
        """Remove the publishers in ``old``, attach the right one; whether it worked."""
        name, publisher = item.package.name, item.package.publisher
        removed = ""
        for entry in old:
            # npm does not say which ones have expired; this one never published
            why = "may have expired" if matches(entry, publisher) else "does not match"
            self.out(
                f"{name}: removing a publisher that {why}:\n"
                f"  {entry.get('repository')} {entry.get('file')}"
            )
            problem, _ = self._trust("revoke", name, "--id", entry.get("id", ""))
            if problem:
                item.fail(f"old publisher not removed: {problem}")
                return False
            removed = " (the old one is already removed)"
        item.outcome = f"no publisher now{removed}" if removed else ""
        problem, _ = self._trust(*trust_command(publisher)[2:])
        if problem:
            item.fail(f"publisher not attached: {problem}{removed}")
        return not problem

    def _is_running(self, item: Item) -> bool:
        """Whether the package's workflow is at work now, where its releases come from."""
        package = item.package
        # the run of a GitHub release has the tag as its branch
        on_tag = package.release["how"] == "github-release"
        where = "" if on_tag else f"&branch={item.source.branch}"
        runs = _gh_json(
            self.run,
            f"repos/{package.repo}/actions/workflows/{package.workflow}/runs"
            f"?per_page=10{where}",
        )["workflow_runs"]
        return any(r["status"] != "completed" for r in runs)

    def release(self):
        """Start each repository's release once, if all of its packages are attached."""
        by_repo: dict[str, list[Item]] = {}
        for item in self.items:
            if not item.done and not item.reason:
                by_repo.setdefault(item.package.repo, []).append(item)
        for repo, group in by_repo.items():
            waiting = [i for i in group if not i.by_hand]
            if any(
                i.failed or (i.attached_at is None and not i.by_hand) for i in group
            ):
                for item in waiting:
                    if item.attached_at and not item.failed:
                        item.fail(
                            "attached, but not released: see the others of its repository"
                        )
                continue
            if not waiting:
                continue
            try:
                started = self._start(repo, waiting)
            except TROUBLE as e:
                for item in waiting:
                    item.fail(f"attached, but the release did not start: {e}")
                continue
            for item in waiting:
                item.outcome, item.finished = f"attached, {started}", True

    def _start(self, repo: str, group: Sequence[Item]) -> str:
        """Start the release of ``group``, all of one repository; what happened, in words."""
        package, source = group[0].package, group[0].source
        release = package.release
        if release["how"] == "later":
            return f"{release['by']} to release"
        versions = sorted(f"{i.package.name}@{i.version}" for i in group)

        def note(sha: str, started: Optional[datetime] = None):
            started = (started or self.clock()).isoformat()
            self.record.update(repo, started=started, sha=sha, versions=versions)

        # read now, not at the start: others may have pushed in the meantime
        head = _gh_json(self.run, f"repos/{repo}/git/ref/heads/{source.branch}")
        head = head["object"]["sha"]
        before = self.record.get(repo)
        if set(versions) <= set(before.get("versions", [])):
            since = _time(before["started"])
            again = self._restart(package, before["sha"], since=since, head=head)
            if again:
                return again
        if release["how"] == "rerun":
            path = f"repos/{repo}/actions/runs/{release['run']}"
            sha = _gh_json(self.run, path)["head_sha"]
            self._gh("run", "rerun", str(release["run"]), "-R", repo)
            note(sha)
        elif release["how"] == "github-release":
            return self._github_release(package, head, note=note)
        else:
            self._release_commit(
                repo,
                source.branch,
                head,
                release["subject"],
                touch=release.get("touch"),
                note=note,
            )
        return "release started"

    def _restart(
        self, package: Package, sha: str, *, since: datetime, head: str
    ) -> str:
        """Take up the release an earlier run started; ``""`` when a new one is needed.

        ``head`` is what the default branch is now: a failed release is run again only
        while it still is that commit, else what was fixed since would not be released.
        """
        repo, now = package.repo, self.clock()
        by_commit = package.release["how"] == "commit"
        runs = _gh_json(self.run, f"repos/{repo}/actions/runs?head_sha={sha}")
        runs = [
            r for r in runs["workflow_runs"]
            if r["path"].split("@")[0] == f"{WORKFLOWS_DIR}/{package.workflow}"
        ]  # fmt: skip
        if any(r["status"] != "completed" for r in runs):
            return "release under way"
        failed = [
            r for r in runs if r["conclusion"] in ("failure", "cancelled", "timed_out")
        ]
        if failed and by_commit and head != sha:
            return ""
        try:
            for r in failed:
                self._gh("run", "rerun", str(r["id"]), "-R", repo, "--failed")
        except RuntimeError:  # GitHub runs nothing again after a month
            if by_commit:
                return ""
            raise
        if failed and head != sha:
            tag = package.release.get("tag") or "its run"
            return (
                f"failed release restarted ({tag} is on an older commit than main: "
                "if it fails again, the plan needs a new one)"
            )
        if failed:
            return "failed release restarted"
        # green, or no run at all: give npm and GitHub the time to show it, then start anew
        if runs:
            fresh = now - max(_time(r["updated_at"]) for r in runs) < VERSION_APPEARS
        else:
            fresh = now - since < RUN_APPEARS
            if fresh and by_commit and head != sha:  # stopped before it was pushed?
                compared = _gh_json(self.run, f"repos/{repo}/compare/{sha}...{head}")
                fresh = compared["status"] == "ahead"
        return "release under way" if fresh else ""

    def _github_release(self, package: Package, head: str, *, note: Callable) -> str:
        """Publish the plan's GitHub release on ``head``, or take up the one there is."""
        repo, tag = package.repo, package.release["tag"]
        try:
            self._gh(
                "release", "create", tag, "-R", repo, "--target", head,
                "--title", tag, "--generate-notes",
            )  # fmt: skip
        except RuntimeError as e:
            if "already exists" not in str(e):
                raise
            sha = _gh_json(self.run, f"repos/{repo}/commits/{tag}")["sha"]
            found = _gh_json(self.run, f"repos/{repo}/releases/tags/{tag}")
            since = _time(found["published_at"])
            again = self._restart(package, sha, since=since, head=head)
            if not again:
                raise RuntimeError(f"release {tag} exists and published nothing") from e
            note(sha, since)
            return again
        note(head)
        return "release started"

    def _release_commit(
        self,
        repo: str,
        branch: str,
        head: str,
        subject: str,
        *,
        touch: Optional[str],
        note: Callable,
    ):
        """Push a commit on ``head`` whose subject arms the publish job."""
        commits = f"repos/{repo}/git/commits"
        tree = _gh_json(self.run, f"{commits}/{head}")["tree"]["sha"]
        if touch:
            found = _gh_json(self.run, f"repos/{repo}/contents/{touch}?ref={head}")
            text = base64.b64decode(found["content"]).decode("utf-8")
            if not text:  # GitHub leaves out what is too large
                raise RuntimeError(f"{touch} cannot be read")
            # back and forth, so that releases do not pile up blank lines
            text = text[:-1] if text.endswith("\n\n") else text + "\n"
            tree = _gh_json(
                self.run, f"repos/{repo}/git/trees", "-f", f"base_tree={tree}",
                "-f", f"tree[][path]={touch}", "-f", "tree[][mode]=100644",
                "-f", "tree[][type]=blob", "-f", f"tree[][content]={text}",
            )["sha"]  # fmt: skip
        commit = _gh_json(
            self.run, commits, "-f", f"message={subject}",
            "-f", f"tree={tree}", "-f", f"parents[]={head}",
        )["sha"]  # fmt: skip
        note(commit)  # before the push: a stop in between must not lead to two releases
        # not forced: refused if somebody pushed meanwhile, and then a second run does it
        _gh_json(
            self.run, "-X", "PATCH", f"repos/{repo}/git/refs/heads/{branch}",
            "-f", f"sha={commit}",
        )  # fmt: skip

    def _gh(self, *args: str):
        result = self.run(["gh", *args])
        if result.returncode:
            raise RuntimeError(" ".join((result.stderr or result.stdout).split()))


# --------------------------------------------------------------------------------------
# What the owner reads


def _table(rows: Sequence[Sequence[str]]) -> str:
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    return "\n".join(
        "  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip()
        for row in rows
    )


def _wrapped(text: str, indent: str = "") -> str:
    return textwrap.fill(
        text, WIDTH, initial_indent=indent, subsequent_indent=indent,
        break_long_words=False, break_on_hyphens=False,
    )  # fmt: skip


def _by_reason(title: str, pairs: Sequence[tuple[str, str]]) -> list[str]:
    """``title``, then each reason once with the packages it holds for."""
    if not pairs:
        return []
    names: dict[str, list[str]] = {}
    for name, reason in pairs:
        names.setdefault(reason, []).append(name)
    lines = ["", title]
    for reason, those in names.items():
        lines += [_wrapped(", ".join(those), "  "), _wrapped(reason, "      ")]
    return lines


def _plan_of(item: Item) -> str:
    steps = []
    if item.needs_upload:
        steps.append(f"upload {item.upload_version}")
    if item.needs_publisher:
        steps.append("attach")
    if not item.by_hand:
        release = item.package.release
        later = release["how"] == "later"
        steps.append(f"{release['by']} to release" if later else "release")
    return ", ".join(steps)


def describe(plan: Plan, items: Sequence[Item]) -> str:
    """What will happen, what is left out, and what it costs the owner."""
    todo = [i for i in items if i.open]
    done = [i.package.name for i in items if i.done]
    text = [plan.title, ""]
    if todo:
        rows = [("package", "npm has", "gets", "steps")]
        rows += [
            (i.package.name, i.npm.latest or "-", i.version, _plan_of(i)) for i in todo
        ]
        text.append(_table(rows))
    if done:
        text += ["", "Done already:", _wrapped(", ".join(done), "  ")]
    text += _by_reason(
        "Not ready, so left out this time (a later run looks again):",
        [(i.package.name, i.reason) for i in items if i.reason],
    )
    text += _by_reason(
        "Not in this sitting:", [(o["name"], o["why"]) for o in plan.left_out]
    )
    text.append("")
    uploads = sum(i.needs_upload for i in todo)
    attaches = sum(i.needs_publisher for i in todo)
    fewest, most = count_prompts(uploads=uploads, attaches=attaches)
    if not most:
        return "\n".join([*text, "Nothing here needs an npm login."])
    minutes = estimate_minutes(uploads=uploads, attaches=attaches)
    says = [
        f"2FA: about {fewest} approvals, the login included, if you tick npm's "
        f'"skip for the next 5 minutes" box each time; up to {most} if you do not.',
        f"Time: about {minutes} minutes. Ctrl-C stops it at any point, and the same "
        "command goes on from there.",
    ]
    if uploads:
        says.append(f"Uploads: {uploads} new names. An upload is public for good.")
    hows = {i.package.repo: i.package.release["how"] for i in todo if not i.by_hand}
    starts = [
        (sum(h == "commit" for h in hows.values()), "a commit on main"),
        (sum(h == "github-release" for h in hows.values()), "a GitHub release"),
        (sum(h == "rerun" for h in hows.values()), "its last run, again"),
    ]
    starts = [f"{what} (repositories: {n})" for n, what in starts if n]
    if starts:
        says.append(f"Releases it starts: {'; '.join(starts)}.")
    says.append(
        "Publishers attached now can only be seen after the login. One that names "
        "another repository, or never published, is replaced; each is printed."
    )
    return "\n".join([*text, *map(_wrapped, says)])


def summarize(items: Sequence[Item]) -> str:
    """The end table, and the time by which the releases must be out."""
    good = [i for i in items if i.finished or i.done]
    text = []
    if good:
        rows = [("package", "npm had", "gets", "what happened")]
        rows += [
            (
                i.package.name,
                i.npm.latest or "-",
                i.version,
                i.outcome or "done already",
            )
            for i in good
        ]
        text.append(_table(rows))
    text += _by_reason(
        "NOT FINISHED (run the same command again):",
        [
            (i.package.name, i.outcome or "not reached")
            for i in items
            if i.failed or (i.open and not i.finished)
        ],
    )
    text += _by_reason(
        "STILL TO DO, not ready this time (run the same command again later):",
        [
            (i.package.name, f"{i.outcome}; {i.reason}" if i.outcome else i.reason)
            for i in items
            if i.reason
        ],
    )
    waiting = [i for i in items if i.attached_at and not i.done and not i.proven]
    if waiting:
        deadline = min(i.attached_at for i in waiting) + PUBLISHER_LIFETIME
        says = (
            f"Every release must be on npm by {deadline.astimezone():%a %d %b %H:%M %Z}, "
            "or its publisher expires and has to be attached again."
        )
        text += ["", _wrapped(says)]
    later = {
        i.package.release["by"]
        for i in items
        if i.finished and not i.done and i.package.release["how"] == "later"
    }
    if later:
        text.append(f"To be told now: {', '.join(sorted(later))}.")
    return "\n".join(text)


def _report(plan: Plan, text: str, *, run, out):
    """Post the end table on the plan's issue, if that repository is private."""
    match = re.fullmatch(r"([\w.-]+/[\w.-]+)#(\d+)", plan.report)
    if not match:
        return
    repo, number = match.groups()
    try:
        if not _gh_json(run, f"repos/{repo}")["private"]:
            raise RuntimeError(f"{repo} is public")
        body = f"The npm sitting has ended.\n\n```text\n{text}\n```"
        _gh_json(run, f"repos/{repo}/issues/{number}/comments", "-f", f"body={body}")
    except TROUBLE as e:
        out(f"(not posted on {plan.report}: {e})")
    else:
        out(f"Posted on {plan.report}.")


def _npm_version_problem(run) -> str:
    result = run(["npm", "--version"])
    numbers = tuple(int(n) for n in re.findall(r"\d+", result.stdout or "")[:2])
    if result.returncode or not numbers:
        return "npm is not on PATH"
    if numbers < MIN_NPM:
        return f"npm {result.stdout.strip()} is too old: run `npm install -g npm@11`"
    return ""


def run_npm_sitting(
    plan: Plan,
    *,
    dry_run: bool = False,
    check: bool = False,
    by_hand: bool = False,
    run=subprocess_run,
    ask: Ask = ask_npm,
    fetch=fetch_package,
    out: Callable[[str], None] = print,
    sleep=time.sleep,
    clock=lambda: datetime.now(timezone.utc),
    interactive: Optional[bool] = None,
    record: Optional[Record] = None,
) -> int:
    """:func:`npm_sitting` with everything that touches the world injectable; exit status."""
    record = record or Record(record_path(plan))
    if check:
        found = _on_npm(plan, fetch)
        rows = [("package", "npm serves", "provenance", "waits for")]
        rows += [
            (i.package.name, i.npm.latest or "-", "yes" if i.npm.provenance else "no",
             "" if i.done else i.reason or i.package.version)
            for i in found
        ]  # fmt: skip
        out(_table(rows))
        return 0 if all(i.done for i in found) else 1
    items = look(
        plan, run=run, fetch=fetch, record=record, now=clock(), by_hand=by_hand
    )
    out(describe(plan, items))
    if dry_run:
        out("\nDry run: nothing was changed and nothing was asked.")
        return 0
    todo = [i for i in items if i.open]
    if not todo:
        return 0
    if interactive is None:
        interactive = sys.stdin.isatty() and sys.stdout.isatty()
    if not interactive:
        raise SystemExit("Run this in a terminal: npm asks for 2FA there.")
    problem = _npm_version_problem(run)
    if problem:
        raise SystemExit(problem)
    sitting = Sitting(items, record, run, ask, fetch, out, sleep, clock)
    workdir = Path(tempfile.mkdtemp(prefix="npm-sitting-"))
    try:
        sitting.prepare(workdir)
        if any(i.open and (i.needs_upload or i.needs_publisher) for i in items):
            sitting.login()
        try:
            sitting.upload()
            sitting.attach()
        except NobodyThere:
            out("\nTwo approvals in a row were not given, so this stops asking.")
        sitting.release()  # needs no approval, and the two days are running
    except KeyboardInterrupt:
        out("\nStopped. The same command goes on from here.")
    finally:
        if not sitting.keep_workdir:
            shutil.rmtree(workdir, ignore_errors=True)
    text = summarize(items)
    out("\n" + text)
    _report(plan, text, run=run, out=out)
    return 1 if any(i.failed or (i.open and not i.finished) for i in items) else 0


def npm_sitting(
    plan: str, *, dry_run: bool = False, check: bool = False, by_hand: bool = False
):
    """Do what npm needs its account owner for, in one sitting: first uploads and publishers.

    ``plan`` is a TOML file, or ``owner/repo:path`` to read it from GitHub. ``--dry-run``
    shows what would happen and how many 2FA approvals it takes, and asks for nothing.
    ``--check`` shows what npm serves now and exits 0 once every release is out.
    ``--by-hand`` uploads packages that are not on npm yet at their real version and
    attaches no publisher to them.
    """
    if os.name == "nt" and not (dry_run or check):
        raise SystemExit("npm-sitting needs a macOS or Linux terminal")
    try:
        status = run_npm_sitting(
            read_plan(plan), dry_run=dry_run, check=check, by_hand=by_hand
        )
    except TROUBLE as e:
        raise SystemExit(f"npm-sitting: {e}") from None
    if status:
        raise SystemExit(status)
