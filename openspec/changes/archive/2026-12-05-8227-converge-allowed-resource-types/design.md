# Design

## Decisions
- Replace `CONST_TF_CONVERGE_ALLOWED_CHANGES` with `CONST_TF_CONVERGE_ALLOWED_RESOURCE_TYPES: Final[frozenset[str]] = frozenset({"github_repository", "github_repository_ruleset"})` and resolve it dynamically in `refused_resources` / `require_allowed_counts` when `allowed is None`.
- Extract resource types from `item.get("type")` in `tofu show -json` output (falling back to parsing the address when `type` is omitted in simplified plan fixtures) and store them in `PlanCounts.types` (`compare=False` so existing count comparisons remain unchanged).
- Refuse all `destroyed` entries (which includes both `["delete"]` and replaces `["delete", "create"]`), refuse `added` entries whose resource type is outside the allowlist or that also appear in `destroyed`, and refuse `changed` entries whose resource type is outside the allowlist.
- Accept ADR 0046 in place (it is currently `status: proposed`) with the resource-type allowlist, regenerate `docs/adr/README.md`, and update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment to match the measured count and token budget.

## Rejected alternatives
- Expanding the per-address allowlist for every new ruleset change: requires code edits per repository and keeps merged ruleset changes blocked on operators.
- Replacing the Python gate with external `conftest` + Rego rules: introduces extra plan-export and policy-distribution steps without covering the apply step.
