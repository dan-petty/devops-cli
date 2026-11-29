# Tasks

## 1. Read one brain entry whole and add the brain read service

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_index.py`, `src/devops_cli/roadmap/brain_entries.py`, `src/devops_cli/roadmap/brain_digest.py`, `src/devops_cli/valkey/cache.py`, `tests/roadmap/test_brain_index.py`, `tests/roadmap/test_brain_digest.py`, `tests/roadmap/test_brain_sync.py`. Changes: `src/devops_cli/roadmap/brain_index.py`, `src/devops_cli/roadmap/brain_service.py` (new), `tests/roadmap/test_brain_index.py`, `tests/roadmap/test_brain_service.py` (new), `tests/conftest.py`.
Adds: `HeldEntry`, `held_entry`, `BrainRecord`, `BrainSearch`, `brain_index_for`, `search_brain`, `read_brain_entry`, `reset_local_searches`

- [x] 1.1 `test_held_entry_gives_the_reference_urls_and_the_uses` in `tests/roadmap/test_brain_index.py` fails before `held_entry` reads the item hash and the hashes of its references
  - Verification: `$ uv run devops ci test tests/roadmap/test_brain_index.py tests/roadmap/test_brain_service.py` fails on the base
- [x] 1.2 Add `HeldEntry` and the method `held_entry(number)` to `BrainIndex` in `src/devops_cli/roadmap/brain_index.py`: it reads the item hash, gives no entry for a hash of another schema, and reads each reference hash named by the `refs` field for its URL. Add `src/devops_cli/roadmap/brain_service.py` with the frozen classes `BrainRecord` (number, verdict, checked_at, state, tool id, tool name, tool URL, reference URLs, uses) and `BrainSearch` (records and tier), and the functions `brain_index_for(repo)`, `search_brain(text, repo)`, `read_brain_entry(entry_id, repo)` and `reset_local_searches()`. `brain_index_for` gives the index over `roadmap_state_tier()` or nothing. `search_brain` ranks an entry that names the tool of the text first, then one that names a reference URL, then its verdict, keeps the last result in the process cache of the local tier, and gives the cached result marked `local` when the shared tier does not answer. `read_brain_entry` reads the entry of an id such as `item:7`. Add `tests/roadmap/test_brain_service.py` over the fake tier of `roadmap_state_valkey`
  - Verification: `$ uv run devops ci test tests/roadmap/test_brain_index.py tests/roadmap/test_brain_service.py` passes

## 2. Add the brain proposal queue and its accept step

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_index.py`, `src/devops_cli/roadmap/brain_entries.py`, `src/devops_cli/security/sanitizer.py`, `src/devops_cli/valkey/cache.py`, `src/devops_cli/github/repo_ref.py`. Changes: `src/devops_cli/roadmap/brain_proposals.py` (new), `tests/roadmap/test_brain_proposals.py` (new).
Adds: `ProposalState`, `BrainProposal`, `ProposalDecision`, `propose_entry`, `pending_proposals`, `accept_proposals`

- [x] 2.1 `test_accept_proposals_refuses_an_unsourced_proposal` in `tests/roadmap/test_brain_proposals.py` fails before the accept step writes the state and the reason to `brain-events`
  - Verification: `$ uv run devops ci test tests/roadmap/test_brain_proposals.py` fails on the base
- [x] 2.2 Add `src/devops_cli/roadmap/brain_proposals.py` with `ProposalState` (`pending`, `accepted`, `refused`), the frozen class `BrainProposal` (id, title, body, author, created_at, sources, scope, state, reason) and the frozen class `ProposalDecision` (proposal, state, reason). Add `propose_entry(repo, proposal)`, which refuses a title or a body that `mask_secrets` changes and writes the pending hash with a TTL under a new proposal kind beside the kinds of `src/devops_cli/roadmap/brain_index.py`, `pending_proposals(repo)`, which scans the keys of the repository, and `accept_proposals(repo, now)`, which decides each pending proposal: no source link, or a secret, refuses it, and a sourced proposal accepts it and writes an insight hash under a new insight kind with its sources. Each decision writes the state on the proposal hash and one `brain-events` entry with the reason. Add `tests/roadmap/test_brain_proposals.py` over the fake tier of `roadmap_state_valkey`, with the case `test_propose_entry_refuses_a_secret_and_writes_no_key`
  - Verification: `$ uv run devops ci test tests/roadmap/test_brain_proposals.py` passes

## 3. Add the brain search, show, add and update commands

Kind: behavior. Reads: `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/main.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/commands/roadmap.py`, `tests/ai/ast/test_treesitter_engine.py`. Changes: `src/devops_cli/commands/brain.py` (new), `src/devops_cli/main.py`, `src/devops_cli/lang/en/help.py`, `tests/commands/test_brain_commands.py` (new).
Adds: `brain_app`, `BrainCommandHelp`

- [x] 3.1 `test_brain_search_prints_ranked_entries_with_their_sources` in `tests/commands/test_brain_commands.py` fails before the `brain` command group exists
  - Verification: `$ uv run devops ci test tests/commands/test_brain_commands.py` fails on the base
- [x] 3.2 Add `src/devops_cli/commands/brain.py` with the Typer group `brain_app`: `search` over `search_brain`, `show` over `read_brain_entry`, and `add` and `update` over `propose_entry`, each with `--json`, `--dry-run` and the decorator `@dry_run_class("request-plan")`. A dry run prints the request that it would send and calls no service function. Add `"brain": ("devops_cli.commands.brain", HELP.brain.app)` to `_COMMAND_SPECS` in `src/devops_cli/main.py`, and add `class BrainCommandHelp` with `app` to `src/devops_cli/lang/en/help.py`. Add `tests/commands/test_brain_commands.py` over the fake tier, with the secret refusal, the repository scope and the dry run
  - Verification: `$ uv run devops ci test tests/commands/test_brain_commands.py` passes

## 4. Add the lazy brain domain and its role rows

Kind: behavior. Reads: `src/devops_cli/ai/mcp/server.py`, `src/devops_cli/ai/mcp/roles.py`, `src/devops_cli/roadmap/tools.py`, `src/devops_cli/config/constants.py`, `tests/ai/mcp/test_mcp_roles.py`, `tests/ai/mcp/test_mcp_domain_hydration.py`, `tests/roadmap/stage/test_stage_run_allowlist.py`. Changes: `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/tools.py`, `src/devops_cli/ai/mcp/server.py`, `tests/ai/mcp/test_mcp_domain_hydration.py`, `tests/ai/mcp/test_mcp_roles.py`, `tests/roadmap/stage/test_stage_run_allowlist.py`.

- [x] 4.1 `test_the_brain_domain_lists_four_tools_by_role` in `tests/ai/mcp/test_mcp_domain_hydration.py` fails before `brain` joins the lazy domains and the four rows join `CONST_MCP_EXPOSURE_TABLE`; the case also asserts that `tools_for_role` gives the `ops` role the four and each job role `brain_search` and `brain_show` only
  - Verification: `$ uv run devops ci test tests/ai/mcp/test_mcp_domain_hydration.py tests/ai/mcp/test_mcp_roles.py` fails on the base
- [x] 4.2 Add `brain` to `CONST_MCP_LAZY_DOMAINS` and four rows to `CONST_MCP_EXPOSURE_TABLE` in `src/devops_cli/config/constants.py`: the two reads with the read-only flag and the two writes without it, each with the JSON format fixed. Name `brain` in the lazy-domain sentence of the docstring of `hydrate_tool_domain` in `src/devops_cli/ai/mcp/server.py`. Add `brain_search` and `brain_show` to `TOOLS` in `src/devops_cli/roadmap/tools.py` as `_read` entries with `_EVERY_JOB_ROLE`. Change the role counts of `tests/ai/mcp/test_mcp_roles.py` from 28, 15 and 16 to 30, 17 and 18, and the count of the implementation role from 15 to 17
  - Verification: `$ uv run devops ci test tests/ai/mcp/test_mcp_domain_hydration.py tests/ai/mcp/test_mcp_roles.py` passes

## 5. Update the HTTP role counts and the tool listing snapshot

Kind: other. Reads: `tests/ai/mcp/test_mcp_http.py`, `tests/ai/mcp/test_mcp_tool_listing.py`, `src/devops_cli/roadmap/tools.py`. Changes: `tests/ai/mcp/test_mcp_http.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`.

- [x] 5.1 Change the role count in `test_each_role_endpoint_lists_the_tools_of_its_role` of `tests/ai/mcp/test_mcp_http.py` from 28, 15 and 16 to 30, 17 and 18, because the planning, implementation and review tables each name the two brain read tools that the earlier group adds. Regenerate the committed listing of `test_the_tool_listing_matches_the_snapshot` in `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json` with `uv run pytest tests/ai/mcp/test_mcp_tool_listing.py --snapshot-update`, and review the diff of the four new tools
  - Verification: `$ uv run devops ci test tests/ai/mcp/test_mcp_http.py tests/ai/mcp/test_mcp_tool_listing.py` passes

## 6. Prove the two jobs reach the brain read tools

Kind: other. Reads: `src/devops_cli/roadmap/mcp.py`, `src/devops_cli/ai/mcp/roles.py`, `tests/roadmap/test_roadmap_mcp.py`, `tests/support/fakes/mcp_dispatcher.py`. Changes: `tests/roadmap/test_roadmap_mcp.py`.

- [x] 6.1 Add `test_the_planning_job_reaches_brain_search` and `test_the_implementation_job_reaches_brain_search` to `tests/roadmap/test_roadmap_mcp.py`: each builds the role server with `build_role_server`, sets the `mcp_dispatcher` fake to answer the brain search command with one entry, builds `build_roadmap_mcp_toolset` for its role with `client=` that server, calls `brain_search` through the toolset, and asserts the one entry and one recorded call
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_mcp.py` passes

## 7. Add the project-brain skill in the three agent roots

Kind: other. Reads: `.agents/skills/ask-jev/SKILL.md`, `tests/invariants/test_skills.py`, `.gitignore`, `CONTRIBUTING.md`, `src/devops_cli/commands/brain.py`. Changes: `.agents/skills/project-brain/SKILL.md` (new), `.claude/skills/project-brain/SKILL.md` (new), `.kilocode/skills/project-brain/SKILL.md` (new), `tests/invariants/test_skills.py`, `.gitignore`, `CONTRIBUTING.md`.

- [x] 7.1 Write one `project-brain` skill text and commit it in the three roots: it says to search the brain with the `brain search` subcommand before planning a change, before choosing a tool and before filing an issue, to read one entry with the `brain show` subcommand, and to add a cross-item insight, a tool decision with an ADR or a checked reference implementation with the `brain add` subcommand and its source links. It says to fix the source document, never the brain entry. Add an entry for the new skill to `PROJECT_SKILLS` in `tests/invariants/test_skills.py`, add the matching un-ignore line after `!.claude/skills/ask-jev/` in `.gitignore`, and link the skill copies in `CONTRIBUTING.md`
  - Verification: `$ uv run devops ci test tests/invariants/test_skills.py` passes
- [x] 7.2 Verify `.agents/skills/project-brain/SKILL.md`, `.claude/skills/project-brain/SKILL.md` and `.kilocode/skills/project-brain/SKILL.md` match and name the search triggers, add triggers and source requirement
  - Verification: `$ uv run devops ci test tests/invariants/test_skills.py` passes

## 8. Regenerate the command documents and name the brain surfaces

Kind: other. Reads: `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md`, `docs/index.md`, `CONTEXT.md`, `src/devops_cli/commands/brain.py`. Changes: `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md`, `docs/commands/brain.md` (new), `docs/index.md`, `CONTEXT.md`.

- [x] 8.1 Run `uv run devops docs generate` from a checkout of the branch and commit the pages that it writes for the `brain` group: `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md`, `docs/commands/brain.md` and `docs/index.md`. Add one sentence to the Project brain term of `CONTEXT.md`: the `brain search` and `brain show` subcommands read the index, `brain add` and `brain update` write a pending proposal, and the `brain` MCP domain serves both
  - Verification: `$ uv run devops ci docs` passes
- [x] 8.2 Regenerate `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md`, `docs/commands/brain.md` and `docs/index.md`, and edit `CONTEXT.md`
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 3: `devops brain search "<text>" --json` returns ranked entries with their sources. With Valkey down, it returns the local-tier result and says so.
- Group 4: The MCP server lists the `brain` domain after `hydrate_tool_domain brain`. A read role gets search and read only; an agent role also gets add and update.
- Group 2: An add through the CLI or MCP creates a proposal with author, time and source links, and the next upkeep run accepts or refuses it with a reason in its audit trail.
- Group 6: The implement Coder and the stage planner can call brain search in a test with a fake brain.
- Group 7: The `project-brain` skill exists in every agent skill root, and a test checks that the copies are equal.

## Amendments

- Group 1, add_path: Task 1.2 keeps the last search result in a process cache in the new module src/devops_cli/roadmap/brain_service.py and adds the reset `reset_local_searches`, but the group changes no path that registers that reset. The floor of tests/conftest.py resets a module of src only when `_PROCESS_STATE_RESETS` names it, so the `test-tree` row of `devops ci` fails on the change. Task 1.2 must also say to add "devops_cli.roadmap.brain_service": ("reset_local_searches",) to `_PROCESS_STATE_RESETS`.. Evidence: `uv run devops ci --check --only test-tree` fails with `src/devops_cli/roadmap/brain_service.py:56: container _LOCAL_SEARCHES is not reset` from tests/gate/tree_checks/process_state.py. `_PROCESS_STATE_RESETS` starts at tests/conftest.py:79, and its rows are the pattern, for example tests/conftest.py:167 "devops_cli.valkey.tiered": ("reset_tiered_mappings",). `git ls-files tests/conftest.py` gives the tracked path.. `tests/conftest.py`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
