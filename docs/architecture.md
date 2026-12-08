# 架构与开发

诊断方法与机制图见[方法图解](method.zh-CN.md)（[English](method.md)）；总体架构和案例入口见[项目 README](../README.zh-CN.md)。

React 前端通过 `/api` 访问 FastAPI。API 使用 Pydantic schema 校验输入，经 repository 保存资产、信号、会话、证据和报告。`app/main.py` 是当前路由与静态前端挂载的入口，完整接口以运行后的 `/docs` 为准。

诊断控制器位于 `agents/agentic_controller.py`，通过诊断黑板构造上下文，选择工具、读取证据、更新假设并决定下一步动作。`skills/` 封装可调用工具，`dsp/` 提供信号处理实现，`parameterization/` 负责参数约束，`reasoning/` 管理证据与假设之间的关系。

`rag/` 为本地文档提供检索、知识卡和引用能力，也保留可选的远程后端适配器。`report/` 从会话证据和诊断状态构建报告，并使用随源码分发的 Jinja2 模板渲染 HTML。

## 扩展工具

1. 在 `dsp/` 实现可复用算法，明确采样率、频率与阶次等单位。
2. 在 `skills/` 定义工具输入、约束、输出和证据结构，并加入现有注册入口。
3. 通过 repository 保存业务记录；保持工具调用、证据与报告之间的标识符可追溯。
4. 使用合成信号增加必要测试，避免依赖本地上传文件或真实会话 ID。
5. 若增加数据库字段，同步检查 ORM 与本地兼容升级逻辑；若增加配置，更新 `configs/` 和相应 loader。

## 持久化

默认数据库为根目录下的 SQLite 文件。原始上传与派生数组存入 `object_store/`，图表、报告和诊断运行文件存入 `artifacts/`，日志存入 `logs/`。这些路径和 `.env` 已列入 `.gitignore`，不应提交实际数据。

新数据库由 `Base.metadata.create_all(bind=engine)` 初始化；`ensure_report_language_column(engine)` 为旧库保留历史任务语言。

`audit/` 是工具调用审计模块，`data/` 是读取与存储模块，两者都属于运行时依赖。

## 界面、诊断与报告语言

任务创建请求的 `report_language`（`zh` / `en`）随任务持久化，并传入后台 controller。该字段保留原名以兼容 API，新任务使用它统一控制 LLM 的公开分析、发现、假设调整理由、最终说明、知识库提问和报告语言。正常调用、解析重试及原生工具调用的公开摘要使用同一语言契约。独立报告生成 API 仍使用 `language`。

诊断和评分逻辑共用一套实现；`report/localization.py` 用调用范围内的 ContextVar 隔离语言，`report/locales/en.json` 存放英文固定文案。修改文案时保留格式化占位符、单位和技术标识。章节、claims、叙述改写及导出共享报告保存的语言；英文叙述失败或输出中文时回退到英文确定性草稿。

前端使用共享语言状态及本地文案；已创建任务从后端恢复语言并锁定。证据面板的查询带 `language`，语言也进入缓存键。`reasoning/localization.py` 只转换已知系统文案，未知原始文本保留，响应本地化不回写证据或评分。报告保留实际生成的公开分析记录。

HTML 导出时语言已固定，前端仅嵌入该文件。旧任务的 `report_language=en` 不代表其过程原文为英文；历史报告和记录不会自动翻译。新记录的 `output_language` 用于标识生成时的语言。代表性英文报告仍是历史译本。切换语言不改变数值工具及评分规则，但独立 LLM 调查的动作和表达可能不同。
