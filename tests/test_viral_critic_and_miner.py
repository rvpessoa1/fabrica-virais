"""Testes do Minerador Viral em tempo real e Crítico de SEO/Hashtags."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.agents import miner, seo_critic
from src.agents.publisher import run_publisher
from src.schemas import MediaAsset, ResearchDossier, SceneBeat, ScriptPlan


def test_google_trends_rss_parser_reads_titles(monkeypatch: pytest.MonkeyPatch) -> None:
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel>
      <item><title>Cometa Atlas</title></item>
      <item><title>Bateria Solida Toyota</title></item>
    </channel></rss>"""
    resp = MagicMock()
    resp.raise_for_status = MagicMock()
    resp.text = rss_xml
    monkeypatch.setattr(miner.requests, "get", lambda *a, **k: resp)

    trends = miner._fetch_google_trends_br(limit=5)
    assert trends == ["Cometa Atlas", "Bateria Solida Toyota"]


def test_seo_critic_removes_spam_hashtags_and_fixes_midword_cut() -> None:
    dossier = ResearchDossier(
        topic="Como a sonda Voyager 1 envia dados a 24 bilhões de km",
        summary="A sonda mais distante da humanidade segue transmitindo sinais desde 1977.",
        facts=["Lançada em 1977 pela NASA"],
        assets=[
            MediaAsset(
                filename="asset_01.jpg",
                title="Voyager.jpg",
                source_url="https://commons.wikimedia.org/wiki/File:Voyager.jpg",
                author="NASA",
                license_name="Public domain",
            )
        ],
    )
    script = ScriptPlan(
        topic_title="Voyager 1",
        beats=[
            SceneBeat(
                id="b1",
                section_label="HOOK",
                visual_style="ken_burns",
                headline="SONDA NO ESPAÇO",
                narration="A Voyager 1 ainda envia dados a vinte e quatro bilhões de quilômetros com energia mínima.",
            )
        ],
        seo_title="Você sabia que a Voyager 1 ainda manda dados incríveis do espaço interestelar profundo até hoje",
        seo_description=(
            "Descubra como a sonda espacial Voyager 1 lançada em 1977 continua funcionando até hoje "
            "a bilhões de quilômetros enviando sinais para a NASA."
        ),
        hashtags=["#fyp", "#viral", "#foryou", "#voyager1", "#espaco"],
    )

    report = seo_critic.critique_and_revise_social_package(script=script, dossier=dossier, llm=None)
    assert report.approved is True
    assert report.final_score >= 75
    assert "#shorts" in report.youtube_title.lower()
    assert len(report.youtube_title) <= 100
    assert "#fyp" not in report.hashtags
    assert "#viral" not in report.hashtags
    assert len(report.tiktok_caption) <= 150
    assert "ARQUITETURA" not in report.instagram_caption


def test_verify_or_repair_publish_package_creates_review_json(tmp_path: Path) -> None:
    pkg_dir = tmp_path / "publish_package"
    pkg_dir.mkdir(parents=True)
    (pkg_dir / "youtube_shorts.txt").write_text(
        "TÍTULO (Shorts):\nTítulo enorme que seria cortado errado no meio da palavra importante #shorts\n\n"
        "DESCRIÇÃO:\nTexto breve.\n\n#fyp #viral",
        encoding="utf-8",
    )
    (pkg_dir / "instagram_reels.txt").write_text("Legenda teste no instagram #fyp #espaco", encoding="utf-8")
    (pkg_dir / "tiktok.txt").write_text("Legenda curta do tiktok sobre cometa #viral #astronomia", encoding="utf-8")

    report = seo_critic.verify_or_repair_publish_package(pkg_dir, slug="cometa-atlas")
    assert report.approved is True
    assert (pkg_dir / "seo_review.json").exists()
    saved = json.loads((pkg_dir / "seo_review.json").read_text(encoding="utf-8"))
    assert saved["approved"] is True
    assert "#fyp" not in saved["hashtags"]
    assert "#viral" not in saved["hashtags"]


def test_run_publisher_writes_seo_review(tmp_path: Path) -> None:
    job_dir = tmp_path / "job"
    job_dir.mkdir(parents=True)
    video = tmp_path / "reel.mp4"
    video.write_bytes(b"fake")
    dossier = ResearchDossier(topic="Efeito Zeigarnik", summary="Mente humana", facts=["Estudo 1927"])
    script = ScriptPlan(
        topic_title="Efeito Zeigarnik",
        beats=[
            SceneBeat(
                id="b1",
                section_label="HOOK",
                visual_style="ken_burns",
                headline="MENTE EM LOOP",
                narration="Por que não esquecemos tarefas.",
            )
        ],
        seo_title="Por que sua mente não esquece tarefas inacabadas",
        seo_description="O estudo clássico de psicologia que explica o efeito Zeigarnik.",
        hashtags=["#psicologia", "#curiosidades", "#fyp"],
    )

    rec = run_publisher(slug="efeito-zeigarnik", job_dir=job_dir, dossier=dossier, script=script, video_path=video, jobs_root=tmp_path)
    assert rec.seo_approved is True
    assert rec.seo_score >= 75
    assert (Path(rec.package_dir) / "seo_review.json").exists()
