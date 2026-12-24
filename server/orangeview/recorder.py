"""Gravação contínua em segmentos MP4 + limpeza por retenção.

Cada câmera com ``record`` ativado tem um ``RecordWorker``. O primeiro
processo usa cópia direta do vídeo (menor CPU); se falhar rapidamente
(streams não H.264, por exemplo), reinicia transcodificando.
"""
from __future__ import annotations

import subprocess
import threading
import time
from pathlib import Path

from . import avsource


class RecordWorker:
    def __init__(self, cam: dict, cfg, hub):
        self.cam = dict(cam)
        self.cfg = cfg
        self.hub = hub
        self.transcode = False
        self.proc: subprocess.Popen | None = None
        self.stop_flag = threading.Event()
        self.thread: threading.Thread | None = None

    def run(self) -> None:
        backoff = 3.0
        while not self.stop_flag.is_set():
            started = time.time()
            try:
                args = avsource.build_record_args(self.cam, self.cfg,
                                                  self.transcode)
                self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL,
                                             stderr=subprocess.DEVNULL)
            except FileNotFoundError:
                return
            while self.proc.poll() is None and not self.stop_flag.is_set():
                time.sleep(1.0)
            if self.stop_flag.is_set():
                if self.proc.poll() is None:
                    self.proc.terminate()
                return
            elapsed = time.time() - started
            if not self.transcode and elapsed < 30:
                # cópia direta não funcionou -> transcodifica
                self.transcode = True
            time.sleep(backoff)

    def start(self) -> None:
        self.thread = threading.Thread(target=self.run,
                                       name=f"record-{self.cam['id']}",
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
            self.thread.join(timeout=6)


class RecordingManager:
    def __init__(self, cfg, db, hub):
        self.cfg = cfg
        self.db = db
        self.hub = hub
        self.workers: dict[int, RecordWorker] = {}

    # ------------------------------------------------------------------ #
    def sync_camera(self, cam: dict) -> None:
        cam_id = cam["id"]
        should = bool(cam.get("record")) and bool(cam.get("enabled"))
        worker = self.workers.get(cam_id)
        if should and worker is None:
            worker = RecordWorker(cam, self.cfg, self.hub)
            self.workers[cam_id] = worker
            worker.start()
        elif not should and worker:
            worker.stop()
            self.workers.pop(cam_id, None)
        elif should and worker:
            worker.cam = dict(cam)

    def start_all(self) -> None:
        for cam in self.db.list_cameras():
            self.sync_camera(cam)

    def stop_all(self) -> None:
        for worker in self.workers.values():
            worker.stop()
        self.workers.clear()

    def remove_camera(self, cam_id: int) -> None:
        worker = self.workers.pop(cam_id, None)
        if worker:
            worker.stop()

    # ------------------------------------------------------------------ #
    def scan(self) -> list[dict]:
        """Lista todos os segmentos gravados, do mais recente ao mais antigo."""
        out: list[dict] = []
        root = self.cfg.recordings_dir
        if not root.exists():
            return out
        for mp4 in sorted(root.rglob("rec_*.mp4")):
            try:
                stat = mp4.stat()
                cam_id = int(mp4.parent.name)  # data/recordings/<cam_id>/rec_*.mp4
            except (OSError, ValueError):
                continue
            rel = mp4.relative_to(root).as_posix()
            out.append({
                "camera_id": cam_id,
                "path": rel,
                "url": f"/media/recordings/{rel}",
                "size": stat.st_size,
                "ts": stat.st_mtime,
            })
        out.sort(key=lambda r: r["ts"], reverse=True)
        return out

    def delete(self, rel_path: str) -> bool:
        """Apaga um segmento (caminho relativo validado contra traversal)."""
        target = (self.cfg.recordings_dir / rel_path).resolve()
        root = self.cfg.recordings_dir.resolve()
        if not target.is_relative_to(root) or not target.exists():
            return False
        target.unlink()
        return True

    def prune(self, days: int) -> int:
        """Remove gravações mais antigas que ``days`` dias. Devolve MB liberados."""
        cutoff = time.time() - max(int(days), 1) * 86400
        freed = 0
        for rec in self.scan():
            if rec["ts"] < cutoff:
                if self.delete(rec["path"]):
                    freed += rec["size"] / (1024 * 1024)
        return int(freed)
