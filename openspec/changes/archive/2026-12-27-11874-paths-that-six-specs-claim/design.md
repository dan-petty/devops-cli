# Design: #11874

## Decisions

1. **One change for all six specs.** The audit files three tickets a run, so the other three findings would come back as three more tickets.
2. **No new check for the metric rules.** #8127 deleted the old check on purpose, and its design lists it with the rules that no standard tool expresses. This change does not bring it back. A comparison on this tree shows that the rules hold: no module calls a metric method outside `emit()`, each `emit()` sends an instrument of `INSTRUMENTS`, no `emit()` call names `job` or `instance`, no gauge is on both paths, and each of the 28 reads of the project dashboard is a `last_over_time(`.
3. **The rule on range functions gets smaller.** The spec describes the project dashboard, but the sentence named each dashboard. Four other dashboards read a series in another way: `timestamp(` gives the age of a sample, `last_over_time(` on a counter gives its value, and `project-brain.json` reads two gauges with no range.
4. **Remove `searxng-service`, do not correct it.** A spec that describes files of another repository cannot fail here. The specs `k8s-research-bases` (dan-petty/infra) and `research-stack` (dan-petty/homelab) and the spec `k8s-searxng-check` of this repository hold what is still a rule.
5. **No new gate for a SearXNG image.** Since #7816 no rule asks for an approval, and Renovate merges the update in dan-petty/infra with the other base images. A new image comes without a wait for a person, as each other update does, and the way back is the last good tag. `docs/CLUSTER.md` gives the check after the rollout.

## Risks

- A SearXNG image that gives bad results is live until an agent runs the check: no alert covers this case. When the pod gives no hit, the search uses the next provider.
