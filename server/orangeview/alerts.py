"""Hub de alertas: WebSocket para os clientes + webhook opcional."""
from __future__ import annotations

import asyncio
import json
import threading

import requests


class Hub:
    """Distribui eventos em tempo real para todos os clientes conectados.

    Threads de vídeo (ffmpeg/OpenCV) publicam via ``broadcast_threadsafe``;
    os WebSockets dos clientes são gerenciados no loop principal do FastAPI.
    """

    def __init__(self) -> None:
        self._clients: set = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ #
    def attach_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def register(self, ws) -> None:
        await ws.accept()
        with self._lock:
            self._clients.add(ws)

    def unregister(self, ws) -> None:
        with self._lock:
            self._clients.discard(ws)

    # ------------------------------------------------------------------ #
    async def _broadcast(self, payload: dict) -> None:
        message = json.dumps(payload, ensure_ascii=False)
        with self._lock:
            dead = []
            for ws in self._clients:
                try:
                    await ws.send_text(message)
                except Exception:
                    dead.append(ws)
            for ws in dead:
                self._clients.discard(ws)

    def broadcast_threadsafe(self, payload: dict) -> None:
        if self._loop is None:
            return
        try:
            asyncio.run_coroutine_threadsafe(self._broadcast(payload), self._loop)
        except RuntimeError:
            pass

    # ------------------------------------------------------------------ #
    @staticmethod
    def send_webhook(url: str, payload: dict) -> None:
        """Envia o evento para um webhook externo (n8n/Discord/genérico)."""
        if not url:
            return

        def _post():
            try:
                requests.post(url, json=payload, timeout=4)
            except Exception:
                pass

        threading.Thread(target=_post, daemon=True).start()

    @staticmethod
    def send_telegram(token: str, chat_id: str, text: str,
                      photo_path: str | None = None) -> bool:
        """v1.1 - envia alerta para um chat/grupo do Telegram.

        Com foto (photo_path) usa o método sendPhoto; sem foto, sendMessage.
        Retorna True se a API do Telegram confirmou o envio.
        """
        if not token or not chat_id:
            return False

        def _send() -> bool:
            try:
                if photo_path:
                    with open(photo_path, "rb") as fh:
                        resp = requests.post(
                            f"https://api.telegram.org/bot{token}/sendPhoto",
                            data={"chat_id": chat_id, "caption": text[:1000]},
                            files={"photo": fh},
                            timeout=10,
                        )
                else:
                    resp = requests.post(
                        f"https://api.telegram.org/bot{token}/sendMessage",
                        json={"chat_id": chat_id, "text": text},
                        timeout=10,
                    )
                return resp.ok
            except Exception:
                return False

        result: list[bool] = []

        def _run():
            result.append(_send())

        t = threading.Thread(target=_run, daemon=True)
        t.start()
        t.join(timeout=12)
        return bool(result and result[0])
