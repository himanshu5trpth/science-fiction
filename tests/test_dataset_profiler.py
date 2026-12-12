"""Unit tests for the CSV/Parquet profiler and SHA-256 dataset registry."""

from __future__ import annotations

import hashlib
import io
import json
import math
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from science_fiction.cli import main as cli_main
from science_fiction.dataset import (
    assert_dataset_matches_plan,
    compute_file_sha256,
    profile_csv,
    profile_dataset,
    profile_parquet,
    profile_rows,
    verify_dataset_against_plan,
)
from science_fiction.engine import (
    default_benchmark_dag,
    design_experiment,
    preregister_plan,
    synthesize_hypothesis,
)
from science_fiction.storage import LabNotebookStore

SAMPLE_CSV = (
    "age,score,active,city,notes\n"
    "10,1.5,true,Oslo,NA\n"
    "20,2.5,false,Oslo,\n"
    ",4.5,true,Bergen,null\n"
    "40,,true,Oslo,hello\n"
)


def _write(tmp: str, name: str, text: str) -> Path:
    path = Path(tmp) / name
    path.write_text(text, encoding="utf-8")
    return path


class TestCSVProfiler(unittest.TestCase):
    def test_column_summaries_and_missingness(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile = profile_csv(_write(tmp, "people.csv", SAMPLE_CSV))
        self.assertEqual(profile.dataset_id, "people")
        self.assertEqual(profile.format, "csv")
        self.assertEqual(profile.n_rows, 4)
        self.assertEqual(profile.n_columns, 5)
        self.assertEqual(
            [c.name for c in profile.columns], ["age", "score", "active", "city", "notes"]
        )

        age = profile.column("age")
        self.assertEqual(age.inferred_type, "integer")
        self.assertEqual(age.missing_count, 1)
        self.assertEqual(age.missing_rate, 0.25)
        self.assertEqual(age.non_missing_count, 3)
        self.assertEqual(age.distinct_count, 3)
        self.assertEqual(age.min_value, 10.0)
        self.assertEqual(age.max_value, 40.0)
        self.assertAlmostEqual(age.mean, 70.0 / 3.0, places=5)
        self.assertEqual(age.median, 20.0)

        score = profile.column("score")
        self.assertEqual(score.inferred_type, "number")
        self.assertEqual(score.missing_rate, 0.25)
        self.assertAlmostEqual(score.mean, (1.5 + 2.5 + 4.5) / 3.0, places=6)

        active = profile.column("active")
        self.assertEqual(active.inferred_type, "boolean")
        self.assertEqual(active.missing_count, 0)
        self.assertEqual(active.top_values, (("true", 3), ("false", 1)))

        city = profile.column("city")
        self.assertEqual(city.inferred_type, "string")
        self.assertEqual(city.distinct_count, 2)
        self.assertEqual(city.top_values[0], ("Oslo", 3))
        self.assertIsNone(city.mean)

        notes = profile.column("notes")
        # "NA", "" and "null" are missing; only "hello" remains.
        self.assertEqual(notes.missing_count, 3)
        self.assertEqual(notes.missing_rate, 0.75)
        self.assertEqual(notes.non_missing_count, 1)

    def test_fingerprint_matches_file_bytes_and_changes_with_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "people.csv", SAMPLE_CSV)
            profile = profile_csv(path)
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(profile.dataset_sha256, expected)
            self.assertEqual(compute_file_sha256(path), expected)

            path.write_text(SAMPLE_CSV.replace("Oslo", "Tromso", 1), encoding="utf-8")
            changed = profile_csv(path)
            self.assertNotEqual(changed.dataset_sha256, profile.dataset_sha256)

    def test_profile_rows_treats_nan_and_none_as_missing(self) -> None:
        profile = profile_rows(
            [
                {"x": 1, "label": "a"},
                {"x": float("nan"), "label": None},
                {"x": 3, "label": "a"},
            ],
            dataset_id="rows_ds",
        )
        x = profile.column("x")
        self.assertEqual(x.inferred_type, "integer")
        self.assertEqual(x.missing_count, 1)
        self.assertAlmostEqual(x.missing_rate, 1.0 / 3.0, places=5)
        self.assertAlmostEqual(profile.column("label").missing_rate, 1.0 / 3.0, places=5)
        self.assertEqual(profile.dataset_id, "rows_ds")
        # Fingerprint is content-derived: same rows, same fingerprint.
        again = profile_rows(
            [{"x": 1, "label": "a"}, {"x": float("nan"), "label": None}, {"x": 3, "label": "a"}]
        )
        self.assertEqual(again.dataset_sha256, profile.dataset_sha256)
        self.assertTrue(math.isfinite(profile.dataset_sha256.count("a") or 0))

    def test_rejects_missing_empty_duplicate_and_ragged_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                profile_csv(Path(tmp) / "nope.csv")
            with self.assertRaises(ValueError):
                profile_csv(_write(tmp, "empty.csv", ""))
            with self.assertRaises(ValueError):
                profile_csv(_write(tmp, "dup.csv", "a,a\n1,2\n"))
            with self.assertRaises(ValueError):
                profile_csv(_write(tmp, "ragged.csv", "a,b\n1,2,3\n"))
            with self.assertRaises(ValueError):
                profile_dataset(_write(tmp, "data.json", "{}\n"))

    def test_header_only_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile = profile_csv(_write(tmp, "header.csv", "a,b\n"))
        self.assertEqual(profile.n_rows, 0)
        for col in profile.columns:
            self.assertEqual(col.inferred_type, "empty")
            self.assertEqual(col.missing_rate, 0.0)
            self.assertIsNone(col.mean)


class TestParquetOptional(unittest.TestCase):
    def test_parquet_requires_pyarrow_when_absent(self) -> None:
        try:
            import pyarrow  # noqa: F401
        except ImportError:
            with tempfile.TemporaryDirectory() as tmp:
                fake = _write(tmp, "data.parquet", "not really parquet")
                with self.assertRaises(ImportError) as ctx:
                    profile_parquet(fake)
                self.assertIn("pyarrow", str(ctx.exception))
                self.assertIn("science-fiction[parquet]", str(ctx.exception))
        else:  # pragma: no cover - exercised only where pyarrow is installed
            import pyarrow as pa
            import pyarrow.parquet as pq

            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "data.parquet"
                table = pa.table({"n": [1, 2, None], "s": ["a", "b", "a"]})
                pq.write_table(table, path)
                profile = profile_dataset(path)
                self.assertEqual(profile.format, "parquet")
                self.assertEqual(profile.n_rows, 3)
                n_col = profile.column("n")
                self.assertEqual(n_col.inferred_type, "integer")
                self.assertEqual(n_col.missing_count, 1)
                self.assertEqual(n_col.mean, 1.5)
                self.assertEqual(profile.dataset_sha256, compute_file_sha256(path))


class TestAnalysisPlanRegistry(unittest.TestCase):
    def _design(self):
        dag = default_benchmark_dag()
        hyp = synthesize_hypothesis("espresso_shots", "alertness", "bug_free_commits")
        return design_experiment(hyp, dag)

    def test_fingerprint_registered_inside_plan_and_bound_into_plan_hash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile = profile_csv(_write(tmp, "people.csv", SAMPLE_CSV))
        plan = preregister_plan(self._design(), seed=42, dataset_profile=profile)
        self.assertEqual(plan.dataset_sha256, profile.dataset_sha256)
        self.assertEqual(plan.dataset_profile, profile)
        self.assertEqual(plan.dataset_id, "people")
        self.assertTrue(verify_dataset_against_plan(plan, profile))
        assert_dataset_matches_plan(plan, profile)  # must not raise

        # A different dataset must not verify against the sealed plan.
        other = profile_rows([{"age": 99}], dataset_id="other")
        self.assertFalse(verify_dataset_against_plan(plan, other))
        with self.assertRaises(ValueError):
            assert_dataset_matches_plan(plan, other)

        # Mismatched explicit fingerprint + profile is rejected up front.
        with self.assertRaises(ValueError):
            preregister_plan(
                self._design(), dataset_profile=profile, dataset_sha256="0" * 64
            )

    def test_plan_without_dataset_keeps_legacy_defaults(self) -> None:
        plan = preregister_plan(self._design(), seed=42)
        self.assertEqual(plan.dataset_sha256, "")
        self.assertIsNone(plan.dataset_profile)
        self.assertEqual(plan.dataset_id, "chrono_espresso_paradox_v1")
        self.assertFalse(
            verify_dataset_against_plan(plan, profile_rows([{"a": 1}]))
        )

    def test_storage_registry_roundtrip_and_tamper_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            profile = profile_csv(_write(tmp, "people.csv", SAMPLE_CSV))
            plan = preregister_plan(self._design(), seed=7, dataset_profile=profile)
            store = LabNotebookStore(Path(tmp) / "lab.sqlite3")
            store.record_dataset_profile(profile)
            store.record_plan(plan)

            fetched = store.get_dataset_profile(profile.dataset_sha256)
            self.assertEqual(fetched, profile)
            self.assertEqual(store.find_dataset_profile("people"), profile)

            fetched_plan = store.get_plan(plan.plan_id)
            self.assertIsNotNone(fetched_plan)
            assert fetched_plan is not None
            self.assertEqual(fetched_plan.dataset_sha256, profile.dataset_sha256)
            self.assertEqual(fetched_plan.dataset_profile, profile)

            report = store.verify_integrity()
            self.assertTrue(report["ok"], report)
            self.assertEqual(report["datasets_checked"], 1)
            self.assertEqual(report["plans_checked"], 1)


class TestCLIProfile(unittest.TestCase):
    def test_cli_profile_json_and_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "people.csv", SAMPLE_CSV)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["--format", "json", "profile", str(path)])
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["n_rows"], 4)
            self.assertEqual(payload["dataset_sha256"], compute_file_sha256(path))
            age = next(c for c in payload["columns"] if c["name"] == "age")
            self.assertEqual(age["missing_rate"], 0.25)

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main(["profile", str(path)])
            self.assertEqual(rc2, 0)
            self.assertIn("age:", buf2.getvalue())
            self.assertIn(payload["dataset_sha256"], buf2.getvalue())

    def test_cli_preregister_with_dataset_seals_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = _write(tmp, "people.csv", SAMPLE_CSV)
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(
                    ["--format", "json", "--dry-run", "preregister", "--dataset", str(path)]
                )
            self.assertEqual(rc, 0)
            payload = json.loads(buf.getvalue())
            self.assertEqual(payload["plan"]["dataset_sha256"], compute_file_sha256(path))
            self.assertEqual(payload["plan"]["dataset_id"], "people")
            self.assertIsNotNone(payload["plan"]["dataset_profile"])


if __name__ == "__main__":
    unittest.main()
