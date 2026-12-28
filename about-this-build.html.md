# About this build

This documentation was built on **2026-12-28 04:20 UTC** from commit f5fd77a on branch master, for **wads 0.2.153** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.153) is behind the latest release on PyPI (0.2.154): `pip install wads` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | f5fd77a6d882ccf89937f78ff680891f808d53d5 |
| Branch              | master                                   |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 52222639336                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | f5fd77a6d882ccf89937f78ff680891f808d53d5 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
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

Latest release: 0.2.154, newer than the documented version (0.2.153).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout f5fd77a6d882ccf89937f78ff680891f808d53d5
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
