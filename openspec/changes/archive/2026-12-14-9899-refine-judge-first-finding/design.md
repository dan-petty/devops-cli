## Context

`refine_judge` logs one structured job result line per review attempt via `log_judge_result` -> `log_job_result`. Loki indexes these lines, while `refine.judge_findings` in the item record is cleared when the refusal resolves.

## Goals / Non-Goals

**Goals:**
- Emit `finding=<defect_type>` on each `refine_judge` refusal result line using the leading rule (`findings[0].type.value`) of the first open finding.
- Keep approved result lines unchanged (no `finding` field).
- Keep the generated job-success contract table in sync.

**Non-Goals:**
- Changing the Loki parser or adding a new persistent store.
- Editing the refine prompt before 14 days of grouped `finding` data exist in Loki.

## Decisions

- **Use `DefectType.value` as the `finding` name field**: Every `DefectType` value is a fixed lowercase snake_case identifier matching the `job_result` name charset (`[A-Za-z0-9_.-]{1,64}`), containing no free text from issues or models.
- **Omit `finding` on approval**: `log_judge_result` accepts `finding: str | None = None` and adds `names["finding"] = finding` only when `finding is not None`, preserving backward compatibility for direct callers and approved lines.
