<div align="center">

# ⚙️ PlanetGearDiag-Agent

**An Evidence-State-Guided LLM Agent for Planetary Gear Fault Investigation**

*Move beyond black-box fault labels and naive tool-calling: conduct traceable, multi-step vibration investigations with governed signal-processing execution, on-demand spectrum reinspection, and calibrated diagnostic uncertainty.*

[![arXiv](https://img.shields.io/badge/arXiv-2612.13230-b31b1b.svg)](https://arxiv.org/abs/2612.13230)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)
[![Backend: FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](app/main.py)
[![Workbench: React + Vite](https://img.shields.io/badge/Workbench-React%20%2B%20TS-61DAFB.svg)](frontend/)
[![Language](https://img.shields.io/badge/UI%20%26%20Report-English%20%7C%20中文-orange.svg)](#workbench-preview)

[**📄 Paper (arXiv)**](https://arxiv.org/abs/2612.13230) · [**🔍 Read Real Reports**](#representative-investigations) · [**🖥️ Workbench**](#workbench-preview) · [**🧠 Method & Architecture**](#method-and-architecture) · [**🗺️ Code Guide**](#from-paper-to-code) · [**⚡ Quick Start**](#installation-and-startup) · [**简体中文**](README.zh-CN.md)

</div>

---

## 💡 Why Evidence-State-Guided Investigation?

Planetary gearbox vibration superposes multiple simultaneous gear meshes, time-varying transmission paths, and amplitude/frequency modulations from load sharing and manufacturing geometry. **A single measured spectral peak can plausibly match multiple physical mechanisms.** Outputting a bare fault label leaves the most critical engineering questions unanswered: *Which observations actually support this conclusion? Which competing explanations remain viable? What targeted check should come next?*

**PlanetGearDiag-Agent** formulates fault diagnosis as a **governed sequential investigation** rather than single-pass classification or free-form chat:

| Dimension | Black-Box Classifiers | Naive Tool-Calling LLM Agents | **PlanetGearDiag-Agent (Ours)** |
| :--- | :--- | :--- | :--- |
| **Decision Context** | Fixed input tensor; no intermediate reasoning trail | Appends raw tool logs into growing chat history; prone to drift and double-counting | **Evidence-state blackboard**: frozen baseline snapshot + method-aware digest + on-demand numerical lookup without duplicate scoring |
| **Tool Execution** | Static preprocessing pipeline | Unchecked LLM parameters (e.g., violating sampling limits or running order analysis without speed reference) | **Governed execution gateway**: resolves parameters from gear kinematics & signal metadata and enforces method prerequisites |
| **Failure & Missing Data** | Hard crash or silent degradation | Often misinterprets failed or empty tool calls as *"fault is absent"* | **Explicit execution feedback**: prerequisite rejections, missing phase data, and partial multiband runs guide alternative analytical paths |
| **Conclusions & Uncertainty** | Single overconfident class score | Uncalibrated prose prone to confirmation bias | **Decoupled support, confidence, and severity** + source-anchored revisions + finalization critic requiring retained alternatives |

---

<a id="representative-investigations"></a>

## 🔍 Representative Investigations (No Setup Required)

Explore **12 self-contained HTML diagnostic reports** (available in both English and Chinese, preserving every decision, parameter check, error, and audit state) from physical sun-gear-fault test conditions (**S18** at 1800 rpm and **S12** at 1200 rpm).

> **How to view:** Click any report link below to open the rendered interactive webpage directly via **GitHub Pages** (all spectrum figures are self-contained; raw `.html` files also live in [`artifacts/representative/`](artifacts/representative/) for local offline viewing).

| Condition | Model | Key Investigation Highlight | Live Rendered Reports |
| :--- | :--- | :--- | :--- |
| **S18 · 1800 rpm** | **GPT 6** | 🏆 **Recommended walkthrough**: End-to-end loop from multiband envelope analysis to truncated-summary detection and targeted numerical reinspection | [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_codex6.0_en.html) · [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_codex6.0.html) |
| **S18 · 1800 rpm** | **GPT 5.5** | 🔄 **Prerequisite adaptation**: How the agent pivots to alternative demodulation checks when higher-order methods lack phase/tachometer prerequisites | [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_codex5.5_en.html) · [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_codex5.5.html) |
| **S18 · 1800 rpm** | **Opus 4.8** | 🎯 **Focused mechanism discrimination**: Compact hypothesis comparison and targeted sideband verification | [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_opus4.8_en.html) · [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_opus4.8.html) |
| **S18 · 1800 rpm** | **DeepSeek 4.1 Flash** | 📚 **Retrieval-guided weak-feature check**: Knowledge-assisted revision and inspection of low-amplitude spectral components | [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_ds4.1f_en.html) · [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_ds4.1f.html) |
| **S12 · 1200 rpm** | **GPT 6** | 🔬 **Close-frequency discrimination**: High-resolution numerical verification separating nearby theoretical fault frequencies | [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1200rpm_codex6_en.html) · [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1200rpm_codex6.html) |
| **S12 · 1200 rpm** | **DeepSeek 4.1 Flash** | ⚠️ **Failure-mode transparency**: Exposes how misreading method outputs affects hypothesis updates—and why traceable evidence trails matter | [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1200rpm_ds4.1f_en.html) · [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1200rpm_ds4.1f.html) |

*Note: Physical test-rig condition labels do not guarantee unique fault localization from a single vibration channel.*

---

<a id="workbench-preview"></a>

## 🖥️ Interactive Bilingual Workbench

Select **English** or **中文** before launching an investigation. That single choice locks the UI, live LLM diagnostic rationale, knowledge queries, and final report language for the entire run while keeping identical numerical tools and scoring rules. *(Click either screenshot for full resolution.)*

| Investigation Overview & Live Spectra | Expanded Action Rationale & Parameter Trace |
| :---: | :---: |
| [![English workbench overview](docs/images/English%20Page.png)](docs/images/English%20Page.png) | [![Expanded action analysis details](docs/images/English%20detail%20Page.png)](docs/images/English%20detail%20Page.png) |
| *Configure gear geometry & signals, stream analytical actions, track competing hypotheses, and inspect spectra.* | *Audit the LLM's recorded interpretation, next-step rationale, resolved execution parameters, and validation status.* |

---

<a id="method-and-architecture"></a>

## 🧠 Method and Architecture

[![Diagnostic framework: initialization, investigation loop, and finalization pathways](docs/images/diagnostic-framework.png)](docs/images/diagnostic-framework.png)

*Deterministic initialization establishes baseline signal quality and kinematic references; iterative decisions connect evidence-state context construction, governed tool execution, hypothesis revision, and finalization checks.*

1. **Evidence-State Context Construction**\
   Each step assembles a frozen initialization snapshot, compacted action history, and a freshly rebuilt digest of active evidence, competing hypotheses, and remaining budget. Method-aware summaries prevent raw arrays from flooding the context window, while read-only **evidence lookup** and **targeted spectrum inspection** recover exact numerical details on demand—without counting repeated inspection as a new measurement.
2. **Governed Execution & Prerequisite Feedback**\
   The LLM proposes an analytical skill and optional settings; the controller resolves frequencies, bands, and segments against gear geometry and sampling metadata, checking method prerequisites prior to execution. Rejected calls, missing tachometer/phase references, and partial multiband results return structured feedback—never false negative fault evidence.
3. **Bounded Hypothesis Revision & Audited Finalization**\
   Observations map to both supporting and contradicting hypotheses. Deterministic fingerprinting caps duplicate or redundant modulation contributions, while LLM adjustments are bounded and anchored to specific evidence IDs. **Support scores**, **confidence**, and **severity** remain distinct quantities, and finalization checks can enforce qualified conclusions, retained alternatives, and follow-up recommendations before accepting a run.

👉 Dive deeper in the [**Illustrated Method Guide**](docs/method.md) ([简体中文](docs/method.zh-CN.md)) and [**Architecture & Extension Guide (Chinese)**](docs/architecture.md).

---

<a id="from-paper-to-code"></a>

## 🗺️ From Paper to Code (Core Reading Guide)

The repository combines a concise **research core** with a full-stack **interactive workbench and persistence layer**. If you are reviewing or extending the diagnostic method itself, start with the five core modules in the top table:

### 🎯 Core Method Modules (Start Here)

| Paper Mechanism | Primary Entry Points | Role |
| :--- | :--- | :--- |
| **Investigation Loop & Finalization** | [`agents/agentic_controller.py`](agents/agentic_controller.py), [`agents/agentic_runtime.py`](agents/agentic_runtime.py) | Sequential decision loop, action dispatch, budget control, and finalization gate |
| **Evidence State & Context Digest** | [`blackboard/`](blackboard/), [`agents/_blackboard_summary.py`](agents/_blackboard_summary.py) | Diagnostic blackboard, evidence graph, reasoning state, and compact prompt summaries |
| **Governed Parameter Resolution** | [`parameterization/`](parameterization/), [`agents/parameter_agent.py`](agents/parameter_agent.py) | Kinematic/sampling-aware band, order, spectral, and TSA parameter builders & guards |
| **DSP Algorithms & Diagnostic Skills** | [`dsp/`](dsp/), [`skills/`](skills/), [`agents/signal_agent.py`](agents/signal_agent.py) | Willis kinematics, quality checks, PSD/cepstrum, kurtogram/envelope, order tracking, TSA |
| **Hypothesis Scoring & Critic** | [`reasoning/`](reasoning/), [`agents/hypothesis_agent.py`](agents/hypothesis_agent.py), [`agents/critic_agent.py`](agents/critic_agent.py) | Evidence-to-hypothesis mapping, duplicate-aware aggregation, contradiction & confidence calibration |

### 🏗️ Supporting Platform Modules

| Subsystem | Directories | Role |
| :--- | :--- | :--- |
| **Domain RAG & Citations** | [`rag/`](rag/) | Formula/case/method chunking, local hybrid retrieval, optional NotebookLM backend, knowledge cards and citations |
| **Traceable Report Pipeline** | [`report/`](report/), [`agents/report_agent.py`](agents/report_agent.py) | Claim-evidence linking, faithfulness & confidence wording guards, bilingual Jinja2 HTML/MD/DOCX/PDF export |
| **API, Storage & Workbench** | [`app/`](app/), [`schemas/`](schemas/), [`db/`](db/), [`data/`](data/), [`frontend/`](frontend/) | FastAPI REST/SSE server, Pydantic contracts, SQLite/SQLAlchemy repositories, React/TS UI |

---

<a id="installation-and-startup"></a>

## ⚡ Quick Start

**Requirements:** Python `3.11+` and Node.js (supporting Vite 5). Run all backend commands from the repository root.

### 1. One-Time Environment Setup

```powershell
# Windows (PowerShell)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m scripts.init_db
```

```bash
# Linux / macOS
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
cp -n .env.example .env
.venv/bin/python -m scripts.init_db
```

### 2. Try Immediately Without API Keys (Synthetic Signal & Tool CLI)

Generate a synthetic planetary-gearbox demo signal and inspect registered DSP skills using the offline `mock` backend:

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_demo_signal
.\.venv\Scripts\python.exe -m scripts.skill_cli --list
```

*(Note: The `mock` provider verifies connectivity and signal-processing pipelines without API credentials; configure a real LLM backend below for actual automated diagnosis.)*

### 3. Launch Backend & Interactive Workbench

Configure your model credential in `.env` (for example `DEEPSEEK_API_KEY=...`), then start the FastAPI server (`http://127.0.0.1:8000`, Swagger docs at `/docs`):

```powershell
# Supported --llm-backend options: mock | deepseek | anthropic | claude | codex
.\.venv\Scripts\python.exe scripts\run_api.py --llm-backend deepseek
```

Start the frontend workbench in a second terminal and open `http://localhost:5173`:

```powershell
cd frontend
npm ci
npm run dev
```

*(Alternatively, run `npm run build` in `frontend/` and restart the backend to serve the compiled UI directly from `http://127.0.0.1:8000`.)*

<details>
<summary><b>⚙️ Advanced Configuration: Providers, Bilingual API, Logging, Optional Exports & Tests</b></summary>

- **Model Providers & RAG:** See [`docs/configuration.md`](docs/configuration.md) (Chinese) for Anthropic, Claude CLI, Codex CLI, and local / NotebookLM RAG settings. Keep `configs/` and `frontend/` intact when running from a source checkout.
- **Bilingual Run Contract (`report_language`):** Starting a run via UI or `POST /api/agentic-runs` with `"report_language": "en"` or `"zh"` (default `"zh"`) fixes the interface, LLM public reasoning/findings, knowledge queries, and report language for that task. Direct `POST /api/reports/generate` calls continue to use `language`. To upgrade an older local SQLite database with the language column while preserving data, re-run `python -m scripts.init_db`.
- **Full LLM Call Logging:** Enabled by default (`LLM_LOG_DISABLE=0` in `.env`), writing structured `LLM_CALL_START` / `prompt[...]` / `response` / `LLM_CALL_ERROR` entries to console, `logs/llm_calls.log`, and per-run `artifacts/<session_id>/agent_runs/<run_id>/backend.log`. Set `LLM_LOG_DISABLE=1` and restart to disable.
- **Optional DOCX & PDF Dependencies:** Install `.[documents]` for PDF/DOCX ingestion and DOCX export; install `.[pdf]` plus WeasyPrint system libraries for PDF export. When optional renderers are unavailable, export services record warnings and fall back—always inspect `warnings` on export responses.
- **Validation & Test Suites:**
  ```powershell
  # Backend isolated test suite (uses temporary DB & storage, never touches .env DB)
  .\.venv\Scripts\python.exe -m pytest

  # Frontend unit tests & production type-checked build
  cd frontend
  npm test
  npm run build
  ```
  To register new diagnostic skills, see [`docs/architecture.md`](docs/architecture.md) and [`docs/skills.md`](docs/skills.md).

</details>

---

<a id="scope-and-reproducibility-of-the-current-release"></a>

## 🧭 Research Scope, Reproducibility & Known Limitations

This release pairs the complete software framework with historical investigation records across four LLM configurations and five shared operating conditions from the companion study:

- **Operational support indices, not calibrated probabilities:** Method diversity or repeated analyses of the same recording do not constitute statistically independent measurements.
- **Report generation ≠ accepted finalization:** Runs that exhaust their budget or encounter unrecovered errors may still export a report without passing finalization checks; prose caveats do not automatically correct the underlying hypothesis state.
- **Single-channel observability boundaries:** Localized defects, manufacturing deviations, and transmission-path modulations can coexist or mask one another. Always interpret outputs alongside signal quality, operating speed/load, and domain-expert review.
- **What is included in this repository:** Full source code, synthetic demo generator, automated tests, and 12 representative report snapshots. Raw experimental recordings, private knowledge bases, the manuscript text, and exhaustive runtime logs are not bundled.
- **Known technical caveats:**
  - Two symmetry-audit hypothesis-scoring bias tests remain marked `xfail` as documented research baselines.
  - Self-contained HTML reports load web fonts and MathJax over the network; typography and formula rendering degrade gracefully offline.

---

<a id="current-release-and-related-publication"></a>

## 📄 Paper, Citation & License

This repository accompanies the paper ***Evidence-State-Guided LLM Agent for Planetary Gear Fault Diagnosis*** ([**arXiv:2612.13230**](https://arxiv.org/abs/2612.13230) · [**PDF**](https://arxiv.org/pdf/2612.13230)). If you find this work or codebase useful in your research, please cite:

```bibtex
@article{luo2026evidencestate,
  title   = {Evidence-State-Guided LLM Agent for Planetary Gear Fault Diagnosis},
  author  = {Luo, Shunan and Liu, Wanqiang and Wang, Yinbo and Dai, He and Long, Xinhua},
  journal = {arXiv preprint arXiv:2612.13230},
  year    = {2026},
  url     = {https://arxiv.org/abs/2612.13230}
}
```

Released under the [**MIT License**](LICENSE). Third-party packages remain subject to their respective licenses.
