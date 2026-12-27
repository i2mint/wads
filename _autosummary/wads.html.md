# wads

## Console Scripts

To see available commands

```default
wads --help
```

### Functions

| `pkg_join`(\*paths)   |    |
|-----------------------|----|
| `rjoin`(\*paths)      |    |

### Modules

| [`agents`](wads.agents.html.md#module-wads.agents)                           | Wads AI Agents                                                                                                                   |
|------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------|
| [`ci_config`](wads.ci_config.html.md#module-wads.ci_config)                     | Utilities for reading and applying CI configuration from pyproject.toml.                                                         |
| [`ci_local`](wads.ci_local.html.md#module-wads.ci_local)                       | Do locally what the wads CI would have done: the same `[tool.wads.ci]`, no Actions minutes.                                      |
| [`ci_secrets`](wads.ci_secrets.html.md#module-wads.ci_secrets)                   | Canonical registry of CI secret names for wads-managed projects.                                                                 |
| [`ci_trigger`](wads.ci_trigger.html.md#module-wads.ci_trigger)                   | On-demand CI: render a repo's caller stub from `[tool.wads.ci.trigger]`, and flip a repo to on-demand in one idempotent command. |
| [`config_comparison`](wads.config_comparison.html.md#module-wads.config_comparison)     | Compare project configuration files (pyproject.toml, setup.cfg, MANIFEST.in) against templates.                                  |
| [`docs_ignore`](wads.docs_ignore.html.md#module-wads.docs_ignore)                 | Remove the legacy `docs/*` line from a repo's `.gitignore` (i2mint/wads#249).                                                    |
| [`docs_redirects`](wads.docs_redirects.html.md#module-wads.docs_redirects)           | Redirect stubs for GitHub Pages sites whose project moved to another owner (i2mint/wads#248).                                    |
| [`fleet_migrate`](wads.fleet_migrate.html.md#module-wads.fleet_migrate)             | Batch migration helpers across the user's local Python ecosystem.                                                                |
| [`import_timing`](wads.import_timing.html.md#module-wads.import_timing)             | Time module imports warm, in a fresh interpreter (issue #207).                                                                   |
| [`install_skills`](wads.install_skills.html.md#module-wads.install_skills)           | Install wads Claude Code skills to ~/.claude/skills/ for global availability.                                                    |
| [`install_system_deps`](wads.install_system_deps.html.md#module-wads.install_system_deps) | Install system dependencies from [tool.wads.ops.\*] sections in pyproject.toml.                                                  |
| [`licence_check`](wads.licence_check.html.md#module-wads.licence_check)             | Audit the licence perimeter of a package's installed dependency closure.                                                         |
| [`licensing`](wads.licensing.html.md#module-wads.licensing)                     | Licensing                                                                                                                        |
| [`migration`](wads.migration.html.md#module-wads.migration)                     | Migration tools for converting old setuptools/CI configurations to modern formats.                                               |
| [`native_build`](wads.native_build.html.md#module-wads.native_build)               | Native (compiled-extension) builds: which repos get one, for which targets.                                                      |
| [`npm_config`](wads.npm_config.html.md#module-wads.npm_config)                   | Read NPM CI configuration from a `package.json` `wads.ci` block.                                                                 |
| [`npm_sitting`](wads.npm_sitting.html.md#module-wads.npm_sitting)                 | `wads npm-sitting PLAN`: everything npm wants the owner's hands for, in one sitting.                                             |
| [`npm_trust`](wads.npm_trust.html.md#module-wads.npm_trust)                     | `wads npm-trust`: find a repo's npm publishers and attach Trusted Publishers.                                                    |
| [`pack`](wads.pack.html.md#module-wads.pack)                               | Utils to package and publish.                                                                                                    |
| [`populate`](wads.populate.html.md#module-wads.populate)                       | Populate a package directory with useful packaging files.                                                                        |
| [`private_repo_ci`](wads.private_repo_ci.html.md#module-wads.private_repo_ci)         | How CI runs in the private repositories `setup_project` creates: a user setting.                                                 |
| [`profiles`](wads.profiles.html.md#module-wads.profiles)                       | Declarative generation *profiles* and *overlays* built on the engine.                                                            |
| [`project_setup`](wads.project_setup.html.md#module-wads.project_setup)             | Project setup utilities: name checking, GitHub operations, and orchestration.                                                    |
| [`repo_audit`](wads.repo_audit.html.md#module-wads.repo_audit)                   | Read-only health audit of a (wads-managed) Python repo.                                                                          |
| [`repo_visibility`](wads.repo_visibility.html.md#module-wads.repo_visibility)         | Who can read the repository a GitHub Actions run belongs to: public, private or unknown.                                         |
| [`scripts`](wads.scripts.html.md#module-wads.scripts)                         | CI and automation scripts for wads.                                                                                              |
| [`secrets_cli`](wads.secrets_cli.html.md#module-wads.secrets_cli)                 | `wads-secrets` — manage the CI secrets/env vars of a wads-managed repo.                                                          |
| [`setup_utils`](wads.setup_utils.html.md#module-wads.setup_utils)                 | Utilities for setting up packages based on pyproject.toml configuration.                                                         |
| [`subpackages`](wads.subpackages.html.md#module-wads.subpackages)                 | Release a second package that lives in a subdirectory of the repo (i2mint/wads#220).                                             |
| [`templating`](wads.templating.html.md#module-wads.templating)                   | Declarative, template-source-driven generation engine.                                                                           |
| [`toml_util`](wads.toml_util.html.md#module-wads.toml_util)                     | Utilities for reading and writing pyproject.toml files.                                                                          |
| [`undeclared_imports`](wads.undeclared_imports.html.md#module-wads.undeclared_imports)   | Find imports a project does not declare as dependencies, and prepare its `[tool.wads.ci]`.                                       |
| [`user_dirs`](wads.user_dirs.html.md#module-wads.user_dirs)                     | Platform-appropriate user directories for wads configuration and data.                                                           |
| [`util`](wads.util.html.md#module-wads.util)                               | wads util                                                                                                                        |
| [`version_sync`](wads.version_sync.html.md#module-wads.version_sync)               | One version number for a Python package and its npm twin (i2mint/wads#210).                                                      |
| [`workdirs`](wads.workdirs.html.md#module-wads.workdirs)                       | Temporary work directories that record their owner, and a sweep for the ones left behind.                                        |
