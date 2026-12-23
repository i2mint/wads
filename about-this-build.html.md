# About this build

This documentation was built on **2026-12-23 15:20 UTC** from commit c1f38a0 on branch master, for **wads 0.2.137** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | c1f38a001482f4cd8003195284e012fcd4d50611 |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 51366236572                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | c1f38a001482f4cd8003195284e012fcd4d50611 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.28  |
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

Latest release: 0.2.137, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout c1f38a001482f4cd8003195284e012fcd4d50611
pip install "epythet==0.2.28"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
