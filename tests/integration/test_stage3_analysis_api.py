import math

from agents.signal_agent import SignalAgent
from db.repositories.analysis_result_repository import AnalysisResultRepository
from app.api.routes_assets import create_asset
from app.api.routes_context import ContextBuildRequest, build_context
from db.repositories.peak_table_repository import PeakTableRepository
from app.api.routes_sessions import start_session
from app.dependencies import get_object_store, get_skill_registry
from data.ingestion.ingestion_pipeline import ingest_signal_file
from db.repositories.artifact_repository import ArtifactRepository
from db.repositories.evidence_repository import EvidenceRepository
from db.repositories.signal_repository import SignalRepository
from schemas.analysis_schema import AnalysisRunRequest, SignalSelection
from schemas.asset_schema import AssetCreateRequest
from schemas.session_schema import DiagnosticSessionCreateRequest
from schemas.signal_schema import SignalUploadMeta


def test_stage3_analysis_run_persists_result_chain(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)
    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=2048,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3",
        ),
        uploaded_bytes=b"ch1\n0.0\n1.0\n0.0\n-1.0\n0.0\n1.0\n0.0\n-1.0\n",
        filename="stage3.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="run stage3 analysis",
        ),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="welch_psd",
            diagnostic_question="Inspect PSD peaks",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"nperseg": 8},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )
    analysis = AnalysisResultRepository(db_session).list_by_session(session.session_id)[-1]
    assert analysis.analysis_result_id.startswith("AR_")
    assert analysis.peak_table_id is not None
    assert ArtifactRepository(db_session).list_by_session(session.session_id)
    peak_table = PeakTableRepository(db_session).get(AnalysisResultRepository(db_session).list_by_session(session.session_id)[-1].peak_table_id).model_dump()
    assert peak_table["peak_table_id"].startswith("PK_")
    artifacts = ArtifactRepository(db_session).list_by_session(session.session_id)
    assert len(artifacts) == 1
    assert artifacts[0].artifact_id.startswith("ART_")


def test_peak_to_theory_matcher_marks_gmf_reference(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 4096
    duration = 2.0
    sample_count = int(fs * duration)
    time_axis = [index / fs for index in range(sample_count)]
    gmf_hz = 656.25
    csv_lines = ["ch1"] + [str(math.sin(2.0 * math.pi * gmf_hz * t)) for t in time_axis]
    uploaded = ("\n".join(csv_lines) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_match",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_match.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="match peaks to theory",
        ),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="peak_to_theory_matcher",
            diagnostic_question="Match PSD peaks to GMF references",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"nperseg": 1024, "tolerance_percent": 3.0},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    peak_table = PeakTableRepository(db_session).get(AnalysisResultRepository(db_session).list_by_session(session.session_id)[-1].peak_table_id).model_dump()
    matches = [peak for peak in peak_table["peaks"] if peak.get("matched_reference")]

    assert matches
    assert any(match["matched_reference"] in {"GMF", "GMF_1x"} for match in matches)


def test_gmf_sideband_detector_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 4096
    duration = 4.0
    sample_count = int(fs * duration)
    time_axis = [index / fs for index in range(sample_count)]
    center_hz = 656.25
    spacing_hz = 6.5625
    csv_lines = [
        "ch1",
        *[
            str(
                1.0 * math.sin(2.0 * math.pi * center_hz * t)
                + 0.45 * math.sin(2.0 * math.pi * (center_hz - spacing_hz) * t)
                + 0.45 * math.sin(2.0 * math.pi * (center_hz + spacing_hz) * t)
                + 0.35 * math.sin(2.0 * math.pi * (center_hz - 2.0 * spacing_hz) * t)
                + 0.35 * math.sin(2.0 * math.pi * (center_hz + 2.0 * spacing_hz) * t)
            )
            for t in time_axis
        ],
    ]
    uploaded = ("\n".join(csv_lines) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_gmf_sideband",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_gmf_sideband.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="detect gmf sidebands",
        ),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="gmf_sideband_detector",
            diagnostic_question="Check whether GMF sidebands are present",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"nperseg": 4096, "tolerance_percent": 12.0, "max_sideband_order": 3},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    assert result.evidence_ids
    evidences = EvidenceRepository(db_session).list_by_session(session.session_id)
    evidence = next(item for item in evidences if item.evidence_id == result.evidence_ids[0])

    assert evidence.evidence_type == "gmf_sideband_pattern"
    assert evidence.method == "gmf_sideband_detector"
    assert evidence.observed["center_name"] == "GMF"
    assert evidence.observed["best_spacing_name"] == "carrier_frequency"
    assert evidence.observed["sideband_count"] >= 4
    assert evidence.supports[0].hypothesis == "mesh_related_modulation_observed"
    assert evidence.confidence_hint == 0.85  # M9: 证据质量基线, 已与 support_strength 解耦(原契约 ==support_strength 已废)
    assert "fault_severity" in evidence.does_not_prove
    assert any("cepstrum analysis" in question.lower() for question in evidence.recommended_next_questions)
    assert any("Component localization requires additional evidence." in limitation for limitation in evidence.limitations)


def test_cepstrum_analysis_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 4096
    duration = 2.0
    sample_count = int(fs * duration)
    time_axis = [index / fs for index in range(sample_count)]
    center_hz = 300.0
    spacing_hz = 25.0
    csv_lines = [
        "ch1",
        *[
            str((1.0 + 0.5 * math.sin(2.0 * math.pi * spacing_hz * t)) * math.sin(2.0 * math.pi * center_hz * t))
            for t in time_axis
        ],
    ]
    uploaded = ("\n".join(csv_lines) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_cepstrum",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_cepstrum.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="analyze cepstral spacing",
        ),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="cepstrum_analysis",
            diagnostic_question="Estimate repeated sideband spacing from the cepstrum",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"min_prominence": 0.001, "min_quefrency_sec": 0.005, "max_quefrency_sec": 0.1},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    evidences = EvidenceRepository(db_session).list_by_session(session.session_id)
    evidence = next(item for item in evidences if item.evidence_id == result.evidence_ids[0])

    assert evidence.evidence_type == "cepstral_sideband_spacing"
    assert evidence.method == "cepstrum_analysis"
    assert "top_peaks" in evidence.observed
    assert evidence.observed["top_peaks"]
    top_quefrency = evidence.observed["top_peaks"][0]["x_value"]
    assert abs(top_quefrency - (1.0 / spacing_hz)) <= 0.005
    assert evidence.supports[0].hypothesis == "cepstral_repetition_observed"
    assert evidence.confidence_hint == 0.85  # M9: 证据质量基线, 已与 support_strength 解耦(原契约 ==support_strength 已废)
    assert "fault_location" in evidence.does_not_prove
    assert any("component" in limitation.lower() for limitation in evidence.limitations)
    assert any("carrier" in question.lower() or "planet-pass" in question.lower() for question in evidence.recommended_next_questions)


def test_order_spectrum_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 4096
    duration = 3.0
    sample_count = int(fs * duration)
    shaft_hz = 30.0
    target_order = 8.0
    signal_values = [
        str(math.sin(2.0 * math.pi * (target_order * shaft_hz) * (index / fs)))
        for index in range(sample_count)
    ]
    uploaded = ("ch1\n" + "\n".join(signal_values) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_order_spectrum",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_order_spectrum.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="inspect order-domain peaks",
        ),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="order_spectrum",
            diagnostic_question="Check whether a stable order-domain component exists",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
                parameters={
                    "reference_member": "sun",
                    "samples_per_revolution": 256,
                    "min_prominence": 0.01,
                },
            )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    evidence = next(
        item
        for item in EvidenceRepository(db_session).list_by_session(session.session_id)
        if item.evidence_id == result.evidence_ids[0]
    )

    assert evidence.evidence_type == "order_domain_peak_family"
    assert evidence.method == "order_spectrum"
    assert evidence.observed["reference_member"] == "sun"
    assert evidence.observed["top_peaks"]
    assert abs(evidence.observed["top_peaks"][0]["x_value"] - target_order) <= 0.5
    assert evidence.supports[0].hypothesis == "order_domain_components_observed"
    assert evidence.confidence_hint == 0.85  # M9: 证据质量基线, 已与 support_strength 解耦(原契约 ==support_strength 已废)
    assert "fault_location" in evidence.does_not_prove
    assert any("reference member" in limitation.lower() for limitation in evidence.limitations)
    assert any("order-envelope" in question.lower() for question in evidence.recommended_next_questions)


def test_envelope_spectrum_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 10000
    duration = 2.0
    sample_count = int(fs * duration)
    time_axis = [index / fs for index in range(sample_count)]
    carrier_hz = 1800.0
    fault_hz = 45.0
    csv_lines = [
        "ch1",
        *[
            str((1.0 + 0.45 * math.sin(2.0 * math.pi * fault_hz * t)) * math.sin(2.0 * math.pi * carrier_hz * t))
            for t in time_axis
        ],
    ]
    uploaded = ("\n".join(csv_lines) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_envelope_spectrum",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_envelope_spectrum.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="inspect envelope spectrum",
        ),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="envelope_spectrum",
            diagnostic_question="Check whether periodic impulsive modulation is visible in the envelope",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"low_hz": 1200.0, "high_hz": 2400.0, "min_prominence": 0.001},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    evidence = next(
        item
        for item in EvidenceRepository(db_session).list_by_session(session.session_id)
        if item.evidence_id == result.evidence_ids[0]
    )

    assert evidence.evidence_type == "envelope_periodic_impulse"
    assert evidence.method == "envelope_spectrum"
    assert evidence.observed["selected_band"] == [1200.0, 2400.0]
    assert evidence.observed["top_peaks"]
    assert abs(evidence.observed["top_peaks"][0]["x_value"] - fault_hz) <= 3.0
    assert evidence.supports[0].hypothesis == "periodic_impulses_observed"
    assert evidence.confidence_hint == 0.85  # M9: 证据质量基线, 已与 support_strength 解耦(原契约 ==support_strength 已废)
    assert "fault_location" in evidence.does_not_prove
    assert "fault_severity" in evidence.does_not_prove
    assert any("band selection" in limitation.lower() for limitation in evidence.limitations)
    assert any("peak-to-theory" in question.lower() or "carrier" in question.lower() for question in evidence.recommended_next_questions)


def test_peak_to_theory_matcher_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 4096
    duration = 2.0
    sample_count = int(fs * duration)
    time_axis = [index / fs for index in range(sample_count)]
    gmf_hz = 656.25
    spacing_hz = 6.5625
    csv_lines = [
        "ch1",
        *[
            str(
                1.0 * math.sin(2.0 * math.pi * gmf_hz * t)
                + 0.35 * math.sin(2.0 * math.pi * (gmf_hz + spacing_hz) * t)
                + 0.25 * math.sin(2.0 * math.pi * (2.0 * gmf_hz) * t)
            )
            for t in time_axis
        ],
    ]
    uploaded = ("\n".join(csv_lines) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_peak_match_contract",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_peak_match_contract.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(
            asset_id=asset.asset_id,
            signal_ids=[signal.signal_id],
            user_goal="match peaks and inspect evidence contract",
        ),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="peak_to_theory_matcher",
            diagnostic_question="Match dominant PSD peaks to theoretical references",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"nperseg": 1024, "tolerance_percent": 3.0},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    evidence = next(
        item
        for item in EvidenceRepository(db_session).list_by_session(session.session_id)
        if item.evidence_id == result.evidence_ids[0]
    )

    assert evidence.evidence_type == "peak_theory_match"
    assert evidence.method == "peak_to_theory_matcher"
    assert evidence.observed["matched_count"] >= 1
    assert evidence.observed["top_matches"]
    assert any(match["matched_reference"] in {"GMF", "GMF_1x"} for match in evidence.observed["top_matches"])
    assert evidence.supports[0].hypothesis == "peaks_align_with_theoretical_reference"
    assert evidence.confidence_hint == 0.85  # M9: 证据质量基线, 已与 support_strength 解耦(原契约 ==support_strength 已废)
    assert "fault_location" in evidence.does_not_prove
    assert any("severity" in limitation.lower() for limitation in evidence.limitations)
    assert any("sideband spacing" in question.lower() or "envelope repetition" in question.lower() for question in evidence.recommended_next_questions)


def test_welch_psd_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 4096
    duration = 2.0
    sample_count = int(fs * duration)
    time_axis = [index / fs for index in range(sample_count)]
    peak_hz = 320.0
    csv_lines = ["ch1"] + [str(math.sin(2.0 * math.pi * peak_hz * t)) for t in time_axis]
    uploaded = ("\n".join(csv_lines) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_welch_contract",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_welch_contract.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="inspect PSD evidence"),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="welch_psd",
            diagnostic_question="Inspect persistent PSD peak family",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"nperseg": 1024, "min_prominence": 0.001},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    evidence = next(item for item in EvidenceRepository(db_session).list_by_session(session.session_id) if item.evidence_id == result.evidence_ids[0])

    assert evidence.evidence_type == "psd_peak_family"
    assert evidence.method == "welch_psd"
    assert evidence.observed["nperseg"] == 1024
    assert evidence.observed["top_peaks"]
    assert abs(evidence.observed["top_peaks"][0]["x_value"] - peak_hz) <= 4.0
    assert evidence.supports[0].hypothesis == "robust_frequency_components_observed"
    assert evidence.confidence_hint == 0.85  # M9: 证据质量基线, 已与 support_strength 解耦(原契约 ==support_strength 已废)
    assert "gear_fault" in evidence.does_not_prove
    assert any("faulted member" in limitation.lower() for limitation in evidence.limitations)
    assert any("gmf" in question.lower() or "sideband" in question.lower() for question in evidence.recommended_next_questions)


def test_harmonic_family_detector_persists_evidence_contract_removed():
    """`harmonic_family_detector` 已下架 (frequency_domain refactor Phase A)。
    其能力 = `peak_to_theory_matcher` 的子集 (后者用 OrderRefBuilder 给的 GMF 1x/2x/3x 直接匹配, 无需自发现 base 谐波)。"""
    pass


def test_spectral_kurtosis_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 12000
    duration = 2.0
    time_axis = [index / fs for index in range(int(fs * duration))]
    impulse_rate_hz = 40.0
    resonance_hz = 2200.0
    damping = 180.0
    values: list[str] = []
    for t in time_axis:
        sample = 0.0
        impulse_times = [0.1 + k / impulse_rate_hz for k in range(int((duration - 0.1) * impulse_rate_hz))]
        for impulse_time in impulse_times:
            if t >= impulse_time:
                tau = t - impulse_time
                sample += math.exp(-damping * tau) * math.sin(2.0 * math.pi * resonance_hz * tau)
        values.append(str(sample))
    uploaded = ("ch1\n" + "\n".join(values) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_sk_contract",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_sk_contract.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="inspect spectral kurtosis evidence"),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="spectral_kurtosis",
            diagnostic_question="Find the most impulsive resonance band",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"nperseg": 512},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    evidence = next(item for item in EvidenceRepository(db_session).list_by_session(session.session_id) if item.evidence_id == result.evidence_ids[0])

    assert evidence.evidence_type == "spectral_kurtosis_band"
    assert evidence.method == "spectral_kurtosis"
    assert abs(evidence.observed["best_center_hz"] - resonance_hz) <= 300.0
    # The damped resonance is estimated on discrete STFT bins.
    resolution_hz = fs / 512
    assert evidence.observed["best_band_low_hz"] - resolution_hz <= resonance_hz
    assert resonance_hz <= evidence.observed["best_band_high_hz"] + resolution_hz
    assert evidence.supports[0].hypothesis == "candidate_demodulation_band_found"
    assert evidence.confidence_hint == 0.85  # M9: 证据质量基线, 已与 support_strength 解耦(原契约 ==support_strength 已废)
    assert "fault_present" in evidence.does_not_prove
    assert any("does not by itself prove a fault" in limitation.lower() for limitation in evidence.limitations)
    assert any("envelope spectrum" in question.lower() for question in evidence.recommended_next_questions)


def test_order_envelope_spectrum_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 4096
    duration = 3.0
    sample_count = int(fs * duration)
    shaft_hz = 30.0
    carrier_order = 18.0
    modulation_order = 3.0
    phase = 0.0
    signal_values: list[str] = []
    for _ in range(sample_count):
        phase += 2.0 * math.pi * shaft_hz / fs
        signal_values.append(str((1.0 + 0.55 * math.sin(modulation_order * phase)) * math.sin(carrier_order * phase)))
    uploaded = ("ch1\n" + "\n".join(signal_values) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_order_envelope_contract",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_order_envelope_contract.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="inspect order-envelope evidence"),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="order_envelope_spectrum",
            diagnostic_question="Check whether order-domain impulsive modulation is present",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"reference_member": "sun", "samples_per_revolution": 256},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    evidence = next(item for item in EvidenceRepository(db_session).list_by_session(session.session_id) if item.evidence_id == result.evidence_ids[0])

    assert evidence.evidence_type == "order_envelope_periodic_impulse"
    assert evidence.method == "order_envelope_spectrum"
    assert evidence.observed["reference_member"] == "sun"
    assert evidence.observed["max_value"] > 0.0
    assert evidence.supports[0].hypothesis == "order_domain_impulsive_structure_observed"
    assert evidence.confidence_hint == 0.85  # M9: 证据质量基线, 已与 support_strength 解耦(原契约 ==support_strength 已废)
    assert "fault_location" in evidence.does_not_prove
    assert any("corroboration" in limitation.lower() for limitation in evidence.limitations)
    assert any("tsa" in question.lower() for question in evidence.recommended_next_questions)


def test_tsa_indicator_extractor_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 3000
    samples_per_cycle = 100
    cycle_count = 40
    base_cycle = [math.sin(2.0 * math.pi * index / samples_per_cycle) for index in range(samples_per_cycle)]
    values = []
    for cycle_idx in range(cycle_count):
        for index, value in enumerate(base_cycle):
            values.append(str(value + 0.05 * math.sin(2.0 * math.pi * (cycle_idx * samples_per_cycle + index) / 17.0)))
    uploaded = ("ch1\n" + "\n".join(values) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(
            asset_id=asset.asset_id,
            sampling_rate_hz=fs,
            signal_unit="g",
            channel_names=["CH1"],
            tachometer_available=False,
            description="stage3_tsa_contract",
        ),
        uploaded_bytes=uploaded,
        filename="stage3_tsa_contract.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(
        DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="inspect TSA indicator evidence"),
        db=db_session,
    )
    build_context(
        session_id=session.session_id,
        payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5),
        db=db_session,
        registry=get_skill_registry(),
        store=get_object_store(),
    )
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="tsa_indicator_extractor",
            diagnostic_question="Extract simplified TSA indicators",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"samples_per_cycle": samples_per_cycle},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )

    evidence = next(item for item in EvidenceRepository(db_session).list_by_session(session.session_id) if item.evidence_id == result.evidence_ids[0])

    assert evidence.evidence_type == "tsa_residual_indicator"
    assert evidence.method == "tsa_indicator_extractor"
    assert evidence.observed["cycle_count"] == cycle_count
    assert evidence.observed["samples_per_cycle"] == samples_per_cycle
    assert evidence.observed["averaged_features"]["rms"] > 0.0
    assert evidence.observed["residual_features"]["rms"] >= 0.0
    assert evidence.supports[0].hypothesis == "tsa_residual_structure_observed"
    assert evidence.confidence_hint == 0.85  # M9: 证据质量基线, 已与 support_strength 解耦(原契约 ==support_strength 已废)
    assert "fault_location" in evidence.does_not_prove
    assert any("do not alone locate the fault source" in limitation.lower() for limitation in evidence.limitations)
    assert any("residual" in question.lower() or "segments" in question.lower() for question in evidence.recommended_next_questions)


def test_fast_kurtogram_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 12000
    duration = 2.0
    time_axis = [index / fs for index in range(int(fs * duration))]
    resonance_hz = 2200.0
    impulse_rate_hz = 40.0
    damping = 180.0
    values: list[str] = []
    impulse_times = [0.1 + k / impulse_rate_hz for k in range(int((duration - 0.1) * impulse_rate_hz))]
    for t in time_axis:
        sample = 0.0
        for impulse_time in impulse_times:
            if t >= impulse_time:
                tau = t - impulse_time
                sample += math.exp(-damping * tau) * math.sin(2.0 * math.pi * resonance_hz * tau)
        values.append(str(sample))
    uploaded = ("ch1\n" + "\n".join(values) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(asset_id=asset.asset_id, sampling_rate_hz=fs, signal_unit="g", channel_names=["CH1"], tachometer_available=False, description="stage3_fast_kurtogram"),
        uploaded_bytes=uploaded,
        filename="stage3_fast_kurtogram.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="inspect fast kurtogram"), db=db_session)
    build_context(session_id=session.session_id, payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5), db=db_session, registry=get_skill_registry(), store=get_object_store())
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="fast_kurtogram",
            diagnostic_question="Find an impulsive demodulation band with fast kurtogram",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )
    evidence = next(item for item in EvidenceRepository(db_session).list_by_session(session.session_id) if item.evidence_id == result.evidence_ids[0])
    assert evidence.evidence_type == "fast_kurtogram_band"
    assert evidence.method == "fast_kurtogram"
    assert abs(evidence.observed["best_center_hz"] - resonance_hz) <= 300.0
    assert evidence.observed["search_levels"] == [256, 512, 1024, 2048, 4096]
    assert evidence.supports[0].hypothesis == "candidate_demodulation_band_found"
    assert "fault_present" in evidence.does_not_prove


def test_residual_signal_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 3000
    samples_per_cycle = 100
    cycle_count = 40
    values = []
    for cycle_idx in range(cycle_count):
        for index in range(samples_per_cycle):
            base = math.sin(2.0 * math.pi * index / samples_per_cycle)
            residual = 0.08 * math.sin(2.0 * math.pi * (cycle_idx * samples_per_cycle + index) / 13.0)
            values.append(str(base + residual))
    uploaded = ("ch1\n" + "\n".join(values) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(asset_id=asset.asset_id, sampling_rate_hz=fs, signal_unit="g", channel_names=["CH1"], tachometer_available=False, description="stage3_residual_signal"),
        uploaded_bytes=uploaded,
        filename="stage3_residual_signal.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="inspect residual signal"), db=db_session)
    build_context(session_id=session.session_id, payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5), db=db_session, registry=get_skill_registry(), store=get_object_store())
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="residual_signal",
            diagnostic_question="Inspect residual TSA signal",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"samples_per_cycle": samples_per_cycle},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )
    evidence = next(item for item in EvidenceRepository(db_session).list_by_session(session.session_id) if item.evidence_id == result.evidence_ids[0])
    assert evidence.evidence_type == "tsa_residual_signal"
    assert evidence.method == "residual_signal"
    assert evidence.observed["cycle_count"] == cycle_count
    assert evidence.observed["residual_features"]["rms"] > 0.0
    assert evidence.supports[0].hypothesis == "residual_impulsive_content_observed"


def test_difference_signal_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 3000
    samples_per_cycle = 100
    cycle_count = 30
    values = []
    for cycle_idx in range(cycle_count):
        for index in range(samples_per_cycle):
            base = math.sin(2.0 * math.pi * index / samples_per_cycle)
            localized = 0.03 * (1.0 if index == 25 else 0.0)
            values.append(str(base + localized))
    uploaded = ("ch1\n" + "\n".join(values) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(asset_id=asset.asset_id, sampling_rate_hz=fs, signal_unit="g", channel_names=["CH1"], tachometer_available=False, description="stage3_difference_signal"),
        uploaded_bytes=uploaded,
        filename="stage3_difference_signal.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="inspect difference signal"), db=db_session)
    build_context(session_id=session.session_id, payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5), db=db_session, registry=get_skill_registry(), store=get_object_store())
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="difference_signal",
            diagnostic_question="Inspect difference signal of TSA average",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"samples_per_cycle": samples_per_cycle},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )
    evidence = next(item for item in EvidenceRepository(db_session).list_by_session(session.session_id) if item.evidence_id == result.evidence_ids[0])
    assert evidence.evidence_type == "tsa_difference_signal"
    assert evidence.method == "difference_signal"
    assert evidence.observed["cycle_count"] == cycle_count
    assert evidence.observed["difference_features"]["peak"] > 0.0
    assert evidence.supports[0].hypothesis == "difference_signal_structure_observed"


def test_gearmesh_tsa_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 8192
    duration = 2.0
    sample_count = int(fs * duration)
    mesh_hz = 656.25
    values = [str(math.sin(2.0 * math.pi * mesh_hz * (index / fs))) for index in range(sample_count)]
    uploaded = ("ch1\n" + "\n".join(values) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(asset_id=asset.asset_id, sampling_rate_hz=fs, signal_unit="g", channel_names=["CH1"], tachometer_available=False, description="stage3_gearmesh_tsa"),
        uploaded_bytes=uploaded,
        filename="stage3_gearmesh_tsa.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="inspect gearmesh tsa"), db=db_session)
    build_context(session_id=session.session_id, payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5), db=db_session, registry=get_skill_registry(), store=get_object_store())
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="gearmesh_tsa",
            diagnostic_question="Inspect gearmesh-synchronous average",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )
    evidence = next(item for item in EvidenceRepository(db_session).list_by_session(session.session_id) if item.evidence_id == result.evidence_ids[0])
    assert evidence.evidence_type == "gearmesh_synchronous_average"
    assert evidence.method == "gearmesh_tsa"
    assert abs(evidence.observed["mesh_frequency_hz"] - mesh_hz) <= 0.1
    assert evidence.observed["cycle_count"] > 0
    assert evidence.supports[0].hypothesis == "gearmesh_synchronous_structure_observed"


def test_sideband_interval_estimator_persists_evidence_contract_removed():
    """`sideband_symmetry_analyzer` 已下架 (frequency_domain refactor Phase A)。
    其能力 = `gmf_sideband_detector` 的子集 (同 `detect_sidebands` 返回值的 symmetry_score 投影)。"""
    pass


def test_squared_envelope_spectrum_persists_evidence_contract(db_session, sample_asset_payload):
    asset_payload = dict(sample_asset_payload)
    asset_payload["gear_config"]["nominal_speed"] = {"member": "sun", "value": 1800.0, "unit": "rpm"}
    asset = create_asset(AssetCreateRequest(**asset_payload), db=db_session)

    fs = 10000
    duration = 2.0
    sample_count = int(fs * duration)
    time_axis = [index / fs for index in range(sample_count)]
    carrier_hz = 1800.0
    fault_hz = 45.0
    csv_lines = [
        "ch1",
        *[
            str((1.0 + 0.45 * math.sin(2.0 * math.pi * fault_hz * t)) * math.sin(2.0 * math.pi * carrier_hz * t))
            for t in time_axis
        ],
    ]
    uploaded = ("\n".join(csv_lines) + "\n").encode()

    signal, metadata, preview = ingest_signal_file(
        meta=SignalUploadMeta(asset_id=asset.asset_id, sampling_rate_hz=fs, signal_unit="g", channel_names=["CH1"], tachometer_available=False, description="stage3_squared_envelope"),
        uploaded_bytes=uploaded,
        filename="stage3_squared_envelope.csv",
        store=get_object_store(),
    )
    signal = SignalRepository(db_session).create(signal, metadata=metadata, preview=preview)
    session = start_session(DiagnosticSessionCreateRequest(asset_id=asset.asset_id, signal_ids=[signal.signal_id], user_goal="inspect squared envelope spectrum"), db=db_session)
    build_context(session_id=session.session_id, payload=ContextBuildRequest(signal_id=signal.signal_id, max_gmf_harmonic=5), db=db_session, registry=get_skill_registry(), store=get_object_store())
    request = AnalysisRunRequest(
            session_id=session.session_id,
            skill_name="envelope_spectrum",
            diagnostic_question="Check whether squared-envelope spectrum reveals periodic impulses",
            signal_selection=SignalSelection(signal_id=signal.signal_id, channel_name="CH1"),
            parameters={"low_hz": 1200.0, "high_hz": 2400.0, "min_prominence": 0.001, "squared": True},
        )
    result = SignalAgent(db_session, get_skill_registry(), get_object_store()).run_skill(
        session_id=request.session_id,
        skill_name=request.skill_name,
        diagnostic_question=request.diagnostic_question,
        parameters={**request.parameters, "signal_selection": request.signal_selection.model_dump(),
                    "diagnostic_question": request.diagnostic_question},
    )
    evidence = next(item for item in EvidenceRepository(db_session).list_by_session(session.session_id) if item.evidence_id == result.evidence_ids[0])
    assert evidence.evidence_type == "squared_envelope_periodic_impulse"
    assert evidence.method == "envelope_spectrum"
    assert evidence.observed["selected_band"] == [1200.0, 2400.0]
    assert evidence.observed["squared"] is True
    assert evidence.observed["top_peaks"]
    assert abs(evidence.observed["top_peaks"][0]["x_value"] - fault_hz) <= 3.0
    assert evidence.supports[0].hypothesis == "squared_envelope_impulse_observed"
