# About this build

This documentation was built on **2026-12-22 08:21 UTC** from commit 2ae82bf on branch master, for **wads 0.2.129** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.129) is ahead of the latest release on PyPI (0.2.128): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 2ae82bf8065a9cbc610701de8a489a32e74c8fcc |
| Branch              | master                                   |
| Tags at this commit | 0.2.129                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 51008679082                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 19f5e1d7d99d183d3ec735195bf35a3054f8a894 (in the history of the built commit) |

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

Latest release: 0.2.128, older than the documented version (0.2.129).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 2ae82bf8065a9cbc610701de8a489a32e74c8fcc
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
