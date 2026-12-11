# Design

## Context

The two scheduled rows of `docs/roadmap/jobs.md` run as Argo Workflows in the `devops` namespace. A run's pod holds a `config` ConfigMap projection, a `home` `emptyDir`, a `tmp` `emptyDir`, and no checkout (`k8s/devops/workflowtemplate-roadmap-resolve.yaml:114-125`). Both commands take `--repo` from the caller, and their only other source of a repository is the origin of a checkout in the working folder (`src/devops_cli/commands/roadmap_shared.py:34-40`).

The pieces that the change builds on:

- `service.repos` is a `Variable()` field of `ServiceConfig` (`src/devops_cli/config/settings.py:1746`) that the Service already uses for its lanes, and `_row_targets` of decision 1 reads it.
- `clone_repo(url, dest, *, depth=None)` in `src/devops_cli/git/operations.py` runs `git clone` through the process runner, which pins `GH_TOKEN` on a git child when the process holds a token (`_github_pin`, `src/devops_cli/core/process.py:700-733`). The image configures `gh auth git-credential` system-wide, so the clone authenticates with that token.
- `CONST_GITHUB_CLONE_URL` holds `https://github.com/{repo}.git`, and `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py:1690`) holds 9 read permissions, `contents: read` among them.
- `select_resolve_candidates` (`src/devops_cli/roadmap/resolve.py:284-307`) selects and orders the items, and bounds them with `limit`.
- `resolve_cmd` already reads `roadmap.resolve.limit` when `--limit` is absent (#8885, merged), so the WorkflowTemplate passes no `--limit` and this change keeps that rule.
- `_lookup_github_token` (`src/devops_cli/core/process.py:405`) is the single lookup of the token of a process that does not act as the App; `github_identity()` and `_lookup_session_token()` both read it.
- The default perimeter egress of `k8s/devops/networkpolicy.yaml` allows public HTTPS 443, and the admission policy of `k8s/devops/admissionpolicy-workflowtemplate.yaml` requires `activeDeadlineSeconds`, `podGC` and `ttlStrategy` only.

## Goals / Non-Goals

**Goals:**

- A scheduled run of `devops roadmap resolve` and of `devops roadmap split` reads each repository of `service.repos`, answers from a clone, and reaches GitHub.
- One run takes at most `--limit` items over all repositories, and an empty list exits 0 without a request.
- The split row has one schedule, CronWorkflow `roadmap-split`, which starts in `plan` mode.
- The settings, the ConfigMaps, the specs and the documents hold one repository list.

**Non-Goals:**

- A write token for a resolve run in mode `on`; #7280 replaces the init container with its `prepare` phase.
- The `roadmap.resolve.mode` and `roadmap.split.mode` reads of #7280 and #8629, and the `roadmap.resolve.limit` move of #8885.
- A clone for `devops roadmap split`: its run reads no source.
- A rotation of the first repository of a run when `--limit` is smaller than the number of eligible items.

## Decisions

### 1. The repository list of a row run comes from `_row_targets`

`src/devops_cli/commands/roadmap_shared.py` gains one helper, and `_target` gains the folder whose checkout it reads:

```python
def _target(repo: str | None, folder: Path | None = None) -> str:
    """The repository: `--repo`, or the origin of the checkout at `folder` (the working folder
    when it is absent), which reads no network."""
    target = repo or get_repo_origin_name(find_repo_root(folder or Path.cwd()))
    if not target or "/" not in target:
        print_error("Cannot resolve the repository; pass --repo owner/name.")
        raise typer.Exit(1)
    return target


def _row_targets(
    repo: str | None, source: Path | None = None, item: int | None = None
) -> list[str]:
    """The repositories that a row run covers: the one repository of `--repo`, of the checkout at
    `source`, or of `--item`, which names an item of one repository (the checkout of the working
    folder when no other names it), else each repository of `service.repos` (#8884)."""
    if repo is not None or source is not None or item is not None:
        return [_target(repo, source)]
    from devops_cli.config.settings import load_settings

    return list(load_settings().service.repos)
```

`--source` names the repository of its checkout, because a checkout belongs to one repository: a local run `devops roadmap resolve --source ../other` therefore covers one repository, and `inspect_checkout` cannot refuse the other repositories of the setting. `--item <n>` names an item of one repository, and the number means another item in another repository, so an `--item` run keeps the rule of today: the repository of `--repo`, else the origin of the working folder, and never the whole list.

### 2. `resolve_cmd` selects, clones and runs one repository at a time

`src/devops_cli/commands/roadmap_jobs.py` replaces the body of `resolve_cmd`, and `--source` becomes `Path | None = None` with `HELP.roadmap.resolve_source` rewritten to "Checkout of the repository whose HEAD the answer step reads (default: a shallow clone of each repository that has an eligible item, in the temporary folder, which the run removes)". The default limit stays as #8885 made it: `--limit`, else `roadmap.resolve.limit`.

```python
    _one_mode(dry_run=dry_run, plan=plan_only)
    targets = _row_targets(repo, source, item)
    if not targets:
        write_stdout(MESSAGES.roadmap.resolve_no_repos + "\n")
        return
    from devops_cli.config.settings import load_settings
    from devops_cli.roadmap import resolve as job

    settings = load_settings()
    limits = settings.roadmap.resolve
    effective_limit = limits.limit if limit is None else limit
    if dry_run or is_dry_run():
        for target in targets:
            planned = job.dry_run_resolve(target, item=item, limit=effective_limit)
            render_dry_run("resolve", target, planned.requests, planned.write_requests)
        return
    if not plan_only:
        from devops_cli.roadmap.resolve_measure import live_run_problem

        if (problem := live_run_problem()) is not None:
            print_error(problem)
            raise typer.Exit(1)
    from datetime import UTC, datetime

    from devops_cli.ai.client.factory import get_task_model
    from devops_cli.roadmap.refine.refine import inspect_checkout
    from devops_cli.roadmap.resolve_answer import AgentAnswerer, CheckoutSources, SpendCap
    from devops_cli.roadmap.resolve_question_class import question_class_of

    now = datetime.now(UTC)
    remaining = effective_limit
    with _exit_on_failure("Could not resolve open questions"):
        model = get_task_model("refine")
        for target in targets:
            _, store = _open_store(target)
            candidates = job.select_resolve_candidates(
                store, item_number=item, limit=remaining, now=now
            )
            if not candidates:
                continue
            with _checkout_of(target, source) as checkout:
                sha = inspect_checkout(checkout, target)
                answerer = AgentAnswerer(
                    model=model,
                    source=checkout,
                    sha=sha,
                    cap=SpendCap(limit_usd=limits.run_cap_usd),
                    max_tool_calls=limits.max_tool_calls,
                    max_tokens=limits.max_tokens,
                )
                reader = CheckoutSources(source=checkout, sha=sha, store=store, repo=target)
                result = job.run_resolve(
                    store,
                    candidates=candidates,
                    answerer=answerer,
                    reader=reader,
                    plan_only=plan_only,
                    now=now,
                    max_questions=limits.max_questions,
                    question_chain=question_class_of(settings),
                )
            remaining -= len(candidates)
            write_stdout(
                MESSAGES.roadmap.resolve_repo_heading.format(repo=target)
                + "\n"
                + job.render_resolve_plan(result)
                + "\n"
            )
            if remaining <= 0:
                break
```

The selection runs once per repository and `run_resolve` takes its candidates, so the command knows whether a repository has an eligible item before it clones: a repository whose candidates are all skipped by their input hash still clones, and a repository with no candidate does not. `remaining` is never `None`, because `effective_limit` is an `int` (`roadmap.resolve.limit` has `ge=1`), and `remaining <= 0` ends the run before the next store is opened. A run with one target spends the whole limit on it, as today.

`_checkout_of` joins `roadmap_jobs.py`. It removes the clone when the repository is done, so a run over 9 repositories holds one clone at a time in the `tmp` volume, and a person's local run leaves no folder in the temporary folder:

```python
@contextmanager
def _checkout_of(target: str, source: Path | None) -> Iterator[Path]:
    """`source` when it is given, else a shallow clone of `target` in a temporary folder that the
    block removes, whose HEAD the answer step reads."""
    if source is not None:
        yield source
        return
    from devops_cli.config.constants import CONST_GITHUB_CLONE_URL
    from devops_cli.git.operations import clone_repo

    with tempfile.TemporaryDirectory(prefix="roadmap-resolve-") as folder:
        clone_repo(CONST_GITHUB_CLONE_URL.format(repo=target), Path(folder), depth=1)
        yield Path(folder)
```

`git clone` takes an existing empty folder, and `clone_repo` refuses only a path that is a symlink, a forbidden system folder or a traversal, none of which is `/tmp/roadmap-resolve-*`. The local imports of `clone_repo` and of `inspect_checkout` keep both seams patchable by a test, and `git clone --depth 1` is the tool of the project (`src/devops_cli/roadmap/steps/docs_audit.py:199` clones the same way).

### 3. `run_resolve` takes the candidates that the command selected

`src/devops_cli/roadmap/resolve.py` changes the signature of `run_resolve` to `run_resolve(store, *, candidates: Sequence[Item], answerer, reader, plan_only=False, now=None, max_questions=DEFAULT_ROADMAP_RESOLVE_MAX_QUESTIONS, question_chain=None)`, drops the `repo`, `item_number` and `limit` parameters, drops `del repo`, and drops the `select_resolve_candidates` call. Its docstring becomes "Find, classify and answer the open questions of `candidates`, the items that `select_resolve_candidates` returned, and record them. ..." with the rest unchanged. The 13 call sites in `tests/roadmap/test_roadmap_resolve.py` (3) and `tests/roadmap/test_roadmap_resolve_answer.py` (10) pass `candidates=select_resolve_candidates(store, item_number=<n>, now=NOW)` in place of `repo=REPO, item_number=<n>`.

The alternative, letting `run_resolve` select and passing a lazy checkout to `AgentAnswerer` and `CheckoutSources`, changes the `source: Path` field of both classes and the `InvestigationTools` that `AgentAnswerer.__post_init__` builds, for the same behavior.

### 4. `split_cmd` fans out with one budget over all repositories

`split_cmd` keeps `--source` as it is, because `run_split` reads no source (`src/devops_cli/roadmap/split/split.py:624`), and its body becomes:

```python
    _one_mode(dry_run=dry_run, plan=plan_only)
    targets = _row_targets(repo, item=item)
    if not targets:
        write_stdout(MESSAGES.roadmap.split_no_repos + "\n")
        return
    from devops_cli.roadmap.split import split as job

    if dry_run or is_dry_run():
        for target in targets:
            planned = job.dry_run_split(target, item=item, limit=limit)
            render_dry_run("split", target, planned.requests, planned.write_requests)
        return
    remaining = job.MAX_ITEMS_PER_RUN if limit is None else limit
    with _exit_on_failure("Could not split stalled items"):
        for target in targets:
            _, store = _open_store(target)
            result = job.run_split(
                store,
                repo=target,
                source=source,
                item_number=item,
                limit=remaining,
                plan_only=plan_only,
            )
            remaining -= sum(1 for entry in result.entries if entry.action != "skipped")
            write_stdout(
                MESSAGES.roadmap.split_repo_heading.format(repo=target)
                + "\n"
                + job.render_split_plan(result)
                + "\n"
            )
            if remaining <= 0:
                break
```

`run_split` bounds the items it processes with `min(limit, _MAX_ITEMS_PER_RUN)` (`src/devops_cli/roadmap/split/split.py:626`), so passing the remaining budget bounds the run over all repositories, and an entry whose action is `skipped` spends none of it: `run_split` gives that action only to an item that it leaves out before it counts the item (`split.py:636`). With no `--limit` the budget is the bound of one repository, so a run over 9 repositories takes 2 items and not 18: `_MAX_ITEMS_PER_RUN` becomes the public `MAX_ITEMS_PER_RUN`, which `split.py` and `split_cmd` both read, and no other file names it. A repository that `run_split` leaves with no item to take spends no budget, so the next repository gets the whole of it.

### 5. Four messages and two help texts

`src/devops_cli/lang/en/messages.py`, in `RoadmapMessages` after `split_stopped` (line 3034):

```python
    # The rows over `service.repos` (#8884).
    resolve_no_repos: str = "No repository in service.repos: nothing to resolve."
    split_no_repos: str = "No repository in service.repos: nothing to split."
    resolve_repo_heading: str = "Resolve for {repo}:"
    split_repo_heading: str = "Split for {repo}:"
```

`src/devops_cli/lang/en/help.py`: `resolve_source` (line 2000) as in decision 2, and `app_token` (line 1482) gains "--app service reads service.github_app.app_id, service.github_app.installation_ids (one owner) and service.github_app.private_key, and asks for the read permissions only."

### 6. The Service App choice mints the read-only token

`src/devops_cli/github/app_token.py`: `TokenApp` gains `SERVICE = "service"`; `token_app` dispatches with `match` and `assert_never` (import `assert_never` from `typing`), and the body of today's `token_app` (lines 64-90) becomes `_renovate_app(*, with_key: bool)`. The new builder reuses `configured_app` of `src/devops_cli/github/app_installation.py`, which already reads `service.github_app`, names each missing setting, and refuses several owners with no owner in scope (`github_app_owner_ambiguous`), so the Service choice holds no second copy of those rules:

```python
_SERVICE_PRIVATE_KEY_KEY = "service.github_app.private_key"


def _service_app(*, with_key: bool) -> GitHubApp:
    """The Service App installation, whose token asks only for the read permissions (#8884)."""
    from devops_cli.config.env import env_var_for_option
    from devops_cli.config.settings import get_service_github_app_private_key, load_settings
    from devops_cli.github.app_installation import configured_app

    app = configured_app(permissions=CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS)
    private_key = ""
    if with_key:
        private_key = (get_service_github_app_private_key(load_settings()) or "").strip()
        if not private_key:
            raise ConfigurationError(
                ERRORS.git.github_app_token_settings_missing.format(
                    login=app.bot_login,
                    settings=_SERVICE_PRIVATE_KEY_KEY,
                    variables=env_var_for_option(_SERVICE_PRIVATE_KEY_KEY) or _SERVICE_PRIVATE_KEY_KEY,
                ),
                key=_SERVICE_PRIVATE_KEY_KEY,
            )
    return replace(
        app,
        private_key=private_key,
        permissions=CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS,
        token_repository=None,
        key_source=_SERVICE_PRIVATE_KEY_KEY,
    )
```

`replace` (from `dataclasses`) sets the read permissions after `configured_app`, because `configured_app` swaps them for the drift set when `service.github_app.drift_check` is true, and this token asks for the read set only. It also drops `token_repository`, so the token covers each repository of the installation and the run can clone each repository of `service.repos`. With several owners in `service.github_app.installation_ids`, the command raises `github_app_owner_ambiguous`; the live list holds one owner, and a Service over several owners needs one init container for each owner, which this change does not build.

`app_token_plan` stops naming the Renovate set: the body is `json.dumps({"permissions": dict(github_app.permissions or {})}, indent=2)` and the signed note uses `github_app.key_source` in place of `_PRIVATE_KEY_KEY`. The module docstring (lines 1-14) names both App choices. The command in `src/devops_cli/commands/gh.py:2214` needs no change beyond its help text, because `--app` renders the choices of `TokenApp`.

### 7. The token file of the resolve pod is the token of the process

`src/devops_cli/config/settings.py`, in `RoadmapResolveConfig` after `limit` and in place of the removed `repos`:

```python
    github_token_file: Annotated[Path | None, Variable()] = Field(
        description=(
            "The file that holds the read-only GitHub token of the `roadmap-resolve` pod, which "
            "the init container of its WorkflowTemplate writes. The process gives that token to "
            "its `gh` and `git` children, so the main container holds no App key. Empty: the "
            "process uses the token of `gh auth token`"
        ),
        default=None,
    )
```

`src/devops_cli/core/process.py` reads it first in `_lookup_github_token`, whose docstring gains "The file that `roadmap.resolve.github_token_file` names comes first: the init container of the `roadmap-resolve` pod writes it, so the pod's `gh` and `git` children read a read-only token and the main container holds no App key (#8884)."

```python
def _token_from_file() -> str:
    """The token in the file that `roadmap.resolve.github_token_file` names, or "" when the
    setting is unset, the file is absent or the file is empty (#8884)."""
    from devops_cli.config.settings import load_settings

    path = load_settings().roadmap.resolve.github_token_file
    if path is None or not path.is_file():
        return ""
    return path.read_text(encoding="utf-8").strip()
```

Both `github_identity()` and `_lookup_session_token()` reach it, so a gh child and a git child get the token as `GH_TOKEN`, and the git child clones through `gh auth git-credential`. The token is not renewed: it is the token of the file for the life of the process, like the token of `gh auth token`. `load_settings()` runs on each lookup of the token of a process that does not act as the App, and the session keeps the token that the first lookup returned.

### 8. `roadmap.resolve.repos` leaves the settings, the render and the ConfigMaps

- `src/devops_cli/config/settings.py:2301-2304`: the `repos` field leaves `RoadmapResolveConfig`. The model keeps `extra="ignore"` (line 2295), so a config file that still holds the key loads.
- `src/devops_cli/k8s/configmap.py:153-157`: the three lines that write `resolve["repos"]` leave. `unknown_setting_keys` (line 160) then refuses a template that still holds the key, so the two ConfigMaps lose it in the same commit.
- `k8s/devops/configmap.yaml:278` and `k8s/devops/configmap-sandbox.yaml:276`: the `repos: []` line under `roadmap.resolve` leaves.
- `tests/security/test_config_declarations.py:401`: `"DEVOPS_CLI_ROADMAP_RESOLVE_REPOS"` leaves the set and `"DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE"  # #8884` joins it.
- `docs/CONFIGURATION.md` and `docs/ENV_VARS.md` are generated: `uv run devops docs generate` rewrites them.

### 9. The resolve template holds the init container

`k8s/devops/workflowtemplate-roadmap-resolve.yaml` gains, at the template level beside `container`:

```yaml
      initContainers:
        # The App key enters this container only. It writes a read-only installation token to the
        # `token` volume, which the main container mounts read-only (#8884, ADR 0059).
        - name: app-token
          image: ghcr.io/dan-petty/devops-cli/service:set-by-environment
          imagePullPolicy: IfNotPresent
          command: [devops]
          args: ["gh", "app-token", "--app", "service", "--write", "/token/github-token"]
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities:
              drop:
                - ALL
          env:
            - name: DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY
              valueFrom:
                secretKeyRef:
                  name: devops-cli
                  key: DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY
            - name: DEVOPS_CLI_VALKEY_PASSWORD
              valueFrom:
                secretKeyRef:
                  name: devops-cli
                  key: VALKEY_SWEEP_PASSWORD
                  optional: true
            - name: DEVOPS_CLI_CONFIG
              value: /config/devops-cli.yaml
            - name: DEVOPS_CLI_CONFIG_OVERRIDE
              value: /config/overrides.yaml
            - name: DEVOPS_CLI_DATA_DIR
              value: /home/devops/.data
          volumeMounts:
            - name: token
              mountPath: /token
            - name: tmp
              mountPath: /tmp
            - name: home
              mountPath: /home/devops
            - name: config
              mountPath: /config
              readOnly: true
          resources:
            requests:
              cpu: 50m
              memory: 128Mi
            limits:
              cpu: 500m
              memory: 512Mi
```

The main container gains `- name: DEVOPS_CLI_ROADMAP_RESOLVE_GITHUB_TOKEN_FILE` with `value: /token/github-token` after `DEVOPS_CLI_DATA_DIR`, and the mount `- name: token` / `mountPath: /token` / `readOnly: true` after the `config` mount. The template's `volumes` gains `- name: token` with `emptyDir: {}`. The header comment of the file and the comment at line 73 change to name the init container and the token file. `spec.activeDeadlineSeconds: 3600`, the args and the synchronization stay as they are; `k8s/devops/workflowtemplate-roadmap-split.yaml` does not change.

The file mode of `write_text_file` is 0600 for uid 1000, and the pod runs with `runAsUser: 1000` and `fsGroup: 1000`, so the main container reads it. The init container starts before the main container inside the same `activeDeadlineSeconds`, so the one-hour token outlives the run.

### 10. The `split` row leaves the Service lanes

`src/devops_cli/roadmap/run.py`:

- `_run_split_adapter` (lines 916-924) leaves, and so does the `run_split` import at line 171.
- The `JobRow` whose `name` is `split` (lines 1449-1456) leaves `MODEL_ROWS`, so `DEFAULT_DUE_TABLE` holds 18 rows in place of 19, and `service_lanes()` returns 18 lanes in place of 19, none of them holding `split`.
- `src/devops_cli/server/counter_series.py:87,151-170` primes a series per lane, so the `split` series goes with the lane. `RoadmapStewardSpendDailyHigh` sums `devops_cli_ai_spend_usd_total{row=~"resolve|split"}` (`k8s/devops/monitoring/prometheus-rules-values.yaml:773`), and the sub-issue #8886 owns the split alert, so this change leaves that rule as it is.

Tests that name the row or the adapter change with it: `tests/roadmap/test_roadmap_run_checkout.py:29,346` drop the adapter cases, `tests/roadmap/test_roadmap_run_lanes.py:446,480` drop `split` from the lane tuple and from the lane map, `tests/roadmap/test_roadmap_run_due_table.py:474` drops the `split` row, and `tests/roadmap/split/test_roadmap_split.py:348,423` drop the adapter test.

### 11. The spec deltas and the two Purposes

The change folder holds seven delta files. Two of them express a requirement whose scenario names change, which a MODIFIED block cannot do (archive compares scenario names): `roadmap-service-lanes` and `roadmap-split` REMOVE the old requirement and ADD the new one with its evidence, and `devops-configmap-layering` does the same for the list requirement. The rest are MODIFIED blocks that keep their headers and scenario names.

Two Purposes are edited in `openspec/specs/` directly, because a delta ignores a Purpose of an existing capability:

- `openspec/specs/roadmap-split/spec.md:5` becomes "Split stalled open roadmap items into 2 to 5 smaller non-overlapping sub-issues filed through intake (`devops roadmap split`)."
- `openspec/specs/renovate-app-token/spec.md:4` becomes "How `devops gh app-token --app renovate --write <path>` and `--app service` write an installation token of a GitHub App to a file: the settings they read, the request they send, the file they write, and what their output and their dry run show."

### 12. The documents

- `docs/CLUSTER.md:60` (item 17 of the Service) names "the rows that call a model, `refine`, `alternatives` and `split`": it loses `split`.
- `docs/CLUSTER.md:322` says that the resolve Workflow runs `devops roadmap resolve --plan --limit 5` and mounts `DEVOPS_CLI_AI_API_KEY` only without a GitHub App key. The `--limit 5` is stale since #8885, which moved the limit to `roadmap.resolve.limit`, so the line drops it, and it names the init container that holds the App key and the read-only token file that the main container reads.
- `docs/roadmap/jobs.md:17` says "At most 5 items of the repositories of the row" for `resolve`: it keeps that text, which the fan-out makes true.
- `docs/CLI_REFERENCE.md` is generated: `uv run devops docs generate` rewrites it.
- `docs/adr/0021-...md` is superseded by ADR 0047, 0048 and 0049, and `docs/adr/README.md` forbids amending a superseded record, so its line 136 keeps the old name and the proposal records the change.

## Risks / Trade-offs

- **Each repository of `service.repos` costs GitHub reads.** Each run reads the items and the comments of each repository of `service.repos` before it can bound the items, and the resolve row runs every 4 hours. The store keeps its listing in `intake_listing()` and its reads in the session, as the Service lanes already do, so the run reads each repository once. The live list holds 9 repositories, the count of the triage of 2026-12-06.
- **A repository late in `service.repos` may starve.** A `--limit` of 5 spent in the order of the setting can leave the last repositories unanswered while the first ones hold 5 eligible items. The order is the behavior of the issue; a rotation is a later item. The same order delays the useful-share mark of a live run: a run that spends its limit or its spend cap before the last repositories does not open them, so `measure_useful` marks their answered items in a later run that reaches them. The mark reads the changes from the time of the answer, so it comes late but it is correct. The scheduled template runs `--plan`, which writes no mark.
- **A read-only token cannot answer in mode `on`.** The scheduled template runs `--plan`, and a later mode `on` needs a write token that this change does not add; #7280 owns it.
- **The init container runs the token command once.** A run that starts a second attempt after a retry reuses the token of the first pod, because `retryStrategy` starts a new pod and so a new init container; a retry after the hour would get a fresh token, which is correct.
- **The read set is wider than the row needs.** `CONST_GITHUB_APP_READ_TOKEN_PERMISSIONS` holds `administration: read` and `secrets: read`, which `ROW_TOKEN_PERMISSIONS[ServiceRow.RESOLVE]` does not, and the main container runs a model that reaches public HTTPS. The issue names this set in its acceptance criterion, so this change follows it; the proposal lists the narrowing as an open question.
- **One more container in the resolve pod** costs one image pull, which the node caches, and one short command before the main container starts.

## Rejected alternatives

- **`--repo` in each WorkflowTemplate.** `k8s/devops/configmap.yaml:171` sets `service.repos: []`, so the product base names no repository, and a row serves each repository of the setting; one template arg cannot name them.
- **The App key in the resolve main container, as in `workflowtemplate-roadmap-split.yaml:77-81`.** `openspec/specs/roadmap-resolve-schedule/spec.md:30-31` requires zero references to the App secret key in the main container, because that container runs the model.
- **An Argo `git` input artifact.** `spec.templates[].inputs.artifacts` names one repository and one revision in the template, while the list comes from `service.repos`.
- **Keeping the split lane and deleting CronWorkflow `roadmap-split`.** `_run_split_adapter` (`src/devops_cli/roadmap/run.py:916-924`) calls `run_split` with no `plan_only`, and `plan_only` defaults to `False` (`src/devops_cli/roadmap/split/split.py:619`), so the lane writes; ADR 0021 section 8 rule 5 starts the row in `plan`.
- **Keeping both schedules.** `service_lanes()` returns 19 lanes and 1 of them holds `split` with `interval=6:00:00`, so two schedules would file the same parts twice.
- **Waiting for #7280.** Each scheduled run exits 1 until then, and #7280 waits on #5506.
- **A lazy checkout inside `AgentAnswerer` and `CheckoutSources`.** It changes the `source: Path` field of both classes and the `InvestigationTools` that `AgentAnswerer.__post_init__` builds, for the same clone, where passing the candidates to `run_resolve` leaves both classes as they are.
