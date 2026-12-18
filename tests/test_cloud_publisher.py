"""Testes unitários do publicador automático em nuvem (Caminho A)."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from src.agents import cloud_publisher as cp


def test_parse_youtube_package_text_extracts_title_and_description() -> None:
    raw = (
        "TÍTULO (Shorts):\n"
        "Como o MASP Sustenta 74m Sem Pilares #shorts\n\n"
        "DESCRIÇÃO:\n"
        "Explicação estrutural completa.\n\n"
        "#arquitetura #shorts"
    )
    title, desc = cp.parse_youtube_package_text(raw, fallback_title="fallback")
    assert title == "Como o MASP Sustenta 74m Sem Pilares #shorts"
    assert "Explicação estrutural completa." in desc


def test_parse_youtube_package_text_truncates_title_at_100_chars() -> None:
    long_title = "A" * 130
    raw = f"TÍTULO (Shorts):\n{long_title}\n\nDESCRIÇÃO:\nTexto"
    title, desc = cp.parse_youtube_package_text(raw, fallback_title="fallback")
    assert len(title) == 100
    assert desc == "Texto"


def test_build_atempo_chain_supports_high_speed_factors() -> None:
    single = cp.build_atempo_chain(1.45)
    assert single == "atempo=1.450000"

    chained = cp.build_atempo_chain(2.5)
    assert chained == "atempo=2.000000,atempo=1.250000"


def test_detect_configured_platforms_checks_required_keys() -> None:
    assert cp.detect_configured_platforms({}) == []

    env = {
        "YOUTUBE_CLIENT_ID": "cid",
        "YOUTUBE_CLIENT_SECRET": "csec",
        "YOUTUBE_REFRESH_TOKEN": "rtok",
        "IG_USER_ID": "123",
        "IG_ACCESS_TOKEN": "tok",
        "IG_MEDIA_RELAY_REPO": "user/relay",
        "TIKTOK_CLIENT_KEY": "k",
        "TIKTOK_CLIENT_SECRET": "s",
        "TIKTOK_REFRESH_TOKEN": "r",
    }
    assert cp.detect_configured_platforms(env) == ["youtube", "instagram", "tiktok"]


def test_load_and_save_published_history_roundtrip(tmp_path: Path) -> None:
    hist_path = tmp_path / "published_history.json"
    assert cp.load_published_history(hist_path) == {"artifacts": {}, "slugs": []}

    payload = {
        "artifacts": {"999": {"youtube": {"id": "yt1", "at": "2026-12-11T12:00:00+00:00"}}},
        "slugs": ["tema-b", "tema-a", "tema-a"],
    }
    cp.save_published_history(payload, hist_path)
    loaded = cp.load_published_history(hist_path)
    assert loaded["slugs"] == ["tema-a", "tema-b"]
    assert loaded["artifacts"]["999"]["youtube"]["id"] == "yt1"


def test_run_cloud_publisher_saves_partial_progress_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    history_path = tmp_path / "published_history.json"
    cp.save_published_history({"artifacts": {}, "slugs": []}, history_path)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("novo-monumento/output/reel.mp4", b"fake-mp4")
        zf.writestr("novo-monumento/publish_package/cover.png", b"fake-png")
        zf.writestr(
            "novo-monumento/publish_package/youtube_shorts.txt",
            "TÍTULO (Shorts):\nNovo Monumento #shorts\n\nDESCRIÇÃO:\nTexto",
        )
        zf.writestr("novo-monumento/publish_package/instagram_reels.txt", "Legenda IG")
        zf.writestr("novo-monumento/publish_package/tiktok.txt", "Legenda TT")
    zip_bytes = buf.getvalue()

    monkeypatch.setenv("YOUTUBE_CLIENT_ID", "cid")
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET", "csec")
    monkeypatch.setenv("YOUTUBE_REFRESH_TOKEN", "rtok")
    monkeypatch.setenv("IG_USER_ID", "ig1")
    monkeypatch.setenv("IG_ACCESS_TOKEN", "igtok")
    monkeypatch.setenv("IG_MEDIA_RELAY_REPO", "user/media")

    def fake_get(url: str, **kwargs):
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        if url.endswith("/actions/artifacts"):
            resp.json.return_value = {
                "artifacts": [
                    {
                        "id": 4242,
                        "name": "video-fabrica-virais-21",
                        "expired": False,
                        "created_at": "2026-12-12T10:00:00Z",
                    }
                ]
            }
        elif url.endswith("/zip"):
            resp.content = zip_bytes
        return resp

    monkeypatch.setattr(cp.requests, "get", fake_get)
    monkeypatch.setattr(cp, "publish_youtube_short", lambda **kwargs: "yt_ok_123")

    def fail_ig(**kwargs):
        raise cp.CloudPublishError("Falha simulada IG")

    monkeypatch.setattr(cp, "publish_instagram_reel", fail_ig)

    summary = cp.run_cloud_publisher(
        repo="user/fabrica-dark",
        github_token="gh_tok",
        max_videos=1,
        min_run_number=20,
        history_path=history_path,
    )

    assert summary["processed"] == 1
    assert summary["results"][0]["published"]["youtube"]["id"] == "yt_ok_123"
    assert summary["results"][0]["published"]["youtube"]["publish_at"].endswith("Z")
    assert "Falha simulada IG" in summary["results"][0]["errors"]["instagram"]

    saved = json.loads(history_path.read_text(encoding="utf-8"))
    assert saved["artifacts"]["4242"]["youtube"]["id"] == "yt_ok_123"
    assert "publish_at" in saved["artifacts"]["4242"]["youtube"]
    assert "instagram" not in saved["artifacts"]["4242"]
    assert "novo-monumento" not in saved["slugs"]


def test_next_youtube_publish_at_iso_picks_free_brt_slot() -> None:
    slots = cp.parse_brt_slots("12:00,16:30,20:30")
    assert slots == [(12, 0), (16, 30), (20, 30)]

    # 2026-12-16 14:40 UTC = 11:40 BRT -> 12:00 BRT tem apenas 20 min de folga (< 30 min), pula para 16:30 BRT (19:30 UTC)
    now = datetime(2026, 12, 16, 14, 40, tzinfo=timezone.utc)
    history = {
        "artifacts": {
            "1": {"youtube": {"publish_at": "2026-12-16T19:30:00Z"}},
        }
    }
    picked = cp.next_youtube_publish_at_iso(history=history, now_utc=now)
    # 16:30 BRT já reservado, próximo slot livre é 20:30 BRT = 23:30 UTC
    assert picked == "2026-12-16T23:30:00Z"


def test_resolve_instagram_graph_base_handles_both_token_types() -> None:
    assert cp.resolve_instagram_graph_base("IGAAJ123abc") == "https://graph.instagram.com"
    assert cp.resolve_instagram_graph_base("EAAB123abc") == "https://graph.facebook.com"


def test_publish_youtube_short_blocks_wrong_channel_before_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    video_path = tmp_path / "reel.mp4"
    video_path.write_bytes(b"mp4-bytes")
    pkg = cp.ArtifactPackage(
        artifact_id=1,
        artifact_name="video-1",
        run_number=21,
        slug="tema-1",
        created_at="2026-12-17T00:00:00Z",
        video_path=video_path,
        cover_path=None,
        youtube_title="Titulo",
        youtube_description="Descricao",
        instagram_caption="",
        tiktok_caption="",
    )

    monkeypatch.setattr(cp, "_refresh_youtube_access_token", lambda *a: "acc_tok")

    def fake_get(url: str, **kwargs):
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        resp.json.return_value = {
            "items": [{"id": "UC_CANAL_ERRADO", "snippet": {"title": "Canal Pessoal"}}]
        }
        return resp

    post_called = False

    def fail_if_upload_called(*args, **kwargs):
        nonlocal post_called
        post_called = True
        raise AssertionError("videos.insert não deveria ser chamado para canal errado")

    monkeypatch.setattr(cp.requests, "get", fake_get)
    monkeypatch.setattr(cp.requests, "post", fail_if_upload_called)

    with pytest.raises(cp.CloudPublishError, match="UC_DESTINO"):
        cp.publish_youtube_short(
            pkg=pkg,
            client_id="cid",
            client_secret="csec",
            refresh_token="rtok",
            expected_channel_id="UC_DESTINO",
        )
    assert post_called is False


def test_verify_youtube_channel_accepts_expected_and_rejects_missing_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_get_ok(url: str, **kwargs):
        resp = MagicMock()
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        resp.json.return_value = {
            "items": [{"id": "UC_DESTINO", "snippet": {"title": "Canal Certo"}}]
        }
        return resp

    monkeypatch.setattr(cp.requests, "get", fake_get_ok)
    ch_id, title = cp.verify_youtube_channel("acc_tok", "UC_DESTINO")
    assert ch_id == "UC_DESTINO"
    assert title == "Canal Certo"

    def fake_get_403(url: str, **kwargs):
        resp = MagicMock()
        resp.status_code = 403
        return resp

    monkeypatch.setattr(cp.requests, "get", fake_get_403)
    with pytest.raises(cp.CloudPublishError, match="youtube.readonly"):
        cp.verify_youtube_channel("acc_tok", "UC_DESTINO")
