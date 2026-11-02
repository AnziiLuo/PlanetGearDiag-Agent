"""FastAPI 依赖注入入口（阶段 1 起的全局工厂）。

这里集中管理两个进程级单例：

1. ``get_skill_registry()`` —— 把所有阶段的 skill 注册到一个 ``SkillRegistry`` 中；
   阶段 1 只用 ``SignalProfileSkill`` + ``FileMetadataCheckSkill``，但其余阶段的
   skill 也在这里挂上以便统一查询；
2. ``get_object_store()`` —— 默认 ``LocalObjectStore``，从 ``Settings`` 读取根路径。

另外导出三个 FastAPI 依赖函数：``db_dep`` / ``registry_dep`` / ``store_dep``，
所有路由通过 ``Depends(...)`` 注入它们，**不要**在路由里直接 ``new`` 这些对象。
"""
from __future__ import annotations

from functools import lru_cache

from fastapi import Depends
from sqlalchemy.orm import Session

from core.config import get_settings
from data.storage.local_store import LocalObjectStore
from db.database import SessionLocal
from skills.data_quality.file_metadata_check import FileMetadataCheckSkill
from skills.data_quality.missing_value_check import MissingValueCheckSkill
from skills.data_quality.noise_drift_estimator import NoiseDriftEstimatorSkill
from skills.data_quality.channel_consistency_check import ChannelConsistencyCheckSkill
from skills.data_quality.outlier_scan import OutlierScanSkill
from skills.data_quality.sampling_check import SamplingCheckSkill
from skills.data_quality.signal_profile import SignalProfileSkill
from skills.data_quality.segment_quality_ranker import SegmentQualityRankerSkill
from skills.data_quality.saturation_check import SaturationCheckSkill
from skills.data_quality.speed_variation_check import SpeedVariationCheckSkill
from skills.data_quality.stationarity_check import StationarityCheckSkill
from skills.data_quality.tachometer_quality_check import TachometerQualityCheckSkill
from skills.cyclostationary.cyclic_autocorrelation import CyclicAutocorrelationSkill
from skills.envelope.envelope_spectrum import EnvelopeSpectrumSkill
from skills.envelope.fast_kurtogram import FastKurtogramSkill
from skills.envelope.impulsiveness_coverage_check import ImpulsivenessCoverageCheckSkill
from skills.envelope.resonance_demodulation import ResonanceDemodulationSkill
from skills.envelope.spectral_kurtosis import SpectralKurtosisSkill
from skills.frequency_domain.cepstrum_analysis import CepstrumAnalysisSkill
from skills.frequency_domain.gmf_sideband_detector import GmfSidebandDetectorSkill
from skills.frequency_domain.peak_to_theory_matcher import PeakToTheoryMatcherSkill
from skills.frequency_domain.sideband_rule_checker import SidebandRuleCheckerSkill
from skills.frequency_domain.spectral_recon import SpectralReconSkill
from skills.frequency_domain.welch_psd import WelchPsdSkill
from skills.order_analysis.angular_resampler import AngularResamplerSkill
from skills.order_analysis.computed_order_tracking import ComputedOrderTrackingSkill
from skills.order_analysis.order_envelope_spectrum import OrderEnvelopeSpectrumSkill
from skills.order_analysis.order_spectrum import OrderSpectrumSkill
from skills.order_analysis.tacholess_order_tracking import TacholessOrderTrackingSkill
from skills.order_analysis.tach_preprocessor import TachPreprocessorSkill
from skills.order_analysis.vold_kalman_filter import VoldKalmanFilterSkill
from skills.planetary_kinematics.bearing_frequency_calculator import BearingFrequencyCalculatorSkill
from skills.planetary_kinematics.fault_frequency_calculator import FaultFrequencyCalculatorSkill
from skills.planetary_kinematics.gear_config_validator import GearConfigValidatorSkill
from skills.planetary_kinematics.geometry_uncertainty_checker import GeometryUncertaintyCheckerSkill
from skills.planetary_kinematics.mesh_frequency_calculator import MeshFrequencyCalculatorSkill
from skills.planetary_kinematics.order_reference_builder import OrderReferenceBuilderSkill
from skills.planetary_kinematics.sideband_candidate_generator import SidebandCandidateGeneratorSkill
from skills.planetary_kinematics.speed_refiner import SpeedRefinerSkill
from skills.planetary_kinematics.speed_relation_solver import SpeedRelationSolverSkill
from skills.registry import SkillRegistry
from skills.source_separation.multi_channel_coherence import MultiChannelCoherenceSkill
from skills.time_domain.baseline_compare import BaselineCompareSkill
from skills.time_domain.change_point_detector import ChangePointDetectorSkill
from skills.time_domain.gear_condition_indicators import GearConditionIndicatorsSkill
from skills.time_domain.robust_anomaly_score import RobustAnomalyScoreSkill
from skills.time_domain.sliding_window_features import SlidingWindowFeaturesSkill
from skills.time_domain.statistical_features import StatisticalFeaturesSkill
from skills.time_domain.trend_analyzer import TrendAnalyzerSkill
from skills.time_frequency.cwt_analysis import CwtAnalysisSkill
from skills.time_frequency.stft_spectrogram import StftSpectrogramSkill
from skills.tsa.difference_signal import DifferenceSignalSkill
from skills.tsa.gearmesh_tsa import GearmeshTsaSkill
from skills.tsa.planetary_tsa import PlanetaryTsaSkill
from skills.tsa.residual_signal import ResidualSignalSkill
from skills.tsa.shaft_tsa import ShaftTsaSkill
from skills.tsa.tsa_indicator_extractor import TsaIndicatorExtractorSkill
from skills.weak_signal_enhancement.adaptive_denoising import AdaptiveDenoisingSkill
from skills.rag_tools.case_based_retrieval import CaseBasedRetrievalSkill
from skills.rag_tools.failure_feature_search import FailureFeatureSearchSkill
from skills.rag_tools.formula_retriever import FormulaRetrieverSkill
from skills.rag_tools.limitation_retriever import LimitationRetrieverSkill
from skills.rag_tools.method_applicability_search import MethodApplicabilitySearchSkill


@lru_cache(maxsize=1)
def get_skill_registry() -> SkillRegistry:
    registry = SkillRegistry()
    for skill in [
        SignalProfileSkill(),
        FileMetadataCheckSkill(),
        GearConfigValidatorSkill(),
        SpeedRelationSolverSkill(),
        MeshFrequencyCalculatorSkill(),
        FaultFrequencyCalculatorSkill(),
        BearingFrequencyCalculatorSkill(),
        SidebandCandidateGeneratorSkill(),
        OrderReferenceBuilderSkill(),
        GeometryUncertaintyCheckerSkill(),
        SamplingCheckSkill(),
        MissingValueCheckSkill(),
        OutlierScanSkill(),
        SaturationCheckSkill(),
        ChannelConsistencyCheckSkill(),
        NoiseDriftEstimatorSkill(),
        StationarityCheckSkill(),
        TachometerQualityCheckSkill(),
        SpeedVariationCheckSkill(),
        SegmentQualityRankerSkill(),
        StatisticalFeaturesSkill(),
        SlidingWindowFeaturesSkill(),
        GearConditionIndicatorsSkill(),
        BaselineCompareSkill(),
        RobustAnomalyScoreSkill(),
        ChangePointDetectorSkill(),
        TrendAnalyzerSkill(),
        WelchPsdSkill(),
        SpectralReconSkill(),
        SpeedRefinerSkill(),
        SidebandRuleCheckerSkill(),
        GmfSidebandDetectorSkill(),
        CepstrumAnalysisSkill(),
        PeakToTheoryMatcherSkill(),
        SpectralKurtosisSkill(),
        FastKurtogramSkill(),
        ImpulsivenessCoverageCheckSkill(),
        EnvelopeSpectrumSkill(),
        ResonanceDemodulationSkill(),
        TachPreprocessorSkill(),
        AngularResamplerSkill(),
        ComputedOrderTrackingSkill(),
        TacholessOrderTrackingSkill(),
        VoldKalmanFilterSkill(),
        OrderSpectrumSkill(),
        OrderEnvelopeSpectrumSkill(),
        ShaftTsaSkill(),
        GearmeshTsaSkill(),
        PlanetaryTsaSkill(),
        ResidualSignalSkill(),
        DifferenceSignalSkill(),
        TsaIndicatorExtractorSkill(),
        StftSpectrogramSkill(),
        CwtAnalysisSkill(),
        CyclicAutocorrelationSkill(),
        MultiChannelCoherenceSkill(),
        AdaptiveDenoisingSkill(),
        # RAG-backed (NotebookLM chat) skills — 通过 SignalAgent.run_skill 调.
        # 依赖 SkillExecutionContext.repositories['rag_factory'] (lazy 构造).
        # 若 NotebookLM 未启用则自动降级返回 rag_disabled evidence.
        CaseBasedRetrievalSkill(),
        FailureFeatureSearchSkill(),
        FormulaRetrieverSkill(),
        LimitationRetrieverSkill(),
        MethodApplicabilitySearchSkill(),
    ]:
        registry.register(skill)
    return registry


@lru_cache(maxsize=1)
def get_object_store() -> LocalObjectStore:
    settings = get_settings()
    return LocalObjectStore(settings.object_store_root)


def db_dep() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def registry_dep() -> SkillRegistry:
    return get_skill_registry()


def store_dep() -> LocalObjectStore:
    return get_object_store()
