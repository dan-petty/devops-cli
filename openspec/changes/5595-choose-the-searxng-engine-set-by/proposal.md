# Proposal: #5595

## Why

A `general` search of SearXNG gives no result (#5595). On 2026-12-04 at 05:10 and 06:10 UTC a `general` query of the service answered 0 results, with `duckduckgo` in `unresponsive_engines` (`CAPTCHA`, then `timeout`), and the pod log of that day shows `SearxEngineCaptchaException` with `suspended_time=0`, so SearXNG asks `duckduckgo` again on each query. #6753 names the cause: on 2026-11-26 the owner sent one request to each site from a second pod of the cluster with a browser User-Agent, and the sites refused the cluster egress address at that rate, so a retry and a wait change nothing and the item waits on no person. The roadmap Service and Open WebUI search through this service. The comment above `OFF_ENGINES` (`src/devops_cli/k8s/searxng_check.py:67-72`) and the engines bullet of `docs/CLUSTER.md:265` also say that the upstream site suspended Startpage, which SearXNG issues 6866 and 6819 do not say: those issues name Brave, Google and Qwant.

## What Changes

- `OFF_ENGINES` of `src/devops_cli/k8s/searxng_check.py` loses `startpage`, so the tuple holds nine names in place of ten, and the comment above it names the new cause and the two SearXNG issues correctly in place of the Startpage claim.
- `tests/k8s/test_searxng_check.py` names `startpage` as its kept general engine in place of `duckduckgo`, and its parameter list of engines that stay off loses the `startpage` case.
- The engines bullet of `docs/CLUSTER.md` names the six kept engines `startpage`, `wikipedia`, `github`, `arxiv`, `mdn` and `docker hub`, names the cause with the evidence of #6753, and drops the claim that the upstream site suspended Startpage. The check bullet of the same document loses `startpage` from its list of engines that must stay off.
- The change alters what a consumer of `devops k8s searxng-check` observes: a reply whose `results` hold a hit from `startpage` passes the check, and the command exits 0 on the new kept set. It therefore carries a delta on the capabilities `k8s-searxng-check` and `searxng-service`. It adds no command, no option and no message of `devops`.
- It fits one pull request.
- The settings of the service, `keep_only` of `k8s/research/settings.yml` of dan-petty/homelab, change in a pull request of that repository after the merge of this one, and an agent runs and merges it (the owner's decision of 2026-11-27).

## Capabilities

### Modified Capabilities

- `k8s-searxng-check`: the requirement `Engines that stay off` names nine engines in place of ten, and `startpage` is no longer one of them.
- `searxng-service`: the requirement `The settings keep only keyless engines` keeps `startpage` in place of `duckduckgo`, names the cause of the refusal with #6753, and proves the set with the live check over the settings file of dan-petty/homelab.

## Impact

- `src/devops_cli/k8s/searxng_check.py`: the tuple `OFF_ENGINES` (`:73-84`) and the comment above it (`:67-72`). `_off_engines` and `reply_problems` (`:156-200`) stay as they are, because the tuple is their only data.
- `tests/k8s/test_searxng_check.py`: the module docstring (`:6`), the constant `_HIT` (`:28`), the parameter list of `test_a_hit_of_an_engine_that_stays_off_is_a_problem_that_names_the_engine` (`:96-111`) and `test_a_kept_engine_that_is_unresponsive_is_no_problem` (`:129-132`).
- `docs/CLUSTER.md`: the engines bullet (`:265`) and the list of engines that must stay off in the check bullet (`:271`).
- `openspec/specs/k8s-searxng-check/spec.md` and `openspec/specs/searxng-service/spec.md`: the living specs, which `openspec archive` writes from the delta of this change. No task edits them.
- No manifest of this repository changes: `k8s/research/settings.yml` and the ConfigMap generator `searxng-settings` live in dan-petty/homelab since #7816, and `git ls-files k8s/devops/searxng` prints no path.
- No dependency, no image and no permission changes. Size: 1 name removed from a tuple, the comment above it, 1 test fixture, 1 parameter list, 2 bullets of `docs/CLUSTER.md` and 2 spec deltas.

## Feasibility

- The premise holds against the tree. `src/devops_cli/k8s/searxng_check.py:73-84` holds `OFF_ENGINES` with ten names, and an AST read of that file printed `OFF_ENGINES count: 10` and the names `brave`, `braveapi`, `google`, `bing`, `startpage`, `mojeek`, `qwant`, `stackoverflow`, `askubuntu` and `superuser`. The same read of `tests/k8s/test_searxng_check.py` printed `parametrize engines: 11` for the case `test_a_hit_of_an_engine_that_stays_off_is_a_problem_that_names_the_engine`, `brave.news` included. The two counts are the set that the issue names, and `startpage` is one member of each.
- The check fails a reply that names an engine of `OFF_ENGINES`: `uv run --no-sync python` with the tuple of the tree printed `['the engine startpage must stay off']` for a reply whose hit is `startpage`. With `startpage` taken out of the tuple in the same process, the same reply printed `[]`, and the count printed `9`. So the kept engine and the tuple cannot stay as they are.
- The settings of the service are not in this repository. `git ls-files k8s/devops/searxng` prints no path, the directory `k8s/` of the tree holds `README.md` and `devops/` only, `grep -rn engines.keep_only` finds the key only in `openspec/specs/searxng-service/spec.md:64`, and `docs/CLUSTER.md:265` names `keep_only` in its prose. So the change of `keep_only` is the work of dan-petty/homelab, and this repository keeps the check, its test, the two specs and the document, as the issue states.
- The citations of the issue drifted by a few lines. The engines bullet is `docs/CLUSTER.md:265` and not `:259`, the check bullet that repeats the list of engines that stay off is `docs/CLUSTER.md:271`, and `openspec/specs/searxng-service/spec.md:71` is the `WHEN` line of the scenario `The settings render with the six kept engines`, whose requirement `The settings keep only keyless engines` starts at `:63`. The change reads the current line of each file and not the number of the issue.
- The live set of six engines, and the 0 results of 2026-12-04, are the issue's record of the live cluster. This checkout has no access to the cluster and no live ConfigMap, so the plan takes those facts from the issue and repeats no number of its own.
- The two capabilities exist and no active change touches them: `openspec list --specs` lists `k8s-searxng-check` and `searxng-service`, and `grep -rl searxng openspec/changes/ --exclude-dir=archive` prints only the files of this folder. So this change MODIFIES two requirements of them with no blocker.
- `openspec validate 5595-choose-the-searxng-engine-set-by --strict` passes on the artifacts of this folder.

## Existing Tool Considered

SearXNG (`https://github.com/searxng/searxng`, AGPL-3.0) covers the need, and the project already runs it. The alternatives check of 2026-12-06 in the issue body records the verdict `in-use`: SearXNG is the metasearch engine that holds the engine list in its settings, it needs no key and keeps no user store, it reports the engines that refused a query in `unresponsive_engines`, and the change needs no code because the engine set is configuration. The tool lacks an automatic choice of the engine set from the measured refusals, so the choice comes from the owner's test of 2026-11-26 (#6753) and the set stays a hand-edited `keep_only` key. The change fills that gap by hand: it edits `keep_only` in dan-petty/homelab, the tuple `OFF_ENGINES`, the test, the two specs and `docs/CLUSTER.md`. The change adds no code, so its build cost is zero tokens and zero elapsed time, and its keep and fix cost is the two bullets of one document that a reviewer reads.

No internal code is deleted: the change removes one name from a tuple and corrects three sentences, and it deletes no module, no command and no test.
