# Fábrica Dark — Canal de Curiosidades de Engenharia & Arquitetura

- Suporta execução local (`Ollama` + `birefnet-general-lite`) e em nuvem (`Gemini API` `gemini-3.5-flash-lite` + `u2netp` + `GitHub Actions`).
- Agentes ativos: Pesquisador (`researcher.py` + `cutout.py`), Roteirista (`scriptwriter.py`), Animador SVG (`svg_animator.py`), Narrador/Lip-Sync (`narrator.py`), Editor (`editor.py` + `sfx.py`), Minerador (`miner.py`), Social Media (`publisher.py`) e Maestro (`maestro.py`).
- Padrão visual e narrativo obrigatório:
  - Apresentador principal único fixo em camada contínua: **Construtor** (`StickCharacter.tsx`), deslizando entre posições sem cortes bruscos.
  - Desenhos exclusivos por roteiro (`custom_svg` no `svg_animator.py` + `ArchitecturalDrawings.tsx`) com grade blueprint, vetores de força e rótulos curtos; nunca usar moldes genéricos quando houver fotos reais curadas da Wikipédia.
  - Narração em monólogo contínuo único (`en-US-BrianMultilingualNeural`), masterização FFmpeg (`PODCAST_AF_FILTER`), reconciliação PT-BR (`faster-whisper`) e trilha ambiente `sfx/ambient_bed.wav`.
- Preserve os contratos Pydantic em `src/schemas.py` sincronizados com `video-engine/src/types.ts` e valide alterações com `python -m pytest -q` e `npx.cmd tsc --noEmit`.
