from __future__ import annotations

import logging

from core.config import get_settings

# 前端高频轮询的只读端点；成功的 GET 不打 access log，避免刷屏。
_POLLING_PATH_PREFIXES = (
    "/api/hypotheses/",
    "/api/spectra/",
    "/api/evidence/",
    "/api/sessions/",
)


class _PollingAccessFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if not isinstance(args, tuple) or len(args) != 5:
            return True
        _, method, path, _, status = args
        if method == "GET" and status == 200 and str(path).startswith(_POLLING_PATH_PREFIXES):
            return False
        return True


def configure_logging() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    access_logger = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _PollingAccessFilter) for f in access_logger.filters):
        access_logger.addFilter(_PollingAccessFilter())
