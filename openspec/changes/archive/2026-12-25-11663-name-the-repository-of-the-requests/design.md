# Design

## Context

See `proposal.md` - Why. The pieces the approach builds on:

- The helper `request_scope` in `src/devops_cli/github/request_scope.py` sets the `repo` and `row` labels of `devops_cli_github_requests_total` for the thread that enters it, keeps an unnamed value of an enclosing scope, and names `other` when no enclosing scope names the value.
- The model to follow is `src/devops_cli/commands/roadmap_step_docs_audit.py:62-77`: the command resolves `--repo` with `_repository`, wraps its work in `with (repo_scope(target), request_scope(repo=target, row="docs_audit"), ...)`, and names its row in the underscore spelling of the step (`docs_audit`, `grade_check`, `usage_errors`, `outcome_fit`, `pages_health`).
- The ast-grep rule `.ast-grep/rules/github-request-scope-row.yml` refuses a `request_scope` call in `src/` that names no `row`; `.ast-grep/rule-tests/github-request-scope-row-test.yml:12-18` holds `with request_scope(repo=self.repo):` as invalid.
- `src/devops_cli/roadmap/run.py:2029` enters `request_scope(row=row.name)` around each due row of a target, so a row entered under a repository scope inherits the repository and names its own row.
- The rows of the Service no longer run in its worker (#11126 is merged in the checkout): `run_due_jobs` is called by `src/devops_cli/commands/roadmap_jobs.py` only, from `_sweep_repository` and from `devops roadmap run`. No code under `src/devops_cli/server/` calls `request_scope`, so the Service names neither value today.
- `tests/github/test_github_api_metrics.py` reads the counter with `otlp.points(GITHUB_REQUESTS_TOTAL.name)` and asserts the `repo` and `row` labels; `tests/commands/test_roadmap_job_repo_scope.py` runs the row commands with a fake GitHub and a fake gateway.

## Goals / Non-Goals

**Goals:**

- Every pod command that the rows of the roadmap run names its repository and its row in `devops_cli_github_requests_total`.
- One guard test that fails when a pod template in `k8s/devops/` starts a `devops` command that no scope wraps, so a new row pod cannot drop the labels again.
- `docs/CLUSTER.md` states which requests count as `other`.

**Non-Goals:**

- `devops roadmap metrics` (#11645, open) corrects the command that reads the counter, not the scopes.
- No scope for the pod commands outside this issue: `devops serve`, `devops mcp serve`, `devops roadmap brain daily`, `devops roadmap brain weekly`, `devops roadmap brain purge`, `devops roadmap eval funnel`, `devops repos clone`, `devops research sweep`, `devops ai spend reconcile-openrouter`, `devops config get service.repos`, `devops infra drift`, `devops tf drift-stacks`, `devops k8s browser-check` and `devops k8s valkey-roadmap-check`.
- No rename of the row spellings that already exist (`docs-audit` in `ServiceRow` against `docs_audit` in the step command), and no change to the metric's labels.
- No scope inside `src/devops_cli/server/`: the Service's own reads are outside this issue.

## The census of pod commands

The probe of the plan run walks each YAML under `k8s/devops/`, takes the container of every pod template whose `command` is `devops` after a leading `tini -s --`, or whose image is `ghcr.io/dan-petty/devops-cli/...` and which has no `command` and no shell script in `args`, and drops the words from the first option on. A word holding `{{workflow.parameters.job}}` is expanded to the values the manifests give the parameter: `docs-audit` from `k8s/devops/cronworkflow-roadmap-docs-audit.yaml` and `pages-health` from the default of `k8s/devops/workflowtemplate-roadmap-docs.yaml`. The probe:

```
python3 - <<'PY'
import glob, yaml
docs = {}
for f in sorted(glob.glob("k8s/devops/**/*.yaml", recursive=True)):
    try:
        docs[f] = yaml.safe_load(open(f))
    except Exception:
        continue
tplparams, tname_of_file = {}, {}
for f, d in docs.items():
    if isinstance(d, dict) and d.get("kind") == "WorkflowTemplate":
        tname_of_file[f] = d["metadata"]["name"]
        for p in (d["spec"].get("arguments") or {}).get("parameters") or []:
            if "value" in p:
                tplparams.setdefault(d["metadata"]["name"], {}).setdefault(p["name"], set()).add(str(p["value"]))
for f, d in docs.items():
    if isinstance(d, dict) and d.get("kind") == "CronWorkflow":
        ref = d["spec"]["workflowSpec"].get("workflowTemplateRef", {}).get("name")
        for p in ((d["spec"]["workflowSpec"].get("arguments") or {}).get("parameters") or []):
            if ref and "value" in p:
                tplparams.setdefault(ref, {}).setdefault(p["name"], set()).add(str(p["value"]))
seen = {}
def container(c, f):
    cmd, args, img = c.get("command"), c.get("args"), str(c.get("image", ""))
    if args == ["--version"]:
        return
    toks = None
    if isinstance(cmd, list) and cmd:
        cc = list(cmd)
        while cc and cc[0] == "tini":
            cc = cc[3:]
        if cc and cc[0] == "devops":
            toks = cc[1:] + [str(x) for x in (args or [])]
    elif cmd is None and isinstance(args, list) and "ghcr.io/dan-petty/devops-cli/" in img and not any("\n" in str(a) for a in args):
        toks = [str(x) for x in args]
    if not toks:
        return
    head = []
    for t in toks:
        if t.startswith("-"):
            break
        head.append(t)
    if not head:
        return
    if "{{" in head[-1]:
        name = head[-1].strip("{}").replace("workflow.parameters.", "")
        for v in tplparams.get(tname_of_file.get(f), {}).get(name, set()):
            seen.setdefault(" ".join(head[:-1] + [v]), set()).add(f)
        return
    seen.setdefault(" ".join(head), set()).add(f)
def walk(o, f):
    if isinstance(o, dict):
        if "image" in o or ("args" in o and "command" in o):
            container(o, f)
        for v in o.values():
            walk(v, f)
    elif isinstance(o, list):
        for v in o:
            walk(v, f)
for f, d in docs.items():
    for x in (d if isinstance(d, list) else [d]):
        walk(x, f)
for s in sorted(seen):
    print(s)
print("distinct", len(seen))
PY
```

The output is 33 commands (the probe prints `distinct 33`). This is the set that the guard walks; the issue names the row pods, and the set is the pod templates, not the examples of the issue.

Each member is decided:

**18 commands reach `request_scope(repo=..., row=...)` after this change** - the guard checks each with the AST walk below:

| Command | Row | State |
| :--- | :--- | :--- |
| `ai rag ingest` | `rag_ingest` | added by this change |
| `roadmap implement` | `implement` | added |
| `roadmap resolve` | `resolve` | added |
| `roadmap split` | `split` | added |
| `roadmap sweep` | `sweep` | added |
| `roadmap review due` | `project_review` | added |
| `repos onboard` | `onboard` | added |
| `roadmap refine`, `roadmap alternatives`, `roadmap stage` | own row | already |
| `roadmap step docs-audit`, `pages-health`, `grade-check`, `incident`, `intake`, `outcome-fit`, `task`, `usage-errors` | own row | already |

**15 commands are allowlisted in the guard's table with a reason**:

| Command | Reason |
| :--- | :--- |
| `roadmap metrics` | outside this issue: #11645, open, corrects it |
| `roadmap brain daily` | outside this issue: a CronWorkflow job of the brain, not a row pod |
| `roadmap brain weekly` | sends no GitHub request: it reads the signals of the brain and files no proposal |
| `roadmap brain purge` | sends no GitHub request: it drops entries of the brain store |
| `roadmap eval funnel` | outside this issue: `src/devops_cli/roadmap/job_funnel.py:1211` reads the issue listing, and the command is no row pod |
| `repos clone` | sends no counted GitHub request (`src/devops_cli/commands/repos.py:259` clones with git) |
| `research sweep` | outside this issue: the CronJob `research-sweep` runs it |
| `ai spend reconcile-openrouter` | sends no counted GitHub request: it calls the OpenRouter API |
| `config get service.repos` | sends no GitHub request: it reads the settings |
| `infra drift` | outside this issue: the WorkflowTemplate `infra-drift` runs it, and it writes the drift issue |
| `tf drift-stacks` | sends no GitHub request: it reads the settings |
| `k8s browser-check`, `k8s valkey-roadmap-check` | send no GitHub request: they read the cluster and Valkey |
| `mcp serve` | the MCP server of a person's session, not a row pod |
| `serve` | the Service deployment, not a row pod |

## Decisions

### 1. Enter the scope in the command, around the work of one repository

Each command enters `request_scope(repo=target, row="<row>")` in its own body, around the work of each repository, as `roadmap_step_docs_audit.py:77` does:

| File | Seam | Scope |
| :--- | :--- | :--- |
| `src/devops_cli/commands/roadmap_jobs.py:1644` `_sweep_repository` | the whole body after `target` is known, including `_check_orphans` and `run_sweep_for_repo` | `repo=target, row="sweep"` |
| `src/devops_cli/commands/roadmap_jobs.py:1181` `_implement_job` and `:1269` `_implement_phase` | beside the existing `repo_scope(target)` (`:1252`, `:1293`) | `repo=target, row="implement"` |
| `src/devops_cli/commands/roadmap_jobs.py:677` `resolve_cmd` | around `_run_resolve_phase`, and in `_run_resolve_inline` (`:593`) around the pass of each target of the loop at `:625` | `repo=target, row="resolve"` |
| `src/devops_cli/roadmap/resolve_phases.py` `prepare_resolve`, `_apply_capped_proposals` and `publish_resolve` | around the work of each repository, because the pods of the phases name no `--repo` | `repo=<repository>, row="resolve"` |
| `src/devops_cli/commands/roadmap_jobs.py:787` `split_cmd` | around the pass of each target of its loop | `repo=target, row="split"` |
| `src/devops_cli/commands/roadmap_step_review.py:142` `_run` | beside the `repo_scope(target)` of `_run` (`:142`), around the call of `_run_in_scope` (`:143`) | `repo=target, row="review"` |
| `src/devops_cli/commands/roadmap_step_fix_checks.py:129` `_run` | beside `repo_scope(target)` | `repo=target, row="fix_checks"` |
| `src/devops_cli/commands/roadmap_step_fix_conflict.py:115` `_run` | beside `repo_scope(target)` | `repo=target, row="fix_conflict"` |
| `src/devops_cli/commands/roadmap_step_infra_plan.py:70` `_run_with_result_line` | around the call of `_run` (`:94`), which has no repository scope today | `repo=target, row="infra_plan"` |
| `src/devops_cli/commands/roadmap_step_infra_apply.py` `infra_apply_cmd` | around the run with no phase and around `_run_phase` | `repo=repo, row="infra_apply"` |
| `src/devops_cli/commands/roadmap_review.py:61` `run_cmd` | around `run_review`, `publish_review` and `evaluate_repository_readiness` | `repo=target, row="project_review"` |
| `src/devops_cli/roadmap/project_review/due.py:174` `_read` of `collect_due_reviews` | around `client_gh.get_repo_facts(repo)` and `read_window_index` of one repository | `repo=repo, row="project_review"` |
| `src/devops_cli/ai/rag/ingest.py:454` | the existing `with (repo_scope(repo), trace_span(...))` of the pass of each repository (`:451`) | `repo=repo, row="rag_ingest"` |

The phases of `implement` and `resolve` run in separate pods (`--phase`, `--work`), where `run_due_jobs` is not the caller, so the scope belongs to the command body and to `_implement_phase` as well as `_implement_job`.

`devops roadmap review due` clones the repository and starts `devops roadmap review run` as a child process (`src/devops_cli/roadmap/project_review/due.py` `_run_review_subprocess`). The scope is a context variable, so it does not reach a child process. The child enters the scope itself, and the parent enters none around the start of the child. The readiness report of the child starts `devops repos onboard <repo> --plan` as one more child process (`src/devops_cli/roadmap/project_review/readiness.py`). That command enters the scope with the row `onboard`, which is also the name of the sweep row that does the same work.

### 2. The sweep names the row `sweep`

The issue asks for `request_scope(repo=target)` in `_sweep_repository`. The ast-grep rule refuses a `request_scope` that names no `row` (`.ast-grep/rule-tests/github-request-scope-row-test.yml:12-18`), so the call is `request_scope(repo=target, row="sweep")`. A due row inside the pass keeps its own row because `run.py:2029` enters `request_scope(row=row.name)` inside it, and `request_scope` keeps the enclosing `repo`.

### 3. Row spellings

The step commands write the underscore form (`review`, `fix_checks`, `fix_conflict`, `infra_plan`, `infra_apply`), as the five step commands that scope today do (`roadmap_step_docs_audit.py:77` `row="docs_audit"`). The commands that are not steps write the row of the command: `sweep`, `implement`, `resolve`, `split`, `project_review`, `rag_ingest`.

### 4. The guard is a static walk from the Click callback

`tests/k8s/test_pod_command_request_scope.py` has two parts:

`_manifest_commands(root)` resolves the pod-template commands of a directory of manifests into Click leaf command paths, as `tests/k8s/test_manifest_cli_options.py` resolves the options of a manifest: it parses each YAML, finds the containers described in the census above, strips a leading `tini -s --`, expands a `{{workflow.parameters.<name>}}` word with the values the manifests give the template parameter, cuts the words at the first option, and walks the Typer app of `devops_cli.main` down the words. A container whose command is a shell is skipped.

`_scoped(path)` resolves the command's callback from the Click leaf and walks the Python call graph with `ast` over `src/devops_cli/**: each function node is keyed `(module, qualified name)`; an edge goes from a function to a call of a name in its own module or of an attribute of a module it imports by `import x` or `from x import y`. It reports the row of the first `request_scope(repo=..., row=<constant>)` call it reaches, or `None`.

The test then asserts, over the command set of `k8s/devops/`:

- each command is in exactly one of `_SCOPED_ROW` (18 paths, path to row) and `_NOT_A_ROW_POD` (15 paths, path to reason);
- for each command in `_SCOPED_ROW`, `_scoped(path)` is that row;
- a second test feeds `_manifest_commands` a manifest written in `tmp_path` that starts `devops config show` and asserts it reports the command with its manifest, so the walk itself is shown to catch a command with no scope and no reason.

`_scoped` is the walk that a `row` of the table is compared with, so the table cannot hold a row that the code does not name.

### 5. `docs/CLUSTER.md`

The paragraph of `docs/CLUSTER.md:55` about `devops_cli_github_requests_total` holds today "the `repo` of the worker that sent it and the `row` that sent it (#6012)" and "Only a request outside a worker counts as `other`, and the ast-grep rule `github-request-scope-row` refuses a `request_scope` that names no row." The change writes `the repo whose work sent it` and replaces the second sentence with the rule and the commands:

> A request counts as `other` for a label when the process that sends it enters no scope that names that label: most `devops` commands on a workstation, and the pods of the commands that enter no scope: `devops roadmap metrics`, `devops roadmap brain daily`, `devops roadmap eval funnel`, `devops infra drift`, `devops research sweep`, `devops mcp serve` and `devops serve`.

`tests/docs/test_cluster_docs_other_requests.py` reads the paragraph and asserts that it holds the sentence that a value no scope names is `other` and each of the seven command names.

## Rejected alternatives

- `with request_scope(repo=target):` in `_sweep_repository`, as the issue writes it. Rejected by `.ast-grep/rules/github-request-scope-row.yml`: the rule reports a `request_scope` call in `src/` with no `row` keyword, and `.ast-grep/rule-tests/github-request-scope-row-test.yml:12-18` holds `with request_scope(repo=self.repo):` as invalid. The scope names `row="sweep"`.
- Hyphen row labels matching `ServiceRow` (`fix-checks`, `fix-conflict`, `infra-plan`). Rejected because the five step commands that scope today write the underscore form (`src/devops_cli/commands/roadmap_step_docs_audit.py:77`, `roadmap_step_grade_check.py`, `roadmap_step_usage_errors.py`, `roadmap_step_outcome_fit.py`, `roadmap_step_pages_health.py`), and the rows of one step would then have two spellings in one query.
- Reading the repository of the sending worker in `run_due_jobs` (`src/devops_cli/roadmap/run.py:2029`) and naming the repo there. Rejected because it covers neither the sweep's own reads (`_check_orphans` at `roadmap_jobs.py:1663`) nor `devops roadmap review due` and `devops ai rag ingest`, and the phase pods of `implement` and `resolve` do not call `run_due_jobs` (`_implement_phase` at `roadmap_jobs.py:1269`, `_run_resolve_phase` at `:524`).
- A dynamic guard that runs each of the 18 commands with a fake GitHub. Rejected because the commands need disjoint doubles (cluster, Valkey, model gateway, clones) and the guard would be slow; the AST walk reads the checkout only and `tests/k8s/test_manifest_cli_options.py` already proves that manifests resolve to Click leaves.

## Risks / Trade-offs

- The AST walk resolves a plain call by name within its own module, so a same-named function that enters a scope could mark an unscoped command as scoped → the table holds the row and the walk starts at the Click callback; a wrong edge shows as a row mismatch for the command in the `_SCOPED_ROW` assertion.
- `devops ai rag ingest` reads the visibilities of all repositories of one owner in one batched GraphQL call (`read_owner_visibilities`), inside the scope of the first repository of that owner at `ingest.py:451` → the point names that repository and the row `rag_ingest`; accepted, because the rows of the owner are read once.
- The docs paragraph names commands that a later change may scope → the docs test names them, so the change that scopes one edits the paragraph with it.
- The guard's table is long and grows with every new pod command → that is the point: a new pod template fails the guard until it names the command in one of the two tables.

## Open Questions

None.
