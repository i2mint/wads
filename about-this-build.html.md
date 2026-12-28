# About this build

This documentation was built on **2026-12-28 04:06 UTC** from commit 5a88768 on branch master, for **wads 0.2.152** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.2.152) is ahead of the latest release on PyPI (0.2.151): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 5a88768a427454faa39147c3bb0f3b71606642be |
| Branch              | master                                   |
| Tags at this commit | 0.2.152                                  |
| Working tree        | clean                                    |
| Remote              | https://github.com/i2mint/wads           |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | i2mint/wads                                                                   |
| Run          | 52220842104                                                                   |
| Ref          | refs/heads/master                                                             |
| Event commit | f9484ee9654c27d6edb5fc66f1fb56b728b17bdd (in the history of the built commit) |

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

Latest release: 0.2.151, older than the documented version (0.2.152).

## Reproduce

```bash
git clone https://github.com/i2mint/wads && cd wads
git checkout 5a88768a427454faa39147c3bb0f3b71606642be
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
