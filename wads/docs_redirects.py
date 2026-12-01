"""Redirect stubs for GitHub Pages sites whose project moved to another owner (i2mint/wads#248).

GitHub redirects repository URLs after a transfer, but not Pages: the old
``<old-owner>.github.io/<project>/`` returns 404. A user site serves ``/<project>/`` only
where no project site of that name exists, so a user-site folder with one stub per moved
project is inert until each transfer and takes over the moment the old Pages site goes.

:func:`redirect_site` returns the files (relative path -> text), :func:`write_redirect_site`
writes them::

    write_redirect_site({"wads": "https://i2mint.github.io/wads/"}, "old-owner.github.io")

Each project gets ``<name>/index.html`` (meta refresh + canonical link), the root gets an
index listing them, and ``404.html`` forwards deep links (``/<name>/some/page.html``) for the
moved names only.

>>> files = redirect_site({"pkg": "https://new.github.io/pkg/"})
>>> sorted(files)
['404.html', 'index.html', 'pkg/index.html']
>>> 'rel="canonical" href="https://new.github.io/pkg/"' in files["pkg/index.html"]
True
"""

from __future__ import annotations

import html
import json
from collections.abc import Mapping
from pathlib import Path

_STUB = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Moved: {name}</title>
<link rel="canonical" href="{url}">
<meta http-equiv="refresh" content="0; url={url}">
<meta name="viewport" content="width=device-width, initial-scale=1">
</head><body><p>{name} moved to <a href="{url}">{url}</a>.</p></body></html>
"""

_INDEX = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Moved projects</title>
<meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body><h1>Moved projects</h1><ul>
{items}
</ul></body></html>
"""

_NOT_FOUND = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Not found</title>
<meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body><p id="msg">Page not found.</p>
<script>
var moved = {moved};
var parts = location.pathname.split("/").filter(Boolean);
if (parts.length && Object.prototype.hasOwnProperty.call(moved, parts[0])) {{
  var base = moved[parts[0]].replace(/\\/$/, "");
  location.replace(base + "/" + parts.slice(1).join("/") + location.search + location.hash);
}}
</script></body></html>
"""


def redirect_site(moved: Mapping[str, str]) -> dict[str, str]:
    """The files of a user site that redirects each ``name`` to its new ``url``."""
    for name, url in moved.items():
        if not name or "/" in name or name.startswith("."):
            raise ValueError(f"project name must be a plain folder name, got {name!r}")
        if not url.startswith(("https://", "http://")):
            raise ValueError(f"{name}: url must be http(s), got {url!r}")
    files = {
        f"{name}/index.html": _STUB.format(
            name=html.escape(name), url=html.escape(url, quote=True)
        )
        for name, url in moved.items()
    }
    items = "\n".join(
        f'<li><a href="{html.escape(name, quote=True)}/">{html.escape(name)}</a></li>'
        for name in moved
    )
    files["index.html"] = _INDEX.format(items=items)
    files["404.html"] = _NOT_FOUND.format(
        moved=json.dumps(dict(moved)).replace("</", "<\\/")
    )
    return files


def write_redirect_site(moved: Mapping[str, str], out_dir: str | Path) -> list[Path]:
    """Write :func:`redirect_site` under ``out_dir``; return the paths written."""
    out = Path(out_dir)
    paths = []
    for rel, text in redirect_site(moved).items():
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths
