# About this build

This documentation was built on **2026-12-21 18:35 UTC** from commit 3c15250 on branch master, for **wads 0.2.127** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.127) is behind the latest release on PyPI (0.2.128): `pip install wads` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 3c152500ac3bb18cb4d965aceb8daf61638565d2 |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 50870090301                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 3c152500ac3bb18cb4d965aceb8daf61638565d2 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                           |
|---------------|---------------------------|
| theme         | auto (Sphinx theme furo)  |
| accent        | #00648f                   |
| api_generator | autosummary               |
| ignore        | tests/, scrap/, examples/ |
| agent_outputs | true                      |
| aggregates    | md                        |
| ai_artifacts  | true                      |

## Package on PyPI

Latest release: 0.2.128, newer than the documented version (0.2.127).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 3c152500ac3bb18cb4d965aceb8daf61638565d2
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
