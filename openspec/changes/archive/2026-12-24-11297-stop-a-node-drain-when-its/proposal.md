# Proposal

## Why

An agent apply must stop before a drain of a control-plane node and before a disruptive change of the node of its own pod, but both guards answer "not such a node" when their `kubectl` read fails: `Cluster.is_control_plane` returns `False` on a read problem (`src/devops_cli/infra/nodes.py:566`) and `current_pod_node` returns `None`, the same value as "this process runs in no pod" (`nodes.py:575`). The apply then reads the node again (`src/devops_cli/infra/apply.py:707`) and drains it when that read succeeds, so one short API error is enough to break the requirement "Stop before own node and control-plane node" of `openspec/specs/infra-apply/spec.md` and the rule "Infra Repos" of `SECURITY.md` (#11297).

## What Changes

- The apply reads the node of a disruptive host one time before the agent guards. A read that has a problem stops the host at the step of the first change, `drain check`, or `cordon` for a host with no drain, with the read problem as the reason, and no node changes. That read replaces the second read at `apply.py:707`.
- The control-plane guard becomes the pure function `is_control_plane(item)` of `src/devops_cli/infra/nodes.py` and checks the document of that one read. It reads no cluster, so it cannot disagree with the apply.
- `Cluster.current_pod_node` returns `PodNode(node, problem)` in place of `str | None`. A `problem` stops an agent apply at that same step. A pod that the cluster does not have (`pods "<name>" not found`, such as the `HOSTNAME` of a workstation) is the answer "this process runs in no pod": no node and no problem. An agent on a workstation therefore still applies.
- `Read` of `src/devops_cli/infra/nodes.py` gains `error`, the error text of `kubectl`. Only the text that names the pod of the process as absent is the answer "no pod"; each other error text, and a pod read that gives no node, is a `problem`.
- `FakeCluster` of `tests/support/infra.py` gains `failing_node_reads` (the first reads of a node that fail) and `pod_nodes` (the node of a named pod), so an offline test drives a failed node read and a pod read that gives a node. The tests of the failed node read and of the failed pod read in `tests/commands/test_infra_apply.py` fail on the code before this change.
- The help of `devops infra apply`, the module docstring of `src/devops_cli/infra/apply.py`, the term of `CONTEXT.md` and the rule of `SECURITY.md` say that a read that has a problem stops the apply. `docs/commands/infra.md` and `docs/CLI_REFERENCE.md` follow from `devops docs generate`.
- Code deleted: `Cluster.is_control_plane`, a method that read the cluster to answer, and the return of a bare `None` of `Cluster.current_pod_node`.
- A consumer observes the change: an apply that continued now stops, and the report gives the read problem as the reason. The change therefore carries a spec delta for the capability `infra-apply`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None. The guards of the apply belong to the capability that already holds them.

### Modified Capabilities

- `infra-apply`: four ADDED requirements: "A failed node read stops an agent apply at drain check", "One node read feeds the control-plane guard", "A failed pod read stops an agent apply" and "An agent in no pod still applies". No present requirement changes: the requirement "Stop before own node and control-plane node" keeps its text, and the four new requirements say what the two guards do when their read has a problem. The proof that the two new tests fail on the code before the change goes in the tasks and in the check `fail-to-pass` of the pull request, because no scenario of the archived spec can assert it.

## Impact

- `src/devops_cli/infra/nodes.py` (`Read.error`, `_kubectl`, `is_control_plane`, `PodNode`, `current_pod_node`).
- `src/devops_cli/infra/apply.py` (`_apply_alone`, its docstring and the module docstring).
- `src/devops_cli/lang/en/help.py` (the help text `apply`).
- Tests: `tests/support/infra.py` (`FakeCluster`), `tests/commands/test_infra_apply.py` and `tests/infra/test_nodes.py`.
- Documents: `CONTEXT.md`, `SECURITY.md`, and the generated `docs/commands/infra.md` and `docs/CLI_REFERENCE.md`.
- `src/devops_cli/lang/en/messages.py` (`apply_pod_no_node`, the reason of a pod read that gives no node).
- No new dependency, no manifest and no cluster change. The identity of the `infra-apply` runner Job already reads pods cluster-wide (`k8s/devops/infra-apply-rbac.yaml:34-36`), and its pods set `POD_NAMESPACE` (`k8s/devops/runner-sizes/base/cronjob-runner.yaml:98`), so the pod read of the guard works in the cluster.

## Feasibility

**Premise verdict:** holds

The tree at the branch point holds the defect as the issue states it. The probes ran in this checkout (`openspec --version` 2.4.1, `uv run ruff --version` 0.17.8):

- `git grep -n "is_control_plane\|current_pod_node" -- src/ tests/` gives 4 lines only: the two definitions (`src/devops_cli/infra/nodes.py:566`, `:575`) and the two guard calls (`src/devops_cli/infra/apply.py:696`, `:702`). No test and no document names either.
- `src/devops_cli/infra/nodes.py:569-571`: `is_control_plane` reads the node with `self.node(node)` and returns `False` when `read.problem is not None`. `nodes.py:587-592`: `current_pod_node` reads the pod and returns `None` when the read has a problem, the same `None` that `nodes.py:582` gives when neither `POD_NAME` nor `HOSTNAME` is set.
- `src/devops_cli/infra/apply.py:695-711`: the two guards run first, then `read = cluster.node(work.node)` reads the node again and the drain steps start when that read succeeds (`apply.py:712-725`). So the first read of the guard and this read are two calls of `kubectl get node <name>`.
- The pod read fails today in tests that expect "no pod": `tests/commands/test_infra_apply.py:835` and `:864` set `HOSTNAME=docker-container-runner`, and `tests/support/infra.py:692` answers `kubectl get pod <name>` with `pods "<name>" not found` and exit code 1, which `nodes.py:588` reads as a problem and answers as `None`. The same happens on a workstation, where `HOSTNAME` is the name of the machine and no pod of that name exists. So the fix must keep a pod that does not exist as the answer "runs in no pod", or the workstation case and those tests break.
- `kubectl` prints the reason of a missing object as `Error from server (NotFound): pods "x" not found` (`StandardErrorMessage` of `kubectl`, `https://raw.githubusercontent.com/kubernetes/kubernetes/master/staging/src/k8s.io/kubectl/pkg/cmd/util/helpers.go:244-259`, with the message `%s %q not found` of `NewNotFound`, `https://raw.githubusercontent.com/kubernetes/apimachinery/master/pkg/api/errors/errors.go:145-155`). `src/devops_cli/k8s/credentials.py:128` reads that text the same way in this repository.
- The guards run in the `infra-apply` runner Job pod, where `HOSTNAME` is the pod name and `POD_NAMESPACE` is set (`k8s/devops/runner-sizes/base/cronjob-runner.yaml:96-98`), and its identity reads pods cluster-wide (`k8s/devops/infra-apply-rbac.yaml:34-36`). A pod read there finds its own pod; a refusal of that read is a real fault and must stop the apply.
- `_apply_alone` counts 7 of the McCabe cap of 10 and `current_pod_node` counts 5: with the cap set to 3, `uv run ruff check --select C901 --config <a copy of pyproject.toml with max-complexity 3> src/devops_cli/infra/apply.py src/devops_cli/infra/nodes.py` prints `C901 '_apply_alone' is too complex (7 > 3)` and `C901 'current_pod_node' is too complex (5 > 3)`. The new branches fit the limits (see [Quality limits](../../../CONTRIBUTING.md#quality-limits)).

## Existing Tool Considered

No open tool or library stops an apply on a failed node or pod read: the search of the alternatives check of the item found only the general `kubectl drain` pages, and the need is inside the guard code of this repository. The change edits the two guards instead. Written cost: about 5k tokens to write, keep and fix until it matches a tool, and under 1 hour of elapsed time. Internal code deleted: the method `Cluster.is_control_plane` (`src/devops_cli/infra/nodes.py:566-573`) and the second read of the node at `src/devops_cli/infra/apply.py:707`, which the one read of the guard replaces.
