# Design

## Context

See `proposal.md` - Why. Both agent containers read `DEVOPS_CLI_AI_API_KEY` from Secret `devops-jobs-llm-key`. The AI client reads the gateway URL from `ai.gateway_url` (`k8s/devops/configmap.yaml:17`), and `DEVOPS_CLI_AI_GATEWAY_URL` overrides it (`docs/ENV_VARS.md:15`; `devops config get ai.gateway_url` prints the value of the variable).

## Goals / Non-Goals

**Goals:**

- No process of the `agent` container of `roadmap-implement` and `roadmap-stage` holds `DEVOPS_CLI_AI_API_KEY`.
- The model calls of both stage engines and of the implement agent succeed.
- A model command cannot read the key, and cannot send it to another origin.
- The admission policy refuses the key on the `agent` container of those two templates.

**Non-Goals:**

- Change the other 7 `roadmap-*` WorkflowTemplates, or the runner Job of CronJob `devops-cli-runner`, whose containers have `tini` as process 1.
- Move `agent` to an init container (#10284).
- Change the accepted risk of ADR 0061 that a model command can use the model key.

## Decisions

### D1: nginx in a native sidecar init container

Each of the two templates gets the init container `gateway-proxy` with `restartPolicy: Always` and the image `docker.io/library/nginx:1.31.11-alpine` with the digest of `k8s/devops/browser-relay/deployment.yaml:51`. In `roadmap-stage` it is the first init container, before `prepare`.

The container sets no `command`, so the entrypoint of the image renders the configuration with `envsubst`. It sets `args: [nginx, -c, /tmp/nginx.conf, -e, /dev/stderr, -g, "daemon off;"]`, `NGINX_ENVSUBST_OUTPUT_DIR=/tmp`, `NGINX_ENVSUBST_FILTER=^DEVOPS_CLI_AI_API_KEY$`, the security context of the other containers, `DEVOPS_CLI_AI_API_KEY` from the Secret, the requests `50m`/`64Mi` and the limits `500m`/`64Mi`.

It mounts two volumes and no other: `gateway-proxy` (the ConfigMap, read-only at `/etc/nginx/templates`) and `proxy-tmp` (an `emptyDir` with `sizeLimit: 64Mi` at `/tmp`). No other container mounts `proxy-tmp`, which holds the rendered configuration with the key. It mounts no volume that the agent writes, so a model command cannot change what the sidecar loads.

The `startupProbe` is `exec: [nc, -z, 127.0.0.1, "4100"]` with `periodSeconds: 2` and `failureThreshold: 30`. A `tcpSocket` probe cannot work: the kubelet dials the pod address, and the proxy listens on loopback only.

### D2: The configuration

`k8s/devops/configmap-gateway-proxy.yaml` holds the key `nginx.conf.template`:

```nginx
pid /tmp/nginx.pid;
error_log stderr warn;
events {}
http {
  access_log off;
  client_body_temp_path /tmp/client_temp;
  proxy_temp_path /tmp/proxy_temp;
  fastcgi_temp_path /tmp/fastcgi_temp;
  uwsgi_temp_path /tmp/uwsgi_temp;
  scgi_temp_path /tmp/scgi_temp;
  client_max_body_size 0;
  server {
    listen 127.0.0.1:4100;
    # A request that names an origin, not a path, is refused.
    if ($request !~ "^[A-Z]+ /") { return 400; }
    location / {
      proxy_pass http://llm-gateway.llm.svc.cluster.local:4000;
      proxy_http_version 1.1;
      proxy_set_header Connection "";
      proxy_set_header Authorization "Bearer ${DEVOPS_CLI_AI_API_KEY}";
      proxy_buffering off;
      proxy_read_timeout 2400s;
      proxy_send_timeout 2400s;
    }
  }
}
```

`proxy_buffering off` sends each event of a streamed reply at once, so the first-token timeout of the client keeps its meaning. `2400s` is `roadmap.implement.request_timeout_seconds` (`k8s/devops/configmap.yaml:352`), the longest model call of the two pods. `access_log off` keeps request lines out of the log of the sidecar. The progress of a unit comes from the log of the unit, not from this log (D5).

### D3: The client needs no change

The proxy sets `Authorization` on each request, so the header of the client has no effect. A client with no key sends the placeholder `api-key-not-set` or no header. The `kilo` engine writes no `apiKey` when no key is set (`src/devops_cli/roadmap/stage/stage_engine_kilo.py:60-62`).

### D4: The admission policy limits the key of the two templates to the sidecar

Add one validation to `roadmap-service-jobs` after the WorkflowTemplate agent rule, because `tests/k8s/test_devops_jobs_llm_key.py` picks the first validation that holds `object.kind != "WorkflowTemplate"`. For a WorkflowTemplate named `roadmap-implement` or `roadmap-stage`, an `env` entry that has the name `DEVOPS_CLI_AI_API_KEY` or reads Secret `devops-jobs-llm-key` is legal only on the entry `gateway-proxy` of `initContainers`, from key `api-key`. A container in `container` or `containerSet.containers` never holds it, whatever its name.

### D5: The Service leaves out the sidecars when it reads a unit pod

A native sidecar is an init container that keeps running. `_running_or_ended` returns the first running name in the order init containers, then app containers, so it would return `gateway-proxy` while `main` or `agent` works. Then `implement_deadline._digest` hashes the nginx log and the Service terminates a working unit as stalled after `roadmap.implement.deadline_stall_seconds`. The failure text, the exit status line and the result line of the unit are also lost.

`_running_or_ended` and `_ended_by` take the pod and leave out each init container of `spec.init_containers` whose `restartPolicy` is `Always`, together with `init` and `wait` of Argo. `src/devops_cli/models/k8s.py` already holds this test (`_is_restartable`): make it public and reuse it. `log_tail` with a container name reads that container, as before.

A pod whose sidecar never passes its startup probe has started no container of the unit, so it has an empty log and no container end. `_failure_of` (`src/devops_cli/roadmap/stage/stage_submit.py`) then classes a deadline end as `ci_infra`: the unit never ran.

## Security

A model command can still call `http://127.0.0.1:4100` and use the key against the gateway: that is the accepted risk of ADR 0061. It cannot read the key, because the sidecar has its own process namespace (the pod sets no `shareProcessNamespace`) and its own volumes. The upstream is fixed in the configuration.

## Rejected alternatives

- **A new Python proxy (`devops ai gateway proxy`).** It is new code that handles a secret, and nginx covers the need. Its process is also large: the `devops` CLI held 134776 kB of anonymous memory for `ai gateway status --dry-run`, against the 64Mi limit of the sidecar.
- **Per-unit virtual keys with a budget and an expiry (LiteLLM).** The key stays in `/proc/1/environ` of the agent container (`docs/CLUSTER.md:106`).
- **An upstream Argo option.** The 10 searches of the alternatives check of 2026-12-16 found none.
- **A `containerSet` container for the proxy.** The pod ends only when each container of the set ends, and a proxy does not end by itself.
- **Read the sidecar when no other container matches.** The nginx entrypoint and `error_log` write lines, and `_failure_of` reads a log that is not empty as proof that the unit ran (`ran = job is not None and _log_tail(api, job.name).strip()`). A unit that never started would get the class `timeout`, not `ci_infra`.
- **Add `gateway-proxy` to `_ARGO_CONTAINERS`.** It selects by one name. The restart policy covers each sidecar.
- **A Secret volume file in the agent container.** The model command runs as the same user and reads the file.
- **The Service job probe gauge as the only post-release check.** The probe creates `Workflow` and `Job` objects (`src/devops_cli/roadmap/job_probe.py:11-16`), and the WorkflowTemplate rules of the policy match only `workflowtemplates` (`k8s/devops/roadmap-service/admissionpolicy.yaml:51-55`).

## Risks / Trade-offs

- The gateway origin is now in two places: `ai.gateway_url` and the nginx configuration. An overlay that changes the gateway must change both. The overlay of dan-petty/homelab sets no `ai.gateway_url` today.
- The spend records and the telemetry of the two agents name the server `127.0.0.1:4100`, not the gateway host.
- The sidecar adds `50m` and `64Mi` to the requests of each of the two pods.
- The other 7 `roadmap-*` WorkflowTemplates keep the exposure.

## Open Questions

- Does the Argo controller (`v4.1.7`) keep `restartPolicy: Always` of a template init container in the pod that it makes, and end the Workflow when the app containers end? The API server keeps the field on the WorkflowTemplate. Proof after the merge: the pod status of a stage unit (see the tasks).
