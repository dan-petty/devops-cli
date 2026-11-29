"""Pydantic domain models for Retrieval-Augmented Generation (RAG)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CodeChunk(BaseModel):
    """A semantic chunk of code or documentation with precise line attribution."""

    model_config = ConfigDict(frozen=False)

    id: str
    file_path: str
    start_line: int
    end_line: int
    content: str
    language: str = "python"
    doc_type: str = "code"  # "code" | "doc" | "manifest"
    category: str = "code"  # "code" | "docs" | "iac" | "config" | "api_spec" | "architecture"
    project_name: str = "default"
    visibility: str | None = None
    commit: str | None = None
    doc_class: str | None = None
    generated_from: str | None = None
    adr_status: str | None = None
    default_excluded: bool = False
    section_path: list[str] = Field(default_factory=list)
    symbol_names: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    content_hash: str = ""


class SearchResult(BaseModel):
    """A single vector search result with similarity score and chunk payload."""

    model_config = ConfigDict(frozen=False)

    chunk: CodeChunk
    score: float
    vector_score: float = 0.0
    fused_score: float | None = None
    rerank_score: float | None = None
    rank_factors: dict[str, float] = Field(default_factory=dict)

    def model_post_init(self, __context: Any) -> None:
        if "vector_score" not in self.model_fields_set:
            self.vector_score = self.score


class RAGContext(BaseModel):
    """Aggregated retrieval context formatted for LLM system/user prompts."""

    model_config = ConfigDict(frozen=False)

    query: str
    results: list[SearchResult] = Field(default_factory=list)
    formatted_text: str = ""

    @property
    def has_results(self) -> bool:
        """Return True if any search results are present."""
        return len(self.results) > 0

    @property
    def total_chars(self) -> int:
        """Total characters across formatted retrieved chunks."""
        return len(self.formatted_text)

    @property
    def is_valid(self) -> bool:
        """Verify that context contains valid, non-empty chunks with recognized paths."""
        if not self.results:
            return True
        return all(
            bool(r.chunk.file_path and r.chunk.content and r.chunk.start_line <= r.chunk.end_line)
            for r in self.results
        )


class IndexStats(BaseModel):
    """Summary statistics for a vector collection."""

    model_config = ConfigDict(frozen=False)

    collection_name: str
    total_vectors: int = 0
    vector_size: int = 0
    indexed_files: int = 0
    last_indexed_at: str | None = None
