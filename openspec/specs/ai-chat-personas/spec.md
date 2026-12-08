# ai-chat-personas Specification

## Purpose
What `devops ai chat` gives each persona: the system prompt, the agent tools and the RAG search terms.

## Requirements

### Requirement: Each chat persona gets its prompt, its own tools and its RAG terms
The chat prompt of a persona SHALL be its `role.md`, `tasks/chat.md` and `prompt.md`. The tool map and the RAG search terms SHALL have one entry for each `Persona`, and no persona SHALL get the default tool set. Challenger SHALL get only read and search tools. A RAG search for a name that is not a `Persona` SHALL keep its query.

#### Scenario: Challenger in chat
- **WHEN** a person chats with challenger
- **THEN** the system prompt holds the text of `personas/challenger/prompt.md`, and the agent gets 6 read-only tools

#### Scenario: A name that holds "sec"
- **WHEN** a RAG search runs for the name "security-lead"
- **THEN** the query gets no security terms

### Requirement: Ordered lens rule table

`select_lens(evidence)` SHALL evaluate rules from `src/devops_cli/ai/personas/lens.toml` in file order (unique `id` per row) using explicit flag, step role, finding producer/CWE, `pathspec` path globs, and `type/*`/`scope/*` labels, returning the first match or `lens=None` when nothing matches.

#### Scenario: First matching row wins and unknown evidence returns none

- **WHEN** `select_lens` evaluates explicit flag vs path, `refute` step vs finding, each producer row (`gitleaks`, `trivy`, `kube-linter`, `bandit`+CWE, `semgrep`+CWE, `mypy`, `c901`, `pytest`, `coverage`), path globs (`k8s/**`, `tf/**`, `.github/workflows/**`, `Dockerfile*`, `tests/**`, `docs/**`, `docs/adr/**`, `openspec/**`, `src/**`), `type/docs` behind `src/devops_cli/cli.py`, and empty evidence
- **THEN** the first matching row id and lens return, and empty evidence returns `lens=None`

### Requirement: Chat persona auto selection and bounded telemetry

`devops ai chat` SHALL accept `--persona auto` to choose a lens from working-tree changes (`source="rule"`), default omitted `--persona` to `architect` (`source="default"`), emit `source="flag"`, `ai.lens`, and `ai.lens.rule`, and declare `devops_cli_ai_lens_total{caller,lens,source}` bounded at 84 or fewer series.

#### Scenario: Auto and default resolution record accurate source labels and telemetry bounds

- **WHEN** `devops ai chat` resolves `--persona auto` on a `k8s/` change vs omitted `--persona` vs explicit `--persona architect`, and tests check `AI_LENS_TOTAL` series bounds and `devops docs check`
- **THEN** `--persona auto` selects `devsecops` with `source="rule"`, omitted resolves to `architect` with `source="default"`, explicit resolves with `source="flag"`, `caller × lens × source <= 84`, and `docs/TELEMETRY.md` lists `devops_cli_ai_lens_total`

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
