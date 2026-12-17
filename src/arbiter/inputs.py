"""Optional, operator-selected snapshots. No MCP argument is ever a file path."""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from . import gate

MAX_BYTES = 64 * 1024
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}")


def load_shares(specs: list[str]) -> dict[str, str]:
    """Read once before serving. A changed file needs a new server session."""
    shares: dict[str, str] = {}
    for spec in specs:
        name, sep, path = spec.partition("=")
        if not sep or not path or not _NAME.fullmatch(name):
            raise ValueError("use --share NAME=FILE with a short alphanumeric name")
        if name in shares:
            raise ValueError("each --share must have a unique name")
        source = Path(path)
        if source.is_symlink() or not source.is_file():
            raise ValueError("--share requires a regular file, not a symlink")
        with source.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES or b"\x00" in data:
            raise ValueError("share a UTF-8 text file up to 64 KiB")
        text = data.decode("utf-8")
        if gate.scan(text):
            raise ValueError("policy gate flagged a shared file. Remove sensitive data first")
        shares[name] = text
    return shares


def resolve_payload(payload: str, payload_ref: str | None, shares: Mapping[str, str] | None) -> str:
    if payload_ref is None:
        return payload
    if payload:
        raise ValueError("choose either payload or payload_ref")
    if not shares or payload_ref not in shares:
        raise ValueError("unknown payload_ref. The operator must supply --share NAME=FILE")
    return shares[payload_ref]
