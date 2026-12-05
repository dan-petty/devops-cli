"""Tests for the Kubernetes devops stack lifecycle and inclusion in stack all."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from typer.testing import CliRunner

from devops_cli.commands.k8s import app
from devops_cli.commands.k8s.networking import VALID_STACKS, _resolve_stacks
from devops_cli.dry_run import set_dry_run
from tests.support.fakes.process import ProcessFake
from tests.support.paths import REPO_ROOT

runner = CliRunner()


# The GitHub App the Service acts as, in config.yaml (ADR 0015).
_GITHUB_APP = "  github_app:\n    app_id: 1001\n    installation_ids:\n      owner: 42\n    slug: devops-roadmap\n"


def test_devops_stack_registration_and_resolution() -> None:
    """Verify devops and research stacks are registered and resolved in stack all."""
    assert (
        "devops" in VALID_STACKS,
        "research" in VALID_STACKS,
        _resolve_stacks("devops"),
        _resolve_stacks("research"),
        _resolve_stacks("all"),
    ) == (
        True,
        True,
        ["devops"],
        ["research"],
        ["infra", "llm", "logging", "research", "devops", "gitea", "chat"],
    )


def test_the_devops_stack_applies_the_rate_limit_before_the_ingress_that_names_it() -> None:
    """Traefik refuses an Ingress that names a Middleware that does not exist yet (#2476)."""
    from devops_cli.commands.k8s.stack_lifecycle import PRODUCT_MANIFESTS_BY_STACK

    paths = PRODUCT_MANIFESTS_BY_STACK["devops"]

    assert paths.index(Path("roadmap-service", "middleware.yaml")) < paths.index(
        Path("roadmap-service", "ingress.yaml")
    )


def test_deploy_stack_devops_dry_run(
    isolate_devops_cli_config: Path, process_fake: ProcessFake, env_tree: Path
) -> None:
    """Verify deploy-stack --stack devops includes devops manifests in dry-run output."""
    from devops_cli.config.settings import reset_settings_cache

    with isolate_devops_cli_config.open("a", encoding="utf-8") as config:
        config.write("service:\n  repos:\n    - owner/repo\n" + _GITHUB_APP)
    reset_settings_cache()
    set_dry_run(True)
    try:
        result = runner.invoke(
            app, ["deploy-stack", "--stack", "devops", "--k8s-dir", str(env_tree)]
        )
        assert (
            result.exit_code,
            "devops/configmap.yaml" in result.output,
            "devops/configmap-roadmap-limits.yaml" in result.output,
            "devops/artifact-repositories.yaml" in result.output,
            "devops/workflowtemplate-argo-artifacts-test.yaml" in result.output,
            "devops/workflowtemplate-roadmap-resolve.yaml" in result.output,
            "devops/cronworkflow-roadmap-resolve.yaml" in result.output,
            "devops/workflowtemplate-roadmap-split.yaml" in result.output,
            "devops/cronworkflow-roadmap-split.yaml" in result.output,
            "devops/workflowtemplate-roadmap-docs.yaml" in result.output,
            "devops/cronworkflow-roadmap-pages-health.yaml" in result.output,
            "devops/cronworkflow-roadmap-docs-audit.yaml" in result.output,
            "roadmap-service" in result.output,
            "cronjob.yaml" in result.output,
            "networkpolicy-research.yaml" in result.output,
        ) == (0, True, True, True, True, True, True, True, True, True, True, True, True, True, True)
    finally:
        set_dry_run(False)


def test_deploy_stack_domain_option_in_dry_run(
    isolate_devops_cli_config: Path, process_fake: ProcessFake, env_tree: Path
) -> None:
    """Verify deploy-stack propagates domain option in dry-run output."""
    from devops_cli.config.settings import reset_settings_cache

    with isolate_devops_cli_config.open("a", encoding="utf-8") as config:
        config.write("service:\n  repos:\n    - owner/repo\n" + _GITHUB_APP)
    reset_settings_cache()
    set_dry_run(True)
    try:
        result = runner.invoke(
            app,
            ["deploy-stack", "--stack", "devops", "--domain", "example.com"]
            + ["--k8s-dir", str(env_tree)],
        )
        details = json.loads(result.output[result.output.index("{") :])["details"]
        assert (result.exit_code, details["domain"]) == (0, "example.com")
    finally:
        set_dry_run(False)


def test_apply_single_manifest_renders_domain_template(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Verify _apply_single_manifest renders domain placeholders via stdin."""
    from devops_cli.commands.k8s.stack_lifecycle import _apply_single_manifest

    manifest = tmp_path / "test-ingress.yaml"
    manifest.write_text("host: hooks.${DOMAIN}\npath: /test\n", encoding="utf-8")

    _apply_single_manifest(str(manifest), ["--context", "test-ctx"], domain="example.com")

    assert [(call.argv, call.stdin, call.check) for call in process_fake.calls] == [
        (
            ("kubectl", "apply", "-f", "-", "--context", "test-ctx"),
            "host: hooks.example.com\npath: /test\n",
            False,
        )
    ]


def test_roadmap_split_manifests_and_kustomization_match_schedule_contract() -> None:
    """`roadmap-split` CronWorkflow, WorkflowTemplate, and kustomization follow #4821."""
    devops_dir = REPO_ROOT / "k8s" / "devops"
    kustomize = yaml.safe_load((devops_dir / "kustomization.yaml").read_text(encoding="utf-8"))
    assert "workflowtemplate-roadmap-split.yaml" in kustomize["resources"]
    assert "cronworkflow-roadmap-split.yaml" in kustomize["resources"]

    template = yaml.safe_load(
        (devops_dir / "workflowtemplate-roadmap-split.yaml").read_text(encoding="utf-8")
    )
    cron = yaml.safe_load(
        (devops_dir / "cronworkflow-roadmap-split.yaml").read_text(encoding="utf-8")
    )

    spec = template["spec"]
    container = spec["templates"][0]["container"]
    secret_refs = [
        (ref["name"], ref["key"])
        for env in container["env"]
        if (ref := env.get("valueFrom", {}).get("secretKeyRef")) is not None
    ]
    assert (
        template["kind"],
        template["metadata"]["name"],
        spec["activeDeadlineSeconds"],
        spec["automountServiceAccountToken"],
        spec["executor"]["serviceAccountName"],
        spec["serviceAccountName"],
        spec["podGC"]["strategy"],
        spec["ttlStrategy"]["secondsAfterCompletion"],
        spec["synchronization"]["mutexes"],
        spec["synchronization"]["semaphores"],
        spec["templates"][0]["retryStrategy"]["expression"],
        container["args"],
        set(secret_refs),
        spec["podMetadata"]["labels"],
    ) == (
        "WorkflowTemplate",
        "roadmap-split",
        3000,
        False,
        "argo-executor",
        "devops-cli",
        "OnWorkflowSuccess",
        3600,
        [{"name": "split"}],
        [{"configMapKeyRef": {"name": "roadmap-limits", "key": "steward"}}],
        "asInt(lastRetry.exitCode) == 75",
        ["roadmap", "split", "--plan", "--limit", "2"],
        {
            ("devops-cli", "DEVOPS_CLI_AI_API_KEY"),
            ("devops-cli", "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY"),
        },
        {
            "app.kubernetes.io/name": "devops-cli-job",
            "app.kubernetes.io/component": "roadmap-split",
            "app.kubernetes.io/part-of": "devops-cli-stack",
            "app.kubernetes.io/managed-by": "roadmap-service",
        },
    )
    assert (
        cron["kind"],
        cron["metadata"]["name"],
        cron["spec"]["schedules"],
        cron["spec"]["timezone"],
        cron["spec"]["concurrencyPolicy"],
        cron["spec"]["workflowSpec"]["workflowTemplateRef"]["name"],
    ) == ("CronWorkflow", "roadmap-split", ["30 */6 * * *"], "UTC", "Forbid", "roadmap-split")


def test_roadmap_docs_manifests_and_configmap_modes() -> None:
    """`roadmap-docs` WorkflowTemplate, two CronWorkflows, and configmap mode rows follow #5159."""
    import yaml

    from devops_cli.commands.k8s.stack_lifecycle import PRODUCT_POST_HELM_BY_STACK
    from tests.support.paths import REPO_ROOT

    k8s_dir = REPO_ROOT / "k8s" / "devops"
    wt = yaml.safe_load((k8s_dir / "workflowtemplate-roadmap-docs.yaml").read_text("utf-8"))
    pages_cw = yaml.safe_load(
        (k8s_dir / "cronworkflow-roadmap-pages-health.yaml").read_text("utf-8")
    )
    audit_cw = yaml.safe_load((k8s_dir / "cronworkflow-roadmap-docs-audit.yaml").read_text("utf-8"))
    kustom = yaml.safe_load((k8s_dir / "kustomization.yaml").read_text("utf-8"))
    cm = yaml.safe_load((k8s_dir / "configmap.yaml").read_text("utf-8"))
    devops_cfg = yaml.safe_load(cm["data"]["devops-cli.yaml"])

    assert wt["spec"]["activeDeadlineSeconds"] == 7200
    steps = wt["spec"]["templates"][0]["steps"]
    assert steps[0][0]["template"] == "resolve-repos"
    assert steps[1][0]["withParam"] == "{{steps.resolve.outputs.result}}"
    assert devops_cfg["roadmap"]["docs_audit"]["mode"] == "plan"
    assert devops_cfg["roadmap"]["pages_health"]["mode"] == "plan"
    assert pages_cw["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "roadmap-docs"
    assert audit_cw["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "roadmap-docs"

    expected = (
        "workflowtemplate-roadmap-docs.yaml",
        "cronworkflow-roadmap-pages-health.yaml",
        "cronworkflow-roadmap-docs-audit.yaml",
    )
    post_helm = {p.as_posix() for p in PRODUCT_POST_HELM_BY_STACK["devops"]}
    for name in expected:
        assert name in kustom["resources"]
        assert name in post_helm
