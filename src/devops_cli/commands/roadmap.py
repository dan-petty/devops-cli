"""`devops roadmap`: the roadmap on GitHub. Intake is the one way new work becomes an item,
refine readies items, stage makes a Ready item Staged, implement takes a Staged or Planned item
to a ready pull request, return sends an item back to New, claim and release say who works
on an item, explain says why the stage job and the implement job take an item or leave it out,
inbox lists what waits for a person, eval scores a job on a golden set, review gives the facts
of a version range or a period, step runs one step of a job by hand, and halt shows and clears
the halt of an installation in `valkey-roadmap`.

Every command opens the roadmap store of the repository: labels and milestones hold the Items
and their fields, and no command reads or writes a project board (ADR 0042). Intake reads
`.github/labels.yml` at `--ref`. `intake`, `refine`, `stage`, `implement`, `return`, `claim` and
`release` write GitHub state only with `--confirm`; `stage` and `implement` also write git, only to
the staged branch of an item and never to the default branch. `implement --confirm` runs steps only
in a runner pod. Outside one, `implement --item <n> --confirm` starts the runner Job for the item
(#2913). `explain` reads GitHub and git, and `inbox` reads GitHub only. Both call no model and
write nothing. No command of this group sets a milestone: an agent plans the milestones with
`devops gh issue edit --milestone`, at most 20 items in one run.

Every job's `--dry-run` makes no request at all (#412, #1125): it returns the job's result type
marked as a dry run and prints the requests a run makes, each with its exact `gh` command.
Intake's `--plan`, and intake with no mode flag, read GitHub and call the model, and write
nothing.
"""

from __future__ import annotations

from devops_cli.commands.roadmap_brain import brain_app
from devops_cli.commands.roadmap_eval import eval_app
from devops_cli.commands.roadmap_halt import halt_cmd
from devops_cli.commands.roadmap_items import (
    claim_cmd,
    close_after_cmd,
    explain_cmd,
    follow_cmd,
    inbox_cmd,
    intake_timing_cmd,
    registries_cmd,
    release_cmd,
    return_cmd,
)
from devops_cli.commands.roadmap_jobs import (
    alternatives_cmd,
    consolidate_cmd,
    finding_issues_cmd,
    implement_cmd,
    intake_cmd,
    metrics_cmd,
    pause_cmd,
    refine_cmd,
    renovate_artifacts_cmd,
    repair_cmd,
    resolve_cmd,
    resume_cmd,
    run_cmd,
    run_roadmap_command,
    split_cmd,
    stage_cmd,
    sweep_cmd,
)
from devops_cli.commands.roadmap_review import review_app
from devops_cli.commands.roadmap_service import service_app
from devops_cli.commands.roadmap_step import step_app
from devops_cli.core.cli import new_typer
from devops_cli.lang import HELP

app = new_typer(help=HELP.roadmap.app, no_args_is_help=True)
app.add_typer(brain_app, name="brain", help=HELP.roadmap.brain_app)
app.add_typer(eval_app, name="eval", help=HELP.roadmap.eval_app)
app.add_typer(review_app, name="review", help=HELP.roadmap.review_app)
app.add_typer(service_app, name="service", help=HELP.roadmap.service_app)
app.add_typer(step_app, name="step", help=HELP.roadmap.step_app)

app.command("intake", help=HELP.roadmap.intake)(intake_cmd)
app.command("intake-timing", help=HELP.roadmap.intake_timing)(intake_timing_cmd)
app.command("refine", help=HELP.roadmap.refine)(refine_cmd)
app.command("alternatives", help=HELP.roadmap.alternatives)(alternatives_cmd)
app.command("resolve", help=HELP.roadmap.resolve)(resolve_cmd)
app.command("split", help=HELP.roadmap.split)(split_cmd)
app.command("consolidate", help=HELP.roadmap.consolidate)(consolidate_cmd)
app.command("stage", help=HELP.roadmap.stage)(stage_cmd)
app.command("run", help=HELP.roadmap.run)(run_cmd)
app.command("sweep", help=HELP.roadmap.sweep)(sweep_cmd)
app.command("metrics", help=HELP.roadmap.metrics)(metrics_cmd)
app.command("implement", help=HELP.roadmap.implement)(implement_cmd)
app.command("explain", help=HELP.roadmap.explain)(explain_cmd)
app.command("follow", help=HELP.roadmap.follow)(follow_cmd)
app.command("inbox", help=HELP.roadmap.inbox)(inbox_cmd)
app.command("registries", help=HELP.roadmap.registries)(registries_cmd)
app.command("repair", help=HELP.roadmap.repair)(repair_cmd)
app.command("finding-issues", help=HELP.roadmap.finding_issues)(finding_issues_cmd)
app.command("renovate-artifacts", help=HELP.roadmap.renovate_artifacts)(renovate_artifacts_cmd)
app.command("pause", help=HELP.roadmap.pause)(pause_cmd)
app.command("resume", help=HELP.roadmap.resume)(resume_cmd)
app.command("halt", help=HELP.roadmap.halt)(halt_cmd)
app.command("return", help=HELP.roadmap.return_item)(return_cmd)
app.command("close-after", help=HELP.roadmap.close_after)(close_after_cmd)
app.command("claim", help=HELP.roadmap.claim)(claim_cmd)
app.command("release", help=HELP.roadmap.release)(release_cmd)

__all__ = ["app", "registries_cmd", "run_cmd", "run_roadmap_command"]
