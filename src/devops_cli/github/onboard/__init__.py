"""`devops repos onboard`: one command onboards a GitHub repository (#6773, ADR 0041).

An OpenTofu root of dan-petty/homelab creates the repository and holds its settings. The command
reads the live state of the repository and writes only what the root does not hold: the settings
with no provider resource, the release key, the labels and the template pull request. The Copier
template of `github.template_repository` at one ref gives the content of that pull request, without
the files that the repository owns and holds. Each row of `run.ROW_NAMES` is one step of the design
of #6773, and each write goes through one route of `routes.ROUTES`. `--plan` and `--confirm` run
the same rows: the writer records a write in a plan and sends it in a confirmed run. The steps that
GitHub allows only a person to do end the output.
"""
