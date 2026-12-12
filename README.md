<p align="center">
  <img src="assets/logo.png" width="220" alt="Science Fiction Mascot Logo" />
</p>

<h1 align="center">Science Fiction</h1>

<p align="center"><em>Turn a strange connection into a testable hypothesis.</em></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-84cc16.svg" alt="MIT License" /></a>
  <a href="https://github.com/himanshu5trpth/science-fiction/releases"><img src="https://img.shields.io/badge/version-0.1.0-a855f7.svg" alt="Version 0.1.0" /></a>
  <img src="https://img.shields.io/badge/platforms-Claude%20%7C%20Antigravity%20%7C%20Codex-22d3ee.svg" alt="Platforms" />
  <a href=".github/workflows/ci.yml"><img src="https://github.com/himanshu5trpth/science-fiction/actions/workflows/ci.yml/badge.svg" alt="CI Status" /></a>
</p>

Science Fiction (`scifi`) is a zero-dependency neurosymbolic hypothesis, causal design, and SHA-256 preregistration engine for Python 3.11+. It takes an intriguing observational correlation or knowledge-graph conflict, checks physical dimensions and literature overlap, hunts Pearl back-door confounders while blocking collider bias, locks a tamper-evident analysis plan before touching confirmatory data, and records null findings honestly.

## Why it matters and who benefits

Observational dashboards and LLM brainstorms produce convincing stories every day. Most of those stories collapse once an upstream confounder is controlled or once a hidden split is tested without p-hacking.

- **Researchers and graduate students** get a fast pre-study sanity check: dimensional algebra, Pearl minimal adjustment sets, MDE power sizing, and SHA-256 preregistration in one command.
- **Data scientists and ML engineers** avoid conditioning on colliders (`X -> C <- Y`) that silently inject spurious correlation into regression models.
- **Agentic coding workflows** gain a deterministic, read-only-by-default MCP 2026 server and CLI that separates exploratory discovery from confirmatory verification.

## How it works

<p align="center">
  <img src="assets/overview.png" alt="Science Fiction Quick Overview" />
</p>

## See it run

<p align="center">
  <img src="assets/demo.gif" alt="Science Fiction CLI and HTML Dossier Demo" />
</p>

Full command output is archived in [assets/demo-transcript.txt](assets/demo-transcript.txt).

## Platform packages

| Platform | Discovery & Entry | Slash / Command | Transport |
| --- | --- | --- | --- |
| **Claude** | `.claude-plugin/plugin.json` & `skills/scifi/SKILL.md` | `/scifi` | Stdio MCP 2026 |
| **Antigravity** | `.agents/plugins/marketplace.json` & `skills/scifi/SKILL.md` | `/scifi` | Stdio MCP 2026 |
| **ChatGPT / Codex** | `plugin.json` & `skills/science-fiction/SKILL.md` | `scifi` | Stdio MCP / CLI |
| **Terminal / Direct ZIP** | `scifi` (POSIX) / `scifi.cmd` (Windows) / `pyproject.toml` | `scifi --help` | Pure Python 3.11+ |

## Install

### Claude

```bash
claude plugin marketplace add https://github.com/himanshu5trpth/science-fiction
claude plugin install science-fiction@science-fiction-marketplace
```

### Antigravity

```bash
git clone https://github.com/himanshu5trpth/science-fiction.git ~/.gemini/plugins/science-fiction
```

Or register the MCP server snippet printed by `scifi install-host antigravity`.

### ChatGPT / Codex

```bash
git clone https://github.com/himanshu5trpth/science-fiction.git
cd science-fiction && pip install -e .
```

### Local pip or direct ZIP

```bash
pip install git+https://github.com/himanshu5trpth/science-fiction.git
```

Or download the repository ZIP from GitHub and run `./scifi --help` (macOS/Linux) or `scifi.cmd --help` (Windows) with zero third-party packages.

## Quick start

```bash
# 1. Verify stdlib environment and policy guardrails
scifi --no-color doctor

# 2. Run the Chrono-Espresso Paradox benchmark (confounder vanishes under back-door control)
scifi --dry-run --no-color demo

# 3. Export an interactive dark-mode HTML Protocol Dossier
scifi --format html --output dossier.html demo
```

## Detailed workflow

<p align="center">
  <img src="assets/architecture.png" alt="Science Fiction Full Component Architecture" />
</p>

1. **Hypothesis Kitchen & Novelty Alarm** (`explore`, `hypothesize`, `novelty`): Mines knowledge-graph gaps and conflicting claims, synthesizes a 6-part falsifiable hypothesis `(Intervention, Mechanism, Outcome, Direction, Population, NullHypothesis)`, checks SI dimensional algebra, and audits scoped corpus overlap.
2. **Confounder Hunter & Experiment Forge** (`design`): Evaluates candidate causal DAGs using Pearl's back-door criterion to compute minimal valid adjustment sets, flags forbidden colliders (`A -> C <- B`) that must not be conditioned on, sizes `N` per arm from MDE/alpha/power, and computes Holm-Bonferroni and Benjamini-Hochberg adjustments.
3. **Reality Bites & Lab Notebook** (`preregister`, `run`, `update`, `verify`): Locks a SHA-256 `AnalysisPlan` separating `EXPLORATORY` (30%) and `CONFIRMATORY` (70%) splits, runs deterministic pure-Python OLS, stores tamper-evident records in SQLite WAL, and logs null findings honestly without equating `p > alpha` with proof of zero effect.

## Commands and options

Global flags: `--help`, `--version`, `--config`, `--output`, `--format {text,json,jsonld,markdown,html}`, `--verbose`, `--quiet`, `--dry-run`, `--no-color`, `--db`.

Subcommands: `doctor`, `demo`, `inspect`, `explore`, `hypothesize`, `novelty`, `design`, `preregister`, `run`, `update`, `verify`, `export`, `profile`, `mcp`, `install-host {claude,antigravity,codex}`.

## Dataset profiler and fingerprint registry

`scifi profile data.csv` profiles a CSV with zero third-party dependencies (Parquet is optional via `pip install science-fiction[parquet]`): per-column type inference, missingness counts/rates, distinct counts, numeric min/max/mean/median/std, top values, and a SHA-256 fingerprint of the file. `--register` records the profile in the Lab Notebook hash registry, and `scifi preregister --dataset data.csv` seals the fingerprint (and full profile) inside the `AnalysisPlan` before exploratory/confirmatory splitting, so any later byte change is detected against the preregistration lock.

## Testing

```bash
python -m unittest discover -s tests -v
```

## License

MIT License. Copyright (c) 2026 Himanshu Tripathi. See [LICENSE](LICENSE).
