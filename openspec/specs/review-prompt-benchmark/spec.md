# review-prompt-benchmark Specification

## Purpose

The four-arm group-analysis benchmark: the per-producer G10 accept rate, the A/A floor, the prompt tokens per accepted group, the keep-or-delete rule and the record of the result in `docs/SELF_IMPROVEMENT.md`.

## Requirements

### Requirement: Four arm definitions
The prompt benchmark SHALL name the four arms `baseline`, `A/A`, `G` and `L` in order, and each arm MUST run `k = 3` reviews.

#### Scenario: Four arms with three runs each
- **WHEN** `uv run pytest tests/ai/review/test_prompt_benchmark.py -k test_the_four_arms_each_run_three_times` runs
- **THEN** the arm names are `baseline`, `A/A`, `G` and `L` in that order and the run count of each is 3

### Requirement: Per-producer G10 accept rate
The arm score SHALL count, for each producer, the dispatched groups that hold its findings and have status `verified`, over all dispatched groups that hold its findings, and it SHALL leave out `skipped` groups.

#### Scenario: One verified mypy group and one rejected semgrep group
- **WHEN** `uv run pytest tests/ai/review/test_prompt_benchmark.py -k test_the_accept_rate_counts_each_producer_of_a_group` scores a session with a verified mypy group, a rejected semgrep group and a skipped group
- **THEN** the mypy rate is 1.0, the semgrep rate is 0.0 and the skipped group is left out

### Requirement: A/A floor and keep-or-delete rule
The score SHALL take the A/A floor of a producer as the `[min, max]` range of the A/A sessions' accept rates, and the decision SHALL keep an arm only when its `mypy` and `semgrep` rates are above the upper bound, no producer's rate is below the lower bound, and its prompt tokens per accepted group rise by 10 % or less over the baseline.

#### Scenario: An arm that passes and an arm that fails
- **WHEN** `uv run pytest tests/ai/review/test_prompt_benchmark.py -k "test_the_floor_is_the_aa_range or test_the_decision"` runs
- **THEN** an arm above every gate returns `keep`, and an arm that fails a gate returns `delete` and names that gate

### Requirement: Prompt tokens per accepted group and report
The score SHALL take prompt tokens per accepted group as the sum of the `group_analysis` stage prompt tokens over the arm's sessions divided by the number of verified groups, and the report SHALL hold one row for each arm with the A/A floor, the mypy rate, the semgrep rate, the prompt tokens per accepted group and the decision.

#### Scenario: Token score and report
- **WHEN** `uv run pytest tests/ai/review/test_prompt_benchmark.py -k "test_the_prompt_tokens_per_accepted_group or test_the_report_holds_each_result_column"` runs
- **THEN** the token score is the summed tokens over the verified groups and the report holds one row for each arm with every column

### Requirement: The four-arm record is in the loop document
`docs/SELF_IMPROVEMENT.md` SHALL hold one row for each arm with the A/A floor, the mypy rate, the semgrep rate, the prompt tokens per accepted group and the decision, and it MUST hold no section of an arm that lost.

#### Scenario: The record after the four arm runs
- **WHEN** a reader opens the Group-analysis arm comparison section of `docs/SELF_IMPROVEMENT.md`
- **THEN** the table has the four rows, and `git grep -n select_lens -- src/devops_cli/review` and `git grep -n 'Producer Grounding' -- src` print no line
