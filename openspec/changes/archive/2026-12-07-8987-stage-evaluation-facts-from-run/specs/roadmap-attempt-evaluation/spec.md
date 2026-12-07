## MODIFIED Requirements

### Requirement: Deterministic run facts and bounded evaluation log lines
The run-facts builder SHALL count tool calls by name, repeated reads, repeated searches (including `grep` and `list_files`), tool errors, phase timings/sizes, start context tokens, and open findings from agent traces when available, writing `unknown` on evaluation lines when a count is unavailable; evaluation log lines SHALL sanitize names to at most 64 `[A-Za-z0-9_.-]` characters (falling back to `other`) while carrying `job`, `repo`, `item`, and `attempt`.

#### Scenario: Evaluation line sanitizes invalid names
- **WHEN** an answer contains spaces or exceeds 64 characters
- **THEN** the emitted `roadmap job evaluation:` line writes `other` for the sanitized name and retains `job`, `repo`, `item`, and `attempt`

#### Scenario: Stage Coder run records trace facts and missing sources log unknown
- **WHEN** a stage Coder run calls tools and fails or finishes, or an attempt has no trace (such as Kilo or a pre-agent failure)
- **THEN** the Coder outcome stores `facts` from `RunTrace.absorb` and forwards them to evaluation while unavailable counts render as `unknown`
