# Design: #6360

## Decisions
- Wrap each candidate attempt in `refine` (`_refine_selected_candidates`, spanning `refine_one_item` and `writer.settle`), each model-backed review in `refine_judge` (`judge`), and each settled check in `alternatives` (`_settled`, spanning `_check_one` and `writer.settle`) with `with attempt_context():`.
- Rely on `ContextVar` reset semantics of `attempt_context()` so nested `judge()` calls record only judge tokens to `refine_judge` and leave outer `refine` tokens isolated.
- Defer `intake` and `fix_checks` per #6360 (`#7150`, `#7151`) because their model calls and result lines execute in separate phases or containers.
