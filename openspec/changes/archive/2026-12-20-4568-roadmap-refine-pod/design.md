# Design

## Decisions

### The unit is one item, named by its input

The unit of the row `refine` is one Workflow of WorkflowTemplate `roadmap-refine` for one item (ADR 0049, ADR 0052). Its name is `RepoRef.unit_name(ServiceRow.REFINE, <hash of what a person wrote>, <item>)`, so a second create for the same item and body gets 409 and a body edit gives a new name. The hash is `hash_text(text_of_a_person(body))`, which leaves out the blocks of refine and of the alternatives check. A write of either job starts no second unit. The labels are the ones of ADR 0022: the component `roadmap-refine`, the owner, the repository and the item. The Workflow has no owner reference, and its `spec` holds only `workflowTemplateRef` and `arguments` (admission policy `roadmap-service-workflows`).

The row and the scoped refine delete an ended unit of the same name before they create one, as `alternatives_submit.py` does. So a unit that ended runs again when the rules of a round take its item again, and a unit that runs gets 409.

### The Service selects and submits

`plan_refine` held three parts: the read of the tree and the open items, the selection (`_select_round`), and the model round. The change moves the first two into `select_refine_round`, which the row calls. `plan_refine` calls it too, so the selection rules have one code path. The row then writes what the selection owes the items that wait (`_apply_waiting`: the cap records, the wait records and the notice to an outside author), and creates one unit for each item that it took. The row makes no model call.

The row keeps its clone (`needs_clone=True`). The issue says that the change removes the lane clone use of refine. That is not possible for the selection: it reads the file tree of the commit (`tree_files`, which keeps a value that is no path out of the references of a wait, #6444) and the commit times of the cited paths (`GitHubRoadmapStore.path_changed_at` reads them from the clone, spec `refine-clone-commit-times`). A selection with no clone would send one GitHub request for each cited path of each waiting item. So the clone stays for the selection, and the model round and its writes leave the Service. The clone of the pod is blobless: `git clone --filter=blob:none` through `status_clone(repo, blobless=True)`, the same call as a stage unit.

The scoped refine of a comment (`_refine_one`) creates the unit of its item and needs no clone. It does not judge the item: the unit does (see "`--job-item`").

### `--job-item` judges the item again at the start of the pod

`devops roadmap refine --job-item <n>` runs `_select_round` for item `n` alone. It filters the milestone items and the backlog items to `n` before the rules run, so the group of the item (`unrefined_ready`) stays and the pod reads no comment of another item. When the rules take the item, the pod refines it. When they make it wait, the pod writes what the selection owes that item and exits 0. The option `--item` forces a round for the item even when nothing changed, so it cannot do this (`refine_item` of `help.py`). The two options exclude each other.

The pod reads the whole item listing at its start, because it has no volume. That is the cost of a pod of its own, and the intake and alternatives pods pay it too.

The exit codes follow the contract of a step (`docs/roadmap/jobs.md`): 0 when the item is refined or waits, 1 for a typed stop (`RoadmapRefineError` and the other `DevOpsCLIError` classes), and 75 for a coordination key that does not answer (`SharedStateUnavailableError`). Only 75 gets a retry (JB4 of `docs/SERVICE_PATTERNS.md`).

### One container

ADR 0061 asks for the phases `prepare`, `agent` and `publish` for a step whose agent has a shell. `docs/roadmap/jobs.md` adds that a step that gets a tool moves to the three phases. The owner decision of 2026-11-13 on the issue says that the unit uses the template of #5506 after it merges.

The calls of refine have no shell. The investigation agent has tools (`InvestigationTools` of `src/devops_cli/roadmap/refine/refine_investigation.py`): `search_code`, `list_files` and `read_file` over the clone, `search_web`, `fetch_page`, and `research_lookup` and `research_grep` over the research index. The other calls (the proposal, the judge, the deferral plans) are structured completions. So the unit does read untrusted text (a web page, an issue body) next to the App key, and the rule of `jobs.md` asks for the phases.

This change ships one container, because the split is not glue:

- `refine_one_item` interleaves GitHub reads and writes with its model calls. The context reads come first. The proposal follows, and `validate_proposal(store, ...)` reads the store. The investigation runs only when a question stays open. The reads of the blockers of other issues and other repositories name an item that the model output gave. The judge reads pull requests (`session_pull_reads`) and runs only after those reads decide that the item is Ready. `begin_work` writes the check-out before the judge. The `agent` phase must make no GitHub request, so the phases need a new split of the round, a typed file for each hand-over and a store that answers from a snapshot.
- `alternatives_phases.py` has 1,142 lines and `resolve_phases.py` has 800, for flows that are simpler than the 7,850 lines of `refine.py`. The issue gives 90,000 tokens and 4 hours for the whole change. The split alone is about three times that.
- #4573 shipped the pod first and #5506 gave it the phases later, and #7280 did the same for resolve. The shape of the unit is the one of `roadmap-intake` and `roadmap-split`: one container that holds the model key and the App key.
- The exposure does not grow. The Service pod holds the model key, the App key and the same tools today, and it runs the same round in one process. The pod removes the loss of work at a rollout and adds no new reach.
- The agent tools have no write and no shell. `search_code`, `list_files` and `read_file` read the clone through `git` with fixed arguments, and the web tools return text to the model. The pod has no ServiceAccount token, a read-only root, no capability and the perimeter egress.

The cost of this decision is that the unit does not meet the owner decision of 2026-11-13 ("the unit uses the two-container template") and the rule of `jobs.md` for a step with a tool. #10265 asks for the split, and it names the three ways to do it. The pull request stays a draft until a person accepts this order. The decision is also a comment on #4568.

### The pod writes as `RefineWriter` writes

The pod reuses `RefineWriter`: it checks out the item, writes the result when the item is done, and writes one `job=refine` result line with `tokens` and `cost_usd_micros` (`log_job_result`) to stderr (`job_lines_to_stderr`, as the alternatives pod does). The edit checks `_body_unchanged_since_read` and `_whole_body_unchanged_since_read` run in the same code, so a body that changed between the read and the write stops the write, and the next round reads the item again. The token of the pod has the permissions of `ServiceRow.REFINE` (`token_permissions_scope(row_token_permissions(...))`), and the GitHub requests count in the shared request windows (`install_shared_windows`, ADR 0047). The record lock of `lock:record` orders the write of the pod and a write of the Service (#4564). The Valkey user `sweep` holds `~roadmap:v1:lock:record:*` and the limits, hold and halt keys.

### The check-out unit

`RefineWriter.begin_item` writes a check-out with a unit name that `new_unit_name` makes, as the alternatives pod does. `CheckoutJob.REFINE` stays in `_IN_PROCESS_JOBS`: the recovery then holds the check-out of a live unit until its deadline and frees it after, and it frees a check-out that a pod left. Naming the Workflow in the check-out would end that wait earlier. It needs a variable of the pod and a change of the recovery, and the issue does not ask for it.

### No due mark

The stamp `stage_due` went with #4565 (ADR 0049). The change removes what is left: `JobOutcome.set_ready`, `_outcome_of_failure` (it carried `readied_count` of a failed refine to the stamp), `CONST_ROADMAP_STAGE_DUE_STAMP` and the docstrings that name the stamp. The refine pod can not stamp the schedule of the Service, and the stage row finds a Ready item by its label.

### The network

The pod carries `app.kubernetes.io/name: devops-cli-job`, `app.kubernetes.io/component: roadmap-refine`, `valkey-client: "true"` and `browser-client: "true"`. NetworkPolicy `searxng-refine-clients` gives egress to SearXNG in namespace `research` on TCP 8080, as `searxng-alternatives-clients` does. `browser-check-client` gives the browser server on TCP 3000 to the label. The pod gets `DEVOPS_CLI_QDRANT_API_KEY` from Secret `qdrant-research-token` (`optional: true`), as the Service does, so `research_lookup` keeps its stored pages and degrades to a plain fetch when the key is missing (ADR 0066).

## Rejected alternatives

- **Three phases now.** Rejected for this pull request: see "One container". #10265 holds it.
- **A selection with no clone in the Service (`due_jobs`).** The rule that the sweep will use (`src/devops_cli/roadmap/due.py`) reads the record and the listing only. It holds no rule for a wait on a changed path, for the cap on comments or for a blocker of another repository. A row that used it would submit units for items that wait and would never submit the items that wait for a changed file. The sweep (#4574) owns that change.
- **The row submits one unit per item with no selection.** A unit of each open item would start a pod and read the whole listing for nothing.
- **`--item` in the unit.** It refines an item that waits, so a queued unit could spend a model round on it.
- **One Workflow for all selected items.** A long batch would pass the 3,600 s deadline, and a unit is one item (ADR 0049).
- **A name from the item only.** An ended Workflow stays until its TTL ends, so a changed item would get 409.
- **`ttlStrategy.secondsAfterCompletion: 3600`.** `kubectl get workflows` would show no failed unit 7 days after the release, and the count of the issue needs each failed unit.
- **Write the Workflow name into the check-out now.** See "The check-out unit".
- **A Job from the CronJob `devops-cli-runner`.** ADR 0052 moves each job to a WorkflowTemplate, so the Job path would be built twice.
