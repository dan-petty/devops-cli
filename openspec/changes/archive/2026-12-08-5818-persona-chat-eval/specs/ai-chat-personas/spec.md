## ADDED Requirements

### Requirement: Chat eval command runs generic and lens arms on fixed corpus
The `ai` command group SHALL provide `devops ai chat-eval` (`--corpus`, `--check-corpus`, `--model`, `--format`, `--json`, `--dry-run`) evaluating a fixed JSON corpus manifest with `pydantic_evals` across generic (`tasks/chat.md`) and selected-lens (`select_lens`) arms, recording one `RunRecord` (`Mechanism.CHAT_EVAL`) while leaving `architect` as the default omitted `--persona` on `devops ai chat`.

#### Scenario: Two prompt arms, deterministic scoring, and preserved chat default
- **WHEN** `devops ai chat-eval --corpus <fixture>` runs with the model client stubbed (`ModelFake`) and each response is scored offline against `expected_facts` with no model judge
- **THEN** the model receives one call per `(item, arm)`, a `RunRecord` is saved with rows holding `arm`, `lens`, `rule_id`, `chat_prompt_digest`, and `passed`, and the default `--persona` of `devops ai chat` stays `architect`

### Requirement: Corpus manifest validation and check command
`devops ai chat-eval --check-corpus` SHALL validate the packaged JSON corpus manifest (requiring non-empty `id`, `prompt`, and non-empty `expected_facts` per item and `threshold` in `[0.0, 1.0]`) and print each item's `id` and count of expected facts, refusing invalid items with an error naming the item and missing field.

#### Scenario: Check corpus and invalid item rejection
- **WHEN** `uv run devops ai chat-eval --check-corpus` runs on the packaged manifest, and when the loader reads a manifest item lacking `expected_facts`
- **THEN** `--check-corpus` exits 0 printing each item `id` and fact count, and the invalid-item load raises `ValidationError` naming the item and `expected_facts`

### Requirement: Shared chat prompt digest and strict threshold verdict
`chat-eval` SHALL compute prompt digests with the same `chat_prompt_digest` function used by `devops ai chat` on `persona_def.chat_prompt` (lens arm) and `tasks/chat.md` alone (generic arm), and SHALL report improvement only when `lens_pass_rate - generic_pass_rate` is strictly greater than `threshold`.

#### Scenario: Persona digest sensitivity and threshold boundary
- **WHEN** a test modifies `architect/role.md` vs `ai/tasks/review_group_analysis.md`, and compares `lens_pass_rate - generic_pass_rate == threshold` against `> threshold`
- **THEN** editing `architect/role.md` changes only the lens-arm digest while editing `review_group_analysis.md` changes neither digest, and equality at `threshold` reports no improvement while strictly above reports improvement
