"""Agente 7: Social Media & Crítico SEO — revisa títulos, legendas e hashtags antes de empacotar."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from src.agents.seo_critic import critique_and_revise_social_package
from src.config import JOBS_DIR
from src.llm import JsonLLMClient
from src.schemas import ResearchDossier, ScriptPlan


class PublishRecord(BaseModel):
    """Registro de vídeo empacotado e revisado para distribuição multiplataforma."""

    slug: str
    topic_title: str
    video_path: str
    cover_path: str | None = None
    package_dir: str
    seo_score: int = 0
    seo_approved: bool = False
    status: str = "ready_for_upload"
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))


def _extract_cover_frame(video_path: Path, cover_path: Path) -> Path | None:
    """Extrai frame de capa em 1.2s usando FFmpeg para YouTube/Reels/TikTok."""
    if not video_path.exists():
        return None
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None

    cover_path.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-nostdin",
            "-ss",
            "00:00:01.2",
            "-i",
            str(video_path),
            "-vframes",
            "1",
            "-q:v",
            "2",
            str(cover_path),
        ],
        capture_output=True,
        check=False,
    )
    return cover_path if proc.returncode == 0 and cover_path.exists() else None


def run_publisher(
    slug: str,
    job_dir: Path,
    dossier: ResearchDossier,
    script: ScriptPlan,
    video_path: Path,
    jobs_root: Path = JOBS_DIR,
    llm: JsonLLMClient | None = None,
) -> PublishRecord:
    """Critica/revisa legendas, títulos e hashtags, extrai capa e atualiza `publish_queue.json`."""
    pkg_dir = job_dir / "publish_package"
    pkg_dir.mkdir(parents=True, exist_ok=True)

    cover = _extract_cover_frame(video_path, pkg_dir / "cover.png")
    review = critique_and_revise_social_package(script=script, dossier=dossier, llm=llm)

    yt_text = (
        f"TÍTULO (Shorts):\n{review.youtube_title}\n\n"
        f"DESCRIÇÃO:\n{review.youtube_description}\n"
    )
    (pkg_dir / "youtube_shorts.txt").write_text(yt_text, encoding="utf-8")
    (pkg_dir / "instagram_reels.txt").write_text(review.instagram_caption, encoding="utf-8")
    (pkg_dir / "tiktok.txt").write_text(review.tiktok_caption, encoding="utf-8")
    (pkg_dir / "seo_review.json").write_text(review.model_dump_json(indent=2), encoding="utf-8")

    record = PublishRecord(
        slug=slug,
        topic_title=script.topic_title,
        video_path=str(video_path),
        cover_path=str(cover) if cover else None,
        package_dir=str(pkg_dir),
        seo_score=review.final_score,
        seo_approved=review.approved,
    )

    queue_file = jobs_root / "publish_queue.json"
    existing: list[dict] = []
    if queue_file.exists():
        try:
            existing = json.loads(queue_file.read_text(encoding="utf-8"))
        except Exception:
            existing = []

    filtered = [item for item in existing if item.get("slug") != slug]
    filtered.append(record.model_dump())
    queue_file.write_text(json.dumps(filtered, indent=2, ensure_ascii=False), encoding="utf-8")
    return record
