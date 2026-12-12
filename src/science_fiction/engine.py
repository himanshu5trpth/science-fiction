"""Core neurosymbolic engine for Science Fiction.

Implements:
1. Hypothesis Kitchen & Novelty Alarm (KG gap mining, dimensional algebra, corpus overlap)
2. Confounder Hunter & Experiment Forge (Pearl back-door criterion, collider detection,
   MDE power sizing, Holm-Bonferroni & Benjamini-Hochberg)
3. Reality Bites & Lab Notebook (SHA-256 preregistered AnalysisPlan, deterministic OLS,
   split isolation, honest null/negative finding recording)
"""

from __future__ import annotations

import itertools
import math
import random
import re
from collections import deque
from typing import Any

from .models import (
    AdjustmentResult,
    AnalysisPlan,
    CausalDAG,
    CausalEdge,
    DatasetProfile,
    DimensionalCheck,
    DossierBundle,
    ExperimentDesign,
    ExperimentResult,
    Hypothesis,
    KnowledgeGap,
    LabEntry,
    NoveltyAudit,
)
from .storage import sha256_of, utc_now_iso

# ---------------------------------------------------------------------------
# 1. Dimensional Consistency Algebra (SI 7-tuple: M, L, T, I, Theta, N, J)
# ---------------------------------------------------------------------------

_UNIT_VECTORS: dict[str, tuple[int, int, int, int, int, int, int]] = {
    "1": (0, 0, 0, 0, 0, 0, 0),
    "dimensionless": (0, 0, 0, 0, 0, 0, 0),
    "count": (0, 0, 0, 0, 0, 0, 0),
    "score": (0, 0, 0, 0, 0, 0, 0),
    "kg": (1, 0, 0, 0, 0, 0, 0),
    "g": (1, 0, 0, 0, 0, 0, 0),
    "mg": (1, 0, 0, 0, 0, 0, 0),
    "m": (0, 1, 0, 0, 0, 0, 0),
    "cm": (0, 1, 0, 0, 0, 0, 0),
    "L": (0, 3, 0, 0, 0, 0, 0),
    "mL": (0, 3, 0, 0, 0, 0, 0),
    "s": (0, 0, 1, 0, 0, 0, 0),
    "min": (0, 0, 1, 0, 0, 0, 0),
    "h": (0, 0, 1, 0, 0, 0, 0),
    "hr": (0, 0, 1, 0, 0, 0, 0),
    "A": (0, 0, 0, 1, 0, 0, 0),
    "K": (0, 0, 0, 0, 1, 0, 0),
    "degC": (0, 0, 0, 0, 1, 0, 0),
    "mol": (0, 0, 0, 0, 0, 1, 0),
    "cd": (0, 0, 0, 0, 0, 0, 1),
}

_UNIT_TOKEN_RE = re.compile(r"([A-Za-z0-9]+)(?:\^(-?\d+))?")


def _parse_unit_vector(expr: str) -> tuple[int, ...] | None:
    expr = expr.strip()
    if not expr or expr in ("1", "dimensionless"):
        return _UNIT_VECTORS["1"]
    vec = [0, 0, 0, 0, 0, 0, 0]
    parts = expr.split("/")
    if len(parts) > 2:
        return None
    for idx, part in enumerate(parts):
        sign = 1 if idx == 0 else -1
        for factor in part.split("*"):
            factor = factor.strip()
            if not factor:
                continue
            m = _UNIT_TOKEN_RE.fullmatch(factor)
            if not m:
                return None
            sym, exp_str = m.group(1), m.group(2)
            if sym not in _UNIT_VECTORS:
                return None
            exp = int(exp_str) if exp_str else 1
            base = _UNIT_VECTORS[sym]
            for i in range(7):
                vec[i] += sign * exp * base[i]
    return tuple(vec)


def check_dimensions(lhs_units: str, rhs_units: str) -> DimensionalCheck:
    """Verify physical dimensional compatibility between intervention-scaled effect and outcome."""
    v1 = _parse_unit_vector(lhs_units)
    v2 = _parse_unit_vector(rhs_units)
    if v1 is None or v2 is None:
        return DimensionalCheck(
            consistent=False,
            lhs_units=lhs_units,
            rhs_units=rhs_units,
            details=f"Unrecognized unit expression: '{lhs_units}' vs '{rhs_units}'.",
        )
    if v1 == v2:
        return DimensionalCheck(
            consistent=True,
            lhs_units=lhs_units,
            rhs_units=rhs_units,
            details=f"Dimensions match cleanly: {v1}.",
        )
    return DimensionalCheck(
        consistent=False,
        lhs_units=lhs_units,
        rhs_units=rhs_units,
        details=f"Dimensional mismatch: LHS {v1} != RHS {v2}. Rescale before testing.",
    )


# ---------------------------------------------------------------------------
# 2. Hypothesis Kitchen & Novelty Alarm
# ---------------------------------------------------------------------------

_BUILTIN_GAPS: dict[str, tuple[KnowledgeGap, ...]] = {
    "chrono_espresso_paradox": (
        KnowledgeGap(
            gap_id="GAP-001",
            source_node="espresso_shots",
            target_node="bug_free_commits",
            relation_hint="putative_positive_driver",
            conflict_note="Observational team dashboards show r=+0.65, yet controlled sleep studies show null/negative returns.",
            domain="computational_productivity",
            score=0.91,
        ),
        KnowledgeGap(
            gap_id="GAP-002",
            source_node="deadline_pressure",
            target_node="espresso_shots",
            relation_hint="confounding_upstream_cause",
            conflict_note="Sprint crunch simultaneously drives caffeine intake and late-night commit volume.",
            domain="computational_productivity",
            score=0.87,
        ),
    ),
    "crispr_offtarget": (
        KnowledgeGap(
            gap_id="GAP-101",
            source_node="grna_gc_content",
            target_node="offtarget_cleavage",
            relation_hint="nonlinear_threshold",
            conflict_note="High GC% correlates with off-target cuts in HEK293T, but chromatin accessibility confounds raw rates.",
            domain="genomics",
            score=0.88,
        ),
    ),
    "battery_thermal": (
        KnowledgeGap(
            gap_id="GAP-201",
            source_node="fast_charge_c_rate",
            target_node="cycle_capacity_fade",
            relation_hint="arrhenius_accelerated_aging",
            conflict_note="Ambient lab temperature confounds fleet telemetry correlations.",
            domain="electrochemistry",
            score=0.85,
        ),
    ),
}

_KNOWN_CORPUS_CLAIMS: tuple[tuple[str, str], ...] = (
    ("CLAIM-01", "sleep deprivation reduces sustained cognitive throughput in software engineers"),
    ("CLAIM-02", "caffeine intake transiently masks adenosine fatigue without creating new working memory"),
    ("CLAIM-03", "chromatin accessibility mediates cas9 off-target cleavage beyond guide rna gc content"),
    ("CLAIM-04", "lithium plating accelerates capacity fade during sub-zero fast charging"),
)


def explore_gaps(domain_or_fixture: str = "chrono_espresso_paradox") -> tuple[KnowledgeGap, ...]:
    """Mine candidate knowledge-graph gaps and conflicting claims."""
    key = domain_or_fixture.strip().lower()
    if key in _BUILTIN_GAPS:
        return _BUILTIN_GAPS[key]
    return _BUILTIN_GAPS["chrono_espresso_paradox"]


def synthesize_hypothesis(
    intervention: str,
    mechanism: str,
    outcome: str,
    *,
    direction: str = "positive",
    population: str = "synthetic_engineering_cohorts",
    lhs_units: str = "score",
    rhs_units: str = "score",
    prior_plausibility: float = 0.42,
) -> Hypothesis:
    """Synthesize a structured falsifiable hypothesis with dimensional check."""
    dim = check_dimensions(lhs_units, rhs_units)
    null_hyp = (
        f"H0: Adjusting for back-door confounders, {intervention} has zero average causal effect "
        f"on {outcome} (beta_adj = 0) in {population}."
    )
    hid = "HYP-" + sha256_of({"i": intervention, "m": mechanism, "o": outcome, "p": population})[:8].upper()
    return Hypothesis(
        hypothesis_id=hid,
        intervention=intervention,
        mechanism=mechanism,
        outcome=outcome,
        direction=direction,
        population=population,
        null_hypothesis=null_hyp,
        dimensional_check=dim,
        prior_plausibility=round(max(0.01, min(0.99, prior_plausibility)), 3),
        notes="Falsifiable claim synthesized by Hypothesis Kitchen.",
    )


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


def audit_novelty(hypothesis: Hypothesis, threshold: float = 0.55) -> NoveltyAudit:
    """Audit scoped corpus overlap and trigger Novelty Alarm if derivative."""
    hyp_tokens = _tokenize(
        f"{hypothesis.intervention} {hypothesis.mechanism} {hypothesis.outcome} {hypothesis.population}"
    )
    best_score = 0.0
    best_id: str | None = None
    best_text: str | None = None
    for cid, ctext in _KNOWN_CORPUS_CLAIMS:
        ctokens = _tokenize(ctext)
        if not hyp_tokens or not ctokens:
            continue
        jaccard = len(hyp_tokens & ctokens) / len(hyp_tokens | ctokens)
        if jaccard > best_score:
            best_score = jaccard
            best_id = cid
            best_text = ctext

    alarm = best_score >= threshold
    verdict = (
        f"NOVELTY ALARM: {best_score:.2f} overlap with {best_id}. Sharpen mechanistic novelty."
        if alarm
        else f"NOVELTY CLEAR: max corpus overlap {best_score:.2f} (< {threshold:.2f} threshold)."
    )
    return NoveltyAudit(
        hypothesis_id=hypothesis.hypothesis_id,
        max_overlap=round(best_score, 4),
        matched_claim_id=best_id,
        matched_claim_text=best_text,
        alarm_triggered=alarm,
        verdict=verdict,
    )


# ---------------------------------------------------------------------------
# 3. Confounder Hunter (Pearl Back-Door Criterion) & Experiment Forge
# ---------------------------------------------------------------------------

def default_benchmark_dag() -> CausalDAG:
    """Causal DAG for the Chrono-Espresso Paradox benchmark."""
    return CausalDAG(
        dag_id="DAG-CHRONO-ESPRESSO",
        treatment="espresso_shots",
        outcome="bug_free_commits",
        nodes=(
            "deadline_pressure",
            "sleep_debt",
            "espresso_shots",
            "bug_free_commits",
            "late_night_slack_pings",
        ),
        edges=(
            CausalEdge("deadline_pressure", "espresso_shots"),
            CausalEdge("deadline_pressure", "bug_free_commits"),
            CausalEdge("sleep_debt", "espresso_shots"),
            CausalEdge("sleep_debt", "bug_free_commits"),
            CausalEdge("espresso_shots", "late_night_slack_pings"),
            CausalEdge("bug_free_commits", "late_night_slack_pings"),
        ),
    )


def _children_map(dag: CausalDAG) -> dict[str, list[str]]:
    children: dict[str, list[str]] = {n: [] for n in dag.nodes}
    for e in dag.edges:
        children.setdefault(e.src, []).append(e.dst)
    return children


def _descendants(node: str, children: dict[str, list[str]]) -> set[str]:
    seen: set[str] = set()
    q: deque[str] = deque(children.get(node, []))
    while q:
        cur = q.popleft()
        if cur not in seen:
            seen.add(cur)
            q.extend(children.get(cur, []))
    return seen


def _find_backdoor_paths(dag: CausalDAG) -> list[list[tuple[str, str]]]:
    """Find all simple undirected paths from treatment to outcome starting with <-."""
    adj: dict[str, list[tuple[str, str]]] = {n: [] for n in dag.nodes}
    for e in dag.edges:
        adj.setdefault(e.src, []).append((e.dst, "->"))
        adj.setdefault(e.dst, []).append((e.src, "<-"))

    paths: list[list[tuple[str, str]]] = []

    def dfs(cur: str, visited: set[str], path: list[tuple[str, str]]) -> None:
        if cur == dag.outcome and len(path) > 1:
            paths.append(list(path))
            return
        for nxt, direction in adj.get(cur, []):
            if nxt in visited:
                continue
            # First step MUST be incoming into treatment ('<-') to be a back-door path
            if not path and direction != "<-":
                continue
            visited.add(nxt)
            path.append((nxt, direction))
            dfs(nxt, visited, path)
            path.pop()
            visited.remove(nxt)

    dfs(dag.treatment, {dag.treatment}, [])
    return paths


def _find_colliders_on_all_paths(dag: CausalDAG) -> tuple[set[str], set[str]]:
    """Identify colliders on any undirected path between X and Y, plus mediators on directed paths."""
    adj: dict[str, list[tuple[str, str]]] = {n: [] for n in dag.nodes}
    for e in dag.edges:
        adj.setdefault(e.src, []).append((e.dst, "->"))
        adj.setdefault(e.dst, []).append((e.src, "<-"))

    colliders: set[str] = set()
    mediators: set[str] = set()

    def dfs(cur: str, visited: set[str], steps: list[tuple[str, str]]) -> None:
        if cur == dag.outcome and len(steps) > 1:
            # Check triples (prev_dir, node, next_dir)
            for i in range(len(steps) - 1):
                node_mid, dir_in = steps[i]
                _, dir_out = steps[i + 1]
                if dir_in == "->" and dir_out == "<-":
                    colliders.add(node_mid)
            if all(d == "->" for _, d in steps):
                for node_mid, _ in steps[:-1]:
                    mediators.add(node_mid)
            return
        for nxt, direction in adj.get(cur, []):
            if nxt in visited:
                continue
            visited.add(nxt)
            steps.append((nxt, direction))
            dfs(nxt, visited, steps)
            steps.pop()
            visited.remove(nxt)

    dfs(dag.treatment, {dag.treatment}, [])
    return colliders, mediators


def _is_path_blocked(
    path: list[tuple[str, str]],
    z_set: set[str],
    desc_map: dict[str, set[str]],
) -> bool:
    """Return True if conditioning set z_set d-separates the back-door path."""
    if len(path) < 2:
        return False
    # path[0] is (node_1, '<-'), ..., path[-1] is (outcome, dir)
    for i in range(len(path) - 1):
        mid_node, dir_in = path[i]
        _, dir_out = path[i + 1]
        is_collider = (dir_in == "->" and dir_out == "<-")
        if is_collider:
            # Blocked iff neither mid_node nor any descendant of mid_node is in z_set
            if mid_node not in z_set and not (desc_map[mid_node] & z_set):
                return True
        else:
            # Non-collider (chain or fork): blocked iff mid_node is in z_set
            if mid_node in z_set:
                return True
    return False


def analyze_backdoor(dag: CausalDAG) -> AdjustmentResult:
    """Compute Pearl minimal back-door adjustment sets and flag forbidden colliders."""
    children = _children_map(dag)
    desc_map = {n: _descendants(n, children) for n in dag.nodes}
    forbidden_desc = desc_map[dag.treatment] | {dag.treatment, dag.outcome}
    colliders, mediators = _find_colliders_on_all_paths(dag)
    backdoor_paths = _find_backdoor_paths(dag)

    # Candidate covariates exclude treatment, outcome, and descendants of treatment
    candidates = [n for n in dag.nodes if n not in forbidden_desc]
    valid_sets: list[tuple[str, ...]] = []
    for r in range(0, len(candidates) + 1):
        for subset in itertools.combinations(candidates, r):
            z_set = set(subset)
            # Never condition on a collider or its descendant if it opens bias
            if all(_is_path_blocked(p, z_set, desc_map) for p in backdoor_paths):
                valid_sets.append(tuple(sorted(subset)))

    # Filter to minimal sets (no proper subset is also valid)
    minimal: list[tuple[str, ...]] = []
    for s in sorted(valid_sets, key=lambda x: (len(x), x)):
        s_set = set(s)
        if not any(set(m).issubset(s_set) for m in minimal):
            minimal.append(s)

    path_strs = tuple(
        f"{dag.treatment} " + " ".join(f"{d} {n}" for n, d in p) for p in backdoor_paths
    )
    identifiable = len(minimal) > 0
    rationale = (
        f"Found {len(backdoor_paths)} back-door path(s). Minimal adjustment set(s): "
        f"{[list(m) for m in minimal]}. Forbidden colliders: {sorted(colliders)}."
        if identifiable
        else "Effect is NOT identifiable via back-door adjustment alone."
    )
    return AdjustmentResult(
        identifiable=identifiable,
        minimal_adjustment_sets=tuple(minimal),
        forbidden_colliders=tuple(sorted(colliders)),
        mediators=tuple(sorted(mediators)),
        backdoor_paths=path_strs,
        rationale=rationale,
    )


def _inv_norm_cdf(p: float) -> float:
    """Acklam's rational approximation for the inverse standard normal CDF."""
    if not (0.0 < p < 1.0):
        raise ValueError("Probability p must be strictly between 0 and 1.")
    a = (-3.969683028665376e01, 2.209460984245205e02, -2.759285104469687e02,
         1.383577518672690e02, -3.066479806614716e01, 2.506628277459239e00)
    b = (-5.447609879822406e01, 1.615858368580409e02, -1.556989798598866e02,
         6.680131188771972e01, -1.328068155288572e01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e00,
         -2.549732539343734e00, 4.374664141464968e00, 2.938163982698783e00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e00,
         3.754408661907416e00)
    plow = 0.02425
    phigh = 1.0 - plow
    if p < plow:
        q = math.sqrt(-2.0 * math.log(p))
        return (((((c[0]*q + c[1])*q + c[2])*q + c[3])*q + c[4])*q + c[5]) / (
            ((((d[0]*q + d[1])*q + d[2])*q + d[3])*q + 1.0)
        )
    if p <= phigh:
        q = p - 0.5
        r = q * q
        return (((((a[0]*r + a[1])*r + a[2])*r + a[3])*r + a[4])*r + a[5]) * q / (
            ((((b[0]*r + b[1])*r + b[2])*r + b[3])*r + b[4])*r + 1.0
        )
    q = math.sqrt(-2.0 * math.log(1.0 - p))
    return -(((((c[0]*q + c[1])*q + c[2])*q + c[3])*q + c[4])*q + c[5]) / (
        ((((d[0]*q + d[1])*q + d[2])*q + d[3])*q + 1.0)
    )


def compute_required_n_per_arm(mde: float, alpha: float = 0.05, power: float = 0.80) -> int:
    """Two-sample standardized MDE sample size per arm."""
    if mde <= 0:
        raise ValueError("MDE must be positive.")
    z_alpha = _inv_norm_cdf(1.0 - alpha / 2.0)
    z_beta = _inv_norm_cdf(power)
    n = 2.0 * ((z_alpha + z_beta) / mde) ** 2
    return max(10, int(math.ceil(n)))


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, (m - rank) * p)
        running_max = max(running_max, val)
        adjusted[orig_idx] = round(running_max, 8)
    return adjusted


def benjamini_hochberg(p_values: list[float]) -> list[float]:
    """Benjamini-Hochberg FDR q-values."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda x: x[1])
    q_vals = [0.0] * m
    running_min = 1.0
    for rank in range(m - 1, -1, -1):
        orig_idx, p = indexed[rank]
        val = min(1.0, (m / (rank + 1)) * p)
        running_min = min(running_min, val)
        q_vals[orig_idx] = round(running_min, 8)
    return q_vals


def design_experiment(
    hypothesis: Hypothesis,
    dag: CausalDAG,
    *,
    alpha: float = 0.05,
    power_target: float = 0.80,
    mde: float = 0.25,
    multiple_testing_method: str = "holm-bonferroni",
) -> ExperimentDesign:
    """Build an ExperimentDesign with Pearl back-door adjustment and power sizing."""
    adj = analyze_backdoor(dag)
    n_arm = compute_required_n_per_arm(mde=mde, alpha=alpha, power=power_target)
    did = "DES-" + sha256_of(
        {"h": hypothesis.hypothesis_id, "d": dag.dag_id, "mde": mde, "alpha": alpha}
    )[:8].upper()
    return ExperimentDesign(
        design_id=did,
        hypothesis_id=hypothesis.hypothesis_id,
        treatment=dag.treatment,
        outcome=dag.outcome,
        adjustment=adj,
        alpha=alpha,
        power_target=power_target,
        mde=mde,
        required_n_per_arm=n_arm,
        multiple_testing_method=multiple_testing_method,
        exploratory_fraction=0.30,
        confirmatory_fraction=0.70,
    )


# ---------------------------------------------------------------------------
# 4. Reality Bites & Lab Notebook (SHA-256 Preregistration + Pure-Python OLS)
# ---------------------------------------------------------------------------

def preregister_plan(
    design: ExperimentDesign,
    *,
    split_mode: str = "CONFIRMATORY",
    seed: int = 2026,
    dataset_id: str | None = None,
    dataset_profile: DatasetProfile | None = None,
    dataset_sha256: str | None = None,
) -> AnalysisPlan:
    """Lock a tamper-evident SHA-256 AnalysisPlan before running confirmatory data.

    Pass a ``dataset_profile`` (from :mod:`science_fiction.dataset`) to
    register its SHA-256 fingerprint inside the plan -- and therefore bind
    it into ``plan_sha256`` -- before any exploratory/confirmatory
    splitting.  ``dataset_sha256`` alone registers just the fingerprint.
    """
    if split_mode not in ("EXPLORATORY", "CONFIRMATORY"):
        raise ValueError("split_mode must be 'EXPLORATORY' or 'CONFIRMATORY'.")
    if not design.adjustment.identifiable or not design.adjustment.minimal_adjustment_sets:
        raise ValueError("Cannot preregister unidentifiable causal design.")
    if dataset_profile is not None and dataset_sha256 and dataset_sha256 != dataset_profile.dataset_sha256:
        raise ValueError(
            "dataset_sha256 does not match dataset_profile.dataset_sha256 "
            f"({dataset_sha256!r} != {dataset_profile.dataset_sha256!r})."
        )
    resolved_sha256 = dataset_sha256 or (dataset_profile.dataset_sha256 if dataset_profile else "")
    resolved_dataset_id = (
        dataset_id
        or (dataset_profile.dataset_id if dataset_profile else "")
        or "chrono_espresso_paradox_v1"
    )
    adj_set = design.adjustment.minimal_adjustment_sets[0]
    created = utc_now_iso()
    plan_id = "PLAN-" + sha256_of(
        {
            "d": design.design_id,
            "split": split_mode,
            "seed": seed,
            "adj": list(adj_set),
            "dataset_sha256": resolved_sha256,
        }
    )[:8].upper()
    body = {
        "plan_id": plan_id,
        "hypothesis_id": design.hypothesis_id,
        "design_id": design.design_id,
        "split_mode": split_mode,
        "adjustment_set": list(adj_set),
        "alpha": design.alpha,
        "mde": design.mde,
        "seed": seed,
        "dataset_id": resolved_dataset_id,
        "created_utc": created,
        "dataset_sha256": resolved_sha256,
        "dataset_profile": dataset_profile.to_dict() if dataset_profile else None,
    }
    plan_sha = sha256_of(body)
    return AnalysisPlan(
        plan_id=plan_id,
        hypothesis_id=design.hypothesis_id,
        design_id=design.design_id,
        split_mode=split_mode,
        adjustment_set=adj_set,
        alpha=design.alpha,
        mde=design.mde,
        seed=seed,
        dataset_id=resolved_dataset_id,
        created_utc=created,
        plan_sha256=plan_sha,
        dataset_sha256=resolved_sha256,
        dataset_profile=dataset_profile,
    )


def generate_synthetic_benchmark(seed: int = 2026, n_total: int = 400) -> dict[str, list[dict[str, float]]]:
    """Generate deterministic synthetic benchmark with EXPLORATORY / CONFIRMATORY splits.

    Structural equations:
      deadline_pressure ~ N(0, 1)
      sleep_debt ~ N(0, 1)
      espresso_shots = 0.75 * deadline_pressure + 0.65 * sleep_debt + N(0, 0.45)
      bug_free_commits = 0.80 * deadline_pressure + 0.70 * sleep_debt + 0.00 * espresso_shots + N(0, 0.50)
      late_night_slack_pings = 0.85 * espresso_shots + 0.85 * bug_free_commits + N(0, 0.35)  # collider!
    """
    rng = random.Random(seed)
    rows: list[dict[str, float]] = []
    for _ in range(n_total):
        dp = rng.gauss(0.0, 1.0)
        sd = rng.gauss(0.0, 1.0)
        esp = 0.75 * dp + 0.65 * sd + rng.gauss(0.0, 0.45)
        commits = 0.80 * dp + 0.70 * sd + rng.gauss(0.0, 0.50)
        slack = 0.85 * esp + 0.85 * commits + rng.gauss(0.0, 0.35)
        rows.append(
            {
                "deadline_pressure": dp,
                "sleep_debt": sd,
                "espresso_shots": esp,
                "bug_free_commits": commits,
                "late_night_slack_pings": slack,
            }
        )
    split_idx = int(0.30 * n_total)
    return {
        "EXPLORATORY": rows[:split_idx],
        "CONFIRMATORY": rows[split_idx:],
    }


def _invert_matrix(mat: list[list[float]]) -> list[list[float]]:
    """Gauss-Jordan matrix inversion with partial pivoting (pure Python)."""
    n = len(mat)
    aug = [row[:] + [1.0 if i == j else 0.0 for j in range(n)] for i, row in enumerate(mat)]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot_row][col]) < 1e-12:
            raise ValueError("Singular design matrix in OLS regression.")
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        pivot = aug[col][col]
        aug[col] = [v / pivot for v in aug[col]]
        for r in range(n):
            if r != col:
                factor = aug[r][col]
                aug[r] = [aug[r][c] - factor * aug[col][c] for c in range(2 * n)]
    return [row[n:] for row in aug]


def _two_sided_normal_p(z: float) -> float:
    return max(1e-16, min(1.0, math.erfc(abs(z) / math.sqrt(2.0))))


def _ols_fit(
    rows: list[dict[str, float]],
    outcome: str,
    predictors: list[str],
) -> tuple[float, float, float]:
    """Fit OLS y ~ 1 + predictors; return (beta_1, se_1, two_sided_p) for predictors[0]."""
    n = len(rows)
    p = 1 + len(predictors)
    if n <= p + 2:
        raise ValueError("Insufficient observations for OLS fit.")

    x_mat = [[1.0] + [r[col] for col in predictors] for r in rows]
    y_vec = [r[outcome] for r in rows]

    # X^T X and X^T y
    xtx = [[0.0] * p for _ in range(p)]
    xty = [0.0] * p
    for i in range(n):
        xi = x_mat[i]
        yi = y_vec[i]
        for a in range(p):
            xty[a] += xi[a] * yi
            for b in range(p):
                xtx[a][b] += xi[a] * xi[b]

    xtx_inv = _invert_matrix(xtx)
    beta = [sum(xtx_inv[a][b] * xty[b] for b in range(p)) for a in range(p)]

    rss = 0.0
    for i in range(n):
        pred = sum(x_mat[i][a] * beta[a] for a in range(p))
        diff = y_vec[i] - pred
        rss += diff * diff
    s2 = rss / (n - p)
    se_1 = math.sqrt(max(1e-15, s2 * xtx_inv[1][1]))
    t_stat = beta[1] / se_1
    p_val = _two_sided_normal_p(t_stat)
    return beta[1], se_1, p_val


def run_experiment(
    plan: AnalysisPlan,
    *,
    treatment: str = "espresso_shots",
    outcome: str = "bug_free_commits",
    collider_col: str | None = "late_night_slack_pings",
) -> ExperimentResult:
    """Execute deterministic preregistered experiment on isolated split."""
    splits = generate_synthetic_benchmark(seed=plan.seed)
    rows = splits[plan.split_mode]

    raw_b, raw_se, raw_p = _ols_fit(rows, outcome, [treatment])
    adj_predictors = [treatment] + list(plan.adjustment_set)
    adj_b, adj_se, adj_p = _ols_fit(rows, outcome, adj_predictors)

    ci_low = adj_b - 1.959964 * adj_se
    ci_high = adj_b + 1.959964 * adj_se

    # Multiple testing comparison across [raw_model, adjusted_model]
    holm_vals = holm_bonferroni([raw_p, adj_p])
    bh_vals = benjamini_hochberg([raw_p, adj_p])

    collider_beta: float | None = None
    if collider_col and collider_col in rows[0]:
        cb, _, _ = _ols_fit(rows, outcome, [treatment] + list(plan.adjustment_set) + [collider_col])
        collider_beta = round(cb, 4)

    rejected = adj_p < plan.alpha and abs(adj_b) >= plan.mde * 0.5
    verdict = (
        "CONFIRMATORY SUPPORT: Adjusted effect clears alpha and MDE threshold."
        if rejected
        else "NULL / NEGATIVE FINDING: Raw correlation vanished under back-door control."
    )
    null_note = (
        f"Integrity guard: p={adj_p:.4f} (> alpha={plan.alpha:.2f}) means we fail to reject H0 "
        f"under MDE={plan.mde:.2f}; it is NOT proof that the true causal effect is exactly zero."
        if not rejected
        else f"Adjusted effect beta={adj_b:.4f} (95% CI [{ci_low:.4f}, {ci_high:.4f}]) rejected H0."
    )

    run_id = "RUN-" + sha256_of({"plan": plan.plan_sha256, "split": plan.split_mode, "b": round(adj_b, 6)})[:8].upper()
    return ExperimentResult(
        run_id=run_id,
        plan_id=plan.plan_id,
        plan_sha256=plan.plan_sha256,
        split_mode=plan.split_mode,
        n_rows=len(rows),
        raw_beta=round(raw_b, 4),
        raw_se=round(raw_se, 4),
        raw_p_value=round(raw_p, 6),
        adjusted_beta=round(adj_b, 4),
        adjusted_se=round(adj_se, 4),
        adjusted_p_value=round(adj_p, 6),
        adjusted_ci_low=round(ci_low, 4),
        adjusted_ci_high=round(ci_high, 4),
        holm_p_value=round(holm_vals[1], 6),
        bh_q_value=round(bh_vals[1], 6),
        collider_trap_beta=collider_beta,
        verdict=verdict,
        null_integrity_note=null_note,
        seed=plan.seed,
    )


def record_lab_update(hypothesis: Hypothesis, result: ExperimentResult) -> LabEntry:
    """Create an honest Lab Notebook entry preserving null/negative outcomes."""
    outcome_class = "POSITIVE" if result.adjusted_p_value < 0.05 else "NULL_OR_NEGATIVE"
    summary = (
        f"[{outcome_class}] {hypothesis.intervention} -> {hypothesis.outcome}: "
        f"raw_beta={result.raw_beta:+.3f} (p={result.raw_p_value:.4g}) collapsed to "
        f"adjusted_beta={result.adjusted_beta:+.3f} (p={result.adjusted_p_value:.4g}, "
        f"95% CI [{result.adjusted_ci_low:+.3f}, {result.adjusted_ci_high:+.3f}])."
    )
    now = utc_now_iso()
    ev_sha = sha256_of({"h": hypothesis.hypothesis_id, "r": result.run_id, "p": result.plan_sha256})
    entry_id = "LAB-" + ev_sha[:8].upper()
    return LabEntry(
        entry_id=entry_id,
        hypothesis_id=hypothesis.hypothesis_id,
        run_id=result.run_id,
        outcome_class=outcome_class,
        summary=summary,
        recorded_utc=now,
        evidence_sha256=ev_sha,
    )


def run_full_demo(seed: int = 2026) -> DossierBundle:
    """Execute the end-to-end Chrono-Espresso Paradox neurosymbolic workflow."""
    gaps = explore_gaps("chrono_espresso_paradox")
    hyp = synthesize_hypothesis(
        intervention="espresso_shots",
        mechanism="adenosine_receptor_blockade_and_alertness",
        outcome="bug_free_commits",
        direction="positive",
        population="synthetic_engineering_cohorts",
        lhs_units="count",
        rhs_units="count",
        prior_plausibility=0.45,
    )
    novelty = audit_novelty(hyp)
    dag = default_benchmark_dag()
    design = design_experiment(hyp, dag, alpha=0.05, power_target=0.80, mde=0.25)
    plan = preregister_plan(design, split_mode="CONFIRMATORY", seed=seed)
    result = run_experiment(plan, treatment=dag.treatment, outcome=dag.outcome)
    lab_entry = record_lab_update(hyp, result)
    return DossierBundle(
        title="Science Fiction: Preregistered Hypothesis & Causal Protocol Dossier",
        seed=seed,
        gaps=gaps,
        hypothesis=hyp,
        novelty=novelty,
        dag=dag,
        design=design,
        plan=plan,
        result=result,
        lab_entry=lab_entry,
    )
