"""FastAPI 中间件集合（阶段 1 骨架 + 阶段 5 接通）。

阶段 1 仅定义 ``RequestIdMiddleware``（生成 / 透传 ``X-Request-ID``），但
``register_middleware`` 始终未在 ``app/main.py`` 调用 → 响应头丢失。

阶段 5 PR 5.1 决断：
1. ``app/main.py`` 真调 ``register_middleware(app)``，让 X-Request-ID 真生效；
2. 同时注入 ``CORSMiddleware``，允许 Streamlit（``localhost:8501`` /
   ``127.0.0.1:8501``）调 FastAPI（``127.0.0.1:8000``），消除浏览器 CORS 拒绝；
3. 暴露 ``X-Request-ID`` / ``Deprecation`` / ``Sunset`` / ``Link`` 给前端，
   后两个头在 PR 5.2 deprecated routes 上会用到。

阶段 5 PR 5.2 / PR 5.3：新增 ``DeprecationHeaderMiddleware``。它从 starlette 路由
匹配信息里读 ``route.deprecated`` flag（由 ``@router.get(..., deprecated=True)``
设置），并把 ``successor`` URL 注入响应的 ``Deprecation`` + ``Link`` 头。

为什么用中间件而不是在 routes 内部 ``response.headers[...] = ...``：
- ``response: Response = None`` 这种带默认值的形参在 FastAPI 的依赖注入中
  *不会* 被自动注入（只有 ``response: Response`` 无默认值才会），导致原 PR
  5.2 的 ``_mark_deprecated`` 在 ``HTTPException`` 抛出后完全失效；
- 即便能正确注入 Response，``raise HTTPException(404)`` 会让 starlette 重新
  构造响应，绕过路由层手动 set 的 headers；
- 中间件是 starlette 推荐的"在响应外层注入 header"的标准做法，能同时覆盖
  正常 200 响应与异常路径。

其他中间件（限流 / 鉴权）属于阶段 9 之后的部署强化，先不接入。
"""
from __future__ import annotations

import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response


class RequestIdMiddleware(BaseHTTPMiddleware):
    """给每个请求注入 / 透传 ``X-Request-ID``。

    * 优先复用客户端传来的 ``X-Request-ID``，便于跨服务追踪；
    * 否则生成一个 8 字节短 UUID，写回响应头供前端调试。
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        # 把 request_id 挂到 state 上，下游 route 可以通过 request.state.request_id 读取
        request.state.request_id = request_id
        response: Response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response


# 阶段 5 PR 5.2 / PR 5.3：deprecated route → successor URL 显式映射。
# 用映射表而不是动态推断，是因为 FastAPI 路由没有"successor URL"这一字段，
# 必须由我们手动维护对应关系；维护点集中在这里方便 review。
#
# Key 是带 ``{param}`` 占位的 path template；中间件会在匹配到该路由时把它原样
# 写进 ``Link`` 头（不替换占位符），让客户端知道规范资源的形态而不是
# 单次请求的具体替换值。
DEPRECATED_SUCCESSORS: dict[str, str] = {
    # 4 套同义 trace 端点 → 规范 ``/api/agent-trace/{agent_run_id}``
    "/api/agent-runs/{agent_run_id}/trace": "/api/agent-trace/{agent_run_id}",
    "/api/agent-runs/{agent_run_id}/steps": "/api/agent-steps/{agent_run_id}",
    "/api/agent-runs/{agent_run_id}/messages": "/api/agent-trace/{agent_run_id}/messages",
    "/api/agent-runs/{agent_run_id}/tool-decisions": "/api/agent-trace/{agent_run_id}/tool-decisions",
    "/api/agent-runs/{agent_run_id}/parameter-plans": "/api/agent-trace/{agent_run_id}/parameter-plans",
    "/api/diagnosis/{session_id}/trace": "/api/agent-trace/{agent_run_id}",
    # 3 套 review 入口 → 规范 ``/api/human-reviews/request``
    "/api/human-reviews/reports/{report_id}/request": "/api/human-reviews/request",
    "/api/reports/{report_id}/review/request": "/api/human-reviews/request",
}


class DeprecationHeaderMiddleware(BaseHTTPMiddleware):
    """对标 ``deprecated=True`` 的 routes 注入 ``Deprecation`` + ``Link`` 头。

    starlette 在路由匹配时把 ``Route`` 对象写进 ``request.scope["route"]``，
    其 ``path`` 是带 ``{param}`` 占位的模板。本中间件用该模板查
    ``DEPRECATED_SUCCESSORS`` 映射拿 successor URL；命中则注入 RFC 8594 风格
    的弃用头部。

    Path param 替换：starlette 把匹配到的 path params 写在 ``scope["path_params"]``
    里。如果 successor template 含 ``{param}``，本中间件用 path_params 把它
    替换成具体值（让前端拿到可直接 fetch 的 URL）；找不到对应 key 则原样保留。

    设计要点：
    1. **覆盖 HTTPException 与 200 响应**：在 ``call_next`` 之后注入，对所有
       状态码生效（404 / 500 / 200 都会带 header）；
    2. **不依赖路由内部 set headers**：移除 ``response: Response = None`` 这种
       FastAPI 不会真注入的脆弱写法；
    3. **不影响非 deprecated route**：只在 ``DEPRECATED_SUCCESSORS`` 命中时
       注入，零开销。
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        response: Response = await call_next(request)
        route = request.scope.get("route")
        # starlette ``Route`` 才有 ``.path`` 模板；非路由（中间件链头）跳过。
        path_template = getattr(route, "path", None)
        if path_template and path_template in DEPRECATED_SUCCESSORS:
            successor_template = DEPRECATED_SUCCESSORS[path_template]
            successor = self._substitute_path_params(
                successor_template, request.scope.get("path_params") or {}
            )
            response.headers["Deprecation"] = "true"
            response.headers["Link"] = f'<{successor}>; rel="successor-version"'
        return response

    @staticmethod
    def _substitute_path_params(
        template: str, path_params: dict[str, object]
    ) -> str:
        """把 ``template`` 中的 ``{key}`` 替换为 ``path_params[key]``。

        缺失的占位符原样保留（让客户端能看到 successor 的 *形态*，至少能
        知道规范资源 URL 长什么样）。
        """
        result = template
        for key, value in path_params.items():
            placeholder = "{" + str(key) + "}"
            if placeholder in result:
                result = result.replace(placeholder, str(value))
        return result


# CORS 允许的前端来源。Streamlit 默认 8501 端口；生产部署时改成从 env 读。
DEFAULT_CORS_ORIGINS = [
    "http://localhost:8501",
    "http://127.0.0.1:8501",
]


def register_middleware(app: FastAPI, *, cors_origins: list[str] | None = None) -> None:
    """统一注册阶段 1+5 启用的中间件。

    注意 ``add_middleware`` 是栈式（LIFO），后加的先生效。本函数先加 CORS、
    再加 DeprecationHeader、最后加 RequestId，让执行顺序为：

        请求进入 → RequestId（最先 dispatch，最后包响应头）
                → DeprecationHeader（在响应外层加 deprecated 头）
                → CORS（最外层处理 OPTIONS preflight 与 expose 头部）
                → 路由
    """
    origins = cors_origins if cors_origins is not None else DEFAULT_CORS_ORIGINS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "Deprecation", "Sunset", "Link"],
    )
    app.add_middleware(DeprecationHeaderMiddleware)
    app.add_middleware(RequestIdMiddleware)
