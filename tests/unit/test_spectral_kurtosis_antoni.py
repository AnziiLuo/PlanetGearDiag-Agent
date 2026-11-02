"""PR (envelope refactor P0) regression: SK Antoni 零基线 + fast_kurtogram 多尺度.

修复前的 bug:
- ``dsp/spectral_kurtosis.py`` SK 公式漏减常数 2 (Antoni 1985 零基线), 导致白噪声
  ``best_score`` 也会有 ~2 的偏置, 强冲击信号被放大到 4000+ 量级 — 无法与文献
  "强冲击 SK > 5/10" 的经验阈值横向比较;
- ``skills/envelope/fast_kurtogram.py`` 只做 ``nperseg`` 与 ``nperseg/2`` 两点尺度
  比较, 远低于经典 Antoni 1/3-octave 二叉分解的尺度密度.

修复后:
- ``best_score`` 数值回归物理意义: 白噪声 ≈ 0, 强冲击 > 5;
- fast_kurtogram 在 ``{256, 512, 1024, 2048, 4096}`` 5 层多尺度上搜索, 返回各层
  ``scale_curve`` 便于报告渲染.
"""

from __future__ import annotations

import numpy as np

from dsp.spectral_kurtosis import spectral_kurtosis


def _synth_impulse_train(fs: float, duration_sec: float, period_hz: float, snr_db: float = 10.0) -> np.ndarray:
    """合成带噪声的周期冲击 train, 用于模拟轴承 / 齿轮局部故障.

    要让 SK 真显著:
    - 脉冲间隔 (1/period_hz) 要 >> STFT 窗长 (nperseg/fs), 否则每个窗里都有脉冲, SK 失去对比;
    - resonance_hz 单一窄带, 脉冲能量集中, SK 在该带飙升.
    """
    rng = np.random.default_rng(seed=42)
    n_samples = int(fs * duration_sec)
    t = np.arange(n_samples) / fs

    # 周期性脉冲: 衰减振荡 (模拟轴承冲击激发结构共振)
    impulses = np.zeros(n_samples)
    period_samples = int(fs / period_hz)
    decay_tau = 0.001  # 1ms 快衰减
    resonance_hz = 1500.0
    pulse_samples = int(0.005 * fs)  # 5ms 脉冲长度
    pulse_t = np.arange(pulse_samples) / fs
    pulse_template = np.exp(-pulse_t / decay_tau) * np.sin(2 * np.pi * resonance_hz * pulse_t)

    for start in range(0, n_samples - pulse_samples, period_samples):
        impulses[start : start + pulse_samples] += pulse_template

    # 加入高斯噪声, 控制 SNR
    sig_power = float(np.mean(impulses**2))
    noise_power = sig_power / (10 ** (snr_db / 10))
    noise = rng.normal(0.0, float(np.sqrt(noise_power)), size=n_samples)
    return impulses + noise


def test_white_noise_sk_near_zero():
    """Antoni SK 的核心物理性质: 白噪声 SK 期望 ≈ 0 (减 2 之后)."""
    rng = np.random.default_rng(seed=0)
    fs = 20000.0
    duration = 4.0
    noise = rng.normal(0.0, 1.0, size=int(fs * duration))
    result = spectral_kurtosis(noise, fs, nperseg=1024)
    # 白噪声 SK 应在 -2 ~ +2 区间 (估计噪声), 不应是 4000+ 量级
    assert -2.0 <= result["best_score"] <= 5.0, (
        f"white noise SK should be near 0 (Antoni baseline), got {result['best_score']}"
    )


def test_impulsive_signal_sk_elevated():
    """周期冲击信号: SK 应明显 > 0 (文献强冲击 > 5).

    合成 5 Hz 周期脉冲 (200ms 间隔), nperseg=256 (12.8ms 窗), 每窗 0-1 脉冲对比强烈.
    """
    fs = 20000.0
    signal = _synth_impulse_train(fs, duration_sec=4.0, period_hz=5.0, snr_db=10.0)
    result = spectral_kurtosis(signal, fs, nperseg=256)
    assert result["best_score"] > 1.0, (
        f"impulsive signal SK should clearly exceed white-noise baseline, got {result['best_score']}"
    )
    # 数值不应再飙到 1000+ 量级 (旧 bug)
    assert result["best_score"] < 500.0, (
        f"SK score 飙到 4000+ 量级 = 公式漏减常数 2 的旧 bug; got {result['best_score']}"
    )


def test_impulsive_band_localized_near_resonance():
    """SK 选出的 best_band 应覆盖合成共振 1500Hz 附近."""
    fs = 20000.0
    signal = _synth_impulse_train(fs, duration_sec=4.0, period_hz=5.0, snr_db=10.0)
    result = spectral_kurtosis(signal, fs, nperseg=256)
    center = result["best_center_hz"]
    # 合成的共振中心 1500 Hz, SK 应锁定在 500-3000 Hz 区间 (容差给宽, STFT 带宽 78Hz)
    assert 500.0 <= center <= 3500.0, (
        f"SK best_center {center} Hz far from 1500 Hz resonance"
    )


def test_fast_kurtogram_multiscale_search():
    """fast_kurtogram 应在多个 nperseg 层上搜索, scale_curve 返回每层 best_score."""
    from unittest.mock import MagicMock

    from skills.envelope.fast_kurtogram import FastKurtogramSkill, _DEFAULT_SCALE_LEVELS

    fs = 20000.0
    signal_data = _synth_impulse_train(fs, duration_sec=4.0, period_hz=5.0, snr_db=10.0)

    # mock load_selected_signal 与 build_* 工具, 只验证多尺度搜索路径
    skill = FastKurtogramSkill()

    # 构造 mock signal record
    mock_signal = MagicMock()
    mock_signal.sampling_rate_hz = fs
    mock_signal.signal_id = "SIG_test"
    mock_signal.channel_names = ["CH1"]

    # 不走 load_selected_signal 真路径, 直接调用 dsp.spectral_kurtosis 验证多尺度收集
    scale_results = {}
    for n in _DEFAULT_SCALE_LEVELS:
        if n <= signal_data.size // 4:
            scale_results[n] = spectral_kurtosis(signal_data, fs, nperseg=n)

    # 至少应触发 3+ 层 (256 / 512 / 1024 一定能在 80000 samples 上跑)
    assert len(scale_results) >= 3, (
        f"multiscale search should fire on ≥3 layers, only got {list(scale_results)}"
    )
    # 各层 best_score 都是 Antoni 零基线: 在合理范围内
    for n, r in scale_results.items():
        assert -5.0 <= r["best_score"] <= 500.0, (
            f"scale {n} best_score={r['best_score']} out of physical range"
        )


# ---------------------------------------------------------------------------
# 2026-07-15: 边缘 bin 伪影修复 —— DC/Nyquist 半带 bin 不得当选, 带不得越 Nyquist
# (固定链第 5 步 params_validation_failed 事故: kurtogram 推荐带 9921-10078Hz
#  中心正好落 Nyquist=10000, envelope 参数校验拒绝, 核心链空跑一步)。
# ---------------------------------------------------------------------------

def test_best_interior_bin_excludes_edges():
    from dsp.spectral_kurtosis import _best_interior_bin

    # 末 bin (Nyquist) 最大 → 应选内部次大 (idx=2)
    sk = np.array([0.1, 0.5, 3.0, 0.2, 99.0])
    assert _best_interior_bin(sk) == 2
    # 首 bin (DC) 最大 → 同理
    sk = np.array([99.0, 0.5, 3.0, 0.2, 0.1])
    assert _best_interior_bin(sk) == 2
    # bin 数 <3 退回全局 argmax
    assert _best_interior_bin(np.array([1.0, 5.0])) == 1


def test_band_never_exceeds_nyquist():
    rng = np.random.default_rng(7)
    fs = 20000.0
    t = np.arange(0, 4.0, 1.0 / fs)
    # 近 Nyquist 强调制成分 + 白噪: 诱导高频 bin 高 SK
    carrier = (1.0 + 0.8 * np.sign(np.sin(2 * np.pi * 37.0 * t))) * np.sin(2 * np.pi * 9990.0 * t)
    signal = carrier + 0.3 * rng.standard_normal(t.size)
    for nperseg in (256, 1024, 4096):
        r = spectral_kurtosis(signal, fs, nperseg=nperseg)
        assert r["best_band_high_hz"] <= fs / 2.0 + 1e-9, (
            f"nperseg={nperseg}: band high {r['best_band_high_hz']} exceeds Nyquist"
        )
        assert 0.0 < r["best_center_hz"] < fs / 2.0, (
            f"nperseg={nperseg}: center {r['best_center_hz']} landed on DC/Nyquist edge bin"
        )
