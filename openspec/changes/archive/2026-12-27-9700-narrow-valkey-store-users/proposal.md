# Proposal: Narrow the agent, router and sweep store users

## Why

#9691 gave the users `agent`, `router` and `sweep` of `valkey-roadmap` a pattern for each of the nine brain kinds that held the memory before the durable entries, so that old code kept its rights during the migration. The migration is live (#9689, #9691, #9693 and #9695). Most of these rights have no reader and no writer now, and `SECURITY.md` (Cleanup after a migration) says that an agent removes an old object after the new one passes its check.

## What Changes

- `agent` holds `%R~roadmap:pause` only. It loses the nine old kinds.
- `router` loses the nine old kinds. Its coordination rights stay as they are.
- `sweep` keeps read-only `brain-item*` and `brain-tool*` of the old kinds, and loses the other seven. Its coordination rights and its rights of #9691 stay as they are.
- The lines of `default`, `brain`, `brainmcp` and `metrics` do not change.
- The ACL scenarios and their record prove each refusal and each kept right on a real `valkey-server` 9.2.2, with the read of a brain digest as `sweep`.
- `docs/CLUSTER.md`, `docs/roadmap/alternatives.md` and four comments name the users that hold a brain key now.
- The change fits one pull request.

Difference from the refined design of #9700: that design keeps the four index kinds for `router`, and this change takes them away, because the Service pod runs no round and has written no brain key since 2026-12-22. The refined design also gives `sweep` a write on `brain-deny*`: `sweep` keeps its read of the denies, as #9691 decided.

Difference from the check in #9700: the issue asks for one run of each of the six WorkflowTemplates that send `agent`. Today four templates send it: `grade-check`, `outcome-fit`, `project-review` and `roadmap-usage-errors`. The step before the merge waits only for `project-review`, because each of the four reads only the pause as `agent`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-state/store`: the lines of `agent`, `router` and `sweep` in the aclfile.
- `project-brain/index`: neither `router` nor `agent` holds a kind of the brain index. The requirement also said that no Job template gets a key of the store. That is false since #4563: the containers `prepare` and `publish` of a Job log in as `sweep`, and only its container `agent` gets no key.

## Impact

- `ROADMAP_STATE_VALKEY_ACL_TEMPLATE` in `src/devops_cli/k8s/cluster_secrets.py`, and Secret `devops/valkey-roadmap-auth` in the cluster. The passwords do not change.
- A push of the Secret restarts `deployment/valkey-roadmap` and `deployment/roadmap-service`. It can run before the merge, because the running release needs none of the removed rights.
- A rollback of the image to a release before v0.411.0 needs the old aclfile again, because the Service pod of those releases can run a round and write the index as `router`.

## Feasibility

**Premise verdict:** holds, with one difference for `router`.

- The cluster runs v0.449.2 (`targetRevision` of Application `devops`), which holds #9693 and #9695. The search ran on this tag and on `main`, with the same result: `git grep -nE "brain-(item|tool|ref|sync|events|proposal|insight|judged|run)" <ref> -- src k8s`, and a list of each module that imports a builder of such a key.
- `brain-events`, `brain-proposal` and `brain-insight` have no reader and no writer. `brain-judged`, `brain-run`, `brain-sync` and `brain-ref` have only `brain` and `brainmcp`.
- One reader remains for `sweep`: the container `prepare` of WorkflowTemplate `roadmap-alternatives` reads `brain-item` and `brain-tool` for the brain digest (`read_digest`).
- The writer of the index is the pod of WorkflowTemplate `roadmap-sweep`, which logs in as `brain` for it. In the live metrics, `devops_cli_brain_entries` came from job `roadmap-service` for the last time on 2026-12-22 at 04:22 UTC. At 04:31 UTC the environment repository moved the cluster to v0.410.0, whose sweep Workflow runs the rounds (#10978). Release v0.411.0 removed the rounds from the Service (#10994).
- The Service process reaches no function that runs a round. A failed submit of a Workflow gives HTTP 500, and no round runs in the pod.

## Existing Tool Considered

The key patterns `~` and `%R~` of the Valkey ACL cover the need. `devops k8s push-secrets` builds and pushes the aclfile, and `devops k8s valkey-roadmap-check` proves it. The change adds no code apart from the lines of the template.
