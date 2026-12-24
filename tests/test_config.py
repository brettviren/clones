from pathlib import Path

import pytest
from teli import TeliError

from clones.config import load, parse_path

HOSTS = """
[defaults]
account = "a"
[hosts.h1]
tags = ["home"]
[hosts.h2]
tags = ["home", "old"]
[hosts.h3]
account = "b"
hostname = "h3.example.org"
"""

GITHUB = """
[product.github]
host = "*"
repo = ["tools", "clones"]
remote = "git@github.com:me/{repo}.git"
path = "{host.destination}:dev/{repo}"
"""


@pytest.fixture
def groups(tmp_path):
    def groups(text, hosts=HOSTS):
        (tmp_path / "config.toml").write_text(text)
        (tmp_path / "hosts.toml").write_text(hosts)
        return load(tmp_path / "config.toml", tmp_path / "hosts.toml")[0]

    return groups


def labels(clones):
    return [c.label for c in clones]


def test_a_product_makes_a_group_per_repo(groups):
    got = groups(GITHUB)
    assert list(got) == ["tools", "clones"]
    assert labels(got["tools"]) == ["a@h1:dev/tools", "a@h2:dev/tools", "b@h3.example.org:dev/tools"]
    c = got["clones"][2]
    assert (c.user, c.host, c.path) == ("b", "h3.example.org", "dev/clones")
    assert c.remote == "git@github.com:me/clones.git" and not c.bare


def test_exclude_and_override_change_one_clone(groups):
    got = groups(GITHUB + """
[[exclude]]
host = "old"
repo = "tools"
product = ["github"]
[[override]]
host = "h1"
repo = "clones"
product = ["github"]
path = "{host.destination}:src/{repo}"
bare = true
""")
    assert labels(got["tools"]) == ["a@h1:dev/tools", "b@h3.example.org:dev/tools"]
    assert labels(got["clones"])[:2] == ["a@h1:src/clones", "a@h2:dev/clones"]
    assert [c.bare for c in got["clones"]] == [True, False, False]


def test_products_can_share_a_group(groups):
    more = """
[product.other]
host = "h1"
repo = ["tools"]
remote = "other:{repo}.git"
path = "%s"
"""
    got = groups(GITHUB.replace('"*"', '"h2"') + more % "{host.destination}:other/{repo}")
    assert [(c.label, c.remote) for c in got["tools"]] == [
        ("a@h2:dev/tools", "git@github.com:me/tools.git"), ("a@h1:other/tools", "other:tools.git")]
    with pytest.raises(TeliError, match="products github and other disagree on tools at a@h1:dev/tools"):
        groups(GITHUB + more % "{host.destination}:dev/{repo}")


def test_a_host_without_account_or_a_path_without_host(groups):
    got = groups(GITHUB.replace("*", "h1"), HOSTS.replace('account = "a"', ""))
    assert labels(got["tools"]) == ["h1:dev/tools"] and got["tools"][0].user is None
    local = groups('[product.x]\nhost = "*"\nrepo = ["x"]\npath = "/srv/{repo}"\n')
    assert labels(local["x"]) == ["/srv/x"] and local["x"][0].host is None  # one, not one for each host


@pytest.mark.parametrize("text, message", [
    (GITHUB.replace("me/{repo}", "me/{oops}"), "{oops}"),
    (GITHUB.replace('"*"', '"h9"'), "h9: not a name or tag"),
    (GITHUB.replace("path", "# path"), "github.*needs path"),
    ('[accounts]\ndefault = ["a@h1"]', "unknown keys accounts"),  # the old format
    ('[tools]\npaths = ["~/dev/tools"]', "unknown keys tools"),
])
def test_mistakes(groups, text, message):
    with pytest.raises(TeliError, match=message):
        groups(text)


def test_no_config_is_no_groups(tmp_path):
    assert load(tmp_path / "none") == ({}, [])


def test_parse_path():
    assert parse_path("a@h:x/y") == ("a", "h", "x/y")
    assert parse_path("h:x") == (None, "h", "x")
    assert parse_path("/x/y") == (None, None, "/x/y")


def test_example(tmp_path):
    (tmp_path / "hosts.toml").write_text(HOSTS)
    got, warnings = load(Path(__file__).parent.parent / "examples" / "config.toml", tmp_path / "hosts.toml")
    assert not warnings and len(got) == 6
    assert labels(got["dots"])[0] == "a@h1:.config/vcsh/repo.d/dots.git"
