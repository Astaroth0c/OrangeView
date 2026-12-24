"""Detecção de movimento com OpenCV.

Cada câmera tem um ``MotionWorker`` que observa o último quadro JPEG produzido
pelo pipeline de transmissão (data/frames/{id}/latest.jpg, 2 quadros/segundo),
compara com o quadro anterior (diferença absoluta + limiar) e gera eventos
quando a área modificada supera a sensibilidade configurada.

Novidades da v1.1 (configuradas por câmera):

- **Liga/desliga individual** (``motion_enabled``);
- **Agenda** (``motion_start``/``motion_end``, "22:00"-"06:00", com
  virada de meia-noite; vazio = sempre ativa);
- **Zonas de exclusão** (``motion_zones``, retângulos normalizados 0-1
  desenhados na interface) - movimento dentro delas é descartado;
- **Telegram** (token + chat id nas configurações) - envia a foto do
  evento junto com a mensagem, além do webhook genérico.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

_TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})$")


def _parse_hhmm(value: str) -> float | None:
    """Converte \"22:30\" em horas decimais (22.5); inválido/vazio -> None."""
    m = _TIME_RE.match(str(value or "").strip())
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    if h > 23 or mi > 59:
        return None
    return h + mi / 60.0


def _in_schedule(now_hour: float, start: float | None, end: float | None) -> bool:
    """Verifica se a hora atual está dentro da janela (suporta virada de dia)."""
    if start is None or end is None:
        return True
    if start == end:
        return True
    if start < end:
        return start <= now_hour < end
    return now_hour >= start or now_hour < end      # janela cruza a meia-noite


class MotionWorker:
    def __init__(self, cam: dict, cfg, db, hub):
        self.cam = dict(cam)
        self.cfg = cfg
        self.db = db
        self.hub = hub
        self.stop_flag = threading.Event()
        self.thread: threading.Thread | None = None

    # ------------------------------------------------------------------ #
    def _settings(self) -> tuple[float, float]:
        s = self.db.get_settings()
        try:
            sensitivity = float(s.get("motion_sensitivity", 0.012))
        except (TypeError, ValueError):
            sensitivity = 0.012
        try:
            cooldown = float(s.get("motion_cooldown", 10))
        except (TypeError, ValueError):
            cooldown = 10
        return sensitivity, max(cooldown, 2.0)

    def _zones_mask(self, shape: tuple[int, int]) -> np.ndarray | None:
        """Máscara booleana das zonas de exclusão (True = pixel descartado)."""
        try:
            zones = json.loads(self.cam.get("motion_zones") or "[]")
        except (ValueError, TypeError):
            return None
        if not isinstance(zones, list) or not zones:
            return None
        h, w = shape[:2]
        mask = np.zeros((h, w), dtype=bool)
        used = False
        for z in zones:
            try:
                x0 = max(int(float(z.get("x", 0)) * w), 0)
                y0 = max(int(float(z.get("y", 0)) * h), 0)
                x1 = min(int(float(z.get("x", 0)) * w) + max(int(float(z.get("w", 0)) * w), 1), w)
                y1 = min(int(float(z.get("y", 0)) * h) + max(int(float(z.get("h", 0)) * h), 1), h)
                mask[y0:y1, x0:x1] = True
                used = True
            except (TypeError, ValueError):
                continue
        return mask if used else None

    def _alerts_config(self) -> dict:
        s = self.db.get_settings()
        return {
            "webhook_url": s.get("webhook_url", ""),
            "telegram_token": s.get("telegram_token", ""),
            "telegram_chat_id": s.get("telegram_chat_id", ""),
        }

    def run(self) -> None:
        cam_id = self.cam["id"]
        frame_path = self.cfg.cam_frames_dir(cam_id) / "latest.jpg"
        events_dir = self.cfg.cam_events_dir(cam_id)
        events_dir.mkdir(parents=True, exist_ok=True)

        prev: np.ndarray | None = None
        last_mtime = 0.0
        last_event = 0.0

        while not self.stop_flag.is_set():
            time.sleep(0.5)
            try:
                # ---- interruptor individual da câmera (v1.1) ----
                if not int(self.cam.get("motion_enabled", 1)):
                    prev = None
                    time.sleep(1.5)
                    continue

                if not frame_path.exists():
                    prev = None
                    continue
                mtime = frame_path.stat().st_mtime
                if mtime == last_mtime:
                    continue
                last_mtime = mtime

                # ---- agenda (v1.1) ----
                start = _parse_hhmm(self.cam.get("motion_start", ""))
                end = _parse_hhmm(self.cam.get("motion_end", ""))
                if start is not None or end is not None:
                    now_dt = datetime.now()
                    hour = now_dt.hour + now_dt.minute / 60.0
                    if not _in_schedule(hour, start, end):
                        prev = None
                        continue

                img = cv2.imread(str(frame_path))
                if img is None:
                    continue
                small = cv2.resize(img, (320, 180))
                gray = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY),
                                        (21, 21), 0)
                if prev is None:
                    prev = gray
                    continue

                sensitivity, cooldown = self._settings()
                diff = cv2.absdiff(prev, gray)
                _, thr = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)

                # ---- zonas de exclusão (v1.1) ----
                mask = self._zones_mask(thr.shape)
                total = thr.size
                if mask is not None:
                    thr = thr.copy()
                    thr[mask] = 0
                    total = int(thr.size - np.count_nonzero(mask))

                changed = float(np.count_nonzero(thr)) / max(total, 1)
                prev = gray

                now = time.time()
                if changed >= sensitivity and now - last_event >= cooldown:
                    last_event = now
                    snap_name = f"{int(now * 1000)}.jpg"
                    snap_path = events_dir / snap_name
                    try:
                        shutil.copyfile(frame_path, snap_path)
                    except OSError:
                        snap_name = ""
                    message = (f"Movimento detectado "
                               f"({changed * 100:.1f}% do quadro)")
                    self.db.insert_event(cam_id, "motion", message,
                                         snapshot=snap_name, score=changed)
                    self.hub.broadcast_threadsafe({
                        "type": "event",
                        "event": {
                            "camera_id": cam_id,
                            "camera_name": self.cam["name"],
                            "type": "motion",
                            "message": message,
                            "score": round(changed, 4),
                            "ts": now,
                        },
                    })
                    # ---- alertas externos (v1.1) ----
                    alerts = self._alerts_config()
                    if alerts["telegram_token"] and alerts["telegram_chat_id"]:
                        self.hub.send_telegram(
                            alerts["telegram_token"], alerts["telegram_chat_id"],
                            f"🟠 OrangeView - {self.cam['name']}\n{message}",
                            photo_path=(str(snap_path) if snap_name else None),
                        )
                    if alerts["webhook_url"]:
                        self.hub.send_webhook(alerts["webhook_url"], {
                            "sistema": "OrangeView",
                            "evento": "movimento",
                            "camera": self.cam["name"],
                            "mensagem": message,
                            "timestamp": now,
                        })
            except Exception:
                continue

    def start(self) -> None:
        self.thread = threading.Thread(target=self.run,
                                       name=f"motion-{self.cam['id']}",
                                       daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_flag.set()
        if self.thread:
            self.thread.join(timeout=3)


class MotionManager:
    def __init__(self, cfg, db, hub):
        self.cfg = cfg
        self.db = db
        self.hub = hub
        self.workers: dict[int, MotionWorker] = {}

    def start_camera(self, cam: dict) -> None:
        self.stop_camera(cam["id"])
        worker = MotionWorker(cam, self.cfg, self.db, self.hub)
        self.workers[cam["id"]] = worker
        worker.start()

    def stop_camera(self, cam_id: int) -> None:
        worker = self.workers.pop(cam_id, None)
        if worker:
            worker.stop()

    def sync_camera(self, cam: dict) -> None:
        self.start_camera(cam)

    def remove_camera(self, cam_id: int) -> None:
        self.stop_camera(cam_id)

    def start_all(self) -> None:
        for cam in self.db.list_cameras():
            self.start_camera(cam)

    def stop_all(self) -> None:
        for cam_id in list(self.workers):
            self.stop_camera(cam_id)
