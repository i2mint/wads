# wads.private_repo_ci

How CI runs in the private repositories `setup_project` creates: a user setting.

GitHub Actions minutes are free on public repositories and metered on private ones, so a
new private repository may want something else than “every push and pull request, on
GitHub’s runners”. Say what, per owner, in the user preferences
([`wads.user_dirs.user_preferences_path()`](wads.user_dirs.html.md#wads.user_dirs.user_preferences_path)):

```default
[new_private_repo_ci]
my-user = "runner:my-label"   # on a self-hosted runner that has this label
"*" = "on-demand"             # every other owner
```

The ways:

- `"auto"` (the default): as wads always has.
- `"on-demand"`: CI runs only when asked ([`wads.ci_trigger`](wads.ci_trigger.html.md#module-wads.ci_trigger)).
- `"runner:LABEL"`: the Linux jobs run on a self-hosted runner. The repository gets the
  full workflow (`wads.github_ci_uv_path`) and not the stub that calls wads’, since
  GitHub gives a called workflow the caller’s runners only when both have the same owner.
  Its Linux jobs follow the repository variable [`RUNS_ON_VARIABLE`](#wads.private_repo_ci.RUNS_ON_VARIABLE), set to `LABEL`,
  **in a private repository only**: in a public one anybody who opens a pull request would
  run code on that machine. Windows tests are switched off, as they would still run on
  GitHub’s metered runners. Registering the runner is yours to do: until one is online with
  that label, jobs wait.

With no such setting nothing changes. `setup_project(..., private_repo_ci=...)` and
`wads setup-project --private-repo-ci ...` say it for one repository.

### Module Attributes

| [`ANY_OWNER`](#wads.private_repo_ci.ANY_OWNER)        | The key of the setting that answers for every owner without one of their own.            |
|-------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| [`RUNS_ON_VARIABLE`](#wads.private_repo_ci.RUNS_ON_VARIABLE) | The repository variable that the Linux jobs of the full workflow read their runner from. |

### Functions

| [`apply_way`](#wads.private_repo_ci.apply_way)(way, \*, repo, pkg_dir)   | Make CI run `way` in the private `repo` (`OWNER/NAME`), whose `pkg_dir` was populated with the [`workflow_template()`](#wads.private_repo_ci.workflow_template) of `way`.   |
|--------------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`check_way`](#wads.private_repo_ci.check_way)(way, \*[, source])        | `way`, or `ValueError` when it is not one of the ways.                                                                                                                          |
| [`runner_label`](#wads.private_repo_ci.runner_label)(way)                   | The label of a `"runner:LABEL"` way, None for the other ways.                                                                                                                   |
| [`way_for_owner`](#wads.private_repo_ci.way_for_owner)(owner, preferences)   | How CI runs in a new private repository of `owner`, by the user's preferences.                                                                                                  |
| [`workflow_template`](#wads.private_repo_ci.workflow_template)(way)              | The template of `ci.yml` that `way` needs, None for the usual one.                                                                                                              |

### wads.private_repo_ci.ANY_OWNER *= '\*'*

The key of the setting that answers for every owner without one of their own.

### wads.private_repo_ci.RUNS_ON_VARIABLE *= 'CI_RUNS_ON'*

The repository variable that the Linux jobs of the full workflow read their runner from.

### wads.private_repo_ci.apply_way(way, `*`, repo, pkg_dir)

Make CI run `way` in the private `repo` (`OWNER/NAME`), whose `pkg_dir` was
populated with the [`workflow_template()`](#wads.private_repo_ci.workflow_template) of `way`.

Returns `{"step": ..., "warning": ..., "message": ...}`: `step` when it was done,
`warning` when it was not (every push and pull request then runs CI on GitHub’s
runners), and one line for the user. A failure is reported, never raised: the repository exists by now.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.private_repo_ci.check_way(way, `*`, source='private_repo_ci')

`way`, or `ValueError` when it is not one of the ways.

```pycon
>>> check_way("on-demand")
'on-demand'
>>> check_way("on demand")
Traceback (most recent call last):
...
ValueError: private_repo_ci: 'on demand' is not "auto", "on-demand" or "runner:LABEL"
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.private_repo_ci.runner_label(way)

The label of a `"runner:LABEL"` way, None for the other ways.

```pycon
>>> runner_label("runner:my-label"), runner_label("on-demand")
('my-label', None)
```

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.private_repo_ci.way_for_owner(owner, preferences)

How CI runs in a new private repository of `owner`, by the user’s preferences.

```pycon
>>> prefs = {"new_private_repo_ci": {"Me": "runner:mine", "*": "on-demand"}}
>>> way_for_owner("me", prefs), way_for_owner("an-org", prefs), way_for_owner("me", {})
('runner:mine', 'on-demand', 'auto')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### wads.private_repo_ci.workflow_template(way)

The template of `ci.yml` that `way` needs, None for the usual one.

* **Return type:**
  [`Optional`](https://docs.python.org/3/library/typing.html#typing.Optional)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]
