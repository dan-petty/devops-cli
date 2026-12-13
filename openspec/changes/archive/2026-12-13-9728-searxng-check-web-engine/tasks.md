# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests: a `general` reply whose hits are all articles of `wikipedia` or `wikidata` fails the web rule, a reply with a `duckduckgo` hit passes it, and the row `json-general` fails on an article alone while `json-it` does not.
  - Verification: `$ uv run pytest -q tests/k8s/test_searxng_check.py`
- [x] 1.2 Add `ARTICLE_ENGINES`, the judge `web` for the row of `general`, and `need_web_hit` of `reply_problems`.
  - Verification: `$ uv run pytest -q tests/k8s/test_searxng_check.py tests/commands/k8s/test_k8s_searxng_check.py`

## 2. Documents

- [x] 2.1 Name `duckduckgo` and `yahoo` as the `general` web engines in `docs/CLUSTER.md` and in the comment of `OFF_ENGINES`, and add the web rule to "The check".
  - Verification: `$ uv run devops docs check`

## 3. Live check (kind: repeatable check)

- [x] 3.1 After dan-petty/homelab#1414 is live, run the command of this branch on the cluster. Limit: the command exits 0, and the row `json-general` has a hit of `duckduckgo` or `yahoo`.
  - Verification: `$ uv run devops k8s searxng-check`
