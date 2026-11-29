# Design

## Decisions

- **One brain service module holds the ranked search, the read of one entry, the proposal queue and the repository scope, and the CLI, the MCP domain and the job toolsets bind to it.**: The tier fallback, the rank and the scope rule live in one place, and `src/devops_cli/roadmap/brain_digest.py:179:def digest_index(repo: str, settings: Settings) -> BrainIndex | None:` stays the one builder of an index read.
- **The `ops` role holds the four brain tools, and each job role holds `brain_search` and `brain_show` only.**: `src/devops_cli/ai/mcp/roles.py:56:if role == ROLE_OPS:` returns the whole catalogue, and `src/devops_cli/ai/mcp/roles.py:64:return [tool for tool in catalogue if tool.name in wanted and _read_only(tool)]` keeps a writing tool out of every job role.
- **An add or an update writes a pending proposal, and the accept step of the brain upkeep is its only decider.**: ADR 0023 gives the brain one writer, and the step writes its reason to `brain-events` (`src/devops_cli/roadmap/brain_index.py:64:_KIND_EVENTS: Final[str] = "brain-events"`).
- **The proposal and insight keys sit under the brain keys of the repository, so the `brain` user writes them and the `agent` user of a job pod reads only.**: `src/devops_cli/k8s/cluster_secrets.py:83:"user brain on >{brain} ~roadmap:v1:brain-* +@all -@dangerous\n"` gives the writing user its key pattern, and a job pod sends `agent`.
- **A brain write refuses a title or a body that `mask_secrets` changes, and writes no key.**: `src/devops_cli/security/sanitizer.py:468:def mask_secrets(text: str, syntax: Literal["code", "data"] | str = "data") -> str:` is the maintained detector, and a second pattern list would drift from it.
- **The MCP tool names come from the command paths, so the `show` subcommand gives `brain_show`.**: `src/devops_cli/ai/mcp/generator.py:615:def generate_mcp_tools(server: FastMCP) -> dict[str, Callable[..., str]]:` registers one tool for each exposure-table row and names it from its command path.
- **Each brain command carries `@dry_run_class("request-plan")` and `--dry-run`, and a dry run prints the request that it would send.**: `tests/invariants/test_dry_run_class_ratchet.py:122:if cls == "request-plan" and not _command_declares_dry_run(cmd):` refuses a `request-plan` command with no `--dry-run`, and the issue asks a dry run to make no request.
- **The stage planner and the implement Coder read the brain through the job MCP toolset and write through no tool of their own.**: `src/devops_cli/roadmap/mcp.py:218:def build_roadmap_mcp_toolset(` already builds the one job toolset, and the pod of a job sends `agent`, which reads only.
- **The daily evaluate run of #4687 calls `accept_proposals` of this change.**: The step lives here with its test, so the open #4687 adds no second decider and the brain keeps one writer.

## Rejected alternatives

- **Separate search and read logic in the CLI, the MCP server and each toolset.**: `src/devops_cli/roadmap/brain_digest.py:179:def digest_index(repo: str, settings: Settings) -> BrainIndex | None:` is the one builder of an index read, and three copies of the fallback would repeat its fail-soft rule.
- **Give all four brain tools to every MCP role.**: `src/devops_cli/ai/mcp/roles.py:64:return [tool for tool in catalogue if tool.name in wanted and _read_only(tool)]` drops a writing tool from every job role, and a job table that names it raises `ValueError`.
- **Let a job pod write a proposal with its own `agent` user.**: `src/devops_cli/k8s/cluster_secrets.py:83:"user brain on >{brain} ~roadmap:v1:brain-* +@all -@dangerous\n"` gives the key pattern to `brain`, and the issue records that `agent` reads only.
- **Write the brain index directly from a proposal, with no accept step.**: `src/devops_cli/roadmap/brain_index.py:205:def write(self, entry: BrainEntry, related: Related) -> Written | None:` holds the newer-check rule, and a second writer would lose it and the audit reason.
- **Keep a local copy of the whole brain index for the fallback.**: `src/devops_cli/roadmap/brain_digest.py:179:def digest_index(repo: str, settings: Settings) -> BrainIndex | None:` gives an empty index rather than a second copy, and the index reads from `valkey-roadmap` only.
- **Make a brain command fail when the shared tier does not answer.**: `src/devops_cli/roadmap/brain_digest.py:179:def digest_index(repo: str, settings: Settings) -> BrainIndex | None:` shows the project's read fails soft, and the issue asks for a stated fallback.
- **Hand-write a `brain_read` tool beside the generated tools.**: `src/devops_cli/ai/mcp/generator.py:615:def generate_mcp_tools(server: FastMCP) -> dict[str, Callable[..., str]]:` already derives one name from each command path, so a second name would give two tools for one command.
- **Adopt basic-memory or mcp-memory-service as the brain service.**: The alternatives check of the issue records 6 lacks for both, among them the Valkey index, the two tiers with a local fallback and the repository scope; 0 of the 3 surfaces of this change exist in either.

## Security

A brain write carries agent text across the trust boundary of the shared store `valkey-roadmap`, so a person must confirm that only the `brain` user writes and that each job pod keeps the `agent` user, which reads only. The write refuses any title or body that `mask_secrets` changes, and `test_propose_entry_refuses_a_secret_and_writes_no_key` in `tests/roadmap/test_brain_proposals.py` fails if that rule breaks.
