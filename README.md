# OrangeView

**Sistema de monitoramento de câmeras compatível com Yoosee** - painel web em português, apps para Windows/Linux (Electron) e Android nativo (Kotlin).

![OrangeView](https://img.shields.io/badge/vers%C3%A3o-1.1.0-ff7a1a)
[![Release](https://img.shields.io/badge/download-Releases-2ea44f)](https://github.com/Astaroth0c/OrangeView/releases/latest)
[![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-blue)](LICENSE)

## Downloads prontos

A página [**Releases**](https://github.com/Astaroth0c/OrangeView/releases/latest)
tem tudo empacotado: instalador **Windows (.exe)**, **AppImage/.deb** para Linux,
**APK Android** e os códigos-fonte. Basta clicar em **Assets** e baixar.

> Se a aba Releases ainda não tiver os pacotes desta versão, você também pode
> baixar o projeto inteiro pelo botão **Code → Download ZIP** (verde, no topo
> desta página) - o código deste repositório já é a versão completa.

## Visão geral

O OrangeView é um sistema **híbrido**:

- **Servidor central** (Python + FastAPI + ffmpeg + OpenCV) que recebe as câmeras,
  transmite HLS ao vivo, grava, detecta movimento e controla PTZ;
- **Clientes** que consomem o servidor: painel web (qualquer navegador),
  app desktop Electron (Windows/Linux) e APK Android nativo.

### Compatibilidade com câmeras

| Tipo de câmera | Como conecta |
|---|---|
| **Yoosee / YCC365 Plus** (e clones: Qilu, SDETER, "Smart Net Camera"...) | RTSP na porta 8554 (`live1.264` / `live2.264`) + ONVIF na 8899 - detectado automaticamente |
| **ONVIF genérico** (Hikvision, Dahua, TP-Link...) | WS-Discovery + ONVIF + RTSP |
| **RTSP manual** | Qualquer URL `rtsp://` |
| **Nuvem P2P Yoosee** (protocolo proprietário Gwell) | Não suportado - veja [docs/CAMERAS-YOOSEE.md](docs/CAMERAS-YOOSEE.md) |

### Funcionalidades

- **Painel ao vivo** - grade 1/4/9+ câmeras com HLS, badges de status em tempo real (WebSocket);
- **Detecção de movimento** - OpenCV compara quadros, gera eventos com snapshot,
  notificação no app/toast e alertas por **Telegram (com foto)** ou webhook (n8n/Discord);
- **Movimento por câmera (v1.1)** - liga/desliga individual, **agenda** (ex.: 22h-06h,
  com virada de meia-noite) e **zonas de exclusão desenháveis** na interface;
- **Gravação contínua** - segmentos MP4 de 10 min por câmera, com retenção configurável;
- **PTZ** - ONVIF (UsernameToken digest), template HTTP customizado e **presets 1-9 (v1.1)**;
- **Gravações/Eventos** - listagem, player, download e exclusão;
- **Captura de quadro novo** direto da câmera (v1.1) - para snapshots e para desenhar zonas;
- **Detecção automática** - testa portas/caminhos RTSP do Yoosee e ONVIF e preenche a câmera pra você;
- **Descoberta na rede** - WS-Discovery lista câmeras ONVIF disponíveis;
- **Token de acesso (v1.1)** - proteção de API, mídia e WebSocket; painel web e Android pedem o token;
- **HTTPS nativo (v1.1)** - `--ssl-certfile` / `--ssl-keyfile`;
- **Backup/restauração (v1.1)** - exporta e importa câmeras + configurações em JSON;
- **Saúde da máquina (v1.1)** - disco, memória, CPU e versões no painel;
- **Docker (v1.1)** - `docker compose up -d` e pronto;
- **Modo demonstração** - `--demo` cria 3 câmeras virtuais para testar tudo sem hardware.

## Estrutura do projeto

```
orangeview/
├── server/          # Backend FastAPI + front end web (SPA)
│   ├── orangeview/  #   código Python (stream, motion, recorder, ptz, yoosee...)
│   ├── web/         #   painel web servido pelo próprio servidor
│   ├── run.py       #   ponto de entrada
│   └── requirements.txt
├── desktop/         # Cliente Electron (Windows/Linux)
├── android/         # App Android nativo (Kotlin + Compose + Media3)
├── docs/            # Instalação, Yoosee, Android, arquitetura
├── scripts/         # Scripts de inicialização
├── Dockerfile       # imagem Docker do servidor
├── docker-compose.yml
├── CHANGELOG.md     # histórico de versões
└── LICENSE
```

## Início rápido (5 minutos)

Requisitos: **Python 3.10+** e **ffmpeg** no PATH.

```bash
cd server
python -m venv .venv
# Windows:  .venv\Scripts\activate     Linux/macOS:
source .venv/bin/activate
pip install -r requirements.txt
python run.py --demo          # modo demonstração com 3 câmeras virtuais
```

Ou, se preferir **Docker** (sem instalar Python/ffmpeg):

```bash
docker compose up -d        # painel em http://localhost:8000
docker compose logs -f
```

Abra **http://localhost:8000** no navegador - o painel já sobe com câmeras
virtuais, eventos de movimento e gravações para você validar tudo.

Para usar com suas câmeras de verdade: **Câmeras → Adicionar câmera** → informe
o IP e clique em **Detectar automaticamente**.

> Guia detalhado de instalação: [docs/INSTALACAO.md](docs/INSTALACAO.md)
 > Conectando câmeras Yoosee: [docs/CAMERAS-YOOSEE.md](docs/CAMERAS-YOOSEE.md)
> Compatibilidade e compartilhamento: [docs/COMPATIBILIDADE-CAMERAS.md](docs/COMPATIBILIDADE-CAMERAS.md)
> Compilando o APK Android: [docs/ANDROID.md](docs/ANDROID.md)
> Arquitetura técnica: [docs/ARQUITETURA.md](docs/ARQUITETURA.md)

## Apps cliente

| Cliente | Como rodar |
|---|---|
| **Navegador** | já incluído - o servidor entrega o painel em `http://<ip-do-servidor>:8000` |
| **Windows/Linux** | baixe o instalador nas [Releases](https://github.com/Astaroth0c/OrangeView/releases/latest), ou `desktop/` → `npm install && npm start` |
| **Android** | baixe o APK nas [Releases](https://github.com/Astaroth0c/OrangeView/releases/latest) (ou compile: [docs/ANDROID.md](docs/ANDROID.md)) |

## Portas e segurança

- **8000/TCP** - painel + API + HLS (configurável com `--port`);
- As câmeras devem ser acessíveis do servidor nas portas **8554/554 (RTSP)** e **8899 (ONVIF)**;
- **Proteção por token (v1.1)**: inicie com `--token SUA_SENHA` (ou variável
  `ORANGEVIEW_TOKEN`) e API, HLS, fotos, gravações e WebSocket ficam bloqueados
  para quem não tem o token. O painel web pede o token ao abrir; no app Android,
  informe o mesmo valor em **Ajustes → Token de acesso**;
- **HTTPS nativo (v1.1)**: `python run.py --ssl-certfile cert.pem --ssl-keyfile key.pem`;
- Para acesso de fora de casa, mantenha a recomendação de VPN (WireGuard/Tailscale)
  e nunca exponha a porta do painel sem token.

## Atualização

1. Baixe a release nova e substitua a pasta `server/` (ou `git pull`);
2. `pip install -r requirements.txt`;
3. Reinicie o servidor - o banco SQLite é **migrado automaticamente**
   (colunas novas de movimento por câmera são adicionadas sem perder dados).

O histórico de versões está no [CHANGELOG.md](CHANGELOG.md).

## Licença

MIT - use, modifique e distribua livremente. Veja [LICENSE](LICENSE).
