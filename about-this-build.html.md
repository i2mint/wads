# About this build

This documentation was built on **2026-12-27 16:15 UTC** from commit 87eb5ec on branch master, for **wads 0.2.146** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.146) is behind the latest release on PyPI (0.2.147): `pip install wads` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 87eb5ecf6c930137efdc514a01eeeb33640a5e15 |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 52135314772                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 87eb5ecf6c930137efdc514a01eeeb33640a5e15 (in the history of the built commit) |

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

Latest release: 0.2.147, newer than the documented version (0.2.146).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 87eb5ecf6c930137efdc514a01eeeb33640a5e15
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
