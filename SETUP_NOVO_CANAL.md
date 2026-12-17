# Fábrica Virais — Estrutura Pronta Aguardando Novo Canal e Página

Este repositório (`fabrica-virais`) já está configurado com:
- **Minerador em tempo real (`src/agents/miner.py`):** consulta Google Trends Brasil RSS, artigos mais lidos da Wikipédia PT, Google News Ciência & Tech, Reddit em alta e buscas do YouTube.
- **Visual 100% documentário/cinematográfico (`video-engine/`):** sem boneco apresentador; foco em fotos reais com movimento, recortes `2.5D`, manchetes de alto contraste, legendas palavra por palavra e até 2 diagramas `custom_svg` sob demanda.
- **Agente Crítico & Revisor de SEO (`src/agents/seo_critic.py`):** critica, pontua e revisa **títulos, legendas e hashtags** antes de empacotar (`publish_package/seo_review.json`) e aplica gate obrigatório antes de qualquer postagem em nuvem (`cloud_publisher.py`).
- **Modo Espera Seguro (`generation_quota.json`):** `remaining` está em **`0`**, portanto os agendamentos `cron` pulam a geração sem gastar minutos até você criar o novo canal e a nova página.

## Como ativar quando criar o novo canal e a nova página

1. **Cadastre a chave de IA (`Settings → Secrets and variables → Actions`):**
   - `GEMINI_API_KEY` (pode reutilizar sua chave gratuita do Google AI Studio ou criar outra).
2. **Cadastre os Secrets do novo canal / página:**
   - **YouTube (novo canal):** `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN` (gerados autorizando a conta Google do novo canal).
   - **Instagram (nova página, quando quiser ativar):** `IG_USER_ID`, `IG_ACCESS_TOKEN`, `IG_MEDIA_RELAY_REPO`, `IG_MEDIA_RELAY_TOKEN`.
3. **Ative o piloto automático (`generation_quota.json`):**
   - Edite `generation_quota.json` trocando `"remaining": 0` para a quantidade desejada (ex.: `"remaining": 30`, `"status": "ativo"`).
   - Os workflows passarão a gerar `3` vídeos/dia (`08:15`, `13:15`, `18:15` BRT) e agendar automaticamente no YouTube (`12:00`, `16:30`, `20:30` BRT).
4. *(Opcional)* Teste antes rodando **Actions → Gerar Video Viral na Nuvem → Run workflow** manualmente.
