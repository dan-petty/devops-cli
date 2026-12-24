# Design

## Context

See `proposal.md` for why the two guards fail open. The state that shapes the approach:

- `_apply_alone` (`src/devops_cli/infra/apply.py:684`) runs the agent guards at `apply.py:695-706`, and then reads the node for the apply itself at `apply.py:707-711`. Two `kubectl get node <name>` calls follow each other for the same name.
- `Cluster.is_control_plane` (`src/devops_cli/infra/nodes.py:566`) makes its own read and returns `False` on a problem or on an empty document. `Cluster.current_pod_node` (`nodes.py:575`) returns `None` for a read problem and for "no pod of that name". `Read` (`nodes.py:507`) holds only the document and a formatted problem text, so a caller cannot tell a missing object from a failed read.
- `_kubectl` (`nodes.py:546-560`) turns an exit code other than 0 into `Read(None, MESSAGES.infra.apply_kubectl_failed...)`, and a JSON parse error into `Read({}, None)`.
- The apply reports a stop at the step `first` of the host: `ApplyStep.DRAIN_CHECK`, or `ApplyStep.CORDON` for a host whose disruptive classes are all `service-restart-nodrain:<unit>` (`apply.py:693-694`).
- Offline tests drive the apply with a fake `kubectl` (`FakeCluster` of `tests/support/infra.py:604`). It answers `kubectl get pod <name>` for a pod it does not hold with exit code 1 and `pods "<name>" not found` (`tests/support/infra.py:692`), and it fails every read of a kind in `failing` (`tests/support/infra.py:706-707`). It cannot fail one read of one node, and it cannot answer that the pod of the process runs on a node.
- The `infra-apply` runner pod sets `POD_NAMESPACE` and holds `HOSTNAME` equal to its pod name (`k8s/devops/runner-sizes/base/cronjob-runner.yaml:96-98`), and its identity reads pods cluster-wide (`k8s/devops/infra-apply-rbac.yaml:34-36`). On a workstation `HOSTNAME` is the name of the machine and `POD_NAMESPACE` is unset, so the pod read is a `kubectl get pod <machine> -o json` that finds no object.

Sample source: `kubectl get pod <name> -o json` of a pod that does not exist prints `Error from server (NotFound): pods "<name>" not found`, the format of `StandardErrorMessage` in https://raw.githubusercontent.com/kubernetes/kubernetes/master/staging/src/k8s.io/kubectl/pkg/cmd/util/helpers.go and the message `%s %q not found` of `NewNotFound` in https://raw.githubusercontent.com/kubernetes/apimachinery/master/pkg/api/errors/errors.go. The first test of the pod read uses this capture: the fake's answer `pods "<name>" not found` is the text of that capture without the prefix.

## Goals / Non-Goals

**Goals:**

- A guard that cannot read the cluster stops the apply with the problem of the read, before any change to a node.
- The control-plane guard judges the document that the apply uses, and no second read of the node exists between the guard and the first change step.
- An agent apply on a workstation, and an agent apply in a pod whose read succeeds, behave as they do now.
- The two failed-read tests fail on the tree before the change.

**Non-Goals:**

- No change of the access levels, of the no-drain restart rule, of the health gate or of the step order of a host.
- No new text for a failed read: its reason is the text that `_kubectl` already builds (`MESSAGES.infra.apply_kubectl_failed`). Only a pod read that succeeds and gives no node has a new text, `MESSAGES.infra.apply_pod_no_node`.
- No change of the RBAC of the `infra-apply` runner and no change of the manifests of the runner pods.

## Decisions

### The apply reads the node once before the guards, and `is_control_plane` takes the document

`_apply_alone` calls `cluster.node(work.node)` one time, before the agent guards, and stops the host when `read.problem is not None or not read.document`, with the reason that the code gives today at `apply.py:708-710`. The agent guards then run on `read.document`. `Cluster.is_control_plane` becomes the pure function `is_control_plane(item: Mapping[str, Any]) -> bool` of `src/devops_cli/infra/nodes.py`, next to `node_problems` (`nodes.py:492`), and reads no cluster. The method is deleted: `git grep -n "is_control_plane" -- src/ tests/` shows only `nodes.py:566` and `apply.py:702`, so there is no other caller and no test double that subclasses `Cluster`.

The read of `apply.py:707` goes away, so the apply holds one document from the guard to `work.before = parse_node(read.document)` (`apply.py:711`). A host with no drain keeps the order of today: the node read, the guards, then the cordon at step `first` = `ApplyStep.CORDON`.

The agent guards move into the helper `_agent_stop(context, planned, work, document, first) -> _Stop | None` of `apply.py`, with `_Stop = tuple[ApplyStep, str]` that the file already defines (`apply.py:681`), so `_apply_alone` does not grow past the complexity cap of [Quality limits](../../../CONTRIBUTING.md#quality-limits). Today `_apply_alone` counts 7 and `current_pod_node` 5 of the cap of 10: a run of `uv run ruff check --select C901 --config <a copy of pyproject.toml with max-complexity 3> src/devops_cli/infra/apply.py src/devops_cli/infra/nodes.py` prints `C901 '_apply_alone' is too complex (7 > 3)` and `C901 'current_pod_node' is too complex (5 > 3)`.

### `current_pod_node` returns a result with `node` and `problem`

`PodNode(node: str | None, problem: str | None)` is a frozen dataclass beside `Read` and `Alerts` (`nodes.py:507`, `:520`), and `Cluster.current_pod_node() -> PodNode` returns it:

| Situation | `node` | `problem` |
| :--- | :--- | :--- |
| `NODE_NAME` is set | that value | None |
| neither `POD_NAME` nor `HOSTNAME` is set | None | None |
| `kubectl get pod` reports `pods "<name>" not found` for that pod | None | None |
| `kubectl get pod` stops for another reason | None | that problem |
| the document holds `spec.nodeName` | that node | None |
| the document holds no `spec.nodeName`, or the output is no JSON object | None | `apply_pod_no_node` |

`_agent_stop` stops the host at the step `first` with `pod.problem` as the reason when it is not None, and it compares `pod.node == work.node` for the own-node stop, which needs no `pod.node is not None` test because `work.node` is a string. `current_pod_node` has McCabe complexity 5 today, and the table adds three tests (the absent pod, `problem`, no node), so it stays under the cap.

### A pod that the cluster does not have is "this process runs in no pod"

The answer "no pod" has to cover a missing object, or the fix breaks the workstation case and the present tests. Evidence: `tests/commands/test_infra_apply.py:835` and `:864` set `HOSTNAME=docker-container-runner` and expect the control-plane stop, and the fake answers that pod read with exit code 1 (`tests/support/infra.py:692`); the fake answers no other read of `pod`. With every failed pod read as a problem, those two tests would stop on the pod read and an agent on a workstation, whose `HOSTNAME` is the name of the machine, would never apply a disruptive host: that is the acceptance criterion "An agent on a workstation, which runs in no pod, can still apply".

`Read` therefore gains `error: str = ""`, the error text of the failed command, and `current_pod_node` answers "no pod" only when that text contains `pods "<name>" not found` with the name of the pod that it read. A search for `not found` alone is too wide: a refusal can end in `RBAC: clusterrole.rbac.authorization.k8s.io "<role>" not found`, a path that the API server does not serve gives `the server could not find the requested resource` with the reason `NotFound`, and a missing namespace gives `namespaces "<namespace>" not found`. None of them says that the pod does not exist, so each one is a problem. The default keeps every other reader of `Read` as it is: `git grep -n "Read(" -- src/devops_cli/infra/` shows the three constructors of `nodes.py:550`, `:559` and `:560` only, and every caller reads `read.document` and `read.problem`. The node read keeps its present rule: a node that the cluster does not have is a problem at `apply.py:708-710`, which stops the host, as it does today. Only the pod read asks `read.error`; an apply cannot go on to drain a node the cluster does not have.

### The fake can fail one node read and can place the pod of the process

`FakeCluster` of `tests/support/infra.py` gains two fields:

- `failing_node_reads: dict[str, int]`: the number of reads of a node that fail, which each read counts down, and whose answer is exit code 1 with `error: the read of node "<name>" failed`. The test `_read_node_single` (`tests/support/infra.py:694`) reads the count before it answers. `failing` of `tests/support/infra.py:626` fails every read of a kind, so it cannot express "the first read fails and the next succeeds".
- `pod_nodes: dict[str, str]`: the node of a named pod. `_read_pod_single` (`tests/support/infra.py:687`) answers `{"metadata": {"name": <name>}, "spec": {"nodeName": <node>}}` for a name that it holds. Without it no test drives the `spec.nodeName` line of `current_pod_node`, which the change edits and which the changed-line coverage floor of `[tool.diff_cover]` counts.

The test of the single node read sets `lab.cluster.reads = True`, which records each read of a node as the step `get node <name>` (`tests/support/infra.py:704-705`), and asserts exactly that one step.

### Four new requirements, and the failing tests are a property of the pull request

The delta adds the four requirements that describe what the apply does. The issue also names a requirement that the two new tests fail on the code before the change. That is a property of this pull request, not of the product: no test that stays in the tree can assert how its own file behaved before the change, and the archived spec must hold scenarios that a test under `tests/` asserts against the merged tree. The proof goes in the tasks and in the check `fail-to-pass` of the pull request, which replays the new tests on the base (`.github/workflows/fail-to-pass.yml`).

## Rejected alternatives

- **Keep the read inside `is_control_plane` and stop on its read problem.** The issue requires one read before the guards, and two reads leave the window: `apply.py:707` then reads again and drains. Evidence: `apply.py:702` and `apply.py:707` are two calls of `cluster.node(work.node)`.
- **`is_control_plane(node: str)` reads the cluster again.** Same window as above; and the apply could hold a document that differs from the one the guard judged.
- **`is_control_plane(document | None)` reads when the document is absent.** A second read path stays open, and every caller can still reach the fail-open branch.
- **A typed exception from `current_pod_node`.** Every caller would catch it, and the module reads the cluster with `Read`, whose problem is a field (`nodes.py:507-511`); `Cluster.node_health` (`nodes.py:612-613`) already turns `read.problem` into a reported problem.
- **A sentinel string such as `<unknown>` for a failed pod read.** A sentinel can collide with a node name and holds no error text; the reason of the stop must name the cause (`apply.py:709`).
- **Every failed pod read stops the apply, with no "no pod" answer for a missing object.** It breaks `tests/commands/test_infra_apply.py:823-854` and `:874-897`, which run an agent with `HOSTNAME=docker-container-runner` against the fake at `tests/support/infra.py:692`, and it stops every agent apply on a workstation.
- **Read the pod with `kubectl get pods --field-selector metadata.name=<pod> -o json` instead of `kubectl get pod <pod>`.** An empty list is no pod and no error text is read, but it changes the verb of the guard from `get` on one pod to `list` (a wider RBAC need), and `FakeCluster._read_pods` (`tests/support/infra.py:655-664`) models only the `spec.nodeName` selector, so the fake would have to learn a second selector to answer a pod that exists.
- **A fifth requirement that the new tests fail on the code before the change.** See the last decision: no scenario of the archived spec asserts it.

## Risks / Trade-offs

- The guard now depends on the error text of `kubectl` for "no such pod". A future `kubectl` that words the error differently would make an agent on a workstation stop with a read problem. Mitigation: the text `Error from server (NotFound): pods "x" not found` is the stable form of the API error reason, `src/devops_cli/k8s/credentials.py:128` relies on it, and the stop is the safe direction: a person runs `devops infra apply` on a workstation.
- Inside a pod, a missing `POD_NAMESPACE` makes the pod read look in the `default` namespace and answer "no pod", which passes the own-node guard. Mitigation: the runner template sets `POD_NAMESPACE` (`k8s/devops/runner-sizes/base/cronjob-runner.yaml:98`) and sets no `NODE_NAME`, so the pod read is the guard of the step job; the help text of the command now says that a failed read stops the apply.
- The apply makes one `kubectl get node <name>` call fewer per host, so the count of node reads changes. The test `test_a_nodrain_restart_cordons_the_node_and_skips_the_drain` (`tests/commands/test_infra_apply.py:266`) sets `reads` and asserts the order of the steps after the run, not a count, so it keeps passing; the tests of `tests/commands/test_infra_node.py:117` run the node commands, which call neither guard. The new test counts the reads of node-3, as the requirement "One node read feeds the control-plane guard" says.

## Open Questions

None. `_kubectl` answers a document that it cannot parse with `Read({}, None)` (`nodes.py:558-559`), and both guards stop on it: the apply treats an empty node document as a problem (`apply.py:708`), and the pod read treats a document with no `spec.nodeName` as a problem.
