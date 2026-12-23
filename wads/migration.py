"""
Migration tools for converting old setuptools/CI configurations to modern formats.

This module provides functions to migrate:
- setup.cfg files to pyproject.toml (hatching format)
- Old GitHub CI workflows to modern 2025 format

Key Functions:
    migrate_setuptools_to_hatching: Convert setup.cfg to pyproject.toml
    migrate_github_ci_old_to_new: Convert old CI scripts to new format

Example:
    >>> from wads.migration import migrate_setuptools_to_hatching
    >>> # From a file (use actual file path)
    >>> pyproject = migrate_setuptools_to_hatching('setup.cfg')  # doctest: +SKIP
    >>>
    >>> # From a dict with complete metadata
    >>> cfg = {
    ...     'metadata': {
    ...         'name': 'myproject',
    ...         'version': '0.1.0',
    ...         'description': 'A sample project',
    ...         'url': 'https://github.com/user/myproject',
    ...         'license': 'MIT'
    ...     }
    ... }
    >>> result = migrate_setuptools_to_hatching(cfg)
    >>> 'name = "myproject"' in result
    True
"""

import os
import re
import sys
import warnings
from typing import Union, Mapping, Callable, Optional
from pathlib import Path
from configparser import ConfigParser
from io import StringIO

# Import toml reading/writing utilities
if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomli as tomllib
    except ImportError:
        raise ImportError(
            "tomli is required for Python < 3.11. Install with: pip install tomli"
        )

try:
    import tomli_w
except ImportError:
    raise ImportError(
        "tomli_w is required for writing TOML. Install with: pip install tomli_w"
    )

from wads import (
    pyproject_toml_tpl_path,
    github_ci_tpl_publish_path,
    github_ci_publish_2025_path,
    github_ci_uv_path,
    github_ci_uv_stub_path,
)
from wads.scripts.export_ci_env import PUBLISH_ONLY_SECRETS


# --------------------------------------------------------------------------------------
# MANIFEST.in parsing and migration
# --------------------------------------------------------------------------------------


def _parse_manifest_in(filepath: str) -> dict:
    """
    Parse MANIFEST.in file and extract directives.

    Returns a dict with:
        - directives: list of (command, patterns) tuples
        - needs_migration: bool
        - recommendations: list of strings
    """
    if not os.path.isfile(filepath):
        return {"directives": [], "needs_migration": False, "recommendations": []}

    directives = []
    with open(filepath, "r") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            if len(parts) >= 1:
                command = parts[0]
                pattern = parts[1] if len(parts) > 1 else ""
                directives.append((command, pattern))

    if not directives:
        return {"directives": [], "needs_migration": False, "recommendations": []}

    # Analyze directives and generate recommendations
    recommendations = []
    include_patterns = []
    exclude_patterns = []

    for command, pattern in directives:
        if command in ("include", "recursive-include", "graft"):
            include_patterns.append(pattern)
        elif command in ("exclude", "recursive-exclude", "prune", "global-exclude"):
            exclude_patterns.append(pattern)

    # Generate Hatchling configuration suggestions
    if include_patterns or exclude_patterns:
        recommendations.append(
            "MANIFEST.in detected. With Hatchling, package data is handled differently."
        )

        if include_patterns:
            example_includes = "\n  ".join(f'"{p}",' for p in include_patterns[:3])
            if len(include_patterns) > 3:
                example_includes += "\n  # ... and more"
            recommendations.append(
                f"To include extra files, add to pyproject.toml:\n"
                f"[tool.hatch.build.targets.wheel]\n"
                f"include = [\n  {example_includes}\n]"
            )

        if exclude_patterns:
            example_excludes = "\n  ".join(f'"{p}",' for p in exclude_patterns[:3])
            if len(exclude_patterns) > 3:
                example_excludes += "\n  # ... and more"
            recommendations.append(
                f"To exclude files, add to pyproject.toml:\n"
                f"[tool.hatch.build.targets.wheel]\n"
                f"exclude = [\n  {example_excludes}\n]"
            )

        recommendations.append(
            "Note: Hatchling includes all package files by default. "
            "Only use explicit include/exclude if you need non-default behavior."
        )

    return {
        "directives": directives,
        "needs_migration": len(directives) > 0,
        "recommendations": recommendations,
    }


def analyze_manifest_in(manifest_path: Union[str, Path]) -> dict:
    """
    Analyze MANIFEST.in file and provide migration guidance for Hatchling.

    Args:
        manifest_path: Path to MANIFEST.in file

    Returns:
        Dictionary with:
            - exists: bool - whether file exists
            - needs_migration: bool - whether migration is needed
            - directives: list of (command, pattern) tuples
            - recommendations: list of strings with migration guidance
            - hatchling_config: suggested pyproject.toml configuration

    Example:
        >>> # If MANIFEST.in doesn't exist
        >>> result = analyze_manifest_in('nonexistent/MANIFEST.in')
        >>> result['exists']
        False
        >>> result['needs_migration']
        False
    """
    manifest_path = str(manifest_path)

    if not os.path.isfile(manifest_path):
        return {
            "exists": False,
            "needs_migration": False,
            "directives": [],
            "recommendations": [],
            "hatchling_config": None,
        }

    parsed = _parse_manifest_in(manifest_path)

    # Build suggested hatchling config
    hatchling_config = None
    if parsed["needs_migration"]:
        include_patterns = []
        exclude_patterns = []

        for command, pattern in parsed["directives"]:
            if command in ("include", "recursive-include", "graft"):
                # Convert MANIFEST.in patterns to hatchling patterns
                if command == "graft":
                    # graft dir -> include dir/**/*
                    include_patterns.append(f"{pattern}/**/*")
                elif command == "recursive-include":
                    # recursive-include dir pattern -> dir/**/pattern
                    parts = pattern.split(None, 1)
                    if len(parts) == 2:
                        dir_path, file_pattern = parts
                        include_patterns.append(f"{dir_path}/**/{file_pattern}")
                    else:
                        include_patterns.append(pattern)
                else:
                    include_patterns.append(pattern)
            elif command in ("exclude", "recursive-exclude", "prune", "global-exclude"):
                if command == "prune":
                    exclude_patterns.append(f"{pattern}/")
                elif command == "global-exclude":
                    exclude_patterns.append(f"**/{pattern}")
                elif command == "recursive-exclude":
                    parts = pattern.split(None, 1)
                    if len(parts) == 2:
                        dir_path, file_pattern = parts
                        exclude_patterns.append(f"{dir_path}/**/{file_pattern}")
                    else:
                        exclude_patterns.append(pattern)
                else:
                    exclude_patterns.append(pattern)

        config_parts = []
        if include_patterns:
            includes = ",\n  ".join(f'"{p}"' for p in include_patterns)
            config_parts.append(f"include = [\n  {includes}\n]")
        if exclude_patterns:
            excludes = ",\n  ".join(f'"{p}"' for p in exclude_patterns)
            config_parts.append(f"exclude = [\n  {excludes}\n]")

        if config_parts:
            hatchling_config = "[tool.hatch.build.targets.wheel]\n" + "\n".join(
                config_parts
            )

    return {
        "exists": True,
        "needs_migration": parsed["needs_migration"],
        "directives": parsed["directives"],
        "recommendations": parsed["recommendations"],
        "hatchling_config": hatchling_config,
    }


# --------------------------------------------------------------------------------------
# Setup.cfg to pyproject.toml migration
# --------------------------------------------------------------------------------------


class MigrationError(ValueError):
    """Raised when migration cannot be completed due to missing or unmapped data."""

    pass


def _parse_setup_cfg_string(content: str) -> dict:
    """Parse setup.cfg content string into a dictionary."""
    parser = ConfigParser()
    parser.read_string(content)

    result = {}
    for section in parser.sections():
        result[section] = dict(parser.items(section))
    return result


def _read_setup_cfg_file(filepath: str) -> dict:
    """Read and parse a setup.cfg file."""
    parser = ConfigParser()
    parser.read(filepath)

    result = {}
    for section in parser.sections():
        result[section] = dict(parser.items(section))
    return result


def _normalize_setup_cfg_input(setup_cfg: Union[str, Mapping]) -> dict:
    """
    Normalize setup_cfg input to a dictionary.

    Args:
        setup_cfg: Either a file path, file content string, or dict

    Returns:
        Dictionary representation of setup.cfg contents

    >>> cfg = _normalize_setup_cfg_input({'metadata': {'name': 'test'}})
    >>> cfg['metadata']['name']
    'test'
    """
    if isinstance(setup_cfg, Mapping):
        return dict(setup_cfg)

    # It's a string - either path or content
    if os.path.isfile(setup_cfg):
        return _read_setup_cfg_file(setup_cfg)
    else:
        # Assume it's the content itself
        return _parse_setup_cfg_string(setup_cfg)


def _extract_metadata_value(cfg: dict, *keys, default=None):
    """
    Extract value from setup.cfg dict trying multiple possible keys.

    >>> cfg = {'metadata': {'name': 'myproject'}}
    >>> _extract_metadata_value(cfg, 'name')
    'myproject'
    """
    metadata = cfg.get("metadata", {})
    for key in keys:
        if key in metadata:
            return metadata[key]
    return default


def _extract_options_value(cfg: dict, *keys, default=None):
    """Extract value from [options] section trying multiple possible keys."""
    options = cfg.get("options", {})
    for key in keys:
        if key in options:
            value = options[key]
            # Handle multi-line values (common in install_requires, keywords, etc.)
            if isinstance(value, str) and "\n" in value:
                # Split and clean
                items = [
                    line.strip() for line in value.strip().split("\n") if line.strip()
                ]
                return items if items else default
            return value
    return default


def _parse_list_field(value: Optional[str]) -> list:
    """Parse a multi-line or comma-separated string field into a list."""
    if not value:
        return []

    if isinstance(value, list):
        return value

    # Handle multi-line format (common in setup.cfg)
    if "\n" in value:
        return [line.strip() for line in value.strip().split("\n") if line.strip()]

    # Handle comma-separated format
    if "," in value:
        return [item.strip() for item in value.split(",") if item.strip()]

    # Single value
    return [value.strip()] if value.strip() else []


# Transformation rules: each rule takes the setup.cfg dict and returns the value for that field
def _rule_project_name(cfg: dict) -> str:
    """Extract project name."""
    return _extract_metadata_value(cfg, "name")


def _rule_project_version(cfg: dict) -> str:
    """Extract project version."""
    return _extract_metadata_value(cfg, "version")


def _rule_project_description(cfg: dict) -> str:
    """Extract project description."""
    return _extract_metadata_value(cfg, "description", default="")


def _rule_project_url(cfg: dict) -> str:
    """Extract project URL."""
    return _extract_metadata_value(cfg, "url", "home_page")


def _rule_project_license(cfg: dict) -> str:
    """Extract license identifier."""
    # Normalised (to an SPDX id where one is certain) by ``pep639_license`` when the
    # pyproject is written: the one alias map, so no variant is guessed here.
    return _extract_metadata_value(cfg, "license")


def _rule_project_keywords(cfg: dict) -> list:
    """Extract keywords as list."""
    keywords = _extract_metadata_value(cfg, "keywords", default="")
    return _parse_list_field(keywords)


def _rule_project_authors(cfg: dict) -> list:
    """Extract authors list."""
    author = _extract_metadata_value(cfg, "author")
    author_email = _extract_metadata_value(cfg, "author_email", "author-email")

    if author or author_email:
        author_dict = {}
        if author:
            author_dict["name"] = author
        if author_email:
            author_dict["email"] = author_email
        return [author_dict]
    return []


def _rule_project_dependencies(cfg: dict) -> list:
    """Extract install_requires as dependencies."""
    deps = _extract_options_value(cfg, "install_requires", default="")
    parsed = _parse_list_field(deps)
    # Filter out placeholder/invalid dependencies
    return [d for d in parsed if d and not d.startswith("this_does_not_exist")]


def _rule_project_optional_dependencies(cfg: dict) -> dict:
    """Extract extras_require as optional-dependencies."""
    extras = cfg.get("options.extras_require", {})
    if not extras:
        return {}

    result = {}
    for key, value in extras.items():
        result[key] = _parse_list_field(value)
    return result


def _rule_project_entry_points(cfg: dict) -> dict:
    """Extract console_scripts from entry_points."""
    entry_points = cfg.get("options.entry_points", {})
    if not entry_points:
        return {}

    console_scripts = entry_points.get("console_scripts", "")
    if not console_scripts:
        return {}

    scripts = _parse_list_field(console_scripts)
    if scripts:
        return {"console_scripts": scripts}
    return {}


# Global rules dictionary mapping field paths to extraction functions
setup_cfg_to_pyproject_toml_rules = {
    "project.name": _rule_project_name,
    "project.version": _rule_project_version,
    "project.description": _rule_project_description,
    "project.url": _rule_project_url,
    "project.license": _rule_project_license,
    "project.keywords": _rule_project_keywords,
    "project.authors": _rule_project_authors,
    "project.dependencies": _rule_project_dependencies,
    "project.optional-dependencies": _rule_project_optional_dependencies,
    "project.scripts": _rule_project_entry_points,
}


def _load_pyproject_template() -> str:
    """Load the pyproject.toml template."""
    with open(pyproject_toml_tpl_path, "r") as f:
        return f.read()


def _apply_rules_to_extract_values(cfg: dict, rules: dict) -> dict:
    """
    Apply extraction rules to setup.cfg dict to get pyproject.toml values.

    Returns a nested dictionary structure matching pyproject.toml layout.
    """
    result = {}

    for field_path, rule_func in rules.items():
        value = rule_func(cfg)
        if value is not None and value != [] and value != {}:
            # Build nested dict structure from dot-separated path
            parts = field_path.split(".")
            current = result
            for part in parts[:-1]:
                if part not in current:
                    current[part] = {}
                current = current[part]
            current[parts[-1]] = value

    return result


def _testpaths_without_tests_dir(
    project_dir: Optional[Union[str, Path]], name: str
) -> Optional[list]:
    """The ``testpaths`` to write when *project_dir* has no ``tests/``, else ``None``.

    The template's ``["tests"]`` names a directory that a doctest-only repo does not
    have, and pytest then silently collects from the rootdir instead -- importing
    ``docsrc/conf.py`` and anything else lying around (i2mint/wads#52). Pointing at the
    package collects exactly its doctests, which that fallback was already collecting,
    so this narrows collection and never widens it. ``None`` (keep the template) when
    the directory is unknown, ``tests/`` exists, or no package directory is found.

    >>> import tempfile
    >>> d = Path(tempfile.mkdtemp()); (d / 'my_pkg').mkdir()
    >>> _ = (d / 'my_pkg' / '__init__.py').write_text('')
    >>> _testpaths_without_tests_dir(d, 'my-pkg')
    ['my_pkg']
    >>> (d / 'tests').mkdir(); _testpaths_without_tests_dir(d, 'my-pkg') is None
    True
    """
    if project_dir is None:
        return None
    root = Path(project_dir)
    if (root / "tests").is_dir():
        return None
    import_name = name.replace("-", "_").replace(".", "_")
    for candidate in (Path(import_name), Path("src") / import_name):
        if (root / candidate / "__init__.py").is_file():
            return [candidate.as_posix()]
    return None


_OLD_CONF_READS_SETUP_CFG = re.compile(r"/\s*['\"]setup\.cfg['\"]")


def git_remote_https_url(project_dir: Union[str, Path, None]) -> Optional[str]:
    """The ``origin`` remote of *project_dir* as an ``https://`` URL, or ``None``.

    >>> git_remote_https_url(None) is None
    True
    """
    if project_dir is None:
        return None
    import subprocess

    try:
        top = subprocess.run(
            ["git", "-C", str(project_dir), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        # Only the project's own repo: git would otherwise walk up to a parent repo.
        if (
            top.returncode != 0
            or Path(top.stdout.strip()).resolve() != Path(project_dir).resolve()
        ):
            return None
        out = subprocess.run(
            ["git", "-C", str(project_dir), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    url = out.stdout.strip() if out.returncode == 0 else ""
    if not url:
        return None
    from urllib.parse import urlsplit

    if re.match(r"^[\w.-]+@[\w.-]+:(?!//)", url):  # scp-like: git@host:user/repo.git
        host, path = url.split("@", 1)[1].split(":", 1)
    else:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https", "ssh", "git") or not parts.hostname:
            return None
        host, path = parts.hostname, parts.path  # drops credentials and any port
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[: -len(".git")]
    return f"https://{host}/{path}" if path else None


def stale_docsrc(project_dir: Union[str, Path]) -> Optional[Path]:
    """Return ``docsrc/`` if its ``conf.py`` (old wads template) reads ``setup.cfg``.

    Migration removes ``setup.cfg``, so such a conf.py makes the docs job fail with
    ``FileNotFoundError: setup.cfg``; epythet regenerates a working ``docsrc`` once
    the directory is gone.

    >>> stale_docsrc('/nonexistent-dir') is None
    True
    """
    conf = Path(project_dir) / "docsrc" / "conf.py"
    try:
        text = conf.read_text()
    except OSError:
        return None
    # The old template builds the path ``... / "setup.cfg"``; current epythet confs only
    # mention setup.cfg in a docstring and must not match.
    return conf.parent if _OLD_CONF_READS_SETUP_CFG.search(text) else None


def _warn_stale_docsrc(
    project_dir: Union[str, Path], *, remove: bool = False, offer_flag: bool = True
) -> None:
    """Tell the user about a stale ``docsrc/``; with *remove*, ``git rm -r`` it."""
    docsrc = stale_docsrc(project_dir)
    if docsrc is None:
        return
    if remove:
        import subprocess

        done = subprocess.run(
            ["git", "-C", str(project_dir), "rm", "-r", "-q", "docsrc"],
            capture_output=True,
            text=True,
        )
        if done.returncode == 0:
            print("✓ Removed stale docsrc/ (epythet regenerates it in CI)")
            return
        print(f"Could not git rm docsrc/: {done.stderr.strip()}", file=sys.stderr)
    print(
        f"Warning: {docsrc}/conf.py reads setup.cfg, which migration removes, so the "
        f"docs job will fail. Remove it and let epythet regenerate it: "
        f"`git rm -r docsrc`"
        + (" (or `setup-to-pyproject --remove-stale-docsrc`)." if offer_flag else "."),
        file=sys.stderr,
    )


def _warn_undeclared_imports(project_dir: Union[str, Path]) -> None:
    """Warn (stderr) about imports the project's pyproject.toml does not declare.

    A static scan, warning only: see :mod:`wads.undeclared_imports`.
    """
    from wads.undeclared_imports import format_undeclared_imports, undeclared_imports

    try:
        message = format_undeclared_imports(undeclared_imports(project_dir))
    except Exception as error:  # a diagnostic aid must never fail a migration
        print(f"(skipped the undeclared-imports check: {error})", file=sys.stderr)
        return
    if message:
        print(message, file=sys.stderr)


def migrate_setuptools_to_hatching(
    setup_cfg: Union[str, Mapping],
    defaults: Optional[dict] = None,
    *,
    rules: Optional[dict] = None,
    project_dir: Optional[Union[str, Path]] = None,
) -> str:
    """
    Migrate setup.cfg to pyproject.toml format using hatching.

    Args:
        setup_cfg: Either a file path, file content string, or dict of setup.cfg
        defaults: Default values to use for missing required fields
        rules: Custom transformation rules (defaults to setup_cfg_to_pyproject_toml_rules)
        project_dir: The project directory, consulted only to pick ``testpaths``: with no
            ``tests/`` there, they point at the package so CI collects its doctests
            and nothing else. Defaults to the directory of *setup_cfg* when it is a
            file path; ``None`` keeps the template's ``["tests"]``.

    Returns:
        String content of the generated pyproject.toml

    Raises:
        MigrationError: If required fields are missing or unmapped data exists

    Example:
        >>> # From file path
        >>> pyproject = migrate_setuptools_to_hatching('setup.cfg')  # doctest: +SKIP
        >>>
        >>> # From dict with all required fields
        >>> cfg = {
        ...     'metadata': {
        ...         'name': 'myproj',
        ...         'version': '0.1.0',
        ...         'description': 'My project',
        ...         'url': 'https://github.com/user/myproj',
        ...         'license': 'MIT'
        ...     }
        ... }
        >>> result = migrate_setuptools_to_hatching(cfg)
        >>> 'name = "myproj"' in result
        True
        >>>
        >>> # With defaults for missing fields
        >>> minimal = {'metadata': {'name': 'test', 'version': '1.0'}}
        >>> result = migrate_setuptools_to_hatching(
        ...     minimal,
        ...     defaults={
        ...         'description': 'Test project',
        ...         'url': 'https://test.com',
        ...         'license': 'MIT'
        ...     }
        ... )
        >>> 'name = "test"' in result
        True
    """
    if defaults is None:
        defaults = {}

    if rules is None:
        rules = setup_cfg_to_pyproject_toml_rules

    # Normalize input to dict
    cfg = _normalize_setup_cfg_input(setup_cfg)

    # Load template
    template = _load_pyproject_template()

    # Apply rules to extract values
    extracted = _apply_rules_to_extract_values(cfg, rules)

    if (
        project_dir is None
        and isinstance(setup_cfg, (str, os.PathLike))
        and os.path.isfile(setup_cfg)
    ):
        project_dir = Path(setup_cfg).resolve().parent

    # url: setup.cfg url/home_page, then defaults, then the old wads ``root_url`` (an
    # org root: the project URL is root_url/name), then the git remote.
    if not (extracted.get("project", {}).get("url") or defaults.get("url")):
        name = extracted.get("project", {}).get("name") or defaults.get("name")
        root_url = _extract_metadata_value(cfg, "root_url")
        if root_url and name:
            derived = f"{root_url.rstrip('/')}/{name}"
        else:
            derived = git_remote_https_url(project_dir)
        if derived:
            defaults = {**defaults, "url": derived}

    # Required placeholders in template
    required_fields = {
        "name": extracted.get("project", {}).get("name") or defaults.get("name"),
        "version": extracted.get("project", {}).get("version")
        or defaults.get("version"),
        "description": extracted.get("project", {}).get("description")
        or defaults.get("description", ""),
        "url": extracted.get("project", {}).get("url") or defaults.get("url", ""),
        "license": extracted.get("project", {}).get("license")
        or defaults.get("license", "MIT"),
    }

    # Check for missing required fields
    missing = [k for k, v in required_fields.items() if not v]
    if missing:
        raise MigrationError(
            f"Missing required fields: {missing}. "
            f"Provide them in setup.cfg or via the defaults parameter "
            f"(a missing url is taken from the git remote when there is one)."
        )

    # Parse the template as TOML (it has placeholders but is valid TOML structure)
    pyproject_dict = tomllib.loads(template)

    # Replace placeholder values with actual values
    if "project" not in pyproject_dict:
        pyproject_dict["project"] = {}

    pyproject_dict["project"]["name"] = required_fields["name"]
    pyproject_dict["project"]["version"] = required_fields["version"]
    pyproject_dict["project"]["description"] = required_fields["description"]
    from wads.toml_util import pep639_license

    pyproject_dict["project"]["license"] = pep639_license(required_fields["license"])
    if isinstance(required_fields["license"], str) and isinstance(
        pyproject_dict["project"]["license"], dict
    ):
        warnings.warn(
            f"License {required_fields['license']!r} could not be normalised to an "
            f"SPDX expression, so it is kept as a table ({{text = ...}}); set "
            f"[project].license to an SPDX expression (e.g. BSD-3-Clause) once you "
            f"know which licence it is.",
            stacklevel=2,
        )

    if "urls" not in pyproject_dict["project"]:
        pyproject_dict["project"]["urls"] = {}
    pyproject_dict["project"]["urls"]["Homepage"] = required_fields["url"]

    # Merge extracted values
    project_section = extracted.get("project", {})

    # Add keywords if present
    if "keywords" in project_section and project_section["keywords"]:
        pyproject_dict["project"]["keywords"] = project_section["keywords"]

    # Add authors if present
    if "authors" in project_section and project_section["authors"]:
        pyproject_dict["project"]["authors"] = project_section["authors"]

    # Add dependencies if present
    if "dependencies" in project_section and project_section["dependencies"]:
        pyproject_dict["project"]["dependencies"] = project_section["dependencies"]

    # Add optional dependencies if present
    if (
        "optional-dependencies" in project_section
        and project_section["optional-dependencies"]
    ):
        pyproject_dict["project"]["optional-dependencies"] = project_section[
            "optional-dependencies"
        ]

    # Add scripts/entry points if present
    if "scripts" in project_section and project_section["scripts"]:
        if "console_scripts" in project_section["scripts"]:
            pyproject_dict["project"]["scripts"] = {}
            for script in project_section["scripts"]["console_scripts"]:
                if "=" in script:
                    name, target = script.split("=", 1)
                    pyproject_dict["project"]["scripts"][name.strip()] = target.strip()

    testpaths = _testpaths_without_tests_dir(project_dir, required_fields["name"])
    if testpaths is not None:
        ini = pyproject_dict.setdefault("tool", {}).setdefault("pytest", {})
        ini.setdefault("ini_options", {})["testpaths"] = testpaths

    # Convert back to TOML string
    from io import BytesIO

    output = BytesIO()
    # Write with tomli_w for consistent formatting
    tomli_w.dump(pyproject_dict, output)

    return output.getvalue().decode("utf-8")


# --------------------------------------------------------------------------------------
# GitHub CI migration
# --------------------------------------------------------------------------------------


def _load_ci_template(filepath: str) -> str:
    """Load CI template file."""
    with open(filepath, "r") as f:
        return f.read()


def _extract_project_name_from_ci(old_ci_content: str) -> Optional[str]:
    """Extract PROJECT_NAME from old CI script."""
    for line in old_ci_content.split("\n"):
        if "PROJECT_NAME:" in line and "#PROJECT_NAME#" in line:
            return None  # Placeholder not filled
        elif "PROJECT_NAME:" in line:
            parts = line.split(":", 1)
            if len(parts) == 2:
                name = parts[1].strip()
                # Remove comments
                if "#" in name:
                    name = name.split("#")[0].strip()
                return name
    return None


def migrate_github_ci_old_to_new(
    old_ci: Union[str, Path],
    defaults: Optional[dict] = None,
) -> str:
    """
    Migrate old GitHub CI script to new 2025 format.

    Args:
        old_ci: Path to old CI file or its content as string
        defaults: Default values for missing fields (e.g., {'project_name': 'myproject'})

    Returns:
        String content of the new CI script

    Raises:
        MigrationError: If unmapped elements exist or required fields are missing

    Note:
        The 2025 CI template is fully config-driven via pyproject.toml.
        Migration now primarily involves setting up proper [tool.wads.ci] configuration
        rather than doing template substitution. For new projects, use populate_pkg_dir()
        to generate proper configuration.

    Example:
        >>> # Migration is now about configuration, not template substitution
        >>> # For new projects, use populate_pkg_dir() instead
        >>> # Old migration approach with placeholders is deprecated
        >>> pass  # doctest: +SKIP
    """
    if defaults is None:
        defaults = {}

    # Read old CI content
    if isinstance(old_ci, Path):
        old_ci = str(old_ci)

    if os.path.isfile(old_ci):
        with open(old_ci, "r") as f:
            old_content = f.read()
    else:
        old_content = old_ci

    # Load new template
    new_template = _load_ci_template(github_ci_publish_2025_path)

    # Extract project name
    project_name = _extract_project_name_from_ci(old_content)
    if not project_name:
        project_name = defaults.get("project_name")

    if not project_name:
        raise MigrationError(
            "Could not extract PROJECT_NAME from old CI script. "
            "Provide it via defaults={'project_name': 'yourproject'}"
        )

    # Check for elements in old CI that might not be in new template
    # This is a basic check - you can expand this based on specific needs
    old_has_setuptools = "setuptools" in old_content.lower()
    old_has_pylint = "pylint" in old_content.lower()

    warnings = []
    if old_has_setuptools:
        warnings.append("Old CI uses setuptools - ensure pyproject.toml is ready")
    if old_has_pylint:
        warnings.append("Old CI uses pylint - new CI uses ruff for linting")

    # Replace project name placeholder
    result = new_template.replace("#PROJECT_NAME#", project_name)

    # Add warnings as comments if any
    if warnings:
        warning_text = "\n".join(f"# MIGRATION NOTE: {w}" for w in warnings)
        # Insert after the first line (name: ...)
        lines = result.split("\n")
        lines.insert(1, warning_text)
        result = "\n".join(lines)

    return result


def migrate_ci_to_uv(
    old_ci: Union[str, Path],
    *,
    defaults: Optional[dict] = None,
):
    """Migrate a CI workflow (old or 2025 format) to the uv-based template.

    Since the uv template reads all configuration from pyproject.toml
    (via the read-ci-config action), the migration is straightforward:
    replace the workflow file with the uv template.

    Args:
        old_ci: Path to the existing CI workflow file, or its content as a string.
        defaults: Optional dict with 'project_name' if it cannot be extracted
            from the old CI file.

    Returns:
        The uv CI template content as a string.

    Example:
        >>> result = migrate_ci_to_uv('name: CI\\non: push')
        >>> 'astral-sh/setup-uv' in result
        True
        >>> 'build-dist-uv' in result
        True
    """
    if defaults is None:
        defaults = {}

    # Read old CI content (for analysis/warnings only)
    if isinstance(old_ci, Path):
        old_ci = str(old_ci)

    if os.path.isfile(old_ci):
        with open(old_ci, "r") as f:
            old_content = f.read()
    else:
        old_content = old_ci

    # Load uv template
    new_template = _load_ci_template(github_ci_uv_path)

    # Apply template substitutions (#ENV_BLOCK#, etc.) using CIConfig.
    # CIConfig reads pyproject.toml when found in/above the workflow's directory.
    # When [tool.wads.ci] is absent, CIConfig still provides a sensible project_name
    # from [project], so the env: block always renders something valid.
    substitutions = None
    ci_config = None
    if os.path.isfile(old_ci):
        repo_dir = os.path.dirname(os.path.abspath(old_ci))
        # Walk up to find pyproject.toml (typical layout: repo/.github/workflows/ci.yml)
        for _ in range(4):
            candidate = os.path.join(repo_dir, "pyproject.toml")
            if os.path.isfile(candidate):
                try:
                    from wads.ci_config import CIConfig

                    ci_config = CIConfig.from_file(candidate)
                    substitutions = ci_config.to_ci_template_substitutions()
                except Exception:
                    pass
                break
            parent = os.path.dirname(repo_dir)
            if parent == repo_dir:
                break
            repo_dir = parent
    if substitutions is not None:
        for placeholder, value in substitutions.items():
            new_template = new_template.replace(placeholder, value)
    else:
        # No pyproject.toml found -> minimal default so yaml stays valid
        from wads.ci_config import render_minimal_env_placeholders

        fallback_name = (
            defaults.get("project_name")
            or _extract_project_name_from_ci(old_content)
            or "PLACEHOLDER"
        )
        new_template = render_minimal_env_placeholders(new_template, fallback_name)

    # Analyze old CI for migration warnings
    warnings = []
    if "setuptools" in old_content.lower():
        warnings.append(
            "Old CI uses setuptools - ensure pyproject.toml with "
            "[tool.wads.ci] is ready"
        )
    if "pylint" in old_content.lower():
        warnings.append("Old CI uses pylint - new CI uses ruff for linting")
    if "PYPI_USERNAME" in old_content and "UV_PUBLISH_TOKEN" not in old_content:
        warnings.append(
            "PyPI auth changed: set secrets.PYPI_PASSWORD to a PyPI API token "
            "(uv publish uses UV_PUBLISH_TOKEN, mapped from PYPI_PASSWORD)"
        )
    if "setup.cfg" in old_content:
        warnings.append(
            "Old CI references setup.cfg - ensure project is migrated to "
            "pyproject.toml first (use: wads-migrate setup-to-pyproject)"
        )
    if ci_config is not None and ci_config.env_vars_all:
        warnings.append(
            "Secret-backed env vars are now scoped to the test jobs "
            "(issue #61) - the publish and github-pages jobs no longer see "
            "them (parity with the reusable workflow). If your docs build "
            "imports modules that read these vars at import time, make the "
            "reads tolerate absence or use [tool.wads.ci.env].defaults"
        )

    result = new_template

    # Add warnings as comments if any
    if warnings:
        warning_text = "\n".join(f"# MIGRATION NOTE: {w}" for w in warnings)
        lines = result.split("\n")
        lines.insert(1, warning_text)
        result = "\n".join(lines)

    return result


def migrate_ci_to_stub(
    old_ci: Union[str, Path] = None,
    *,
    pin: str = "@master",
    transport: Optional[str] = None,
    trigger_mode: Optional[str] = None,
    run_ci_marker: Optional[str] = None,
    paths: Optional[list] = None,
    secret_names: Optional[list] = None,
) -> str:
    """Return the SSOT stub CI workflow that calls i2mint/wads's reusable uv-ci.

    The stub is ~5 lines and replaces a repo's full inline CI with a single
    `uses:` of `i2mint/wads/.github/workflows/uv-ci.yml`. All per-repo
    configuration continues to come from `[tool.wads.ci.*]` in
    `pyproject.toml` — the reusable workflow reads it via the
    `i2mint/wads/actions/read-ci-config` action.

    Args:
        old_ci: Optional path or content of the existing CI workflow. Used to
            locate a nearby pyproject.toml, whose ``[tool.wads.ci.env]`` decides
            which secrets the default named transport passes.
        pin: The wads ref the stub points at. Defaults to ``"@master"``
            (floats with wads). For release-sensitive repos, pin to a tag,
            e.g. ``pin="@0.2.15"`` (wads tags have no ``v`` prefix). With the
            JSON transport the pinned ref's ``uv-ci.yml`` must declare
            ``WADS_CI_SECRETS_JSON`` (releases after 0.2.14) — pinning an
            older tag produces a workflow GitHub rejects at parse time, so a
            warning is emitted for any non-master JSON pin. Must start with
            ``"@"``.
        transport: ``None`` (default) writes the named transport — converting
            a JSON-transport stub at ``old_ci`` — unless the repo declares
            secret names outside the wads superset, in which case it writes
            the JSON transport (a named stub passing them could not start)
            and says so on stderr. ``"named"`` passes an explicit subset
            (PYPI_PASSWORD + the [tool.wads.ci.env]-declared secrets); every
            name must be in the wads superset or GitHub rejects the workflow
            at parse time (issue #63), so out-of-superset names are left out
            of the stub with a note (#107). Names recorded in
            ``[tool.wads.ci.env].variables`` are repository variables and are
            never passed. ``"json"`` (opt-in) passes the repo's whole secrets
            context as one ``WADS_CI_SECRETS_JSON`` secret, so any secret name
            works, but every secret the repo can read reaches the called
            workflow and GitHub's malicious-workflow scanner may hold its runs
            (``action_required``, zero jobs; issues #74, #88, #101), which is
            why it is not the default.
        trigger_mode: ``"auto"`` or ``"on-demand"``. ``None`` (default) takes
            ``[tool.wads.ci.trigger].mode`` from the pyproject.toml of the repo
            holding ``old_ci`` (``"auto"`` when there is none). On-demand stubs
            run nothing unless the commit subject carries the run-ci marker or
            the run is a ``workflow_dispatch``; see :mod:`wads.ci_trigger`.
        run_ci_marker: The on-demand marker; ``None`` takes it from the same
            pyproject (default ``"[run ci]"``).
        paths: The ``paths:`` filter that keeps the repo's npm components out of
            the Python CI (i2mint/wads#209); ``None`` derives it from the repo
            holding ``old_ci`` (none when ``old_ci`` is not a file).
        secret_names: The secrets the repo needs (:meth:`CIConfig.stub_secret_names`);
            ``None`` reads them from the repo holding ``old_ci``.

    Returns:
        The stub workflow content as a string.

    Example:
        >>> stub = migrate_ci_to_stub()
        >>> 'i2mint/wads/.github/workflows/uv-ci.yml@master' in stub
        True
        >>> 'PYPI_PASSWORD: ${{ secrets.PYPI_PASSWORD }}' in stub
        True
        >>> 'toJSON(secrets)' in stub
        False
        >>> pinned = migrate_ci_to_stub(pin='@0.2.15')
        >>> 'uv-ci.yml@0.2.15' in pinned
        True
        >>> as_json = migrate_ci_to_stub(transport='json')
        >>> 'WADS_CI_SECRETS_JSON: ${{ toJSON(toJSON(secrets)) }}' in as_json
        True
    """
    if not pin.startswith("@"):
        raise ValueError(f"pin must start with '@', got {pin!r}")
    from wads.ci_secrets import (
        DEFAULT_CI_SECRETS,
        named_transport_names,
        stub_with_transport,
    )

    names = secret_names or _stub_secret_names_for(old_ci)
    if names is None:
        # A pyproject is there but unreadable: its declared secrets are unknown.
        # Re-deriving them would silently drop some; keep what the stub passes.
        existing = _existing_stub_secrets(old_ci)
        if existing is not None and transport in (None, existing[0]):
            transport, names = existing
            print(
                f"note: keeping the stub's {transport} secrets transport and "
                f"the secrets it passes: the repo's pyproject.toml could not "
                f"be read, so the ones [tool.wads.ci.env] declares are "
                f"unknown. Fix it and re-run.",
                file=sys.stderr,
            )
        names = list(dict.fromkeys(["PYPI_PASSWORD", *(names or ())]))
    if transport is None:
        # Names recorded in [tool.wads.ci.env].variables are already excluded:
        # repository variables need no transport (#107). What is left outside
        # the superset is a secret a named stub cannot pass (#63), so with no
        # explicit choice, the JSON transport, which passes any name.
        outside = [n for n in names if n not in DEFAULT_CI_SECRETS]
        transport = "json" if outside else "named"
        if outside:
            print(
                f"note: using the JSON secrets transport because {outside} "
                f"are outside the wads secrets superset, so a named stub "
                f"could not pass them (i2mint/wads#63). GitHub may hold "
                f"JSON-transport runs (action_required, zero jobs; "
                f"i2mint/wads#74, #101). For a name that is not sensitive, "
                f"`wads-secrets add NAME --variable` records it as a repository "
                f"variable, which needs no transport; for a real secret, add it "
                f"to the superset in wads/ci_secrets.py. Then re-run.",
                file=sys.stderr,
            )
    if transport not in ("json", "named"):
        raise ValueError(f"transport must be 'json' or 'named', got {transport!r}")
    if transport == "json" and pin != "@master":
        print(
            f"warning: the JSON-transport stub passes WADS_CI_SECRETS_JSON, "
            f"which the pinned ref's uv-ci.yml must declare "
            f"(on.workflow_call.secrets). Tags up to and including 0.2.14 do "
            f"NOT declare it — a stub pinned to one CANNOT START (parse-time "
            f"startup_failure). Verify {pin!r} is a release after 0.2.14, or "
            f"use --transport named for older pins.",
            file=sys.stderr,
        )
    with open(github_ci_uv_stub_path) as f:
        stub = f.read()
    if pin != "@master":
        stub = stub.replace("uv-ci.yml@master", f"uv-ci.yml{pin}")
    if transport == "named":
        names = named_transport_names(names)
    stub = stub_with_transport(stub, transport=transport, names=names)
    # The trigger comes from the repo's [tool.wads.ci.trigger], so re-rendering an
    # on-demand repo's stub (ci-to-stub, fleet-stub) can never revert it to auto.
    from wads.ci_trigger import (
        render_stub_inputs,
        render_stub_paths,
        render_stub_trigger,
        stub_inputs_of,
        stub_paths_for_workflow,
        trigger_settings_for_workflow,
    )

    declared = trigger_settings_for_workflow(old_ci)
    declared["mode"] = trigger_mode or declared["mode"]
    declared["run_ci_marker"] = run_ci_marker or declared["run_ci_marker"]
    stub = render_stub_trigger(stub, **declared)
    # The repo's npm components stay out of the Python CI (#209): derived from the
    # repo each time, so a re-render keeps the filter up to date. (``old_ci`` may
    # be the workflow's content rather than its path: no repo to read then.)
    if paths is None and old_ci and os.path.isfile(str(old_ci)):
        paths = stub_paths_for_workflow(old_ci)
    stub = render_stub_paths(stub, paths or [])
    # Keep the reusable workflow's inputs (e.g. `project-name`) an existing stub passes.
    return render_stub_inputs(stub, stub_inputs_of(old_ci))


def _stub_secret_names_for(old_ci) -> "list | None":
    """Secret names a *named-transport* stub should pass, from nearby pyproject.

    Looks for a ``pyproject.toml`` next to ``old_ci`` (or in its repo root) and
    uses its ``[tool.wads.ci.env]`` to decide which secrets to transport. Falls
    back to publish-only (``PYPI_PASSWORD``) when there is no pyproject, and
    returns ``None`` when there is one that cannot be read.
    """
    pyproject = _find_pyproject_near(old_ci)
    if pyproject is None:
        return ["PYPI_PASSWORD"]
    try:
        from wads.ci_config import CIConfig

        return CIConfig.from_file(str(pyproject)).stub_secret_names()
    except Exception:
        return None


def _existing_stub_secrets(old_ci) -> "tuple[str, list] | None":
    """``(transport, names)`` of the stub at ``old_ci`` (a path or its content).

    ``names`` are the secrets a named stub passes (empty for a JSON stub).
    ``None`` when ``old_ci`` is not a stub. A named stub whose secrets are not
    plain ``NAME: ${{ secrets.NAME }}`` pass-throughs (an alias, ``inherit``)
    raises ``ValueError``: names alone cannot reproduce it.
    """
    import yaml

    from wads.ci_secrets import stub_transport
    from wads.ci_trigger import classify_ci_workflow

    if not old_ci:
        return None
    text = str(old_ci)
    if "\n" not in text and os.path.isfile(text):
        text = Path(text).read_text()
    if classify_ci_workflow(text) != "stub":
        return None
    transport = stub_transport(text)
    if transport == "json":
        return transport, []
    try:
        jobs = yaml.safe_load(text)["jobs"].values()
        passed = next(
            job.get("secrets") for job in jobs if "uv-ci.yml" in str(job.get("uses"))
        )
    except (yaml.YAMLError, KeyError, TypeError, AttributeError, StopIteration):
        passed = None
    plain = isinstance(passed, dict) and all(
        re.fullmatch(rf"\$\{{\{{\s*secrets\.{re.escape(str(k))}\s*\}}\}}", str(v))
        for k, v in passed.items()
    )
    if not plain:
        raise ValueError(
            "the repo's pyproject.toml could not be read, and this stub's "
            "secrets are not plain `NAME: ${{ secrets.NAME }}` pass-throughs, "
            "so re-rendering it would change what it passes. Fix pyproject.toml "
            "and re-run."
        )
    return transport, list(passed)


def _find_pyproject_near(old_ci) -> Path | None:
    """Best-effort locate a pyproject.toml given a CI path like .../.github/workflows/ci.yml.

    ``old_ci`` may also be the workflow's *content* (as ``migrate_ci_to_stub``
    accepts), which is not a file and so locates nothing: ``None``, never an
    ``OSError`` from statting the text as a path (``File name too long`` on macOS,
    issue #168), and never the current directory's pyproject.toml.

    >>> _find_pyproject_near("name: CI\\non: [push]\\n") is None
    True
    >>> _find_pyproject_near("x" * 300) is None
    True
    """
    if not old_ci or not os.path.isfile(str(old_ci)):
        return None
    # Walk up from the CI file looking for a sibling pyproject.toml.
    for parent in Path(old_ci).parents:
        candidate = parent / "pyproject.toml"
        if candidate.is_file():
            return candidate
    return None


# Reference to a GitHub secret inside a workflow expression, e.g.
# ``${{ secrets.OPENAI_API_KEY }}`` or ``${{ secrets.HF_WRITE_TOKEN || '' }}``.
# Anywhere in the expression, so ``${{ vars.X || secrets.X }}`` reads a secret too.
_SECRET_REF_RE = re.compile(r"\$\{\{[^}]*?(?<![\w.])secrets\.([A-Za-z_][A-Za-z0-9_]*)")
# Reference to a repository variable, e.g. ``${{ vars.COSMO_TEST_LEVEL }}`` (#125).
_VAR_REF_RE = re.compile(r"\$\{\{[^}]*?(?<![\w.])vars\.([A-Za-z_][A-Za-z0-9_]*)")

# Secrets the workflow handles structurally (publish auth, GitHub token); never
# carried as repo env vars. The publish ones live in export_ci_env (the SSOT).
_INFRA_SECRETS = frozenset({"GITHUB_TOKEN", *PUBLISH_ONLY_SECRETS})


def _iter_env_blocks(node):
    """Yield every ``env:`` mapping found anywhere in a parsed workflow tree."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "env" and isinstance(value, dict):
                yield value
            else:
                yield from _iter_env_blocks(value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_env_blocks(item)


def _iter_secret_env_refs(ci_text: str):
    """Yield ``(ENV_VAR, SECRET_NAME)`` for every secret-backed ``env:`` entry."""
    for var, value in _iter_env_entries(ci_text):
        match = _SECRET_REF_RE.search(value)
        if match:
            yield var, match.group(1)


def _iter_variable_env_refs(ci_text: str):
    """Yield ``(ENV_VAR, VARIABLE_NAME)`` for every ``env:`` entry read from a
    repository variable and no secret (one that reads both is a secret)."""
    for var, value in _iter_env_entries(ci_text):
        match = _VAR_REF_RE.search(value)
        if match and not _SECRET_REF_RE.search(value):
            yield var, match.group(1)


def _iter_env_entries(ci_text: str):
    """Yield ``(ENV_VAR, value)`` for every string value of every ``env:`` block."""
    import yaml

    try:
        data = yaml.safe_load(ci_text)
    except yaml.YAMLError:
        return
    for env_map in _iter_env_blocks(data):
        for var, value in env_map.items():
            if isinstance(value, str):
                yield str(var), value


def _is_infra_env_ref(var: str, secret: str) -> bool:
    # GitHub secret names are case-insensitive, so compare upper-cased.
    from wads.scripts.export_ci_env import is_publish_credential

    return (
        var.upper() in _INFRA_SECRETS
        or secret.upper() in _INFRA_SECRETS
        or is_publish_credential(var, secret)
    )


def dropped_infra_ci_env_vars(ci_text: str) -> dict:
    """The ``{ENV_VAR: SECRET_NAME}`` entries :func:`extract_ci_env_vars` drops.

    These are env vars backed by an infra secret (publish token, GitHub
    token), under their own name or an alias. A migration reports them so a
    dropped ``UV_PUBLISH_TOKEN`` is never a silent surprise (issue #110).

    >>> dropped_infra_ci_env_vars('''
    ... jobs:
    ...   publish:
    ...     steps:
    ...       - run: uv publish
    ...         env:
    ...           UV_PUBLISH_TOKEN: ${{ secrets.PYPI_PASSWORD }}
    ... ''')
    {'UV_PUBLISH_TOKEN': 'PYPI_PASSWORD'}
    """
    return {
        var: secret
        for var, secret in _iter_secret_env_refs(ci_text)
        if _is_infra_env_ref(var, secret)
    }


def extract_ci_env_vars(ci_text: str) -> dict:
    """Extract secret-backed env vars from a CI workflow's ``env:`` blocks.

    Returns a mapping ``{ENV_VAR: SECRET_NAME}`` for every workflow/job/step
    ``env:`` entry whose value references ``${{ secrets.X }}``. This is the
    per-repo signal of which secrets the tests actually consume.

    Deliberately excluded:

    * Literal env vars (``PROJECT_NAME``, ``LOG_LEVEL: DEBUG`` …) — no secret ref.
    * Infra secrets (``GITHUB_TOKEN``, ``PYPI_PASSWORD``, ``TEST_PYPI_PASSWORD``)
      and any other publish credential (``TWINE_PASSWORD``, ``PYPI_API_TOKEN``
      …, see ``wads.scripts.export_ci_env.is_publish_credential``), by env-var
      name *or* by backing secret, in any case: ``UV_PUBLISH_TOKEN:
      ${{ secrets.PYPI_PASSWORD }}`` in a publish step is dropped, since
      carrying it would hand the PyPI token to the test jobs (issue #110).
      :func:`dropped_infra_ci_env_vars` lists what was dropped.
    * Reusable-workflow ``secrets:`` pass-through blocks — that's *transport*,
      not a signal of usage, and scanning it would re-introduce the very
      over-assignment the new model removes.

    >>> ci = '''
    ... env:
    ...   PROJECT_NAME: myproj
    ...   OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY || '' }}
    ...   HF_TOKEN: ${{ secrets.HF_WRITE_TOKEN }}
    ... jobs:
    ...   publish:
    ...     steps:
    ...       - uses: x
    ...         with:
    ...           pypi-token: ${{ secrets.PYPI_PASSWORD }}
    ...       - run: uv publish
    ...         env:
    ...           UV_PUBLISH_TOKEN: ${{ secrets.PYPI_PASSWORD }}
    ... '''
    >>> extract_ci_env_vars(ci) == {
    ...     "OPENAI_API_KEY": "OPENAI_API_KEY", "HF_TOKEN": "HF_WRITE_TOKEN"}
    True
    """
    return {
        var: secret
        for var, secret in _iter_secret_env_refs(ci_text)
        if not _is_infra_env_ref(var, secret)
    }


def extract_ci_variable_env_vars(ci_text: str) -> dict:
    """``{ENV_VAR: VARIABLE_NAME}`` for ``env:`` entries read from ``${{ vars.X }}``.

    The repository-variable counterpart of :func:`extract_ci_env_vars` (#125).
    An entry that also reads a secret (``${{ secrets.X || vars.X }}``, either
    order) counts as a secret there, not here, and so does a name that any
    other ``env:`` block reads from a secret: recording it as a variable would
    take the secret out of the stub's transport. Infra names are dropped as
    there.

    >>> extract_ci_variable_env_vars('''
    ... env:
    ...   COSMO_TEST_LEVEL: ${{ vars.COSMO_TEST_LEVEL }}
    ...   LEVEL: ${{ vars.OTHER_LEVEL || '1' }}
    ...   BOTH: ${{ secrets.BOTH || vars.BOTH }}
    ...   EITHER: ${{ vars.EITHER || secrets.EITHER }}
    ... ''') == {"COSMO_TEST_LEVEL": "COSMO_TEST_LEVEL", "LEVEL": "OTHER_LEVEL"}
    True
    """
    secret_backed = {var for var, _ in _iter_secret_env_refs(ci_text)}
    return {
        var: name
        for var, name in _iter_variable_env_refs(ci_text)
        if var not in secret_backed and not _is_infra_env_ref(var, name)
    }


def _report_dropped_infra_env(dropped: dict) -> None:
    names = ", ".join(f"{var} (secret {secret})" for var, secret in dropped.items())
    print(
        f"Not carried into [tool.wads.ci.env]: {names}. These are infra "
        "secrets (publish or GitHub token) that the reusable workflow handles "
        "itself; carrying them would expose them to the test jobs.",
        file=sys.stderr,
    )


def carry_ci_env_into_pyproject(
    ci_text, pyproject_path, *, kind: str = "extra", report_dropped=None
) -> list:
    """Merge secret-backed env vars from ``ci_text`` into ``[tool.wads.ci.env]``.

    Adds only env vars not already declared (in any bucket), into the ``kind``
    bucket (default ``extra`` — available-if-set, never fails the build), and
    records a ``secret_aliases`` entry when the env var name differs from the
    backing secret. Returns the list of newly-added var names (``[]`` if there
    was nothing to carry). This is what makes ``ci-to-stub`` / ``ci-to-uv``
    *lossless*: secrets wired only in the old workflow YAML are preserved in
    ``pyproject.toml`` instead of silently dropped.

    Env vars read from a repository variable (``${{ vars.X }}``) are carried
    the same way and also recorded in ``[tool.wads.ci.env].variables``, so stub
    rendering knows they need no secrets transport (#125, see #107).

    Infra-secret-backed env vars (see :func:`extract_ci_env_vars`) are the one
    deliberate exception; ``report_dropped`` receives them as
    ``{ENV_VAR: SECRET_NAME}`` (default: a note on stderr).
    """
    dropped = dropped_infra_ci_env_vars(ci_text)
    if dropped:
        (report_dropped or _report_dropped_infra_env)(dropped)
    to_carry = [
        *((var, src, False) for var, src in extract_ci_env_vars(ci_text).items()),
        *(
            (var, src, True)
            for var, src in extract_ci_variable_env_vars(ci_text).items()
        ),
    ]
    if not to_carry:
        return []
    from wads.secrets_cli import add_env_var_to_pyproject

    added = []
    for var, source, variable in to_carry:
        before = Path(pyproject_path).read_text()
        changed, _ = add_env_var_to_pyproject(
            pyproject_path, var, source, kind=kind, variable=variable
        )
        # An already-declared name newly recorded as a variable is a change too:
        # the caller must commit pyproject.toml for it.
        if changed or (variable and Path(pyproject_path).read_text() != before):
            added.append(var)
    return added


def main():
    """CLI entry point for wads migration tools."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Migrate old setuptools/CI configurations to modern formats"
    )
    subparsers = parser.add_subparsers(dest="command", help="Migration command")

    # setup.cfg -> pyproject.toml
    setup_parser = subparsers.add_parser(
        "setup-to-pyproject", help="Convert setup.cfg to pyproject.toml"
    )
    setup_parser.add_argument(
        "input", help="Path to setup.cfg file or directory containing it"
    )
    setup_parser.add_argument(
        "-o",
        "--output",
        default="pyproject.toml",
        help="Output file path (default: pyproject.toml)",
    )
    setup_parser.add_argument(
        "--remove-stale-docsrc",
        action="store_true",
        help="git rm a docsrc/ whose conf.py reads setup.cfg (epythet regenerates it)",
    )

    # Old CI -> New CI (2025)
    ci_parser = subparsers.add_parser(
        "ci-old-to-new", help="Convert old GitHub CI workflow to 2025 format"
    )
    ci_parser.add_argument("input", help="Path to old CI workflow file")
    ci_parser.add_argument(
        "-o", "--output", help="Output file path (default: print to stdout)"
    )
    ci_parser.add_argument(
        "--project-name", help="Project name (if not in old CI file)"
    )

    # Any CI -> uv CI
    uv_parser = subparsers.add_parser(
        "ci-to-uv",
        help="Convert any CI workflow (old or 2025) to uv-based format",
    )
    uv_parser.add_argument(
        "input",
        help="Path to existing CI workflow file",
    )
    uv_parser.add_argument(
        "-o", "--output", help="Output file path (default: print to stdout)"
    )

    # Batch stub-migrate the next N uv_current repos in the user's ecosystem.
    fleet_parser = subparsers.add_parser(
        "fleet-stub",
        help=(
            "Batch-migrate N repos to the SSOT stub CI workflow. Reads "
            "candidates from the wads-ci-sweep state file "
            "(~/Downloads/wads_ci_diagnosis.json by default), picks the most-"
            "recently-committed ones, and runs ci-to-stub on each."
        ),
    )
    fleet_parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Max repos to migrate this run (default 20).",
    )
    fleet_parser.add_argument(
        "--select",
        default="uv_current",
        dest="select_category",
        help=(
            "Sweep-state category to draw candidates from (default "
            "'uv_current'). Use 'uv_stub' to refresh existing stubs after a "
            "stub-template change."
        ),
    )
    fleet_parser.add_argument(
        "--state-file",
        default=None,
        help="Path to the sweep state JSON (default ~/Downloads/wads_ci_diagnosis.json).",
    )
    fleet_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List candidates and exit; touch nothing.",
    )
    fleet_parser.add_argument(
        "--pin",
        default="@master",
        help=(
            "wads ref to pin in the stub (default '@master'). "
            "Use e.g. '@0.2.15' to freeze the workflow (its actions still float; tags have no 'v' prefix)."
        ),
    )
    fleet_parser.add_argument(
        "--commit-message",
        default=None,
        help="Per-repo commit message (sensible default if omitted).",
    )
    fleet_parser.add_argument(
        "--order-by",
        default="git_recency",
        choices=("git_recency", "name"),
        help="Candidate ordering (default git_recency).",
    )

    # uv CI (inline) -> stub that calls the reusable workflow in i2mint/wads
    stub_parser = subparsers.add_parser(
        "ci-to-stub",
        help=(
            "Convert an inline uv CI workflow to the 5-line stub that calls "
            "the reusable workflow in i2mint/wads (the SSOT default since wads 0.1.82)."
        ),
    )
    stub_parser.add_argument(
        "input",
        nargs="?",
        default=".github/workflows/ci.yml",
        help="Path to existing CI workflow file (default: .github/workflows/ci.yml)",
    )
    stub_parser.add_argument(
        "-o",
        "--output",
        help="Output file path (default: overwrite the input file)",
    )
    stub_parser.add_argument(
        "--pin",
        default=None,
        help=(
            "wads ref to pin in the stub. Defaults to the existing stub's pin, "
            "else '@master' (floats with "
            "wads — convenient, occasional CI breakage on bad wads merges). "
            "Use e.g. '@0.2.15' to freeze the workflow (its actions still float; tags have no 'v' prefix). The "
            "JSON transport needs a ref whose uv-ci.yml declares "
            "WADS_CI_SECRETS_JSON (releases after 0.2.14); the named transport "
            "works with any pin. Must start with '@'."
        ),
    )
    stub_parser.add_argument(
        "--transport",
        default=None,
        choices=("json", "named"),
        help=(
            "How the stub passes secrets to the reusable workflow (default: "
            "named, converting a JSON stub; JSON only when a declared name is "
            "outside the wads superset). 'named' passes PYPI_PASSWORD plus "
            "the [tool.wads.ci.env]-declared secrets; every name must be in "
            "the wads superset or the workflow cannot start. 'json' "
            "serializes the repo's whole secrets context into one "
            "WADS_CI_SECRETS_JSON secret (any secret name works), but GitHub's "
            "malicious-workflow scanner may hold its runs "
            "(action_required, zero jobs; i2mint/wads#74, #101)."
        ),
    )

    # Flip a repo to on-demand CI (nothing runs unless asked)
    od_parser = subparsers.add_parser(
        "ci-on-demand",
        help=(
            "Flip a repo to on-demand CI: [tool.wads.ci.trigger] mode = "
            "'on-demand', a one-version Linux-only test matrix, and a re-rendered "
            "stub. Idempotent. CI then runs only for a '[run ci]' commit subject "
            "or a manual workflow_dispatch."
        ),
    )
    od_parser.add_argument(
        "repo", nargs="?", default=".", help="Repo directory (default: .)"
    )
    od_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the diff of what would change; write nothing.",
    )
    od_parser.add_argument(
        "--python-versions",
        default="3.12",
        help="Comma-separated test matrix to set (default: 3.12).",
    )
    od_parser.add_argument(
        "--test-on-windows",
        action="store_true",
        help="Keep the Windows test leg (default: turn it off).",
    )
    od_parser.add_argument(
        "--run-ci-marker",
        default=None,
        help="Set a custom run-ci marker (default: leave as is, i.e. '[run ci]').",
    )
    od_parser.add_argument(
        "--workflow",
        default=".github/workflows/ci.yml",
        help="The CI workflow file to govern (default: .github/workflows/ci.yml).",
    )
    od_parser.add_argument(
        "--commit",
        action="store_true",
        help=(
            "Commit exactly the changed files (refuses if they already had "
            "uncommitted changes). Does not push."
        ),
    )

    di_parser = subparsers.add_parser(
        "docs-ignore",
        help=(
            "Remove the legacy 'docs/*' line from .gitignore (keeps docs/_build/ "
            "ignored); refuses when ignored files under docs/ would be exposed."
        ),
    )
    di_parser.add_argument("repo", nargs="?", default=".", help="Repo directory")
    di_parser.add_argument(
        "--apply", action="store_true", help="Write the change (default: plan only)"
    )
    di_parser.add_argument(
        "--force", action="store_true", help="Proceed even if files would be exposed"
    )

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    try:
        if args.command == "setup-to-pyproject":
            # Handle input path
            input_path = Path(args.input)
            if input_path.is_dir():
                input_path = input_path / "setup.cfg"

            if not input_path.exists():
                print(f"Error: {input_path} not found", file=sys.stderr)
                sys.exit(1)

            # Perform migration
            result = migrate_setuptools_to_hatching(str(input_path))

            # Write output
            output_path = Path(args.output)
            with open(output_path, "w") as f:
                f.write(result)

            print(f"✓ Migrated {input_path} -> {output_path}")
            _warn_stale_docsrc(
                input_path.resolve().parent, remove=args.remove_stale_docsrc
            )
            _warn_undeclared_imports(output_path.resolve().parent)

        elif args.command == "ci-old-to-new":
            # Handle input path
            input_path = Path(args.input)
            if not input_path.exists():
                print(f"Error: {input_path} not found", file=sys.stderr)
                sys.exit(1)

            # Prepare defaults
            defaults = {}
            if args.project_name:
                defaults["project_name"] = args.project_name

            # Perform migration
            result = migrate_github_ci_old_to_new(str(input_path), defaults)

            # Write output
            if args.output:
                output_path = Path(args.output)
                with open(output_path, "w") as f:
                    f.write(result)
                print(f"✓ Migrated {input_path} -> {output_path}")
            else:
                print(result)

        elif args.command == "ci-to-uv":
            # Handle input path
            input_path = Path(args.input)
            if not input_path.exists():
                print(f"Error: {input_path} not found", file=sys.stderr)
                sys.exit(1)

            # Carry secret-backed env vars from the OLD workflow into
            # [tool.wads.ci.env] before re-rendering, so the new uv workflow's
            # env block (generated from pyproject) preserves them.
            pyproject = _find_pyproject_near(str(input_path))
            carried = []
            if pyproject is not None:
                # The uv workflow reads [tool.wads.ci]: add the minimal section
                # (project_name, install.extras) if the project has none. First, so
                # the env vars carried next land under it.
                from wads.undeclared_imports import ensure_ci_section

                if ensure_ci_section(pyproject):
                    print(
                        f"✓ Added a minimal [tool.wads.ci] to {pyproject}",
                        file=sys.stderr,
                    )
                carried = carry_ci_env_into_pyproject(input_path.read_text(), pyproject)
                _warn_undeclared_imports(Path(pyproject).resolve().parent)

            # Perform migration
            result = migrate_ci_to_uv(str(input_path))

            # Write output
            if args.output:
                output_path = Path(args.output)
                with open(output_path, "w") as f:
                    f.write(result)
                print(f"✓ Migrated {input_path} -> {output_path}")
            else:
                print(result)

            if pyproject is not None:
                _warn_stale_docsrc(Path(pyproject).resolve().parent, offer_flag=False)

            if carried:
                print(
                    f"✓ Carried {len(carried)} env var(s) into "
                    f"[tool.wads.ci.env].extra_envvars: {', '.join(carried)}",
                    file=sys.stderr,
                )
            print(
                "\nNote: Ensure your pyproject.toml has a [tool.wads.ci] section "
                "and that secrets.PYPI_PASSWORD is a PyPI API token.",
                file=sys.stderr,
            )

        elif args.command == "docs-ignore":
            from wads.docs_ignore import fix_docs_ignore

            result = fix_docs_ignore(args.repo, apply=args.apply, force=args.force)
            print(f"{result['status']}: {args.repo}")
            for f in result["exposed"]:
                print(f"  would be exposed: {f}")
            if result["status"] == "blocked":
                sys.exit(1)

        elif args.command == "fleet-stub":
            from wads.fleet_migrate import fleet_stub, DEFAULT_STATE_FILE

            kwargs = dict(
                limit=args.limit,
                select_category=args.select_category,
                state_file=args.state_file or DEFAULT_STATE_FILE,
                dry_run=args.dry_run,
                pin=args.pin,
                order_by=args.order_by,
            )
            if args.commit_message is not None:
                kwargs["commit_message"] = args.commit_message
            fleet_stub(**kwargs)

        elif args.command == "ci-to-stub":
            input_path = Path(args.input)
            if not input_path.exists():
                print(f"Error: {input_path} not found", file=sys.stderr)
                sys.exit(1)

            # Sanity: refuse to convert workflows that aren't already on uv-CI.
            # The stub assumes the reusable uv workflow, so converting from
            # an old/2025 CI directly to the stub would skip the per-repo
            # `[tool.wads.ci]` audit that ci-to-uv performs.
            existing = input_path.read_text()
            from wads.ci_trigger import classify_ci_workflow

            if classify_ci_workflow(existing) not in ("stub", "inline-uv"):
                print(
                    f"Refusing to convert {input_path}: it doesn't look like a uv CI "
                    "workflow. Run `wads-migrate ci-to-uv` first to land on uv, "
                    "verify CI is green, then re-run `ci-to-stub`.",
                    file=sys.stderr,
                )
                sys.exit(2)

            # Carry secret-backed env vars from the existing workflow into
            # [tool.wads.ci.env] so the stub transports + exports them (lossless
            # migration). Runs before stub generation, which reads pyproject.
            pyproject = _find_pyproject_near(str(input_path))
            carried = []
            if pyproject is not None:
                carried = carry_ci_env_into_pyproject(existing, pyproject)

            from wads.ci_trigger import stub_customizations, stub_shape

            # Default to what the existing stub already uses, so a plain re-render
            # (e.g. after changing [tool.wads.ci.trigger]) never silently unpins it.
            shape = stub_shape(existing)
            pin = args.pin or shape["pin"]
            # None lets migrate_ci_to_stub choose: named, converting a JSON stub
            # (JSON only if a declared name is outside the superset).
            transport = args.transport
            if classify_ci_workflow(existing) == "stub":
                try:
                    from wads.ci_trigger import stub_paths_for_workflow

                    _, dropped = stub_customizations(
                        existing, paths=stub_paths_for_workflow(input_path)
                    )
                except Exception:
                    dropped = []
                if dropped:
                    print(
                        "warning: the re-rendered stub drops these customizations: "
                        f"{', '.join(dropped)}",
                        file=sys.stderr,
                    )
            result = migrate_ci_to_stub(str(input_path), pin=pin, transport=transport)

            output_path = Path(args.output) if args.output else input_path
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(result)
            print(f"✓ Stub-ified {input_path} -> {output_path}")
            if carried:
                print(
                    f"✓ Carried {len(carried)} env var(s) into "
                    f"[tool.wads.ci.env].extra_envvars: {', '.join(carried)}\n"
                    "  Review them (promote to required/test if appropriate) and "
                    "ensure the matching GitHub secrets are set.",
                    file=sys.stderr,
                )
            if pin == "@master":
                print(
                    "\nPinned to @master (floats with wads). If you need a stable "
                    "job graph for this repo, re-run with `--pin @X.Y.Z` (tags "
                    "have no 'v' prefix; latest via "
                    "`gh api repos/i2mint/wads/tags --jq '.[0].name'`).",
                    file=sys.stderr,
                )

        elif args.command == "ci-on-demand":
            from wads.ci_trigger import run_ci_on_demand

            versions = [v.strip() for v in args.python_versions.split(",") if v.strip()]
            sys.exit(
                run_ci_on_demand(
                    args.repo,
                    dry_run=args.dry_run,
                    python_versions=versions,
                    test_on_windows=args.test_on_windows,
                    run_ci_marker=args.run_ci_marker,
                    workflow=args.workflow,
                    commit=args.commit,
                )
            )

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
