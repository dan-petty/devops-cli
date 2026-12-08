# Design

## Context

See `proposal.md` - Why.

- The check holds the engines that must stay off in one tuple, `OFF_ENGINES` (`src/devops_cli/k8s/searxng_check.py:73-84`), and fails a reply that names one in `results` or in `unresponsive_engines` (`src/devops_cli/k8s/searxng_check.py:181:names = (*OFF_ENGINES, *also_off)`). The tuple is a prefix list, so `brave` covers `brave.news`.
- The settings of the service are not in this repository since #7816: `git ls-files k8s/devops/searxng` prints no path, and `k8s/` holds `README.md` and `devops/` only. `keep_only` lives in `k8s/research/settings.yml` of dan-petty/homelab, which the `searxng-settings` ConfigMap generator merges with `behavior: merge`. That merge is by file name, so the live ConfigMap holds the homelab file in place of `bases/searxng/settings.yml` of dan-petty/infra.
- The pinned image `searxng/searxng:2026.12.1` holds the three fixes of the `startpage` engine (searxng/searxng#6669 of 2026-09-06, #6735 of 2026-09-16 and #6960 of 2026-11-17), as the issue records it. The pin itself is in dan-petty/infra and dan-petty/homelab.
- The owner's test of 2026-11-26 (#6753) sent one request to each site from a second pod of the cluster with a browser User-Agent: DuckDuckGo timed out, Brave and the Wikipedia API answered 429, Mojeek answered a captcha page, and `startpage.com` answered 200.
- `docs/CLUSTER.md` and `openspec/specs/searxng-service/spec.md` name the engine set, and `openspec/specs/k8s-searxng-check/spec.md` names the engines that stay off. `openspec archive` writes the living specs from the delta of this change, so no task edits `openspec/specs/`.

## Goals / Non-Goals

**Goals:**

- `devops k8s searxng-check` passes a reply whose `results` hold a hit from `startpage`, and it still fails a reply that names an engine that must stay off.
- The tuple, its comment, the test, the two specs and `docs/CLUSTER.md` name one engine set and one cause, and none of them says that the upstream site suspended Startpage.
- The engine set of the service is `startpage`, `wikipedia`, `github`, `arxiv`, `mdn` and `docker hub`, with `duckduckgo` off, and the settings add no retry key.

**Non-Goals:**

- No change of `keep_only` in this repository: the file lives in dan-petty/homelab, and an agent changes it there after the merge.
- No keyed search API, no second egress address, no new engine name and no engine outside the six.
- No suspension value and no retry loop in the settings (#4094).
- No test that reads a manifest or a ConfigMap, and no new command, option or message of `devops`.
- No new metric and no dashboard row: the ServiceMonitor and `searxng_engines_reliability_total` stay as they are (#4201).

## Decisions

- **Keep `startpage` for `general` in place of `duckduckgo`.** `startpage.com` was the only site of the owner's test of 2026-11-26 that answered the cluster egress address, and `duckduckgo` raises its CAPTCHA with `suspended_time=0` (`docs/CLUSTER.md:274`), so SearXNG asks it again on each query. The 2026-12-04 05:10 and 06:10 UTC queries gave 0 results for `general` with `duckduckgo` in `unresponsive_engines`. The new set keeps six engines, so the count of the set stays six and only one name changes.
- **Remove `startpage` from `OFF_ENGINES`.** `src/devops_cli/k8s/searxng_check.py:181` fails a reply that names an engine of the tuple, so a kept engine in the tuple fails each `json-general` hit of the new set. `uv run --no-sync python` with the tuple of the tree printed `['the engine startpage must stay off']` for a reply whose hit is `startpage`, and `[]` with `startpage` removed from the tuple in the same process. The tuple then holds nine names in place of ten.
- **Leave `duckduckgo` out of `OFF_ENGINES`.** The fallback of this plan puts `duckduckgo` back in `keep_only` if `startpage` gives no `general` hit, and the check would then fail a `duckduckgo` hit on the line `src/devops_cli/k8s/searxng_check.py:181`. `keep_only` keeps a removed engine off by itself.
- **Keep `_off_engines` and `reply_problems` as they are.** Both read the tuple as a prefix list (`src/devops_cli/k8s/searxng_check.py:156-158`, `:181`), so a shorter tuple needs no other edit of the module.
- **Correct the Startpage claim in the comment and in the document.** SearXNG issues 6866 and 6819 name Brave, Google and Qwant, a comment on issue 6866 says that `startpage` returned results normally on the same address, and `startpage.com` answered 200 on 2026-11-26, so the sentence `src/devops_cli/k8s/searxng_check.py:67:The scraping engines that the upstream sites suspended in October 2026` and the same sentence of `docs/CLUSTER.md:274` are wrong. The corrected text names the cause of #6753 and keeps the facts that hold: the keyed Brave engine of 2026-11-07, the three Stack Exchange engines of #4141, and the absent retry loop. The list of engines that must stay off in the check bullet (`docs/CLUSTER.md:280`) repeats the tuple, so it loses `startpage` in the same group.
- **Name `startpage` in the test fixture `_HIT` and drop its case from the parameter list.** `_HIT` (`tests/k8s/test_searxng_check.py:28`) is the hit of a kept engine, and the kept general engine becomes `startpage`. On the base, `reply_problems` then returns `['the engine startpage must stay off']` for a full reply, for a reply of the kept-engine-unresponsive case and for the `pypi` case, and two problems for each off-engine case, so `test_a_full_reply_with_a_hit_has_no_problem`, `test_a_kept_engine_that_is_unresponsive_is_no_problem`, `test_an_engine_that_the_caller_names_is_a_problem_in_the_hits` and `test_a_hit_of_an_engine_that_stays_off_is_a_problem_that_names_the_engine` fail on the base and pass on the head. The parameter list loses `startpage` and keeps ten cases. The module docstring of `tests/k8s/test_searxng_check.py:6` says `Six scraping and keyed engines must stay off` while the tuple holds ten names, so the task states the nine names of the new tuple in place of six.
- **MODIFY the two requirements instead of adding new ones.** The living requirement `Engines that stay off` of `openspec/specs/k8s-searxng-check/spec.md:48` and `The settings keep only keyless engines` of `openspec/specs/searxng-service/spec.md:64` name the set, so an unmodified requirement would contradict the tuple and the settings after the archive. No active change MODIFIES either requirement (`grep -rl searxng openspec/changes/ --exclude-dir=archive` prints only the files of this folder), so there is no blocker.
- **Prove the requirement `The settings keep only keyless engines` with the live check and not with a kubeconform run over `k8s/devops/searxng/configmap.yaml`.** That path is not in this repository (`git ls-files k8s/devops/searxng` prints no path), and `docs/TESTING.md` asks a scenario of a config file for a validator command or a live check. `uv run devops k8s searxng-check` is the live check of the service, and it fails a reply that names an engine that must stay off.
- **Give the homelab change and the live check to an agent after the merge.** The owner's decision of 2026-11-27 lets an agent merge a pull request of dan-petty/homelab, and the file that the change edits is not in this repository, so the task list holds both as a plain `Pending an agent:` bullet with the command and the result to post.
- **Add no test over a manifest and no test over the ConfigMap.** `docs/TESTING.md:61:A test checks the source code of the project.` refuses a test that asserts a value of a config file, and the settings file is in another repository.

## Rejected alternatives

- **Keep `duckduckgo` beside `startpage`.** Each query then asks `duckduckgo` again, and the pod log of 2026-12-04 shows `SearxEngineCaptchaException` with `suspended_time=0`, so the CAPTCHA of `unresponsive_engines` stays.
- **Add `duckduckgo` to `OFF_ENGINES`.** The fallback of this plan puts `duckduckgo` back in `keep_only`, and `src/devops_cli/k8s/searxng_check.py:181` would then fail each `duckduckgo` hit of the restored set.
- **Keep `startpage` in `OFF_ENGINES`.** The tuple would fail each `json-general` hit of the new set, and `uv run --no-sync python` printed `['the engine startpage must stay off']` for a reply whose hit is `startpage`.
- **Wait for 3-day tables of `searxng_engines_reliability_total` for each engine.** #4201 closed on 2026-11-22, ServiceMonitor `searxng` was more than 4 days old on 2026-12-04, and the cause is known from one request per site on 2026-11-26, so the tables change no choice.
- **Add a keyed search API, for example the Brave Search API.** The owner dropped it on 2026-11-07 (`src/devops_cli/k8s/searxng_check.py:68`), and each key costs money or needs a third-party account.
- **Change `keep_only` in this repository.** `git ls-files k8s/devops/searxng` prints no path, `grep -rn engines.keep_only` finds the key only in `openspec/specs/searxng-service/spec.md:64` and the plain word in `docs/CLUSTER.md:274`, and the directory `k8s/` holds `README.md` and `devops/` only, so no file of this tree holds the settings.
- **Set a suspension time for the `duckduckgo` CAPTCHA.** The issue removes `duckduckgo` instead, `docs/CLUSTER.md:274` records that `duckduckgo` raises its CAPTCHA with no suspension, and #4094 keeps the settings free of a retry.
- **Add a second egress address for the service.** It is a change of the cluster network that the issue leaves to the owner's question, and no file of this repository names it.
- **Split `OFF_ENGINES` into a kept list and an off list.** The check reads one list (`src/devops_cli/k8s/searxng_check.py:181`), and the kept list belongs to the settings of dan-petty/homelab, so a second list in this repository would drift.

## Risks / Trade-offs

- **`startpage` may refuse the cluster address from the pod.** The owner's answer of 2026-11-26 came from a second pod with a browser User-Agent, and SearXNG sends its own User-Agent → the live check after the homelab merge tells, and the fallback puts `duckduckgo` back in `keep_only` and files one bug with the check output.
- **The living spec names a file of another repository.** `k8s/research/settings.yml` of dan-petty/homelab is outside this tree, so `devops docs check` cannot resolve it and the spec is not a proof of the file. The alternative is a spec that names a path of this repository that holds no settings file, which is worse.
- **The document and the spec name a dated cause.** A site can answer the cluster address again later, so `docs/CLUSTER.md` names the date of the test and the live check holds the fact at each bump of the digest.
- **A reply from `startpage` passes the check even if the settings stop keeping it.** The check holds no `keep_only` and cannot read the settings of another repository, so `OFF_ENGINES` is the only guard, and the settings of dan-petty/homelab are the second. This is the state of the check today for each kept engine.

## Open Questions

- Does `startpage` answer the cluster address from the pod of the service? Only `uv run devops k8s searxng-check` after the homelab merge tells, and the plan holds the fallback for the answer `no`.
