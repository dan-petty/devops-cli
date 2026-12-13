# Proposal: #9643

## Why

#9643 records the hosted shared project brain that agents keep. Tracker #4624 holds the items that build it.

On 2026-12-13 the owner made three decisions:

- "Brain should live in hosted k8s data/storage services. Brain should be built, used, improved, and maintained by agents. It should be shared by local agents and agentic services and jobs. Update adrs and designs as needed to create a comprehensive implementation."
- "once the brain is integrated, I do want to add functionality for agents to add local memories and insights to the brain"
- "apply best practices and recommended solutions to open questions, iterating on possibilities until arriving at a comprehensive solution"

ADR 0023 is the record of the brain. It cannot hold these decisions:

- **A workstation has the local tier only.** ADR 0023 says so in its tier table (`docs/adr/0023-...md:48`). `src/devops_cli/roadmap/brain_service.py:15-19` says the same: "A process that names no `roadmap.state.url`, as on a workstation, has no shared tier and reads the local tier alone." The owner wants local agents to share the brain.
- **GitHub holds the durable copy.** ADR 0023 section 3 keeps one hidden block for each insight in the run comments of a tracker issue (`docs/adr/0023-...md:61,67`). ADR 0047 dropped the hidden blocks and made `valkey-roadmap` with AOF, a k8up backup and a tested restore the durable home (`docs/adr/0047-...md:19`). The owner wants the brain in hosted cluster stores.
- **No step accepts a proposal.** `accept_proposals` (`src/devops_cli/roadmap/brain_proposals.py:367`) has no production caller. `git grep -n accept_proposals -- src` gives only its definition, its docstring line 21 and its `__all__` line 392. #9640 holds this defect.
- **Each brain key expires.** `CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS` is `3_888_000` seconds, 45 days (`src/devops_cli/config/constants.py:3052`). No entry outlives that TTL.
- **The daily run does no work.** `DEFAULT_ROADMAP_BRAIN_MODE` is `plan` (`src/devops_cli/config/defaults.py:1189`). In plan, `run_daily` returns before its first step and records the result `ok` (`src/devops_cli/roadmap/brain_upkeep.py:732-735`).
- **ADR 0023 has 3 amendments.** Its front matter holds `amended-by: ["0025", "0047", "0048"]`. `docs/adr/README.md:75` says that the next change of such a record supersedes it.

So this change supersedes ADR 0023 with two records, and it plans the slices that build the hosted brain.

## What Changes

- **Two new records supersede ADR 0023.** ADR 0071, "The check reads a brain digest through two cache tiers", keeps each rule and each rejected option of ADR 0023 that stays in force. ADR 0072, "Agents keep a hosted shared project brain in valkey-roadmap" (`kind: tool`), records the hosted brain and amends ADR 0025 section 2. Both records start with `status: proposed`. The last step of the pull request sets each to `accepted` with its `body-hash`.
- **Status keys of the old records.** ADR 0023 gets `status: superseded`, `superseded-by: ["0071", "0072"]` and two `Status History` lines. ADR 0025 gets `0072` in `amended-by` and one `Status History` line. ADR 0047 does not change. design.md decision 15 records why, and it states that the next change of ADR 0047 supersedes it.
- **Citations move.** The helpers of `tests/invariants/test_adr_superseded_citations.py` find 60 citations of ADR 0023 in 36 files. Each moves to ADR 0071 or ADR 0072, by the map of design.md decision 15. The 5 living specs that cite ADR 0023 move the same way.
- **Documents.** The documents that state the old brain become true: `docs/SERVICE_PATTERNS.md` (ST1, ST2, ST3 and ST5), `ARCHITECTURE.md`, `CONTEXT.md`, the project-brain skill, `docs/ROADMAP_WORKFLOW.md`, `k8s/README.md`, `docs/CLUSTER.md`, `docs/adr/README.md:106` and the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`. design.md decision 16 lists each line.
- **A test of the options.** A test checks that `rejects()` gives False on each new record for each tool in use that it names. The tools are those that a chosen option names, and those that the reason of a rejected option names (`MCP server`, Open WebUI, Argo CD and Grafana in ADR 0072).
- **GitHub steps before the merge.** An agent files the 16 devops-cli slices in topological order with `--source` the URL of tracker #4624, then LT under tracker #4679 and the 4 homelab slices. It adds #9643 to the Dependencies sections of #9640, #4693, #6599 and #7389, with one scope comment each. #9640 also waits for #9691, and #4693 also waits for #9640, #9701, #9692 and #9693. It sets `type/epic` on #4624, adds a section with the ordered slices and their blockers, and adds S24 and S3b to its section "Conditional items (not filed)". Then it replaces the placeholders with issue numbers (design.md decision 19). No item gets a claim at filing, and no follow-up issue holds later steps: a claim ends after `CONST_ROADMAP_INBOX_CLAIM_DAYS` idle days. So the Dependencies sections, the release premise checks of the homelab slices, the `Pending an agent:` bullets of tasks.md and the conditional items of #4624 hold each step that waits. The inbox lists a bullet for 30 days only, so the weekly routine of #9688 reads the conditional items of #4624 and files S24 and S3b when their conditions hold.

This change has no spec delta, and `.openspec.yaml` sets `skip_specs: true`. It changes records, citations in comments and documents, and no behavior that a consumer observes. Each slice carries the delta of its own capability (design.md decision 18).

The change fits one pull request. The pull request title is `refactor(roadmap): ...`, because the change edits comments under `src/`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The citation lines of 5 living specs change. No requirement changes.

## Impact

- `docs/adr/0071-the-check-reads-a-brain-digest-through-two-cache-tiers.md` and `docs/adr/0072-agents-keep-a-hosted-shared-project-brain-in-valkey-roadmap.md` (new).
- `docs/adr/0023-the-project-brain-is-a-derived-index-in-two-cache-tiers-and-two-scheduled-runs-keep-it.md` and `docs/adr/0025-generated-documents-stay-in-git-and-the-project-brain-cites-them.md` (front matter and `Status History` only).
- `docs/adr/README.md`: line 106 and the generated index.
- The 36 files of the citation helpers, in `src/`, `tests/`, `docs/`, `k8s/devops/`, `.agents/skills/` and the root documents. In `src/`, only comments, docstrings and one setting description (a citation only) change.
- `openspec/specs/project-brain/digest/spec.md`, `openspec/specs/project-brain/index/spec.md`, `openspec/specs/project-brain/shared-cache/spec.md`, `openspec/specs/project-brain/upkeep/spec.md` and `openspec/specs/roadmap-state/client/spec.md` (citation lines only).
- `docs/SERVICE_PATTERNS.md`, `ARCHITECTURE.md`, `CONTEXT.md`, `.agents/skills/project-brain/SKILL.md` and its generated copies, `docs/ROADMAP_WORKFLOW.md`, `k8s/README.md`, `docs/CLUSTER.md`.
- `src/devops_cli/config/constants.py`: the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`.
- `tests/roadmap/test_roadmap_adr.py`: the `rejects()` test of the new records.
- GitHub: the 21 new slice issues (16 in devops-cli, LT under #4679, and 4 in dan-petty/homelab), the body and label of #4624, and the Dependencies sections and scope comments of #9640, #4693, #6599 and #7389. After the merge: scope comments on #9636, #5496, #4972 and #4679, `- #5496` in the Dependencies of #4972, and the return of #4693.

## Feasibility

This run checked each premise on HEAD `4d3500cd9` of `origin/main` on 2026-12-13, unless an item says otherwise. Each `path:line` gives the line in the merged tree.

- **Three amendments.** `git show HEAD:docs/adr/0023-...md | sed -n 7p` gives `amended-by: ["0025", "0047", "0048"]`. `docs/adr/README.md:75` gives "After the third amendment of a record, the next change supersedes the record."
- **Workstation tier.** `docs/adr/0023-...md:48` gives "A workstation has the local tier only." `src/devops_cli/roadmap/brain_service.py:15-19` gives the same rule.
- **Durable copy.** `docs/adr/0023-...md:61` gives "Valkey never holds the only copy of a decision (ADR 0021 rule 1)." `docs/adr/0047-...md:19` gives the owner choice of 2026-11-12: Valkey AOF, a k8up backup and one tested restore, with no hidden blocks.
- **No accept caller.** `git grep -n accept_proposals -- src` gives `brain_proposals.py:21`, `:367` and `:392`, and no call.
- **TTL.** `src/devops_cli/config/constants.py:3052` gives `CONST_ROADMAP_BRAIN_INDEX_TTL_SECONDS: Final[int] = 3_888_000`.
- **Plan returns early.** `src/devops_cli/config/defaults.py:1189` gives `DEFAULT_ROADMAP_BRAIN_MODE: RowMode = "plan"`. `src/devops_cli/roadmap/brain_upkeep.py:732-735` returns `BrainRunResult(task="daily", mode=active_mode, result=res_name)` with `res_name` `ok` before the `steps` tuple at line 737.
- **Citation count.** A script that calls `_paths()` and `_cited()` of `tests/invariants/test_adr_superseded_citations.py` with the set `{23}` gives "60 citations in 36 files". `grep -rlE "ADR[ -]?0*23\b" openspec/specs` gives 5 files.
- **Record numbers.** `ls docs/adr` ends at `0069`. Change 9355 plans `docs/adr/0070-retry-a-truncated-reply-after-a-read-back.md` (`openspec/changes/9355-retry-a-safe-write-after-a/tasks.md`, task 4.1). So the new records are ADR 0071 and ADR 0072.
- **Token budget.** `_in_force_repo_adrs()` of `tests/roadmap/test_roadmap_adr.py` over the records of HEAD gives 44 records in force and 10,777 tokens, with ADR 0069 newest at 143 tokens. The cap is 12,200 tokens (`CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`, `constants.py:4025`). On 2026-12-13, the records measured 254 and 330 entry tokens (976 and 1,000 body words), so the total after the change is 11,058 tokens, a margin of 1,142 tokens. While the records are proposed, 43 records are in force with 10,474 tokens. The pull request measures the final records again and writes the result in its body.
- **ADR 0047 stays.** `docs/adr/README.md:76` gives "When the body of a record contradicts the code, the next change supersedes the record." `docs/adr/0047-...md:94` records that "no brain task is due by `due_jobs`". Its rule 5 (`:56`) and rule 7 (`:58`) allow one owner and additive records.
- **Deferred options.** `docs/adr/README.md:106` says that a `deferred` option refuses its tool. `rejects()` at `src/devops_cli/roadmap/adr.py:599-609` returns `any(not _says_deferred(option) for option in named)`, so a deferred option refuses nothing.
- **Row modes.** `docs/adr/0048-...md:46-48` gives one mode for each row in `roadmap.<row>.mode` and "The merge of a person sets the mode." `override_config_path()` (`src/devops_cli/config/settings.py:3359`) reads the override file with no key check. On homelab `main` (read through `devops gh api` on 2026-12-13), `k8s/argocd/apps/devops.yaml` sets only `service.*`, `store.*` and `tf.*` in the override, and no `roadmap.*` key.
- **Batch gauges.** `docs/TELEMETRY.md:12-17` says that a command flushes at exit and each 60 s while it runs. `k8s/devops/monitoring/prometheus-rules-values.yaml:1163-1166` gives BrainTaskLate on the bare gauge with `for: 10m`.
- **Privacy tools.** `scan_injection_text` is at `src/devops_cli/security/prompt_injection.py:241`, and `src/devops_cli/ai/research/store.py:101` calls it. `grep -niE entropy src/devops_cli/security/sanitizer.py` gives 0 lines, and `pyproject.toml` names no `detect-secrets`. `.gitleaks.toml` sets `useDefault = true` and the rules `local-network-name`, `local-network-name-python` and `device-path`. `gitleaks version` gives `8.30.1`.
- **Store users.** `src/devops_cli/k8s/cluster_secrets.py:94-107` gives `brain ~roadmap:v1:brain-*`, `agent %R~roadmap:v1:brain-*`, `router ~roadmap:v1:brain-*` and `sweep %R~roadmap:v1:brain-*`. Line 66 turns the user `default` of `valkey-devops` off. Six WorkflowTemplates send `DEVOPS_CLI_ROADMAP_STATE_USER` `agent`: grade-check, project-review, roadmap-docs, roadmap-resolve, roadmap-split and roadmap-usage-errors.
- **Schedules.** `k8s/devops/configmap-roadmap-limits.yaml:13` gives `steward: "1"`. The CronWorkflows give `30 2 * * *` (brain-daily), `15 */4 * * *` (resolve), `30 */6 * * *` (split) and `30 5 * * *` (usage-errors).
- **Kilo and worktrees.** `src/devops_cli/roadmap/stage/stage_engine_kilo.py:85-88` sets the four XDG folders of a stage Job. `.gitignore:74` gives `.data/*`.
- **Endpoint.** `SECURITY.md:66` gives "No roadmap client holds the token now" (#6518), but that line covers only the roadmap clients. `docs/CLUSTER.md:347` gives "The client that uses the server is the planning-role connection of Open WebUI." Homelab `k8s/llm/values-open-webui.yaml:94-117` sets `TOOL_SERVER_CONNECTIONS` to `/planning/mcp`, and `k8s/llm/store.yaml:50-94` copies the token of `mcp-server` (`DEVOPS_CLI_MCP_TOKEN`) into namespace `llm` for Open WebUI (homelab clone `dc98f40`). The pod of `mcp-server` mounts a ServiceAccount token and holds Argo CD and Grafana tokens (`k8s/devops/mcp-server/deployment.yaml:41` and `:92-102`), and `commands/mcp.py:101-104` serves only `JOB_ROLES`. So the role `brain` runs in its own Deployment `brain-mcp` with its own token `roadmap.brain.token` and only brain credentials, and `mcp-server` does not change (design.md decision 6). The resource budget is one new Deployment: +100m CPU and +256Mi memory requested (design.md decision 12). `SECURITY.md:73` gives "at most 20 items in one run".
- **Claims and trackers.** `docs/ROADMAP_WORKFLOW.md:115` gives the `recover` row: it releases an `owner/agent` claim after `CONST_ROADMAP_INBOX_CLAIM_DAYS` days with no open pull request, no running Job and no newer branch commit. Stage leaves out a tracker (`src/devops_cli/roadmap/stage/stage_left_out.py:28`, `TRACKER = "tracker"`). On 2026-12-13, `devops gh issue view 4624` gave the section "Conditional items (not filed)" in its body. So no follow-up issue and no claim at filing (design.md decision 19).
- **Inbox and grades.** `src/devops_cli/roadmap/inbox.py:605-606` lists a `Pending an agent:` bullet only from a plan archived in the last 30 days (`CONST_ROADMAP_AGENT_RETENTION_DAYS`). `inbox.py:649-650` hides each bullet of the plan after the first result comment on its issue. `git grep -n -i 'Conditional items' -- src docs` gives 0 lines. `docs/commands/roadmap.md:616` gives `--window` `choice (6h|24h|7d)` for `devops roadmap eval grades`, so one read shows about 7 runs of brain-daily. So the weekly routine of #9688 sums the weekly counts and files S24 and S3b (design.md decision 19).
- **Backups.** Homelab `k8s/object-store/writers.yaml` on `main` gives `s3:*` on `backups-devops` (lines 398-401). `k8s/devops/networkpolicy.yaml:116-123` gives no Job pod a path to the object store.
- **Code that slices delete.** `git grep -nE 'merge_ask_fn=|quality_ask_fn=' -- src` gives 0 lines. `git grep -n XADD -- src/devops_cli/roadmap` gives 4 brain-events sites: `brain_audit.py:183,230`, `brain_index.py:445` and `brain_proposals.py:344`.
- **Tracker comment.** `src/devops_cli/roadmap/project_review/publish.py:281` (`_find_tracker_issue`) and `:310` (`_upsert_tracker_comment`) look for an open `type/epic` issue with `<!-- devops-roadmap-brain-tracker -->`. `devops gh issue list --label type/epic --state open` gives 3 issues, and 0 hold the marker.
- **Issues.** On 2026-12-13, `devops gh issue view` gave: #9643 with `type/refactor` and a `refactor(roadmap)` title; #9640 with no `owner/` label and `None.` under its `### Dependencies` heading; #4624 with `type/feature`; #4679 with a decision 7 that puts the weekly review comment on the brain tracker issue; #4693 with `status/ready`, a plan that keeps the key `roadmap:v1:brain-insights:<owner>/<name>` and a tracker body view, and only #6596 and #4699 under its `### Dependencies` heading, both closed; #4972 with only #4968 under that heading. The change of #9153 is in `openspec/changes/archive/2026-12-13-9153-give-5-product-metrics-a-series`.
- **Lead time.** `src/devops_cli/roadmap/project_review/catalog.yaml:93` holds `listing.lead_time_median` in the listing facts of lines 56-110. `get_item_age_metrics` is at `src/devops_cli/github/metrics.py:739-827`.
- **Valkey version.** `k8s/devops/valkey-roadmap/kustomization.yaml:22` names the infra base `v0.39.5` at `4d3500cd9` and `v0.39.6` on `origin/main`. Both tags pin `docker.io/valkey/valkey` `9.2.2-alpine` (`devops gh api repos/dan-petty/infra/contents/k8s/bases/valkey/kustomization.yaml?ref=<tag>`, line 16). After the rebase, the pull request reads the tag again. `HSETEX` exists since Valkey 9.0.0 (valkey.io). S9 checks the version of the live pod.

## Existing Tool Considered

The design uses these open tools and project modules. design.md decision 17 gives the build cost of each part.

- **FastMCP 4.2.5** (`uv.lock`): the server, `TokenVerifier` and `Client`.
- **Valkey 9.2**: hashes, hash field expiry, `MEMORY USAGE`, ACL users and RDB snapshots. **`limits[valkey]` 5.8.0** (`pyproject.toml:97`) gives the rate caps.
- **`ai/lexical.py` `bm25_scores`** ranks entries. **`EmbeddingsEngine`** and numpy 2.5.5 embed entries at run time.
- **k8up, restic and a Kubernetes CronJob** run the restore test and the restore job.
- **Privacy:** the sanitizer, `scan_injection_text`, gitleaks 8.30.1 and its TOML rules.
- **Review and grades:** the `refine.judge` pattern, `job_result.py`, `devops roadmap eval grades` and the grade report.
- **Evals:** pytrec_eval (`pytrec-eval-terrier==0.5.11`, #5496).
- **Hooks:** the native SessionStart hooks of Claude Code and Antigravity, and the `instructions` list of Kilo.

The design rejects these candidates (design.md, Rejected alternatives):

- mem0, cognee, letta, Graphiti, LightRAG, Apache AGE and Hindsight as a memory layer.
- Langfuse, Phoenix, MLflow, DevLake and Backstage as an eval or catalog platform.
- CloudNativePG with pgvector as the brain store (deferred).
- detect-secrets for the entropy rule.
- hishel as the cache of GitHub answers (kept from ADR 0023).
- Open Memory Protocol as a full adoption (the design takes its field names only), and GEPA.

No open tool exports Claude Code or Kilo memory to a shared store, so the design builds two adapters. ACE is a method, not a library. The build cost of all new slices is about 24 to 29 M tokens and 20 to 26 agent-days (an estimate). This change costs about 1.5 M tokens and 1 agent-day.

This change deletes no internal code. The slices delete code (design.md decision 14):

- **#9689:** `_ensure_tracker_issue`, `tracker_comment_insights`, the `BRAIN_UNDURABLE_ENTRIES` gauge with its alert and panel, `CONST_ROADMAP_BRAIN_TRACKER_MARKER` and its readers, `_find_tracker_issue` and `_upsert_tracker_comment` of `project_review/publish.py`, `_correct_stale_blocks`, the signals stub, `_merge_tools_by_canonical_id`, two unused cap defaults, the 4 `brain-events` XADD sites, and the decision points `brain.merge_same_need` and `brain.entry_quality`.
- **#9691:** the 45-day EXPIRE on accepted entries, the `created_at` term of `_proposal_id`, `getpass.getuser()` as the author, `_delete_stale_keys` and `_merge_insights_by_jaccard`.
- **#9640 (S10):** the result `ok` in plan.
- **#9693:** nothing. It adds the Deployment `brain-mcp`. `mcp-server`, its job roles, their ClusterRole, tokens and Secrets stay for the planning-role connection of Open WebUI.
- **#9694:** the workstation docstring of `brain_service.py:15-19` and the `brain_index_for` path that gives None on a workstation.
