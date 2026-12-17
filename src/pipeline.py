"""Orquestrador CLI do pipeline local de curiosidades de arquitetura."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.agents.editor import run_editor
from src.agents.miner import record_topic_history, run_miner
from src.agents.narrator import VoiceEngine, run_narrator
from src.agents.publisher import run_publisher
from src.agents.researcher import run_researcher
from src.agents.scriptwriter import run_scriptwriter
from src.agents.svg_animator import run_svg_animator
from src.config import (
    CURATED_TOPICS,
    DEFAULT_GEMINI_MODEL,
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_VOICE_ENGINE,
    JOBS_DIR,
)
from src.llm import LLMProvider, create_llm_client
from src.schemas import slugify


def execute_job(
    topic: str,
    model: str | None = None,
    llm_provider: LLMProvider = "auto",
    voice_engine: VoiceEngine = DEFAULT_VOICE_ENGINE,
    voice_name: str | None = None,
    skip_render: bool = False,
    refresh: bool = False,
    jobs_dir: Path = JOBS_DIR,
) -> Path:
    """Executa toda a cadeia de agentes para um tema e retorna o caminho do MP4."""
    slug = slugify(topic)
    job_dir = Path(jobs_dir) / slug
    job_dir.mkdir(parents=True, exist_ok=True)

    llm = create_llm_client(provider=llm_provider, model=model)
    print(f"[1/7] Verificando LLM ({llm_provider} -> {llm.model})...")
    llm.check_health()

    print(f"[2/7] Pesquisador & BiRefNet coletando fatos e recortes: {topic}")
    dossier = run_researcher(topic, job_dir=job_dir, llm=llm, refresh=refresh)
    print(f"      -> {len(dossier.facts)} fatos, {len(dossier.assets)} imagens ({dossier.sources[0] if dossier.sources else 'sem URL'}).")

    print("[3/7] Roteirista & Revisor criando roteiro de 1min+ em cenas...")
    script = run_scriptwriter(dossier=dossier, job_dir=job_dir, llm=llm)

    print("[4/7] Animador SVG gerando diagramas customizados sob demanda...")
    has_cutouts = any(bool(a.cutout_filename) for a in dossier.assets)
    script = run_svg_animator(
        script=script,
        llm=llm,
        topic=dossier.topic,
        max_custom=2,
        has_cutouts=has_cutouts,
    )
    (job_dir / "script_plan.json").write_text(script.model_dump_json(indent=2), encoding="utf-8")
    total_words = sum(len(b.narration.split()) for b in script.beats)
    print(f"      -> {len(script.beats)} cenas animadas prontas ({total_words} palavras no roteiro).")

    print(f"[5/7] Narrador ({voice_engine}), Lip-Sync e faster-whisper...")
    voiceover_path, beat_ranges, captions = run_narrator(
        script=script,
        job_dir=job_dir,
        voice_engine=voice_engine,
        voice_name=voice_name,
    )
    total_dur_sec = (beat_ranges[-1][1] / 1000.0) if beat_ranges else 0.0
    print(
        f"      -> Áudio salvo em {voiceover_path.name} ({total_dur_sec:.1f}s), "
        f"{len(captions)} palavras alinhadas."
    )

    print("[6/7] Editor programático & SFX preparando Remotion...")
    output_mp4 = run_editor(
        slug=slug,
        job_dir=job_dir,
        dossier=dossier,
        script=script,
        beat_ranges=beat_ranges,
        captions=captions,
        voiceover_path=voiceover_path,
        skip_render=skip_render,
    )

    if not skip_render:
        print("[7/7] Social Media & Crítico SEO revisando legendas, títulos e hashtags...")
        record = run_publisher(
            slug=slug,
            job_dir=job_dir,
            dossier=dossier,
            script=script,
            video_path=output_mp4,
            jobs_root=Path(jobs_dir),
            llm=llm,
        )
        record_topic_history(topic)
        print(f"      -> Kit revisado (SEO={record.seo_score}/100) em {record.package_dir}")

    return output_mp4


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Processa argumentos de linha de comando."""
    parser = argparse.ArgumentParser(
        description="Fábrica Virais — Pipeline Multi-Agente Documentário"
    )
    parser.add_argument("--topic", type=str, help="Tema viral ou curiosidade do vídeo.")
    parser.add_argument(
        "--suggest",
        action="store_true",
        help="Lista sugestões de temas virais de curiosidades.",
    )
    parser.add_argument(
        "--mine",
        action="store_true",
        help="Executa o Agente Minerador para descobrir 5 pautas atuais.",
    )
    parser.add_argument(
        "--auto",
        action="store_true",
        help="Minera uma pauta inédita e produz o vídeo automaticamente.",
    )
    parser.add_argument(
        "--pick-index",
        type=int,
        default=0,
        help="Índice da pauta selecionada entre as mineradas quando usando --auto.",
    )
    parser.add_argument(
        "--llm",
        type=str,
        choices=["auto", "ollama", "gemini"],
        default="auto",
        help="Provedor LLM: auto (usa Gemini se GEMINI_API_KEY existir), ollama ou gemini.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help=f"Modelo LLM (padrão: {DEFAULT_OLLAMA_MODEL} no Ollama, {DEFAULT_GEMINI_MODEL} no Gemini).",
    )
    parser.add_argument(
        "--voice-engine",
        type=str,
        choices=["kokoro", "edge", "piper"],
        default=DEFAULT_VOICE_ENGINE,
        help=f"Motor de voz TTS (padrão: {DEFAULT_VOICE_ENGINE}).",
    )
    parser.add_argument(
        "--voice",
        type=str,
        default=None,
        help="Nome da voz (ex: pm_alex, pf_dora no Kokoro; pt-BR-AntonioNeural no Edge).",
    )
    parser.add_argument(
        "--skip-render",
        action="store_true",
        help="Para após gerar áudio, legendas e render_props.json sem chamar Remotion.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Refaz a pesquisa e o download de imagens ignorando cache anterior.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada principal do pipeline."""
    args = parse_args(argv)

    if args.suggest:
        print("Sugestões de temas para o canal de arquitetura:")
        for idx, item in enumerate(CURATED_TOPICS, start=1):
            print(f"  {idx}. {item}")
        return 0

    if args.mine:
        llm = create_llm_client(provider=args.llm, model=args.model)
        llm.check_health()
        mined = run_miner(llm=llm, jobs_dir=JOBS_DIR, count=5)
        print("Pautas mineradas (salvas em jobs/mined_topics.json):")
        for idx, idea in enumerate(mined.ideas, start=1):
            print(f"  {idx}. {idea.topic} [{idea.suggested_drawing}] — {idea.hook_angle}")
        return 0

    topic = args.topic
    if args.auto and not topic:
        llm = create_llm_client(provider=args.llm, model=args.model)
        llm.check_health()
        need_count = max(5, args.pick_index + 1)
        mined = run_miner(llm=llm, jobs_dir=JOBS_DIR, count=need_count)
        if not mined.ideas:
            print("Nenhuma pauta nova encontrada pelo Minerador.", file=sys.stderr)
            return 1
        chosen_idx = args.pick_index % len(mined.ideas)
        topic = mined.ideas[chosen_idx].topic
        print(f"[Minerador] Pauta escolhida (#{chosen_idx + 1}): {topic}")

    if not topic:
        print("Informe `--topic \"...\"`, `--mine`, `--auto` ou `--suggest`.", file=sys.stderr)
        return 2

    output_mp4 = execute_job(
        topic=topic,
        model=args.model,
        llm_provider=args.llm,
        voice_engine=args.voice_engine,
        voice_name=args.voice,
        skip_render=args.skip_render,
        refresh=args.refresh,
    )

    if args.skip_render:
        slug = slugify(topic)
        print(f"[CONCLUÍDO - SEM RENDER] Manifesto em: {Path(JOBS_DIR) / slug / 'render_props.json'}")
    else:
        print(f"[CONCLUÍDO] Vídeo final gerado em: {output_mp4}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
