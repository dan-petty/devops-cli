# Design

## Decisions

- **Gold set format and verification (`tests/fixtures/roadmap_eval/resolve/gold_answers.json`)**: Store `rules_date: "2026-12-03"` and `cases` with `extra="forbid"` on `GoldCase` (rejecting any `evidence` key). Each answer case pins `base_commit`, a repo-relative `source` path, a line `ref`, an exact verbatim `quote` verified via `git show <base_commit>:<source>`, a grounded `answer`, and a `recorded_reply` matching `AnswerReply` so tests and `--replay` run deterministically offline without live model calls. Keep the verified rebuilt counts aligned with `CONST_ROADMAP_RESOLVE_GOLD_*` (`58` answer, `19` `P_STEP`, `10` `OWNER`, minimum `52` matches).
- **Widen `spend caps` pattern in `resolve.py`**: Match spend/budget approvals, model/cloud spend approvals, paid runs, and cost rises while keeping unrelated agent infra/deploy questions `ANSWERABLE`.
- **Scorer via `pydantic-evals` (`resolve_eval.py`)**: Reuse `pydantic_evals.Dataset` and `Case` (matching `duplicate_eval.py`) to score each gold case in plan mode (`answer_item` against an offline `ReplayAnswerer` or caller-provided `Answerer` and `git show` source reader), verify `base_commit` sources with `CheckoutSources`/`verify_source`, enforce the `52/58` ratio bar (`>=` ratio and exact gate size check), write `roadmap_eval/resolve/gold_score.json`, and fit cuts with `decision_fit.fit_cuts`.
- **Decision point `resolve.question_class`**: Define `QUESTION_CLASS_POINT` with one `NoulQuestion` per gold-set class (`K_TOOL`, `K_REC`, `K_DOC`, `K_BP`, `P_STEP`, `OWNER`), `rule=None`, `asks_model=True`, and `cuts=Path(__file__).with_name("question_class_cuts.json")`. Register it in `REGISTRY` and `POINT_CUTS`, add its registered catalogue entry in `docs/roadmap/decision-points.md`, and run `question_chain.decide(...)` inside `answer_item` while leaving `entries`, `answers_hash`, and `frame` unchanged in `shadow` mode.

## Rejected alternatives

- **Keep 2026-11-11 census counts/labels verbatim without source verification**: Rejected because `#8254` and `AGENTS.md` moved host/repo steps to agents and census scratch notes contain private evidence and unverified quotes.
- **Custom score loop instead of `pydantic-evals`**: Rejected per Rule 3 (`AGENTS.md`); `pydantic-evals` is already in use in `duplicate_eval.py`.
- **Amending `AnswerEntry.record()` JSON payload in `off` mode**: Rejected so existing `answers_hash` invariants remain identical when `resolve.question_class` is `off` or `shadow`.
