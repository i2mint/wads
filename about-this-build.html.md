# About this build

This documentation was built on **2026-12-23 01:31 UTC** from commit bf352d5 on branch master, for **wads 0.2.134** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.134) is behind the latest release on PyPI (0.2.135): `pip install wads` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | bf352d540c70994619be8c22e541333aeeda019e |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 51218460834                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | bf352d540c70994619be8c22e541333aeeda019e (in the history of the built commit) |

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

Latest release: 0.2.135, newer than the documented version (0.2.134).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout bf352d540c70994619be8c22e541333aeeda019e
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
