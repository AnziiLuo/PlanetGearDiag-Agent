<div align="center">

# ⚙️ PlanetGearDiag-Agent

**面向行星齿轮箱故障诊断的「证据状态引导」大模型智能体**

*告别黑盒贴标签与盲目工具套壳：围绕证据状态组织多轮信号调查、受控执行数字信号处理工具、按需回查原始频谱数值，并完整保留竞争假设与结论边界。*

[![arXiv](https://img.shields.io/badge/arXiv-2612.13230-b31b1b.svg)](https://arxiv.org/abs/2612.13230)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)
[![Backend: FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg)](app/main.py)
[![Workbench: React + Vite](https://img.shields.io/badge/Workbench-React%20%2B%20TS-61DAFB.svg)](frontend/)
[![Language](https://img.shields.io/badge/UI%20%26%20Report-中文%20%7C%20English-orange.svg)](#工作台预览)

[**📄 论文 (arXiv)**](https://arxiv.org/abs/2612.13230) · [**🔍 在线读真实报告**](#代表性调查案例) · [**🖥️ 双语工作台**](#工作台预览) · [**🧠 方法与架构**](#方法与架构) · [**🗺️ 核心代码导读**](#从论文到代码) · [**⚡ 快速开始**](#安装与启动) · [**English**](README.md)

</div>

---

## 💡 为什么行星齿轮诊断需要“证据状态引导”？

行星齿轮箱的振动信号同时叠加了多处啮合激励、时变传递路径，以及由几何偏差与载荷分配引起的复杂调制——**同一个实测频率分量，往往可以同时对应多种物理故障机制**。如果只输出一个孤立的“故障类别标签”，最关键的工程问题依然没有答案：*哪些实测证据支撑该结论？还有哪些竞争解释尚未排除？下一步做什么检查能把它们区分开？*

**PlanetGearDiag-Agent** 将故障诊断建模为**受控的序贯调查（Sequential Investigation）闭环**，而非单次黑盒分类或自由散漫的多轮对话：

| 核心维度 | 传统端到端分类模型 | 普通工具调用 LLM Agent | **PlanetGearDiag-Agent（本项目）** |
| :--- | :--- | :--- | :--- |
| **决策上下文** | 固定输入张量，无中间推理链路 | 对话历史不断堆积原始输出，易漂移、遗忘或重复计分 | **证据状态黑板**：冻结初始化基线 + 方法感知压缩摘要 + 按需回查数值（重复查看不计为新观测） |
| **工具参数与调用** | 固定信号预处理流水线 | LLM 自由填参，常违反采样定理或在无转速前提下硬跑阶次分析 | **受控执行网关**：结合齿轮运动学与采样元数据自动补全参数，并在执行前强制核验方法前提 |
| **异常与缺失前提** | 直接报错中断或静默失效 | 极易把“工具报错/缺少键相/未检出”误判为“设备无故障” | **显式执行反馈**：前置条件拦截、缺少相位参考及多频带部分成功均作为适用性反馈，引导自动改道 |
| **假设演化与结论** | 单一高置信度分类概率 | 易受提示词引导产生过度自信的文字结论 | **解耦支持度、置信度与严重度**，记录带来源锚点的有界修正，终结审计强制保留竞争假设与后续建议 |

---

<a id="代表性调查案例"></a>

## 🔍 代表性调查案例（免安装直读）

仓库内置 **12 份真实太阳轮故障试验工况（S18 · 1800 rpm / S12 · 1200 rpm）的自包含 HTML 诊断报告**（提供中英双语版本，完整保留每一步决策、参数核验、报错、不确定性与审计状态）。

> **阅读方式：** 直接点击下方表格中的链接即可通过 **GitHub Pages** 在浏览器中在线查看完整渲染版报告（全部频谱与图表均已内嵌；原始 `.html` 文件亦保存在 [`artifacts/representative/`](artifacts/representative/) 目录下供离线打开）。

| 试验工况 | 驱动模型 | 核心看点与调查亮点 | 在线直读报告 |
| :--- | :--- | :--- | :--- |
| **S18 · 1800 rpm** | **GPT 6** | 🏆 **推荐首看（完整闭环）**：从多频带包络分析、识别提示摘要截断，到定向回查频谱数值并收敛结论的全流程 | [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_codex6.0.html) · [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_codex6.0_en.html) |
| **S18 · 1800 rpm** | **GPT 5.5** | 🔄 **缺失前提下的自适应改道**：当高阶同步方法因缺少相位/转速前提被受控拦截后，如何自动切换解调与边带核验路径 | [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_codex5.5.html) · [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_codex5.5_en.html) |
| **S18 · 1800 rpm** | **Opus 4.8** | 🎯 **紧凑机制辨析**：聚焦核心故障机理验证与竞争假设横向对比 | [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_opus4.8.html) · [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_opus4.8_en.html) |
| **S18 · 1800 rpm** | **DeepSeek 4.1 Flash** | 📚 **知识检索引导与弱特征核查**：结合领域检索修正解释并回查低幅值特征分量 | [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_ds4.1f.html) · [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1800rpm_ds4.1f_en.html) |
| **S12 · 1200 rpm** | **GPT 6** | 🔬 **相近特征频率的硬核区分**：当多个理论特征频率高度邻近时，如何通过高分辨率数值复核排除混淆项 | [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1200rpm_codex6.html) · [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1200rpm_codex6_en.html) |
| **S12 · 1200 rpm** | **DeepSeek 4.1 Flash** | ⚠️ **失效透明复盘**：真实展示模型误读工具输出后如何影响假设分数——直观体现可追溯证据链的价值 | [中文](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1200rpm_ds4.1f.html) · [English](https://anziiluo.github.io/PlanetGearDiag-Agent/artifacts/representative/sun1200rpm_ds4.1f_en.html) |

*注：试验台物理工况标签并不意味着单通道振动足以唯一定位故障。*

---

<a id="工作台预览"></a>

## 🖥️ 中英双语交互工作台

启动调查前可在左侧一键选择 **中文** 或 **English**——该选项会在整次运行期间统一锁定**界面文案、LLM 实时公开推理与发现、知识库提问及最终诊断报告语言**，同时底层共享完全一致的数值工具与评分准则。*（点击任意截图可查看全分辨率原图。）*

| 任务配置与诊断启动 | 多轮调查记录、假设看板与频谱复核 |
| :---: | :---: |
| [![中文启动页：诊断语言、齿轮结构、信号和诊断目标配置](docs/images/中文页面起始页.png)](docs/images/中文页面起始页.png) | [![中文诊断完成页：分析动作、候选假设、频谱观测和报告入口](docs/images/中文页面最终页.png)](docs/images/中文页面最终页.png) |
| *配置诊断语言、行星轮系结构参数、目标振动信号与调查目标。* | *实时追踪每一步工具调用、参数校验结果、候选假设演化与实测频谱，并一键查看报告。* |

---

<a id="方法与架构"></a>

## 🧠 方法与架构

[![诊断框架：确定性初始化、迭代调查和最终放行路径](docs/images/diagnostic-framework.png)](docs/images/diagnostic-framework.png)

*总体诊断框架：确定性初始化建立信号质量与运动学基线；迭代决策串联“证据状态上下文构建 → 受约束工具执行 → 竞争假设修订 → 终结放行审计”。*

1. **从证据状态构建决策上下文**\
   每轮决策由“冻结初始化快照 + 可压缩历史动作 + 实时重建的当前证据/假设/预算摘要”组装而成。不同信号工具采用专属摘要策略避免原始长数组撑爆上下文；当摘要被截断或需核实弱峰时，模型可通过**证据读取**与**定向频谱查询**回查底层存储数值，且重复查看同一记录绝不重复累加支持度。
2. **将分析意图转化为受控执行**\
   LLM 提出检查意图与可选参数；控制器结合采样率、信号长度和行星齿轮理论特征频率自动补全并校验执行计划。参数越界、缺少键相/转速参考或多频带部分成功均会原样记录并反馈给下一轮决策——**工具调用失败绝不等同于“故障不存在”**。
3. **修订竞争假设并保留不确定性**\
   观测证据同时关联支持与反对假设：确定性指纹聚合抑制同源调制特征的重复加分，带证据锚点的有界调整记录 LLM 的解释修正。系统严格区分**支持分数（Support）**、**置信度（Confidence）**与**严重度（Severity）**；终结检查可驳回自相矛盾的结论，强制保留竞争解释与后续复核建议（生成报告本身不代表通过最终放行）。

👉 机制细节与分步图解请参阅 [**方法图解（中文）**](docs/method.zh-CN.md)（[English](docs/method.md)），存储结构与新工具接入请参阅 [**架构与开发说明**](docs/architecture.md)。

---

<a id="从论文到代码"></a>

## 🗺️ 从论文到代码（核心导读路径）

本仓库既包含精炼的**论文核心算法实现**，也配备了完整的**可视化工作台与持久化工程层**。如果你希望快速审阅或复现论文核心机制，建议直接按下方第一张表阅读：

### 🎯 论文核心机制入口（优先阅读）

| 论文核心机制 | 关键代码入口 | 模块职责 |
| :--- | :--- | :--- |
| **序贯调查循环与终结放行** | [`agents/agentic_controller.py`](agents/agentic_controller.py)、[`agents/agentic_runtime.py`](agents/agentic_runtime.py) | 调查主循环、动作分发、预算控制与终结审计门控 |
| **证据状态黑板与紧凑摘要** | [`blackboard/`](blackboard/)、[`agents/_blackboard_summary.py`](agents/_blackboard_summary.py) | 诊断黑板、证据图谱、推理状态维护与方法感知摘要压缩 |
| **受控参数解析与物理约束** | [`parameterization/`](parameterization/)、[`agents/parameter_agent.py`](agents/parameter_agent.py) | 基于采样率与齿轮几何构建并校验频带、阶次、谱分析及 TSA 参数 |
| **DSP 数值算法与分析技能** | [`dsp/`](dsp/)、[`skills/`](skills/)、[`agents/signal_agent.py`](agents/signal_agent.py) | Willis 行星运动学、质量评估、PSD/倒谱、谱峭度/包络解调、阶次分析、同步平均 |
| **证据归因、假设评分与审计** | [`reasoning/`](reasoning/)、[`agents/hypothesis_agent.py`](agents/hypothesis_agent.py)、[`agents/critic_agent.py`](agents/critic_agent.py) | 证据-假设映射、防重复支持聚合、矛盾检测、置信度与严重度校准 |

### 🏗️ 平台支撑与交互模块

| 子系统 | 对应目录 | 模块职责 |
| :--- | :--- | :--- |
| **领域知识检索（RAG）** | [`rag/`](rag/) | 公式/案例/方法专用分块、本地混合检索、可选 NotebookLM 后端、知识卡与引用 |
| **可追溯多格式报告流水线** | [`report/`](report/)、[`agents/report_agent.py`](agents/report_agent.py) | 论断（Claim）与证据/引用绑定、忠实度与措辞护栏、Jinja2 双语 HTML/MD/DOCX/PDF 导出 |
| **API、持久化与前端工作台** | [`app/`](app/)、[`schemas/`](schemas/)、[`db/`](db/)、[`data/`](data/)、[`frontend/`](frontend/) | FastAPI REST/SSE 服务、Pydantic 契约、SQLite/SQLAlchemy 仓储与 React/TS 工作台 |

---

<a id="安装与启动"></a>

## ⚡ 快速开始

**环境要求：** Python `3.11+`；前端需支持运行 Vite 5 的 Node.js 环境。以下后端命令均在**仓库根目录**下执行。

### 1. 首次环境初始化（仅需执行一次）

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

### 2. 无需 API Key 即刻体验（合成信号与技能 CLI）

默认配置使用离线 `mock` 后端与本地检索，无需配置任何大模型密钥即可生成合成行星齿轮振动信号并测试信号处理工具链：

```powershell
.\.venv\Scripts\python.exe -m scripts.ingest_demo_signal
.\.venv\Scripts\python.exe -m scripts.skill_cli --list
```

*（注：`mock` 模式仅用于连通性与信号处理开发验证；运行真实自动化诊断请按下方配置模型凭据。）*

### 3. 启动后端服务与双语工作台

在 `.env` 中填入你的模型密钥（例如 `DEEPSEEK_API_KEY=...`），启动 FastAPI 后端（默认监听 `http://127.0.0.1:8000`，接口文档位于 `/docs`）：

```powershell
# --llm-backend 可选：mock | deepseek | anthropic | claude | codex
.\.venv\Scripts\python.exe scripts\run_api.py --llm-backend deepseek
```

打开第二个终端启动前端开发服务器，并在浏览器访问 `http://localhost:5173`：

```powershell
cd frontend
npm ci
npm run dev
```

*（也可在 `frontend/` 下执行 `npm run build` 后重启后端，直接通过 `http://127.0.0.1:8000` 访问构建好的前端页面。）*

<details>
<summary><b>⚙️ 进阶说明：多模型配置、双语 API 契约、LLM 日志、PDF/DOCX 导出与测试套件</b></summary>

- **多模型与知识库配置：** Anthropic、Claude CLI、Codex CLI 及本地 / NotebookLM 检索设置详见 [`docs/configuration.md`](docs/configuration.md)。源码运行时请保留根目录下的 `configs/` 与 `frontend/`，勿将单独安装 Python wheel 当作完整部署。
- **双语 API 字段与旧库升级：** 通过 `POST /api/agentic-runs` 启动任务时可传入 `"report_language": "zh"` 或 `"en"`（默认 `"zh"`），统一控制该任务的界面、LLM 过程分析、知识库提问与报告语言；独立报告接口 `POST /api/reports/generate` 仍使用 `language` 字段。若需为旧版本地数据库补充语言字段（保留历史数据），执行 `python -m scripts.init_db`。
- **完整 LLM 调用日志：** `.env` 默认开启 `LLM_LOG_DISABLE=0`，在终端、`logs/llm_calls.log` 以及每次运行的 `artifacts/<session_id>/agent_runs/<run_id>/backend.log` 中记录完整的 `LLM_CALL_START`、`prompt[...]`、`response` 与 `LLM_CALL_ERROR`。设为 `1` 并重启后端即可关闭。
- **可选文档与 PDF 依赖：** 安装 `.[documents]` 可启用 PDF/DOCX 文档入库与 DOCX 报告导出；安装 `.[pdf]` 并配置 WeasyPrint 系统依赖可启用 PDF 导出。缺少可选依赖或渲染失败时导出接口会返回降级结果与警告，调用方请检查返回记录中的 `warnings`。
- **运行自动化测试与扩展工具：**
  ```powershell
  # 后端隔离测试（自动使用临时目录与独立库，不污染 .env 业务数据库）
  .\.venv\Scripts\python.exe -m pytest

  # 前端参数单测与生产类型检查构建
  cd frontend
  npm test
  npm run build
  ```
  新增信号处理工具或诊断技能请参考 [`docs/architecture.md`](docs/architecture.md) 与 [`docs/skills.md`](docs/skills.md)。

</details>

---

<a id="当前版本的研究范围与复现边界"></a>

## 🧭 当前版本的研究范围与复现边界

当前版本公开了完整的诊断框架源码，并收录了配套研究中四种模型配置在五个共同工况下的代表性原始调查记录：

- **支持分数是运行期指标，而非校准概率：** 同一段振动信号上的多方法交叉分析或重复查看，并不构成统计独立的物理测量。
- **工具成功、生成报告 ≠ 诊断放行：** 预算耗尽或未恢复的执行错误仍可能导出阶段性报告而未通过终结放行；模型在文字中承认局限，也不代表底层假设评分已被自动修正。
- **单通道可观测性存在物理上限：** 局部损伤、制造安装偏差与传递路径调制可能并存或相互掩盖，诊断结论须结合信号质量、实际转速载荷工况与专家复核综合研判。
- **开源仓库包含边界：** 仓库提供完整源码、合成演示信号生成器、自动化测试与 12 份精选报告快照；不包含原始试验台信号、私有知识库、论文正文稿件及全量运行日志。
- **已知工程限制：**
  - 对称性审计中保留两项已知假设评分偏置基线测试（标记为 `xfail`）。
  - 自包含 HTML 报告依赖外部网络加载字体与 MathJax，完全离线浏览时排版与公式渲染可能降级。

---

<a id="当前版本与相关论文"></a>

## 📄 相关论文、引用与许可证

本仓库为研究论文 ***Evidence-State-Guided LLM Agent for Planetary Gear Fault Diagnosis*** 的官方开源实现（[**arXiv:2612.13230**](https://arxiv.org/abs/2612.13230) · [**PDF 全文**](https://arxiv.org/pdf/2612.13230)）。如本工作对您的研究有帮助，欢迎引用：

```bibtex
@article{luo2026evidencestate,
  title   = {Evidence-State-Guided LLM Agent for Planetary Gear Fault Diagnosis},
  author  = {Luo, Shunan and Liu, Wanqiang and Wang, Yinbo and Dai, He and Long, Xinhua},
  journal = {arXiv preprint arXiv:2612.13230},
  year    = {2026},
  url     = {https://arxiv.org/abs/2612.13230}
}
```

本项目采用 [**MIT License**](LICENSE) 开源，第三方依赖遵循其各自许可证。
