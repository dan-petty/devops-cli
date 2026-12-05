# Design

## Decisions

1. **Separate `.devops/research-sources.toml` from `.devops/research-watch.toml`**.
   `research-watch.toml` maps pinned components to upstream repositories for advisories and releases, whereas `research-sources.toml` holds curated notice feeds and documentation URLs (`id`, `kind`, `url`, `licence`). Keeping them separate avoids mixing component watch mappings with global ingestion feeds.

2. **Closed `SourceKind` enum with explicit exhaustive dispatch (`match`)**.
   Sources use a closed `SourceKind(StrEnum)` (`json_feed`, `rss_feed`, `csaf_git`, `curated_page`) so collectors dispatch with `match`/`assert_never` per `CONTRIBUTING.md`.

3. **Byte-capped HTTP fetch before `feedparser.parse`**.
   `feedparser.parse(url)` performs its own urllib network fetch and bypasses `public_api_client` egress and redirect checks. Instead, `read_bytes` in `devops_cli.http.public_api` streams up to `max_bytes` via `public_api_client` (redirects disabled, `EgressLevel.PUBLIC`) and passes raw `bytes` to `feedparser.parse`. `read_json` reuses `read_bytes` to avoid duplicated size-check logic.

4. **Strict host allow-list derived from curated sources plus SSRF validation**.
   Both the TOML source loader and every collector validate that URLs use `http` or `https`, resolve to a non-empty host that fails `is_loopback_or_private_host`, and match the configured allow-list of source hosts before any network or browser call.

5. **CSAF git checkout in `resolve_store_path`**.
   The CSAF git collector clones or pulls repositories using `clone_repo` / `pull_tracking` into a directory resolved by `resolve_store_path(...)` (or an explicit store path), never creating tracked or untracked files inside the target repository tree, and parses CSAF JSON documents with a Pydantic model.

6. **Single storage path through `ResearchStore.upsert`**.
   Every feed item, CSAF advisory, and curated page converts to a `PageText` and stores via `ResearchStore.upsert(page, question=source.id)`, preserving ADR 0028's six payload fields, 30-day expiry (`DEFAULT_RESEARCH_EXPIRY_DAYS`), content-hash deduplication, revision updates, and injection omission in `search_pages`.

## Rejected alternatives

- **Passing URLs directly to `feedparser.parse(url)`**: Rejected because it bypasses `EgressLevel.PUBLIC`, redirect refusal, byte caps, and `WebFake` testability.
- **Adding new Qdrant payload fields for notice metadata or licence**: Rejected because ADR 0028 fixes the `research_pages` payload to six fields (`source_url`, `fetch_date`, `content_hash`, `expiry`, `question`, `text`). Source `id` is recorded in `question`, item/advisory provenance in `source_url` and formatted text, and source `licence` in `.devops/research-sources.toml`.
- **Cloning the CSAF repository inside the target repository tree**: Rejected because ingestion must never write tracked or untracked files into the repository tree.
