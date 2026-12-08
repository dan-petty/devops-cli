# Design

## Decisions

- **Bucket and prefix separation**: Map public repositories to `reports` and private repositories (from `GET /repos/{owner}/{name}` `.private`) to `reports-private`, splitting `VERSION` page/chart files into `project-review/version/` while keeping `data.json` under `project-review/`.
- **Preflight immutability check before uploads**: Compute local SHA-256 digests and check all target keys via `head_object` prior to any `publish_file` call so a refused update writes zero window objects.
- **Store adapter timeouts**: Wire `store.request_timeout_seconds` (default 30s) into `botocore.config.Config(connect_timeout=..., read_timeout=...)` so dead endpoints fail cleanly within `roadmap.project_review.job_deadline_seconds`.
- **Bounded tracker issue comments**: Identify comments via `<!-- devops-project-review window=<id> -->`, truncate long summaries while preserving marker and link within `CONST_GITHUB_COMMENT_MAX_CHARS`, and record `report not published` on store outages without deleting local review files.

## Rejected alternatives

- **Deploying reports via GitHub Pages**: Private repositories require Access protection behind `/private/` and GitHub Pages deploys only from `main`.
- **Separate S3 client in roadmap**: Rejected to preserve unified checksum guards, indexing, and pending queue behavior in `devops_cli.store.ops`.
