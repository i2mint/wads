"""Time module imports warm, in a fresh interpreter (issue #207).

:func:`time_imports` answers "how long does ``import X`` take?" the way a cold start
would pay for it, without the noise that makes a naive timing lie:

- **A fresh child interpreter** per repeat, so nothing is already in ``sys.modules``.
- **Warm, as a minimum over repeats.** The first run compiles ``.pyc`` files and fills
  the disk cache; the figure to quote is the fastest clean run (``repeats=2`` is the
  smallest that is not a cold one).
- **An empty working directory**, so no module in the caller's directory shadows the one
  being timed.
- **The result goes through a file**, never stdout, which an imported module may write to.
- **A failing import is a finding, not a crash**: it is reported under ``'error'``, and
  only when no repeat imported cleanly.

The modules are imported in one interpreter, in the order given, so a dependency two of
them share is charged to the first (that is how a program that loads them pays for it).
For a per-module breakdown of one package's own imports use the ``wads-import-time``
skill's ``import_profile.py`` (``python -X importtime``).

>>> times = time_imports(["json", "no_such_module_xyz"], repeats=1)
>>> sorted(times)
['json', 'no_such_module_xyz']
>>> times["json"]["seconds"] >= 0 and "error" not in times["json"]
True
>>> times["no_such_module_xyz"]["error"].startswith("ModuleNotFoundError")
True
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path

DFLT_REPEATS = 2
DFLT_TIMEOUT = 30.0

#: Runs in the child: ``argv = [out_file, n_preload, *preload, *modules]``.
_CHILD_SCRIPT = r"""
import importlib, json, sys, time
out_file, n_preload = sys.argv[1], int(sys.argv[2])
names = sys.argv[3:]
for name in names[:n_preload]:
    importlib.import_module(name)  # uncharged: imported before the clock starts
out = {}
for module in names[n_preload:]:
    start = time.perf_counter()
    try:
        importlib.import_module(module)
        out[module] = {'seconds': time.perf_counter() - start}
    except BaseException as error:  # a broken module is a finding, not a crash
        out[module] = {'seconds': time.perf_counter() - start,
                       'error': f'{type(error).__name__}: {error}'}
with open(out_file, 'w') as f:
    json.dump(out, f)
"""

ImportTimes = dict[str, dict]


def time_imports_once(
    modules: Iterable[str],
    *,
    timeout: float = DFLT_TIMEOUT,
    python: str = sys.executable,
    env: Mapping[str, str] | None = None,
    preload: Sequence[str] = (),
) -> ImportTimes:
    """One fresh interpreter: ``{module: {'seconds': s[, 'error': msg]}}``.

    ``preload`` modules are imported first and not timed (what the timed ones are
    always loaded alongside, like ``pytest`` for its plugins). Raises ``RuntimeError``
    when the interpreter died before writing a result, and
    ``subprocess.TimeoutExpired`` past ``timeout``.
    """
    modules = list(modules)
    if not modules:
        return {}
    preload = list(preload)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "times.json"
        proc = subprocess.run(
            [
                python,
                "-c",
                _CHILD_SCRIPT,
                str(out),
                str(len(preload)),
                *preload,
                *modules,
            ],
            cwd=tmp,
            env=dict(os.environ if env is None else env),
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        if not out.is_file():
            tail = proc.stderr.decode(errors="replace").strip()[-300:]
            raise RuntimeError(
                f"the import-timing interpreter exited ({proc.returncode}) "
                f"without writing a result: {tail}"
            )
        return json.loads(out.read_text())


def fastest_import(module: str, runs: Sequence[ImportTimes]) -> dict:
    """*module*'s result over *runs*: its fastest clean run, an error only if none was clean.

    >>> runs = [{"m": {"seconds": 0.3}}, {"m": {"seconds": 0.1}}, {"m": {"seconds": 0.0, "error": "X: y"}}]
    >>> fastest_import("m", runs)
    {'seconds': 0.1}
    >>> fastest_import("m", runs[2:])
    {'seconds': 0.0, 'error': 'X: y'}
    >>> fastest_import("absent", runs)
    {'error': 'not measured'}
    """
    results = [run[module] for run in runs if module in run]
    clean = [r["seconds"] for r in results if "error" not in r]
    if clean:
        return {"seconds": min(clean)}
    if results:
        return {
            "seconds": min(r["seconds"] for r in results),
            "error": results[0]["error"],
        }
    return {"error": "not measured"}


def time_imports(
    modules: Iterable[str],
    *,
    repeats: int = DFLT_REPEATS,
    timeout: float = DFLT_TIMEOUT,
    python: str = sys.executable,
    env: Mapping[str, str] | None = None,
    preload: Sequence[str] = (),
) -> ImportTimes:
    """``{module: {'seconds': s[, 'error': msg]}}``: each module's warm import time.

    The minimum over ``repeats`` fresh interpreters (see the module docstring), measured
    with ``python`` (default: this interpreter) under ``env`` (default: this process's
    environment). ``env`` *replaces* the environment, so build it from ``os.environ``
    (a Windows child needs ``SystemRoot``); a pytest plugin timer passes
    ``preload=["pytest"]`` and an ``env`` without the ``PYTEST_*`` load variables. A
    module whose import failed in every repeat carries ``'error'``. ``timeout`` bounds
    each interpreter, so the worst case is ``repeats * timeout``.
    """
    modules = list(modules)
    if not modules:
        return {}
    runs = [
        time_imports_once(
            modules, timeout=timeout, python=python, env=env, preload=preload
        )
        for _ in range(max(1, repeats))
    ]
    return {module: fastest_import(module, runs) for module in modules}
