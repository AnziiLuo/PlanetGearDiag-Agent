from __future__ import annotations

from rag.chunking.chunk_quality_filter import ChunkQualityFilter
from rag.chunking.formula_chunker import FormulaChunker
from rag.chunking.method_chunker import MethodChunker
from rag.chunking.section_chunker import SectionChunker


_TEXT = """\
# Introduction

This paper studies planetary gearbox fault diagnosis using envelope spectrum.

## Method

The envelope spectrum is computed via Hilbert envelope after band selection.
Spectral kurtosis is used to identify the optimal demodulation band.

## Formula

The gear mesh frequency follows f_gmf = Z_s |f_s - f_c|. Variables: Z_s = sun teeth.

## Limitations

Ordinary FFT is not applicable when the speed varies; spurious peaks may appear.

## References

[1] Some Author, 2020.
"""


def test_section_chunker_emits_chunks():
    chunker = SectionChunker(max_tokens=60, overlap_tokens=20)
    chunks = chunker.chunk("DOC_1", _TEXT)
    assert len(chunks) >= 1
    for chunk in chunks:
        assert chunk.chunk_type == "section"
        assert chunk.token_count is not None and chunk.token_count > 0


def test_method_chunker_finds_envelope_method():
    chunker = MethodChunker()
    chunks = chunker.chunk("DOC_1", _TEXT)
    assert any("envelope spectrum" in c.text.lower() for c in chunks)
    assert all(c.chunk_type == "method" for c in chunks)


def test_formula_chunker_extracts_gmf():
    chunker = FormulaChunker(surrounding_tokens=40)
    chunks = chunker.chunk("DOC_1", _TEXT)
    assert chunks, "expected at least one formula chunk"
    assert any("f_gmf" in c.text for c in chunks)


def test_quality_filter_drops_tiny_chunks():
    chunker = SectionChunker(max_tokens=200, overlap_tokens=0)
    chunks = chunker.chunk("DOC_1", "Short.")
    filtered = ChunkQualityFilter(min_tokens=10).filter(chunks)
    assert filtered == []


def test_quality_filter_relabels_references_section():
    chunker = SectionChunker(max_tokens=200, overlap_tokens=0)
    chunks = chunker.chunk("DOC_1", "References\n\n[1] Some Author, 2020. Long passage that is long enough to not be filtered out by the min token threshold heuristic.")
    filtered = ChunkQualityFilter(min_tokens=10).filter(chunks)
    assert any(c.chunk_type == "reference" for c in filtered)
