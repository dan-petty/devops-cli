# Design: Calibrate attempt evaluation questions (#8496)

## Context

`questions_for_job` asks three closed questions after an attempt, recording answer and probability on `roadmap job evaluation:` lines. ADR 0044 rule 4 requires pre-registered bars before data and swapped held-out halves for fitted cuts.

## Decisions

- Store the pre-registered bar (`min_agreement`, `min_coverage`, `seed`) in `bar.json` and each attempt in its own JSON file inside the `--cases` folder.
- Use `decision_fit.halves` stratified by `failure_class` and evaluate each question across both `(A->B)` and `(B->A)` directions.
- Check the fitted probability floor first (`no fitted cut`), then compare unfloored mean held-out agreement against failure-class and run-facts zero/non-zero majority baselines (`no gain over the failure class`, `no gain over the run facts`; ties report failure class).
- Import `pydantic_evals` lazily inside the scoring helper to avoid CLI startup overhead and keep zero network dependency.
