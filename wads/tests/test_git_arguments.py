"""git gets its arguments as they are: a message, a name or a URL is never a command.

Offline: every repository is a local one in ``tmp_path``.
"""

import os
import shutil
import subprocess

import pytest

from wads import pack, populate
from wads.util import git, split_command

# Quotes, variables, substitutions and separators, as someone may write in a message.
MESSAGES = [
    "plain",
    'a "quoted" word',
    "it's done",
    "costs $HOME and $(touch made.txt)",
    "run `touch made.txt`",
    "one; touch made.txt && touch made.txt | touch made.txt",
    "two\nlines",
    "--amend",
    "100% *",
    "naïve café",
]


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository with one commit and a local remote; the current folder is its root."""
    remote, root = tmp_path / "remote.git", tmp_path / "my project"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    monkeypatch.chdir(root)
    for command in (
        ["config", "user.email", "t@example.org"],
        ["config", "user.name", "t"],
        ["config", "commit.gpgsign", "false"],
        ["config", "core.autocrlf", "false"],
        ["config", "push.autoSetupRemote", "true"],
        ["remote", "add", "origin", str(remote)],
    ):
        git(command)
    (root / "first.txt").write_text("1")
    git("add first.txt")
    git('commit -m "first commit"')
    git("push -u origin HEAD")
    return root


def _last_message():
    return git("log -1 --format=%B")


def _files_of_last_commit():
    return set(git("show --name-only --format= HEAD").splitlines())


def test_a_string_is_split_like_a_shell_would(repo):
    assert _last_message() == "first commit"
    git("commit --allow-empty -m 'single quotes'")
    assert _last_message() == "single quotes"
    with pytest.warns(UserWarning, match="don't need"):
        assert git("git status --short") == ""


def test_a_failing_command_raises(repo):
    with pytest.raises(subprocess.CalledProcessError):
        git("no-such-command")


@pytest.mark.parametrize("message", MESSAGES)
def test_git_takes_a_list_of_arguments(repo, message):
    git(["commit", "--allow-empty", "-m", message])
    assert _last_message() == message
    assert not (repo / "made.txt").exists()


def test_a_string_has_no_shell_syntax(repo):
    git('commit --allow-empty -m "$(touch made.txt) $HOME"')
    assert _last_message() == "$(touch made.txt) $HOME"
    assert not (repo / "made.txt").exists()


@pytest.mark.parametrize("message", MESSAGES)
def test_commit_and_push_keeps_the_message(repo, message):
    (repo / "new.txt").write_text("2")
    pack.git_commit_and_push(
        str(repo),
        version="0.1.2",
        commit_message=message,
        answer_yes_to_all_prompts=True,
        verbose=False,
    )
    assert _last_message() == f"0.1.2: {message}"
    assert _files_of_last_commit() == {"new.txt"}
    assert git("rev-parse HEAD") == git("rev-parse @{u}")


@pytest.mark.parametrize("message", MESSAGES)
def test_check_in_keeps_the_message(repo, message):
    (repo / "first.txt").write_text("2")
    pack.check_in(
        message,
        auto_choose_default_action=True,
        bypass_docstring_validation=True,
        bypass_tests=True,
        bypass_code_formatting=True,
    )
    assert _last_message() == message
    assert not (repo / "made.txt").exists()


def _commit(repo, **kwargs):
    pack.git_commit_and_push(
        str(repo), version="1", answer_yes_to_all_prompts=True, verbose=False, **kwargs
    )


expands_patterns = pytest.mark.skipif(
    os.name == "nt", reason="as with cmd.exe, git itself reads the patterns there"
)


@expands_patterns
def test_an_unquoted_pattern_is_what_it_matches(tmp_path):
    (tmp_path / "sub").mkdir()
    for name in (".hidden", "a b.txt", "-x.txt", "sub/c.txt", "z.md"):
        (tmp_path / name).write_text("")

    def split(command):
        return split_command(command, folder=str(tmp_path))

    assert split("add *") == ["add", "./-x.txt", "a b.txt", "sub", "z.md"]
    assert split("add *.md sub/*.txt") == ["add", "z.md", "sub/c.txt"]
    assert split("add *.none [") == ["add", "*.none", "["]
    for quoted in ("'*.md'", '"*.md"', "\\*.md"):
        assert split(f"add {quoted} z.*") == ["add", "*.md", "z.md"]


@expands_patterns
@pytest.mark.parametrize(
    "command",
    [
        "'[id]'*",
        '"[id]"*.js',
        r"\**.txt",
        '"*"[!a]*',
        "a'*'b *.css",
        "'?'* [ab]*",
        r"'a b'* a\ b* \[id\]*",
        "--x='*' .h* 'none'*",
    ],
)
def test_quoted_and_unquoted_parts_of_a_word_match_as_in_a_shell(tmp_path, command):
    names = "d data.js index.js [id].js [id].css *a.txt *.txt b.txt a*b ?q aq .hid"
    for name in [*names.split(), "a b.md"]:
        (tmp_path / name).write_text("")
    shell = subprocess.run(
        f"printf '%s\\n' {command}",
        shell=True,
        cwd=tmp_path,
        env={"LC_ALL": "C", "PATH": os.environ["PATH"]},
        capture_output=True,
        text=True,
        check=True,
    )
    assert split_command(command, folder=str(tmp_path)) == shell.stdout.splitlines()


@expands_patterns
def test_a_star_in_a_string_leaves_dotfiles_out(repo):
    (repo / ".hidden").write_text("h")
    (repo / "new.txt").write_text("n")
    pack.check_in(
        "message",
        auto_choose_default_action=True,
        bypass_docstring_validation=True,
        bypass_tests=True,
        bypass_code_formatting=True,
        pre_git_hooks=["add *"],
    )
    assert _files_of_last_commit() == {"new.txt"}
    assert git("status --short") == "?? .hidden"


@expands_patterns
def test_star_leaves_dotfiles_out(repo, tmp_path, monkeypatch):
    (repo / ".hidden").write_text("h")
    (repo / "sub").mkdir()
    for name in ("a b.txt", "-x.txt", "sub/.inner", "sub/c.txt"):
        (repo / name).write_text(name)
    monkeypatch.chdir(tmp_path)  # the package's folder counts, not the current one
    _commit(repo)
    monkeypatch.chdir(repo)
    assert _files_of_last_commit() == {"a b.txt", "-x.txt", "sub/.inner", "sub/c.txt"}


def test_default_add_skips_ignored_release_files(repo):
    (repo / ".gitignore").write_text("dist/\nnotes.txt\n")
    (repo / "dist").mkdir()
    (repo / "dist" / "release.whl").write_text("wheel")
    (repo / "notes.txt").write_text("local notes")
    (repo / "first.txt").write_text("new version")
    _commit(repo)
    assert _files_of_last_commit() == {"first.txt"}
    assert git("rev-parse HEAD") == git("rev-parse @{u}")


def test_default_add_stages_deletions_and_tracked_files_in_an_ignored_folder(repo):
    (repo / "dist").mkdir()
    (repo / "dist" / "kept.txt").write_text("1")
    git("add dist/kept.txt")
    git("commit -m tracked")
    (repo / ".gitignore").write_text("dist/\n")
    (repo / "dist" / "kept.txt").write_text("2")
    (repo / "dist" / "new.whl").write_text("wheel")
    (repo / "first.txt").unlink()
    _commit(repo)
    assert _files_of_last_commit() == {"first.txt", "dist/kept.txt"}
    assert git("status --short") == "?? .gitignore"


def test_what_to_add_takes_names_patterns_and_options(repo):
    for name in ("a.txt", "b.txt", "c.md", "d e.md", ".hidden"):
        (repo / name).write_text(name)
    _commit(repo, what_to_add="a.* 'd e.md'")
    assert _files_of_last_commit() == {"a.txt", "d e.md"}
    _commit(repo, what_to_add="-A")
    assert _files_of_last_commit() == {"b.txt", "c.md", ".hidden"}


@pytest.fixture
def cloned(monkeypatch):
    """The commands populate_proj_from_url runs; the populating itself is left out."""
    commands = []

    def check_output(command, **kwargs):
        commands.append((command, kwargs))
        return b""

    monkeypatch.setattr(populate.subprocess, "check_output", check_output)
    monkeypatch.setattr(populate, "populate_pkg_dir", lambda *a, **k: None)
    return commands


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/someone/thing",
        "https://github.com/someone/thing; touch made.txt",
        "https://github.com/someone/$(touch made.txt)",
    ],
)
def test_the_url_to_clone_is_one_argument(cloned, tmp_path, url):
    populate.populate_proj_from_url(
        url, proj_rootdir=str(tmp_path), description="d", verbose=False
    )
    assert cloned == [(["git", "clone", "--", url], {})]


# Each means something else to Python's glob than to a shell, or once did here.
PATTERNS = """
['!'a]*  [a"-"c]*  [a-c]*  ["]"a]*  []a]*  [!]a]*  [^a]*  [!a]*  [!'!']*  ['!']*  ['!-']*
['^']*  [\\^a]*  [a^]*  [[:digit:]]*  [![:digit:]]*  [^[:alpha:][:punct:]]*  [[:punct:]]*
[[:upper:]-]*  [[:digit:]"!"]*  [[:nothing:]]*  [a-]*  [-a]*  [!-]*  ["["]*  [[]*  ['*']*
['!'-9]*  ['!'!]*  ['!'-]*  []\\]]*  ['-'.-]*  [!]*  [^]*  [![:nothing:]]*  [z-a]*  [+-0]*  [[-^]*
'['a]*  [a']'  [ab  *']'*  "-"*  [':'a]*  [[':digit:']]*  a[/]*  *[[:space:]]*
""".split()


@expands_patterns
@pytest.mark.skipif(shutil.which("bash") is None, reason="compared with bash")
@pytest.mark.parametrize("pattern", PATTERNS)
def test_a_pattern_selects_what_it_does_in_a_shell(tmp_path, pattern):
    for name in "a b c z B 5 ! ^ - ] [ * : d: a] a-c _ é []".split():
        (tmp_path / f"{name}1").write_text("")
    (tmp_path / "x y").write_text("")
    script = f"printf '%s\\0' {pattern}"
    env = {**os.environ, "LC_ALL": "C"}
    shell = subprocess.run(
        ["bash", "--norc", "-c", script], cwd=tmp_path, env=env, capture_output=True
    )
    expected = [os.fsdecode(name) for name in shell.stdout.split(b"\0")[:-1]]
    expected = [f"./{n}" if n[0] in "-:" else n for n in expected]
    assert split_command(pattern, folder=str(tmp_path)) == expected


@expands_patterns
def test_a_character_that_stands_for_another_one_is_itself(tmp_path):
    (tmp_path / "a.txt").write_text("")
    typed = "add \ue000 '*' *.txt"
    assert split_command(typed, folder=str(tmp_path)) == typed.replace("'", "").split()
