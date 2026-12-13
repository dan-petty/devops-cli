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
    """A single search result: the chunk and its score, which is a fused RRF score for a hybrid
    search and a cosine similarity for a dense one."""

    model_config = ConfigDict(frozen=False)

    chunk: CodeChunk
    score: float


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
