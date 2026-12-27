"""The class of each stored point of a repository, after a release changed the class rule (#9698).

An index run skips a file that did not change, so a new rule of `docs.inventory.section_class` does not
reach the points of that file. The ingest pass labels these points one time for each
`SECTION_CLASS_VERSION`. It writes the payload only: no text is embedded again and no point is added.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from itertools import batched
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import CONST_RAG_LABEL_PAYLOAD_FIELDS
from devops_cli.docs.inventory import section_class

if TYPE_CHECKING:
    from devops_cli.ai.rag.qdrant import QdrantClient

logger = logging.getLogger(__name__)

# The points of one page of the read, and the most points that one write names.
_PAGE_POINTS: Final = 10_000
_BATCH_POINTS: Final = 500


def stale_labels(
    qdrant: QdrantClient, collection: str, repo: str
) -> dict[str, list[tuple[str, str]]]:
    """The points of `repo` whose `doc_class` is not the one of `section_class`: for each class that
    they must get, the file and the content hash of each point. It writes nothing.

    One scroll reads four short keys of each point of the repository, and no vector. A point that
    names no file has no class.
    """
    stale: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for payload in qdrant.scroll_payloads(
        collection,
        {"project_name": repo},
        keys=CONST_RAG_LABEL_PAYLOAD_FIELDS,
        page_size=_PAGE_POINTS,
    ):
        path = payload.get("file_path")
        if not path:
            continue
        doc_class = section_class(path, payload["section_path"])
        if payload.get("doc_class") != doc_class:
            stale[doc_class].append((path, payload["content_hash"]))
    return stale


def label_points(qdrant: QdrantClient, collection: str, repo: str) -> None:
    """Write the class of `section_class` on each point of `repo` that holds another one.

    A write that fails raises `QdrantClientError`, and the next call sends the writes that are left.
    """
    for doc_class, points in stale_labels(qdrant, collection, repo).items():
        for batch in batched(points, _BATCH_POINTS, strict=False):
            qdrant.set_payload(
                collection,
                {"doc_class": doc_class},
                filter_payload={
                    "project_name": repo,
                    "match_any": {
                        "file_path": sorted({path for path, _ in batch}),
                        "content_hash": sorted({content_hash for _, content_hash in batch}),
                    },
                },
                wait=True,
            )
        logger.info("Labelled %d points of '%s' as %s", len(points), repo, doc_class)
