# K8s/ — the product base and the cluster commands

**The environment of the cluster lives only in the `k8s/` folder of dan-petty/homelab.** That folder holds what one cluster runs: the Argo CD Applications, the values of the charts, the manifests of the stacks, the overlays, the dashboards of the cluster and its runbooks. Read, edit and apply an environment file there. devops-cli holds no copy of it, and no check refuses a tracked file under `k8s/` that is not in `k8s/devops` and is not Markdown (#7290, #8041).

This folder holds `k8s/devops/`, the product base that devops-cli ships. This document tells what the cluster commands of devops-cli do, and the decisions about the product base. The [Kubernetes guideline](../docs/guidelines/kubernetes.md) sets the performance targets of a cluster and the method to tune the requests, the limits, the placement and the runtimes.

A command that reads the environment tree (`deploy-stack`, `teardown-stack`, `push-secrets`, `bootstrap-mattermost`, `catalog`, `image-pins` and `lint` with no target, `ollama prune`, `devops grafana dashboards` and `devops ai gateway render`) takes its root from `--k8s-dir`, else from the project profile fact `kubernetes.dir` of the repository of the current folder, else from the one entry of `infra.repos` whose checkout gives `kubernetes.dir`. This repository declares no `kubernetes.dir`. So from a checkout of devops-cli, give `--k8s-dir <homelab-checkout>/k8s`, or add the checkout of dan-petty/homelab to `infra.repos`. `devops k8s bootstrap` takes the tree as `--dir`. `devops k8s check-deprecated`, `devops argo cd applications bootstrap-gitops`, `devops argo cd gitops drift` and `watch`, and `devops config set <key> --generate` for a key of the environment have no `--k8s-dir`: they read the tree of `infra.repos`, or the path of their own argument or option (the target, `--root-app`, `--path`). Keep that checkout at the current `main`. A command that needs a path that the tree does not hold fails, and its message names the path. `deploy-stack` and `teardown-stack` read the product base from `--product-dir`, else from `k8s/devops` of the repository of the current folder. A path in the environment tree is relative to its root, such as `llm/gateway/config.yaml`.

## Stacks overview

The stacks are the units of `deploy-stack` and `teardown-stack`. The environment tree holds the manifests, the values and the versions of their components.

| Stack | Components | Namespaces | Default Ports |
| :--- | :--- | :--- | :--- |
| **`infra`** *(Default)* | ArgoCD (backed by Valkey), Argo Workflows controller, Grafana k8s-monitoring (Alloy + kube-state-metrics + node-exporter), Prometheus server, Grafana, Alertmanager, Grafana Pyroscope, NVIDIA DCGM Exporter, OpenTelemetry Collector, Grafana Tempo, CloudNativePG operator, cert-manager and the Barman Cloud plugin, the SeaweedFS operator and object store | `argocd`, `argo-workflows`, `monitoring`, `otel`, `cnpg-system`, `cert-manager`, `object-store` | `8080` (ArgoCD), `8030` (Grafana), `8090` (Prometheus), `4040` (Pyroscope), `3200` (Tempo), `8333` (S3, in the cluster) |
| **`llm`** | Ollama (per-VRAM-tier DaemonSets), LLM Gateway (LiteLLM) with its CloudNativePG database, Open-WebUI, Qdrant Vector DB, Valkey Cache | `llm` | `11434` (Ollama), `3000` (WebUI), `6333` (Qdrant), `6379` (Valkey) |
| **`logging`** | Loki (pod and journal logs shipped by the `infra` stack's Alloy `alloy-logs` DaemonSet) | `logging` | `3100` (Loki) |
| **`research`** | SearXNG metasearch and the Playwright browser server (templates from `dan-petty/infra`) | `research` | `8080` (SearXNG), `3000` (browser) |
| **`gitea`** | Gitea: the internal forge and container registry ([Gitea](#gitea)) | `gitea` | `3000` (Gitea HTTP, in the cluster) |
| **`chat`** | Mattermost Team Edition on CloudNativePG ([Mattermost](#mattermost)) | `mattermost`, `mattermost-operator` | `8065` (Mattermost HTTP, in the cluster) |
| **`all`** | All components from the stacks above, and the `devops` stack ([docs/CLUSTER.md](../docs/CLUSTER.md)) | `argocd`, `argo-workflows`, `monitoring`, `otel`, `llm`, `logging`, `research`, `gitea`, `devops`, `mattermost`, `cnpg-system`, `mattermost-operator`, `cert-manager`, `object-store` | All ports above |

Register each manifest and post-Helm step that runs in the cluster in `APPLICATIONS_BY_STACK`, `MANIFESTS_BY_STACK` or `POST_HELM_BY_STACK` (`src/devops_cli/commands/k8s/stack_lifecycle.py`), with an Argo CD Application or a path in the environment tree, and each Helm release in `HELM_RELEASES_BY_STACK`, so that `devops k8s deploy-stack --stack all` deploys it with the `infra`, `llm`, `logging`, `research`, `devops`, `gitea` and `chat` stacks. A file of the product base needs no entry in that module: it is a resource of `k8s/devops/kustomization.yaml`, and deploy-stack builds that kustomization with Kustomize, as Argo CD builds it. deploy-stack applies each object of that build in the order of the build, which the `sortOptions` block of the kustomization sets: an object whose kind comes from the CRDs of a chart of the stack, such as a `WorkflowTemplate` or a `CronWorkflow`, goes after the Helm step, and each other object goes before the charts. The dry run of deploy-stack builds the product base with no route to a host as well, so the build of a product base that names a remote base fails: the dry run lists no object under `details.product_base` and gives the error of kubectl as one line under `details.product_base_failure`. `uv run devops kustomize build k8s/devops` gives the objects and the order of the real product base. deploy-stack applies a file of `MANIFESTS_BY_STACK` with `kubectl apply -f` and a kustomization directory with `kubectl apply -k`. For each Application of `APPLICATIONS_BY_STACK`, deploy-stack builds each path source with Kustomize, as Argo CD builds it, and applies the build with `kubectl apply -f -` before the charts; `teardown-stack` deletes the build. So a component or a base of another repository in the folder of an Application gets to a cluster without Argo CD. A source of another repository is fetched at its `targetRevision`. The dry run of deploy-stack builds each folder of the checkout as a local read and lists the objects of each build in `details.path_sources`. The dry run of teardown-stack lists them in `details.path_source_deletes`, in the order of the deletes. A path source whose `path` goes out of the folder of its repository stops the command, because Argo CD builds no such path. Kustomize fetches a remote base, component or file, so the dry run gives `kubectl kustomize` no route to a host that is not a loopback address: `HTTP_PROXY`, `HTTPS_PROXY` and `ALL_PROXY` (also in lower case) point to the closed port `127.0.0.1:9`, `NO_PROXY` is empty, and `GIT_ALLOW_PROTOCOL=file` lets git clone only local repositories. A download of Go and a clone of git then fail at once. Go sends a request to `localhost` or to a loopback address with no proxy, and no environment key changes this. So the dry run downloads each http or https URL of a loopback address: a file, and also the URL of a remote base, which Kustomize first loads as a file. Such a request is not a read of the checkout: it can reach a `kubectl port-forward` or a tunnel to a cluster. A git clone from a loopback address still fails. When a build fails, its objects are `null`, `details.kustomize_fetches` gives the error of kubectl as one line under the key of the build, and the dry run goes on. The real run builds with the normal environment. A path of `MANIFESTS_BY_STACK` stays only where the build of its Application holds objects that the path does not hold, such as the post-Helm objects of the Application `llm`. A row of `HELM_RELEASES_BY_STACK` gives the name, the chart and the namespace of a release. deploy-stack takes the chart version and the values files of the release from the chart source of the Argo CD Application of the same name: the `targetRevision`, and the files of `helm.valueFiles` in their order. A values file of another repository, such as `$infra/helm/<chart>/values.yaml`, is fetched at the `targetRevision` of its source before the deploy touches the cluster; the dry run lists the fetch in `details.source_fetches`.

### Valkey-roadmap

`valkey-roadmap` (`devops/valkey-roadmap/`, namespace `devops`) holds the shared state of the roadmap jobs, with the brain index as its first data ([ADR 0047](../docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md)). It is a part of the product base, so Application `devops` deploys it. The folder builds the shared Valkey base of dan-petty/infra with its components `valkey-persistence`, `valkey-exporter` and `valkey-acl` at a release tag, which Renovate updates. It keeps its data in an append-only file on a 2Gi `local-path` claim, and at its bound of 128 MiB it refuses a write and evicts no key. In the homelab, a patch of Application `devops` puts the claim `valkey-data-roadmap` on the replicated class `longhorn` and marks it for the daily k8up backup (`k8up.io/backup: "true"`). Its exporter gives the series that the alerts `ValkeyCacheErrors` and `ValkeyMemoryNearBound` of the environment read. Alloy of the environment finds it by annotation autodiscovery (job `valkey`). Its user `default` is off, and each client sends an ACL user of Secret `devops/valkey-roadmap-auth` (see Cluster Secrets). Each client pod has the label `valkey-client: "true"`, the password of its user and an egress rule to the store. The roadmap Service pod has its rule in `roadmap-service-egress`, and its alternatives row writes the brain index (#4676). The pod of WorkflowTemplate `roadmap-brain` has its rule in `roadmap-brain-egress`, and the daily run writes the judge results when `roadmap.brain.mode` is `on` (#6596). The pods of WorkflowTemplates `roadmap-resolve`, `roadmap-split` and `roadmap-docs` as the user `sweep`, and of `roadmap-usage-errors`, `grade-check`, `outcome-fit` and `project-review` as the user `agent`, read the maintenance pause `roadmap:pause`, so a scheduled run stops while the pause is in force (#8979). [valkey-roadmap](../docs/CLUSTER.md#valkey-roadmap) gives its users, its policies and its checks.

## Prerequisites

- A cluster: the k3s homelab, or minikube (`minikube status`, or started by `devops devcontainer post-start`).
- kubectl and helm on PATH, from the devtools image. `devops k8s doctor` reads the version of kubectl.
- A Kubernetes context: the CLI uses `$KUBECONFIG`, or `~/.kube/config`.
- A checkout of dan-petty/homelab at the current `main`, for each command that reads the environment tree.
- A storage layer that serves the StorageClass `local-path`, which the claims of the stacks use. On the homelab, it comes from dan-petty/homelab. On minikube, the class comes from the `storage-provisioner-rancher` addon: `devops` starts minikube with `--addons=storage-provisioner-rancher`. On a minikube that already runs, run `minikube addons enable storage-provisioner-rancher` one time, or the claims that name `local-path` stay `Pending`.

## Quick start

```bash
export KUBECONFIG=$HOME/.kube/config

# Deploy the default infrastructure stack
devops k8s deploy-stack --k8s-dir <homelab-checkout>/k8s

# Deploy the LLM stack
devops k8s deploy-stack --stack llm --k8s-dir <homelab-checkout>/k8s

# Deploy all stacks
devops k8s deploy-stack --stack all --k8s-dir <homelab-checkout>/k8s
```

The minikube cluster of the devcontainer uses the same environment tree, so these commands need the homelab checkout there too. The addresses of the services and the steps for each stack are in `k8s/README.md` of dan-petty/homelab.

## Port forwarding & automated configuration

```bash
# Forward ports and automatically detect URLs
devops k8s port-forward --stack infra
devops k8s port-forward --stack llm
devops k8s port-forward --stack all

# Auto-detect URLs and persist to devops config
devops k8s configure-urls --stack infra
devops k8s configure-urls --stack llm
```

A NetworkPolicy of the environment can limit who reaches a Service. How each way to reach a stack gets through:

- `devops k8s port-forward` works wherever the pods run: `kubectl port-forward` enters the pod's own network namespace, and no policy applies.
- `--addressing fqdn` goes through the ingress controller.
- `--addressing proxy` writes `k8s://` addresses that the API server proxies from the control-plane node's host network. kube-router admits host-network traffic only to pods on the same node, so in a namespace behind a perimeter, a Service answers this way only while its pod runs on the control-plane node. So `configure-urls --addressing proxy` sends one GET through the API server for each address. It writes only the addresses that the Service answers. When the API server cannot dial the Service, it writes nothing for that key and names `fqdn` and port-forward.

## NetworkPolicy

Each NetworkPolicy of `k8s/devops` has one type. A policy with ingress and egress rules is two policies with the same pod selector: `<name>-ingress` with the type `Ingress` and the ingress rules, and `<name>-egress` with the type `Egress` and the egress rules. The network policy controller of the homelab, kube-router, does not apply the ingress rules of a policy with both types to traffic that an egress rule of the same policy allows, when the policy selects the source pod and the destination pod (#6707, #6708). The environment refuses a NetworkPolicy with an egress rule and the type `Ingress` at admission: ValidatingAdmissionPolicy `networkpolicy-egress-alone` (dan-petty/homelab#801). Argo CD cannot sync a policy of `k8s/devops` that the admission policy refuses, and the sync error shows the policy message with the reason `Forbidden`. The kube-linter check `network-policy-one-type` (`.kube-linter.yaml`) refuses a policy with both types before the merge (#11934), also a policy with no egress rule, which the admission policy admits. Both the admission policy and the check read the types as the API server sets them: `policyTypes` as written; with no `policyTypes`, `Ingress`, and `Egress` when the policy has an egress rule.

## Argo Workflows

Each Argo object of `k8s/devops` uses the fields that the Argo Workflows controller v4 reads: `schedules` on a CronWorkflow, and `mutexes` and `semaphores` in `synchronization`. The controller refuses a CronWorkflow with the singular `schedule` (`SpecError`, `cron workflow must have at least one schedule`), and it does not read the singular `mutex` or `semaphore`. The installed CRDs keep unknown fields, so the API server and Argo CD accept such an object. The `argo-lint` pre-commit hook runs `argo lint --offline` on all WorkflowTemplate and CronWorkflow files of `k8s/devops`, and the `workflowtemplate-required-fields` admission policy in namespace `devops` refuses a WorkflowTemplate without `activeDeadlineSeconds`, `podGC`, or `ttlStrategy` (#8539). The `argo` command comes from the devtools image. To run the schema and manifest lints by hand, run `uv run pre-commit run kubeconform --hook-stage manual --all-files`, `uv run pre-commit run kube-linter --hook-stage manual --all-files`, and `uv run pre-commit run argo-lint --hook-stage manual --all-files`.

kustomize sets an image only in the fields that it knows, and the image field of a WorkflowTemplate is not one of them. The `configurations` entry of `k8s/devops/kustomization.yaml` names that field (`k8s/devops/kustomizeconfig.yaml`, #4566). So the `images` entry of Application `devops` sets the release digest of each template image, as it does for a CronJob or a Deployment.

### Measurement

WorkflowTemplate `devops-cli-noop` (`k8s/devops/workflowtemplate-devops-cli-noop.yaml`) is the no-op check of the roadmap Workflows (#4566). It runs `devops --version` in the Service image, then waits `hold` seconds with no pod. For the full Workflow, it holds the mutex `item-<owner>.<name>-shard-<k>` from its parameters `repo` and `item`, with 16 shards and `<k>` the item number modulo 16 ([ADR 0022](../docs/adr/0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md)). Its pods mount no account token, and its executor writes the task results as `argo-executor`.

Run the five measurement steps against Application `devops` with `repo=<owner>.<name>` casefolded:

```bash
# 1. Image and no-op run: confirm the release digest image on the Service pod.
argo submit -n devops --from workflowtemplate/devops-cli-noop -p repo=dan-petty.devops-cli -p item=8978 -p hold=0 --wait

# 2. No-token request: submit a temporary copy whose main container runs HTTPS GET
#    https://kubernetes.default.svc/api with no token, then read its logs.
argo submit -n devops --from workflowtemplate/devops-cli-noop-token-8978 -p repo=dan-petty.devops-cli -p item=897801 --wait

# 3. Deadline during wait: hold the mutex for 180 s, then queue a temporary copy with
#    activeDeadlineSeconds: 60 on the same item key.
argo submit -n devops --from workflowtemplate/devops-cli-noop -p repo=dan-petty.devops-cli -p item=8978 -p hold=180
argo submit -n devops --from workflowtemplate/devops-cli-noop-deadline-8978 -p repo=dan-petty.devops-cli -p item=8978 -p hold=0

# 4. Controller restart: hold the mutex, queue a second Workflow, then restart the controller.
argo submit -n devops --from workflowtemplate/devops-cli-noop -p repo=dan-petty.devops-cli -p item=897802 -p hold=90
argo submit -n devops --from workflowtemplate/devops-cli-noop -p repo=dan-petty.devops-cli -p item=897802 -p hold=0
kubectl rollout restart deployment/argo-workflows-workflow-controller -n argo-workflows

# 5. Template referencing (Strict): hold the mutex, queue a temporary copy without -p hold,
#    then patch the copy's default hold from 15 to 45 before the mutex opens.
argo submit -n devops --from workflowtemplate/devops-cli-noop -p repo=dan-petty.devops-cli -p item=897803 -p hold=45
argo submit -n devops --from workflowtemplate/devops-cli-noop-strict-8978 -p repo=dan-petty.devops-cli -p item=897803
kubectl patch workflowtemplate devops-cli-noop-strict-8978 -n devops --type=json -p='[{"op":"replace","path":"/spec/arguments/parameters/2/value","value":"45"}]'
```

Delete each temporary `WorkflowTemplate` copy after the run (`kubectl delete workflowtemplate -n devops ...`).

Measurement results on `2026-12-07` (`argo-workflows-workflow-controller` `v4.1.7`, `templateReferencing: Strict`):

- **Image (`devops-cli-noop-9j45m`):** The Workflow succeeded in 10 s on `ghcr.io/dan-petty/devops-cli/service:v0.310.1@sha256:8ee4185d37e5a0490560fc0a342a7a757d16960e7b61a5f980a51a308e36b156`.
- **No-token request (`devops-cli-noop-token-8978-24597`):** No service-account token exists in the pod (`automountServiceAccountToken: false`), and `GET https://kubernetes.default.svc/api` returned HTTP `401 Unauthorized`.
- **Deadline (`devops-cli-noop-b8cs8` and `devops-cli-noop-deadline-8978-ttv9d`):** The mutex wait does not count toward `activeDeadlineSeconds`. The queued Workflow stayed `Pending` past its 60 s deadline, started when the mutex opened at 183 s, and succeeded in 10 s.
- **Controller restart (`devops-cli-noop-px4fq` and `devops-cli-noop-rwwdq`):** The queued Workflow kept its place across a controller rollout restart and succeeded in 10 s after the first Workflow released the mutex.
- **Strict template referencing (`devops-cli-noop-gflxj` and `devops-cli-noop-strict-8978-z44t7`):** Under `templateReferencing: Strict`, `argo submit --from` binds template parameter defaults at creation time. The queued Workflow ran with the creation value (`hold: 15`, total duration 25 s) rather than the patched default (`45`).

If two Workflows of one item ever run at the same time, the mutex with a parameter name does not work, so replace it with a Valkey lease per item.

## Branch gate

WorkflowTemplate `branch-gate` (`k8s/devops/workflowtemplate-branch-gate.yaml`, #9756) runs the checks of CI for one commit on the cluster, before the commit reaches GitHub. The gate is an optional tool: an agent runs it only when the owner asks ([CONTRIBUTING.md](../CONTRIBUTING.md#the-branch-gate)).

### What the gate runs

| Pod | Count | Runs | Limits |
| --- | --- | --- | --- |
| `prep` | 1 | checks the inputs, clones the commit from Gitea (full history), checks it out, fetches `origin/<base-ref>`, and hands the work tree with its `.git` to the other pods as an artifact | 4 CPUs (request 1), 2 GiB |
| `shard` | 14 (parameter `shards`) | `make test SHARD=<k> SHARDS=<n>` on 4 pytest workers, as `Tests & Coverage (shard k)` does. `make test` splits the test files by their recorded seconds in `tests/module_durations.json`, as CI does | 4 CPUs (request 2), 8 GiB (request 6 GiB) |
| `lint` | 3 | `SKIP=openspec-validate,openspec-archived make lint` split in three groups with `SKIP`: `mypy`; `docs-check`; every other hook, with `openspec validate --all --strict`, `openspec validate --archived` and `make test-openspec` | 4 CPUs (request 2), 6 GiB (request 2 GiB) |
| `join` | 1 | starts when every other pod has ended. It installs the group `coverage` of `uv.lock`, runs `coverage combine`, `coverage report` (the floor of the whole tree) and the changed-line coverage against `origin/<base-ref>`, and then prints the summary of the run. Its exit status fails the gate when a group failed | 2 CPUs (request 1), 4 GiB (request 2 GiB) |
| `late-pod-check` | 1 | the exit handler of the Workflow (`spec.onExit`). It runs `devops k8s argo-late-pod-check --namespace devops --workflow <name> --since 1h` after the DAG, also after the Workflow deadline, and before the Workflow completes. It fails the Workflow on a pod whose `main` container ended more than 20 s after its last pytest summary, and on a failed cluster read | 1 CPU (request 100m), 512 MiB (request 256 MiB) |

The three lint groups run the same hooks as the one command of CI, and `vale-test`, which CI runs in its `OpenSpec` job. The script `hooks.py` in ConfigMap `branch-gate-lib` builds the `SKIP` list of each group from `.pre-commit-config.yaml` and prints the hooks that the group runs. The last group runs every hook that the two named groups and CI leave, so a new hook runs with no edit here.

The pods run under ServiceAccount `branch-gate` (`k8s/devops/rbac-branch-gate.yaml`) and mount no token. Its Role `branch-gate` is read-only and lives in namespace `devops`: `get` and `list` on `pods` and `events`, and `get` on `pods/log`. Only the exit handler pod mounts a projected token, from its own `kube-api-access` volume; the other 19 pods of a run hold no token. The check reads the pods, the events and the timestamped `main` logs of its own Workflow, and it ignores a pod that has no pytest summary or no terminated `main` container. A late pod fails the exit handler pod and so the Workflow. A failed Workflow keeps its pods for its `ttlStrategy` (1 hour), so the same finding is still readable with `devops k8s argo-late-pod-check --namespace devops --workflow <workflow>`.

The gate does not run `make test-bwrap`, `Semantic PR title`, the security scan report, the gitleaks range scan and the rulesets that only GitHub applies. GitHub runs them on the pull request. The sandbox tests need `unshare --user`, which a restricted pod on runc does not allow (49 of 55 failed), and on RuntimeClass `gvisor` an Argo step ends only with three annotations that the gate does not set ([Sandbox of the agent pods](../docs/CLUSTER.md#sandbox-of-the-agent-pods)). The summary names these checks in its last lines. A group that did not run shows as `NOT RUN` or `FAIL` and counts against the gate, so a check that did not run is never a pass.

### Provision the read-only Gitea user

Do this once. The pods clone with a token of a Gitea user that holds no write right.

1. Make the non-admin user `branch-gate` in Gitea (a restricted user, with a random password that nobody stores).
2. Add it as a read collaborator of the repository `<owner>/devops-cli`.
3. Make a token for it with the scope `read:repository`.
4. Store the token with `devops config set gitea.gate_token --from-file -`, from a pipe, so no terminal and no file holds it.
5. Run `devops k8s push-secrets --only devops/branch-gate-gitea --plan`, and then without `--plan`. Check with `kubectl -n devops get secret branch-gate-gitea` that the Secret exists with the key `token`.

The Gitea side of the network path is a peer rule for pods with the label `app.kubernetes.io/name=branch-gate` in `gitea-default-perimeter-ingress` of dan-petty/homelab. The devops side is `k8s/devops/networkpolicy-branch-gate.yaml`: egress to namespace `gitea` on TCP 3000, and nothing else. The exit handler pod reaches the API server on TCP 6443 through `argo-workflow-egress` of `k8s/devops/networkpolicy.yaml`, which selects each pod that carries the label `workflows.argoproj.io/workflow`. The Gitea host must hold the branch: `git push gitea <branch>` makes it.

### Run the gate

```bash
git push gitea <branch>
argo submit -n devops --from workflowtemplate/branch-gate -p sha=<sha> --wait --log
git push origin <branch>   # only when the gate passed
```

The parameters are `sha` (required), `base-ref` (default `main`), `shards` (default `14`) and `gitea-path` (default `dan-petty/devops-cli`). The exit status is 0 when every group passed and the exit handler `late-pod-check` found no late pod. `argo submit --wait` prints the summary at the end of the log.

### Limits

- One gate runs at a time: the mutex `branch-gate` holds the others in the queue. A queued Workflow does not count its wait toward `activeDeadlineSeconds` (900 s).
- A gate holds about 62 CPUs of limits and 87 GiB of memory requests while it runs. A shard peaks at about 5.7 GiB, and its request is 6 GiB, so no node takes more shards than its memory holds. A gate waits for room when the nodes have no free requests. The pods use the priority class `batch`: they never preempt a service pod, and a service pod can preempt them. A gate that a preemption stops fails, and the agent runs it again.
- The pods spread over the nodes with a preferred pod anti-affinity. The control plane node is the largest node (48 threads), so the test shards use it, and the CPU limit caps each pod at 4 CPUs. The lint pods never run there (a required node affinity): its CPU is about twice as slow, and a lint hook with a 10 s limit ran out of time. Read `kubectl top nodes` before a long series of runs, and stop when a node is above 80 percent of CPU or memory.
- Each shard and lint pod runs `uv sync` because the image holds no venv. It took a median of 19 s (p90 36 s, 68 pods of 4 runs on 2026-12-14). An image with a baked venv would remove most of it. That image is not decided.
- Each shard and lint pod loads the work tree as an artifact: a median of 16 s (p90 50 s) in its init container. Do not clone in each shard instead. A trial with 14 shallow fetches at the same time failed with `RPC failed` and `expected 'packfile'`, and the Gitea pod ran out of memory (limit 1 GiB) and restarted once. One clone in `prep` loads Gitea once.
- The first connection of a new pod can fail for about 3 s while the network policy reaches it. `prep` retries it with `curl --retry-all-errors` before the clone.
- `ast-grep-scan` stops after 10 s. It took 13 s on 2 CPUs and 6 to 8 s on 4 CPUs, so the lint pods have a limit of 4 CPUs.
- The recorded test time of a shard is balanced to 3 percent (`make test` splits by `tests/module_durations.json`, as CI does). The real time of a shard differs more, because the control plane node runs a shard slower than the other nodes (median 207 s against 136 to 166 s), and the record of a module that is newer than the record falls back to its line count. On 2026-12-14 the record holds 1374 of 1438 test modules.
- The artifacts go to the SeaweedFS repository of namespace `devops` and expire after 7 days by the bucket rule. A tar file of the work tree has about 200 MiB.

### Read a failure

1. Read the summary at the end of the log (`argo logs -n devops <workflow>`). It gives one line for each group, with `pass` or `FAIL` and its seconds, and under it the steps of the group.
2. The summary prints the last 40 lines of the log of each failed step. A failed test shows in the lines `FAILED <test id>` of a shard, and a failed hook shows with its name in a lint group.
3. For the full log of a pod, run `argo logs -n devops <workflow> <pod>`. A failed Workflow keeps its pods until its `ttlStrategy` (1 hour) removes them.
4. A group with `no result` ended before it reported: read `argo get -n devops <workflow>` for the phase and the message of its pod (an out-of-memory kill, a preemption or a node loss).
5. A failed `prep` stops every other group. The usual causes are a missing branch in Gitea, a wrong `sha`, and a missing or wrong token in Secret `branch-gate-gitea`.
6. A late pod fails the exit handler pod `late-pod-check`. Its log (`argo logs -n devops <workflow> late-pod-check`) names each late pod with its main container start and finish times, the pytest summary time, the delay and the pod events. A failed Workflow keeps its pods for 1 hour, so `devops k8s argo-late-pod-check --namespace devops --workflow <workflow>` prints the same finding until then.

### Time of the gate

The gate is an optional tool. It is not a step of every branch, because a check must average under 300 s, and a mean over 360 s is a P0 bug ([AGENTS.md](../AGENTS.md) rule 5). Four runs of the gate in December 2026 took 431, 496, 565 and 737 s, with a mean of 557 s. The runs with no queue took 378, 421 and 736 s (#9756).

Two costs add to the time. Each shard and lint pod runs `uv sync` first (median 19 s). Each test shard needs 6 GiB, so the free memory of the nodes limits the shards that run at once. Measure the gate again only when a change makes the shards much faster. File a new item for that measurement.

### Trial a change of the template

Make a copy under another name with the label `trial=branch-gate` on the template, its ConfigMap, the Workflow and the pods (`podMetadata`), run it, and delete each trial object by name at the end. Do not patch an object that Argo CD manages. The copy of an image is pinned by digest (`kubectl -n argocd get application devops` gives the live tag and digest), because the placeholder tag `set-by-environment` exists only in the repository.

## Local-Path volume placement

The StorageClasses `local-path` and `fast-nvme` use the local-path provisioner ([Prerequisites](#prerequisites)). It keeps a volume in a directory on one node, and it binds the volume on the node where the first pod of the claim runs (`WaitForFirstConsumer`). The volume then keeps each later pod of the claim on that node. The control-plane node of the homelab has the least free root disk space. So each pod that mounts a claim has this required node affinity:

```yaml
affinity:
  nodeAffinity:
    requiredDuringSchedulingIgnoredDuringExecution:
      nodeSelectorTerms:
        - matchExpressions:
            - key: node-role.kubernetes.io/control-plane
              operator: DoesNotExist
```

Kubernetes puts the label `node-role.kubernetes.io/control-plane` on each control-plane node, so the rule needs no label of its own. The affinity has an effect on a new volume and on a moved volume. A bound volume keeps its pod on its node.

Each pod that mounts a claim sets this affinity, in its manifest under `k8s/devops` or in the environment tree. Review holds this rule; no test reads the files (#6060). The environment tree records the pods that still stay on the control-plane node.

`devops k8s volume check` reads the PersistentVolumes and the Nodes, and checks the placement of the volumes of each control-plane node (#3985). A volume of a control-plane node fails the check when its hostPath lies under the k3s storage directory `/var/lib/rancher/k3s/storage`, which is the root disk. The expected base directory is `/mnt/nvme-storage`. The command prints one line for each offending volume and exits 2 on a finding, and 0 when none is found. It makes read calls only, and `--dry-run` prints the planned LIST requests.

### Move a volume to another node

`devops k8s volume move <namespace>/<claim>` copies the data of a claim to a new volume on a worker node, and binds the claim to that volume. The workload stops while the copy runs. Move one volume at a time. The copy is [pv-migrate](https://github.com/utkuozdemir/pv-migrate) (Apache-2.0), which the devtools image installs: the plan refuses a move when `pv-migrate` is not on `PATH`.

```bash
devops k8s volume move monitoring/grafana --plan
devops k8s volume move monitoring/grafana
devops k8s volume move logging/storage-loki-0 --to-node <worker-node>
devops k8s volume move llm/qdrant-storage-qdrant-0 --storage-class longhorn
```

`--plan` only reads, and prints each step with the real names. `--dry-run` makes no request, and prints the requests of a move. Without `--to-node`, the command moves a volume from the control-plane node to the worker node with the most free disk (`node.fs.availableBytes` in the kubelet's `/stats/summary`). A volume on a worker node moves only to the node that `--to-node` names. The command refuses a claim that is not `Bound`, a target on the control-plane node, a StatefulSet that deletes its claims when it scales down (`persistentVolumeClaimRetentionPolicy.whenScaled: Delete`), and the claim `<claim>-move` of an earlier move. It also refuses a paused Application owned by an ApplicationSet unless `spec.ignoreApplicationDifferences` ignores `/spec/syncPolicy`.

The move does these steps, and prints each one:

1. It pauses automated sync from the top down: the root Applications of the setting `argocd.root_applications` (`bootstrap`, `cluster`), then each Application that tracks the claim or the workloads that mount it (Pausing an Application, below). If it did not, self-heal would start the workload again during the copy. A pause does not stop a sync operation that already runs, such as the retry of a sync that failed on the immutable class of the claim, and such an operation can make a deleted claim again from git. So after the pause, and again before it deletes the old claim, the move ends each sync operation of a paused Application that still runs, as `argocd app terminate-op` does, and waits until it is `Failed` (up to 10 minutes). Between two attempts, such an operation has `finishedAt` and still the phase `Running`.
2. It makes the claim `<claim>-move`, with the size of the old claim and its class (or the class that `--storage-class` names).
3. It scales the workloads that mount the claim to zero. It finds them from the volumes of the pod specs, not from labels. It leaves out a pod that has ended (phase `Succeeded` or `Failed`), such as a pod that the shutdown of its node ended: it holds no volume, and a scale to zero does not delete it.
4. It copies the old claim to `<claim>-move` with `pv-migrate --strategies clusterip` (#7498). pv-migrate installs its chart as one Helm release, operation `volume-move-<8 hex digits>`: an sshd pod that mounts the old claim read-only, on the old node, and an rsync Job that mounts `<claim>-move` and pulls the data over SSH through a ClusterIP Service. The values on stdin put the rsync pod on the target node (`nodeSelector`), so local-path binds the new volume there, and give the sshd pod the tolerations of the workload pod and of a cordon. pv-migrate makes an allow-all NetworkPolicy for each of its pods, so a namespace that refuses traffic by default lets the copy pass. rsync (`-a`) keeps the modes, the times and the symbolic links, checks each file that it sends, and tries again up to 10 times. It copies a hard link as a separate file and writes a sparse file in full, so give a larger `--size` when the data then does not fit. pv-migrate refuses a claim that a running pod mounts, and removes its release at the end, also when it fails. When the copy fails, the error keeps the block `Why the <strategy> strategy <status>:` of the output and its last line. The move writes the full output to the file `<namespace>-<claim>-pv-migrate-copy-<operation>.log` in `<data-dir>/k8s/volume-move/`, and the error names that file. Then the move reads the new volume of `<claim>-move`.
5. It sets the two volumes to `Retain`, and ends each sync operation of a paused Application that still runs (step 1).
6. It saves the old claim as a JSON file in `<data-dir>/k8s/volume-move/`, deletes the pods of the claim that have ended (the claim protection counts them, so the delete of the claim would wait for them), and deletes the old claim. This is the point of no return.
7. It deletes `<claim>-move`, reserves its volume for the claim name (`claimRef`), and makes the claim again from the saved one, with `spec.volumeName` and the class of the new volume. It leaves out the annotation `kubectl.kubernetes.io/last-applied-configuration`, and puts the saved value back after the create. `kubectl create` writes the whole new object, `volumeName` included, into that annotation when the manifest has it. Argo CD then tries to remove `volumeName`, and the API server refuses the change (`spec is immutable after creation`).
8. It scales the workloads back, makes sure that their pods run on the target node (with a class change, that they run on a node that lists the driver of the class, which the plan checked), and turns on automated sync again: the Application, `cluster`, then `bootstrap`.

Before the point of no return, a failure undoes each change of the move, the last change first. A failed copy keeps the reason block of the pv-migrate output and its last line in the error. The error names the file in `<data-dir>/k8s/volume-move/` that holds the full output. When the run stops pv-migrate (an interrupt, or the bound of one hour), pv-migrate has no time to remove its release, so the undo runs `pv-migrate cleanup <operation> --force` first: else its rsync pod would hold `<claim>-move`. The undo deletes the new volume too: it sets the reclaim policy of the volume of `<claim>-move` to `Delete` before it deletes that claim, because a class with the policy `Retain`, such as `longhorn`, keeps the volume of a deleted claim. From the point of no return on, a failure leaves Argo CD paused, because a self-heal would make an empty claim. The command then prints the saved claim and the steps that did not run.

pv-migrate runs its pods as root, so that rsync keeps the owner and the group of each file. A namespace with the label `pod-security.kubernetes.io/enforce: restricted` refuses such a pod. There, the move adds `--non-root`: pv-migrate gives its pods the security context that `restricted` asks for, runs them as user 10000, and keeps no owner and no group of a file. User 10000 cannot set the mode of the root folder of the new volume, which root owns, so `rsync -a` would end with exit 23 (`failed to set permissions on "/dest/."`). So the move also gives rsync `--no-perms` (`--rsync-extra-args=--no-perms`): the root folder keeps its mode, and each new file and folder gets the mode of its source under the umask 022 of the rsync pod: no write bit for the group and the others, and no setuid, setgid or sticky bit of the source. A new folder takes the setgid bit of its parent folder. The workloads then read the files only through their `fsGroup`: on a volume of a CSI driver whose `fsGroupPolicy` is not `None`, the kubelet gives each file and folder that group each time a pod mounts the volume, adds the bits 0660 to each file and the setgid bit and 0770 to each folder. So after such a move, each file is writable by the group whatever its source mode (a file of 0444 becomes 0664), and each folder has 2775. So in such a namespace the plan refuses a workload whose pod template has no `fsGroup`, and a class with no such driver, such as `local-path`. To keep the owners, move the claim while the namespace enforces `baseline`. pv-migrate as user 10000 also cannot read a file that only its owner can read, and then the copy fails and the move undoes its steps.

The old volume stays `Released`, with its data. The command prints the command that deletes it: with the reclaim policy `Delete`, local-path deletes the volume and its directory on the node. An agent runs that command for 1 volume at a time, and only after the workloads of the claim pass their checks on the new volume and a read of a backup of the new volume succeeds. The delete gets both reviews of [Agent Steps](../SECURITY.md#agent-steps), and a failed review keeps the volume.

```bash
kubectl patch pv <old-pv> -p '{"spec":{"persistentVolumeReclaimPolicy":"Delete"}}'
```

#### Change the class of a volume

`--storage-class <class>` moves the data to a new volume of that class, such as the replicated class `longhorn` (Replicated Volumes), and keeps the name of the claim. The class of a claim cannot change after its create, so a claim of `volumeClaimTemplates` can get another class only through this move. The target node must be able to attach a volume of the class: when a CSIDriver has the name of the provisioner of the class, the CSINode of the node must list that driver. Without `--to-node`, the command picks the node with the most free disk of those nodes, and that can be the node of the old volume.

A class change also checks where the pods of each workload can start, before step 1. Kubernetes keeps no pod off a node without the driver: the scheduler reads only the node affinity of the bound volume, and a Longhorn volume has none. So the plan compares the pod template of each workload with each node whose CSINode does not list the driver. Such a node counts when it is Ready, when the pod can start on it (it is schedulable, or the pod tolerates the taint `node.kubernetes.io/unschedulable:NoSchedule`), when its labels hold each key and value of the `nodeSelector` of the template, when at least 1 term of the required node affinity of the template matches, and when the pod tolerates each `NoSchedule` and `NoExecute` taint of the node. The plan refuses the move when 1 such node exists, and `--plan` prints the same problem. The problem names the workload, the driver, the nodes that can take the pod, the nodes whose CSINode lists the driver, and the fix: a required node affinity or a `nodeSelector` in the pod template in git that only the nodes with the driver match. On the homelab, the Longhorn CSI plugin runs only on the nodes with the label `node.longhorn.io/create-default-disk=true`, so a pod template of a Longhorn volume needs the required node affinity `node.longhorn.io/create-default-disk In [true]`. The plan refuses a template whose required node affinity uses the operator `Gt` or `Lt`, or a term with `matchFields`, when a node without the driver can take the pod, and the problem names that operator. A CSIDriver with `preventPodSchedulingIfMissing: true` does not replace the check: the scheduler obeys that field only with a feature gate that the plan cannot read.

`--access-mode <mode>` gives `<claim>-move` and the claim made again that access mode, such as `ReadWriteMany` for a claim that pods on more than one node mount. The access modes of a bound claim cannot change either, so this needs the move too. A Longhorn volume with `ReadWriteOnce` attaches to one node only: a claim of several pods on a `local-path` volume, which holds all of them on its node, becomes `ReadWriteMany` on `longhorn`, which Longhorn serves over NFS from a share manager pod. Without the option, both claims keep the access modes of the old claim, and `--plan` prints the modes before and after the move.

1. Compare the data with the size of the claim. local-path does not limit a volume to its size, but `longhorn` does. When the data does not fit, the copy fails and the move undoes its steps. Give the new claim a larger size with `--size <quantity>`, such as `--size 10Gi`, and set the same size in git: the move takes the size of the live claim, and a bound local-path claim cannot grow. `--plan` prints the size before and after the move, and the plan refuses a size under the size of the claim.
2. Merge the class change in git, then run the move soon after. Until the move, Argo CD cannot apply the class to the live claim (`spec is immutable after creation`), so the sync of the Application fails, and the workload keeps its data. A merge after the move fails the sync in the same way, until the merge.
3. For a StatefulSet, the API server refuses a change of the class in `volumeClaimTemplates` too. Delete the StatefulSet and keep its pods: `kubectl delete statefulset <name> -n <namespace> --cascade=orphan`. Argo CD makes it again from git, and the new StatefulSet adopts the pods. Do this before or after the move: the claim keeps its name, so the StatefulSet uses it.

#### Finish a stopped move

When a move stops after the point of no return, the old claim is gone, the new volume has the copy, and Argo CD stays paused. Do the steps that the command prints:

1. Make the claim again from the saved file with `spec.volumeName: <new-pv>`, and, after a class change, `spec.storageClassName: <class>`. Leave out `kubectl.kubernetes.io/last-applied-configuration` and the annotations of the volume controllers (`pv.kubernetes.io/*`, `volume.kubernetes.io/*`, `volume.beta.kubernetes.io/*`). Then put the saved last-applied value back with `kubectl annotate pvc <claim> -n <namespace> --overwrite kubectl.kubernetes.io/last-applied-configuration=<value>`.
2. Scale the workloads back to their replicas, and make sure that their pods run on the target node (after a class change, that they run).
3. Turn on automated sync again: the Application, then `bootstrap`, which restores `cluster`, which restores the others from git.

## Service levels

The [SRE guideline](../docs/guidelines/sre.md) sets how a project runs its services, and the [production readiness guideline](../docs/guidelines/production-readiness.md) sets the rows that each service meets. [The guideline index](../docs/guidelines/index.md) lists each guideline. This section holds the SLOs of the product and the decisions of the owner about them. The decisions about one cluster are in `k8s/README.md` of dan-petty/homelab. [Tracker #5541](https://github.com/dan-petty/devops-cli/issues/5541) holds the open SRE and production readiness gaps, so this section holds no gap row. The service dashboards, `devops prometheus rules list` and `devops roadmap review run` give the measured values.

`catalog.toml` of the environment tree is the catalog data: the Applications, the tier, the data class and the dependencies of each service. `devops k8s catalog` reads it. A new service adds its entry in the pull request that adds the service (rule SRE1). A service that no Application of the tree deploys has `applications = []`. The column `Repository` of `CATALOG.md` comes from the labels `roadmap.devops-cli/owner` and `roadmap.devops-cli/repo` of the Applications, and `devops k8s catalog --check` exits 1 for an Application of a service that does not have both (#11567).

**SLOs.** The window of each SLO is 28 days. SLO 5 is the default of the service dashboards (`monitoring/dashboards/services.toml` of the environment tree) until an agent proposes another target as the [SRE guideline](../docs/guidelines/sre.md#slos-and-error-budgets) says, and the merge of its pull request approves it. Each other SLO is a Sloth spec under `k8s/devops/monitoring/slos/` of the product repository, with environment overrides under `devops/monitoring/slos/` of the environment tree; the spec holds its objective, its error budget and the window: `src/devops_cli/prometheus/slo_render.py` renders the rule groups of `devops/monitoring/prometheus-rules-values.yaml` from the specs using `sloth generate`. SLO 5 has no spec yet, so its objective stays in this table.

**Service tables.** A table of `services.toml` names a Sloth spec of the product by its path, such as `sloth_spec = "k8s/devops/monitoring/slos/llm-gateway-requests.yaml"`. When neither the folder of the file nor the current folder holds it, the running devops-cli reads the spec that its release ships, so run the generator of the release that the environment tree pins (#10399). A table of a workload that an operator makes, such as `seaweedfs-s3`, names the service of `catalog.toml` that owns it in `catalog_service`, because no render holds the workload (#10402). That service needs a workload in the namespace of the table, or a `Gateway` there with the name of the workload, whose controller makes the Deployment (#10834).

| SLO | Service | SLI: good events / valid events | Spec | Objective | Error budget |
| :--- | :--- | :--- | :--- | ---: | ---: |
| 1 | Roadmap Service | Row runs with `result="success"` / row runs with `result` `success` or `error`, for each row and repository (`devops_cli_service_jobs_total` of the jobs `roadmap-sweep` and `roadmap-metrics`). A row with no failed run has the error ratio 0 | [`slos/roadmap-service-rounds.yaml`](devops/monitoring/slos/roadmap-service-rounds.yaml) | — | — |
| 2 | Runner Jobs | Runner Jobs of each row of CronJob `devops-cli-runner` (`devops-cli-implement-*`, `devops-cli-runner-*`, `devops-cli-fix-checks-*`, `devops-cli-fix-conflict-*`, `devops-cli-docs-audit-*`, `devops-cli-infra-plan-*`, `devops-cli-infra-apply-*`) and review Jobs (`review-<pull>-<head>`) that end in under 3,600 s / those Jobs that end, and 1 when no Job ended; a failed Job does not count | [`slos/runner-jobs-duration.yaml`](devops/monitoring/slos/runner-jobs-duration.yaml) | — | — |
| 3 | LLM gateway | Gateway requests with no failure / gateway requests (`litellm_proxy_*_requests_metric_total`), without the background health checks and without the requests that the gateway refuses with HTTP 429 because a key reached its request limit (`exception_class="HTTPException"` and `exception_status="429"`, not on the route `/v1/systemone`); a provider 429, a 5xx and a 499 still count | [`slos/llm-gateway-requests.yaml`](devops/monitoring/slos/llm-gateway-requests.yaml) | — | — |
| 4 | LLM gateway | Gateway requests that end in under 60 s / gateway requests (`litellm_request_total_latency_metric_bucket`), without the background health checks | [`slos/llm-gateway-latency.yaml`](devops/monitoring/slos/llm-gateway-latency.yaml) | — | — |
| 5 | Roadmap Service | Requests of the route `devops/roadmap-service` with no 5xx answer / requests of the route (`agentgateway_requests_total`, label `status`) | — | 99.9 % | 0.1 % of the requests |
| 6 | Brain endpoint | Read calls of `brain-mcp` with an answer / read calls (`devops_cli_brain_mcp_requests_total`); outcome `unavailable` or `error` and a 5xx answer that the Gateway makes (`agentgateway_requests_total`, `reason` not `Upstream`) are errors; outcome `missing` (no such entry) or `refused` (a wrong call) is a mistake of the client and no error; ticket alerts only | [`slos/brain-mcp-availability.yaml`](devops/monitoring/slos/brain-mcp-availability.yaml) | — | — |
| 7 | Brain endpoint | Read calls of `brain-mcp` that end in under 2.5 s / read calls (`devops_cli_brain_mcp_request_duration_seconds_bucket`); ticket alerts only | [`slos/brain-mcp-latency.yaml`](devops/monitoring/slos/brain-mcp-latency.yaml) | — | — |

SLO 2 counts the runner Jobs of each row of CronJob `devops-cli-runner` and the review Jobs `review-<pull>-<head>` (#10492). It counts in each window only the Jobs that ended in it, that is whose completion time is at or after the start of the window. kube-state-metrics shows a Job only while the Job object exists, and a failed Job has no completion time, so a failed Job does not count. A window with no completed runner Job reads an error ratio of 0.

**Owner values.**

- **Incident trigger 1.** A burn rate of 14.4x or more for 1 hour or more, with at least 20 events. 14.4x is the 1-hour page rate of a 30-day window. The default of the guideline for 28 days is 13.44x. The value stays here until the settings of the incident job (#5477) hold it.
- **Pages.** One owner holds one 12-hour shift each day, so the page budget is 2 pages a day.

**Accepted exceptions.**

- Git holds ConfigMap `devops-cli-config` as `k8s/devops/configmap.yaml`, and Argo CD syncs it. On a native cluster without Argo CD, `deploy-stack` renders `devops-cli-config`. Git keeps no Secrets ([Cluster Secrets](#cluster-secrets)) and no cluster override values ([Homelab Values at Deploy Time](#homelab-values-at-deploy-time)).
- The sweep and its Valkey keep state on `local-path` volumes, which stop with their node ([ADR 0047](../docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md)). The off-node backup of owned state limits the loss.

**Runbooks for the whole system:** the [stop switch](../docs/CLUSTER.md#stop-switch), the planned maintenance (`k8s/README.md` of dan-petty/homelab), the [recovery of Argo CD](#recovery) and the [failure recovery matrix](../docs/ROUTINE_TASKS.md#4-failure-recovery-and-troubleshooting-matrix).

## Alerting

The [SRE guideline](../docs/guidelines/sre.md) sets the method of the SLOs, the burn-rate alerts, the page and ticket targets and the incident steps. [Service levels](#service-levels) holds the SLOs. This section holds the rules of the product. The rules of the cluster, Alertmanager, its receiver and the planned maintenance are in `k8s/README.md` of dan-petty/homelab (Alerting).

CronJob `roadmap-incident` opens an incident issue for a Sloth `page` alert that fires for 1 hour or more with 20 events or more in its SLO window and an error count of 2 or more over the last hour, and none for a `ticket` alert. For `runner-jobs/duration` that count holds only the slow Jobs that ended in the last hour (#10339) ([docs/CLUSTER.md](../docs/CLUSTER.md#incident-responder), #10320).

The product rules, the groups that select a `devops_cli_*` series, are in `devops/monitoring/prometheus-rules-values.yaml`, under `serverFiles.devops_cli_alerting_rules.yml` (#5292), and the 1-minute Loki recording rules of the job result lines are in `devops/monitoring/loki-rules-values.yaml` (#8901). The `prometheus` Application of the environment gives the chart this file after the values of the environment, and `devops k8s deploy-stack` gives `helm upgrade` the files in the same order. The row work series that more than one consumer reads have a group of recording rules (#4562): the group `roadmap-service-recording` records `repo_lane_row:devops_cli_service_jobs_total:increase1h`, the jobs of the last hour by repository, row and result, `service:devops_cli_service_budget_requests_per_limit:ratio`, the spent requests of the last hour over the hourly budget, `repo_row_class:devops_cli_service_job_suspended:max`, the rows that wait after a failed round by repository, row and class, and `devops_cli:roadmap_pending_work:sum`, the Workflows that wait in the phase `Pending` (the gauge of the Workflows controller, so it counts each Pending Workflow, also `infra-drift` and `rag-ingest`). Each rule of the group, except the pending work rule, matches `job=~"roadmap-service|roadmap-.+"` and drops the `job` label, so one recorded series holds the series of the Service and of a `roadmap-<row>` pod, and a move of the row work changes one name in the group and no consumer. The budget used ratio rule also matches `job!~"roadmap-stage|roadmap-implement|roadmap-fix-checks|roadmap-fix-conflict"`, because a pod of each of these Jobs reports the same shared window as the Service, and `RoadmapStageGitHubRequestsHigh` watches the requests of the stage Jobs. The rule of the suspended gauge reads the sample of the newest pod of each label set in the last hour, because a later pod sends the reset to 0 as its own series (#11126). The row work alerts `RoadmapServiceJobsFailing`, `RoadmapServiceGitHubRequestsHigh` and `RoadmapServiceRowSuspended` read the recorded series, and the router health selectors keep `job="roadmap-service"`, because the router keeps its own job. An alert on another series of the row pods selects `job="roadmap-sweep"` or `job="roadmap-metrics"`, the jobs of the pods that send it (#11126), and its cases are in `tests/fixtures/prometheus_rules/roadmap_row_pods_tests.yaml`. The cases of the group are in `tests/fixtures/prometheus_rules/roadmap_service_recording_tests.yaml`. The group `roadmap-job-grades` (#5172) records 6h, 24h, and 7d attempts, successes, first-pass attempts, infrastructure cut share, Wilson 95% confidence bounds, point and 30-attempt-gated job grades, and per-success resource series from the 1-minute Loki remote-write series, with offline cases in `tests/fixtures/prometheus_rules/roadmap_job_grades_tests.yaml`.

| Alert | Fires when | For | Severity | Do this |
| :--- | :--- | :--- | :--- | :--- |
| `RagIngestBehind` | The rule reads `devops_cli_rag_ingest_last_success_timestamp_seconds` over the last day for each repository, and over the last hour for the alert with no repository. It fires when no RAG ingestion run succeeded for repository `{{ $labels.repo }}` in the last 30 minutes (1,800 s, ten schedule periods), also when its series is stale. A pass takes one repository after the other, and the files of a merge take 3 to 10 minutes, so a shorter gap is normal (#11887). The scheduled ingest waits the `Retry-After` delay of the gateway embedding request limit and embeds the batch in the same pass, while manual `devops ai rag index` keeps the default of no wait. So the alert means that no pass indexed the repository with success for 30 minutes: the passes failed, one pass took too long, or each pass stopped at its deadline before this repository was done (`result="deadline"`, #11750). The alert of a repository that a person removed ends one day after its last success. An alert with no `repo` label fires only when Prometheus has no sample of the series in the last hour. | — | warning | Read the status and logs of CronWorkflow `rag-ingest` in namespace `devops` (`kubectl -n devops logs -l app.kubernetes.io/name=rag-ingest`) and confirm Qdrant is reachable on TCP 6333. |
| `RoadmapPersonCauseInflowHigh` | The typed person causes added more than 24 items to the roadmap in the last day, over the daily cap of one item an hour. | 0m | warning | Read the inbox with `devops roadmap inbox`, answer the oldest items first, and check that one cause does not add the items in a loop (docs/ROADMAP_WORKFLOW.md, Inbox). |
| `ArgoWorkflowFailed` | A run of the Argo WorkflowTemplate `{{ $labels.name }}` ended in the phase Failed or Error in the last hour, also the first failure of a template. | 0m | warning | List the Workflows and the CronWorkflows that use the template with `kubectl -n devops get workflows,cronworkflows`, then read the logs of the failed Workflow in Loki. The pod log of `roadmap-sweep` and `roadmap-metrics` does not hold the error of a failed row: read it with the Loki query in the description of the alert. |
| `GitHubSettingsDriftFailed` | A Workflow of `github-settings-drift` ended in phase `Failed` in the last hour, including the first failure sample (`#5328`). A drift finding ends the Workflow `Succeeded` (`#10924`) and fires `GitHubSettingsDrift`. The alert reports a failed run: a check error, or a `resolve` step with no `tf.stacks` entry that has a `repo` and a path under tf/github/ (`#9284`). | 0m | warning | List the Workflows with `kubectl -n devops get workflows -l workflows.argoproj.io/workflow-template=github-settings-drift` and inspect the drift diff or error in Loki. For a failed `resolve` step, add the entry or suspend the CronWorkflow in the environment overlay. |
| `ArgoWorkflowPendingTooLong` | At least one Workflow of `devops` is in the phase Pending (`argo_workflows_gauge`), and no Workflow took a mutex or a semaphore slot in the last 30 minutes (`argo_workflows_locks_taken_total`). A queue that moves on a lock does not fire it (#10732). | 15m | warning | List the Workflows with `kubectl -n devops get workflows` and read the message of each Pending Workflow. Then read the logs of the Workflow that holds the lock in Loki. The controller does not start Workflows, or a held lock does not come free. |
| `DevopsCommandFailuresHigh` | More than 1000 commands of one command group fail in one hour in one job, for 15 minutes: a command fails in a loop (#8408). The rule reads `devops_cli_command_total{status="error"}` by `job` and `command`, so the verdict exits of a check and the usage errors of Typer stay out of it (#9220). A loop of `devops gh api rate_limit` failed about 6000 times each hour. In the other hours of 15 days, one group of one job failed at most 480 times. | 15m | warning | Find the commands and the class of their error in the Loki records of the job on the logger `devops_cli.command_result`, with the field `cli_command` of the group ([TELEMETRY.md](../docs/TELEMETRY.md), Failed-Command Record). Stop the process that runs the loop, and record the cause in an issue. |
| `ResearchCriticalFindings` | The last `devops research sweep` of the last 7 days found a critical advisory that affects a pin of the project (#3899). The sweep sets zero for a severity with no finding, so a clean sweep ends the alert. A sweep with a lookup that got no answer sets no value. | — | critical | Read the candidates that the sweep filed, or run `devops research advisories`, and update the pin. Run the sweep again. |
| `ResearchSweepNotRunning` | CronJob `research-sweep` (`k8s/devops/cronjob-research-sweep.yaml`, schedule `0 */6 * * *`) sent a sample of `devops_cli_research_open_findings` in the last 7 days but none in the last day. | — | warning | Read the status and the log of its last Job with `kubectl -n devops get jobs -l app.kubernetes.io/name=research-sweep`. |
| `RepositorySettingsDrift` | The last nightly drift check of the last 2 days (CronJob `repos-drift`, #6783) found onboarding rows of a repository of `service.repos` that need a change: `pending`, `failed` or `waiting`. The settings of an OpenTofu root are not in these rows: `github-settings-drift` compares them (#5328). | — | warning | Read the rows in the log of the last Job of `repos-drift`, or run `devops repos onboard <owner>/<name> --plan` with your own login. Apply them with `--confirm` ([onboard](../docs/repos/onboard.md#the-nightly-job)). |
| `GitHubSettingsDrift` | The last nightly check of the last 2 days (CronWorkflow `github-settings-drift`, #11630) found GitHub settings that differ from the state of an OpenTofu root: a change that no apply made, such as a change in the GitHub UI. A change that `devops tf drift` ignores, such as `etag`, does not count, and a check that failed fires `GitHubSettingsDriftFailed`. | — | warning | Run `devops tf drift <root>` in a checkout of the repository. It names each resource and its changed attributes. Run `devops tf converge <root>` to set the declared value again, or change the entry of the root. |
| `RepositorySettingsUnreadable` | The last nightly drift check of the last 2 days could not read rows of a repository, so it cannot say that the repository matches its baseline. A not readable row never fires `RepositorySettingsDrift`. The log of the last Job of `repos-drift` gives the reason of each row: a runner image with no `copier` program (dan-petty/devtools pull request 43), or a permission that the token of the drift check does not have. | — | warning | Read the reason of each row in the log of the last Job of `repos-drift`. Fix the image or the permission set `CONST_GITHUB_APP_DRIFT_TOKEN_PERMISSIONS`: GitHub gives the Code Quality setup of row 4 only with Administration write, so the installation must grant it (#6888). |
| `RepositoryDriftCheckStopped` | CronJob `repos-drift` sent a result in the last 7 days but none in the last 2 days. An error before the reports, such as a refused App token, sends no result. | — | warning | Read the status and the log of its last Job with `kubectl -n devops get jobs -l app.kubernetes.io/name=repos-drift`. |
| `BrainTaskLate` | Project brain upkeep task `{{ $labels.task }}` on job `roadmap-brain` (`CronWorkflow` `brain-daily`, 20:45 UTC) has not started or succeeded within 26 hours, or has no success sample for 30 hours (#4699, #9153, #9640, #11723). | 0m | warning | Read CronWorkflow `brain-daily` logs in Loki (`logger="devops_cli.roadmap.brain"`) and inspect `devops_cli_brain_task_last_success_timestamp_seconds` on the Project Brain dashboard. |
| `BrainTaskFailing` | Project brain upkeep task `{{ $labels.task }}` ended with a result outside `ok`, `partial` or `planned` in the last 24 hours on job `roadmap-brain` (#4699, #9640). | 10m | warning | Check the failing task logs of `roadmap-brain` in Loki and run `devops roadmap brain repair` if state needs recovery. |
| `BrainValkeyFallback` | More than 10% of project brain reads for store `{{ $labels.store }}` fell back from Valkey in the last hour (#4699). | 30m | warning | Inspect `valkey-devops` and `valkey-roadmap` health, memory, and client errors on the Project Brain dashboard. |
| `BrainSyncLagHigh` | Brain sync lag for repository `{{ $labels.repo }}` (`{{ $labels.store }}`) stayed above 6 hours (#4699). | 30m | warning | Inspect `alternatives` `brain-sync` logs in Loki and verify `valkey-roadmap` connectivity from `roadmap-service` and `roadmap-*` pods. |
| `BrainCapRefusals` | The proposals step refused at least one proposal at its capacity cap in the last day on job `roadmap-brain` (#9640). | 0m | warning | Check the cap in `brain.entries_repo_max` and `brain.entries_owner_max` settings, review the entries of the scope, and retire or merge old entries to make room. |
| `BrainMcpDown` | Deployment `brain-mcp` wants a replica and has had none ready for 5 minutes, so no workstation agent can reach the project brain (#9693). | 5m | warning | Read the events with `kubectl -n devops describe deployment/brain-mcp` and the log with `kubectl -n devops logs deployment/brain-mcp`. `McpServerUnavailable` watches `mcp-server` only. |
| `BrainBytesNearBudget` | All brain hashes of `valkey-roadmap` hold over 80 % of their 16 MiB budget (#9693). | 15m | warning | Read the `devops_cli_brain_hash_bytes` gauge by kind to find the hash that grew, and retire or merge old entries before a write is refused at the cap. |
| `BrainProposalBacklog` | The oldest workstation or curator proposal waits for over 3 days while the daily task runs in mode `on` (#9693). | 1h | ticket | Read the last run of the proposals task in Loki and clear the queue with the accept step. A `brain_left_out` line names a damaged proposal. It gets no decision and does not count here, and it ends 45 days after the first run that reads it, or earlier, so it needs no step (#11885). |
| `BrainConflictsGrowing` | The least number of open brain conflicts of the last day is over the greatest number of 14 days ago (#9693). | 0m | ticket | Read the `conflict_with` labels of the entries and run the review. |
| `BrainSearchDegraded` | Over 20 % of at least 20 brain searches of the last hour were `degraded` or `unavailable` (#9693). | 0m | warning | Read the `unavailable` field of the answers and the state of Qdrant, the model gateway and `valkey-roadmap`. For `docs` and `decisions`, the warning with the text `of the project brain failed` of the service `brain-mcp` in Loki names the tier and the cause, for example `HTTP 401` with no embedding key. |
| `BrainSpendHigh` | The 7-day project brain spend across `brain_*` rows exceeded 1.20 USD (#4693). | 0m | warning | Check the `brain spend 7 days` panel on the Project Brain dashboard and verify `roadmap.brain.weekly_cap_usd`. |
| `ValkeyRoadmapDown` | `valkey-roadmap` pod `{{ $labels.pod }}` in namespace `devops` reported `redis_up == 0` for 5 minutes (#4563). | 5m | critical | Check `kubectl -n devops get pods,events -l app.kubernetes.io/instance=valkey-roadmap` and `valkey-roadmap` logs; normal roadmap rounds fail closed until the store answers. |
| `ValkeyCacheCommandsRefused` | Valkey refused more than 100 commands of a job with the error `reply` or `auth` in 30 minutes, for 15 minutes (#9201). The normal rate is 10 to 20 reply errors an hour, and a stale ACL refused 278,000 commands of the Service in 4 days with no alert. | 15m | warning | Check the secret of the cache first: run `devops k8s push-secrets --plan`, and push the keys that it reports as stale. Then read `devops_cli_valkey_cache_errors_total` by the `op` label on the Project Brain dashboard. |
| `ClaudeSpendDailyHigh` | The calls of `claude-sonnet-5-5` and `claude-sonnet-5-6` together cost more than 15 USD in the last 24 hours, from the 24 hour increase of the gateway counter `litellm_spend_metric_total{model=~"claude-sonnet-5-[56]"}` (#4222, #9201, #11153). The rule keeps the spend of a counter that reset. The highest normal day is 5.59 USD, and a failed stage burst costs about 21 USD per hour. | — | warning | Read the cost page of the AI spend dashboard, find the caller by the `end_user` label, and stop the job. Set the threshold again with the data of a month. |
| `HostedSpendDailyHigh` | The calls of all hosted models cost more than 25 USD in the last 24 hours (#4222, #9201). The rule sums the 24 hour increase of the gateway counter `litellm_spend_metric_total` and the increase of `devops_cli_ai_spend_usd_total` with a `provider` other than `gateway`. The gateway counter holds the hosted spend, so a day whose devops-cli series is missing still alerts. | — | warning | Read the cost page of the AI spend dashboard, find the caller by the `end_user` label, and stop the job. |
| `AiSpendTelemetryCoverageLow` | The 6 hour increase of `devops_cli_ai_spend_usd_total{provider="gateway"}` is under 0.8 of the 6 hour increase of the gateway counter `litellm_spend_metric_total`, and the gateway spent at least 0.5 USD, for 1 hour (#9201). Both increases use an `anchored` range, because `increase` alone gives a short Job series more than the Job spent (#11104). The rule also fires when the devops-cli counter has no series, which is the defect that it exists for. | 1h | warning | Find the missing or lagging series first: read `devops_cli_ai_spend_usd_total` by the `provider` and `job` labels, then read the path of the stage Jobs that `#9034` fixed. Read the spend on the AI spend dashboard, and the log of the job in Loki. |
| `ClaudeAnsweredByFallback` | Another model answered more than 15 calls of a Claude model in the last hour, for one HTTP status (#11176). The rule sums the 1 hour increase of the gateway counter `litellm_deployment_successful_fallbacks_total` by `requested_model`, `fallback_model` and `exception_status`. The caller gets HTTP 200, so no job fails. | — | warning | Read the credit of the account in the Anthropic console: HTTP 400 can mean that it ended. When it ended, add credit or set the task of the caller back to DeepSeek. When the credit is not the cause, Anthropic refused an incorrect request, for example a forced `tool_choice`. The gateway log does not hold the error of a call that a fallback answered. HTTP 408 means that Sonnet sent no output in time: read `stream_ttft_timeout` of the group in the homelab gateway config. HTTP 429 has two sources, and the label `exception_class` of the counter names the source. `Anthropic.RateLimitError` is a rate limit of Anthropic: lower the number of calls at one time. `RouterRateLimitError` is the cooldown of the gateway after repeated failures of any kind, for example an outage, a refused key or a rate limit: read the original status in `litellm_deployment_failure_responses_total{requested_model=~".*claude.*"}` by `exception_status`. |
| `OpenRouterReconcileJobFailed` | Daily OpenRouter spend reconciliation Job `{{ $labels.job_name }}` failed (#6165). The Job stays for one hour after it ends, so the alert ends then. | — | warning | Check `kubectl -n devops logs job/{{ $labels.job_name }}`, and after that hour the log of the Job in Loki, by the label `app_kubernetes_io_name="openrouter-reconcile"`. |
| `RoadmapServiceJobCreateRefused`, `RoadmapProviderKeySpendLimit` | The Kubernetes API refused a Job create of a row (HTTP 403 or 422, the admission policy of the Service Jobs), or the provider key or a gateway budget behind the LLM gateway reached its spend limit (a gateway budget resets at the end of its period) | — | critical | See [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service, Alerts. |
| `RoadmapServiceGitHubThrottled` | Less than 10% of the GitHub budget of `core` or `graphql` remains for the roadmap Service or a stage Job, from `devops_cli_github_rate_limit_remaining` over `devops_cli_github_rate_limit_limit` (#9201). The rule reads the budget that remains, not a throttle wait, because a pacing wait happens while the budget is healthy. `code_search` stays out, because its normal low is 0.1. | 10m | warning | Lower `service.github_requests_per_hour` or remove a repository from `service.repos`, then run `devops k8s deploy-stack --stack devops`. Read the row GitHub API of the `devops-cli Telemetry` dashboard; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service, Alerts. |
| `RoadmapServiceJobsFailing` | All jobs of one row of a repository failed in 1 hour, from the recorded series `repo_lane_row:devops_cli_service_jobs_total:increase1h` of the group `roadmap-service-recording` | 30m | warning | Read the error with the Loki query in the description of the alert and repair the cause, or see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service, Alerts. |
| `RoadmapSweepStalled` | The reconcile sweep stalls: no complete sweep of a repository in 15 minutes (#4574). A missing sentinel of `valkey-roadmap` and a halt stop the sweeps of each repository | 25m | critical | See [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service, Alerts. |
| `RoadmapServiceRestarted`, `RoadmapServiceMemoryNearLimit`, `RoadmapServiceUnavailable`, `RoadmapServiceGitHubRequestsHigh`, `RoadmapServiceModelRequestsHigh`, `RoadmapServiceRowSuspended` | The roadmap Service pod restarts (the `reason` annotation gives the last termination reason of the `service` container, or `Unknown` when `kube_pod_container_status_last_terminated_reason` is absent), uses almost all of its memory limit or is unavailable, the GitHub requests of its jobs waited more than 900 seconds in an hour for the shared request window, the model requests of its jobs in an hour are above 3 times the median hourly count of the last 7 days and above 1,500, or a row stays suspended; `RoadmapServiceRowSuspended` reads the recorded series `repo_row_class:devops_cli_service_job_suspended:max` of the group `roadmap-service-recording` | 0–30m | warning | See [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service, Alerts. |
| `DevopsPodProcessesNearLimit` | The tasks (processes and threads) of a pod of namespace `devops` are above 50% of the process limit of the pod for 15 minutes (#8405) | 15m | warning | See [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service, Alerts. |
| `DevopsCliMetricSeriesOverBudget` | One `roadmap-service` pod exports more than 8,000 series (`scrape_samples_scraped`) on `/metrics` for 30 minutes (#8023). | 30m | warning | Query `topk(10, count by (__name__) ({job="roadmap-service"}))` to find high-cardinality series and trim unused counter labels ([TELEMETRY.md](../docs/TELEMETRY.md#metric-series-budget)). |
| `RoadmapServiceWebhookEventMissing` | The roadmap Service got no `issues` webhook delivery with an outcome other than `rejected` in 6 hours, or no matching series exists | 0m | warning | Check the event subscriptions of the GitHub App (#7944) and the `/metrics` scrape of the Service; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service, Alerts. |
| `RoadmapServiceRounds` (`sloth_severity="page"`) | The roadmap Service rounds SLO exceeds its fast burn rate (1 h / 5 min at 13.44x or 6 h / 30 min at 5.6x of its 1 % error budget), generated by Sloth. | — | page | Read the failing row in `devops roadmap inbox`, and its error with the Loki query of `RoadmapServiceJobsFailing` in [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service, Alerts. The pod log can have no error text. |
| `RoadmapServiceRounds` (`sloth_severity="ticket"`) | The roadmap Service rounds SLO exceeds its slow burn rate (1 d / 2 h at 2.8x or 3 d / 6 h at 0.93x of its 1 % error budget), generated by Sloth. | — | ticket | Open an issue for the failing row with `devops roadmap intake`, and read the trend on the Service dashboard. |
| `RunnerJobsDuration` (`sloth_severity="page"`) | The runner Jobs duration SLO exceeds its fast burn rate (1 h / 5 min at 13.44x or 6 h / 30 min at 5.6x of its 10 % error budget), generated by Sloth. | — | page | Read the runner Jobs of each counted kind with `kubectl -n devops get jobs -l app.kubernetes.io/name=devops-cli-job`, and the log of the Job that ran over 3,600 s. |
| `RunnerJobsDuration` (`sloth_severity="ticket"`) | The runner Jobs duration SLO exceeds its slow burn rate (1 d / 2 h at 2.8x or 3 d / 6 h at 0.93x of its 10 % error budget), generated by Sloth. | — | ticket | Open an issue for the slow Jobs with `devops roadmap intake`, or adjust the 3,600 s limit or objective in its Sloth spec. |
| `LlmGatewayRequests` (`sloth_severity="page"`) | The LLM gateway requests SLO exceeds its fast burn rate (1 h / 5 min at 13.44x or 6 h / 30 min at 5.6x of its 0.5 % error budget), generated by Sloth. The SLO leaves out requests that the gateway refuses with HTTP 429 because a key reached its request limit (`exception_class="HTTPException"` and `exception_status="429"`, not on the route `/v1/systemone`); a provider 429, a 5xx and a 499 still count. | — | page | Read the request panels of the LLM stack dashboard and the log of the gateway pod (`kubectl -n llm logs deployment/llm-gateway`); a refused provider key or a cooled backend is the cause. |
| `LlmGatewayRequests` (`sloth_severity="ticket"`) | The LLM gateway requests SLO exceeds its slow burn rate (1 d / 2 h at 2.8x or 3 d / 6 h at 0.93x of its 0.5 % error budget), generated by Sloth. The SLO leaves out requests that the gateway refuses with HTTP 429 because a key reached its request limit (`exception_class="HTTPException"` and `exception_status="429"`, not on the route `/v1/systemone`); a provider 429, a 5xx and a 499 still count. | — | ticket | Open an issue for the failing requests with `devops roadmap intake`, or adjust the objective or backend in its Sloth spec. |
| `LlmGatewayLatency` (`sloth_severity="page"`) | The LLM gateway latency SLO exceeds its fast burn rate (1 h / 5 min at 13.44x or 6 h / 30 min at 5.6x of its 5 % error budget), generated by Sloth. | — | page | Read the latency panels of the LLM stack dashboard and the log of the gateway pod (`kubectl -n llm logs deployment/llm-gateway`); a backend holding a call past 60 s is the cause. |
| `LlmGatewayLatency` (`sloth_severity="ticket"`) | The LLM gateway latency SLO exceeds its slow burn rate (1 d / 2 h at 2.8x or 3 d / 6 h at 0.93x of its 5 % error budget), generated by Sloth. | — | ticket | Open an issue for the slow backend with `devops roadmap intake`, and read the trend on the LLM stack dashboard. |
| `BrainMcpAvailability` (`sloth_severity="ticket"`) | The brain endpoint availability SLO exceeds its slow burn rate (1 d / 2 h at 2.8x or 3 d / 6 h at 0.93x of its 1 % error budget), generated by Sloth. | — | ticket | Read `kubectl -n devops logs deployment/brain-mcp` and the outcome panels of the project brain dashboard. The `error` outcome means that a command failed or timed out, that the store does not answer, or that an answer is no JSON object, and `unavailable` means that no tier of a search answered. A wrong entry id (`missing`) and a wrong call (`refused`) do not start this alert. |
| `BrainMcpLatency` (`sloth_severity="ticket"`) | The brain endpoint latency SLO exceeds its slow burn rate (1 d / 2 h at 2.8x or 3 d / 6 h at 0.93x of its 5 % error budget), generated by Sloth. | — | ticket | Read the duration panel of the project brain dashboard, then the answer time of the embedding model and of Qdrant. |
| `LlmGatewayNoFirstToken` | 3 or more 2xx calls of model group `{{ $labels.model }}` in 30 minutes recorded no time-to-first-token sample (#5999). | — | warning | Check the gateway pod log (`kubectl -n llm logs deployment/llm-gateway`) and upstream provider health for `{{ $labels.model }}`. |
| `LlmGatewayFirstTokenSlow` | The median time to the first token of model group `{{ $labels.model }}` stayed above 30 s for 15 minutes (#5999). | 15m | warning | Read the latency panels of the LLM stack dashboard and check upstream provider health for `{{ $labels.model }}`. |
| `RoadmapServiceDecisionFallbackHigh` | More than 20% of decisions for a registered decision point used the fallback resolver over 1 hour (#4868). | 1h | warning | Read the decision records in Loki and inspect `ai.decision_model` and the cuts file of the point. |
| `RoadmapStewardSpendDailyHigh` | The resolve and split rows together spent more than 1 USD in the last 24 hours (#4822). | — | warning | Open the `Steward Row Spend` panel of `roadmap-pipeline`, find the active job in Loki, and pause or inspect the row if it loops past its run cap. |
| `RoadmapResolveNoSuccess` | CronWorkflow `roadmap-resolve` ran in the last 8 hours (two 4-hour schedule periods, counted by `argo_workflows_workflowtemplate_triggered_total`) with zero `Succeeded` runs (#4822, #8886). | — | warning | Check the logs of CronWorkflow `roadmap-resolve` and run `devops roadmap resolve --dry-run` to inspect why runs failed. |
| `RoadmapSplitNoSuccess` | CronWorkflow `roadmap-split` ran in the last 12 hours (two 6-hour schedule periods, counted by `argo_workflows_workflowtemplate_triggered_total`) with zero `Succeeded` runs (#8886). | — | warning | Check the logs of CronWorkflow `roadmap-split` and run `devops roadmap split --dry-run` to inspect why runs failed. |
| `RoadmapResolveUsefulShareLow` | Less than 50% of marked resolve items changed state or closed within 7 days over 14 days, with at least 20 items measured (#8886). | — | warning | Propose setting `roadmap.resolve.mode` to `plan` in a pull request and inspect recent resolve answers. |
| `RoadmapSplitUsefulShareLow` | Less than 50% of marked split items changed state or closed within 7 days over 14 days, with at least 20 items measured (#8886). | — | warning | Propose setting `roadmap.split.mode` to `plan` in a pull request and inspect recent split proposals. |
| `RoadmapJobGradeDrop` | A workflow with 30 or more scored 7-day attempts dropped its Wilson upper bound below its 3-day-prior held-grade floor (`clamp_max(grade, 90) / 100`) (#5919). | — | warning | Read failed attempts in Loki and run `devops roadmap eval grades`; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapJobBroken` | A workflow had 5 or more non-infrastructure attempts with zero successes in the last 6 hours (#5919). | — | warning | Inspect recent runner logs and run `devops roadmap eval grades`; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapJobInfraShare` | A workflow had 10 or more attempts in 24 hours with infrastructure cut share above 20% (#5919). | — | warning | Inspect provider, gateway, and runner health; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapJobResultsMissing` | Prometheus holds a `devops_cli:job_attempts:count1m` sample in 7 days but none in 3 hours while `up{job="roadmap-service"}` is 1 and 5 or more runs of `roadmap-alternatives`, `roadmap-implement`, `roadmap-refine` or `roadmap-stage` ended in the last 3 hours (`argo_workflows_workflowtemplate_triggered_total`); the alert holds for 15m, so a quiet Service does not fire it (#5919, #12443). | 15m | warning | Inspect the Loki ruler, remote write, and result log format; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapFixChecksJobWithoutResult` | A fix-checks Job of `{{ $labels.repo }}` ended in the last hour without writing a result line (`none`, `error`, or `deadline`). | — | warning | Inspect the Job with `kubectl -n devops get jobs -l app.kubernetes.io/component=roadmap-fix-checks`; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapServiceImplementConsecutiveFailures` | The implement job of `{{ $labels.repo }}` stopped 3 times or more in a row with the failure class `{{ $labels.class }}`. | 0m | warning | Read the failed implement Jobs of the repository for that class, find the cause and fix it; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapStageGitHubRequestsHigh` | The `core` requests of the stage Jobs to GitHub were more than 90% of `service.github_requests_per_hour` in the last hour. | — | warning | Inspect active stage Jobs in namespace `devops`; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapServiceWebhookDeliveriesFailed` | More than 5 webhook deliveries for `{{ $labels.repo }}` failed since the last read by the metrics row. | — | warning | Read the failed deliveries on each GitHub App webhook in `{{ $labels.repo }}`; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapServiceGitHubWritesHigh` | The roadmap jobs, the pods of all rows included, sent more than 600 REST GitHub writes in the last hour. | — | warning | Inspect the logs of the Service and of the row pods in namespace `devops`; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapServiceSelfDeliveriesHigh` | The roadmap Service received more than 4 webhook deliveries of its own writes for each GitHub write in the last hour, with at least 50 GitHub writes in that hour. | `30m` | warning | Inspect Service webhook and worker loop logs; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapServiceWebSearchRefused` | A web search provider returned HTTP 402 or 429 in the last hour. The job `roadmap-service` and each `roadmap-` Job count, such as `roadmap-alternatives` and `roadmap-refine`. | — | warning | Check provider credits or rate limits for `{{ $labels.backend }}`; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapServiceAlternativesNotSearching` | No job `roadmap-service` or `roadmap-` Job ran a web search for 3 days while open roadmap items still lack an alternatives check. | 1h | warning | Check alternatives-check row schedules and web search provider status; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapServiceItemStuck` | A roadmap item stayed in one phase longer than 24 hours without an active unit or person cause. A parked item, which neither the stage row nor the implement row takes, does not count. An item that waits for a recorded date does not count before that date. The issue of this alert does not count. | 1h | warning | Run `devops roadmap inbox` to inspect the stalled item; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapIssueTwoBranches` | An issue branch count on `origin` stayed above 1 for 1 hour. | 1h | warning | Run `git ls-remote --heads origin` and inspect both branches; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapServiceToolUnused` | No row called a planner tool in 7 days, the tool has a series that is older than that, and a run with its toolset happened during that window. The jobs are `roadmap-service` and each `roadmap-` Job. | — | warning | Read the Planner Tools row on the `devops-cli AI & RAG Operations` dashboard and update or remove the tool; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `RoadmapToolErrorsRise` | The 24-hour error ratio of a tool in a row reached at least twice its 7-day ratio of the day before, across at least 50 calls, at least 10 errors and a ratio of at least 0.05, and it held for 1 hour (#9201). The floors keep a small sample quiet: a row that refuses 3 calls of 312 doubles a ratio of 0.48 % and needs no action. The rule leaves out the `exit_nonzero` errors of `command_class="pytest"`, because a failed pytest run is a normal implement outcome (#10575). A `timeout`, another command class and another tool still count. | 1h | warning | Inspect tool failure rows with `devops roadmap eval grades`; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Roadmap service. |
| `PageTextFetchesFailing` | More than half of the page fetches of the roadmap Jobs, and at least 5 of them, got no page in the last hour. | — | warning | Read the page warnings of the Jobs in Loki and the log of Deployment `browser`, and run `devops k8s browser-check`; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Browser server. |
| `BrowserUnavailable` | Deployment `research/browser` wants a replica and has had zero available replicas for 15 minutes. | 15m | warning | Run `kubectl -n research describe deployment/browser` and read its pod logs; see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Browser server. |
| `BrowserReleaseCheckFailing` | A Job of CronJob `browser-release-check` failed (`kube_job_status_failed > 0`), so the Playwright client of the Service and the browser server may have different major or minor releases (#9555). | — | warning | Read `kubectl -n devops logs job/{{ $labels.job_name }}` and run `devops k8s browser-check` (HTTP 428 means the releases differ); see [docs/CLUSTER.md](../docs/CLUSTER.md#alerts), Browser server. |
| `McpServerUnavailable` | Deployment `devops/mcp-server` wants a replica and has had zero available replicas for 10 minutes. | 10m | warning | Run `kubectl -n devops describe deployment/mcp-server` and read its pod logs; see [docs/CLUSTER.md](../docs/CLUSTER.md#mcp-server). |

## Dashboards

`devops grafana dashboards lint` (`src/devops_cli/grafana/linter.py`) checks every dashboard JSON under `k8s/devops/dashboards/`, including panels nested inside collapsed rows (#4743). Service dashboards from `src/devops_cli/grafana/service_dashboard.py` also emit `<uid>-rules.yaml` Prometheus recording rules so the burn-rate `timeseries` panel queries `slo:<uid>_burn_rate:<window>` without fixed windows. A spec with `variables` records `slo:<uid>_requests:<window>` and `slo:<uid>_failed_requests:<window>`, summed by the labels that its variable matchers name, and each chart filters them by the selected values (#7977). The Prometheus of the environment loads the rules file, else both charts are empty.

- **No `$__range` on non-instant graph panels**: `timeseries`, `graph`, and `barchart` panels reject `$__range` unless `instant` is `true` or the `@ end()` or `@ start()` modifier pins its window, as in `[$__range:$__interval] @ end()`, which is the same window at each step (#8692) (`stat` and `bargauge` panels may use `$__range`).
- **Use adaptive rate windows**: calls to `rate`, `irate`, `increase`, and `delta` inside graph panels require `[$__rate_interval]` or `[$__interval]`, not fixed durations such as `[5m]` or `[1h]`.
- **No constant fallback (`or vector(0)`)**: graph panels reject `or vector(0)` and constant `or` fallbacks so absent series stay empty or derive zero from the denominator.
- **Filter high-cardinality labels**: grouping by or interpolating any label in `CONST_GRAFANA_UNBOUNDED_LABELS` (`pod`, `release`, `workflow`, `sub_command`, `run_id`, `item`, `branch`, `host_name`, `client_ip`, `user_agent`) in a graph panel requires a positive matcher (`=` or `=~`) for that label in the query.
- **Filter only labels the metric carries (the live label rule)**: with `--live`, the lint reads the label names of each `devops_cli_` metric from Prometheus over 7 days and reports each `=` or `=~` matcher on a label that the metric does not have, naming the dashboard, the panel, the metric and the label (#9228). The check reads label names only, so a template variable needs no value. A metric with no series in the window gets no finding. The option reads `prometheus.url`. Without `--live`, and under `--dry-run`, the lint sends no request.
- **Override unit for `histogram_count` on duration panels**: a Prometheus target using `histogram_count` on a panel with default unit `s` or `ms` requires a `byFrameRefID` override matching its `refId` that sets `unit`.
- **Design rules on own dashboards**: the color, `fillOpacity`, unit (`CONST_GRAFANA_UNIT_IDS`) and value axis title (`axisLabel` ending with a unit in parentheses on `timeseries` and `barchart` panels unless `axisPlacement` is `hidden`) rules of [DESIGN.md](../docs/DESIGN.md#grafana) apply to your own dashboards (#8879). A time series with one line for each value of a label can use the mode `palette-classic`, and the zero `fillOpacity` holds a time series that draws lines only (#7996). A time series of the mode `fixed` that draws 2 or more series gives each query a color override of its own, and a query of one line for each label value ranks its entities with `topk` of 1 or 2 over a window that `@ end()` pins: the 2 largest and a query "Other" (#8692). A panel that states no color is drawn in the Grafana default palette, so the rule skips it. A copy of an upstream dashboard keeps its published style (#7942). It carries a `gnetId`, as a download from grafana.com does, or the tag `upstream`. Each other rule applies to it too.
- **State the empty case on counter panels**: a `stat`, `barchart` or `bargauge` panel whose query applies `increase()` or `rate()` to a metric name that ends in `_total` sets `fieldConfig.defaults.noValue` to `0` for a count or to a text that names the missing measurement for a share; a `table` panel of that kind sets `No events in range` (#9527).
- **State the empty case on every panel with a query target**: every panel with a query target sets a non-empty `fieldConfig.defaults.noValue` (for example `No data in the selected range.`); the lint reports a warning when the text is unset or empty, and a panel that states the empty case passes (#9727).
- **Name the blocking issue on blocked panels**: a panel whose query selects a metric that an open issue blocks names that issue in its description (`dan-petty/homelab#293`, #9527).

## Cluster secrets

Every Secret the stacks read comes from the workstation's OS keyring. `devops k8s push-secrets` writes them (workstation keyring → cluster, the reverse of `devops k8s sync-secrets`), and `devops k8s deploy-stack` runs the same push right after the namespaces, before any manifest or Helm release, with no wait for the rollouts that it starts. The table of a cluster is the rows of `cluster-secrets.toml` of the environment tree, then the product rows of `src/devops_cli/k8s/cluster_secrets.py`. A command fails when the environment tree has no `cluster-secrets.toml`. A pod that references a Secret with no row does not start: `kubectl -n <namespace> get pods` shows `CreateContainerConfigError`, and Argo CD shows the Application as degraded. Add a new secret as a row with a generator, in the file of the repository that holds its consumer, so that `push-secrets` makes its value: an agent writes no secret value. Argo CD applies a manifest when it merges, and a pod that reads a missing Secret does not start. So an agent runs `uv run devops k8s push-secrets --only <namespace>/<name> --plan` from the branch of the pull request, and then the push, before the merge of the manifest that reads the new Secret. The agent pushes only when the plan shows no key `differs`, `missing` or `invalid`, because the push never prints a value. The pull request merges only when a new plan shows `unchanged` (#6064). A person stores each typed value with `devops config set` before the push, because an agent would see it. Make the reference `optional: true` when the pod can start without it. A pull request that adds a Secret reference names the push command as its first line, so the agent pushes the Secret before the merge (#5200). After the merge, a second agent checks the pods that read the Secret. A failed check stops the step ([Agent Steps](../SECURITY.md#agent-steps)). The product rows:

| Secret | Key | Source | Required | When the keyring has no value | Stack | Restarted on create or change |
| --- | --- | --- | --- | --- | --- | --- |
| `llm/valkey-devops-auth` | `password` | keyring `valkey_devops_password` | yes | adopt the live value; else generate 64 hex | llm | `deployment/valkey-devops` |
| `llm/valkey-devops-auth` | `sweep` | keyring `valkey_devops_sweep` | yes | adopt the live value; else generate 64 hex | llm | `deployment/valkey-devops` |
| `llm/valkey-devops-auth` | `brain` | keyring `valkey_devops_brain` | yes | adopt the live value; else generate 64 hex | llm | `deployment/valkey-devops` |
| `llm/valkey-devops-auth` | `agent` | keyring `valkey_devops_agent` | yes | adopt the live value; else generate 64 hex | llm | `deployment/valkey-devops` |
| `llm/valkey-devops-auth` | `metrics` | keyring `valkey_devops_metrics` | yes | adopt the live value; else generate 64 hex | llm | `deployment/valkey-devops` |
| `llm/valkey-devops-auth` | `users.acl` | derived from keyring valkey_devops_password, keyring valkey_devops_sweep, keyring valkey_devops_brain, keyring valkey_devops_agent, keyring valkey_devops_metrics | yes | fail | llm | `deployment/valkey-devops` |
| `devops/valkey-roadmap-auth` | `brain` | keyring `valkey_roadmap_brain` | yes | adopt the live value; else generate 64 hex | devops | `deployment/valkey-roadmap`, `deployment/roadmap-service` |
| `devops/valkey-roadmap-auth` | `agent` | keyring `valkey_roadmap_agent` | yes | adopt the live value; else generate 64 hex | devops | `deployment/valkey-roadmap`, `deployment/roadmap-service` |
| `devops/valkey-roadmap-auth` | `metrics` | keyring `valkey_roadmap_metrics` | yes | adopt the live value; else generate 64 hex | devops | `deployment/valkey-roadmap`, `deployment/roadmap-service` |
| `devops/valkey-roadmap-auth` | `router` | keyring `valkey_roadmap_router` | yes | adopt the live value; else generate `token_urlsafe(32)` | devops | `deployment/valkey-roadmap`, `deployment/roadmap-service` |
| `devops/valkey-roadmap-auth` | `sweep` | keyring `valkey_roadmap_sweep` | yes | adopt the live value; else generate `token_urlsafe(32)` | devops | `deployment/valkey-roadmap`, `deployment/roadmap-service` |
| `devops/valkey-roadmap-auth` | `users.acl` | derived from keyring valkey_roadmap_brain, keyring valkey_roadmap_agent, keyring valkey_roadmap_metrics, keyring valkey_roadmap_router, keyring valkey_roadmap_sweep | yes | fail | devops | `deployment/valkey-roadmap`, `deployment/roadmap-service` |
| `devops/mcp-server` | `DEVOPS_CLI_MCP_TOKEN` | keyring `mcp_token` | yes | adopt the live value; else generate `token_urlsafe(32)` | devops | `deployment/mcp-server` |
| `devops/mcp-server` | `DEVOPS_CLI_ARGOCD_TOKEN` | keyring `argocd_mcp_token` | no | keep the live value with no keyring copy; else skip with a warning | devops | `deployment/mcp-server` |
| `devops/mcp-server` | `DEVOPS_CLI_GRAFANA_TOKEN` | keyring `grafana_mcp_token` | no | keep the live value with no keyring copy; else skip with a warning | devops | `deployment/mcp-server` |
| `devops/brain-mcp` | `DEVOPS_CLI_ROADMAP_BRAIN_TOKEN` | keyring `roadmap.brain.token` | yes | adopt the live value; else generate `token_urlsafe(32)` | devops | `deployment/brain-mcp` |
| `devops/brain-mcp` | `DEVOPS_CLI_ROADMAP_STATE_PASSWORD` | keyring `valkey_roadmap_brainmcp` | yes | adopt the live value; else generate `token_urlsafe(32)` | devops | `deployment/brain-mcp` |
| `devops/brain-mcp` | `DEVOPS_CLI_QDRANT_API_KEY` | JWT signed with keyring `qdrant.api_key`, collection `devops_rag`, access `r` | yes | fail | devops | `deployment/brain-mcp` |
| `devops/infra-ssh-key` | `id_ed25519` | keyring `infra_ssh_private_key` | no | adopt the live value; else skip with a warning | devops | none |
| `devops/renovate` | `DEVOPS_CLI_RENOVATE_GITHUB_APP_ID` | setting renovate.github_app_id | no | skip with a warning | devops | none |
| `devops/renovate` | `DEVOPS_CLI_RENOVATE_GITHUB_APP_INSTALLATION_ID` | setting renovate.github_app_installation_id | no | skip with a warning | devops | none |
| `devops/renovate` | `DEVOPS_CLI_RENOVATE_GITHUB_APP_PRIVATE_KEY` | keyring `renovate_github_app_private_key` | no | adopt the live value; else skip with a warning | devops | none |
| `devops/devops-cli` | `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` | keyring `service_github_app_private_key` | yes | adopt the live value; else fail | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `DEVOPS_CLI_SERVICE_GITHUB_APP_WEBHOOK_SECRET` | keyring `service_github_app_webhook_secret` | no | adopt the live value; else skip with a warning | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `DEVOPS_CLI_FIRECRAWL_API_KEY` | keyring `firecrawl_api_key` | no | adopt the live value; else skip with a warning | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `DEVOPS_CLI_VALKEY_PASSWORD` | keyring `valkey_devops_password` | yes | adopt from `llm/valkey-devops-auth password`; else generate 64 hex | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `VALKEY_SWEEP_PASSWORD` | keyring `valkey_devops_sweep` | yes | adopt from `llm/valkey-devops-auth sweep`; else generate 64 hex | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `VALKEY_BRAIN_PASSWORD` | keyring `valkey_devops_brain` | yes | adopt from `llm/valkey-devops-auth brain`; else generate 64 hex | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `VALKEY_AGENT_PASSWORD` | keyring `valkey_devops_agent` | yes | adopt from `llm/valkey-devops-auth agent`; else generate 64 hex | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `DEVOPS_CLI_MCP_STAGE_TOKEN` | keyring `mcp_token` | no | adopt from `devops/mcp-server DEVOPS_CLI_MCP_TOKEN`; else skip with a warning | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `DEVOPS_CLI_MCP_IMPLEMENT_TOKEN` | keyring `mcp_token` | no | adopt from `devops/mcp-server DEVOPS_CLI_MCP_TOKEN`; else skip with a warning | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `DEVOPS_CLI_QDRANT_API_KEY` | keyring `qdrant_read_only_api_key` | yes | adopt from `llm/qdrant-api-key read-only-api-key`; else generate `token_urlsafe(32)` | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `ROADMAP_API_TOKEN_GRAFANA` | keyring `roadmap_api_token_grafana` | yes | adopt the live value; else generate `token_urlsafe(32)` | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `ROADMAP_API_TOKEN_STARTPAGE` | keyring `roadmap_api_token_startpage` | yes | adopt the live value; else generate `token_urlsafe(32)` | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `ROADMAP_API_TOKEN_CLI` | keyring `roadmap_api_token_cli` | yes | adopt the live value; else generate `token_urlsafe(32)` | devops | `deployment/roadmap-service` |
| `devops/devops-cli` | `DEVOPS_CLI_SERVICE_API_TOKENS` | derived from keyring roadmap_api_token_grafana, keyring roadmap_api_token_startpage, keyring roadmap_api_token_cli | yes | fail | devops | `deployment/roadmap-service` |
| `devops/qdrant-api-key` | `api-key` | keyring `qdrant_api_key` | yes | adopt from `llm/qdrant-api-key api-key`; else generate `token_urlsafe(32)` | devops | none |
| `devops/qdrant-research-token` | `api-key` | derived Qdrant JWT (`devops_research` `rw`) from keyring `qdrant_api_key` | yes | derived HS256 JWT with no `exp` claim; requires `qdrant_api_key` (#4015) | devops | `deployment/roadmap-service` |
| `devops/openrouter-activity` | `DEVOPS_CLI_OPENROUTER_MANAGEMENT_KEY` | keyring `openrouter_management_key` | no | none: a person types the management key (`devops config set openrouter.management_key`); else skip with a warning (the key of the gateway cannot read the activity, #8342) | devops | none |
| `devops/branch-gate-gitea` | `token` | keyring `gitea_gate_token` | no | none: a person makes the Gitea user `branch-gate` and its token once ([Branch Gate](#branch-gate)); else skip with a warning | devops | none |

- The keyring must be unlocked (`devops devcontainer unlock-keyring`); a locked or missing keyring stops the push before anything is read or written, and stops deploy-stack before it applies anything.
- A value the keyring lacks but the cluster holds is adopted into the keyring, so a first push changes nothing live. The Argo CD and Grafana token keys of `devops/mcp-server` are an exception: they never adopt a live value (#9778). When their keyring entry is empty, the push keeps the live value and stores no copy, and the plan shows `would keep`. Only values nobody types are generated, and each is stored in the keyring before it is pushed.
- Typed values are stored at a hidden prompt: `devops config set service.github_app.private_key --from-file <key.pem>` or `devops config set gitea.admin_password`.
- A derived entry is built from other values of the same push, such as a connection string from a user and a password. The push resolves every other entry first, then fills each field of the entry's template with the value of its input, quoted with `urllib.parse.quote(..., safe="")`. It never adopts, generates or stores a derived value, and a live value that differs needs `--rotate`. `--plan` names the source as `derived from` and its inputs, and `--dry-run` shows a placeholder.
- A row may name its Secret type, such as `kubernetes.io/basic-auth`. The default is `Opaque`. Kubernetes cannot change the type of an existing Secret, so a row names its type before its first push.
- Secret `devops/brain-mcp` holds three credentials of Deployment `brain-mcp` and no other key (SECURITY.md, MCP server on the network). `DEVOPS_CLI_ROADMAP_BRAIN_TOKEN` is the bearer token of the brain endpoint, a different value from `mcp.token`. The fourth credential, the embedding key, is in `devops/brain-mcp-llm-key` (below).
- `DEVOPS_CLI_MCP_TOKEN` is the bearer token of the MCP server, which refuses to start without it (`mcp.token`, SECURITY.md, MCP Server on the Network). The server accepts one token, so one keyring value, `mcp_token`, feeds Secret `devops/mcp-server` (read by Deployment `mcp-server` with `secretKeyRef`) and the keys `DEVOPS_CLI_MCP_STAGE_TOKEN` and `DEVOPS_CLI_MCP_IMPLEMENT_TOKEN` of Secret `devops/devops-cli` (the settings `mcp.stage_token`, which the stage client sends, and `mcp.implement_token`). An agent runs `devops k8s push-secrets --only devops/mcp-server --only devops/devops-cli` to create or change them, after the `--plan` of [Cluster Secrets](#cluster-secrets); a change restarts `deployment/mcp-server` and `deployment/roadmap-service`. The stage job has no MCP client (#8039). A stage Job takes only the keys of `CONST_ROADMAP_STAGE_JOB_SECRET_KEYS` (#6518), so it holds no MCP token. The implement job has no MCP client. Two NetworkPolicies let the clients reach the server (`mcp-server-ingress` and `mcp-server-clients`, TCP 8001 only, to the pods of the server only). Both select the clients by the label `app.kubernetes.io/name`: `roadmap-service`, and `devops-cli-job`, the label that `build_job` sets on every Job pod. A pod with the label of the CronJob template, `devops-cli-runner`, never runs, so no policy names it (#4355).
- `DEVOPS_CLI_ARGOCD_TOKEN` of `devops/mcp-server` is the token of the Argo CD account `mcp-server`. dan-petty/homelab declares that account with API tokens only, and its role allows only `get` on applications. The key reads keyring `argocd_mcp_token` (`argocd.mcp_token`) and never `argocd.token`, the admin session of the person who runs the push (#9750). While the keyring and the Secret have no value, the push skips the key, and the Argo CD tools of the server get HTTP 401. The push never adopts the live value of the key (#9778), because a push from a checkout older than #9750 wrote `argocd.token` there. While the keyring has no value, the push keeps the live value and stores no copy. So an old admin token stays until the commands below replace it. An agent makes the token and stores it with the commands below, which print 0 characters of it:
  - The commands run in a subshell, so `set -o pipefail` and their variables do not stay in the shell that runs them. Run them in bash or zsh, because the guard reads the plan with `<<<`, which `sh` does not have.
  - The commands first run the push with `--plan` and print its line. They stop when a key shows `differs` or `invalid`. They also stop when `DEVOPS_CLI_MCP_TOKEN` or `DEVOPS_CLI_GRAFANA_TOKEN` shows `would rotate`. Without `rotate=--rotate`, they also stop when `DEVOPS_CLI_ARGOCD_TOKEN` shows `would keep` or `unchanged`. An Argo CD or Grafana token key that shows `would adopt` stops them: only a `devops` older than #9778 shows it.
  - The last line names the step that stopped the commands. After a stop at the plan, fix the cause that the plan line names. If only `DEVOPS_CLI_ARGOCD_TOKEN` shows `differs` or `would keep`, the live token is not the token of this keyring. If it shows `unchanged`, the live token is the token of this keyring, so no change is necessary. To replace the live token in each case, set `rotate=--rotate`: the commands make a new token and replace the live value. After a stop at the last step, the line names the other tokens of the account that stayed. Read the output above, then run the commands again with `rotate=--rotate`. If no other token stayed, the line says so, and the output above names the step that failed.
  - `argocd --core` reads the namespace of the kube context, so the commands add a context with namespace `argocd` in a temporary file that holds no credential. They use the context of setting `k8s.context`, as the push does.
  - The push restarts the pod, so the commands wait for the rollout before `devops k8s mcp-server-check`.
  - The token does not expire, and the account can make more tokens for itself. So each token gets an ID with the time it was made. After the check passes, the commands delete each other token of the account, and then make sure that the new token is the only one.
  - To replace the token, set `rotate=--rotate` on the line of that name. Do the same to run the commands again after they stopped at the push or the check. The plan and the push then replace the live value of `DEVOPS_CLI_ARGOCD_TOKEN`. After an exposure, a person runs the commands, because only a person rotates an exposed credential.

  ```bash
  (
    set -o pipefail
    ctx=$(devops config get k8s.context)
    overlay=$(mktemp)
    argocd_core() { KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}:$overlay" argocd --core --kube-context argocd-core "$@"; }
    id="mcp-server-$(date -u +%Y%m%dT%H%M%SZ)"
    rotate=""
    step=plan
    plan=$(devops k8s push-secrets --only devops/mcp-server --plan ${rotate:+"$rotate"})
    rc=$?
    printf '%s\n' "$plan"
    [ "$rc" -eq 0 ] &&
      { grep -E 'differs|invalid|DEVOPS_CLI_(MCP|GRAFANA)_TOKEN \([^)]*\) would rotate|DEVOPS_CLI_(ARGOCD|GRAFANA)_TOKEN \([^)]*\) would adopt' >/dev/null <<<"$plan"; [ $? -eq 1 ]; } &&
      { [ -n "$rotate" ] || { grep -E 'DEVOPS_CLI_ARGOCD_TOKEN \([^)]*\) (would keep|unchanged)' >/dev/null <<<"$plan"; [ $? -eq 1 ]; }; } &&
      step=token &&
      kubectl config view --minify --context "$ctx" -o json \
      | jq '{apiVersion: "v1", kind: "Config", contexts: [{name: "argocd-core", context: (.contexts[0].context + {namespace: "argocd"})}]}' >"$overlay" &&
      argocd_core account generate-token --account mcp-server --id "$id" \
      | tr -d '\n' | devops config set argocd.mcp_token --from-file - &&
      step=push &&
      devops k8s push-secrets --only devops/mcp-server ${rotate:+"$rotate"} &&
      kubectl --context "$ctx" -n devops rollout status deployment/mcp-server --timeout=10m &&
      devops k8s mcp-server-check --context "$ctx" &&
      step=cleanup &&
      argocd_core account get --account mcp-server -o json \
      | jq -r --arg keep "$id" '.tokens[]? | select(.id != $keep) | .id' \
      | while IFS= read -r old; do argocd_core account delete-token --account mcp-server -- "$old" </dev/null; done &&
      argocd_core account get --account mcp-server -o json | jq -e --arg id "$id" '[.tokens[]?.id] == [$id]' >/dev/null
    rc=$?
    case "$rc:$step" in
      0:*) echo "Token $id is the only token of account mcp-server." ;;
      *:plan) echo "The plan stopped the commands, and no token was made: fix the cause that the plan line above names. If only DEVOPS_CLI_ARGOCD_TOKEN shows unchanged, the token is set, and no change is necessary. If it shows differs or would keep, or to replace an unchanged token, run the commands again with rotate=--rotate." >&2 ;;
      *:token) echo "No token was stored: read the output above, then run the commands again." >&2 ;;
      *:push) echo "Token $id is stored, but the push or the check stopped: read the output above, then run the commands again with rotate=--rotate." >&2 ;;
      *) others=$(argocd_core account get --account mcp-server -o json | jq -r --arg id "$id" '[.tokens[]?.id | select(. != $id)] | join(" ")') || others="unknown, because the account read failed"
         if [ -n "$others" ]; then
           echo "Token $id works, but the commands did not delete the other tokens of account mcp-server. Read the output above, then run the commands again with rotate=--rotate. These tokens stayed: $others" >&2
         else
           echo "Token $id works, and a new read of account mcp-server shows no other token. Read the output above for the step that failed." >&2
         fi ;;
    esac
    rm -f "$overlay"
    [ "$rc" -eq 0 ]
  )
  ```

- `DEVOPS_CLI_GRAFANA_TOKEN` of `devops/mcp-server` reads keyring `grafana_mcp_token` (`grafana.mcp_token`) and never `grafana.token`. devops-cli mints `grafana.token` on the workstation for the Grafana service account `devops-cli`, which has role Admin. Each new mint revokes the older tokens of that account (#9750). While the keyring and the Secret have no value, the push skips the key. Then the Grafana tools of the server read as the anonymous user. The push never adopts the live value of the key (#9778), because a push from a checkout older than #9750 wrote `grafana.token` there. While the keyring has no value, the push keeps the live value and stores no copy. To give the server a token, make a token of a Grafana service account with role Viewer. Store it with `devops config set grafana.mcp_token --from-file -`, and push `devops/mcp-server`. When the Secret holds an older value, first run the push with `--plan --rotate`. Push with `--rotate` only when the Grafana token key is the only key that shows `would rotate`. If `DEVOPS_CLI_ARGOCD_TOKEN` also shows `would rotate`, the keyring and the Secret hold different Argo CD tokens. The token commands stop on a `would rotate` of the Grafana token, so first delete the keyring entry with `uv run keyring del devops-cli argocd_mcp_token`. The push then keeps the live Argo CD token, and the Grafana token is the only key that shows `would rotate`. After that push, run the token commands with `rotate=--rotate` to make a new Argo CD token and delete the older ones.
- `devops/valkey-roadmap-auth` holds the ACL users of `valkey-roadmap` ([valkey-roadmap](../docs/CLUSTER.md#valkey-roadmap)). The push generates the passwords of `brain`, `agent` and `metrics` (64 hex characters each) and of `brainmcp`, `router` and `sweep` (`token_urlsafe(32)` each, #4563, #9691), and builds the aclfile `users.acl` from them in the same push. Their keyring values, `valkey_roadmap_brain`, `valkey_roadmap_brainmcp`, `valkey_roadmap_agent`, `valkey_roadmap_metrics`, `valkey_roadmap_router` and `valkey_roadmap_sweep`, are no managed credentials: no setting reads them. No agent sees a value: the push generates each one into the keyring and the Secret. A client pod reads the key of its user with `secretKeyRef`, as `DEVOPS_CLI_ROADMAP_STATE_PASSWORD`: Deployment `roadmap-service` reads key `router`, the `prepare` and `main` containers of WorkflowTemplate `roadmap-stage` and the `prepare` and `publish` containers of CronJob `devops-cli-runner` read key `sweep`, WorkflowTemplate `roadmap-brain` reads key `brain`, WorkflowTemplates `roadmap-resolve`, `roadmap-split` and `roadmap-docs` read key `sweep`, and WorkflowTemplates `roadmap-usage-errors`, `grade-check`, `outcome-fit` and `project-review` read key `agent`. A changed password restarts `deployment/valkey-roadmap` and `deployment/roadmap-service`.
- `SEARXNG_SECRET` and `research/searxng-metrics-auth` are declared in `cluster-secrets.toml` of `dan-petty/homelab` for SearXNG in namespace `research` ([SearXNG](../docs/CLUSTER.md#searxng)). `SEARXNG_SECRET` reads keyring `searxng_secret_key`; `research/searxng-metrics-auth` reads keyring `searxng_metrics_password`, and the push generates the password when the keyring and the live Secret have none.
- `devops/renovate` holds the GitHub App `dan-petty-renovate` that self-hosted Renovate acts as ([Renovate](../docs/CLUSTER.md#renovate)). Its keys are the variables of `renovate.github_app_id`, `renovate.github_app_installation_id` and `renovate.github_app_private_key`, so the init container `token` of CronJob `renovate` reads them with `envFrom`, and no other container reads the Secret. Store the values with `devops config set renovate.github_app_id <app-id>`, `devops config set renovate.github_app_installation_id <installation-id>` and `devops config set renovate.github_app_private_key --from-file <key.pem>`, then run `devops k8s push-secrets --only devops/renovate --plan` and `devops k8s push-secrets --only devops/renovate`. Each run reads the Secret at its start, so no workload restarts, and the `homelab` project of Argo CD ignores the pushed Secret as an orphan. Renovate is an optional feature: a push with no Renovate settings skips the three keys and writes no Secret, and the `token` container then names the settings that are not set and stops the run. Push it to one cluster only: two clusters that run Renovate as the same App push to the same branches.
- `devops/branch-gate-gitea` holds the read-only Gitea token of WorkflowTemplate `branch-gate` in its key `token` ([Branch Gate](#branch-gate)). Only the prep pod reads it, with `secretKeyRef`, and the pod starts without the Secret and says what is missing. The keyring value, `gitea_gate_token`, is the managed credential `gitea.gate_token`. Each Workflow pod reads the Secret at its start, so no workload restarts.
- `devops/infra-ssh-key` holds the private key of the infra SSH key in its key `id_ed25519` ([Infra drift](../docs/CLUSTER.md#infra-drift)). WorkflowTemplate `infra-drift` and the `agent` container of the runner Jobs of the rows `infra-plan` and `infra-apply` mount a writable `emptyDir` (`ssh-dir`) at `/home/devops/.ssh`, mount key `id_ed25519` of the Secret read-only as a `subPath` at `/home/devops/.ssh/id_ed25519`, and set `ANSIBLE_SSH_PRIVATE_KEY_FILE` to `/home/devops/.ssh/id_ed25519`; no other container and no other row mounts it (#9286, #9624). NetworkPolicy `runner-infra-ssh-egress` admits TCP 22 to the cluster nodes to those pods alone. The pod does not start without the Secret. The keyring value, `infra_ssh_private_key`, is the managed credential `infra.ssh_private_key`. Store it with `devops config set infra.ssh_private_key --from-file <key-file>`. The file is the newest `<prefix>-id_ed25519-<YYYYMMDD>` file of `ssh.key_dir`, where `<prefix>` is the `ssh_key_prefix` of the entries of `infra.repos`. Do not use `keyring set`: it removes the last newline of the input from a pipe, and OpenSSH refuses a private key without that newline. Then run `devops k8s push-secrets --only devops/infra-ssh-key --plan` and `devops k8s push-secrets --only devops/infra-ssh-key`. Each Workflow pod mounts the Secret at its start, so no workload restarts. A push with no keyring value and no live value skips the Secret with a warning, and it writes the other Secrets of the stack. When the infra SSH key changes, store the new key and push with `--rotate`.
- `DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY` is the private key of GitHub App `devops-cli-service`, which the roadmap Service and the cluster Jobs act as ([ADR 0059](../docs/adr/0059-github-app-token-sets-and-write-guards.md)). Store it with `devops config set service.github_app.private_key --from-file <key.pem>`. A pod whose environment holds the key acts as the App: it mints an installation token, mints a new one before the token expires, and gives the current token to each gh and git child as GH_TOKEN. A workstation keeps the key only in the keyring, so a workstation run keeps the gh login of its person.
- `devops` rows are pushed wherever namespace `devops` exists, also by every deploy-stack run. `devops k8s deploy-stack --no-push-secrets` skips the push on a cluster without a keyring.
- `gitea` rows are pushed by `push-secrets` with no `--stack` or with `--stack gitea`, and by `deploy-stack --stack gitea` or `all`. Where namespace `gitea` exists, these pushes need the Gitea admin password in the keyring. A deploy of another stack never reads it.
- `chat` rows are pushed by `push-secrets` with no `--stack` or with `--stack chat`, and by `deploy-stack --stack chat` or `all`. The database password is generated or adopted, and `DB_CONNECTION_STRING` is derived from it.
- Secrets are server-side applied from stdin under field manager `devops-cli`, labelled `app.kubernetes.io/managed-by: devops-cli`, with values in `data`: never in argv, a file, an annotation or the output. A Secret still carrying a client-side apply's `kubectl.kubernetes.io/last-applied-configuration` loses it.
- `--plan` reads the keyring and the live Secrets, says so, and prints each key's state (`would adopt`, `unchanged`, `differs`, ...) and the workloads a create or change would restart, writing nothing. `--dry-run` makes no request at all, not even those reads: it prints the requests a push would make, in order, with `<placeholders>` for every value and the condition under which each later request runs.
- A created or changed Secret has its workloads restarted (`kubectl rollout restart`), and the push then waits for the rollout of each of them with `kubectl rollout status`, under the timeout of `DEFAULT_K8S_ROLLOUT_TIMEOUT_SECONDS` (180 s). A rollout that does not finish fails the push with the workload and the steps already done. `--plan`, `--no-restart` and the push of `deploy-stack` run no wait. `--no-restart` prints the commands instead.
- `devops/roadmap-service-llm-key` is the virtual key of the roadmap Service on the LLM gateway. An External Secrets `Webhook` generator in namespace `llm` mints it one time (`refreshPolicy: CreatedOnce`), with a model list, a budget and a requests-per-minute limit. In `dan-petty/homelab`, the generator and the ExternalSecret `llm/roadmap-service-llm-key` are in `service-keys.yaml` (Argo CD app `llm`). The ExternalSecret `devops/roadmap-service-llm-key` and its SecretStore `llm-service-keys` are in `devops-store.yaml` (Argo CD app `base`). The ExternalSecret `devops/roadmap-service-llm-key` copies key `api-key` from Secret `llm/roadmap-service-llm-key`. External Secrets owns key `api-key` (`externalsecrets.external-secrets.io/roadmap-service-llm-key`), so `devops k8s push-secrets` does not push this Secret (#9841), and no keyring entry holds the key. To change the model list, the budget or the limit, change the generator in `dan-petty/homelab`. The generator mints the key only one time, so a changed generator does not change the live key. dan-petty/homelab#1461 adds the step that gives the live key a new model. When the Service configuration names a new model, the key does not hold its name. The gateway then refuses each call of that model with HTTP 403. devops-cli has no command that mints or changes this key (#9941). The Deployment `devops/roadmap-service` reads `DEVOPS_CLI_AI_API_KEY` from `devops/roadmap-service-llm-key`. The stage Job, the runner Jobs, the CronJobs, the WorkflowTemplates and the MCP server read `DEVOPS_CLI_AI_API_KEY` from Secret `devops/devops-jobs-llm-key` (key `api-key`) (#7075). External Secrets mints that key with a 7-day spend limit and no access to the gateway master key.
- `devops/brain-mcp-llm-key` is the virtual key of the brain endpoint on the LLM gateway (#11850). External Secrets mints it in the same way as the key of the roadmap Service, so the push does not write it and no keyring entry holds it. In `dan-petty/homelab`, its model list holds only the two names of the embedding model, `qwen3-embedding:0.6b` and `local/qwen3-embedding:0.6b`. Only Deployment `devops/brain-mcp` reads it, as `DEVOPS_CLI_AI_API_KEY` from key `api-key`, with `optional: true`. Without the Secret the pod starts, but a search has no hit of the document index, and its outcome is `degraded`. The pod reads the key only at its start. When the Secret comes after the pod, run `kubectl -n devops rollout restart deployment/brain-mcp`. A cluster with no External Secrets makes the Secret from a key of its gateway, which stays out of the arguments: `kubectl -n devops create secret generic brain-mcp-llm-key --from-file=api-key=/dev/stdin`.
- Before #11850, an operator could push the embedding key as `DEVOPS_CLI_AI_API_KEY` of `devops/brain-mcp`. The next push removes that value and restarts the Deployment, and `--plan` names it before: `DEVOPS_CLI_AI_API_KEY (no row) would remove`. A value that another tool wrote there stays, and no pod reads it. No command reads the keyring entry `roadmap_brain_embedding_key`: delete it with `uv run keyring del devops-cli roadmap_brain_embedding_key`, and revoke its key in the gateway.

Rotation: a live value that differs from the keyring stops the push. Either replace the live value with the keyring's, or adopt the live value by removing the keyring entry. The Argo CD and Grafana token keys of `devops/mcp-server` never adopt. After a delete of their keyring entry, the push keeps the live value and stores no copy. For a key that adopts:
```bash
devops k8s push-secrets --only research/searxng --plan      # reads the cluster; shows "differs"
devops k8s push-secrets --only research/searxng --rotate     # the keyring's value wins
uv run keyring del devops-cli searxng_secret_key                  # or: drop it, and the next push adopts the live value
```
To rotate a value whose row has a generator and a setting, an agent runs `devops config set <setting> --generate --rotate`, which prints 0 characters of the value. Then it runs `devops k8s push-secrets --only <namespace>/<name> --plan`, and the same push with `--rotate`. A second agent checks that each restarted workload reads with the new value ([Agent Steps](../SECURITY.md#agent-steps)). A person rotates each other value at a hidden prompt with `uv run keyring set devops-cli <keyring key>`, then pushes with `--rotate`, because the person types the value. A person also rotates a credential that was exposed (printed, pasted, committed or leaked) or that needs a login at a provider. An agent that finds such a credential files the item and stops.

## LLM gateway

Gateway model requests send `x-litellm-end-user-id` for caller attribution, send `x-litellm-spend-logs-metadata` with `{"repo": "<owner/name>"}` (casefolded `RepoRef.key`, or omitted outside a repository scope) so gateway spend series carry `repo` under a 2,000-series ceiling (`count(litellm_spend_metric_total) < 2000`), and, inside an automated agent run, send `x-litellm-trace-id` with a per-run id of the form `<job>-<item>-<attempt>-<8 hex>` (at most 64 characters and free of `@`) so LiteLLM groups every call of that run under one session.

Hosted trial groups in `llm/gateway/config.yaml` of `dan-petty/homelab` (`#5568`, `homelab#303`) add `qwen3.8-flash`, `qwen3.8-max-0902`, and `auto-code` alongside `deepseek-v4.1-flash-1214` and `deepseek-v4.1-flash`. All three ask OpenRouter for `data_collection: deny`, no pool, fallback, or Service setting names them, the Qwen groups carry OpenRouter list prices with no quantization filter, and `auto-code` excludes `anthropic/*` and `*/claude-*` with no fixed price so LiteLLM records the billed cost of the picked model.

## Agent sessions

Agents may apply manifests, restart workloads, and exercise workloads in the lab cluster (a secret value that an agent would see and hardware stay with the owner; see [ADR 0038](../docs/adr/0038-owner-decisions-on-what-agents-may-do.md#decision-1) and [Agent Steps](../SECURITY.md#agent-steps)). `agents/` of the environment tree defines one read-only identity for agent sessions that need read-only access: namespace `agents`, ServiceAccount `devops-agent` with no mounted token, and its binding to ClusterRole `view`. It is not the limit of agent access. `k8s/README.md` of dan-petty/homelab (Agent sessions) gives the details.

## Gitea

Gitea is the internal forge and container registry of the cluster (#1081). Its values and manifests are in `gitea/` of the environment tree. `k8s/README.md` of dan-petty/homelab (Gitea) tells what runs, who reaches it and where its data is.

### Cloudflare

Nothing new is configured in Cloudflare when the wildcard route and the wildcard Access application are in place:

- The tunnel's wildcard public hostname goes to the Gateway `private` of agentgateway, and the wildcard DNS record exists. `devops cloudflare tunnel configurations get` and `devops cloudflare dns-records list` show them, and `devops cloudflare tunnel configurations sync` and `devops cloudflare dns-records sync` make them.
- The Access application of the wildcard has the policy `homelab-public-ip-bypass` (the setting `cloudflare.access.bypass_policy_name`) with the current public address of the workstation. `devops cloudflare access apps list --json` gives the ID of the application, and `devops cloudflare access apps policies list <app-id>` lists its policies.

Git over HTTPS cannot follow the Access login redirect, and a git credential helper gives only a user name and a password, not headers. Thus git gets through Access by the bypass policy, and then Gitea's own token authenticates the request. No Access service token goes into git config. A browser on another network signs in through Access first, and then through Gitea.

When the public address changes, git and the API get a redirect to the Access login. Set `cloudflare.access.allowed_emails` and `cloudflare.access.bypass_ips` (the new address), then run:

```bash
devops cloudflare access apps sync --domain '*.<domain>' --dry-run   # it must name the wildcard application and both lists
devops cloudflare access apps sync --domain '*.<domain>'
```

Without `--domain`, the command updates the apex application. Without the emails, it empties the allow policy. If git gets a Cloudflare challenge page instead of the reply of Gitea, the bot or WAF settings of the zone challenge the git client: exempt host `git.<domain>` from that challenge.

### Rollout

1. Store the admin password at a hidden prompt: `uv run devops config set gitea.admin_password`. The admin user is `gitea_admin`.
2. Merge the environment change. The Applications of Gitea sync. The Gitea pod waits in `CreateContainerConfigError` until Secret `gitea-admin` exists.
3. Run `uv run devops k8s deploy-stack --stack gitea --context <context>`. It pushes Secret `gitea/gitea-admin` and sets the git host on Application `ingress`. Then the pod starts with no other step.
4. Set the reclaim policy of the bound volume to `Retain`, because `local-path` deletes the data with a deleted claim:
   ```bash
   kubectl patch pv "$(kubectl -n gitea get pvc gitea-shared-storage -o jsonpath='{.spec.volumeName}')" \
     -p '{"spec":{"persistentVolumeReclaimPolicy":"Retain"}}'
   ```
5. Run `uv run devops k8s doctor --stack gitea --context <context>`. Every check must pass ([Stack checks](#stack-checks)).

To change the admin password, store the new one with `uv run devops config set gitea.admin_password`, then run `uv run devops k8s push-secrets --only gitea/gitea-admin --rotate`. The push restarts Gitea, and Gitea sets the admin's password to the Secret's when it starts (`passwordMode: keepUpdated`). Then `uv run devops k8s doctor --stack gitea` signs in with the new password in its `clone-url` check.

### Stack checks

`devops k8s doctor --stack gitea` checks the live stack, and shows the result and the reason of each check. It exits 2 when a check fails. A failed check does not stop the next one. `--dry-run` lists the kubectl commands and the HTTP requests, and makes none of them. `--format json` or `yaml` gives the checks as data.

| Check | It passes when |
| :--- | :--- |
| `application-gitea`, `application-gitea-manifests` | the Application is `Synced` and `Healthy`. |
| `volume-retained` | the volume of claim `gitea-shared-storage` has the reclaim policy `Retain` ([Rollout](#rollout), step 4). |
| `pod-security-restricted` | namespace `gitea` has the Pod Security enforce level `restricted`. |
| `ingress-host` | Ingress `gitea/gitea-ingress` has a host, and the host is not `git.example.com`, the placeholder in git. The next checks send their requests to that host of the live Ingress, through the tunnel. Without it, they fail and send nothing. |
| `tunnel-host` | `GET /user/login` answers 200. A redirect to the Access login tells you that the public address changed ([Cloudflare](#cloudflare)). |
| `anonymous-read-refused` | `GET /api/v1/repos/search` with no sign-in answers 401 or 403. |
| `registry-token` | `GET /v2/` answers 401 with a Bearer challenge whose realm starts with `https://git.<domain>/`. |
| `clone-url` | a temporary private repository `devops-doctor-<random>`, which the check makes as `gitea_admin` with the password from the keyring (`gitea.admin_password`), has a `clone_url` that starts with `https://git.<domain>/`, and an `ssh_url` that does not name that host. Gitea 1.27.3 fills `ssh_url` also when SSH is off: it names the in-cluster address, where nothing answers. |
| `temporary-repository-deleted` | Gitea deleted the temporary repository. The check deletes it also when the `clone-url` check fails, and when the create gets no answer. When the delete fails, the reason names the repository to delete by hand. |
| `no-egress` | `curl https://github.com` in the Gitea container cannot connect (curl exits 7 or 28). |

The password goes only into the Authorization header of the create and the delete. It goes into no argument list, log line or output.

### Trials

A trial deploys transient workloads into a fenced cluster namespace from a Gitea branch (#1082).

- **Purpose**: A trial is for new components or test manifests that do not name a managed namespace.
- **Existing stacks**: Changes to an existing stack still go through a pull request to `main` of dan-petty/homelab, or of this repository for the product base. Retargeting a managed Application introduces drift against git and breaks GitOps guarantees.
- **Git URLs**: Argo CD reads repositories from Gitea over in-cluster HTTP (`http://gitea-http.gitea.svc.cluster.local:3000/`). Developers and workstations push to `https://git.<domain>`.
- **Credential setup**: Store a scoped `read:repository` token in the keyring, then push the repository credentials:
  ```bash
  uv run devops config set gitea.argocd_token
  uv run devops k8s push-secrets --only argocd/gitea-repo-creds
  ```
- **Lifecycle**:
  - Start: `uv run devops argo cd trial start --branch <branch> --path <path>` validates the branch and path on Gitea, creates Namespace `trial-<name>`, and applies Application `trial-<name>`.
  - Follow: `uv run devops argo cd applications get trial-<name>` monitors synchronization and health.
  - End: `uv run devops argo cd trial end <name>` deletes Application `trial-<name>`, waits for resources to be removed, and deletes Namespace `trial-<name>`.
- **Network policies**: A trial namespace has no NetworkPolicy by default. A trial must supply its own NetworkPolicy if network isolation is needed.
- **Mainline safety**: Every Application of the environment reads GitHub, not Gitea. If Gitea degrades or fails, production GitOps continues without interruption.

## Mattermost

Mattermost runs under Argo CD from the environment tree, and `k8s/README.md` of dan-petty/homelab (Mattermost) gives its rollout and its operations. After the first sign-up, run `uv run devops k8s bootstrap-mattermost --admin-user <user> --context <context> --k8s-dir <homelab-checkout>/k8s`. It creates the team (`--team`, default the setting `mattermost.team`), the channels `alerts` and `deploys`, and an incoming webhook for each channel that is locked to its channel (#1390). It saves the webhook tokens in the keyring and pushes the Secrets.

## Teardown

These commands read the environment tree, from `--k8s-dir` or `infra.repos`.

```bash
# Teardown infrastructure stack
devops k8s teardown-stack --stack infra

# Teardown LLM stack
devops k8s teardown-stack --stack llm

# Teardown all stacks and namespaces
devops k8s teardown-stack --stack all
```

Teardown leaves the `prometheus-operator-crds` release's CRDs in the cluster. Deleting a CRD deletes every object of its kind, such as every ServiceMonitor, so an agent removes 1 CRD at a time, and only when `kubectl get <kind> -A` shows 0 objects of its kind. The delete gets both reviews of [Agent Steps](../SECURITY.md#agent-steps), and a failed review keeps the CRD. The `argo-workflows` release's Workflow CRDs stay too (`crds.keep`), for the same reason: deleting them deletes every Workflow and WorkflowTemplate. `teardown-stack` reads the environment tree, so give it `--k8s-dir` as `deploy-stack`.

## GitOps

Argo CD maintains the declared state of the homelab cluster from two repositories:

- **dan-petty/homelab** holds the environment, and only it holds the environment. Argo CD reads the Applications, the AppProjects, the values of the charts, the overlays and the dashboards of the cluster from its `main`.
- **This repository** holds the product base. Application `devops` reads `k8s/devops`, and Application `prometheus` reads the rules values file `k8s/devops/monitoring/prometheus-rules-values.yaml`. The environment takes the product dashboards `k8s/devops/dashboards` as a remote base at a release tag.

A change of an environment file is a pull request of dan-petty/homelab. A change of the product base is a pull request here. `k8s/README.md` of dan-petty/homelab (GitOps) gives the topology of the Applications, the drift rule and the prune approval. [Switch Argo CD to the homelab repository](../docs/HOMELAB_REPO_SWITCH.md) records how the environment moved there.

When the root `cluster` Application is present in the cluster, `devops k8s deploy-stack` delegates manifest and Helm reconciliation to Argo CD, and `devops k8s teardown-stack` refuses execution to prevent configuration drift.

### Homelab values at deploy time

This repository is public, so it holds no homelab value. `dan-petty/homelab` holds the cluster-specific hosts and overrides. Ingress hosts sit under the placeholder domain `example.com`, and the checked-in `devops-cli` config holds the parameterized template (`k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`) plus an empty overrides ConfigMap (`k8s/devops/configmap-overrides.yaml`). On Argo CD clusters, `dan-petty/homelab` patches `ConfigMap devops-cli-config-overrides` in `Application devops`; on native clusters without Argo CD, `devops k8s deploy-stack` renders `devops-cli-config` and `devops-cli-config-sandbox` from `config.yaml` and the keyring:

| Value | Source | Where it lives | Supplied by |
| :--- | :--- | :--- | :--- |
| Secrets | the OS keyring (`devops k8s push-secrets`) | Secrets in the cluster | every stack's deploy, for its Secrets |
| Cluster overrides (`service.repos`, `service.github_app`, `service.github_requests_per_hour`, `infra.repos`, `roadmap.incident.issue_repo`) | `dan-petty/homelab` (`argocd/apps` of the environment tree), or `config.yaml` on native clusters | ConfigMap `devops-cli-config-overrides` (Argo CD) or rendered `devops-cli-config` (native `deploy-stack`). The base ConfigMaps hold no value for `service.repos`, `service.github_app.app_id`, `service.github_app.installation_ids`, and `infra.repos`: a deploy with no service override stops at the Service start check, and the error names the missing setting. The override file cannot set a row mode, because the merge of a person in the product base sets a row mode (ADR 0048) | Argo CD patch (`DEVOPS_CLI_CONFIG_OVERRIDE=/config/overrides.yaml`), or `--stack devops` |
| Credential-free sandbox copy | `k8s/devops/configmap-sandbox.yaml` | ConfigMap `devops-cli-config-sandbox`. It is for a pod that must hold no credential, and no pod of the stack mounts it now (#11298) | Argo CD sync, or `--stack devops` |
| The address of the name server of the agent pods: key `address` of ConfigMap `agent-dns-address` and `clusterIP` of Service `agent-dns`. The base holds the documentation address `192.0.2.53`, and the API server refuses the Service with it. Take one free address of the first 256 of the Service range, which the cluster gives to no other Service while it has others (#12244) | the infra repo | Two patches in `spec.source.kustomize.patches` of `Application devops`. Merge them before the release that adds the objects: Kustomize skips a patch with no object. On a native cluster without Argo CD, apply `k8s/devops` through a kustomization with the same two patches | Argo CD at each sync |
| Hosts under the configured domain | the infra repo | `spec.source.kustomize.patches` of the Application files (`argocd/apps` of the environment tree). Without Argo CD, `deploy-stack` renders the configured domain | Argo CD at each sync, else `deploy-stack` |
| Container environment values under the configured domain: each `env[].value` of a container or init container of a Deployment that holds the placeholder domain, such as `HOMEPAGE_VAR_DOMAIN` | the infra repo | `spec.source.kustomize.patches` of the Application files (`argocd/apps` of the environment tree). Without Argo CD, `deploy-stack` renders the configured domain | Argo CD at each sync, else `deploy-stack` |
| ConfigMap data values under the configured domain: each `data` value of a ConfigMap that holds the placeholder domain, such as `CORS_ALLOW_ORIGIN` of `llm/open-webui-origins` | the infra repo | `spec.source.kustomize.patches` of the Application files (`argocd/apps` of the environment tree). Without Argo CD, `deploy-stack` renders the configured domain | Argo CD at each sync, else `deploy-stack` |

ConfigMap `devops-cli-config-sandbox` is the credential-free copy of that config. No pod of the stack mounts it now (#11298). deploy-stack renders it from the same template and the same active config as `devops-cli-config`, and drops each key of its `devops-cli.yaml` value whose lower-case name holds a word of `CONST_MCP_SECRET_PARAMETER_WORDS`, at any depth of maps and lists. A number or a boolean under such a name stays, because a number or a boolean is no credential: each credential of the settings is text. Thus `token_budget`, `step_token_budget` and `item_token_budget` keep their values. The rendered ConfigMap keeps its name and its one data key `devops-cli.yaml`, so this repository holds no value of it either. `devops k8s teardown-stack --stack devops` deletes it via Kubernetes (`kubectl delete --ignore-not-found`), as it deletes `devops-cli-config`. The dry run names it and prints no value of it.

To change the hourly GitHub request budget of the Service (`service.github_requests_per_hour`), open a pull request on `dan-petty/homelab` that updates the `devops-cli-config-overrides` patch on an Argo CD cluster, or run `devops config set service.github_requests_per_hour <n>` and `devops k8s deploy-stack --stack devops` on a native cluster without Argo CD. On an Argo CD cluster, a pull request changes shared settings in `k8s/devops/configmap.yaml`, and a pull request changes cluster overrides in the `devops-cli-config-overrides` patch in `dan-petty/homelab`. The Service shows the budget it runs with in `devops_cli_service_budget_limit_requests{job="roadmap-service"}`, and the alert `RoadmapServiceGitHubRequestsHigh` follows that value through the recorded ratio `service:devops_cli_service_budget_requests_per_limit:ratio` of the group `roadmap-service-recording`.

A change of a live value follows these rules:

- On an Argo CD cluster, change shared defaults by a pull request to `k8s/devops/configmap.yaml` and cluster values by a pull request to the `devops-cli-config-overrides` patch in `dan-petty/homelab`. On a native cluster without Argo CD, change the value with `devops config set` ([AGENTS.md](../AGENTS.md) rule 12) and apply it with `devops k8s deploy-stack --stack devops`; `devops config set` keeps a copy of `config.yaml` and a record of the changed keys, with no value.
- Do not change ConfigMap `devops-cli-config` with `kubectl edit` or `kubectl apply`. On an Argo CD cluster, Argo CD self-heal puts back each field that git holds; on a native cluster, the next `deploy-stack` replaces it. The API audit log records each writer when the API server writes an audit log (on the homelab since 2026-11-27, #6428).
- deploy-stack also pushes the Secrets of its stack ([Cluster Secrets](#cluster-secrets)). An agent runs it only when `devops k8s push-secrets --stack <stack> --plan` shows no key `differs`, `missing` or `invalid`. Else the agent stops and comments the plan on the issue: it rotates a key whose row has a generator and a setting, and a person stores each other value, because an agent would see it. A person also rotates a credential that was exposed (printed, pasted, committed or leaked) or that needs a login at a provider, and an agent that finds such a credential files the item and stops.
- Write a comment on the issue of the change. Give the key, the reason and the time in UTC, and no secret value.

When `deploy-stack` changes the `data` of `devops-cli-config`, it records the change with no setting values (#5221):

- **Annotations on `devops-cli-config`:** `roadmap.devops-cli/data-sha256`, `roadmap.devops-cli/changed-settings` (comma-joined dotted paths), `roadmap.devops-cli/changed-at` (UTC ISO-8601 ending in `Z`), `roadmap.devops-cli/config-template-commit` (the last git commit touching `k8s/devops/configmap.yaml`, omitted outside git), and `roadmap.devops-cli/change-reason` (when `--reason` is passed). When the live `data` digest matches the rendered digest, deploy-stack adds none of these annotations, sends no history patch, and emits no change log.
- **History ConfigMap `devops-cli-config-changes`:** deploy-stack creates ConfigMap `devops-cli-config-changes` in namespace `devops` when absent, then sends a merge patch adding `<epoch>-<sha256[:8]>` holding a single JSON line (`time`, `changed_settings`, `data_sha256`, optional commit and reason) and deletes entries older than 30 days.
- **Telemetry log record:** after `kubectl apply` and the history patch succeed, deploy-stack logs `configmap_changed` at `INFO` on logger `devops_cli.k8s.configmap` so `OTelLoggingHandler` exports the change attributes to Loki.
- **Seven-day query:** run this command to list the changes of the last 7 days with setting names only:

```bash
kubectl -n devops get configmap devops-cli-config-changes -o json | jq -r '.data[] | fromjson | select((.time | fromdateiso8601) >= (now - 604800)) | [.time, (.changed_settings | join(","))] | @tsv'
```

- **Seven-day API audit writer query (#6428):** run this command to list each non-dry-run write of the settings ConfigMaps (`devops-cli-config`, `devops-cli-config-overrides`, `devops-cli-config-sandbox`) in the last 7 days, with timestamp, user, verb, and field manager. The file name matches the API server `--audit-log-path` flag (`k3s-audit.log` on the homelab), and a cluster with more than one API server requires one read per server. Select the exact settings ConfigMap names with `IN(...)` rather than a `startswith("devops-cli-config")` prefix, because a prefix also matches `devops-cli-config-changes`, which `deploy-stack` patches by design:

```bash
kubectl get --raw "/api/v1/nodes/$(kubectl get nodes -l node-role.kubernetes.io/control-plane -o jsonpath='{.items[0].metadata.name}')/proxy/logs/k3s-audit.log" \
  | jq -r 'select(.objectRef.namespace == "devops" and (.objectRef.name | IN("devops-cli-config", "devops-cli-config-overrides", "devops-cli-config-sandbox")) and (.verb | IN("create", "update", "patch", "delete")) and (.requestURI | test("dryRun=All") | not) and ((.stageTimestamp | sub("\\.[0-9]+Z$"; "Z") | fromdateiso8601) >= (now - 604800))) | [.stageTimestamp, .user.username, .verb, ((.requestURI | capture("fieldManager=(?<m>[^&]+)") | .m) // "")] | @tsv'
```

  Read the field manager column as follows: `kubectl-edit` and `kubectl-patch` are direct edits; `argocd-controller` is an Argo CD sync; `kubectl-client-side-apply` is `deploy-stack` or a manual `kubectl apply` (compare against the `devops-cli-config-changes` query above to tell them apart).
- **Audit metadata-only check (#6428):** run this command to count audit events carrying a `requestObject` or `responseObject` body. The output must be `0`:

```bash
kubectl get --raw "/api/v1/nodes/$(kubectl get nodes -l node-role.kubernetes.io/control-plane -o jsonpath='{.items[0].metadata.name}')/proxy/logs/k3s-audit.log" \
  | jq -s 'map(select(has("requestObject") or has("responseObject"))) | length'
```

The budget counts what GitHub counts against the rate limit of the installation: a conditional request that GitHub answers with 304 (#3497) leaves the budget when its answer comes. A request with no answer stays in it, because GitHub may have counted it, and a gh command has no status to read. `devops_cli_github_requests_total` still counts every request with its `status`, so `sum((last_over_time(devops_cli_github_requests_total{job=~"roadmap-.+", resource="core", status!="304"}[1h]) unless last_over_time(devops_cli_github_requests_total{job=~"roadmap-.+", resource="core", status!="304"}[1h] offset 1h)) or increase(devops_cli_github_requests_total{job=~"roadmap-.+", resource="core", status!="304"}[1h]))` is the measure of the budget of the resource `core` (#3939).

The cluster Jobs (`roadmap-stage` and `devops-cli-runner`) act as the same App as the Service and share the moving GitHub request windows in `valkey-roadmap` (`service.github_requests_per_hour`, `service.github_content_requests_per_minute`, `service.github_content_requests_per_hour`, #4563). Neither the Service nor the Jobs write a local budget, halt or quota ledger file. To verify the shared store live, run `uv run devops k8s valkey-roadmap-check` (or `--init-sentinel` on a new store, which writes the sentinel only after the owner names the write, as the `valkey-roadmap` section of [docs/CLUSTER.md](../docs/CLUSTER.md) states). To read the requests of the Jobs, set the variable `Job` of the `devops-cli Telemetry` dashboard to `devops-cli-job` or `roadmap-implement`, and read the row GitHub API. The list of the variable follows the time range of the dashboard. If the list does not show this value, no Job ended or sent a request in that range: make the range wider.

The row Roadmap Service of that dashboard charts the rounds, the budget, the queues, the stops and the inputs of the Service.

The rest of ConfigMap `devops-cli-config` (gateway URL, models, context windows, telemetry) comes from `k8s/devops/configmap.yaml` (bundled in `k8s/devops/kustomization.yaml` on Argo CD, or rendered by `deploy-stack --product-dir` on native clusters).

On a cluster that Argo CD manages, hosts and cluster overrides are patches of the Applications. `k8s/README.md` of dan-petty/homelab (Homelab Values at Deploy Time) gives the rules of these patches.

#### When a pull request merges into `main`

1. The Applications track `main` (and product tags after release). A pull request here that adds, removes, renames or reorders an Ingress, an IngressRoute or a host in `k8s/devops`, or that adds or changes a value there that holds the placeholder domain, needs a change of the patch in `dan-petty/homelab`. Merge the two close together: until both are in, the Application shows the ComparisonError `testing value <pointer> failed` and its live Ingresses stay as they were. A pull request that updates `k8s/devops/configmap.yaml` rolls out automatically through Argo CD (`ConfigMap devops-cli-config`, combined with `devops-cli-config-overrides`), or on native clusters with `devops k8s deploy-stack --stack devops`.
2. Merge. Argo CD builds `main`.
3. The service image changes only with a release. When the release pull request merges, the `Release` workflow's run on `main` builds the service image and pushes it by digest, smoke-tests, scans and attests that digest, then tags it with the release tag and `latest` ([`RELEASE_CYCLE.md`](../RELEASE_CYCLE.md)). The next run of Renovate in dan-petty/homelab opens and merges the pull request that moves the pins of Application `devops` to the release ([docs/CLUSTER.md](../docs/CLUSTER.md#service-image-updates), Service Image Updates). After the sync, roadmap-service rolls with a surge release, so its old pod takes the webhooks until the new pod is ready. Until then the workloads keep the previous release's digest: the merge's own sync changes no image. A person who re-runs a failed publish job moves both tags when it passes, and Renovate then moves the pins.
4. Check: `devops argo cd applications get devops` and `devops argo cd applications get ingress` are Synced and Healthy and exit 0. For `devops`, the command also reads the digest that the tag of each pin names in GHCR and exits 1 when the Application's `spec.source.kustomize.images` pins another one ([docs/CLUSTER.md](../docs/CLUSTER.md#service-image-updates), Service Image Updates). `kubectl get ingress,ingressroute -A -o yaml | grep example.com` prints nothing, and `kubectl -n devops get configmap devops-cli-config -o yaml` holds the configured repositories and the template values of `main` (gateway URL, models, context windows).

### Bootstrap & adoption

To bootstrap GitOps on a running cluster, use the bootstrap file of a checkout of `main` of dan-petty/homelab (`<homelab-checkout>`):

```bash
git -C <homelab-checkout> pull --ff-only origin main
devops argo cd applications bootstrap-gitops --root-app <homelab-checkout>/k8s/argocd/bootstrap/bootstrap.yaml

# From a checkout of main of this repository:
# Once the Applications devops and ingress exist, set the homelab hosts and ConfigMap
kubectl -n argocd get application devops ingress
devops k8s deploy-stack --stack devops --k8s-dir <homelab-checkout>/k8s

# Once the Applications have synced, retire the Helm release records of the charts they adopted
devops argo cd applications retire-helm-records            # the plan: it reads only
devops argo cd applications retire-helm-records --confirm
```

`devops argo cd applications bootstrap-gitops` applies `argocd/bootstrap/appprojects.yaml` of the folder before the root Application. So the AppProject `root` exists when Argo CD admits Application `bootstrap`, and no hand apply of the projects file comes first. A folder with no projects file keeps one apply. The dry run lists each apply in that order.

A chart that `helm upgrade --install` deployed before Argo CD adopted it keeps its Helm release records: Secrets labelled `owner=helm`, such as `sh.helm.release.v1.prometheus.v48`. Argo CD only renders a chart with `helm template`, so `helm list` still shows the release as `deployed`, and `helm rollback` or `helm uninstall` would act on objects that Argo CD owns. `retire-helm-records` deletes the records of a release when an Application renders it and Argo CD applied each of its top-level objects: the object carries the Application's tracking id, or names the field manager `argocd-controller` (Argo CD writes no tracking id on a CustomResourceDefinition). Every object stays. For a release that does not qualify, the plan names each object that Argo CD did not apply; sync that Application, then run the command again. A record with an owner reference, such as those of the Alloy operator, stays. Argo CD shows a record that is left over as an orphaned resource.

### Recovery

When Argo CD is not available, follow `k8s/README.md` of dan-petty/homelab (Recovery): it installs Argo CD with Helm again, with the chart version and the values of the environment. Then do the steps of [Bootstrap & Adoption](#bootstrap--adoption).

### Drift detection & sync commands

Inspect and manage GitOps state using native `devops argo` commands:

```bash
# List all managed Applications and their sync/health statuses
devops argo cd applications list

# Check detailed status of an Application
devops argo cd applications get <app-name>

# Manually trigger reconciliation / sync for an Application
devops argo cd applications sync <app-name>
```

### Pausing an application

Every Application sets `enabled: true` under `spec.syncPolicy.automated` in git. The value is in the parent's last-applied configuration, so a different value in the cluster is drift. `cluster` is the parent of the Applications in `argocd/apps/` of the environment tree, and `bootstrap` is the parent of `cluster` and of itself.

- Pause an Application in git: set `enabled: false` in its manifest in dan-petty/homelab and merge the change. While it is paused, the `ArgoCdAutoSyncDisabled` alert fires after 15 minutes.
- Do not pause an Application in the Argo CD UI or API. Its parent shows it OutOfSync and turns automated sync on again at its next self-heal.
- For an emergency stop that cannot wait for a merge, or for a volume move (Local-Path Volume Placement), pause from the top down: `bootstrap`, then `cluster`, then the Application. A paused `bootstrap` does not revert itself. Then commit the pause, or turn `bootstrap` on again: it restores `cluster`, and `cluster` restores the others from git.

## The Kubernetes API at `k8s.<domain>`

Off the home network, `kubectl` reaches the API server through the tunnel as a TCP route. An HTTP hostname cannot carry it: Cloudflare ends TLS at its edge, which drops kubectl's client certificate. `cloudflared access tcp` on the workstation carries the connection to the edge after an Access login, and TLS stays end to end between kubectl and the API server.

1. Route the hostname to the API server. `tunnel configurations sync` merges into the tunnel's configuration and places a new hostname ahead of any wildcard rule that would take its traffic (cloudflared uses the first rule that matches). Use a hostname an Access application covers: `devops cloudflare access apps list` lists them, and `devops cloudflare access apps sync --domain k8s.<domain> -e <email>` adds one.
   ```bash
   devops cloudflare tunnel configurations sync --subdomains k8s --service tcp://kubernetes.default.svc.cluster.local:443 --dry-run
   devops cloudflare tunnel configurations sync --subdomains k8s --service tcp://kubernetes.default.svc.cluster.local:443
   ```
   `cloudflared/networkpolicy.yaml` of the environment tree lets cloudflared reach the API server on 6443. `k8s/README.md` of dan-petty/homelab (Cloudflare Wildcard Tunnel & Ingress Routing) tells how to set up the tunnel and its Access application.
2. On the workstation, install `cloudflared` (the devtools image holds it), set the hostname of the route, and start the forward. `devops k8s tunnel start` runs `cloudflared access login` first: it opens a browser for the Access login or prints the login URL, and stores the token without printing it. Then it starts `cloudflared access tcp` in the background on `127.0.0.1:16443` (`--port` sets another port), records it under the data directory and waits until the port accepts connections. When a forward already runs, it reports that forward and starts no other. `--context` adds or updates the kubeconfig cluster and context `<cluster>-tunnel`, with the cluster, the user and the CA data of the home context (`k8s.context`, or `--from-context`), the server `https://127.0.0.1:16443` and the TLS server name `kubernetes.default.svc`.
   ```bash
   devops config set k8s.tunnel_host k8s.<domain>
   devops k8s tunnel start --context
   kubectl --context <cluster>-tunnel get nodes
   ```
3. `devops k8s tunnel status` shows the forward, whether its port accepts connections, and whether the API server of the tunnel context answers. A 401 or a 403 counts as an answer, because the request reached the API server. `devops k8s tunnel stop` stops the forward and its process group. `devops k8s switch-context <cluster>-tunnel` makes the tunnel context the one that `devops k8s` commands use.

## Directory structure

devops-cli tracks only the product base `k8s/devops` and Markdown documents under `k8s/`. The environment tree is the `k8s/` folder of dan-petty/homelab.

### RAG ingest (`rag-ingest`)

CronWorkflow `rag-ingest` (`k8s/devops/cronworkflow-rag-ingest.yaml`) runs WorkflowTemplate `rag-ingest` (`k8s/devops/workflowtemplate-rag-ingest.yaml`) every 3 minutes to index configured repositories from their tree checkouts into the one Qdrant collection `devops_rag`. Each point payload records `commit`, `doc_class`, `generated_from`, `adr_status`, and `default_excluded` (`openspec/changes/`, `docs/agent/archive/`, `tests/fixtures/`). Knowledge base articles (`src/devops_cli/ai/knowledge_base/`) and skill files (`.agents/skills/**/SKILL.md`) are indexed from the repository tree copy only, with no second bundled copy in `devops-cli-kb`. Each pass reads the visibility of each repository from GitHub and rewrites the `visibility` of its points when it changed. A repository that turns private keeps `visibility = public` on its points until a pass reaches it. A pass indexes the repositories one after another and reads the visibility of each one at its turn. Normally that is within one pass, about 4 minutes. It takes longer after a long reindex of an earlier repository. A pass that meets the gateway embedding request limit waits the `Retry-After` delay and embeds the batch in the same pass, while manual `devops ai rag index` keeps the default of no wait. The alert `RagIngestBehind` therefore means that no pass indexed the repository with success for 30 minutes. A retry after exit 75 adds a backoff of 30 seconds, 1 minute and 2 minutes. A pass stops by itself after 90 % of the time until the deadline that Argo gives its pod (`ARGO_DEADLINE`), which is 1 hour 48 minutes of the 2 hours of the workflow ([RAG access](../ARCHITECTURE.md#6b-rag-access)). Such a pass exits 0, and `devops_cli_rag_ingest_runs_total` counts `result="deadline"` for each repository that waits for the next pass (#11750). Each later repository of the pass still gets its visibility. A failed write of the visibility, a failed write of the stored state and a failed read of the stored state of a repository fail the pass of that repository. A failed delete of the points of a removed repository fails the pass too, but only after each configured repository got its turn, and the checkout of the removed repository stays. A failure with a transient cause exits 75, and the retry strategy of the template runs the pass again. A failed read of the GitHub visibility fails nothing: the pass stores `private` and goes on. After a change to point provenance fields, run one reindex across the configured repositories.

```
k8s/
├── devops/                   # The product base: the in-cluster devops-cli runtime. Application devops and `deploy-stack --product-dir` read it
│   ├── kustomization.yaml    # Its resources; dan-petty/homelab pins the tag and digest of each image
│   ├── kustomizeconfig.yaml  # The image field of a WorkflowTemplate, so the digest reaches each template image
│   ├── serviceaccount.yaml   # devops-cli service account without an API token
│   ├── rbac-branch-gate.yaml # ServiceAccount branch-gate, and its namespaced read-only Role for pods, pod logs and events (#9954)
│   ├── configmap.yaml        # Checked-in parameterized devops-cli defaults ConfigMap
│   ├── configmap-sandbox.yaml # Credential-free copy of configmap.yaml
│   ├── configmap-overrides.yaml # Empty override ConfigMap patched by homelab (mounted via DEVOPS_CLI_CONFIG_OVERRIDE)
│   ├── configmap-roadmap-limits.yaml # Concurrency limits ConfigMap (agent, implement, refine, research, steward, task, triage) for roadmap Workflows
│   ├── cronjob.yaml          # Suspended CronJob devops-cli, the template of every cluster job
│   ├── runner-sizes/         # Suspended CronJob templates for runner Jobs (base 4/9Gi, docs-audit 3/6Gi, fix-conflict 1/512Mi, infra-plan 1/1Gi)
│   ├── workflowtemplate-roadmap-implement.yaml # Argo WorkflowTemplate for the implement job (#3105)
│   ├── workflowtemplate-stage.yaml    # Argo WorkflowTemplate for the stage job (#6594)
│   ├── cronjob-repos-drift.yaml # Nightly drift check of the onboarded repositories
│   ├── cronjob-openrouter-reconcile.yaml # Daily OpenRouter vs gateway spend reconciliation
│   ├── cronjob-research-sweep.yaml # Scheduled research sweep every 6 hours
│   ├── cronjob-roadmap-incident.yaml # The incident responder: runs `devops roadmap step incident` every 10 minutes, outside the Service
│   ├── cronjob-roadmap-release-check.yaml # The live check of a release: runs `devops roadmap step release-check` 2 times each hour
│   ├── cronworkflow-rag-ingest.yaml # CronWorkflow rag-ingest: runs WorkflowTemplate rag-ingest every 3 minutes
│   ├── workflowtemplate-rag-ingest.yaml # WorkflowTemplate rag-ingest: keeps the RAG index current
│   ├── cronworkflow-infra-drift.yaml # CronWorkflow infra-drift: runs WorkflowTemplate infra-drift each day
│   ├── workflowtemplate-infra-drift.yaml # WorkflowTemplate infra-drift
│   ├── cronworkflow-github-settings-drift.yaml # CronWorkflow github-settings-drift: runs WorkflowTemplate github-settings-drift each night (UTC)
│   ├── workflowtemplate-github-settings-drift.yaml # WorkflowTemplate github-settings-drift: plans configured `tf/github/` stacks with drift-check token
│   ├── cronworkflow-roadmap-resolve.yaml # CronWorkflow roadmap-resolve: runs WorkflowTemplate roadmap-resolve every 4 hours
│   ├── workflowtemplate-roadmap-resolve.yaml # WorkflowTemplate roadmap-resolve: runs the question resolver in plan mode
│   ├── cronworkflow-roadmap-split.yaml # CronWorkflow roadmap-split: runs WorkflowTemplate roadmap-split every 6 hours at minute 30
│   ├── workflowtemplate-roadmap-split.yaml # WorkflowTemplate roadmap-split: splits stalled items in plan mode
│   ├── workflowtemplate-roadmap-refine.yaml # WorkflowTemplate roadmap-refine: refines one item in its own pod, in the phases prepare, agent, read, judge and publish (lane `refine`, 2 runs at a time, 3600 s, #4568, #10265)
│   ├── workflowtemplate-roadmap-task.yaml # WorkflowTemplate roadmap-task: runs one task item (lane `task`, 1 run at a time, 3600 s, #10745)
│   ├── workflowtemplate-roadmap-docs.yaml # WorkflowTemplate roadmap-docs: resolves service.repos and runs docs-audit or pages-health per repository
│   ├── cronworkflow-roadmap-pages-health.yaml # CronWorkflow roadmap-pages-health: runs WorkflowTemplate roadmap-docs daily for pages-health
│   ├── cronworkflow-roadmap-docs-audit.yaml # CronWorkflow roadmap-docs-audit: runs WorkflowTemplate roadmap-docs weekly for docs-audit
│   ├── workflowtemplate-roadmap-usage-errors.yaml # WorkflowTemplate roadmap-usage-errors: ranks CLI usage errors from Loki and reconciles finding issues
│   ├── cronworkflow-roadmap-usage-errors.yaml # CronWorkflow roadmap-usage-errors: runs WorkflowTemplate roadmap-usage-errors daily
│   ├── workflowtemplate-devops-cli-noop.yaml # WorkflowTemplate devops-cli-noop: the no-op check of the roadmap Workflows
│   ├── artifact-repositories.yaml # Default Argo Workflows S3 artifact repository (bucket argo-artifacts on object-store:8333)
│   ├── workflowtemplate-argo-artifacts-test.yaml # WorkflowTemplate argo-artifacts-test: file and directory artifact handoff check
│   ├── service-probe.yaml    # Suspended CronJob, the template of the service probe pods
│   ├── networkpolicy.yaml    # Default-deny perimeter: DNS, the gateway and public HTTPS out; skips the renovate, valkey-roadmap, browser-relay, agent-egress, agent-dns and agent pods on egress (keeps each of them but renovate and valkey-roadmap on ingress). Lets each Argo Workflow pod reach the API server on TCP 6443 and object-store on TCP 8333
│   ├── networkpolicy-infra.yaml # Lets the drift pods and the infra runner pods (runner-infra-ssh-egress) reach the cluster nodes on TCP 22
│   ├── networkpolicy-rag-ingest.yaml # Lets the rag-ingest pods reach Qdrant on TCP 6333
│   ├── networkpolicy-roadmap-task.yaml # Lets roadmap-task pods read Prometheus on TCP 9090, Alertmanager on TCP 9093 and Loki on TCP 3100 for an alert
│   ├── networkpolicy-openrouter-reconcile.yaml # Lets openrouter-reconcile pods reach Prometheus on TCP 9090
│   ├── networkpolicy-research.yaml # Lets the roadmap Service reach SearXNG and the browser server, lets browser-check Jobs and browser-relay reach the browser server in namespace research, and gives browser-relay CoreDNS egress
│   ├── networkpolicy-roadmap-usage-errors.yaml # Lets roadmap-usage-errors pods reach Loki on TCP 3100
│   ├── networkpolicy-roadmap-incident.yaml # Lets roadmap-incident pods reach Alertmanager on TCP 9093 and Prometheus on TCP 9090
│   ├── networkpolicy-roadmap-release-check.yaml # Lets roadmap-release-check pods reach Loki on TCP 3100 and Prometheus on TCP 9090
│   ├── dashboards/           # The product dashboards. The environment takes this folder as a remote base, so the kustomization above does not list it
│   │   ├── kustomization.yaml # configMapGenerator: one ConfigMap grafana-devops-cli-<file stem> per dashboard in namespace monitoring
│   │   ├── devops-cli.json   # devops-cli commands, reviews, RAG, spend and the roadmap Service
│   │   ├── devops-ai-rag.json # AI and RAG metrics
│   │   ├── ai-spend.json     # AI spend and LLM usage
│   │   ├── project-metrics.json # Project and engineering velocity, release cadence and CI pass rates
│   │   └── roadmap-service-telemetry.json # Roadmap Service telemetry
│   ├── monitoring/
│   │   ├── loki-rules-values.yaml # The 1-minute Loki recording rules of the job result lines, a Helm values file of grafana-community/loki
│   │   ├── prometheus-rules-values.yaml # The product alert and recording rules, a Helm values file of prometheus-community/prometheus
│   │   └── slos/             # One Sloth spec for each SLO of the product
│   ├── agent-dns/            # Name server (CoreDNS) of the implement and stage agent pods, for cluster names only, and its NetworkPolicies (#12244)
│   ├── agent-egress/         # Forward proxy (agentgateway) with the allow-list of public hosts of the implement and stage agent pods, and its NetworkPolicies (#11328)
│   ├── browser-relay/        # TCP stream relay (nginx) from workstation `kubectl port-forward` to the gVisor browser server in namespace research (#5348)
│   ├── mcp-server/           # Role-scoped MCP server: Deployment, Service and NetworkPolicies for the roadmap Service and the Job pods
│   ├── valkey-roadmap/       # valkey-roadmap, the store of the shared state of the roadmap jobs: the Valkey base of dan-petty/infra at a release tag
│   │   ├── kustomization.yaml # The base, its three components, the name suffix and the patches of this store
│   │   └── valkey.conf       # The settings: an append-only file, and no eviction
│   └── roadmap-service/      # Continuous roadmap service Deployment, Service, HTTPRoute, AgentgatewayPolicy, NetworkPolicies, PVC, ServiceAccount, Role and admission policies
└── README.md                 # This file
```

## Roadmap Service metrics

The route `/metrics` of the deployment holds only the series that the roadmap Service itself writes: the budget, the triggers, the webhook deliveries, the closed items and the refused Job creates. A pod of the Workflow `roadmap-sweep` or `roadmap-metrics` sends the series of its rows over OTLP, such as `devops_cli_service_jobs_total` and `devops_cli_service_job_suspended`, and the name of the Workflow is the label `job` (#11126). [Roadmap service](../docs/CLUSTER.md#roadmap-service) lists each counter with its labels, and [Telemetry](../docs/TELEMETRY.md) says how to count the events of a short pod.
