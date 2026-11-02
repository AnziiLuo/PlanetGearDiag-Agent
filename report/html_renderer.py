"""HTML 报告渲染器 — Editorial Engineering Atlas 风格.

设计要点:
- Jinja2 模板驱动 (`report/templates/diagnosis_report.html.j2`), self-contained 单文件.
- 图片 base64 inline (默认 ``embed_images=True``), 让 HTML 可直接双击 / 邮件分享.
- Verdict 字段 (top_hypothesis / severity / confidence / reasoning_preview) 优先从
  ``section.content_json`` 取 (T3 SectionBuilder 填), 缺失时退化到 markdown 正则解析,
  向后兼容现有 trace.
- ``HTMLRenderer.render(report, sections, citations)`` 签名保持稳定;
  ``ReportExportService`` 通过 ctor 传入 ``artifact_root`` / ``artifact_repo`` 让 base64
  inline 能找到 artifact 物理文件.
"""
from __future__ import annotations

import base64
import html as _html
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import markdown as _md
from jinja2 import Environment, FileSystemLoader
from report.localization import localized_report, tr

from db.repositories.artifact_repository import ArtifactRepository
from schemas.report_schema import ReportRecord
from schemas.report_section_schema import ReportSection

_LOG = logging.getLogger(__name__)


# `<!-- artifact_id:ART_xxx -->` 紧跟一行 `![alt](path)` — 由 figure_inliner 产出.
_FIGURE_PATTERN = re.compile(
    r"<!--\s*artifact_id:([A-Za-z0-9_]+)\s*-->\s*\n!\[(.*?)\]\((.*?)\)"
)
_BARE_IMAGE_PATTERN = re.compile(r"!\[(.*?)\]\((.*?)\)")

# 数学公式 placeholder, 在 markdown 渲染前抠出来防 _ / \ 被吞.
_BLOCK_MATH_PATTERN = re.compile(r"\$\$([^\$]+?)\$\$", re.DOTALL)
_INLINE_MATH_PATTERN = re.compile(r"(?<!\$)\$([^\$\n]+?)\$(?!\$)")
_MATH_PLACEHOLDER_FMT = "\x00MATH{kind}{idx}\x00"
_MATH_PLACEHOLDER_RE = re.compile(r"\x00MATH(BLOCK|INLINE)(\d+)\x00")

# Post-markdown: 把 <p><img/></p>\s*<p><em>caption</em></p> 包成 <figure>+<figcaption>
_FIGURE_WRAP_PATTERN = re.compile(
    r'<p>(<img\s[^>]*?>)</p>\s*<p><em>(.*?)</em></p>',
    re.DOTALL,
)

# 旧报告兼容: reasoning_timeline 的"完整专家分析记录"若无外层 expert-log 折叠
# (section markdown 冻结于 generate_report 时), 渲染期补包一层整体 <details>。
_EXPERT_LOG_LEGACY_PATTERN = re.compile(
    r"(<h3[^>]*>完整专家分析记录</h3>\s*(?:<p>.*?完整原文.*?</p>)?)(.*)$",
    re.DOTALL,
)

# Verdict 解析正则 (markdown 中 LLM 撰写的执行摘要 / 结论里常见的表达)
# 触发关键词放宽到中文 + 英文 + 多种措辞 ("主候选" / "首要怀疑对象" / "最可能" / "倾向于" / ...)
# 值用 **...** 包裹捕获 (LLM 几乎总会把决策关键词加粗)
_VERDICT_TOP_HYP = re.compile(
    r"(?:主候选|主要?假设|首要怀疑(?:对象)?|首要候选|最可能(?:的解释)?|倾向(?:于)?|顶级假设|top.{0,2}hypothesis|定位(?:为|指向)?|结论(?:倾向于)?|首推)\s*(?:为|是|的是|指向|对应|[:：])?\s*\*\*([^*\n]{2,80}?)\*\*",
    re.IGNORECASE,
)
_VERDICT_SEVERITY = re.compile(
    r"(?:严重度|严重程度|severity)(?:[^*\n]{0,16})\*\*([^*\n]{1,40}?)\*\*",
    re.IGNORECASE,
)
_VERDICT_CONFIDENCE = re.compile(
    r"(?:置信(?:度|等级)?|confidence|综合(?:证据)?(?:支持度|评级)|可信度|信心)(?:[^*\n]{0,16})\*\*([^*\n]{1,40}?)\*\*",
    re.IGNORECASE,
)

# 中文严重度 / 置信度 → schema enum 值
_SEVERITY_CN_MAP = {
    "早期": "early",
    "早期阶段": "early",
    "incipient": "early",
    "轻度": "mild",
    "轻": "mild",
    "中度": "moderate",
    "中": "moderate",
    "中等": "moderate",
    "严重": "severe",
    "重度": "severe",
    "危急": "critical",
    "极严重": "critical",
    "高": "high",
    "低": "low",
    "未知": "unknown",
    "不确定": "unknown",
}
_CONFIDENCE_CN_MAP = {
    "高": "high",
    "高置信": "high",
    "中": "medium",
    "中等": "medium",
    "低": "low",
    "低置信": "low",
    "极低": "very_low",
    "非常低": "very_low",
    "不确定": "low",
}


def _escape(text: str) -> str:
    return _html.escape(text or "", quote=False)


def _slugify(text: str, fallback: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\-_]", "-", text or "")
    s = re.sub(r"-+", "-", s).strip("-").lower()
    return s or fallback


class HTMLRenderer:
    """Render the report as a self-contained, editorial-styled HTML document."""

    def __init__(
        self,
        artifact_root: Path | str | None = None,
        artifact_repo: ArtifactRepository | None = None,
        embed_images: bool = True,
        template_dir: Path | str | None = None,
    ) -> None:
        self.embed_images = embed_images
        if artifact_root:
            self.artifact_root: Path | None = Path(artifact_root).resolve()
        else:
            self.artifact_root = None

        self.artifact_repo = artifact_repo

        # 模板目录 — 默认 report/templates/
        if template_dir:
            tdir = Path(template_dir)
        else:
            tdir = Path(__file__).resolve().parent / "templates"
        self._env = Environment(
            loader=FileSystemLoader(str(tdir)),
            autoescape=True,
            keep_trailing_newline=True,
        )
        # safe filter "safe" 默认在 jinja2 即可用; 我们仍开 autoescape 但 section html 走 |safe
        self._template = self._env.get_template("diagnosis_report.html.j2")

    # ------------------------------------------------------------------
    # public
    # ------------------------------------------------------------------
    @localized_report
    def render(
        self,
        report: ReportRecord,
        sections: list[ReportSection],
        citations: list[dict] | None = None,
    ) -> str:
        sorted_sections = sorted(sections, key=lambda s: s.order_index)
        verdict = self._extract_verdict(sorted_sections)

        sections_ctx: list[dict[str, Any]] = []
        used_anchors: set[str] = set()
        for idx, s in enumerate(sorted_sections, 1):
            anchor_base = f"section-{s.section_type.replace('_', '-')}"
            anchor = anchor_base
            n = 2
            while anchor in used_anchors:
                anchor = f"{anchor_base}-{n}"
                n += 1
            used_anchors.add(anchor)

            html_body = self._markdown_to_html(s.content_markdown or "")
            if s.section_type == "reasoning_timeline" and "expert-log" not in html_body:
                html_body = self._wrap_expert_log_legacy(html_body)
            sections_ctx.append(
                {
                    "type": s.section_type,
                    "title": s.title,
                    "anchor": anchor,
                    "html": html_body,
                    "order_index": s.order_index,
                }
            )

        citations_ctx = citations or []
        generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

        # 从 report.title 解析 asset 名 (format: "诊断报告 - {asset} - {session_id}").
        # 拿不到就给空, 模板会跳过 asset 段.
        asset_name = ""
        if report.title:
            parts = [p.strip() for p in report.title.split(" - ") if p.strip()]
            if len(parts) >= 2:
                asset_name = parts[1]

        return self._template.render(
            language=report.language,
            html_language="en" if report.language == "en" else "zh-CN",
            t=tr,
            report=report,
            verdict=verdict,
            sections=sections_ctx,
            citations=citations_ctx,
            audit=None,
            generated_at=generated_at,
            asset_name=asset_name,
        )

    # ------------------------------------------------------------------
    # verdict extraction
    # ------------------------------------------------------------------
    def _extract_verdict(self, sections: list[ReportSection]) -> dict[str, Any]:
        """从 sections 抽 top_hypothesis / severity / confidence / reasoning_preview.

        优先看 ``content_json`` (T3 SectionBuilder 填), 否则用正则扫
        executive_summary / conclusion / hypothesis_assessment 的 markdown.
        """
        verdict: dict[str, Any] = {
            "top_hypothesis": None,
            "severity": None,
            "confidence": None,
            "reasoning_preview": None,
        }
        priority_types = (
            "executive_summary",
            "conclusion",
            "hypothesis_assessment",
        )
        priority = sorted(
            [s for s in sections if s.section_type in priority_types],
            key=lambda s: priority_types.index(s.section_type),
        )
        # 1. content_json 优先 (T3 直填)
        for s in priority:
            cj = s.content_json or {}
            if not verdict["top_hypothesis"] and cj.get("top_hypothesis"):
                verdict["top_hypothesis"] = str(cj["top_hypothesis"]).strip()
            if not verdict["severity"] and cj.get("severity"):
                verdict["severity"] = self._normalize_severity(str(cj["severity"]))
            if not verdict["confidence"] and cj.get("confidence"):
                verdict["confidence"] = self._normalize_confidence(str(cj["confidence"]))
            if not verdict["reasoning_preview"] and cj.get("reasoning"):
                verdict["reasoning_preview"] = self._truncate_preview(str(cj["reasoning"]))

        # 2. markdown 正则兜底
        for s in priority:
            md = s.content_markdown or ""
            if not verdict["top_hypothesis"]:
                m = _VERDICT_TOP_HYP.search(md)
                if m:
                    verdict["top_hypothesis"] = self._clean_top_hypothesis(m.group(1))
            if not verdict["severity"]:
                m = _VERDICT_SEVERITY.search(md)
                if m:
                    verdict["severity"] = self._normalize_severity(m.group(1))
            if not verdict["confidence"]:
                m = _VERDICT_CONFIDENCE.search(md)
                if m:
                    verdict["confidence"] = self._normalize_confidence(m.group(1))

        # 3. reasoning preview: 取 executive_summary 第一段实质内容 (跳过 markdown header)
        if not verdict["reasoning_preview"]:
            exec_sec = next(
                (s for s in priority if s.section_type == "executive_summary"),
                None,
            )
            if exec_sec and exec_sec.content_markdown:
                paras = [
                    p.strip()
                    for p in re.split(r"\n\s*\n", exec_sec.content_markdown.strip())
                    if p.strip()
                ]
                first_para = ""
                for p in paras:
                    if not p.lstrip().startswith("#") and len(p) > 50:
                        first_para = p
                        break
                if first_para:
                    # 去 evidence 锚, 渲染轻量 inline markup
                    first_para = re.sub(r"\[(?:EV|TC|RAG_CLAIM)_[A-Za-z0-9_]+\]", "", first_para)
                    first_para = re.sub(
                        r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", first_para
                    )
                    first_para = re.sub(
                        r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", first_para
                    )
                    verdict["reasoning_preview"] = self._truncate_preview(first_para)

        return verdict

    @staticmethod
    def _normalize_severity(s: str) -> str:
        raw = s.strip()
        # 1. 直接 enum 值匹配 (英文)
        lower = raw.lower().replace(" ", "_")
        if lower in ("severe", "critical", "moderate", "early", "mild", "low", "high", "medium", "unknown"):
            return lower
        # 2. 中文映射 (longest match)
        for cn, en in sorted(_SEVERITY_CN_MAP.items(), key=lambda kv: -len(kv[0])):
            if cn in raw:
                return en
        return "unknown"

    @staticmethod
    def _normalize_confidence(s: str) -> str:
        raw = s.strip()
        lower = raw.lower().replace(" ", "_")
        if lower in ("high", "medium", "low", "very_low"):
            return lower
        for cn, en in sorted(_CONFIDENCE_CN_MAP.items(), key=lambda kv: -len(kv[0])):
            if cn in raw:
                return en
        return "low"

    @staticmethod
    def _clean_top_hypothesis(raw: str) -> str:
        """提炼 top_hypothesis 显示文本.

        如果是 "齿圈局部故障 (ring_gear_local_fault)" 这种中英括号补充, 优先保留中文主体 +
        小字英文标识. 直接给原始文本作为 verdict 显示, 不强行抽英文.
        """
        s = (raw or "").strip().strip("`")
        # 去 markdown 残留 emphasis
        s = re.sub(r"\*+", "", s)
        return s

    @staticmethod
    def _truncate_preview(text: str, max_chars: int = 500) -> str:
        text = text.strip()
        if len(text) <= max_chars:
            return text
        # 在最近的句号断
        cut = text[:max_chars]
        last_period = max(cut.rfind("。"), cut.rfind("."), cut.rfind("\n"))
        if last_period > max_chars // 2:
            return cut[: last_period + 1] + " …"
        return cut + " …"

    # ------------------------------------------------------------------
    # markdown → html
    # ------------------------------------------------------------------
    def _markdown_to_html(self, text: str) -> str:
        if not text:
            return ""
        text = self._rewrite_figures(text)

        # 数学公式抠成 placeholder
        math_buffer: list[tuple[str, str]] = []

        def _stash_block(m: re.Match[str]) -> str:
            math_buffer.append(("BLOCK", m.group(1)))
            return _MATH_PLACEHOLDER_FMT.format(kind="BLOCK", idx=len(math_buffer) - 1)

        def _stash_inline(m: re.Match[str]) -> str:
            math_buffer.append(("INLINE", m.group(1)))
            return _MATH_PLACEHOLDER_FMT.format(kind="INLINE", idx=len(math_buffer) - 1)

        text = _BLOCK_MATH_PATTERN.sub(_stash_block, text)
        text = _INLINE_MATH_PATTERN.sub(_stash_inline, text)

        html = _md.markdown(
            text,
            extensions=["tables", "fenced_code", "sane_lists", "md_in_html", "nl2br"],
            output_format="html",
        )

        # 还原数学定界符 (MathJax 浏览器侧识别)
        def _restore(m: re.Match[str]) -> str:
            kind, idx = m.group(1), int(m.group(2))
            _, body = math_buffer[idx]
            return f"$${body}$$" if kind == "BLOCK" else f"${body}$"

        html = _MATH_PLACEHOLDER_RE.sub(_restore, html)

        # post-process: <p><img/></p><p><em>caption</em></p> → <figure>+<figcaption>
        html = _FIGURE_WRAP_PATTERN.sub(self._wrap_figure, html)

        return html

    @staticmethod
    def _wrap_expert_log_legacy(html_body: str) -> str:
        """旧报告兼容: 完整专家分析记录无外层折叠时, 渲染期补包整体 <details>。

        新报告由 SectionBuilder 直接产 expert-log (见 report_section_builder), 不走这里。
        该小节位于 reasoning_timeline section 末尾, 因此 rest 取到 section 结尾是安全的。
        """
        m = _EXPERT_LOG_LEGACY_PATTERN.search(html_body)
        if not m:
            return html_body
        head, rest = m.group(1), m.group(2)
        n_steps = rest.count("<details")
        if n_steps == 0:
            return html_body
        wrapped = (
            head
            + '<details class="expert-log">'
            + f"<summary>展开完整记录 · {n_steps} steps (默认折叠)</summary>"
            + rest
            + "</details>"
        )
        return html_body[: m.start()] + wrapped

    def _wrap_figure(self, m: re.Match[str]) -> str:
        img_tag = m.group(1)
        caption = m.group(2).strip()
        # caption 形如 "图: envelope_spectrum (关联 EV_xxx)" → mono caps 风
        # 提取首段作为 fig-label
        clean_cap = re.sub(r"^图\s*[:：]\s*", "", caption)
        return (
            f'<figure>{img_tag}'
            f'<figcaption><span class="fig-label">FIG</span> · {_escape(clean_cap)}</figcaption>'
            f"</figure>"
        )

    def _rewrite_figures(self, text: str) -> str:
        """把 figure_inliner 嵌的 markdown 图片转成 <img>.

        embed_images=True 时 src 改为 data:image/...;base64,...; 否则保留
        /api/artifacts/{id}/content 直链 (iframe 嵌入场景仍可用).
        """

        def repl_anchored(m: re.Match[str]) -> str:
            art_id, alt, _orig_src = m.group(1), m.group(2), m.group(3)
            src = self._image_src(art_id, _orig_src)
            return f'<!-- artifact_id:{art_id} -->\n![{alt}]({src})'

        text = _FIGURE_PATTERN.sub(repl_anchored, text)

        def repl_bare(m: re.Match[str]) -> str:
            alt, src = m.group(1), m.group(2)
            # 没 artifact_id 锚的图片走原样 (兜底)
            return f'![{alt}]({src})'

        return _BARE_IMAGE_PATTERN.sub(repl_bare, text)

    # ------------------------------------------------------------------
    # base64 image embed
    # ------------------------------------------------------------------
    def _image_src(self, artifact_id: str, original_src: str) -> str:
        """返回 data: URI (embed_images=True) 或 /api/artifacts/{id}/content."""
        if not self.embed_images:
            return f"/api/artifacts/{artifact_id}/content"

        file_path = self._resolve_artifact_path(artifact_id)
        if file_path is None or not file_path.exists() or not file_path.is_file():
            _LOG.debug("artifact %s file not found, fallback to API URL", artifact_id)
            return f"/api/artifacts/{artifact_id}/content"

        ext = file_path.suffix.lower().lstrip(".")
        mime = {
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "gif": "image/gif",
            "svg": "image/svg+xml",
            "webp": "image/webp",
        }.get(ext, "image/png")
        try:
            data = file_path.read_bytes()
        except Exception as exc:  # noqa: BLE001
            _LOG.warning("failed to read artifact %s: %s", file_path, exc)
            return f"/api/artifacts/{artifact_id}/content"
        b64 = base64.b64encode(data).decode("ascii")
        return f"data:{mime};base64,{b64}"

    def _resolve_artifact_path(self, artifact_id: str) -> Path | None:
        """根据 artifact_id 找物理文件路径.

        优先级: 1) ArtifactRepository.get(...).uri (local://xxx 翻译);
                2) artifact_root 下 rglob 找 ART_xxx 目录.
        """
        # 1. via repo
        if self.artifact_repo is not None:
            try:
                art = self.artifact_repo.get(artifact_id)
            except Exception as exc:  # noqa: BLE001
                _LOG.debug("artifact_repo.get(%s) failed: %s", artifact_id, exc)
                art = None
            if art and art.uri and art.uri.startswith("local://"):
                rel = art.uri[len("local://") :]
                roots = [self.artifact_root] if self.artifact_root else []
                roots += [
                    Path(os.environ.get("ARTIFACTS_ROOT") or ""),
                    Path(__file__).resolve().parent.parent / "artifacts",
                    Path(__file__).resolve().parent.parent / "object_store",
                ]
                for root in roots:
                    if not root or not str(root):
                        continue
                    p = root / rel
                    if p.exists() and p.is_file():
                        return p.resolve()

        # 2. fallback: glob find by artifact_id
        if self.artifact_root and self.artifact_root.exists():
            for p in self.artifact_root.rglob(f"{artifact_id}"):
                if p.is_dir():
                    # 取目录里第一个 png (artifact 目录通常只有 1-2 个产物)
                    for f in sorted(p.iterdir()):
                        if f.is_file() and f.suffix.lower() in (".png", ".jpg", ".jpeg", ".svg"):
                            return f.resolve()
                elif p.is_file():
                    return p.resolve()
        return None
