"""Docs redirect stubs for moved Pages sites (i2mint/wads#248)."""

import pytest

from wads.docs_redirects import redirect_site, write_redirect_site


def test_site_has_a_stub_per_project_and_a_forwarding_404(tmp_path):
    moved = {"a": "https://new.github.io/a/", "b": "https://new.github.io/b"}
    paths = write_redirect_site(moved, tmp_path)
    assert {p.relative_to(tmp_path).as_posix() for p in paths} == {
        "index.html", "404.html", "a/index.html", "b/index.html"
    }
    assert "https://new.github.io/a/" in (tmp_path / "a" / "index.html").read_text()
    four = (tmp_path / "404.html").read_text()
    assert '"a"' in four and '"b"' in four


def test_unsafe_input_is_refused_or_escaped():
    with pytest.raises(ValueError):
        redirect_site({"../x": "https://h/"})
    with pytest.raises(ValueError):
        redirect_site({"x": "javascript:alert(1)"})
    assert '"><script>' not in redirect_site({"x": 'https://h/"><script>'})["x/index.html"]
