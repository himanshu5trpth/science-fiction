"""Stdio MCP 2026 JSON-RPC 2.0 server for Science Fiction."""

from __future__ import annotations

import json
import sys
from typing import Any, TextIO

from . import APP_NAME, __version__
from .dataset import profile_dataset
from .engine import (
    analyze_backdoor,
    audit_novelty,
    default_benchmark_dag,
    design_experiment,
    explore_gaps,
    preregister_plan,
    run_experiment,
    run_full_demo,
    synthesize_hypothesis,
)

MCP_PROTOCOL_VERSION = "2026-03-26"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "scifi_explore",
        "description": "Mine knowledge-graph gaps and conflicting claims for a domain or benchmark fixture.",
        "inputSchema": {
            "type": "object",
            "properties": {"domain": {"type": "string", "default": "chrono_espresso_paradox"}},
        },
    },
    {
        "name": "scifi_hypothesize",
        "description": "Synthesize a structured falsifiable hypothesis with dimensional consistency check.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "intervention": {"type": "string"},
                "mechanism": {"type": "string"},
                "outcome": {"type": "string"},
                "lhs_units": {"type": "string", "default": "score"},
                "rhs_units": {"type": "string", "default": "score"},
            },
            "required": ["intervention", "mechanism", "outcome"],
        },
    },
    {
        "name": "scifi_design",
        "description": "Compute Pearl back-door minimal adjustment sets, forbidden colliders, and MDE power sizing.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "alpha": {"type": "number", "default": 0.05},
                "power": {"type": "number", "default": 0.80},
                "mde": {"type": "number", "default": 0.25},
            },
        },
    },
    {
        "name": "scifi_demo",
        "description": "Run the full Chrono-Espresso Paradox preregistered causal demo and return structured JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {"seed": {"type": "integer", "default": 2026}},
        },
    },
    {
        "name": "scifi_profile_dataset",
        "description": "Profile a CSV (zero-dependency) or Parquet (optional pyarrow) dataset: column summaries, missingness rates, and SHA-256 fingerprint.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "dataset_id": {"type": "string"},
            },
            "required": ["path"],
        },
    },
]


def _call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "scifi_explore":
        gaps = explore_gaps(str(args.get("domain", "chrono_espresso_paradox")))
        return {"gaps": [g.to_dict() for g in gaps]}
    if name == "scifi_hypothesize":
        hyp = synthesize_hypothesis(
            intervention=str(args["intervention"]),
            mechanism=str(args["mechanism"]),
            outcome=str(args["outcome"]),
            lhs_units=str(args.get("lhs_units", "score")),
            rhs_units=str(args.get("rhs_units", "score")),
        )
        nov = audit_novelty(hyp)
        return {"hypothesis": hyp.to_dict(), "novelty": nov.to_dict()}
    if name == "scifi_design":
        dag = default_benchmark_dag()
        hyp = synthesize_hypothesis("espresso_shots", "alertness", "bug_free_commits")
        des = design_experiment(
            hyp,
            dag,
            alpha=float(args.get("alpha", 0.05)),
            power_target=float(args.get("power", 0.80)),
            mde=float(args.get("mde", 0.25)),
        )
        return {"dag": dag.to_dict(), "design": des.to_dict()}
    if name == "scifi_demo":
        bundle = run_full_demo(seed=int(args.get("seed", 2026)))
        return bundle.to_dict()
    if name == "scifi_profile_dataset":
        dataset_id = args.get("dataset_id")
        profile = profile_dataset(
            str(args["path"]), dataset_id=str(dataset_id) if dataset_id else None
        )
        return {"profile": profile.to_dict()}
    raise KeyError(f"Unknown tool: {name}")


def handle_jsonrpc_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 request and return a response (or None for notifications)."""
    req_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "serverInfo": {"name": APP_NAME, "version": __version__},
                "capabilities": {"tools": {"listChanged": False}},
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        try:
            payload = _call_tool(tool_name, arguments)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Tool error: {exc}"}],
                    "isError": True,
                },
            }

    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio(stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> int:
    """Run line-delimited JSON-RPC 2.0 MCP server over stdio."""
    for raw_line in stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            stdout.write(json.dumps(err) + "\n")
            stdout.flush()
            continue
        resp = handle_jsonrpc_message(msg)
        if resp is not None:
            stdout.write(json.dumps(resp) + "\n")
            stdout.flush()
    return 0
