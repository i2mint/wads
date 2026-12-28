---
name: setup-py-project
description: Use when the user wants to create a new Python project/package, name a project, set up a GitHub repo, or bootstrap a project from scratch. Triggers on requests like "help me set up a project", "create a package", "I need a name for...", "new repo for...".
argument-hint: "[project-name-or-description]"
---

# AI-Assisted Python Project Setup

You are helping the user create a new Python project from scratch (or partially). Use the `wads` package tools to do the heavy lifting. Always confirm before taking irreversible actions (repo creation, git push).

## Quick Reference: Key Functions

All functions are in `wads.project_setup` and `wads.user_dirs`:

```python
# Name checking
from wads.project_setup import check_name_availability, check_names, is_available_on_pypi, is_available_on_npm

# Name candidate pools
from wads.project_setup import list_name_candidate_files, load_name_candidates

# GitHub operations
from wads.project_setup import detect_github_username, create_github_repo, repo_exists

# Full orchestration
from wads.project_setup import setup_project, create_misc_docs, setup_opsward_for_project

# User preferences
from wads.user_dirs import read_user_preferences, write_user_preferences, name_candidates_dir, config_dir
```

## Conversation Flow

### 1. Understand what the user wants

**First, is a new package warranted?** Before naming or creating anything, check whether one of the user's existing packages could host this (a new module or function), or whether a light, permissively licensed library already does it. If the agent setup provides a new-package gate (for example a `pkg-gate` agent), run it first and continue only on its "build new" verdict.

Determine the scope. The user may want:
- **Full setup**: Name → repo → files → commit/push (guide them through everything)
- **Just naming help**: Check availability, suggest names
- **Just populate**: An existing repo needs project files
- **Just create a repo**: Name and description are ready

### 2. Gather project information

**Always needed**: name (or help choosing one), short description.
**Detect automatically**: GitHub username/org, author name, license.
**Ask only if relevant**: org (if different from personal), license (if not MIT), extra dependencies.

Run this early to detect defaults:
```bash
python -c "
from wads.user_dirs import read_user_preferences
from wads.project_setup import detect_github_username
prefs = read_user_preferences()
username = detect_github_username()
print(f'Preferences: {prefs}')
print(f'GitHub username: {username}')
"
```

### 3. Name assistance protocol

If the user needs help with a name:

**Step A — Check name candidate pools:**
```bash
python -c "
from wads.project_setup import list_name_candidate_files, load_name_candidates
files = list_name_candidate_files()
if files:
    print('Available name pools:')
    for f in files:
        names = load_name_candidates(f)
        print(f'  {f.name}: {len(names)} names')
else:
    print('No name candidate files found.')
"
```

If no candidate files exist, tell the user:
> You don't have any name candidate pools set up. You can create text files (one name per line) in:
> `{name_candidates_dir path}`
> For example, create `short_words.txt` or `latin_names.txt` with names you like.
> I'll check them for availability next time.

**Step B — Generate suggestions:**
Use your own creativity to suggest 5-8 names based on the description. Consider:
- Short, memorable names (2-8 chars are ideal for Python packages)
- Relevant to the project's purpose
- Acronyms if the user has mentioned them
- Names from candidate pools that fit

If candidate pools exist, also filter pool names for relevance to the description and include good matches.

**Step C — Check all candidates on PyPI and npm (never GitHub):**
Name checks use the PyPI and npm registries (HTTP 404 = free), check BOTH when the project is Python and npm. Do NOT search GitHub to check a name: it hits the search rate limit. Only when the user explicitly asks, pass `github=True` to `check_names`.

```bash
python -c "
from wads.project_setup import check_names
import json
names = ['name1', 'name2', 'name3']  # all candidates
results = check_names(names, npm=True)  # PyPI always; npm=True when the project also ships to npm (it usually does here)
for r in results:
    status = []
    if not r['valid_pep508']: status.append('INVALID')
    if r['pypi_available'] == False: status.append(f'PyPI taken: {r[\"pypi_url\"]}')
    elif r['pypi_available']: status.append('PyPI ✓')
    if r['npm_available'] == False: status.append(f'npm taken: {r[\"npm_url\"]}')
    elif r['npm_available']: status.append('npm ✓')
    print(f'{r[\"name\"]}: {\" | \".join(status)}')
"
```

**Step D — Present results** as a clear table and let the user pick or suggest alternatives.

### 4. Confirm before acting

Before creating a repo or populating files, present a summary:

> Here's what I'll do:
> - **Name**: `mypackage`
> - **Description**: "A tool for doing X"
> - **GitHub**: Create `username/mypackage` (private; public only if you say so)
> - **Author**: Thor Whalen
> - **License**: MIT
> - **CI template**: uv-based (modern default)
>
> This will create the repo and populate it with pyproject.toml, CI workflow, README, etc.
> Shall I proceed?

### 5. Execute

For full setup, use `setup_project`:
```bash
python -c "
from wads.project_setup import setup_project
result = setup_project(
    'mypackage',
    description='A tool for doing X',
    org='username',
    author='Thor Whalen',
    license='mit',
    proj_rootdir='/abs/path/to/parent/mypackage',  # see pitfall note below
    create_repo=True,
    populate=True,
    create_devdocs=False,
    setup_opsward=False,
    public=False,  # the default: a first push is a publication, so start private
)
print(result)
"
```

The repository is **private** unless `public=True` (CLI: `wads setup-project NAME --public`). Make it public afterwards, once its whole history is reviewed: `gh repo edit ORG/NAME --visibility public --accept-visibility-change-consequences`.

How CI runs in the new private repository follows the user's `[new_private_repo_ci]` preferences (per owner: `auto`, `on-demand`, `runner:LABEL`), or `private_repo_ci=...` for this one. When the result holds `private_repo_ci:runner:LABEL`, tell the user that jobs wait until a runner with that label is registered; when it warns `private_repo_ci_not_set`, set it before the first push; when it warns `private_repo_ci_runner_not_ready`, the user's `private_repo_ci_runner_check` command did not confirm a runner and CI is on-demand: tell them.

Or call individual functions for partial flows (populate only, repo only, etc.).

**⚠️ Pitfall: `proj_rootdir` is the full package path, NOT its parent.**
The name is misleading. Source (`wads/project_setup.py`):
```python
pkg_dir = proj_rootdir or os.path.join(os.getcwd(), name)
```
So `proj_rootdir` is passed straight to `populate_pkg_dir` as the package dir.

- ✅ Correct: `proj_rootdir='/abs/path/to/parent/mypackage'`
- ❌ Wrong:   `proj_rootdir='/abs/path/to/parent'` → populates files directly into that parent and creates a stray `parent/__init__.py` (a nested package named after the folder), polluting a directory that likely holds many other projects.

If you omit `proj_rootdir`, it defaults to `os.path.join(os.getcwd(), name)` — so either `cd` to the intended parent dir first, or always pass the full target path explicitly (recommended).

**⚠️ Pitfall: `tomli_w` is a hard dep for `populate_pkg_dir`.**
Install it in the active venv before calling any populate flow, otherwise `write_pyproject_configs` raises `ImportError` mid-run (leaving a half-populated directory):
```bash
pip install tomli_w
```

**⚠️ Pitfall: populate needs a `.git/` to generate CI config.**
`populate_pkg_dir` calls `git remote get-url origin` on the package dir when generating the CI workflow; if `.git/` is missing it raises `AssertionError: Didn't find the git_dir: .../.git` and — because the exception propagates out of `populate` — later `setup_project` steps like `create_devdocs` never run. The directory is left half-populated (pyproject/README/LICENSE present, CI + misc/docs missing).

Fix: either let `create_repo=True` do a `gh repo clone` first (which sets up `.git/` with an `origin`), or when you've set `create_repo=False`, pre-initialize git yourself before calling `setup_project`:
```bash
mkdir -p /abs/path/to/parent/mypackage
cd /abs/path/to/parent/mypackage && git init -q && git remote add origin https://github.com/ORG/mypackage.git
```
If it already half-ran, you can finish off the missing steps by calling the individual functions directly (e.g. `create_misc_docs(pkg_dir)`).

### 6. Post-creation options

After the main setup, offer (don't force) these extras:

1. **Dev docs**: "Would you like me to create `misc/docs/` with research, design, and roadmap templates?"
   ```python
   from wads.project_setup import create_misc_docs
   create_misc_docs('/path/to/project')
   ```

2. **AI agent setup**: Check if opsward is available first:
   ```bash
   python -c "import opsward; print('available')" 2>/dev/null && echo "opsward is installed"
   ```
   If available: "Would you like me to set up AI agent configuration with opsward?"

3. **Initial commit**: "Would you like me to make the initial commit and push?"
   ```bash
   cd /path/to/project && git add -A && git commit -m "Initial project setup via wads" && git push -u origin main
   ```

4. **Frontend component(s)**: If the project ships a JS/TS part (widget, browser UI, TS library), offer to add one or more **frontend profiles**. Each lands in its own subdir with a path-filtered NPM CI workflow (validate-always, publish-opt-in via `[publish-npm]`); multiple components never collide.
   ```bash
   # one TypeScript component (tsconfig + src + tsup/vitest):
   populate my-project --root-url https://github.com/ORG/my-project --frontend ts
   # several at once (each its own subdir):
   populate my-project --root-url https://github.com/ORG/my-project --frontend js,ts
   # a pnpm + turbo monorepo:
   populate my-project --root-url https://github.com/ORG/my-project --frontend ts-monorepo
   ```
   Profiles: `js` (npm single-package), `ts` (TypeScript single-package), `ts-monorepo` (pnpm workspaces + turbo), `ts-package` (the repo is only a TypeScript package at its root, no Python project; `populate -p ts-package`). `--with-npm` is a back-compat alias for `--frontend js`.

5. **Publish to PyPI**: "Would you like to publish to PyPI? (This runs `pack go .`)"

6. **Enable GitHub Pages (source: `gh-pages` branch, `/ (root)` folder)**: The
   CI workflow's `github-pages` job (via `i2mint/epythet/actions/publish-github-pages`)
   pushes built docs to the `gh-pages` branch, but GitHub Pages must be
   explicitly enabled in repo settings to serve from that branch — otherwise the
   docs build succeeds but nothing is published. **Public repositories only** (a
   Pages site is public even when its repository is not). **Do this automatically** when
   the situation is unambiguous (see decision tree); only *ask* in the ambiguous
   case. See the **GitHub Pages + Discussions (gh)** procedure below.

7. **Enable GitHub Discussions**: **Do this automatically** unless the user
   explicitly asked not to. See the procedure below.

8. **Set the `PYPI_PASSWORD` secret, or the first merge's publish job fails.**
   `setup_project(create_repo=True)` now does this itself (`ensure_pypi_secret`): when
   publishing is enabled and neither the repo nor its owner has the secret, it sets it from
   `$PYPI_PASSWORD`, `$UV_PUBLISH_TOKEN` or `~/.pypirc` `[pypi]`, via stdin, and says so;
   with no token it warns (`pypi_secret_no_token`) and you do the manual step below
   (`wads-secrets add PYPI_PASSWORD` is the same thing). Pass `set_pypi_secret=False` to opt
   out. **Do the manual step automatically** when `setup_project` was not used (or
   `create_repo=False`) for a wads-managed repo (publishing is on by default in a public repository). The reusable
   workflow's "Resolve PyPI token" step fails with `Required CI values are missing` when the
   repo (or its org) has no `PYPI_PASSWORD`; a new personal repo has none. Take the value
   from the local `~/.pypirc` (`[pypi]`, `username = __token__`) and pipe it, never print it:
   ```bash
   python - <<'PY' | gh secret set PYPI_PASSWORD --repo ORG/REPO
   import configparser, os, sys
   c = configparser.ConfigParser(); c.read(os.path.expanduser('~/.pypirc'))
   tok = c['pypi']['password'].strip(); assert tok.startswith('pypi-'), 'not an API token'
   sys.stdout.write(tok)
   PY
   ```
   Org-owned repos (`i2mint`, …) usually inherit an org-level secret; check with
   `gh secret list --repo ORG/REPO` first. If the first publish already failed, set the
   secret and `gh run rerun <run-id> --failed`.

9. **Ensure the `manual-task` label exists**: **Do this automatically.** GitHub
   has no default-labels feature for personal accounts, so each new repo needs
   the label created explicitly. It marks issues that are blocked on a human —
   an agent files one instead of burying the blocker in a message nobody
   re-reads — and the label is the cross-repo query surface for finding them, so
   keep the name identical everywhere.
   ```bash
   DESC="Requires the repo owner at the keyboard — agent cannot proceed on its own."
   gh label create manual-task --repo ORG/REPO --color d93f0b --description "$DESC" \
     || gh label edit manual-task --repo ORG/REPO --color d93f0b --description "$DESC"
   ```
   The `|| gh label edit` fallback makes this idempotent: on a repo that already
   has the label, re-running just reconciles its colour and description.

### GitHub Pages + Discussions (gh)

Run this after the repo exists on GitHub (after the initial push, ideally after
the first CI run that creates `gh-pages`). **Requires the `gh` CLI** — if `gh` is
not installed, skip Pages/Discussions here, tell the user to install it
(https://cli.github.com/), and note they can run `epythet configure-pages ORG/REPO` (public repositories only)
(or set Pages manually) later. Throughout, `ORG/REPO` is the repo's `owner/name`.

**A private or internal repository gets no Pages site by default**: the site can be read by anybody. Check first (`gh repo view ORG/REPO --json visibility`), and unless it prints `PUBLIC` or the user explicitly asks for a public site (`[tool.wads.ci.docs] public_site = true`, which CI needs too), skip the Pages steps below: neither enable Pages nor create a `gh-pages` branch.

**GitHub Pages — target is source branch `gh-pages`, folder `/ (root)`.**
Read the current config first, then act on a decision tree:

```bash
gh api repos/ORG/REPO/pages --jq '{branch:.source.branch, path:.source.path, build_type:.build_type}' 2>/dev/null
```

- **Empty / 404 → Pages not enabled (GitHub's default).** Enable it
  automatically (no need to ask):
  ```bash
  gh api repos/ORG/REPO/pages -X POST -f 'source[branch]=gh-pages' -f 'source[path]=/'
  ```
  If that fails because the `gh-pages` branch doesn't exist yet (CI hasn't run),
  create the branch from the default branch first, then retry the POST:
  ```bash
  DEF=$(gh api repos/ORG/REPO --jq '.default_branch')
  gh api repos/ORG/REPO/git/refs -X POST \
    -f ref="refs/heads/gh-pages" \
    -f sha="$(gh api repos/ORG/REPO/git/ref/heads/$DEF --jq '.object.sha')"
  ```
- **Already `branch=gh-pages, path=/` → nothing to do.**
- **Anything else** (a different branch, a non-root path, or `build_type=workflow`
  — i.e. the "GitHub Actions" source) → this is a *particular situation*; do NOT
  silently change it. Check whether the `gh-pages` branch even exists:
  ```bash
  gh api repos/ORG/REPO/branches/gh-pages --jq '.name' 2>/dev/null
  ```
  Then show the user the current setting (and whether `gh-pages` exists) and
  **ask for confirmation** before switching. If they confirm, update with `PUT`
  (Pages already exists, so `POST` would 409):
  ```bash
  gh api repos/ORG/REPO/pages -X PUT -f 'source[branch]=gh-pages' -f 'source[path]=/'
  ```

**GitHub Discussions — enable by default** unless the user explicitly opted out.
Check, then enable if off:

```bash
gh api repos/ORG/REPO --jq '.has_discussions'   # true / false
gh repo edit ORG/REPO --enable-discussions       # enable when false
```

### 7. Save preferences

If this is the user's first time, offer to save detected defaults:
```python
from wads.user_dirs import write_user_preferences
write_user_preferences({
    "github_username": "detected_username",
    "default_author": "Author Name",
    "default_license": "mit",
    "default_org": "org_name",  # if different from username
})
```

## Important Notes

- **Never create a repo without confirmation.** Always present the plan first.
- **Always check availability before proposing a name as final.** Don't present a taken name as a good option.
- **If `gh` CLI is not installed**, tell the user and provide install instructions. You can still help with naming and populate (just skip repo creation).
- **populate_pkg_dir is idempotent** — it skips files that already exist. Safe to run on an existing project.
- **The uv CI template** (`github_ci_uv.yml`) is the modern default. It's automatically used by populate.
