# Design

## Decisions

- **Fix the test that adds the entry.** `is_xdist_worker` reads only `workerinput`, so a `SimpleNamespace` with no attributes is the controller. The test keeps its two cases.
- **Keep the path at the import of lizard.** lizard adds the folder of `sys.argv[0]` so that an embeddable Python on Windows finds `lizard_languages`. The review imports lizard from a folder that is on `sys.path` already, so it restores the path after the two imports. The fix is at the one place where `src` loads lizard.
- **Wrap the hooks, not a fixture.** An autouse fixture that a plugin registers is set up after the autouse fixtures of the root conftest. When one of those fixtures requests `monkeypatch`, `monkeypatch` runs its teardown after the guard, so the guard would see a `syspath_prepend` that is not restored yet. A wrapper of `pytest_runtest_setup` and `pytest_runtest_teardown` takes the path before all fixtures of the test and compares it after all of them.
- **Restore the path after the failure.** The guard puts the old path back, so one leak fails one test and not each later test on the worker.

## Rejected alternatives

- **Load lizard at the start of each worker.** The folder that lizard adds would then be the checkout, which is on the path already, but `devops roadmap review run` would still change its path.

- **Change the reload test only.** A reload that cannot find `src` keeps the installed copy, but the leaked `src` entry stays for every later import of a package that is not loaded yet. The cause is the entry.
- **Compute the expectation of the knowledge base test from `get_knowledge_base_dir()`.** The test would pass, but the worker would still hold two copies of `devops_cli`.
