# About this build

This documentation was built on **2026-12-27 17:12 UTC** from commit 0bc0c6c on branch master, for **wads 0.2.149** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.149) is ahead of the latest release on PyPI (0.2.148): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 0bc0c6c67b6eee8bc36fb732e99176aa8336940a |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 52142464169                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 1d0e03518bc521e03d1bd6507ce0d11ec7101059 (in the history of the built commit) |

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

Latest release: 0.2.148, older than the documented version (0.2.149).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 0bc0c6c67b6eee8bc36fb732e99176aa8336940a
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
