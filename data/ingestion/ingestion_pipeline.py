"""阶段 1 / 2：信号上传管道（``data.ingestion.ingestion_pipeline``）。

阶段 1 实现的最小流程：上传字节 → 落 object_store → 解析 preview → 构造
``SignalRecord``。阶段 2 没有改动这条主路径，但所有质量 skill 都会通过
``signal.file_uri`` 重新读取数据，因此对本管道有两条隐性约束：

1. 必须把原始字节按上传时的扩展名持久化（``ext`` 控制后缀），否则
   ``SignalReader.read_path`` 无法正确分流 CSV / NPY；
2. ``preview`` 中的 ``duration_sec`` / ``channel_count`` 必须真实，
   阶段 2 的 ``compute_sampling_metrics`` 用它反推样本数。

下游模块禁止直接读取临时文件 —— 只能通过 ``object_store.resolve_uri`` 查找位置。
"""
from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np

from core.ids import new_signal_id
from data.ingestion.signal_loader import infer_file_format, load_signal_preview
from data.storage.object_store import ObjectStore
from schemas.signal_schema import SignalRecord, SignalUploadMeta


def _fs_check_metrics(tmp_path: Path, sampling_rate_hz: float) -> dict[str, float] | None:
    """A2 (PoC改进建议): 谱质心 + 最强显著峰频率, 供后续 fs 合理性弱校验。

    fs 由用户填报且无法用 duration 验错 (duration=N/fs 恒成立); 谱形状特征
    是唯一可对照的物理量。解析失败静默返回 None (弱校验不阻塞 ingest)。
    """
    try:
        from data.preprocessing.signal_reader import SignalReader

        data = SignalReader.read_path(tmp_path)
        x = np.asarray(data[:, 0], dtype=float)
        x = x[: 2 ** 18]
        if x.size < 64:
            return None
        x = x - float(np.mean(x))
        spectrum = np.abs(np.fft.rfft(x))
        freqs = np.fft.rfftfreq(x.size, d=1.0 / float(sampling_rate_hz))
        total = float(np.sum(spectrum))
        if total <= 0:
            return None
        centroid = float(np.sum(freqs * spectrum) / total)
        peak_hz = float(freqs[int(np.argmax(spectrum))])
        return {"spectral_centroid_hz": round(centroid, 3), "dominant_peak_hz": round(peak_hz, 3)}
    except Exception:  # noqa: BLE001 — 弱校验, 任何解析失败都不阻塞 ingest
        return None


def ingest_signal_file(meta: SignalUploadMeta, uploaded_bytes: bytes, filename: str, store: ObjectStore) -> tuple[SignalRecord, dict, dict]:
    """把上传字节写入 object_store 并返回 SignalRecord + metadata + preview。

    阶段 2 重要约束：``file_uri`` 必须可被 ``SignalReader`` 复原，因此扩展名要保留。
    """
    signal_id = new_signal_id()
    ext = Path(filename).suffix.lower()
    safe_name = f"raw{ext}"

    # 先写到临时文件，便于 load_signal_preview 解析 → 通过 object_store 持久化
    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        tmp.write(uploaded_bytes)
        tmp_path = Path(tmp.name)

    try:
        preview = load_signal_preview(tmp_path, meta.sampling_rate_hz)
        file_format = infer_file_format(tmp_path)
        channel_count = int(preview["channel_count"])
        # A2: channel_names 与实际通道数不一致时拒绝 —— 此前各取各的, 命名错位
        # 会让后续 channel 选择静默指向错误通道。
        if meta.channel_names and len(meta.channel_names) != channel_count:
            raise ValueError(
                f"channel_names has {len(meta.channel_names)} entries but the file has "
                f"{channel_count} channels; fix channel_names or omit it."
            )
        metadata = {
            "filename": filename,
            "source": "upload",
            "ingestion_version": "stage1",
            # I6: fs 来源审计 —— 本管道的 fs 全部来自用户填报 (文件头不携带),
            # fs 错则所有频率判据失真, 报告的数据说明节据此标注置信来源。
            "fs_provenance": {"source": "user_reported", "value_hz": float(meta.sampling_rate_hz)},
        }
        # A1: .mat 的选中变量名备审计
        if preview.get("mat_variable"):
            metadata["mat_variable"] = preview["mat_variable"]
        # A2: 谱质心/主峰弱校验特征
        fs_check = _fs_check_metrics(tmp_path, meta.sampling_rate_hz)
        if fs_check:
            metadata["fs_check"] = fs_check

        dest_rel_path = f"signals/{meta.asset_id}/{signal_id}/{safe_name}"
        file_uri = store.save_file(tmp_path, dest_rel_path)
    finally:
        # 无论成功失败都要清理临时文件，避免 /tmp 堆积
        tmp_path.unlink(missing_ok=True)

    signal = SignalRecord(
        signal_id=signal_id,
        asset_id=meta.asset_id,
        file_uri=file_uri,
        sampling_rate_hz=meta.sampling_rate_hz,
        signal_unit=meta.signal_unit,
        channel_count=channel_count,
        duration_sec=float(preview["duration_sec"]),
        file_format=file_format,
        channel_names=meta.channel_names,
        tachometer_available=meta.tachometer_available,
        description=meta.description,
        nominal_speed=meta.nominal_speed,
    )
    return signal, metadata, preview
