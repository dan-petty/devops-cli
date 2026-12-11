# Tasks

## 1. ResearchStore expiry, non-creating upsert, and live page scroll

- [x] 1.1 Write failing tests in `tests/ai/research/test_research_store.py` for `roadmap.research.answer_expiry_days` in `build_research_store`, `create_collection=False` on a missing collection, and `live_pages` scrolling.
  - Verification: `$ uv run pytest -n 4 tests/ai/research/test_research_store.py`
- [x] 1.2 Update `src/devops_cli/ai/rag/qdrant.py`, `tests/support/fakes/qdrant.py`, and `src/devops_cli/ai/research/store.py` to support `ensure=False`, `expiry_days`, `create_collection`, `collection_available`, and `live_pages`.
  - Verification: `$ uv run pytest -n 4 tests/ai/research/test_research_store.py`

## 2. Wire ask tools to ResearchStore and remove SQLite index

- [x] 2.1 Write failing tests in `tests/roadmap/test_roadmap_ask_tools.py` and `tests/roadmap/test_roadmap_research_measure.py` using `qdrant` and `embedder` fixtures, covering fresh hit, miss, expired refresh, grep exact/regex, max_calls limit, and graceful degradation (missing key, HTTP 401/403, missing collection).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_ask_tools.py tests/roadmap/test_roadmap_research_measure.py`
- [x] 2.2 Wire `src/devops_cli/roadmap/ask_tools.py` to `ResearchStore`, delete `src/devops_cli/roadmap/ask_index.py` and `tests/roadmap/test_roadmap_ask_index.py`, and remove the deleted test from `tests/module_durations.json`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_ask_tools.py tests/roadmap/test_roadmap_research_measure.py`

## 3. Scoped Qdrant JWT secret and Kubernetes manifests

- [x] 3.1 Write failing tests in `tests/k8s/test_cluster_secret_plan.py` and `tests/k8s/test_cluster_secret_push.py` verifying `devops/qdrant-research-token` derives an HS256 JWT with `rw` access on `devops_research` only and leaks no key value.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py`
- [x] 3.2 Add `pyjwt==2.15.1` to `pyproject.toml`, implement `QdrantJwtSource` and `devops/qdrant-research-token` in `src/devops_cli/k8s/cluster_secrets.py` and `src/devops_cli/k8s/secret_push.py`, update `k8s/devops/roadmap-service/deployment.yaml`, and fix the comment in `k8s/devops/networkpolicy-rag-ingest.yaml`.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py tests/invariants/test_k8s_manifests.py`

## 4. Add `devops research measure` command

- [x] 4.1 Write failing tests in `tests/commands/test_research_measure.py` running `devops research measure` with fakes and verifying hit rate, cost per question, `--dry-run`, and zero network calls.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_research_measure.py`
- [x] 4.2 Add `measure` subcommand to `src/devops_cli/commands/research.py` with help and message strings in `src/devops_cli/lang/en/help.py` and `src/devops_cli/lang/en/messages.py`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_research_measure.py tests/lang/test_language_catalogs.py`

## 5. ADR 0066, documentation, and verification

- [x] 5.1 Add `docs/adr/0066-research-tools-use-qdrant-and-scoped-tokens.md`, mark ADR 0028 superseded, move code/test citations of ADR 0028 to ADR 0066, update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment, update `docs/roadmap/refine.md`, `docs/roadmap/alternatives.md`, `SECURITY.md`, and `k8s/README.md`, and run `uv run devops docs generate`.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py && uv run devops docs check`

## Post-merge follow-up

- Pending a person after the merge: after the release that holds this change and after `dan-petty/homelab#1025` sets `QDRANT__SERVICE__JWT_RBAC=true`, an agent runs `devops k8s push-secrets --only devops/qdrant-research-token`, runs `devops research ingest` with the admin key through a port-forward so `devops_research` exists, runs `devops research measure --issue 3877`, and posts the questions, hit rate, and cost per question on #3877 and #4015 with a second-agent check (`SECURITY.md`, Agent Steps).
