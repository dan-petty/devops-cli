# Tasks

## 1. Pass the kept general engine

Kind: behavior. Reads: `src/devops_cli/k8s/searxng_check.py`, `tests/k8s/test_searxng_check.py`, `openspec/specs/k8s-searxng-check/spec.md`, `openspec/specs/searxng-service/spec.md`. Changes: `tests/k8s/test_searxng_check.py`, `src/devops_cli/k8s/searxng_check.py`.

- [x] 1.1 Change `tests/k8s/test_searxng_check.py` first, and see it fail on the base. Set the engine of the constant `_HIT` (`:28`) to `startpage` in place of `duckduckgo`, because `startpage` is the engine that the settings keep for `general`. Change the list of `test_a_kept_engine_that_is_unresponsive_is_no_problem` (`:130`) to `[["startpage", "timeout"]]`, so its name stays true. Delete the case `"startpage"` from the parameter list of `test_a_hit_of_an_engine_that_stays_off_is_a_problem_that_names_the_engine` (`:96-111`), which then holds ten cases, and change the sentence `Six scraping and keyed engines must stay off` of the module docstring (`:6`) to `Nine scraping and keyed engines must stay off`. These cases fail on the base, because `reply_problems` returns `['the engine startpage must stay off']` for each reply that holds `_HIT`: `test_a_full_reply_with_a_hit_has_no_problem`, `test_a_kept_engine_that_is_unresponsive_is_no_problem`, `test_an_engine_that_the_caller_names_is_a_problem_in_the_hits`, and every case of `test_a_hit_of_an_engine_that_stays_off_is_a_problem_that_names_the_engine`, whose reply holds two problems while the tuple names `startpage`. Change no other test of the file.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_searxng_check.py` fails on the base with those cases
- [x] 1.2 Delete the name `startpage` from the tuple `OFF_ENGINES` of `src/devops_cli/k8s/searxng_check.py` (`:73-84`), so it holds nine names, and replace the comment above it (`:67-72`) with the text below. Keep `_off_engines` and `reply_problems` as they are: both read the tuple as a prefix list (`:181`), so a shorter tuple needs no other edit. Add no retry, no wait and no engine name that the change does not name.

  ```python
  # The engines that must stay off: the scraping engines that the upstream sites suspended in
  # October 2026 (SearXNG issues 6866 and 6819, which name Brave, Google and Qwant, and no
  # Startpage), the keyed Brave engine, which the owner dropped on 2026-11-07, and the three Stack
  # Exchange engines (`stackoverflow`, `askubuntu`, `superuser`), which the 2026-11-08 pod log
  # records suspended for too many requests and answering HTTP 400 from `api.stackexchange.com`
  # with no key in the request (the cause of the 400 is not proven). The sites refuse the cluster
  # egress address at any query rate (#6753: on 2026-11-26 one request from a second pod with a
  # browser User-Agent got a timeout from DuckDuckGo, 429 from Brave and the Wikipedia API, a
  # captcha page from Mojeek, and 200 from startpage.com). A name here is a name of the default
  # settings.yml, and a prefix: `brave` also covers `brave.news`. `startpage` is not here, because
  # the settings keep it for `general`, and `keep_only` keeps each engine that it does not name off.
  ```

  - Verification: `$ uv run pytest -n 4 tests/k8s/test_searxng_check.py` passes
- [x] 1.3 Confirm that the tuple no longer holds the name of the kept engine, and that the parameter list holds no case for it.
  - Verification: `$ ! git grep -nE '^ +"startpage",$' src/devops_cli/k8s/searxng_check.py tests/k8s/test_searxng_check.py`
  - The command exits 0 and prints nothing. On the base it prints the tuple entry of `OFF_ENGINES` and the case of the parameter list, each on a line of its own. The value `"engine": "startpage"` of `_HIT` and the list `[["startpage", "timeout"]]` of task 1.1 share their line with other text, so the pattern does not match them.

## 2. Name the new set and the cause in the cluster document

Kind: other. Reads: `docs/CLUSTER.md`, `src/devops_cli/k8s/searxng_check.py`, `openspec/specs/searxng-service/spec.md`. Changes: `docs/CLUSTER.md`.

- [x] 2.1 Rewrite the engines bullet of `docs/CLUSTER.md` (`:274`). Name the six kept engines `startpage`, `wikipedia`, `github`, `arxiv`, `mdn` and `docker hub` in place of the six of today, and say that `keep_only` lives in the file `research/settings.yml` of `dan-petty/homelab`, which the `searxng-settings` ConfigMap generator merges with `behavior: merge` (#7816). Name the cause with the evidence of #6753: the sites refuse the cluster egress address at any query rate, and on 2026-11-26 one request from a second pod of the cluster with a browser User-Agent got a timeout from DuckDuckGo, 429 from Brave and the Wikipedia API, a captcha page from Mojeek and 200 from `startpage.com`. Say that `duckduckgo` is not kept: a `general` query of 2026-12-04 at 05:10 and 06:10 UTC gave 0 results with `duckduckgo` in `unresponsive_engines` (`CAPTCHA`, then `timeout`), and the pod log shows `SearxEngineCaptchaException` with `suspended_time=0`, so SearXNG asks it again on each query. Replace the sentence `The scraping engines of Google, Bing, Brave, Startpage, Mojeek and Qwant are not kept: their upstream sites suspended them in October 2026 (SearXNG issues 6866 and 6819).` with a sentence that names Google, Bing, Brave, Mojeek and Qwant and says that SearXNG issues 6866 and 6819 name Brave, Google and Qwant and no Startpage. Keep the sentences on the keyed Brave engine, the three Stack Exchange engines of #4141, the categories of the provider, the engines that answer `it` and `science`, `wikipedia` as an infobox with no result entry, `pypi`, the suspension times of SearXNG, the CAPTCHA of `duckduckgo` that sets no suspension, and the absent retry loop. Write each path of another repository as a code span without the `k8s/` prefix, as the Access bullet of the same section does today for `research/networkpolicy-clients.yaml`, because `devops docs check` resolves each code-span path that starts with a folder of this repository.
  - Verification: `$ ! git grep -n 'Startpage, Mojeek' docs/CLUSTER.md`
  - The command exits 0 and prints nothing: the sentence that named Startpage among the suspended engines is gone.
- [x] 2.2 Delete `startpage` from the list of engines that must stay off in the check bullet of `docs/CLUSTER.md` (`:280`), which then reads `brave`, `braveapi`, `google`, `bing`, `mojeek`, `qwant`, `stackoverflow`, `askubuntu` and `superuser`, and change no other sentence of that bullet.
  - Verification: `$ ! git grep -n 'bing., .startpage' docs/CLUSTER.md`
  - The command exits 0 and prints nothing. On the base it prints the check bullet (`docs/CLUSTER.md:280`), whose list names `startpage` after `bing`. Each `.` of the pattern matches the backtick of a code span.
- [x] 2.3 Run the checks of the document over the whole tree.
  - Verification: `$ uv run devops docs check`
  - The command exits 0 and reports no finding: each code span of `docs/CLUSTER.md` names a command, an option and a path that exist.

## 3. The gate

Kind: other.

- [x] 3.1 Run the gate of the repository over the whole tree, which holds the hooks `openspec-validate`, `docs-check`, `rumdl-check`, `ruff-check` and the other hooks of `.pre-commit-config.yaml`, so that the delta of the two capabilities validates and the document passes the Markdown rules.
  - Verification: `$ make lint`
  - The command exits 0, and `openspec validate 5595-choose-the-searxng-engine-set-by --strict` prints `Change '5595-choose-the-searxng-engine-set-by' is valid` with no `INFO` line. The hook `ast-grep-scan` scans the two Python files of task 1 (`files: ^(src|tests|docs/assets/css/site)/` in `.pre-commit-config.yaml:155`), so it must also exit 0.

## Workflow follow-up

- Pending an agent: after the merge, open the pull request in `dan-petty/homelab` that sets `keep_only` in `k8s/research/settings.yml` to `startpage`, `wikipedia`, `github`, `arxiv`, `mdn` and `docker hub`, that adds no retry key, and that changes no other engine; then merge it, which the owner's decision of 2026-11-27 allows for a homelab pull request, and run `uv run devops k8s searxng-check`. Post in one comment on the item that the command exits 0 and that the rows `json-general`, `json-it` and `json-science` each hold at least one hit, or the output that it printed instead.
- Pending an agent: when the row `json-general` of that check holds no hit from `startpage`, open the pull request in `dan-petty/homelab` that puts `duckduckgo` back in `keep_only` in place of `startpage` and merge it, then file one bug with the check output that corrects the engines bullet of `docs/CLUSTER.md` and the requirement `The settings keep only keyless engines` of `openspec/specs/searxng-service/spec.md` to the restored set, and that asks the owner one question: a keyed search API, for example the Brave Search API, which the owner dropped on 2026-11-07, or a second egress address for the service. Post the number of that bug in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
