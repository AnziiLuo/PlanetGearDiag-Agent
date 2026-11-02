"""分析 artifact schema。

每个 skill 都必须输出 *可复核* 的 artifact：
- 图谱 PNG（matplotlib 生成）；
- 大数组 NPZ（``dsp/artifacts.save_xy_array_artifact``）；
- 峰值表 JSON（``PeakTable``）。

artifact 走 LocalObjectStore，``uri = local://<rel_path>`` 形式；数据库只存
``ArtifactRecord``（关联 ``analysis_result_id`` 和 metadata）。
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class ArtifactRecord(BaseModel):
    """单个 artifact 记录。

    - ``artifact_type``：``plot`` / ``array`` / ``peak_table`` / ``json``；
    - ``uri``：``local://`` 形式的相对路径，由 ``app/api/routes_artifacts.py``
      解析为绝对路径返回 FileResponse；
    - ``metadata``：图标题、采样率等附加信息。
    """

    artifact_id: str
    session_id: str
    analysis_result_id: str
    artifact_type: str
    uri: str
    metadata: dict[str, object] = Field(default_factory=dict)
