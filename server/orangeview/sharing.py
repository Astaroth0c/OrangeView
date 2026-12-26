"""Leitura segura de convites de compartilhamento Yoosee/YCC365."""
from __future__ import annotations

import hashlib
import time
from urllib.parse import parse_qs, urlparse


def inspect_invite(raw: str) -> dict:
    value = (raw or "").strip()
    if not value or len(value) > 4096:
        return {"recognized": False, "message": "Informe um link de compartilhamento válido."}
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    params = {k.lower(): v[0] for k, v in parse_qs(parsed.query).items() if v}
    is_yoosee = host == "share.yoosee.com" and parsed.path.lower().endswith("/share/index.html")
    is_ycc365 = ("ycc365" in host or "closeli" in host or
                 any(k in params for k in ("deviceid", "invitecode", "sharecode")))
    if not (is_yoosee or is_ycc365):
        return {"recognized": False, "message": "Link não reconhecido como convite Yoosee/YCC365."}
    brand = "yoosee" if is_yoosee else "ycc365"
    expiry_raw = params.get("expiretime") or params.get("expires") or ""
    try:
        expires_at = float(expiry_raw)
        if expires_at > 10_000_000_000:
            expires_at /= 1000
    except (TypeError, ValueError):
        expires_at = None
    invite_code = params.get("invitecode") or params.get("sharecode") or ""
    expired = bool(expires_at and expires_at <= time.time())
    return {
        "recognized": True,
        "brand": brand,
        "device_id": params.get("deviceid") or params.get("did") or params.get("uid") or "",
        "sharer_name": params.get("sharername") or params.get("sharer") or "",
        "permission": params.get("permission") or "",
        "app_version": params.get("appversion") or "",
        "expires_at": expires_at,
        "expired": expired,
        "invite_hash": hashlib.sha256(invite_code.encode("utf-8")).hexdigest() if invite_code else hashlib.sha256(value.encode("utf-8")).hexdigest(),
        "p2p_available": False,
        "connection_mode": "local_rtsp_onvif_or_vendor_sdk",
        "message": ("Convite reconhecido, mas expirado." if expired else
                    "Convite reconhecido e registrado. O acesso P2P direto depende do SDK/API oficial e autorização do fabricante; o OrangeView pode tentar acesso local RTSP/ONVIF sem o aplicativo quando o modelo oferecer esses serviços."),
    }
