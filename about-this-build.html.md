# About this build

This documentation was built on **2026-12-27 09:46 UTC** from commit 43526cc on branch master, for **wads 0.2.144** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 43526cc00fe67dd9503d9c9210fdc1c2ba543c48 |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 52089634797                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 43526cc00fe67dd9503d9c9210fdc1c2ba543c48 (in the history of the built commit) |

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

Latest release: 0.2.144, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 43526cc00fe67dd9503d9c9210fdc1c2ba543c48
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
