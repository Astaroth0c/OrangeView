# App Android (APK nativo)

O cliente Android é **nativo** (Kotlin + Jetpack Compose), com vídeo HLS ao
vivo via **Media3/ExoPlayer**, grade de câmeras, eventos, gravações, PTZ e
configuração de servidor.

## Como compilar o APK

1. Instale o **Android Studio** (Ladybug ou mais recente):
   https://developer.android.com/studio
2. Abra a pasta `android/` do projeto (`File > Open`);
3. Aguarde o **Gradle Sync** terminar (baixa as dependências na primeira vez);
4. Conecte um celular com *Depuração USB* ativa ou configure um emulador;
5. `Run > Run 'app'` para instalar direto no aparelho;
6. Para gerar o APK compartilhável: `Build > Build Bundle(s)/APK(s) > Build APK(s)`
   - o arquivo fica em `android/app/build/outputs/apk/debug/app-debug.apk`.

### APK de lançamento (assinado)

`Build > Generate Signed Bundle / APK > APK` - crie um keystore (o próprio
assistente guia), gere o `app-release.apk` e instale no aparelho.

## Usando o app

1. Na primeira abertura, vá em **Ajustes**;
2. Informe o **endereço do servidor**, ex.: `http://192.168.1.10:8000`;
3. Se o servidor usa **token** (`--token`), preencha o campo
   **Token de acesso** com o mesmo valor;
4. Toque em **Salvar e testar conexão** - deve aparecer o resumo do servidor;
5. Volte ao **Painel**: as câmeras aparecem em grade com vídeo ao vivo;
   toque em uma para abrir em tela cheia (com PTZ quando a câmera suporta).

## Requisitos

- Android **7.0+** (minSdk 24);
- Celular na **mesma rede** do servidor (ou VPN - veja abaixo).

## Acesso de fora de casa

O app fala HTTP direto com o servidor OrangeView. Para usar fora da sua rede:

- **VPN (recomendado)**: WireGuard ou Tailscale no servidor e no celular;
  depois use o IP da VPN em *Ajustes*;
- **Exposição direta**: encaminhe a porta 8000 no roteador **e** ative o
  servidor com `--token`. Nunca exponha sem token em roteador de operadora.

## Estrutura do código

```
android/app/src/main/java/com/orangeview/app/
├── MainActivity.kt     # navegação inferior (Painel/Eventos/Gravações/Ajustes)
├── Api.kt              # Retrofit: câmeras, eventos, gravações, PTZ, health
├── Format.kt           # helpers de data/tamanho/URL
└── ui/
    ├── Theme.kt            # tema escuro laranja (Material3)
    ├── DashboardScreen.kt  # grade HLS ao vivo
    ├── PlayerScreen.kt     # tela cheia + teclado PTZ + áudio
    ├── EventsScreen.kt     # eventos com miniaturas
    ├── RecordingsScreen.kt # gravações com player MP4
    └── ConfigScreen.kt     # endereço do servidor + saúde
```
