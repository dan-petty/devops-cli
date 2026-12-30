# Proposal: #12150

## Why

The owner asked on 2026-12-30 to delete the tests that find no fault of the product (#12150). The rule that stops new tests of this kind is in #12148. This change takes the tests of `tests/ai/`, `tests/commands/` and `tests/config/`, and one test of `tests/security/`. Most of them look for the absence of a removed command, option, module, constant or field, or compare a constant with its own literal. The others test a builder that only tests use, count a test fixture, read the source text of a Python file, or read a sentence of a help text. Click refuses each unknown command. It also refuses each unknown option, except in the few commands that give such an option to another program, such as `devops gh api`. So such a test finds no fault. Only a correct change makes it fail, and then an agent repairs the test and learns nothing. The specs demand many of these tests, so the next plan writes them again when only the tests go.

## What Changes

- The change deletes 86 tests and trims 33 tests. A trim keeps the test and removes the asserts that find no fault. Nine of the 33 trimmed tests and three of the 86 deleted tests are not on the list of #12150. Of the nine, five held a copy of the number of tools of an MCP role, one looked for three removed fields, two looked for a removed option or tool, and one held a copy of a time limit. Two new tests show the effect of a default: the branches that a sync covers when the config names none, and the search provider that a search asks first.
- Four test files have no test left and go: `test_support_builders.py`, `test_pr_wait_removed.py`, `test_review_removed_options.py` and `test_roadmap_step.py`.
- The helpers, the constants and the imports that only those tests used go with them.
- Each requirement that demands such a check is removed, or it keeps only its behavior. `openspec validate` refuses a MODIFIED requirement that drops or renames a scenario. Such a requirement is REMOVED, and its behavior comes back as an ADDED requirement with a new name.
- Six specs held a false statement, and the change corrects them. `mcp-role-server` had an old number of tools. `ai-spend-pricing` and `ai-jev-decide` had the name of a deleted function. `rag-drift` left out the count of the points of the project. `argo-cd-route-names` named a tool that the registry of the roadmap jobs does not hold. `review-extra-guard` had an old version of `lizard`.
- The numbers of tools also found a wrong tool in a role. For the reads of the cluster, except `k8s_pods` in the implementation role, no other test did. A test now states that limit with no number: the implementation role and the review role read GitHub and the brain, and the review role also has the security lookups.
- The change has a spec delta because the specs state the deleted checks. The product keeps its behavior: under `src/`, only the constants `ARMS` and `ARM_RUNS` go, which no code reads.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- AI: `ai-gateway-rag-routes`, `ai-gateway-routing`, `ai-jev-decide`, `ai-review-profile`, `ai-spend-pricing`, `ai-toolset-execution`, `mcp-role-server`, `rag-drift`, `rag-fusion-order`, `rag-index`, `review-conventions`, `review-extra-guard`, `review-prompt-benchmark`, `web-search`.
- Commands: `argo-cd-route-names`, `cloudflare-route-names`, `command-dry-run-class`, `devcontainer-init-options`, `gh-api-native-cli`, `gh-issues-close`, `gitea-remotes`, `github-project-sync`, `monitoring-api-commands`, `pr-update`, `release-publication`, `scanner-adapters`, `trivy-config-alerts`, `vault-lease-lifecycle`.
- Kubernetes: `k8s-browser-check`, `k8s-environment-root`, `k8s-gpu-placement-warnings`.
- Roadmap jobs: `roadmap-intake-duplicates`, `roadmap-maintenance-pause`, `roadmap-stage/phases`.

### Removed Capabilities

None.

## Impact

- Changed: `tests/`, `openspec/specs/`, one example in `docs/TESTING.md` and two unused constants under `src/`.
- A correct new tool, command, option, constant or field needs no edit of the copies that this change deletes.
- No command, setting, metric, manifest or dependency changes.

## Feasibility

**Premise verdict:** holds

- Two agents read each listed test, and one of them argued against each listed deletion. A test for which it named a fault of the product stays.
- Click and Typer refuse a deleted name with no code of the project. `devops gh api --cache-ttl` is the one exception: `gh` refuses that option. `devops roadmap intake-eval` gives "No such command 'intake-eval'". `devops ai rag index --include-kb` gives "No such option: --include-kb". `devops roadmap stage --job-item 1 --confirm --phase all` gives "'all' is not one of 'prepare', 'agent', 'publish'". Each one exits 2.
- `git grep -nwE 'ARMS|ARM_RUNS' -- src` prints only lines of `src/devops_cli/ai/review/prompt_benchmark.py`, where the two constants are declared. The deleted test compared them with their own literals.

## Existing Tool Considered

The change deletes code and builds none. Tools that are in the project keep the checks that a person needs:

- Click and Typer refuse an unknown command, an unknown option and an unknown value.
- The snapshot of syrupy in `tests/ai/mcp/test_mcp_tool_listing.py` shows each change of an MCP tool.
- coverage.py and diff-cover, in the CI job `Tests & Coverage`, show product code that loses its only test.
