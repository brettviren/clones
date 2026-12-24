# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Brett Viren <brett.viren@gmail.com>

"""What the configuration says: which clones of which repositories are where.

Two files are read as one, by teli: the hosts file that several tools share,
and the products of this tool, each making a clone of every ``repo`` on every
``host``.  See examples/config.toml.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from teli import Field, Kind, Schema, TeliError
from teli.hosts import HOSTS, default_path

CONFIG_PATH = Path("~/.config/clones/config.toml").expanduser()

SCHEMA = Schema(
    HOSTS,
    Kind(
        "product",
        roles={"host": "hosts", "repo": list},
        fields={
            "path": Field(template=True),
            "remote": Field(template=True),
            "bare": Field(bool, False),
        },
    ),
)


@dataclass(frozen=True)
class Clone:
    """One clone, in the group of all clones of its repository."""

    group: str
    user: str | None
    host: str | None  # None if it is on this machine and needs no ssh
    path: str
    remote: str | None = None  # where to clone it from if it is missing
    bare: bool = False

    @property
    def label(self) -> str:
        if not self.host:
            return self.path
        return (f"{self.user}@" if self.user else "") + f"{self.host}:{self.path}"


def parse_path(path: str) -> tuple[str | None, str | None, str]:
    """Return (user, host, path) from an SCP-style URI or plain path."""
    where, colon, rest = path.partition(":")
    if not colon:
        return None, None, path
    user, at, host = where.rpartition("@")
    return (user if at else None), host, rest


def load(path: Path | None = None, hosts: Path | None = None) -> tuple[dict[str, list[Clone]], list[str]]:
    """The clones by group, and any warnings.  No configuration means no groups.

    Raises TeliError for a mistake in either file.
    """
    path = path or CONFIG_PATH
    if not path.exists():
        return {}, []
    model = SCHEMA.load(path, shared=[hosts or default_path()])
    groups: dict[str, list[Clone]] = {}
    made: dict[tuple[str, str], tuple[Clone, str]] = {}
    for p in model.items("product"):
        group = str(p.at["repo"])
        if not p["path"]:
            raise TeliError(f"{path}: [product.{p.name}]: needs path")
        clone = Clone(group, *parse_path(p["path"]), p["remote"], p["bare"])
        other, by = made.setdefault((group, clone.label), (clone, p.name))
        if other != clone:
            raise TeliError(f"{path}: products {by} and {p.name} disagree on {group} at {clone.label}")
        if other is clone:
            groups.setdefault(group, []).append(clone)
    return groups, model.warnings
