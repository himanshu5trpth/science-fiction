"""Structured domain models for Science Fiction."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class KnowledgeGap:
    gap_id: str
    source_node: str
    target_node: str
    relation_hint: str
    conflict_note: str
    domain: str
    score: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DimensionalCheck:
    consistent: bool
    lhs_units: str
    rhs_units: str
    details: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Hypothesis:
    hypothesis_id: str
    intervention: str
    mechanism: str
    outcome: str
    direction: str
    population: str
    null_hypothesis: str
    dimensional_check: DimensionalCheck
    prior_plausibility: float
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


@dataclass(frozen=True)
class NoveltyAudit:
    hypothesis_id: str
    max_overlap: float
    matched_claim_id: str | None
    matched_claim_text: str | None
    alarm_triggered: bool
    verdict: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CausalEdge:
    src: str
    dst: str
    kind: str = "causal"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CausalDAG:
    dag_id: str
    treatment: str
    outcome: str
    nodes: tuple[str, ...]
    edges: tuple[CausalEdge, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "dag_id": self.dag_id,
            "treatment": self.treatment,
            "outcome": self.outcome,
            "nodes": list(self.nodes),
            "edges": [e.to_dict() for e in self.edges],
        }


@dataclass(frozen=True)
class AdjustmentResult:
    identifiable: bool
    minimal_adjustment_sets: tuple[tuple[str, ...], ...]
    forbidden_colliders: tuple[str, ...]
    mediators: tuple[str, ...]
    backdoor_paths: tuple[str, ...]
    rationale: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "identifiable": self.identifiable,
            "minimal_adjustment_sets": [list(s) for s in self.minimal_adjustment_sets],
            "forbidden_colliders": list(self.forbidden_colliders),
            "mediators": list(self.mediators),
            "backdoor_paths": list(self.backdoor_paths),
            "rationale": self.rationale,
        }


@dataclass(frozen=True)
class ExperimentDesign:
    design_id: str
    hypothesis_id: str
    treatment: str
    outcome: str
    adjustment: AdjustmentResult
    alpha: float
    power_target: float
    mde: float
    required_n_per_arm: int
    multiple_testing_method: str
    exploratory_fraction: float
    confirmatory_fraction: float

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


@dataclass(frozen=True)
class ColumnProfile:
    """Per-column summary produced by the tabular dataset profiler."""

    name: str
    inferred_type: str  # "integer" | "number" | "boolean" | "string" | "empty"
    total_count: int
    non_missing_count: int
    missing_count: int
    missing_rate: float
    distinct_count: int
    min_value: float | None = None
    max_value: float | None = None
    mean: float | None = None
    median: float | None = None
    std: float | None = None
    top_values: tuple[tuple[str, int], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["top_values"] = [[value, count] for value, count in self.top_values]
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ColumnProfile:
        data = dict(d)
        data["top_values"] = tuple(
            (str(value), int(count)) for value, count in data.get("top_values", [])
        )
        return cls(**data)


@dataclass(frozen=True)
class DatasetProfile:
    """Tabular dataset summary plus its SHA-256 fingerprint.

    ``dataset_sha256`` is the tamper-evident fingerprint registered inside
    an :class:`AnalysisPlan` before exploratory/confirmatory splitting.
    For file-backed datasets it is the SHA-256 of the raw file bytes; for
    in-memory rows it is the SHA-256 of the canonical column/row payload.
    """

    dataset_id: str
    source_path: str
    format: str  # "csv" | "parquet" | "memory"
    n_rows: int
    n_columns: int
    columns: tuple[ColumnProfile, ...]
    dataset_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id,
            "source_path": self.source_path,
            "format": self.format,
            "n_rows": self.n_rows,
            "n_columns": self.n_columns,
            "columns": [c.to_dict() for c in self.columns],
            "dataset_sha256": self.dataset_sha256,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> DatasetProfile:
        data = dict(d)
        data["columns"] = tuple(ColumnProfile.from_dict(c) for c in data.get("columns", []))
        return cls(**data)

    def column(self, name: str) -> ColumnProfile:
        for col in self.columns:
            if col.name == name:
                return col
        raise KeyError(f"No column named {name!r} in dataset {self.dataset_id!r}.")


@dataclass(frozen=True)
class AnalysisPlan:
    plan_id: str
    hypothesis_id: str
    design_id: str
    split_mode: str
    adjustment_set: tuple[str, ...]
    alpha: float
    mde: float
    seed: int
    dataset_id: str
    created_utc: str
    plan_sha256: str
    dataset_sha256: str = ""
    dataset_profile: DatasetProfile | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "hypothesis_id": self.hypothesis_id,
            "design_id": self.design_id,
            "split_mode": self.split_mode,
            "adjustment_set": list(self.adjustment_set),
            "alpha": self.alpha,
            "mde": self.mde,
            "seed": self.seed,
            "dataset_id": self.dataset_id,
            "created_utc": self.created_utc,
            "plan_sha256": self.plan_sha256,
            "dataset_sha256": self.dataset_sha256,
            "dataset_profile": self.dataset_profile.to_dict() if self.dataset_profile else None,
        }


@dataclass(frozen=True)
class ExperimentResult:
    run_id: str
    plan_id: str
    plan_sha256: str
    split_mode: str
    n_rows: int
    raw_beta: float
    raw_se: float
    raw_p_value: float
    adjusted_beta: float
    adjusted_se: float
    adjusted_p_value: float
    adjusted_ci_low: float
    adjusted_ci_high: float
    holm_p_value: float
    bh_q_value: float
    collider_trap_beta: float | None
    verdict: str
    null_integrity_note: str
    seed: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class LabEntry:
    entry_id: str
    hypothesis_id: str
    run_id: str
    outcome_class: str
    summary: str
    recorded_utc: str
    evidence_sha256: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DossierBundle:
    title: str
    seed: int
    gaps: tuple[KnowledgeGap, ...] = field(default_factory=tuple)
    hypothesis: Hypothesis | None = None
    novelty: NoveltyAudit | None = None
    dag: CausalDAG | None = None
    design: ExperimentDesign | None = None
    plan: AnalysisPlan | None = None
    result: ExperimentResult | None = None
    lab_entry: LabEntry | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "seed": self.seed,
            "gaps": [g.to_dict() for g in self.gaps],
            "hypothesis": self.hypothesis.to_dict() if self.hypothesis else None,
            "novelty": self.novelty.to_dict() if self.novelty else None,
            "dag": self.dag.to_dict() if self.dag else None,
            "design": self.design.to_dict() if self.design else None,
            "plan": self.plan.to_dict() if self.plan else None,
            "result": self.result.to_dict() if self.result else None,
            "lab_entry": self.lab_entry.to_dict() if self.lab_entry else None,
        }
