"""Controle PTZ via ONVIF (SOAP puro, sem dependências extras) e via HTTP.

Implementa o perfil PTZ do padrão ONVIF usando requisições SOAP com
WS-Security (UsernameToken com PasswordDigest), que é o que as câmeras
Yoosee/YCC365 com 'ONVIF' habilitado e a maioria das câmeras IP usam.

Para firmwares exóticos sem ONVIF, há o modo ``http``: um template de URL
configurável por câmera, ex. ``http://{ip}/cgi-bin/ptz?cmd={action}``.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import time
from datetime import datetime, timezone

import requests

SOAP_ENVELOPE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
    'xmlns:t="http://www.onvif.org/ver10/schema">'
    "{header}"
    "<s:Body>{body}</s:Body></s:Envelope>"
)

WSS_NS = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
WSP_NS = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"

# velocidades ONVIF (faixa normalizada -1..1)
ACTIONS = {
    "up":       (0.0,  0.6),
    "down":     (0.0, -0.6),
    "left":     (-0.6, 0.0),
    "right":    (0.6,  0.0),
    "zoom_in":  (None, None, 0.4),
    "zoom_out": (None, None, -0.4),
}


def _wsse_header(username: str, password: str) -> str:
    """Header WS-Security UsernameToken + PasswordDigest (padrão ONVIF)."""
    if not username:
        return ""
    nonce = os.urandom(16)
    created = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    digest = base64.b64encode(
        hashlib.sha1(base64.b64encode(nonce) + created.encode() + password.encode()).digest()
    ).decode()
    nonce_b64 = base64.b64encode(nonce).decode()
    return (
        f'<s:Header><Security s:mustUnderstand="1" xmlns="{WSS_NS}">'
        f"<UsernameToken><Username>{username}</Username>"
        f'<Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest">{digest}</Password>'
        f'<Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary">{nonce_b64}</Nonce>'
        f'<Created xmlns="{WSP_NS}">{created}</Created>'
        f"</UsernameToken></Security></s:Header>"
    )


def _service_url(ip: str, port: int | None) -> str:
    return f"http://{ip}:{port or 8899}/onvif/device_service"


def soap_call(ip: str, port: int | None, body: str, username: str = "",
              password: str = "", timeout: float = 6.0) -> str:
    """Envia uma requisição SOAP ONVIF e devolve a resposta (XML em texto)."""
    envelope = SOAP_ENVELOPE.format(header=_wsse_header(username, password),
                                    body=body)
    resp = requests.post(
        _service_url(ip, port),
        data=envelope.encode("utf-8"),
        headers={"Content-Type": "application/soap+xml; charset=utf-8"},
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.text


def onvif_ping(ip: str, port: int | None, username: str = "",
               password: str = "") -> bool:
    """Verifica se existe um serviço ONVIF respondendo em ip:porta."""
    try:
        soap_call(
            ip, port,
            '<tds:GetSystemDateAndTime '
            'xmlns:tds="http://www.onvif.org/ver10/device/wsdl"/>',
            username, password, timeout=4.0,
        )
        return True
    except Exception:
        return False


def onvif_device_info(ip: str, port: int | None, username: str,
                      password: str) -> dict:
    """GetDeviceInformation - fabricante/modelo/serial (usado na descoberta)."""
    try:
        text = soap_call(
            ip, port,
            '<tds:GetDeviceInformation '
            'xmlns:tds="http://www.onvif.org/ver10/device/wsdl"/>',
            username, password,
        )
    except Exception:
        return {}
    def grab(tag):
        m = re.search(rf"<(?:\w+:)?{tag}>([^<]+)<", text)
        return m.group(1) if m else ""
    return {
        "manufacturer": grab("Manufacturer"),
        "model": grab("Model"),
        "firmware": grab("FirmwareVersion"),
        "serial": grab("SerialNumber"),
    }


def get_profile_token(ip: str, port: int | None, username: str,
                      password: str) -> str:
    """Obtém o ProfileToken do primeiro perfil de mídia ONVIF."""
    text = soap_call(
        ip, port,
        '<trt:GetProfiles xmlns:trt="http://www.onvif.org/ver10/media/wsdl"/>',
        username, password,
    )
    m = re.search(r'<(?:\w+:)?Profile[^>]*token="([^"]+)"', text)
    if not m:
        raise RuntimeError("nenhum perfil ONVIF encontrado")
    return m.group(1)


def _velocity_xml(action: str, speed: float) -> str:
    if action == "home":
        return ""
    if action in ("zoom_in", "zoom_out"):
        z = ACTIONS[action][2] * speed / 0.5
        return (f'<ptz:Velocity><t:PanTilt x="0.0" y="0.0"/>'
                f'<t:Zoom x="{z:.2f}"/></ptz:Velocity>')
    pan, tilt = ACTIONS[action][0] * speed / 0.5, ACTIONS[action][1] * speed / 0.5
    return (f'<ptz:Velocity><t:PanTilt x="{pan:.2f}" y="{tilt:.2f}"/>'
            f'<t:Zoom x="0.0"/></ptz:Velocity>')


def onvif_action(cam: dict, action: str, speed: float, duration: float) -> None:
    """Executa um movimento PTZ ONVIF (move, espera e para)."""
    ip, port = cam.get("ip"), cam.get("onvif_port")
    user, pwd = cam.get("username", ""), cam.get("password", "")
    token = get_profile_token(ip, port, user, pwd)
    ptz_ns = 'xmlns:ptz="http://www.onvif.org/ver20/ptz/wsdl"'

    if action == "home":
        body = (f'<ptz:GotoHomePosition {ptz_ns}>'
                f"<ptz:ProfileToken>{token}</ptz:ProfileToken>"
                f"</ptz:GotoHomePosition>")
        soap_call(ip, port, body, user, pwd)
        return
    if action == "stop":
        body = (f'<ptz:Stop {ptz_ns}>'
                f"<ptz:ProfileToken>{token}</ptz:ProfileToken>"
                f"<ptz:PanTilt>true</ptz:PanTilt><ptz:Zoom>true</ptz:Zoom>"
                f"</ptz:Stop>")
        soap_call(ip, port, body, user, pwd)
        return

    body = (f'<ptz:ContinuousMove {ptz_ns}>'
            f"<ptz:ProfileToken>{token}</ptz:ProfileToken>"
            f"{_velocity_xml(action, speed)}</ptz:ContinuousMove>")
    soap_call(ip, port, body, user, pwd)
    time.sleep(min(max(duration, 0.1), 3.0))
    body_stop = (f'<ptz:Stop {ptz_ns}>'
                 f"<ptz:ProfileToken>{token}</ptz:ProfileToken>"
                 f"<ptz:PanTilt>true</ptz:PanTilt><ptz:Zoom>true</ptz:Zoom>"
                 f"</ptz:Stop>")
    soap_call(ip, port, body_stop, user, pwd)


def onvif_preset(cam: dict, number: int, mode: str = "goto") -> None:
    """v1.1 - presets ONVIF: salva (SetPreset) ou vai até (GotoPreset).

    ``number`` é o índice do preset (1-9). No modo ``http`` usa o template
    com o placeholder ``{preset}`` se existir.
    """
    if cam.get("ptz_mode") == "http":
        template = cam.get("ptz_url_template", "")
        if "{preset}" not in template:
            raise RuntimeError("preset PTZ não suportado: o template HTTP "
                               "desta câmera não tem {preset}")
        url = (template.replace("{ip}", cam.get("ip") or "")
               .replace("{user}", cam.get("username", ""))
               .replace("{pass}", cam.get("password", ""))
               .replace("{action}", "preset")
               .replace("{preset}", str(number)))
        requests.get(url, timeout=5)
        return

    ip, port = cam.get("ip"), cam.get("onvif_port")
    user, pwd = cam.get("username", ""), cam.get("password", "")
    token = get_profile_token(ip, port, user, pwd)
    ptz_ns = 'xmlns:ptz="http://www.onvif.org/ver20/ptz/wsdl"'
    if mode == "set":
        body = (f'<ptz:SetPreset {ptz_ns}>'
                f"<ptz:ProfileToken>{token}</ptz:ProfileToken>"
                f"<ptz:PresetName>OrangeView P{number}</ptz:PresetName>"
                f"<ptz:PresetToken>{number}</ptz:PresetToken>"
                f"</ptz:SetPreset>")
    else:
        body = (f'<ptz:GotoPreset {ptz_ns}>'
                f"<ptz:ProfileToken>{token}</ptz:ProfileToken>"
                f"<ptz:PresetToken>{number}</ptz:PresetToken>"
                f"</ptz:GotoPreset>")
    soap_call(ip, port, body, user, pwd)


def http_action(cam: dict, action: str) -> None:
    """PTZ via template de URL HTTP definido pelo usuário na câmera."""
    template = cam.get("ptz_url_template", "")
    if not template:
        raise RuntimeError("câmera sem template PTZ HTTP configurado")
    url = (template.replace("{ip}", cam.get("ip") or "")
           .replace("{user}", cam.get("username", ""))
           .replace("{pass}", cam.get("password", ""))
           .replace("{action}", action))
    requests.get(url, timeout=5)


def ptz_action(cam: dict, action: str, speed: float = 0.5,
               duration: float = 0.6) -> None:
    """Ponto de entrada único de PTZ usado pela API."""
    if cam.get("ptz_mode") == "http":
        http_action(cam, action)
        return
    onvif_action(cam, action, speed, duration)
