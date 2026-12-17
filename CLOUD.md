# Rodando a Fábrica Dark 100% na Nuvem (PC Desligado)

O projeto agora alterna automaticamente entre **Ollama (local)** e **Gemini API (nuvem)** sem precisar pagar nada no Free Tier.

## 1. Gerar sua chave gratuita da Gemini API
1. Acesse [Google AI Studio — API Keys](https://aistudio.google.com/apikey) com sua conta Google comum.
2. Clique em **Create API key** (não precisa cadastrar cartão de crédito no Free Tier).
3. Copie a chave gerada.

## 2. Subir para o GitHub e configurar o segredo
1. Crie um repositório no GitHub (pode ser privado ou público) e envie esta pasta (`fabrica-dark`).
   - `.gitignore` já ignora `.venv/`, `node_modules/`, `jobs/` e vídeos locais pesados.
2. No GitHub, abra **Settings → Secrets and variables → Actions → New repository secret**.
3. Crie o secret:
   - **Name:** `GEMINI_API_KEY`
   - **Secret:** cole sua chave do Google AI Studio.

## 3. Gerar vídeo direto pelo navegador ou celular
1. No GitHub, abra a aba **Actions → Gerar Video na Nuvem (Fabrica Dark)**.
2. Clique em **Run workflow**:
   - Preencha **topic** (ex.: `Como o Panteão de Roma continua de pé há quase 2.000 anos`), ou deixe vazio com `auto_mine = true` para o Minerador escolher uma pauta.
3. Aguarde ~5 a 8 minutos; ao terminar, baixe o pacote `video-fabrica-dark-*` em **Artifacts** contendo `reel.mp4`, `cover.png` e as legendas prontas para YouTube Shorts, Instagram Reels e TikTok.

## 4. Testar modo nuvem no terminal local (opcional)
```powershell
$env:GEMINI_API_KEY = "SUA_CHAVE"
.\.venv\Scripts\python.exe -m src.pipeline --llm gemini --topic "Como o Panteão de Roma continua de pé há quase 2.000 anos"
```
Quando `GEMINI_API_KEY` **não** estiver definida (ou usando `--llm ollama`), o pipeline continua usando seu **Ollama** local normalmente.
