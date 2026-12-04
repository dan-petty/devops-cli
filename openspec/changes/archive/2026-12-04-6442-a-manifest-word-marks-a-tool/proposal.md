# Proposal: #6442

## Why

The alternatives check of the roadmap Service reads the tools in use of the repository at HEAD, and it
gave the PyPI library `limits` the verdict `in-use` with the block line "The repository already uses
this tool." (#6442). The repository uses no `limits` package: `uv.lock` holds no such package, and no
file of `src/` or `tests/` imports it. `Inventory.uses` matched the Kubernetes manifest key
`resources.limits` and the common word `github`, so the design of #5497 read the parameter
`limits: httpx2.Limits | None = None` of `src/devops_cli/http/client.py:160` as a use of the library,
and the design of #4563 planned `limits` as a dependency that the repository already has.

## What Changes

- `Inventory.uses` marks a tool in use only from a structured reference of the deployed text: the full
  `owner/name` of the tool at a token boundary, a package install line that names the tool, or an exact
  entry of the tool list. A manifest key such as `resources.limits` and a common word such as `github`
  mark no tool.
- `read_inventory` reads the tool list of the deployed source modules into the new `tools` field of
  `Inventory`, and the deployed text of the other paths stays in its `deployed` field.
- The whole-word match of `_whole_word` goes.
- `tests/roadmap/test_roadmap_alternatives_project_facts.py` holds the tests: the two false hits, the
  image and chart references, the workflow reference, the install line, the tool-list entry, and the
  `partly` verdict that the check keeps.
- `docs/roadmap/alternatives.md` states the structured-reference rule in place of the whole word.
- The delta of `roadmap-alternatives` states the structured-reference rule in place of the whole word.
  The verdict of a check and the block of the check are what a consumer observes, so the change carries
  a spec delta.
- The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-alternatives`: the requirement "A tool in use gives in-use with no proposal" reads a
  structured reference of the deployed files, and the new requirement "A structured reference of the
  deployed files marks a tool in use" states the three references in place of the whole word.

## Impact

- The alternatives check of the roadmap Service: a tool whose name is a manifest key or a common word
  no longer takes `in-use` from the deployed files, so the reply of the model decides its verdict and a
  `partly` reply stays `partly`.
- The items #4563, #5497 and #4416: their next refine round reads the new verdicts.
- The census replay of `tests/roadmap/test_roadmap_alternatives_project_facts.py` finds each of the 40
  target tools in use with the structured-reference rule, over the fixture that #7157 re-recorded and
  the owner-approved floor of 40.
- No setting, no command name and no message of the CLI changes.

## Feasibility

The premise of the issue holds at the base commit `c303919b74a2df8352d52f6f8d140e0c2b95bb85`.

- The probes of the run confirm the update of the issue. "The path `tools.lock` is no file of the staging commit. No commit in the history deleted or renamed it.", so the deployed paths of
  `DEFAULT_ROADMAP_ALTERNATIVES_INVENTORY_PATHS` are `k8s`, `tf`, `.devcontainer`,
  `src/devops_cli/config/commands.py`, `src/devops_cli/roadmap/runner_tools.py` and
  `src/devops_cli/infra/ansible_facts.py`. `ls tf` gives "No such file or directory", so `tf` names no
  file. "The path `uv.lock` is a file of the staging commit." and "The path `pyproject.toml` is a file of the staging commit.", and `grep -c '^name = "limits"' uv.lock` gives `0`, so the repository holds
  no `limits` package.
- "The path `resources.limits` is no file of the staging commit." The name is the Kubernetes key
  `resources.limits`: `git grep -i -w -F limits -- k8s .devcontainer` gives 33 lines of 18 files, and
  `git grep -i -w -F github -- k8s .devcontainer` gives 91 lines, so a whole-word match of the
  deployed text hits a manifest key and a common word.
- "`Inventory` defines no field `uses` in `src/devops_cli/research/models.py`." The inventory of the
  issue is the class of `src/devops_cli/roadmap/inventory.py:328`, whose `uses` at `:338` matches
  `any(_whole_word(name).search(self.deployed) for name in tool_names(url))` at `:347`.
- The reproduction of the issue on the base gives three lines: `limits True`, `requests True` and
  `github True`, from `Inventory(frozenset(), text).uses(...)` over the text of the clone.
- The census replay of the base measured 40 of the 58 tools in use over the deployed paths and 34 of
  the 58 with no deployed reference, so the floor of 55 did not hold under the structured rule. #7157
  re-recorded the fixture with structured reference lines and set the owner-approved floor of 40 of
  the 40 target tools, and this change passes it.

The first checks that the implementation runs against the real system:

- `uv run devops ci test tests/roadmap/test_roadmap_alternatives_project_facts.py` runs the tests of
  the inventory and of the check.
- `uv run devops roadmap alternatives --item 4563 --plan --source .` reads the item of #4563 over the
  clone, and its block says no more that the repository already uses `limits`.
- `uv run devops roadmap alternatives --item 4416 --plan --source .` gives no `in-use` for
  `semantic-release/github`.

## Existing Tool Considered

The alternatives block of 2026-11-23 in the issue body names `renovatebot/renovate` (AGPL-3.0) and
`anchore/syft` (Apache-2.0), and the block of 2026-11-29 gives the verdict `none`: "none reads deployed
manifests to decide whether a tool is referenced, so the fix stays in-process." Renovate returns update
targets of a manifest and reads no manifest key as a tool reference, and Syft catalogs the packages of
a directory. The change keeps the predicate in `src/devops_cli/roadmap/inventory.py`, and its written
cost is about 3,000 output tokens and 1 to 2 hours to build, keep and fix.

## Dependencies

- #7157: Re-records `tests/fixtures/roadmap/alternatives_census.json` and sets the owner-approved census floor in `tests/roadmap/test_roadmap_alternatives_project_facts.py` and `openspec/specs/roadmap-alternatives/spec.md`, so `test_the_census_tools_in_use_give_in_use_with_no_model_call` passes under the structured-reference rule.
