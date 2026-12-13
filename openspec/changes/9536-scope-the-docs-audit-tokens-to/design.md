# Design

## Context

See `proposal.md` - Why. `token_permissions_scope` (`src/devops_cli/core/process.py:342`) sets the
phase permission map that `active_token_permissions()` (`:335`) reads. Two paths mint with it: a git
or gh child through `_github_pin` (`:722`), and a session request through `_lookup_session_token`
(`:471`). `configured_app(permissions=active_token_permissions())` then sets `GitHubApp.permissions`,
which `_token_permissions` (`src/devops_cli/github/app_installation.py:666`) returns before it reads
`service.github_app.token_repository` (`:675-679`). So a scope replaces both the roadmap jobs' set and
the metrics set of a token.

The 4 run functions of `src/devops_cli/roadmap/steps/docs_audit.py` are `run_docs_audit` (`:762`),
`prepare_docs_audit` (`:798`), `collect_docs_audit` (`:806`) and `publish_docs_audit` (`:835`).
`collect_docs_audit` is the `agent` phase: the command clears the dumpable flag and refuses a GitHub
token before it runs (`src/devops_cli/commands/roadmap_step_docs_audit.py:129-138`), so it needs no
scope and gets none.

`run_pages_health` (`src/devops_cli/roadmap/steps/pages_health.py:792`) is the pattern: it returns
the skip in mode `off`, returns the dry run, and then enters the scope around a private
`_audit_pages_health` (`:823`) that holds the run body.

## Goals / Non-Goals

**Goals:**

- A docs-audit run, its `publish` phase and its `prepare` phase mint each token with their own set.
- The row set of the step holds each permission that the step uses, and no write permission that it
  does not use.
- A run in mode `off` and a dry run mint no token.
- ADR 0059 and `docs/ROUTINE_TASKS.md` name the sets of the step.

**Non-Goals:**

- No change to `ROW_TOKEN_PERMISSIONS`, to `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` or to any
  other constant: the row set already holds the 6 permissions that the step uses.
- No change to `mint_row_installation_token` or to `row_token_permissions`: the step calls
  `row_token_permissions` for its set, and `mint_row_installation_token`
  (`src/devops_cli/github/app_installation.py:356`) stays a helper that only the tests call.
- No change to a manifest, a WorkflowTemplate, a CronWorkflow, a setting or a command option.
- No change of `roadmap.docs_audit.mode`, which #5161 sets.

## Decisions

### 1. Each function enters the scope after its own gate

`run_docs_audit` keeps its mode check and its dry-run return, and then enters
`token_permissions_scope(row_token_permissions(ServiceRow.DOCS_AUDIT))` around a new private
`_audit_docs_audit` that holds the temporary folder, the clone, `_collect_groups` and `_reconcile`:

```python
    with token_permissions_scope(row_token_permissions(ServiceRow.DOCS_AUDIT)):
        return _audit_docs_audit(
            repo,
            active_mode=active_mode,
            confirm=confirm,
            clone_dir=clone_dir,
            session=session,
            filer=filer,
            now=now,
        )
```

The scope covers the clone, which is why the row set needs `contents: read`. `publish_docs_audit`
keeps its mode check, and then enters the same scope around `_read_groups` and `_reconcile`.
`prepare_docs_audit` keeps its mode check, and then enters
`token_permissions_scope(CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS)` around `_clone_repo`.

The import of `token_permissions_scope` joins `run_subprocess` in the existing
`from devops_cli.core.process import` line, and `row_token_permissions` comes from
`devops_cli.github.app_installation`. `ServiceRow` is imported already (`:48`).

### 2. The row set already holds each permission of the step, so no constant changes

The probe of the proposal prints 6 entries for `ROW_TOKEN_PERMISSIONS[ServiceRow.DOCS_AUDIT]`:
`actions: read`, `checks: read`, `contents: read`, `issues: write`, `metadata: read` and
`pull_requests: read`. The step needs 3 of them:

- `contents: read`: the clone, `_clone_repo` (`src/devops_cli/roadmap/steps/docs_audit.py:258`).
- `issues: write`: the finding issues, `update_issue_body`, `post_client_job_comment` and
  `close_issue` of `reconcile_finding_issues` (`src/devops_cli/roadmap/finding_issues.py:755-790`).
- `pull_requests: read`: the intake duplicate check, `_checked_paths`
  (`src/devops_cli/roadmap/intake/intake.py:1584`) with `store.pull_paths`
  (`src/devops_cli/roadmap/stores/github_store.py:1594`), which reads `pulls/{number}/files`.

The other 3 are read permissions that the step does not use, and the set holds no write permission
for `contents`, `pull_requests` or `workflows`. So the change adds no permission and needs no new
constant, and the installation grants each one already: `SERVICE_PERMISSION_SETS`
(`src/devops_cli/github/app_installation.py:471`) holds `ROW_TOKEN_PERMISSIONS`, so
`check_installation_grant()` covers the set today.

### 3. The prepare phase takes the prepare set, not the row set

`prepare_docs_audit` only clones. `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS`
(`src/devops_cli/config/constants.py:1745`) holds `actions`, `checks`, `contents` and
`pull_requests` read and `issues: write`, which is the set of the `prepare` phase of the other
runner Jobs (`src/devops_cli/roadmap/stage/stage_job_phases.py:492`). It differs from the row set in
one entry: it asks for no `metadata: read`, which GitHub grants to every installation token. Both
sets hold `contents: read` and `issues: write`, so the clone works either way, and the prepare set
keeps one set for every `prepare` phase of the stack.

### 4. The tests read the permissions of the mint, not the context variable

The three scope tests follow `test_pages_health_reads_a_private_repository_with_no_site_through_a_pages_token`
(`tests/github/test_github_app_identity.py:700`): the `app_identity` fixture makes the process act
as the App, the test runs the step with no `session`, and the fake records
`POST /app/installations/42/access_tokens` with the body that the mint sent. On the base revision
that body is the 9-permission set of a token that names no repository, so the tests of the run and
of `publish` fail there.

The `prepare` test reads `active_token_permissions()` in place of the mint: `ProcessFake.run`
(`tests/support/fakes/process.py:573`) records the call and returns its answer, and it never reaches
`_github_pin` (`src/devops_cli/core/process.py:722`), so a faked `git clone` mints no token. The test
replaces the `run_subprocess` name of the `docs_audit` module with a recorder that answers a
successful clone and returns `active_token_permissions()`. On the base revision that value is None,
so the test fails there too.

The tests of the run and of `publish` route `GET /search/issues` with an empty page and seed the
`search` quota as `_seed_quotas` does (`tests/roadmap/steps/test_roadmap_step_docs_audit.py:39`),
because the reconcile reads the search and an unrouted path answers GitHub's 404, which the session
raises (`GitHubNotFoundError`). The pages-health test of #9529 routes no search only because its run
returns on the missing site before the reconcile. The row-set test goes in
`tests/github/test_job_token_permissions.py`, which already reads `ROW_TOKEN_PERMISSIONS` (`:48`).

## Rejected alternatives

- **Keep the roadmap jobs' set and add the row set later.** It is the current state:
  `CONST_GITHUB_APP_TOKEN_PERMISSIONS` (`src/devops_cli/config/constants.py:1686`) holds
  `contents`, `pull_requests` and `workflows` write, which the step never uses.
- **Use the row set for `prepare_docs_audit`.** It gives `issues: write` to a phase that only clones,
  and it makes the docs-audit `prepare` phase the only one that asks for a set other than
  `CONST_GITHUB_APP_PREPARE_TOKEN_PERMISSIONS` (`src/devops_cli/roadmap/stage/stage_job_phases.py:492`).
- **Mint with `mint_row_installation_token` in the step.** It returns one token to one caller
  (`src/devops_cli/github/app_installation.py:356`) and fills no entry of the per-set token cache of
  `core.process` (`:304-320`), so the session, the git child and the gh child of the run would still
  mint the broad set.
- **Enter the scope in `docs_audit_cmd`.** The command serves the dry run and the `agent` phase too,
  and the `agent` phase must hold no GitHub credential (`src/devops_cli/commands/roadmap_step_docs_audit.py:129-138`).
  The mode and dry-run checks of the step functions are the gate that a scope needs.
- **Test the scope through `active_token_permissions()` in all 4 tests.** It proves that the context
  variable is set, and not that the mint asks GitHub for the set. The pages-health test of #9529
  reads the request body, so this change reads the request body where a mint happens.
- **Test with a live GitHub App.** It needs a secret and a network, and the tests double only the
  process edges (ADR 0007, ADR 0056).
- **Edit the body of ADR 0059 in place.** Its `body-hash` must stay, and
  `tests/invariants/test_adr_records.py` fails on an edit of an accepted body; a `Status History`
  line is the allowed change (`docs/adr/README.md`, "An accepted record does not change").

## Risks / Trade-offs

- **A run in mode `on` writes finding issues with no `workflows` write.** → The step writes only
  issues and comments (`src/devops_cli/roadmap/finding_issues.py:755-790`), and it writes no file of
  the clone or of a workflow.
- **The intake filing path of the reconcile reads a pull request.** → The row set holds
  `pull_requests: read` (`src/devops_cli/github/app_installation.py:64`), and a test of the row set
  keeps it.
- **A future change widens the row set to a write permission.** → The row-set test asserts the exact
  6 entries, so the widening fails the suite.
- **A run whose installation does not grant a row permission fails with HTTP 422.** → The
  installation grants each one already, because `SERVICE_PERMISSION_SETS` holds
  `ROW_TOKEN_PERMISSIONS` (`src/devops_cli/github/app_installation.py:471`) and the start check
  passes today.
- **The one-process pod loses `administration` and `repository_hooks` read.** → No step of a runner
  Job reads a hook or the traffic (`_token_permissions`, `src/devops_cli/github/app_installation.py:666-679`),
  and the docs-audit step reads neither.

## Migration Plan

No setting, manifest or command changes, so the change takes effect with the release that carries
it. `roadmap.docs_audit.mode` stays `plan` until #5161, so a run writes nothing until then. A
rollback is a revert of the change, which widens the tokens again; no data or state changes.

## Open Questions

None.
