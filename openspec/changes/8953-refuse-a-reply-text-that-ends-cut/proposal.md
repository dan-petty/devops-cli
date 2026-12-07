# Refuse a model reply text that ends in a cut marker

## Why

Closes #8953. On 2026-12-05, refine of #5158 filed its deferred part as #8648, and the text of the part ended in ``band `review`... (truncated)``. The code did not write the marker: the model wrote it in a free-text field. `ReplyText` refuses a placeholder only, so a cut text passed, intake filed it without a change, and the new issue lost part of its problem text.

## What Changes

- `ends_cut(text)` in `src/devops_cli/roadmap/pull_form.py` matches the end of a text: `(truncated)`, or `[truncated` and any text up to `]`, with an optional `...` or `…` before it, in any case. `_reply_text` raises the existing `PLACEHOLDER_ERROR_TYPE` for such a text, with the new message `reply_cut`.
- No new return code: the existing return of the reply to the model (one return) applies, and a second cut reply is a placeholder failure of the item that writes nothing and files nothing.
- `docs/roadmap/refine.md` states the rule in the paragraph **Placeholder text.**, and `roadmap-refine/proposal` gets the scenarios.

## Capabilities

- `roadmap-refine/proposal`: a cut text is refused like a placeholder.

## Impact

Each free-text field of the refine reply (`ReplyText`) refuses a text that ends in a cut marker. A text that names the marker before its end stays valid.

## Feasibility

On `origin/main` the new tests fail: the schema accepts ``... (truncated)``, `...[truncated due to context budget]`, `… (Truncated)` and `[truncated at 4000 chars]`. After the change, `uv run pytest tests/roadmap/refine/test_roadmap_refine_placeholder.py tests/roadmap/test_roadmap_pull_form.py` passes.

## Existing Tool Considered

Pydantic `AfterValidator` with `PydanticCustomError`, and the structured-output return of the model client, both in use for placeholder replies (#3478). No library finds a text that a model shortened by choice, so the check is a short end-of-text match beside `is_placeholder`, about 12 lines.
