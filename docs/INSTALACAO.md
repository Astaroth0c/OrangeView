# Instalação do OrangeView

Guia completo para instalar o **servidor** no Windows e no Linux, e rodar o
**app desktop** (Electron). Para o APK Android, veja [ANDROID.md](ANDROID.md).

## 1. Servidor

### Requisitos

- Python **3.10 ou superior**
- **ffmpeg** disponível no PATH (versão 4.4+; testado com 7.x)
- 2 GB de RAM livres + espaço em disco para gravações
- Câmeras acessíveis por rede do servidor (RTSP 8554/554, ONVIF 8899)

> **hls.js (biblioteca do painel web):** o arquivo `server/web/js/vendor/hls.min.js`
> não vem no repositório para mantê-lo leve. Os scripts `scripts/start_linux.sh` e
> `scripts/start_windows.ps1` o baixam automaticamente na primeira execução.
> Se preferir rodar o servidor manualmente (`python run.py`), baixe uma vez com:
>
> ```bash
> curl -L -o server/web/js/vendor/hls.min.js \
>   https://cdn.jsdelivr.net/npm/hls.js@1.5.20/dist/hls.min.js
> ```
>
> (no Windows: `Invoke-WebRequest -Uri <url> -OutFile server\web\js\vendor\hls.min.js`).
> A imagem Docker e os pacotes de Release já incluem o arquivo.

### 1.1 Windows

1. Instale o Python: https://www.python.org/downloads/ (marque *Add to PATH*)
2. Instale o ffmpeg com um dos comandos (PowerShell, como administrador):

   ```powershell
   winget install Gyan.FFmpeg
   # ou: choco install ffmpeg
   ```

3. Abra o PowerShell na pasta `server/` do projeto:

   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   python run.py            # servidor normal
   python run.py --demo     # com câmeras virtuais de demonstração
   ```

4. O painel abre em **http://localhost:8000**

**Inicializar com o Windows (opcional):** crie uma tarefa agendada
(`taskschd.msc`) que roda `server\start_windows.ps1` no logon, ou instale como
serviço com o [NSSM](https://nssm.cc/):

```powershell
nssm install OrangeView "C:\caminho\orangeview\server\.venv\Scripts\python.exe" "-u run.py --data-dir C:\orangeview-data"
nssm set OrangeView AppDirectory "C:\caminho\orangeview\server"
```

### 1.2 Linux (Debian/Ubuntu/Raspberry Pi OS)

```bash
sudo apt update
sudo apt install -y python3 python3-venv ffmpeg
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 run.py            # servidor normal
python3 run.py --demo     # modo demonstração
```

**Rodar como serviço systemd (recomendado em servidor/NVR):**

```ini
# /etc/systemd/system/orangeview.service
[Unit]
Description=OrangeView - monitoramento de câmeras
After=network-online.target

[Service]
User=seuusuario
WorkingDirectory=/opt/orangeview/server
ExecStart=/opt/orangeview/server/.venv/bin/python run.py --data-dir /var/lib/orangeview
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now orangeview
```

> Rodei com `--data-dir` em `/var/lib/orangeview` para separar dados do código.
> Gravações ficam em `<data-dir>/recordings/<câmera>/<segmento>.mp4`.

### 1.3 Opções de linha de comando

| Opção | Descrição |
|---|---|
| `--host` | Endereço de escuta (padrão `0.0.0.0`) |
| `--port` | Porta HTTP (padrão `8000`) |
| `--data-dir` | Pasta de dados: banco SQLite, HLS, quadros, gravações |
| `--demo` | Cria 3 câmeras virtuais (testsrc + movimento sintético) |
| `--token` | Exige token na API/mídia/WebSocket (`X-OrangeView-Token`, `Bearer` ou `?token=`) |
| `--ssl-certfile` | Certificado PEM para HTTPS |
| `--ssl-keyfile` | Chave privada do certificado |

### 1.4 Docker (Linux/Windows/macOS)

Sem instalar Python nem ffmpeg na máquina:

```bash
docker compose up -d          # build + start
open http://localhost:8000
```

Comandos úteis:

```bash
docker compose logs -f                          # acompanhar
docker compose down                             # parar

docker compose up -d --build                    # após atualizar o código
```

As gravações/eventos ficam no volume `orangeview-data`. Para usar token,
HTTPS ou o modo demo, descomente as linhas indicadas no `docker-compose.yml`.

### 1.5 HTTPS nativo

```bash
python run.py --ssl-certfile /etc/ssl/orangeview.pem \
              --ssl-keyfile /etc/ssl/orangeview.key
```

Para certificado público gratuito, use o certbot (Let's Encrypt) ou coloque um
reverse proxy (Caddy/Nginx) na frente - o sistema funciona igual em http e https.

### 1.6 Token de acesso

```bash
python run.py --token "uma-senha-bem-longa"
```

Com isso, **API, HLS, fotos, eventos, gravações e WebSocket** exigem o token.
Formas de passar (qualquer uma):

- header `X-OrangeView-Token: uma-senha-bem-longa` (usado pelo painel web e pelo app Android);
- header `Authorization: Bearer uma-senha-bem-longa` (integrações/scripts);
- `?token=uma-senha-bem-longa` na URL (para `<img>`/`<video>`).

O painel web mostra automaticamente a tela de **Acesso ao OrangeView** pedindo
o token; o Android tem o campo em **Ajustes → Token de acesso**. Sem token
configurado no servidor, nada muda (rede local aberta).

### 1.7 Alertas no Telegram

1. Fale com o [@BotFather](https://t.me/BotFather) no Telegram e crie um bot
   (`/newbot`) - copie o **token** dele;
2. Descubra seu **chat id** com o [@userinfobot](https://t.me/userinfobot)
   (para grupo, adicione o bot ao grupo e use o id negativo, ex.: `-100123...`);
3. No painel: **Configurações → Notificações** → cole token e chat id →
   **Enviar teste**. Você deve receber a mensagem na hora;
4. A partir daí, todo evento de movimento envia a **foto do momento** com a
   descrição da câmera.

> Webhook genérico (n8n/Discord/automações) continua disponível no mesmo painel.

## 2. App desktop (Electron) - Windows/Linux

Requisitos: **Node.js 18+** e npm.

```bash
cd desktop
npm install
npm start                  # abre a janela do OrangeView
```

O app conecta por padrão em `http://localhost:8000`. Para apontar para outro
servidor, edite `desktop/config.json`:

```json
{ "serverUrl": "http://192.168.1.10:8000" }
```

ou use a variável de ambiente `ORANGEVIEW_URL`.

### Gerar instaladores

```bash
npm run dist:win     # Windows: instalador NSIS (.exe) em desktop/dist/
npm run dist:linux   # Linux:   AppImage + .deb em desktop/dist/
```

*(Opcional) coloque um `icon.png` de 512x512 em `desktop/` antes de gerar os
instaladores - sem ele o Electron usa o ícone padrão.*

## 3. Problemas comuns

| Sintoma | Causa provável | Solução |
|---|---|---|
| "ffmpeg não encontrado" | ffmpeg fora do PATH | reinstale e reabra o terminal |
| Câmera nunca fica ONLINE | senha errada, RTSP bloqueado | use "Detectar automaticamente"; confira se o app Yoosee tem ONVIF ativado |
| Vídeo abre e trava | rede saturada / câmera longe | use o substream (live2.264) ou abaixe a taxa de bits da câmera |
| Apps Android não conectam | IP inválido / firewall | use o IP local do servidor; libere a porta 8000 no firewall |
| Disco enche | retenção alta | ajuste "Manter gravações por (dias)" em Configurações |
