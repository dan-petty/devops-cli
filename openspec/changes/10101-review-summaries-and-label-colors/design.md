# Design: Executive summary highlights, section summaries, and distinct label chart colors

## Decisions
1. **Distinct series colors on stacked label charts**: `chart-work-by-label` maps `Issues closed` → `ok`, `Pull requests merged` → `cat1`, and `Issues opened` → `cat4`, matching the exact palette already used in `chart-tickets-by-type` and `chart-tickets-by-scope`.
2. **Structured Executive Summary highlights**: Add `build_executive_highlights(...)` returning a list of `{label, status, text}` dicts covering four dimensions:
   - **Outages & reliability**: incidents, SLO budget breaches, firing alert-hours, node OOM kills, restarting containers.
   - **Project direction**: net issue burn-down/growth, commit/PR velocity and historical delta direction, releases, dominant commit types, and OpenSpec requirement growth.
   - **Performance**: CI/CD success rate and mean duration vs baseline, PR median lead time, service/stage SLIs, CPU throttling, memory working set over 80% limit, and pending pods.
   - **Evals & quality**: self-improvement workflow grades, evaluated intervention effects (`better`/`worse`), loop coverage, and—when self-improvement data is absent—agentic tool call reliability, tool limit hits, LLM spend, and repo readiness checks.
3. **Per-section 1–3 sentence summaries**:
   - Add `summary` string to `sre_ctx`, `ci_ctx`, `work_ctx`, and `metrics_summary` for sections 1–4.
   - Add `build_section_summary(sec_id, sec_title, sec_facts, data, history)` for sections 5+ (`changes`, `activity`, `openspec`, `service`, `alerts`, `kubernetes`, `agentic_jobs`, `self_improvement`, `dependencies`, `spend`, and a clean fallback for any custom section).
   - Render each summary directly beneath the section `<h2>` in regular paragraph prose (`<p class="section-summary">`).
4. **Backward compatibility**: Keep `build_executive_summary(...) -> str` returning the concise lead paragraph string so any existing callers stay compatible, and add `build_executive_highlights(...)` alongside it.
