# Design

## Decisions
- **Single research store in Qdrant**: `ResearchAsk` reads and writes `ResearchStore` (`devops_research`) and removes `src/devops_cli/roadmap/ask_index.py`. `ResearchStore` reads `roadmap.research.answer_expiry_days` in `build_research_store` and supports `create_collection=False` so collection-scoped callers never attempt `create_collection`.
- **In-memory regex matching**: `ResearchStore.live_pages` scrolls non-expired payloads (filtering out prompt-injection hits), and `ResearchAsk.grep` applies `line_matches` (case-insensitive substring and Python `re`) in memory up to `GREP_PAGE_LIMIT` pages.
- **Graceful degradation**: When `qdrant.url` or `qdrant.api_key` is unavailable, Qdrant refuses the token (HTTP 401/403), or `devops_research` does not exist, `research_lookup` still searches, fetches, returns the page, stores nothing, and adds an unavailability notice; `research_grep` reports the index unavailable. Neither fails the roadmap row.
- **Collection-scoped JWT token**: `QdrantJwtSource` signs `{"access": [{"collection": "devops_research", "access": "rw"}]}` with HS256 using `qdrant.api_key` and no `exp` claim. `devops k8s push-secrets` writes it to Secret `devops/qdrant-research-token` (listed in `OPTIONAL_FEATURE_SECRETS`) without printing any key material. `roadmap-service` mounts `DEVOPS_CLI_QDRANT_API_KEY` from that Secret with `optional: true`.
- **Measure command**: `devops research measure` reads comments of an issue (default `#3877`) through `GitHubClient.list_issue_comments`, extracts up to 10 `recorded_questions`, runs `measure_research`, and outputs hit rate and cost per question for candidate and baseline modes.
- **ADR 0066 supersedes ADR 0028**: Records the Qdrant-only index, Python `re` in-memory matching, `roadmap.research.answer_expiry_days`, and collection-scoped JWT token while restating the active rules and rejected options of ADR 0028 and referencing ADR 0045 for page fetching.

## Rejected alternatives
- **Keep SQLite and amend ADR 0028**: Leaves two research stores, exact-question-only lookup, and unread ingested notices.
- **Give `roadmap-service` the Qdrant admin key**: Violates `SECURITY.md` least-privilege by granting write/delete access on all collections.
- **Give `roadmap-service` only the read-only key**: Prevents `research_lookup` from storing fetched pages on a miss.
- **Add only a Status History note to ADR 0028**: Leaves the body contradicting the code on `ripgrep` and expiry.
