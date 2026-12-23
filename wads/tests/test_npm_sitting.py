"""``wads npm-sitting``: the owner's npm chores in one run, against a fake npm and GitHub.

:class:`World` is both: it keeps packages, publishers and repositories, answers the
module's ``run`` (captured) and ``ask`` (at the terminal) calls, and changes state the way
the real ones do, so a second run sees what the first one did.
"""

import base64
import io
import json
import re
import subprocess
import tarfile
from datetime import datetime, timedelta, timezone

import pytest

from wads import npm_sitting as m

NOW = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
EOTP = (
    "Authenticate your account at:\nhttps://www.npmjs.com/auth/cli/x\n"
    "npm error code E404\nnpm error 404 Not Found - GET https://registry.npmjs.org/-/v1/done?authId=x"
)
WORKFLOW = "on:\n  push:\n    branches: [main]\njobs:\n  p:\n    steps:\n      - run: npm publish\n"


def _done(argv, code=0, out="", err=""):
    return subprocess.CompletedProcess(list(argv), code, out, err)


class World:
    def __init__(self):
        self.docs, self.trust, self.repos = {}, {}, {}
        self.logged_in = False
        self.calls = []  # everything that changes something, in order
        self.fail = {}  # "publish a" -> text the call fails with
        self.stop_at = None  # a call at which the owner presses Ctrl-C
        self.runs = {}  # sha -> workflow runs
        self.comments = []
        self.lines = []
        self.now = NOW
        self.ids = 0

    # -- set-up

    def package(self, name, repo="o/r", *, npm="0.1.0", main="0.2.0", **source):
        if npm:
            self.serve(name, npm)
        found = self.repos.setdefault(
            repo, {"visibility": "PUBLIC", "workflow": WORKFLOW, "manifests": {}}
        )
        manifest = {
            "name": name,
            "version": main,
            "repository": {"type": "git", "url": f"git+https://github.com/{repo}.git"},
            **source.pop("manifest", {}),
        }
        found["manifests"][source.pop("dir", ".")] = manifest
        found.update(source)

    def serve(self, name, version, *, publisher=None):
        doc = self.docs.setdefault(name, {"versions": {}, "dist-tags": {}})
        user = {"trustedPublisher": {"oidcConfigId": publisher}} if publisher else {}
        dist = {"attestations": {"provenance": {"predicateType": "x"}}} if publisher else {}
        doc["versions"][version] = {"_npmUser": user, "dist": dist}
        doc["dist-tags"]["latest"] = version

    # -- the module's four doors

    def fetch(self, name):
        return json.loads(json.dumps(self.docs.get(name)))

    def out(self, text):
        self.lines.append(text)

    @property
    def text(self):
        return "\n".join(self.lines)

    def run(self, argv):
        if argv[:2] == ["npm", "--version"]:
            return _done(argv, out="11.21.2\n")
        if argv[:2] == ["npm", "whoami"]:
            return _done(argv, 0 if self.logged_in else 1)
        assert argv[0] == "gh", argv
        if argv[1] != "api":
            self.calls.append(" ".join(argv[1:]))
            return _done(argv)
        return _done(argv, out=json.dumps(self._api(argv[2:])))

    def _api(self, args):
        if args[0] == "graphql":
            return {"data": self._graphql(args[2])}
        path = next(a for a in args if a.startswith("repos/"))
        fields = [args[i + 1] for i, a in enumerate(args) if a == "-f"]
        repo = "/".join(path.split("/")[1:3])
        if path.endswith("/comments"):
            self.comments.append(fields[0])
            return {}
        if "?head_sha=" in path:
            return {"workflow_runs": self.runs.get(path.split("=")[1], [])}
        if "/actions/runs/" in path:
            return {"head_sha": "sha-run", "created_at": "2026-01-01T00:00:00Z"}
        if "/contents/" in path:
            return {"content": base64.b64encode(b"# title\n").decode()}
        if path.endswith("/git/trees"):
            self.calls.append(f"tree {fields[1]} {fields[4]!r}")
            return {"sha": "new-tree"}
        if path.endswith("/git/commits"):
            self.calls.append(f"commit {repo}: {fields[0]} ({fields[1]})")
            return {"sha": "sha-commit"}
        if "/git/commits/" in path:
            return {"tree": {"sha": "old-tree"}}
        if "/git/refs/" in path:
            self.calls.append(f"push {repo}")
            return {}
        return {"private": repo.startswith("private/")}

    def _graphql(self, query):
        answer = {}
        for alias, owner, name, rest in re.findall(
            r'(p\d+): repository\(owner: "(.+?)", name: "(.+?)"\) (.+?\} \} \})', query
        ):
            repo = self.repos.get(f"{owner}/{name}")
            path = re.search(r'manifest: object\(expression: "[^:]+:(.+?)"', rest)
            folder = path.group(1).removesuffix("package.json").rstrip("/") or "."
            manifest = repo["manifests"].get(folder)
            answer[alias] = {
                "visibility": repo["visibility"],
                "defaultBranchRef": {"name": "main", "target": {"oid": "head"}},
                "workflow": repo["workflow"] and {"text": repo["workflow"]},
                "manifest": manifest and {"text": json.dumps(manifest)},
            }
        return answer

    def ask(self, argv):
        call = " ".join(a for a in argv[1:] if not a.startswith("/"))
        if self.stop_at and self.stop_at in call:
            self.stop_at = None
            raise KeyboardInterrupt
        for start, text in self.fail.items():
            if call.startswith(start):
                return _done(argv, 1, text)
        if argv[1] == "login":
            self.calls.append("login")
            self.logged_in = True
            return _done(argv)
        assert self.logged_in, "npm asked for something before the login"
        if argv[1] == "publish":
            name, version = argv[2].split("/")[-1].removesuffix(".tgz").split("@")
            self.serve(name, version)
            self.calls.append(
                f"publish {name}@{version} {argv[argv.index('--tag') + 1]}"
            )
            return _done(argv)
        verb, name = argv[2], argv[3]
        entries = self.trust.setdefault(name, [])
        if verb == "list":
            text = "".join(
                f"\n{'type'}: github\n" + "".join(f"{k}: {v}\n" for k, v in e.items())
                for e in entries
            )
            return _done(argv, out=text)
        if verb == "revoke":
            entries[:] = [e for e in entries if e["id"] != argv[-1]]
            self.calls.append(f"revoke {name} {argv[-1]}")
            return _done(argv)
        self.ids += 1
        entries.append({"id": f"new{self.ids}", "file": argv[5], "repository": argv[7]})
        self.calls.append(f"attach {name} {argv[7]} {argv[5]}")
        return _done(argv)


@pytest.fixture
def world(tmp_path, monkeypatch):
    w = World()
    monkeypatch.setattr(
        m,
        "build_tarball",
        lambda p, version, folder: folder / f"{p.name}@{version}.tgz",
    )
    w.record_file = tmp_path / "record.json"
    return w


def _entry(name, repo="o/r", *, version="0.2.0", release=None, **more):
    release = release or {"how": "commit", "subject": "Release [publish-npm]"}
    return dict(
        name=name,
        repo=repo,
        workflow="ci.yml",
        version=version,
        release=release,
        **more,
    )


def _sit(world, *entries, left_out=(), report="", **options):
    plan = m.Plan("Test", tuple(m.Package(**e) for e in entries), left_out, report)
    world.calls.clear()
    world.lines.clear()
    return m.run_npm_sitting(
        plan,
        run=world.run,
        ask=world.ask,
        fetch=world.fetch,
        out=world.out,
        sleep=lambda s: None,
        clock=lambda: world.now,
        interactive=options.pop("interactive", True),
        record=m.Record(world.record_file),
        **options,
    )


FIRST = {"version": "0.1.0-rc.0"}


# ---------------------------------------------------------------- the whole way through


def test_an_existing_package_is_attached_and_its_release_started(world):
    world.package("a")
    assert _sit(world, _entry("a")) == 0
    assert world.calls == [
        "login",
        "attach a o/r ci.yml",
        "commit o/r: message=Release [publish-npm] (tree=old-tree)",
        "push o/r",
    ]
    assert "Every release must be on npm by Wed 07 Jan 09:00 UTC" in world.text


def test_a_new_package_goes_up_as_a_candidate_before_ci_releases_the_real_version(
    world,
):
    world.package("n", npm=None, main="0.1.0")
    assert _sit(world, _entry("n", version="0.1.0", first=FIRST)) == 0
    assert world.calls[:3] == [
        "login",
        "publish n@0.1.0-rc.0 next",
        "attach n o/r ci.yml",
    ]


def test_no_rc_uploads_the_real_version_by_hand_and_attaches_nothing(world):
    world.package("n", npm=None, main="0.1.0")
    assert _sit(world, _entry("n", version="0.1.0", first=FIRST), no_rc=True) == 0
    assert world.calls == ["login", "publish n@0.1.0 latest"]


def test_dry_run_changes_and_asks_nothing(world):
    world.package("a")
    world.package("n", "o/n", npm=None, main="0.1.0")
    entries = _entry("a"), _entry("n", "o/n", version="0.1.0", first=FIRST)
    assert _sit(world, *entries, dry_run=True, interactive=False) == 0
    assert world.calls == [] and not world.record_file.exists()
    assert "2FA: 3 approvals" in world.text and "up to 8" in world.text


# --------------------------------------------------------------------- what is there already


def test_a_finished_package_needs_no_login(world):
    world.package("a", npm="0.2.0")
    assert _sit(world, _entry("a")) == 0
    assert world.calls == [] and "nothing, it is done" in world.text


def test_a_wrong_publisher_is_replaced(world):
    world.package("a")
    world.trust["a"] = [{"id": "old", "file": "ci.yml", "repository": "before/r"}]
    _sit(world, _entry("a"))
    assert world.calls[1:3] == ["revoke a old", "attach a o/r ci.yml"]


def test_a_right_publisher_that_never_published_may_have_expired_so_is_renewed(world):
    world.package("a")
    world.trust["a"] = [{"id": "old", "file": "ci.yml", "repository": "o/r"}]
    _sit(world, _entry("a"))
    assert world.calls[1:3] == ["revoke a old", "attach a o/r ci.yml"]


def test_a_right_publisher_that_has_published_is_kept(world):
    world.package("a", npm=None)
    world.serve("a", "0.1.0", publisher="good")
    world.trust["a"] = [{"id": "good", "file": "ci.yml", "repository": "o/r"}]
    assert _sit(world, _entry("a")) == 0
    assert [c for c in world.calls if c.startswith(("revoke", "attach"))] == []


# ------------------------------------------------------------------------ what goes wrong


def test_a_login_that_fails_changes_nothing(world):
    world.package("a")
    world.fail["login"] = EOTP
    with pytest.raises(SystemExit, match="Nothing was changed"):
        _sit(world, _entry("a"))
    assert world.calls == []


def test_one_unanswered_prompt_fails_that_package_only(world):
    world.package("a")
    world.package("b", "o/b")
    world.fail["trust github a"] = EOTP
    assert _sit(world, _entry("a"), _entry("b", "o/b")) == 1
    assert "publisher not attached: 2FA was not approved in time" in world.text
    assert "attach b o/b ci.yml" in world.calls and "push o/b" in world.calls
    assert "push o/r" not in world.calls


def test_after_two_unanswered_prompts_in_a_row_it_stops_asking(world):
    for name in "abc":
        world.package(name, f"o/{name}")
    world.fail["trust list"] = EOTP
    assert _sit(world, *(_entry(n, f"o/{n}") for n in "abc")) == 1
    assert "not reached" in world.text
    assert world.calls == ["login"]


def test_what_is_attached_is_released_even_when_nobody_answers_the_rest(world):
    for name in "abc":
        world.package(name, f"o/{name}")
    world.fail = {"trust list b": EOTP, "trust list c": EOTP}
    assert _sit(world, *(_entry(n, f"o/{n}") for n in "abc")) == 1
    assert [c for c in world.calls if c.startswith("push")] == ["push o/a"]


def test_a_failed_upload_leaves_the_other_packages_alone(world):
    world.package("n", "o/n", npm=None, main="0.1.0")
    world.package("a")
    world.fail["publish"] = "npm error code E403\nnpm error 403 Forbidden"
    new = _entry("n", "o/n", version="0.1.0", first=FIRST)
    assert _sit(world, new, _entry("a")) == 1
    assert "not uploaded: npm says this account may not" in world.text
    assert "push o/r" in world.calls


def test_a_build_that_fails_is_known_before_the_login(world, monkeypatch):
    world.package("n", npm=None, main="0.1.0")

    def broken(*_):
        raise RuntimeError("`npm ci` failed, see build.log")

    monkeypatch.setattr(m, "build_tarball", broken)
    _sit(world, _entry("n", version="0.1.0", first=FIRST))
    assert world.calls == [] and "`npm ci` failed" in world.text


@pytest.mark.parametrize("stop_at", ["publish", "trust list a", "trust github n"])
def test_stopped_anywhere_a_second_run_finishes_and_repeats_nothing(world, stop_at):
    world.package("a")
    world.package("n", "o/n", npm=None, main="0.1.0")
    entries = _entry("a"), _entry("n", "o/n", version="0.1.0", first=FIRST)
    world.stop_at = stop_at
    assert _sit(world, *entries) == 1
    first = list(world.calls)
    assert _sit(world, *entries) == 0
    both = first + world.calls
    for call in ("publish n@0.1.0-rc.0 next", "attach a o/r ci.yml", "attach n o/n ci.yml",
                 "push o/r", "push o/n"):  # fmt: skip
        assert both.count(call) == 1, call


# --------------------------------------------------------------------------- a second run


def test_a_second_run_waits_for_a_release_that_is_under_way(world):
    world.package("a")
    _sit(world, _entry("a"))
    world.runs["sha-commit"] = [{"id": 7, "status": "in_progress", "conclusion": None}]
    assert _sit(world, _entry("a")) == 0
    assert world.calls == [] and "release already started" in world.text


def test_a_second_run_restarts_a_failed_release(world):
    world.package("a")
    _sit(world, _entry("a"))
    world.runs["sha-commit"] = [
        {"id": 7, "status": "completed", "conclusion": "failure"}
    ]
    _sit(world, _entry("a"))
    assert world.calls == ["run rerun 7 -R o/r --failed"]


def test_a_release_that_went_green_without_publishing_is_started_anew(world):
    world.package("a")
    _sit(world, _entry("a"))
    world.runs["sha-commit"] = [
        {"id": 7, "status": "completed", "conclusion": "success"}
    ]
    _sit(world, _entry("a"))
    assert "push o/r" in world.calls


def test_an_expired_publisher_is_attached_again(world):
    world.package("a")
    _sit(world, _entry("a"))
    world.now = NOW + timedelta(days=2, minutes=1)
    _sit(world, _entry("a"))
    assert [c.split()[0] for c in world.calls if "a " in c][:2] == ["revoke", "attach"]


# ------------------------------------------------------------- what is left out, and why


@pytest.mark.parametrize(
    "source, reason",
    [
        ({"visibility": "PRIVATE"}, "not public"),
        ({"workflow": None}, "has no .github/workflows/ci.yml"),
        ({"workflow": "on: push\njobs: {test: {}}"}, "no publish job"),
        ({"main": "0.1.0"}, "the repository is at 0.1.0, not yet at 0.2.0"),
        ({"manifest": {"private": True}}, "package.json says private"),
        ({"manifest": {"repository": None}}, "names no repository, npm wants o/r"),
        (
            {"manifest": {"repository": "github:before/r"}},
            "names before/r, npm wants o/r",
        ),
        ({"dir": "elsewhere"}, "no package.json"),
        (
            {"workflow": "uses: i2mint/wads/.github/workflows/npm-ci.yml@master"},
            "publishing is switched off",
        ),
        (
            {"workflow": WORKFLOW.replace("branches: [main]", 'paths: ["ts/**"]')},
            "the plan needs touch",
        ),
    ],
)
def test_a_release_that_could_not_succeed_is_left_out_before_anything_is_attached(
    world, source, reason
):
    world.package("a", **source)
    assert _sit(world, _entry("a")) == 0
    assert reason in world.text and world.calls == []


def test_one_package_not_ready_holds_the_others_of_its_repository(world):
    world.package("a", dir="packages/a")
    world.package("b", dir="packages/b", manifest={"repository": None})
    world.package("c", "o/c")
    entries = _entry("a", dir="packages/a"), _entry("b", dir="packages/b")
    _sit(world, *entries, _entry("c", "o/c"))
    assert "released together with b, which is not ready" in world.text
    assert [c for c in world.calls if c.startswith("attach")] == ["attach c o/c ci.yml"]


def test_a_repository_with_two_packages_is_released_once_and_only_when_both_are_attached(
    world,
):
    world.package("a", dir="packages/a")
    world.package("b", dir="packages/b")
    entries = _entry("a", dir="packages/a"), _entry("b", dir="packages/b")
    world.fail["trust github b"] = EOTP
    _sit(world, *entries)
    assert "push o/r" not in world.calls
    world.fail.clear()
    _sit(world, *entries)
    assert world.calls.count("push o/r") == 1
    assert "attach a o/r ci.yml" not in world.calls


# --------------------------------------------------------------------- kinds of release


def test_kinds_of_release(world):
    for name in "abc":
        world.package(name, f"o/{name}")
    _sit(
        world,
        _entry("a", "o/a", release={"how": "rerun", "run": 5}),
        _entry("b", "o/b", release={"how": "github-release", "tag": "v0.2.0"}),
        _entry("c", "o/c", release={"how": "later", "by": "someone"}),
    )
    assert "run rerun 5 -R o/a" in world.calls
    assert any(
        c.startswith("release create v0.2.0 -R o/b --target head") for c in world.calls
    )
    assert "To be told now: someone." in world.text


def test_a_touched_file_changes_by_one_blank_line(world):
    world.package(
        "a", workflow=WORKFLOW.replace("branches: [main]", 'paths: ["ts/**"]')
    )
    release = {"how": "commit", "subject": "S", "touch": "ts/README.md"}
    _sit(world, _entry("a", release=release))
    assert world.calls[2:4] == [
        "tree tree[][path]=ts/README.md 'tree[][content]=# title\\n\\n'",
        "commit o/r: message=S (tree=new-tree)",
    ]


def test_a_rerun_that_is_too_old_is_left_out(world):
    world.package("a")
    world.now = NOW + timedelta(days=40)
    _sit(world, _entry("a", release={"how": "rerun", "run": 5}))
    assert "too old to re-run" in world.text


# ------------------------------------------------------------------- report, check, plan


@pytest.mark.parametrize("repo, posted", [("private/r", 1), ("o/r", 0)])
def test_the_end_table_is_posted_on_a_private_issue_only(world, repo, posted):
    world.package("a")
    _sit(world, _entry("a"), report=f"{repo}#3")
    assert len(world.comments) == posted


def test_check_is_green_once_every_release_is_out(world):
    world.package("n", npm="0.1.0-rc.0")
    entry = _entry("n", version="0.1.0", first=FIRST)
    assert _sit(world, entry, check=True) == 1
    world.serve("n", "0.1.1", publisher="p")
    assert _sit(world, entry, check=True) == 0
    assert "yes" in world.text


def test_it_needs_a_terminal(world):
    world.package("a")
    with pytest.raises(SystemExit, match="terminal"):
        _sit(world, _entry("a"), interactive=False)


PLAN = """
[[package]]
name = "a"
repo = "o/r"
workflow = "ci.yml"
version = "0.2.0"
release = { how = "later", by = "x" }
"""


def test_a_plan_is_read_from_a_file_or_from_github(tmp_path):
    path = tmp_path / "plan.toml"
    path.write_text(PLAN)
    asked = []

    def run(argv):
        asked.append(argv[-1])
        return _done(argv, out=PLAN)

    assert m.read_plan(str(path)) == m.read_plan("o/r:sittings/p.toml", run=run)
    assert asked == ["repos/o/r/contents/sittings/p.toml"]


@pytest.mark.parametrize(
    "change, error",
    [
        (('"later"', '"never"'), "a: release needs how"),
        (('by = "x"', 'tag = "x"'), "a: release needs how"),
        (('"ci.yml"', '"../ci.yml"'), "a: unsafe workflow name"),
        (("version =", "versoin ="), "versoin"),
        (("[[package]]", PLAN + "[[package]]"), "named twice: a"),
    ],
)
def test_a_mistake_in_a_plan_names_the_package(change, error):
    with pytest.raises(ValueError, match=error):
        m.parse_plan(PLAN.replace(*change, 1))


# -------------------------------------------------------------- the tarball and the terminal


def _tarball(path, files):
    with tarfile.open(path, "w:gz") as archive:
        for name, text in files.items():
            info = tarfile.TarInfo(f"package/{name}")
            info.size = len(text.encode())
            archive.addfile(info, io.BytesIO(text.encode()))
    return path


def _manifest(**more):
    return json.dumps(
        {"name": "a", "version": "1.0.0", "repository": "github:o/r", **more}
    )


@pytest.mark.parametrize(
    "files, problem",
    [
        ({}, ""),
        ({"package.json": _manifest(version="2.0.0")}, "the tarball is a@2.0.0"),
        ({"package.json": _manifest(repository="x/y")}, "repository is not o/r"),
        ({"LICENSE": None}, "no licence file"),
        ({"dist/i.js.map": "/Users" + "/someone/x"}, "private path or a key"),
        ({"dist/.env": "A=1"}, "private path or a key"),
        ({"dist/k.js": "npm_" + "a" * 36}, "private path or a key"),
    ],
)
def test_what_a_first_upload_must_not_hold(tmp_path, files, problem):
    files = {"package.json": _manifest(), "LICENSE": "MIT", "i.js": "1", **files}
    files = {k: v for k, v in files.items() if v is not None}
    path = _tarball(tmp_path / "a.tgz", files)
    found = m.tarball_problem(path, m.Package(**_entry("a")), "1.0.0")
    assert problem in found and bool(found) == bool(problem)


def test_ask_npm_gives_the_command_a_terminal_and_keeps_its_output():
    # with the spinner frame and control sequences npm sends to a terminal
    script = "test -t 0 && test -t 1 && printf '\\342\\240\\271\\033[1G\\033[0Kid: 5\\n' && exit 3"
    result = m.ask_npm(["sh", "-c", script])
    assert (
        result.returncode,
        m.parse_trust_list("type: github\n" + result.stdout),
    ) == (
        3,
        [{"type": "github", "id": "5"}],
    )
