"""Project setup utilities: name checking, GitHub operations, and orchestration.

This module provides the building blocks for AI-assisted project creation.
Each function is independently useful — they can be called from Python, CLI, or
a Claude skill.

Key capabilities:
- Check package name availability on PyPI and GitHub
- Manage name candidate files (pools of potential names)
- Create GitHub repositories via the gh CLI
- Orchestrate full project creation (repo → populate → commit/push)
"""

import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterable

from wads.pack import http_get_json, validate_package_name, PYPI_PACKAGE_JSON_URL
from wads.private_repo_ci import (
    AUTO,
    apply_way,
    check_way,
    way_for_owner,
    way_if_runner_ready,
    workflow_template,
)
from wads.toml_util import tomllib
from wads.user_dirs import (
    name_candidates_dir,
    read_user_preferences,
    write_user_preferences,
)


# ---------------------------------------------------------------------------
# Name availability checking
# ---------------------------------------------------------------------------

PYPI_PROJECT_URL = "https://pypi.org/project/{name}/"
GITHUB_REPO_URL = "https://github.com/{org}/{name}"
NPM_REGISTRY_URL = "https://registry.npmjs.org/{name}"
NPM_PACKAGE_URL = "https://www.npmjs.com/package/{name}"
NPM_TIMEOUT_SEC = 10


def is_available_on_pypi(name: str) -> bool:
    """Check if a package name is unclaimed on PyPI.

    Returns True if the name is available (no package exists with that name).

    >>> is_available_on_pypi("wads")  # doctest: +SKIP
    False
    >>> is_available_on_pypi("zzz_nonexistent_pkg_12345")  # doctest: +SKIP
    True
    """
    url = PYPI_PACKAGE_JSON_URL.format(package=name)
    try:
        result = http_get_json(url)
        # urllib path returns None on HTTPError (404) → available
        return result is None
    except ValueError as e:
        # requests path raises ValueError("response code was 404") → available
        if "404" in str(e):
            return True
        # Other status codes (500, etc.) → unknown, treat as unavailable
        return False
    except Exception:
        return False


def pypi_project_url(name: str) -> str:
    """Return the PyPI project page URL for a package name."""
    return PYPI_PROJECT_URL.format(name=name)


def github_repo_url(name: str, *, org: str | None = None) -> str:
    """Return the GitHub repository URL for org/name."""
    org = org or _resolve_org()
    return GITHUB_REPO_URL.format(org=org, name=name)


def is_available_on_github(name: str, *, org: str | None = None) -> bool:
    """Check if a repository name is available on GitHub.

    Requires the ``gh`` CLI to be installed and authenticated.
    Returns True if no repo exists at org/name.
    """
    org = org or _resolve_org()
    _require_gh()
    result = subprocess.run(
        ["gh", "repo", "view", f"{org}/{name}"],
        capture_output=True,
    )
    return result.returncode != 0


def is_available_on_npm(name: str, *, timeout: float = NPM_TIMEOUT_SEC) -> bool | None:
    """Check if a package name is unclaimed on the npm registry (HTTP 404 = free).

    Returns None when the registry could not give a definite answer.

    >>> is_available_on_npm("zzz-nonexistent-pkg-12345")  # doctest: +SKIP
    True
    """
    url = NPM_REGISTRY_URL.format(name=name)
    try:
        with urllib.request.urlopen(url, timeout=timeout):
            return False
    except urllib.error.HTTPError as e:
        return True if e.code == 404 else None
    except Exception:
        return None


def check_name_availability(
    name: str,
    *,
    org: str | None = None,
    npm: bool = False,
    github: bool = False,
) -> dict:
    """Check a package name's validity and availability on PyPI (and optionally npm, GitHub).

    PyPI is always checked. Pass ``npm=True`` when the project also publishes to npm.
    GitHub is checked only with ``github=True`` (explicit user request): GitHub
    calls are rate limited, and PyPI/npm are what decide a package name.

    Returns a dict with keys:
        name, valid_pep508, pypi_available, pypi_url,
        npm_available, npm_url, github_available, github_url
    (keys of checks that were not run are None)

    >>> result = check_name_availability("wads")  # doctest: +SKIP
    >>> result["valid_pep508"]  # doctest: +SKIP
    True
    """
    valid = validate_package_name(name, raise_error=False)

    pypi_avail = is_available_on_pypi(name) if valid else None
    pypi_url = pypi_project_url(name) if not pypi_avail and valid else None

    npm_avail = is_available_on_npm(name) if valid and npm else None
    npm_url = NPM_PACKAGE_URL.format(name=name) if npm_avail is False else None

    github_avail = gh_url = None
    if valid and github:
        try:
            github_avail = is_available_on_github(name, org=org)
            gh_url = None if github_avail else github_repo_url(name, org=org)
        except EnvironmentError:
            pass

    return {
        "name": name,
        "valid_pep508": valid,
        "pypi_available": pypi_avail,
        "pypi_url": pypi_url,
        "npm_available": npm_avail,
        "npm_url": npm_url,
        "github_available": github_avail,
        "github_url": gh_url,
    }


def check_names(
    names: Iterable[str], *, org: str | None = None, **kwargs
) -> list[dict]:
    """Check multiple names for availability (kwargs: ``npm``, ``github``, see
    `check_name_availability`). Returns a list of result dicts."""
    return [check_name_availability(name, org=org, **kwargs) for name in names]


# ---------------------------------------------------------------------------
# Name candidate files
# ---------------------------------------------------------------------------


def list_name_candidate_files() -> list[Path]:
    """List all name candidate files in the name_candidates directory.

    Name candidate files are plain text files (one name per line).
    Lines starting with # are comments; blank lines are ignored.
    """
    d = name_candidates_dir()
    if not d.exists():
        return []
    return sorted(p for p in d.iterdir() if p.is_file() and not p.name.startswith("."))


def load_name_candidates(filepath: Path | None = None) -> list[str]:
    """Load name candidates from a file or all files in the name_candidates directory.

    Args:
        filepath: Specific file to load from. If None, loads from all files
            in the name_candidates directory.

    Returns:
        List of candidate names (deduplicated, preserving order).
    """
    if filepath is not None:
        return _parse_name_file(Path(filepath))

    seen = set()
    names = []
    for f in list_name_candidate_files():
        for name in _parse_name_file(f):
            if name not in seen:
                seen.add(name)
                names.append(name)
    return names


def _parse_name_file(path: Path) -> list[str]:
    """Parse a name candidate file: one name per line, # comments, blank lines."""
    names = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            names.append(line)
    return names


# ---------------------------------------------------------------------------
# GitHub operations
# ---------------------------------------------------------------------------


def detect_github_username() -> str | None:
    """Detect the current GitHub username.

    Tries ``gh auth status`` first, then falls back to ``git config user.name``.
    Returns None if detection fails.
    """
    # Try gh CLI first
    if shutil.which("gh"):
        try:
            result = subprocess.run(
                ["gh", "auth", "status"],
                capture_output=True,
                text=True,
            )
            output = result.stdout + result.stderr
            # Look for "Logged in to github.com account <username>"
            match = re.search(r"Logged in to github\.com account (\S+)", output)
            if not match:
                # Alternative format: "account <username>"
                match = re.search(r"account\s+(\S+)", output)
            if match:
                return match.group(1).strip("()")
        except Exception:
            pass

    # Fall back to git config
    try:
        result = subprocess.run(
            ["git", "config", "--global", "user.name"],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    except Exception:
        pass

    return None


def _resolve_org(org: str | None = None) -> str:
    """Resolve the GitHub org/username to use.

    Priority: explicit arg > user preferences > detected username.
    """
    if org:
        return org
    prefs = read_user_preferences()
    if prefs.get("default_org"):
        return prefs["default_org"]
    username = prefs.get("github_username") or detect_github_username()
    if username:
        return username
    raise EnvironmentError(
        "Could not determine GitHub org/username. "
        "Set it via user preferences or ensure `gh` CLI is authenticated."
    )


def repo_exists(name: str, *, org: str | None = None) -> bool:
    """Check if a GitHub repository exists at org/name."""
    return not is_available_on_github(name, org=org)


def create_github_repo(
    name: str,
    *,
    org: str | None = None,
    description: str = "",
    public: bool = False,
    clone: bool = True,
    clone_dir: str | None = None,
) -> str:
    """Create a GitHub repository via the ``gh`` CLI.

    Args:
        name: Repository name.
        org: GitHub org or username. Detected if not provided.
        description: Repository description.
        public: If True, create a public repo. If False (the default), private: a first
            push is a publication, so a repository starts private and is made public
            after a review of its whole history (see :func:`setup_project`).
        clone: If True, clone the repo after creation.
        clone_dir: Directory to clone into. Defaults to current dir.

    Returns:
        The local path to the cloned/created repository.

    Raises:
        EnvironmentError: If ``gh`` CLI is not available.
        subprocess.CalledProcessError: If repo creation fails.
    """
    _require_gh()
    org = org or _resolve_org()
    full_name = f"{org}/{name}"
    visibility = "--public" if public else "--private"

    cmd = ["gh", "repo", "create", full_name, visibility]
    if description:
        cmd.extend(["--description", description])
    if clone:
        cmd.append("--clone")

    cwd = clone_dir or os.getcwd()
    subprocess.run(cmd, check=True, cwd=cwd)

    return os.path.join(cwd, name)


# ---------------------------------------------------------------------------
# PyPI publish secret
# ---------------------------------------------------------------------------

PYPI_SECRET_NAME = "PYPI_PASSWORD"


GH_TIMEOUT_SEC = 60


def _gh_api_lines(endpoint: str, jq: str) -> list[str] | None:
    """Lines printed by ``gh api <endpoint> --jq <jq>``; None if the call failed.

    Used for names and types only, never secret values. A failure is "unknown",
    never "empty": callers must not read it as proof that something is absent.
    """
    try:
        out = subprocess.run(
            ["gh", "api", endpoint, "--jq", jq],
            check=True,
            capture_output=True,
            text=True,
            timeout=GH_TIMEOUT_SEC,
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return None
    return out.split()


def _visible_secret_names(repo: str) -> set[str] | None:
    """Names of the Actions secrets ``repo``'s workflows can see; None if unsure.

    Repo-level secrets, plus (for an org-owned repo) the org secrets visible *to
    this repo* (an org secret limited to other repos does not count). Asks about
    the repo, not the org, so it works for ordinary org members, who get a 403
    from ``gh secret list --org``.
    """
    names = _gh_api_lines(f"repos/{repo}/actions/secrets", ".secrets[].name")
    owner_type = _gh_api_lines(f"repos/{repo}", ".owner.type")
    if names is None or not owner_type:
        return None
    present = set(names)
    if owner_type[0] != "User":
        shared = _gh_api_lines(
            f"repos/{repo}/actions/organization-secrets", ".secrets[].name"
        )
        if shared is None:
            return None
        present |= set(shared)
    return present


def ensure_pypi_secret(
    repo: str,
    *,
    pyproject: str | Path,
    environ=None,
    pypirc=None,
    secret_name: str = PYPI_SECRET_NAME,
) -> dict:
    """Give ``repo`` a ``PYPI_PASSWORD`` Actions secret when its CI will need one.

    Org repos usually inherit an org secret; personal ones do not, and the first
    merge's publish job then fails with "Required CI values are missing" (#205).
    The secret is set only if ``[tool.wads.ci.publish].enabled`` is true in
    ``pyproject`` and the repo cannot already see one (its own, or an org secret
    shared with it). If that cannot be established, nothing is set: a repo-level
    copy would shadow an org secret. The token comes from
    :func:`wads.ci_local.resolve_pypi_token` (``$PYPI_PASSWORD``,
    ``$UV_PUBLISH_TOKEN``, then ``~/.pypirc`` ``[pypi]``) and reaches ``gh`` on
    stdin via :func:`wads.secrets_cli.set_github_secret`. It is never returned,
    printed or put in a message.

    Returns ``{"status": ..., "message": ...}``; ``status`` is one of ``set``,
    ``already_present``, ``publish_disabled``, ``no_token``, ``no_pyproject``,
    ``unknown``, ``failed``. ``message`` is a one-line account (the remedy, when
    not ``set``).
    """
    from wads.ci_config import CIConfig
    from wads.ci_local import resolve_pypi_token
    from wads.secrets_cli import set_github_secret

    remedy = f"set it with: wads-secrets add {secret_name}"
    try:
        publish_enabled = CIConfig.from_file(pyproject).publish_enabled
    except Exception:  # unreadable or malformed pyproject, whatever the parser raises
        return {
            "status": "no_pyproject",
            "message": f"no usable pyproject.toml; {remedy}",
        }
    if not publish_enabled:
        return {
            "status": "publish_disabled",
            "message": "publishing is disabled in pyproject.toml",
        }

    present = _visible_secret_names(repo)
    if present is None:
        return {
            "status": "unknown",
            "message": (
                f"could not tell whether {repo} already has {secret_name} "
                f"(gh api failed); not setting it. {remedy}"
            ),
        }
    if secret_name.upper() in {n.upper() for n in present}:
        return {
            "status": "already_present",
            "message": f"{secret_name} already available to {repo}",
        }

    token, source = resolve_pypi_token(environ=environ, pypirc=pypirc)
    if not token:
        return {
            "status": "no_token",
            "message": (
                f"{secret_name} is not set on {repo} and no PyPI token was found "
                f"(${secret_name}, $UV_PUBLISH_TOKEN, ~/.pypirc [pypi]); the first "
                f"publish will fail. {remedy}"
            ),
        }
    try:
        ok = set_github_secret(repo, secret_name, token)
    except Exception:  # e.g. gh vanished; the message could carry the value
        ok = False
    if not ok:
        return {
            "status": "failed",
            "message": f"gh could not set {secret_name} on {repo}; {remedy}",
        }
    where = source.replace(str(Path.home()), "~")
    return {"status": "set", "message": f"set {secret_name} on {repo} from {where}"}


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------


OFF_WHILE_PRIVATE = (
    "enabled = false  # private repository: set true when you make it public"
)


def disable_publishing(pyproject: str) -> bool:
    """Set ``enabled = false`` in ``[tool.wads.ci.publish]`` of *pyproject*, keeping its comments.

    Returns True when the file now says so (also when it already did), False when there is
    no such file or section/key to edit. An org-level ``PYPI_PASSWORD`` secret is visible
    to a new repo, so not setting the secret alone does not stop the first push publishing
    (i2mint/wads#288).

    >>> import tempfile, os
    >>> d = tempfile.mkdtemp(); p = os.path.join(d, 'pyproject.toml')
    >>> _ = open(p, 'w').write('[tool.wads.ci.publish]\\n# c\\nenabled = true\\nx = 1\\n')
    >>> disable_publishing(p), open(p).read().splitlines()[2]
    (True, 'enabled = false  # private repository: set true when you make it public')
    """
    return _switch_off(pyproject, "tool.wads.ci.publish")


def disable_docs(pyproject: str) -> bool:
    """Set ``enabled = false`` in ``[tool.wads.ci.docs]`` of *pyproject*, as
    :func:`disable_publishing` does for the releases: a GitHub Pages site is public even
    when its repository is not (i2mint/wads#338).
    """
    return _switch_off(pyproject, "tool.wads.ci.docs")


def _switch_off(pyproject: str, table: str) -> bool:
    """``enabled = false`` in ``[table]`` of *pyproject*; True when the file now says so."""
    import re

    try:
        with open(pyproject, encoding="utf-8", newline="") as f:
            text = f.read()
    except OSError:
        return False
    section = re.search(
        rf"^\[{re.escape(table)}\][ \t]*(#[^\r\n]*)?(?=\r?$)", text, re.MULTILINE
    )
    if not section:
        return False
    nxt = re.search(r"^\[", text[section.end() :], re.MULTILINE)
    end = section.end() + nxt.start() if nxt else len(text)
    body = text[section.end() : end]
    already = re.search(r"^[ \t]*enabled\s*=\s*false\b", body, re.MULTILINE)
    new_body, n = re.subn(
        r"^[ \t]*enabled\s*=\s*true\b[^\r\n]*",
        OFF_WHILE_PRIVATE,
        body,
        count=1,
        flags=re.MULTILINE,
    )
    if already:
        new_body = body
    elif not n:
        if re.search(r"^[ \t]*enabled\s*=", body, re.MULTILINE):
            return False  # neither true nor false: not for this function to settle
        eol = "\r\n" if "\r\n" in text else "\n"
        new_body = f"{eol}{OFF_WHILE_PRIVATE}" + body
    new_text = text[: section.end()] + new_body + text[end:]
    try:
        settings = tomllib.loads(new_text)
        for key in table.split("."):
            settings = settings[key]
    except (ValueError, LookupError, TypeError):
        return False  # written in a way this does not know: leave it as it is
    if settings.get("enabled") is not False:
        return False
    with open(pyproject, "w", encoding="utf-8", newline="") as f:
        f.write(new_text)
    return True


def setup_project(
    name: str,
    *,
    description: str = "",
    org: str | None = None,
    author: str | None = None,
    license: str = "mit",
    root_url: str | None = None,
    proj_rootdir: str | None = None,
    create_repo: bool = True,
    populate: bool = True,
    create_devdocs: bool = False,
    setup_opsward: bool = False,
    set_pypi_secret: bool = True,
    public: bool = False,
    private_repo_ci: str | None = None,
    verbose: bool = True,
) -> dict:
    """Orchestrate full project creation.

    Steps (each independently skippable via keyword args):
    1. Validate name
    2. Create GitHub repo (if create_repo)
    3. Populate project files (if populate)
    4. Create misc/docs/ (if create_devdocs)
    5. Run opsward generate (if setup_opsward and opsward is available)
    6. Set the ``PYPI_PASSWORD`` Actions secret (if this call created a *public* repo, and
       populate and set_pypi_secret, and publishing is enabled, and the repo cannot
       already see one; a pre-existing repo is left alone); see
       :func:`ensure_pypi_secret`. If no token is found, a warning with the
       one-line remedy is returned and printed; project creation still succeeds.

    ``public`` says whether the repository is created public. The default is private:
    a repository's first push is a publication (force-pushed commits stay fetchable by
    SHA, and PR refs keep theirs), so review the whole history first, then make it public
    with ``gh repo edit OWNER/NAME --visibility public --accept-visibility-change-consequences``.
    (Before issue #283 every repository created here was public.)

    ``private_repo_ci`` says how CI runs in a repository this call creates private:
    ``"auto"`` (every push and pull request), ``"on-demand"`` or ``"runner:LABEL"``. Not
    given, the user's ``[new_private_repo_ci]`` preferences answer for the owner, and
    without them it is ``"auto"``; see :mod:`wads.private_repo_ci`. A runner from the
    preferences is first put to the ``private_repo_ci_runner_check`` command, if one is
    named there.

    Returns a summary dict with keys: path, steps_completed, warnings (a repository created
    private is noted there as ``repo_private:OWNER/NAME``).
    """
    from wads.populate import populate_pkg_dir

    log = print if verbose else lambda *a, **kw: None
    steps = []
    warnings = []

    # 1. Validate name
    validate_package_name(name)
    steps.append("name_validated")
    log(f"Name '{name}' is valid (PEP 508)")

    # Resolve org and paths
    resolved_org = org or _resolve_org()
    if root_url is None:
        root_url = f"https://github.com/{resolved_org}"
    pkg_dir = proj_rootdir or os.path.join(os.getcwd(), name)
    # A mistyped way stops here, before anything is created.
    asked_for_ci = private_repo_ci is not None
    ci_preferences = {}
    if asked_for_ci:
        check_way(private_repo_ci)
    elif create_repo and populate and not public:
        ci_preferences = read_user_preferences()
        private_repo_ci = way_for_owner(resolved_org, ci_preferences)
    else:
        private_repo_ci = AUTO

    # 2. Create GitHub repo
    repo_created = False
    if create_repo:
        if repo_exists(name, org=resolved_org):
            log(f"Repository {resolved_org}/{name} already exists, skipping creation")
            warnings.append(f"repo_already_exists:{resolved_org}/{name}")
        else:
            log(f"Creating GitHub repository: {resolved_org}/{name}")
            create_github_repo(
                name,
                org=resolved_org,
                description=description,
                public=public,
                clone=True,
                clone_dir=os.path.dirname(pkg_dir) or os.getcwd(),
            )
            steps.append("repo_created")
            repo_created = True
            log(f"Repository created at {github_repo_url(name, org=resolved_org)}")
            if not public:
                warnings.append(f"repo_private:{resolved_org}/{name}")
                log(
                    "It is private. To publish it after reviewing its history: "
                    f"gh repo edit {resolved_org}/{name} --visibility public "
                    "--accept-visibility-change-consequences"
                )

    # A runner from the preferences is used only if the user's check confirms it.
    if repo_created and populate and ci_preferences:
        private_repo_ci, not_ready = way_if_runner_ready(
            private_repo_ci,
            repo=f"{resolved_org}/{name}",
            preferences=ci_preferences,
        )
        if not_ready:
            warnings.append("private_repo_ci_runner_not_ready")
            log(not_ready)

    # Ensure local dir exists
    os.makedirs(pkg_dir, exist_ok=True)

    # 3. Populate project files
    if populate:
        log(f"Populating project files in {pkg_dir}")

        # Merge author from preferences if not provided
        if author is None:
            prefs = read_user_preferences()
            author = prefs.get("default_author")

        populate_pkg_dir(
            pkg_dir,
            description=description
            or "There is a bit of an air of mystery around this project...",
            root_url=root_url,
            author=author,
            license=license,
            ci_tpl_path=(
                workflow_template(private_repo_ci)
                if repo_created and not public
                else None
            ),
        )
        steps.append("populated")

    # 4. Create dev docs
    if create_devdocs:
        created = create_misc_docs(pkg_dir)
        steps.append("devdocs_created")
        log(f"Created dev docs: {', '.join(os.path.basename(p) for p in created)}")

    # 5. Set up opsward
    if setup_opsward:
        if setup_opsward_for_project(pkg_dir):
            steps.append("opsward_configured")
            log("Opsward AI agent setup configured")
        else:
            warnings.append("opsward_not_available")
            log("Opsward not available — skipping AI agent setup")

    # 6. PyPI publish secret (personal repos do not inherit an org secret)
    if repo_created and populate and not public:
        # The first push of a private repo must not publish (i2mint/wads#288): an org-level
        # PYPI_PASSWORD may be visible to it, so publishing is switched off in pyproject too.
        if disable_publishing(os.path.join(pkg_dir, "pyproject.toml")):
            steps.append("publishing_disabled_private")
            log(
                "[tool.wads.ci.publish] enabled = false (the repository is private). "
                "When you make it public: set enabled = true and `wads-secrets add PYPI_PASSWORD`."
            )
        else:
            warnings.append("publishing_not_disabled_private")
            log(
                "WARNING: could not set [tool.wads.ci.publish] enabled = false in "
                "pyproject.toml; set it by hand before pushing, or a later push may publish."
            )
        if disable_docs(os.path.join(pkg_dir, "pyproject.toml")):
            steps.append("docs_site_disabled_private")
            log(
                "[tool.wads.ci.docs] enabled = false: a GitHub Pages site is public even "
                "when its repository is private. When you make it public: set enabled = true."
            )
        else:
            warnings.append("docs_site_not_disabled_private")
            log(
                "Note: could not set [tool.wads.ci.docs] enabled = false in pyproject.toml. "
                "CI publishes no docs site of a private repository unless public_site = true."
            )
        if set_pypi_secret:
            warnings.append("pypi_secret_skipped_private")
        ci = apply_way(private_repo_ci, repo=f"{resolved_org}/{name}", pkg_dir=pkg_dir)
        if ci["step"]:
            steps.append(ci["step"])
        if ci["warning"]:
            warnings.append(ci["warning"])
        if ci["message"]:
            log(ci["message"])
    elif repo_created and set_pypi_secret and populate:
        outcome = ensure_pypi_secret(
            f"{resolved_org}/{name}", pyproject=os.path.join(pkg_dir, "pyproject.toml")
        )
        log(f"PyPI secret: {outcome['message']}")
        if outcome["status"] == "set":
            steps.append("pypi_secret_set")
        elif outcome["status"] in ("no_token", "failed", "no_pyproject", "unknown"):
            warnings.append(f"pypi_secret_{outcome['status']}")

    if asked_for_ci and (public or not (repo_created and populate)):
        warnings.append("private_repo_ci_ignored")
        log(
            f"private_repo_ci={private_repo_ci!r} was ignored: it is for a repository "
            "this call creates private and populates."
        )

    return {
        "path": pkg_dir,
        "steps_completed": steps,
        "warnings": warnings,
    }


def create_misc_docs(
    pkg_dir: str,
    *,
    sections: list[str] | None = None,
) -> list[str]:
    """Create misc/docs/ directory with template markdown files.

    Args:
        pkg_dir: Project root directory.
        sections: List of section names to create. Defaults to
            ["research", "design", "roadmap"].

    Returns:
        List of created file paths.
    """
    if sections is None:
        sections = ["research", "design", "roadmap"]

    docs_dir = os.path.join(pkg_dir, "misc", "docs")
    os.makedirs(docs_dir, exist_ok=True)

    created = []
    for section in sections:
        filepath = os.path.join(docs_dir, f"{section}.md")
        if not os.path.exists(filepath):
            with open(filepath, "w") as f:
                title = section.replace("_", " ").title()
                f.write(f"# {title}\n\n")
                f.write(f"TODO: Add {section} notes here.\n")
            created.append(filepath)

    return created


def setup_opsward_for_project(pkg_dir: str) -> bool:
    """Set up AI agent configuration using opsward, if available.

    Returns True if opsward ran successfully, False if not available.
    """
    # Try Python import first
    try:
        import importlib

        opsward = importlib.import_module("opsward")
        # Use opsward's generate functionality if available
        if hasattr(opsward, "generate"):
            opsward.generate(pkg_dir, write=True)
            return True
    except ImportError:
        pass

    # Fall back to CLI
    if shutil.which("opsward"):
        try:
            subprocess.run(
                ["opsward", "generate", pkg_dir, "--write"],
                check=True,
                capture_output=True,
            )
            return True
        except subprocess.CalledProcessError:
            pass

    return False


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _require_gh():
    """Raise informative error if gh CLI is not installed."""
    if not shutil.which("gh"):
        raise EnvironmentError(
            "The GitHub CLI (gh) is required but not installed.\n"
            "Install it from: https://cli.github.com/\n"
            "  macOS: brew install gh\n"
            "  Linux: https://github.com/cli/cli/blob/trunk/docs/install_linux.md\n"
            "  Windows: winget install --id GitHub.cli\n"
            "After installing, run: gh auth login"
        )
