# ai-review-profile Specification

## Purpose
The review profile records what a review ran with: its prompt digest, the versions of the tools that ran and its own source state. The prompt digest moves only with a prompt that a review loads.

## Requirements

### Requirement: The prompt digest covers the review prompts only
`review_prompt_digest` SHALL hash each `.md` file under `ai/tasks/` and SHALL NOT read `ai/personas/`.

#### Scenario: An edit of a chat persona
- **WHEN** `ai/personas/challenger/prompt.md` changes
- **THEN** `review_prompt_digest()` does not change

#### Scenario: An edit of a review prompt
- **WHEN** `ai/tasks/review_group_analysis.md` changes
- **THEN** `review_prompt_digest()` changes

### Requirement: The profile hashes the versions of the tools that ran
The review profile SHALL hold `tool_versions_digest`, the digest of the tool, the version and the binary digest of each tool run of the review. It SHALL be empty when no tool ran.

#### Scenario: Another installed Semgrep
- **WHEN** a test builds a profile with a run of Semgrep `1.0.0`, again with the same run, and with a run of Semgrep `1.1.0`
- **THEN** the first two digests are equal, the third differs, and a profile with no run has an empty digest

### Requirement: Review profile records lens and rule id

`ReviewProfile` SHALL include `lens` (default `"none"`) and `lens_rule` (default `""`) beside `prompt_digest`, and `record_lens_choice` / `ReviewProfiler` SHALL record the chosen lens, rule id, and `ai.lens` / `ai.lens.rule` span attributes.

#### Scenario: Profile records selected lens or none

- **WHEN** a review profile builds with a selected `devsecops` lens choice vs no lens choice
- **THEN** the serialized `profile.json` holds `lens="devsecops"` with `lens_rule` in the first case, and `lens="none"`, `lens_rule=""` in the second, alongside `prompt_digest`

### Requirement: Profile holds no conventions digest
The review profile SHALL NOT define `conventions_digest`, and `ReviewProfiler` SHALL NOT define `set_conventions`.

#### Scenario: Profile fields and an old profile file
- **WHEN** a test builds a profile with `ReviewProfiler` and loads a saved `profile.json` that still holds `conventions_digest`
- **THEN** the profile has no `conventions_digest` attribute, `ReviewProfiler` has no `set_conventions` attribute, and the saved file loads without error
