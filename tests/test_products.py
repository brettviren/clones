import click
import pytest

from clones import _apply_products


def test_no_products_passthrough():
    config = {
        "tools": {"remote": "git@github.com:me/tools.git", "paths": ["a@b:dev/tools"]},
    }
    assert _apply_products(config) == config


def test_outer_product_generates_stanza_per_repo():
    config = {
        "product": {
            "github": {
                "remote": "git@github.com:me/{repo}.git",
                "path": "{account}:dev/{repo}",
                "accounts": ["a@h1", "b@h2"],
                "repos": ["tools", "clones"],
            },
        },
    }
    result = _apply_products(config)
    assert set(result) == {"tools", "clones"}
    assert result["tools"] == {
        "remote": "git@github.com:me/tools.git",
        "paths": ["a@h1:dev/tools", "b@h2:dev/tools"],
    }
    assert result["clones"] == {
        "remote": "git@github.com:me/clones.git",
        "paths": ["a@h1:dev/clones", "b@h2:dev/clones"],
    }


def test_literal_remote_overrides_generated():
    config = {
        "product": {
            "gogs": {
                "remote": "gogs@haiku:bv/{repo}.git",
                "path": "{account}:{repo}",
                "accounts": ["a@h1"],
                "repos": ["scripts"],
            },
        },
        "scripts": {"remote": "gogs@gitea:bv/scripts.git"},
    }
    result = _apply_products(config)
    assert result["scripts"]["remote"] == "gogs@gitea:bv/scripts.git"
    # paths still come from the product since the literal stanza had none
    assert result["scripts"]["paths"] == ["a@h1:scripts"]


def test_literal_paths_merge_with_priority_and_append():
    config = {
        "product": {
            "gogs": {
                "path": "{account}:{repo}",
                "accounts": ["a@h1", "b@h2"],
                "repos": ["scripts"],
            },
        },
        "scripts": {
            "paths": [
                "b@h2:scripts-special",  # overrides generated b@h2 entry
                "c@h3:scripts",          # new account, appended
            ]
        },
    }
    result = _apply_products(config)
    assert result["scripts"]["paths"] == [
        "a@h1:scripts",
        "b@h2:scripts-special",
        "c@h3:scripts",
    ]


def test_repo_contributed_by_multiple_products():
    config = {
        "product": {
            "first": {
                "remote": "git@first:{repo}.git",
                "path": "{account}:one/{repo}",
                "accounts": ["a@h1"],
                "repos": ["shared"],
            },
            "second": {
                "remote": "git@second:{repo}.git",
                "path": "{account}:two/{repo}",
                "accounts": ["b@h2"],
                "repos": ["shared"],
            },
        },
    }
    result = _apply_products(config)
    # later product wins the remote, paths accumulate across both
    assert result["shared"]["remote"] == "git@second:shared.git"
    assert result["shared"]["paths"] == ["a@h1:one/shared", "b@h2:two/shared"]


def test_pure_literal_stanza_not_touched_by_unrelated_product():
    config = {
        "product": {
            "github": {
                "remote": "git@github.com:me/{repo}.git",
                "path": "{account}:dev/{repo}",
                "accounts": ["a@h1"],
                "repos": ["tools"],
            },
        },
        "pass": {"remote": "gogs@haiku:bv/password-store.git", "paths": ["a@h1:.password-store"]},
    }
    result = _apply_products(config)
    assert result["pass"] == config["pass"]


def test_bad_template_field_raises_click_exception():
    config = {
        "product": {
            "broken": {
                "remote": "git@github.com:me/{oops}.git",
                "accounts": ["a@h1"],
                "repos": ["tools"],
            },
        },
    }
    with pytest.raises(click.ClickException):
        _apply_products(config)


def test_named_accounts_table_is_resolved():
    config = {
        "accounts": {"default": ["a@h1", "b@h2"]},
        "product": {
            "github": {
                "remote": "git@github.com:me/{repo}.git",
                "path": "{account}:dev/{repo}",
                "accounts": "default",
                "repos": ["tools"],
            },
        },
    }
    result = _apply_products(config)
    assert result["tools"]["paths"] == ["a@h1:dev/tools", "b@h2:dev/tools"]
    assert "accounts" not in result


def test_literal_account_list_still_works_alongside_named_table():
    config = {
        "accounts": {"default": ["a@h1"]},
        "product": {
            "github": {
                "path": "{account}:dev/{repo}",
                "accounts": ["b@h2"],
                "repos": ["tools"],
            },
        },
    }
    result = _apply_products(config)
    assert result["tools"]["paths"] == ["b@h2:dev/tools"]


def test_unknown_named_accounts_raises_click_exception():
    config = {
        "accounts": {"default": ["a@h1"]},
        "product": {
            "github": {
                "path": "{account}:dev/{repo}",
                "accounts": "nonexistent",
                "repos": ["tools"],
            },
        },
    }
    with pytest.raises(click.ClickException):
        _apply_products(config)


def test_other_literal_keys_carry_through():
    config = {
        "product": {
            "gogs": {
                "path": "{account}:{repo}",
                "accounts": ["a@h1"],
                "repos": ["dots"],
            },
        },
        "dots": {"bare": True},
    }
    result = _apply_products(config)
    assert result["dots"]["bare"] is True
    assert result["dots"]["paths"] == ["a@h1:dots"]
