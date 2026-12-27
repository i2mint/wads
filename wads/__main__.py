"""The ``wads`` console script (also ``python -m wads``).

``wads ci-local`` does locally what the wads CI would have done, from the same
``[tool.wads.ci]`` config; see :mod:`wads.ci_local`. ``wads npm-trust`` finds the npm
packages a repo publishes and attaches their Trusted Publishers; see
:mod:`wads.npm_trust`. ``wads npm-sitting PLAN`` does what npm needs the account owner for
(first uploads, publishers) in one go, from a plan; see :mod:`wads.npm_sitting`.
``wads setup-project NAME`` creates a repository (private unless
``--public``) and populates it; see :func:`wads.project_setup.setup_project`.
"""

from wads.ci_local import ci_local
from wads.npm_sitting import npm_sitting
from wads.npm_trust import npm_trust
from wads import project_setup as _project_setup


def setup_project(
    name: str,
    *,
    description: str = "",
    org: str | None = None,
    public: bool = False,
    no_create_repo: bool = False,
    no_populate: bool = False,
    private_repo_ci: str = "",
):
    """Create a project: a GitHub repository (private unless ``--public``), populated with wads files.

    A thin face of :func:`wads.project_setup.setup_project`: every flag here is off by
    default and turns something on (or, ``--no-...``, a step off), because the command line
    reads a flag whose default is on as a switch that turns it off.

    :param name: the package (and repository) name
    :param description: one line describing it
    :param org: the GitHub owner; detected when not given
    :param public: create the repository public (a first push is a publication: the default is private)
    :param no_create_repo: do not create the repository (use one that exists)
    :param no_populate: do not write the project files
    :param private_repo_ci: how CI runs in the new private repository: auto, on-demand or runner:LABEL (default: your new_private_repo_ci preferences, else auto)
    """
    return _project_setup.setup_project(
        name,
        description=description,
        org=org,
        public=public,
        create_repo=not no_create_repo,
        populate=not no_populate,
        private_repo_ci=private_repo_ci or None,
    )


_dispatch_funcs = [ci_local, npm_trust, npm_sitting, setup_project]


def main():
    """Entry point of the ``wads`` console script."""
    import cw

    raise SystemExit(cw.dispatch(_dispatch_funcs, prog="wads"))


if __name__ == "__main__":
    main()
