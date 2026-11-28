# ProcureAI — Dependency Security & Reproducibility Assessment

**Assessment Date:** `2026-11-28`  
**Environment Scanned:** Project-local `.venv` (`Python 3.14.8`, `pip 26.2.1`, 78 installed packages including transitive dependencies and local `pip-audit`)

---

## 1. Compatibility Check vs. Vulnerability Scan (Distinct Controls)

| Control | Tool & Command | Scope | Result (`2026-11-28`) |
|---|---|---|---|
| **Dependency Compatibility** | `.venv/bin/pip check` + AST import scan | Version-constraint conflicts and undeclared direct imports | **PASS** — `No broken requirements found.` All direct imports (`anthropic`, `pydantic`, `python-dotenv`, `streamlit`, `pandas`, `mcp`, `pytest`) are explicitly declared in `requirements.txt`. |
| **CVE Vulnerability Scanning** | `.venv/bin/pip-audit --format columns --desc` (`pip-audit 2.10.1`, PyPI Advisory DB) | Known CVEs across all 78 installed direct and transitive packages in `.venv` | **PASS** — `No known vulnerabilities found.` (0 critical, 0 high, 0 medium, 0 low). |

---

## 2. Direct Runtime Dependencies (`requirements.txt`)

| Package | Constraint | Installed Version | Purpose |
|---|---|---|---|
| `anthropic` | `>=2.12,<3` | `2.14.0` | Claude API SDK (streaming, structured outputs, adaptive thinking) |
| `pydantic` | `>=2.10,<3` | `2.14.4` | Structured contract-term extraction schemas (`agent/extract_terms.py`) |
| `python-dotenv` | `>=1.2` | `1.2.4` | Local `.env` loading in `agent/config.py` |
| `streamlit` | `>=1.67` | `1.67.0` | Multi-workflow business web UI (`app.py`) |
| `pandas` | `>=3.1` | `3.1.1` | Dataframes, aggregations, chart inputs |
| `mcp` | `>=2.3,<3` | `2.3.0` | Local stdio MCP server (`mcp_server.py`) |
| `pytest` | `>=9.2` | `9.2.0` | Offline unit/integration test runner |

*Note:* `pip-audit 2.10.1` was installed strictly inside project-local `.venv` for Phase 4A scanning and intentionally omitted from `requirements.txt` so production/hosted containers stay minimal.

---

## 3. Runtime & Hosting Compatibility Findings

- **Tested runtime:** All 65 offline automated tests, `pip check`, `pip-audit`, and end-to-end browser UAT were executed and verified on **Python `3.14.8`** (macOS arm64). Cross-version execution on Python 3.12 or 3.13 has **not** yet been tested locally and is therefore not claimed as verified.
- **Streamlit Community Cloud compatibility:** Per Streamlit documentation, Community Cloud supports all active security-supported Python releases (default `3.12`, with `3.13` and `3.14` selectable via **Advanced settings → Python version** in the deployment dashboard; `runtime.txt` is ignored).
- **Recommended Phase 5 deployment check:** When deploying to Streamlit Community Cloud, select **Python 3.14** in Advanced settings (matching our verified local runtime) and confirm clean container build on Linux x86_64 wheels; if Community Cloud does not yet expose `3.14` in the dropdown at deploy time, test `3.13` or `3.12` explicitly in Phase 5 before declaring compatibility.

---

## 4. Ongoing Maintenance Recommendations

- Re-run `.venv/bin/pip-audit` before any public redeployment or dependency update.
- Keep `ANTHROPIC_API_KEY` completely unset in public hosted secrets and enforce `PROCUREAI_PUBLIC_DEMO=1` server-side.
