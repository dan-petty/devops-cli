# Proposal: #8447

## Why

The browser server of namespace `research` has no login, so NetworkPolicy alone controls who reaches TCP 3000 of it (#8447). The documents and the comments of this repository say that the ingress policy of that server admits only a pod with the label `browser-client: "true"`, and that any other Job pod cannot connect (`docs/CLUSTER.md:234`, `:240`). Neither sentence holds. The ingress policy `browser-clients` of namespace `research` (`k8s/research/networkpolicy-clients.yaml` of `dan-petty/homelab`) admits each pod of namespace `devops`, and its comment gives the reason: kube-router refuses a peer that holds a `namespaceSelector` and a `podSelector` with ports, so the egress policies of namespace `devops` limit which pods reach each port. The egress policy `browser-check-client` (`k8s/devops/networkpolicy-research.yaml:81-101`) gives TCP 3000 of namespace `research` to each pod with the label `app.kubernetes.io/name: devops-cli-job`. The label probe of `devops k8s browser-check` starts such a pod with no `browser-client` label (`src/devops_cli/k8s/browser_check.py:116-119`), so its connect opens and the command stops with `browser_check_label_probe_failed` (`src/devops_cli/commands/k8s/browser_check.py:104-111`). Each Job pod of the namespace therefore reaches a server with no login.

## What Changes

- `k8s/devops/networkpolicy-research.yaml`: `browser-check-client` selects the label `browser-client: "true"` in place of `app.kubernetes.io/name: devops-cli-job`, and `roadmap-service-to-browser` adds the same label beside `app.kubernetes.io/name: roadmap-service`. Each egress policy to TCP 3000 of namespace `research` in this base then selects a pod that carries the label, and a pod with no label gets no egress to the port.
- The comments of that file (`:1-5`, `:53-54`, `:77-80`) say that the egress policies of namespace `devops` select the pods that reach the server.
- The comments of `k8s/devops/configmap.yaml:147-148`, `k8s/devops/configmap-sandbox.yaml:145-146` and `k8s/devops/roadmap-service/deployment.yaml:36-37` say the same. The label `browser-client: "true"` of the pod template stays (`k8s/devops/roadmap-service/deployment.yaml:38`).
- `docs/CLUSTER.md:234` (Access) and `:240` (The check) say that the ingress policies of the server admit each pod of namespace `devops`, and that the egress policies of the namespace select the pods that reach it.
- The message `browser_check_label_probe_failed` (`src/devops_cli/lang/en/messages.py:873-877`), the help of `devops k8s browser-check` (`src/devops_cli/commands/k8s/browser_check.py:123-130`) and the prose of `src/devops_cli/k8s/browser_check.py:17-21`, `:46` and `:116-118` name the egress policies of namespace `devops` as the control.
- `docs/CLI_REFERENCE.md` and `docs/commands/k8s.md` are regenerated from the command help with `uv run devops docs generate`.
- `tests/commands/k8s/test_k8s_browser_check.py` asserts the new message and the new help. The other texts change no behavior, so they get no test.
- The change carries a delta: a message, a command help, the policies and a document are observable. The owner decision of 2026-11-16 refuses a test that reads a manifest value, so each manifest scenario names a validator command or the live check, and no scenario names a test that reads the file.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-network-policies`: MODIFIES the requirement "Egress to the browser on TCP 3000", so `browser-check-client` admits the port to the pods with the label `browser-client: "true"` only; ADDS the requirement "The roadmap Service egress to the browser server selects its pod", so `roadmap-service-to-browser` selects the label too; and ADDS the requirement "The cluster document names the egress control of the browser server".
- `k8s-browser-check`: MODIFIES the requirement "A pod with no browser client label is refused", so the failure message and the help of the command say that the egress policies of namespace `devops` select the pods that reach the server.

## Impact

- Manifests: `k8s/devops/networkpolicy-research.yaml`; the comments of `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml` and `k8s/devops/roadmap-service/deployment.yaml`.
- Source texts: `src/devops_cli/lang/en/messages.py`, `src/devops_cli/k8s/browser_check.py`, `src/devops_cli/commands/k8s/browser_check.py`.
- Documents: `docs/CLUSTER.md`, and the generated `docs/CLI_REFERENCE.md` and `docs/commands/k8s.md`.
- Tests: `tests/commands/k8s/test_k8s_browser_check.py` gains one assertion and one case.
- No dependency, no new setting and no new command or option.
- The live cluster: Argo CD syncs the two policies with Application `devops` after the release, and the label probe of `devops k8s browser-check` then gets no connection. The ingress policy of namespace `research` stays as it is, and no file of this repository holds it.

## Feasibility

The premise holds against this checkout:

- The egress policy is the control of the port in this base: `browser-check-client` selects `app.kubernetes.io/name: devops-cli-job` (`k8s/devops/networkpolicy-research.yaml:89-91`) and admits namespace `research` on TCP 3000 (`:94-101`). The file comment at `:1-5` says that these policies add to `devops-default-perimeter-egress`, which gives no such port, and `git grep -n -F 'kubernetes.io/metadata.name: research' -- k8s/devops` prints 4 lines, all in that file, so no other policy of the base admits a pod to the namespace.
- The set that acceptance criterion 1 names is the egress policies to TCP 3000 of namespace `research` in namespace `devops`, and `grep -c 'port: 3000' k8s/devops/networkpolicy-research.yaml` prints 2. The plan decides both members: `browser-check-client` is restricted to `browser-client: "true"`, and `roadmap-service-to-browser` (`:55-75`, today `app.kubernetes.io/name: roadmap-service`) adds the label. The rule at `k8s/devops/mcp-server/networkpolicy.yaml:73` names TCP 3000 of namespace `monitoring`, so it is no member of the set.
- The pods that need the port carry the label: the check Job passes `labels={BROWSER_CLIENT_LABEL: BROWSER_CLIENT_LABEL_VALUE}` to `execute_job` (`src/devops_cli/commands/k8s/browser_check.py:91`), and `tests/commands/k8s/test_k8s_browser_check.py:102-130` holds the Job label and the pod label. The pod template of Deployment `roadmap-service` sets `browser-client: "true"` (`k8s/devops/roadmap-service/deployment.yaml:38`).
- The pod that must lose the port carries no label: `label_probe_labels` returns `{JOB_NAME_LABEL: JOB_NAME_LABEL_VALUE}` (`src/devops_cli/k8s/browser_check.py:116-119`), held by `tests/k8s/test_browser_check.py:177-183`.
- The manifests parse today: `uv run devops k8s lint k8s/devops` exits 0 with `Kube-linter audit passed: no security warnings`, and `uv run devops k8s validate k8s/devops/networkpolicy-research.yaml` exits 0 with `All Kubernetes manifests ... are valid schemas`.
- The census of the texts that the issue names: `git grep -n -F 'browser-client' -- docs/ k8s/ src/` prints 19 lines, and `git grep -n -i -F 'ingress' -- docs/CLUSTER.md k8s/devops src/devops_cli/k8s/browser_check.py src/devops_cli/commands/k8s/browser_check.py src/devops_cli/lang/en/messages.py` prints 40 lines. The union holds 11 texts that state that the ingress of the browser server is the control of TCP 3000, and the plan corrects each one: `docs/CLUSTER.md:234`, `:240`, `k8s/devops/configmap.yaml:148`, `k8s/devops/configmap-sandbox.yaml:146`, `k8s/devops/roadmap-service/deployment.yaml:36`, `k8s/devops/networkpolicy-research.yaml:78-79`, `src/devops_cli/k8s/browser_check.py:21`, `:46`, `:118`, and `src/devops_cli/lang/en/messages.py:874-876`. Four of the 19 lines are the generated `docs/CLI_REFERENCE.md:153-158` and `docs/commands/k8s.md:636-641`, which the generator rewrites; two are the help at `src/devops_cli/commands/k8s/browser_check.py:124` and `:129`, which the plan rewords to name the egress policy; the other 7 name the label and stay.
- The line numbers of the issue moved with the file: the issue names `docs/CLUSTER.md:231` and `:236`, and the Access bullet is at `:234` and The check bullet at `:240` in this checkout. The issue names `k8s/devops/networkpolicy-research.yaml:84-101` for the policy, and its `metadata` starts at `:84` while its comment starts at `:77`.
- The commands of the issue are current, except the ones of its refine block: `uv run devops ci --check --only k8s` and `uv run devops ci --check --only docs` print `Error: No such command 'ci'`, because #8578 deleted `devops ci`. The plan uses the commands that this checkout holds: `uv run devops k8s lint k8s/devops`, `uv run devops k8s validate <path>`, `uv run devops docs check` and the pre-commit hooks of `make lint`.
- The refine block asks for a new issue title so that the plan title fits the limit of 60 characters after the colon. No retitle is needed: `plan_texts` cuts the summary to `title_room` at a word boundary (`src/devops_cli/roadmap/stage/stage_candidate.py:61-68`, `:87-93`, #8489), and `SUMMARY_MAX_CHARS` is 60 (`src/devops_cli/roadmap/pull_form.py:34`). The change folder keeps the slug of the current title.
- Not checked, because it is outside this repository: the ingress policy `browser-clients` of namespace `research` and the state of the live cluster. `git grep -ln -F 'browser-clients' -- k8s/ docs/` prints 0 files, so this checkout holds no copy of that policy. The live check of acceptance criterion 3 proves the control after the merge.

## Existing Tool Considered

Kubernetes supplies the whole mechanism, and the repository already uses it: a NetworkPolicy `podSelector` selects the source pods of an egress rule, and the CNI of the cluster, kube-router, enforces it. The alternatives check of 2026-12-04 in the issue gives the verdict `in-use` for kube-router (https://github.com/cloudnativelabs/kube-router, Apache-2.0) and lists no lack. The limitation that rules out the ingress change is the one that this base already lives with: kube-router refuses a peer that combines a `namespaceSelector` and a `podSelector` with `ports:` (`k8s/devops/networkpolicy.yaml:64-67`, and `docs/agent/archive/calibration-records.md:167`). The change builds no code, so it costs 0 tokens and 0 minutes to build, keep and fix. It deletes no internal code.
