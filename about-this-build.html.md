# About this build

This documentation was built on **2026-12-24 00:08 UTC** from commit 2a76d99 on branch master, for **wads 0.2.141** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.141) is behind the latest release on PyPI (0.2.142): `pip install wads` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 2a76d99c110e89043fc5b1b3690f4a49956e25be |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 51469234911                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | 8de6106110c961ec3ab0f5d7b59cae48ee9712b1 (in the history of the built commit) |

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

Latest release: 0.2.142, newer than the documented version (0.2.141).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 2a76d99c110e89043fc5b1b3690f4a49956e25be
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
