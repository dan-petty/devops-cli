# Gateway Day Budgets

Every model call from `devops-cli` sends `x-litellm-tags` with `devops-cli`, and work inside a repository (`RepoRef`) also sends the repository `key` (`owner/name`) as a second tag. The LiteLLM gateway keeps spend and enforces budgets by tag.

## Tag Budgets

Set two day budgets in the LiteLLM gateway config (`dan-petty/homelab`):

1. **Global `devops-cli` tag budget** — bounds total daily spend across all repositories:
   - `name: "devops-cli"`
   - `max_budget`: USD daily ceiling
   - `budget_duration: 1d`
2. **Per-repository `<owner>/<name>` tag budget** — uses the exact `key` of a `RepoRef` (casefolded `owner/name`):
   - `name: "<owner>/<name>"`
   - `max_budget`: USD daily ceiling
   - `budget_duration: 1d`

## Local Models and Repository Renames

- **Local models:** Configure `cost_per_second` on local model deployments in the gateway so local inference time counts toward the USD budget.
- **Repository renames and owner moves:** A rename or owner move changes the `key` of `RepoRef` on subsequent calls. Move the tag budget to the new `<owner>/<name>` tag when a repository moves or is renamed.

## Refusal Handling

When a tag budget is spent, the gateway replies with `budget_exceeded` (HTTP 422). `devops-cli` maps `budget_exceeded` to `AIKeySpendLimitError` (`FailureClass.SPEND_LIMIT`) with a wait: the active row or runner Job stops its own work without blocking the item, and later rounds resume after the budget resets at the end of its `1d` period.
