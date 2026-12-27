# Tasks

## 1. The class of a decision section

Kind: behavior. Changes: `src/devops_cli/docs/inventory.py`, `src/devops_cli/ai/rag/indexer.py`, `tests/ai/rag/`.

- [x] 1.1 Write the tests of the archived and the active design, and see them fail
  - Verification: `$ uv run pytest -q -n 0 tests/ai/rag/test_rag_point_provenance.py`
- [x] 1.2 Give each chunk the class of its section
  - Verification: `$ uv run pytest -q -n 0 tests/ai/rag/test_rag_point_provenance.py tests/docs/test_docs_inventory.py`

## 2. The labels of the stored points

Kind: behavior. Changes: `src/devops_cli/ai/rag/labels.py`, `src/devops_cli/ai/rag/ingest.py`, `src/devops_cli/ai/ai_plans.py`, `tests/`.

- [x] 2.1 Write the tests of the first pass, a write that stops midway and a later rule, and see them fail
  - Verification: `$ uv run pytest -q -n 0 tests/ai/rag/test_rag_ingest.py -k "class_rule or label"`
- [x] 2.2 Label the points in the pass and record the version after the last write
  - Verification: `$ uv run pytest -q -n 0 tests/ai/rag/test_rag_ingest.py`
- [x] 2.3 Name the read and the write in the dry run
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_rag.py`

## 3. The decisions tier

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/brain_remote.py`, `src/devops_cli/ai/rag/retriever.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/config/`, `tests/`.

- [x] 3.1 Write the tests of the search, its limit, its access rule and its failures, and see them fail
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_brain_service.py -k "decision or stalled or refused"`
- [x] 3.2 Add the tier, the shared vector and the setting
  - Verification: `$ uv run pytest -q -n 0 tests/roadmap/test_brain_service.py tests/config/test_roadmap_brain_tiers.py`
- [x] 3.3 Keep the decisions of the endpoint in a public session, and print the folder and the section
  - Verification: `$ uv run pytest -q -n 0 tests/commands/test_brain_endpoint_commands.py`

## 4. The documents

Kind: docs. Changes: `docs/`, `k8s/README.md`, the skill `project-brain`.

- [x] 4.1 Generate the reference pages, and describe the tier and the labels
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: record the numbers of the live collection on #9698 before the rollout, after the first `rag-ingest` pass of the release, and with a second agent in a separate session. Each command only reads.
  - The points of each class and in all: `uv run python -c "from devops_cli.ai.rag.indexer import resolve_rag_components as r; c = r(); print(c.qdrant.facet(c.collection, 'doc_class'), c.qdrant.count_points(c.collection))"`. On 2026-12-27: no `decision`, 123,793 `record`, 215,242 points.
  - The points that the pass will label, before the rollout, for each repository of `service.repos`: `uv run python -c "import sys; from devops_cli.ai.rag.indexer import resolve_rag_components as r; from devops_cli.ai.rag.labels import stale_labels as s; c = r(); print({k: len(v) for k, v in s(c.qdrant, c.collection, sys.argv[1]).items()})" <owner>/<name>`. On 2026-12-27: 8,074 for this repository and 9,613 in all.
  - Limit: one pass. The result is good when the count of `decision` is the sum of the counts before the rollout plus the new sections, `record` is lower by the same number, the count of all points changes only by the new commits, and the second command gives `{}` for each repository. When a pass fails or a count differs, stop and write the error on #9698.
- Pending an agent, after that pass: one `devops brain search` for a decision of the archive gives a `decisions` hit with `folder` and `section`. The result is on #9698.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
