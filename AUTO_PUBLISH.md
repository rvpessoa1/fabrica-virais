# Publicação Automática em Nuvem (Caminho A — APIs Oficiais)

O workflow [.github/workflows/auto-publish.yml](.github/workflows/auto-publish.yml) roda automaticamente logo após **Gerar Video na Nuvem (Fabrica Dark)** concluir (ou nos horários `12:15` e `19:15` BRT), busca artefatos `video-fabrica-dark-*` ainda não postados, ajusta vídeos `> 90s` para Instagram Reels via FFmpeg e grava o resultado em `published_history.json` (`[skip ci]`).

> **Comportamento seguro:** cada rede só é ativada quando os respectivos **Secrets** existem em **Settings → Secrets and variables → Actions**. Redes sem secrets configurados são puladas sem erro.

---

## 1. YouTube Shorts (YouTube Data API v3)

Secrets necessários:
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN`
- `YOUTUBE_CHANNEL_ID` (ID `UC...` do canal novo; trava o upload para nunca publicar em outro canal da mesma conta Google)

Passo a passo:
1. No [Google Cloud Console](https://console.cloud.google.com/), crie/abra um projeto e ative a **YouTube Data API v3**.
2. Em **APIs e serviços → Credenciais → Criar credenciais → ID do cliente OAuth** (tipo *Aplicativo da Web*), adicione `https://developers.google.com/oauthplayground` como URI de redirecionamento autorizada.
3. Abra o [OAuth 2.0 Playground](https://developers.google.com/oauthplayground/):
   - Clique na engrenagem (canto superior direito) e marque **Use your own OAuth credentials** (cole `Client ID` e `Client secret`).
   - Selecione **os dois escopos**: `https://www.googleapis.com/auth/youtube.upload` e `https://www.googleapis.com/auth/youtube.readonly` -> **Authorize APIs** -> entre na conta Google e selecione explicitamente o canal novo desejado na lista de canais.
   - Clique em **Exchange authorization code for tokens** e copie o **`Refresh token`**.
4. Cadastre os Secrets no GitHub (`YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`, `YOUTUBE_CHANNEL_ID`).

---

## 2. Instagram Reels (Meta Graph API + Repositório Relay Público)

Secrets necessários:
- `IG_USER_ID` (ID numérico da conta Instagram Creator/Business)
- `IG_ACCESS_TOKEN` (Token de Usuário do Sistema ou Long-Lived Token com permissões `instagram_basic` e `instagram_content_publish`)
- `IG_MEDIA_RELAY_REPO` (ex.: `rvpessoa1/fabrica-dark-media` — um **repositório público vazio** auxiliar usado por 1–2 minutos só para gerar uma URL HTTPS pública enquanto a Meta baixa o vídeo e apagado logo em seguida)
- `IG_MEDIA_RELAY_TOKEN` (Personal Access Token fino com permissão `Contents: Write` no repositório relay público acima)

Passo a passo:
1. Crie no GitHub um repositório **público** vazio (ex.: `rvpessoa1/fabrica-dark-media`) com um `README.md`.
2. No Meta for Developers / Business Suite, gere um **System User Token** permanente para a Página vinculada ao `@curiosidades.arq` com `instagram_basic`, `instagram_content_publish` e `pages_read_engagement`.
3. Consulte o `IG_USER_ID` na Graph API (`GET /me/accounts?fields=instagram_business_account`) e salve os 4 Secrets no GitHub.

---

## 3. TikTok (TikTok Content Posting API)

Secrets necessários (escolha **um** dos dois modos):
- **Modo renovação automática (recomendado):** `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`, `TIKTOK_REFRESH_TOKEN`
- **Ou token temporário (expira em 24h):** `TIKTOK_ACCESS_TOKEN`

Observação sobre auditoria do TikTok:
- Apps **ainda não auditados** devem rodar com `tiktok_mode = inbox` (padrão do workflow: envia vídeo pronto para sua caixa de rascunhos/notificações do app TikTok) ou `tiktok_privacy = SELF_ONLY`.
- Após aprovar a revisão no TikTok Developers Portal, selecione `tiktok_mode = direct` e `PUBLIC_TO_EVERYONE`.

---

## 4. Testar antes de liberar no piloto automático

Em **Actions → Publicar Videos na Nuvem (Auto-Publish) → Run workflow**:
- Marque `dry_run = true` para verificar quais artefatos e plataformas estão detectados sem enviar nenhum vídeo real.
- `published_history.json` já vem preenchido com os 15 slugs anteriores (`runs #5`–`#19` e vídeos locais) para que **apenas novos vídeos** (`run >= 20`) sejam postados automaticamente.
