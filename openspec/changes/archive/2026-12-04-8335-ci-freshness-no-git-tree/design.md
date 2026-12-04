# Design

## Decisions

- **`freshness` joins the set of subcommands with no gate root.** `devops ci freshness` reads a Renovate report and sends gauges. It reads no checkout, so the callback skips `_get_project_root()` for it, as it does for `job-time`.

## Rejected alternatives

- **Set a working directory with a git work tree in the homelab container.** The Service image holds no checkout, and a fake `.git` folder in the pod only hides the fault. Rejected: it fixes the symptom in the manifest and leaves the command wrong for each other caller outside git.
- **Catch the error in `freshness` and go on.** The callback runs before the command body, so a catch in the command cannot work, and a swallowed error breaks AGENTS.md rule 2. Rejected.
