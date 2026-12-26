"""API REST + WebSocket do OrangeView."""
from __future__ import annotations

import json
import platform
import shutil
import subprocess
import sys
import time

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse

from . import __version__, discovery, ptz, sharing, yoosee
from .models import (CameraIn, ConfigImportRequest, DemoSeedRequest,
                     DiscoverResult, PTZPresetRequest, PTZRequest, ProbeRequest,
                     SettingsIn, ShareInviteIn, ShareAutoAddIn)

router = APIRouter()


def _zones_parse(cam: dict) -> list[dict]:
    try:
        zones = json.loads(cam.get("motion_zones") or "[]")
        return zones if isinstance(zones, list) else []
    except (ValueError, TypeError):
        return []


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def _camera_out(app, cam: dict) -> dict:
    cam_id = cam["id"]
    worker = app.state.streams.workers.get(cam_id)
    return {
        **cam,
        "enabled": bool(cam["enabled"]),
        "audio": bool(cam["audio"]),
        "ptz": bool(cam["ptz"]),
        "record": bool(cam["record"]),
        "motion_enabled": bool(cam.get("motion_enabled", 1)),
        "motion_zones": _zones_parse(cam),
        "status": app.state.streams.status(cam_id),
        "message": (worker.message if worker else ""),
        "hls_url": f"/media/hls/{cam_id}/live.m3u8",
        "snapshot_url": f"/api/cameras/{cam_id}/snapshot.jpg",
    }


def _cam_for_save(data: dict) -> dict:
    """Prepara o dict do modelo para a camada de banco (JSON de zonas)."""
    out = dict(data)
    out["motion_zones_json"] = json.dumps(out.get("motion_zones") or [],
                                          ensure_ascii=False)
    return out


def _start_managers(app, cam: dict) -> None:
    if cam.get("enabled"):
        app.state.streams.start_camera(cam)
    else:
        app.state.streams.stop_camera(cam["id"])
    app.state.motion.sync_camera(cam)
    app.state.recorder.sync_camera(cam)


def _remove_media_dirs(app, cam_id: int) -> None:
    for d in (app.state.cfg.cam_hls_dir(cam_id),
              app.state.cfg.cam_frames_dir(cam_id),
              app.state.cfg.cam_events_dir(cam_id),
              app.state.cfg.cam_record_dir(cam_id)):
        shutil.rmtree(d, ignore_errors=True)


# --------------------------------------------------------------------------- #
# Saúde e estatísticas
# --------------------------------------------------------------------------- #
@router.get("/api/health")
def health(request: Request):
    cfg = request.app.state.cfg
    db = request.app.state.db
    cameras = db.list_cameras()
    online = sum(1 for c in cameras
                 if request.app.state.streams.status(c["id"]) == "online")
    return {
        "name": "OrangeView",
        "version": __version__,
        "demo": cfg.demo,
        "uptime": round(time.time() - request.app.state.started_at, 1),
        "cameras": len(cameras),
        "cameras_online": online,
        "ffmpeg": shutil.which("ffmpeg") or "",
    }


@router.get("/api/stats")
def stats(request: Request):
    db = request.app.state.db
    cameras = db.list_cameras()
    online = sum(1 for c in cameras
                 if request.app.state.streams.status(c["id"]) == "online")
    events24 = db.count_events_since(time.time() - 86400)
    recs = request.app.state.recorder.scan()
    total_size = sum(r["size"] for r in recs)
    return {
        "cameras": len(cameras),
        "online": online,
        "offline": max(len(cameras) - online, 0),
        "events_24h": events24,
        "recordings": len(recs),
        "recordings_mb": round(total_size / (1024 * 1024), 1),
        "uptime": round(time.time() - request.app.state.started_at, 1),
    }


# --------------------------------------------------------------------------- #
# Câmeras
# --------------------------------------------------------------------------- #
@router.get("/api/cameras")
def list_cameras(request: Request):
    return [_camera_out(request.app, c) for c in request.app.state.db.list_cameras()]


@router.post("/api/cameras")
def create_camera(request: Request, cam_in: CameraIn):
    if not cam_in.source_url and not cam_in.ip:
        raise HTTPException(422, "informe a URL RTSP ou o IP da câmera")
    db = request.app.state.db
    cam_id = db.insert_camera(_cam_for_save(cam_in.model_dump()))
    cam = db.get_camera(cam_id)
    _start_managers(request.app, cam)
    return _camera_out(request.app, cam)


@router.put("/api/cameras/{cam_id}")
def update_camera(request: Request, cam_id: int, cam_in: CameraIn):
    db = request.app.state.db
    existing = db.get_camera(cam_id)
    if not existing:
        raise HTTPException(404, "câmera não encontrada")
    data = cam_in.model_dump()
    if not data.get("password") and existing.get("password"):
        data["password"] = existing["password"]  # mantém senha anterior
    db.update_camera(cam_id, _cam_for_save(data))
    cam = db.get_camera(cam_id)
    _start_managers(request.app, cam)
    return _camera_out(request.app, cam)


@router.delete("/api/cameras/{cam_id}")
def delete_camera(request: Request, cam_id: int):
    app = request.app
    cam = app.state.db.get_camera(cam_id)
    if not cam:
        raise HTTPException(404, "câmera não encontrada")
    app.state.streams.remove_camera(cam_id)
    app.state.motion.remove_camera(cam_id)
    app.state.recorder.remove_camera(cam_id)
    app.state.db.delete_camera(cam_id)
    _remove_media_dirs(app, cam_id)
    return {"ok": True, "deleted": cam_id}


@router.post("/api/cameras/{cam_id}/start")
def start_camera_stream(request: Request, cam_id: int):
    cam = request.app.state.db.get_camera(cam_id)
    if not cam:
        raise HTTPException(404, "câmera não encontrada")
    request.app.state.streams.start_camera(cam)
    return {"ok": True, "status": request.app.state.streams.status(cam_id)}


@router.post("/api/cameras/{cam_id}/stop")
def stop_camera_stream(request: Request, cam_id: int):
    request.app.state.streams.stop_camera(cam_id)
    return {"ok": True, "status": "offline"}


@router.get("/api/cameras/{cam_id}/snapshot.jpg")
def snapshot(request: Request, cam_id: int):
    path = request.app.state.cfg.cam_frames_dir(cam_id) / "latest.jpg"
    # durante o reinício do ffmpeg o arquivo pode existir com 0 bytes
    for _ in range(8):
        if path.exists() and path.stat().st_size > 0:
            return FileResponse(path, media_type="image/jpeg",
                                headers={"Cache-Control": "no-store"})
        time.sleep(0.25)
    raise HTTPException(404, "nenhum quadro disponível (câmera offline?)")


@router.post("/api/cameras/{cam_id}/grab.jpg")
def grab_fresh_frame(request: Request, cam_id: int):
    """v1.1 - captura um quadro novo direto da fonte (RTSP/HTTP).

    Usa o ffmpeg em modo one-shot com timeout curto; se falhar (câmera
    lenta/offline) cai para o último quadro já processado.
    """
    app = request.app
    cam = app.state.db.get_camera(cam_id)
    if not cam:
        raise HTTPException(404, "câmera não encontrada")
    src = cam.get("source_url", "")
    out = app.state.cfg.cam_frames_dir(cam_id) / "grab.jpg"
    if shutil.which("ffmpeg") and src.startswith(("rtsp://", "http://", "https://")):
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error",
               "-rtsp_transport", "tcp", "-y",
               "-i", src, "-frames:v", "1", "-q:v", "3", str(out)]
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
        except (subprocess.TimeoutExpired, OSError):
            pass
    if not (out.exists() and out.stat().st_size > 0):
        latest = app.state.cfg.cam_frames_dir(cam_id) / "latest.jpg"
        for _ in range(8):
            if latest.exists() and latest.stat().st_size > 0:
                shutil.copyfile(latest, out)
                break
            time.sleep(0.25)
    if not (out.exists() and out.stat().st_size > 0):
        raise HTTPException(502, "não foi possível capturar um quadro agora")
    return FileResponse(out, media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})


@router.post("/api/cameras/{cam_id}/ptz")
def do_ptz(request: Request, cam_id: int, req: PTZRequest):
    cam = request.app.state.db.get_camera(cam_id)
    if not cam:
        raise HTTPException(404, "câmera não encontrada")
    if not cam.get("ptz"):
        raise HTTPException(400, "esta câmera não tem PTZ habilitado")
    try:
        # endpoint síncrono -> roda em threadpool, não bloqueia o event loop
        ptz.ptz_action(cam, req.action, req.speed, req.duration)
    except Exception as exc:
        raise HTTPException(502, f"PTZ falhou: {exc}") from exc
    return {"ok": True, "action": req.action}


@router.post("/api/cameras/{cam_id}/ptz/preset")
def do_ptz_preset(request: Request, cam_id: int, req: PTZPresetRequest):
    """v1.1 - salva (set) ou vai até (goto) um preset ONVIF 1-9."""
    cam = request.app.state.db.get_camera(cam_id)
    if not cam:
        raise HTTPException(404, "câmera não encontrada")
    if not cam.get("ptz"):
        raise HTTPException(400, "esta câmera não tem PTZ habilitado")
    try:
        ptz.onvif_preset(cam, req.number, req.action)
    except Exception as exc:
        raise HTTPException(502, f"preset PTZ falhou: {exc}") from exc
    return {"ok": True, "preset": req.number, "action": req.action}


# --------------------------------------------------------------------------- #
# Detecção e descoberta
# --------------------------------------------------------------------------- #
@router.post("/api/probe")
def probe_camera(request: Request, req: ProbeRequest):
    return yoosee.probe_camera(req.ip, req.username, req.password, req.brand)

@router.post("/api/shares/inspect")
def inspect_camera_share(req: ShareInviteIn):
    result = sharing.inspect_invite(req.url)
    if not result.get("recognized"):
        raise HTTPException(422, result.get("message", "convite não reconhecido"))
    return {k: v for k, v in result.items() if k != "invite_hash"}


@router.get("/api/shares")
def list_camera_shares(request: Request):
    return request.app.state.db.list_shares()


@router.post("/api/shares")
def save_camera_share(request: Request, req: ShareInviteIn):
    result = sharing.inspect_invite(req.url)
    if not result.get("recognized"):
        raise HTTPException(422, result.get("message", "convite não reconhecido"))
    share_id = request.app.state.db.insert_share(result)
    return next((s for s in request.app.state.db.list_shares() if s["id"] == share_id), {"id": share_id})


@router.post("/api/shares/auto-add")
def auto_add_camera_from_share(request: Request, req: ShareAutoAddIn):
    """Resolve um convite e tenta cadastrar a câmera via RTSP na LAN."""
    result = sharing.inspect_invite(req.url)
    if not result.get("recognized"):
        raise HTTPException(422, result.get("message", "convite não reconhecido"))
    if result.get("expired"):
        raise HTTPException(410, "Este convite já expirou. Gere um novo compartilhamento no Yoosee.")

    app = request.app
    db = app.state.db
    if not any(s.get("invite_hash") == result["invite_hash"] for s in db.list_shares()):
        db.insert_share(result)

    devices = discovery.network_discover(timeout=2.5)
    # Só tenta endereços com porta RTSP detectada. Uma assinatura de marca
    # sozinha não comprova que o dispositivo oferece vídeo local.
    candidates = [d for d in devices
                  if set(d.get("ports", [])) & {554, 8554}]
    if req.selected_ip:
        candidates = [d for d in candidates if d.get("ip") == req.selected_ip]
        if not candidates:
            raise HTTPException(422, "O IP selecionado não foi encontrado com RTSP acessível. Faça uma nova busca na rede.")

    if not candidates:
        return {
            "ok": False, "needs_password": False, "needs_selection": False,
            "candidates": [],
            "message": (
                "Convite salvo, mas nenhuma câmera com porta RTSP acessível foi encontrada. "
                "Confirme se computador e câmera estão na mesma rede, sem isolamento de clientes, "
                "e se RTSP/ONVIF está habilitado no equipamento."
            ),
        }

    candidates = candidates[:8]
    existing_cameras = {cam.get("ip"): cam for cam in db.list_cameras() if cam.get("ip")}
    for device in candidates:
        existing = existing_cameras.get(device["ip"])
        if existing and existing.get("source_url"):
            return {"ok": True, "already_added": True,
                    "camera": {k: v for k, v in _camera_out(app, existing).items()
                               if k != "password"},
                    "message": "Esta câmera já está cadastrada no OrangeView."}

    import concurrent.futures
    def test_device(device):
        return device, yoosee.probe_camera(
            device["ip"], req.username or "admin", req.password, "yoosee")

    pool = concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(candidates)))
    futures = {pool.submit(test_device, device): device for device in candidates}
    completed, pending = concurrent.futures.wait(
        futures, timeout=45, return_when=concurrent.futures.ALL_COMPLETED)
    for future in pending:
        future.cancel()
    pool.shutdown(wait=False, cancel_futures=True)

    successes = []
    for future in completed:
        try:
            device, probe = future.result()
        except Exception:
            continue
        if probe.get("ok") and probe.get("source_url"):
            successes.append((device, probe))

    # Nunca associar um convite a uma câmera escolhida arbitrariamente.
    if len(successes) > 1 and not req.selected_ip:
        return {
            "ok": False, "needs_password": False, "needs_selection": True,
            "candidates": [{"ip": d["ip"], "ports": d.get("ports", [])}
                           for d, _ in successes],
            "message": "Mais de uma câmera aceitou a conexão. Selecione o IP da câmera compartilhada para evitar cadastrar o equipamento errado.",
        }

    if successes:
        device, probe = successes[0]
        ip = device["ip"]
        # Revalida duplicidade antes de gravar, inclusive em tentativas repetidas.
        existing = next((cam for cam in db.list_cameras()
                         if cam.get("ip") == ip and cam.get("source_url")), None)
        if existing:
            return {"ok": True, "already_added": True,
                    "camera": {k: v for k, v in _camera_out(app, existing).items()
                               if k != "password"},
                    "message": "Esta câmera já está cadastrada no OrangeView."}
        cam_data = {
            "name": f"Yoosee {result.get('device_id') or ip}",
            "source_url": probe["source_url"],
            "brand": "yoosee", "ip": ip,
            "rtsp_port": probe.get("rtsp_port"),
            "onvif_port": probe.get("onvif_port"),
            "username": req.username or "admin", "password": req.password,
            "location": "Rede local", "enabled": True,
            "audio": bool(probe.get("audio")), "ptz": bool(probe.get("onvif_port")),
            "ptz_mode": "onvif", "ptz_url_template": "",
            "record": False, "motion_enabled": True,
            "motion_start": "", "motion_end": "", "motion_zones": [],
        }
        cam_id = db.insert_camera(_cam_for_save(cam_data))
        cam = db.get_camera(cam_id)
        _start_managers(app, cam)
        safe_camera = {k: v for k, v in _camera_out(app, cam).items()
                       if k != "password"}
        return {"ok": True, "camera": safe_camera,
                "message": "Câmera localizada, conexão RTSP validada e cadastro criado automaticamente."}

    timed_out = bool(pending)
    return {
        "ok": False, "needs_password": not bool(req.password),
        "needs_selection": False,
        "candidates": [{"ip": d["ip"], "ports": d.get("ports", [])}
                       for d in candidates],
        "message": (
            "A busca atingiu o limite de 45 segundos. Tente novamente ou selecione o IP da câmera."
            if timed_out else
            "Encontrei dispositivo(s) com RTSP, mas a conexão não foi validada com admin sem senha. Informe a senha local da câmera para tentar novamente."
            if not req.password else
            "Encontrei dispositivo(s), mas não consegui validar o vídeo com essa senha. Confira a senha local e se RTSP está habilitado."
        ),
    }


@router.delete("/api/shares/{share_id}")
def delete_camera_share(request: Request, share_id: int):
    db = request.app.state.db
    if not any(s["id"] == share_id for s in db.list_shares()):
        raise HTTPException(404, "convite não encontrado")
    db.delete_share(share_id)
    return {"ok": True, "deleted": share_id}


@router.post("/api/discover")
def discover(request: Request):
    devices = discovery.network_discover(timeout=3.0)
    return DiscoverResult(
        ok=bool(devices),
        devices=devices,
        message=("Dispositivos com ONVIF/RTSP encontrados na rede local."
                 if devices else
                 "Nenhuma câmera ONVIF respondeu na rede local. "
                 "Você pode adicionar manualmente pelo IP."),
    )


# --------------------------------------------------------------------------- #
# Eventos
# --------------------------------------------------------------------------- #
@router.get("/api/events")
def list_events(request: Request, camera_id: int | None = None,
                type: str | None = None, limit: int = 100):
    limit = min(max(limit, 1), 500)
    events = request.app.state.db.list_events(camera_id, type, limit)
    for ev in events:
        ev["snapshot_url"] = (f"/media/events/{ev['camera_id']}/{ev['snapshot']}"
                              if ev.get("snapshot") else "")
    return events


@router.delete("/api/events/{event_id}")
def delete_event(request: Request, event_id: int):
    request.app.state.db.delete_event(event_id)
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Gravações
# --------------------------------------------------------------------------- #
@router.get("/api/recordings")
def list_recordings(request: Request, camera_id: int | None = None):
    recs = request.app.state.recorder.scan()
    if camera_id:
        recs = [r for r in recs if r["camera_id"] == camera_id]
    names = {c["id"]: c["name"] for c in request.app.state.db.list_cameras()}
    for r in recs:
        r["camera_name"] = names.get(r["camera_id"], f"Câmera {r['camera_id']}")
    return recs


@router.delete("/api/recordings")
def delete_recording(request: Request, path: str):
    ok = request.app.state.recorder.delete(path)
    if not ok:
        raise HTTPException(404, "gravação não encontrada")
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Configurações
# --------------------------------------------------------------------------- #
@router.get("/api/settings")
def get_settings(request: Request):
    return request.app.state.db.get_settings()


@router.post("/api/settings")
def set_settings(request: Request, s: SettingsIn):
    db = request.app.state.db
    if s.motion_sensitivity is not None:
        v = min(max(s.motion_sensitivity, 0.002), 0.2)
        db.set_setting("motion_sensitivity", f"{v:.4f}")
    if s.motion_cooldown is not None:
        db.set_setting("motion_cooldown", str(min(max(s.motion_cooldown, 2), 600)))
    if s.retention_days is not None:
        db.set_setting("retention_days", str(min(max(s.retention_days, 1), 365)))
    if s.webhook_url is not None:
        db.set_setting("webhook_url", s.webhook_url)
    if s.telegram_token is not None:
        db.set_setting("telegram_token", s.telegram_token.strip())
    if s.telegram_chat_id is not None:
        db.set_setting("telegram_chat_id", s.telegram_chat_id.strip())
    return db.get_settings()


# --------------------------------------------------------------------------- #
# Sistema (v1.1) - disco, memória, versões
# --------------------------------------------------------------------------- #
def _memory_info() -> dict:
    info = {"total": None, "used": None}
    try:
        if sys.platform == "linux":
            data = {}
            with open("/proc/meminfo", encoding="ascii") as fh:
                for line in fh:
                    key, val = line.split(":", 1)
                    data[key.strip()] = int(val.strip().split()[0]) * 1024
            info["total"] = data.get("MemTotal")
            info["used"] = (data.get("MemTotal", 0)
                            - data.get("MemAvailable", 0)) or None
        elif sys.platform == "win32":
            import ctypes
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
            info["total"] = st.ullTotalPhys
            info["used"] = st.ullTotalPhys - st.ullAvailPhys
    except Exception:
        pass
    return info


@router.get("/api/system")
def system_info(request: Request):
    """v1.1 - saúde da máquina: disco, memória, CPU, versões."""
    cfg = request.app.state.cfg
    disk = {"total": None, "used": None, "free": None}
    try:
        usage = shutil.disk_usage(cfg.data_dir)
        disk = {"total": usage.total, "used": usage.used, "free": usage.free}
    except OSError:
        pass
    recs = request.app.state.recorder.scan()
    db_size = 0
    try:
        db_size = cfg.db_path.stat().st_size
    except OSError:
        pass
    ffmpeg_ver = ""
    try:
        out = subprocess.run(["ffmpeg", "-version"], capture_output=True,
                             text=True, timeout=5)
        first = (out.stdout or "").splitlines()
        if first:
            ffmpeg_ver = first[0].split()[2] if len(first[0].split()) > 2 else ""
    except Exception:
        pass
    return {
        "version": __version__,
        "python": platform.python_version(),
        "platform": f"{platform.system()} {platform.release()}",
        "cpu_count": (__import__("os").cpu_count() or 0),
        "memory": _memory_info(),
        "disk": disk,
        "ffmpeg": ffmpeg_ver,
        "demo": cfg.demo,
        "recordings": len(recs),
        "recordings_size": sum(r["size"] for r in recs),
        "database_size": db_size,
    }


# --------------------------------------------------------------------------- #
# Backup e restauração (v1.1)
# --------------------------------------------------------------------------- #
@router.get("/api/config/export")
def export_config(request: Request, include_passwords: bool = False):
    db = request.app.state.db
    cameras = []
    for cam in db.list_cameras():
        cam = _camera_out(request.app, cam)
        for drop in ("status", "message", "hls_url", "snapshot_url", "id",
                     "created_at"):
            cam.pop(drop, None)
        if not include_passwords:
            cam["password"] = ""
        cameras.append(cam)
    payload = {
        "app": "OrangeView",
        "version": __version__,
        "exported_at": time.time(),
        "settings": {k: v for k, v in db.get_settings().items()
                     if k not in ("telegram_token",)},  # segredo não exportado
        "cameras": cameras,
    }
    return JSONResponse(payload, headers={
        "Content-Disposition": 'attachment; filename="orangeview-backup.json"',
    })


@router.post("/api/config/import")
def import_config(request: Request, data: ConfigImportRequest):
    db = request.app.state.db
    if data.replace:
        for cam in db.list_cameras():
            request.app.state.streams.remove_camera(cam["id"])
            request.app.state.motion.remove_camera(cam["id"])
            request.app.state.recorder.remove_camera(cam["id"])
            _remove_media_dirs(request.app, cam["id"])
        db.execute("DELETE FROM cameras")
    added = 0
    for cam in data.cameras:
        try:
            cam_in = CameraIn(**cam)
        except Exception:
            continue  # ignora registros inválidos do backup
        db.insert_camera(_cam_for_save(cam_in.model_dump()))
        added += 1
    for key, value in (data.settings or {}).items():
        if key in ("motion_sensitivity", "motion_cooldown", "retention_days",
                   "webhook_url", "telegram_chat_id"):
            db.set_setting(key, str(value))
    for cam in db.list_cameras():
        _start_managers(request.app, cam)
    return {"ok": True, "added": added,
            "replaced": bool(data.replace)}


# --------------------------------------------------------------------------- #
# Notificações (v1.1) - teste de Telegram/webhook
# --------------------------------------------------------------------------- #
@router.post("/api/notify/test")
def notify_test(request: Request):
    db = request.app.state.db
    s = db.get_settings()
    results = {"telegram": None, "webhook": None}
    if s.get("telegram_token") and s.get("telegram_chat_id"):
        results["telegram"] = request.app.state.hub.send_telegram(
            s["telegram_token"], s["telegram_chat_id"],
            "🟠 OrangeView: notificação de teste. Se você recebeu esta "
            "mensagem, os alertas de movimento chegarão aqui.")
    else:
        results["telegram"] = False
        results["telegram_error"] = ("configure o token do bot e o chat id "
                                     "antes de testar")
    if s.get("webhook_url"):
        request.app.state.hub.send_webhook(s["webhook_url"], {
            "sistema": "OrangeView", "evento": "teste",
            "mensagem": "notificação de teste do OrangeView",
            "timestamp": time.time(),
        })
        results["webhook"] = True
    else:
        results["webhook"] = False
        results["webhook_error"] = "nenhum webhook configurado"
    return results


# --------------------------------------------------------------------------- #
# Modo demonstração
# --------------------------------------------------------------------------- #
DEMO_CAMERAS = [
    dict(name="Portão da Frente", source_url="demo://1", brand="generic",
         location="Entrada principal", audio=True, ptz=True, record=True),
    dict(name="Quintal", source_url="demo://2", brand="generic",
         location="Área dos fundos", audio=False, ptz=False, record=False),
    dict(name="Garagem", source_url="demo://3", brand="generic",
         location="Garagem coberta", audio=True, ptz=True, record=False),
]


def seed_demo_cameras(db) -> None:
    for cam in DEMO_CAMERAS:
        db.insert_camera(cam)


@router.post("/api/demo/seed")
def demo_seed(request: Request, req: DemoSeedRequest):
    cfg = request.app.state.cfg
    db = request.app.state.db
    if not cfg.demo:
        raise HTTPException(400, "servidor não está em modo demonstração "
                                 "(inicie com --demo)")
    if req.reset:
        for cam in db.list_cameras():
            request.app.state.streams.remove_camera(cam["id"])
            request.app.state.motion.remove_camera(cam["id"])
            request.app.state.recorder.remove_camera(cam["id"])
            _remove_media_dirs(request.app, cam["id"])
        db.execute("DELETE FROM cameras")
    seed_demo_cameras(db)
    for cam in db.list_cameras():
        _start_managers(request.app, cam)
    return {"ok": True, "cameras": len(db.list_cameras())}


# --------------------------------------------------------------------------- #
# WebSocket de eventos em tempo real
# --------------------------------------------------------------------------- #
@router.websocket("/ws/events")
async def ws_events(ws: WebSocket):
    hub = ws.app.state.hub
    await hub.register(ws)
    try:
        while True:
            # mantém a conexão viva; mensagens do cliente são ignoradas
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        hub.unregister(ws)
