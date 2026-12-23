# About this build

This documentation was built on **2026-12-23 17:46 UTC** from commit 1de83bc on branch master, for **wads 0.2.139** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.139) is ahead of the latest release on PyPI (0.2.138): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 1de83bc1145f171a108ae793ffbe220b65c8d88b |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 51397388900                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | ce602cbaa645190a5fcfad308c2449d184ae738b (in the history of the built commit) |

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

Latest release: 0.2.138, older than the documented version (0.2.139).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 1de83bc1145f171a108ae793ffbe220b65c8d88b
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
