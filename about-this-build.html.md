# About this build

This documentation was built on **2026-12-22 22:07 UTC** from commit 49e3bc9 on branch master, for **wads 0.2.133** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.133) is ahead of the latest release on PyPI (0.2.132): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 49e3bc95d3c6c0666f2ff9c0a1c9f535a9f137d3 |
| Branch              | master                                   |
| Tags at this commit | 0.2.133                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 51181383599                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 3b165c3a267da9a5af2345d545f6278fad8a1c70 (in the history of the built commit) |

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

Latest release: 0.2.132, older than the documented version (0.2.133).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 49e3bc95d3c6c0666f2ff9c0a1c9f535a9f137d3
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
