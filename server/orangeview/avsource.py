"""Construção de pipelines ffmpeg para as fontes de vídeo do OrangeView.

Fontes suportadas:
  * ``rtsp://...``  - câmeras reais (Yoosee/YCC365, ONVIF, genéricas);
  * ``demo://N``    - câmeras virtuais (geradas por ffmpeg/lavfi) para testes.
"""
from __future__ import annotations

import glob
import json
import subprocess
from pathlib import Path

# --------------------------------------------------------------------------- #
# Câmeras virtuais (modo demonstração)
# --------------------------------------------------------------------------- #
# Cada spec gera um vídeo com uma "caixa colorida" que atravessa o quadro em um
# intervalo de tempo - a detecção de movimento do OpenCV dispara eventos quando
# a caixa aparece, o que permite testar todo o fluxo sem câmeras físicas.
DEMO_SPECS: dict[str, dict] = {
    "1": {
        "video": "testsrc2=size=640x360:rate=12",
        "audio": "sine=frequency=520:sample_rate=44100",
        "box": {"color": "red", "size": 46, "axis": "x", "w1": 2.0, "w2": 10.0,
                "speed": 95, "fixed": 150},
        "label": "CAM DEMO 1",
    },
    "2": {
        "video": "gradients=size=640x360:speed=0.05",
        "audio": "sine=frequency=330:sample_rate=44100",
        "box": {"color": "orange", "size": 42, "axis": "y", "w1": 3.0, "w2": 11.0,
                "speed": 70, "fixed": 430},
        "label": "CAM DEMO 2",
    },
    "3": {
        "video": "testsrc=size=640x360:rate=12",
        "audio": "sine=frequency=660:sample_rate=44100",
        "box": {"color": "yellow", "size": 38, "axis": "xy", "w1": 1.5, "w2": 9.5,
                "speed": 60, "fixed": 0},
        "label": "CAM DEMO 3",
    },
}

W, H = 640, 360

_FONT_CACHE: str | None = None


def find_font() -> str | None:
    """Localiza uma fonte TTF para o drawtext (timestamp/rótulo na imagem)."""
    global _FONT_CACHE
    if _FONT_CACHE is not None:
        return _FONT_CACHE or None
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            _FONT_CACHE = path
            return path
    found = glob.glob("/usr/share/fonts/**/*Sans*Bold*.ttf", recursive=True)
    _FONT_CACHE = found[0] if found else ""
    return _FONT_CACHE or None


def _sanitize(text: str) -> str:
    return "".join(c for c in text.upper() if c.isalnum() or c in " -_")[:24] or "CAM"


def demo_input_args(spec_id: str) -> list[str]:
    s = DEMO_SPECS[spec_id]
    b = s["box"]
    return [
        "-f", "lavfi", "-i", s["video"],
        "-f", "lavfi", "-i", s["audio"],
        "-f", "lavfi", "-i",
        f"color=c={b['color']}:size={b['size']}x{b['size']}:rate=12",
    ]


def demo_filter(spec_id: str, label: str | None = None) -> str:
    """filter_complex da câmera virtual: caixa em movimento + rótulo."""
    s = DEMO_SPECS[spec_id]
    b = s["box"]
    size = b["size"]
    if b["axis"] == "x":
        xexpr = f"'mod((t-{b['w1']})*{b['speed']}\\,{W - size})'"
        yexpr = f"{b['fixed']}"
    elif b["axis"] == "y":
        xexpr = f"{b['fixed']}"
        yexpr = f"'mod((t-{b['w1']})*{b['speed']}\\,{H - size})'"
    else:  # diagonal
        xexpr = f"'mod((t-{b['w1']})*{b['speed']}\\,{W - size})'"
        yexpr = f"'mod((t-{b['w1']})*{b['speed']}\\,{H - size})'"
    enable = f"'between(t,{b['w1']},{b['w2']})'"
    filt = (
        f"[2:v]format=yuv420p[box];"
        f"[0:v][box]overlay=x={xexpr}:y={yexpr}:enable={enable}[b0]"
    )
    font = find_font()
    text = _sanitize(label or s["label"])
    if font:
        filt += (
            f";[b0]drawtext=fontfile={font}:text='{text}':fontsize=20:"
            f"fontcolor=white@0.92:box=1:boxcolor=black@0.45:boxborderw=8:"
            f"x=12:y=10[vout]"
        )
    else:
        filt += ";[b0]null[vout]"
    return filt


def rtsp_input_args(source_url: str, transport: str = "tcp") -> list[str]:
    """Abre RTSP no transporte selecionado; UDP é útil em firmwares OEM."""
    if transport not in ("tcp", "udp"):
        transport = "tcp"
    return ["-rtsp_transport", transport, "-timeout", "8000000", "-i", source_url]


def base_filter(source_url: str, label: str) -> str:
    """Filtro básico para câmeras reais (rótulo opcional sobre o vídeo)."""
    font = find_font()
    if font:
        text = _sanitize(label)
        return (
            f"[0:v]drawtext=fontfile={font}:text='{text}':fontsize=20:"
            f"fontcolor=white@0.92:box=1:boxcolor=black@0.45:boxborderw=8:"
            f"x=12:y=10[vout]"
        )
    return "[0:v]null[vout]"


def _hls_output_args(hls_dir: Path, with_audio: bool) -> list[str]:
    args = ["-map", "[hl]", "-c:v", "libx264", "-preset", "veryfast",
            "-tune", "zerolatency", "-pix_fmt", "yuv420p", "-g", "24",
            "-sc_threshold", "0", "-crf", "23"]
    if with_audio:
        args += ["-map", "0:a?", "-c:a", "aac", "-b:a", "48k", "-ac", "1"]
    else:
        args += ["-an"]
    args += ["-f", "hls", "-hls_time", "2", "-hls_list_size", "6",
             "-hls_flags", "delete_segments+independent_segments",
             "-hls_segment_filename", str(hls_dir / "seg%05d.ts"),
             str(hls_dir / "live.m3u8")]
    return args


def build_stream_args(cam: dict, cfg) -> list[str]:
    """Argumentos completos do ffmpeg para transmissão HLS + quadros de análise.

    Um único processo ffmpeg produz:
      1. HLS ao vivo  -> data/hls/{id}/live.m3u8  (consumido pelo hls.js);
      2. Quadros JPEG -> data/frames/{id}/latest.jpg (consumido pelo OpenCV).
    """
    cam_id = cam["id"]
    url = cam.get("source_url", "")
    hls_dir = cfg.cam_hls_dir(cam_id)
    frames_dir = cfg.cam_frames_dir(cam_id)
    hls_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    args = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-y"]

    if url.startswith("demo://"):
        spec_id = url.split("://", 1)[1] or "1"
        args += demo_input_args(spec_id)
        base = demo_filter(spec_id, cam.get("name"))
        with_audio = bool(cam.get("audio"))
    else:
        args += rtsp_input_args(url, cam.get("rtsp_transport", "tcp"))
        base = base_filter(url, cam.get("name"))
        with_audio = bool(cam.get("audio"))

    args += [
        "-filter_complex",
        f"{base};[vout]split=2[hl][fr];[fr]fps=2,scale=480:-2[frm]",
    ]
    args += _hls_output_args(hls_dir, with_audio)
    args += ["-map", "[frm]", "-f", "image2", "-update", "1", "-q:v", "5",
             str(frames_dir / "latest.jpg")]
    return args


def build_record_args(cam: dict, cfg, transcode: bool = False) -> list[str]:
    """Argumentos do ffmpeg para gravação contínua em segmentos MP4."""
    cam_id = cam["id"]
    url = cam.get("source_url", "")
    out_dir = cfg.cam_record_dir(cam_id)
    out_dir.mkdir(parents=True, exist_ok=True)

    args = ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-y"]

    if url.startswith("demo://"):
        spec_id = url.split("://", 1)[1] or "1"
        args += demo_input_args(spec_id)
        args += ["-filter_complex", demo_filter(spec_id, cam.get("name"))]
        transcode = True
        audio_map = ["-map", "1:a"] if cam.get("audio") else ["-an"]
    else:
        args += rtsp_input_args(url, cam.get("rtsp_transport", "tcp"))
        args += ["-filter_complex", base_filter(url, cam.get("name"))]
        audio_map = ["-map", "0:a?"] if cam.get("audio") else ["-an"]

    args += ["-map", "[vout]"]
    if transcode:
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
                 "-g", "30", "-pix_fmt", "yuv420p"]
    else:
        # tenta cópia direta do vídeo (H.264 da câmera) - menos CPU
        args += ["-c:v", "copy"]
    if cam.get("audio"):
        args += ["-c:a", "aac", "-b:a", "64k", "-ac", "1"]
    args += audio_map
    args += ["-f", "segment", "-segment_time", "600", "-reset_timestamps", "1",
             "-strftime", "1", str(out_dir / "rec_%Y%m%d_%H%M%S.mp4")]
    return args


def ffprobe_url(url: str, timeout: int = 12, transport: str = "tcp") -> dict:
    """Sonda uma URL RTSP por TCP ou UDP e devolve informações dos streams."""
    if transport not in ("tcp", "udp"):
        transport = "tcp"
    args = ["ffprobe", "-v", "error", "-rtsp_transport", transport,
            "-timeout", "8000000", "-read_intervals", "%+4",
            "-count_frames",
            "-show_entries", "stream=codec_type,codec_name,width,height,nb_read_frames",
            "-of", "json", url]
    try:
        proc = subprocess.run(args, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("tempo esgotado ao contatar a câmera") from exc
    if proc.returncode != 0:
        tail = proc.stderr.decode(errors="replace")[-300:].replace("\n", " ")
        raise RuntimeError(tail or "falha ao conectar")
    data = json.loads(proc.stdout or "{}")
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video:
        raise RuntimeError("nenhuma stream de vídeo encontrada")
    # A presença de metadados não basta: exige pelo menos um quadro recebido.
    try:
        frames = int(video.get("nb_read_frames") or 0)
    except (TypeError, ValueError):
        frames = 0
    if frames < 1:
        raise RuntimeError("a câmera anunciou vídeo, mas não entregou nenhum quadro")
    return {
        "video": {
            "codec": video.get("codec_name"),
            "width": video.get("width"),
            "height": video.get("height"),
        },
        "audio": any(s.get("codec_type") == "audio" for s in streams),
    }
