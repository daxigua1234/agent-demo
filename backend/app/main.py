"""FastAPI 应用入口，只负责装配中间件与路由。"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import demo, health
from app.core.config import settings


def create_app() -> FastAPI:
    """创建并配置应用实例。"""
    app = FastAPI(title=settings.app_name, version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router, tags=["health"])
    app.include_router(demo.router, prefix="/v1/demo", tags=["demo"])
    return app


app = create_app()
