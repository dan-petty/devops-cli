# Design

## Decisions

- **The egress policy of namespace `devops` is the control of TCP 3000 of the browser server.** The ingress policy `browser-clients` of namespace `research` is a file of `dan-petty/homelab`, and it admits each pod of namespace `devops` because kube-router refuses a peer that combines a `namespaceSelector` and a `podSelector` with `ports:` (`k8s/devops/networkpolicy.yaml:64-67`, and `docs/agent/archive/calibration-records.md:167`). The egress rules of namespace `devops` are the files of this repository, so the change narrows them: `browser-check-client` selects the label `browser-client: "true"` in place of `app.kubernetes.io/name: devops-cli-job` (`k8s/devops/networkpolicy-research.yaml:89-91`), and `roadmap-service-to-browser` adds the same label beside `app.kubernetes.io/name: roadmap-service` (`:63-65`). A pod of namespace `devops` with no `browser-client` label then gets no egress rule to the port, and kube-router drops its connect.
- **Each of the 2 egress policies to TCP 3000 of namespace `research` selects the label.** `grep -c 'port: 3000' k8s/devops/networkpolicy-research.yaml` prints 2, so the set of acceptance criterion 1 holds two members, and the plan restricts both. The label `browser-client: "true"` alone is the selector of `browser-check-client`, because the pods that need the port carry it: the check Job pod gets it from `labels={BROWSER_CLIENT_LABEL: BROWSER_CLIENT_LABEL_VALUE}` (`src/devops_cli/commands/k8s/browser_check.py:91`) and the pod template of Deployment `roadmap-service` sets it (`k8s/devops/roadmap-service/deployment.yaml:38`). The label probe pod carries only `app.kubernetes.io/name: devops-cli-job` (`src/devops_cli/k8s/browser_check.py:116-119`), so the policy refuses it.
- **The comments of the two policies state the egress control.** `k8s/devops/networkpolicy-research.yaml:1-5` becomes:

  ```
  # The roadmap Service and the pod of a stage Job call SearXNG in namespace research on TCP 8080
  # (#3924, #5483). The roadmap Service and the pod of the browser check Job call the browser server
  # in namespace research on TCP 3000 (#8050, #8122), and each of those two egress policies selects
  # the label `browser-client: "true"`. These policies add to `devops-default-perimeter-egress`,
  # which gives none of those ports. A runner Job pod gets neither port.
  ```

  `:53-54` becomes:

  ```
  # The roadmap Service calls the browser server in namespace research on TCP 3000 (#8050). This
  # egress selects the pod of the Service, which carries the label `browser-client: "true"`.
  ```

  and `:77-80` becomes:

  ```
  # The browser check runs in a Job of this namespace and calls the browser server in namespace
  # research on TCP 3000 (#8122). This egress selects the pods with the label
  # `browser-client: "true"` only, which are the pod of the browser check Job and the pods of
  # `roadmap-service`. The label probe pod carries no `browser-client` label, so it gets no egress
  # to the port and must get `ECONNREFUSED` on TCP 3000.
  ```
- **The comments of the ConfigMaps and of the Deployment name the egress policies.** `k8s/devops/configmap.yaml:147-148` and `k8s/devops/configmap-sandbox.yaml:145-146` become:

  ```
      # The Playwright browser server in namespace research, which loads a web page for its text. It
      # has no login: the egress policies of namespace devops select the pods that reach it.
  ```

  `k8s/devops/roadmap-service/deployment.yaml:36-37` becomes:

  ```
          # The egress policies of namespace devops select a pod with this label to reach the browser
          # server (#8050; docs/CLUSTER.md, Browser server).
  ```

  The label at `:38` stays.
- **`docs/CLUSTER.md` states the two controls, in the Access bullet and in The check bullet.** The Access bullet (`docs/CLUSTER.md:234`) keeps the sentence `The server has no login, so NetworkPolicy alone controls who connects.` It replaces the 4 sentences `The policies of the base and of the homelab overlay admit a pod with the label `browser-client: "true"`.`, `The pods of `roadmap-service` carry the label, and `roadmap-service-to-browser` in `k8s/devops/networkpolicy-research.yaml` gives them the egress.`, `The pod of the browser-check Job carries the label too, and `browser-check-client` in that file gives it the egress.` and `Any other Job pod cannot connect.` with:

  ```
  The ingress policies of the server in namespace `research` admit each pod of namespace `devops`, and the egress policies of namespace `devops` select the pods that reach it. `roadmap-service-to-browser` and `browser-check-client` in `k8s/devops/networkpolicy-research.yaml` admit TCP 3000 to a pod with the label `browser-client: "true"` only. The pods of `roadmap-service` carry the label, and so does the pod of the browser-check Job. Any other pod of namespace `devops` gets no egress to the port, and the label probe pod of the check has none.
  ```

  The sentences that follow, from `A process of a node can connect.` to the end of the bullet, stay. The check bullet (`:240`) replaces the sentence ``The ingress policy of the server must refuse that connect, so `ECONNREFUSED` is a pass.`` with:

  ```
  The egress policies of namespace `devops` give TCP 3000 to a pod with the label `browser-client: "true"` only, so the connect of that pod must be refused and `ECONNREFUSED` is a pass.
  ```

  Each bullet stays on its one line, as the file holds each bullet on one line.
- **The failure message names the egress policies.** `src/devops_cli/lang/en/messages.py:873-877` becomes:

  ```python
  browser_check_label_probe_failed: str = (
      "A pod with no {label} label opened TCP 3000 of the browser Service ({detail}). The egress "
      'policies of namespace devops must select the pods that carry the label {label}: "{value}" '
      "and no other pod."
  )
  ```

  The placeholders `{label}`, `{value}` and `{detail}` stay, so the call site (`src/devops_cli/commands/k8s/browser_check.py:104-111`) changes no line.
- **The help and the docstrings of the check name the egress policies.** The help (`src/devops_cli/commands/k8s/browser_check.py:123-130`) replaces ``and that connect must be refused.`` with ``and that connect must be refused, because the egress policies of namespace devops give the port to a pod with the label browser-client only.`` The module docstring (`src/devops_cli/k8s/browser_check.py:17-21`) replaces ``Service: the ingress policy of the browser server must refuse the connect.`` with ``Service: the egress policies of namespace `devops` give the port to a pod with the label `browser-client: "true"` only, so the connect must be refused.`` The comment at `:46` becomes ``# The label that the egress policies of namespace `devops` select for the browser port, and the value that it carries.`` The docstring of `label_probe_labels` (`:116-118`) replaces ``so the ingress policy of the browser server must refuse the connect.`` with ``so the egress policies of namespace `devops` give the probe no egress to TCP 3000 of the browser Service.``
- **The generated documents are regenerated, not edited.** `uv run devops docs generate` writes `docs/CLI_REFERENCE.md:152-158` and `docs/commands/k8s.md:635-641` from the command help, and `uv run devops docs check` fails on a page that is not the output of its generator.
- **Two assertions prove the message and the help.** `tests/commands/k8s/test_k8s_browser_check.py` extends `test_the_unlabeled_probe_that_connects_exits_one` (`:171-184`) with `"egress policies of namespace devops" in output`, and adds one case that runs `k8s browser-check --help` and asserts the same phrase. Both fail on the base, whose message names the ingress policy of the server and whose help names no control. The other texts of the change are comments and docstrings, which no consumer observes, so they get no test.

## Rejected alternatives

- **Add a `podSelector` to the ingress peer `browser-clients` of namespace `research`.** The peer would hold a `namespaceSelector` and a `podSelector` with `ports:`, and kube-router refuses that form (`k8s/devops/networkpolicy.yaml:64-67`), so the rule would admit no pod. The file is also outside this repository: `git grep -ln -F 'browser-clients' -- k8s/ docs/` prints 0 files.
- **Correct only the texts.** The egress policy would keep a path from each Job pod of the namespace to a server with no login, and the label probe of `devops k8s browser-check` would keep opening its connect, so the live check of acceptance criterion 3 cannot pass (`src/devops_cli/commands/k8s/browser_check.py:104-111`).
- **Narrow `browser-check-client` alone, and leave `roadmap-service-to-browser` selecting `app.kubernetes.io/name: roadmap-service`.** The count of egress policies to TCP 3000 of namespace `research` is 2 (`grep -c 'port: 3000' k8s/devops/networkpolicy-research.yaml`), and one of them would then give the port to a pod that carries no `browser-client` label, so acceptance criterion 1 would not hold for every member of the set.
- **Select `app.kubernetes.io/name: devops-cli-job` and `browser-client: "true"` on `browser-check-client`.** The pair selects no pod that the one label does not select today, because the check Job pod carries both labels (`src/devops_cli/commands/k8s/browser_check.py:91`) and the probe pod carries neither (`src/devops_cli/k8s/browser_check.py:116-119`). It would also refuse the relay pod that #5348 plans, which reaches the port with the label `browser-client: "true"` and no Job label. The one label states the control in one place.
- **Add a test that reads the selector of the policy.** The owner decision of 2026-11-16 refuses a test of a manifest value (acceptance criterion 4 of the issue), and `openspec/config.yaml` refuses a scenario that names a test which reads a manifest. `uv run devops k8s lint k8s/devops`, `uv run devops k8s validate k8s/devops/networkpolicy-research.yaml` and the live `uv run devops k8s browser-check` are the proofs instead.
