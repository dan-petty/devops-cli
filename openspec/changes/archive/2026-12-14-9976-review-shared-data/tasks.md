# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: the store upload queue and the listing snapshots have one location inside a review and out, and `run_review` grades the jobs from the snapshot that the dispatch keeps
  - Verification: `$ uv run pytest tests/review/test_review_untrusted_tree.py tests/roadmap/project_review/test_review_budget.py`
- [x] 1.2 Resolve `pending_queue_path` and the default snapshot state directory with `resolve_review_data_path`, and read the snapshots in `run_review` from their default places
  - Verification: `$ uv run pytest tests/review/ tests/roadmap/project_review/ tests/store/ tests/roadmap/stores/`

## 2. Documents

- [x] 2.1 Name the three command groups in the `data.dir` description and in the docstring of `core.untrusted_trees`, name the queue and the snapshots in the rule paragraph of `src/devops_cli/docs/generator.py`, and say in `docs/roadmap/intake.md` where the snapshot goes
  - Verification: `$ uv run devops docs check`
- [x] 2.2 Add the requirements "A project review finds the data that other commands keep" and "The self-improvement section reads the kept snapshots"
  - Verification: `$ uv run openspec validate --all --strict`
