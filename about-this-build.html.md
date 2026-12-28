# About this build

This documentation was built on **2026-12-28 01:08 UTC** from commit cb84758 on branch master, for **wads 0.2.150** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | cb8475893732ab43a3bcee5fb0fe84055becaa78 |
| Branch              | master                                   |
| Tags at this commit | 0.2.150                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 52199216908                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | e27651e93d7211824d1bf6463a11f0aae4d6e5bc (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.33  |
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

Latest release: 0.2.150, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout cb8475893732ab43a3bcee5fb0fe84055becaa78
pip install "epythet==0.2.33"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
