"""`devops roadmap step`: the steps of the roadmap jobs, one command for each step (ADR
0049). A step runs the same way as in the Service, and each command is a thin adapter of its
module under `devops_cli.roadmap.steps`. The group is defined here, each subcommand lives in its
own module and is registered here with one line, and `commands/roadmap.py` registers the group
once.
"""

from __future__ import annotations

from devops_cli.commands.roadmap_step_cleanup import cleanup_cmd
from devops_cli.commands.roadmap_step_docs_audit import docs_audit_cmd
from devops_cli.commands.roadmap_step_fix_checks import fix_checks_cmd
from devops_cli.commands.roadmap_step_fix_conflict import fix_conflict_cmd
from devops_cli.commands.roadmap_step_grade_check import grade_check_cmd
from devops_cli.commands.roadmap_step_incident import incident_cmd
from devops_cli.commands.roadmap_step_infra_apply import infra_apply_cmd
from devops_cli.commands.roadmap_step_infra_plan import infra_plan_cmd
from devops_cli.commands.roadmap_step_inherit import inherit_cmd
from devops_cli.commands.roadmap_step_intake import intake_step_cmd
from devops_cli.commands.roadmap_step_open import open_cmd
from devops_cli.commands.roadmap_step_outcome_fit import outcome_fit_cmd
from devops_cli.commands.roadmap_step_pages_health import pages_health_cmd
from devops_cli.commands.roadmap_step_premise import premise_cmd
from devops_cli.commands.roadmap_step_ready import ready_cmd
from devops_cli.commands.roadmap_step_recover import recover_cmd
from devops_cli.commands.roadmap_step_release_check import release_check_cmd
from devops_cli.commands.roadmap_step_retitle import retitle_step_cmd
from devops_cli.commands.roadmap_step_review import review_cmd
from devops_cli.commands.roadmap_step_task import task_cmd
from devops_cli.commands.roadmap_step_usage_errors import usage_errors_cmd
from devops_cli.commands.roadmap_step_watch import watch_cmd
from devops_cli.core.cli import new_typer
from devops_cli.lang import HELP

step_app = new_typer(help=HELP.roadmap.step_app, no_args_is_help=True)
step_app.command("cleanup", help=HELP.roadmap.step_cleanup)(cleanup_cmd)
step_app.command("docs-audit", help=HELP.roadmap.step_docs_audit)(docs_audit_cmd)
step_app.command("fix-checks", help=HELP.roadmap.step_fix_checks)(fix_checks_cmd)
step_app.command("fix-conflict", help=HELP.roadmap.step_fix_conflict)(fix_conflict_cmd)
step_app.command("grade-check", help=HELP.roadmap.step_grade_check)(grade_check_cmd)
step_app.command("outcome-fit", help=HELP.roadmap.step_outcome_fit)(outcome_fit_cmd)
step_app.command("incident", help=HELP.roadmap.step_incident)(incident_cmd)
step_app.command("infra-apply", help=HELP.roadmap.step_infra_apply)(infra_apply_cmd)
step_app.command("infra-plan", help=HELP.roadmap.step_infra_plan)(infra_plan_cmd)
step_app.command("inherit", help=HELP.roadmap.step_inherit)(inherit_cmd)
step_app.command("intake", help=HELP.roadmap.step_intake)(intake_step_cmd)
step_app.command("open", help=HELP.roadmap.step_open)(open_cmd)
step_app.command("pages-health", help=HELP.roadmap.step_pages_health)(pages_health_cmd)
step_app.command("premise", help=HELP.roadmap.step_premise)(premise_cmd)
step_app.command("ready", help=HELP.roadmap.step_ready)(ready_cmd)
step_app.command("recover", help=HELP.roadmap.step_recover)(recover_cmd)
step_app.command("release-check", help=HELP.roadmap.step_release_check)(release_check_cmd)
step_app.command("retitle", help=HELP.roadmap.step_retitle)(retitle_step_cmd)
step_app.command("review", help=HELP.roadmap.step_review)(review_cmd)
step_app.command("task", help=HELP.roadmap.step_task)(task_cmd)
step_app.command("usage-errors", help=HELP.roadmap.step_usage_errors)(usage_errors_cmd)
step_app.command("watch", help=HELP.roadmap.step_watch)(watch_cmd)
