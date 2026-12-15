# Design

## Context

`proposal.md` gives the defect and its evidence. Six facts of this tree shape the approach:

- The container list of `k8s/devops/roadmap-service/deployment.yaml` holds one container, `service` (`:74`), with a `livenessProbe` on `/healthz` (`:208`) and a `readinessProbe` on `/readyz` (`:214`). `git grep -n "startupProbe" -- k8s` prints 2 lines of `k8s/devops/roadmap-service/admissionpolicy.yaml` (`:134`, `:136`), which forbid a probe on a runner Job container, so no manifest of the tree defines a `startupProbe` today. `.kube-linter.yaml` includes only the probe checks `no-liveness-probe` and `no-readiness-probe`, so a startup probe meets the lint.
- `_open_start_gate` (`src/devops_cli/server/service.py:1009`) leaves its `while` loop through `break` when the pod holds the Lease (`:1014`) or when `state.require_sentinel()` returns (`:1017`), and it logs one message after the loop (`:1032`). The `else` of the loop (`:1029`) returns when the stop event is set.
- The live Loki query and the existing test find the line by the prefix `start gate of the Service opened` (`tests/server/test_service_start_gate.py:138`), and the scenario "The live release" of `roadmap-state/store` names the same prefix.
- The gate keeps `/healthz` at 200 while it waits: `tests/server/test_service_start_gate.py:118` asserts `/readyz` 503 with `/healthz` 200, and `/healthz` answers while the state read runs in its worker thread (the requirement "One pod of the Service holds the rows"). So a startup probe on `/healthz` succeeds while the gate holds the pod.
- `k8s/devops/roadmap-service/admissionpolicy.yaml:134` forbids probes on the three containers of a runner Job and states nothing about the Service container, so the admission policy does not change.
- The `A missing sentinel` bullet is `docs/CLUSTER.md:371`, and `k8s/README.md:256` gives the same case in the row of `ValkeyRoadmapSentinelMissing`.

## Goals / Non-Goals

**Goals:**

- The first liveness probe of a container comes after uvicorn listens.
- One start-gate line that names its one condition, under the prefix that the existing query uses.
- The runbook says what a missing sentinel right after a rollout means.

**Non-Goals:**

- No change of the start gate itself: its two conditions, its 5-second read (`CONST_SERVICE_START_GATE_RETRY_SECONDS`) and its one-time open stay.
- No change of `/healthz`, of `/readyz`, of the readiness probe or of the liveness thresholds.
- No work on the liveness timeout of the event-loop stall, which #9422 covers.

## Decisions

1. **The startup probe reads `/healthz` port 8000 with `initialDelaySeconds: 12`, `periodSeconds: 2`, `failureThreshold: 15` and `timeoutSeconds: 1`, and the liveness delay goes to 0.** The first startup probe comes 12 seconds after the container start, which is the slowest measured start of 10 seconds to Ready plus 2 seconds of margin. The 15 failures at 2 seconds each restart a container that does not listen in about 42 seconds. `livenessProbe.initialDelaySeconds: 0` is right because the startup probe holds the liveness probe: a delay of 5 would add 5 seconds to the first probe after the startup success. The readiness probe keeps its delay of 5 seconds, which costs nothing while the startup probe holds it.
2. **The prefix stays, and the condition is the only part that differs.** Each message starts with `The start gate of the Service opened, and the pod reports ready:` as the one message of #9468 does. So the Loki query `{namespace="devops"} |= "start gate of the Service opened"` and the existing test keep their matches, and a reader of the changelog finds the same line.
3. **The Lease message names the Lease and says that the pod did not read the sentinel; the sentinel message names the key and the `EXISTS` result.** The acceptance criteria say that the line names one condition and not both, and one test for each message asserts that it names its own condition and not the other. So the Lease message says "the sentinel" and holds no `roadmap:v1:sentinel`, and the sentinel message holds no Lease name. A live checker then reads the condition from one line, without the next Lease line.
4. **Each condition opens the gate through one helper, `_open_gate(message)`, which sets `_ready` and logs the message at INFO.** The two points that `break` today call it and then return, so no flag variable carries the condition out of the loop, which mypy strict cannot narrow, and no table maps a condition to a message. The `while ... else` of the loop goes away, because the loop then ends only on the stop event. The helper keeps the nesting of `_open_start_gate` under the cap of 10 (`[tool.ruff.lint.mccabe] max-complexity`).
5. **The messages are `start_gate_opened_by_lease` and `start_gate_opened_by_sentinel`, and `start_gate_opened` is deleted.** The names state the condition, as the other messages of `src/devops_cli/lang/en/messages.py` state their event. `start_gate_waits` and `start_gate_failed` do not change.
6. **The sentence goes into the existing `A missing sentinel` bullet, after its first sentence.** The bullet already gives the steps of a missing sentinel, and `k8s/README.md:256` gives the same case, so the sentence joins the case that the row names instead of a second section.
7. **The tests come first, in `tests/server/test_service_start_gate.py`, one for each condition.** Each test reads the INFO records of the run and asserts the one open line: the sentinel test holds `roadmap:v1:sentinel` and `EXISTS` and neither `roadmap-service-rows` nor `Lease`; the Lease test holds `roadmap-service-rows` and the words of "did not read the sentinel", and no `roadmap:v1:sentinel`. Both fail on the base, because the one message of the base names the key and the Lease in either case and holds no `EXISTS`.

## Rejected alternatives

- **Raise `livenessProbe.initialDelaySeconds` to 12 and add no startupProbe.** `docs/guidelines/kubernetes.md:85` says that a container with a slow start gets a startup probe and not a long initial delay of its liveness probe, and RL2 of `docs/SERVICE_PATTERNS.md` asks for the same. A fixed delay also leaves a blind window after each start, and the issue asks for the probe.
- **A startupProbe that reads `/readyz` or the sentinel.** ADR 0068 rejects a startup probe that acts as the start gate (`docs/adr/0068-releases-of-the-roadmap-service-wait-for-the-store-sentinel.md:32`), because the kubelet restarts the container and no pod takes the webhooks when no old pod runs. `tests/server/test_service_start_gate.py:118` shows `/readyz` at 503 while the gate waits, so such a probe would restart each pod that waits at the gate after about 42 seconds.
- **One message with a condition field.** The line is plain text that a person reads in Loki, and a field adds a format that the readers must parse. The existing test finds the line by the prefix (`tests/server/test_service_start_gate.py:138`), and the acceptance criteria ask for a line that names one condition in words.
- **A second line next to `start_gate_opened`.** Two lines for one open make the line of the condition a second lookup, and the acceptance criterion counts the lines of the start-gate query.
- **Set `readinessProbe.initialDelaySeconds` to 0 too.** The startup probe already holds the readiness probe, so the change alters no observable behavior, and the issue asks for the liveness delay alone.
- **A new section in `docs/CLUSTER.md`.** `docs/CLUSTER.md:371` already holds the steps of a missing sentinel and `k8s/README.md:256` gives the case, so a new section repeats the bullet.

## Risks / Trade-offs

- A start whose gate ends with an error restarts later: the 15 startup probes reach about 41 seconds, where the 3 liveness probes reach about 26 seconds (`initialDelaySeconds: 5`, `periodSeconds: 10`, and the default `failureThreshold: 3`). The pod stays unready and unhealthy until the restart either way, and such an error is a fault of the code.
- The values 12/2/15/1 come from two measured starts (10 seconds to Ready, 6.4 seconds to listen). A slower node start would restart the container. About 42 seconds is 4 times the slowest measured start, and a restart is the correct answer of the kubelet to a container that does not listen.
- A `/healthz` that answered before uvicorn serves its routes would open the startup probe early. `/healthz` is a route of the same app, so it answers only after the server listens (`tests/server/test_server_service.py:741`).
