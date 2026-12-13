# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: a `general` reply whose hits are all articles of `wikipedia` or `wikidata`, or hits with no engine name, fails the web rule with the whole problem text; a reply with a `duckduckgo` hit passes it; a reply with no hit that needs none has no web problem; the row `json-general` fails on an article alone while `json-it` does not; and the command exits 1 and names `wikipedia or wikidata`.
  - Verification: `$ uv run pytest -q tests/k8s/test_searxng_check.py tests/commands/k8s/test_k8s_searxng_check.py`
- [x] 1.2 Add `ARTICLE_ENGINES`, the judge `web` for the row of `general`, and `need_web_hit` of `reply_problems`.
  - Verification: `$ uv run pytest -q tests/k8s/test_searxng_check.py tests/commands/k8s/test_k8s_searxng_check.py`

## 2. Documents

- [x] 2.1 Name `duckduckgo` and `yahoo` as the `general` web engines in `docs/CLUSTER.md`, in the comment of `OFF_ENGINES` and in the spec `searxng-service`, and add the web rule to "The check".
  - Verification: `$ uv run devops docs check`

## 3. Live check (kind: repeatable check)

- [x] 3.1 After dan-petty/homelab#1414 is live, run the command of this branch on the cluster. Limit: the command exits 0, and the row `json-general` has a hit of `duckduckgo` or `yahoo`.
  - Verification: `$ uv run devops k8s searxng-check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
