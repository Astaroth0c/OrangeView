"""Configuração central do OrangeView."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Config:
    """Configuração do servidor (linha de comando + variáveis de ambiente)."""

    host: str = "0.0.0.0"
    port: int = 8000
    data_dir: Path = field(default_factory=lambda: Path("data"))
    demo: bool = False
    token: str | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "orangeview.db"

    @property
    def hls_dir(self) -> Path:
        return self.data_dir / "hls"

    @property
    def frames_dir(self) -> Path:
        return self.data_dir / "frames"

    @property
    def events_dir(self) -> Path:
        return self.data_dir / "events"

    @property
    def recordings_dir(self) -> Path:
        return self.data_dir / "recordings"

    @property
    def web_dir(self) -> Path:
        """Localiza os arquivos web tanto no código-fonte quanto no executável PyInstaller."""
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            return Path(sys._MEIPASS) / "web"
        return Path(__file__).resolve().parent.parent / "web"

    def cam_hls_dir(self, cam_id: int) -> Path:
        return self.hls_dir / str(cam_id)

    def cam_frames_dir(self, cam_id: int) -> Path:
        return self.frames_dir / str(cam_id)

    def cam_events_dir(self, cam_id: int) -> Path:
        return self.events_dir / str(cam_id)

    def cam_record_dir(self, cam_id: int) -> Path:
        return self.recordings_dir / str(cam_id)

    def ensure_dirs(self) -> None:
        for directory in (self.data_dir, self.hls_dir, self.frames_dir,
                          self.events_dir, self.recordings_dir):
            directory.mkdir(parents=True, exist_ok=True)

    @classmethod
    def from_args(cls, args) -> "Config":
        data_dir = Path(args.data_dir or os.environ.get("ORANGEVIEW_DATA", "data"))
        return cls(
            host=args.host or os.environ.get("ORANGEVIEW_HOST", "0.0.0.0"),
            port=args.port or int(os.environ.get("ORANGEVIEW_PORT", "8000")),
            data_dir=data_dir,
            demo=bool(args.demo),
            token=args.token or os.environ.get("ORANGEVIEW_TOKEN") or None,
        )
