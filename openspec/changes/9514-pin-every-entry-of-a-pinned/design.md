# Design

## Context

See `proposal.md` - Why. The policy has 3 `c.env.exists(...)` value pins in
`k8s/devops/roadmap-service/admissionpolicy.yaml`:

- Stage rule, line 231: `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY == c.args[3]`.
- Resources rule, stage `agent`, lines 438-439: `PYTEST_XDIST_AUTO_NUM_WORKERS == limits.cpu`.
- Resources rule, runner `agent`, lines 449-450: `PYTEST_XDIST_AUTO_NUM_WORKERS == limits.cpu`.

The other value pins use `c.env.all(...)` and already test every entry:
`DEVOPS_CLI_CONFIG`, `DEVOPS_CLI_CONFIG_OVERRIDE` and `DEVOPS_CLI_DATA_DIR` in the runner plain
env rule (lines 143-152), and `DEVOPS_CLI_CONFIG_OVERRIDE` and `DEVOPS_CLI_ROADMAP_STATE_USER` in
the stage plain env rule (lines 233-243). The `exists()` checks on the volume mounts (lines
281-282 and 377-382) and on `podFailurePolicy` (line 392) are presence checks, not value pins.

## Goals / Non-Goals

**Goals:**

- Every entry of a pinned env name must match the pinned value.
- The 3 `exists()` checks stay, so each name is still required.
- The policy header and `docs/CLUSTER.md` line 112 stay correct with no edit.
- Standard CEL macros only, with no new dependency, test or evaluator.

**Non-Goals:**

- Pin the token repository of a runner Job. The runner rule does not pin the args of a runner
  Job, so it has no `--repo` value to compare. The in-image guard `require_runner`
  (`src/devops_cli/roadmap/phases/guard.py:22-31`) stays the control.
- Use `exists_one()` in place of `exists()`. It also refuses two entries with the same value,
  which the Service never makes (`_with_env`, `src/devops_cli/k8s/cluster_job.py:216-221`), and
  the issue calls it optional.
- Add a local CEL evaluator.

## Decisions

### 1. Add an `all()` clause for each pinned name and keep `exists()`

Each pin keeps its `c.env.exists(...)` check and adds a `c.env.all(...)` check for the same
name. The `exists()` check requires the entry. The `all()` check requires every entry of the
name to match. This is the same shape as the existing `all()` pins at lines 143-152 and
233-243. It uses only the standard CEL macros `all`, `exists` and `has`.

### 2. The stage token pin goes in the existing `c.env.all(...)`

In the stage rule, add this clause to the existing `c.env.all(e, ...)` at line 233, next to the
`DEVOPS_CLI_CONFIG_OVERRIDE` pin:

```cel
(e.name != "DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY" ||
(has(e.value) && has(c.args) && size(c.args) > 3 && e.value == c.args[3])) &&
```

The `exists()` check at lines 230-231 stays. The new clause is inside the second operand of
`has(e.valueFrom) || (...)`, so a `valueFrom` entry of the name does not reach it. That is safe:
the `valueFrom` rule at lines 191-212 admits only the secret keys and variable names that it
lists, and `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` is not one of them. So the rule
already refuses a `valueFrom` entry of that name.

### 3. The resources rule adds `c.env.all(...)` after each `exists(...)`

Stage `agent` branch (lines 438-439):

```cel
(!(variables.phases && c.name == "agent") || (has(c.env) &&
c.env.exists(e, e.name == "PYTEST_XDIST_AUTO_NUM_WORKERS" && has(e.value) &&
e.value == c.resources.limits.cpu) &&
c.env.all(e, e.name != "PYTEST_XDIST_AUTO_NUM_WORKERS" ||
(has(e.value) && e.value == c.resources.limits.cpu))))
```

Runner `agent` branch (lines 449-450):

```cel
has(c.env) && c.env.exists(e, e.name == "PYTEST_XDIST_AUTO_NUM_WORKERS" &&
has(e.value) && e.value == c.resources.limits.cpu) &&
c.env.all(e, e.name != "PYTEST_XDIST_AUTO_NUM_WORKERS" ||
(has(e.value) && e.value == c.resources.limits.cpu))
```

The comparison uses `c.resources.limits.cpu`, as the existing `exists()` check does. The
resources rule already requires `has(c.resources.limits.cpu)` at line 430, before these branches,
so the `all()` check reads a value that the rule has checked. The closing parentheses of the
surrounding ternaries stay as they are.

### 4. The header and `docs/CLUSTER.md` need no edit

The policy header (lines 34-35) says that the stage rule pins the token repository and that the
resources rule pins the worker count of `agent`. `docs/CLUSTER.md` line 112 says the same. After
decisions 1 to 3, every entry must match, so both statements are true for every entry. The runner
rule still does not pin the token repository, and the header does not say that it does. So no
document changes.

### 5. The behavior proof is a post-merge server dry-run

`kubeconform` and `kube-linter` validate the manifest shape. They do not evaluate the CEL
expressions against a Job. `docs/CLUSTER.md` line 91 says that no pre-merge check runs the
expressions against the Jobs of the templates. The devtools image has no CEL runner or Kyverno
CLI. #9493 shipped the Service probe (#9598, `src/devops_cli/roadmap/job_probe.py`). It sends a
server dry-run create for each of the 7 Job kinds each hour and sets the gauge
`devops_cli_service_job_create_refused`, with the alert `RoadmapServiceJobCreateRefused`. It is a
regression guard for the base Jobs after the new CEL syncs: a CEL type error or a refused base Job
sets the gauge. It has no CEL evaluator and it sends no duplicate Job. So the behavior proof is a
server dry-run against the live policy after the release and the Argo CD sync. The check sends the
duplicate and base Jobs of the issue and expects `Forbidden` for each duplicate and admission for
each base. The post-merge duplicate dry-run stays needed.

## Rejected alternatives

- Replace `exists()` with `exists_one()` for the token repository entry. It also refuses two
  entries with the same value. The Service never makes one: `_with_env`
  (`src/devops_cli/k8s/cluster_job.py:216-221`) removes every template entry of a name that it
  sets, and `stage_job_env` and `RunnerUnit.env` are dicts. The issue calls `exists_one()`
  optional.
- Add a local CEL evaluator with cel-go. The alternatives check gives cel-go as `partly`: it
  evaluates the macros on fixture objects, but it has no runner for a Kubernetes
  ValidatingAdmissionPolicy, and it needs a Go harness in a Python repository. The devtools image
  has no CEL runner or Kyverno CLI, and the Service probe of #9493 (#9598) is not an evaluator.
- Apply a scoped warn-only copy of the policy before the merge. That is a cluster change. It
  needs permission that this change does not have, and it does not prove the policy that the
  release applies.
- Change the runner rule to pin the token repository. The runner rule does not pin the args of a
  runner Job, so it has no `--repo` value to compare. `require_runner`
  (`src/devops_cli/roadmap/phases/guard.py:22-31`) makes the check in the image.

## Risks / Trade-offs

- A CEL syntax error refuses every Job of the Service, because `failurePolicy: Fail`. The
  pre-merge hooks catch a malformed manifest, but not a CEL type error. The post-merge dry-run
  and the Service probe (#9493, #9598) find a refusal of a base Job. The pull request stays a
  draft for the owner.
- The `all()` clause for `PYTEST_XDIST_AUTO_NUM_WORKERS` also refuses a `valueFrom` entry of that
  name, because `has(e.value)` is false. The `valueFrom` rule at lines 191-212 already refuses
  that name, so the new refusal changes no admitted Job.
- A duplicate entry with two matching values is still admitted, because the change keeps
  `exists()`. The issue calls `exists_one()` optional, and the Service never makes such a pair.

## Open Questions

- No local CEL evaluator exists for a Kubernetes ValidatingAdmissionPolicy. #9493 did not add one: its probe
  sends base Jobs only. A later change can add one, but it does not change this policy edit or its
  proof.

## Migration Plan

Argo CD applies the policy with its binding in sync wave `-1`. The change adds no setting, no
stored data and no rollback step. A policy that refuses a Job shows in the Service log and in
`devops_cli_service_job_create_refused`.
