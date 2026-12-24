"""The commands, on real repositories.  Paths have no host, so nothing uses ssh."""

import subprocess

import pytest
from click.testing import CliRunner

import clones
import clones.config


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def area(tmp_path, monkeypatch):
    """A remote with one commit, and a config with clones of it at one/ and two/, both missing."""
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "t")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "t@example.org")
    git("init", "-q", "--bare", "up.git", cwd=tmp_path)
    git("clone", "-q", "up.git", "seed", cwd=tmp_path)
    git("commit", "-q", "--allow-empty", "-m", "first", cwd=tmp_path / "seed")
    git("push", "-q", "origin", "HEAD", cwd=tmp_path / "seed")
    (tmp_path / "hosts.toml").write_text("[hosts.one]\n[hosts.two]\n")
    (tmp_path / "config.toml").write_text(f"""
[product.p]
host = "*"
repo = ["up"]
remote = "{tmp_path}/{{repo}}.git"
path = "{tmp_path}/{{host}}"
""")
    monkeypatch.setenv("HOSTS_CONFIG", str(tmp_path / "hosts.toml"))
    monkeypatch.setattr(clones.config, "CONFIG_PATH", tmp_path / "config.toml")
    return tmp_path


def run(*args):
    return CliRunner().invoke(clones.cli, args)


def test_list(area):
    r = run("list")
    assert r.exit_code == 0 and r.output == f"[up]\n  {area}/one\n  {area}/two\n"


def test_sync_clones_what_is_missing_then_shares_changes(area):
    r = run("-r", "up", "sync")
    assert r.exit_code == 0 and (area / "one/.git").is_dir() and (area / "two/.git").is_dir(), r.output
    (area / "one/f").write_text("x")
    r = run("-r", "up", "sync")
    assert (area / "two/f").read_text() == "x", r.output


def test_sync_skips_bare_ones(area):
    with (area / "config.toml").open("a") as f:
        f.write('[[override]]\nhost = "two"\nproduct = ["p"]\nbare = true\n')
    r = run("-r", "up", "sync")
    assert "skipping 1 (bare=true" in r.output and (area / "one").is_dir() and not (area / "two").exists()


def test_run_and_status(area):
    run("-r", "up", "sync")
    assert run("-a", "run", "touch", "g").exit_code == 0 and (area / "two/g").exists()
    r = run("-a", "run", "-p", "ls")
    assert "all 2 repo(s) succeeded" in r.output
    r = run("-a", "status")
    assert r.exit_code == 0 and "uncommitted (1)" in r.output
    r = run("-a", "run", "false")
    assert r.exit_code == 1 and "exited with status 1" in r.output


def test_a_broken_config_is_reported_but_can_be_edited(area, monkeypatch):
    (area / "config.toml").write_text("[accounts]\n")
    r = run("list")
    assert r.exit_code == 1 and "unknown keys accounts" in r.output
    monkeypatch.setenv("EDITOR", "true")
    assert run("edit").exit_code == 0
    (area / "config.toml").write_text("")
    assert "unknown group" in run("-r", "x", "status").output


def test_warnings_of_the_shared_file(area):
    with (area / "hosts.toml").open("a") as f:
        f.write('color = "red"\n')
    r = run("list")
    assert r.exit_code == 0 and "warning:" in r.output and "color" in r.output


def test_the_group_is_that_of_the_current_repository(area, monkeypatch):
    run("-r", "up", "sync")
    git("init", "-q", "up", cwd=area)
    monkeypatch.chdir(area / "up")
    r = run("run", "true")
    assert r.exit_code == 0 and r.output.startswith("==> [up]"), r.output
    for place in (area / "seed", area):  # a repository that is no group, and no repository
        monkeypatch.chdir(place)
        r = run("status")
        assert r.exit_code == 1 and "specify a repo group" in r.output


def test_completions_command(area, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "conf"))
    (area / "config.toml").write_text("not [valid toml")
    assert run("list").exit_code == 1

    res = run("completions", "-s", "bash")
    assert res.exit_code == 0, res.output
    assert "_CLONES_COMPLETE=bash_complete" in res.output

    out = tmp_path / "x" / "_clones"
    assert run("completions", "-s", "zsh", "-o", str(out)).exit_code == 0
    assert out.read_text().startswith("#compdef clones")
    res = run("completions", "-s", "zsh", "-o", str(out))
    assert res.exit_code != 0 and "--force" in res.output
    assert run("completions", "-s", "zsh", "-o", str(out), "-f").exit_code == 0

    res = run("completions", "-s", "fish", "-i")
    path = tmp_path / "conf" / "fish" / "completions" / "clones.fish"
    assert res.exit_code == 0 and res.output.strip() == str(path)
    assert "fish_complete" in path.read_text()
    assert run("completions", "-s", "fish", "-i").exit_code != 0

    res = run("completions", "-s", "bash", "-i")
    assert res.output.strip() == str(tmp_path / "data" / "bash-completion" / "completions" / "clones")


def test_repo_completes_from_the_config(area):
    def complete(incomplete):
        env = {"_CLONES_COMPLETE": "bash_complete", "COMP_WORDS": f"clones -r {incomplete}", "COMP_CWORD": "2"}
        return CliRunner().invoke(clones.cli, prog_name="clones", env=env).output.split()

    assert complete("") == ["plain,up", "plain,all"]
    assert complete("u") == ["plain,up"]
    assert complete("x") == []
    (area / "config.toml").write_text("not [valid toml")
    assert complete("") == []
