"""阶段 1：健康检查路由（``/health``）。

立场：返回静态 ``{"status":"ok"}``，不做任何业务校验；
docker / k8s liveness probe 接入。"""

from fastapi import APIRouter

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
