"""Fábrica da aplicação FastAPI do OrangeView."""
from __future__ import annotations

import asyncio
import threading
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .alerts import Hub
from .api import router, seed_demo_cameras
from .config import Config
from .db import Database
from .motion import MotionManager
from .recorder import RecordingManager
from .stream import StreamManager


def _janitor(db: Database, recorder: RecordingManager) -> None:
    """Thread de limpeza: aplica retenção de gravações e eventos a cada hora."""
    while True:
        time.sleep(3600)
        try:
            retention = int(db.get_setting("retention_days", "7"))
            recorder.prune(retention)
            db.prune_events(30)
        except Exception:
            continue


def create_app(cfg: Config) -> FastAPI:
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    hub = Hub()
    streams = StreamManager(cfg, db, hub)
    motion = MotionManager(cfg, db, hub)
    recorder = RecordingManager(cfg, db, hub)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        hub.attach_loop(asyncio.get_running_loop())
        if cfg.demo and not db.list_cameras():
            seed_demo_cameras(db)
        streams.start_all()
        motion.start_all()
        recorder.start_all()
        app.state.started_at = time.time()
        threading.Thread(target=_janitor, args=(db, recorder),
                         daemon=True).start()
        yield
        streams.stop_all()
        motion.stop_all()
        recorder.stop_all()

    app = FastAPI(title="OrangeView", version=__version__,
                  description="Monitoramento de câmeras compatível com Yoosee",
                  lifespan=lifespan)

    app.state.cfg = cfg
    app.state.db = db
    app.state.hub = hub
    app.state.streams = streams
    app.state.motion = motion
    app.state.recorder = recorder
    app.state.started_at = time.time()

    # Token opcional (ORANGEVIEW_TOKEN) protegendo API, mídia e WebSocket.
    # Aceito em três formas: header X-OrangeView-Token, "Authorization:
    # Bearer <token>" ou query ?token=<token> (necessário para <img>/<video>
    # e para o WebSocket, que não têm acesso a headers customizados).
    if cfg.token:
        from urllib.parse import parse_qs, urlparse
        from starlette.middleware.base import BaseHTTPMiddleware

        def _request_token(request) -> str:
            header = request.headers.get("X-OrangeView-Token")
            if header:
                return header
            auth = request.headers.get("Authorization", "")
            if auth.lower().startswith("bearer "):
                return auth[7:].strip()
            qs = parse_qs(urlparse(str(request.url)).query)
            values = qs.get("token") or []
            return values[0] if values else ""

        protected = ("/api", "/media", "/ws")

        class TokenMiddleware(BaseHTTPMiddleware):
            async def dispatch(self, request, call_next):
                path = request.url.path
                if path.startswith(protected) and _request_token(request) != cfg.token:
                    return JSONResponse({"detail": "token inválido"},
                                        status_code=401)
                return await call_next(request)

        app.add_middleware(TokenMiddleware)

    app.include_router(router)

    # Mídia (HLS, quadros, eventos, gravações) e front end na mesma origem
    app.mount("/media", StaticFiles(directory=str(cfg.data_dir)), name="media")
    app.mount("/", StaticFiles(directory=str(cfg.web_dir), html=True),
              name="web")
    return app
