"""Gestor de transmissão: um processo ffmpeg por câmera (HLS + quadros).

Cada câmera habilitada tem um ``StreamWorker`` (thread) que mantém o ffmpeg
rodando, reinicia com retardo exponencial em caso de queda e publica eventos
de status (online/offline) para o hub de alertas.
"""
from __future__ import annotations

import subprocess
import threading
import time

from . import avsource


class StreamWorker:
    def __init__(self, cam: dict, cfg, on_status, hub):
        self.cam = dict(cam)
        self.cfg = cfg
        self.on_status = on_status
        self.hub = hub
        self.status = "offline"
        self.message = ""
        self.proc: subprocess.Popen | None = None
        self.stop_flag = threading.Event()
        self.thread: threading.Thread | None = None

    # ------------------------------------------------------------------ #
    def _set_status(self, status: str, message: str = "") -> None:
        changed = status != self.status
        self.status = status
        self.message = message
        if changed:
            ev_type = "online" if status == "online" else "offline"
            self.on_status(self.cam["id"], ev_type, self.cam["name"])
            self.hub.broadcast_threadsafe({
                "type": "camera_status",
                "camera_id": self.cam["id"],
                "camera_name": self.cam["name"],
                "status": status,
                "message": message,
            })

    def _drain_stderr(self, proc: subprocess.Popen) -> None:
        try:
            for _raw in iter(proc.stderr.readline, b""):
                line = _raw.decode(errors="replace").strip()
                if line:
                    self.message = line[-200:]
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    def run(self) -> None:
        backoff = 2.0
        while not self.stop_flag.is_set():
            self._set_status("starting")
            try:
                frame_path = self.cfg.cam_frames_dir(self.cam["id"]) / "latest.jpg"
                # Remove o quadro anterior antes de iniciar o FFmpeg.
                try:
                    frame_path.unlink(missing_ok=True)
                except OSError:
                    pass
                args = avsource.build_stream_args(self.cam, self.cfg)
                self.proc = subprocess.Popen(
                    args, stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE)
            except FileNotFoundError:
                self._set_status("error", "ffmpeg não encontrado no servidor")
                return
            except Exception as exc:
                self._set_status("error", f"falha ao iniciar ffmpeg: {exc}")
                return

            watcher = threading.Thread(target=self._drain_stderr,
                                       args=(self.proc,), daemon=True)
            watcher.start()

            started = time.time()
            first_frame_deadline = started + 15.0
            first_frame_timeout = False
            while (self.proc.poll() is None
                   and not self.stop_flag.is_set()):
                if self.status != "online":
                    try:
                        fresh_frame = (frame_path.is_file()
                                       and frame_path.stat().st_size > 0
                                       and frame_path.stat().st_mtime >= started)
                    except OSError:
                        fresh_frame = False
                    if fresh_frame:
                        self._set_status("online", "recebendo vídeo")
                    elif time.time() >= first_frame_deadline:
                        first_frame_timeout = True
                        self._set_status(
                            "error",
                            "FFmpeg iniciou, mas não recebeu quadros de vídeo em 15 segundos",
                        )
                        self.proc.terminate()
                        break
                time.sleep(0.4)

            if self.stop_flag.is_set():
                if self.proc.poll() is None:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                self._set_status("offline")
                return

            if self.proc.poll() is None:
                try:
                    self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            rc = self.proc.wait()
            if not first_frame_timeout:
                self._set_status("error", f"ffmpeg saiu (código {rc}) {self.message}")
            backoff = min(backoff * 1.6, 15.0)
            # espera entre tentativas, reagindo a stop imediato
            waited = 0.0
            while waited < backoff and not self.stop_flag.is_set():
                time.sleep(0.5)
                waited += 0.5

    def start(self) -> None:
        self.thread = threading.Thread(target=self.run,
                                       name=f"stream-{self.cam['id']}",
                                       daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_flag.set()
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except Exception:
                pass
        if self.thread:
            self.thread.join(timeout=8)

    def update(self, cam: dict) -> None:
        """Atualiza parâmetros; reinicia o ffmpeg se a fonte mudou."""
        restart = (cam["source_url"] != self.cam.get("source_url")
                   or cam.get("rtsp_transport", "tcp") != self.cam.get("rtsp_transport", "tcp")
                   or bool(cam.get("audio")) != bool(self.cam.get("audio"))
                   or bool(cam.get("enabled")) != bool(self.cam.get("enabled")))
        self.cam = dict(cam)
        if restart and cam.get("enabled"):
            self.stop_flag.clear()
            self.stop()
            self.stop_flag.clear()
            self.start()


class StreamManager:
    def __init__(self, cfg, db, hub):
        self.cfg = cfg
        self.db = db
        self.hub = hub
        self.workers: dict[int, StreamWorker] = {}

    def _on_status(self, cam_id: int, ev_type: str, name: str) -> None:
        message = {
            "online": f"{name} conectada",
            "offline": f"{name} desconectada",
        }.get(ev_type, f"status de {name} alterado")
        self.db.insert_event(cam_id, ev_type, message)
        self.hub.broadcast_threadsafe({
            "type": "event",
            "event": {"camera_id": cam_id, "camera_name": name,
                      "type": ev_type, "message": message},
        })

    # ------------------------------------------------------------------ #
    def start_camera(self, cam: dict) -> None:
        cam_id = cam["id"]
        self.stop_camera(cam_id)
        if not cam.get("enabled"):
            return
        worker = StreamWorker(cam, self.cfg, self._on_status, self.hub)
        self.workers[cam_id] = worker
        worker.start()

    def stop_camera(self, cam_id: int) -> None:
        worker = self.workers.pop(cam_id, None)
        if worker:
            worker.stop()

    def sync_camera(self, cam: dict) -> None:
        worker = self.workers.get(cam["id"])
        if worker is None:
            if cam.get("enabled"):
                self.start_camera(cam)
        else:
            worker.update(cam)

    def remove_camera(self, cam_id: int) -> None:
        self.stop_camera(cam_id)

    def status(self, cam_id: int) -> str:
        worker = self.workers.get(cam_id)
        return worker.status if worker else "offline"

    def start_all(self) -> None:
        for cam in self.db.list_cameras():
            self.start_camera(cam)

    def stop_all(self) -> None:
        for cam_id in list(self.workers):
            self.stop_camera(cam_id)
