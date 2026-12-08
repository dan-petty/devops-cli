# Tasks

## 1. Signal Link Schema & Intake
- [x] 1.1 Widen `SIGNAL_KNOWN_FIELDS` and `SignalLink` with key fields and tolerant scanning (`scan_signal_links`)
  - Verification: `$ uv run pytest tests/roadmap/test_signal_link.py`
- [x] 1.2 Add optional `signal` field to issue templates and intake validation (`NewCandidate.refuse_invalid_signals`)
  - Verification: `$ uv run pytest tests/roadmap/intake/test_intake_signal_lines.py`

## 2. Item Ranges & Effect Estimators
- [x] 2.1 Implement offline listing signal reader (`signal_links.py`) and git closing-commit/tag resolver (`closing_commit.py`)
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_signal_links.py tests/roadmap/project_review/test_closing_commit.py`
- [x] 2.2 Implement 24h range slicing, confounder flags, `measure changed`, effect rows, BH FDR, and stored-compare reuse (`effect.py`, `item_ranges.py`, `effect_rows.py`)
  - Verification: `$ uv run pytest tests/roadmap/test_effect.py tests/roadmap/project_review/test_item_ranges.py tests/roadmap/project_review/test_effect_rows.py`

## 3. Section Collection, Page Rendering & Docs
- [x] 3.1 Wire `self_improvement` catalog section, dry-run plan, `dot_interval` charts, N.1–N.9 page tables, and budget tests (`self_improvement.py`, `page.py`, `figures.py`, `review.py`, `data.py`)
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_budget.py`
- [x] 3.2 Document "Link an item to its signal" in `docs/SELF_IMPROVEMENT.md`
  - Verification: `$ uv run pre-commit run docs-check --hook-stage manual --files docs/SELF_IMPROVEMENT.md`
