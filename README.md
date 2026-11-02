# PlanetGearDiag-Agent

**English** | [简体中文](README.zh-CN.md)

**An evidence-state-guided LLM agent for planetary gear fault investigation.** The agent organizes successive signal analyses, revisits numerical evidence, and revises competing diagnostic hypotheses while retaining the basis and limitations of its conclusions.

[Workbench preview](#workbench-preview) · [Method and architecture](#method-and-architecture) · [Read the reports](#representative-investigations) · [Quick start](#installation-and-startup) · [Research scope](#scope-and-reproducibility-of-the-current-release)

## Why investigate through evidence?

Planetary gearbox vibration combines multiple meshing sources, changing transmission paths, and modulation from geometry and load sharing. A measured component can match more than one theoretical frequency. A fault label alone therefore leaves important questions unanswered: which observations support it, which alternatives remain plausible, and what examination could distinguish them?

This project treats diagnosis as a sequential investigation. Numerical tools compute observations; the LLM proposes examinations and interprets their results; a controller checks execution conditions and maintains evidence and hypothesis records. The resulting trail connects requested actions, actual settings, returned results, interpretation updates, and report statements.

## Workbench preview

Choose Chinese or English before starting an investigation. The selected language applies to the interface, new LLM analysis records, and the report, and remains fixed for that run. Existing records retain their original text. Click any screenshot to view it at full resolution.

**Follow an investigation in English.** The workbench brings together signal configuration, the sequence of analytical actions, candidate hypotheses, and measured spectra.

[![English workbench with analytical actions, candidate hypotheses, and spectrum observations](docs/images/English%20Page.png)](docs/images/English%20Page.png)

**Inspect the analysis behind an action.** Expanded entries show the LLM's recorded interpretation of observations and its rationale for subsequent examinations, alongside access to action arguments and execution status.

[![English analysis details expanded within the investigation record](docs/images/English%20detail%20Page.png)](docs/images/English%20detail%20Page.png)

For complete report examples, see [Representative investigations](#representative-investigations).

## Method and architecture

[![Diagnostic framework: initialization, investigation loop, and finalization pathways](docs/images/diagnostic-framework.png)](docs/images/diagnostic-framework.png)

*Diagnostic framework: deterministic initialization establishes baseline evidence; successive decisions connect context construction, governed execution, evidence updates, and finalization checks. Click the figure for the full-resolution image.*

### 1. Construct decisions from the evidence state

Each decision receives a frozen initialization snapshot, accumulated investigation history, and a rebuilt digest of current evidence, hypotheses, and remaining budget. Method-aware summaries keep the input compact. Evidence lookup and targeted spectrum inspection provide access to stored numerical detail when a summary is incomplete. Inspecting the same record does not create an independent measurement.

### 2. Turn analytical intentions into checked executions

The LLM selects an examination and may provide explicit settings. The controller resolves parameters from signal metadata and physical references, checks method prerequisites, and records the actual invocation. Rejection, missing phase data, execution errors, and partially successful multiband analyses remain visible as feedback for the next decision. A failed examination is not evidence that a fault is absent.

### 3. Revise hypotheses and retain uncertainty

Evidence is linked to supporting and contradicting hypotheses. Deterministic aggregation limits duplicate contributions; bounded, source-anchored interpretation adjustments record LLM revisions. Support scores, confidence, and severity are separate quantities. Finalization checks can require qualified conclusions, retained alternatives, and follow-up examinations. Generating a report alone does not establish accepted finalization.

The [illustrated method guide](docs/method.md) explains these mechanisms in more detail. The [implementation guide (Chinese)](docs/architecture.md) covers persistence and tool extension.

## Representative investigations

**Start with GPT 6 / S18** for a recorded investigation from decision input to report generation. Compare the four S18 investigations on the same signal, then inspect two S12 examples of numerical verification and interpretation limits.

| Condition | Model | What to inspect | Reports |
|---|---|---|---|
| S18 · 1800 rpm | GPT 6 | Runtime walkthrough and numerical reinspection | [English](artifacts/representative/sun1800rpm_codex6.0_en.html) · [中文](artifacts/representative/sun1800rpm_codex6.0.html) |
| S18 · 1800 rpm | GPT 5.5 | Analytical expansion and adaptation to missing prerequisites | [English](artifacts/representative/sun1800rpm_codex5.5_en.html) · [中文](artifacts/representative/sun1800rpm_codex5.5.html) |
| S18 · 1800 rpm | Opus 4.8 | Focused mechanism checks and hypothesis comparison | [English](artifacts/representative/sun1800rpm_opus4.8_en.html) · [中文](artifacts/representative/sun1800rpm_opus4.8.html) |
| S18 · 1800 rpm | DeepSeek 4.1 Flash | Retrieval-guided revision and weak-feature inspection | [English](artifacts/representative/sun1800rpm_ds4.1f_en.html) · [中文](artifacts/representative/sun1800rpm_ds4.1f.html) |
| S12 · 1200 rpm | GPT 6 | Numerical discrimination of nearby frequency components | [English](artifacts/representative/sun1200rpm_codex6_en.html) · [中文](artifacts/representative/sun1200rpm_codex6.html) |
| S12 · 1200 rpm | DeepSeek 4.1 Flash | Misuse of method outputs and its effect on hypothesis updates | [English](artifacts/representative/sun1200rpm_ds4.1f_en.html) · [中文](artifacts/representative/sun1200rpm_ds4.1f.html) |

All 12 reports are stored directly in [artifacts/representative/](artifacts/representative/). Files ending in `_en.html` are English translations; the corresponding files without `_en` are Chinese originals.

S18 and S12 are sun-gear-fault test conditions. This collection contains **six Chinese originals and six English translations**. The translations preserve historical decisions, errors, uncertainty, and review states; they are not new diagnostic runs. Original plot text retains its source language. A physical condition label does not guarantee unique localization from one vibration channel.

No application setup is needed to read the reports. If your repository viewer shows HTML source, download the desired HTML file from `artifacts/representative/` and open it in a browser. Images are embedded; web fonts and MathJax may require network access.

## From architecture to code

The React/TypeScript/Vite workbench calls the FastAPI backend. Session records, tools, and report generation share persistent identifiers so that observations can be traced back to their sources.

| Responsibility | Implementation entry points |
|---|---|
| Investigation loop, action dispatch, and finalization | [agents/agentic_controller.py](agents/agentic_controller.py), [agents/agentic_runtime.py](agents/agentic_runtime.py) |
| Diagnostic state and compact evidence context | [blackboard/](blackboard/), [agents/_blackboard_summary.py](agents/_blackboard_summary.py) |
| Parameter resolution and execution constraints | [agents/parameter_agent.py](agents/parameter_agent.py), [parameterization/](parameterization/) |
| Callable analysis tools and numerical algorithms | [skills/](skills/), [agents/signal_agent.py](agents/signal_agent.py), [dsp/](dsp/) |
| Evidence attribution, support aggregation, and confidence | [reasoning/](reasoning/), [agents/hypothesis_agent.py](agents/hypothesis_agent.py), [agents/critic_agent.py](agents/critic_agent.py) |
| Knowledge retrieval and citation records | [rag/](rag/) |
| Report construction, validation, and export | [agents/report_agent.py](agents/report_agent.py), [report/](report/) |
| API, schemas, persistence, and workbench | [app/](app/), [schemas/](schemas/), [db/](db/), [frontend/](frontend/) |

Available tools include signal-quality checks, spectra, resonance-band selection, envelope analysis, peak and sideband inspection, order analysis, and synchronous averaging. Applicability depends on the available signal, speed, and phase references. Reports can be exported as Markdown, HTML, or JSON; PDF and DOCX require optional dependencies.

## Installation and startup

Python 3.11+ is required. The frontend requires a Node.js environment that can run Vite 5. Run commands from this repository's root directory.

**Start an existing installation on Windows:**

```powershell
.\.venv\Scripts\python.exe scripts\run_api.py --llm-backend deepseek
```

This is the project's direct startup script. It loads `.env` from the repository root. Select `mock`, `claude`, `codex`, `anthropic`, or `deepseek` with `--llm-backend`; the default is `mock`. For DeepSeek, configure your own `DEEPSEEK_API_KEY` in `.env` first. On Linux/macOS, use `.venv/bin/python scripts/run_api.py --llm-backend deepseek`.

**Set up a new checkout once on Windows:**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m scripts.init_db
```

The first command creates the virtual environment; installation, `.env` creation, and database initialization are setup steps, not commands to repeat each time you start the server. If `.env` already exists, keep your current settings rather than copying the example over it. On Linux/macOS, create the environment with `python3 -m venv .venv`, use `.venv/bin/python` for the Python commands, and copy the example with `cp .env.example .env` only when needed. `python -m scripts.run_api --llm-backend deepseek` is also supported when the correct virtual environment is active.

The backend listens at `http://127.0.0.1:8000` by default. API documentation is available at `/docs`, and the health endpoint is `/api/health`.

Start the frontend in another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. The development server forwards `/api` requests to local port 8000. Alternatively, run `npm run build`, then restart the backend to serve the built frontend from the backend's root URL.

This setup is intended for running a source checkout. Keep the root `configs/` and `alembic/` directories and the frontend source, and start the application from the repository root. Installing the Python wheel alone is not a complete deployment.

Full LLM request and response logging is enabled by default with `LLM_LOG_DISABLE=0` in `.env`. The server prints `LLM_CALL_START`, role-labelled `prompt[...]` blocks, and `response`; failed calls retain their prompts and produce `LLM_CALL_ERROR`. Logs also go to `logs/llm_calls.log` and each diagnostic run's `artifacts/<session_id>/agent_runs/<run_id>/backend.log`. Set the flag to `1` to disable full request logging, and restart the backend after changing it.

## Demo and model configuration

### Interface and diagnostic language

Before starting a diagnostic task, select **诊断语言 / Diagnostic language: 中文 or English** in the left sidebar. This single choice controls the interface, the LLM's public diagnostic explanations and findings, and the report for new tasks. The browser remembers your preference. Each task's language is stored on the backend and is fixed once the task starts. Reopening or refreshing a task restores its saved language.

English tasks ask the LLM to write explanations, findings, hypothesis-update reasons, final reasoning, and knowledge queries in English from the start. The report's reasoning timeline preserves these recorded explanations. Fixed interface and evidence descriptions use local dictionaries; report narrative rewriting uses the selected language with a deterministic fallback. Asset names, user input, source quotations, old records, and existing images retain their source language. Both languages use the same numerical tools, scoring rules, and evidence-ID protocol. Independent LLM runs can still choose different investigative paths.

Generated HTML keeps its original language. Changing the preference for a new task does not rewrite earlier reports. In older tasks, `report_language=en` meant only that the report was requested in English; their original diagnostic records may remain Chinese. The representative English HTML files linked above are translations of historical exports. They are distinct from new English-language diagnostic runs. The application does not translate uploaded HTML or historical records.

API clients can set `"report_language": "en"` or `"zh"` in `POST /api/agentic-runs`; the default is Chinese. The existing field name is retained for API compatibility and now controls the output language throughout a new run. Direct calls to `POST /api/reports/generate` continue to use the existing `language` field.

For an older local database, run `.\.venv\Scripts\python.exe -m scripts.init_db` to add the language field, defaulting existing tasks to Chinese while preserving tasks and reports. Deployments managed with Alembic should run `.\.venv\Scripts\python.exe -m scripts.init_db --use-alembic` (or use the equivalent virtual-environment Python on Linux/macOS).

### Synthetic signal and models

Create a synthetic signal and demo asset without downloading real experimental data:

```powershell
python -m scripts.ingest_demo_signal
python -m scripts.skill_cli --list
```

The default configuration uses the `mock` provider and local RAG. You can start the service and test signal-processing tools without model credentials. The mock provider supports connectivity and development tests; it does not produce meaningful automated diagnostic conclusions. Configure your own provider for actual automated diagnosis; the DeepSeek startup command is shown above.

For Claude, Codex CLI, and other provider settings, see the [configuration guide (Chinese)](docs/configuration.md). Model names are configured by the user. Third-party models and remote knowledge services may incur charges.

## Development and validation

```powershell
python -m pytest
```

Tests create isolated databases and storage in temporary directories and do not use the application database configured in `.env`. In `frontend/`, run `npm test` to check task-start parameters and `npm run build` for type checking and a production build. To add tools, see the [architecture guide (Chinese)](docs/architecture.md) and [skill reference (Chinese)](docs/skills.md).

## Scope and reproducibility of the current release

The current release includes selected investigation records from four model configurations and five shared conditions, with one original run for each pair in the associated study. These records expose limitations in evidence interpretation and hypothesis updates. They do not establish a universal model ranking or diagnostic accuracy benchmark; task wording, historical context, and some initialization outcomes differ.

- **Support scores are operational indices, not calibrated probabilities.** Method diversity and repeated analyses of one signal do not establish independent measurements.
- **Tool success and report generation are distinct from diagnostic acceptance.** A run can exhaust its budget or stop after failure without accepted finalization. Acknowledging a limitation in prose does not guarantee that the hypothesis state has been corrected.
- **Single-channel observability limits attribution.** Local faults, geometric deviations, and transmission-path modulation may coexist or mask one another. Interpret conclusions with signal quality, operating conditions, and expert review.
- **The release provides code and selected report snapshots.** Raw experimental signals, private knowledge bases, the manuscript itself, and complete runtime records are not included. The synthetic demo exercises the software workflow; it does not reproduce the paper's experimental signals or conclusions.

## Current limitations

- Historical migrations and the current ORM schema still differ; the strict alignment test is marked `xfail`. Fresh local environments use `create_all` by default. Review migration scripts before upgrading an existing deployment.
- Two known hypothesis-scoring biases remain in the symmetry audit; their tests retain `xfail` markers.
- Install `.[documents]` for PDF/DOCX ingestion and DOCX export. Install `.[pdf]` and configure WeasyPrint's system dependencies for PDF export. If optional dependencies are missing or rendering fails, the current renderers return warnings and may write text or HTML under the requested file extension. Callers must inspect the export record's `warnings`.
- HTML reports use external resources for web fonts and MathJax. Fonts and formula rendering may degrade offline.
- Interpret diagnostic conclusions alongside actual operating conditions, signal quality, and expert review.

## Current release and related publication

**Evidence State Guided LLM Agent for Planetary Gear Fault Diagnosis**  
Shunan Luo, Wanqiang Liu, Yinbo Wang, He Dai, and Xinhua Long.

The current release and the selected historical reports correspond to the study *Evidence State Guided LLM Agent for Planetary Gear Fault Diagnosis* (manuscript version V51). The framework and method figures in this documentation are adapted from that version for web display. This repository may continue to develop beyond the version described in the manuscript; publication metadata and a persistent paper link will be added when available.

## License

This project uses the [MIT License](LICENSE). Third-party dependencies retain their own licenses. The repository includes selected diagnostic report snapshots, but does not include raw experimental data, private knowledge bases, manuscripts, or complete execution records.
