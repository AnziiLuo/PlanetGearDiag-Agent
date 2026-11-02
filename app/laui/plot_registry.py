from __future__ import annotations


# Map plot/figure types to human-readable labels and the section where they
# typically belong. Used by figure_selector and report_figure_manifest.
PLOT_TYPES: dict[str, dict[str, str]] = {
    "spectrum_plot": {"label": "频谱图", "section": "appendix_artifacts"},
    "envelope_spectrum_plot": {"label": "包络频谱图", "section": "appendix_artifacts"},
    "order_spectrum_plot": {"label": "阶次谱图", "section": "appendix_artifacts"},
    "tsa_plot": {"label": "时间同步平均图", "section": "appendix_artifacts"},
    "time_waveform_plot": {"label": "时域波形", "section": "appendix_artifacts"},
    "rpm_plot": {"label": "转速曲线", "section": "appendix_artifacts"},
    "evidence_graph": {"label": "证据图", "section": "key_evidence"},
    "hypothesis_board": {"label": "假设板", "section": "hypothesis_assessment"},
}


def label_for(plot_type: str) -> str:
    return PLOT_TYPES.get(plot_type, {}).get("label", plot_type)


def section_for(plot_type: str) -> str:
    return PLOT_TYPES.get(plot_type, {}).get("section", "appendix_artifacts")
