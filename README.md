# Fábrica Dark — Canal de Curiosidades de Arquitetura (100% Local & Custo Zero)

Pipeline automatizado e 100% local para produzir vídeos verticais (`1080×1920`) de **curiosidades, história e técnicas de arquitetura**, usando:

- **LLM Local:** [Ollama](https://ollama.com/) (`qwen2.5:7b` padrão com `32 GB RAM`; ou `qwen2.5:3b` leve)
- **Pesquisa, Imagens & Recorte 2.5D:** Wikipedia PT/EN + Wikimedia Commons + **BiRefNet** (`rembg` `birefnet-general-lite` local para recortar edifícios do fundo)
- **Narração Neural & Lip-Sync:** [Kokoro-82M ONNX](https://github.com/thewh1teagle/kokoro-onnx) (`pm_alex` / `pf_dora` local) ou `edge-tts` (`--voice-engine edge`) + envelope RMS por frame para boca animada
- **Biblioteca Visual, SFX & Animação:** Bonequinhos 2D em cenários 2.5D + plantas e cortes desenhados ao vivo (`library/index.html`, curvas Speed Graph em `video-engine/src/library/easing.ts`, SFX locais em `video-engine/public/sfx/`)
- **Legendas Palavra-a-Palavra:** `faster-whisper` local (`startMs` / `endMs` exatos)
- **Motor de Vídeo Programático:** [Remotion](https://www.remotion.dev/) + FFmpeg

---

## 1. Instalação Inicial (Windows)

> [!IMPORTANT]
> O ambiente verificado inicialmente possuía `GTX 1060 3GB` e `32 GB RAM`, mas ainda sem `Python`, `Node.js`, `FFmpeg` e `Ollama`. Execute o script abaixo no PowerShell para instalar tudo gratuitamente.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\setup.ps1
```

O script vai:
1. Instalar `Python 3.12`, `Node.js LTS`, `FFmpeg` e `Ollama` via `winget`.
2. Baixar o modelo local `qwen2.5:3b` no Ollama.
3. Criar `.venv`, instalar dependências Python e baixar a voz `pt_BR-faber-medium` para o Piper TTS.
4. Instalar as dependências Node/Remotion em `video-engine/`.

---

## 2. Pré-visualizar o Motor Visual (Sem Precisar de IA)

Mesmo antes de gerar um roteiro novo, você pode abrir o Remotion Studio com os dados de exemplo (*Cúpula do Panteão de Roma*):

```powershell
cd video-engine
npm run studio
```

Ou renderizar o vídeo de exemplo diretamente:

```powershell
cd video-engine
npx remotion render ArchitectureReel out/sample-panteao.mp4
```

---

## 3. Gerar um Vídeo Completo via Agentes Locais

Certifique-se de que o Ollama está rodando (`ollama serve`) e ative o ambiente virtual:

```powershell
.\.venv\Scripts\Activate.ps1
python -m src.pipeline --topic "Como o Panteão de Roma continua de pé há quase 2.000 anos"
```

### Opções úteis
- Listar sugestões de temas de arquitetura:
  ```powershell
  python -m src.pipeline --suggest
  ```
- Gerar roteiro, narração e legendas sem renderizar o MP4 final (útil para revisar antes):
  ```powershell
  python -m src.pipeline --topic "Por que os arranha-céus balançam de propósito" --skip-render
  ```
- Trocar modelo do Ollama:
  ```powershell
  python -m src.pipeline --topic "O segredo das catedrais góticas" --model gemma3:4b
  ```

---

## 4. Saída Gerada

Cada execução cria uma pasta em `jobs/<slug>/`:
- `research_dossier.json` — Fatos coletados e mídias baixadas do Wikimedia Commons
- `script_plan.json` — Roteiro em batidas + revisão automática + SEO
- `voiceover.wav` — Locução em português gerada offline
- `captions.json` — Timestamps por palavra (`text`, `startMs`, `endMs`)
- `render_props.json` — Manifesto completo consumido pelo Remotion
- `output/reel.mp4` — Vídeo vertical `1080×1920` pronto para YouTube Shorts, Reels e TikTok
- `output/seo_e_creditos.txt` — Título, descrição, hashtags e atribuições de imagem
