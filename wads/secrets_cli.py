"""``wads-secrets`` — manage the CI secrets/env vars of a wads-managed repo.

A secret becomes usable in CI through two layers (see :mod:`wads.ci_secrets`
for the model):

1. **pyproject** ``[tool.wads.ci.env]`` — declares the env var (and whether it
   is required), so the reusable workflow exports it into the job environment.
2. **transport** — the repo's ``ci.yml`` stub passes secrets to the reusable
   workflow. Named-transport stubs (the default for new stubs) list each
   secret explicitly, and every listed name must be in the wads
   superset; ``add`` inserts the line. Stubs on the opt-in JSON transport pass
   the whole secrets context as one ``WADS_CI_SECRETS_JSON`` secret, so *no
   per-secret stub edit is needed* there.

``wads-secrets add`` performs the needed edits in one step, and can also set
the secret's value on GitHub via ``gh`` — so a single command takes a secret
from "not configured" to "available in CI". For values that are **not
sensitive** (a test verbosity level, a feature flag), use ``--variable`` to
store them as a GitHub repository *variable* instead of a secret — declared
env vars fall back to repo variables automatically, and committed constants
can simply live in ``[tool.wads.ci.env].defaults``.

Examples::

    wads-secrets add OPENAI_API_KEY                 # var == secret name
    wads-secrets add HF_TOKEN HF_WRITE_TOKEN         # env var <- aliased secret
    wads-secrets add DB_URL --kind required          # fail CI if unset
    wads-secrets add COSMO_TEST_LEVEL --variable     # non-sensitive: repo var
    wads-secrets add OPENAI_API_KEY --no-github      # edit files only
    pass show openai | wads-secrets add OPENAI_API_KEY --value -   # value on stdin
    wads-secrets list                                # show configured env vars

Names are forced to ``UPPER_SNAKE`` and value-looking inputs are rejected, so
you can't accidentally commit a secret *value* as a name.
"""

import getpass
import os
import re
import subprocess
import sys
from pathlib import Path

from wads.ci_trigger import calls_uv_ci
from wads.ci_secrets import (
    DEFAULT_CI_SECRETS,
    JSON_TRANSPORT_SECRET,
    InvalidSecretName,
    normalize_secret_name,
)

_KINDS = {
    "required": "required_envvars",
    "test": "test_envvars",
    "extra": "extra_envvars",
}

# The JSON transport *line* in a stub's `secrets:` block (an actual YAML key,
# not a mention of the name in a comment).
_JSON_TRANSPORT_LINE_RE = re.compile(rf"(?m)^\s*{re.escape(JSON_TRANSPORT_SECRET)}\s*:")

# Secret values shorter than this trigger a log-mask-hazard warning on
# `wads-secrets add`: GitHub masks every occurrence of a secret's value in the
# logs of any job that receives it, and a short value (a digit, a level) is
# near-certain to collide with ordinary log text (issue #61).
_MASK_HAZARD_VALUE_LEN = 8

# `--value -` reads the value from stdin (the usual CLI convention).
_STDIN_VALUE = "-"


def _err(msg: str):
    print(f"error: {msg}", file=sys.stderr)


def _repo_from_git(path: str = ".") -> "str | None":
    """Return ``org/repo`` from the git ``origin`` remote of ``path``, or None.

    >>> _repo_from_git("/does/not/exist") is None
    True
    """
    try:
        url = subprocess.check_output(
            ["git", "-C", str(path), "remote", "get-url", "origin"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    # git@github.com:org/repo.git  or  https://github.com/org/repo(.git)
    m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?/?$", url)
    return m.group(1) if m else None


def _load_toml_doc(pyproject_path: Path):
    try:
        import tomlkit
    except ImportError:
        raise SystemExit(
            "wads-secrets needs `tomlkit` to edit pyproject.toml. "
            "Install it with `pip install tomlkit` or `pip install wads[create]`."
        )
    return tomlkit, tomlkit.parse(pyproject_path.read_text())


def _ci_env_table(tomlkit, doc):
    """Get-or-create the ``[tool.wads.ci.env]`` table in ``doc``."""
    tool = doc.setdefault("tool", tomlkit.table())
    wads = tool.setdefault("wads", tomlkit.table())
    ci = wads.setdefault("ci", tomlkit.table())
    env = ci.setdefault("env", tomlkit.table())
    return env


def _existing_bucket(env, var_name: str) -> "str | None":
    """Return the bucket name ('required_envvars'/...) where ``var_name`` already lives."""
    for bucket in _KINDS.values():
        if var_name in list(env.get(bucket, []) or []):
            return bucket
    return None


def add_env_var_to_pyproject(
    pyproject_path, var_name, secret_name, *, kind="extra", variable=False
):
    """Add ``var_name`` to ``[tool.wads.ci.env]``; record alias if names differ.

    With ``variable=True`` the name is also recorded in ``variables``, so stub
    rendering knows it is a repository variable that needs no secrets transport
    (#107). That record is added even when the var is already declared.

    Returns ``(changed, existing_bucket)``. If the var is already declared,
    the declaration is unchanged and this returns ``(False, <bucket>)``.
    """
    pyproject_path = Path(pyproject_path)
    bucket = _KINDS[kind]
    tomlkit, doc = _load_toml_doc(pyproject_path)
    env = _ci_env_table(tomlkit, doc)

    marked = False
    if env.get("variables") is not None and not isinstance(env["variables"], list):
        raise ValueError(
            f"{pyproject_path}: [tool.wads.ci.env].variables must be a list of "
            f"env-var names, got {env['variables']!r}"
        )
    if variable and var_name not in (env.get("variables") or []):
        if env.get("variables") is None:
            env["variables"] = tomlkit.array()
        env["variables"].append(var_name)
        marked = True

    already = _existing_bucket(env, var_name)
    if already:
        if marked:
            pyproject_path.write_text(tomlkit.dumps(doc))
        return False, already

    arr = env.get(bucket)
    if arr is None:
        arr = tomlkit.array()
        env[bucket] = arr
    arr.append(var_name)

    if secret_name != var_name:
        aliases = env.get("secret_aliases")
        if aliases is None:
            aliases = tomlkit.table()
            env["secret_aliases"] = aliases
        aliases[var_name] = secret_name

    pyproject_path.write_text(tomlkit.dumps(doc))
    return True, None


def stub_transport_mode(ci_file) -> "str | None":
    """Classify the repo's ``ci.yml``: ``'json'``, ``'named'``, ``'inline'``, or ``None``.

    ``'inline'`` means a workflow that does not call the reusable uv-ci (it
    reads repo secrets directly and has no transport layer; it reads a repo
    variable only for a name in ``[tool.wads.ci.env].variables``, once
    re-rendered with ``ci-to-uv``, #127). ``None`` means no ci.yml at all.
    """
    ci_file = Path(ci_file)
    if not ci_file.is_file():
        return None
    text = ci_file.read_text()
    if not calls_uv_ci(text):
        return "inline"
    return "json" if _JSON_TRANSPORT_LINE_RE.search(text) else "named"


def _stub_passes(ci_file, secret_name) -> bool:
    """Whether the ``ci.yml`` at *ci_file* passes ``secrets.<secret_name>``."""
    try:
        text = Path(ci_file).read_text()
    except OSError:
        return False
    return bool(re.search(rf"secrets\.{re.escape(secret_name)}\b", text))


def add_secret_to_stub(ci_file, secret_name):
    """Ensure the stub ``ci.yml`` passes ``secret_name`` to the reusable workflow.

    Returns ``(changed, reason)``. ``reason`` explains no-ops (JSON transport
    passes everything already, already present, not a stub, file missing).
    """
    ci_file = Path(ci_file)
    if not ci_file.is_file():
        return False, "no ci.yml found (skipped transport edit)"
    text = ci_file.read_text()
    if not calls_uv_ci(text):
        return False, (
            "ci.yml is not the wads reusable-workflow stub (inline workflow?); "
            "transport not edited. An inline copy gets its env when it is rendered: "
            "run `wads-migrate ci-to-uv` again"
        )
    if _JSON_TRANSPORT_LINE_RE.search(text):
        return False, (
            "stub uses the JSON transport — every repo secret is passed "
            "automatically; nothing to edit (GitHub may hold JSON-transport "
            "runs; `wads-migrate ci-to-stub` switches to named, i2mint/wads#101)"
        )
    if re.search(rf"secrets\.{re.escape(secret_name)}\b", text):
        return False, "already passed in ci.yml"

    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*)secrets:\s*$", line)
        if m:
            indent = m.group(1) + "  "
            newline = (
                "" if line.endswith("\n") else "\n"
            )  # ensure secrets: line terminated
            entry = f"{indent}{secret_name}: ${{{{ secrets.{secret_name} }}}}\n"
            lines[i] = line + newline
            lines.insert(i + 1, entry)
            ci_file.write_text("".join(lines))
            return True, "added to ci.yml transport"
    return False, "could not locate a `secrets:` block in ci.yml"


def _gh_available() -> bool:
    try:
        subprocess.check_output(["gh", "--version"], stderr=subprocess.DEVNULL)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def set_github_secret(repo, secret_name, value, *, variable=False) -> bool:
    """Set a secret (or, with ``variable=True``, a repo variable) via ``gh``.

    The value goes to ``gh`` on **stdin** (``gh {secret,variable} set`` reads
    the body from stdin when ``--body`` is absent), never in argv: an argv
    sits in the process table, readable by every local process with ``ps``,
    and ends up in any log that records the command (issue #190).
    """
    kind = "variable" if variable else "secret"
    try:
        subprocess.run(
            ["gh", kind, "set", secret_name, "--repo", repo],
            input=value.encode(),
            check=True,
            capture_output=True,
        )
        return True
    except subprocess.CalledProcessError as e:
        detail = (e.stderr or b"").decode(errors="replace").strip()
        if value:
            detail = detail.replace(value, "***")
        _err(f"gh {kind} set {secret_name} failed (exit {e.returncode}): {detail}")
        return False


def _read_value(name, stream=None) -> str:
    """Read ``name``'s value from ``stream`` (default ``sys.stdin``).

    On a terminal it prompts without echo (as ``gh`` does), so a pasted secret never
    shows on screen or in scrollback; from a pipe it reads everything and drops the
    trailing newline that ``echo``/``printf`` add.
    """
    stream = stream or sys.stdin
    if stream.isatty():
        return getpass.getpass(f"{name}: ", stream=sys.stderr)
    return stream.read().rstrip("\r\n")


def _cli_value(args):
    """The value ``add`` should push, from ``--value`` (``-`` = stdin), or ``None``.

    Raises ``ValueError`` when stdin was asked for and gave nothing (a failed upstream
    command in the pipe), before any file is edited.
    """
    if not args.github:
        return None  # nothing is sent, so neither read stdin nor warn
    if args.value == _STDIN_VALUE:
        value = _read_value(args.secret_name or args.var_name)
        if not value:
            raise ValueError("--value -: stdin gave no value; nothing was changed")
        return value
    if args.value is not None and not args.variable:
        print(
            "⚠ --value: a secret given on the command line is kept in shell "
            "history and visible in the process table; next time pipe it in "
            "with `--value -` or export it as the env var.",
            file=sys.stderr,
        )
    return args.value


def add(
    var_name,
    secret_name=None,
    *,
    repo=None,
    kind="extra",
    value=None,
    github=True,
    variable=False,
    pyproject="pyproject.toml",
    ci_file=".github/workflows/ci.yml",
):
    """Configure a CI value: declare it in pyproject, transport it, set its value.

    :param var_name: env-var name your code reads (forced to UPPER_SNAKE).
    :param secret_name: GitHub secret backing it (default: same as var_name).
    :param repo: ``org/repo`` to set the secret on (default: git origin here).
    :param kind: ``extra`` (default), ``test``, or ``required``.
    :param value: secret value to push to GitHub (default: ``$VAR_NAME`` in env).
        It reaches ``gh`` on stdin, never in argv (see :func:`set_github_secret`).
    :param github: also set the value on GitHub via ``gh`` (default True).
    :param variable: store as a repository *variable* instead of a secret —
        for non-sensitive values (a test verbosity level, a flag). Variables
        need no transport at all: the reusable workflow reads the caller's
        ``vars`` context directly and declared env vars fall back to it.
    """
    try:
        var_name = normalize_secret_name(var_name)
        secret_name = normalize_secret_name(secret_name) if secret_name else var_name
    except InvalidSecretName as e:
        _err(str(e))
        return 1
    if kind not in _KINDS:
        _err(f"--kind must be one of {sorted(_KINDS)}, got {kind!r}")
        return 1

    changed, existing = add_env_var_to_pyproject(
        pyproject, var_name, secret_name, kind=kind, variable=variable
    )
    # `add` configures three independent layers (pyproject declaration, ci.yml
    # transport, GitHub secret value). An already-present declaration must NOT
    # short-circuit the other two — the secret may still be unpassed in ci.yml
    # or unset on GitHub. So we report the pyproject state and keep going.
    if changed:
        print(f"✓ pyproject: added {var_name!r} to [tool.wads.ci.env].{_KINDS[kind]}")
        if secret_name != var_name:
            print(f"  ↳ aliased to secret {secret_name!r}")
    else:
        print(
            f"· pyproject: {var_name!r} already declared in "
            f"[tool.wads.ci.env].{existing}"
        )
        if existing != _KINDS[kind]:
            print(
                f"  (left in {existing}; requested --kind {kind} would put it in "
                f"{_KINDS[kind]} — move it by hand if that's intended)"
            )

    mode = stub_transport_mode(ci_file)
    if variable:
        # Repo variables reach the reusable workflow via the caller-resolved
        # `vars` context — no transport edit, no superset concern.
        if mode == "inline":
            print(
                "⚠ transport: this repo uses an inline workflow, which reads "
                "the vars context only once it is rendered from pyproject: "
                "re-render it (`wads-migrate ci-to-uv`) so it reads "
                f"${{{{ vars.{secret_name} }}}}, or migrate to the stub "
                "(`wads-migrate ci-to-stub`). Until then the variable does not "
                "reach its CI env."
            )
        else:
            print("· transport: repo variables need none (vars context)")
            if mode == "named" and _stub_passes(ci_file, secret_name):
                # Reclassified: the stub still passes it as a secret today, and
                # the next re-render (ci-to-stub, ci-on-demand, fleet-stub) drops
                # that line. Make sure the variable is set before then (#107).
                print(
                    f"⚠ {secret_name!r} is now recorded as a repository variable, "
                    f"but ci.yml still passes it as a secret; the next stub "
                    f"re-render drops that line. Set the repo variable (`gh "
                    f"variable set {secret_name}`) before re-rendering, or "
                    f"remove it from [tool.wads.ci.env].variables to keep it a "
                    f"secret."
                )
    elif mode == "named" and secret_name not in DEFAULT_CI_SECRETS:
        # A named-transport stub may only pass names in the wads superset —
        # anything else makes the workflow FAIL TO START (parse-time
        # startup_failure, issue #63). Refuse the edit that would cause it.
        print(
            f"⚠ transport: {secret_name!r} is not in the wads secret superset "
            f"(wads/ci_secrets.py), and this repo's stub passes secrets by "
            f"name — passing this one would make the workflow FAIL TO START, "
            f"so ci.yml was NOT edited (declared in pyproject only). Either "
            f"add the name to the superset in wads (additions are safe for "
            f"every stub) and re-run this once it is merged (or tagged, for a "
            f"pinned stub); or, "
            f"if the value is not sensitive, use `wads-secrets add {var_name} "
            f"--variable` instead; or regenerate the stub with the JSON "
            f"transport (`wads-migrate ci-to-stub --transport json`), which "
            f"passes every secret but whose runs GitHub may hold "
            f"(i2mint/wads#74, #101)."
        )
    else:
        stub_changed, reason = add_secret_to_stub(ci_file, secret_name)
        print(f"{'✓' if stub_changed else '·'} transport: {reason}")

    if github:
        _maybe_set_github_value(
            repo, secret_name, var_name, value, ci_file, variable=variable
        )
    return 0


def _warn_if_mask_hazard(value, var_name, ci_file, *, variable=False, secret_name=None):
    """Warn when a short SECRET value is about to be configured (issue #61).

    GitHub registers every secret value as a log mask in each job that
    receives it, so a short value garbles logs — and on inline workflows
    rendered before the issue-#61 template fix, it can blank the setup job's
    outputs and silently empty the test matrix. The remedy differs by CI
    shape: a stub reads repository variables through the reusable workflow;
    an inline workflow reads them once re-rendered from pyproject (#127).
    """
    if variable or not value or len(value) >= _MASK_HAZARD_VALUE_LEN:
        return
    # An aliased name keeps its alias, so the command must name both (#127 review).
    names = (
        f"{var_name} {secret_name}"
        if secret_name and secret_name != var_name
        else var_name
    )
    if stub_transport_mode(ci_file) == "inline":
        remedy = (
            f"prefer a repository variable, then re-render the inline "
            f"workflow so it reads it from the vars context:\n"
            f"    wads-secrets add {names} --variable && wads-migrate ci-to-uv "
            f"<ci.yml> -o <ci.yml>\n  (or a committed literal in "
            f"[tool.wads.ci.env].defaults)"
        )
    else:
        remedy = (
            f"prefer a repository variable:\n    wads-secrets add {names} --variable"
        )
    print(
        f"⚠ value: this is a short secret value ({len(value)} chars). GitHub "
        f"registers every secret value as a log mask in any job that "
        f"receives it, so a short value garbles logs (each occurrence "
        f"becomes ***) — and on inline workflows rendered before the "
        f"issue-#61 fix, it can blank the setup job's outputs and silently "
        f"empty the test matrix. If this value is not sensitive (a level, a "
        f"flag, a region), {remedy}"
    )


def _maybe_set_github_value(
    repo, secret_name, var_name, value, ci_file, *, variable=False
):
    kind = "variable" if variable else "secret"
    if value is None:
        value = os.environ.get(var_name) or os.environ.get(secret_name)
    # Warn as soon as we hold a hazardous value — even when `gh` is absent
    # and the user will run the `gh secret set` line by hand.
    _warn_if_mask_hazard(
        value, var_name, ci_file, variable=variable, secret_name=secret_name
    )
    if not _gh_available():
        print(
            f"· github: `gh` not found; set it manually:\n"
            f"    gh {kind} set {secret_name} --repo <org/repo>"
        )
        return
    repo = repo or _repo_from_git(
        Path(ci_file).resolve().parents[2] if Path(ci_file).is_file() else "."
    )
    if not repo:
        print(
            f"· github: could not detect repo (no git origin); set it manually:\n"
            f"    gh {kind} set {secret_name} --repo <org/repo>"
        )
        return
    if not value:
        print(
            f"· github: no value for {secret_name!r} (pass --value or export "
            f"${var_name}); set it later with:\n"
            f"    gh {kind} set {secret_name} --repo {repo}"
        )
        return
    if set_github_secret(repo, secret_name, value, variable=variable):
        print(f"✓ github: set {kind} {secret_name!r} on {repo}")


def list_(pyproject="pyproject.toml"):
    """List the env vars configured in ``[tool.wads.ci.env]``."""
    from wads.ci_config import CIConfig

    config = CIConfig.from_file(pyproject)
    aliases = config.env_secret_aliases
    buckets = {
        "required": config.env_vars_required,
        "test": config.env_vars_test,
        "extra": config.env_vars_extra,
    }
    any_var = False
    for kind, names in buckets.items():
        for name in names:
            any_var = True
            secret = aliases.get(name, name)
            suffix = f"  (secret: {secret})" if secret != name else ""
            print(f"  [{kind}] {name}{suffix}")
    if config.env_vars_defaults:
        for k, v in config.env_vars_defaults.items():
            print(f"  [default] {k} = {v}")
    if not any_var and not config.env_vars_defaults:
        print("No CI env vars configured in [tool.wads.ci.env].")
    return 0


def superset():
    """Print the wads secret superset (names a stub may pass)."""
    for name in DEFAULT_CI_SECRETS:
        print(name)
    return 0


def main(argv=None):
    """``wads-secrets`` CLI entry point (argparse-based)."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="wads-secrets",
        description="Manage the CI secrets / env vars of a wads-managed repo.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser(
        "add", help="declare a CI secret + pass it in ci.yml + set its value"
    )
    p_add.add_argument(
        "var_name", help="env-var name your code reads (forced UPPER_SNAKE)"
    )
    p_add.add_argument(
        "secret_name",
        nargs="?",
        default=None,
        help="GitHub secret backing it (default: same as VAR_NAME)",
    )
    p_add.add_argument(
        "--repo",
        default=None,
        help="org/repo to set the secret on (default: git origin)",
    )
    p_add.add_argument(
        "--kind",
        choices=sorted(_KINDS),
        default="extra",
        help="env-var bucket (default: extra)",
    )
    p_add.add_argument(
        "--value",
        default=None,
        help=(
            "value to push to GitHub; '-' reads it from stdin (default: "
            "$VAR_NAME). A literal value lands in shell history and the "
            "process table, so prefer '-' or the env var"
        ),
    )
    p_add.add_argument(
        "--no-github",
        dest="github",
        action="store_false",
        help="edit files only; don't call gh",
    )
    p_add.add_argument(
        "--variable",
        action="store_true",
        help=(
            "store as a repository VARIABLE instead of a secret — for "
            "non-sensitive values; needs no transport and no masking"
        ),
    )
    p_add.add_argument("--pyproject", default="pyproject.toml")
    p_add.add_argument("--ci-file", dest="ci_file", default=".github/workflows/ci.yml")

    p_list = sub.add_parser("list", help="list configured CI env vars")
    p_list.add_argument("--pyproject", default="pyproject.toml")

    sub.add_parser("superset", help="print the wads secret superset")

    args = parser.parse_args(argv)
    if args.command == "add":
        try:
            value = _cli_value(args)
        except ValueError as e:
            _err(str(e))
            return 1
        return add(
            args.var_name,
            args.secret_name,
            repo=args.repo,
            kind=args.kind,
            value=value,
            github=args.github,
            variable=args.variable,
            pyproject=args.pyproject,
            ci_file=args.ci_file,
        )
    if args.command == "list":
        return list_(pyproject=args.pyproject)
    if args.command == "superset":
        return superset()
    return 0


if __name__ == "__main__":
    sys.exit(main())
