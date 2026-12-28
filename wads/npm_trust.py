"""``wads npm-trust``: find a repo's npm publishers and attach Trusted Publishers.

npm trusted publishing (OIDC, see the ``npm-publishing`` skill) needs, per package,
one ``npm trust github <pkg> --file <caller workflow> --repo <owner>/<repo> [--env E]
--allow-publish -y`` (npm >= 11.15, an owner login with 2FA) and the package must already
exist on npm. Doing that by hand across a fleet means finding, for every package, the
workflow that publishes it. This module does the finding, reports it, and optionally
runs the commands:

1. **Discover** (:func:`discover`): the workflows under ``.github/workflows`` that publish
   (``npm publish``, ``pnpm publish``, ``pnpm -r publish``, ``changeset publish``,
   ``changesets/action`` with a ``publish:`` command, a script such as ``pnpm release``
   that runs one of those, or a caller of a wads ``npm-ci*.yml`` reusable workflow), and
   the non-private packages each publishes (the package in the working directory, every
   workspace member for ``-r`` / ``--workspaces`` / changesets, or the ``--filter``ed
   ones), with the job's ``environment``. A ``--dry-run``, a commented or ``echo``ed
   line, or ``npm run publish:docs`` is not a publish. For a reusable workflow npm checks
   the *caller's* filename, which is the file found here.
2. **Report** (:func:`npm_trust`, the default): one row per (package, workflow,
   environment), saying whether the package is on npm or needs a first manual publish;
   a row whose name or environment cannot be resolved (``${{ ... }}``) or is unsafe to
   pass to npm says so and is never run.
3. **Apply** (``apply=True``): run ``npm trust github`` for each package that is on npm
   and whose publishers could be read, continue past per-package failures, and verify
   with ``npm trust list``.

Everything that touches the world (``npm``, ``git``) goes through one injectable
``run`` callable, so the discovery and the plan are testable without a network.

>>> trust_command(Publisher("@x/a", "o/r", "release.yml", "npm"))
['npm', 'trust', 'github', '@x/a', '--file', 'release.yml', '--repo', 'o/r', '--env', 'npm', '--allow-publish', '-y']
"""

from __future__ import annotations

import fnmatch
import json
import os
import posixpath
import re
import shlex
import subprocess
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Callable, Optional, Sequence

import yaml

WORKFLOWS_DIR = ".github/workflows"
FORMATS = ("table", "tsv", "json")
#: Seconds one npm/git call may take (npm may wait on an OTP or a web login).
CALL_TIMEOUT = 60
#: What wads' reusable npm workflows publish when the caller passes no ``package-dir``.
WADS_REUSABLE_DEFAULT_DIR = {"npm-ci.yml": "js", "npm-ci-monorepo.yml": "."}
_WADS_REUSABLE_RE = re.compile(r"i2mint/wads/\.github/workflows/(npm-ci[\w-]*\.yml)")
_GITHUB_REMOTE_RE = re.compile(
    r"^\s*(?:(?:https?|ssh|git)://)?(?:[^@/\s]+@)?(?:www\.|ssh\.)?github\.com"
    r"(?::\d+/|[:/])/?([^/\s]+)/([^/\s]+?)(?:\.git)?/?\s*$",
    re.IGNORECASE,
)
_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")
_NPM_NAME_RE = re.compile(r"^(@[a-z0-9~][a-z0-9._~-]*/)?[a-z0-9~][a-z0-9._~-]*$")
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_WORKFLOW_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*\.ya?ml$")
#: ``yarn workspaces foreach`` flags that take a value (so it is not mistaken for the command).
_FOREACH_VALUE_FLAGS = {
    "--include",
    "--exclude",
    "--from",
    "--since",
    "--from-since",
    "-j",
    "--jobs",
    "--worktree",
}


@dataclass(frozen=True)
class ManagerFlags:
    """The flags of one package manager that change what a publish call covers.

    Each manager reads the same spelling differently (pnpm's ``-w`` is the workspace
    root and takes no value, npm's ``-w`` names a member and takes one), so the flags
    are per manager, never shared sets. Only ``filter`` and ``directory`` flags take a
    value; every other flag is read as a switch.
    """

    filter: frozenset = frozenset()  # take a value: select workspace members
    directory: frozenset = frozenset()  # take a value: run in another directory
    recursive: frozenset = frozenset()  # switch: every workspace member
    root: frozenset = frozenset()  # switch: the workspace root
    with_root: frozenset = frozenset()  # switch: a whole-workspace call covers the root

    @property
    def value(self) -> frozenset:
        """Flags that consume the next token."""
        return self.filter | self.directory


MANAGER_FLAGS = {
    "npm": ManagerFlags(
        filter=frozenset({"-w", "--workspace"}),
        directory=frozenset({"--prefix", "-C"}),
        recursive=frozenset({"-ws", "--workspaces"}),
        with_root=frozenset({"--include-workspace-root"}),
    ),
    "pnpm": ManagerFlags(
        filter=frozenset({"--filter", "-F"}),
        directory=frozenset({"--dir", "-C"}),
        recursive=frozenset({"-r", "--recursive"}),
        root=frozenset({"-w", "--workspace-root"}),
        with_root=frozenset({"--include-workspace-root"}),
    ),
    "yarn": ManagerFlags(directory=frozenset({"--cwd"})),
}
_SHELL_KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "time"}
#: Prefix of a selector that subtracts its matches (pnpm ``--filter '!x'``).
_EXCLUDE = "!"
#: Selector syntax we cannot evaluate (``...[origin/main]``, ``{dir}``): never guess a set.
_UNRESOLVABLE_SELECTOR_RE = re.compile(r"[\[\]{}]")
#: Subcommands whose arguments may mention ``publish`` without publishing anything.
_NON_PUBLISH_SUBCOMMANDS = {
    "help",
    "install",
    "i",
    "add",
    "view",
    "info",
    "exec",
    "dlx",
    "remove",
    "rm",
    "uninstall",
    "un",
    "update",
    "up",
    "upgrade",
    "search",
    "why",
    "link",
}
#: Release tools that publish the package in their directory (and are not an
#: ``npm publish`` call we can read): ``release-it``, ``semantic-release``.
_RELEASE_TOOLS = {"release-it", "semantic-release"}
_MAX_SCRIPT_DEPTH = 5
_PRUNED_DIRS = {"node_modules", ".git"}


@dataclass(frozen=True)
class Publisher:
    """One package that one workflow job publishes: what ``npm trust github`` needs.

    ``problem`` is set when the row cannot be acted on (unresolved expression, name
    npm would read as an option); such rows are reported, never run.
    """

    package: str
    repo: str
    workflow: str
    environment: str = ""
    problem: str = ""
    publishing_disabled: bool = False  # a wads npm-ci caller with wads.ci.publish off
    manifest: str = ""  # the package.json, from the repo's root; "" when not read
    version: str = ""  # the version in it
    repository: str = ""  # the address in its ``repository``

    @property
    def repository_problem(self) -> str:
        """What is wrong with ``repository``, else ``""`` (also when nothing was read).

        npm refuses a trusted publish unless it names the GitHub repository the job runs
        in, letter case included.

        >>> read = Publisher("p", "o/r", "ci.yml", manifest="package.json")
        >>> read.repository_problem, replace(read, repository="o/x").repository_problem
        ('is missing', "is 'o/x'")
        >>> replace(read, repository="github:o/r").repository_problem
        ''
        """
        if not self.manifest or not _REPO_RE.match(self.repo):
            return ""
        if repository_slug({"repository": self.repository}) == self.repo:
            return ""
        return f"is {self.repository!r}" if self.repository else "is missing"


@dataclass(frozen=True)
class Row:
    """A :class:`Publisher` plus what npm says about it (``None`` = unknown / not read)."""

    publisher: Publisher
    on_npm: Optional[bool] = None
    trusted: Optional[bool] = None
    released: Optional[bool] = None  # the version in package.json is on npm already

    @property
    def status(self) -> str:
        if self.publisher.problem:
            return f"skipped ({self.publisher.problem})"
        if self.on_npm is None:
            status = "unknown"
        elif not self.on_npm:
            status = "first-publish-needed"
        elif self.trusted is None:
            status = "on-npm, publishers not read"
        else:
            status = "trusted" if self.trusted else "on-npm"
        return status + (
            " (publishing disabled)" if self.publisher.publishing_disabled else ""
        )

    @property
    def actionable(self) -> bool:
        """Whether ``--apply`` would run ``npm trust github`` for this row."""
        return (
            not self.publisher.problem
            and not self.publisher.repository_problem
            and self.on_npm is True
            and self.trusted is False
        )

    @property
    def unread(self) -> bool:
        """Whether the package is on npm and its publishers could not be read."""
        return (
            not self.publisher.problem and self.on_npm is True and self.trusted is None
        )


@dataclass
class Outcome:
    """What :func:`apply_trust` did for one row."""

    row: Row
    action: str  # "attached" | "already-trusted" | "skipped" | "failed"
    detail: str = ""
    verified: Optional[bool] = None


Run = Callable[[Sequence[str]], "subprocess.CompletedProcess"]


def subprocess_run(argv: Sequence[str]) -> "subprocess.CompletedProcess":
    """The default ``run``: captured, no stdin, time-limited; a missing tool is rc 127."""
    try:
        return subprocess.run(
            list(argv),
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=CALL_TIMEOUT,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(
            argv, 127, "", f"{argv[0]!r} not found on PATH"
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            argv, 124, "", f"timed out after {CALL_TIMEOUT}s"
        )


# --------------------------------------------------------------------------------------
# Reading publish commands


@dataclass(frozen=True)
class PublishCall:
    """One publish command: where it runs and which workspace members it covers."""

    directory: str = "."
    everything: bool = False  # -r / --workspaces / changesets: every workspace member
    filters: tuple = ()  # --filter / --workspace selectors
    workspace_root: bool = False  # pnpm -w: the workspace root, wherever the call runs
    include_root: bool = False  # a "whole workspace" call also covers a public root
    script: str = ""  # members that define this script and whose script publishes
    wads_caller: bool = False  # a call of wads' own npm-ci*.yml reusable workflow
    problem: str = ""  # the call publishes something we cannot name


def _tokens(segment: str) -> list[str]:
    try:
        return shlex.split(segment)
    except ValueError:
        return segment.split()


def _split_flags(tokens: list[str], cwd: str) -> dict:
    """Flags, filters, ``-C`` directory and positionals (with their index) of a pm call."""
    table = MANAGER_FLAGS[tokens[0]]
    found = {
        "flags": set(),
        "filters": [],
        "where": cwd,
        "positional": [],
        "problem": "",
    }
    index = 1
    while index < len(tokens):
        token = tokens[index]
        name, _, inline = token.partition("=")
        if token.startswith("-"):
            found["flags"].add(name)
            takes_value = name in table.value
            if takes_value and not inline and index + 1 < len(tokens):
                index += 1
                inline = tokens[index]
            if name in table.filter and inline:
                found["filters"].append(inline)
                if _UNRESOLVABLE_SELECTOR_RE.search(inline):
                    found["problem"] = (
                        f"{tokens[0]} selector {inline!r} is unresolvable"
                    )
            if name in table.directory and inline:
                found["where"] = posixpath.normpath(posixpath.join(cwd, inline))
        else:
            found["positional"].append((index, token))
        index += 1
    found["recursive"] = bool(found["flags"] & table.recursive)
    found["workspace_root"] = bool(found["flags"] & table.root)
    found["include_root"] = bool(found["flags"] & table.with_root)
    return found


def _foreach_command(
    tokens: list[str],
) -> Optional[tuple[list[str], list[str], str, str]]:
    """``(command, filters, problem, script)`` of ``yarn workspaces foreach [flags] CMD``.

    A ``yarn run SCRIPT`` / ``yarn SCRIPT`` command runs in the members that define the
    script: ``command`` is empty and ``script`` names it, for :func:`packages_of` to
    resolve against each member's ``scripts``.
    """
    rest = tokens[tokens.index("foreach") + 1 :]
    filters, problem, at = [], "", 0
    while at < len(rest) and rest[at].startswith("-"):
        name, _, inline = rest[at].partition("=")
        value = inline
        if name in _FOREACH_VALUE_FLAGS and not inline and at + 1 < len(rest):
            at += 1
            value = rest[at]
        if name in ("--include", "--from"):
            filters.append(value)
        elif name == "--exclude":
            filters.append(_EXCLUDE + value)
        elif name in ("--since", "--from-since"):
            problem = f"yarn foreach {name} selects an unresolvable set"
        at += 1
    command = rest[at:]
    if command[:1] == ["exec"]:  # `foreach exec [--] npm publish`
        command = [t for t in command[1:] if t != "--"]
    if not command:
        return None
    script = ""
    if command[0] not in MANAGER_FLAGS:
        script = command[1] if command[0] == "run" and len(command) > 1 else command[0]
        command = []
    return command, filters, problem, script


def _wrapped_calls(
    tokens: list[str], cwd: str, scripts: dict, depth: int
) -> Optional[list[PublishCall]]:
    """Publish calls of ``pnpm -r exec CMD`` / ``yarn workspaces foreach ... CMD``.

    The outer ``-r`` / ``--filter`` / ``-C`` apply to the wrapped command. ``None`` when
    ``tokens`` wrap nothing.
    """
    script = ""
    if "foreach" in tokens:
        wrapped = _foreach_command(tokens)
        if wrapped is None:
            return None
        inner, filters, problem, script = wrapped
        outer = {"filters": filters, "where": cwd}
        everything, include_root = True, True  # foreach -A covers a public root too
    else:
        outer = _split_flags(tokens, cwd)
        positional = outer["positional"]
        if not positional or positional[0][1] != "exec":
            return None
        inner = tokens[positional[0][0] + 1 :]
        if inner[:1] == ["--"]:  # `pnpm -r exec -- npm publish`
            inner = inner[1:]
        everything, problem = outer["recursive"], outer["problem"]
        include_root = outer["include_root"]
    whole = PublishCall(
        cwd, True, tuple(outer["filters"]), include_root=include_root, script=script
    )
    if script:
        return [whole]
    if not inner and problem:  # a command we cannot follow, but must not drop
        return [replace(whole, problem=problem)]
    if not inner or depth >= _MAX_SCRIPT_DEPTH:
        return []
    calls = publish_calls(
        shlex.join(inner), scripts, directory=outer["where"], _depth=depth + 1
    )
    return [
        replace(
            c,
            everything=c.everything or everything,
            filters=c.filters or tuple(outer["filters"]),
            problem=c.problem or problem,
            include_root=c.include_root or include_root,
        )
        for c in calls
    ]


def _npm_call(
    tokens: list[str], cwd: str, scripts: dict, depth: int
) -> list[PublishCall]:
    """``npm|pnpm|yarn [flags] <sub> ...``: a publish, or a script that may run one."""
    wrapped = _wrapped_calls(tokens, cwd, scripts, depth)
    if wrapped is not None:
        return wrapped
    parsed = _split_flags(tokens, cwd)
    flags, filters, where = parsed["flags"], parsed["filters"], parsed["where"]
    positional = [token for _, token in parsed["positional"]]
    if "--dry-run" in flags or not positional:
        return []
    sub = positional[0]
    if sub == "npm" and positional[1:2] == [
        "publish"
    ]:  # yarn berry: `yarn npm publish`
        sub = "publish"
    if sub == "publish":
        target = positional[1] if len(positional) > 1 else ""
        if target and not target.endswith((".tgz", ".tar.gz")) and "/" in target:
            where = posixpath.normpath(
                posixpath.join(where, target)
            )  # `npm publish ./dir`
        return [
            PublishCall(
                where,
                parsed["recursive"],
                tuple(filters),
                workspace_root=parsed["workspace_root"],
                include_root=parsed["include_root"],
                problem=parsed["problem"],
            )
        ]
    if (
        "publish" in positional[1:]
        and sub not in ("run", "run-script")
        and sub not in _NON_PUBLISH_SUBCOMMANDS
    ):
        # a flag we do not know took the real subcommand's place: never drop the call
        return [
            PublishCall(where, problem=f"unrecognised {tokens[0]} flag before publish")
        ]
    if sub in _RELEASE_TOOLS and not isinstance(scripts.get(sub), str):
        return [PublishCall(where)]  # `yarn release-it`: the tool run directly
    script = (
        positional[1] if sub in ("run", "run-script") and len(positional) > 1 else sub
    )
    if depth < _MAX_SCRIPT_DEPTH and isinstance(scripts.get(script), str):
        return publish_calls(scripts[script], scripts, directory=cwd, _depth=depth + 1)
    return []


def publish_calls(
    text: str, scripts: Optional[dict] = None, *, directory: str = ".", _depth: int = 0
) -> list[PublishCall]:
    """The publish commands in a shell script text, following ``cd`` and package scripts.

    >>> publish_calls("pnpm -r publish --access public")[0].everything
    True
    >>> publish_calls("cd packages/a && npm publish")[0].directory
    'packages/a'
    >>> publish_calls("npm publish --dry-run\\n# npm publish\\necho npm publish")
    []
    >>> publish_calls("pnpm release", {"release": "changeset publish"})[0].everything
    True
    """
    scripts = scripts or {}
    calls, cwd = [], directory
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        for segment in _SPLIT_RE.split(line):
            tokens = _tokens(segment)
            while tokens and (
                tokens[0] in _SHELL_KEYWORDS
                or re.fullmatch(r"[A-Za-z_]\w*=.*", tokens[0])
            ):
                tokens = tokens[1:]  # leading `if`/`then`/... and VAR=value assignments
            if tokens and tokens[0] in ("npx", "pnpx", "bunx"):
                tokens = [t for t in tokens[1:] if t != "-y" and t != "--yes"]
                if tokens:  # `npx semantic-release@24`: the version is not the tool
                    tokens[0] = re.sub(r"(?<=.)@[^/@]*$", "", tokens[0])
            if not tokens:
                continue
            command = tokens[0]
            if command == "cd" and len(tokens) > 1:
                cwd = posixpath.normpath(posixpath.join(cwd, tokens[1]))
            elif command in ("changeset", "changesets") and tokens[1:2] == ["publish"]:
                if "--dry-run" not in tokens:
                    calls.append(PublishCall(cwd, everything=True))
            elif command in _RELEASE_TOOLS:
                if not {"--dry-run", "-d"} & set(tokens):
                    calls.append(PublishCall(cwd))
            elif command in ("npm", "pnpm", "yarn"):
                calls += _npm_call(tokens, cwd, scripts, _depth)
    return calls


# --------------------------------------------------------------------------------------
# Packages


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def workspace_globs(root: Path) -> list[str]:
    """The workspace patterns of the package at ``root`` (npm/yarn ``workspaces`` or pnpm)."""
    workspaces = _load_json(root / "package.json").get("workspaces")
    if isinstance(workspaces, dict):
        workspaces = workspaces.get("packages")
    patterns = list(workspaces) if isinstance(workspaces, list) else []
    pnpm = root / "pnpm-workspace.yaml"
    if pnpm.is_file():
        try:
            doc = yaml.safe_load(pnpm.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            doc = {}
        patterns += [p for p in (doc.get("packages") or []) if isinstance(p, str)]
    return patterns


def _glob_regex(pattern: str) -> "re.Pattern":
    """A workspace glob (``*`` within a segment, ``**`` across segments) as a regex."""
    parts = []
    for segment in pattern.strip("/").removeprefix("./").split("/"):
        if segment == "**":
            parts.append("(?:[^/]+/)*")
        else:
            parts.append(re.escape(segment).replace(r"\*", "[^/]*") + "/")
    return re.compile("^" + "".join(parts) + "$")


def _all_dirs(root: Path) -> list[Path]:
    """Every directory under ``root`` (not ``root``), never entering ``node_modules``."""
    found = []
    for current, names, _ in os.walk(root):
        names[:] = sorted(
            n for n in names if n not in _PRUNED_DIRS and not n.startswith(".")
        )
        if Path(current) != root:
            found.append(Path(current))
    return found


def glob_dirs(
    root: Path, pattern: str, *, directories: Optional[Sequence[Path]] = None
) -> list[Path]:
    """Directories under ``root`` matching a workspace glob, never entering ``node_modules``.

    ``directories`` (from a previous walk) spares walking the tree again for each pattern.
    """
    regex = _glob_regex(pattern)
    if directories is None:
        directories = _all_dirs(root)
    return [d for d in directories if regex.match(d.relative_to(root).as_posix() + "/")]


def select(items, patterns: Sequence[str], matches: Callable, *, default_all: bool):
    """Items picked by ``patterns``, where a ``!`` prefix subtracts its matches.

    With no inclusive pattern the result is every item (``default_all``) or none, minus
    the exclusions: ``pnpm --filter '!b'`` means "all but b", a workspace list of only
    ``!x`` globs means "no members".

    >>> select("abc", ["a", "!b"], str.__eq__, default_all=True)
    ['a']
    >>> select("abc", ["!b"], str.__eq__, default_all=True)
    ['a', 'c']
    >>> select("abc", ["!b"], str.__eq__, default_all=False)
    []
    """
    included = [p for p in patterns if not p.startswith(_EXCLUDE)]
    excluded = [p[len(_EXCLUDE) :] for p in patterns if p.startswith(_EXCLUDE)]
    return [
        item
        for item in items
        if (any(matches(item, p) for p in included) if included else default_all)
        and not any(matches(item, p) for p in excluded)
    ]


def workspace_manifests(root: Path) -> list[tuple[Path, dict]]:
    """``(directory, package.json)`` of ``root`` itself and its workspace members."""
    patterns = workspace_globs(root)
    members = select(
        _all_dirs(root) if patterns else [],
        patterns,
        lambda d, pattern: bool(
            _glob_regex(pattern).match(d.relative_to(root).as_posix() + "/")
        ),
        default_all=False,
    )
    return [(d, _load_json(d / "package.json")) for d in [root, *members]]


def workspace_root_of(repo: Path, directory: str) -> Path:
    """The nearest directory from ``directory`` up to ``repo`` that declares workspaces.

    Falls back to ``directory`` itself (a package that is no workspace's member).
    """
    here = (repo / directory).resolve()
    top = repo.resolve()
    if top not in (here, *here.parents):  # `cd ..` out of the repo: not ours to search
        return repo / directory
    for candidate in [here, *here.parents]:
        if workspace_globs(candidate):
            return candidate
        if candidate == top:
            break
    return repo / directory


def _selected(
    root: Path, directory: Path, manifest: dict, selectors: Sequence[str]
) -> bool:
    """Whether a selector (a name glob, or a path / path glob) picks this member."""
    relative = directory.relative_to(root).as_posix()
    for selector in selectors:
        selector = selector.removeprefix("...").removesuffix("...")
        if selector == relative:  # `npm -w packages/a`: the workspace directory itself
            return True
        if "/" in selector and not selector.startswith("@") or selector.startswith("."):
            wanted = posixpath.normpath(selector)
            if _glob_regex(wanted).match(relative + "/"):
                return True
        elif fnmatch.fnmatch(str(manifest.get("name")), selector):
            return True
    return False


def _runs_publish(manifest: dict, script: str) -> bool:
    """Whether the member defines ``script`` and that script publishes."""
    scripts = manifest.get("scripts") or {}
    text = scripts.get(script)
    return isinstance(text, str) and bool(publish_calls(text, scripts))


def _cwd_relative(selectors: Sequence[str], cwd: str, base: str) -> list[str]:
    """Selectors with ``./``/``../`` paths re-based from the call's cwd to ``base``.

    pnpm and npm read a path selector relative to the directory they run in, while
    :func:`packages_of` matches from the workspace root ``base``; both are repo-relative.

    >>> _cwd_relative(["./a", "!../b", "pkg-*", "packages/c"], "ws/sub", "ws")
    ['./sub/a', '!./b', 'pkg-*', 'packages/c']
    """
    result = []
    for selector in selectors:
        sign = _EXCLUDE if selector.startswith(_EXCLUDE) else ""
        body = selector[len(sign) :]
        if body.startswith(("./", "../")) or body in (".", ".."):
            repo_path = posixpath.normpath(posixpath.join(cwd, body))
            body = posixpath.relpath(repo_path, str(base) or ".")
            if not body.startswith(".."):
                body = "./" + body if body != "." else body  # keep it a path selector
        result.append(sign + body)
    return result


def packages_of(root: Path, call: PublishCall) -> dict[str, tuple[Path, dict]]:
    """The non-private packages ``call`` publishes in the repo at ``root``.

    Each name with the directory of its ``package.json`` and what that file holds.

    Filters, ``-r`` and ``-w`` are evaluated from the workspace root above
    ``call.directory`` (as the package managers do), not from ``call.directory``.

    >>> import tempfile
    >>> with tempfile.TemporaryDirectory() as d:
    ...     _ = Path(d, "package.json").write_text('{"name": "solo"}')
    ...     list(packages_of(Path(d), PublishCall()))
    ['solo']
    """
    here = root / call.directory
    whole = call.everything or bool(call.filters) or bool(call.script)
    if not (whole or call.workspace_root):
        chosen = [(here, _load_json(here / "package.json"))]
    else:
        base = workspace_root_of(root, call.directory)
        members = workspace_manifests(base)
        if call.workspace_root and not whole:
            chosen = members[:1]
        else:
            filters = _cwd_relative(
                call.filters,
                call.directory,
                posixpath.relpath(base.resolve().as_posix(), root.resolve().as_posix()),
            )
            chosen = select(
                members,
                filters,
                lambda member, selector: _selected(
                    base, member[0], member[1], [selector]
                ),
                default_all=True,
            )
            explicit = any(not f.startswith(_EXCLUDE) for f in filters)
            if not (explicit or call.include_root) and len(members) > 1:
                chosen = [m for m in chosen if m[0] != base]  # pnpm -r skips the root
    if call.script:
        chosen = [m for m in chosen if _runs_publish(m[1], call.script)]
    packages = {}
    for directory, manifest in chosen:
        name = manifest.get("name")
        if name and not manifest.get("private"):
            packages.setdefault(name, (directory, manifest))
    return packages


# --------------------------------------------------------------------------------------
# Discovery


def _environment(job: dict) -> str:
    environment = job.get("environment")
    if isinstance(environment, dict):
        environment = environment.get("name")
    return str(environment) if environment else ""


def is_monorepo_reusable(workflow: str) -> bool:
    """Whether a wads reusable workflow is the pnpm + turbo monorepo one."""
    return "monorepo" in workflow


def wads_reusable_call(job: dict) -> Optional[tuple[str, str]]:
    """``(reusable workflow, package dir)`` when ``job`` calls a wads ``npm-ci*.yml``.

    The dir is the job's ``package-dir`` input, else the reusable workflow's default.

    >>> wads_reusable_call({"uses": "i2mint/wads/.github/workflows/npm-ci.yml@master"})
    ('npm-ci.yml', 'js')
    >>> wads_reusable_call({"runs-on": "ubuntu-latest"}) is None
    True
    """
    match = _WADS_REUSABLE_RE.search(str(job.get("uses", "")))
    if not match:
        return None
    workflow = match.group(1)
    inputs = job.get("with") or {}
    directory = str(
        inputs.get("package-dir") or WADS_REUSABLE_DEFAULT_DIR.get(workflow, ".")
    )
    return workflow, directory


def job_calls(job: dict, scripts: dict) -> list[PublishCall]:
    """The publish calls of a workflow job: its ``run`` steps, changesets, a wads caller."""
    wads_call = wads_reusable_call(job)
    if wads_call:
        workflow, directory = wads_call
        return [
            PublishCall(
                directory,
                everything=is_monorepo_reusable(workflow),
                wads_caller=True,
            )
        ]
    defaults = (job.get("defaults") or {}).get("run") or {}
    calls = []
    for step in job.get("steps") or []:
        directory = str(
            step.get("working-directory") or defaults.get("working-directory") or "."
        )
        if step.get("run"):
            calls += publish_calls(str(step["run"]), scripts, directory=directory)
        elif str(step.get("uses", "")).lower().startswith("js-devtools/npm-publish"):
            package = str((step.get("with") or {}).get("package") or ".")
            if package.endswith("package.json"):
                package = posixpath.dirname(package) or "."
            # `defaults.run.working-directory` only applies to `run` steps
            calls.append(PublishCall(posixpath.normpath(package)))
        elif str(step.get("uses", "")).startswith("changesets/action"):
            command = (step.get("with") or {}).get("publish")
            if command:
                calls += publish_calls(str(command), scripts, directory=directory)
    return calls


def check_publisher(publisher: Publisher) -> Publisher:
    """``publisher`` with ``problem`` set if it must not be passed to ``npm trust``."""
    fields = {
        "package": (publisher.package, _NPM_NAME_RE),
        "workflow": (publisher.workflow, _WORKFLOW_RE),
    }
    for label, (value, pattern) in fields.items():
        if "${{" in value:
            problem = f"unresolved {label}"
        elif not pattern.match(value):
            problem = f"unsafe {label} name"
        else:
            continue
        return Publisher(**{**asdict(publisher), "problem": problem})
    if not _REPO_RE.match(publisher.repo):
        return Publisher(
            **{
                **asdict(publisher),
                "problem": "unknown GitHub repo (pass --github-repo)",
            }
        )
    environment = publisher.environment
    if "${{" in environment or environment.startswith("-"):
        problem = (
            "unresolved environment" if "${{" in environment else "unsafe environment"
        )
        return Publisher(**{**asdict(publisher), "problem": problem})
    return publisher


#: The forms of ``repository`` that name a GitHub repository, as the npm workflows read them.
_REPOSITORY_RE = re.compile(
    r"(?:(?:[a-z+]+://)?(?:[^@/]+@)?(?:www\.)?github\.com[/:]|github:)?"
    r"([^/:]+/[^/#]+?)(?:\.git)?/?(?:#.*)?",
    re.IGNORECASE,
)


def repository_slug(manifest: dict) -> str:
    """``owner/name`` of a manifest's GitHub ``repository``, else ``""``.

    >>> repository_slug({"repository": {"url": "git+https://github.com/o/r.git"}})
    'o/r'
    >>> [repository_slug({"repository": r}) for r in ("github:o/r", "o/r", "gitlab:o/r")]
    ['o/r', 'o/r', '']
    >>> repository_slug({})
    ''
    """
    match = _REPOSITORY_RE.fullmatch(_repository_url(manifest).strip())
    return match.group(1) if match else ""


def _repository_url(manifest: dict) -> str:
    value = manifest.get("repository")
    url = value.get("url") if isinstance(value, dict) else value
    return url if isinstance(url, str) else ""


def repository_fix(publisher: Publisher) -> str:
    """Where a :attr:`Publisher.repository_problem` is, and what to write there."""
    found = f"{publisher.manifest}: repository {publisher.repository_problem}"
    named = repository_slug({"repository": publisher.repository})
    if named.lower() == publisher.repo.lower():
        return (
            f"{found}, and the git remote says {publisher.repo!r}: npm wants the letter "
            "case GitHub shows. Correct the one that differs (--github-repo for the remote)"
        )
    field = {"type": "git", "url": f"git+https://github.com/{publisher.repo}.git"}
    directory = posixpath.dirname(publisher.manifest)
    if directory:
        field["directory"] = directory
    return f'{found}; set "repository": {json.dumps(field)}'


def _manifest_facts(root: Path, directory: Path, manifest: dict) -> dict:
    """The fields of a :class:`Publisher` that come from its ``package.json``."""
    where = posixpath.relpath(directory.resolve().as_posix(), root.resolve().as_posix())
    return {
        "manifest": posixpath.normpath(posixpath.join(where, "package.json")),
        "version": str(manifest.get("version") or ""),
        "repository": _repository_url(manifest),
    }


def _wads_publishing_enabled(directory: Path) -> bool:
    """Whether ``wads.ci.publish.enabled`` is literally ``true`` (as the workflow requires)."""
    node = _load_json(directory / "package.json")
    for key in ("wads", "ci", "publish"):
        node = node.get(key) if isinstance(node, dict) else None
    return isinstance(node, dict) and node.get("enabled") is True


def discover(
    repo_dir=".", *, repo: Optional[str] = None, run: Run = subprocess_run
) -> list[Publisher]:
    """Every (package, workflow, environment) the repo's workflows publish to npm.

    ``repo`` is the ``owner/name`` slug; ``None`` reads it from the ``origin`` remote
    (see :func:`github_slug`), falling back to ``'?/?'``.
    """
    root = Path(repo_dir)
    slug = repo or github_slug(root, run=run) or "?/?"
    scripts = _load_json(root / "package.json").get("scripts") or {}
    found: dict[tuple, Publisher] = {}
    workflows = sorted(
        [*(root / WORKFLOWS_DIR).glob("*.yml"), *(root / WORKFLOWS_DIR).glob("*.yaml")]
    )
    for workflow in workflows:
        try:
            doc = yaml.safe_load(workflow.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            continue
        for job in (doc.get("jobs") or {}).values():
            if not isinstance(job, dict):
                continue
            for call in job_calls(job, scripts):
                if call.problem:
                    problem = Publisher(
                        "<unknown packages>",
                        slug,
                        workflow.name,
                        _environment(job),
                        call.problem,
                    )
                    found.setdefault(
                        (problem.package, workflow.name, problem.environment), problem
                    )
                    continue
                if "${{" in call.directory:
                    facts = {f"<{call.directory}>": {}}
                else:
                    facts = {
                        name: _manifest_facts(root, *found_in)
                        for name, found_in in packages_of(root, call).items()
                    }
                disabled = call.wads_caller and not _wads_publishing_enabled(
                    root / call.directory
                )
                for name, read in facts.items():
                    publisher = check_publisher(
                        Publisher(
                            name,
                            slug,
                            workflow.name,
                            _environment(job),
                            publishing_disabled=disabled,
                            **read,
                        )
                    )
                    key = (publisher.package, publisher.workflow, publisher.environment)
                    found.setdefault(key, publisher)
    return list(found.values())


def github_slug(repo_dir=".", *, run: Run = subprocess_run) -> Optional[str]:
    """``owner/name`` of the ``origin`` remote of ``repo_dir``, if it is a GitHub one.

    >>> fake = lambda argv: subprocess.CompletedProcess(argv, 0, "git@github.com:i2mint/wads.git\\n", "")
    >>> github_slug(".", run=fake)
    'i2mint/wads'
    """
    result = run(["git", "-C", str(repo_dir), "remote", "get-url", "origin"])
    return slug_of_remote(result.stdout or "") if result.returncode == 0 else None


def slug_of_remote(url: str) -> Optional[str]:
    """``owner/name`` of a github.com remote address, None for any other.

    >>> slug_of_remote("ssh://git@github.com:22/i2mint/wads.git")
    'i2mint/wads'
    >>> slug_of_remote("https://example.com/github.com/i2mint/wads")
    """
    match = _GITHUB_REMOTE_RE.search(url)
    return f"{match.group(1)}/{match.group(2)}" if match else None


# --------------------------------------------------------------------------------------
# What npm knows


def is_on_npm(package: str, *, run: Run = subprocess_run) -> Optional[bool]:
    """Whether ``package`` is published (``None``: could not tell, e.g. offline)."""
    return npm_versions(package, run=run)[0]


def npm_versions(
    package: str, *, run: Run = subprocess_run
) -> tuple[Optional[bool], Optional[list]]:
    """``(is the package on npm, its versions there)``; ``None`` for what is not known.

    >>> def fake(argv):  # npm prints a lone version without the brackets
    ...     return subprocess.CompletedProcess(argv, 0, '"1.0.0"', "")
    >>> npm_versions("a", run=fake)
    (True, ['1.0.0'])
    """
    result = run(["npm", "view", package, "versions", "--json"])
    if result.returncode != 0:
        said = (result.stderr or "") + (result.stdout or "")
        return (False, []) if "E404" in said else (None, None)
    try:
        versions = json.loads(result.stdout or "")
    except ValueError:
        return True, None
    if isinstance(versions, str):
        return True, [versions]
    return True, versions if isinstance(versions, list) else None


def trust_listing(package: str, *, run: Run = subprocess_run) -> Optional[str]:
    """The text of ``npm trust list <package>``, or ``None`` when it cannot be read."""
    result = run(["npm", "trust", "list", package])
    return result.stdout if result.returncode == 0 else None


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


def has_trust(listing: Optional[str], publisher: Publisher) -> bool:
    """Whether an ``npm trust list`` text lists ``publisher``, with the right to publish.

    A publisher that npm let expire may still be listed: npm does not say which ones have.

    >>> p = Publisher("pkg", "o/r", "release.yml")
    >>> has_trust("type: github\\nfile: release.yml\\nrepository: o/r\\n", p)
    True
    >>> has_trust("type: github\\nfile: release.yml.bak\\nrepository: o/r\\n", p)
    False
    """
    return any(matches(entry, publisher) for entry in parse_trust_list(listing or ""))


def _is_released(publisher: Publisher, versions: Optional[list]) -> Optional[bool]:
    """Whether the version in ``package.json`` is on npm, ``None`` when not known."""
    if not publisher.version or versions is None:
        return None
    return publisher.version in versions


def survey(
    publishers: Sequence[Publisher],
    *,
    run: Run = subprocess_run,
    check_npm: bool = True,
) -> list[Row]:
    """:class:`Row` per publisher, asking npm once per package unless ``check_npm=False``."""
    if not check_npm:
        return [Row(p) for p in publishers]
    askable = {p.package for p in publishers if not p.problem}
    known = {name: npm_versions(name, run=run) for name in askable}
    on_npm = {name: found for name, (found, _) in known.items()}
    listings = {name: trust_listing(name, run=run) for name in askable if on_npm[name]}
    return [
        Row(
            p,
            on_npm.get(p.package),
            has_trust(listings[p.package], p)
            if listings.get(p.package) is not None
            else None,
            _is_released(p, known.get(p.package, (None, None))[1]),
        )
        for p in publishers
    ]


# --------------------------------------------------------------------------------------
# Attaching


def trust_command(publisher: Publisher) -> list[str]:
    """The ``npm trust github`` call that attaches this publisher."""
    argv = [
        "npm",
        "trust",
        "github",
        publisher.package,
        "--file",
        publisher.workflow,
        "--repo",
        publisher.repo,
    ]
    if publisher.environment:
        argv += ["--env", publisher.environment]
    return argv + ["--allow-publish", "-y"]


def _not_read(publisher: Publisher) -> str:
    """Why nothing is known of a package's publishers, and where to look."""
    return (
        f"publishers not read: `npm trust list {publisher.package}` says why "
        "(npm < 11.15, no login, or 2FA, which `wads npm-sitting` can ask for)"
    )


def _nothing_to_release(publisher: Publisher) -> str:
    return (
        f"{publisher.version} is on npm already, so there is nothing to release; a "
        "publisher expires unless a publish succeeds within 2 days"
    )


def apply_trust(rows: Sequence[Row], *, run: Run = subprocess_run) -> list[Outcome]:
    """Attach each row's publisher; a failure on one package never stops the others.

    Rows with a problem, not on npm, whose ``package.json`` names another repository,
    or of unknown state (including an unread publisher list) are skipped with the reason, rows that already carry the trust
    are left alone, and a successful attach is verified with ``npm trust list``
    (leaving ``verified=None`` when the listing cannot be read).
    """
    outcomes = []
    for row in rows:
        publisher = row.publisher
        if publisher.problem:
            outcomes.append(Outcome(row, "skipped", publisher.problem))
        elif row.on_npm is not True:
            reason = (
                "not on npm: publish the first version by hand"
                if row.on_npm is False
                else "npm state unknown"
            )
            outcomes.append(Outcome(row, "skipped", reason))
        elif publisher.repository_problem:
            action = "already-trusted" if row.trusted else "skipped"
            outcomes.append(Outcome(row, action, repository_fix(publisher)))
        elif row.unread:
            outcomes.append(Outcome(row, "skipped", _not_read(publisher)))
        elif row.trusted:
            outcomes.append(Outcome(row, "already-trusted"))
        else:
            result = run(trust_command(publisher))
            if result.returncode != 0:
                detail = (
                    (result.stderr or result.stdout or "").strip().splitlines() or [""]
                )[-1]
                outcomes.append(Outcome(row, "failed", detail))
                continue
            listing = trust_listing(publisher.package, run=run)
            verified = None if listing is None else has_trust(listing, publisher)
            details = [f"unverified: {_not_read(publisher)}"] if listing is None else []
            details += [_nothing_to_release(publisher)] if row.released else []
            detail = "; ".join(details)
            outcomes.append(Outcome(row, "attached", detail, verified=verified))
    return outcomes


def preflight(*, run: Run = subprocess_run) -> list[str]:
    """Problems that would make every attach fail: no npm, not logged in."""
    result = run(["npm", "whoami"])
    if result.returncode == 127:
        return ["npm is not on PATH (needs npm >= 11.15)"]
    if result.returncode != 0:
        return ["not logged in to npm: run `npm login` as the package owner (2FA)"]
    return []


# --------------------------------------------------------------------------------------
# Rendering and the command


_COLUMNS = ("package", "repo", "workflow", "environment", "status")
#: ``tsv`` appends one trailing column (additive: positional readers of the first five keep
#: working). ``status`` still carries the "(publishing disabled)" suffix, as in the table.
_TSV_COLUMNS = (*_COLUMNS, "publishing-disabled")


def row_fields(row: Row) -> tuple:
    p = row.publisher
    return (p.package, p.repo, p.workflow, p.environment or "-", row.status)


def _manifest_fields(row: Row) -> tuple:
    """What the table alone adds: does ``repository`` match, is there a release to make."""
    p = row.publisher
    if not p.manifest:
        return "-", "-"
    compared = _REPO_RE.match(p.repo)
    return (
        p.repository_problem or ("ok" if compared else "-"),
        (p.version or "none") + (" (on npm already)" if row.released else ""),
    )


def _tsv_fields(row: Row) -> tuple:
    return (*row_fields(row), str(row.publisher.publishing_disabled).lower())


def render_rows(rows: Sequence[Row], fmt: str = "table") -> str:
    """Rows as an aligned ``table``, ``tsv`` (the fleet rollout's format) or ``json``."""
    if fmt not in FORMATS:
        raise ValueError(f"fmt must be one of {FORMATS}, got {fmt!r}")
    if fmt == "json":
        return json.dumps(
            [
                {
                    **asdict(r.publisher),
                    "repository_problem": r.publisher.repository_problem,
                    "status": r.status,
                    "released": r.released,
                }
                for r in rows
            ],
            indent=2,
        )
    if fmt == "tsv":
        return "\n".join(
            "\t".join(line) for line in [_TSV_COLUMNS, *(_tsv_fields(r) for r in rows)]
        )
    table = [
        (*_COLUMNS, "repository", "version"),
        *((*row_fields(r), *_manifest_fields(r)) for r in rows),
    ]
    widths = [max(map(len, column)) for column in zip(*table)]
    return "\n".join(
        "  ".join(cell.ljust(width) for cell, width in zip(line, widths)).rstrip()
        for line in table
    )


def shared_packages(publishers: Sequence[Publisher]) -> dict[str, list[str]]:
    """Packages that more than one workflow publishes, with those workflows."""
    by_package: dict[str, list[str]] = {}
    for p in publishers:
        by_package.setdefault(p.package, [])
        if p.workflow not in by_package[p.package]:
            by_package[p.package].append(p.workflow)
    return {k: v for k, v in by_package.items() if len(v) > 1}


def run_npm_trust(
    repo: str = ".",
    *,
    apply: bool = False,
    dry_run: bool = False,
    github_repo: Optional[str] = None,
    offline: bool = False,
    fmt: str = "table",
    run: Run = subprocess_run,
    out: Callable[[str], None] = print,
    err: Optional[Callable[[str], None]] = None,
):
    """:func:`npm_trust` with injectable ``run`` (npm/git) and ``out`` (printing)."""
    if apply and dry_run:
        raise SystemExit("--apply and --dry-run contradict each other")
    if fmt not in FORMATS:
        raise SystemExit(f"--fmt must be one of {FORMATS}, got {fmt!r}")
    note = err or (lambda message: print(message, file=sys.stderr))
    publishers = discover(repo, repo=github_repo, run=run)
    if not publishers:
        out(f"No npm publishing workflow found under {Path(repo) / WORKFLOWS_DIR}")
        return None
    rows = survey(publishers, run=run, check_npm=not offline)
    out(render_rows(rows, fmt))
    for package, workflows in shared_packages(publishers).items():
        note(
            f"warning: {package} is published by {', '.join(workflows)}; npm may keep "
            "only one Trusted Publisher per package, so attach the one you ship from"
        )
    if not apply:
        todo = [
            r
            for r in rows
            if r.actionable
            or offline
            and not (r.publisher.problem or r.publisher.repository_problem)
        ]
        note(f"\nWould run for {len(todo)} of {len(rows)} (use --apply to run):")
        note("\n".join("  " + " ".join(trust_command(r.publisher)) for r in todo))
        for row in rows:
            p = row.publisher
            if p.repository_problem:
                note(f"not for {p.package}: {repository_fix(p)}")
            elif row.unread:
                note(f"not for {p.package}: {_not_read(p)}")
            elif row.actionable and row.released:
                note(f"{p.package}: {_nothing_to_release(p)}")
        return None
    problems = preflight(run=run)
    if problems:
        raise SystemExit("; ".join(problems))
    failed = False
    for outcome in apply_trust(rows, run=run):
        failed |= outcome.action == "failed" or outcome.verified is False
        # it could be attached once something is put right: not a success
        left = outcome.row.on_npm is not False and not outcome.row.publisher.problem
        failed |= outcome.action == "skipped" and left
        verified = {True: " (verified)", False: " (NOT verified)", None: ""}[
            outcome.verified
        ]
        out(
            f"{outcome.row.publisher.package}: {outcome.action}{verified} {outcome.detail}".rstrip()
        )
    if failed:
        raise SystemExit(1)
    return None


def npm_trust(
    repo: str = ".",
    *,
    apply: bool = False,
    dry_run: bool = False,
    github_repo: Optional[str] = None,
    offline: bool = False,
    fmt: str = "table",
):
    """Find the npm packages ``repo`` publishes and attach Trusted Publishers (dry run by default).

    Prints one row per (package, workflow, environment) with whether the package is on npm
    or needs a first manual publish, and the ``npm trust github`` call for each package
    ``--apply`` would act on. Nothing changes unless ``--apply`` (``--dry-run`` is the
    explicit spelling of the default): then each package that is on npm gets its Trusted
    Publisher (needs npm >= 11.15 and an owner login with 2FA), one npm
    says nothing about, whose publishers cannot be read, or whose package.json names
    another repository is skipped (exit status 1), failures are reported per package, and every attach is verified with ``npm trust list``. ``--offline`` skips the
    npm lookups; ``--github-repo owner/name`` overrides the origin remote.
    """
    return run_npm_trust(
        repo,
        apply=apply,
        dry_run=dry_run,
        github_repo=github_repo,
        offline=offline,
        fmt=fmt,
    )
