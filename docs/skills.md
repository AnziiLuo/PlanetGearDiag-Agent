# 诊断技能速查

以下为常用工具，完整注册表以 `python -m scripts.skill_cli --list` 输出为准。

- `welch_psd` — 估计信号功率谱密度。
- `spectral_recon` — 汇总频谱结构并识别后续分析所需的频带。
- `envelope_spectrum` — 分析解调包络中的故障特征频率。
- `order_spectrum` — 在转速参照下进行阶次分析。

已有诊断会话可通过 CLI 调用工具：

```powershell
python -m scripts.skill_cli welch_psd --session-id <session_id> --params '{}'
```

工具参数应结合采样率、信号长度、理论参照及运行工况确定。先运行工具发现接口并阅读对应 schema，不要套用不适合当前信号的参数。
