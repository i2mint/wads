# wads.npm_sitting

`wads npm-sitting PLAN`: everything npm wants the owner’s hands for, in one sitting.

npm lets a CI job publish without a token (trusted publishing), but two things need the
account owner at a terminal with 2FA: the *first* upload of a new package name, and
attaching a Trusted Publisher to a package. A publisher whose first publish does not
succeed within two days expires
([https://docs.npmjs.com/trusted-publishers#trusted-publisher-configuration-expiry](https://docs.npmjs.com/trusted-publishers#trusted-publisher-configuration-expiry)), so
attaching one is only worth it when a release follows. This module takes a *plan* (a TOML
file naming the packages, their workflow and how each release is started) and does the
owner’s share in one go:

1. **Look** (no login): what npm serves, and what the release will be made from
   ([`not_ready()`](#wads.npm_sitting.not_ready)): a package that could not be released is left out with the reason,
   before anything is attached to it.
2. **Prepare** (no login): build and check the tarball of each first upload.
3. **Say** how many 2FA prompts to expect ([`count_prompts()`](#wads.npm_sitting.count_prompts)), then log in once.
4. **Act**: first uploads, then per package: list its publishers, revoke the ones that do
   not match, attach the right one.
5. **Start** each repository’s release (re-run a job, push a release commit, create a
   GitHub release) or name who starts it, and end with a table and a deadline.

One failed package never stops the others, and a second run skips what is done: the
record of what was attached when is kept in the user’s data folder, because `npm trust
list` does not say whether a publisher has expired.

`--dry-run` stops after step 1 and asks for nothing. `--check` shows what npm serves now
(version and provenance) and exits 0 once every release is out. A new package goes up first as a release candidate, so
that CI publishes the real version and that publish keeps the publisher; `--by-hand`
uploads the real version instead and attaches nothing (new packages only).

The plan:

```default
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
```

`release.how` is `commit` (an empty commit with that subject on the default branch; when
the workflow only runs for changes in a folder, `touch` names a text file there, which gets
one blank line more or less at its end), `rerun` (`run`: the id of a workflow run), `github-release` (`tag`) or `later`
(`by`: who starts it). `first = { version = "0.1.0-rc.0", build = ["npm ci"] }` marks a
package that is not on npm yet.

```pycon
>>> count_prompts(uploads=2, attaches=3)
(3, 12)
```

### Module Attributes

| [`PUBLISHER_LIFETIME`](#wads.npm_sitting.PUBLISHER_LIFETIME)   | A publisher that has not published by then expires (npm's documentation, see above).   |
|-----------------------------------------------------------------------|----------------------------------------------------------------------------------------|
| [`TWO_FACTOR_GRACE`](#wads.npm_sitting.TWO_FACTOR_GRACE)     | npm offers to skip 2FA for this long after an approval.                                |
| [`RERUN_LIMIT`](#wads.npm_sitting.RERUN_LIMIT)          | GitHub refuses to re-run a workflow run older than this.                               |
| [`STAGE_STUB`](#wads.npm_sitting.STAGE_STUB)           | What npm shows for about two minutes after the first upload of a new name.             |
| [`SECONDS_PER_CALL`](#wads.npm_sitting.SECONDS_PER_CALL)     | Estimates behind the announced duration, in seconds.                                   |
| [`SECONDS_PER_PROMPT`](#wads.npm_sitting.SECONDS_PER_PROMPT)   | Estimates behind the announced duration, in seconds.                                   |
| [`SECONDS_PER_BUILD`](#wads.npm_sitting.SECONDS_PER_BUILD)    | Estimates behind the announced duration, in seconds.                                   |
| [`TRUST_PAUSE`](#wads.npm_sitting.TRUST_PAUSE)          | npm asks for this pause between two `npm trust` calls, in seconds.                     |
| [`MAX_UNANSWERED`](#wads.npm_sitting.MAX_UNANSWERED)       | nobody is there.                                                                       |
| [`RUN_APPEARS`](#wads.npm_sitting.RUN_APPEARS)          | a run after its commit, a version after its run.                                       |
| [`VERSION_APPEARS`](#wads.npm_sitting.VERSION_APPEARS)      | a run after its commit, a version after its run.                                       |
| [`PUBLISHER_MARGIN`](#wads.npm_sitting.PUBLISHER_MARGIN)     | What a publisher must still have to live, for a release to be worth starting.          |
| [`WIDTH`](#wads.npm_sitting.WIDTH)                | Columns of a small terminal, which everything printed fits in.                         |
| [`TROUBLE`](#wads.npm_sitting.TROUBLE)              | it fails one package, never the sitting.                                               |

### Functions

| [`ask_npm`](#wads.npm_sitting.ask_npm)(argv)                                    | Run `argv` on the owner's terminal and keep a copy of what it printed.                                                         |
|---------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------|
| [`build_tarball`](#wads.npm_sitting.build_tarball)(package, version, workdir)         | Clone the repository, set `version`, build and pack; the checked tarball.                                                      |
| [`count_prompts`](#wads.npm_sitting.count_prompts)(\*, uploads, attaches)             | `(fewest, most)` browser approvals of a sitting, the login included.                                                           |
| [`describe`](#wads.npm_sitting.describe)(plan, items)                            | What will happen, what is left out, and what it costs the owner.                                                               |
| [`estimate_minutes`](#wads.npm_sitting.estimate_minutes)(\*, uploads, attaches)          | Rough length of the sitting, builds included and the 2FA box ticked.                                                           |
| [`fetch_package`](#wads.npm_sitting.fetch_package)(name)                              | npm's public document of a package, `None` when the name is not there.                                                         |
| [`look`](#wads.npm_sitting.look)(plan, \*[, run, fetch, by_hand])            | An [`Item`](#wads.npm_sitting.Item) per package of the plan; nothing here needs an npm login.             |
| [`matches`](#wads.npm_sitting.matches)(entry, publisher)                        | Whether a listed publisher is the one this workflow presents to npm.                                                           |
| [`not_ready`](#wads.npm_sitting.not_ready)(package, source)                       | Why a release of `package` could not succeed now, else `""`.                                                                   |
| [`npm_problem`](#wads.npm_sitting.npm_problem)(result)                              | Why an npm call failed, in words; `""` when it did not.                                                                        |
| [`npm_sitting`](#wads.npm_sitting.npm_sitting)(plan, \*[, dry_run, check, by_hand]) | Do what npm needs its account owner for, in one sitting: first uploads and publishers.                                         |
| [`parse_plan`](#wads.npm_sitting.parse_plan)(text)                                 | The plan in a TOML text; a mistake in it is a `ValueError` naming the package.                                                 |
| [`parse_trust_list`](#wads.npm_sitting.parse_trust_list)(text)                           | The publishers in the text of `npm trust list` (`key: value` lines).                                                           |
| [`plain_text`](#wads.npm_sitting.plain_text)(shown)                                | What a terminal was sent, without control sequences, spinner frames and returns.                                               |
| [`read_plan`](#wads.npm_sitting.read_plan)(source, \*[, run])                     | The plan at a local path, or at `owner/repo:path` on GitHub (read with `gh`).                                                  |
| [`read_sources`](#wads.npm_sitting.read_sources)(packages, \*[, run])                | [`Source`](#wads.npm_sitting.Source) per package name, in one GraphQL call plus one per re-run.             |
| `record_path`(plan)                                                                               |                                                                                                                                |
| [`repository_slug`](#wads.npm_sitting.repository_slug)(manifest)                        | `owner/name` of a manifest's GitHub `repository`, else `""`.                                                                   |
| [`run_npm_sitting`](#wads.npm_sitting.run_npm_sitting)(plan, \*[, dry_run, check, ...]) | [`npm_sitting()`](#wads.npm_sitting.npm_sitting) with everything that touches the world injectable; exit status. |
| [`summarize`](#wads.npm_sitting.summarize)(items)                                 | The end table, and the time by which the releases must be out.                                                                 |
| [`tarball_problem`](#wads.npm_sitting.tarball_problem)(tarball, package, version)       | Why this tarball must not be uploaded, else `""`.                                                                              |
| [`version_key`](#wads.npm_sitting.version_key)(version)                             | A sort key for a version; a prerelease comes before its release, an unknown one first.                                         |

### Classes

| [`Item`](#wads.npm_sitting.Item)(package, npm[, source, reason, ...])         | A package, what is known about it, and what happened to it.             |
|----------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|
| [`OnNpm`](#wads.npm_sitting.OnNpm)([versions, latest, provenance, ...])        | What npm serves for a package.                                          |
| [`Package`](#wads.npm_sitting.Package)(name, repo, workflow, version, release)   | One package of the sitting (see the module docstring for the fields).   |
| [`Plan`](#wads.npm_sitting.Plan)(title[, packages, left_out, report])         |                                                                         |
| [`Record`](#wads.npm_sitting.Record)(path)                                      | What earlier runs attached and started, in a JSON file (atomic writes). |
| [`Sitting`](#wads.npm_sitting.Sitting)(items, record[, run, ask, fetch, ...])    | The steps that change something.                                        |
| [`Source`](#wads.npm_sitting.Source)([visibility, name, branch, workflow, ...]) | What a package's release will be made from, read from GitHub.           |

### Exceptions

| [`NobodyThere`](#wads.npm_sitting.NobodyThere)   | Several 2FA prompts in a row went unanswered.   |
|----------------------------------------------------------------|-------------------------------------------------|

### *class* wads.npm_sitting.Item(package, npm, source=Source(), reason='', attached_at=None, proven=False, by_hand=False, tarball=None, outcome='', failed=False, finished=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

A package, what is known about it, and what happened to it.

#### *property* open *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether this run still has something to do for it.

#### *property* version *: [str](https://docs.python.org/3/builtins/stdtypes.html#str)*

the repository’s version, now.

* **Type:**
  What the release will publish

### wads.npm_sitting.MAX_UNANSWERED *= 2*

nobody is there.

* **Type:**
  After this many unanswered 2FA prompts in a row, stop asking

### *exception* wads.npm_sitting.NobodyThere

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

Several 2FA prompts in a row went unanswered.

### *class* wads.npm_sitting.OnNpm(versions=(), latest='', provenance=False, publisher_ids=())

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What npm serves for a package.

### wads.npm_sitting.PUBLISHER_LIFETIME *= datetime.timedelta(days=2)*

A publisher that has not published by then expires (npm’s documentation, see above).

### wads.npm_sitting.PUBLISHER_MARGIN *= datetime.timedelta(seconds=21600)*

What a publisher must still have to live, for a release to be worth starting.

### *class* wads.npm_sitting.Package(name, repo, workflow, version, release, dir='.', environment='', first=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One package of the sitting (see the module docstring for the fields).

#### *property* is_candidate *: [bool](https://docs.python.org/3/builtins/functions.html#bool)*

Whether its first upload is a release candidate.

### *class* wads.npm_sitting.Plan(title, packages=(), left_out=(), report='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

### wads.npm_sitting.RERUN_LIMIT *= datetime.timedelta(days=30)*

GitHub refuses to re-run a workflow run older than this.

### wads.npm_sitting.RUN_APPEARS *= datetime.timedelta(seconds=600)*

a run after its commit, a version after its run.

* **Type:**
  How long a release may take to show

### *class* wads.npm_sitting.Record(path)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What earlier runs attached and started, in a JSON file (atomic writes).

#### attached_at(publisher, `*`, now)

When this very publisher was attached, if it lives long enough for a release.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`datetime`](https://docs.python.org/3/library/datetime.html#datetime.datetime)]

### wads.npm_sitting.SECONDS_PER_BUILD *= 30*

Estimates behind the announced duration, in seconds.

### wads.npm_sitting.SECONDS_PER_CALL *= 5*

Estimates behind the announced duration, in seconds.

### wads.npm_sitting.SECONDS_PER_PROMPT *= 20*

Estimates behind the announced duration, in seconds.

### wads.npm_sitting.STAGE_STUB *= '0.0.0-stage'*

What npm shows for about two minutes after the first upload of a new name.

### *class* wads.npm_sitting.Sitting(items, record, run=<function subprocess_run>, ask=<function ask_npm>, fetch=<function fetch_package>, out=<built-in function print>, sleep=<built-in function sleep>, clock=<function Sitting.<lambda>>, unanswered=0, keep_workdir=False)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

The steps that change something. `run` is captured, `ask` has the terminal.

#### ask()

Run `argv` on the owner’s terminal and keep a copy of what it printed.

npm asks for 2FA only when its input *and* output are a terminal, so the output cannot
be piped: it goes through a pseudo-terminal. Ctrl-C stops the sitting.

* **Return type:**
  [`CompletedProcess`](https://docs.python.org/3/library/subprocess.html#subprocess.CompletedProcess)

#### attach()

The right publisher on every package that lacks a live one.

#### fetch()

npm’s public document of a package, `None` when the name is not there.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

#### npm(\*args)

`(problem, output)` of an npm call that may ask for 2FA.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

#### out(\*args, sep=' ', end='\\n', file=None, flush=False)

Prints the values to a stream, or to sys.stdout by default.

sep
: string inserted between values, default a space.

end
: string appended after the last value, default a newline.

file
: a file-like object (stream); defaults to the current sys.stdout.

flush
: whether to forcibly flush the stream.

#### prepare(workdir)

Build every first upload, before the login, so that its approvals sit together.

#### release()

Start each repository’s release once, if all of its packages are attached.

#### run()

The default `run`: captured, no stdin, time-limited; a missing tool is rc 127.

* **Return type:**
  [`CompletedProcess`](https://docs.python.org/3/library/subprocess.html#subprocess.CompletedProcess)

#### sleep(seconds)

Delay execution for a given number of seconds.  The argument may be
a floating-point number for subsecond precision.

### *class* wads.npm_sitting.Source(visibility='', name='', branch='', workflow=None, manifest=None, problem='')

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

What a package’s release will be made from, read from GitHub.

### wads.npm_sitting.TROUBLE *= (<class 'RuntimeError'>, <class 'OSError'>, <class 'ValueError'>, <class 'LookupError'>, <class 'http.client.HTTPException'>)*

it fails one package, never the sitting.

* **Type:**
  What a network, a tool or its answer can throw

### wads.npm_sitting.TRUST_PAUSE *= 2*

npm asks for this pause between two `npm trust` calls, in seconds.

### wads.npm_sitting.TWO_FACTOR_GRACE *= 300*

npm offers to skip 2FA for this long after an approval.

### wads.npm_sitting.VERSION_APPEARS *= datetime.timedelta(seconds=900)*

a run after its commit, a version after its run.

* **Type:**
  How long a release may take to show

### wads.npm_sitting.WIDTH *= 78*

Columns of a small terminal, which everything printed fits in.

### wads.npm_sitting.ask_npm(argv)

Run `argv` on the owner’s terminal and keep a copy of what it printed.

npm asks for 2FA only when its input *and* output are a terminal, so the output cannot
be piped: it goes through a pseudo-terminal. Ctrl-C stops the sitting.

* **Return type:**
  [`CompletedProcess`](https://docs.python.org/3/library/subprocess.html#subprocess.CompletedProcess)

### wads.npm_sitting.build_tarball(package, version, workdir)

Clone the repository, set `version`, build and pack; the checked tarball.

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### wads.npm_sitting.count_prompts(`*`, uploads, attaches)

`(fewest, most)` browser approvals of a sitting, the login included.

The most is one per npm call (attaching is at most three: list, revoke, attach). The
fewest is with npm’s “skip for 5 minutes” box ticked every time: one for the uploads
and one per five minutes of attaching.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`int`](https://docs.python.org/3/builtins/functions.html#int)]

### wads.npm_sitting.describe(plan, items)

What will happen, what is left out, and what it costs the owner.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.estimate_minutes(`*`, uploads, attaches)

Rough length of the sitting, builds included and the 2FA box ticked.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### wads.npm_sitting.fetch_package(name)

npm’s public document of a package, `None` when the name is not there.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.npm_sitting.look(plan, \*, run=<function subprocess_run>, fetch=<function fetch_package>, record, now, by_hand=False)

An [`Item`](#wads.npm_sitting.Item) per package of the plan; nothing here needs an npm login.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Item`](#wads.npm_sitting.Item)]

### wads.npm_sitting.matches(entry, publisher)

Whether a listed publisher is the one this workflow presents to npm.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### wads.npm_sitting.not_ready(package, source)

Why a release of `package` could not succeed now, else `""`.

Every reason here would otherwise show up as a failed CI publish after the publisher
was attached, with its two days running.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.npm_problem(result)

Why an npm call failed, in words; `""` when it did not.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.npm_sitting(plan, `*`, dry_run=False, check=False, by_hand=False)

Do what npm needs its account owner for, in one sitting: first uploads and publishers.

`plan` is a TOML file, or `owner/repo:path` to read it from GitHub. `--dry-run`
shows what would happen and how many 2FA approvals it takes, and asks for nothing.
`--check` shows what npm serves now and exits 0 once every release is out.
`--by-hand` uploads packages that are not on npm yet at their real version and
attaches no publisher to them.

### wads.npm_sitting.parse_plan(text)

The plan in a TOML text; a mistake in it is a `ValueError` naming the package.

* **Return type:**
  [`Plan`](#wads.npm_sitting.Plan)

### wads.npm_sitting.parse_trust_list(text)

The publishers in the text of `npm trust list` (`key: value` lines).

```pycon
>>> parse_trust_list("type: github\nid: 1\nfile: ci.yml\nrepository: o/r\n")
[{'type': 'github', 'id': '1', 'file': 'ci.yml', 'repository': 'o/r'}]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.npm_sitting.plain_text(shown)

What a terminal was sent, without control sequences, spinner frames and returns.

```pycon
>>> plain_text("\u2839\x1b[1G\x1b[0Ktype: github\r\n")
'type: github\n'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.read_plan(source, \*, run=<function subprocess_run>)

The plan at a local path, or at `owner/repo:path` on GitHub (read with `gh`).

* **Return type:**
  [`Plan`](#wads.npm_sitting.Plan)

### wads.npm_sitting.read_sources(packages, \*, run=<function subprocess_run>, now)

[`Source`](#wads.npm_sitting.Source) per package name, in one GraphQL call plus one per re-run.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.npm_sitting.repository_slug(manifest)

`owner/name` of a manifest’s GitHub `repository`, else `""`.

```pycon
>>> repository_slug({"repository": {"url": "git+https://github.com/o/r.git"}})
'o/r'
>>> repository_slug({"repository": "github:o/r"})
'o/r'
>>> repository_slug({})
''
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.run_npm_sitting(plan, \*, dry_run=False, check=False, by_hand=False, run=<function subprocess_run>, ask=<function ask_npm>, fetch=<function fetch_package>, out=<built-in function print>, sleep=<built-in function sleep>, clock=<function <lambda>>, interactive=None, record=None)

[`npm_sitting()`](#wads.npm_sitting.npm_sitting) with everything that touches the world injectable; exit status.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

### wads.npm_sitting.summarize(items)

The end table, and the time by which the releases must be out.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.tarball_problem(tarball, package, version)

Why this tarball must not be uploaded, else `""`. A first upload is public for good.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.npm_sitting.version_key(version)

A sort key for a version; a prerelease comes before its release, an unknown one first.

```pycon
>>> sorted(["0.10.0", "0.9.1", "0.10.0-rc.0", ""], key=version_key)
['', '0.9.1', '0.10.0-rc.0', '0.10.0']
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)
