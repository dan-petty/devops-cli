"""`devops roadmap eval`: the measures of the roadmap jobs (#3027, #5165).

`grades` reads the live result line of each attempt in Loki and prints the job grade of each
workflow. Each other subcommand runs a job's real code on a committed set of cases with a chosen
model, prints a score and stores it under `.data/`. Each is an on-demand command and no part of
the test suite: a golden-set subcommand calls the model through the gateway, and its `--replay` mode
calls no model. The group is defined here, and each subcommand lives in its own module and is
registered here with one line. `commands/roadmap.py` registers the group once.
"""

from __future__ import annotations

from devops_cli.commands.roadmap_eval_alternatives import alternatives_cmd
from devops_cli.commands.roadmap_eval_calibrate import calibrate_cmd
from devops_cli.commands.roadmap_eval_funnel import funnel_cmd
from devops_cli.commands.roadmap_eval_grades import grades_cmd
from devops_cli.commands.roadmap_eval_intake import intake_cmd
from devops_cli.commands.roadmap_eval_jev import jev_cmd
from devops_cli.commands.roadmap_eval_resolve import resolve_cmd
from devops_cli.commands.roadmap_eval_review import review_cmd
from devops_cli.core.cli import new_typer
from devops_cli.lang import HELP

eval_app = new_typer(help=HELP.roadmap.eval_app, no_args_is_help=True)
eval_app.command("intake", help=HELP.roadmap.eval_intake)(intake_cmd)
eval_app.command("jev", help=HELP.roadmap.eval_jev)(jev_cmd)
eval_app.command("grades", help=HELP.roadmap.eval_grades)(grades_cmd)
eval_app.command("funnel", help=HELP.roadmap.eval_funnel)(funnel_cmd)
eval_app.command("resolve", help=HELP.roadmap.eval_resolve)(resolve_cmd)
eval_app.command("alternatives", help=HELP.roadmap.eval_alternatives)(alternatives_cmd)
eval_app.command("calibrate", help=HELP.roadmap.eval_calibrate)(calibrate_cmd)
eval_app.command("review", help=HELP.roadmap.eval_review)(review_cmd)
