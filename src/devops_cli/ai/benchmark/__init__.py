"""AI benchmarking, peer-grading, and embedding evaluation subpackage."""

from __future__ import annotations

lazy from devops_cli.ai.benchmark.embedding_runner import (
    EmbeddingBenchmarkRunner,
)
lazy from devops_cli.ai.benchmark.embedding_tasks import (
    EMBEDDING_DISTRACTORS,
    EMBEDDING_EVAL_PAIRS,
    EmbeddingEvalPair,
    get_embedding_eval_dataset,
)
lazy from devops_cli.ai.benchmark.execution import (
    execute_embedding_benchmark,
    execute_tasks_benchmark,
)
lazy from devops_cli.ai.benchmark.runner import (
    BenchmarkRunner,
)
lazy from devops_cli.ai.benchmark.tasks import (
    BENCHMARK_TASKS,
    get_benchmark_tasks,
)

__all__ = [
    "BENCHMARK_TASKS",
    "EMBEDDING_DISTRACTORS",
    "EMBEDDING_EVAL_PAIRS",
    "BenchmarkRunner",
    "EmbeddingBenchmarkRunner",
    "EmbeddingEvalPair",
    "execute_embedding_benchmark",
    "execute_tasks_benchmark",
    "get_benchmark_tasks",
    "get_embedding_eval_dataset",
]
