"""Descoberta de câmeras na rede via WS-Discovery (padrão ONVIF).

Envia um Probe UDP para o grupo multicast 239.255.255.250:3702 e coleta as
respostas das câmeras que suportam ONVIF (NetworkVideoTransmitter).
"""
from __future__ import annotations

import re
import socket
import uuid

PROBE_MESSAGE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
    'xmlns:a="http://schemas.xmlsoap.org/ws/2004/08/addressing">'
    "<s:Header>"
    "<a:Action mustUnderstand=\"1\">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</a:Action>"
    f"<a:MessageID>uuid:{uuid.uuid4()}</a:MessageID>"
    "<a:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</a:To>"
    "</s:Header>"
    "<s:Body>"
    '<Probe xmlns="http://schemas.xmlsoap.org/ws/2005/04/discovery">'
    '<d:Types xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" '
    'xmlns:dp0="http://www.onvif.org/ver10/network/wsdl">dp0:NetworkVideoTransmitter'
    "</d:Types>"
    "</Probe></s:Body></s:Envelope>"
)

WS_DISCOVERY_ADDR = "239.255.255.250"
WS_DISCOVERY_PORT = 3702


def ws_discover(timeout: float = 3.0) -> list[dict]:
    """Procura câmeras ONVIF na rede local e devolve IP + XAddrs."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.settimeout(timeout)
    devices: dict[str, dict] = {}
    try:
        sock.sendto(PROBE_MESSAGE.encode("utf-8"),
                    (WS_DISCOVERY_ADDR, WS_DISCOVERY_PORT))
        deadline = timeout
        while deadline > 0:
            sock.settimeout(deadline)
            try:
                data, _addr = sock.recvfrom(4096)
            except socket.timeout:
                break
            deadline -= 0.2
            text = data.decode(errors="replace")
            xaddr_m = re.search(r"<(?:\w+:)?XAddrs>([^<]+)<", text)
            if not xaddr_m:
                continue
            xaddr = xaddr_m.group(1).strip()
            ip_m = re.search(r"//(\d+\.\d+\.\d+\.\d+)", xaddr)
            if not ip_m:
                continue
            ip = ip_m.group(1)
            if ip not in devices:
                devices[ip] = {"ip": ip, "xaddr": xaddr,
                               "brand_guess": _guess_brand(text)}
    finally:
        sock.close()
    return list(devices.values())


def _guess_brand(scope_text: str) -> str:
    low = scope_text.lower()
    if "yoosee" in low or "ycc365" in low or "gwell" in low or "vstc" in low:
        return "yoosee"
    if "hikvision" in low:
        return "hikvision"
    if "dahua" in low:
        return "dahua"
    if "onvif" in low:
        return "onvif"
    return ""


# Descoberta complementar: câmeras RTSP sem resposta WS-Discovery.
def network_discover(timeout: float = 3.0) -> list[dict]:
    import concurrent.futures
    import ipaddress
    import socket

    local_ip = ""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        local_ip = probe.getsockname()[0]
    except OSError:
        pass
    finally:
        probe.close()
    devices = {item["ip"]: item for item in ws_discover(timeout=timeout)}
    if not local_ip or local_ip.startswith("127."):
        return list(devices.values())
    try:
        network = ipaddress.ip_network(f"{local_ip}/24", strict=False)
    except ValueError:
        return list(devices.values())
    ports = (554, 8554, 8899)
    def check(ip: str) -> tuple[str, list[int]]:
        opened = []
        for port in ports:
            try:
                with socket.create_connection((ip, port), timeout=min(timeout, 0.18)):
                    opened.append(port)
            except OSError:
                continue
        return ip, opened
    with concurrent.futures.ThreadPoolExecutor(max_workers=64) as pool:
        futures = [pool.submit(check, str(ip)) for ip in network.hosts() if str(ip) != local_ip]
        for future in concurrent.futures.as_completed(futures, timeout=timeout + 2):
            try:
                ip, opened = future.result()
            except Exception:
                continue
            if not opened:
                continue
            current = devices.get(ip, {"ip": ip, "xaddr": "", "brand_guess": ""})
            current["ports"] = sorted(set(current.get("ports", []) + opened))
            if 8554 in opened or 8899 in opened:
                current["brand_guess"] = "yoosee"
            devices[ip] = current
    return list(devices.values())
