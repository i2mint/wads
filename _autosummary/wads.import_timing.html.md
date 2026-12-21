# wads.import_timing

Time module imports warm, in a fresh interpreter (issue #207).

[`time_imports()`](#wads.import_timing.time_imports) answers “how long does `import X` take?” the way a cold start
would pay for it, without the noise that makes a naive timing lie:

- **A fresh child interpreter** per repeat, so nothing is already in `sys.modules`.
- **Warm, as a minimum over repeats.** The first run compiles `.pyc` files and fills
  the disk cache; the figure to quote is the fastest clean run (`repeats=2` is the
  smallest that is not a cold one).
- **An empty working directory**, so no module in the caller’s directory shadows the one
  being timed.
- **The result goes through a file**, never stdout, which an imported module may write to.
- **A failing import is a finding, not a crash**: it is reported under `'error'`, and
  only when no repeat imported cleanly.

The modules are imported in one interpreter, in the order given, so a dependency two of
them share is charged to the first (that is how a program that loads them pays for it).
For a per-module breakdown of one package’s own imports use the `wads-import-time`
skill’s `import_profile.py` (`python -X importtime`).

```pycon
>>> times = time_imports(["json", "no_such_module_xyz"], repeats=1)
>>> sorted(times)
['json', 'no_such_module_xyz']
>>> times["json"]["seconds"] >= 0 and "error" not in times["json"]
True
>>> times["no_such_module_xyz"]["error"].startswith("ModuleNotFoundError")
True
```

### Functions

| [`fastest_import`](#wads.import_timing.fastest_import)(module, runs)                       | *module*'s result over *runs*: its fastest clean run, an error only if none was clean.   |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| [`time_imports`](#wads.import_timing.time_imports)(modules, \*[, repeats, timeout, ...]) | `{module: {'seconds': s[, 'error': msg]}}`: each module's warm import time.              |
| [`time_imports_once`](#wads.import_timing.time_imports_once)(modules, \*[, timeout, ...])     | One fresh interpreter: `{module: {'seconds': s[, 'error': msg]}}`.                       |

### wads.import_timing.fastest_import(module, runs)

*module*’s result over *runs*: its fastest clean run, an error only if none was clean.

```pycon
>>> runs = [{"m": {"seconds": 0.3}}, {"m": {"seconds": 0.1}}, {"m": {"seconds": 0.0, "error": "X: y"}}]
>>> fastest_import("m", runs)
{'seconds': 0.1}
>>> fastest_import("m", runs[2:])
{'seconds': 0.0, 'error': 'X: y'}
>>> fastest_import("absent", runs)
{'error': 'not measured'}
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### wads.import_timing.time_imports(modules, `*`, repeats=2, timeout=30.0, python='/opt/hostedtoolcache/Python/3.12.16/x64/bin/python', env=None, preload=())

`{module: {'seconds': s[, 'error': msg]}}`: each module’s warm import time.

The minimum over `repeats` fresh interpreters (see the module docstring), measured
with `python` (default: this interpreter) under `env` (default: this process’s
environment). `env` *replaces* the environment, so build it from `os.environ`
(a Windows child needs `SystemRoot`); a pytest plugin timer passes
`preload=["pytest"]` and an `env` without the `PYTEST_*` load variables. A
module whose import failed in every repeat carries `'error'`. `timeout` bounds
each interpreter, so the worst case is `repeats * timeout`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]

### wads.import_timing.time_imports_once(modules, `*`, timeout=30.0, python='/opt/hostedtoolcache/Python/3.12.16/x64/bin/python', env=None, preload=())

One fresh interpreter: `{module: {'seconds': s[, 'error': msg]}}`.

`preload` modules are imported first and not timed (what the timed ones are
always loaded alongside, like `pytest` for its plugins). Raises `RuntimeError`
when the interpreter died before writing a result, and
`subprocess.TimeoutExpired` past `timeout`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)]
