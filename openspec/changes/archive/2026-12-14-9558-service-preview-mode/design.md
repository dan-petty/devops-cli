# Design: #9558

## Context

Preview deployments of the roadmap Service must run without GitHub App credentials or webhook secrets so a preview stack cannot mutate GitHub or verify webhooks with an empty secret.

## Goals / Non-Goals

- **Goals**: Add explicit `service.preview` boolean setting (default `False`); allow preview startup without GitHub credentials and serve `/healthz` (200); refuse every GitHub write with `GitHubApiAccessRefusedError` and one WARNING log before transport; refuse every webhook with HTTP 503 and one WARNING log before signature verification; preserve strict checks when `service.preview` is `False`.
- **Non-Goals**: Do not infer preview mode from missing credentials; do not add preview manifests in this issue (`#8874` owns the preview stack).

## Decisions

- **Explicit `service.preview` setting**: Failing closed by default (`False`) prevents a misconfigured production deployment from silently entering preview mode.
- **Single write-guard path**: `require_preview_write_allowed` in `src/devops_cli/github/api_guard.py` uses `is_write_request` and is invoked from `GitHubSession.rest`, `RestTransport._exchange`, and `require_gh_api_access` before any network call.
- **Early 503 webhook refusal**: Checked first in `_refuse_before_reading` so preview pods never touch HMAC verification with an empty secret.
