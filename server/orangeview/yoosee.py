"""Adaptador de câmeras Yoosee / YCC365 e genéricas ONVIF.

As câmeras vendidas como "Yoosee" (marca do app da Gwell) - YCC365 Plus,
YCC365 Pro, câmeras "Smart Net Camera", Qilu, SDETER e similares - expõem,
na rede local, portas padronizadas:

  * RTSP  na porta 8554 (ou 554)  - caminhos ``live1.264`` (principal) e
    ``live2.264`` (substream);
  * ONVIF na porta 8899 (ou 8000) - serviço em ``/onvif/device_service``.

Este módulo testa automaticamente as combinações mais comuns e descobre a
URL que funciona. O acesso via nuvem P2P oficial do app Yoosee é um protocolo
proprietário não documentado (exige AppID/secret fornecidos pela Gwell); a
implementação local RTSP/ONVIF cobre as mesmas câmeras sem depender da nuvem.
"""
from __future__ import annotations

from . import avsource, ptz
from urllib.parse import quote

# Caminhos RTSP mais comuns em firmwares Yoosee/YCC365 e ONVIF genérico
RTSP_PATHS = ["live1.264", "live2.264", "stream1", "11", "1", "h264stream",
              "live/ch00_0", "cam/realmonitor?channel=1&subtype=0"]
RTSP_PORTS = [8554, 554]
ONVIF_PORTS = [8899, 8000, 80, 7575]

P2P_NOTE = (
    "Acesso pela nuvem P2P oficial do app Yoosee: protocolo proprietário da "
    "Gwell, não documentado publicamente, exige credenciais de desenvolvedor "
    "(AppID/secret). O OrangeView tenta o acesso local RTSP/ONVIF quando "
    "o firmware oferece esses protocolos; habilite 'ONVIF' nas configurações "
    "de rede, se essa opção existir, e use a detecção automática."
)


def candidate_urls(ip: str, username: str, password: str):
    """Gera as URLs RTSP candidatas, da mais provável para a menos provável."""
    cred = ""
    if username or password:
        # RTSP user-info must be percent-encoded; raw @, :, / and # break URLs.
        safe_user = quote(username or "", safe="")
        safe_password = quote(password or "", safe="")
        cred = f"{safe_user}:{safe_password}@"
    for port in RTSP_PORTS:
        for path in RTSP_PATHS:
            yield f"rtsp://{cred}{ip}:{port}/{path}", port


def _rtsp_port_open(ip: str, port: int, timeout: float = 2.0) -> bool:
    """Teste TCP rápido para não insistir em câmeras inalcançáveis."""
    import socket
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def probe_camera(ip: str, username: str = "admin", password: str = "",
                 brand: str = "yoosee") -> dict:
    """Detecta automaticamente a URL RTSP e a porta ONVIF de uma câmera."""
    attempts: list[dict] = []
    onvif_port: int | None = None

    # pré-teste: se nenhuma porta RTSP aceita conexão, falha rápido
    ports_open = [p for p in RTSP_PORTS if _rtsp_port_open(ip, p)]
    if not ports_open:
        return {
            "ok": False,
            "source_url": "",
            "rtsp_port": None,
            "onvif_port": None,
            "video": None,
            "audio": False,
            "attempts": [],
            "note": (
                f"{ip} não respondeu nas portas RTSP {', '.join(map(str, RTSP_PORTS))}. "
                "Confira se a câmera está ligada, na mesma rede do servidor e se o "
                "firewall libera as portas. " + P2P_NOTE
            ),
        }
    ports = ports_open + [p for p in RTSP_PORTS if p not in ports_open]

    for url, port in candidate_urls(ip, username, password):
        if port not in ports:
            continue
        try:
            info = avsource.ffprobe_url(url, timeout=10)
        except Exception as exc:
            attempts.append({"url": _safe_url(url), "ok": False, "error": str(exc)[:140]})
            continue
        attempts.append({"url": _safe_url(url), "ok": True, "error": ""})
        onvif_port = _detect_onvif_port(ip, username, password)
        return {
            "ok": True,
            "source_url": url,
            "rtsp_port": port,
            "onvif_port": onvif_port,
            "video": info["video"],
            "audio": info["audio"],
            "attempts": attempts,
            "note": "",
        }

    onvif_port = _detect_onvif_port(ip, username, password)
    note = ""
    if brand == "yoosee":
        note = (
            "Nenhuma URL RTSP respondeu. Verifique: 1) câmera e servidor na "
            "mesma rede; 2) no app Yoosee, ative 'ONVIF/NVR' nas configurações "
            "de rede da câmera; 3) senha correta (algumas saem com usuário "
            "'admin' sem senha). " + P2P_NOTE
        )
    return {
        "ok": False,
        "source_url": "",
        "rtsp_port": None,
        "onvif_port": onvif_port,
        "video": None,
        "audio": False,
        "attempts": attempts,
        "note": note,
    }


def _detect_onvif_port(ip: str, username: str, password: str) -> int | None:
    for port in ONVIF_PORTS:
        if ptz.onvif_ping(ip, port, username, password):
            return port
    return None


def _safe_url(url: str) -> str:
    """Remove credenciais antes de devolver tentativas à interface."""
    from urllib.parse import urlsplit, urlunsplit
    parts = urlsplit(url)
    if "@" not in parts.netloc:
        return url
    host = parts.netloc.rsplit("@", 1)[-1]
    return urlunsplit((parts.scheme, "***:***@" + host, parts.path, parts.query, parts.fragment))
