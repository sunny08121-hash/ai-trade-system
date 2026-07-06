"""FastAPI 入口。"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import accounts as accounts_api
from app.api import backtest as backtest_api
from app.api import dashboard as dashboard_api
from app.api import data_ops as data_ops_api
from app.api import ml as ml_api
from app.api import pipelines as pipelines_api
from app.api import screener as screener_api
from app.api import stocks as stocks_api
from app.api import strategy as strategy_api
from app.api import system as system_api
from app.config import get_settings
from app.database import init_db


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    app = FastAPI(title="AI-Trade-Assistant", version="0.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    def _startup():
        init_db()
        # 空库自动播种样本数据（data/sample/，约 6 MB，40 只 A 股 2020 至今）
        from app.startup_seed import seed_if_empty
        seed_if_empty()

    @app.get("/")
    def root():
        return {"name": "AI-Trade-Assistant", "version": "0.1.0", "docs": "/docs"}

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    app.include_router(stocks_api.router)
    app.include_router(strategy_api.router)
    app.include_router(backtest_api.router)
    app.include_router(screener_api.router)
    app.include_router(accounts_api.router)
    app.include_router(pipelines_api.router)
    app.include_router(data_ops_api.router)
    app.include_router(system_api.router)
    app.include_router(dashboard_api.router)
    app.include_router(ml_api.router)
    return app


app = create_app()
