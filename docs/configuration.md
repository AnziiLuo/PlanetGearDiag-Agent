# 配置

从仓库根目录启动。`core/config.py` 从环境变量和根目录 `.env` 读取应用设置，算法及业务默认值由 `configs/*.yaml` 提供。`python -m scripts.run_api` 会加载 `.env`，且不覆盖已导出的同名环境变量。

| 环境变量 | 用途 |
| --- | --- |
| `DATABASE_URL` | 数据库连接，默认 `sqlite:///./stage1.db` |
| `OBJECT_STORE_ROOT` | 上传信号和派生数组目录 |
| `ARTIFACT_ROOT` | 图表、报告和运行产物目录 |
| `LOG_LEVEL` | 日志级别 |
| `AGENTIC_DEFAULT_PROVIDER` | 不经启动脚本时的默认诊断提供者，默认 `mock` |
| `LLM_BACKEND` | 启动脚本的默认提供者，可用命令行参数覆盖 |
| `LLM_LOG_DISABLE` | `1` 禁用模型包装层的完整 prompt/response 日志；独立的运行记录仍可能保存诊断内容 |

## 模型

默认 `mock` 是离线测试适配器。真实诊断可选下列启动方式：

```powershell
python -m scripts.run_api --llm-backend deepseek
python -m scripts.run_api --llm-backend anthropic
python -m scripts.run_api --llm-backend claude
python -m scripts.run_api --llm-backend codex
```

DeepSeek 使用 `DEEPSEEK_API_KEY`，可通过 `DEEPSEEK_BASE_URL` 和 `DEEPSEEK_MODEL` 配置地址与模型。Anthropic 使用 `ANTHROPIC_API_KEY`、`ANTHROPIC_BASE_URL`、`ANTHROPIC_MODEL`。CLI 提供者需要自行安装并登录相应命令行工具；可设置 `CODEX_COMMAND`、`CODEX_MODEL` 或 `CLAUDE_COMMAND`。具体支持的参数以 `llm/providers/` 实现为准。

启动参数会设置诊断默认提供者；通过 API 创建运行时也可以显式指定 `provider`。`configs/llm.yaml` 的 `enabled` 字段是配置声明，当前工厂不会用它阻止显式选择提供者。

## 检索

默认 `configs/rag.yaml` 的后端为 `local`，可以接入自己有权使用的文档。公开副本不提供预加载知识库。

NotebookLM 适配器默认关闭。若需要使用，配置自己的 CLI、账户与 notebook，明确设置 `consent: true` 和 `enabled: true`，再将 RAG 后端切换为 `notebooklm`。远程后端会向外部服务发送文档或查询；只接入可向该服务提供的材料。

## 数据库

全新本地数据库使用 `python -m scripts.init_db`，统一通过 `Base.metadata.create_all(bind=engine)` 建表，并调用 `ensure_report_language_column(engine)` 为已有任务补充语言字段。该兼容升级保留原有数据；其他字段变更需按实际模型设计升级。不要将现有业务数据库复制到公开仓库。
