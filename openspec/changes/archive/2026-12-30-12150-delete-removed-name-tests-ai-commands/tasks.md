# Tasks

## 1. Delete the listed tests

Kind: other. Reads: the test files of `tests/ai/`, `tests/commands/` and `tests/config/`. Changes: `tests/`.

- [x] 1.1 Delete 25 tests of `tests/ai/`
  - Verification: `$ ! git grep -nwE 'test_ai_config_cache_holds_append_cache|test_the_embeddings_module_keeps_the_pydantic_ai_result_class|test_a_result_holds_its_chunk_and_its_score_only|test_ai_architecture_tool_is_removed|test_ai_package_has_no_facade_exports|test_ai_plans_does_not_import_default_service_urls|test_an_override_reaches_the_built_object|test_an_override_the_model_has_no_field_for_raises_a_type_error_naming_it|test_an_override_the_model_rejects_raises_its_validation_error|test_classification_and_contract_grounding_modules_are_deleted|test_config_settings_does_not_export_get_llm_client|test_each_builder_builds_a_valid_object_from_its_defaults|test_live_jev_modules_hold_no_event_loop_glue|test_names_with_no_caller_stay_deleted|test_reference_extractor_no_hardcoded_extensions|test_removed_hand_written_structured_retry_machinery|test_removed_options_are_rejected|test_server_name|test_the_default_providers_name_searxng_first|test_the_embedding_benchmark_defaults_to_the_two_candidate_models|test_the_feedback_suite_is_gone|test_the_four_arms_each_run_three_times|test_the_old_gate_is_gone|test_the_session_had_148_category_strings|test_tool_has_no_execute_or_run_coroutine_sync' -- tests`
- [x] 1.2 Delete 44 tests of `tests/commands/`, and one of `tests/security/`
  - Verification: `$ ! git grep -nwE 'test_pr_update_is_unknown_and_update_branch_rejects_all|test_the_default_registry_holds_13_scanners_and_no_dive|test_alert_filer_module_is_absent|test_all_40_review_commands_removed_from_gaps|test_api_pages_module_is_removed|test_docker_has_no_analyze_layers_command|test_docker_has_no_signature_command|test_drift_json_has_no_kb_keys_when_clean|test_each_review_command_loads_settings_once|test_echo_only_previews_are_gone|test_entry_point_module_does_not_import_set_dry_run|test_fix_checks_phases_removes_repair_round_and_keeps_runs_and_job_repair|test_gh_help_omits_removed_views_and_project_template_commands|test_gh_issues_edit_rejects_removed_flags|test_gh_project_has_no_sync_or_reconcile|test_help_has_no_board_sync_or_reconcile|test_implement_phase_enum_and_module_remove_one_process_entry|test_index_rejects_removed_include_kb_option_and_index_kb_subcommand|test_init_help_hides_removed_options|test_init_rejects_removed_options|test_leases_renew_flag_is_rejected|test_leases_revoke_flag_is_rejected|test_no_external_request_commands_have_no_dry_run_option|test_pr_monitor_help_remains_available|test_pr_wait_path_is_removed|test_removed_ai_command_paths_exit_2|test_removed_ai_ingest_and_library_audit_commands_are_absent|test_removed_argo_command_paths_exit_2|test_removed_cloudflare_command_paths_exit_2|test_removed_grafana_command_paths_exit_2|test_removed_review_options_exit_2|test_removed_vault_command_paths_exit_2|test_repos_list_has_no_dry_run_option|test_rules_test_has_no_dry_run_option|test_scan_alerts_command_is_absent|test_scan_has_no_iac_command|test_scan_injection_rejects_removed_suppress_option|test_the_group_has_no_scaffold_step|test_the_old_top_level_name_is_gone|test_the_options_of_a_second_collection_and_a_score_cutoff_are_gone|test_the_pause_and_resume_help_name_the_option|test_the_round_mode_and_the_phase_all_are_gone|test_uses_stdlib_json_and_has_no_extract_json_payload|test_value_commands_registry_is_non_empty_and_sorted|test_verify_has_no_agent_perimeter_or_regression_test_options' -- tests`
- [x] 1.3 Delete 9 tests of `tests/commands/k8s/`
  - Verification: `$ ! git grep -nwE 'test_gpu_placement_warning_catalog_has_no_kubectl_label_command|test_k8s_pods_rejects_removed_interval_option|test_no_tcp_scheme_literals_remain_in_valkey_and_k8s_subsystems|test_obsolete_valkey_update_predicates_are_removed|test_the_module_holds_no_list_of_the_files_of_the_product_base|test_the_qdrant_secret_helpers_are_gone|test_the_removed_local_port_option_exits_two|test_the_stage_template_and_the_item_option_are_gone|test_the_timeout_help_does_not_count_the_start_of_the_pod' -- tests`
- [x] 1.4 Delete 7 tests of `tests/config/`
  - Verification: `$ ! git grep -nwE 'test_ai_config_has_no_append_cache_shim|test_each_cap_has_the_default_of_its_budget|test_gitea_settings_defaults|test_removed_brain_decision_points_are_absent_from_registry_and_package|test_the_limits_and_the_switches_have_their_defaults|test_the_section_gives_the_default_of_3|test_the_token_file_setting_is_unset_by_default' -- tests`
- [x] 1.5 Delete the four test files that have no test left
  - Verification: `$ ! ls tests/ai/review/test_support_builders.py tests/commands/test_pr_wait_removed.py tests/commands/test_review_removed_options.py tests/commands/test_roadmap_step.py`

## 2. Trim the tests

Kind: other. Reads: the test files of the command below. Changes: `tests/`.

- [x] 2.1 Remove the asserts that find no fault from 33 tests, and keep the asserts that find one
  - Verification: `$ uv run pytest -n 2 tests/ai/analyze/test_ai_analyze_outlines.py tests/ai/client/test_ai_client_security.py tests/ai/client/test_response_cache.py tests/ai/mcp/test_dispatcher_contract.py tests/ai/mcp/test_mcp_http.py tests/ai/mcp/test_mcp_roadmap_tools.py tests/ai/mcp/test_mcp_roles.py tests/ai/rag/test_codebase_hygiene_and_shims.py tests/ai/rag/test_gateway_reranker.py tests/ai/rag/test_index_drift.py tests/ai/review/test_review_profile.py tests/ai/review/test_review_project_conventions.py tests/commands/k8s/test_k8s.py tests/commands/test_ai_rag_commands.py tests/commands/test_api_command_names.py tests/commands/test_brain_commands.py tests/commands/test_gh_cmd.py tests/commands/test_pr_update.py tests/commands/test_review_dry_run.py tests/commands/test_valkey.py tests/config/test_decision_point_settings.py tests/config/test_roadmap_job_limit_settings.py tests/config/test_roadmap_resolve_settings.py tests/config/test_unknown_config_keys.py`
- [x] 2.2 Add one test of the default branches of a sync, and one test of the default order of the search providers
  - Verification: `$ uv run pytest -n 0 tests/commands/test_repos_sync_gitea.py tests/ai/test_web_search_searxng.py`

## 3. Remove the unused helpers

Kind: other. Reads: the changed test files. Changes: `tests/`, `docs/TESTING.md`.

- [x] 3.1 Remove each helper, constant, fixture and import that only a deleted test used
  - Verification: `$ uv run ruff check tests`
- [x] 3.2 Remove the builders `make_verdict`, `make_milestone` and `make_candidate`, which no other test uses
  - Verification: `$ ! git grep -nwE 'make_verdict|make_milestone|make_candidate' -- tests docs`

## 4. Correct the specs

Kind: other. Reads: `openspec/specs/`, `openspec/config.yaml`. Changes: `openspec/`.

- [x] 4.1 Remove each requirement that demands only a deleted check, and keep the behavior of each other one
  - Verification: `$ uv run pre-commit run openspec-validate --all-files`

## 5. Run the checks

Kind: other. Reads: `tests/`, `docs/`, `openspec/`. Changes: none.

- [x] 5.1 Run the checks of the documents and of the test files
  - Verification: `$ uv run devops docs check && uv run ruff format --check tests`
