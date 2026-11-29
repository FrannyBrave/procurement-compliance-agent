# ProcureAI — Deployment Guide (Streamlit Community Cloud)

## 1. Selected Hosting Architecture & Verified Deployment

- **Platform:** **Streamlit Community Cloud** (Free tier — \$0 hosting cost, native GitHub integration, encrypted Secrets UI).
- **Verified Public Demonstration URL:** [https://procureai-compliance-demo.streamlit.app/](https://procureai-compliance-demo.streamlit.app/) *(deployed from `FrannyBrave/procurement-compliance-agent`, branch `feature/enterprise-procureai`, main file `app.py`; verified live `2026-11-28` on Streamlit Community Cloud's default Python runtime with zero exceptions)*.
- **Public Security Posture:** Deployed strictly in **Public Demonstration Mode** (`PROCUREAI_PUBLIC_DEMO = "1"`, `AGENT_DISABLE_LIVE = "1"`, and **no `ANTHROPIC_API_KEY`** configured). Public visitors can load sample data, upload and validate synthetic CSVs, run offline deterministic policy pre-checks, explore historical AI replay, record session-isolated human review decisions, view operational monitoring, and download reports with **\$0 API spend risk**.

---

## 2. Pre-Deployment Verification Checklist

- [x] `requirements.txt` declares all direct dependencies explicitly (`anthropic`, `pydantic`, `python-dotenv`, `streamlit`, `pandas`, `mcp`, `pytest`).
- [x] `.streamlit/config.toml` sets restrained corporate theme and `gatherUsageStats = false`.
- [x] `agent/config.py` reads `PROCUREAI_PUBLIC_DEMO` and `AGENT_DISABLE_LIVE` from both environment variables and `st.secrets`, enforcing live API blocking server-side.
- [x] `.gitignore` excludes `.env`, `.env.*`, `state/`, `runs/`, `.venv/`, `.streamlit/secrets.toml`, `*.key`, `*.pem`.
- [x] 0 forbidden files tracked in Git; 0 known CVEs across 78 scanned packages (`pip-audit`); all offline automated tests passing.

---

## 3. Step-by-Step Deployment on Streamlit Community Cloud

1. Sign in to **[https://share.streamlit.io](https://share.streamlit.io)** with your GitHub account (`FrannyBrave`).
2. Click **Create app** (or **New app**) → **Deploy a public app from GitHub**.
3. Configure repository settings:
   - **Repository:** `FrannyBrave/procurement-compliance-agent`
   - **Branch:** `feature/enterprise-procureai` *(until merged to `main` after final review)*
   - **Main file path:** `app.py`
   - **App URL (optional):** e.g., `procureai-compliance-demo`
4. Click **Advanced settings**:
   - **Python version:** Select **`3.14`** (matches our verified local `Python 3.14.8` runtime; if `3.14` is not listed in your account's dropdown, select `3.13` or `3.12` and verify startup logs).
   - **Secrets (TOML):** Paste **only** the two public-demo flags below (do **NOT** add `ANTHROPIC_API_KEY`):
     ```toml
     PROCUREAI_PUBLIC_DEMO = "1"
     AGENT_DISABLE_LIVE = "1"
     ```
   - **Flag semantics:** `"1"`, `"true"`, `true` (TOML boolean), `"yes"`, `"on"` all enable a flag; `"0"`, `"false"`, `"no"`, `"off"` or omitting it disable it; any unrecognized value is treated as **enabled** (fail-safe). A restrictive value in Secrets cannot be overridden by an environment variable, or vice versa.
5. Click **Deploy** and wait 1–3 minutes for dependencies to install and the app to boot.

---

## 4. Cloud Storage & Platform Limitations (Explicitly Documented)

- **Upload limit:** `.streamlit/config.toml` sets `server.maxUploadSize = 5` (MB), matching the 5 MB application-level check in `services/ingestion.py` (which still validates every file).
- **Ephemeral filesystem:** Streamlit Community Cloud containers reset local disk storage on app sleep, idle eviction, or redeployment. Session-isolated SQLite stores (`state/sessions/<id>/ops.db`) persist for the duration of an active container session and automatically re-seed historical demo runs from `results/demo_*.json` after any restart. Users should download `.md`/`.csv` reports before closing a public session.
- **MCP server (`mcp_server.py`):** Uses local `stdio` transport for Claude Desktop / Claude Code and is not exposed as an HTTP endpoint on Streamlit Community Cloud.
- **No public live Claude API calls:** Live AI execution is intentionally disabled server-side in public deployments; private live mode runs locally with a user-supplied `.env`.

---

## 5. Post-Deployment Verification Results *(Verified `2026-11-28`)*

Verified live on [https://procureai-compliance-demo.streamlit.app/](https://procureai-compliance-demo.streamlit.app/):
- [x] Publicly accessible without login; zero Streamlit exceptions across all 8 sidebar workflows (`Overview`, `Data Ingestion`, `Compliance Audit`, `Ask`, `Human Review Queue`, `Audit History`, `Operational Monitoring`, `Evaluations`).
- [x] Sidebar displays **Public Demo · Session-Isolated** (`public_demo_mode = True`, `storage_mode = session_isolated_temp_sqlite`), **Run Live Claude Audit** is disabled, and `Live Paid API Cost` = `$0.00`.
- [x] Sample batch ingestion (`8` POs / `9` invoices / `1` credit), valid custom CSV upload (`2` POs, `3` supported PO policies, `3` invoice/rebate policies gated off), invalid CSV rejection (`2` row-level errors, no snapshot created), offline deterministic pre-check (`5` findings, `$20,438.10`, `$0.00` cost), human review approval + immutable check + audit trail, and `.md`/`csv` report downloads all verified.
- [x] Independent second browser tab confirmed full cross-session visitor isolation (Tab 2 saw only clean baseline with `2` runs and `F-026` still `pending`).
- [x] Default Streamlit Community Cloud Python runtime ran all dependencies cleanly without errors; redeployment with Python 3.14 was determined unnecessary.

---

## 6. Post-Remediation Hosted Verification *(Verified `2026-11-28`, after the independent review)*

Section 5 is retained as the historical record of the first deployment. After the independent review remediation (findings M-1 to M-5, L-1 to L-3), the hosted app was rebooted onto branch `feature/enterprise-procureai` at commit `3d4030c` and re-verified on [https://procureai-compliance-demo.streamlit.app/](https://procureai-compliance-demo.streamlit.app/):
- [x] **Hosted build matches `3d4030c`:** uploaders show the new server-level limit (**`5MB per file`**, previously Streamlit's default 200 MB), and Metric Definitions show the new **"Gross vs. Conservative Overlap-Adjusted Exposure"** terminology.
- [x] **Startup:** app loads without errors; Overview shows the historical replay (`$74,037.25`, `26` findings).
- [x] **Public demonstration mode & storage:** sidebar shows **Public Demo · Session-Isolated**; runtime configuration reports `public_demo_mode = True` and `storage_mode = session_isolated_temp_sqlite`.
- [x] **Live API disabled:** **Run Live Claude Audit** is disabled; `Live Paid API Cost` remains `$0.00`.
- [x] **Scope date validation:** a malformed start date (`02/01/2026`) is rejected with an error and no run is created.
- [x] **Scoped deterministic pre-check:** start date `2026-07-01` on the baseline produced `9` findings, `$46,027.67` verified exposure, `$0.00` cost, with report downloads available (identical to the local run of the same scope).
- [x] **Cross-session isolation:** a fresh second browser tab saw only the `2` historical runs, not the pre-check created in the first tab.
- [x] **Zero additional paid API spend:** no live Claude API calls were made during remediation or verification.
