"""The ``wads`` console script (also ``python -m wads``).

``wads ci-local`` does locally what the wads CI would have done, from the same
``[tool.wads.ci]`` config; see :mod:`wads.ci_local`. ``wads npm-trust`` finds the npm
packages a repo publishes and attaches their Trusted Publishers; see
:mod:`wads.npm_trust`. ``wads setup-project NAME`` creates a repository (private unless
``--public``) and populates it; see :func:`wads.project_setup.setup_project`.
"""

from wads.ci_local import ci_local
from wads.npm_trust import npm_trust
from wads.project_setup import setup_project

_dispatch_funcs = [ci_local, npm_trust, setup_project]


def main():
    """Entry point of the ``wads`` console script."""
    import cw

    raise SystemExit(cw.dispatch(_dispatch_funcs, prog="wads"))


if __name__ == "__main__":
    main()
