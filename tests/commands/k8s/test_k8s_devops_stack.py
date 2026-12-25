"""Tests for the Kubernetes devops stack lifecycle and inclusion in stack all."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner, Result

from devops_cli.commands.k8s import app
from devops_cli.commands.k8s.networking import VALID_STACKS, _resolve_stacks
from devops_cli.config import constants
from devops_cli.dry_run import set_dry_run
from tests.support.fakes.kubernetes import FakeCluster
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.k8s_commands import answer_helm_version, answer_no_pending_releases
from tests.support.paths import REPO_ROOT

runner = CliRunner()


# The GitHub App the Service acts as, in config.yaml (ADR 0059).
_GITHUB_APP = "  github_app:\n    app_id: 1001\n    installation_ids:\n      owner: 42\n    slug: devops-roadmap\n"

# `deploy-stack` renders ConfigMap `devops-cli-config` from the file `configmap.yaml` of the product
# base, so each fixture gives that file the template that the render reads.
_CONFIGMAP_TEMPLATE = (
    "apiVersion: v1\n"
    "kind: ConfigMap\n"
    "metadata:\n"
    "  name: devops-cli-config\n"
    "  namespace: devops\n"
    "data:\n"
    "  devops-cli.yaml: |\n"
    "    service: {}\n"
)


def _configure_service(path: Path) -> None:
    """Give the isolated config the Service repositories and the GitHub App that a render reads."""
    from devops_cli.config.settings import reset_settings_cache

    with path.open("a", encoding="utf-8") as config:
        config.write("service:\n  repos:\n    - owner/repo\n" + _GITHUB_APP)
    reset_settings_cache()


def _product_base(
    folder: Path,
    resources: Sequence[tuple[str, str]],
    *,
    order_first: Sequence[str] = (),
    api_version: str = "v1",
) -> Path:
    """Write at `folder` a fixture product base and return it: a `kustomization.yaml` that names the
    file `configmap.yaml` of the rendered ConfigMap and one file for each entry of `resources`,
    which gives a file name and a kind. Each object has the name of its file and the namespace
    `devops`. With `order_first`, the kustomization sorts the build by that kind order."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "configmap.yaml").write_text(_CONFIGMAP_TEMPLATE, encoding="utf-8")
    for name, kind in resources:
        document = {
            "apiVersion": api_version,
            "kind": kind,
            "metadata": {"name": Path(name).stem, "namespace": "devops"},
        }
        (folder / name).write_text(yaml.safe_dump(document), encoding="utf-8")
    kustomization: dict[str, Any] = {
        "resources": ["configmap.yaml", *(name for name, _kind in resources)]
    }
    if order_first:
        kustomization["sortOptions"] = {
            "order": "legacy",
            "legacySortOptions": {"orderFirst": list(order_first)},
        }
    (folder / "kustomization.yaml").write_text(yaml.safe_dump(kustomization), encoding="utf-8")
    return folder


def _kustomize(call: ProcessCall) -> ProcessAnswer:
    """Answer `kubectl kustomize <folder>` with the objects of the files that the kustomization of
    the folder names, in the order of its `sortOptions.legacySortOptions.orderFirst` and then of its
    `resources`. A resource that the folder does not hold, such as a remote base, fails the build,
    as Kustomize fails it."""
    folder = Path(call.argv[-1])
    document = yaml.safe_load((folder / "kustomization.yaml").read_text(encoding="utf-8")) or {}
    order = (document.get("sortOptions") or {}).get("legacySortOptions", {}).get("orderFirst", [])
    files = [folder / name for name in document.get("resources") or []]
    for path in files:
        if not path.is_file():
            return ProcessAnswer(
                returncode=1,
                stderr=(
                    f"error: accumulating resources from '{path.name}': security; file '{path}' "
                    "is not in or below the directory of the kustomization\n"
                ),
            )
    kinds = [yaml.safe_load(path.read_text(encoding="utf-8"))["kind"] for path in files]
    rank = {kind: position for position, kind in enumerate(order)}
    ordered = sorted(
        range(len(files)), key=lambda index: (rank.get(kinds[index], len(order)), index)
    )
    return ProcessAnswer(
        stdout="---\n".join(files[index].read_text(encoding="utf-8") for index in ordered)
    )


def _order_first(*kinds: str) -> tuple[str, ...]:
    """The kind order of a kustomization: the first kinds of Kustomize, then `kinds`. A custom
    `orderFirst` replaces the default kinds of Kustomize, so the block repeats them."""
    return ("ServiceAccount", "ConfigMap", "Service", *kinds, "Deployment", "CronJob")


def _details(output: str) -> dict[str, Any]:
    """The `details` of the result of a dry run."""
    details: dict[str, Any] = json.loads(output[output.index("{") :])["details"]
    return details


def _deploy_dry_run(tree: Path, product: Path) -> Result:
    """The dry run of `deploy-stack --stack devops` on the tree `tree` and the product base
    `product`."""
    return runner.invoke(
        app,
        [
            "deploy-stack",
            "--stack",
            "devops",
            "--k8s-dir",
            str(tree),
            "--product-dir",
            str(product),
            "--dry-run",
        ],
    )


def _teardown_dry_run(tree: Path, product: Path) -> Result:
    """The dry run of `teardown-stack --stack devops` on the tree `tree` and the product base
    `product`."""
    return runner.invoke(
        app,
        [
            "teardown-stack",
            "--stack",
            "devops",
            "--k8s-dir",
            str(tree),
            "--product-dir",
            str(product),
            "--dry-run",
        ],
    )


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


def test_a_dry_run_lists_the_object_of_a_file_that_only_the_kustomization_names(
    isolate_devops_cli_config: Path, process_fake: ProcessFake, env_tree: Path, tmp_path: Path
) -> None:
    """`deploy-stack` applies each object of the build of the product base, so a file that only its
    kustomization names gets to a cluster without Argo CD (#8452)."""
    _configure_service(isolate_devops_cli_config)
    product = _product_base(tmp_path / "product", [("configmap-extra.yaml", "ConfigMap")])
    process_fake.answer(("kubectl", "kustomize"), _kustomize)

    result = _deploy_dry_run(env_tree, product)

    assert (result.exit_code, _details(result.output)["product_base"]) == (
        0,
        {
            "before_helm": [
                "ConfigMap devops/devops-cli-config",
                "ConfigMap devops/configmap-extra",
            ],
            "after_helm": [],
        },
    )


def test_a_dry_run_applies_a_middleware_before_the_ingress_that_names_it(
    isolate_devops_cli_config: Path, process_fake: ProcessFake, env_tree: Path, tmp_path: Path
) -> None:
    """Traefik refuses an Ingress that names a Middleware that does not exist yet (#2476), so the
    plan applies the objects in the order of the build of the product base (#8452)."""
    _configure_service(isolate_devops_cli_config)
    product = _product_base(
        tmp_path / "product",
        [("ingress.yaml", "Ingress"), ("middleware.yaml", "Middleware")],
        order_first=_order_first("PriorityClass", "NetworkPolicy", "Middleware"),
    )
    process_fake.answer(("kubectl", "kustomize"), _kustomize)

    result = _deploy_dry_run(env_tree, product)
    before_helm = _details(result.output)["product_base"]["before_helm"]

    assert (result.exit_code, before_helm) == (
        0,
        [
            "ConfigMap devops/devops-cli-config",
            "Middleware devops/middleware",
            "Ingress devops/ingress",
        ],
    )


def test_a_dry_run_lists_a_workflow_template_after_the_helm_step(
    isolate_devops_cli_config: Path, process_fake: ProcessFake, env_tree: Path, tmp_path: Path
) -> None:
    """An object of a kind that a chart of the stack provides waits for the Helm step, and each
    other object goes before it (#8452)."""
    _configure_service(isolate_devops_cli_config)
    product = _product_base(
        tmp_path / "product",
        [
            ("workflowtemplate-test.yaml", "WorkflowTemplate"),
            ("cronworkflow-test.yaml", "CronWorkflow"),
        ],
    )
    process_fake.answer(("kubectl", "kustomize"), _kustomize)

    result = _deploy_dry_run(env_tree, product)

    assert (result.exit_code, _details(result.output)["product_base"]) == (
        0,
        {
            "before_helm": ["ConfigMap devops/devops-cli-config"],
            "after_helm": [
                "WorkflowTemplate devops/workflowtemplate-test",
                "CronWorkflow devops/cronworkflow-test",
            ],
        },
    )


def test_a_dry_run_lists_the_error_of_a_build_of_the_product_base_that_fails(
    isolate_devops_cli_config: Path, process_fake: ProcessFake, env_tree: Path, tmp_path: Path
) -> None:
    """A dry run sends no request, so a build of a product base that names a remote base fails: the
    dry run exits 0, lists no object and gives the error of kubectl as one line (#8452)."""
    _configure_service(isolate_devops_cli_config)
    product = _product_base(tmp_path / "product", [])
    (product / "kustomization.yaml").write_text(
        "resources:\n  - https://192.0.2.1/k8s/base\n", encoding="utf-8"
    )
    process_fake.answer(("kubectl", "kustomize"), _kustomize)

    result = _deploy_dry_run(env_tree, product)
    details = _details(result.output)
    failure = details["product_base_failure"]

    assert (
        result.exit_code,
        details["product_base"],
        failure.startswith("error: accumulating resources from 'base'"),
        "\n" in failure,
    ) == (0, {"before_helm": None, "after_helm": None}, True, False)


def test_only_the_dry_run_builds_the_product_base_with_no_route_to_a_host(
    isolate_devops_cli_config: Path,
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
) -> None:
    """The dry run builds the product base with the environment that sends each request of Go to a
    closed local port, and the real run builds it with the normal environment (#8452)."""
    _configure_service(isolate_devops_cli_config)
    product = _product_base(tmp_path / "product", [("configmap-extra.yaml", "ConfigMap")])
    process_fake.answer(("kubectl", "kustomize"), _kustomize)

    dry = _deploy_dry_run(env_tree, product)
    real = runner.invoke(
        app,
        [
            "teardown-stack",
            "--stack",
            "devops",
            "--k8s-dir",
            str(env_tree),
            "--product-dir",
            str(product),
        ],
    )
    builds = [
        call.env
        for call in process_fake.calls
        if call.argv[:2] == ("kubectl", "kustomize") and call.argv[-1] == str(product)
    ]

    assert (dry.exit_code, real.exit_code, builds) == (
        0,
        0,
        [dict(constants.CONST_K8S_KUSTOMIZE_OFFLINE_ENV), None],
    )


def test_a_product_base_with_no_kustomization_stops_the_command(
    isolate_devops_cli_config: Path, process_fake: ProcessFake, env_tree: Path, tmp_path: Path
) -> None:
    """A folder with loose manifests and no kustomization would apply the top-level files and skip
    each folder, so the command refuses it and names the folder, `--product-dir` and the file
    (#8452)."""
    _configure_service(isolate_devops_cli_config)
    folder = tmp_path / "loose-base"
    folder.mkdir()
    (folder / "configmap.yaml").write_text(_CONFIGMAP_TEMPLATE, encoding="utf-8")

    result = _deploy_dry_run(env_tree, folder)

    assert (
        result.exit_code,
        "loose-base" in result.output,
        "--product-dir" in result.output,
        "kustomization.yaml" in result.output,
    ) == (1, True, True, True)


def test_the_teardown_deletes_the_build_of_the_product_base_in_reverse(
    isolate_devops_cli_config: Path, process_fake: ProcessFake, env_tree: Path, tmp_path: Path
) -> None:
    """`teardown-stack` deletes the objects of the build of the product base in the reverse order of
    the applies of `deploy-stack`: the objects of a chart kind first, then the others, each part in
    reverse (#8452)."""
    _configure_service(isolate_devops_cli_config)
    product = _product_base(
        tmp_path / "product",
        [
            ("workflowtemplate-test.yaml", "WorkflowTemplate"),
            ("ingress.yaml", "Ingress"),
            ("middleware.yaml", "Middleware"),
        ],
        order_first=_order_first("PriorityClass", "NetworkPolicy", "Middleware"),
    )
    process_fake.answer(("kubectl", "kustomize"), _kustomize)

    deploy = _deploy_dry_run(env_tree, product)
    teardown = _teardown_dry_run(env_tree, product)

    assert (
        deploy.exit_code,
        teardown.exit_code,
        _details(teardown.output)["product_base_deletes"],
    ) == (
        0,
        0,
        [
            "WorkflowTemplate devops/workflowtemplate-test",
            "Ingress devops/ingress",
            "Middleware devops/middleware",
            "ConfigMap devops/devops-cli-config",
        ],
    )


def test_an_object_of_a_chart_kind_waits_for_the_helm_step(
    process_fake: ProcessFake, capsys: pytest.CaptureFixture[str]
) -> None:
    """`deploy-stack` applies an object of a chart kind after the Helm step, warns for each kind
    that the cluster does not serve, and applies the objects of the served kinds (#8452)."""
    from devops_cli.commands.k8s.stack_lifecycle import _apply_product_base_after_helm

    documents = (
        {
            "apiVersion": "argoproj.io/v1alpha1",
            "kind": "WorkflowTemplate",
            "metadata": {"name": "served", "namespace": "devops"},
        },
        {
            "apiVersion": "argoproj.io/v1alpha1",
            "kind": "CronWorkflow",
            "metadata": {"name": "unserved", "namespace": "devops"},
        },
    )
    process_fake.answer(
        lambda call: "api-resources" in call.argv,
        ProcessAnswer(
            stdout=(
                "NAME                SHORTNAMES   APIVERSION             NAMESPACED   KIND\n"
                "workflowtemplates                argoproj.io/v1alpha1   true         "
                "WorkflowTemplate\n"
            )
        ),
    )

    _apply_product_base_after_helm(documents, [], None)

    applies = [call for call in process_fake.calls if call.argv[:2] == ("kubectl", "apply")]
    applied = applies[0].stdin or ""
    assert (len(applies), "kind: WorkflowTemplate" in applied, "CronWorkflow" in applied) == (
        1,
        True,
        False,
    )
    assert "CronWorkflow" in capsys.readouterr().out


def test_the_module_holds_no_list_of_the_files_of_the_product_base() -> None:
    """The kustomization of `k8s/devops` is the one copy of the set of files of the product base, so
    a new file of the base needs no line of the module (#8452)."""
    from devops_cli.commands.k8s import stack_lifecycle

    assert [name for name in dir(stack_lifecycle) if name.startswith("PRODUCT_")] == [
        "PRODUCT_BASE_POST_HELM_KINDS",
        "PRODUCT_BASE_STACKS",
        "PRODUCT_OPTION",
    ]


def test_deploy_stack_devops_dry_run(
    isolate_devops_cli_config: Path, process_fake: ProcessFake, env_tree: Path
) -> None:
    """Verify deploy-stack --stack devops includes devops manifests in dry-run output."""
    _configure_service(isolate_devops_cli_config)
    set_dry_run(True)
    try:
        result = runner.invoke(
            app, ["deploy-stack", "--stack", "devops", "--k8s-dir", str(env_tree)]
        )
        details = _details(result.output)
        assert (result.exit_code, details["product_dir"].endswith("k8s/devops")) == (0, True)
        assert sorted(details["product_base"]) == ["after_helm", "before_helm"]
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
    from devops_cli.commands.k8s.stack_lifecycle import _apply_single_manifest, _StepFailures

    manifest = tmp_path / "test-ingress.yaml"
    manifest.write_text("host: hooks.${DOMAIN}\npath: /test\n", encoding="utf-8")

    _apply_single_manifest(
        str(manifest), ["--context", "test-ctx"], domain="example.com", failures=_StepFailures()
    )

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
        ["roadmap", "split", "--limit", "2", "--skip-if-paused"],
        {
            ("devops-jobs-llm-key", "api-key"),
            ("devops-cli", "DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY"),
            ("devops-cli", "VALKEY_SWEEP_PASSWORD"),
            ("valkey-roadmap-auth", "sweep"),
        },
        {
            "app.kubernetes.io/name": "devops-cli-job",
            "app.kubernetes.io/component": "roadmap-split",
            "app.kubernetes.io/part-of": "devops-cli-stack",
            "app.kubernetes.io/managed-by": "roadmap-service",
            "valkey-client": "true",
        },
    )
    assert (
        spec["templates"][0]["metadata"]["labels"]["valkey-client"],
        [env for env in container["env"] if env["name"] == "DEVOPS_CLI_ROADMAP_STATE_USER"],
    ) == ("true", [{"name": "DEVOPS_CLI_ROADMAP_STATE_USER", "value": "sweep"}])
    assert (
        cron["kind"],
        cron["metadata"]["name"],
        cron["spec"]["schedules"],
        cron["spec"]["timezone"],
        cron["spec"]["concurrencyPolicy"],
        cron["spec"]["workflowSpec"]["workflowTemplateRef"]["name"],
    ) == ("CronWorkflow", "roadmap-split", ["30 */6 * * *"], "UTC", "Forbid", "roadmap-split")
    configmap = yaml.safe_load((devops_dir / "configmap.yaml").read_text(encoding="utf-8"))
    settings_yaml = yaml.safe_load(configmap["data"]["devops-cli.yaml"])
    assert settings_yaml["roadmap"]["split"]["mode"] == "on"


def test_roadmap_docs_manifests_and_configmap_modes() -> None:
    """`roadmap-docs` WorkflowTemplate, two CronWorkflows, and configmap mode rows follow #5159."""
    import yaml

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

    sandbox_cm = yaml.safe_load((k8s_dir / "configmap-sandbox.yaml").read_text("utf-8"))
    sandbox_cfg = yaml.safe_load(sandbox_cm["data"]["devops-cli.yaml"])

    assert wt["spec"]["activeDeadlineSeconds"] == 7200
    steps = wt["spec"]["templates"][0]["steps"]
    assert steps[0][0]["template"] == "resolve-repos"
    assert steps[1][0]["withParam"] == "{{steps.resolve.outputs.result}}"
    assert devops_cfg["roadmap"]["docs_audit"]["mode"] == "on"
    assert devops_cfg["roadmap"]["pages_health"]["mode"] == "on"
    assert sandbox_cfg["roadmap"]["docs_audit"]["mode"] == "on"
    assert sandbox_cfg["roadmap"]["pages_health"]["mode"] == "on"
    assert pages_cw["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "roadmap-docs"
    assert audit_cw["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "roadmap-docs"

    for name in (
        "workflowtemplate-roadmap-docs.yaml",
        "cronworkflow-roadmap-pages-health.yaml",
        "cronworkflow-roadmap-docs-audit.yaml",
    ):
        assert name in kustom["resources"]


def test_outcome_fit_manifests_and_kustomization() -> None:
    """`outcome-fit` CronWorkflow, WorkflowTemplate, and NetworkPolicy follow #9117."""
    import yaml

    from tests.support.paths import REPO_ROOT

    k8s_dir = REPO_ROOT / "k8s" / "devops"
    cw = yaml.safe_load((k8s_dir / "cronworkflow-outcome-fit.yaml").read_text("utf-8"))
    wt = yaml.safe_load((k8s_dir / "workflowtemplate-outcome-fit.yaml").read_text("utf-8"))
    np = yaml.safe_load((k8s_dir / "networkpolicy-outcome-fit.yaml").read_text("utf-8"))
    kustom = yaml.safe_load((k8s_dir / "kustomization.yaml").read_text("utf-8"))

    assert cw["spec"]["schedules"] == ["30 6 * * 1"]
    assert cw["spec"]["concurrencyPolicy"] == "Forbid"
    assert cw["spec"]["workflowSpec"]["workflowTemplateRef"]["name"] == "outcome-fit"
    container = wt["spec"]["templates"][0]["container"]
    assert container["args"] == [
        "roadmap",
        "step",
        "outcome-fit",
        "--all",
        "--confirm",
        "--skip-if-paused",
    ]
    assert np["spec"]["podSelector"]["matchLabels"]["app.kubernetes.io/component"] == "outcome-fit"
    for name in (
        "networkpolicy-outcome-fit.yaml",
        "workflowtemplate-outcome-fit.yaml",
        "cronworkflow-outcome-fit.yaml",
    ):
        assert name in kustom["resources"]


_REFUSED = "refused: [/spec/ports] is not valid"


def _fail_when_captured(error: str = _REFUSED) -> Callable[[ProcessCall], ProcessAnswer]:
    """Fail when the caller captures the result, as the process fake gives also to a call that does
    not capture the result."""
    return lambda call: (
        ProcessAnswer(returncode=1, stderr=error) if call.capture_output else ProcessAnswer()
    )


def _deploy(tree: Path, stack: str, *extra: str) -> Result:
    return runner.invoke(
        app,
        [
            "deploy-stack",
            "--stack",
            stack,
            "--k8s-dir",
            str(tree),
            "--no-push-secrets",
            "--no-wait",
            *extra,
        ],
    )


def _teardown(tree: Path, stack: str, *extra: str) -> Result:
    return runner.invoke(
        app,
        ["teardown-stack", "--stack", stack, "--k8s-dir", str(tree), *extra],
    )


@pytest.mark.parametrize(
    "rendered",
    [False, True],
    ids=["A manifest file is refused", "A rendered manifest file is refused"],
)
def test_deploy_stack_names_a_failed_manifest_apply_and_goes_on(
    rendered: bool,
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
) -> None:
    answer_helm_version(process_fake)
    answer_no_pending_releases(process_fake)
    networkpolicy = env_tree / "llm" / "networkpolicy.yaml"
    content = "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: refused-manifest\n" + (
        "  annotations:\n    host: ${DOMAIN}\n" if rendered else ""
    )
    networkpolicy.write_text(content, encoding="utf-8")

    def is_failed_apply(call: ProcessCall) -> bool:
        if call.argv[:2] != ("kubectl", "apply"):
            return False
        if str(networkpolicy) in call.argv:
            return True
        return call.argv[:4] == ("kubectl", "apply", "-f", "-") and "refused-manifest" in (
            call.stdin or ""
        )

    process_fake.answer(is_failed_apply, _fail_when_captured())
    result = _deploy(env_tree, "llm", *(["--domain", "example.com"] if rendered else []))
    calls = [call.argv for call in process_fake.calls]

    assert result.exit_code == 1
    assert f"Failed to apply manifest networkpolicy.yaml: {_REFUSED}" in result.output
    assert result.output.count("Failed to apply manifest") == 1
    assert any(
        argv[:2] == ("kubectl", "apply") and any(a.endswith("valkey-devops.yaml") for a in argv)
        for argv in calls
    )
    assert any(argv[:3] == ("helm", "upgrade", "--install") for argv in calls)
    assert "Kubernetes stack (llm) deployed." not in result.output


def test_deploy_stack_names_a_failed_helm_repository_and_goes_on(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
) -> None:
    answer_helm_version(process_fake)
    answer_no_pending_releases(process_fake)
    error = "Error: repository name (qdrant) already exists, please specify a different name"
    process_fake.answer(("helm", "repo", "add", "qdrant"), _fail_when_captured(error))
    result = _deploy(env_tree, "llm")
    calls = [call.argv for call in process_fake.calls]

    assert result.exit_code == 1
    assert f"Failed to add Helm repository qdrant: {error}" in result.output
    assert ("helm", "repo", "update") in calls
    assert any(
        argv[:3] == ("helm", "upgrade", "--install") and "open-webui" in argv for argv in calls
    )
    assert "Kubernetes stack (llm) deployed." not in result.output


def test_deploy_stack_names_a_failed_helm_install_and_goes_on(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
) -> None:
    answer_helm_version(process_fake)
    answer_no_pending_releases(process_fake)
    process_fake.answer(
        lambda call: (
            call.argv[:3] == ("helm", "upgrade", "--install") and "open-webui" in call.argv
        ),
        _fail_when_captured(),
    )
    result = _deploy(env_tree, "llm")
    calls = [call.argv for call in process_fake.calls]

    assert result.exit_code == 1
    assert f"Failed to install open-webui: {_REFUSED}" in result.output
    assert "open-webui installed" not in result.output
    assert any(argv[:3] == ("helm", "upgrade", "--install") and "qdrant" in argv for argv in calls)
    assert any(argv[:6] == ("kubectl", "get", "pods", "-n", "llm", "-l") for argv in calls)
    assert "Kubernetes stack (llm) deployed." not in result.output


def test_a_step_that_stops_the_deploy_keeps_the_failures_before_it_on_the_output(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
) -> None:
    answer_helm_version(process_fake)
    answer_no_pending_releases(process_fake)
    process_fake.answer(
        lambda call: (
            call.argv[:3] == ("helm", "upgrade", "--install") and "mattermost-operator" in call.argv
        ),
        _fail_when_captured("chart pull refused"),
    )
    process_fake.answer(
        lambda call: (
            call.argv[:3] == ("kubectl", "apply", "-k")
            and call.argv[3] == str(env_tree / "mattermost")
        ),
        ProcessAnswer(returncode=1, stderr="refused"),
    )
    result = _deploy(env_tree, "chat")

    assert result.exit_code == 1
    assert "Failed to install mattermost-operator: chart pull refused" in result.output


def _root_kustomization(tree: Path, names: Sequence[str]) -> None:
    """Write into `tree` a root kustomization with one Namespace file for each name."""
    resources = []
    for name in names:
        file = f"{name}.yaml"
        document = {
            "apiVersion": "v1",
            "kind": "Namespace",
            "metadata": {"name": name},
        }
        (tree / file).write_text(yaml.safe_dump(document), encoding="utf-8")
        resources.append(file)
    (tree / "kustomization.yaml").write_text(
        yaml.safe_dump({"resources": resources}), encoding="utf-8"
    )


def _teardown_failed_manifest_delete(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
    isolate: Path,
) -> None:
    path = env_tree / "ingress" / "open-webui-origins.yaml"
    process_fake.answer(lambda call: str(path) in call.argv, _fail_when_captured())
    result = _teardown(env_tree, "llm")
    calls = [call.argv for call in process_fake.calls]

    assert result.exit_code == 1
    assert f"Failed to delete manifest open-webui-origins.yaml: {_REFUSED}" in result.output
    assert any(str(env_tree / "llm" / "networkpolicy.yaml") in argv for argv in calls)
    assert "Kubernetes stack (llm) torn down." not in result.output


def _teardown_failed_configmap_delete(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
    isolate: Path,
) -> None:
    _configure_service(isolate)
    product = _product_base(tmp_path / "product", [])
    process_fake.answer(("kubectl", "kustomize"), _kustomize)
    process_fake.answer(
        lambda call: call.argv[:4] == ("kubectl", "delete", "configmap", "devops-cli-config"),
        _fail_when_captured("denied"),
    )
    result = _teardown(env_tree, "devops", "--product-dir", str(product))
    calls = [call.argv for call in process_fake.calls]

    assert result.exit_code == 1
    assert "Failed to delete ConfigMap devops/devops-cli-config: denied" in result.output
    assert any(
        argv[:7]
        == (
            "kubectl",
            "delete",
            "configmap",
            "devops-cli-config-sandbox",
            "-n",
            "devops",
            "--ignore-not-found",
        )
        for argv in calls
    )
    assert "Kubernetes stack (devops) torn down." not in result.output


# The errors of `helm uninstall qdrant` (Helm v4.3.3) for a refused read of the release and for a
# release that is not on the cluster. Helm ends with status 0 for both with `--ignore-not-found`.
_RELEASE_READ_REFUSED = (
    "Error: uninstall: Release not loaded: qdrant: query: failed to query with labels: "
    "secrets is forbidden"
)
_RELEASE_ABSENT = "Error: uninstall: Release not loaded: {name}: release: not found\n"


def _teardown_failed_uninstall(error: str | None) -> Callable[..., None]:
    def run(
        cluster: FakeCluster,
        process_fake: ProcessFake,
        env_tree: Path,
        tmp_path: Path,
        isolate: Path,
    ) -> None:
        process_fake.answer(
            lambda call: call.argv[:3] == ("helm", "uninstall", "qdrant"),
            _fail_when_captured(error or ""),
        )
        result = _teardown(env_tree, "llm")
        calls = [call.argv for call in process_fake.calls]
        detail = error or "exit code 1"

        assert result.exit_code == 1
        assert f"Failed to uninstall qdrant: {detail}" in result.output
        assert any(argv[:3] == ("helm", "uninstall", "open-webui") for argv in calls)
        assert "Kubernetes stack (llm) torn down." not in result.output

    return run


def _teardown_failed_namespace_delete(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
    isolate: Path,
) -> None:
    process_fake.answer(
        lambda call: call.argv[:4] == ("kubectl", "delete", "namespace", "argocd"),
        _fail_when_captured("denied"),
    )
    result = _teardown(env_tree, "infra")
    calls = [call.argv for call in process_fake.calls]

    assert result.exit_code == 1
    assert "Failed to delete namespace argocd: denied" in result.output
    assert any(argv[:4] == ("kubectl", "delete", "namespace", "otel") for argv in calls)
    assert "Kubernetes stack (infra) torn down." not in result.output


def _teardown_failed_root_render(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
    isolate: Path,
) -> None:
    _configure_service(isolate)
    product = _product_base(tmp_path / "product", [])
    process_fake.answer(("kubectl", "kustomize"), _kustomize)
    process_fake.answer(
        lambda call: call.argv[:2] == ("kubectl", "kustomize") and call.argv[-1] == str(env_tree),
        _fail_when_captured("render refused"),
    )
    result = _teardown(env_tree, "all", "--product-dir", str(product))

    assert result.exit_code == 1
    assert "Failed to delete the root kustomization: " in result.output
    assert "render refused" in result.output
    assert "Kubernetes stack (all) torn down." not in result.output


def _teardown_failed_root_delete(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
    isolate: Path,
) -> None:
    _configure_service(isolate)
    product = _product_base(tmp_path / "product", [])
    _root_kustomization(env_tree, ["devops"])
    process_fake.answer(("kubectl", "kustomize"), _kustomize)
    process_fake.answer(
        lambda call: (
            call.argv[:5] == ("kubectl", "delete", "-f", "-", "--ignore-not-found")
            and "kind: Namespace" in (call.stdin or "")
        ),
        _fail_when_captured("delete refused"),
    )
    result = _teardown(env_tree, "all", "--product-dir", str(product))

    assert result.exit_code == 1
    assert "Failed to delete the root kustomization: delete refused" in result.output
    assert "Kubernetes stack (all) torn down." not in result.output


_TEARDOWN_FAILURE_CASES: dict[str, Callable[..., None]] = {
    "A manifest delete is refused": _teardown_failed_manifest_delete,
    "A ConfigMap delete is refused": _teardown_failed_configmap_delete,
    "A Helm uninstall fails with an error text": _teardown_failed_uninstall("denied"),
    "A Helm uninstall fails with no text": _teardown_failed_uninstall(None),
    "The read of a Helm release is refused": _teardown_failed_uninstall(_RELEASE_READ_REFUSED),
    "A namespace delete is refused": _teardown_failed_namespace_delete,
    "The render of the root kustomization fails": _teardown_failed_root_render,
    "The delete of the root kustomization fails": _teardown_failed_root_delete,
}


@pytest.mark.parametrize("case", list(_TEARDOWN_FAILURE_CASES))
def test_teardown_stack_names_a_failed_step_and_goes_on(
    case: str,
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
    isolate_devops_cli_config: Path,
) -> None:
    assert case in _TEARDOWN_FAILURE_CASES
    _TEARDOWN_FAILURE_CASES[case](
        cluster, process_fake, env_tree, tmp_path, isolate_devops_cli_config
    )


def test_teardown_stack_exits_one_after_a_failed_delete_of_a_build(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
    isolate_devops_cli_config: Path,
) -> None:
    _configure_service(isolate_devops_cli_config)
    product = _product_base(tmp_path / "product", [])
    process_fake.answer(("kubectl", "kustomize"), ProcessAnswer(stdout=_CONFIGMAP_TEMPLATE))
    process_fake.answer(
        lambda call: call.argv[:5] == ("kubectl", "delete", "-f", "-", "--ignore-not-found"),
        _fail_when_captured("denied"),
    )
    result = _teardown(env_tree, "devops", "--product-dir", str(product))

    assert result.exit_code == 1
    build = f"{env_tree.name}/sources/agents"
    assert f"Failed to delete the build of Application agents ({build}): denied" in result.output
    assert "Failed to delete the product base: denied" in result.output
    assert "Kubernetes stack (devops) torn down." not in result.output


def test_teardown_stack_of_a_stack_that_is_gone_exits_zero(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
) -> None:
    def delete(call: ProcessCall) -> ProcessAnswer:
        if "--ignore-not-found" in call.argv:
            return ProcessAnswer()
        return ProcessAnswer(returncode=1, stderr="Error: not found")

    def uninstall(call: ProcessCall) -> ProcessAnswer:
        if "--ignore-not-found" in call.argv:
            return ProcessAnswer(stdout=f'release "{call.argv[2]}" uninstalled')
        return ProcessAnswer(returncode=1, stderr=_RELEASE_ABSENT.format(name=call.argv[2]))

    process_fake.answer(("helm", "uninstall"), uninstall)
    process_fake.answer("kubectl", delete)
    process_fake.answer(("kubectl", "kustomize"), ProcessAnswer())
    result = _teardown(env_tree, "logging")
    uninstalls = [
        call.argv for call in process_fake.calls if call.argv[:2] == ("helm", "uninstall")
    ]

    assert result.exit_code == 0
    assert "Failed to " not in result.output
    assert "Kubernetes stack (logging) torn down." in result.output
    assert uninstalls
    assert not any("--ignore-not-found" in argv for argv in uninstalls)


def test_teardown_stack_all_leaves_the_namespaces_that_the_api_server_keeps(
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
    isolate_devops_cli_config: Path,
) -> None:
    _configure_service(isolate_devops_cli_config)
    product = _product_base(tmp_path / "product", [])
    _root_kustomization(env_tree, ["devops", "default", "kube-system", "kube-public"])
    process_fake.answer(("kubectl", "kustomize"), _kustomize)
    result = _teardown(env_tree, "all", "--product-dir", str(product))
    deletes = [
        call.stdin or ""
        for call in process_fake.calls
        if call.argv[:5] == ("kubectl", "delete", "-f", "-", "--ignore-not-found")
    ]
    root_payload = next(payload for payload in deletes if "kind: Namespace" in payload)
    names = [doc["metadata"]["name"] for doc in yaml.safe_load_all(root_payload)]

    assert result.exit_code == 0
    assert names == ["devops"]
    assert "Kubernetes stack (all) torn down." in result.output


@pytest.mark.parametrize(
    "scenario",
    ["The teardown of a cluster without the chart of the kind", "Another API group is down"],
)
def test_teardown_stack_deletes_only_the_chart_kinds_that_the_cluster_serves(
    scenario: str,
    cluster: FakeCluster,
    process_fake: ProcessFake,
    env_tree: Path,
    tmp_path: Path,
    isolate_devops_cli_config: Path,
) -> None:
    _configure_service(isolate_devops_cli_config)
    product = _product_base(
        tmp_path / "product",
        [("cronworkflow-test.yaml", "CronWorkflow"), ("configmap-test.yaml", "ConfigMap")],
        api_version="argoproj.io/v1alpha1",
    )
    process_fake.answer(("kubectl", "kustomize"), _kustomize)
    if scenario == "Another API group is down":
        process_fake.answer(
            "kubectl api-resources",
            ProcessAnswer(
                returncode=1,
                stdout=(
                    "NAME             SHORTNAMES   APIVERSION               NAMESPACED   KIND\n"
                    "cronworkflows                 argoproj.io/v1alpha1     true         "
                    "CronWorkflow\n"
                ),
            ),
        )
    result = _teardown(env_tree, "devops", "--product-dir", str(product))
    deleted = "\n".join(
        call.stdin or ""
        for call in process_fake.calls
        if call.argv[:5] == ("kubectl", "delete", "-f", "-", "--ignore-not-found")
    )

    assert result.exit_code == 0
    assert "Kubernetes stack (devops) torn down." in result.output
    assert "kind: ConfigMap" in deleted
    assert ("kind: CronWorkflow" in deleted) == (scenario == "Another API group is down")
    warning = "the cluster does not serve kind 'CronWorkflow' (argoproj.io/v1alpha1)"
    assert (warning in result.output) == (scenario != "Another API group is down")
