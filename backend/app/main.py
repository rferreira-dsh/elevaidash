"""API do Elevaidash (Starlette).

Rodar localmente:   uvicorn app.main:app --reload --port 8000
Docs/exemplos:      ver README.md
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .config import Settings, get_settings
from .filters import Filters
from .repository import NotConfigured, Repository, SampleRepository

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


class SecurityHeaders(BaseHTTPMiddleware):
    """Controla quem pode embutir o dashboard em iframe (variável FRAME_ANCESTORS)."""

    def __init__(self, app, frame_ancestors: str) -> None:
        super().__init__(app)
        self._csp = f"frame-ancestors {frame_ancestors}"

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = self._csp
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response


def build_repository(settings: Settings) -> Repository:
    if settings.data_source == "sqlserver":
        from .sqlserver import SqlServerRepository
        return SqlServerRepository(settings)
    if settings.data_source == "sample":
        return SampleRepository()
    raise RuntimeError(f"DATA_SOURCE inválido: {settings.data_source!r} (use 'sample' ou 'sqlserver')")


def create_app(settings: Settings | None = None, repository: Repository | None = None) -> Starlette:
    settings = settings or get_settings()
    repo = repository or build_repository(settings)

    def endpoint(fn: Callable[[Repository, Request, Filters], dict]) -> Callable:
        async def handler(request: Request) -> Response:
            if settings.api_key and request.headers.get("x-api-key") != settings.api_key:
                return JSONResponse({"error": "não autorizado"}, status_code=401)
            try:
                return JSONResponse(fn(repo, request, Filters.from_query(request.query_params)))
            except ValueError as exc:
                return JSONResponse({"error": str(exc)}, status_code=400)
            except NotConfigured as exc:
                return JSONResponse({"error": "não implementado para esta fonte de dados",
                                     "detail": str(exc)}, status_code=501)
        return handler

    def page(request: Request, name: str, default: int, maximum: int) -> int:
        try:
            return max(0, min(int(request.query_params.get(name, default)), maximum))
        except ValueError:
            return default

    async def health(_: Request) -> Response:
        # "echarts": o front só tenta carregar a biblioteca se o arquivo existir (evita 404 no console).
        return JSONResponse({"status": "ok", "data_source": settings.data_source,
                             "echarts": (FRONTEND_DIR / "vendor" / "echarts.min.js").is_file()})

    routes = [
        Route("/api/health", health),
        Route("/api/filtros", endpoint(lambda r, req, f: r.filter_options())),
        Route("/api/chamados/resumo", endpoint(lambda r, req, f: r.chamados_resumo(f))),
        Route("/api/chamados/agrupado", endpoint(lambda r, req, f: {"by": req.query_params.get("by", ""),
            "items": r.chamados_agrupado(f, req.query_params.get("by", ""))})),
        Route("/api/chamados", endpoint(lambda r, req, f: r.chamados_lista(
            f, max(1, page(req, "limit", 50, 500)), page(req, "offset", 0, 10**7)))),
        Route("/api/preventivas/resumo", endpoint(lambda r, req, f: r.preventivas_resumo(f))),
        Route("/api/indicadores", endpoint(lambda r, req, f: r.indicadores(f))),
        Route("/api/equipamentos", endpoint(lambda r, req, f: r.equipamentos(f))),
        Route("/api/tres-mais", endpoint(lambda r, req, f: r.tres_mais(f))),
        Route("/api/mapa", endpoint(lambda r, req, f: r.mapa(f))),
    ]
    if FRONTEND_DIR.is_dir():
        routes.append(Mount("/", app=StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend"))

    middleware = [Middleware(SecurityHeaders, frame_ancestors=" ".join(settings.frame_ancestors))]
    if settings.cors_origins:
        middleware.append(Middleware(CORSMiddleware, allow_origins=settings.cors_origins,
                                     allow_methods=["GET"], allow_headers=["X-API-Key"]))

    return Starlette(routes=routes, middleware=middleware)


app = create_app()
