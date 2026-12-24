# Arquitetura do OrangeView

## Visão geral

```
   câmeras Yoosee/ONVIF            clientes
  ┌──────────────────────┐   ┌────────────────────────────────┐
  │  YCC365 Plus  ─ RTSP │   │  Painel web (navegador)        │
  │  (8554/live1.264)    │   │  App desktop Electron          │
  │  ONVIF 8899 (PTZ)    │   │  APK Android (Kotlin+Media3)   │
  └──────────┬───────────┘   └───────────────▲────────────────┘
             │ RTSP                          │ HTTP + HLS + WebSocket
             ▼                               │
  ┌─────────────────────────────────────────────────────────────┐
  │                    SERVIDOR ORANGEVIEW (Python)             │
  │                                                             │
  │  FastAPI ──── REST/WS ──┐                                   │
  │                         │                                   │
  │  StreamManager          │   1 processo ffmpeg por câmera    │
  │    ├─ RTSP → HLS        │   (vídeo + áudio + quadros JPEG)  │
  │    └─ RTSP → JPEG 2fps  │                                   │
  │                         ▼                                   │
  │  MotionManager (OpenCV): absdiff entre quadros → eventos    │
  │  RecordingManager (ffmpeg segment → MP4 10 min)             │
  │  PtzManager (SOAP ONVIF / template HTTP)                    │
  │  Hub (WebSocket: status, eventos) + Telegram/webhook        │
  │                                                             │
  │  SQLite: câmeras, eventos, configurações                    │
  └─────────────────────────────────────────────────────────────┘
```

## Modo híbrido

- **Modo servidor** (implementado): os clientes falam só com o servidor;
  ele ingere as câmeras e reentrega HLS - funciona para acesso remoto via
  VPN, e os apps Android/Desktop não precisam alcançar as câmeras;
- **Conexão direta**: o Android usa Media3, que também reproduz `rtsp://`
  (módulo `media3-datasource-rtsp`) - para v2, a tela de câmera pode aceitar
  a URL RTSP da câmera quando o servidor não estiver disponível. O desktop
  Electron não reproduz RTSP nativamente, por isso depende do servidor.

## Pipeline de vídeo (uma câmera = um ffmpeg)

O `StreamManager` mantém **um processo ffmpeg por câmera** com dois outputs:

1. **HLS ao vivo** (`data/hls/<id>/live.m3u8`): vídeo re-encodado em
   H.264 `ultrafast`/`zerolatency`, segmentos de 2 s, `delete_segments` para
   não crescer no disco. O hls.js dos clientes consome com `liveSyncDurationCount=3`.
2. **Quadros de análise** (`data/frames/<id>/latest.jpg`, 2 fps, via `split`
   no filter_complex): consumido pela detecção de movimento - **sem duplicar
   decodificação** e sem depender de OpenCV+ffmpeg no mesmo processo.

O worker reinicia o ffmpeg com retardo exponencial (2→15 s) em caso de queda
e publica eventos `online`/`offline` no hub.

## Detecção de movimento (OpenCV)

`MotionWorker` por câmera (thread): observa `latest.jpg`, converte para
cinza, aplica `GaussianBlur`, faz `absdiff` com o quadro anterior e
**limiariza**. Se a fração de pixels alterados superar a *sensibilidade*
(configurável, padrão 1,2% do quadro) e o *cooldown* tiver passado, gera:

- evento no SQLite com **snapshot** (cópia do quadro);
- broadcast WebSocket (toast na web + pulse no tile);
- **Telegram** com a foto do evento (token + chat id nas configurações) e
  POST no webhook genérico (n8n/Discord), em threads separadas.

Cada câmera pode **desligar a detecção individualmente**, ter uma **agenda**
(ex.: 22:00-06:00, com virada de meia-noite) e **zonas de exclusão**
(retângulos normalizados em JSON que são zerados na matriz de diff).

## Gravação

`RecordWorker` por câmera com `record=True`: ffmpeg grava **segmentos MP4 de
10 min** (`-f segment -strftime 1` → `rec_20260124_153000.mp4`). Começa em
modo **cópia direta** do vídeo (`-c:v copy` - baixo CPU); se cair em menos de
30 s, reinicia transcodificando (streams não-H.264).

A limpeza por **retenção** (padrão 7 dias) roda em thread a cada hora e
também poda eventos com mais de 30 dias.

## PTZ

- **ONVIF**: SOAP puro com **WS-Security UsernameToken (PasswordDigest)**
  - `GetProfiles` obtém o `ProfileToken`;
  - `ContinuousMove` + `Stop` para up/down/left/right/zoom;
  - `GotoHomePosition` para "home";
  - `SetPreset` / `GotoPreset` para os **presets 1-9** (v1.1).
- **HTTP**: template por câmera com variáveis `{ip} {user} {pass} {action} {preset}`
  para firmwares sem ONVIF.

## Descoberta

- **WS-Discovery**: probe UDP multicast `239.255.255.250:3702` filtrando
  `NetworkVideoTransmitter`, extração de `XAddrs`;
- **Probe Yoosee**: matriz de candidatos RTSP (portas `8554/554` × caminhos
  `live1.264, live2.264, stream1, 11, 1, h264stream, live/ch00_0, ...`)
  sondada com `ffprobe`, além de detecção ONVIF nas portas `8899/8000/80/7575`.

## API (resumo)

| Método | Rota | Função |
|---|---|---|
| GET | `/api/health`, `/api/stats`, `/api/system` | saúde, contadores e disco/memória (v1.1) |
| GET/POST | `/api/cameras` | listar/criar |
| PUT/DELETE | `/api/cameras/{id}` | editar/excluir |
| POST | `/api/cameras/{id}/start\|stop` | controlar transmissão |
| GET | `/api/cameras/{id}/snapshot.jpg` | quadro atual |
| POST | `/api/cameras/{id}/grab.jpg` | quadro novo direto da fonte (v1.1) |
| POST | `/api/cameras/{id}/ptz` | mover câmera |
| POST | `/api/cameras/{id}/ptz/preset` | preset 1-9: set/goto (v1.1) |
| POST | `/api/probe` | detecção automática Yoosee/ONVIF |
| POST | `/api/discover` | WS-Discovery |
| GET | `/api/events`, DELETE `/api/events/{id}` | eventos |
| GET | `/api/recordings`, DELETE `?path=` | gravações |
| GET/POST | `/api/settings` | sensibilidade, cooldown, retenção, webhook, Telegram |
| GET/POST | `/api/config/export\|import` | backup/restauração JSON (v1.1) |
| POST | `/api/notify/test` | teste de Telegram/webhook (v1.1) |
| POST | `/api/demo/seed` | câmeras virtuais (modo demo) |
| WS | `/ws/events` | status e eventos em tempo real |
| GET | `/media/hls/{id}/live.m3u8` | stream HLS |
| GET | `/media/recordings/...` | arquivos MP4 |

## Front end

SPA vanilla (sem build) servida pelo FastAPI na mesma origem:
`hls.js` para vídeo, WebSocket para tempo real, tema escuro laranja,
todas as telas em pt-BR. O Electron carrega a mesma SPA - zero duplicação.

## Banco de dados

SQLite (`data/orangeview.db`): tabelas `cameras`, `events`, `settings`.
Thread-safe via lock; sem ORM para manter zero dependências extras.
