# ProcureAI — Deployment Guide (Streamlit Community Cloud)

## 1. Selected Hosting Architecture

- **Platform:** **Streamlit Community Cloud** (Free tier — \$0 hosting cost, native GitHub integration, encrypted Secrets UI).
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
5. Click **Deploy** and wait 1–3 minutes for dependencies to install and the app to boot.

---

## 4. Cloud Storage & Platform Limitations (Explicitly Documented)

- **Ephemeral filesystem:** Streamlit Community Cloud containers reset local disk storage on app sleep, idle eviction, or redeployment. Session-isolated SQLite stores (`state/sessions/<id>/ops.db`) persist for the duration of an active container session and automatically re-seed historical demo runs from `results/demo_*.json` after any restart. Users should download `.md`/`.csv` reports before closing a public session.
- **MCP server (`mcp_server.py`):** Uses local `stdio` transport for Claude Desktop / Claude Code and is not exposed as an HTTP endpoint on Streamlit Community Cloud.
- **No public live Claude API calls:** Live AI execution is intentionally disabled server-side in public deployments; private live mode runs locally with a user-supplied `.env`.

---

## 5. Post-Deployment Verification Checklist

Once deployed, verify on the live `https://*.streamlit.app` URL:
1. All 8 sidebar workflows load with zero exceptions (`Overview`, `Data Ingestion`, `Compliance Audit`, `Ask`, `Human Review Queue`, `Audit History`, `Operational Monitoring`, `Evaluations`).
2. Sidebar displays **Public Demo · Session-Isolated** and **Run Live Claude Audit** is disabled.
3. Sample batch ingestion, invalid CSV rejection, offline deterministic pre-check (`5` verified findings, `\$20,438.10`, `\$0.00` cost), human review decision + immutability check, and `.md`/`.csv` downloads all succeed.
4. Opening a second fresh incognito browser session confirms full visitor data isolation.
