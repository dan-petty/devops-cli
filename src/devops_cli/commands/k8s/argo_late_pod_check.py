"""`devops k8s argo-late-pod-check`: find pods that ended late after their pytest summary (#9954)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, NoReturn

import durationpy
import typer

from devops_cli.config.constants import (
    CONST_ARGO_DEFAULT_LOG_CONTAINER,
    CONST_ARGO_LATE_POD_THRESHOLD_SECONDS,
)
from devops_cli.config.defaults import DEFAULT_ARGO_LATE_POD_SINCE, DEFAULT_K8S_NAMESPACE
from devops_cli.dry_run import dry_run_class
from devops_cli.dry_run.requests import render_request_plan
from devops_cli.dry_run.state import is_dry_run, set_dry_run
from devops_cli.exceptions.k8s import KubernetesContextError
from devops_cli.k8s.argo_late_pod import LatePod, event_time, late_pod, main_container_times
from devops_cli.k8s.cluster_job import WORKFLOW_POD_SELECTOR_LABEL
from devops_cli.k8s.service import KubernetesService, read_pod_log_text
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print, print_error, print_success
from devops_cli.security.sanitizer import mask_secrets

# The tail of the main container log: the pytest summary is at its end.
_LOG_TAIL_LINES = 10000


def _parse_since(value: str) -> timedelta:
    """Parse `value` as a positive Go duration, or exit 2 with the usage error."""
    hint = "'--since'"
    try:
        parsed = durationpy.from_str(value)
    except (durationpy.DurationError, TypeError, ValueError) as exc:
        raise typer.BadParameter(
            MESSAGES.k8s.argo_late_pod_check_since_invalid.format(value=value), param_hint=hint
        ) from exc
    if parsed <= timedelta(0):
        raise typer.BadParameter(
            MESSAGES.k8s.argo_late_pod_check_since_invalid.format(value=value), param_hint=hint
        )
    return parsed


def _iso(moment: datetime | None) -> str:
    """`moment` as an RFC3339 text in UTC, or `unknown`."""
    if moment is None:
        return "unknown"
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _seconds(value: float) -> str:
    """The delay in seconds, with no trailing zero of a whole number."""
    return f"{value:g}"


def _one_pod(doc: Any) -> Mapping[str, Any]:
    """The one pod of a fixture Pod or one-item PodList, or a usage error."""
    items = doc.get("items") if isinstance(doc, Mapping) else None
    if isinstance(items, list):
        if len(items) != 1:
            raise typer.BadParameter(
                MESSAGES.k8s.argo_late_pod_check_fixture_one_pod, param_hint="'--pod-json'"
            )
        pod = items[0]
    else:
        pod = doc
    if not isinstance(pod, Mapping):
        raise typer.BadParameter(
            MESSAGES.k8s.argo_late_pod_check_fixture_one_pod, param_hint="'--pod-json'"
        )
    return pod


def _event_items(doc: Any) -> list[Mapping[str, Any]]:
    """The events of a fixture EventList or list of Event objects, or a usage error."""
    items = doc.get("items") if isinstance(doc, Mapping) else doc
    if not isinstance(items, list):
        raise typer.BadParameter(
            MESSAGES.k8s.argo_late_pod_check_events_invalid, param_hint="'--events-json'"
        )
    return [event for event in items if isinstance(event, Mapping)]


def _as_mapping(serializer: Any, obj: Any) -> Mapping[str, Any]:
    """One live API object as its JSON mapping, as the client sends it."""
    data = serializer.sanitize_for_serialization(obj)
    return data if isinstance(data, Mapping) else {}


def _fail_read(error: BaseException) -> NoReturn:
    """Report a failed cluster read with its masked error, and exit 1."""
    print_error(
        MESSAGES.k8s.argo_late_pod_check_read_failed.format(error=mask_secrets(str(error))),
        prefix=False,
    )
    raise typer.Exit(1) from error


def _check_fixture(pod_json: Path, events_json: Path, log_file: Path) -> list[LatePod]:
    """The late-pod findings of the three fixture files, with no cluster read."""
    pod = _one_pod(_loads(pod_json))
    events = _event_items(_loads(events_json))
    log = log_file.read_text(encoding="utf-8", errors="replace")
    finding = late_pod(pod, events, log)
    return [finding] if finding is not None else []


def _loads(path: Path) -> Any:
    """The JSON content of `path`."""
    return json.loads(path.read_text(encoding="utf-8"))


def _check_cluster(
    namespace: str, workflow: str, window: timedelta, context: str | None
) -> list[LatePod]:
    """Read the pods, events and logs of `workflow` from the cluster, and find its late pods."""
    from kubernetes.client import ApiClient

    service = KubernetesService.get_instance()
    selector = f"{WORKFLOW_POD_SELECTOR_LABEL}={workflow}"
    try:
        pods = service.list_pods(namespace=namespace, label_selector=selector, context=context)
        events = service.list_events(namespace=namespace, context=context)
        core = service.core_api(context)
    except KubernetesContextError as exc:
        _fail_read(exc)

    serializer = ApiClient()
    event_maps = [_as_mapping(serializer, event) for event in events]
    cutoff = datetime.now(UTC) - window
    findings: list[LatePod] = []
    for raw_pod in pods:
        pod = _as_mapping(serializer, raw_pod)
        _started, finished = main_container_times(pod)
        if finished is None or finished < cutoff:
            continue
        name = str((pod.get("metadata") or {}).get("name") or "")
        try:
            log = read_pod_log_text(
                core,
                name,
                namespace,
                tail_lines=_LOG_TAIL_LINES,
                container=CONST_ARGO_DEFAULT_LOG_CONTAINER,
                timestamps=True,
            )
        except Exception as exc:  # noqa: BLE001
            _fail_read(exc)
        finding = late_pod(pod, event_maps, log)
        if finding is not None:
            findings.append(finding)
    return findings


def _report_late_pod(finding: LatePod) -> None:
    """Print the times, the delay and the events of one late pod."""
    print(
        MESSAGES.k8s.argo_late_pod_check_late_pod.format(
            pod=finding.name,
            started=_iso(finding.started_at),
            finished=_iso(finding.finished_at),
            summary=_iso(finding.summary_at),
            delay=_seconds(finding.delay_seconds),
        ),
        safe=True,
    )
    if not finding.events:
        print(MESSAGES.k8s.argo_late_pod_check_events_none, safe=True)
        return
    for event in finding.events:
        print(
            MESSAGES.k8s.argo_late_pod_check_event.format(
                type=mask_secrets(str(event.get("type") or "")),
                reason=mask_secrets(str(event.get("reason") or "")),
                time=_iso(event_time(event)),
                message=mask_secrets(str(event.get("message") or "")),
            ),
            safe=True,
        )


@dry_run_class("request-plan")
def k8s_argo_late_pod_check(
    pod_json: Annotated[
        Path | None,
        typer.Option("--pod-json", help=HELP.k8s.argo_late_pod_check_pod_json),
    ] = None,
    events_json: Annotated[
        Path | None,
        typer.Option("--events-json", help=HELP.k8s.argo_late_pod_check_events_json),
    ] = None,
    log_file: Annotated[
        Path | None,
        typer.Option("--log-file", help=HELP.k8s.argo_late_pod_check_log_file),
    ] = None,
    namespace: Annotated[
        str, typer.Option("--namespace", "-n", help=HELP.options.namespace)
    ] = DEFAULT_K8S_NAMESPACE,
    workflow: Annotated[
        str | None, typer.Option("--workflow", help=HELP.k8s.argo_late_pod_check_workflow)
    ] = None,
    since: Annotated[
        str, typer.Option("--since", help=HELP.k8s.argo_late_pod_check_since)
    ] = DEFAULT_ARGO_LATE_POD_SINCE,
    context: Annotated[str | None, typer.Option("--context", help=HELP.options.context)] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Find each pod of an Argo Workflow whose `main` container ended more than 20 s after the last
    pytest summary line of its log. It compares the time of the last summary line of the
    timestamped log with `finishedAt` of the `main` container, and prints the pod name, the start
    and finish times, the summary time, the delay and the pod events. Give pod JSON, event JSON and
    a log file for a check of one pod with no cluster read. Without those options, it reads the
    pods with the label `workflows.argoproj.io/workflow=<workflow>`, their events and their
    timestamped `main` logs. Exits 1 on a late pod or a failed cluster read, and 0 when it finds no
    late pod."""
    set_dry_run(dry_run)
    window = _parse_since(since)
    fixture = pod_json is not None or events_json is not None or log_file is not None
    if fixture:
        if pod_json is None or events_json is None or log_file is None:
            raise typer.BadParameter(
                MESSAGES.k8s.argo_late_pod_check_fixture_incomplete,
                param_hint="'--pod-json'",
            )
    elif not workflow:
        raise typer.BadParameter(
            MESSAGES.k8s.argo_late_pod_check_workflow_required, param_hint="'--workflow'"
        )

    if dry_run or is_dry_run():
        from devops_cli.k8s.cluster_plans import plan_k8s_argo_late_pod_check

        requests = [] if fixture else plan_k8s_argo_late_pod_check(namespace, workflow or "")
        render_request_plan(
            MESSAGES.k8s.argo_late_pod_check_plan_title,
            requests,
            [MESSAGES.k8s.argo_late_pod_check_dry_run],
        )
        return

    if fixture and pod_json is not None and events_json is not None and log_file is not None:
        findings = _check_fixture(pod_json, events_json, log_file)
    else:
        findings = _check_cluster(namespace, workflow or "", window, context)

    if not findings:
        print_success(
            MESSAGES.k8s.argo_late_pod_check_passed.format(
                threshold=CONST_ARGO_LATE_POD_THRESHOLD_SECONDS
            )
        )
        return
    for finding in findings:
        _report_late_pod(finding)
    raise typer.Exit(1)


__all__ = ["k8s_argo_late_pod_check"]
