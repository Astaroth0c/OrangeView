"""Esquemas Pydantic da API do OrangeView."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class CameraIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    source_url: str = ""                    # rtsp://... ou demo://N (câmeras virtuais)
    brand: Literal["yoosee", "onvif", "generic"] = "generic"
    ip: str = ""
    rtsp_port: Optional[int] = None
    onvif_port: Optional[int] = None
    username: str = ""
    password: str = ""
    location: str = ""
    enabled: bool = True
    audio: bool = False
    ptz: bool = False
    ptz_mode: Literal["onvif", "http"] = "onvif"
    ptz_url_template: str = ""              # ex.: http://{ip}/cgi-bin/ptz?cmd={action}
    record: bool = False
    # v1.1 - detecção de movimento por câmera
    motion_enabled: bool = True
    motion_start: str = ""                  # "22:00" (vazio = sempre ativa)
    motion_end: str = ""                    # "06:00"
    motion_zones: list[dict] = []           # retângulos ignorados: [{x,y,w,h}]


class ProbeRequest(BaseModel):
    ip: str = Field(min_length=1)
    username: str = "admin"
    password: str = ""
    brand: Literal["yoosee", "onvif", "generic"] = "yoosee"


class ProbeAttempt(BaseModel):
    url: str
    ok: bool
    error: str = ""


class ProbeResult(BaseModel):
    ok: bool
    source_url: str = ""
    rtsp_port: Optional[int] = None
    onvif_port: Optional[int] = None
    video: Optional[dict] = None
    audio: bool = False
    attempts: list[ProbeAttempt] = []
    note: str = ""


class DiscoveredDevice(BaseModel):
    ip: str
    xaddr: str
    brand_guess: str = ""
    ports: list[int] = []


class DiscoverResult(BaseModel):
    ok: bool
    devices: list[DiscoveredDevice] = []
    message: str = ""


class PTZRequest(BaseModel):
    action: Literal["up", "down", "left", "right",
                    "zoom_in", "zoom_out", "stop", "home"]
    speed: float = Field(default=0.5, ge=0.1, le=1.0)
    duration: float = Field(default=0.6, ge=0.1, le=3.0)


class PTZPresetRequest(BaseModel):
    """v1.1 - presets ONVIF (salvar posição atual ou ir até uma salva)."""
    number: int = Field(ge=1, le=9)
    action: Literal["set", "goto"] = "goto"


class SettingsIn(BaseModel):
    motion_sensitivity: Optional[float] = None
    motion_cooldown: Optional[float] = None
    retention_days: Optional[int] = None
    webhook_url: Optional[str] = None
    telegram_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None


class DemoSeedRequest(BaseModel):
    reset: bool = False


class ConfigImportRequest(BaseModel):
    """v1.1 - restauração de backup gerado por GET /api/config/export."""
    cameras: list[dict] = []
    settings: dict = {}
    replace: bool = False


class ShareInviteIn(BaseModel):
    url: str = Field(min_length=12, max_length=4096)


class ShareAutoAddIn(ShareInviteIn):
    """Convite Yoosee/YCC365 com credenciais locais opcionais para RTSP."""
    username: str = Field(default="admin", max_length=80)
    password: str = Field(default="", max_length=256)
    selected_ip: str = Field(default="", max_length=64)
