"""Terminal, JSON, JSON-LD, Markdown, and Dark-Mode Interactive HTML Dossier formatters."""

from __future__ import annotations

import html
import json
from typing import Any

from .models import DossierBundle
from .storage import to_jsonld


def _c(text: str, code: str, *, no_color: bool) -> str:
    if no_color:
        return text
    return f"\033[{code}m{text}\033[0m"


def format_bundle(bundle: DossierBundle, fmt: str = "text", *, no_color: bool = False) -> str:
    fmt = fmt.lower().strip()
    if fmt == "json":
        return json.dumps(bundle.to_dict(), indent=2, sort_keys=False)
    if fmt == "jsonld":
        return json.dumps(to_jsonld(bundle), indent=2, sort_keys=False)
    if fmt == "markdown":
        return render_markdown(bundle)
    if fmt == "html":
        return render_html_dossier(bundle)
    return render_text(bundle, no_color=no_color)


def render_text(bundle: DossierBundle, *, no_color: bool = False) -> str:
    lines: list[str] = []
    hdr = _c(f"=== {bundle.title} ===", "1;35", no_color=no_color)
    lines.append(hdr)
    lines.append(_c(f"Seed: {bundle.seed} | Status: Deterministic & Falsifiable", "36", no_color=no_color))
    lines.append("")

    if bundle.gaps:
        lines.append(_c("[1] Hypothesis Kitchen — Knowledge Gaps", "1;32", no_color=no_color))
        for g in bundle.gaps:
            lines.append(f"  - {g.gap_id} ({g.score:.2f}): {g.source_node} -> {g.target_node} | {g.conflict_note}")
        lines.append("")

    if bundle.hypothesis:
        h = bundle.hypothesis
        lines.append(_c("[2] Structured Falsifiable Hypothesis", "1;32", no_color=no_color))
        lines.append(f"  ID          : {h.hypothesis_id}")
        lines.append(f"  Claim       : {h.intervention} --({h.mechanism})--> {h.outcome} [{h.direction}]")
        lines.append(f"  Population  : {h.population}")
        lines.append(f"  Null (H0)   : {h.null_hypothesis}")
        lines.append(f"  Dimensions  : {'OK' if h.dimensional_check.consistent else 'MISMATCH'} ({h.dimensional_check.details})")
        lines.append("")

    if bundle.novelty:
        n = bundle.novelty
        lines.append(_c("[3] Novelty Alarm Audit", "1;33", no_color=no_color))
        lines.append(f"  Verdict     : {n.verdict}")
        if n.matched_claim_id:
            lines.append(f"  Closest Ref : {n.matched_claim_id} ({n.max_overlap:.2%}) — {n.matched_claim_text}")
        lines.append("")

    if bundle.design:
        d = bundle.design
        adj = d.adjustment
        lines.append(_c("[4] Confounder Hunter & Experiment Forge", "1;36", no_color=no_color))
        lines.append(f"  Design ID   : {d.design_id} | Identifiable: {adj.identifiable}")
        lines.append(f"  Adjustment  : {[list(s) for s in adj.minimal_adjustment_sets]}")
        lines.append(f"  Colliders   : {list(adj.forbidden_colliders)} (DO NOT CONDITION — opens collider bias)")
        lines.append(f"  Power Plan  : alpha={d.alpha}, power={d.power_target}, MDE={d.mde}, N/arm={d.required_n_per_arm}")
        lines.append("")

    if bundle.plan:
        p = bundle.plan
        lines.append(_c("[5] Reality Bites — SHA-256 Preregistration Seal", "1;35", no_color=no_color))
        lines.append(f"  Plan ID     : {p.plan_id} | Split: {p.split_mode}")
        lines.append(f"  Lock SHA256 : {p.plan_sha256}")
        if p.dataset_sha256:
            lines.append(f"  Dataset     : {p.dataset_id} | SHA256: {p.dataset_sha256}")
        lines.append("")

    if bundle.result:
        r = bundle.result
        lines.append(_c("[6] Confirmatory Run & Lab Notebook", "1;32", no_color=no_color))
        lines.append(f"  Run ID      : {r.run_id} (n={r.n_rows} rows in {r.split_mode})")
        lines.append(f"  Raw Effect  : beta={r.raw_beta:+.4f} (SE={r.raw_se:.4f}, p={r.raw_p_value:.6g})  <-- seductive mirage")
        lines.append(
            f"  Adj Effect  : beta={r.adjusted_beta:+.4f} (SE={r.adjusted_se:.4f}, p={r.adjusted_p_value:.6g}, "
            f"95% CI [{r.adjusted_ci_low:+.4f}, {r.adjusted_ci_high:+.4f}])"
        )
        lines.append(f"  Multi-Test  : Holm p={r.holm_p_value:.6g} | BH q={r.bh_q_value:.6g}")
        if r.collider_trap_beta is not None:
            lines.append(f"  ColliderTrap: beta={r.collider_trap_beta:+.4f} (if you foolishly condition on collider)")
        lines.append(f"  Verdict     : {_c(r.verdict, '1;33', no_color=no_color)}")
        lines.append(f"  Integrity   : {r.null_integrity_note}")
    return "\n".join(lines)


def render_markdown(bundle: DossierBundle) -> str:
    parts = [f"# {bundle.title}", "", f"- **Seed:** `{bundle.seed}`"]
    if bundle.hypothesis:
        h = bundle.hypothesis
        parts.extend(
            [
                "",
                "## Hypothesis & Novelty",
                f"- **ID:** `{h.hypothesis_id}`",
                f"- **Claim:** `{h.intervention}` -> `{h.outcome}` via `{h.mechanism}`",
                f"- **Null Hypothesis:** {h.null_hypothesis}",
                f"- **Dimensional Check:** `{h.dimensional_check.consistent}` ({h.dimensional_check.details})",
            ]
        )
    if bundle.novelty:
        parts.append(f"- **Novelty Audit:** {bundle.novelty.verdict}")
    if bundle.design:
        adj = bundle.design.adjustment
        parts.extend(
            [
                "",
                "## Confounder Hunter & Experiment Forge",
                f"- **Minimal Back-Door Adjustment Sets:** `{[list(s) for s in adj.minimal_adjustment_sets]}`",
                f"- **Forbidden Colliders:** `{list(adj.forbidden_colliders)}`",
                f"- **Power Sizing:** `N={bundle.design.required_n_per_arm}` per arm (`alpha={bundle.design.alpha}`, `power={bundle.design.power_target}`, `MDE={bundle.design.mde}`)",
            ]
        )
    if bundle.plan:
        parts.extend(
            [
                "",
                "## Preregistration Lock",
                f"- **Plan ID:** `{bundle.plan.plan_id}` (`{bundle.plan.split_mode}`)",
                f"- **SHA-256:** `{bundle.plan.plan_sha256}`",
            ]
        )
        if bundle.plan.dataset_sha256:
            parts.append(
                f"- **Dataset:** `{bundle.plan.dataset_id}` (`{bundle.plan.dataset_sha256}`)"
            )
    if bundle.result:
        r = bundle.result
        parts.extend(
            [
                "",
                "## Confirmatory Result",
                "| Estimator | Beta | SE | p-value | Note |",
                "| --- | ---: | ---: | ---: | --- |",
                f"| Raw (Unadjusted) | {r.raw_beta:+.4f} | {r.raw_se:.4f} | {r.raw_p_value:.6g} | Confounded mirage |",
                f"| Back-Door Adjusted | {r.adjusted_beta:+.4f} | {r.adjusted_se:.4f} | {r.adjusted_p_value:.6g} | 95% CI [{r.adjusted_ci_low:+.4f}, {r.adjusted_ci_high:+.4f}] |",
                "",
                f"**Verdict:** {r.verdict}",
                "",
                f"> {r.null_integrity_note}",
            ]
        )
    return "\n".join(parts)


def render_html_dossier(bundle: DossierBundle) -> str:
    """Render dark-mode interactive HTML Preregistered Hypothesis & Causal Protocol Dossier."""
    title = html.escape(bundle.title)
    h = bundle.hypothesis
    n = bundle.novelty
    d = bundle.design
    p = bundle.plan
    r = bundle.result

    raw_b = r.raw_beta if r else 0.0
    adj_b = r.adjusted_beta if r else 0.0
    col_b = r.collider_trap_beta if (r and r.collider_trap_beta is not None) else 0.0

    # Bar widths scaled to max(abs) for SVG chart
    max_abs = max(0.8, abs(raw_b), abs(adj_b), abs(col_b))
    def bar_w(val: float) -> int:
        return max(4, int((abs(val) / max_abs) * 260))

    adj_sets_str = html.escape(str([list(s) for s in d.adjustment.minimal_adjustment_sets])) if d else "[]"
    colliders_str = html.escape(str(list(d.adjustment.forbidden_colliders))) if d else "[]"
    plan_sha = html.escape(p.plan_sha256) if p else "unregistered"
    jsonld_pretty = html.escape(json.dumps(to_jsonld(bundle), indent=2))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <style>
    :root {{
      --bg: #0b1020;
      --panel: #131a33;
      --panel-2: #192242;
      --border: #2c3866;
      --text: #e2e8f0;
      --muted: #94a3b8;
      --violet: #a855f7;
      --lime: #84cc16;
      --cyan: #22d3ee;
      --rose: #fb7185;
      --amber: #fbbf24;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: radial-gradient(circle at top right, #1e1b4b 0%, var(--bg) 55%);
      color: var(--text);
      line-height: 1.55;
      padding: 28px;
    }}
    .wrap {{ max-width: 1120px; margin: 0 auto; }}
    .hero {{
      background: linear-gradient(135deg, rgba(168,85,247,0.16), rgba(132,204,22,0.10));
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 24px 28px;
      margin-bottom: 20px;
    }}
    .eyebrow {{
      font-size: 12px;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      color: var(--lime);
      font-weight: 700;
    }}
    h1 {{ margin: 6px 0 8px; font-size: 26px; }}
    .seal {{
      display: inline-block;
      margin-top: 8px;
      padding: 6px 12px;
      border-radius: 999px;
      background: rgba(132, 204, 22, 0.14);
      border: 1px solid rgba(132, 204, 22, 0.45);
      color: var(--lime);
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 12px;
    }}
    .tabs {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 18px; }}
    .tab-btn {{
      background: var(--panel);
      color: var(--muted);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 9px 15px;
      cursor: pointer;
      font-weight: 600;
      font-size: 14px;
    }}
    .tab-btn.active {{
      background: rgba(168, 85, 247, 0.22);
      color: #fff;
      border-color: var(--violet);
    }}
    .panel {{ display: none; }}
    .panel.active {{ display: block; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 16px; }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px 20px;
    }}
    .card h2 {{ margin: 0 0 10px; font-size: 16px; color: var(--cyan); }}
    .kpi {{ font-size: 28px; font-weight: 800; color: var(--lime); }}
    .kpi.warn {{ color: var(--rose); }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; color: #cbd5e1; }}
    .callout {{
      margin-top: 14px;
      padding: 12px 14px;
      border-left: 4px solid var(--amber);
      background: rgba(251, 191, 36, 0.08);
      border-radius: 8px;
      font-size: 13px;
    }}
    pre {{
      background: #070b16;
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 16px;
      overflow-x: auto;
      font-size: 12px;
      color: #cbd5e1;
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="hero">
      <div class="eyebrow">Science Fiction // Preregistered Hypothesis &amp; Causal Protocol Dossier</div>
      <h1>{title}</h1>
      <div>Turn a strange connection into a testable hypothesis — without fooling yourself with confounders or p-hacking.</div>
      <div class="seal">SHA-256 PREREGISTRATION LOCK: {plan_sha}</div>
    </div>

    <div class="tabs">
      <button class="tab-btn active" onclick="showTab('summary', this)">1. Confirmatory Verdict</button>
      <button class="tab-btn" onclick="showTab('causal', this)">2. Causal DAG &amp; Back-Door</button>
      <button class="tab-btn" onclick="showTab('hypothesis', this)">3. Hypothesis &amp; Novelty</button>
      <button class="tab-btn" onclick="showTab('jsonld', this)">4. Canonical JSON-LD</button>
    </div>

    <div id="summary" class="panel active">
      <div class="grid">
        <div class="card">
          <h2>Raw Unadjusted Mirage</h2>
          <div class="kpi warn">{raw_b:+.4f}</div>
          <div class="mono">p = {r.raw_p_value if r else 1.0:.6g} | SE = {r.raw_se if r else 0.0:.4f}</div>
          <p style="color:var(--muted);font-size:13px;">Looks publishable on a naive dashboard. Actually driven by upstream confounders.</p>
        </div>
        <div class="card">
          <h2>Back-Door Adjusted Effect</h2>
          <div class="kpi">{adj_b:+.4f}</div>
          <div class="mono">p = {r.adjusted_p_value if r else 1.0:.6g} | 95% CI [{r.adjusted_ci_low if r else 0.0:+.4f}, {r.adjusted_ci_high if r else 0.0:+.4f}]</div>
          <p style="color:var(--muted);font-size:13px;">Holm p = {r.holm_p_value if r else 1.0:.6g} | BH q = {r.bh_q_value if r else 1.0:.6g}</p>
        </div>
        <div class="card">
          <h2>Collider Trap (Forbidden)</h2>
          <div class="kpi warn">{col_b:+.4f}</div>
          <div class="mono">Colliders: {colliders_str}</div>
          <p style="color:var(--muted);font-size:13px;">Conditioning on a common effect re-opens spurious bias. Confounder Hunter blocks this.</p>
        </div>
      </div>

      <div class="card" style="margin-top:16px;">
        <h2>Effect Size Comparison (Pure-Python OLS on {r.split_mode if r else 'CONFIRMATORY'} split, n={r.n_rows if r else 0})</h2>
        <svg viewBox="0 0 640 150" width="100%" height="150" role="img" aria-label="Effect size comparison chart">
          <rect x="0" y="0" width="640" height="150" rx="10" fill="#0d1326" />
          <text x="16" y="38" fill="#fb7185" font-size="13" font-family="monospace">Raw Unadjusted   ({raw_b:+.4f})</text>
          <rect x="260" y="24" width="{bar_w(raw_b)}" height="20" rx="5" fill="#fb7185" />
          <text x="16" y="80" fill="#84cc16" font-size="13" font-family="monospace">Back-Door Adj    ({adj_b:+.4f})</text>
          <rect x="260" y="66" width="{bar_w(adj_b)}" height="20" rx="5" fill="#84cc16" />
          <text x="16" y="122" fill="#fbbf24" font-size="13" font-family="monospace">Collider Trap    ({col_b:+.4f})</text>
          <rect x="260" y="108" width="{bar_w(col_b)}" height="20" rx="5" fill="#fbbf24" />
        </svg>
        <div class="callout">
          <strong>Verdict:</strong> {html.escape(r.verdict if r else '')}<br/>
          <strong>Null Integrity Guard:</strong> {html.escape(r.null_integrity_note if r else '')}
        </div>
      </div>
    </div>

    <div id="causal" class="panel">
      <div class="card">
        <h2>Pearl Back-Door Analysis</h2>
        <p><strong>Minimal Adjustment Set(s):</strong> <span class="mono">{adj_sets_str}</span></p>
        <p><strong>Forbidden Colliders:</strong> <span class="mono">{colliders_str}</span></p>
        <p><strong>Power Plan:</strong> <span class="mono">N = {d.required_n_per_arm if d else 0} per arm | alpha = {d.alpha if d else 0.05} | power = {d.power_target if d else 0.8} | MDE = {d.mde if d else 0.25}</span></p>
        <svg viewBox="0 0 680 220" width="100%" height="220" role="img" aria-label="Causal DAG">
          <rect x="0" y="0" width="680" height="220" rx="12" fill="#0d1326" />
          <rect x="40" y="24" width="170" height="44" rx="10" fill="#14532d" stroke="#84cc16" stroke-width="2" />
          <text x="125" y="51" text-anchor="middle" fill="#ecfccb" font-size="13" font-family="sans-serif">deadline_pressure (Z)</text>
          <rect x="470" y="24" width="170" height="44" rx="10" fill="#14532d" stroke="#84cc16" stroke-width="2" />
          <text x="555" y="51" text-anchor="middle" fill="#ecfccb" font-size="13" font-family="sans-serif">sleep_debt (Z)</text>
          <rect x="110" y="130" width="170" height="44" rx="10" fill="#3b0764" stroke="#a855f7" stroke-width="2" />
          <text x="195" y="157" text-anchor="middle" fill="#f3e8ff" font-size="13" font-family="sans-serif">espresso_shots (X)</text>
          <rect x="400" y="130" width="170" height="44" rx="10" fill="#164e63" stroke="#22d3ee" stroke-width="2" />
          <text x="485" y="157" text-anchor="middle" fill="#cffafe" font-size="13" font-family="sans-serif">bug_free_commits (Y)</text>
          <line x1="125" y1="68" x2="180" y2="128" stroke="#84cc16" stroke-width="2" />
          <line x1="160" y1="68" x2="430" y2="128" stroke="#84cc16" stroke-width="2" />
          <line x1="520" y1="68" x2="230" y2="128" stroke="#84cc16" stroke-width="2" />
          <line x1="555" y1="68" x2="495" y2="128" stroke="#84cc16" stroke-width="2" />
          <line x1="280" y1="152" x2="398" y2="152" stroke="#94a3b8" stroke-width="2" stroke-dasharray="6,4" />
          <text x="339" y="144" text-anchor="middle" fill="#94a3b8" font-size="11">H0: beta_adj = 0?</text>
        </svg>
      </div>
    </div>

    <div id="hypothesis" class="panel">
      <div class="card">
        <h2>Structured Falsifiable Hypothesis</h2>
        <p><strong>ID:</strong> <span class="mono">{html.escape(h.hypothesis_id if h else '')}</span></p>
        <p><strong>Intervention:</strong> {html.escape(h.intervention if h else '')}</p>
        <p><strong>Mechanism:</strong> {html.escape(h.mechanism if h else '')}</p>
        <p><strong>Outcome:</strong> {html.escape(h.outcome if h else '')}</p>
        <p><strong>Null Hypothesis:</strong> {html.escape(h.null_hypothesis if h else '')}</p>
        <p><strong>Dimensional Check:</strong> {html.escape(h.dimensional_check.details if h else '')}</p>
        <p><strong>Novelty Audit:</strong> {html.escape(n.verdict if n else '')}</p>
      </div>
    </div>

    <div id="jsonld" class="panel">
      <div class="card">
        <h2>Canonical JSON-LD Provenance</h2>
        <pre>{jsonld_pretty}</pre>
      </div>
    </div>
  </div>
  <script>
    function showTab(id, btn) {{
      document.querySelectorAll('.panel').forEach(p => p.classList.remove('active'));
      document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
      document.getElementById(id).classList.add('active');
      btn.classList.add('active');
    }}
  </script>
</body>
</html>
"""
