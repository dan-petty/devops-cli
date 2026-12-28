"""The writes of a finished alternatives plan, for the tests of the check (#4034)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from urllib.parse import quote

from devops_cli.config.constants import (
    CONST_ROADMAP_ALTERNATIVES_END_MARKER,
    CONST_ROADMAP_ALTERNATIVES_START_MARKER,
)
from devops_cli.roadmap.alternatives import AlternativesPlan

if TYPE_CHECKING:
    from devops_cli.roadmap.stores.store import Item, RoadmapStore
    from tests.support.fakes.http import WebFake


def apply_alternatives(store: RoadmapStore, plan: AlternativesPlan) -> int:
    """Write the checks and the failures of a finished `plan` with the writer of the job, and
    return how many checks were written. A plan that `plan_alternatives` made without a writer is
    written the way a round writes it, so a test can look at the plan before it looks at the
    writes."""
    # Imported here, so that the fail-to-pass replay loads this module against a base tree that
    # has no `AlternativesWriter` yet.
    from devops_cli.roadmap.alternatives import AlternativesWriter

    writer = AlternativesWriter(store, plan.repo)
    for check in plan.checks:
        writer.settle(check)
    for failure in plan.failures:
        writer.settle(failure)
    return writer.written


def with_check_block(store: RoadmapStore, number: int) -> Item:
    """Item `number` with the block of a check in its body, as each written check leaves it. A test
    that records a check in the job record alone makes the item of a block that is gone, which is
    due (#11968)."""
    block = (
        f"{CONST_ROADMAP_ALTERNATIVES_START_MARKER}\n"
        "Alternatives check of 2026-11-14.\n"
        f"{CONST_ROADMAP_ALTERNATIVES_END_MARKER}"
    )
    store.write_issue_body(number, f"{store.read_issue_body(number)}\n\n{block}")
    item = store.item(number)
    assert item is not None
    return item


def record_deps_dev_package(
    web: WebFake,
    system: str,
    name: str,
    *,
    version: str = "2.0.0",
    published: str = "2026-10-20T01:00:30Z",
    licenses: list[str] | None = None,
    source: str | None = None,
) -> None:
    """Record the two deps.dev answers of one package: the package record, whose default version
    is `version` among an older one, and the record of that version. `source` is the GitHub
    project that the version names as its `SOURCE_REPO`."""
    # Imported here, so that the fail-to-pass replay loads this module against a base tree that
    # has no deps.dev package URL yet.
    from devops_cli.config.defaults import (
        DEFAULT_DEPS_DEV_PACKAGE_URL,
        DEFAULT_DEPS_DEV_VERSION_URL,
    )

    key = {"system": system, "name": name}
    package = {
        "packageKey": key,
        "versions": [
            {
                "versionKey": {**key, "version": "1.0.0"},
                "publishedAt": "2020-01-01T00:00:00Z",
                "isDefault": False,
            },
            {
                "versionKey": {**key, "version": version},
                "publishedAt": published,
                "isDefault": True,
            },
        ],
    }
    record: dict[str, object] = {
        "versionKey": {**key, "version": version},
        "publishedAt": published,
        "isDefault": True,
        "licenses": licenses if licenses is not None else [],
        "links": [],
        "relatedProjects": [],
    }
    if source is not None:
        record["links"] = [{"label": "SOURCE_REPO", "url": f"https://{source}"}]
        record["relatedProjects"] = [{"projectKey": {"id": source}, "relationType": "SOURCE_REPO"}]
    web.content(
        DEFAULT_DEPS_DEV_PACKAGE_URL.format(system=system, name=quote(name, safe="")),
        json.dumps(package).encode(),
    )
    web.content(
        DEFAULT_DEPS_DEV_VERSION_URL.format(
            system=system, name=quote(name, safe=""), version=quote(version, safe="")
        ),
        json.dumps(record).encode(),
    )
