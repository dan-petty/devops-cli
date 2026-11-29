# Proposal

## Why

The brain index of #4676 holds what the alternatives checks found, and only the alternatives check reads it, through its digest. A workstation agent, the implement Coder and the stage planner have no way to search the index, read one entry with its sources, or record a cross-item insight, a tool decision or a checked reference implementation, so the next agent does not see it. #4671 asks for one brain service and the three surfaces that reach it: the CLI, the MCP domain and the skill.

## What Changes

- Add `HeldEntry` and `held_entry` to the class `BrainIndex` of the brain index, which read one item hash and the hashes of its references whole.
- Add a brain service module with the ranked search, the read of one entry, the local-tier fallback, the unavailable mark and the repository scope.
- Add a brain proposals module with the pending proposal and the accept step that refuses or accepts it with a reason in `brain-events`.
- Add the `brain` command group with `search`, `show`, `add` and `update` in `src/devops_cli/commands/brain.py`, each with `--json`, `--dry-run` and the `request-plan` dry-run class.
- Add `brain` to `CONST_MCP_LAZY_DOMAINS` and four rows to `CONST_MCP_EXPOSURE_TABLE`, two read-only and two writing, so the `ops` role lists all four and each job role lists the two reads.
- Name `brain_search` and `brain_show` in the planning, implementation and review tables of the job tool registry.
- Update the role counts of the MCP role tests and the committed tool listing snapshot.
- Add cases to `tests/roadmap/test_roadmap_mcp.py` that call `brain_search` through `build_roadmap_mcp_toolset` for the planning and implementation roles against the in-process role server.
- Add the `project-brain` skill to the three agent roots, list it in `PROJECT_SKILLS` and un-ignore the Claude copy in `.gitignore`.
- Regenerate `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md`, `docs/commands/brain.md` and `docs/index.md`, and name the brain surfaces in the Project brain term of `CONTEXT.md`.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `project-brain/service`: Brain search returns ranked entries with their sources, A brain read falls back to the local tier, A brain read reports an unavailable brain, Brain show reads one entry with its sources, A brain command makes no request with a dry run, A brain entry of another repository stays out of scope
- `project-brain/proposals`: A proposal records its author, time, sources and scope, The accept step refuses an unsourced proposal with a reason, An accepted proposal gets its durable copy, A brain write refuses a secret

### Modified Capabilities

- `project-brain/index`: A reader reads one item entry with its reference URLs
- `mcp-role-server`: The brain domain lists its tools by role
- `roadmap-tool-registry`: The brain read tools join the job role tables
- `agent-instructions`: The project-brain skill names its triggers and its sources

## Impact

- Code: `src/devops_cli/roadmap/brain_index.py`, `src/devops_cli/roadmap/brain_service.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/commands/brain.py`, `src/devops_cli/main.py`, `src/devops_cli/lang/en/help.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/tools.py`, `src/devops_cli/ai/mcp/server.py`, `.gitignore`
- Documents: `.agents/skills/project-brain/SKILL.md`, `.claude/skills/project-brain/SKILL.md`, `.kilocode/skills/project-brain/SKILL.md`, `CONTRIBUTING.md`, `docs/MCP_TOOLS.md`, `docs/CLI_REFERENCE.md`, `docs/commands/brain.md`, `docs/index.md`, `CONTEXT.md`
- Tests: `tests/conftest.py`, `tests/roadmap/test_brain_index.py`, `tests/roadmap/test_brain_service.py`, `tests/roadmap/test_brain_proposals.py`, `tests/commands/test_brain_commands.py`, `tests/ai/mcp/test_mcp_domain_hydration.py`, `tests/ai/mcp/test_mcp_roles.py`, `tests/ai/mcp/test_mcp_http.py`, `tests/ai/mcp/__snapshots__/test_mcp_tool_listing/test_the_tool_listing_matches_the_snapshot.json`, `tests/roadmap/stage/test_stage_run_allowlist.py`, `tests/roadmap/test_roadmap_mcp.py`, `tests/invariants/test_skills.py`

## Feasibility

- The probes place the MCP server module, word for word: "The path `src/devops_cli/ai/mcp/server.py` is a file of the staging commit." A `search_code` call for `def hydrate_tool_domain` gave `src/devops_cli/ai/mcp/server.py:529:def hydrate_tool_domain(domain: str, ctx: Context | None = None) -> dict[str, Any]:`, so the stdio server holds the hydration entry point that the new `brain` domain joins.
- The probes place the role module, word for word: "These files of the commit are candidates: `src/devops_cli/ai/mcp/roles.py`. No commit in the history deleted or renamed it." A `read_file` of lines 40 to 64 gave `src/devops_cli/ai/mcp/roles.py:56:if role == ROLE_OPS:` and `src/devops_cli/ai/mcp/roles.py:64:return [tool for tool in catalogue if tool.name in wanted and _read_only(tool)]`, so the `ops` role holds the whole catalogue and a job role holds a read-only tool only.
- The probes place the Secret template, word for word: "The path `src/devops_cli/k8s/cluster_secrets.py` is a file of the staging commit." `search_code` for the ACL line gave `src/devops_cli/k8s/cluster_secrets.py:83:"user brain on >{brain} ~roadmap:v1:brain-* +@all -@dangerous\n"`, so the writing user `brain` owns the brain keys, and the issue records that the job user `agent` reads them only.
- A `file_symbols` call gave `src/devops_cli/roadmap/brain_index.py:205:def write(self, entry: BrainEntry, related: Related) -> Written | None:` and `src/devops_cli/roadmap/brain_index.py:111:class HeldItem:`, so the index holds its writer and its held item, and it holds no function that reads one entry whole.
- A `file_symbols` call gave `src/devops_cli/roadmap/brain_entries.py:61:class BrainEntry:` and `src/devops_cli/roadmap/brain_entries.py:76:refs: tuple[str, ...]`, which holds the repository URL of each reference of an entry.
- The index gives an item only the five fields that `src/devops_cli/roadmap/brain_index.py:111:class HeldItem:` declares and `src/devops_cli/roadmap/brain_index.py:237:found[number] = held` fills, so the reference URL of an entry is out of reach of a reader, and the change adds the whole-entry read.
- `src/devops_cli/roadmap/brain_index.py:64:_KIND_EVENTS: Final[str] = "brain-events"` is the audit stream that the accept step writes its reason to.
- `src/devops_cli/roadmap/brain_digest.py:179:def digest_index(repo: str, settings: Settings) -> BrainIndex | None:` is the one builder of an index read, and the brain service and the proposal queue reuse its fail-soft rule.
- `src/devops_cli/config/constants.py:262:CONST_MCP_LAZY_DOMAINS: Final[frozenset[str]] = frozenset(` begins the lazy-domain set; a `read_file` of lines 262 to 290 showed its 25 names and none of them is `brain`.
- `src/devops_cli/config/constants.py:306:CONST_MCP_EXPOSURE_TABLE: Final[tuple[tuple[tuple[str, ...], float, bool, bool], ...]] = (` holds one row for each command path, with its timeout, its read-only flag and its JSON flag, so four new rows decide which role holds which brain tool.
- The job tool registry builds each read entry at `src/devops_cli/roadmap/tools.py:70:return ToolEntry(purpose, holders, read_only=True)` and each write entry at `src/devops_cli/roadmap/tools.py:75:return ToolEntry(purpose, holders, read_only=False)`, and the tables of the three job roles are the holders of each entry, so a brain read tool that joins the registry reaches the three job roles.
- `src/devops_cli/ai/mcp/generator.py:615:def generate_mcp_tools(server: FastMCP) -> dict[str, Callable[..., str]]:` registers one tool for each row of the exposure table, and it names the tool from its command path, so the `show` subcommand gives the tool `brain_show`.
- The role counts are fixed in the tests: `tests/ai/mcp/test_mcp_roles.py:51:assert (len(planning), len(implementation), len(review)) == (28, 15, 16)`, `tests/ai/mcp/test_mcp_roles.py:65:assert len(names) == 15`, `tests/ai/mcp/test_mcp_roles.py:162:) == (28, 15, 16)` and `tests/ai/mcp/test_mcp_http.py:51:assert (len(planning), len(implementation), len(review)) == (28, 15, 16)`, so the two read tools make them 30, 17 and 18.
- `tests/ai/mcp/test_mcp_domain_hydration.py:54:def test_a_withheld_domain_appears_once_hydrated() -> None:` is the hydration case that the new brain case sits beside, and `tests/ai/mcp/test_mcp_tool_listing.py:11:async def test_the_tool_listing_matches_the_snapshot(snapshot: SnapshotAssertion) -> None:` fails until the four new tools join the committed snapshot, so one group updates it.
- `src/devops_cli/main.py:46:_COMMAND_SPECS: Final[dict[str, tuple[str, str]]] = {` registers each top-level group with its module and its help text, and the help catalog `src/devops_cli/lang/en/help.py:class RoadmapCommandHelp` gives the text of each group.
- `tests/ai/mcp/test_mcp_exposure_table.py` walks the exposure table and resolves each row to its command, so a brain row with no command fails there; the `brain` command group of group 3 comes before the table rows of group 4.
- `src/devops_cli/roadmap/mcp.py:218:def build_roadmap_mcp_toolset(` is the one job toolset, and `tests/roadmap/test_roadmap_mcp.py:45:build_roadmap_mcp_toolset,` shows that its tests pass an in-process server, so the new case needs no network.
- `src/devops_cli/security/sanitizer.py:468:def mask_secrets(text: str, syntax: Literal["code", "data"] | str = "data") -> str:` is the project's secret detector, so a proposal that it changes is refused with no second pattern list.
- `src/devops_cli/github/repo_ref.py:class RepoRef` builds each key of one repository at `src/devops_cli/github/repo_ref.py:210:kind_part, *ident_part = _key_parts(kind, ident)`, so a key of one repository never matches a read of another.
- `tests/invariants/test_skills.py:11:SKILL_ROOTS = (".claude/skills", ".agents/skills", ".kilocode/skills")` and `tests/invariants/test_skills.py:12:PROJECT_SKILLS = (` make the three copies equal or fail, and `.gitignore:93:!.claude/skills/ask-jev/` is the last un-ignore line that the new one follows.
- `tests/invariants/test_dry_run_class_ratchet.py:122:if cls == "request-plan" and not _command_declares_dry_run(cmd):` refuses a `request-plan` command with no `--dry-run`, and the issue asks a dry run to make no request.
- Each module and class that `feasibility` names carries a line citation of the staged file, as `src/devops_cli/roadmap/brain_index.py:205:def write(self, entry: BrainEntry, related: Related) -> Written | None:`, `src/devops_cli/roadmap/brain_index.py:111:class HeldItem:`, `src/devops_cli/roadmap/brain_entries.py:76:refs: tuple[str, ...]`, `src/devops_cli/lang/en/help.py:class RoadmapCommandHelp` and `src/devops_cli/github/repo_ref.py:210:kind_part, *ident_part = _key_parts(kind, ident)` show.
- Preconditions of the calls: `roadmap_state_tier()` (`src/devops_cli/valkey/cache.py:401:def roadmap_state_tier() -> ValkeyCacheTier | None:`) needs a client of the store `valkey-roadmap`, and a live run needs a network to it; a test installs a fake tier with `install_roadmap_state_tier` (`src/devops_cli/valkey/cache.py:415:def install_roadmap_state_tier(tier: ValkeyCacheTier | None) -> None:`).
- `build_roadmap_mcp_toolset` needs a client of the MCP server, and the new case passes the in-process role server, so it needs no network; `mask_secrets` and the key builder of `src/devops_cli/github/repo_ref.py:class RepoRef` need no checkout, no client and no network.
- `uv run devops ci test` and `uv run devops ci docs` need a checkout of the repository, which the runner Job holds.
- The plan introduces no verify program: each `verify` is `uv run devops ci test <path>` or `uv run devops ci docs`, and the runner image holds `uv`, `devops` and `pytest`. No failure class is new, because a failing test is the class `test`, and no pod setting changes.
- First checks against the real system: `uv run devops ci test tests/roadmap/test_brain_index.py tests/roadmap/test_brain_service.py`, then `uv run devops ci test tests/roadmap/test_brain_proposals.py`, then `uv run devops ci test tests/commands/test_brain_commands.py`, then `uv run devops ci test tests/ai/mcp/test_mcp_domain_hydration.py tests/ai/mcp/test_mcp_roles.py tests/ai/mcp/test_mcp_tool_listing.py`, then `uv run devops ci docs`.
- After the merge, the first live check on a workstation that holds `roadmap.state.url` and the `brain` user runs a brain search of the text token budget with the JSON output, and reads the ranked entries with their sources.
- The dependency issues #4676 and #4668 were not checked on GitHub in this run; the staged tree holds their result, because the index modules exist and `roadmap_state_tier()` gives the shared tier.

## Existing Tool Considered

The alternatives check of the issue records doobidoo/mcp-memory-service (Apache-2.0, maintained) and basicmachines-co/basic-memory (AGPL-3.0, maintained) as partly covering the need: both give agents one shared store over MCP with a CLI, and neither has the Valkey brain index, the two tiers with a local fallback, the proposal queue with its single writer, the repository scope, the secret check or the `brain` command group. The change builds only those missing parts: about 150k tokens to build, 40k tokens a year to keep and fix, and about 4 days of elapsed time. It deletes no internal code.

## Dependencies

- #4676: the brain index of `brain_entries.py`, `brain_index.py` and `brain_sync.py`; this change reads it and adds the read of one entry whole.
- #4668: the shared tiers and the client `roadmap_state_tier` that a brain read and a proposal write use.
- PR #7700 changes `src/devops_cli/config/constants.py`, which this plan adds the `brain` domain and the four tool rows to.
- PR #7709 changes `src/devops_cli/config/constants.py`, which this plan changes in the same file.
- PR #7710 changes `docs/MCP_TOOLS.md` and `src/devops_cli/config/constants.py`, which this plan regenerates and changes.
- PR #7718 changes `src/devops_cli/k8s/cluster_secrets.py`, the file that holds the ACL line this plan cites and changes not.
- PR #7719 changes `docs/MCP_TOOLS.md`, `src/devops_cli/ai/mcp/server.py` and `src/devops_cli/config/constants.py`, which this plan changes.
- PR #7722 changes `src/devops_cli/config/constants.py`, which this plan changes in the same file.
- PR #7725 changes `src/devops_cli/config/constants.py` and `src/devops_cli/k8s/cluster_secrets.py`, which this plan reads.
- PR #7729 changes `src/devops_cli/config/constants.py`, which this plan changes in the same file.
