# wads.docs_redirects

Redirect stubs for GitHub Pages sites whose project moved to another owner (i2mint/wads#248).

GitHub redirects repository URLs after a transfer, but not Pages: the old
`<old-owner>.github.io/<project>/` returns 404. A user site serves `/<project>/` only
where no project site of that name exists, so a user-site folder with one stub per moved
project is inert until each transfer and takes over the moment the old Pages site goes.

[`redirect_site()`](#wads.docs_redirects.redirect_site) returns the files (relative path -> text), [`write_redirect_site()`](#wads.docs_redirects.write_redirect_site)
writes them:

```default
write_redirect_site({"wads": "https://i2mint.github.io/wads/"}, "old-owner.github.io")
```

Each project gets `<name>/index.html` (meta refresh + canonical link), the root gets an
index listing them, and `404.html` forwards deep links (`/<name>/some/page.html`) for the
moved names only.

```pycon
>>> files = redirect_site({"pkg": "https://new.github.io/pkg/"})
>>> sorted(files)
['404.html', 'index.html', 'pkg/index.html']
>>> 'rel="canonical" href="https://new.github.io/pkg/"' in files["pkg/index.html"]
True
```

### Functions

| [`redirect_site`](#wads.docs_redirects.redirect_site)(moved)                | The files of a user site that redirects each `name` to its new `url`.                                             |
|--------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------|
| [`write_redirect_site`](#wads.docs_redirects.write_redirect_site)(moved, out_dir) | Write [`redirect_site()`](#wads.docs_redirects.redirect_site) under `out_dir`; return the paths written. |

### wads.docs_redirects.redirect_site(moved)

The files of a user site that redirects each `name` to its new `url`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### wads.docs_redirects.write_redirect_site(moved, out_dir)

Write [`redirect_site()`](#wads.docs_redirects.redirect_site) under `out_dir`; return the paths written.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)]
