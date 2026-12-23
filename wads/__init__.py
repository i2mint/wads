"""
Console Scripts
---------------

To see available commands
::

    wads --help

"""

import os
import json

root_dir = os.path.dirname(__file__)
root_dir_name = os.path.basename(root_dir)
rjoin = lambda *paths: os.path.join(root_dir, *paths)

data_dir = rjoin("data")
licenses_json_path = rjoin(data_dir, "github_licenses.json")
setup_tpl_path = rjoin(data_dir, "setup_tpl")
pyproject_toml_tpl_path = rjoin(data_dir, "pyproject_toml_tpl.toml")
gitignore_tpl_path = rjoin(data_dir, ".gitignore_tpl")
gitattributes_tpl_path = rjoin(data_dir, ".gitattributes_tpl")
editorconfig_tpl_path = rjoin(data_dir, ".editorconfig_tpl")
github_ci_tpl_path = rjoin(data_dir, "github_ci_tpl.yml")
gitlab_ci_tpl_path = rjoin(data_dir, "gitlab_ci_tpl.yml")
github_ci_tpl_deploy_path = rjoin(data_dir, "github_ci_tpl_deploy.yml")
github_ci_tpl_publish_path = rjoin(data_dir, "github_ci_tpl_publish.yml")
# New CI workflow for 2025:
github_ci_publish_2025_path = rjoin(data_dir, "github_ci_publish_2025.yml")
# UV-based CI workflow — inline template (every job written out, except
# the native and subpackage releases, which it calls in i2mint/wads):
github_ci_uv_path = rjoin(data_dir, "github_ci_uv.yml")
# UV-based CI workflow — stub that calls the reusable workflow in i2mint/wads:
# this is the SSOT default for new projects since wads 0.1.82. The inline
# template is kept as an escape valve for repos that need to customize CI
# beyond what `[tool.wads.ci.*]` exposes.
github_ci_uv_stub_path = rjoin(data_dir, "github_ci_uv_stub.yml")
# Frontend profile templates (opt-in `populate --frontend <profile>`, #39).
# `js` (back-compat anchor):
package_json_tpl_path = rjoin(data_dir, "package_json_tpl.json")
github_ci_npm_stub_path = rjoin(data_dir, "github_ci_npm_stub.yml")
# `ts` (single-package TypeScript):
package_json_ts_tpl_path = rjoin(data_dir, "package_json_ts_tpl.json")
tsconfig_tpl_path = rjoin(data_dir, "tsconfig_tpl.json")
# Type-checks the tests with Node types, kept out of the library build (#215):
tsconfig_test_tpl_path = rjoin(data_dir, "tsconfig_test_tpl.json")
ts_index_tpl_path = rjoin(data_dir, "ts_index_tpl.ts")
ts_index_test_tpl_path = rjoin(data_dir, "ts_index_test_tpl.ts")
# `ts-monorepo` (pnpm workspaces + turbo):
pnpm_workspace_tpl_path = rjoin(data_dir, "pnpm_workspace_tpl.yaml")
turbo_tpl_path = rjoin(data_dir, "turbo_tpl.json")
package_json_monorepo_root_tpl_path = rjoin(
    data_dir, "package_json_monorepo_root_tpl.json"
)
tsconfig_base_tpl_path = rjoin(data_dir, "tsconfig_base_tpl.json")
package_json_monorepo_pkg_tpl_path = rjoin(
    data_dir, "package_json_monorepo_pkg_tpl.json"
)
tsconfig_monorepo_pkg_tpl_path = rjoin(data_dir, "tsconfig_monorepo_pkg_tpl.json")
# Tests-folder templates (opt-in `populate --create-tests`, addresses #4):
tests_init_tpl_path = rjoin(data_dir, "tests_init_tpl.py")
test_smoke_tpl_path = rjoin(data_dir, "test_smoke_tpl.py")
tests_util_tpl_path = rjoin(data_dir, "tests_util_tpl.py")
# Native-core templates (opt-in `populate --native <backend>`, #214): one folder per
# backend holding the files at their target paths (`tmpl_pkg` / `tmpl-pkg` tokens), plus
# `<backend>_pyproject.toml`, the pyproject tables that backend needs.
native_tpl_dir = rjoin(data_dir, "native")
bug_report_tpl_path = rjoin(data_dir, "bug_report_tpl.md")
feature_request_tpl_path = rjoin(data_dir, "feature_request_tpl.md")
pull_request_template_tpl_path = rjoin(data_dir, "pull_request_template_tpl.md")
dependabot_tpl_path = rjoin(data_dir, "dependabot_tpl.yml")

pkg_dir = os.path.dirname(root_dir)
pkg_join = lambda *paths: os.path.join(pkg_dir, *paths)

# TODO: Change to use ini format? (Or yaml or toml?)
wads_configs_file = os.getenv("WADS_CONFIGS_FILE", rjoin(data_dir, "wads_configs.json"))
try:
    with open(wads_configs_file, encoding="utf-8") as _f:
        wads_configs = json.load(_f)
    del _f
except FileNotFoundError:
    wads_configs = {
        "populate_dflts": {
            "description": "There is a bit of an air of mystery around this project...",
            "root_url": None,
            "author": None,
            "license": "mit",
            "description_file": "README.md",
            "long_description": "file:README.md",
            "long_description_content_type": "text/markdown",
            "keywords": None,
            "install_requires": None,
            "verbose": None,
            "version": "0.0.1",
            "project_type": "lib",
        }
    }

pkg_path_names = (".gitignore", "setup.py")

from wads.populate import populate_pkg_dir
