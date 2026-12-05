# Proposal: #3913

## Why

The research store holds web pages fetched during a run, but the research agent has no curated feed or best-practice corpus of security notices and guidance docs to search before calling external search.

## What Changes

- Add `.devops/research-sources.toml` with curated security notice feeds (Kubernetes CVE JSON feed, Python security-announce RSS/Atom feed, NVIDIA CSAF git repository) and curated best-practice documentation pages (OWASP LLM Top 10, SLSA v1.0, Python Packaging User Guide), each recording `id`, `kind`, `url`, and `licence` (`not stated` when omitted by upstream).
- Add a source loader (`devops_cli.research.sources`) that validates schemes and rejects loopback, private, and link-local hosts via `is_loopback_or_private_host`.
- Add `feedparser==6.0.14` to `pyproject.toml` and `uv.lock`, and extract a shared byte-capped HTTP reader `read_bytes` in `devops_cli.http.public_api`.
- Add collectors (`devops_cli.research.ingest`) for JSON feeds, byte-capped RSS/Atom feeds (passing bytes, never URLs, to `feedparser.parse`), CSAF git clones/pulls in `resolve_store_path(...)`, and curated pages via `fetch_page_text`, all writing `PageText` points through `ResearchStore.upsert` and enforcing the configured host allow-list.
- Expose `devops research ingest` (supporting `--root`, `--format`/`--json`, and `--dry-run`) and update generated CLI docs.

## Capabilities

### Modified Capabilities

- `research-store`: Add curated source configuration, host allow-list enforcement, bounded feed/CSAF/page collectors, and CLI ingestion through `ResearchStore.upsert`.

## Impact

- New runtime configuration file `.devops/research-sources.toml`.
- New Python modules under `devops_cli.research` (`sources.py`, `ingest.py`), CLI command `devops research ingest`, and `read_bytes` helper in `devops_cli.http.public_api`.
- Adds `feedparser==6.0.14` (and transitive `feedparser-sgmllib==2.1.0`, BSD-2-Clause) to project dependencies.
- All external HTTP, browser, Qdrant, and git operations stay behind existing edge helpers so tests remain offline and hermetic.

## Feasibility

Verified against existing modules in the repository:
- `ResearchStore.upsert(page: PageText, question: str)` (`src/devops_cli/ai/research/store.py`) already implements ADR 0028's 6 payload fields, 30-day expiry (`DEFAULT_RESEARCH_EXPIRY_DAYS`), content-hash deduplication, and `scan_injection_text` filtering in `search_pages`.
- `fetch_page_text(url, max_chars=DEFAULT_PAGE_TEXT_MAX_CHARS)` (`src/devops_cli/ai/page_text.py`), `public_api_client`/`read_json` (`src/devops_cli/http/public_api.py`), `is_loopback_or_private_host` (`src/devops_cli/core/validation.py`), and `clone_repo`/`pull_tracking` (`src/devops_cli/git/operations.py`) are already implemented and covered by edge fakes (`WebFake`, `BrowserFake`, `FakeQdrantClient`, `FakeEmbedder`, `GitFake`/`ProcessFake`).
- Verified `feedparser==6.0.14` resolves cleanly in `uv` and supports parsing raw feed bytes offline.

## Existing Tool Considered

Considered building a custom XML/Atom parser versus using `feedparser==6.0.14` (BSD-2-Clause). Writing and maintaining an RSS 1.0/2.0 and Atom parser with encoding detection and entity handling would cost ~3500 tokens and 2-3 hours; `feedparser` handles all feed dialects cleanly when fed pre-fetched bytes from `public_api_client`.
