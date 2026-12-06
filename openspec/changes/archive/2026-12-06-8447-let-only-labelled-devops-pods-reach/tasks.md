# Tasks

## 1. The failure message and the help name the egress control

Kind: behavior.

- [x] 1.1 In `tests/commands/k8s/test_k8s_browser_check.py`, add `"egress policies of namespace devops" in output` to the assertion of `test_the_unlabeled_probe_that_connects_exits_one` (`:171-184`), and add `test_the_help_names_the_egress_policies_of_the_devops_namespace`, which runs `_check(cli, "--help")` and asserts the same phrase in the output. Both assertions fail on the base, whose message names the ingress policy of the server and whose help names no control.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_browser_check.py`
- [x] 1.2 Replace the message `browser_check_label_probe_failed` (`src/devops_cli/lang/en/messages.py:873-877`) and the help of `k8s_browser_check` (`src/devops_cli/commands/k8s/browser_check.py:123-130`) with the texts of the design, so both say that the egress policies of namespace `devops` select the pods that reach the browser server. The call site (`src/devops_cli/commands/k8s/browser_check.py:104-111`) keeps its placeholders and changes no line.
  - Verification: `$ uv run pytest -n 4 tests/commands/k8s/test_k8s_browser_check.py`
  - Verification: `$ ! git grep -n -F "policy of the browser server must admit the pods" -- src/`
- [x] 1.3 Run `uv run devops docs generate`, and keep `docs/CLI_REFERENCE.md` and `docs/commands/k8s.md` as it writes them.
  - Verification: `$ uv run devops docs generate`
  - Verification: `$ uv run devops docs check`

## 2. The egress policies select the label

Kind: manifests.

- [x] 2.1 In `k8s/devops/networkpolicy-research.yaml`, add `browser-client: "true"` to the `podSelector` of `roadmap-service-to-browser` (`:63-65`), replace the `podSelector` of `browser-check-client` (`:89-91`) with the one label, and write the comment above `apiVersion` (`:1-5`), the comment above `roadmap-service-to-browser` (`:53-54`) and the comment above `browser-check-client` (`:77-80`) as the design gives them.
  - Verification: `$ uv run devops k8s validate k8s/devops/networkpolicy-research.yaml`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 3. The manifest comments and the source prose name the egress control

Kind: documents.

- [x] 3.1 Write the comments of `k8s/devops/configmap.yaml:147-148`, `k8s/devops/configmap-sandbox.yaml:145-146` and `k8s/devops/roadmap-service/deployment.yaml:36-37` as the design gives them, and keep the label `browser-client: "true"` at `k8s/devops/roadmap-service/deployment.yaml:38`.
  - Verification: `$ ! git grep -n -F "admits only a pod with the label browser-client" -- k8s/`
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [x] 3.2 Write the module docstring (`src/devops_cli/k8s/browser_check.py:17-21`), the comment at `:46` and the docstring of `label_probe_labels` (`:116-118`) as the design gives them.
  - Verification: `$ ! git grep -n -i -F "ingress policy of the browser server" -- src/`
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_browser_check.py tests/commands/k8s/test_k8s_browser_check.py`

## 4. The cluster document names the egress control

Kind: documents.

- [x] 4.1 Write the Access bullet (`docs/CLUSTER.md:234`) and The check bullet (`:240`) as the design gives them, each on its one line.
  - Verification: `$ ! git grep -n -F "The ingress policy of the server must refuse that connect" -- docs/CLUSTER.md`
  - Verification: `$ ! git grep -n -F "The policies of the base and of the homelab overlay admit a pod" -- docs/CLUSTER.md`
- [x] 4.2 Run the docs check over the changed documents, and the lint gate over the whole tree. The `ast-grep` hook scans `^(src|tests|docs/assets/css/site)/` and no file of this change is Python or CSS, so a timeout of that hook is no finding of this change.
  - Verification: `$ uv run devops docs check`
  - Verification: `$ make lint`

## Workflow follow-up

- Pending an agent: after the merge, the release and the Argo CD sync of Application `devops`, run `uv run devops k8s browser-check` on the homelab cluster. It must exit 0, its report must show the check Job pod that loads the public page, and its label probe must report no connection on TCP 3000 of the browser Service. The review agent posts the command and the result in one comment on #8447 (#6445).
- #5348 adds one more egress policy to TCP 3000 of namespace `research` for a relay pod. That policy must select only its own pod, and this change does not add it.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
