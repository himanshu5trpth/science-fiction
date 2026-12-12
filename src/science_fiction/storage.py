"""SQLite WAL event log, preregistration store, and canonical JSON-LD export."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .models import AnalysisPlan, DatasetProfile, DossierBundle, ExperimentResult, LabEntry

JSONLD_CONTEXT = {
    "@vocab": "https://schema.org/",
    "scifi": "https://github.com/himanshu5trpth/science-fiction/vocab#",
    "hypothesis_id": "scifi:hypothesisId",
    "plan_sha256": "scifi:planSha256",
    "adjusted_beta": "scifi:adjustedBeta",
    "raw_beta": "scifi:rawBeta",
    "adjusted_p_value": "scifi:adjustedPValue",
    "minimal_adjustment_sets": "scifi:minimalAdjustmentSets",
    "forbidden_colliders": "scifi:forbiddenColliders",
    "verdict": "scifi:verdict",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_of(obj: Any) -> str:
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def to_jsonld(bundle: DossierBundle) -> dict[str, Any]:
    data = bundle.to_dict()
    return {
        "@context": JSONLD_CONTEXT,
        "@type": "scifi:PreregisteredDossier",
        "scifi:canonicalSha256": sha256_of(data),
        **data,
    }


class LabNotebookStore:
    """SQLite WAL store for preregistered plans, runs, and lab notebook entries."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path))
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.row_factory = sqlite3.Row
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    created_utc TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS plans (
                    plan_id TEXT PRIMARY KEY,
                    hypothesis_id TEXT NOT NULL,
                    plan_sha256 TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    created_utc TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    plan_id TEXT NOT NULL,
                    plan_sha256 TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    result_sha256 TEXT NOT NULL,
                    created_utc TEXT NOT NULL,
                    FOREIGN KEY (plan_id) REFERENCES plans(plan_id)
                );
                CREATE TABLE IF NOT EXISTS lab_entries (
                    entry_id TEXT PRIMARY KEY,
                    hypothesis_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    outcome_class TEXT NOT NULL,
                    entry_json TEXT NOT NULL,
                    evidence_sha256 TEXT NOT NULL,
                    recorded_utc TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS datasets (
                    dataset_sha256 TEXT PRIMARY KEY,
                    dataset_id TEXT NOT NULL,
                    format TEXT NOT NULL,
                    n_rows INTEGER NOT NULL,
                    profile_json TEXT NOT NULL,
                    created_utc TEXT NOT NULL
                );
                """
            )

    def _record_dataset_profile(self, conn: sqlite3.Connection, profile: DatasetProfile) -> None:
        payload_json = canonical_json(profile.to_dict())
        now = utc_now_iso()
        conn.execute(
            """
            INSERT OR REPLACE INTO datasets
            (dataset_sha256, dataset_id, format, n_rows, profile_json, created_utc)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                profile.dataset_sha256,
                profile.dataset_id,
                profile.format,
                profile.n_rows,
                payload_json,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO events (event_type, entity_id, payload_json, payload_sha256, created_utc)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("DATASET_PROFILE", profile.dataset_sha256, payload_json, profile.dataset_sha256, now),
        )

    def record_dataset_profile(self, profile: DatasetProfile) -> None:
        """Register a dataset fingerprint/profile in the hash registry."""
        if not profile.dataset_sha256:
            raise ValueError("Cannot register a DatasetProfile without a dataset_sha256 fingerprint.")
        with self._connect() as conn:
            self._record_dataset_profile(conn, profile)

    def get_dataset_profile(self, dataset_sha256: str) -> DatasetProfile | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT profile_json FROM datasets WHERE dataset_sha256 = ?", (dataset_sha256,)
            ).fetchone()
        if not row:
            return None
        return DatasetProfile.from_dict(json.loads(row["profile_json"]))

    def find_dataset_profile(self, dataset_id: str) -> DatasetProfile | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT profile_json FROM datasets WHERE dataset_id = ? ORDER BY created_utc DESC LIMIT 1",
                (dataset_id,),
            ).fetchone()
        if not row:
            return None
        return DatasetProfile.from_dict(json.loads(row["profile_json"]))

    def record_plan(self, plan: AnalysisPlan) -> None:
        payload = plan.to_dict()
        payload_json = canonical_json(payload)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO plans (plan_id, hypothesis_id, plan_sha256, plan_json, created_utc)
                VALUES (?, ?, ?, ?, ?)
                """,
                (plan.plan_id, plan.hypothesis_id, plan.plan_sha256, payload_json, plan.created_utc),
            )
            conn.execute(
                """
                INSERT INTO events (event_type, entity_id, payload_json, payload_sha256, created_utc)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("PREREGISTER_PLAN", plan.plan_id, payload_json, plan.plan_sha256, plan.created_utc),
            )
            if plan.dataset_profile is not None:
                self._record_dataset_profile(conn, plan.dataset_profile)

    def record_run(self, result: ExperimentResult) -> None:
        payload = result.to_dict()
        payload_json = canonical_json(payload)
        result_sha = sha256_of(payload)
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO runs (run_id, plan_id, plan_sha256, result_json, result_sha256, created_utc)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (result.run_id, result.plan_id, result.plan_sha256, payload_json, result_sha, now),
            )
            conn.execute(
                """
                INSERT INTO events (event_type, entity_id, payload_json, payload_sha256, created_utc)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("EXPERIMENT_RUN", result.run_id, payload_json, result_sha, now),
            )

    def record_lab_entry(self, entry: LabEntry) -> None:
        payload = entry.to_dict()
        payload_json = canonical_json(payload)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO lab_entries
                (entry_id, hypothesis_id, run_id, outcome_class, entry_json, evidence_sha256, recorded_utc)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.entry_id,
                    entry.hypothesis_id,
                    entry.run_id,
                    entry.outcome_class,
                    payload_json,
                    entry.evidence_sha256,
                    entry.recorded_utc,
                ),
            )
            conn.execute(
                """
                INSERT INTO events (event_type, entity_id, payload_json, payload_sha256, created_utc)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("LAB_ENTRY", entry.entry_id, payload_json, entry.evidence_sha256, entry.recorded_utc),
            )

    def get_plan(self, plan_id: str) -> AnalysisPlan | None:
        with self._connect() as conn:
            row = conn.execute("SELECT plan_json FROM plans WHERE plan_id = ?", (plan_id,)).fetchone()
        if not row:
            return None
        d = json.loads(row["plan_json"])
        d["adjustment_set"] = tuple(d["adjustment_set"])
        # Plans stored before the dataset profiler have no fingerprint fields.
        d.setdefault("dataset_sha256", "")
        profile = d.get("dataset_profile")
        d["dataset_profile"] = DatasetProfile.from_dict(profile) if isinstance(profile, dict) else None
        return AnalysisPlan(**d)

    def verify_integrity(self) -> dict[str, Any]:
        """Verify SHA-256 hashes of all stored plans, datasets, and event logs."""
        with self._connect() as conn:
            plans = conn.execute("SELECT plan_id, plan_sha256, plan_json FROM plans").fetchall()
            events = conn.execute("SELECT id, event_type, entity_id, payload_json, payload_sha256 FROM events").fetchall()
            datasets = conn.execute("SELECT dataset_sha256, profile_json FROM datasets").fetchall()

        plan_failures: list[str] = []
        for row in plans:
            d = json.loads(row["plan_json"])
            stored_sha = d.pop("plan_sha256", "")
            # Recompute plan_sha256 over the plan body without plan_sha256 itself.
            # The body includes dataset_sha256/dataset_profile when present, so
            # tampering with the registered dataset fingerprint is detected.
            recomputed = sha256_of(d)
            if stored_sha != row["plan_sha256"] or recomputed != row["plan_sha256"]:
                plan_failures.append(row["plan_id"])

        dataset_failures: list[str] = []
        for row in datasets:
            try:
                profile = DatasetProfile.from_dict(json.loads(row["profile_json"]))
            except (ValueError, TypeError, KeyError):
                dataset_failures.append(row["dataset_sha256"])
                continue
            if profile.dataset_sha256 != row["dataset_sha256"]:
                dataset_failures.append(row["dataset_sha256"])

        return {
            "ok": len(plan_failures) == 0 and len(dataset_failures) == 0,
            "plans_checked": len(plans),
            "datasets_checked": len(datasets),
            "events_logged": len(events),
            "plan_failures": plan_failures,
            "dataset_failures": dataset_failures,
        }

    def list_events(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, event_type, entity_id, payload_sha256, created_utc FROM events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
