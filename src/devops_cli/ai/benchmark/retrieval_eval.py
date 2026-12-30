"""End-to-end retrieval eval set loader, pytrec_eval scorer, and SciPy paired comparison (#5496).

Loads the pinned retrieval eval set and self-contained run files (each mapping chunk IDs to
repository-relative file paths), evaluates file-level recall@5, recall@10, MRR@10, and nDCG@10
through `pytrec_eval`, and compares two runs with `scipy.stats.bootstrap(paired=True)` and
`scipy.stats.permutation_test(permutation_type="samples")`.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final

import numpy as np
import pytrec_eval
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field

from devops_cli.exceptions import ValidationError

EVAL_BOOTSTRAP_RESAMPLES: Final[int] = 10_000
EVAL_PERMUTATION_RESAMPLES: Final[int] = 10_000
EVAL_RNG_SEED: Final[int] = 42
EVAL_MAX_HITS_PER_QUERY: Final[int] = 100
NATURAL_LANGUAGE_KINDS: Final[frozenset[str]] = frozenset({"issue_fix", "census_question"})
_METRIC_NAMES: Final[tuple[str, ...]] = ("recall@5", "recall@10", "mrr@10", "ndcg@10")


class EvalQuery(BaseModel):
    """One labelled query of the retrieval eval set (#5496)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    qid: str = Field(description="Stable identifier of the query.")
    kind: str = Field(
        description="Query kind such as issue_fix, census_question, exact_identifier, or code_behaviour."
    )
    query: str = Field(description="Query text sent to the retrieval system.")
    relevant: dict[str, int] = Field(
        description="Repository-relative file paths mapped to integer relevance grades."
    )


class RetrievalEvalSet(BaseModel):
    """Pinned retrieval eval set with corpus commit and labelled queries (#5496)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    corpus_commit: str
    queries: tuple[EvalQuery, ...]


class RetrievalRunFile(BaseModel):
    """Self-contained retrieval run holding ranked chunk IDs and a chunk-to-file map (#5496)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    arm: str
    results: dict[str, tuple[str, ...]]
    chunks: dict[str, str]


class QueryScores(BaseModel):
    """File-level retrieval metrics for one query (#5496)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    qid: str
    kind: str
    recall_at_5: float
    recall_at_10: float
    mrr_at_10: float
    ndcg_at_10: float

    def metric_value(self, name: str) -> float:
        """Return one metric by canonical name."""
        mapping = {
            "recall@5": self.recall_at_5,
            "recall@10": self.recall_at_10,
            "mrr@10": self.mrr_at_10,
            "ndcg@10": self.ndcg_at_10,
        }
        return mapping[name]


class GroupScores(BaseModel):
    """Mean file-level metrics across a query group (#5496)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    n: int
    recall_at_5: float
    recall_at_10: float
    mrr_at_10: float
    ndcg_at_10: float


class RunScoreReport(BaseModel):
    """Complete score report for one retrieval run (#5496)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    arm: str
    corpus_commit: str
    groups: dict[str, GroupScores]
    per_query: dict[str, QueryScores]


class PairedMetricComparison(BaseModel):
    """Paired bootstrap interval and permutation test result for one metric and group (#5496)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    n: int
    mean_diff: float
    ci95_low: float
    ci95_high: float
    p_value: float
    b_wins: int
    a_wins: int
    ties: int


class PairedComparisonReport(BaseModel):
    """Paired comparison of run B minus run A across all groups and queries (#5496)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    arm_a: str
    arm_b: str
    groups: dict[str, dict[str, PairedMetricComparison]]
    per_query_ndcg_delta: dict[str, float]


def _read_json_object(path: Path, label: str) -> dict[str, Any]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValidationError(f"{label} {path} cannot be loaded: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValidationError(f"{label} {path} must hold a JSON object")
    return raw


def _parse_eval_query(index: int, item: Any) -> EvalQuery:
    if not isinstance(item, dict):
        raise ValidationError(f"eval query {index} is not an object")
    qid = item.get("qid")
    label = qid if isinstance(qid, str) and qid.strip() else f"query {index}"
    if not isinstance(qid, str) or not qid.strip():
        raise ValidationError(f"eval query {label} is missing field qid")
    kind = item.get("kind")
    if not isinstance(kind, str) or not kind.strip():
        raise ValidationError(f"eval query {label} is missing field kind")
    query_text = item.get("query")
    if not isinstance(query_text, str) or not query_text.strip():
        raise ValidationError(f"eval query {label} is missing field query")
    relevant_raw = item.get("relevant")
    if not isinstance(relevant_raw, dict) or not relevant_raw:
        raise ValidationError(f"eval query {label} is missing field relevant")
    relevant: dict[str, int] = {}
    for file_path, grade in relevant_raw.items():
        if not isinstance(file_path, str) or not file_path.strip():
            raise ValidationError(f"eval query {label} has invalid path in relevant")
        if isinstance(grade, bool) or not isinstance(grade, int):
            raise ValidationError(
                f"eval query {label} has non-integer grade in relevant for {file_path}"
            )
        relevant[file_path] = grade
    return EvalQuery(qid=qid, kind=kind, query=query_text, relevant=relevant)


def load_eval_set(path: Path) -> RetrievalEvalSet:
    """Load and validate a retrieval eval set from JSON (#5496)."""
    raw = _read_json_object(path, "eval set")
    commit = raw.get("corpus_commit")
    if not isinstance(commit, str) or not commit.strip():
        corpus = raw.get("corpus")
        if isinstance(corpus, dict) and isinstance(corpus.get("commit"), str):
            commit = corpus["commit"][:8]
        else:
            raise ValidationError(f"eval set {path} is missing field corpus_commit")
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        name = path.stem
    queries_raw = raw.get("queries")
    if not isinstance(queries_raw, list) or not queries_raw:
        raise ValidationError(f"eval set {path} is missing field queries")
    queries = tuple(_parse_eval_query(i, item) for i, item in enumerate(queries_raw))
    return RetrievalEvalSet(name=name, corpus_commit=commit, queries=queries)


def _parse_run_hits(
    path: Path, qid: Any, hits: Any, chunks: Mapping[str, str]
) -> tuple[str, tuple[str, ...]]:
    if not isinstance(qid, str) or not isinstance(hits, list):
        raise ValidationError(f"run file {path} has invalid hits list for {qid!r}")
    if len(hits) > EVAL_MAX_HITS_PER_QUERY:
        raise ValidationError(
            f"run file {path} query {qid} holds {len(hits)} hits, over {EVAL_MAX_HITS_PER_QUERY}"
        )
    parsed_hits: list[str] = []
    for hit in hits:
        cid = hit["id"] if isinstance(hit, dict) and isinstance(hit.get("id"), str) else hit
        if not isinstance(cid, str):
            raise ValidationError(f"run file {path} query {qid} holds non-string hit {hit!r}")
        if cid not in chunks:
            raise ValidationError(
                f"run file {path} query {qid} hit {cid} is missing from chunks map"
            )
        parsed_hits.append(cid)
    return qid, tuple(parsed_hits)


def load_run_file(path: Path) -> RetrievalRunFile:
    """Load and validate a self-contained retrieval run file (#5496)."""
    raw = _read_json_object(path, "run file")
    arm = raw.get("arm")
    if not isinstance(arm, str) or not arm.strip():
        raise ValidationError(f"run file {path} is missing field arm")
    results_raw = raw.get("results")
    if not isinstance(results_raw, dict):
        raise ValidationError(f"run file {path} is missing field results")
    chunks_raw = raw.get("chunks")
    if not isinstance(chunks_raw, dict):
        raise ValidationError(f"run file {path} is missing field chunks")
    chunks: dict[str, str] = {}
    for cid, fpath in chunks_raw.items():
        if not isinstance(cid, str) or not isinstance(fpath, str) or not fpath.strip():
            raise ValidationError(f"run file {path} has invalid chunks entry for {cid!r}")
        chunks[cid] = fpath

    results = dict(_parse_run_hits(path, qid, hits, chunks) for qid, hits in results_raw.items())
    return RetrievalRunFile(arm=arm, results=results, chunks=chunks)


def write_run_file(run: RetrievalRunFile, path: Path) -> None:
    """Write a retrieval run file to disk as deterministic JSON (#5496)."""
    payload = {
        "arm": run.arm,
        "results": {qid: list(hits) for qid, hits in run.results.items()},
        "chunks": dict(sorted(run.chunks.items())),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _deduplicate_files(hits: Sequence[str], chunks: Mapping[str, str]) -> list[str]:
    """Map ranked chunk IDs to distinct file paths, keeping each file at its best rank."""
    files: list[str] = []
    seen: set[str] = set()
    for cid in hits:
        file_path = chunks.get(cid)
        if file_path is not None and file_path not in seen:
            seen.add(file_path)
            files.append(file_path)
    return files


def _aggregate_group(rows: Sequence[QueryScores]) -> GroupScores:
    count = len(rows)
    return GroupScores(
        n=count,
        recall_at_5=float(np.mean([r.recall_at_5 for r in rows])),
        recall_at_10=float(np.mean([r.recall_at_10 for r in rows])),
        mrr_at_10=float(np.mean([r.mrr_at_10 for r in rows])),
        ndcg_at_10=float(np.mean([r.ndcg_at_10 for r in rows])),
    )


def score_retrieval_run(eval_set: RetrievalEvalSet, run: RetrievalRunFile) -> RunScoreReport:
    """Score a retrieval run at file level using `pytrec_eval` (#5496)."""
    scored_queries = [q for q in eval_set.queries if q.qid in run.results]
    if not scored_queries:
        scored_queries = list(eval_set.queries)

    qrels: dict[str, dict[str, int]] = {}
    trec_full: dict[str, dict[str, float]] = {}
    trec_top10: dict[str, dict[str, float]] = {}

    for query in scored_queries:
        qrels[query.qid] = dict(query.relevant)
        files = _deduplicate_files(run.results.get(query.qid, ()), run.chunks)
        total = len(files)
        trec_full[query.qid] = {fpath: float(total - rank) for rank, fpath in enumerate(files)}
        trec_top10[query.qid] = {fpath: float(10 - rank) for rank, fpath in enumerate(files[:10])}

    main_eval = pytrec_eval.RelevanceEvaluator(
        qrels, {"recall_5", "recall_10", "ndcg_cut_10"}
    ).evaluate(trec_full)
    mrr_eval = pytrec_eval.RelevanceEvaluator(qrels, {"recip_rank"}).evaluate(trec_top10)

    per_query: dict[str, QueryScores] = {}
    by_group: dict[str, list[QueryScores]] = {"all": []}
    for query in scored_queries:
        row = QueryScores(
            qid=query.qid,
            kind=query.kind,
            recall_at_5=float(main_eval[query.qid]["recall_5"]),
            recall_at_10=float(main_eval[query.qid]["recall_10"]),
            mrr_at_10=float(mrr_eval[query.qid]["recip_rank"]),
            ndcg_at_10=float(main_eval[query.qid]["ndcg_cut_10"]),
        )
        per_query[query.qid] = row
        by_group["all"].append(row)
        by_group.setdefault(query.kind, []).append(row)
        if query.kind in NATURAL_LANGUAGE_KINDS:
            by_group.setdefault("natural_language", []).append(row)

    groups = {name: _aggregate_group(rows) for name, rows in by_group.items() if rows}
    return RunScoreReport(
        arm=run.arm,
        corpus_commit=eval_set.corpus_commit,
        groups=groups,
        per_query=per_query,
    )


def _paired_mean_diff(
    values_b: NDArray[np.float64], values_a: NDArray[np.float64], axis: int = -1
) -> NDArray[np.float64]:
    return np.mean(values_b - values_a, axis=axis)


def _paired_group_metric(
    scores_a: Sequence[float], scores_b: Sequence[float]
) -> PairedMetricComparison:
    import scipy.stats

    arr_a = np.asarray(scores_a, dtype=np.float64)
    arr_b = np.asarray(scores_b, dtype=np.float64)
    diffs = arr_b - arr_a
    mean_diff = float(np.mean(diffs))

    bt = scipy.stats.bootstrap(
        (arr_b, arr_a),
        _paired_mean_diff,
        paired=True,
        method="percentile",
        n_resamples=EVAL_BOOTSTRAP_RESAMPLES,
        rng=EVAL_RNG_SEED,
    )
    pt = scipy.stats.permutation_test(
        (arr_b, arr_a),
        _paired_mean_diff,
        permutation_type="samples",
        n_resamples=EVAL_PERMUTATION_RESAMPLES,
        rng=EVAL_RNG_SEED,
    )
    ci_low = float(bt.confidence_interval.low)
    ci_high = float(bt.confidence_interval.high)
    if np.isnan(ci_low) or np.isnan(ci_high):
        ci_low, ci_high = mean_diff, mean_diff

    return PairedMetricComparison(
        n=len(diffs),
        mean_diff=mean_diff,
        ci95_low=ci_low,
        ci95_high=ci_high,
        p_value=float(pt.pvalue),
        b_wins=int(np.sum(diffs > 0)),
        a_wins=int(np.sum(diffs < 0)),
        ties=int(np.sum(diffs == 0)),
    )


def compare_retrieval_runs(
    eval_set: RetrievalEvalSet,
    run_a: RetrievalRunFile,
    run_b: RetrievalRunFile,
) -> PairedComparisonReport:
    """Compare run B minus run A across all shared queries and groups (#5496)."""
    score_a = score_retrieval_run(eval_set, run_a)
    score_b = score_retrieval_run(eval_set, run_b)
    shared_qids = [
        q.qid for q in eval_set.queries if q.qid in score_a.per_query and q.qid in score_b.per_query
    ]
    if not shared_qids:
        raise ValidationError("runs share no query ids from the eval set")

    grouped_qids: dict[str, list[str]] = {"all": list(shared_qids)}
    for qid in shared_qids:
        kind = score_a.per_query[qid].kind
        grouped_qids.setdefault(kind, []).append(qid)
        if kind in NATURAL_LANGUAGE_KINDS:
            grouped_qids.setdefault("natural_language", []).append(qid)

    groups: dict[str, dict[str, PairedMetricComparison]] = {}
    for group_name, qids in grouped_qids.items():
        groups[group_name] = {}
        for metric in _METRIC_NAMES:
            vals_a = [score_a.per_query[qid].metric_value(metric) for qid in qids]
            vals_b = [score_b.per_query[qid].metric_value(metric) for qid in qids]
            groups[group_name][metric] = _paired_group_metric(vals_a, vals_b)

    per_query_delta = {
        qid: score_b.per_query[qid].ndcg_at_10 - score_a.per_query[qid].ndcg_at_10
        for qid in shared_qids
    }
    return PairedComparisonReport(
        arm_a=run_a.arm,
        arm_b=run_b.arm,
        groups=groups,
        per_query_ndcg_delta=per_query_delta,
    )


def format_eval_report(report: RunScoreReport) -> str:
    """Format a scored retrieval run with separate sections for each kind, including
    `code_behaviour` apart from the study kinds (#5496)."""
    ordered_groups = [
        "all",
        "natural_language",
        "issue_fix",
        "census_question",
        "exact_identifier",
        "code_behaviour",
    ]
    extra_groups = [g for g in report.groups if g not in ordered_groups]
    lines = [f"## Retrieval Eval Report: {report.arm} (corpus {report.corpus_commit})", ""]
    for group_name in (*ordered_groups, *extra_groups):
        stats = report.groups.get(group_name)
        if stats is None:
            continue
        lines.extend(
            [
                f"### {group_name}",
                f"- n: {stats.n}",
                f"- recall@5: {stats.recall_at_5:.3f}",
                f"- recall@10: {stats.recall_at_10:.3f}",
                f"- mrr@10: {stats.mrr_at_10:.3f}",
                f"- ndcg@10: {stats.ndcg_at_10:.3f}",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def format_comparison_report(report: PairedComparisonReport) -> str:
    """Format a paired comparison report (B - A) for pull request bodies (#5496)."""
    lines = [
        f"## Paired Retrieval Comparison: {report.arm_b} minus {report.arm_a}",
        "",
        "| Group | n | Metric | Delta | 95% CI | p-value | B/A/Tie |",
        "| :--- | ---: | :--- | ---: | :--- | ---: | :--- |",
    ]
    ordered_groups = [
        "all",
        "natural_language",
        "issue_fix",
        "census_question",
        "exact_identifier",
        "code_behaviour",
    ]
    extra_groups = [g for g in report.groups if g not in ordered_groups]
    for group_name in (*ordered_groups, *extra_groups):
        metrics = report.groups.get(group_name)
        if not metrics:
            continue
        for metric_name in _METRIC_NAMES:
            m = metrics[metric_name]
            lines.append(
                f"| {group_name} | {m.n} | {metric_name} | {m.mean_diff:+.4f} | "
                f"[{m.ci95_low:+.4f}, {m.ci95_high:+.4f}] | {m.p_value:.4f} | "
                f"{m.b_wins}/{m.a_wins}/{m.ties} |"
            )
    return "\n".join(lines) + "\n"


__all__ = [
    "EVAL_BOOTSTRAP_RESAMPLES",
    "EVAL_MAX_HITS_PER_QUERY",
    "EVAL_PERMUTATION_RESAMPLES",
    "EVAL_RNG_SEED",
    "NATURAL_LANGUAGE_KINDS",
    "EvalQuery",
    "GroupScores",
    "PairedComparisonReport",
    "PairedMetricComparison",
    "QueryScores",
    "RetrievalEvalSet",
    "RetrievalRunFile",
    "RunScoreReport",
    "compare_retrieval_runs",
    "format_comparison_report",
    "format_eval_report",
    "load_eval_set",
    "load_run_file",
    "score_retrieval_run",
    "write_run_file",
]
