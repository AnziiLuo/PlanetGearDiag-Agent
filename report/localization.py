"""Report-only localization. Locale is scoped to a call, never a process setting."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache, wraps
import inspect
import json
from pathlib import Path

_LANGUAGE: ContextVar[str] = ContextVar("report_language", default="zh")


@contextmanager
def report_locale(language: str):
    if language not in {"zh", "en"}:
        raise ValueError("Report language must be zh or en")
    token = _LANGUAGE.set(language)
    try:
        yield
    finally:
        _LANGUAGE.reset(token)


@lru_cache(maxsize=1)
def _english() -> dict[str, str]:
    return json.loads((Path(__file__).parent / "locales" / "en.json").read_text(encoding="utf-8"))


def tr(source: str) -> str:
    return _english().get(source, source) if _LANGUAGE.get() == "en" else source


def localized_report(method):
    """Read locale from the existing request/report/context argument."""
    signature = inspect.signature(method)

    @wraps(method)
    def wrapped(*args, **kwargs):
        arguments = signature.bind(*args, **kwargs).arguments
        carrier = next((arguments[name] for name in ("request", "report", "context") if name in arguments), None)
        language = arguments.get("language") or (carrier.get("language", _LANGUAGE.get()) if isinstance(carrier, dict) else getattr(carrier, "language", _LANGUAGE.get()))
        with report_locale(language):
            return method(*args, **kwargs)

    return wrapped
