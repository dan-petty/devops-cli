"""Tests for Kubernetes devops ConfigMap rendering and dynamic synchronization."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from ruamel.yaml import YAML

from devops_cli.config.settings import (
    GitHubAppConfig,
    InfraConfig,
    InfraRepoConfig,
    ServiceConfig,
    Settings,
)
from devops_cli.exceptions.k8s import KubernetesContextError
from devops_cli.infra.access import AgentAccess
from devops_cli.k8s.configmap import (
    build_devops_configmap_change,
    build_devops_configmap_history_manifest,
    build_devops_configmap_history_patch,
    changed_configmap_settings,
    configmap_data_sha256,
    emit_devops_configmap_changed_log,
    read_devops_configmap_template_commit,
    render_active_devops_configmap,
    render_devops_configmap_content,
)
from devops_cli.telemetry.logging_bridge import OTelLoggingHandler
from tests.support.credential_keys import credential_key_paths
from tests.support.fakes.process import ProcessAnswer, ProcessFake

SAMPLE_TEMPLATE = """apiVersion: v1
kind: ConfigMap
metadata:
  name: devops-cli-config
  namespace: devops
data:
  devops-cli.yaml: |
    ai:
      provider: gateway
      gateway_url: http://llm-gateway.llm.svc.cluster.local:4000/v1
      allow_private_network: true
      model: devops-background
      tasks:
        analysis:
          model: devops-background
          context_window: 65536
        chat:
          model: devops-background
        embedding:
          model: bge-m3:latest
    telemetry:
      enabled: true
      endpoint: http://otel-collector-opentelemetry-collector.otel.svc.cluster.local:4318
    service:
      repos:
        - owner/repo
      github_app:
        app_id: 1
        installation_ids:
          owner: 1
        slug: devops-roadmap
"""

APP = GitHubAppConfig(
    app_id=1001,
    installation_ids={
        "example-org": 42,
        "example": 42,
        "owner": 42,
        "active": 42,
        "private-org": 42,
    },
    slug="devops-roadmap",
)


def test_render_devops_configmap_substitutes_repos_and_the_github_app() -> None:
    """The rendered config names the repositories and the App, and keeps the template's rest."""
    rendered = render_devops_configmap_content(
        SAMPLE_TEMPLATE,
        repos=["example-org/repo-one", "example-org/repo-two"],
        github_app=APP,
    )
    doc = yaml.safe_load(rendered)
    inner = yaml.safe_load(doc["data"]["devops-cli.yaml"])
    settings = Settings.model_validate(inner)

    assert (
        settings.service.repos,
        settings.service.github_app,
        settings.ai.provider,
        settings.telemetry.enabled,
        doc["metadata"]["name"],
    ) == (
        ["example-org/repo-one", "example-org/repo-two"],
        APP,
        "gateway",
        True,
        "devops-cli-config",
    )


def test_a_bare_off_in_the_template_renders_a_config_whose_yaml_1_2_read_is_off() -> None:
    """The template holds `mode: off` with no quotes. The render reads the config as YAML 1.2, as
    the Service loads it, so the mode is the string `off` (#4481)."""
    template = SAMPLE_TEMPLATE + "    roadmap:\n      open:\n        mode: off\n"

    rendered = render_devops_configmap_content(template, repos=["owner/repo"], github_app=APP)

    config = yaml.safe_load(rendered)["data"]["devops-cli.yaml"]
    assert YAML(typ="safe", pure=True).load(config)["roadmap"]["open"]["mode"] == "off"


@pytest.mark.parametrize(
    ("repos", "github_app"),
    [([], APP), (["owner/repo"], GitHubAppConfig(app_id=1001, installation_ids={"owner": 42}))],
)
def test_the_config_map_needs_a_repository_and_the_github_app(
    repos: list[str], github_app: GitHubAppConfig
) -> None:
    """No placeholder stands in for a value the service needs."""
    with pytest.raises(KubernetesContextError, match="at least one repository and the GitHub App"):
        render_devops_configmap_content(SAMPLE_TEMPLATE, repos=repos, github_app=github_app)


def test_render_devops_configmap_invalid_template_raises() -> None:
    """Verify KubernetesContextError is raised if service block is missing."""
    with pytest.raises(KubernetesContextError, match="standard service configuration block"):
        render_devops_configmap_content(
            "apiVersion: v1\nkind: ConfigMap\n", repos=["owner/repo"], github_app=APP
        )


def test_a_template_with_a_key_that_no_setting_declares_is_refused_naming_the_key() -> None:
    """The settings models ignore an unknown key, so the render refuses a template key that no
    model declares, such as a key that a change removed from the settings (#4093, #6082)."""
    template = SAMPLE_TEMPLATE.replace(
        "    telemetry:\n", "    telemetry:\n      not_a_setting: 1\n"
    ).replace("    ai:\n", "    not_a_section: {}\n    ai:\n")

    with pytest.raises(KubernetesContextError) as raised:
        render_devops_configmap_content(template, repos=["example/repo"], github_app=APP)

    assert (
        "not_a_section" in str(raised.value),
        "telemetry.not_a_setting" in str(raised.value),
    ) == (
        True,
        True,
    )


def test_render_devops_configmap_with_poll() -> None:
    """Verify render_devops_configmap_content formats poll_interval_seconds."""
    rendered = render_devops_configmap_content(
        SAMPLE_TEMPLATE,
        repos=["example/repo"],
        github_app=APP,
        poll_interval_seconds=180,
    )
    doc = yaml.safe_load(rendered)
    inner = yaml.safe_load(doc["data"]["devops-cli.yaml"])
    settings = Settings.model_validate(inner)

    assert settings.service.poll_interval_seconds == 180


def test_render_active_devops_configmap_produces_valid_yaml(tmp_path: Path) -> None:
    """Verify render_active_devops_configmap renders content in memory without modifying files."""
    devops_dir = tmp_path / "devops"
    devops_dir.mkdir(parents=True)
    template_path = devops_dir / "configmap.yaml"
    template_path.write_text(SAMPLE_TEMPLATE, encoding="utf-8")

    settings = Settings(
        service=ServiceConfig(
            repos=["active/repo"],
            github_app=APP,
            poll_interval_seconds=150,
        )
    )

    rendered = render_active_devops_configmap(devops_dir, settings=settings)
    inner = yaml.safe_load(yaml.safe_load(rendered)["data"]["devops-cli.yaml"])

    assert (inner["service"], template_path.read_text(encoding="utf-8") == SAMPLE_TEMPLATE) == (
        {
            "repos": ["active/repo"],
            "github_app": APP.model_dump(mode="json", exclude={"token_repository", "drift_check"}),
            "poll_interval_seconds": 150,
        },
        True,
    )


def _rendered_service(tmp_path: Path, service: ServiceConfig) -> dict[str, object]:
    """The `service` section of the ConfigMap that the active settings render."""
    devops_dir = tmp_path / "devops"
    devops_dir.mkdir(parents=True)
    (devops_dir / "configmap.yaml").write_text(SAMPLE_TEMPLATE, encoding="utf-8")
    rendered = render_active_devops_configmap(devops_dir, settings=Settings(service=service))
    inner = yaml.safe_load(yaml.safe_load(rendered)["data"]["devops-cli.yaml"])
    section: dict[str, object] = inner["service"]
    return section


def test_a_deploy_renders_the_hourly_budget_that_the_active_settings_set(tmp_path: Path) -> None:
    """The owner raised the budget to 2000 by hand; a deploy must keep it (#2755)."""
    service = _rendered_service(
        tmp_path,
        ServiceConfig(repos=["active/repo"], github_app=APP, github_requests_per_hour=2000),
    )

    assert service["github_requests_per_hour"] == 2000


def test_a_deploy_renders_a_budget_that_equals_the_default_when_a_source_sets_it(
    tmp_path: Path,
) -> None:
    """A set value is rendered, so a later change of the default does not move the Service."""
    service = _rendered_service(
        tmp_path,
        ServiceConfig(repos=["active/repo"], github_app=APP, github_requests_per_hour=500),
    )

    assert service["github_requests_per_hour"] == 500


def test_a_deploy_renders_no_hourly_budget_when_the_active_settings_keep_the_default(
    tmp_path: Path,
) -> None:
    service = _rendered_service(tmp_path, ServiceConfig(repos=["active/repo"], github_app=APP))

    assert "github_requests_per_hour" not in service


def test_render_devops_configmap_with_an_hourly_budget() -> None:
    rendered = render_devops_configmap_content(
        SAMPLE_TEMPLATE,
        repos=["example/repo"],
        github_app=APP,
        github_requests_per_hour=2000,
    )
    inner = yaml.safe_load(yaml.safe_load(rendered)["data"]["devops-cli.yaml"])

    assert Settings.model_validate(inner).service.github_requests_per_hour == 2000


def test_a_token_repository_of_the_active_config_is_not_rendered_into_the_service_section(
    tmp_path: Path,
) -> None:
    """The Service mints tokens for every repository in `service.repos`: only the Job that the
    Service makes names one repository, through its own environment (#2667)."""
    devops_dir = tmp_path / "devops"
    devops_dir.mkdir(parents=True)
    (devops_dir / "configmap.yaml").write_text(SAMPLE_TEMPLATE, encoding="utf-8")
    scoped = APP.model_copy(update={"token_repository": "active/repo"})
    settings = Settings(service=ServiceConfig(repos=["active/repo"], github_app=scoped))

    rendered = render_active_devops_configmap(devops_dir, settings=settings)
    inner = yaml.safe_load(yaml.safe_load(rendered)["data"]["devops-cli.yaml"])

    assert inner["service"]["github_app"] == APP.model_dump(
        mode="json", exclude={"token_repository", "drift_check"}
    )


def test_render_active_devops_configmap_missing_template_raises(tmp_path: Path) -> None:
    """Verify render_active_devops_configmap raises FileNotFoundError when template is missing."""
    with pytest.raises(FileNotFoundError, match=r"Ensure k8s/devops/configmap\.yaml exists"):
        render_active_devops_configmap(tmp_path)


def _template_dir(tmp_path: Path) -> Path:
    devops_dir = tmp_path / "devops"
    devops_dir.mkdir(parents=True)
    (devops_dir / "configmap.yaml").write_text(SAMPLE_TEMPLATE, encoding="utf-8")
    return devops_dir


def _settings(repos: list[str], github_app: GitHubAppConfig) -> Settings:
    return Settings(service=ServiceConfig(repos=repos, github_app=github_app))


def test_the_active_config_map_without_repositories_is_refused_naming_the_setting(
    tmp_path: Path,
) -> None:
    """A deploy never ships the template's placeholder repository."""
    with pytest.raises(KubernetesContextError, match=r"service\.repos"):
        render_active_devops_configmap(_template_dir(tmp_path), settings=_settings([], APP))


def test_the_active_config_map_without_the_github_app_is_refused_naming_each_setting(
    tmp_path: Path,
) -> None:
    """A deploy never ships the template's placeholder App."""
    with pytest.raises(KubernetesContextError) as raised:
        render_active_devops_configmap(
            _template_dir(tmp_path),
            settings=_settings(["owner/repo"], GitHubAppConfig(slug="devops-roadmap")),
        )
    assert raised.value.message == (
        "The roadmap service acts as a GitHub App, so set 'service.github_app.app_id', "
        "'service.github_app.installation_ids' in config.yaml."
    )


_SANDBOX_TEMPLATE = (
    SAMPLE_TEMPLATE.replace(
        "    ai:\n",
        "    github_token: example-value\n"
        "    ai:\n"
        "      api_key: example-value\n"
        "      db_password: example-value\n",
    )
    # The sandbox ConfigMap holds the one data key that the planner run Job mounts.
    + "  other.yaml: |\n    value: 1\n"
)

_COUNT_TEMPLATE = SAMPLE_TEMPLATE.replace(
    "    telemetry:\n",
    "    roadmap:\n"
    "      stage:\n"
    "        limit: 3\n"
    "      review:\n"
    "        token_budget: 16000000\n"
    "    telemetry:\n",
)


def _sandbox_manifest(
    tmp_path: Path,
    template: str,
    render: Callable[[Path, Settings | None], str],
) -> dict[str, Any]:
    """The sandbox ConfigMap that `render` gives for the active settings and `template`."""
    devops_dir = tmp_path / "devops"
    devops_dir.mkdir(parents=True)
    (devops_dir / "configmap.yaml").write_text(template, encoding="utf-8")
    settings = Settings(service=ServiceConfig(repos=["active/repo"], github_app=APP))
    manifest: dict[str, Any] = yaml.safe_load(render(devops_dir, settings))
    return manifest


def test_the_sandbox_config_map_drops_every_credential_key_and_keeps_its_name(
    tmp_path: Path,
) -> None:
    """The rendered sandbox ConfigMap holds no credential-named key at any depth, keeps every
    other key with its value, and keeps the name and the one data key that the planner run Job
    mounts (#4147)."""
    from devops_cli.config.constants import CONST_K8S_DEVOPS_SANDBOX_CONFIGMAP
    from devops_cli.k8s.configmap import render_active_devops_sandbox_configmap

    hand_built = {
        "github_token": "example-value",
        "repository": "example/repo",
        "ai": {"api_key": "example-value", "provider": "gateway"},
    }

    manifest = _sandbox_manifest(
        tmp_path, _SANDBOX_TEMPLATE, render_active_devops_sandbox_configmap
    )
    inner = yaml.safe_load(manifest["data"]["devops-cli.yaml"])

    assert (
        credential_key_paths(hand_built),
        credential_key_paths(inner),
        manifest["metadata"]["name"],
        list(manifest["data"]),
        inner["ai"]["provider"],
        inner["service"]["repos"],
    ) == (
        ["github_token", "ai.api_key"],
        [],
        CONST_K8S_DEVOPS_SANDBOX_CONFIGMAP,
        ["devops-cli.yaml"],
        "gateway",
        ["active/repo"],
    )


def test_the_sandbox_config_map_keeps_a_number_under_a_credential_like_name(
    tmp_path: Path,
) -> None:
    """The same walk over a credential-free template names no key, and a number under a
    credential-like name stays: the token budgets reach the planner with their values (#4147)."""
    from devops_cli.k8s.configmap import render_active_devops_sandbox_configmap

    manifest = _sandbox_manifest(tmp_path, _COUNT_TEMPLATE, render_active_devops_sandbox_configmap)
    inner = yaml.safe_load(manifest["data"]["devops-cli.yaml"])
    roadmap = inner["roadmap"]

    assert (
        credential_key_paths(inner),
        roadmap["stage"]["limit"],
        roadmap["review"]["token_budget"],
    ) == ([], 3, 16000000)


def test_the_configmap_leaves_out_the_drift_setting() -> None:
    """Only the drift Job asks for the token of the drift check, through its own variable, so the
    ConfigMap that the Service reads never carries the setting (#6783, #6888)."""
    app = GitHubAppConfig.model_validate({**APP.model_dump(), "drift_check": True})

    rendered = render_devops_configmap_content(
        SAMPLE_TEMPLATE, repos=["owner/repo"], github_app=app
    )

    inner = yaml.safe_load(yaml.safe_load(rendered)["data"]["devops-cli.yaml"])
    assert sorted(inner["service"]["github_app"]) == ["app_id", "installation_ids", "slug"]


def _data_from_rendered(rendered: str) -> dict[str, str]:
    """The `data` mapping of a rendered ConfigMap YAML document."""
    return dict(yaml.safe_load(rendered)["data"])


def test_changed_configmap_settings_names_only_ai_model_without_value() -> None:
    """When only `ai.model` differs between two rendered ConfigMaps, only that dotted path appears
    with no setting value."""
    live = _data_from_rendered(
        render_devops_configmap_content(SAMPLE_TEMPLATE, repos=["owner/repo"], github_app=APP)
    )
    updated_template = SAMPLE_TEMPLATE.replace("model: devops-background", "model: canary-model", 1)
    rendered = _data_from_rendered(
        render_devops_configmap_content(updated_template, repos=["owner/repo"], github_app=APP)
    )

    changed = changed_configmap_settings(live, rendered)

    assert changed == ("ai.model",)


def test_build_devops_configmap_change_sets_all_five_annotations_and_keeps_private_sentinel_out() -> (
    None
):
    """Changed ConfigMap data writes all five `roadmap.devops-cli/` annotations, and neither the
    annotations, history line, nor log record exposes a sentinel value (#5221)."""
    live_data = _data_from_rendered(
        render_devops_configmap_content(SAMPLE_TEMPLATE, repos=["owner/repo"], github_app=APP)
    )
    sentinel_repo = "private-org/sentinel-secret-repo"
    updated_template = SAMPLE_TEMPLATE.replace(
        "model: devops-background", "model: next-sentinel-model", 1
    )
    rendered = render_devops_configmap_content(
        updated_template, repos=[sentinel_repo], github_app=APP
    )
    fixed_now = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)

    annotated_yaml, record = build_devops_configmap_change(
        rendered,
        live_data,
        config_template_commit="deadbeef1234",
        reason="#5221",
        now=fixed_now,
    )

    assert record is not None
    doc = yaml.safe_load(annotated_yaml)
    annotations = doc["metadata"]["annotations"]
    assert annotations == {
        "roadmap.devops-cli/config-template-commit": "deadbeef1234",
        "roadmap.devops-cli/data-sha256": configmap_data_sha256(doc["data"]),
        "roadmap.devops-cli/changed-settings": "ai.model,service.repos",
        "roadmap.devops-cli/changed-at": "2026-11-25T12:00:00Z",
        "roadmap.devops-cli/change-reason": "#5221",
    }

    patch_json = build_devops_configmap_history_patch(record, {}, now=fixed_now)
    sent: list[Any] = []
    handler = OTelLoggingHandler(exporter=sent.append)
    logger = logging.getLogger("devops_cli.k8s.configmap")
    logger.addHandler(handler)
    try:
        emit_devops_configmap_changed_log(record)
    finally:
        logger.removeHandler(handler)

    rendered_records = json.dumps(
        {
            "annotations": annotations,
            "history": patch_json,
            "log": [
                {
                    "body": rec.body,
                    "severity_text": rec.severity_text,
                    "attributes": dict(rec.attributes or {}),
                }
                for rec in sent
            ],
        }
    )
    assert sentinel_repo not in rendered_records
    assert "next-sentinel-model" not in rendered_records


def test_build_devops_configmap_change_omits_template_commit_and_reason_when_empty() -> None:
    """Outside a git checkout or without `--reason`, those optional annotations are omitted."""
    rendered = render_devops_configmap_content(
        SAMPLE_TEMPLATE, repos=["owner/repo"], github_app=APP
    )
    fixed_now = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)

    annotated_yaml, record = build_devops_configmap_change(
        rendered, None, config_template_commit="", reason=None, now=fixed_now
    )

    assert record is not None
    annotations = yaml.safe_load(annotated_yaml)["metadata"]["annotations"]
    assert sorted(annotations) == [
        "roadmap.devops-cli/changed-at",
        "roadmap.devops-cli/changed-settings",
        "roadmap.devops-cli/data-sha256",
    ]


def test_build_devops_configmap_change_returns_none_when_data_sha256_matches() -> None:
    """Identical rendered and live `data` writes no annotation and produces no change record."""
    rendered = render_devops_configmap_content(
        SAMPLE_TEMPLATE, repos=["owner/repo"], github_app=APP
    )
    live_data = _data_from_rendered(rendered)

    unchanged_yaml, record = build_devops_configmap_change(
        rendered, live_data, config_template_commit="deadbeef1234", reason="#5221"
    )

    assert record is None
    assert "annotations" not in yaml.safe_load(unchanged_yaml)["metadata"]


def test_build_devops_configmap_history_patch_adds_key_and_prunes_older_than_30_days() -> None:
    """Merge patch adds `<epoch>-<sha8>` with UTC `Z` JSON and deletes entries older than 30d."""
    rendered = render_devops_configmap_content(
        SAMPLE_TEMPLATE, repos=["owner/repo"], github_app=APP
    )
    fixed_now = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)
    now_epoch = int(fixed_now.timestamp())
    _, record = build_devops_configmap_change(
        rendered, None, config_template_commit="abc123", reason="#5221", now=fixed_now
    )
    assert record is not None

    stale_key = f"{now_epoch - 31 * 86400}-11111111"
    recent_key = f"{now_epoch - 5 * 86400}-22222222"
    existing = {stale_key: '{"time":"2026-10-20T00:00:00Z"}', recent_key: '{"time":"recent"}'}

    patch = json.loads(build_devops_configmap_history_patch(record, existing, now=fixed_now))
    expected_key = f"{now_epoch}-{record.data_sha256[:8]}"
    assert re.fullmatch(r"[-._a-zA-Z0-9]+", expected_key) is not None
    assert patch["data"][stale_key] is None
    assert recent_key not in patch["data"]

    entry = json.loads(patch["data"][expected_key])
    assert entry == {
        "time": "2026-11-25T12:00:00Z",
        "changed_settings": list(record.changed_settings),
        "data_sha256": record.data_sha256,
        "config_template_commit": "abc123",
        "change_reason": "#5221",
    }

    empty_doc = yaml.safe_load(build_devops_configmap_history_manifest())
    assert (empty_doc["kind"], empty_doc["metadata"], empty_doc["data"]) == (
        "ConfigMap",
        {"name": "devops-cli-config-changes", "namespace": "devops"},
        {},
    )


def test_emit_devops_configmap_changed_log_reaches_otel_handler_at_info() -> None:
    """`emit_devops_configmap_changed_log` emits `configmap_changed` at INFO with attributes, and the bridge exports it."""
    rendered = render_devops_configmap_content(
        SAMPLE_TEMPLATE, repos=["owner/repo"], github_app=APP
    )
    live_data = _data_from_rendered(rendered)
    updated = render_devops_configmap_content(
        SAMPLE_TEMPLATE.replace("model: devops-background", "model: other", 1),
        repos=["owner/repo"],
        github_app=APP,
    )
    fixed_now = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)
    _, record = build_devops_configmap_change(
        updated, live_data, config_template_commit="deadbeef", now=fixed_now
    )
    assert record is not None

    sent: list[Any] = []
    handler = OTelLoggingHandler(exporter=sent.append)
    logger = logging.getLogger("devops_cli.k8s.configmap")
    logger.addHandler(handler)
    try:
        emit_devops_configmap_changed_log(record)
    finally:
        logger.removeHandler(handler)

    assert len(sent) == 1
    log_rec = sent[0]
    attrs = dict(log_rec.attributes or {})
    assert (
        log_rec.severity_text,
        log_rec.body,
        attrs["log.logger"],
        attrs["changed_settings"],
        attrs["config_template_commit"],
        attrs["time"],
        attrs["data_sha256"],
    ) == (
        "INFO",
        "configmap_changed",
        "devops_cli.k8s.configmap",
        "ai.model",
        "deadbeef",
        "2026-11-25T12:00:00Z",
        record.data_sha256,
    )


def test_read_devops_configmap_template_commit_reads_git_checkout_and_handles_non_git_dir(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Template commit lookup queries git with `local_read=True` and returns empty outside git."""
    template = tmp_path / "configmap.yaml"
    template.write_text(SAMPLE_TEMPLATE, encoding="utf-8")

    process_fake.answer(
        lambda call: call.local_read and call.argv[:3] == ("git", "log", "-1"),
        ProcessAnswer(stdout="cafebabe123456\n"),
    )
    assert read_devops_configmap_template_commit(tmp_path) == "cafebabe123456"

    process_fake.answer(
        lambda call: call.local_read and call.argv[:3] == ("git", "log", "-1"),
        ProcessAnswer(returncode=128, stderr="fatal: not a git repository"),
    )
    assert read_devops_configmap_template_commit(tmp_path) == ""
    assert read_devops_configmap_template_commit(tmp_path / "missing-dir") == ""


def test_changed_configmap_settings_and_history_patch_cover_extra_keys_and_json_time_fallback() -> (
    None
):
    """Extra non-YAML data keys, empty nested maps, same-key replacement, and JSON time fallback
    for non-epoch history keys behave deterministically."""
    changed = changed_configmap_settings(
        {"devops-cli.yaml": "ai: {}\n", "extra.txt": "old"},
        {"devops-cli.yaml": "ai: {}\n", "extra.txt": "new"},
    )
    assert changed == ("extra.txt",)

    rendered = render_devops_configmap_content(
        SAMPLE_TEMPLATE, repos=["owner/repo"], github_app=APP
    )
    fixed_now = datetime(2026, 11, 25, 12, 0, 0, tzinfo=UTC)
    _, record = build_devops_configmap_change(rendered, None, now=fixed_now)
    assert record is not None
    same_key = f"{record.epoch_seconds}-{record.data_sha256[:8]}"
    existing = {
        same_key: '{"time":"2026-11-25T12:00:00Z"}',
        "legacy-old": '{"time":"2026-10-01T00:00:00Z"}',
        "legacy-bad-json": "{not-json",
        "legacy-bad-time": '{"time":"not-a-timestamp"}',
        "legacy-nonstr": 123,
    }

    patch = json.loads(build_devops_configmap_history_patch(record, existing, now=fixed_now))

    assert patch["data"]["legacy-old"] is None
    assert "legacy-bad-json" not in patch["data"]
    assert "legacy-bad-time" not in patch["data"]
    assert "legacy-nonstr" not in patch["data"]
    assert same_key in patch["data"]


def test_render_active_devops_configmap_copies_infra_repos_from_settings(
    tmp_path: Path,
) -> None:
    """`render_active_devops_configmap` passes `infra.repos` from active settings into the
    rendered ConfigMap with fixed `kube_context: in-cluster` (#7460, #9618)."""
    settings = Settings(
        service=ServiceConfig(repos=["active/repo"], github_app=APP),
        infra=InfraConfig(
            repos=[
                InfraRepoConfig(
                    repo="example/infra",
                    kube_context="workstation-local",
                    agent_access=AgentAccess.FULL,
                )
            ]
        ),
    )

    rendered = render_active_devops_configmap(_template_dir(tmp_path), settings=settings)
    inner = yaml.safe_load(yaml.safe_load(rendered)["data"]["devops-cli.yaml"])

    assert inner["infra"]["repos"] == [
        {"repo": "example/infra", "agent_access": "full", "kube_context": "in-cluster"}
    ]
    assert "workstation-local" not in rendered
    assert Settings.model_validate(inner).infra.repos == [
        InfraRepoConfig(
            repo="example/infra",
            kube_context="in-cluster",
            agent_access=AgentAccess.FULL,
        )
    ]


def test_render_devops_configmap_content_replaces_template_infra_repos(
    tmp_path: Path,
) -> None:
    """`render_devops_configmap_content` replaces any template `infra.repos` entries, sets
    `kube_context: in-cluster`, and keeps templates without `infra` free of `infra` when no
    infra repo is passed (#7460, #9618)."""
    template_with_infra = (
        SAMPLE_TEMPLATE
        + "    infra:\n      repos:\n        - repo: example/one\n          agent_access: none\n"
    )
    replaced = render_devops_configmap_content(
        template_with_infra,
        repos=["active/repo"],
        github_app=APP,
        infra_repos=[
            InfraRepoConfig(
                repo="example/two",
                path=Path("/opt/infra/two"),
                agent_access=AgentAccess.PLAN,
            )
        ],
    )
    inner_replaced = yaml.safe_load(yaml.safe_load(replaced)["data"]["devops-cli.yaml"])

    assert inner_replaced["infra"]["repos"] == [
        {
            "repo": "example/two",
            "path": "/opt/infra/two",
            "agent_access": "plan",
            "kube_context": "in-cluster",
        }
    ]
    assert "example/one" not in replaced
    assert Settings.model_validate(inner_replaced).infra.repos == [
        InfraRepoConfig(
            repo="example/two",
            path=Path("/opt/infra/two"),
            kube_context="in-cluster",
            agent_access=AgentAccess.PLAN,
        )
    ]

    without_infra = render_active_devops_configmap(
        _template_dir(tmp_path),
        settings=Settings(service=ServiceConfig(repos=["active/repo"], github_app=APP)),
    )
    inner_without = yaml.safe_load(yaml.safe_load(without_infra)["data"]["devops-cli.yaml"])
    assert "infra" not in inner_without
    assert Settings.model_validate(inner_without).infra.repos == []


def _committed_config(name: str) -> dict[str, Any]:
    """The `devops-cli.yaml` of the committed ConfigMap file `name`, as the Service reads it."""
    from devops_cli.config.yaml_errors import parse_config_yaml
    from tests.support.paths import REPO_ROOT

    document = yaml.safe_load((REPO_ROOT / "k8s" / "devops" / name).read_text(encoding="utf-8"))
    return dict(parse_config_yaml(document["data"]["devops-cli.yaml"]))


def test_each_committed_config_map_loads_into_settings() -> None:
    """A setting that the code no longer declares fails here, before an image that does not
    know it crash-loops the Service (#4036, #8041). The two files hold no credential."""
    loaded = [
        Settings.model_validate(_committed_config(name))
        for name in ("configmap.yaml", "configmap-sandbox.yaml")
    ]

    assert [type(settings) for settings in loaded] == [Settings, Settings]


def test_the_sandbox_config_is_the_base_config_without_its_credentials() -> None:
    """The planner Jobs read the sandbox ConfigMap, which holds the settings of the base ConfigMap
    with every credential key dropped (#4147)."""
    from devops_cli.security.sanitizer import drop_credential_keys

    assert _committed_config("configmap-sandbox.yaml") == drop_credential_keys(
        _committed_config("configmap.yaml")
    )


# The window of the gateway groups of `local/qwen3.8:27b`: `max_input_tokens` of the tiers
# ollama-48gib-fast and ollama-64gib-standard in the gateway config (#10683).
_LOCAL_QWEN_WINDOW = 262_144


@pytest.mark.parametrize("name", ["configmap.yaml", "configmap-sandbox.yaml"])
def test_a_task_on_the_local_model_sets_no_window_above_its_tier(name: str) -> None:
    """A task on `local/qwen3.8:27b` sends no prompt that the tiers refuse. The window of the task
    is the budget of its prompts, so a window above the tier makes a request that Ollama cuts
    without an error (#10683)."""
    tasks = _committed_config(name)["ai"]["tasks"]

    on_local = {
        task: entry.get("context_window", 0)
        for task, entry in tasks.items()
        if entry.get("model") == "local/qwen3.8:27b"
    }

    assert "alternatives" in on_local or "intake" in on_local
    assert {task: window for task, window in on_local.items() if window > _LOCAL_QWEN_WINDOW} == {}


@pytest.mark.parametrize("name", ["configmap.yaml", "configmap-sandbox.yaml"])
def test_every_deepseek_task_sets_a_reasoning_effort(name: str) -> None:
    """Every DeepSeek task sets `reasoning_effort` so OpenRouter does not spend the full output
    token limit on reasoning without writing an answer (#10902)."""
    tasks = _committed_config(name)["ai"]["tasks"]

    deepseek_tasks = {
        task: entry.get("reasoning_effort")
        for task, entry in tasks.items()
        if "deepseek" in str(entry.get("model", "")).lower()
    }

    assert "refine" in deepseek_tasks
    assert {task: effort for task, effort in deepseek_tasks.items() if not effort} == {}


@pytest.mark.parametrize("name", ["configmap.yaml", "configmap-sandbox.yaml"])
def test_every_deepseek_task_gets_the_sampling_of_its_publisher(name: str) -> None:
    """The publisher of DeepSeek V4.1 Flash recommends `temperature` 1.0 and `top_p` 1.0. With 0.1
    and 0.95, 12 of 30 review calls ran to the output limit with no answer (#11253). A task that
    names no model inherits DeepSeek from `ai.model`, so the test reads the resolved task."""
    ai = Settings.model_validate(_committed_config(name)).ai
    resolved = {task: ai.for_task(task) for task in type(ai.tasks).model_fields}
    sampling = {
        task: (config.temperature, config.top_p)
        for task, config in resolved.items()
        if "deepseek" in config.model
    }

    assert {"refine", "review", "review_defects"} <= sampling.keys()
    assert {task: pair for task, pair in sampling.items() if pair != (1.0, 1.0)} == {}


@pytest.mark.parametrize("name", ["configmap.yaml", "configmap-sandbox.yaml"])
def test_the_tasks_on_the_local_model_keep_their_sampling(name: str) -> None:
    """The sampling of DeepSeek does not reach the tasks of the local model (#11253, #10683).
    Only `intake` sends these values: the alternatives check is an agent run, which sends none."""
    ai = Settings.model_validate(_committed_config(name)).ai

    assert {
        task: (ai.for_task(task).temperature, ai.for_task(task).top_p)
        for task in ("alternatives", "intake")
    } == dict.fromkeys(("alternatives", "intake"), (0.1, 0.95))


@pytest.mark.parametrize("name", ["configmap.yaml", "configmap-sandbox.yaml"])
def test_the_refine_consolidate_and_review_tasks_cap_a_reply(name: str) -> None:
    """A reply of a reasoning model can run to its output limit with no answer, so each task whose
    call asks again for a cut reply caps the reply (#10902)."""
    tasks = _committed_config(name)["ai"]["tasks"]
    capped = {
        task: values["max_tokens"] for task, values in tasks.items() if "max_tokens" in values
    }

    assert capped == dict.fromkeys(
        ("refine", "refine_review", "consolidate", "review", "review_defects"), 64000
    )
