"""i2mint/wads#166: the reusable workflow's native (maturin) wheel path.

Config (``wads.native_build``) -> setup outputs (``read_ci_config``) -> the gated jobs in
``uv-ci.yml``. A pure-Python repo must run exactly the jobs it ran before; the gate
evaluations live in ``test_ci_trigger.py``, the permission rules in
``test_workflow_permissions.py``. The actions themselves run for real in the
``native-selftest`` workflow, on what ``populate --native maturin`` scaffolds.
"""

import http.client
import io
import json
import os
import re
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest
import yaml

from wads.native_build import (
    DFLT_MATURIN_ARGS,
    DFLT_NATIVE_TARGETS,
    NATIVE_TARGETS,
    cargo_test_args,
    native_build_config,
)
from wads.scripts.export_ci_env import export_ci_env
from wads.scripts.read_ci_config import read_and_export_ci_config
from wads.tests.test_workflow_gates import bash_required
from wads.toml_util import tomllib

ROOT = Path(__file__).resolve().parents[2]
UV_CI = ROOT / ".github" / "workflows" / "uv-ci.yml"
NATIVE_RELEASE = ROOT / ".github" / "workflows" / "native-release.yml"
SUBPACKAGE_RELEASE = ROOT / ".github" / "workflows" / "subpackage-release.yml"
SELFTEST = ROOT / ".github" / "workflows" / "native-selftest.yml"
SCAFFOLD_NAME = "wads_native_scaffold"  # as in native-selftest.yml
MATURIN = {"build-system": {"build-backend": "maturin"}}


def _with_native(native, **extra):
    return {**MATURIN, "tool": {"wads": {"ci": {"build": {"native": native}}}}, **extra}


# --- config ------------------------------------------------------------------------


def test_a_maturin_backend_turns_the_path_on_with_the_five_default_targets():
    nb = native_build_config({**MATURIN, "project": {"name": "my-pkg"}, "tool": {}})
    assert [t["name"] for t in nb.matrix()] == list(DFLT_NATIVE_TARGETS)
    assert len(DFLT_NATIVE_TARGETS) == 5
    assert nb.smoke_import == "my_pkg", "no module-name: the import name"
    assert nb.options()["maturin_args"] == "--release --locked"
    assert nb.options()["cargo_test_args"] is None, "derived from cargo metadata"


@pytest.mark.parametrize("backend", ["hatchling.build", "setuptools.build_meta", ""])
def test_other_backends_have_no_native_path(backend):
    assert native_build_config({"build-system": {"build-backend": backend}}) is None


def test_native_false_turns_it_off_and_a_name_turns_it_on():
    assert native_build_config(_with_native(False)) is None
    on = native_build_config(
        {
            "project": {"name": "p"},
            "tool": {"wads": {"ci": {"build": {"native": "maturin"}}}},
        }
    )
    assert on is not None and on.backend == "maturin"


def test_the_table_form_sets_targets_args_and_imports():
    nb = native_build_config(
        _with_native(
            {
                "targets": [
                    "linux-x86_64",
                    {
                        "name": "linux-musl",
                        "runner": "ubuntu-latest",
                        "target": "x86_64-unknown-linux-musl",
                        "manylinux": "musllinux_1_2",
                    },
                ],
                "maturin_args": ["--release"],
                "smoke_import": "pkg._core",
                "cargo_test_args": ["-p", "pkg-core"],
            }
        )
    )
    assert [t["name"] for t in nb.matrix()] == ["linux-x86_64", "linux-musl"]
    assert nb.matrix()[1]["manylinux"] == "musllinux_1_2"
    assert nb.options() == {
        "maturin_args": "--release",
        "smoke_import": "pkg._core",
        "manifest_path": "Cargo.toml",
        "cargo_test_args": ["-p", "pkg-core"],
        "publish_crates": [],
        "crates_dir": ".",
        "deny": "auto",
    }


def test_the_extension_module_is_the_default_smoke_import():
    nb = native_build_config(
        {**MATURIN, "tool": {"maturin": {"module-name": "pkg._core"}}}
    )
    assert nb.smoke_import == "pkg._core"


@pytest.mark.parametrize(
    "native, message",
    [
        ("cython", "native must be one of"),
        ({"targets": ["linux-sparc"]}, "unknown target"),
        ({"targets": []}, "non-empty"),
        ({"targets": ["linux-x86_64", "linux-x86_64"]}, "unique"),
        ({"targets": [{"name": "x", "runner": "r"}]}, "bad target table"),
        ({"maturin_args": "--release"}, "list of strings"),
        ({"smoke_import": " "}, "non-blank"),
        ({"targetz": ["linux-x86_64"]}, "unknown key"),
    ],
)
def test_a_bad_setting_fails_closed(native, message):
    """A red setup job beats a release that silently builds something else."""
    with pytest.raises(ValueError, match=message):
        native_build_config(_with_native(native))


def test_native_true_needs_a_known_backend():
    with pytest.raises(ValueError, match="no native path"):
        native_build_config({"tool": {"wads": {"ci": {"build": {"native": True}}}}})


def test_the_registry_marks_the_cross_compiled_leg_unsmokable():
    assert NATIVE_TARGETS["macos-x86_64"].smoke is False
    assert all(t.smoke for n, t in NATIVE_TARGETS.items() if n != "macos-x86_64")


# --- cargo test arguments ----------------------------------------------------------


def _metadata(root):
    return {
        "packages": [
            {"name": "pkg-core", "manifest_path": str(root / "rust/core/Cargo.toml")},
            {"name": "pkg-py", "manifest_path": str(root / "rust/py/Cargo.toml")},
        ]
    }


def test_the_binding_crate_is_excluded(tmp_path):
    args = cargo_test_args(
        _metadata(tmp_path), binding_manifest=str(tmp_path / "rust/py/Cargo.toml")
    )
    assert args == ["--workspace", "--exclude", "pkg-py"]


def test_the_script_excludes_the_binding_manifest_it_is_given(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            str(ROOT / "wads/scripts/cargo_test_args.py"),
            str(tmp_path / "rust/py/Cargo.toml"),
        ],
        input=json.dumps(_metadata(tmp_path)),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "--workspace --exclude pkg-py"


def test_a_single_crate_package_has_nothing_to_cargo_test(tmp_path):
    meta = {
        "packages": [{"name": "pkg", "manifest_path": str(tmp_path / "Cargo.toml")}]
    }
    assert cargo_test_args(meta, binding_manifest=str(tmp_path / "Cargo.toml")) == []


# --- setup outputs -----------------------------------------------------------------


def _scaffold_pyproject(tmp_path) -> str:
    """The pyproject.toml ``populate --native maturin`` writes (what the self-test builds)."""
    from wads.populate import write_pyproject_configs

    d = tmp_path / "scaffold"
    d.mkdir()
    configs = {"name": SCAFFOLD_NAME, "url": "https://example.com/" + SCAFFOLD_NAME}
    write_pyproject_configs(str(d), configs, native="maturin")
    return (d / "pyproject.toml").read_text()


def _outputs(tmp_path, monkeypatch, pyproject):
    (tmp_path / "pyproject.toml").write_text(pyproject)
    out = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_ENV", str(tmp_path / "gh_env"))
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    code = read_and_export_ci_config(str(tmp_path))
    lines = out.read_text().splitlines() if out.exists() else []
    return code, dict(line.split("=", 1) for line in lines if "=" in line)


def test_a_pure_python_repo_emits_native_false(tmp_path, monkeypatch):
    code, outputs = _outputs(tmp_path, monkeypatch, '[project]\nname = "p"\n')
    assert code == 0
    assert (outputs["native"], outputs["native-targets"]) == ("false", "[]")


def test_the_scaffold_emits_its_matrix(tmp_path, monkeypatch):
    code, outputs = _outputs(tmp_path, monkeypatch, _scaffold_pyproject(tmp_path))
    assert code == 0 and outputs["native"] == "true"
    assert len(json.loads(outputs["native-targets"])) == 5
    assert json.loads(outputs["native-options"])["smoke_import"] == (
        f"{SCAFFOLD_NAME}._core"
    )


def test_a_bad_native_setting_turns_the_setup_job_red(tmp_path, monkeypatch):
    code, _ = _outputs(
        tmp_path,
        monkeypatch,
        '[project]\nname = "p"\n[tool.wads.ci.build]\nnative = "cython"\n',
    )
    assert code == 1


# --- workflow ----------------------------------------------------------------------


def _jobs(path=UV_CI):
    return yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]


def test_the_validation_rust_steps_are_gated_on_native():
    steps = _jobs()["validation"]["steps"]
    by_name = {s.get("name"): s for s in steps}
    names = [s.get("name") for s in steps]
    for name in ("Set up Rust", "Rust Checks"):
        assert "needs.setup.outputs.native == 'true'" in by_name[name]["if"]
    assert names.index("Set up Rust") < names.index("Install Dependencies")
    assert names.index("Install Dependencies") < names.index("Rust Checks")


def test_publish_native_reuses_the_publish_steps_and_swaps_only_the_build():
    # The called workflow gets the setup job's outputs as one input, `config`.
    as_called = (
        json.dumps(_jobs()["publish"]["steps"])
        # Its caller follows the token's alias, unless the secrets come as one JSON.
        .replace(
            "${{ needs.setup.outputs.env-aliases }}",
            "${{ secrets.WADS_CI_SECRETS_JSON != '' && "
            "needs.setup.outputs.env-aliases || '{}' }}",
        )
        .replace("needs.setup.outputs.", "fromJson(inputs.config).")
    )
    publish = json.loads(as_called)
    native = _jobs(NATIVE_RELEASE)["publish-native"]["steps"]
    built = [s for s in publish if s.get("name") == "Build Distribution"]
    assert len(built) == 1
    shared = [s for s in publish if s not in built]
    assert [s for s in native if s in shared] == shared, "same steps, same order"
    extra = [s.get("name") for s in native if s not in shared]
    assert extra == [
        "Check the wheels carry this release's version",
        "Build the sdist",
        "Collect the wheels",
        "List the distributions",
    ]


def test_the_wheels_gate_the_native_release():
    jobs = _jobs(NATIVE_RELEASE)
    assert jobs["publish-native"]["needs"] == ["native-version", "native-wheels"]
    assert jobs["native-wheels"]["needs"] == ["native-version"]
    assert _jobs()["native-release"]["needs"] == [
        "setup",
        "validation",
        "publish-crates",
    ]


#: uv-ci.yml's jobs that call a workflow for a whole release, and what they call.
CALLED = pytest.mark.parametrize(
    "caller, called",
    [("native-release", NATIVE_RELEASE), ("subpackage-release", SUBPACKAGE_RELEASE)],
    ids=["native-release", "subpackage-release"],
)


@CALLED
def test_a_release_is_called_at_this_commit_with_setups_outputs(caller, called):
    release = _jobs()[caller]
    # Not @master: a repo that pins wads, and wads' own PRs, get the file of that commit.
    assert release["uses"] == f"./.github/workflows/{called.name}"
    assert release["with"] == {"config": "${{ toJSON(needs.setup.outputs) }}"}
    text = called.read_text(encoding="utf-8")
    read = set(re.findall(r"fromJson\(inputs\.config\)\.([\w-]+)", text))
    assert read and read <= set(_jobs()["setup"]["outputs"])
    assert "needs.setup" not in text


@CALLED
def test_a_called_release_declares_what_it_is_given(caller, called):
    # PyYAML reads the key `on` as True
    call = yaml.safe_load(called.read_text(encoding="utf-8"))[True]["workflow_call"]
    release = _jobs()[caller]
    assert set(call["inputs"]) == set(release["with"])
    assert (call["inputs"]["config"]["type"], call["inputs"]["config"]["required"]) == (
        "string",
        True,
    )
    assert set(call["secrets"]) == set(release["secrets"])
    used = set(re.findall(r"secrets\.(\w+)", called.read_text(encoding="utf-8")))
    assert used - {"GITHUB_TOKEN"} == set(call["secrets"])
    # More than a stub grants would stop every caller at parse time, native or not.
    assert release["permissions"] == {"contents": "write"}


def test_the_version_reaches_the_wheels_and_the_check():
    """isee's bump action declares no outputs; it sets $VERSION for the job's own steps."""
    jobs = _jobs(NATIVE_RELEASE)
    version = jobs["native-version"]
    steps = version["steps"]
    names = [s.get("name") for s in steps]
    bump, give, hand = (
        names.index(name)
        for name in (
            "Update Version Number",
            "Give the version to the other jobs",
            "Hand the release pyproject.toml to the wheel builds",
        )
    )
    assert bump < give < hand
    assert version["outputs"] == {
        "version": "${{ steps.%s.outputs.version }}" % steps[give]["id"]
    }
    assert steps[0]["with"]["fetch-depth"] == 0, "the version is read from the tags"

    handed = "${{ needs.native-version.outputs.version }}"
    (build,) = [
        s for s in jobs["native-wheels"]["steps"] if s.get("name") == "Build the wheel"
    ]
    assert build["with"]["version"] == handed
    assert build["with"]["pyproject-artifact"] == steps[hand]["with"]["name"]
    assert "job-timeout-minutes" in jobs["native-wheels"]["timeout-minutes"]

    publish = jobs["publish-native"]["steps"]
    order = [s.get("name") for s in publish]
    check = order.index("Check the wheels carry this release's version")
    assert order.index("Update Version Number") < check < order.index("Publish to PyPI")
    assert publish[check]["env"] == {"WHEELS_VERSION": handed}


@bash_required
@pytest.mark.parametrize(
    "version, wheels, code",
    [("0.1.2", "0.1.2", 0), ("0.1.3", "0.1.2", 1), ("0.1.2", "", 1)],
)
def test_the_version_check_and_the_hand_off_run(tmp_path, version, wheels, code):
    jobs = _jobs(NATIVE_RELEASE)

    def run(job, name, **env):
        (step,) = [s for s in jobs[job]["steps"] if s.get("name") == name]
        return subprocess.run(
            ["bash", "-e", "-c", step["run"]], env={**os.environ, **env}
        ).returncode

    out = tmp_path / "out"
    give = "Give the version to the other jobs"
    assert run("native-version", give, VERSION=version, GITHUB_OUTPUT=str(out)) == 0
    assert out.read_text() == f"version={version}\n"
    assert run("native-version", give, VERSION="", GITHUB_OUTPUT=str(out)) != 0
    check = "Check the wheels carry this release's version"
    assert run("publish-native", check, VERSION=version, WHEELS_VERSION=wheels) == code


def test_an_old_commit_is_refused_before_its_wheels_are_built():
    jobs = _jobs(NATIVE_RELEASE)
    guards = [
        [
            s
            for s in jobs[job]["steps"]
            if s.get("name", "").startswith("Refuse a re-run")
        ]
        for job in ("native-version", "publish-native")
    ]
    assert len(guards[0]) == 1 and guards[0] == guards[1]


@CALLED
def test_a_called_release_is_not_given_every_secret(caller, called):
    """GitHub may hold a run that hands `toJSON(secrets)` to a called workflow (#74, #101)."""
    secrets = _jobs()[caller]["secrets"]
    assert not any("tojson" in str(value).lower() for value in secrets.values())


@pytest.mark.parametrize("transport", ["named", "json"])
@pytest.mark.parametrize("token_name", ["PYPI_PASSWORD", "HF_TOKEN"])
def test_a_called_release_gets_the_pypi_token(transport, token_name):
    """Whichever transport the stub uses, and under an alias too."""
    secrets = _jobs()["native-release"]["secrets"]
    assert _jobs()["subpackage-release"]["secrets"] == {
        **secrets,
        "CARGO_REGISTRY_TOKEN": "${{ secrets.CARGO_REGISTRY_TOKEN }}",
    }
    assert secrets == {
        "PYPI_PASSWORD": (
            "${{ secrets.PYPI_PASSWORD || secrets[fromJson("
            "needs.setup.outputs.env-aliases || '{}').PYPI_PASSWORD || 'PYPI_PASSWORD'] }}"
        ),
        "WADS_CI_SECRETS_JSON": "${{ secrets.WADS_CI_SECRETS_JSON }}",
    }
    (resolve,) = [
        s
        for s in _jobs(NATIVE_RELEASE)["publish-native"]["steps"]
        if s.get("name") == "Resolve PyPI token"
    ]
    assert resolve["with"]["aliases"] == (
        "${{ secrets.WADS_CI_SECRETS_JSON != '' && "
        "fromJson(inputs.config).env-aliases || '{}' }}"
    )
    # What those expressions give, then what the export step makes of it.
    everything = {token_name: "pypi-xxx", "github_token": "ghs"}
    blob = json.dumps(json.dumps(everything))
    given = {"WADS_CI_SECRETS_JSON": blob} if transport == "json" else everything
    aliases = {"PYPI_PASSWORD": token_name}
    passed = {
        "PYPI_PASSWORD": given.get("PYPI_PASSWORD")
        or given.get(aliases["PYPI_PASSWORD"], ""),
        "WADS_CI_SECRETS_JSON": given.get("WADS_CI_SECRETS_JSON", ""),
    }
    plan = export_ci_env(
        required=["PYPI_PASSWORD"],
        aliases=aliases if passed["WADS_CI_SECRETS_JSON"] else {},
        secrets=passed,
        withhold_publish=False,
    )
    assert plan.assignments == ["PYPI_PASSWORD=pypi-xxx"]


def test_the_selftest_builds_the_scaffold_with_this_commit_s_actions():
    steps = [s for job in _jobs(SELFTEST).values() for s in job["steps"]]
    used = {s["uses"] for s in steps if str(s.get("uses", "")).startswith("./actions/")}
    assert used == {
        "./actions/setup-rust",
        "./actions/rust-checks",
        "./actions/build-native-wheel",
    }
    called = {
        s["uses"].split("@")[0].replace("i2mint/wads/", "./")
        for job in (_jobs()["validation"], _jobs(NATIVE_RELEASE)["native-wheels"])
        for s in job["steps"]
        if "rust" in str(s.get("uses", "")) or "native" in str(s.get("uses", ""))
    }
    assert called == used, "the self-test covers every native action uv-ci.yml calls"


# --- the actions' own steps ----------------------------------------------------------


LOCATE = "locate-project --workspace --message-format plain"


@bash_required
@pytest.mark.parametrize(
    "manifest, located, expected",
    [
        ("Cargo.toml", "{repo}/Cargo.toml", "{repo}"),
        ("rust/py/Cargo.toml", "{repo}/rust/Cargo.toml", "{repo}/rust"),
        ("Cargo.toml", "", "{repo}"),  # cargo could not say: the project, as before
    ],
)
def test_the_cargo_cache_covers_the_workspace_of_the_manifest(
    tmp_path, manifest, located, expected
):
    """i2mint/wads#200, point 6: it cached project-dir, whatever the workspace."""
    action = yaml.safe_load((ROOT / "actions/setup-rust/action.yml").read_text())
    step, cache = action["runs"]["steps"]
    assert cache["with"]["workspaces"] == (
        "${{ steps.%s.outputs.workspace }}" % step["id"]
    )
    repo, tools, out = tmp_path / "repo", tmp_path / "bin", tmp_path / "out"
    (repo / manifest).parent.mkdir(parents=True)
    tools.mkdir()
    answer = located.format(repo=repo)
    fake = {
        "rustup": "exit 0",
        "cargo": f'case "$*" in "{LOCATE}") pwd >> "{tmp_path}/asked"; '
        + (f"echo '{answer}'" if answer else "exit 101")
        + ";; esac",
    }
    for name, body in fake.items():
        (tools / name).write_text(f"#!/bin/sh\n{body}\n")
        (tools / name).chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}",
        "MANIFEST": manifest,
        "GITHUB_OUTPUT": str(out),
    }
    subprocess.run(["bash", "-c", step["run"]], cwd=repo, env=env, check=True)
    assert out.read_text() == f"workspace={expected.format(repo=repo)}\n"
    asked = Path((tmp_path / "asked").read_text().strip())
    assert asked.samefile((repo / manifest).parent)


def test_the_wheels_hold_the_formatted_sources_that_are_released():
    """i2mint/wads#200, point 5: the sdist and the tag were formatted, the wheels not."""
    jobs = _jobs(NATIVE_RELEASE)

    def formatting(job):
        return [
            (s["name"], s["if"], s["run"])
            for s in jobs[job]["steps"]
            if str(s.get("name")).startswith("Format Source Code")
        ]

    assert len(formatting("publish-native")) == 2
    assert formatting("native-wheels") == formatting("publish-native")
    # The self-test takes the same steps on every target.
    (tested,) = [
        s["run"]
        for s in _jobs(SELFTEST)["wheels"]["steps"]
        if str(s.get("name")).startswith("Format Source Code")
    ]
    assert tested == formatting("native-wheels")[0][-1]
    names = [s.get("name") for s in jobs["native-wheels"]["steps"]]
    assert names.index("Set up uv") < names.index("Format Source Code")
    # uv is there whenever a formatter is to run.
    set_up_uv = jobs["native-wheels"]["steps"][names.index("Set up uv")]
    conditions = [condition for _, condition, _ in formatting("native-wheels")]
    assert set_up_uv["if"] == " || ".join(conditions)
    assert names[-1] == "Build the wheel"


def test_the_selftest_builds_the_readme_s_table_target():
    """i2mint/wads#200, point 3: the example was never built."""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    (arm,) = re.findall(r"not covered by the self-test\): `(\{.*?\})`", readme)
    arm = tomllib.loads(f"target = {arm}")["target"]
    assert native_build_config(
        _with_native({"targets": [arm]}, project={"name": "p"})
    ).matrix()
    (line,) = re.findall(r"^targets = (\[.*?\}\])", readme, re.MULTILINE)
    table = tomllib.loads(f"targets = {line}")["targets"][-1]
    assert native_build_config(
        _with_native({"targets": [table]}, project={"name": "p"})
    ).matrix()
    (build,) = [
        s
        for s in _jobs(SELFTEST)["musl-wheel"]["steps"]
        if s.get("uses") == "./actions/build-native-wheel"
    ]
    built = {k: build["with"][k] for k in ("name", "target", "manylinux", "smoke")}
    assert built == {**{k: table[k] for k in built}, "smoke": "false"}
    assert not build["with"]["artifact-prefix"].startswith("wheels-")


# --- ci-local ----------------------------------------------------------------------


def test_ci_local_runs_the_rust_checks_for_a_native_repo(tmp_path):
    from wads.ci_local import plan_ci_local, run_ci_local
    from wads.tests.test_ci_local import FakeRunner, RunResult

    (tmp_path / "pyproject.toml").write_text(_scaffold_pyproject(tmp_path))
    names = [s.name for s in plan_ci_local(tmp_path)]
    assert (
        names.index("lint (ruff)")
        < names.index("rust: fmt")
        < names.index("rust: test")
    )
    meta = json.dumps(
        {
            "packages": [
                {"name": "c", "manifest_path": str(tmp_path / "rust/core/Cargo.toml")},
                {"name": "b", "manifest_path": str(tmp_path / "rust/py/Cargo.toml")},
            ]
        }
    )
    runner = FakeRunner((["cargo", "metadata"], RunResult(0, meta)))
    report = run_ci_local(tmp_path, runner=runner, environ={}, out=io.StringIO())
    assert report.ok
    manifest = ["--manifest-path", "rust/py/Cargo.toml"]
    assert [
        "cargo",
        "test",
        *manifest,
        "--workspace",
        "--exclude",
        "b",
    ] in runner.argvs()
    assert ["cargo", "fmt", "--all", "--check", *manifest] in runner.argvs()


def test_ci_local_runs_cargo_deny_only_with_a_deny_toml(tmp_path, monkeypatch):
    from wads.ci_local import run_ci_local
    from wads.tests.test_ci_local import FakeRunner, RunResult

    (tmp_path / "pyproject.toml").write_text(_scaffold_pyproject(tmp_path))
    monkeypatch.setattr("shutil.which", lambda name, *a, **k: "/bin/" + name)
    meta = lambda: json.dumps({"packages": [], "workspace_root": str(tmp_path)})

    runner = FakeRunner((["cargo", "metadata"], RunResult(0, meta())))
    run_ci_local(tmp_path, runner=runner, environ={}, out=io.StringIO())
    assert not any(a[:2] == ["cargo", "deny"] for a in runner.argvs())

    (tmp_path / "deny.toml").write_text("[licenses]\n")
    runner = FakeRunner((["cargo", "metadata"], RunResult(0, meta())))
    run_ci_local(tmp_path, runner=runner, environ={}, out=io.StringIO())
    assert [
        "cargo",
        "deny",
        "--manifest-path",
        "rust/py/Cargo.toml",
        "check",
        "--config",
        str(tmp_path / "deny.toml"),
    ] in runner.argvs()


def test_rust_checks_action_runs_cargo_deny_when_a_deny_toml_exists():
    action = yaml.safe_load(
        (ROOT / "actions" / "rust-checks" / "action.yml").read_text()
    )
    steps = {s["name"]: s for s in action["runs"]["steps"]}
    assert steps["cargo deny"]["if"] == "steps.deny.outputs.present == 'true'"
    assert (
        steps["Install cargo-deny"]["with"]["tool"]
        == "cargo-deny@${{ inputs.deny-version }}"
    )
    # uv-ci feeds the native `deny` option to the action
    uv = UV_CI.read_text()
    assert (
        "deny: ${{ fromJson(needs.setup.outputs.native-options || '{}').deny }}" in uv
    )


def test_native_deny_option():
    named = {"project": {"name": "p"}}
    assert native_build_config(_with_native({"deny": False}, **named)).deny == "false"
    assert native_build_config({**MATURIN, **named}).deny == "auto"
    with pytest.raises(ValueError, match="deny must be"):
        native_build_config(_with_native({"deny": "sometimes"}, **named))


def test_ci_local_has_no_rust_steps_for_a_pure_python_repo(tmp_path):
    from wads.ci_local import plan_ci_local

    (tmp_path / "pyproject.toml").write_text('[project]\nname = "p"\n')
    assert not any(s.name.startswith("rust:") for s in plan_ci_local(tmp_path))


@pytest.mark.skipif(
    os.name != "posix", reason="POSIX bash (Windows may resolve WSL's bash.exe)"
)
def test_the_wheel_check_refuses_a_non_abi3_wheel():
    """One wheel per platform covers every CPython only when it is abi3 (#166 review)."""
    action = yaml.safe_load(
        (ROOT / "actions/build-native-wheel/action.yml").read_text()
    )
    (check,) = [
        s for s in action["runs"]["steps"] if s.get("name") == "Check the wheel"
    ]

    def run(wheel_name, version=""):
        with __import__("tempfile").TemporaryDirectory() as d:
            (Path(d) / "dist").mkdir()
            (Path(d) / "dist" / wheel_name).write_text("")
            env = {"PATH": "/usr/bin:/bin", "VERSION": version}
            return subprocess.run(
                ["bash", "-c", check["run"]],
                cwd=d,
                env=env,
                capture_output=True,
                text=True,
            )

    assert run("p-0.1.0-cp310-abi3-manylinux_2_17_x86_64.whl", "0.1.0").returncode == 0
    bad = run("p-0.1.0-cp312-cp312-manylinux_2_17_x86_64.whl", "0.1.0")
    assert bad.returncode == 1 and "not an abi3 wheel" in bad.stdout
    assert run("p-0.0.9-cp310-abi3-win_amd64.whl", "0.1.0").returncode == 1


def test_the_release_artifacts_overwrite_on_a_full_rerun():
    """A full re-run re-uploads the same artifact names; without overwrite it 409s."""
    action = yaml.safe_load(
        (ROOT / "actions/build-native-wheel/action.yml").read_text()
    )
    (upload,) = [
        s for s in action["runs"]["steps"] if "upload-artifact" in str(s.get("uses"))
    ]
    assert upload["with"]["overwrite"] is True
    steps = _jobs(NATIVE_RELEASE)["native-version"]["steps"]
    (upload,) = [s for s in steps if "upload-artifact" in str(s.get("uses"))]
    assert upload["with"]["overwrite"] is True


def test_the_selftest_builds_populate_s_scaffold_with_a_lockfile():
    """No hand-kept fixture: the self-test compiles the templates as populate renders them."""
    workflow = yaml.safe_load(SELFTEST.read_text())
    triggers = workflow[True]["pull_request"]["paths"]  # YAML 1.1 reads `on` as True
    assert {"wads/data/native/**", "wads/profiles.py", "wads/populate.py"} <= set(
        triggers
    )
    scaffold = "\n".join(
        s.get("run", "") for s in workflow["jobs"]["scaffold"]["steps"]
    )
    assert "--native maturin" in scaffold
    assert workflow["env"]["SCAFFOLD"].endswith("/" + SCAFFOLD_NAME)
    # The lockfile exists before any build, and the builds use --locked.
    assert "test -f Cargo.lock || cargo generate-lockfile" in scaffold
    assert "--locked" in DFLT_MATURIN_ARGS


def test_publish_crates_and_the_workspace_dir():
    nb = native_build_config(
        _with_native(
            {"publish_crates": ["pkg-core", "pkg-util"]},
            project={"name": "pkg"},
        )
        | {
            "tool": {
                "maturin": {"manifest-path": "rust/py/Cargo.toml"},
                "wads": {
                    "ci": {
                        "build": {
                            "native": {"publish_crates": ["pkg-core", "pkg-util"]}
                        }
                    }
                },
            }
        }
    )
    assert nb.options()["publish_crates"] == ["pkg-core", "pkg-util"]
    assert nb.options()["crates_dir"] == "rust/py"
    nb = native_build_config(
        _with_native(
            {"publish_crates": ["pkg-core"], "crates_dir": "rust"},
            project={"name": "pkg"},
        )
    )
    assert nb.options()["crates_dir"] == "rust"


@pytest.mark.parametrize(
    "bad",
    [
        {"publish_crates": "pkg-core"},
        {"publish_crates": ["a b"]},
        {"publish_crates": ["a", "a"]},
    ],
)
def test_a_bad_publish_crates_fails_setup(bad):
    with pytest.raises(ValueError, match="publish_crates"):
        native_build_config(_with_native(bad, project={"name": "pkg"}))


def test_the_crates_jobs_gate_publish_native_and_use_the_secret():
    jobs = _jobs()
    assert jobs["publish-crates"]["needs"] == ["setup", "validation", "crates-dry-run"]
    assert "publish-crates" not in jobs["publish"]["needs"]
    steps = jobs["publish-crates"]["steps"]
    token = [s for s in steps if "publish-crates" in str(s.get("uses", ""))][0]
    assert token["with"]["registry-token"] == "${{ secrets.CARGO_REGISTRY_TOKEN }}"
    dry = [
        s
        for s in jobs["crates-dry-run"]["steps"]
        if "publish-crates" in str(s.get("uses", ""))
    ][0]
    assert dry["with"]["dry-run"] == "true" and "registry-token" not in dry["with"]


# --- subpackages (i2mint/wads#220) ---------------------------------------------------


def _sub_pyproject(name="pkg-rust"):
    return {
        "project": {"name": name, "version": "0.1.0"},
        "build-system": {"build-backend": "maturin"},
        "tool": {"maturin": {"module-name": "pkg_rust._core"}},
    }


def _root_with(*entries):
    return {"tool": {"wads": {"ci": {"packages": list(entries)}}}}


def test_subpackages_none_by_default():
    from wads.subpackages import subpackage_configs

    assert subpackage_configs({}, read_pyproject=lambda d: _sub_pyproject()) == []


def test_subpackage_wheel_matrix_rows_carry_what_the_job_needs():
    from wads.subpackages import subpackage_configs

    (pkg,) = subpackage_configs(
        _root_with({"dir": "rust", "tag_prefix": "pkg-rust-v"}),
        read_pyproject=lambda d: _sub_pyproject(),
    )
    rows = pkg.wheel_matrix()
    assert [r["name"] for r in rows] == list(DFLT_NATIVE_TARGETS)
    assert {r["dir"] for r in rows} == {"rust"} and {r["package"] for r in rows} == {
        "pkg-rust"
    }
    assert rows[0]["smoke_import"] == "pkg_rust._core"


@pytest.mark.parametrize(
    "entry, message",
    [
        ({}, "dir must be"),
        ({"dir": "."}, "not the root"),
        ({"dir": "../x"}, "inside the repo"),
        ({"dir": "rust", "release": "weekly"}, "release must be"),
        ({"dir": "rust", "oops": 1}, "unknown key"),
        ({"dir": "rust", "tag_prefix": "a b"}, "bad tag_prefix"),
    ],
)
def test_subpackage_entry_errors_are_loud(entry, message):
    from wads.subpackages import subpackage_configs

    with pytest.raises(ValueError, match=message):
        subpackage_configs(_root_with(entry), read_pyproject=lambda d: _sub_pyproject())


def test_subpackage_must_be_native_and_unique():
    from wads.subpackages import subpackage_configs

    with pytest.raises(ValueError, match="no native path"):
        subpackage_configs(
            _root_with({"dir": "x"}),
            read_pyproject=lambda d: {"project": {"name": "p"}},
        )
    with pytest.raises(ValueError, match="duplicate"):
        subpackage_configs(
            _root_with(
                {"dir": "a", "tag_prefix": "t-"}, {"dir": "b", "tag_prefix": "t-"}
            ),
            read_pyproject=lambda d: _sub_pyproject(),
        )


def test_read_ci_config_exports_subpackages(tmp_path, monkeypatch):
    (tmp_path / "rust").mkdir()
    (tmp_path / "rust" / "pyproject.toml").write_text(
        '[project]\nname = "pkg-rust"\nversion = "0.1.0"\n'
        '[build-system]\nbuild-backend = "maturin"\n'
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nversion = "0.1.0"\n'
        '[[tool.wads.ci.packages]]\ndir = "rust"\ntag_prefix = "pkg-rust-v"\n'
    )
    out = tmp_path / "out.txt"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_ENV", str(tmp_path / "env.txt"))
    read_and_export_ci_config(str(tmp_path))
    line = next(l for l in out.read_text().splitlines() if l.startswith("subpackages="))
    assert json.loads(line.split("=", 1)[1]) == [
        {
            "name": "pkg-rust",
            "dir": "rust",
            "release": "on-change",
            "tag_prefix": "pkg-rust-v",
        }
    ]
    # the root is not native: the root native path stays off
    assert "native=false" in out.read_text()


def test_plan_subpackages_against_a_real_git_repo(tmp_path):
    """on-change: untagged releases; tagged and untouched does not; touched does."""
    from wads.scripts.plan_subpackages import plan

    def git(*a):
        subprocess.run(
            [
                "git",
                "-C",
                str(tmp_path),
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@t",
                *a,
            ],
            check=True,
            capture_output=True,
        )

    (tmp_path / "rust").mkdir()
    (tmp_path / "rust" / "pyproject.toml").write_text(
        '[project]\nname = "pkg-rust"\nversion = "0.1.0"\n[build-system]\nbuild-backend = "maturin"\n'
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nversion = "1.0.0"\n[[tool.wads.ci.packages]]\ndir = "rust"\ntag_prefix = "r-v"\n'
    )
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "one")
    releases, matrix = plan(tmp_path)
    assert [(r["package"], r["version"]) for r in releases] == [("pkg-rust", "0.1.0")]
    assert {row["version"] for row in matrix} == {"0.1.0"}
    git("tag", "r-v0.1.0")
    (tmp_path / "README.md").write_text("root-only change")
    git("add", ".")
    git("commit", "-qm", "two")
    assert plan(tmp_path) == ([], [])
    (tmp_path / "rust" / "lib.rs").write_text("// changed")
    git("add", ".")
    git("commit", "-qm", "three")
    releases, _ = plan(tmp_path)
    assert [r["version"] for r in releases] == ["0.1.1"]


@pytest.mark.parametrize(
    "broken, named",
    [
        ({"tool": {"wads": {"ci": {"build": {"native": "nope"}}}}}, "nope"),
        ({"tool": {"wads": "x"}}, "[tool.wads] must be a table"),
        ({"tool": {"wads": {"ci": {"build": "x"}}}}, "[tool.wads.ci.build] must be"),
        ({"tool": {"maturin": "x"}}, "[tool.maturin] must be a table"),
        ({"tool": {"maturin": {"manifest-path": 3}}}, "[tool.maturin].manifest-path"),
        ({"project": "x"}, "[project] must be a table"),
        ({"project": {"name": 3}}, "[project].name must be a string"),
    ],
)
def test_a_fault_in_a_subpackage_names_its_file(broken, named):
    from wads.subpackages import subpackage_configs

    good = {"project": {"name": "a", "version": "0.1.0"}, **MATURIN}
    root = {"tool": {"wads": {"ci": {"packages": [{"dir": "a"}, {"dir": "b"}]}}}}
    with pytest.raises(ValueError) as error:
        subpackage_configs(
            root, read_pyproject=lambda d: good if d == "a" else {**good, **broken}
        )
    assert "in b/pyproject.toml: " in str(error.value) and named in str(error.value)


def test_a_syntax_error_in_a_subpackage_names_its_file(tmp_path):
    from wads.scripts.plan_subpackages import plan

    _subpackages_repo(tmp_path, rust="0.1.0")
    (tmp_path / "rust" / "pyproject.toml").write_text("x = = 1")
    with pytest.raises(ValueError, match="in rust/pyproject.toml: "):
        plan(tmp_path)


def _subpackages_repo(path, **versions):
    """A repo with one subpackage ``pkg-<dir>`` per ``dir=version``, and no tag."""
    root = '[project]\nname = "pkg"\nversion = "1.0.0"\n'
    for dir_, version in versions.items():
        (path / dir_).mkdir()
        (path / dir_ / "pyproject.toml").write_text(
            f'[project]\nname = "pkg-{dir_}"\nversion = "{version}"\n'
            '[build-system]\nbuild-backend = "maturin"\n'
        )
        root += f'[[tool.wads.ci.packages]]\ndir = "{dir_}"\n'
    (path / "pyproject.toml").write_text(root)
    git = ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t"]
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "one"]):
        subprocess.run([*git, *args], check=True)
    return git


def test_only_a_change_a_person_made_since_the_tag_releases(tmp_path):
    """The tag is on the bump commit, so the files alone differ in each of these."""
    from wads.scripts.plan_subpackages import plan

    git = _subpackages_repo(tmp_path, rust="0.1.0")

    def run(*args):
        subprocess.run([*git, *args], check=True)

    def commit(subject, **files):
        for name, text in files.items():
            (tmp_path / name.replace("__", "/")).write_text(text)
        run("add", ".")
        run("commit", "-qm", subject)

    def versions():
        return [r["version"] for r in plan(tmp_path)[0]]

    # The root's release formatted a file of the subpackage, after its tag.
    run("tag", "pkg-rust-v0.1.0")
    commit(
        "**CI** Formatted code + Updated version to 1.0.1 [skip ci]", rust__a="x = 1"
    )
    commit("Say more", README="more")
    assert versions() == []
    # A person changed it: older than the tag of the next release, it is in that one.
    commit("Change it (#7)", rust__a="x = 2")
    assert versions() == ["0.1.1"]
    run("branch", "older")
    commit("Change it again", rust__a="x = 3")
    commit("**CI** pkg-rust version 0.1.1 [skip ci]", rust__bumped="0.1.1")
    run("tag", "pkg-rust-v0.1.1")
    run("checkout", "-q", "older")
    assert versions() == []
    # Merged before that bump was pushed, it has its files and none of its own.
    run("checkout", "-q", "-b", "before-the-bump", "pkg-rust-v0.1.1~1")
    commit("Say even more", README="even more")
    assert versions() == []
    # The same as a merge commit, of a branch cut before the change that was released.
    run("checkout", "-q", "-b", "docs", "pkg-rust-v0.1.0")
    commit("Say it elsewhere", DOCS="docs")
    run("checkout", "-q", "before-the-bump")
    run("merge", "-q", "--no-ff", "-m", "Merge pull request #9", "docs")
    assert versions() == []
    run("checkout", "-q", "-b", "pulled", "docs")
    run("merge", "-q", "--no-ff", "-m", "Merge branch 'main'", "pkg-rust-v0.1.1~1")
    assert versions() == []
    run("checkout", "-q", "before-the-bump")
    commit("**CI** Python version 3.13 [skip ci]", rust__a="x = 4")
    assert versions() == ["0.1.2"]
    # Changed, then changed back before any release: there is nothing to ship.
    run("tag", "pkg-rust-v0.1.2")
    commit("Change it", rust__a="x = 5")
    commit("Change it back", rust__a="x = 4")
    assert versions() == []


def test_a_merge_that_brings_old_files_back_releases_them(tmp_path):
    """Every commit it brings is older than the tag; only the merge is new."""
    from wads.scripts.plan_subpackages import plan

    git = _subpackages_repo(tmp_path, rust="0.1.0")

    def run(*args):
        subprocess.run([*git, *args], check=True, capture_output=True)

    run("branch", "undo")
    bad = tmp_path / "rust" / "a"
    bad.write_text("x = 1")
    run("add", ".")
    run("commit", "-qm", "A change that turns out bad")
    run("tag", "pkg-rust-v0.1.0")
    run("checkout", "-q", "-b", "main-again")
    run("checkout", "-q", "undo")
    run("commit", "-q", "--allow-empty", "-m", "Start again from here")
    run("checkout", "-q", "main-again")
    run("merge", "-q", "--no-commit", "-s", "ours", "undo")
    bad.unlink()
    run("add", ".")
    run("commit", "-qm", "Take the files of the other branch")
    assert [r["version"] for r in plan(tmp_path)[0]] == ["0.1.1"]


def test_when_git_cannot_say_a_subpackage_releases(tmp_path):
    from wads.scripts.plan_subpackages import changed_since

    _subpackages_repo(tmp_path, rust="0.1.0")
    assert changed_since(tmp_path, "no-such-tag", "rust")


def _refuse_a_stale_plan(tmp_path, *, releases):
    """What the step of ``sub-publish`` answers for ``pkg`` planned as 0.1.1."""
    job = _jobs(SUBPACKAGE_RELEASE)["sub-publish"]
    step = next(s for s in job["steps"] if s.get("name") == "Refuse a stale plan")
    output = tmp_path / "output"
    output.write_text("")
    env = dict(os.environ, PLANNED="0.1.1", PACKAGE="pkg", GITHUB_OUTPUT=str(output))
    env["RELEASES"] = json.dumps(releases)
    ran = subprocess.run(
        ["bash", "-e", "-c", step["run"]], env=env, capture_output=True, text=True
    )
    return ran.returncode, ran.stdout, output.read_text()


@pytest.mark.skipif(os.name == "nt", reason="the job runs on Linux")
def test_a_stale_plan_is_refused_and_one_already_released_is_not(tmp_path):
    this = {"package": "pkg", "version": "0.1.1"}
    assert _refuse_a_stale_plan(tmp_path, releases=[this]) == (0, "", "publish=true\n")
    code, said, output = _refuse_a_stale_plan(
        tmp_path, releases=[{**this, "version": "0.1.2"}]
    )
    assert code == 1 and output == ""
    # "Re-run all jobs" would release the root package a second time.
    assert "Re-run the job 'Plan subpackage releases'" in said
    code, said, output = _refuse_a_stale_plan(tmp_path, releases=[])
    assert (code, output) == (0, "") and "Nothing to publish" in said
    # The first plan stepped over a 0.1.0 that is on PyPI with no tag.
    below = {**this, "version": "0.1.0"}
    assert _refuse_a_stale_plan(tmp_path, releases=[below])[2] == "publish=true\n"
    # Numbers, not text; and what cannot be read is refused.
    for version in ("0.1.10", "0.1.x"):
        now = {**this, "version": version}
        code, _, output = _refuse_a_stale_plan(tmp_path, releases=[now])
        assert (code, output) == (1, ""), version


def test_nothing_is_published_unless_the_plan_still_holds():
    jobs = _jobs(SUBPACKAGE_RELEASE)
    assert jobs["sub-plan"]["name"] == "Plan subpackage releases"
    steps = jobs["sub-publish"]["steps"]
    names = [s.get("name") for s in steps]
    after = steps[names.index("Refuse a stale plan") + 1 :]
    condition = "steps.fresh.outputs.publish == 'true'"
    ungated = [s["name"] for s in after if s.get("if") != condition]
    assert ungated == ["Resolve PyPI token"]  # shared with the root's publish job


@bash_required
def test_a_wheel_is_built_with_the_version_of_the_other_manifests_too(tmp_path):
    """The binding crate's Cargo.toml: the sdist has it, so must the wheels."""
    build = yaml.safe_load(
        (ROOT / "actions" / "build-native-wheel" / "action.yml").read_text()
    )
    names = [s["name"] for s in build["runs"]["steps"]]
    sync = names.index("Sync the version into other manifests (not committed)")
    assert sync < names.index("Build the wheel")
    step = build["runs"]["steps"][sync]
    assert "version-sync != '[]'" in step["if"]
    # A member of a workspace, whose lockfile is at the workspace's root: `--locked`
    # refuses to build when the lockfile did not follow.
    (tmp_path / ".git").mkdir()
    member = tmp_path / "rust" / "py" / "Cargo.toml"
    member.parent.mkdir(parents=True)
    member.write_text('[package]\nname = "py-x"\nversion = "0.1.0"\n')
    lock = tmp_path / "rust" / "Cargo.lock"
    lock.write_text('[[package]]\nname = "py-x"\nversion = "0.1.0"\n')
    given = {"version": "0.2.0", "version-sync": '["rust/py/Cargo.toml"]'}
    env = {
        k: given[v.removeprefix("${{ inputs.").removesuffix(" }}")]
        for k, v in step["env"].items()
    }
    action = ROOT / "actions" / "build-native-wheel"
    subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        cwd=tmp_path,
        env={**os.environ, **env, "GITHUB_ACTION_PATH": str(action)},
        check=True,
    )
    assert '"0.2.0"' in member.read_text() and '"0.2.0"' in lock.read_text()
    jobs = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "native-release.yml").read_text()
    )["jobs"]
    given = next(
        s["with"]
        for s in jobs["native-wheels"]["steps"]
        if s.get("name") == "Build the wheel"
    )
    assert given["version-sync"] == "${{ fromJson(inputs.config).version-sync }}"


def test_the_first_plan_asks_for_the_tag_of_a_package_already_on_pypi(tmp_path):
    """i2mint/wads#256: a package that a hand-written workflow released until now."""
    from wads.scripts.plan_subpackages import plan

    git = _subpackages_repo(tmp_path, rust="0.1.0", other="0.1.0", tagged="0.1.0")
    subprocess.run([*git, "tag", "pkg-tagged-v0.1.0"], check=True)
    # `tagged` has a release to make; one refusal holds it back too
    (tmp_path / "tagged" / "lib.rs").write_text("// changed")
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-qm", "two"], check=True)
    asked = []

    def released(*versions):
        return lambda name: asked.append(name) or list(versions)

    with pytest.raises(ValueError) as refusal:
        plan(tmp_path, released_versions=released("0.1.0", "0.3.0", "0.4.0rc1"))
    first, second = str(refusal.value).splitlines()
    assert "git tag pkg-rust-v0.3.0 <commit>" in first and "Re-run failed jobs" in first
    assert "git tag pkg-other-v0.3.0 <commit>" in second
    assert asked == ["pkg-rust", "pkg-other", "pkg-tagged"]
    # new on PyPI, or raised by hand above what it has: released as committed
    for versions in ([], ["0.0.9"]):
        releases, _ = plan(tmp_path, released_versions=released(*versions))
        assert [r["version"] for r in releases] == ["0.1.0", "0.1.0", "0.1.1"]


def test_a_version_uploaded_and_never_tagged_is_stepped_over(tmp_path, capsys):
    """The upload went through, in part or whole; the version's commit or tag did not."""
    from wads.scripts.plan_subpackages import plan

    git = _subpackages_repo(tmp_path, rust="0.1.0", other="0.1.0")
    for name in ("rust", "other"):
        subprocess.run([*git, "tag", f"pkg-{name}-v0.1.0"], check=True)
        (tmp_path / name / "lib.rs").write_text("// changed")
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-qm", "two"], check=True)
    pypi = {"pkg-rust": ["0.1.0", "0.1.1", "0.3.0"], "pkg-other": ["0.1.0"]}
    releases, _ = plan(tmp_path, released_versions=pypi.get)
    versions = {r["package"]: r["version"] for r in releases}
    assert versions == {"pkg-rust": "0.1.2", "pkg-other": "0.1.1"}
    assert "pkg-rust 0.1.1 is on PyPI" in capsys.readouterr().err
    # the later plan of the run does not ask; its lower answer is not a stale plan
    assert {r["version"] for r in plan(tmp_path)[0]} == {"0.1.1"}
    # once released and tagged, nothing is left to do
    subprocess.run([*git, "tag", "pkg-rust-v0.1.2"], check=True)
    pypi["pkg-rust"].append("0.1.2")
    releases, _ = plan(tmp_path, released_versions=pypi.get)
    assert [r["package"] for r in releases] == ["pkg-other"]


def test_following_the_advice_lets_the_next_plan_through(tmp_path):
    from wads.scripts.plan_subpackages import plan

    git = _subpackages_repo(tmp_path, rust="0.1.0")
    subprocess.run([*git, "tag", "pkg-rust-v0.3.0", "HEAD"], check=True)
    assert plan(tmp_path, released_versions=lambda name: ["0.3.0"]) == ([], [])
    (tmp_path / "rust" / "lib.rs").write_text("// changed")
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-qm", "two"], check=True)
    releases, _ = plan(tmp_path, released_versions=lambda name: ["0.3.0"])
    assert [r["version"] for r in releases] == ["0.3.1"]


@bash_required
@pytest.mark.parametrize("flag, code", [("true", 1), ("false", 0)])
def test_only_the_first_plan_asks_pypi(tmp_path, flag, code):
    """The action's own shell line, on a package PyPI has (its answer is faked)."""
    repo = tmp_path / "with space"
    repo.mkdir()
    _subpackages_repo(repo, rust="0.1.0", other="0.1.0")
    action = yaml.safe_load((ROOT / "actions/plan-subpackages/action.yml").read_text())
    (step,) = action["runs"]["steps"]
    assert step["env"] == {
        "PROJECT_DIR": "${{ inputs.project-dir }}",
        "CHECK_FIRST_RELEASE": "${{ inputs.check-first-release }}",
    }
    assert action["inputs"]["check-first-release"]["default"] == "false"
    fake = tmp_path / "bin" / "python3"
    fake.parent.mkdir()
    fake.write_text(
        f"#!{sys.executable}\n"
        "import runpy, sys, io, json, urllib.request\n"
        "urllib.request.urlopen = lambda *a, **k: io.BytesIO("
        "json.dumps({'versions': ['0.1.0']}).encode())\n"
        "assert sys.argv[1] == '-I'\n"
        "sys.argv = sys.argv[2:]\n"
        "runpy.run_path(sys.argv[0], run_name='__main__')\n"
    )
    fake.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{fake.parent}{os.pathsep}{os.environ['PATH']}",
        "PROJECT_DIR": str(repo),
        "CHECK_FIRST_RELEASE": flag,
        "GITHUB_ACTION_PATH": str(ROOT / "actions" / "plan-subpackages"),
        "GITHUB_OUTPUT": str(tmp_path / "out"),
    }
    done = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", step["run"]],
        env=env,
        capture_output=True,
        text=True,
    )
    assert done.returncode == code, done.stderr
    for name in ("pkg-rust", "pkg-other"):
        error = f"::error::Subpackage plan failed: {name} 0.1.0"
        assert (error in done.stderr) == bool(code)
    first, again = (
        [s for s in steps if "plan-subpackages@" in str(s.get("uses"))]
        for steps in (
            _jobs(SUBPACKAGE_RELEASE)[job]["steps"]
            for job in ("sub-plan", "sub-publish")
        )
    )
    assert first[0]["with"] == {"check-first-release": "true"}
    assert again and "with" not in again[0]


def test_pypi_is_asked_for_the_versions(monkeypatch):
    from wads.scripts import plan_subpackages

    seen = []

    def answer(request, *, timeout):
        seen.append((request.full_url, request.get_header("Accept"), timeout > 0))
        return io.BytesIO(b'{"versions": ["0.1.0", "0.2.0"]}')

    monkeypatch.setattr(plan_subpackages.urllib.request, "urlopen", answer)
    assert plan_subpackages.pypi_versions("a b") == ["0.1.0", "0.2.0"]
    json_index = "application/vnd.pypi.simple.v1+json"
    assert seen == [("https://pypi.org/simple/a%20b/", json_index, True)]


@pytest.mark.parametrize(
    "answer, warns",
    [
        (urllib.error.HTTPError("u", 404, "Not Found", None, None), False),
        (urllib.error.HTTPError("u", 403, "Forbidden", None, None), True),
        (urllib.error.HTTPError("u", 503, "Unavailable", None, None), True),
        (urllib.error.URLError("no network"), True),
        (TimeoutError("slow"), True),
        (http.client.IncompleteRead(b""), True),
        (b"<html>", True),
        (b"[]", True),
        (b"{}", True),
        (b'{"versions": null}', True),
    ],
    ids=repr,
)
def test_a_pypi_that_does_not_answer_is_a_warning(monkeypatch, capsys, answer, warns):
    from wads.scripts import plan_subpackages

    def urlopen(*args, **kwargs):
        if isinstance(answer, bytes):
            return io.BytesIO(answer)
        raise answer

    monkeypatch.setattr(plan_subpackages.urllib.request, "urlopen", urlopen)
    assert plan_subpackages.pypi_versions("p") == []
    assert ("::warning::" in capsys.readouterr().err) == warns


def test_uv_ci_subpackage_jobs_are_gated_on_the_setup_output():
    uv_ci, jobs = _jobs(), _jobs(SUBPACKAGE_RELEASE)
    caller = uv_ci["subpackage-release"]
    listed = "needs.setup.outputs.subpackages"
    assert caller["if"] == uv_ci["native-release"]["if"].replace(
        "needs.setup.outputs.native == 'true'", f"{listed} != '[]' && {listed} != ''"
    )
    assert caller["needs"] == ["setup", "validation"]
    # the chain: plan -> wheels -> publish; the root jobs do not wait on any of it
    assert "sub-plan" in jobs["sub-wheels"]["needs"]
    assert {"sub-plan", "sub-wheels"} <= set(jobs["sub-publish"]["needs"])
    for name, job in uv_ci.items():
        assert "subpackage-release" not in job.get("needs", ()), name
    # the root's wheel collector (wheels-*) never picks up a subpackage's wheels
    assert "artifact-prefix: subwheels-" in SUBPACKAGE_RELEASE.read_text()


def test_sub_publish_shares_its_first_steps_and_its_token_with_publish():
    """Written out in each file (YAML anchors do not cross files), and kept equal."""
    shared = [
        s
        for s in _jobs(NATIVE_RELEASE)["publish-native"]["steps"]
        if s.get("name", s.get("uses"))
        in {
            "actions/checkout@v6",
            "Refuse a re-run of an old commit",
            "Set up uv",
            "Resolve PyPI token",
        }
    ]
    assert len(shared) == 4
    steps = _jobs(SUBPACKAGE_RELEASE)["sub-publish"]["steps"]
    assert steps[:3] == shared[:3] and shared[3] in steps


def test_sub_publish_is_idempotent_on_rerun():
    """A re-run after a partial release skips the files PyPI has and the tag already pushed (#252)."""
    text = SUBPACKAGE_RELEASE.read_text()
    sub = text[text.index("  sub-publish:") :]
    assert "check-url: https://pypi.org/simple/" in sub
    assert 'skip-existing: "true"' in sub


def test_subpackage_rust_checks_gate_the_wheels(tmp_path):
    """Each releasing subpackage's Rust checks run before its wheels are built (#251)."""
    jobs = _jobs(SUBPACKAGE_RELEASE)
    assert "sub-rust-checks" in jobs["sub-wheels"]["needs"]
    assert "sub-rust-checks" in jobs["sub-publish"]["needs"]
    uses = [s.get("uses", "") for s in jobs["sub-rust-checks"]["steps"]]
    assert any("actions/rust-checks@" in u for u in uses)


def test_subpackage_crates_jobs_run_before_its_pypi_publish():
    """A subpackage's publish_crates feed per-package crates jobs, before sub-publish (#256)."""
    jobs = _jobs(SUBPACKAGE_RELEASE)
    assert "sub-crates-dry-run" in jobs["sub-crates"]["needs"]
    assert "sub-rust-checks" in jobs["sub-crates"]["needs"]
    assert "sub-crates" in jobs["sub-publish"]["needs"]  # crates.io, then PyPI
    for name in ("sub-crates-dry-run", "sub-crates"):
        uses = [s.get("uses", "") for s in jobs[name]["steps"]]
        assert any("actions/publish-crates@" in u for u in uses)
        # a package without crates skips every step instead of skipping the job
        assert all(
            "matrix.crates" in s.get("if", "")
            for s in jobs[name]["steps"]
            if "uses" in s
        )
    # the root path's crates jobs stay out of the subpackage chain
    assert not {"sub-crates", "sub-crates-dry-run"} & set(
        _jobs()["native-release"]["needs"]
    )


def test_plan_carries_a_subpackages_crates(tmp_path):
    import subprocess

    from wads.scripts.plan_subpackages import plan

    def git(*a):
        subprocess.run(
            [
                "git",
                "-C",
                str(tmp_path),
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@t",
                *a,
            ],
            check=True,
            capture_output=True,
        )

    (tmp_path / "rust").mkdir()
    (tmp_path / "rust" / "pyproject.toml").write_text(
        '[project]\nname = "pkg-rust"\nversion = "0.1.0"\n'
        '[build-system]\nbuild-backend = "maturin"\n'
        '[tool.wads.ci.build.native]\npublish_crates = ["pkg-core"]\ncrates_dir = "ws"\n'
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\nversion = "1.0.0"\n'
        '[[tool.wads.ci.packages]]\ndir = "rust"\ntag_prefix = "r-v"\n'
    )
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "one")
    releases, _ = plan(tmp_path)
    assert releases[0]["crates"] == ["pkg-core"]
    assert releases[0]["crates_dir"] == "rust/ws"
