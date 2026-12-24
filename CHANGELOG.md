# Changelog do OrangeView

Todas as mudanças notáveis deste projeto são documentadas aqui.
O formato segue a ideia do [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [1.1.0] - 2026-12-24

### Adicionado
- **Detecção de movimento por câmera**: interruptor individual, agenda de
  monitoramento (ex.: 22:00-06:00, com virada de meia-noite) e **zonas de
  exclusão** desenháveis na interface (áreas como árvores ou ruas que devem
  ser ignoradas);
- **Notificações no Telegram** com a foto do evento (bot + chat id nas
  configurações, com botão "Enviar teste");
- **Presets PTZ** via ONVIF (salvar posição atual e ir até o preset 1-9);
- **Captura de quadro novo** direto da fonte (`Foto nova` no player e
  `POST /api/cameras/{id}/grab.jpg`) para desenhar zonas e snapshots;
- **Saúde da máquina**: novo painel e endpoint `/api/system` com uso de
  disco, memória, CPUs, versões de Python/ffmpeg e peso das gravações;
- **Backup e restauração**: exporta câmeras + configurações em JSON
  (`/api/config/export`) e restaura em outra instalação
  (`/api/config/import`); senhas e o token do Telegram não são exportados;
- **Token de acesso reforçado**: além do header `X-OrangeView-Token`, o
  servidor aceita `Authorization: Bearer` e `?token=` na URL; a proteção
  agora cobre API, mídia (HLS/fotos/gravações) e WebSocket; o painel web
  pede o token automaticamente ao abrir, e o app Android ganhou o campo
  "Token de acesso";
- **HTTPS nativo**: `python run.py --ssl-certfile ... --ssl-keyfile ...`;
- **Docker**: `Dockerfile` e `docker-compose.yml` prontos para produção;
- **GitHub Actions**: workflow que publica a Release automaticamente a cada
  bump de versão, com zips, instalador Windows (NSIS), AppImage/deb Linux e
  APK Android;
- **LICENSE** (MIT) e este changelog.

### Corrigido
- Autenticação por token não cobria mídia e WebSocket na v1.0;
- Migração automática do banco SQLite para bancos criados na v1.0
  (novas colunas de movimento por câmera são adicionadas sem quebrar).

## [1.0.0] - 2026-12-24

### Adicionado
- Servidor FastAPI com transmissão HLS (um ffmpeg por câmera), gravação
  contínua em MP4 (segmentos de 10 min + retenção), detecção de movimento
  OpenCV com eventos/snapshots, PTZ ONVIF/HTTP, descoberta WS-Discovery,
  detecção automática Yoosee (portas 8554/554, caminhos live1.264/live2.264)
  e modo demonstração `--demo`;
- Painel web pt-BR (grade multi-câmera, eventos, gravações, PTZ, toasts
  em tempo real via WebSocket);
- App desktop Electron (Windows/Linux) e APK Android nativo (Kotlin +
  Compose + Media3);
- Documentação: instalação, câmeras Yoosee, compilação Android, arquitetura.
