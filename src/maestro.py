"""Agente 8: Maestro — gerencia fila de produção, lote noturno e relatório matinal."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Literal

import requests
from pydantic import BaseModel, Field

from src.agents.miner import run_miner
from src.agents.narrator import VoiceEngine
from src.config import DEFAULT_OLLAMA_MODEL, DEFAULT_VOICE_ENGINE, JOBS_DIR, OLLAMA_BASE_URL
from src.llm import LLMProvider, OllamaClient, create_llm_client
from src.pipeline import execute_job
from src.schemas import slugify


class QueueItem(BaseModel):
    """Item da fila de produção gerenciada pelo Maestro."""

    topic: str
    slug: str
    status: Literal["pending", "completed", "failed"] = "pending"
    voice_engine: VoiceEngine = DEFAULT_VOICE_ENGINE
    model: str = DEFAULT_OLLAMA_MODEL
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    output_mp4: str | None = None
    error: str | None = None


def load_queue(queue_path: Path) -> list[QueueItem]:
    """Lê `jobs/queue.json` se existir."""
    if not queue_path.exists():
        return []
    raw = json.loads(queue_path.read_text(encoding="utf-8"))
    return [QueueItem.model_validate(item) for item in raw]


def save_queue(queue_path: Path, items: list[QueueItem]) -> None:
    """Salva `jobs/queue.json` formatado."""
    queue_path.parent.mkdir(parents=True, exist_ok=True)
    queue_path.write_text(
        json.dumps([item.model_dump() for item in items], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def enqueue_topic(
    topic: str,
    queue_path: Path,
    voice_engine: VoiceEngine = DEFAULT_VOICE_ENGINE,
    model: str = DEFAULT_OLLAMA_MODEL,
) -> QueueItem:
    """Adiciona um tema na fila caso ainda não exista."""
    items = load_queue(queue_path)
    slug = slugify(topic)
    for existing in items:
        if existing.slug == slug:
            return existing
    item = QueueItem(topic=topic, slug=slug, voice_engine=voice_engine, model=model)
    items.append(item)
    save_queue(queue_path, items)
    return item


def _ensure_ollama_running() -> subprocess.Popen[bytes] | None:
    """Inicia `ollama serve` temporariamente se não estiver respondendo."""
    try:
        requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2).raise_for_status()
        return None
    except requests.RequestException:
        proc = subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(15):
            time.sleep(1)
            try:
                requests.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=2).raise_for_status()
                return proc
            except requests.RequestException:
                continue
        return proc


def write_morning_report(items: list[QueueItem], report_path: Path) -> None:
    """Gera resumo para revisão matinal rápida."""
    completed = [i for i in items if i.status == "completed"]
    pending = [i for i in items if i.status == "pending"]
    failed = [i for i in items if i.status == "failed"]

    lines = [
        f"RELATÓRIO DO MAESTRO ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
        f"Concluídos: {len(completed)} | Pendentes: {len(pending)} | Falhas: {len(failed)}",
        "",
        "PRONTOS PARA APROVAÇÃO E PUBLICAÇÃO:",
    ]
    for i in completed[-10:]:
        lines.append(f"- {i.topic} -> {i.output_mp4}")
    if failed:
        lines.append("\nFALHAS:")
        for i in failed[-5:]:
            lines.append(f"- {i.topic}: {i.error}")

    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_maestro_once(
    jobs_dir: Path = JOBS_DIR,
    model: str | None = None,
    llm_provider: LLMProvider = "auto",
    voice_engine: VoiceEngine = DEFAULT_VOICE_ENGINE,
    skip_render: bool = False,
) -> QueueItem | None:
    """Executa 1 item pendente da fila (minerando pautas novas se estiver vazia)."""
    queue_path = jobs_dir / "queue.json"
    items = load_queue(queue_path)
    pending = [i for i in items if i.status == "pending"]

    llm = create_llm_client(provider=llm_provider, model=model)
    started_proc = _ensure_ollama_running() if isinstance(llm, OllamaClient) else None
    try:
        if not pending:
            llm.check_health()
            mined = run_miner(llm=llm, jobs_dir=jobs_dir, count=3)
            for idea in mined.ideas:
                enqueue_topic(idea.topic, queue_path, voice_engine=voice_engine, model=llm.model)
            items = load_queue(queue_path)
            pending = [i for i in items if i.status == "pending"]

        if not pending:
            return None

        target = pending[0]
        try:
            out_mp4 = execute_job(
                topic=target.topic,
                model=model or target.model,
                llm_provider=llm_provider,
                voice_engine=target.voice_engine,
                skip_render=skip_render,
            )
            target.status = "completed"
            target.output_mp4 = str(out_mp4)
            target.error = None
        except Exception as exc:
            target.status = "failed"
            target.error = str(exc)

        save_queue(queue_path, items)
        write_morning_report(items, jobs_dir / "morning_report.txt")
        return target
    finally:
        if started_proc is not None:
            started_proc.terminate()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Agente Maestro — Fila e Lote Noturno")
    parser.add_argument("--add", type=str, help="Adiciona tema na fila.")
    parser.add_argument("--status", action="store_true", help="Mostra fila atual.")
    parser.add_argument("--run-once", action="store_true", help="Executa o próximo tema pendente.")
    parser.add_argument("--model", type=str, default=DEFAULT_OLLAMA_MODEL)
    parser.add_argument("--voice-engine", choices=["kokoro", "edge", "piper"], default=DEFAULT_VOICE_ENGINE)
    parser.add_argument("--skip-render", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    queue_path = JOBS_DIR / "queue.json"

    if args.add:
        item = enqueue_topic(args.add, queue_path, voice_engine=args.voice_engine, model=args.model)
        print(f"Adicionado na fila: {item.topic} ({item.slug})")
        return 0

    if args.status:
        items = load_queue(queue_path)
        if not items:
            print("Fila vazia.")
            return 0
        for idx, item in enumerate(items, start=1):
            print(f"{idx}. [{item.status}] {item.topic} ({item.voice_engine})")
        return 0

    if args.run_once:
        res = run_maestro_once(
            jobs_dir=JOBS_DIR,
            model=args.model,
            voice_engine=args.voice_engine,
            skip_render=args.skip_render,
        )
        if res is None:
            print("Nenhum tema disponível para processar.")
            return 0
        print(f"Maestro finalizou '{res.topic}' -> status: {res.status}")
        return 0 if res.status == "completed" else 1

    print("Use `--add`, `--status` ou `--run-once`.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
