# Tasks

## 1. The page text comes from the browser server

Kind: behavior.

- [x] 1.1 Add the browser fake and the tests of the client, then `ai/page_browser.py` and `ai/page_text.py`
  - Verification: `$ uv run devops ci test tests/ai/test_page_text.py`
- [x] 1.2 Move the command, the fetch tool, the settings, the metric and their tests to the new client
  - Verification: `$ uv run devops ci test tests/commands/test_ai_fetch_page.py tests/roadmap/test_roadmap_page_fetch.py`

## 2. The live check

Kind: behavior.

- [x] 2.1 Add the tests of `devops k8s browser-check`, then the check, and delete `crawl4ai-check`
  - Verification: `$ uv run devops ci test tests/k8s/test_browser_check.py`

## 3. Manifests, alerts and secrets

Kind: other.

- [x] 3.1 Change the ConfigMaps, the NetworkPolicy, the Deployment, the Secret table and the rules
  - Verification: `$ uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py tests/k8s/test_cluster_secret_push.py`
- [x] 3.2 Keep a minor release of `playwright` out of the Renovate automerge
  - Verification: `$ uv run devops ci --check --only renovate`

## 4. Documents

Kind: other.

- [x] 4.1 Add ADR 0045, rewrite the documents and regenerate the generated ones
  - Verification: `$ uv run devops ci docs`
- [x] 4.2 Remove each reference to the old service outside its history
  - Verification: `$ ! git grep -n crawl4ai -- src k8s`

## Workflow follow-up

- The server runs in the cluster with dan-petty/homelab#749, which also admits `roadmap-service`.
- The removal of the Crawl4AI workload is a later item of dan-petty/homelab.
- Pending a person: run `devops k8s browser-check` on the cluster after the server runs.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
