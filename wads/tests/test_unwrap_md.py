"""unwrap_md joins hard-wrapped prose and leaves every other block alone (wads#263)."""

import importlib.util
from pathlib import Path

_PATH = (
    Path(__file__).parents[1] / "data/skills/wads-docs-coverage/scripts/unwrap_md.py"
)
spec = importlib.util.spec_from_file_location("_unwrap_md_under_test", _PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
unwrap_md = mod.unwrap_md


def test_paragraphs_and_list_items_are_joined():
    src = "One\ntwo\nthree.\n\n- item a\n  continues\n- item b\n\n1. first\n   more\n"
    assert (
        unwrap_md(src)
        == "One two three.\n\n- item a continues\n- item b\n\n1. first more\n"
    )


def test_indented_output_blocks_after_a_paragraph_are_not_joined():
    src = "Prints:\n\n    line 1\n    line 2\n\nAfter.\n"
    assert unwrap_md(src) == src
    glued = "Run it:\n    $ cmd\n"
    assert unwrap_md(glued) == glued


def test_fences_tables_headings_quotes_html_refs_rules_are_untouched():
    src = (
        "# Title\n\n```python\nx = 1\ny = 2\n```\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n"
        "> quoted\n> lines\n\n<!-- note\nmultiline -->\n\n[ref]: http://x\n\n---\n\n~~~\na\nb\n~~~\n"
    )
    assert unwrap_md(src) == src


def test_hard_breaks_are_kept():
    src = "line one  \nline two\\\nline three\nfour\n"
    assert unwrap_md(src) == "line one  \nline two\\\nline three four\n"


def test_front_matter_and_idempotence():
    src = "---\ntitle: x\ndescr: y\n---\n\nWrapped\ntext.\n"
    once = unwrap_md(src)
    assert once == "---\ntitle: x\ndescr: y\n---\n\nWrapped text.\n"
    assert unwrap_md(once) == once


def test_cli_rewrites_in_place_and_check_does_not(tmp_path):
    f = tmp_path / "a.md"
    f.write_text("a\nb\n")
    assert mod.main([str(f), "--check"]) == 1 and f.read_text() == "a\nb\n"
    assert mod.main([str(f)]) == 0 and f.read_text() == "a b\n"
    assert mod.main([str(f), "--check"]) == 0


def test_setext_headings_are_kept():
    src = "Title\n=====\n\nBody\nwraps.\n"
    assert unwrap_md(src) == "Title\n=====\n\nBody wraps.\n"


def test_a_fence_indented_inside_a_list_item_stays_a_block():
    src = "1. Install:\n\n    ```bash\n    pip install x\n    pip install y\n    ```\n\n2. Done\n"
    assert unwrap_md(src) == src
    glued = "1. Install:\n    ```bash\n    a\n    b\n    ```\n"
    assert unwrap_md(glued) == glued


def test_an_indented_code_block_outside_a_list_does_not_open_a_fence():
    src = "Para\n\n    ```\n    shown\n\nText\nwrapped.\n\n```python\na = 1\nb = 2\n```\n"
    assert unwrap_md(src) == "Para\n\n    ```\n    shown\n\nText wrapped.\n\n```python\na = 1\nb = 2\n```\n"


def test_a_fence_closes_only_on_a_bare_fence_at_least_as_long():
    src = "```\na\n```python\nb\nc\n```\n\nafter\nwrapped\n"
    assert unwrap_md(src) == "```\na\n```python\nb\nc\n```\n\nafter wrapped\n"
    longer = "````markdown\n```\ninner\nlines\n```\n````\n"
    assert unwrap_md(longer) == longer


def test_a_fence_ends_a_lists_reach_and_indented_list_markers_do_not_start_one():
    after_fence = "- a\n```\nx\n```\n    ```\n    l1\n    l2\n"
    assert unwrap_md(after_fence) == after_fence
    indented_code = "Para\n\n    - x\n    ```\n    l1\n    l2\n```\nk\n```\n"
    assert unwrap_md(indented_code) == indented_code


def test_crlf_input_keeps_crlf_endings(tmp_path):
    """Issue #294: a CRLF paragraph used to come back LF-joined, then CRLF lines."""
    src = "A long\r\nsentence.\r\n\r\n- an item\r\n  wraps\r\n\r\n```\r\nkeep\r\nthis\r\n```\r\n"
    want = "A long sentence.\r\n\r\n- an item wraps\r\n\r\n```\r\nkeep\r\nthis\r\n```\r\n"
    assert unwrap_md(src) == want
    path = tmp_path / "a.md"
    path.write_bytes(src.encode())
    assert mod.main([str(path)]) == 0
    assert path.read_bytes() == want.encode()  # the CLI neither converts nor mixes endings


def test_a_file_mixing_endings_is_left_byte_identical(tmp_path, capsys):
    src = "# T\n\npara one\r\n\nmore\nwrapped\n"
    assert unwrap_md(src) == src
    path = tmp_path / "m.md"
    path.write_bytes(src.encode())
    assert mod.main([str(path), "--check"]) == 0
    assert "skipped (mixed line endings)" in capsys.readouterr().err
    assert mod.main([str(path)]) == 0
    assert path.read_bytes() == src.encode()
