"""Temporary-collection runner for end-to-end retrieval evals through production seams (#5496).

Indexes pinned corpus documents into a temporary Qdrant collection using `SemanticChunker` and
`EmbeddingsEngine` (with disk cache reuse), queries through `SemanticRetriever`, runs the rerank
seam, writes a self-contained `RetrievalRunFile`, and deletes the temporary collection in a
`finally` block.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from devops_cli.ai.benchmark.retrieval_eval import (
    EVAL_MAX_HITS_PER_QUERY,
    RetrievalEvalSet,
    RetrievalRunFile,
    write_run_file,
)
from devops_cli.ai.rag.chunker import SemanticChunker
from devops_cli.ai.rag.embeddings import EmbedderProtocol
from devops_cli.ai.rag.models import SearchResult
from devops_cli.ai.rag.retriever import SemanticRetriever
from devops_cli.core.process import run_subprocess

if TYPE_CHECKING:
    from devops_cli.ai.rag.qdrant import QdrantClient

RerankFn = Callable[[str, list[SearchResult]], list[SearchResult]]


def load_pinned_corpus_documents(
    repo_root: Path,
    commit: str,
    paths: Sequence[str],
) -> list[tuple[str, str]]:
    """Read `(path, text)` documents at git `commit` using `git show` (#5496)."""
    docs: list[tuple[str, str]] = []
    for rel_path in paths:
        proc = run_subprocess(
            ["git", "show", f"{commit}:{rel_path}"],
            cwd=repo_root,
            check=False,
            quiet=True,
        )
        if proc.returncode == 0 and proc.stdout:
            docs.append((rel_path, proc.stdout))
    return docs


def _default_reranker(_query: str, results: list[SearchResult]) -> list[SearchResult]:
    """Identity rerank seam when the arm preserves Qdrant fused order."""
    return list(results)


def _chunk_corpus(
    corpus_documents: Sequence[tuple[str, str]],
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 100,
) -> list[tuple[str, str, str, int, int]]:
    """Chunk `(file_path, text)` documents into `(chunk_id, file_path, content, start, end)`."""
    import tempfile

    chunker = SemanticChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    rows: list[tuple[str, str, str, int, int]] = []
    with tempfile.TemporaryDirectory(prefix="devops-eval-corpus-") as tmp_dir:
        tmp_root = Path(tmp_dir)
        for file_path, text in corpus_documents:
            disk_path = tmp_root / file_path
            disk_path.parent.mkdir(parents=True, exist_ok=True)
            disk_path.write_text(text, encoding="utf-8")
            chunks = chunker.chunk_file(disk_path, relative_to=tmp_root)
            if not chunks:
                cid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{file_path}:0"))
                rows.append((cid, file_path, text, 1, max(1, text.count("\n") + 1)))
                continue
            for idx, chunk in enumerate(chunks):
                cid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{file_path}:{idx}:{chunk.start_line}"))
                rows.append((cid, file_path, chunk.content, chunk.start_line, chunk.end_line))
    return rows


def _embedding_model_name(embedder: EmbedderProtocol) -> str:
    raw = getattr(embedder, "model", getattr(embedder, "model_name", ""))
    return raw if isinstance(raw, str) else ""


def run_retrieval_eval(
    eval_set: RetrievalEvalSet,
    *,
    corpus_documents: Sequence[tuple[str, str]],
    qdrant: QdrantClient,
    embedder: EmbedderProtocol,
    arm: str,
    reranker: RerankFn | None = None,
    hybrid: bool = True,
    top_k: int = EVAL_MAX_HITS_PER_QUERY,
    chunk_size: int = 1000,
    chunk_overlap: int = 100,
    output_path: Path | None = None,
) -> RetrievalRunFile:
    """Build a temporary Qdrant collection from `corpus_documents`, query every eval query through
    `SemanticRetriever` and `reranker`, delete the temporary collection in `finally`, and return
    the self-contained `RetrievalRunFile` (#5496)."""
    capped_k = max(1, min(top_k, EVAL_MAX_HITS_PER_QUERY))
    active_reranker = reranker or _default_reranker
    collection = f"eval_retrieval_{uuid.uuid4().hex[:12]}"
    chunk_rows = _chunk_corpus(corpus_documents, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunk_file_map = {cid: fpath for cid, fpath, _, _, _ in chunk_rows}
    model_name = _embedding_model_name(embedder)

    try:
        if chunk_rows:
            vectors = embedder.embed_texts([content for _, _, content, _, _ in chunk_rows])
            qdrant.ensure_collection(collection, len(vectors[0]))
            points: list[dict[str, Any]] = [
                {
                    "id": cid,
                    "vector": {
                        "dense": vector,
                        "bm25": {"text": content, "model": "qdrant/bm25"},
                    },
                    "payload": {
                        "chunk_id": cid,
                        "file_path": fpath,
                        "start_line": start_line,
                        "end_line": end_line,
                        "content": content,
                        "language": Path(fpath).suffix.lstrip(".") or "text",
                        "doc_type": "docs" if fpath.endswith(".md") else "code",
                        "category": "docs" if fpath.endswith(".md") else "code",
                        "project_name": "retrieval-eval",
                        "visibility": "public",
                        "embedding_model": model_name,
                    },
                }
                for (cid, fpath, content, start_line, end_line), vector in zip(
                    chunk_rows, vectors, strict=True
                )
            ]
            qdrant.upsert_points(collection, points)

        retriever = SemanticRetriever(
            qdrant,
            embedder,
            collection=collection,
            default_top_k=capped_k,
        )
        results: dict[str, tuple[str, ...]] = {}
        referenced_chunks: dict[str, str] = {}
        for query in eval_set.queries:
            hits = retriever.search(query.query, top_k=capped_k, hybrid=hybrid)
            reranked = active_reranker(query.query, hits)[:capped_k]
            hit_ids: list[str] = []
            for item in reranked:
                cid = item.chunk.id or str(
                    uuid.uuid5(
                        uuid.NAMESPACE_URL, f"{item.chunk.file_path}:{item.chunk.start_line}"
                    )
                )
                hit_ids.append(cid)
                referenced_chunks[cid] = chunk_file_map.get(cid, item.chunk.file_path)
            results[query.qid] = tuple(hit_ids)

        run_file = RetrievalRunFile(arm=arm, results=results, chunks=referenced_chunks)
        if output_path is not None:
            write_run_file(run_file, output_path)
        return run_file
    finally:
        qdrant.delete_collection(collection)


__all__ = [
    "RerankFn",
    "load_pinned_corpus_documents",
    "run_retrieval_eval",
]
