"""Zero-dependency CSV profiler, optional Parquet profiler, and SHA-256 registry helpers.

The profiler is stdlib-only for CSV (``csv`` module) and in-memory rows.
Parquet support is optional: it is used only when the ``pyarrow`` extra is
installed (``pip install science-fiction[parquet]``) and otherwise raises a
clear :class:`ImportError`.  Every profile carries a SHA-256 ``dataset_sha256``
fingerprint that can be registered inside an ``AnalysisPlan`` (see
:func:`science_fiction.engine.preregister_plan`) before any
exploratory/confirmatory splitting happens.

Fingerprint definition:

* File-backed datasets (CSV / Parquet): SHA-256 of the raw file bytes,
  streamed in chunks.  Changing any byte changes the fingerprint.
* In-memory rows (:func:`profile_rows` / :func:`profile_tabular`): SHA-256
  of the canonical JSON payload of the column names and normalized rows,
  where missing cells are represented as ``null``.
"""

from __future__ import annotations

import csv
import hashlib
import math
import re
import statistics
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from .models import AnalysisPlan, ColumnProfile, DatasetProfile
from .storage import sha256_of

__all__ = [
    "MISSING_TOKENS",
    "compute_file_sha256",
    "fingerprint_dataset_file",
    "profile_csv",
    "profile_dataset",
    "profile_parquet",
    "profile_rows",
    "profile_tabular",
    "verify_dataset_against_plan",
    "assert_dataset_matches_plan",
]

MISSING_TOKENS = frozenset({"", "na", "n/a", "null", "none", "nan", "."})

_INT_RE = re.compile(r"^[+-]?\d+$")
_BOOL_TOKENS = frozenset({"true", "false"})
_TOP_VALUES_LIMIT = 5


def _normalize_cell(value: Any) -> str | None:
    """Return the stripped string form of a cell, or None when it is missing."""
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and math.isnan(value):
        return None
    text = str(value).strip()
    if text.lower() in MISSING_TOKENS:
        return None
    return text


def _classify_token(text: str) -> str:
    if text.lower() in _BOOL_TOKENS:
        return "boolean"
    if _INT_RE.match(text):
        return "integer"
    try:
        number = float(text)
    except ValueError:
        return "string"
    return "number" if math.isfinite(number) else "string"


def _summarize_column(name: str, cells: list[str | None]) -> ColumnProfile:
    total = len(cells)
    present = [c for c in cells if c is not None]
    missing = total - len(present)
    missing_rate = round(missing / total, 6) if total else 0.0
    distinct = len(set(present))

    kinds = {_classify_token(c) for c in present}
    if not present:
        inferred_type = "empty"
    elif kinds == {"boolean"}:
        inferred_type = "boolean"
    elif kinds == {"integer"}:
        inferred_type = "integer"
    elif kinds <= {"integer", "number"}:
        inferred_type = "number"
    else:
        inferred_type = "string"

    numeric_stats: dict[str, float | None] = {
        "min_value": None,
        "max_value": None,
        "mean": None,
        "median": None,
        "std": None,
    }
    top_values: tuple[tuple[str, int], ...] = ()
    if inferred_type in ("integer", "number") and present:
        numbers = [float(c) for c in present]
        numeric_stats = {
            "min_value": round(min(numbers), 6),
            "max_value": round(max(numbers), 6),
            "mean": round(statistics.fmean(numbers), 6),
            "median": round(float(statistics.median(numbers)), 6),
            "std": round(float(statistics.pstdev(numbers)) if len(numbers) > 1 else 0.0, 6),
        }
    elif present:
        counts = Counter(present)
        top_values = tuple(
            sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:_TOP_VALUES_LIMIT]
        )

    return ColumnProfile(
        name=name,
        inferred_type=inferred_type,
        total_count=total,
        non_missing_count=len(present),
        missing_count=missing,
        missing_rate=missing_rate,
        distinct_count=distinct,
        top_values=top_values,
        **numeric_stats,  # type: ignore[arg-type]
    )


def compute_file_sha256(path: str | Path) -> str:
    """Stream a file and return its SHA-256 hex digest."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


# Alias with the other intuitive name.
fingerprint_dataset_file = compute_file_sha256


def _validate_columns(columns: Sequence[str]) -> list[str]:
    names = [str(c).strip() for c in columns]
    if not names:
        raise ValueError("Dataset must have at least one column.")
    if any(not n for n in names):
        raise ValueError("Dataset column names must not be empty.")
    seen: set[str] = set()
    duplicates: list[str] = []
    for name in names:
        if name in seen and name not in duplicates:
            duplicates.append(name)
        seen.add(name)
    if duplicates:
        raise ValueError(f"Duplicate column name(s): {duplicates}.")
    return names


def profile_tabular(
    columns: Sequence[str],
    rows: Iterable[Sequence[Any]],
    *,
    dataset_id: str = "",
    source_path: str = "",
    format: str = "memory",
    dataset_sha256: str | None = None,
) -> DatasetProfile:
    """Profile already-materialized tabular rows.

    ``rows`` is an iterable of row sequences aligned with ``columns``.
    Short rows are padded with missing values; long rows raise ``ValueError``.
    """
    names = _validate_columns(columns)
    normalized_rows: list[list[str | None]] = []
    for idx, row in enumerate(rows):
        cells = [_normalize_cell(v) for v in row]
        if len(cells) > len(names):
            raise ValueError(
                f"Row {idx} has {len(cells)} fields but the header defines "
                f"{len(names)} column(s): {names}."
            )
        if len(cells) < len(names):
            cells.extend([None] * (len(names) - len(cells)))
        normalized_rows.append(cells)

    column_profiles = tuple(
        _summarize_column(name, [row[i] for row in normalized_rows])
        for i, name in enumerate(names)
    )
    if dataset_sha256 is None:
        dataset_sha256 = sha256_of(
            {"format": format, "columns": names, "rows": normalized_rows}
        )
    return DatasetProfile(
        dataset_id=dataset_id or "in_memory_dataset",
        source_path=source_path,
        format=format,
        n_rows=len(normalized_rows),
        n_columns=len(names),
        columns=column_profiles,
        dataset_sha256=dataset_sha256,
    )


def profile_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    dataset_id: str = "",
    columns: Sequence[str] | None = None,
) -> DatasetProfile:
    """Profile a sequence of mapping rows (e.g. ``dict`` records)."""
    if columns is None:
        inferred: list[str] = []
        for row in rows:
            for key in row:
                if key not in inferred:
                    inferred.append(str(key))
        columns = inferred
    names = _validate_columns(columns)
    materialized = [[row.get(name) for name in names] for row in rows]
    return profile_tabular(names, materialized, dataset_id=dataset_id)


def profile_csv(
    path: str | Path,
    *,
    dataset_id: str | None = None,
    delimiter: str = ",",
    encoding: str = "utf-8-sig",
) -> DatasetProfile:
    """Profile a CSV file with zero third-party dependencies.

    Computes per-column type inference, missingness counts/rates, distinct
    counts, numeric summaries (min/max/mean/median/std), top values for
    non-numeric columns, and a SHA-256 fingerprint of the raw file bytes.
    Missing tokens (case-insensitive) are: empty, ``na``, ``n/a``, ``null``,
    ``none``, ``nan`` and ``.``.
    """
    src = Path(path)
    if not src.is_file():
        raise FileNotFoundError(f"Dataset file not found: {src}")
    if src.suffix.lower() == ".tsv":
        delimiter = "\t"

    with src.open(newline="", encoding=encoding) as fh:
        reader = csv.reader(fh, delimiter=delimiter)
        try:
            header = next(reader)
        except StopIteration:
            raise ValueError(f"Empty CSV file (no header row): {src}") from None
        names = _validate_columns(header)
        raw_rows: list[list[Any]] = []
        for line_no, row in enumerate(reader, start=2):
            if not row or all(not str(c).strip() for c in row):
                continue  # skip blank lines
            if len(row) > len(names):
                raise ValueError(
                    f"Line {line_no} has {len(row)} fields but the header defines "
                    f"{len(names)} column(s): {names}."
                )
            raw_rows.append(list(row))

    return profile_tabular(
        names,
        raw_rows,
        dataset_id=dataset_id or src.stem,
        source_path=str(src),
        format="csv",
        dataset_sha256=compute_file_sha256(src),
    )


def profile_parquet(
    path: str | Path,
    *,
    dataset_id: str | None = None,
) -> DatasetProfile:
    """Profile a Parquet file. Optional: requires the ``pyarrow`` extra.

    Install with ``pip install science-fiction[parquet]``.  Without pyarrow
    this raises :class:`ImportError` with an install hint; the CSV profiler
    remains fully available with zero dependencies.
    """
    try:
        import pyarrow.parquet as pq  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportError(
            "Parquet support is optional and requires pyarrow. "
            "Install it with: pip install \"science-fiction[parquet]\" "
            "(or pip install pyarrow). CSV profiling needs no extra packages."
        ) from exc

    src = Path(path)
    if not src.is_file():
        raise FileNotFoundError(f"Dataset file not found: {src}")
    table = pq.read_table(src)
    names = _validate_columns(list(table.schema.names))
    columns_data = [table.column(name).to_pylist() for name in names]
    raw_rows = [
        [columns_data[col_idx][row_idx] for col_idx in range(len(names))]
        for row_idx in range(table.num_rows)
    ]
    return profile_tabular(
        names,
        raw_rows,
        dataset_id=dataset_id or src.stem,
        source_path=str(src),
        format="parquet",
        dataset_sha256=compute_file_sha256(src),
    )


def profile_dataset(
    path: str | Path,
    *,
    dataset_id: str | None = None,
    delimiter: str = ",",
) -> DatasetProfile:
    """Profile a dataset file, dispatching on suffix (``.csv``/``.tsv``/``.parquet``/``.pq``)."""
    src = Path(path)
    suffix = src.suffix.lower()
    if suffix in (".parquet", ".pq"):
        return profile_parquet(src, dataset_id=dataset_id)
    if suffix in (".csv", ".tsv", ".txt"):
        return profile_csv(src, dataset_id=dataset_id, delimiter=delimiter)
    raise ValueError(
        f"Unsupported dataset format for {src} (suffix {suffix!r}). "
        "Expected a .csv, .tsv, .parquet or .pq file."
    )


def verify_dataset_against_plan(plan: AnalysisPlan, profile: DatasetProfile) -> bool:
    """Return True when ``profile`` fingerprint matches the one in ``plan``."""
    return bool(plan.dataset_sha256) and plan.dataset_sha256 == profile.dataset_sha256


def assert_dataset_matches_plan(plan: AnalysisPlan, profile: DatasetProfile) -> None:
    """Raise ``ValueError`` when ``profile`` is not the dataset sealed in ``plan``."""
    if not plan.dataset_sha256:
        raise ValueError(
            f"Plan {plan.plan_id} has no registered dataset_sha256 fingerprint; "
            "preregister it with a DatasetProfile before splitting."
        )
    if plan.dataset_sha256 != profile.dataset_sha256:
        raise ValueError(
            f"Dataset fingerprint mismatch: plan {plan.plan_id} seals "
            f"{plan.dataset_sha256} but profile {profile.dataset_id!r} has "
            f"{profile.dataset_sha256}. Refusing to mix datasets."
        )
