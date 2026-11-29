# Design

## Decisions

- Add a scoped, 3-day `.trivyignore.yaml` entry for rule `DS-0002`, path `src/devops_cli/roadmap/implement/harbor/Dockerfile`, `statement: Harbor task base image runs apt-get and /app setup as root (#7791)`, and `expired_at: 2026-12-02`, per `SECURITY.md` ("Judging a Trivy-config Alert").

## Rejected alternatives

- Adding a non-root `USER` instruction to `src/devops_cli/roadmap/implement/harbor/Dockerfile` breaks Harbor agent installers (`apt-get` without `sudo`) and `dockerfile_text()` (`/app` clone and `/logs/reward.txt`).
- Dismissing alert `1274` through the GitHub REST API leaves no expiring repository record (`SECURITY.md`).
