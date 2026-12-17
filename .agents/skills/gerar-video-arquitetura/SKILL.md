---
name: gerar-video-arquitetura
description: >-
  Gera vídeos verticais (1080x1920, 30 fps, >= 60s) para canal dark de curiosidades
  de engenharia e arquitetura usando o padrão validado (Cristo Redentor): pesquisa curada
  anti-homônimo, roteiro técnico profundo, desenhos SVG exclusivos por roteiro, Construtor
  como apresentador único contínuo, narração contínua Edge Multilingual + FFmpeg e
  execução local (Ollama) ou em nuvem (Gemini + GitHub Actions). Use sempre que o
  usuário pedir novos vídeos, ajustes visuais ou geração na nuvem para a Fábrica Dark.
---

# Gerar Vídeo de Curiosidades de Engenharia & Arquitetura (Padrão Validado)

Workspace do projeto: `C:\Users\Rafael Vinícius\.gemini\antigravity\scratch\fabrica-dark`

Use este runbook para gerar, ajustar ou validar vídeos curtos verticais (`1080x1920`, `30 fps`, `>= 60s`) tanto localmente quanto direto na nuvem via GitHub Actions.

## Padrão Ouro (Aprovado em Produção)

1. **Pesquisa Curada & Anti-Homônimo (`src/agents/researcher.py` + `src/agents/cutout.py`)**
   - Busca Wikipédia PT + EN priorizando correspondência exata de título e local (`score_wikipedia_hit`) e extraindo seções de engenharia/estrutura (`extract_prioritized_facts`).
   - Coleta fotos curadas diretamente dos artigos verificados (`_fetch_wikipedia_page_images`), rejeita scans/mapas/bandeiras (`is_usable_photo_title`), evita duplicatas por acento (`normalize_asset_title`) e redimensiona para até `1440px` (`RGB`).
   - Recorte 2.5D automático de até `3` imagens: usa `u2netp` (`~473 MB` RAM) em CI/nuvem (`CI=true` / `GITHUB_ACTIONS=true`) e `birefnet-general-lite` localmente.

2. **Roteiro Técnico Profundo (`src/agents/scriptwriter.py`)**
   - Pipeline em 2 estágios (`_RetentionOutline` -> `_FlatScriptPlan`) + auditoria (`diagnose_script_issues`) contra clichês (`"Você sabia"`), enchimento turístico raso e repetições (`has_excessive_repetition`).
   - `10` a `12` cenas únicas (`195–255` palavras faladas em português natural), explicando materiais, cargas, dimensões, engenheiros e mecanismos físicos reais do dossiê, com números e unidades por extenso (`expand_spoken_numbers`).
   - `headline` (`2–4` palavras) e `sublabel` (`2–3` palavras) curtos em caixa alta.

3. **Desenhos Técnicos Exclusivos por Roteiro (`src/agents/svg_animator.py` + `ArchitecturalDrawings.tsx`)**
   - Proibido exibir moldes genéricos (`construction_blocks`, `floor_plan`, `arch_load`) ou diagramas de outra obra quando há fotos reais.
   - Até `2` cenas técnicas (`RE-HOOK`, `ENGENHARIA`, `COBERTURA`, `PROJETO`) recebem diagramas vetoriais `custom_svg` elaborados para aquela cena (grade blueprint, silhueta da obra, armação azul tracejada, vetores de força/vento `markerEnd` e cotas curtas `text`). Cenas restantes exibem fotos reais ou recortes 2.5D.

4. **Apresentador Único Contínuo & Transições (`ArchitectureReel.tsx` + `StickCharacter.tsx` + `SceneRenderer.tsx`)**
   - **Construtor** (`role: "construtor"`, capacete amarelo e colete laranja) é fixo em camada superior contínua, caminhando suavemente (`freio_longo` + `pose: "walk"`) entre `left`, `center` e `right`, variando `pose` e `expression` sem repetir consecutivas.
   - Cenas usam cross-dissolve de `15` frames e galeria multi-foto com troca suave a cada `96` frames.

5. **Narração Contínua & Áudio (`src/agents/narrator.py` + `src/agents/sfx.py`)**
   - Voz padrão: `edge` com **`en-US-BrianMultilingualNeural`** sintetizada em **monólogo contínuo único** (zero cortes robóticos entre frases), masterizada via FFmpeg (`PODCAST_AF_FILTER`), alinhada por `faster-whisper` (`small`) com reconciliação ortográfica PT-BR e trilha sutil `sfx/ambient_bed.wav` (`0.075`).

6. **Motores LLM (`src/llm/`)**
   - `--llm auto`: usa **Gemini API** (`gemini-3.5-flash-lite` com fallback rápido para `503`/`429`) quando `GEMINI_API_KEY` estiver definida, ou **Ollama** (`qwen2.5:7b`) localmente.

## Fluxo de Execução & Validação

1. **Testes e compilação antes de gerar ou enviar ao GitHub:**
   ```powershell
   cd "C:\Users\Rafael Vinícius\.gemini\antigravity\scratch\fabrica-dark"
   .\.venv\Scripts\python.exe -m pytest -q
   cd video-engine; npx.cmd tsc --noEmit
   ```
2. **Gerar vídeo completo com Gemini (rápido) ou Ollama (100% local):**
   ```powershell
   .\.venv\Scripts\python.exe -m src.pipeline --llm auto --topic "<TEMA REAL DA OBRA>"
   ```
   Use `--skip-render` para inspecionar `script_plan.json`, `voiceover.wav` (`>= 60s`) e renderizar frames chave (`npx.cmd remotion still ArchitectureReel ... --frame=...`) antes do MP4 final.
3. **Gerar direto na nuvem (PC desligado):**
   - Workflow em [.github/workflows/generate-video.yml](../../../.github/workflows/generate-video.yml) (`ubuntu-latest`, `GEMINI_API_KEY` em Secrets, `--concurrency=2`, entrega MP4 + capa + legendas em `Artifacts`).
   - Guia em [CLOUD.md](../../../CLOUD.md).
