# Tasks

## 1. Delete the stage egress policy and its comments

Kind: manifests. Reads: `k8s/devops/networkpolicy-research.yaml`, `k8s/devops/cronjob-stage.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/kustomization.yaml`. Changes: the first three files.

- [x] 1.1 Delete the NetworkPolicy object `searxng-stage-clients` from `k8s/devops/networkpolicy-research.yaml`, from the separator `---` at `:27` through its last line `port: 8080` at `:51`: the separator, the comment at `:28-29` and the object at `:30-51` go, so that the separator of `:52` starts the next object and no empty document stays. Then rewrite the file comment at `:1-5` with the text below. Keep the objects `searxng-clients` (`:9`), `roadmap-service-to-browser` (`:58`) and `browser-check-client` (`:86`), the file and the entry `k8s/devops/kustomization.yaml:54` as they are. Change no port and no selector of the three objects that stay.

  ```yaml
  # The roadmap Service calls SearXNG in namespace research on TCP 8080 (#3924, #5483). The roadmap
  # Service and the pod of the browser check Job call the browser server in namespace research on
  # TCP 3000 (#8050, #8122), and each of those two egress policies selects the label
  # `browser-client: "true"`. These policies add to `devops-default-perimeter-egress`, which gives
  # none of those ports. A stage Job pod and a runner Job pod get neither port.
  ```

  - Verification: `$ ! git grep -n 'searxng-stage-clients' -- k8s`
  - The command exits 0 and prints nothing. On the base it prints `k8s/devops/networkpolicy-research.yaml:33`, `k8s/devops/cronjob-stage.yaml:15` and `k8s/devops/roadmap-service/admissionpolicy.yaml:274`; tasks 1.2 and 1.3 delete the other two.
- [x] 1.2 Rewrite the comment of `k8s/devops/cronjob-stage.yaml` at `:14-16` with the text below, which keeps the perimeter egress and drops the SearXNG rule of the stage agent. Skip this task when #6594 has deleted the file at the branch point: a file that is not there holds no comment to change, and the pull request names that skip in its body.

  ```yaml
  # Its egress is that of `devops-default-perimeter-egress`, and no phase of the stage Job calls
  # SearXNG, so the pod reaches no SearXNG port and no egress policy of namespace devops selects
  # the component roadmap-stage.
  ```

  - Verification: `$ ! git grep -n -i 'searxng' -- k8s/devops/cronjob-stage.yaml`
  - The command exits 0 and prints nothing. On the base it prints `k8s/devops/cronjob-stage.yaml:15`.
- [x] 1.3 Rewrite the comment at `k8s/devops/roadmap-service/admissionpolicy.yaml:273-275` with the text below, at the four-space indent of the comment, and change no expression, no message and no reason of the policy. Keep the sentence of `:272` on the NetworkPolicies and the sentences of `:276-278` on the components `project-review` and `grade-check`.

  ```yaml
  # the Service to the API server), so the label of a Job pod stays the label of a Job. This policy
  # gives the component `roadmap-stage` to the pod of a stage Job and to no other pod, so only the
  # pod of a stage Job carries it. The component `project-review` (Argo project-review
  ```

  - Verification: `$ ! git grep -n 'admits a pod to SearXNG' -- k8s`
  - The command exits 0 and prints nothing. On the base it prints `k8s/devops/roadmap-service/admissionpolicy.yaml:274`.
- [x] 1.4 Render `k8s/devops` with kustomize and check each object against its schema, which proves that the file of task 1.1 is still a valid manifest of the kustomization.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
  - The command exits 0 and reports no invalid object.
- [x] 1.5 Render `k8s/devops` and lint the objects with kube-linter, which proves that the deletion leaves no orphan policy and no broken selector.
  - Verification: `$ uv run pre-commit run kube-linter --hook-stage manual --all-files`
  - The command exits 0 and reports no finding.

## 2. Delete the unused stage page-fetch toolset name

Kind: other, a deletion that keeps behavior. Reads: `src/devops_cli/roadmap/page_fetch.py`, `tests/roadmap/test_roadmap_page_fetch.py`. Changes: those two files.

- [x] 2.1 Retarget the direct test of `page_of` before the constant goes. Rename `test_page_of_returns_page_text_and_counts_stage_telemetry` (`tests/roadmap/test_roadmap_page_fetch.py:256`) to `test_page_of_returns_page_text_and_counts_the_refine_telemetry`, import `TOOLSET_REFINE` in place of `TOOLSET_STAGE` (`:262`), build `PageFetch(TOOLSET_REFINE)` (`:265`), and expect the point `({"toolset": "refine", "result": "ok"}, 1.0)` at `:274`. Keep every other assertion, the refused call and the limit call of the test.
  - Verification: `$ uv run pytest -q tests/roadmap/test_roadmap_page_fetch.py`
  - The command exits 0. It passes on the base too, because the two constants have the same shape, and it keeps passing after task 2.2.
- [x] 2.2 Delete the constant `TOOLSET_STAGE` (`src/devops_cli/roadmap/page_fetch.py:50`) and its entry in `__all__` (`:163`). Change no other constant, no signature and no call of the module: `TOOLSET_REFINE` and `TOOLSET_ALTERNATIVES` stay, and `PageFetch` keeps its toolset argument.
  - Verification: `$ ! git grep -n 'TOOLSET_STAGE' -- src tests`
  - The command exits 0 and prints nothing. On the base it prints the definition, the `__all__` entry and the two lines of the test that task 2.1 retargets.

## 3. Name only the roadmap Service in the documents

Kind: documents. Reads: `SECURITY.md`, `docs/CLUSTER.md`, `k8s/README.md`, `openspec/specs/searxng-service/spec.md`. Changes: the first three files.

- [x] 3.1 Delete the SearXNG clause of the risk row of `SECURITY.md:149`, so that the sentence on its egress keeps `devops-default-perimeter-egress` and drops the stage clause and the policy name. Keep the model key, the shell, the exposure that stays, the evidence and the owner approval of 2026-12-04, and change no other row and no other control.
  - Verification: `$ ! git grep -n 'searxng-stage-clients' -- SECURITY.md`
  - The command exits 0 and prints nothing. On the base it prints `SECURITY.md:149`.
- [x] 3.2 Rewrite the Network bullet of the stage Job in `docs/CLUSTER.md:112`, so that it says that no egress policy of namespace `devops` selects the component `roadmap-stage` and that no phase of the stage Job uses SearXNG. Keep the perimeter egress and the MCP server sentence of the bullet.
  - Verification: `$ ! git grep -n 'searxng-stage-clients' -- docs/CLUSTER.md`
  - The command exits 0 and prints nothing. On the base it prints `docs/CLUSTER.md:112` and `:271`; task 3.3 deletes the second.
- [x] 3.3 Rewrite the Access bullet of the SearXNG section in `docs/CLUSTER.md:271` with the text below: only the pods of `roadmap-service` get egress to SearXNG in namespace `devops`, and `searxng-monitoring-ingress` admits namespace `monitoring`. Rewrite the last sentence of the metrics bullet of `:275` with the text below, so that the two bullets name the same policy for namespace `monitoring`. Write each path of another repository as a code span without the `k8s/` prefix, as the bullet does today, because `devops docs check` resolves each code span path that starts with a folder of this repository.

  ```
  - **Access.** There is no limiter and no login: the limiter needs Valkey and refuses a plain machine client. In namespace `devops`, only the pods of `roadmap-service` get egress to SearXNG on TCP 8080 (`searxng-clients` in `k8s/devops/networkpolicy-research.yaml`); any other pod of the namespace, a stage Job pod and a runner Job pod included, cannot reach it. In namespace `research`, `searxng-clients` (`research/networkpolicy-clients.yaml` of `dan-petty/homelab`) admits namespaces `devops` and `llm`, `searxng-perimeter-ingress` admits only the pods of namespace `research` that carry the label `searxng-client: "true"`, and `searxng-monitoring-ingress` admits namespace `monitoring` on TCP 8080 (`monitoring-default-perimeter-egress` lets that scrape leave `monitoring`). The pod reaches CoreDNS and public TCP 443 only.
  ```

  ```
  Two perimeters admit the scrape: `searxng-monitoring-ingress` of the component `searxng-monitoring` admits namespace `monitoring` on TCP 8080, and `monitoring-default-perimeter-egress` in `dan-petty/homelab` admits namespace `research` on TCP 8080.
  ```

  - Verification: `$ git grep -n 'searxng-monitoring-ingress' -- docs/CLUSTER.md`
  - The command exits 0 and prints two lines, the Access bullet and the metrics bullet, and no line names `searxng-perimeter-ingress` for namespace `monitoring`.
- [x] 3.4 Rewrite the tree line of `networkpolicy-research.yaml` in `k8s/README.md:663`, so that it names the SearXNG egress of the roadmap Service and the browser egress of the roadmap Service and of the browser-check Jobs, and no egress of a stage Job. Keep the column of the comment and the order of the tree.
  - Verification: `$ ! git grep -n 'stage Jobs reach SearXNG' -- k8s/README.md`
  - The command exits 0 and prints nothing. On the base it prints `k8s/README.md:663`.
- [x] 3.5 Run the checks of the documents over the whole tree.
  - Verification: `$ uv run devops docs check`
  - The command exits 0 and reports no finding: each code span of the three documents names a command, an option and a path that exist.

## 4. The gate

Kind: other.

- [x] 4.1 Run the census of the issue over the tree, which proves that no line names the stage pod as a client of SearXNG and that no line names the deleted constant.
  - Verification: `$ ! git grep -n -E 'searxng-stage-clients|TOOLSET_STAGE|stage Jobs reach SearXNG|admits a pod to SearXNG|stage Job reaches SearXNG|pod of a stage Job call SearXNG' -- k8s src tests docs SECURITY.md openspec/specs`
  - The command exits 0 and prints nothing. On the base it prints 15 lines in 10 files, and `SECURITY.md:149` is the line that #8536 added after the issue read 14 lines at `12a671d90`.
- [x] 4.2 Validate the change and each spec of the repository.
  - Verification: `$ uv run devops openspec validate --all --strict`
  - The command exits 0, and `openspec validate 8541-remove-the-unused-searxng-egress-of --strict` prints `Change '8541-remove-the-unused-searxng-egress-of' is valid` with no `INFO` line.
- [x] 4.3 Run the gate of the repository over the whole tree, which holds the hooks `openspec-validate`, `docs-check`, `rumdl-check`, `ruff-check`, `mypy`, `kubeconform` and `kube-linter` of `.pre-commit-config.yaml`. The target runs the same hooks as `uv run pre-commit run --files <changed files>` of the test plan of the issue, over all files instead of the changed ones.
  - Verification: `$ make lint`
  - The command exits 0, so the two deltas of the change validate and the two Python files of task 2 pass `ruff-check`, `ruff-format`, `ast-grep-scan` and `mypy`.

## Workflow follow-up

- Pending an agent: after the release that holds this change reaches the homelab cluster, run `kubectl -n devops get networkpolicy searxng-stage-clients`, `uv run devops k8s searxng-check`, and read the log of the next stage Job with `kubectl -n devops logs job/<job> -c agent`. Post in one comment on the item that the first command reports `NotFound`, that the second command exits 0, and that the log holds no line that names `searxng`, or the output that the command printed instead.
- Pending an agent: file one issue with `uv run devops roadmap intake` that removes the value `stage` of the toolset from the requirement `Each call is counted` (`openspec/specs/roadmap-page-fetch/spec.md:45-54`), from the description of `ROADMAP_PAGE_FETCHES_TOTAL` (`src/devops_cli/telemetry/instruments.py:417-426`), from the generated `docs/TELEMETRY.md` and from the prose of `docs/CLUSTER.md`, `docs/roadmap/refine.md` and `docs/roadmap/alternatives.md`, and post its number in one comment on the item. The scenario `A page read of the stage planner is counted` needs a delta that a MODIFIED block may not drop, so the item plans that delta.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
