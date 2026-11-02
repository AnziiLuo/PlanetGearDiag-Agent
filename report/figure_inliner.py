"""按 evidence 关联把图片穿插进 section.body, 替换"图全堆末尾"的旧做法.

立场:
- LLM 重写后的 section.body 里出现的 [EV_xxx] 是 grounding 锚;
- 用 context['artifact_to_evidence_ids'] (ReportContextBuilder 注入的反查表) 找出
  每个 evidence 关联的图;
- 图按"段落级"穿插: 一段文字里第一次出现某个 EV 时, 段落后插一张关联图;
- 一张图只插一次 (避免重复), 没穿进任何段落的"孤儿图"放末尾 "## 其他图谱".

不做的事:
- 不重排段落 (LLM 写的叙事顺序保留);
- 不动 deterministic section (它们一般是清单, 没 EV 锚, 图就走孤儿池);
- 不删 ArtifactRepository 任何行 (只在 markdown 里改).
"""
from __future__ import annotations

from report.localization import localized_report, tr

import logging
import os
import re
from pathlib import Path
from typing import Any

from schemas.report_section_schema import ReportSection
from core.config import get_settings

_LOG = logging.getLogger(__name__)

_EV_PATTERN = re.compile(r"\[(EV_[A-Za-z0-9_]+)\]")


class FigureInliner:
    def __init__(
        self,
        max_figs_per_section: int = 3,
        markdown_output_dir: str | os.PathLike[str] | None = None,
    ) -> None:
        """``markdown_output_dir`` 指 md 文件最终落盘的目录, 用于把 ``local://`` 图片
        URI 翻译成相对该目录的相对路径. 缺省 ``artifacts/reports`` (PoC 模式落点)."""
        self.max_figs_per_section = max_figs_per_section
        project_root = Path(__file__).resolve().parent.parent
        default_dir = Path(get_settings().artifact_root) / "reports"
        self.markdown_output_dir = Path(markdown_output_dir).resolve() if markdown_output_dir else default_dir.resolve()

    @localized_report
    def inline(
        self,
        sections: list[ReportSection],
        context: dict[str, Any],
    ) -> tuple[list[ReportSection], list[dict[str, Any]]]:
        """改写 sections (原地), 返回 (sections, orphan_figures).

        orphan_figures 是没有挂上任何 section 的图, 由 controller 决定要不要末尾追加."""
        artifacts = context.get("artifacts") or []
        if not artifacts:
            return sections, []

        # 反查表: evidence_id → [artifact_id, ...]
        art_to_ev = context.get("artifact_to_evidence_ids") or {}
        ev_to_arts: dict[str, list[str]] = {}
        for art_id, ev_ids in art_to_ev.items():
            for eid in ev_ids:
                ev_to_arts.setdefault(eid, []).append(art_id)
        art_by_id = {a.get("artifact_id"): a for a in artifacts if a}

        used_artifact_ids: set[str] = set()
        for section in sections:
            self._inline_into_section(section, ev_to_arts, art_by_id, used_artifact_ids)

        # 孤儿图: 任何没被插入 section 的图
        orphans: list[dict[str, Any]] = []
        for art in artifacts:
            if not art:
                continue
            art_id = art.get("artifact_id")
            if art_id and art_id not in used_artifact_ids:
                orphans.append(art)
        return sections, orphans

    def _inline_into_section(
        self,
        section: ReportSection,
        ev_to_arts: dict[str, list[str]],
        art_by_id: dict[str, dict[str, Any]],
        used: set[str],
    ) -> None:
        body = section.content_markdown or ""
        if not body:
            return

        # 按段落切, 每段找 [EV_xxx] 锚, 段后插图
        paragraphs = re.split(r"\n\s*\n", body)
        out_paragraphs: list[str] = []
        section_inserted = 0

        for para in paragraphs:
            out_paragraphs.append(para)
            if section_inserted >= self.max_figs_per_section:
                continue
            # 收集这一段里出现的 EV id (按顺序去重)
            seen_in_para: list[str] = []
            for m in _EV_PATTERN.findall(para):
                if m not in seen_in_para:
                    seen_in_para.append(m)
            for ev_id in seen_in_para:
                if section_inserted >= self.max_figs_per_section:
                    break
                for art_id in ev_to_arts.get(ev_id, []):
                    if art_id in used:
                        continue
                    art = art_by_id.get(art_id)
                    if not art:
                        continue
                    fig_md = self._render_figure(art, ev_id)
                    if fig_md:
                        out_paragraphs.append(fig_md)
                        used.add(art_id)
                        section_inserted += 1
                        break  # 一个 EV 锚只挂一张图, 避免堆叠

        if section_inserted > 0:
            section.content_markdown = "\n\n".join(out_paragraphs)

    def _render_figure(self, artifact: dict[str, Any], ev_id: str | None = None) -> str:
        uri = artifact.get("uri") or ""
        if not uri:
            return ""
        title = artifact.get("artifact_type") or "figure"
        caption = tr('图: {_0}').format(_0=(title)) + (tr(' (关联 {_0})').format(_0=(ev_id)) if ev_id else "")
        md_path = self._resolve_local_uri(uri)
        # 在 markdown 前加 HTML 注释把 artifact_id 标出来. 本地 md 预览器 (typora/VSCode)
        # 忽略 HTML 注释; HTMLRenderer 用这个注释把 <img src> 重写到 /api/artifacts/{id}/content
        # 让 iframe 嵌入报告时图片能正常 fetch (相对路径在 HTTP 服务模式下断).
        art_id = artifact.get("artifact_id") or ""
        anchor = f"<!-- artifact_id:{art_id} -->\n" if art_id else ""
        return f"{anchor}![{title}]({md_path})\n\n*{caption}*"

    def _resolve_local_uri(self, uri: str) -> str:
        """把内部 ``local://xxx`` URI 翻译成 markdown 预览器友好的相对路径.

        VS Code / Typora / GitHub 等预览器默认拒绝 ``file:///`` 绝对路径 (沙箱),
        因此这里始终返回 *相对于 ``self.markdown_output_dir`` 的相对路径*.
        路径解析顺序:
        1) 在 ``ARTIFACTS_ROOT`` / 项目 ``artifacts/`` / ``object_store/`` 下定位绝对路径;
        2) ``os.path.relpath`` 得到相对 md 目录的相对路径;
        3) 全找不到时退一步: 假定 ``ARTIFACTS_ROOT = artifacts/``, 仍计算相对路径.
        """
        if not uri.startswith("local://"):
            return uri  # http(s):// / file:/// 等保持不变
        rel = uri[len("local://"):]

        project_root = Path(__file__).resolve().parent.parent
        candidates = [
            os.environ.get("ARTIFACTS_ROOT"),
            str(Path(get_settings().artifact_root).resolve()),
            str(Path(get_settings().object_store_root).resolve()),
            str(project_root / "artifacts"),
            str(project_root / "object_store"),
        ]
        abs_path: Path | None = None
        for cand in candidates:
            if not cand:
                continue
            p = Path(cand) / rel
            if p.exists():
                abs_path = p.resolve()
                break
        if abs_path is None:
            # 兜底: 假定 artifacts/ 下
            abs_path = (project_root / "artifacts" / rel).resolve()

        try:
            return Path(os.path.relpath(abs_path, self.markdown_output_dir)).as_posix()
        except ValueError:
            # Windows 跨盘符等极端情况, 退到 file:///
            return abs_path.as_uri()

    @localized_report
    def render_orphan_appendix(self, orphans: list[dict[str, Any]], language: str = "zh") -> str:
        if not orphans:
            return ""
        lines = ["", tr('## 其他图谱'), ""]
        for art in orphans:
            uri = art.get("uri") or ""
            if not uri:
                continue
            title = art.get("artifact_type") or "figure"
            md_path = self._resolve_local_uri(uri)
            lines.append(f"### {title}")
            lines.append("")
            lines.append(f"![{title}]({md_path})")
            lines.append("")
        return "\n".join(lines)
