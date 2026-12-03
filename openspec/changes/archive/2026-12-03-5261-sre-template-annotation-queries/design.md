# Design

## Decisions

- **Hold the two queries in one tuple `_ANNOTATIONS` of `service_dashboard.py` and write each with the builder `AnnotationQuery`.**: The SDK builder is the open tool that the template already uses for every panel, so the template needs no hand-written JSON dict. The builder emits `builtIn: 0` and `placement: inControlsMenu`, which Grafana reads.
- **Use the Grafana color name `text` for the line.**: `docs/DESIGN.md` ("Grafana") says a baseline uses the color `text`, which changes with the theme. `test_the_template_holds_no_color_literal` forbids a hex in the template, and `color_problems` accepts the name.
- **Write no built-in annotation entry.**: Grafana adds its built-in query to a classic dashboard whose list has none, and the file `devops-cli.json` had no entry before. An entry would add a second source of that query.
- **Set the annotations before the early return for a spec with variables.**: The queries read no namespace or workload variable, so a generic dashboard needs the same two lines.
- **Copy the output of the template into `devops-cli.json`.**: The file is no output of the template, so the two stay equal by the same function `_annotation`, and the file keeps its own layout.
- **Record the hover-only gap in the Grafana row of `docs/DESIGN.md`.**: Grafana draws the annotation text only on hover (issue #5261), so the lines miss the label above the plot of C8 and C11. The row is the place where the spec lists what the template does.

## Rejected alternatives

- **The Argo CD Notifications Grafana service.**: It keeps the annotations after the 30 d retention of Prometheus. It needs a Grafana service account with the Editor role, a new Secret and two NetworkPolicy changes (monitoring ingress, argocd egress), as the issue states. The Prometheus query gives the same lines with none of these.
- **A JSON dict in `service_dashboard`.**: `grafana_foundation_sdk.builders.dashboard.AnnotationQuery` exists, so a dict would be a second way to write the same JSON next to the builders of every panel.
- **Add the queries to the dashboards copied from upstream.**: `docs/DESIGN.md` says they stay as published, and the linter takes a dashboard with a `gnetId` or the tag `upstream` as a copy.
