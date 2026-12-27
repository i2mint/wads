# About this build

This documentation was built on **2026-12-27 16:49 UTC** from commit 3b496c5 on branch master, for **wads 0.2.147** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 3b496c50375fe89cd858f45db3889b9d88d94399 |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 52139730966                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 3b496c50375fe89cd858f45db3889b9d88d94399 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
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

Latest release: 0.2.147, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 3b496c50375fe89cd858f45db3889b9d88d94399
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
