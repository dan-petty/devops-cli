# Proposal: #8710

## Why

In the Service image test job, `tests/docs/test_docs.py::test_doc_generator_knowledge_base_index` fails when 3 tests run on one xdist worker in this order (#8710):

1. `tests/config/test_isolation_tripwire.py::test_is_xdist_worker_detection` makes a `pytest.Config`. The config reads `pyproject.toml`, and its `pythonpath = ["src"]` adds the checkout's `src` to `sys.path`. No step removes it.
2. `tests/core/test_plain_help.py::test_the_package_initializer_keeps_the_pydantic_plugin_list` reloads `devops_cli`. A reload of a top-level package finds the package on `sys.path` again, so `devops_cli` now loads from `src`. `devops_cli.ai.kb` stays the installed copy.
3. The knowledge base test reads two copies of the package and fails.

In the devcontainer, the package is an editable install from `src`, so the two copies are the same and the test passes.

A run of the full suite with the new guard found a second leak. When `lizard` 1.26.1 loads, it puts the folder of `sys.argv[0]` first on `sys.path` (lizard #460). In an xdist worker, `sys.argv[0]` is `-c`, so that folder is the working folder of the test that first runs `complexity_fact`: a temporary `project` folder. In `devops roadmap review run`, it is the `bin` folder of the virtual environment. Pull request #8700 failed 2 of 2 attempts of this job, because its test files moved `test_plain_help.py` into the shard of the other 2 tests.

## What Changes

- `test_is_xdist_worker_detection` gives `is_xdist_worker` an object with no `workerinput` in place of a `pytest.Config`. The function reads only that attribute.
- `complexity_fact` keeps `sys.path` as it was across the imports of `lizard` and `lizard_languages`.
- A new support plugin, `tests/support/sys_path_guard.py`, fails a test at its teardown when the test left `sys.path` changed. The failure names the entries, and the guard gives the next test the path of the run. The bootstrap registers the plugin with no list to edit.
- `docs/TESTING.md` names the guard in the list of the floor.

The change alters tests, a document and the import path inside the process of `devops roadmap review run`, which no consumer observes, so it has no spec delta (`skip_specs: true`). It fits one pull request.

## Capabilities

None. The change adds a guard to the test floor and changes no product behavior.

## Impact

A test that adds an entry to `sys.path` and does not take it off fails with a message that names it. `monkeypatch.syspath_prepend` restores the path, so a test that uses it passes.

## Feasibility

- A local build of the `service-test` stage of the `Dockerfile` reproduced the failure with `-n 4`, as on the 4-CPU runner.
- A probe plugin in that image showed that `src` is not on `sys.path` at the start of a worker, that `test_is_xdist_worker_detection` adds it, and that `devops_cli.__file__` is `/workspace/project/src/devops_cli/__init__.py` after the reload test.
- A trace of each change to `sys.path` showed the `sys.path.insert` at line 51 of `lizard.py` 1.26.1, the latest release. No open lizard issue reports it.
- `pytest.Config.fromdictargs` runs the `pythonpath` plugin of pytest, which adds the ini paths to `sys.path` at `pytest_load_initial_conftests` and removes them only at `pytest_unconfigure`. The test never unconfigures its config.

## Existing Tool Considered

pytest has no option that fails a test that changes `sys.path`. `monkeypatch.syspath_prepend` restores a change that a test makes through it, but it does not see a change that the test makes in another way, such as a new `pytest.Config`. pytest-randomly and pytest-xdist change the order of tests but do not find the leak. The guard is 2 pytest hooks in 1 file: about 10k tokens and 10 minutes to write.
