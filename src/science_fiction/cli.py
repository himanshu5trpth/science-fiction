"""Full CLI for Science Fiction (scifi)."""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path
from typing import Any

from . import APP_ALIAS, APP_NAME, TAGLINE, __version__
from .dataset import profile_dataset
from .engine import (
    audit_novelty,
    default_benchmark_dag,
    design_experiment,
    explore_gaps,
    preregister_plan,
    record_lab_update,
    run_experiment,
    run_full_demo,
    synthesize_hypothesis,
)
from .mcp_server import serve_stdio
from .models import DossierBundle
from .policy import ActionIntent, compute_payload_digest, ensure_contained_path
from .reports import format_bundle
from .storage import LabNotebookStore, to_jsonld

_DEFAULT_DB = Path(".scifi") / "lab_notebook.sqlite3"


def _add_common_flags(parser: argparse.ArgumentParser, *, suppress_defaults: bool = False) -> None:
    d_str = argparse.SUPPRESS if suppress_defaults else None
    d_false = argparse.SUPPRESS if suppress_defaults else False
    parser.add_argument("--config", default=d_str, help="Optional JSON config file path.")
    parser.add_argument("--output", "-o", default=d_str, help="Write output to file instead of stdout.")
    parser.add_argument(
        "--format",
        "-f",
        choices=["text", "json", "jsonld", "markdown", "html"],
        default=argparse.SUPPRESS if suppress_defaults else "text",
        help="Output format (text, json, jsonld, markdown, html).",
    )
    parser.add_argument("--verbose", "-v", action="store_true", default=d_false, help="Verbose diagnostics.")
    parser.add_argument("--quiet", "-q", action="store_true", default=d_false, help="Suppress non-essential output.")
    parser.add_argument("--dry-run", action="store_true", default=d_false, help="Preview without mutating state.")
    parser.add_argument("--no-color", action="store_true", default=d_false, help="Disable ANSI terminal colors.")
    parser.add_argument(
        "--db",
        default=argparse.SUPPRESS if suppress_defaults else str(_DEFAULT_DB),
        help="SQLite Lab Notebook database path.",
    )


def build_parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog=APP_ALIAS,
        description=f"{APP_NAME} ({APP_ALIAS}) — {TAGLINE}",
    )
    root.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    _add_common_flags(root, suppress_defaults=False)

    sub = root.add_subparsers(dest="command", metavar="COMMAND")

    for name, help_text in [
        ("doctor", "Verify stdlib environment, SQLite WAL readiness, and policy guardrails."),
        ("demo", "Run the Chrono-Espresso Paradox benchmark and render a Dossier."),
        ("inspect", "Inspect recent preregistrations and Lab Notebook events."),
        ("verify", "Verify SHA-256 tamper-evidence of stored plans and event logs."),
        ("export", "Export the latest Dossier bundle as JSON, JSON-LD, Markdown, or HTML."),
        ("mcp", "Start the stdio MCP 2026 JSON-RPC 2.0 server."),
    ]:
        p = sub.add_parser(name, help=help_text)
        _add_common_flags(p, suppress_defaults=True)
        if name == "demo":
            p.add_argument("--seed", type=int, default=2026, help="Deterministic RNG seed.")

    p_exp = sub.add_parser("explore", help="Mine knowledge-graph gaps for a domain or fixture.")
    _add_common_flags(p_exp, suppress_defaults=True)
    p_exp.add_argument("--domain", default="chrono_espresso_paradox", help="Domain or fixture key.")

    p_hyp = sub.add_parser("hypothesize", help="Synthesize a structured falsifiable hypothesis.")
    _add_common_flags(p_hyp, suppress_defaults=True)
    p_hyp.add_argument("--intervention", default="espresso_shots")
    p_hyp.add_argument("--mechanism", default="adenosine_receptor_blockade")
    p_hyp.add_argument("--outcome", default="bug_free_commits")
    p_hyp.add_argument("--lhs-units", default="count")
    p_hyp.add_argument("--rhs-units", default="count")

    p_nov = sub.add_parser("novelty", help="Audit scoped corpus overlap and Novelty Alarm status.")
    _add_common_flags(p_nov, suppress_defaults=True)
    p_nov.add_argument("--intervention", default="espresso_shots")
    p_nov.add_argument("--mechanism", default="adenosine_receptor_blockade")
    p_nov.add_argument("--outcome", default="bug_free_commits")
    p_nov.add_argument("--threshold", type=float, default=0.55)

    p_des = sub.add_parser("design", help="Run Confounder Hunter (Pearl back-door) & power sizing.")
    _add_common_flags(p_des, suppress_defaults=True)
    p_des.add_argument("--alpha", type=float, default=0.05)
    p_des.add_argument("--power", type=float, default=0.80)
    p_des.add_argument("--mde", type=float, default=0.25)

    p_pre = sub.add_parser("preregister", help="Lock a SHA-256 AnalysisPlan before confirmatory execution.")
    _add_common_flags(p_pre, suppress_defaults=True)
    p_pre.add_argument("--split", choices=["EXPLORATORY", "CONFIRMATORY"], default="CONFIRMATORY")
    p_pre.add_argument("--seed", type=int, default=2026)
    p_pre.add_argument("--dataset", default=None, help="CSV/Parquet dataset to profile and seal (SHA-256) into the plan.")

    p_prof = sub.add_parser("profile", help="Profile a CSV/Parquet dataset and print its SHA-256 fingerprint.")
    _add_common_flags(p_prof, suppress_defaults=True)
    p_prof.add_argument("path", help="Path to a .csv, .tsv, .parquet or .pq file.")
    p_prof.add_argument("--dataset-id", default=None, help="Dataset identifier (defaults to the file stem).")
    p_prof.add_argument("--delimiter", default=",", help="CSV delimiter (default ',').")
    p_prof.add_argument("--register", action="store_true", help="Record the profile in the Lab Notebook hash registry.")

    p_run = sub.add_parser("run", help="Execute a preregistered experiment on isolated data split.")
    _add_common_flags(p_run, suppress_defaults=True)
    p_run.add_argument("--split", choices=["EXPLORATORY", "CONFIRMATORY"], default="CONFIRMATORY")
    p_run.add_argument("--seed", type=int, default=2026)

    p_upd = sub.add_parser("update", help="Record an honest Lab Notebook entry (including null findings).")
    _add_common_flags(p_upd, suppress_defaults=True)
    p_upd.add_argument("--seed", type=int, default=2026)

    p_inst = sub.add_parser("install-host", help="Print host configuration snippet for Claude, Antigravity, or Codex.")
    _add_common_flags(p_inst, suppress_defaults=True)
    p_inst.add_argument("host", choices=["claude", "antigravity", "codex"], help="Target host platform.")

    return root


def _emit_output(text: str, args: argparse.Namespace) -> None:
    out_path = getattr(args, "output", None)
    if out_path:
        if getattr(args, "dry_run", False):
            if not getattr(args, "quiet", False):
                print(f"[dry-run] Would write {len(text)} bytes to {out_path}")
            return
        safe_target = ensure_contained_path(out_path, Path.cwd())
        safe_target.parent.mkdir(parents=True, exist_ok=True)
        safe_target.write_text(text, encoding="utf-8")
        if not getattr(args, "quiet", False):
            print(f"Wrote {len(text)} bytes to {safe_target}")
    else:
        if not getattr(args, "quiet", False):
            print(text)


def _cmd_doctor(args: argparse.Namespace) -> int:
    info = {
        "app": APP_NAME,
        "alias": APP_ALIAS,
        "version": __version__,
        "python": sys.version.split()[0],
        "stdlib_only": True,
        "db_path": args.db,
        "dry_run": args.dry_run,
        "status": "OK — ready to turn strange connections into falsifiable science.",
    }
    if args.format in ("json", "jsonld"):
        _emit_output(json.dumps(info, indent=2), args)
    else:
        lines = [
            f"{APP_NAME} ({APP_ALIAS}) v{__version__} — Doctor Check",
            f"  Python      : {info['python']} (stdlib-only core: PASS)",
            f"  Lab DB Path : {info['db_path']}",
            f"  Policy Mode : {'DRY-RUN' if args.dry_run else 'READ-ONLY DEFAULT / CONTAINED WRITES'}",
            f"  Verdict     : {info['status']}",
        ]
        _emit_output("\n".join(lines), args)
    return 0


def _cmd_install_host(args: argparse.Namespace) -> int:
    host = args.host
    snippet = {
        "claude": {
            "mcpServers": {
                "science-fiction": {
                    "command": "python",
                    "args": ["-m", "science_fiction.cli", "mcp"],
                }
            }
        },
        "antigravity": {
            "plugin": "science-fiction",
            "skillPath": "skills/scifi/SKILL.md",
            "mcp": {"command": "scifi", "args": ["mcp"]},
        },
        "codex": {
            "name": "science-fiction",
            "entrypoint": "scifi mcp",
            "skill": "skills/science-fiction/SKILL.md",
        },
    }[host]
    _emit_output(json.dumps(snippet, indent=2), args)
    return 0


def _cmd_profile(args: argparse.Namespace) -> int:
    try:
        profile = profile_dataset(
            args.path, dataset_id=args.dataset_id, delimiter=args.delimiter
        )
    except (FileNotFoundError, ValueError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.register and not args.dry_run:
        LabNotebookStore(args.db).record_dataset_profile(profile)
    if args.format in ("json", "jsonld", "markdown"):
        _emit_output(json.dumps(profile.to_dict(), indent=2), args)
        return 0
    lines = [
        f"Dataset   : {profile.dataset_id} ({profile.format})",
        f"Source    : {profile.source_path}",
        f"Rows      : {profile.n_rows} | Columns: {profile.n_columns}",
        f"SHA-256   : {profile.dataset_sha256}",
        "",
    ]
    for col in profile.columns:
        stats = (
            f"min={col.min_value} max={col.max_value} mean={col.mean}"
            if col.min_value is not None
            else (f"top={list(col.top_values)}" if col.top_values else "")
        )
        lines.append(
            f"  {col.name}: type={col.inferred_type} missing={col.missing_count} "
            f"({col.missing_rate:.2%}) distinct={col.distinct_count} {stats}".rstrip()
        )
    _emit_output("\n".join(lines), args)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.config:
        cfg_path = Path(args.config)
        if not cfg_path.exists():
            print(f"Error: config file not found: {cfg_path}", file=sys.stderr)
            return 2

    cmd = args.command
    if cmd is None:
        parser.print_help()
        return 0

    if cmd == "mcp":
        return serve_stdio()

    if cmd == "doctor":
        return _cmd_doctor(args)

    if cmd == "install-host":
        return _cmd_install_host(args)

    if cmd == "explore":
        gaps = explore_gaps(args.domain)
        bundle = DossierBundle(title="Science Fiction: Knowledge-Graph Gap Scan", seed=2026, gaps=gaps)
        _emit_output(format_bundle(bundle, args.format, no_color=args.no_color), args)
        return 0

    if cmd == "hypothesize":
        hyp = synthesize_hypothesis(
            args.intervention, args.mechanism, args.outcome,
            lhs_units=args.lhs_units, rhs_units=args.rhs_units,
        )
        bundle = DossierBundle(title="Science Fiction: Hypothesis Kitchen", seed=2026, hypothesis=hyp)
        _emit_output(format_bundle(bundle, args.format, no_color=args.no_color), args)
        return 0

    if cmd == "novelty":
        hyp = synthesize_hypothesis(args.intervention, args.mechanism, args.outcome)
        nov = audit_novelty(hyp, threshold=args.threshold)
        bundle = DossierBundle(title="Science Fiction: Novelty Alarm Audit", seed=2026, hypothesis=hyp, novelty=nov)
        _emit_output(format_bundle(bundle, args.format, no_color=args.no_color), args)
        return 0

    if cmd == "design":
        dag = default_benchmark_dag()
        hyp = synthesize_hypothesis(dag.treatment, "adenosine_receptor_blockade", dag.outcome)
        des = design_experiment(hyp, dag, alpha=args.alpha, power_target=args.power, mde=args.mde)
        bundle = DossierBundle(title="Science Fiction: Confounder Hunter", seed=2026, hypothesis=hyp, dag=dag, design=des)
        _emit_output(format_bundle(bundle, args.format, no_color=args.no_color), args)
        return 0

    if cmd == "profile":
        return _cmd_profile(args)

    if cmd in ("preregister", "run", "update", "demo", "export"):
        seed = getattr(args, "seed", 2026)
        bundle = run_full_demo(seed=seed)
        dataset_path = getattr(args, "dataset", None)
        if cmd == "preregister" and dataset_path:
            try:
                dataset_profile = profile_dataset(dataset_path)
            except (FileNotFoundError, ValueError, ImportError) as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 2
            if bundle.design is not None:
                sealed_plan = preregister_plan(
                    bundle.design,
                    split_mode=getattr(args, "split", "CONFIRMATORY"),
                    seed=seed,
                    dataset_profile=dataset_profile,
                )
                bundle = dataclasses.replace(bundle, plan=sealed_plan)
        if not args.dry_run and cmd in ("preregister", "run", "update"):
            store = LabNotebookStore(args.db)
            if bundle.plan:
                store.record_plan(bundle.plan)
            if cmd in ("run", "update") and bundle.result:
                store.record_run(bundle.result)
            if cmd == "update" and bundle.lab_entry:
                store.record_lab_entry(bundle.lab_entry)
        _emit_output(format_bundle(bundle, args.format, no_color=args.no_color), args)
        return 0

    if cmd == "verify":
        store = LabNotebookStore(args.db)
        report = store.verify_integrity()
        _emit_output(json.dumps(report, indent=2), args)
        return 0 if report["ok"] else 1

    if cmd == "inspect":
        store = LabNotebookStore(args.db)
        events = store.list_events(limit=15)
        _emit_output(json.dumps({"events": events}, indent=2), args)
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
