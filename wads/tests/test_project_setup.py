"""Tests for wads.project_setup module."""

from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest


class TestNameAvailability:
    """Test name availability checking functions."""

    def test_pypi_project_url(self):
        from wads.project_setup import pypi_project_url

        url = pypi_project_url("wads")
        assert url == "https://pypi.org/project/wads/"

    def test_github_repo_url(self):
        from wads.project_setup import github_repo_url

        url = github_repo_url("myrepo", org="myorg")
        assert url == "https://github.com/myorg/myrepo"

    def test_is_available_on_pypi_existing_package(self):
        """Mock: package exists on PyPI → not available."""
        from wads.project_setup import is_available_on_pypi

        with patch("wads.project_setup.http_get_json", return_value={"info": {}}):
            assert is_available_on_pypi("some-package") is False

    def test_is_available_on_pypi_nonexistent_package(self):
        """Mock: package not on PyPI → available."""
        from wads.project_setup import is_available_on_pypi

        with patch("wads.project_setup.http_get_json", return_value=None):
            assert is_available_on_pypi("nonexistent-package") is True

    def test_check_name_availability_valid_name(self):
        """Mock both PyPI and GitHub checks."""
        from wads.project_setup import check_name_availability

        with (
            patch("wads.project_setup.is_available_on_pypi", return_value=True),
            patch("wads.project_setup.is_available_on_github", return_value=True),
            patch("wads.project_setup._resolve_org", return_value="testorg"),
        ):
            result = check_name_availability("goodname", github=True)

        assert result["name"] == "goodname"
        assert result["valid_pep508"] is True
        assert result["pypi_available"] is True
        assert result["github_available"] is True
        assert result["pypi_url"] is None  # available, so no URL
        assert result["github_url"] is None

    def test_check_name_availability_taken_on_pypi(self):
        from wads.project_setup import check_name_availability

        with (
            patch("wads.project_setup.is_available_on_pypi", return_value=False),
            patch("wads.project_setup.is_available_on_github", return_value=True),
            patch("wads.project_setup._resolve_org", return_value="testorg"),
        ):
            result = check_name_availability("taken", github=True)

        assert result["pypi_available"] is False
        assert result["pypi_url"] == "https://pypi.org/project/taken/"
        assert result["github_available"] is True

    def test_check_name_availability_invalid_name(self):
        from wads.project_setup import check_name_availability

        result = check_name_availability("_invalid_name_")
        assert result["valid_pep508"] is False
        assert result["pypi_available"] is None
        assert result["github_available"] is None

    def test_check_names_multiple(self):
        from wads.project_setup import check_names

        with (
            patch("wads.project_setup.is_available_on_pypi", return_value=True),
            patch("wads.project_setup.is_available_on_github", return_value=True),
            patch("wads.project_setup._resolve_org", return_value="testorg"),
        ):
            results = check_names(["name1", "name2"])

        assert len(results) == 2
        assert results[0]["name"] == "name1"
        assert results[1]["name"] == "name2"


class TestNameCandidates:
    """Test name candidate file operations."""

    def test_parse_name_file(self, tmp_path):
        from wads.project_setup import _parse_name_file

        f = tmp_path / "names.txt"
        f.write_text("# comment\nalpha\n\nbeta\n# another comment\ngamma\n")

        names = _parse_name_file(f)
        assert names == ["alpha", "beta", "gamma"]

    def test_load_name_candidates_from_file(self, tmp_path):
        from wads.project_setup import load_name_candidates

        f = tmp_path / "pool.txt"
        f.write_text("aaa\nbbb\nccc\n")

        names = load_name_candidates(f)
        assert names == ["aaa", "bbb", "ccc"]

    def test_load_name_candidates_deduplicates(self, tmp_path, monkeypatch):
        from wads import project_setup

        pool_dir = tmp_path / "name_candidates"
        pool_dir.mkdir()
        (pool_dir / "a.txt").write_text("alpha\nbeta\n")
        (pool_dir / "b.txt").write_text("beta\ngamma\n")

        monkeypatch.setattr(project_setup, "name_candidates_dir", lambda: pool_dir)

        # Need to also patch the import in list_name_candidate_files
        from wads import user_dirs
        monkeypatch.setattr(user_dirs, "name_candidates_dir", lambda: pool_dir)

        names = project_setup.load_name_candidates()
        assert "alpha" in names
        assert "beta" in names
        assert "gamma" in names
        assert len(names) == 3  # beta not duplicated

    def test_list_name_candidate_files_empty(self, tmp_path, monkeypatch):
        from wads import project_setup, user_dirs

        monkeypatch.setattr(user_dirs, "name_candidates_dir", lambda: tmp_path / "nonexistent")

        # Reimport to pick up the monkeypatch
        files = project_setup.list_name_candidate_files()
        assert files == []


class TestGitHubOperations:
    """Test GitHub-related functions."""

    def test_detect_github_username_from_gh(self):
        from wads.project_setup import detect_github_username

        mock_result = MagicMock()
        mock_result.stdout = ""
        mock_result.stderr = "Logged in to github.com account testuser (oauth_token)"

        with patch("subprocess.run", return_value=mock_result):
            with patch("shutil.which", return_value="/usr/bin/gh"):
                username = detect_github_username()
                assert username == "testuser"

    def test_detect_github_username_from_git_config(self):
        from wads.project_setup import detect_github_username

        # gh not installed
        def mock_which(cmd):
            return None if cmd == "gh" else "/usr/bin/git"

        mock_result = MagicMock()
        mock_result.returncode = 0
        mock_result.stdout = "gituser\n"

        with (
            patch("shutil.which", side_effect=mock_which),
            patch("subprocess.run", return_value=mock_result),
        ):
            username = detect_github_username()
            assert username == "gituser"

    def test_require_gh_raises_when_missing(self):
        from wads.project_setup import _require_gh

        with patch("shutil.which", return_value=None):
            with pytest.raises(EnvironmentError, match="GitHub CLI"):
                _require_gh()


class TestCreateMiscDocs:
    """Test dev docs creation."""

    def test_creates_default_sections(self, tmp_path):
        from wads.project_setup import create_misc_docs

        created = create_misc_docs(str(tmp_path))
        assert len(created) == 3

        docs_dir = tmp_path / "misc" / "docs"
        assert docs_dir.exists()
        assert (docs_dir / "research.md").exists()
        assert (docs_dir / "design.md").exists()
        assert (docs_dir / "roadmap.md").exists()

    def test_creates_custom_sections(self, tmp_path):
        from wads.project_setup import create_misc_docs

        created = create_misc_docs(str(tmp_path), sections=["api", "architecture"])
        assert len(created) == 2
        assert (tmp_path / "misc" / "docs" / "api.md").exists()
        assert (tmp_path / "misc" / "docs" / "architecture.md").exists()

    def test_skips_existing_files(self, tmp_path):
        from wads.project_setup import create_misc_docs

        # Create one file first
        docs_dir = tmp_path / "misc" / "docs"
        docs_dir.mkdir(parents=True)
        (docs_dir / "research.md").write_text("existing content")

        created = create_misc_docs(str(tmp_path))
        # Should only create design.md and roadmap.md
        assert len(created) == 2
        # Existing file should be untouched
        assert (docs_dir / "research.md").read_text() == "existing content"


class TestEnsurePypiSecret:
    """``ensure_pypi_secret`` (issue #205). Fake pypirc files only; ``gh`` is faked."""

    FAKE = "pypi-fake-token-for-tests"

    @pytest.fixture
    def gh(self, monkeypatch):
        """Fake ``subprocess.run`` for ``gh api`` / ``gh secret set``; records calls.

        ``repo_secrets`` / ``org_secrets``: names listed, or None to make that call fail.
        ``owner``: the repo owner's type.
        """
        import subprocess

        class Gh:
            calls: list = []
            repo_secrets: list | None = []
            org_secrets: list | None = []
            owner = "User"

        def fake_run(cmd, **kw):
            Gh.calls.append((list(cmd), kw.get("input")))
            if cmd[:2] == ["gh", "api"]:
                endpoint = cmd[2]
                if endpoint.endswith("/actions/organization-secrets"):
                    names = Gh.org_secrets
                elif endpoint.endswith("/actions/secrets"):
                    names = Gh.repo_secrets
                else:
                    names = [Gh.owner]
                if names is None:
                    raise subprocess.CalledProcessError(1, cmd)
                out = "\n".join(names)
                return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=b"", stderr=b"")

        Gh.calls = []
        Gh.repo_secrets, Gh.org_secrets, Gh.owner = [], [], "User"
        monkeypatch.setattr(subprocess, "run", fake_run)
        return Gh

    @pytest.fixture
    def project(self, tmp_path):
        def make(enabled=True):
            pp = tmp_path / "pyproject.toml"
            pp.write_text(
                '[project]\nname = "x"\nversion = "0.0.1"\n'
                f"[tool.wads.ci.publish]\nenabled = {str(enabled).lower()}\n"
            )
            return pp

        return make

    @pytest.fixture
    def pypirc(self, tmp_path):
        rc = tmp_path / ".pypirc"
        rc.write_text(f"[pypi]\nusername = __token__\npassword = {self.FAKE}\n")
        return rc

    def _sets(self, gh):
        return [c for c in gh.calls if c[0][:3] == ["gh", "secret", "set"]]

    def test_sets_secret_from_pypirc_via_stdin(self, gh, project, pypirc):
        from wads.project_setup import ensure_pypi_secret

        out = ensure_pypi_secret("me/pkg", pyproject=project(), environ={}, pypirc=pypirc)
        assert out["status"] == "set"
        (cmd, stdin), = self._sets(gh)
        assert cmd == ["gh", "secret", "set", "PYPI_PASSWORD", "--repo", "me/pkg"]
        assert stdin == self.FAKE.encode()
        assert all(self.FAKE not in " ".join(c) for c, _ in gh.calls)
        assert self.FAKE not in repr(out)

    def test_env_beats_pypirc(self, gh, project, pypirc):
        from wads.project_setup import ensure_pypi_secret

        ensure_pypi_secret(
            "me/pkg", pyproject=project(), environ={"PYPI_PASSWORD": "pypi-env"}, pypirc=pypirc
        )
        assert self._sets(gh)[0][1] == b"pypi-env"

    def test_existing_repo_secret_is_left_alone(self, gh, project, pypirc):
        from wads.project_setup import ensure_pypi_secret

        gh.repo_secrets = ["pypi_password"]  # GitHub names are case-insensitive
        out = ensure_pypi_secret("me/pkg", pyproject=project(), environ={}, pypirc=pypirc)
        assert out["status"] == "already_present"
        assert not self._sets(gh)

    def test_org_secret_visible_to_repo_is_left_alone(self, gh, project, pypirc):
        from wads.project_setup import ensure_pypi_secret

        gh.owner, gh.org_secrets = "Organization", ["PYPI_PASSWORD"]
        out = ensure_pypi_secret("org/pkg", pyproject=project(), environ={}, pypirc=pypirc)
        assert out["status"] == "already_present"
        assert not self._sets(gh)

    def test_org_secret_lookup_failure_never_sets(self, gh, project, pypirc):
        """An org member's 403 must not be read as 'no org secret' (it would shadow it)."""
        from wads.project_setup import ensure_pypi_secret

        gh.owner, gh.org_secrets = "Organization", None
        out = ensure_pypi_secret("org/pkg", pyproject=project(), environ={}, pypirc=pypirc)
        assert out["status"] == "unknown"
        assert not self._sets(gh)

    def test_repo_secret_lookup_failure_never_sets(self, gh, project, pypirc):
        from wads.project_setup import ensure_pypi_secret

        gh.repo_secrets = None
        out = ensure_pypi_secret("me/pkg", pyproject=project(), environ={}, pypirc=pypirc)
        assert out["status"] == "unknown"
        assert not self._sets(gh)

    def test_org_repo_without_org_secret_gets_one(self, gh, project, pypirc):
        from wads.project_setup import ensure_pypi_secret

        gh.owner = "Organization"
        out = ensure_pypi_secret("org/pkg", pyproject=project(), environ={}, pypirc=pypirc)
        assert out["status"] == "set"

    def test_malformed_ci_table_does_not_raise(self, gh, tmp_path, pypirc):
        from wads.project_setup import ensure_pypi_secret

        pp = tmp_path / "pyproject.toml"
        pp.write_text('[project]\nname = "x"\n[tool.wads.ci]\npublish = true\n')
        out = ensure_pypi_secret("me/pkg", pyproject=pp, environ={}, pypirc=pypirc)
        assert out["status"] == "no_pyproject"

    def test_publish_disabled_does_nothing(self, gh, project, pypirc):
        from wads.project_setup import ensure_pypi_secret

        out = ensure_pypi_secret(
            "me/pkg", pyproject=project(enabled=False), environ={}, pypirc=pypirc
        )
        assert out["status"] == "publish_disabled"
        assert not gh.calls

    def test_no_token_gives_remedy_and_sets_nothing(self, gh, project, tmp_path):
        from wads.project_setup import ensure_pypi_secret

        out = ensure_pypi_secret(
            "me/pkg", pyproject=project(), environ={}, pypirc=tmp_path / "missing"
        )
        assert out["status"] == "no_token"
        assert "wads-secrets add PYPI_PASSWORD" in out["message"]
        assert not self._sets(gh)

    def test_missing_pyproject(self, gh, tmp_path):
        from wads.project_setup import ensure_pypi_secret

        out = ensure_pypi_secret("me/pkg", pyproject=tmp_path / "nope.toml")
        assert out["status"] == "no_pyproject"

    def test_gh_set_failure_is_reported_without_the_value(self, gh, project, pypirc):
        from wads.project_setup import ensure_pypi_secret

        with patch("wads.secrets_cli.set_github_secret", return_value=False):
            out = ensure_pypi_secret("me/pkg", pyproject=project(), environ={}, pypirc=pypirc)
        assert out["status"] == "failed"
        with patch("wads.secrets_cli.set_github_secret", side_effect=FileNotFoundError(self.FAKE)):
            out = ensure_pypi_secret("me/pkg", pyproject=project(), environ={}, pypirc=pypirc)
        assert out["status"] == "failed"
        assert self.FAKE not in repr(out)


class TestRepositoryVisibility:
    """A repository starts private; ``public=True`` is the explicit choice (#283). A fake ``gh``: nothing is created."""

    def _create(self, tmp_path, **kw):
        from wads import project_setup as ps

        with (
            patch.object(ps, "_require_gh"),
            patch.object(ps.subprocess, "run") as run,
        ):
            ps.create_github_repo("pkg", org="me", clone_dir=str(tmp_path), **kw)
        return run.call_args.args[0]

    def test_create_github_repo_is_private_by_default(self, tmp_path):
        cmd = self._create(tmp_path)
        assert "--private" in cmd and "--public" not in cmd

    def test_create_github_repo_public_on_request(self, tmp_path):
        cmd = self._create(tmp_path, public=True)
        assert "--public" in cmd and "--private" not in cmd

    def _setup(self, tmp_path, **kw):
        from wads import project_setup as ps

        with (
            patch.object(ps, "repo_exists", return_value=False),
            patch.object(ps, "create_github_repo") as create,
            patch("wads.populate.populate_pkg_dir"),
            patch.object(ps, "ensure_pypi_secret", return_value={"status": "set", "message": ""}),
        ):
            ps.setup_project("pkg", org="me", proj_rootdir=str(tmp_path / "pkg"), verbose=False, **kw)
        return create.call_args.kwargs

    def test_setup_project_creates_a_private_repo_by_default(self, tmp_path):
        assert self._setup(tmp_path)["public"] is False

    def test_setup_project_passes_public_through(self, tmp_path):
        assert self._setup(tmp_path, public=True)["public"] is True

    def test_the_private_default_says_how_to_publish_later(self, tmp_path, capsys):
        from wads import project_setup as ps

        with (
            patch.object(ps, "repo_exists", return_value=False),
            patch.object(ps, "create_github_repo"),
            patch("wads.populate.populate_pkg_dir"),
            patch.object(ps, "ensure_pypi_secret", return_value={"status": "set", "message": ""}),
        ):
            ps.setup_project("pkg", org="me", proj_rootdir=str(tmp_path / "pkg"))
        assert "gh repo edit me/pkg --visibility public --accept-visibility-change-consequences" in capsys.readouterr().out

    def test_a_private_repo_is_noted_in_the_result(self, tmp_path):
        from wads import project_setup as ps

        with (
            patch.object(ps, "repo_exists", return_value=False),
            patch.object(ps, "create_github_repo"),
            patch("wads.populate.populate_pkg_dir"),
            patch.object(ps, "ensure_pypi_secret", return_value={"status": "set", "message": ""}),
        ):
            res = ps.setup_project("pkg", org="me", proj_rootdir=str(tmp_path / "pkg"), verbose=False)
            res_public = ps.setup_project("pkg", org="me", proj_rootdir=str(tmp_path / "pkg"), verbose=False, public=True)
        assert "repo_private:me/pkg" in res["warnings"]
        assert "repo_private:me/pkg" not in res_public["warnings"]


class TestSetupProjectCommand:
    """The ``setup-project`` command: every flag is off by default, so ``--public`` means public and nothing is turned off by accident."""

    def _run(self, *argv):
        from wads.__main__ import main

        with (
            patch("wads.project_setup.setup_project", return_value={}) as sp,
            patch("sys.argv", ["wads", "setup-project", *argv]),
            pytest.raises(SystemExit),
        ):
            main()
        return sp.call_args.kwargs

    def test_defaults_create_a_private_populated_repo(self):
        kw = self._run("pkg")
        assert kw["public"] is False and kw["create_repo"] is True and kw["populate"] is True

    def test_public_flag(self):
        assert self._run("pkg", "--public")["public"] is True

    def test_steps_are_turned_off_by_no_flags(self):
        kw = self._run("pkg", "--no-create-repo", "--no-populate")
        assert kw["create_repo"] is False and kw["populate"] is False


class TestSetupProjectPypiSecret:
    def _run(self, tmp_path, outcome, **kw):
        from wads import project_setup as ps

        with (
            patch.object(ps, "repo_exists", return_value=False),
            patch.object(ps, "create_github_repo"),
            patch("wads.populate.populate_pkg_dir"),
            patch.object(ps, "ensure_pypi_secret", return_value=outcome) as ens,
        ):
            res = ps.setup_project(
                "pkg", org="me", proj_rootdir=str(tmp_path / "pkg"), verbose=False, **kw
            )
        return res, ens

    def test_step_recorded_when_set(self, tmp_path):
        res, ens = self._run(tmp_path, {"status": "set", "message": "ok"}, public=True)
        assert "pypi_secret_set" in res["steps_completed"]
        assert ens.call_args.args[0] == "me/pkg"

    def test_warning_when_no_token(self, tmp_path):
        res, _ = self._run(tmp_path, {"status": "no_token", "message": "remedy"}, public=True)
        assert "pypi_secret_no_token" in res["warnings"]

    def test_pre_existing_repo_is_left_alone(self, tmp_path):
        from wads import project_setup as ps

        with (
            patch.object(ps, "repo_exists", return_value=True),
            patch("wads.populate.populate_pkg_dir"),
            patch.object(ps, "ensure_pypi_secret") as ens,
        ):
            ps.setup_project("pkg", org="me", proj_rootdir=str(tmp_path / "pkg"), verbose=False)
        ens.assert_not_called()

    def test_opt_out_and_no_repo(self, tmp_path):
        _, ens = self._run(tmp_path, {"status": "set", "message": ""}, set_pypi_secret=False)
        ens.assert_not_called()
        _, ens = self._run(tmp_path, {"status": "set", "message": ""}, create_repo=False)
        ens.assert_not_called()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])


def test_check_name_availability_skips_github_by_default():
    from wads.project_setup import check_name_availability

    with (
        patch("wads.project_setup.is_available_on_pypi", return_value=True),
        patch("wads.project_setup.is_available_on_github") as gh,
    ):
        result = check_name_availability("goodname")
    gh.assert_not_called()
    assert result["github_available"] is None
    assert result["npm_available"] is None


class TestPrivateRepoSkipsPypiSecret:
    """#288: a private repo gets no PyPI secret, so its first push cannot publish."""

    def _run(self, tmp_path, **kw):
        from wads import project_setup as ps

        with (
            patch.object(ps, "repo_exists", return_value=False),
            patch.object(ps, "create_github_repo"),
            patch("wads.populate.populate_pkg_dir"),
            patch.object(ps, "ensure_pypi_secret", return_value={"status": "set", "message": ""}) as secret,
        ):
            res = ps.setup_project("pkg", org="me", proj_rootdir=str(tmp_path / "pkg"), verbose=False, **kw)
        return res, secret

    def test_private_default_sets_no_secret(self, tmp_path):
        res, secret = self._run(tmp_path)
        secret.assert_not_called()
        assert "pypi_secret_skipped_private" in res["warnings"]

    def test_public_still_sets_it(self, tmp_path):
        res, secret = self._run(tmp_path, public=True)
        secret.assert_called_once()
        assert "pypi_secret_set" in res["steps_completed"]


def test_private_setup_disables_publishing_and_keeps_comments(tmp_path):
    from wads.project_setup import disable_publishing

    p = tmp_path / "pyproject.toml"
    p.write_text("[tool.wads.ci.publish]\n# keep me\nenabled = true\nskip_ci_marker = \"[skip ci]\"\n[tool.x]\nenabled = true\n")
    assert disable_publishing(str(p)) is True
    text = p.read_text()
    assert "# keep me" in text and "enabled = false" in text and text.count("enabled = true") == 1
    assert disable_publishing(str(p)) is True  # idempotent
    assert disable_publishing(str(tmp_path / "missing.toml")) is False
