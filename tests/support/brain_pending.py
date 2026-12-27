"""A pending record of the project brain in the form that `propose` writes, for a test of a reader
that puts it into the store itself."""

from __future__ import annotations

from typing import Any

from devops_cli.roadmap.brain_store import h16, rev_of


def pending_record(pid: str, scope: str, author: str = "ws-1", **fields: Any) -> dict[str, Any]:
    """The record of the workstation proposal `pid` of `author` in `scope`, with `fields` set."""
    return {
        "schema": 1,
        "id": pid,
        "identifier": h16(pid),
        "rev": rev_of(pid),
        "op": "add",
        "kind": "insight",
        "title": f"title {pid}",
        "body": f"body of {pid}",
        "scope": scope,
        "author": author,
        "created_at": "2026-12-20T10:00:00+00:00",
        "sources": ["gh:acme/widgets#7"],
        "origin_class": "workstation",
        "provenance": {
            "client": author,
            "harness": "devops-cli",
            "session": "",
            "adapter": "devops-cli",
        },
        "gate_private": False,
        "marks": [],
    } | fields
