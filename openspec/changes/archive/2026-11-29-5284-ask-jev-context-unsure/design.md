# Design

## Decisions
- Make `context: Annotated[str, typer.Option("--context", "-c", ...)]` required (no default) in `ask_jev_cmd` so CLI invocations without `--context` exit with code `2`, MCP schemas list `"context"` in `required`, and `build_jev_request` enforces non-empty context for Python/MCP callers.
- Accept `question: Annotated[list[str], typer.Argument(...)]` in `ask_jev_cmd` and `question: str | Sequence[str]` in `build_jev_request` / `ask_jev` / `plan_ai_ask_jev`. When one question is given, use wire key `"answer"` and return `JevAnswer`; when multiple `noul` questions are given, use keys `"answer_1"`..`"answer_n"` and return `list[JevAnswer]` in input order. Refuse `>1` questions for `choice` and `score` (`bad parameter` exit `2` on CLI, `ValidationError` in `build_jev_request`).
- Add `CONST_AI_JEV_ASK_NOUL_LOW_THRESHOLD = 0.30` and `CONST_AI_JEV_ASK_NOUL_HIGH_THRESHOLD = 0.70`, returning `"yes"` above `0.70`, `"no"` below `0.30`, and `"unsure"` inside `[0.30, 0.70]`.
- Replace character counting in `_check_text` with `sum(len(t.encode("utf-8")) for t in texts)` against `CONST_AI_JEV_ASK_MAX_INPUT_BYTES = 32_000`.
- Add `timeout: float | None = None` to `create_jev_model` and pass `CONST_AI_JEV_ASK_TIMEOUT_SECONDS = 10.0` via both `create_jev_model` and `decide_with_jev(..., model_settings=...)`, handling `TimeoutError` as `ModelGatewayUnreachableError`.

## Rejected alternatives
- Using `question` as fallback `state` when `--context` is empty violates System One rules and causes model-weight answers without evidence.
- Wrapping single-question `--json` in `{"answers": [...]}` would break existing JSON callers; keeping single-object JSON for one question and a list for multiple preserves compatibility.
