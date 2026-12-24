# Câmeras Yoosee / YCC365 Plus no OrangeView

As câmeras Yoosee (YCC365 Plus e clones com o app "Yoosee"/"YCC") são
completamente suportadas pelo OrangeView **via RTSP local + ONVIF** - sem
depender da nuvem do fabricante.

## Por que não usar a nuvem do Yoosee?

O acesso pela nuvem Yoosee usa o protocolo **P2P proprietário da Gwell**
(servidores na China), que:

- não é público nem documentado - precisaria de AppID/secret do fabricante;
- exige internet e passa pelo servidor deles;
- não permite integração com NVRs de terceiros.

## Como ativar o RTSP/ONVIF na câmera Yoosee

1. Abra o app **Yoosee** no celular e conecte na câmera;
2. Vá em **Configurações (engrenagem) → Avançado**;
3. Ative **ONVIF/NRTSP** (nome pode variar por firmware: "ONVIF", "RTSP");
4. Defina a **senha de rede** quando pedida (pode ser igual ao app);
5. Anote o **IP** da câmera (Configurações → Informações do dispositivo).

A partir daí a câmera expõe:

- **RTSP**: `rtsp://usuário:senha@IP:8554/live1.264` (principal) e
  `live2.264` (substream leve, ideal para grade multi-câmera);
- **ONVIF**: `IP:8899` (usado para PTZ e detecção automática).

O **benefício**: funciona na rede local (sem internet), é mais rápido,
mais privado e permite vídeo, PTZ e eventos com qualquer player padrão.

Se você precisa ver as câmeras **de fora de casa** sem RTSP exposto, a
recomendação é uma VPN (WireGuard/Tailscale) entre o cliente e o servidor -
o OrangeView continua falando apenas com a rede local.

## Modelos testados / URLs conhecidas

| Modelo/firmware | RTSP | ONVIF |
|---|---|---|
| YCC365 Plus (firmware 4.x) | `rtsp://admin:senha@IP:8554/live1.264` | `IP:8899` |
| YCC365 Plus (firmware 8.x) | idem | `IP:8899` |
| Clones "Smart Net Camera" | `rtsp://admin:senha@IP:554/live1.264` | `IP:8899` |
| YCC365 sem senha definida | `rtsp://admin:@IP:8554/live1.264` | usuário `admin`, senha vazia |

*Se a sua câmera usa caminhos diferentes, informe a URL RTSP manualmente no
campo "URL RTSP" do formulário - o OrangeView aceita qualquer `rtsp://`.*

## Reduzindo falsos alarmes de movimento (v1.1)

Cada câmera tem as próprias regras de detecção - edite a câmera e use:

- **Detectar movimento** - desligue a detecção em câmeras que não precisam
  (ex.: quadro de visitas);
- **Agenda** - ative só no horário relevante (ex.: `22:00` até `06:00` para
  monitorar a noite; funciona com virada de meia-noite);
- **Zonas de exclusão** - desenhe sobre a imagem as áreas a ignorar (rua com
  carros, árvores que balançam, vizinhos). O painel captura um quadro novo
  da câmera para você desenhar por cima.

Combine com a **sensibilidade global** (Configurações) para acertar o ponto.

## PTZ: presets (v1.1)

No player em tela cheia (botão PTZ), além dos movimentos contínuos há a linha
**Presets**: escolha o número, posicione a câmera e use **Salvar** para gravar
a posição atual; os botões **P1-P5** voltam para a posição gravada (ONVIF).
