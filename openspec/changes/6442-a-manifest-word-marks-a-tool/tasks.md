# Tasks: #6442

## 1. The structured reference of the deployed text

Kind: behavior. Reads: `src/devops_cli/roadmap/inventory.py`, `tests/roadmap/test_roadmap_alternatives_project_facts.py`, `tests/roadmap/references/test_reference_step.py`. Changes: `src/devops_cli/roadmap/inventory.py`, `tests/roadmap/test_roadmap_alternatives_project_facts.py`.

- [ ] 1.1 Write the failing tests in `tests/roadmap/test_roadmap_alternatives_project_facts.py` for the scenarios "A manifest key names no tool", "A common word names no tool", "A chart reference names a tool", "A package install line names a tool" and "An exact tool-list entry names a tool" of the delta: `Inventory.uses` gives `False` for the manifest keys `resources.limits` and `resources.requests` (with projects `github.com/alisaifee/limits` and `github.com/psf/requests`) and for the word `github`, and it gives `True` for the `image:` value `image: ghcr.io/berriai/LiteLLM:main`, the `chart:` value `chart: oci://ghcr.io/berriai/litellm` (for `https://pypi.org/project/litellm` with project `github.com/BerriAI/litellm`), the workflow line `uses: semantic-release/github@v6`, the install line `RUN apt-get install -y --no-install-recommends jq`, and the tool-list entry `BIN_OPA: str = "opa"` of `src/devops_cli/config/commands.py`. The check of `https://pypi.org/project/limits` keeps the `partly` verdict of its reply. The tests fail on the base, where `_whole_word` matches the manifest keys and the word.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_alternatives_project_facts.py` fails on the base
- [ ] 1.2 Match the full `owner/name` of the tool at a token boundary and the package install lines in `Inventory.uses` of `src/devops_cli/roadmap/inventory.py`, and remove `_whole_word`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_alternatives_project_facts.py` passes
- [ ] 1.3 Read the tool list of the deployed source modules with `ast` in `src/devops_cli/roadmap/inventory.py`, keep the entries in the new `tools` field of `Inventory`, and give the field from `read_inventory`.
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_alternatives_project_facts.py` passes

## 2. The document

Kind: other. Reads: `docs/roadmap/alternatives.md`. Changes: `docs/roadmap/alternatives.md`.

- [ ] 2.1 State the structured-reference rule of the deployed files in `docs/roadmap/alternatives.md` in place of the whole-word match, and name the three references of the rule.
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 1: A test: the deployed text holds `resources.limits` and `resources.requests` keys, and the reply gives `partly` for `https://pypi.org/project/limits`. The check keeps `partly`.
- Group 1: The spec scenario "A deployed service" still passes: an `image:` reference to LiteLLM gives `in-use`.
- Pending person: The census scenario of `openspec/specs/roadmap-alternatives/spec.md` still gives at least 55 of the 58 tools in use. The spec states the new rule for the deployed files., The delta of this change states the new rule of the deployed files. The floor of 55 and the fixture are the work of #7157, where the owner sets the floor.
- Group 1: A test: the reply gives `partly` for `https://github.com/semantic-release/github`, and the deployed text holds the word `github` only. The check keeps `partly`.
- Pending person: Live proof: after the merge and the release, a check of dan-petty/devops-cli#4563 and dan-petty/devops-cli#5497 gives no `in-use` for `limits`, and a check of dan-petty/devops-cli#4416 gives no `in-use` for `semantic-release/github`. A comment gives the new block lines., A check of the three items needs the merge and the release of the change, and #6832 runs it and writes the new block lines.


## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
- The census fixture and its floor: #7157 re-records `tests/fixtures/roadmap/alternatives_census.json` from the deployed files and the owner sets the floor, before this change.
- The three blocks of #4563, #5497 and #4416: #6832 rechecks them after the release and writes the new block lines.
