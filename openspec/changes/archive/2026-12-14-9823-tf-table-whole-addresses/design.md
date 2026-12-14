# Design: Fold Long OpenTofu Addresses in Console Tables

## Context

Rich `Column` accepts `overflow="fold"` to continue long cell text on the next lines of the cell. `TableColumn` previously exposed no `overflow` field, so every column used the Rich default `ellipsis`.

## Goals / Non-Goals

- Goals: Keep default `ellipsis` behavior for existing tables; fold long addresses in `devops tf drift`, `devops tf graph`, and `devops tf graph --resource` tables.
- Non-Goals: Do not change JSON output or change the default overflow of unrelated tables.

## Decisions

- Define `OverflowMethod = Literal["fold", "crop", "ellipsis", "ignore"]` in `src/devops_cli/output/models.py` beside `JustifyMethod`, avoiding an eager Rich import.
- Default `TableColumn.overflow` to `"ellipsis"` and forward it with `getattr(col, "overflow", "ellipsis")` in both column builders.
- Pass `TableColumn(..., overflow="fold")` for `Address` in drift and graph tables, `Depends On` in the graph table, and `Impacted Address` in the blast-radius table.

## Risks / Trade-offs

- Folded addresses span two or more lines inside the cell, so a log reader joins the cell lines. This preserves every character of each address.
