# Design

## Decisions
- **Reuse `devops-signal` HTML comments**: Keep `<!-- devops-signal {...} -->` as the single comment link format, making `value` optional while validating key fields (`class`, `measure`, `path`, `name`, `error_kind`, `row`, `tool`, `error_class`, `setting`, `fact`, `expect`, `role`, `repo`) and extracting valid links alongside invalid-line records (`scan_signal_links`).
- **Offline item ranges and `packaging.version` releases**: Determine merge commit timestamp `M` and earliest containing `v*` release tag `R` via git log and `git tag --contains` sorted with `packaging.version.Version`, slicing 24-hour bins outside `[M, A)` and respecting `since` and oldest kept sample probes.
- **Stored compares over folder or store**: Read earlier `data.json` from `review_folder` first, then `get_object_to_file("review-window", "project-review/<repo>/<window_id>/data.json", ...)` without failing when neither holds it. Apply Benjamini-Hochberg (`fdr_bh`) only to newly completed tests in the current window.
- **`dot_interval` Vega-Lite figures and settings-derived limits**: Render 95% confidence intervals as `rule` + filled `point` layers omitting rows without intervals (`too few`, `pending`, `removed`, `check the measure`, `expired`), and derive limit defaults/bounds straight from `RoadmapConfig` models.

## Rejected alternatives
- **Separate `devops-signal` v2 format or labels (`signal/*`)**: Rejected to avoid duplicate readers and label cardinality limits across repositories.
- **Live GitHub issue search per review**: Rejected to keep 0 extra GitHub requests and preserve items whose after-side extends into a later window.
- **Unadjusted p-values or CausalImpact/GrowthBook**: Rejected to reuse existing `statsmodels`/`scipy` estimators with fixed seeds and proper FDR control.
