from __future__ import annotations


class QueryExpander:
    """Tiny rule-based query expander.

    The point is to give BM25 retrieval a few synonyms / acronym expansions
    without adding heavy NLP dependencies. Returns the original plus expanded
    forms.
    """

    _EXPANSIONS = {
        "GMF": ["gear mesh frequency", "mesh frequency"],
        "TSA": ["time synchronous averaging"],
        "SK": ["spectral kurtosis"],
        "BPFO": ["bearing outer race frequency"],
        "BPFI": ["bearing inner race frequency"],
        "包络谱": ["envelope spectrum"],
        "阶次谱": ["order spectrum"],
    }

    def expand(self, query_text: str) -> list[str]:
        if not query_text:
            return []
        expansions: list[str] = []
        for token, synonyms in self._EXPANSIONS.items():
            if token in query_text:
                for synonym in synonyms:
                    if synonym not in query_text:
                        expansions.append(query_text.replace(token, synonym))
        # de-dup, preserve order
        seen: set[str] = set()
        out: list[str] = []
        for q in expansions:
            if q not in seen:
                out.append(q)
                seen.add(q)
        return out
