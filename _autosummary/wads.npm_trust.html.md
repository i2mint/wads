# wads.npm_trust

`wads npm-trust`: find a repo’s npm publishers and attach Trusted Publishers.

npm trusted publishing (OIDC, see the `npm-publishing` skill) needs, per package,
one `npm trust github <pkg> --file <caller workflow> --repo <owner>/<repo> [--env E]
--allow-publish -y` (npm >= 11.15, an owner login with 2FA) and the package must already
exist on npm. Doing that by hand across a fleet means finding, for every package, the
workflow that publishes it. This module does the finding, reports it, and optionally
runs the commands:

1. **Discover** ([`discover()`](#wads.npm_trust.discover)): the workflows under `.github/workflows` that publish
   (`npm publish`, `pnpm publish`, `pnpm -r publish`, `changeset publish`,
   `changesets/action` with a `publish:` command, a script such as `pnpm release`
   that runs one of those, or a caller of a wads `npm-ci*.yml` reusable workflow), and
   the non-private packages each publishes (the package in the working directory, every
   workspace member for `-r` / `--workspaces` / changesets, or the `--filter``ed
   ones), with the job's ``environment`. A `--dry-run`, a commented or `echo``ed
   line, or ``npm run publish:docs` is not a publish. For a reusable workflow npm checks
   the *caller’s* filename, which is the file found here.
2. **Report** ([`npm_trust()`](#wads.npm_trust.npm_trust), the default): one row per (package, workflow,
   environment), saying whether the package is on npm or needs a first manual publish;
   a row whose name or environment cannot be resolved (`${{ ... }}`) or is unsafe to
   pass to npm says so and is never run.
3. **Apply** (`apply=True`): run `npm trust github` for each package that is on npm
   and whose publishers could be read, continue past per-package failures, and verify
   with `npm trust list`.

Everything that touches the world (`npm`, `git`) goes through one injectable
`run` callable, so the discovery and the plan are testable without a network.

```pycon
>>> trust_command(Publisher("@x/a", "o/r", "release.yml", "npm"))
['npm', 'trust', 'github', '@x/a', '--file', 'release.yml', '--repo', 'o/r', '--env', 'npm', '--allow-publish', '-y']
```

### Module Attributes

| [`CALL_TIMEOUT`](#wads.npm_trust.CALL_TIMEOUT)              | Seconds one npm/git call may take (npm may wait on an OTP or a web login).         |
|----------------------------------------------------------------------------|------------------------------------------------------------------------------------|
| [`WADS_REUSABLE_DEFAULT_DIR`](#wads.npm_trust.WADS_REUSABLE_DEFAULT_DIR) | What wads' reusable npm workflows publish when the caller passes no `package-dir`. |

### Functions

| [`apply_trust`](#wads.npm_trust.apply_trust)(rows, \*[, run])                       | Attach each row's publisher; a failure on one package never stops the others.                                             |
|-----------------------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| [`check_publisher`](#wads.npm_trust.check_publisher)(publisher)                         | `publisher` with `problem` set if it must not be passed to `npm trust`.                                                   |
| [`discover`](#wads.npm_trust.discover)([repo_dir, repo, run])                    | Every (package, workflow, environment) the repo's workflows publish to npm.                                               |
| [`github_slug`](#wads.npm_trust.github_slug)([repo_dir, run])                       | `owner/name` of the `origin` remote of `repo_dir`, if it is a GitHub one.                                                 |
| [`glob_dirs`](#wads.npm_trust.glob_dirs)(root, pattern, \*[, directories])        | Directories under `root` matching a workspace glob, never entering `node_modules`.                                        |
| [`has_trust`](#wads.npm_trust.has_trust)(listing, publisher)                      | Whether an `npm trust list` text lists `publisher`, with the right to publish.                                            |
| [`is_monorepo_reusable`](#wads.npm_trust.is_monorepo_reusable)(workflow)                     | Whether a wads reusable workflow is the pnpm + turbo monorepo one.                                                        |
| [`is_on_npm`](#wads.npm_trust.is_on_npm)(package, \*[, run])                      | Whether `package` is published (`None`: could not tell, e.g. offline).                                                    |
| [`job_calls`](#wads.npm_trust.job_calls)(job, scripts)                            | The publish calls of a workflow job: its `run` steps, changesets, a wads caller.                                          |
| [`matches`](#wads.npm_trust.matches)(entry, publisher)                          | Whether a listed publisher is the one this workflow presents to npm.                                                      |
| [`npm_trust`](#wads.npm_trust.npm_trust)([repo, apply, dry_run, ...])             | Find the npm packages `repo` publishes and attach Trusted Publishers (dry run by default).                                |
| [`npm_versions`](#wads.npm_trust.npm_versions)(package, \*[, run])                   | `(is the package on npm, its versions there)`; `None` for what is not known.                                              |
| [`packages_of`](#wads.npm_trust.packages_of)(root, call)                            | The non-private packages `call` publishes in the repo at `root`.                                                          |
| [`parse_trust_list`](#wads.npm_trust.parse_trust_list)(text)                             | The publishers in the text of `npm trust list` (`key: value` lines).                                                      |
| [`preflight`](#wads.npm_trust.preflight)(\*[, run])                               | Problems that would make every attach fail: no npm, not logged in.                                                        |
| [`publish_calls`](#wads.npm_trust.publish_calls)(text[, scripts, directory, \_depth]) | The publish commands in a shell script text, following `cd` and package scripts.                                          |
| [`render_rows`](#wads.npm_trust.render_rows)(rows[, fmt])                           | Rows as an aligned `table`, `tsv` (the fleet rollout's format) or `json`.                                                 |
| [`repository_fix`](#wads.npm_trust.repository_fix)(publisher)                          | Where a [`Publisher.repository_problem`](#wads.npm_trust.Publisher.repository_problem) is, and what to write there.        |
| [`repository_slug`](#wads.npm_trust.repository_slug)(manifest)                          | `owner/name` of a manifest's GitHub `repository`, else `""`.                                                              |
| `row_fields`(row)                                                                                   |                                                                                                                           |
| [`run_npm_trust`](#wads.npm_trust.run_npm_trust)([repo, apply, dry_run, ...])         | [`npm_trust()`](#wads.npm_trust.npm_trust) with injectable `run` (npm/git) and `out` (printing).        |
| [`select`](#wads.npm_trust.select)(items, patterns, matches, \*, default_all)  | Items picked by `patterns`, where a `!` prefix subtracts its matches.                                                     |
| [`shared_packages`](#wads.npm_trust.shared_packages)(publishers)                        | Packages that more than one workflow publishes, with those workflows.                                                     |
| [`slug_of_remote`](#wads.npm_trust.slug_of_remote)(url)                                | `owner/name` of a github.com remote address, None for any other.                                                          |
| [`subprocess_run`](#wads.npm_trust.subprocess_run)(argv)                               | The default `run`: captured, no stdin, time-limited; a missing tool is rc 127.                                            |
| [`survey`](#wads.npm_trust.survey)(publishers, \*[, run, check_npm])           | [`Row`](#wads.npm_trust.Row) per publisher, asking npm once per package unless `check_npm=False`. |
| [`trust_command`](#wads.npm_trust.trust_command)(publisher)                           | The `npm trust github` call that attaches this publisher.                                                                 |
| [`trust_listing`](#wads.npm_trust.trust_listing)(package, \*[, run])                  | The text of `npm trust list <package>`, or `None` when it cannot be read.                                                 |
| [`wads_reusable_call`](#wads.npm_trust.wads_reusable_call)(job)                            | `(reusable workflow, package dir)` when `job` calls a wads `npm-ci*.yml`.                                                 |
| [`workspace_globs`](#wads.npm_trust.workspace_globs)(root)                              | The workspace patterns of the package at `root` (npm/yarn `workspaces` or pnpm).                                          |
| [`workspace_manifests`](#wads.npm_trust.workspace_manifests)(root)                          | `(directory, package.json)` of `root` itself and its workspace members.                                                   |
| [`workspace_root_of`](#wads.npm_trust.workspace_root_of)(repo, directory)                 | The nearest directory from `directory` up to `repo` that declares workspaces.                                             |

### Classes

| [`ManagerFlags`](#wads.npm_trust.ManagerFlags)([filter, directory, recursive, ...])   | The flags of one package manager that change what a publish call covers.                                                |
|------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------|
| [`Outcome`](#wads.npm_trust.Outcome)(row, action[, detail, verified])            | What [`apply_trust()`](#wads.npm_trust.apply_trust) did for one row.                                    |
| [`PublishCall`](#wads.npm_trust.PublishCall)([directory, everything, ...])           | One publish command: where it runs and which workspace members it covers.                                               |
| [`Publisher`](#wads.npm_trust.Publisher)(package, repo, workflow[, ...])           | One package that one workflow job publishes: what `npm trust github` needs.                                             |
| [`Row`](#wads.npm_trust.Row)(publisher[, on_npm, trusted, released])         | A [`Publisher`](#wads.npm_trust.Publisher) plus what npm says about it (`None` = unknown / not read). |

### wads.npm_trust.CALL_TIMEOUT *= 60*

Seconds one npm/git call may take (npm may wait on an OTP or a web login).

### *class* wads.npm_trust.ManagerFlags(filter=frozenset({}), directory=frozenset({}), recursive=frozenset({}), root=frozenset({}), with_root=frozenset({}))

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The flags of one package manager that change what a publish call covers.

Each manager reads the same spelling differently (pnpm’s `-w` is the workspace
root and takes no value, npm’s `-w` names a member and takes one), so the flags
are per manager, never shared sets. Only `filter` and `directory` flags take a
value; every other flag is read as a switch.

#### *property* value *: [frozenset](https://docs.python.org/3/builtins/stdtypes.html#frozenset)*

Flags that consume the next token.

### *class* wads.npm_trust.Outcome(row, action, detail='', verified=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What [`apply_trust()`](#wads.npm_trust.apply_trust) did for one row.

### *class* wads.npm_trust.PublishCall(directory='.', everything=False, filters=(), workspace_root=False, include_root=False, script='', wads_caller=False, problem='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One publish command: where it runs and which workspace members it covers.

### *class* wads.npm_trust.Publisher(package, repo, workflow, environment='', problem='', publishing_disabled=False, manifest='', version='', repository='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One package that one workflow job publishes: what `npm trust github` needs.

`problem` is set when the row cannot be acted on (unresolved expression, name
npm would read as an option); such rows are reported, never run.

#### *property* repository_problem *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

What is wrong with `repository`, else `""` (also when nothing was read).

npm refuses a trusted publish unless it names the GitHub repository the job runs
in, letter case included.

```pycon
>>> read = Publisher("p", "o/r", "ci.yml", manifest="package.json")
>>> read.repository_problem, replace(read, repository="o/x").repository_problem
('is missing', "is 'o/x'")
>>> replace(read, repository="github:o/r").repository_problem
''
```

### *class* wads.npm_trust.Row(publisher, on_npm=None, trusted=None, released=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A [`Publisher`](#wads.npm_trust.Publisher) plus what npm says about it (`None` = unknown / not read).

#### *property* actionable *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether `--apply` would run `npm trust github` for this row.

#### *property* unread *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether the package is on npm and its publishers could not be read.

### wads.npm_trust.WADS_REUSABLE_DEFAULT_DIR *= {'npm-ci-monorepo.yml': '.', 'npm-ci.yml': 'js'}*

What wads’ reusable npm workflows publish when the caller passes no `package-dir`.

### wads.npm_trust.apply_trust(rows, \*, run=<function subprocess_run>)

Attach each row’s publisher; a failure on one package never stops the others.

Rows with a problem, not on npm, whose `package.json` names another repository,
or of unknown state (including an unread publisher list) are skipped with the reason, rows that already carry the trust
are left alone, and a successful attach is verified with `npm trust list`
(leaving `verified=None` when the listing cannot be read).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Outcome`](#wads.npm_trust.Outcome)]

### wads.npm_trust.check_publisher(publisher)

`publisher` with `problem` set if it must not be passed to `npm trust`.

* **Return type:**
  [`Publisher`](#wads.npm_trust.Publisher)

### wads.npm_trust.discover(repo_dir='.', \*, repo=None, run=<function subprocess_run>)

Every (package, workflow, environment) the repo’s workflows publish to npm.

`repo` is the `owner/name` slug; `None` reads it from the `origin` remote
(see [`github_slug()`](#wads.npm_trust.github_slug)), falling back to `'?/?'`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Publisher`](#wads.npm_trust.Publisher)]

### wads.npm_trust.github_slug(repo_dir='.', \*, run=<function subprocess_run>)

`owner/name` of the `origin` remote of `repo_dir`, if it is a GitHub one.

```pycon
>>> fake = lambda argv: subprocess.CompletedProcess(argv, 0, "git@github.com:i2mint/wads.git\n", "")
>>> github_slug(".", run=fake)
'i2mint/wads'
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.glob_dirs(root, pattern, `*`, directories=None)

Directories under `root` matching a workspace glob, never entering `node_modules`.

`directories` (from a previous walk) spares walking the tree again for each pattern.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]

### wads.npm_trust.has_trust(listing, publisher)

Whether an `npm trust list` text lists `publisher`, with the right to publish.

A publisher that npm let expire may still be listed: npm does not say which ones have.

```pycon
>>> p = Publisher("pkg", "o/r", "release.yml")
>>> has_trust("type: github\nfile: release.yml\nrepository: o/r\n", p)
True
>>> has_trust("type: github\nfile: release.yml.bak\nrepository: o/r\n", p)
False
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.npm_trust.is_monorepo_reusable(workflow)

Whether a wads reusable workflow is the pnpm + turbo monorepo one.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.npm_trust.is_on_npm(package, \*, run=<function subprocess_run>)

Whether `package` is published (`None`: could not tell, e.g. offline).

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool)]

### wads.npm_trust.job_calls(job, scripts)

The publish calls of a workflow job: its `run` steps, changesets, a wads caller.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`PublishCall`](#wads.npm_trust.PublishCall)]

### wads.npm_trust.matches(entry, publisher)

Whether a listed publisher is the one this workflow presents to npm.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.npm_trust.npm_trust(repo='.', `*`, apply=False, dry_run=False, github_repo=None, offline=False, fmt='table')

Find the npm packages `repo` publishes and attach Trusted Publishers (dry run by default).

Prints one row per (package, workflow, environment) with whether the package is on npm
or needs a first manual publish, and the `npm trust github` call for each package
`--apply` would act on. Nothing changes unless `--apply` (`--dry-run` is the
explicit spelling of the default): then each package that is on npm gets its Trusted
Publisher (needs npm >= 11.15 and an owner login with 2FA), one npm
says nothing about, whose publishers cannot be read, or whose package.json names
another repository is skipped (exit status 1), failures are reported per package, and every attach is verified with `npm trust list`. `--offline` skips the
npm lookups; `--github-repo owner/name` overrides the origin remote.

### wads.npm_trust.npm_versions(package, \*, run=<function subprocess_run>)

`(is the package on npm, its versions there)`; `None` for what is not known.

```pycon
>>> def fake(argv):  # npm prints a lone version without the brackets
...     return subprocess.CompletedProcess(argv, 0, '"1.0.0"', "")
>>> npm_versions("a", run=fake)
(True, ['1.0.0'])
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`bool`](https://docs.python.org/3/builtins/functions.html#bool)], [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)]]

### wads.npm_trust.packages_of(root, call)

The non-private packages `call` publishes in the repo at `root`.

Each name with the directory of its `package.json` and what that file holds.

Filters, `-r` and `-w` are evaluated from the workspace root above
`call.directory` (as the package managers do), not from `call.directory`.

```pycon
>>> import tempfile
>>> with tempfile.TemporaryDirectory() as d:
...     _ = Path(d, "package.json").write_text('{"name": "solo"}')
...     list(packages_of(Path(d), PublishCall()))
['solo']
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]]

### wads.npm_trust.parse_trust_list(text)

The publishers in the text of `npm trust list` (`key: value` lines).

```pycon
>>> parse_trust_list("type: github\nid: 1\nfile: ci.yml\nrepository: o/r\n")
[{'type': 'github', 'id': '1', 'file': 'ci.yml', 'repository': 'o/r'}]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.npm_trust.preflight(\*, run=<function subprocess_run>)

Problems that would make every attach fail: no npm, not logged in.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.publish_calls(text, scripts=None, `*`, directory='.', \_depth=0)

The publish commands in a shell script text, following `cd` and package scripts.

```pycon
>>> publish_calls("pnpm -r publish --access public")[0].everything
True
>>> publish_calls("cd packages/a && npm publish")[0].directory
'packages/a'
>>> publish_calls("npm publish --dry-run\n# npm publish\necho npm publish")
[]
>>> publish_calls("pnpm release", {"release": "changeset publish"})[0].everything
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`PublishCall`](#wads.npm_trust.PublishCall)]

### wads.npm_trust.render_rows(rows, fmt='table')

Rows as an aligned `table`, `tsv` (the fleet rollout’s format) or `json`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_trust.repository_fix(publisher)

Where a [`Publisher.repository_problem`](#wads.npm_trust.Publisher.repository_problem) is, and what to write there.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_trust.repository_slug(manifest)

`owner/name` of a manifest’s GitHub `repository`, else `""`.

```pycon
>>> repository_slug({"repository": {"url": "git+https://github.com/o/r.git"}})
'o/r'
>>> [repository_slug({"repository": r}) for r in ("github:o/r", "o/r", "gitlab:o/r")]
['o/r', 'o/r', '']
>>> repository_slug({})
''
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_trust.run_npm_trust(repo='.', \*, apply=False, dry_run=False, github_repo=None, offline=False, fmt='table', run=<function subprocess_run>, out=<built-in function print>, err=None)

[`npm_trust()`](#wads.npm_trust.npm_trust) with injectable `run` (npm/git) and `out` (printing).

### wads.npm_trust.select(items, patterns, matches, `*`, default_all)

Items picked by `patterns`, where a `!` prefix subtracts its matches.

With no inclusive pattern the result is every item (`default_all`) or none, minus
the exclusions: `pnpm --filter '!b'` means “all but b”, a workspace list of only
`!x` globs means “no members”.

```pycon
>>> select("abc", ["a", "!b"], str.__eq__, default_all=True)
['a']
>>> select("abc", ["!b"], str.__eq__, default_all=True)
['a', 'c']
>>> select("abc", ["!b"], str.__eq__, default_all=False)
[]
```

### wads.npm_trust.shared_packages(publishers)

Packages that more than one workflow publishes, with those workflows.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### wads.npm_trust.slug_of_remote(url)

`owner/name` of a github.com remote address, None for any other.

```pycon
>>> slug_of_remote("ssh://git@github.com:22/i2mint/wads.git")
'i2mint/wads'
>>> slug_of_remote("https://example.com/github.com/i2mint/wads")
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.subprocess_run(argv)

The default `run`: captured, no stdin, time-limited; a missing tool is rc 127.

* **Return type:**
  [`CompletedProcess`](https://docs.python.org/3/library/subprocess.html#subprocess.CompletedProcess)

### wads.npm_trust.survey(publishers, \*, run=<function subprocess_run>, check_npm=True)

[`Row`](#wads.npm_trust.Row) per publisher, asking npm once per package unless `check_npm=False`.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Row`](#wads.npm_trust.Row)]

### wads.npm_trust.trust_command(publisher)

The `npm trust github` call that attaches this publisher.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.trust_listing(package, \*, run=<function subprocess_run>)

The text of `npm trust list <package>`, or `None` when it cannot be read.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.wads_reusable_call(job)

`(reusable workflow, package dir)` when `job` calls a wads `npm-ci*.yml`.

The dir is the job’s `package-dir` input, else the reusable workflow’s default.

```pycon
>>> wads_reusable_call({"uses": "i2mint/wads/.github/workflows/npm-ci.yml@master"})
('npm-ci.yml', 'js')
>>> wads_reusable_call({"runs-on": "ubuntu-latest"}) is None
True
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### wads.npm_trust.workspace_globs(root)

The workspace patterns of the package at `root` (npm/yarn `workspaces` or pnpm).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.npm_trust.workspace_manifests(root)

`(directory, package.json)` of `root` itself and its workspace members.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]]

### wads.npm_trust.workspace_root_of(repo, directory)

The nearest directory from `directory` up to `repo` that declares workspaces.

Falls back to `directory` itself (a package that is no workspace’s member).

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)
