# Compatibilidade de câmeras e compartilhamento

## Três formas de adicionar

1. **QR / link** — o leitor interpreta URLs RTSP e convites Yoosee/YCC365. Convites reconhecidos podem ser guardados como registros pendentes; o código secreto do convite não é salvo.
2. **Compartilhamento** — a lista de convites preserva fabricante, identificador, remetente, permissão, versão e validade. O convite não é tratado como senha RTSP.
3. **Descoberta local** — o OrangeView combina WS-Discovery/ONVIF com uma verificação limitada da sub-rede local para portas RTSP 554/8554 e ONVIF 8899. Os resultados são candidatos; o usuário deve selecionar a câmera e testar o fluxo.

## Perfis RTSP

O detector tenta caminhos comuns de Yoosee e YCC365, além de caminhos genéricos. O modelo da câmera e o firmware podem exigir um caminho diferente. As tentativas exibidas na interface ocultam usuário e senha.

Para YCC365 Plus, os caminhos encontrados em referências do fabricante e guias de compatibilidade incluem caminhos SDP, `/0/av0`, `/h264_stream` e `/live`. Nem todo modelo expõe ONVIF.

## Limite do acesso P2P por convite

Um link de compartilhamento Yoosee/YCC365 é uma autorização dentro do ecossistema do fabricante; não é, por si só, um endereço de vídeo nem uma credencial RTSP. A conexão P2P independente depende do SDK/API oficial, credenciais de desenvolvedor, termos de uso e autorização do fabricante. O OrangeView ainda não estabelece uma sessão P2P de nuvem diretamente a partir do convite. Enquanto essa integração não estiver autorizada e validada, a conexão independente é feita por RTSP/ONVIF na rede local quando a câmera oferecer esses serviços.

## Segurança

- O código de convite é convertido em hash SHA-256 e o valor original não é persistido.
- Senhas RTSP não são incluídas nos registros de tentativas de detecção.
- A descoberta varre somente a sub-rede local estimada do computador e as portas relacionadas a vídeo.
- Não tente adivinhar senhas nem redefinir câmeras sem autorização do proprietário.
