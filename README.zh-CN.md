# PlanetGearDiag-Agent

[English](README.md) | **简体中文**

**证据状态驱动的行星齿轮故障诊断 LLM Agent。** 系统组织多轮信号分析、回查数值证据、修订竞争假设，并保留诊断结论的依据与适用边界。

[工作台预览](#工作台预览) · [方法与架构](#方法与架构) · [阅读诊断报告](#代表性调查案例) · [快速开始](#安装与启动) · [研究范围](#当前版本的研究范围与复现边界)

## 为什么需要围绕证据开展调查

行星齿轮箱的振动包含多处啮合激励、时变传递路径，以及几何偏差和载荷分配引起的调制。同一个频率分量可能对应多种机制。仅给出故障标签，无法解释哪些观测支持这一判断、哪些替代解释仍然成立，以及下一步检查如何区分它们。

本项目将诊断组织为连续调查：数值工具计算观测，LLM 提出检查并解释结果，控制器检查执行条件、维护证据与假设记录。调查记录将分析请求、实际参数、工具结果、解释修订与报告陈述联系起来，便于追溯和复核。

## 工作台预览

开始调查前可选择中文或英文，页面、新生成的 LLM 分析记录和报告使用所选语言，并在本次运行期间锁定。历史记录保留原文。点击任意截图可查看原图。

**配置诊断任务。** 选择诊断语言、齿轮结构、振动信号并填写诊断目标，启动调查。

[![中文启动页：诊断语言、齿轮结构、信号和诊断目标配置](docs/images/中文页面起始页.png)](docs/images/中文页面起始页.png)

**查看完成后的调查记录。** 工作台保留分析动作、候选假设评分和频谱观测，并提供报告入口；各步骤的校验结果也保留在记录中，便于复核。

[![中文诊断完成页：分析动作、候选假设、频谱观测和报告入口](docs/images/中文页面最终页.png)](docs/images/中文页面最终页.png)

完整报告示例见[代表性调查案例](#代表性调查案例)。

## 方法与架构

[![诊断框架：确定性初始化、迭代调查和最终放行路径](docs/images/diagnostic-framework.png)](docs/images/diagnostic-framework.png)

*诊断总体框架：确定性初始化建立基线证据，后续决策连接上下文构建、受约束执行、证据更新与最终检查。*

### 1. 从证据状态构建决策上下文

每次决策接收冻结的初始化快照、累计调查历史，以及根据当前证据、假设和剩余预算重建的摘要。不同分析方法采用相应的结果压缩方式；摘要不完整时，可通过证据读取和定向频谱查询回查已存储的数值。重复查看同一记录不会产生独立测量。

### 2. 将分析意图转化为经过检查的执行

LLM 选择检查方法，并可指定参数。控制器结合信号元数据和物理参照补全参数，检查方法前提，并记录实际调用。请求被拒绝、缺少相位、执行失败或多频带部分成功都会作为反馈进入下一轮决策。检查失败不能用来证明故障不存在。

### 3. 修订竞争假设并保留不确定性

证据与支持、反对的假设建立关联。确定性聚合限制重复贡献；具有来源锚点的有界调整记录 LLM 的解释修订。支持分数、置信度和严重度分别处理。最终检查可能要求限定结论、保留替代解释并提出后续检查；生成报告本身不代表通过最终放行。

[方法图解](docs/method.zh-CN.md) 进一步介绍以上机制；[架构与开发说明](docs/architecture.md) 介绍持久化和工具扩展方式。

## 代表性调查案例

**建议先读 GPT 6 / S18**，了解一次从决策输入到报告生成的调查流程。随后比较四种模型对同一 S18 信号的分析，再阅读两份 S12 报告中的数值核验与解释局限。

| 工况 | 模型 | 阅读重点 | 报告 |
|---|---|---|---|
| S18 · 1800 rpm | GPT 6 | 完整流程与数值回查 | [English](artifacts/representative/sun1800rpm_codex6.0_en.html) · [中文](artifacts/representative/sun1800rpm_codex6.0.html) |
| S18 · 1800 rpm | GPT 5.5 | 分析方法扩展与缺失前提后的调整 | [English](artifacts/representative/sun1800rpm_codex5.5_en.html) · [中文](artifacts/representative/sun1800rpm_codex5.5.html) |
| S18 · 1800 rpm | Opus 4.8 | 较集中的机制检查与假设比较 | [English](artifacts/representative/sun1800rpm_opus4.8_en.html) · [中文](artifacts/representative/sun1800rpm_opus4.8.html) |
| S18 · 1800 rpm | DeepSeek 4.1 Flash | 检索引导的修订与弱分量回查 | [English](artifacts/representative/sun1800rpm_ds4.1f_en.html) · [中文](artifacts/representative/sun1800rpm_ds4.1f.html) |
| S12 · 1200 rpm | GPT 6 | 相近频率分量的数值区分 | [English](artifacts/representative/sun1200rpm_codex6_en.html) · [中文](artifacts/representative/sun1200rpm_codex6.html) |
| S12 · 1200 rpm | DeepSeek 4.1 Flash | 方法输出误用及其对假设更新的影响 | [English](artifacts/representative/sun1200rpm_ds4.1f_en.html) · [中文](artifacts/representative/sun1200rpm_ds4.1f.html) |

全部 12 份报告直接存放在 [artifacts/representative/](artifacts/representative/) 下。文件名以 `_en.html` 结尾的是英文译本，对应不带 `_en` 的文件是中文原件。

S18、S12 分别为太阳轮故障试验工况。这里提供 **六份中文原始报告与六份英文译本**。译本保留历史决策、错误判断、不确定性和审阅状态，不是重新运行的诊断；原有图内文字保留原语言。物理工况标签也不意味着单通道信号足以唯一定位故障。

阅读报告无需启动应用。如果仓库页面显示 HTML 源码，请从 `artifacts/representative/` 下载所需的 HTML 文件，并在浏览器中直接打开。图片已内嵌，网络字体和 MathJax 可能需要联网。

## 从架构到代码

React/TypeScript/Vite 工作台通过 API 调用 FastAPI 后端。会话记录、分析工具和报告通过持久化标识符关联，支持从观测追溯到来源。

| 职责 | 实现入口 |
|---|---|
| 调查循环、动作分发与最终检查 | [agents/agentic_controller.py](agents/agentic_controller.py)、[agents/agentic_runtime.py](agents/agentic_runtime.py) |
| 诊断状态与证据摘要 | [blackboard/](blackboard/)、[agents/_blackboard_summary.py](agents/_blackboard_summary.py) |
| 参数解析与执行约束 | [agents/parameter_agent.py](agents/parameter_agent.py)、[parameterization/](parameterization/) |
| 可调用分析工具与数值算法 | [skills/](skills/)、[agents/signal_agent.py](agents/signal_agent.py)、[dsp/](dsp/) |
| 证据归因、支持聚合与置信度 | [reasoning/](reasoning/)、[agents/hypothesis_agent.py](agents/hypothesis_agent.py)、[agents/critic_agent.py](agents/critic_agent.py) |
| 知识检索与引用记录 | [rag/](rag/) |
| 报告构建、校验与导出 | [agents/report_agent.py](agents/report_agent.py)、[report/](report/) |
| API、数据结构、持久化与工作台 | [app/](app/)、[schemas/](schemas/)、[db/](db/)、[frontend/](frontend/) |

工具覆盖信号质量检查、频谱、共振频带选择、包络分析、峰值与边带检查、阶次分析及同步平均。具体方法能否使用取决于信号、转速和相位参照。报告支持 Markdown、HTML 和 JSON 导出；PDF、DOCX 需要可选依赖。

## 安装与启动

需要 Python 3.11+。前端需要能够运行 Vite 5 的 Node.js 环境。以下命令均从本仓库根目录执行。

**Windows 已安装环境的日常启动：**

```powershell
.\.venv\Scripts\python.exe scripts\run_api.py --llm-backend deepseek
```

这是项目提供的直接启动脚本，会从仓库根目录读取 `.env`。`--llm-backend` 可选 `mock`、`claude`、`codex`、`anthropic`、`deepseek`，默认是 `mock`。使用 DeepSeek 前，请先在 `.env` 中配置自己的 `DEEPSEEK_API_KEY`。Linux/macOS 使用 `.venv/bin/python scripts/run_api.py --llm-backend deepseek`。

**Windows 首次检出时安装一次：**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m scripts.init_db
```

创建虚拟环境、安装依赖、复制 `.env` 和初始化数据库都属于首次安装，不必在每次启动时重复。如果已有 `.env`，保留原有配置，无需再次复制示例文件。Linux/macOS 使用 `python3 -m venv .venv` 创建环境，后续 Python 命令使用 `.venv/bin/python`；仅在需要时用 `cp .env.example .env` 创建配置。如果已经激活正确的虚拟环境，也可以使用 `python -m scripts.run_api --llm-backend deepseek`。

后端默认监听 `http://127.0.0.1:8000`，API 文档位于 `/docs`，健康检查位于 `/api/health`。

在另一个终端启动前端：

```powershell
cd frontend
npm ci
npm run dev
```

打开 `http://localhost:5173`。开发服务器将 `/api` 请求转发到本机 8000 端口。也可以执行 `npm run build`，再重启后端，通过后端根地址访问构建后的页面。

安装方式面向源码检出后的运行：请保留根目录的 `configs/`、`alembic/` 和前端源码，并从根目录启动。不要把单独安装 Python wheel 当作完整部署。

服务端默认展示完整 LLM 请求与回答：`.env` 中的 `LLM_LOG_DISABLE=0` 会输出 `LLM_CALL_START`、按角色区分的 `prompt[...]` 和 `response`；调用失败时仍保留请求并输出 `LLM_CALL_ERROR`。同时写入 `logs/llm_calls.log`，每次诊断的独立日志位于 `artifacts/<session_id>/agent_runs/<run_id>/backend.log`。设为 `1` 可关闭完整请求日志，修改后需要重启后端。

## 演示与模型配置

### 界面与诊断语言

在左侧选择 **诊断语言 / Diagnostic language：中文或 English**，再开始任务。这个选项统一控制界面、新任务的 LLM 公开分析与发现，以及最终报告。浏览器会记住选择；任务语言保存在后端，启动后固定。刷新或重新打开同一任务时恢复该任务保存的语言。

English 模式要求 LLM 从开始就用英语撰写分析说明、发现、假设调整理由、最终说明及知识库问题；报告的推理时间线保留实际生成的记录。界面和固定证据说明使用本地词典，报告叙述按所选语言生成并提供确定性回退。设备名称、用户输入、原始引用、旧记录和已有图像保留原语言。两种语言共用数值工具、评分规则和证据 ID 协议；两次独立的 LLM 运行仍可能选择不同的调查路径。

已生成的 HTML 保持原语言。调整新任务的语言不会重写旧报告。旧任务中的 `report_language=en` 仅表示报告选择英语，其原始分析记录仍可能是中文。上方代表性英文 HTML 是历史中文报告的译本，与新运行的英文诊断不同。当前版本不提供上传 HTML 或历史记录翻译。

API 客户端在 `POST /api/agentic-runs` 请求中设置 `"report_language": "en"` 或 `"zh"`，省略时为中文。为兼容现有 API，字段名称保持不变，现在控制新任务全过程的输出语言。直接调用 `POST /api/reports/generate` 时继续使用已有的 `language` 字段。

使用旧版本地数据库的用户可以运行 `.\.venv\Scripts\python.exe -m scripts.init_db`，为旧任务补充默认中文的语言字段；此操作保留现有任务和报告。使用 Alembic 管理数据库的部署执行 `.\.venv\Scripts\python.exe -m scripts.init_db --use-alembic`（Linux/macOS 使用对应的虚拟环境 Python）。

### 合成信号与模型

生成一条合成信号和演示资产，无需下载真实实验数据：

```powershell
python -m scripts.ingest_demo_signal
python -m scripts.skill_cli --list
```

默认使用 `mock` 提供者和本地 RAG，无需模型凭据即可启动服务并测试信号处理工具。`mock` 仅用于连通性与开发测试，不能生成有意义的自动诊断结论。真实自动诊断需要自行配置模型提供者；DeepSeek 的启动命令见上文。

Claude、Codex CLI 及其他提供者的配置见 [配置说明](docs/configuration.md)。模型名称由使用者配置。第三方模型和远程知识服务可能产生费用。

## 开发与验证

```powershell
python -m pytest
```

测试在临时目录创建独立数据库和存储，不使用 `.env` 中的业务数据库。在 `frontend/` 目录中运行 `npm test` 检查任务启动参数，通过 `npm run build` 执行类型检查和构建。新增工具请参考 [架构说明](docs/architecture.md) 和 [技能速查](docs/skills.md)。

## 当前版本的研究范围与复现边界

当前版本收录的历史调查来自四种模型配置与五个共同工况，相关研究中每个组合采用一次原始运行。这些记录揭示了证据解释和假设更新的局限。任务措辞、历史上下文和部分初始化结果存在差异，不能据此建立通用模型排名或诊断准确率基准。

- **支持分数是运行中的支持指标，不是校准概率。** 方法多样或重复处理同一信号不等于获得独立测量。
- **工具执行成功、生成报告与诊断放行是不同状态。** 预算耗尽或未恢复的失败可以使运行在未通过放行时停止；文字中承认局限，也不保证假设状态已经修正。
- **单通道可观测性限制故障归因。** 局部故障、几何偏差和传递路径调制可能共存或相互掩盖，结论应结合信号质量、运行工况和专家复核理解。
- **开源内容包含代码与选定报告快照。** 不包含实验原始信号、私人知识库、论文稿件或完整运行记录。合成信号演示用于运行软件流程，不能复现论文实验信号及其结论。

## 当前限制

- 历史迁移与当前 ORM 仍存在结构差异，严格对齐测试已有 `xfail`。全新本地环境默认用 `create_all` 初始化；迁移升级现有部署前应检查迁移脚本。
- 对称性审计另有两项已知假设评分偏置，相关测试保留 `xfail` 标记。
- 安装 `.[documents]` 可启用 PDF/DOCX 文档读取和 DOCX 导出；安装 `.[pdf]` 并配置 WeasyPrint 的系统依赖后可导出 PDF。现有渲染器在可选依赖缺失或渲染失败时会返回警告，并可能把文本或 HTML 写入对应扩展名的文件，调用方须检查导出记录的 `warnings`。
- HTML 报告的网络字体和 MathJax 依赖外部资源，离线时字体和公式显示可能降级。
- 诊断结论应结合实际设备工况、信号质量和专家复核使用。

## 当前版本与相关论文

**Evidence State Guided LLM Agent for Planetary Gear Fault Diagnosis**  
Shunan Luo、Wanqiang Liu、Yinbo Wang、He Dai、Xinhua Long。

当前版本及选定的历史报告对应研究论文 *Evidence State Guided LLM Agent for Planetary Gear Fault Diagnosis*（稿件版本 V51）。文档中的总体框架图和方法图由该版本整理为适合网页展示的 PNG。项目可继续迭代，后续版本不受这篇稿件的范围限制。正式发表信息和论文永久链接将在获得后补充。

## 许可证

本项目采用 [MIT License](LICENSE)。第三方依赖使用各自的许可证。仓库包含选定的诊断报告快照，不包含实验原始数据、私人知识库、论文稿件或完整运行记录。
