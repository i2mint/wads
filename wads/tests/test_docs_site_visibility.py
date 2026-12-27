"""CI publishes the docs site of a public repository only, unless ``public_site = true``
(i2mint/wads#338).

The decision is the ``docs-enabled`` output of the ``read-ci-config`` action, which every
workflow that wads ships reads. These tests run the action's script as the action does, on
the event file that GitHub gives a run.
"""

import http.server
import json
import os
import socketserver
import subprocess
import sys
import threading
from pathlib import Path

import pytest
import yaml

import wads
from wads import repo_audit, repo_visibility
from wads.ci_config import CIConfig

ROOT = Path(wads.__file__).parent.parent
SCRIPT = Path(wads.__file__).parent / "scripts" / "read_ci_config.py"

PUBLIC = {"private": False, "visibility": "public"}
PRIVATE = {"private": True, "visibility": "private"}
INTERNAL = {"private": True, "visibility": "internal"}

NOTHING_SAID = ""
AS_THE_TEMPLATE = '[tool.wads.ci.docs]\nenabled = true\nbuilder = "epythet"\n'
SWITCHED_OFF = "[tool.wads.ci.docs]\nenabled = false\n"
ASKED = "[tool.wads.ci.docs]\npublic_site = true\n"
ASKED_BUT_OFF = "[tool.wads.ci.docs]\nenabled = false\npublic_site = true\n"
REFUSED = "[tool.wads.ci.docs]\nenabled = true\npublic_site = false\n"


@pytest.fixture
def read(tmp_path):
    """``read(docs_table, repository, **env)`` -> (docs-enabled, step summary)."""

    def read(docs_table, repository, *, event="given", check=True, **env):
        (tmp_path / "pyproject.toml").write_text(
            f'[project]\nname = "x"\n\n{docs_table}', encoding="utf-8"
        )
        output, summary = tmp_path / "output", tmp_path / "summary"
        output.write_text("")
        summary.write_text("")
        event_file = tmp_path / "event.json"
        if event == "given":
            event = json.dumps({"repository": repository})
        event_file.write_text(event)
        inherited = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith("GITHUB_") and k != "WADS_VISIBILITY_TOKEN"
        }
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(tmp_path)],
            capture_output=True,
            text=True,
            env={
                **inherited,
                "GITHUB_ACTIONS": "true",
                "GITHUB_RUN_ATTEMPT": "1",
                "GITHUB_REPOSITORY": "me/x",
                "GITHUB_EVENT_PATH": str(event_file),
                "GITHUB_OUTPUT": str(output),
                "GITHUB_STEP_SUMMARY": str(summary),
                **env,
            },
        )
        if not check:
            return result
        assert result.returncode == 0, result.stdout + result.stderr
        outputs = dict(
            line.split("=", 1) for line in output.read_text().splitlines() if "=" in line
        )
        return outputs["docs-enabled"], summary.read_text()

    return read


@pytest.fixture
def api():
    """``api(status, body)`` -> the env that makes a local server stand for GitHub's API."""
    servers = []

    def api(status, body):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append((self.path, self.headers["Authorization"]))
                self.send_response(status)
                self.end_headers()
                self.wfile.write(json.dumps(body).encode())

            def log_message(self, *args):
                pass

        asked = []
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return {
            "GITHUB_API_URL": f"http://127.0.0.1:{server.server_port}",
            "WADS_VISIBILITY_TOKEN": "t",
        }, asked

    yield api
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("repository", [PRIVATE, INTERNAL])
@pytest.mark.parametrize("docs_table", [NOTHING_SAID, AS_THE_TEMPLATE])
def test_a_private_repository_has_no_site_by_default(read, repository, docs_table):
    enabled, summary = read(docs_table, repository)
    assert enabled == "false"
    assert "**Docs site:** not published: the repository is private" in summary
    assert "public_site = true" in summary, "says how to turn it on"


@pytest.mark.parametrize(
    "event", ["", "not json", "[]", "{}", '{"repository": {}}', '{"repository": 3}']
)
def test_an_unreadable_visibility_counts_as_private(read, event):
    enabled, summary = read(AS_THE_TEMPLATE, None, event=event)
    assert enabled == "false"
    assert "could not be read, so it counts as private" in summary


@pytest.mark.parametrize("repository", [PRIVATE, INTERNAL, PUBLIC, {}])
def test_public_site_is_the_explicit_yes(read, repository):
    enabled, summary = read(ASKED, repository)
    assert enabled == "true"
    assert "**Docs site:** published: " in summary


@pytest.mark.parametrize("repository", [PRIVATE, PUBLIC])
@pytest.mark.parametrize("docs_table", [SWITCHED_OFF, ASKED_BUT_OFF, REFUSED])
def test_a_no_is_a_no_everywhere(read, repository, docs_table):
    enabled, summary = read(docs_table, repository)
    assert enabled == "false"
    assert "not published: [tool.wads.ci.docs]" in summary


@pytest.mark.parametrize(
    "docs_table, expected",
    [
        (NOTHING_SAID, "true"),
        (AS_THE_TEMPLATE, "true"),
        (SWITCHED_OFF, "false"),
        ('[tool.wads.ci.docs]\nenabled = "false"\n', "false"),
        ("[tool.wads.ci.docs]\nenabled = 0\n", "true"),  # as before: not "false"
    ],
)
def test_a_public_repository_keeps_its_answer(read, docs_table, expected):
    assert read(docs_table, PUBLIC)[0] == expected


def test_a_mistyped_public_site_stops_the_run(read):
    result = read('[tool.wads.ci.docs]\npublic_site = "no"\n', PUBLIC, check=False)
    assert result.returncode == 1
    assert "[tool.wads.ci.docs].public_site must be true or false" in result.stderr


# ----------------------------------------------------------------------------------------
# What the repository is now, and not only when the run began


@pytest.mark.parametrize("attempt", ["1", "2"])
@pytest.mark.parametrize(
    "in_the_event, now, expected", [(PUBLIC, PRIVATE, "false"), (PRIVATE, PUBLIC, "true")]
)
def test_what_the_repository_is_now_wins(
    read, api, attempt, in_the_event, now, expected
):
    env, asked = api(200, now)
    enabled, _ = read(AS_THE_TEMPLATE, in_the_event, GITHUB_RUN_ATTEMPT=attempt, **env)
    assert enabled == expected
    assert asked == [("/repos/me/x", "Bearer t")]


@pytest.mark.parametrize(
    "attempt, expected", [("1", "true"), ("2", "false"), ("", "false")]
)
def test_without_an_answer_only_a_first_attempt_may_trust_the_event(
    read, api, attempt, expected
):
    env, _ = api(403, {})
    enabled, _ = read(AS_THE_TEMPLATE, PUBLIC, GITHUB_RUN_ATTEMPT=attempt, **env)
    assert enabled == expected


@pytest.mark.parametrize("docs_table", [SWITCHED_OFF, ASKED, REFUSED])
def test_nothing_is_asked_when_the_answer_does_not_depend_on_it(read, api, docs_table):
    env, asked = api(200, PUBLIC)
    read("[tool.wads.ci.publish]\nenabled = true\n\n" + docs_table, PUBLIC, **env)
    assert asked == []


@pytest.mark.parametrize("status", [502, 429])
def test_a_passing_trouble_is_asked_again(api, monkeypatch, status):
    monkeypatch.setattr(repo_visibility, "LIVE_PAUSE_SEC", 0)
    env, asked = api(status, {})
    environ = {"GITHUB_REPOSITORY": "me/x", **env}
    assert repo_visibility.repository_visibility(environ, token="t") == "unknown"
    assert len(asked) == repo_visibility.LIVE_ATTEMPTS


def test_a_refusal_is_not_asked_again(api):
    env, asked = api(403, {})
    environ = {"GITHUB_REPOSITORY": "me/x", **env}
    assert repo_visibility.repository_visibility(environ, token="t") == "unknown"
    assert len(asked) == 1


@pytest.mark.parametrize(
    "reply",
    [
        b"HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\n{",  # cut short
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nff\r\n{",
        b"nonsense\r\n\r\n",
        b"",
    ],
)
def test_a_garbled_answer_is_no_answer(monkeypatch, reply):
    monkeypatch.setattr(repo_visibility, "LIVE_PAUSE_SEC", 0)

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            self.request.recv(65536)
            self.request.sendall(reply)

    with socketserver.TCPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        environ = {
            "GITHUB_REPOSITORY": "me/x",
            "GITHUB_API_URL": f"http://127.0.0.1:{server.server_address[1]}",
        }
        try:
            answer = repo_visibility.repository_visibility(environ, token="t")
        finally:
            server.shutdown()
    assert answer == "unknown"


def test_outside_a_run_pyproject_answers_alone(read):
    assert read(AS_THE_TEMPLATE, PRIVATE, GITHUB_ACTIONS="")[0] == "true"


# ----------------------------------------------------------------------------------------
# Every workflow that wads ships

PAGES_WRITERS = repo_audit.PAGES_ACTIONS


def _shipped_workflows():
    folders = [Path(wads.data_dir), ROOT / ".github" / "workflows"]
    return [p for folder in folders for p in sorted(folder.glob("*.yml"))]


def _pages_jobs():
    for path in _shipped_workflows():
        text = path.read_text(encoding="utf-8").replace(": #PROJECT_NAME#", ": x")
        if not any(writer in text for writer in PAGES_WRITERS):
            continue
        for name, job in yaml.safe_load(text)["jobs"].items():
            steps = job.get("steps", [])
            if any(w in str(s.get("uses")) for s in steps for w in PAGES_WRITERS):
                yield pytest.param(job, id=f"{path.name}:{name}")


@pytest.mark.parametrize("job", list(_pages_jobs()))
def test_every_job_that_writes_a_pages_branch_asks_first(job):
    if "github.event.repository.visibility == 'public'" in job["if"]:
        # A re-run gets the event of the first attempt.
        assert "github.run_attempt == 1" in job["if"]
        return
    assert "needs.setup.outputs.docs-enabled == 'true'" in job["if"]
    # Setup's answer may be old: the job asks again, of the commit the site is built from.
    checkout, again, *rest = job["steps"]
    assert checkout["with"] == {"ref": "${{ github.ref }}"}
    assert again["id"] == "again" and "if" not in again
    assert again["uses"] == "i2mint/wads/actions/read-ci-config@master"
    assert rest
    for step in rest:
        assert step["if"] == "steps.again.outputs.docs-enabled == 'true'"


def test_the_action_gives_the_script_a_token():
    action = yaml.safe_load(
        (ROOT / "actions" / "read-ci-config" / "action.yml").read_text(encoding="utf-8")
    )
    step = next(s for s in action["runs"]["steps"] if s.get("id") == "config")
    assert step["env"] == {"WADS_VISIBILITY_TOKEN": "${{ github.token }}"}


def test_the_generated_job_looks_at_the_visibility():
    def job(**docs):
        config = CIConfig({"tool": {"wads": {"ci": {"docs": docs}}}})
        return config.generate_github_pages_job()

    asks = "github.event.repository.visibility == 'public' && github.run_attempt == 1"
    assert asks in job() and asks in job(enabled=True)
    assert job(public_site=True) and asks not in job(public_site=True)
    assert job(public_site=False) == "" == job(enabled=False, public_site=True)


# ----------------------------------------------------------------------------------------
# The audit


@pytest.mark.parametrize(
    "visibility, pages, public_site, severity",
    [
        ("PRIVATE", None, None, None),
        ("INTERNAL", None, None, None),
        ("PRIVATE", {"html_url": "u"}, None, "HIGH"),
        ("PRIVATE", {"html_url": "u"}, True, "MEDIUM"),
        ("PUBLIC", None, None, "MEDIUM"),
    ],
)
def test_the_audit_asks_for_no_site_of_a_private_repository(
    monkeypatch, visibility, pages, public_site, severity
):
    def gh_json(args):
        return {"api": pages, "repo": {"visibility": visibility}}.get(args[0])

    monkeypatch.setattr(repo_audit, "_run", lambda *a, **k: (0, ""))
    monkeypatch.setattr(repo_audit, "_gh_json", gh_json)
    report = repo_audit.Report("x")
    repo_audit.audit_github("me/x", report, {}, True, public_site=public_site)
    found = [f["severity"] for f in report.findings if f["dimension"] == "docs-publishing"]
    assert found == ([severity] if severity else [])


UNASKED = """
jobs:
  setup:
    outputs:
      docs-enabled: ${{ steps.config.outputs.docs-enabled }}
    steps: []
  tests:
    uses: ./.github/workflows/tests.yml
  docs:
    steps:
      - %s
"""
A_TEMPLATE = "github_ci_tpl_publish.yml"
AN_ACTION = UNASKED % "uses: i2mint/epythet/actions/publish-github-pages@master"


@pytest.fixture
def audited(monkeypatch, tmp_path):
    """``audited(metadata, workflow, **kwargs)`` -> severities of the docs findings."""

    def audited(metadata, workflow, **kwargs):
        folder = tmp_path / ".github" / "workflows"
        folder.mkdir(parents=True)
        if workflow.endswith(".yml"):
            workflow = (Path(wads.data_dir) / workflow).read_text(encoding="utf-8")
        (folder / "ci.yml").write_text(workflow, encoding="utf-8")
        monkeypatch.setattr(repo_audit, "_run", lambda *a, **k: (0, ""))
        monkeypatch.setattr(
            repo_audit, "_gh_json", lambda args: {"repo": metadata}.get(args[0])
        )
        report = repo_audit.Report(tmp_path)
        repo_audit.audit_github("me/x", report, {}, True, **kwargs)
        found = [f for f in report.findings if f["dimension"] == "docs-publishing"]
        return [f["severity"] for f in found]

    return audited


@pytest.mark.parametrize(
    "workflow, expected",
    [
        (AN_ACTION, ["HIGH"]),
        (UNASKED % "uses: JamesIves/github-pages-deploy-action@v4", ["HIGH"]),
        (UNASKED % "run: mkdocs gh-deploy --force", ["HIGH"]),
        (UNASKED % "run: make docs  # uses: actions/deploy-pages@v4", []),
        ("not: a workflow", []),
        ("[broken", []),
        ("[" * 5000, []),
        (A_TEMPLATE, []),
        ("github_ci_publish_2025.yml", []),
        ("github_ci_uv.yml", []),
        ("github_ci_uv_stub.yml", []),
    ],
)
def test_the_audit_names_a_workflow_that_publishes_docs_unasked(
    audited, workflow, expected
):
    assert audited({"visibility": "PRIVATE"}, workflow) == expected


def test_the_audit_names_no_workflow_of_a_public_repository(audited):
    # What it says there is that Pages is not configured.
    assert audited({"visibility": "PUBLIC"}, AN_ACTION) == ["MEDIUM"]


def test_the_audit_names_no_workflow_where_a_site_is_wanted(audited):
    assert audited({"visibility": "PRIVATE"}, AN_ACTION, public_site=True) == ["MEDIUM"]


def test_the_audit_asks_for_no_site_when_it_cannot_tell(audited):
    assert audited(None, AN_ACTION) == []


def test_the_run_says_when_the_visibility_is_not_github_s_own_answer(api, capsys):
    env, _ = api(403, {})
    environ = {"GITHUB_REPOSITORY": "me/x", "GITHUB_RUN_ATTEMPT": "1", **env}
    repo_visibility.repository_visibility(environ, token="t")
    assert "::notice title=Repository visibility::" in capsys.readouterr().out


def test_the_run_warns_when_the_visibility_cannot_be_read(read):
    result = read(NOTHING_SAID, None, check=False)
    assert result.returncode == 0
    assert "::warning title=Repository visibility::" in result.stdout


def test_the_audit_hands_on_what_pyproject_says(monkeypatch, tmp_path):
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\n\n[tool.wads.ci.docs]\npublic_site = true\n'
    )
    handed = {}
    for name in ("audit_staleness", "audit_pypi"):
        monkeypatch.setattr(repo_audit, name, lambda *a, **k: None)
    monkeypatch.setattr(repo_audit, "audit_github", lambda *a, **k: handed.update(k))
    repo_audit.audit_repo(tmp_path)
    assert handed == {"public_site": True, "publish_enabled": None}
