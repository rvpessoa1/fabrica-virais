"""Publicador em nuvem (Caminho A): identifica artefatos recentes no GitHub e posta nas redes."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from src.agents.seo_critic import verify_or_repair_publish_package
from src.config import ROOT_DIR

PUBLISHED_HISTORY_PATH = ROOT_DIR / "published_history.json"
DEFAULT_REELS_MAX_DURATION_SEC = 87.5
YOUTUBE_CHUNK_BYTES = 8 * 1024 * 1024
TIKTOK_CHUNK_BYTES = 10 * 1024 * 1024
META_GRAPH_VERSION = "v21.0"


class CloudPublishError(RuntimeError):
    """Erro operacional durante busca de artefatos ou publicação em redes."""


@dataclass(frozen=True)
class ArtifactPackage:
    """Pacote extraído de um artefato do GitHub Actions pronto para publicação."""

    artifact_id: int
    artifact_name: str
    run_number: int | None
    slug: str
    created_at: str
    video_path: Path
    cover_path: Path | None
    youtube_title: str
    youtube_description: str
    instagram_caption: str
    tiktok_caption: str


def load_published_history(path: Path = PUBLISHED_HISTORY_PATH) -> dict[str, Any]:
    """Carrega o histórico de artefatos e slugs já publicados."""
    if not path.exists():
        return {"artifacts": {}, "slugs": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"artifacts": {}, "slugs": []}
        artifacts = data.get("artifacts") if isinstance(data.get("artifacts"), dict) else {}
        slugs = data.get("slugs") if isinstance(data.get("slugs"), list) else []
        return {"artifacts": artifacts, "slugs": [str(s) for s in slugs if s]}
    except Exception:
        return {"artifacts": {}, "slugs": []}


def save_published_history(history: dict[str, Any], path: Path = PUBLISHED_HISTORY_PATH) -> None:
    """Persiste o histórico atualizado de publicações em JSON ordenado."""
    path.parent.mkdir(parents=True, exist_ok=True)
    slugs = sorted({str(s) for s in history.get("slugs", []) if s})
    payload = {"artifacts": history.get("artifacts", {}), "slugs": slugs}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def parse_youtube_package_text(raw: str, fallback_title: str) -> tuple[str, str]:
    """Extrai título (<= 100 chars) e descrição completa de `youtube_shorts.txt`."""
    cleaned = raw.strip()
    match = re.search(
        r"T[ÍI]TULO.*?:\s*\r?\n([^\r\n]+)\s*\r?\n\s*DESCRI[ÇC][ÃA]O:\s*\r?\n(.+)$",
        cleaned,
        flags=re.DOTALL,
    )
    if match:
        title = match.group(1).strip()[:100].strip()
        desc = match.group(2).strip()
        return title or fallback_title[:100], desc
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    title = (lines[0] if lines else fallback_title)[:100].strip()
    return title, cleaned


def probe_video_duration_sec(video_path: Path) -> float:
    """Mede a duração exata de um MP4 em segundos via `ffprobe`."""
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        raise CloudPublishError("`ffprobe` não encontrado no PATH para medir duração do vídeo.")
    proc = subprocess.run(
        [
            ffprobe_bin,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise CloudPublishError(f"Falha ao executar ffprobe em {video_path.name}.")
    try:
        return float(proc.stdout.strip())
    except ValueError as exc:
        raise CloudPublishError(f"Saída inválida do ffprobe: {proc.stdout!r}") from exc


def build_atempo_chain(factor: float) -> str:
    """Constrói cadeia válida de filtros `atempo` (cada estágio entre 0.5 e 2.0)."""
    if factor <= 0:
        raise ValueError("Fator de velocidade deve ser positivo.")
    stages: list[str] = []
    remaining = factor
    while remaining > 2.0:
        stages.append("atempo=2.000000")
        remaining /= 2.0
    while remaining < 0.5:
        stages.append("atempo=0.500000")
        remaining /= 0.5
    stages.append(f"atempo={remaining:.6f}")
    return ",".join(stages)


def prepare_reels_video(
    src_mp4: Path,
    out_mp4: Path,
    target_duration_sec: float = DEFAULT_REELS_MAX_DURATION_SEC,
) -> Path:
    """Ajusta o vídeo para `< 90s` preservando áudio/pitch caso exceda o limite do Reels."""
    duration = probe_video_duration_sec(src_mp4)
    if duration <= target_duration_sec + 1.0:
        shutil.copy2(src_mp4, out_mp4)
        return out_mp4

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise CloudPublishError("`ffmpeg` não encontrado no PATH para ajustar vídeo de Reels.")

    factor = duration / target_duration_sec
    pts_factor = 1.0 / factor
    atempo_chain = build_atempo_chain(factor)
    filter_complex = f"[0:v]setpts={pts_factor:.6f}*PTS[v];[0:a]{atempo_chain}[a]"

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-nostdin",
            "-i",
            str(src_mp4),
            "-filter_complex",
            filter_complex,
            "-map",
            "[v]",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "23",
            "-maxrate",
            "4000k",
            "-bufsize",
            "8000k",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
            str(out_mp4),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not out_mp4.exists():
        raise CloudPublishError("Falha ao re-encodar vídeo para o limite de 90s do Instagram Reels.")
    return out_mp4


def _github_headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def list_candidate_artifacts(
    repo: str,
    github_token: str,
    prefix: str = "video-fabrica-virais-",
    min_run_number: int = 1,
    per_page: int = 50,
) -> list[dict[str, Any]]:
    """Lista artefatos válidos no GitHub ordenados do mais antigo para o mais novo."""
    url = f"https://api.github.com/repos/{repo}/actions/artifacts"
    resp = requests.get(
        url,
        headers=_github_headers(github_token),
        params={"per_page": per_page},
        timeout=30,
    )
    resp.raise_for_status()
    items = resp.json().get("artifacts", [])
    valid = []
    for item in items:
        name = str(item.get("name", ""))
        if not name.startswith(prefix) or item.get("expired"):
            continue
        run_num = None
        m = re.search(r"-(\d+)$", name)
        if m:
            run_num = int(m.group(1))
        if run_num is not None and run_num < min_run_number:
            continue
        valid.append({**item, "_run_number": run_num})
    valid.sort(key=lambda x: str(x.get("created_at", "")))
    return valid


def download_and_extract_artifact(
    repo: str,
    artifact: dict[str, Any],
    github_token: str,
    work_dir: Path,
) -> ArtifactPackage | None:
    """Baixa o ZIP de um artefato do GitHub Actions e extrai o pacote de publicação."""
    artifact_id = int(artifact["id"])
    artifact_name = str(artifact["name"])
    dl_url = f"https://api.github.com/repos/{repo}/actions/artifacts/{artifact_id}/zip"
    resp = requests.get(dl_url, headers=_github_headers(github_token), timeout=180, stream=True)
    resp.raise_for_status()

    extract_root = work_dir / f"artifact_{artifact_id}"
    extract_root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        zf.extractall(extract_root)

    mp4_files = list(extract_root.rglob("reel.mp4"))
    if not mp4_files:
        return None
    video_path = mp4_files[0]
    job_dir = video_path.parent.parent
    slug = job_dir.name

    pkg_dir = job_dir / "publish_package"
    cover_candidates = list(job_dir.rglob("cover.png"))
    cover_path = cover_candidates[0] if cover_candidates else None

    # Gate obrigatório pré-postagem: garante títulos, legendas e hashtags criticados e aprovados
    review = verify_or_repair_publish_package(pkg_dir=pkg_dir, slug=slug)

    return ArtifactPackage(
        artifact_id=artifact_id,
        artifact_name=artifact_name,
        run_number=artifact.get("_run_number"),
        slug=slug,
        created_at=str(artifact.get("created_at", "")),
        video_path=video_path,
        cover_path=cover_path,
        youtube_title=review.youtube_title,
        youtube_description=review.youtube_description,
        instagram_caption=review.instagram_caption,
        tiktok_caption=review.tiktok_caption,
    )


def _refresh_youtube_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    resp = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=30,
    )
    resp.raise_for_status()
    token = resp.json().get("access_token")
    if not token:
        raise CloudPublishError("Resposta OAuth do YouTube não retornou access_token.")
    return str(token)


def verify_youtube_channel(access_token: str, expected_channel_id: str) -> tuple[str, str]:
    """Confirma que o token OAuth pertence ao `expected_channel_id` antes do upload."""
    expected = expected_channel_id.strip()
    if not expected:
        return "", ""

    resp = requests.get(
        "https://www.googleapis.com/youtube/v3/channels",
        params={"part": "id,snippet", "mine": "true"},
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=30,
    )
    if resp.status_code in (401, 403):
        raise CloudPublishError(
            "Token OAuth do YouTube sem permissão de leitura do canal (youtube.readonly). "
            "Reautorize no OAuth Playground marcando youtube.upload + youtube.readonly."
        )
    resp.raise_for_status()

    items = resp.json().get("items") or []
    if not items:
        raise CloudPublishError("Nenhum canal encontrado para o token OAuth do YouTube.")

    channel = items[0]
    actual_id = str(channel.get("id") or "").strip()
    title = str((channel.get("snippet") or {}).get("title") or "").strip()
    if actual_id != expected:
        raise CloudPublishError(
            f"Canal YouTube incorreto: token autenticado em '{title}' ({actual_id}), "
            f"esperado '{expected}'. Reautorize o YOUTUBE_REFRESH_TOKEN no canal certo."
        )
    return actual_id, title


def publish_youtube_short(
    pkg: ArtifactPackage,
    client_id: str,
    client_secret: str,
    refresh_token: str,
    privacy_status: str = "public",
    publish_at_iso: str | None = None,
    category_id: str = "27",
    expected_channel_id: str | None = None,
) -> str:
    """Envia Short para o YouTube via Data API v3 (upload resumível) e retorna o `video_id`."""
    access_token = _refresh_youtube_access_token(client_id, client_secret, refresh_token)
    target_channel = (
        expected_channel_id
        if expected_channel_id is not None
        else os.environ.get("YOUTUBE_CHANNEL_ID", "")
    ).strip()
    if target_channel:
        ch_id, ch_title = verify_youtube_channel(access_token, target_channel)
        print(f"[AutoPublish] Canal YouTube verificado: {ch_title} ({ch_id})")
    file_size = pkg.video_path.stat().st_size

    status_body: dict[str, Any] = {
        "privacyStatus": "private" if publish_at_iso else privacy_status,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at_iso:
        status_body["publishAt"] = publish_at_iso

    metadata = {
        "snippet": {
            "title": pkg.youtube_title[:100],
            "description": pkg.youtube_description[:5000],
            "categoryId": category_id,
            "defaultLanguage": "pt-BR",
        },
        "status": status_body,
    }

    init_resp = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/mp4",
        },
        json=metadata,
        timeout=30,
    )
    init_resp.raise_for_status()
    upload_url = init_resp.headers.get("Location")
    if not upload_url:
        raise CloudPublishError("YouTube não retornou URL Location para upload resumível.")

    with pkg.video_path.open("rb") as fh:
        offset = 0
        while offset < file_size:
            chunk = fh.read(YOUTUBE_CHUNK_BYTES)
            end = offset + len(chunk) - 1
            put_resp = requests.put(
                upload_url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {offset}-{end}/{file_size}",
                    "Content-Type": "video/mp4",
                },
                data=chunk,
                timeout=180,
            )
            if put_resp.status_code in (200, 201):
                video_id = put_resp.json().get("id")
                return str(video_id)
            if put_resp.status_code != 308:
                put_resp.raise_for_status()
            offset += len(chunk)

    raise CloudPublishError("Upload resumível no YouTube terminou sem confirmação de ID.")


def _create_temp_github_release(
    relay_repo: str,
    gh_token: str,
    tag_name: str,
    files: dict[str, Path],
) -> tuple[int, dict[str, str]]:
    """Publica mídia temporária em uma GitHub Release pública para ingestão pelo Instagram."""
    headers = _github_headers(gh_token)
    rel_resp = requests.post(
        f"https://api.github.com/repos/{relay_repo}/releases",
        headers=headers,
        json={"tag_name": tag_name, "name": tag_name, "draft": False, "prerelease": True},
        timeout=30,
    )
    rel_resp.raise_for_status()
    rel_data = rel_resp.json()
    release_id = int(rel_data["id"])
    upload_base = str(rel_data["upload_url"]).split("{", 1)[0]

    urls: dict[str, str] = {}
    for asset_name, file_path in files.items():
        mime = "video/mp4" if asset_name.endswith(".mp4") else "image/png"
        up_resp = requests.post(
            upload_base,
            params={"name": asset_name},
            headers={**headers, "Content-Type": mime},
            data=file_path.read_bytes(),
            timeout=180,
        )
        up_resp.raise_for_status()
        urls[asset_name] = str(up_resp.json()["browser_download_url"])
    return release_id, urls


def _delete_temp_github_release(relay_repo: str, gh_token: str, release_id: int, tag_name: str) -> None:
    headers = _github_headers(gh_token)
    requests.delete(
        f"https://api.github.com/repos/{relay_repo}/releases/{release_id}",
        headers=headers,
        timeout=20,
    )
    requests.delete(
        f"https://api.github.com/repos/{relay_repo}/git/refs/tags/{tag_name}",
        headers=headers,
        timeout=20,
    )


def resolve_instagram_graph_base(ig_access_token: str) -> str:
    """Seleciona `graph.instagram.com` para tokens Instagram Login (`IG...`) ou `graph.facebook.com`."""
    override = os.environ.get("IG_GRAPH_BASE", "").strip().rstrip("/")
    if override:
        return override
    if ig_access_token.strip().startswith("IG"):
        return "https://graph.instagram.com"
    return "https://graph.facebook.com"


def publish_instagram_reel(
    pkg: ArtifactPackage,
    ig_user_id: str,
    ig_access_token: str,
    relay_repo: str,
    relay_token: str,
    work_dir: Path,
    poll_timeout_sec: int = 240,
) -> str:
    """Ajusta o vídeo `< 90s`, hospeda temporariamente no GitHub Release e publica no Reels."""
    graph_base = resolve_instagram_graph_base(ig_access_token)
    reels_mp4 = prepare_reels_video(pkg.video_path, work_dir / f"{pkg.slug}_reels.mp4")
    tag_name = f"tmp-ig-{pkg.artifact_id}-{int(time.time())}"
    upload_map: dict[str, Path] = {"reel.mp4": reels_mp4}
    if pkg.cover_path and pkg.cover_path.exists():
        upload_map["cover.png"] = pkg.cover_path

    release_id, urls = _create_temp_github_release(relay_repo, relay_token, tag_name, upload_map)
    try:
        container_payload: dict[str, Any] = {
            "media_type": "REELS",
            "video_url": urls["reel.mp4"],
            "caption": pkg.instagram_caption[:2200],
            "share_to_feed": "true",
            "access_token": ig_access_token,
        }
        if "cover.png" in urls:
            container_payload["cover_url"] = urls["cover.png"]

        create_resp = requests.post(
            f"{graph_base}/{META_GRAPH_VERSION}/{ig_user_id}/media",
            data=container_payload,
            timeout=30,
        )
        create_resp.raise_for_status()
        creation_id = str(create_resp.json()["id"])

        deadline = time.monotonic() + poll_timeout_sec
        status_code = "IN_PROGRESS"
        while time.monotonic() < deadline:
            poll_resp = requests.get(
                f"{graph_base}/{META_GRAPH_VERSION}/{creation_id}",
                params={"fields": "status_code,status", "access_token": ig_access_token},
                timeout=30,
            )
            poll_resp.raise_for_status()
            body = poll_resp.json()
            status_code = str(body.get("status_code", ""))
            if status_code == "FINISHED":
                break
            if status_code in ("ERROR", "EXPIRED"):
                raise CloudPublishError(f"Container Instagram falhou: {body}")
            time.sleep(10)

        if status_code != "FINISHED":
            raise CloudPublishError("Tempo esgotado aguardando processamento do Reel pela Meta.")

        pub_resp = requests.post(
            f"{graph_base}/{META_GRAPH_VERSION}/{ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": ig_access_token},
            timeout=30,
        )
        pub_resp.raise_for_status()
        return str(pub_resp.json()["id"])
    finally:
        _delete_temp_github_release(relay_repo, relay_token, release_id, tag_name)


def publish_tiktok_video(
    pkg: ArtifactPackage,
    access_token: str,
    mode: str = "inbox",
    privacy_level: str = "SELF_ONLY",
) -> str:
    """Envia vídeo ao TikTok via Content Posting API (`inbox` rascunho ou `direct`)."""
    file_size = pkg.video_path.stat().st_size
    chunk_size = min(file_size, TIKTOK_CHUNK_BYTES)
    total_chunks = max(1, (file_size + chunk_size - 1) // chunk_size)

    source_info = {
        "source": "FILE_UPLOAD",
        "video_size": file_size,
        "chunk_size": chunk_size,
        "total_chunk_count": total_chunks,
    }
    if mode == "direct":
        endpoint = "https://open.tiktokapis.com/v2/post/publish/video/init/"
        payload: dict[str, Any] = {
            "post_info": {
                "title": pkg.tiktok_caption[:150],
                "privacy_level": privacy_level,
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
            },
            "source_info": source_info,
        }
    else:
        endpoint = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
        payload = {"source_info": source_info}

    init_resp = requests.post(
        endpoint,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json=payload,
        timeout=30,
    )
    init_resp.raise_for_status()
    data = init_resp.json().get("data", {})
    upload_url = str(data.get("upload_url", ""))
    publish_id = str(data.get("publish_id", ""))
    if not upload_url or not publish_id:
        raise CloudPublishError("TikTok não retornou upload_url/publish_id válidos.")

    with pkg.video_path.open("rb") as fh:
        offset = 0
        while offset < file_size:
            chunk = fh.read(chunk_size)
            end = offset + len(chunk) - 1
            put_resp = requests.put(
                upload_url,
                headers={
                    "Content-Range": f"bytes {offset}-{end}/{file_size}",
                    "Content-Type": "video/mp4",
                },
                data=chunk,
                timeout=180,
            )
            put_resp.raise_for_status()
            offset += len(chunk)

    return publish_id


def _refresh_tiktok_access_token(client_key: str, client_secret: str, refresh_token: str) -> str:
    """Renova access_token do TikTok via refresh_token (tokens de acesso expiram em 24h)."""
    resp = requests.post(
        "https://open.tiktokapis.com/v2/oauth/token/",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": client_key,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=30,
    )
    resp.raise_for_status()
    token = resp.json().get("access_token")
    if not token:
        raise CloudPublishError("Resposta OAuth do TikTok não retornou access_token.")
    return str(token)


DEFAULT_YOUTUBE_SLOTS_BRT = "12:00,16:30,20:30"
BRT_TZ = timezone(timedelta(hours=-3))


def parse_brt_slots(slots_csv: str) -> list[tuple[int, int]]:
    """Converte string `HH:MM,HH:MM,...` em lista ordenada de horários locais BRT."""
    parsed: list[tuple[int, int]] = []
    for raw in slots_csv.split(","):
        item = raw.strip()
        if not item:
            continue
        hh_str, mm_str = item.split(":", 1)
        hh, mm = int(hh_str), int(mm_str)
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise ValueError(f"Horário inválido: {item!r}")
        parsed.append((hh, mm))
    if not parsed:
        raise ValueError("Informe ao menos um horário de agendamento.")
    return sorted(set(parsed))


def next_youtube_publish_at_iso(
    history: dict[str, Any],
    slots_csv: str = DEFAULT_YOUTUBE_SLOTS_BRT,
    now_utc: datetime | None = None,
    min_lead_minutes: int = 30,
    max_days_ahead: int = 60,
) -> str:
    """Seleciona o próximo horário livre em BRT convertido para ISO-8601 UTC (`...Z`)."""
    now = now_utc or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    min_utc = now + timedelta(minutes=min_lead_minutes)

    reserved_utc: set[str] = set()
    for state in history.get("artifacts", {}).values():
        if isinstance(state, dict):
            yt_state = state.get("youtube")
            if isinstance(yt_state, dict) and yt_state.get("publish_at"):
                reserved_utc.add(str(yt_state["publish_at"]))

    slots = parse_brt_slots(slots_csv)
    start_brt_date = min_utc.astimezone(BRT_TZ).date()
    for day_offset in range(max_days_ahead):
        day = start_brt_date + timedelta(days=day_offset)
        for hh, mm in slots:
            candidate_brt = datetime(day.year, day.month, day.day, hh, mm, 0, tzinfo=BRT_TZ)
            candidate_utc = candidate_brt.astimezone(timezone.utc)
            if candidate_utc < min_utc:
                continue
            iso_utc = candidate_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
            if iso_utc not in reserved_utc:
                return iso_utc
    raise CloudPublishError("Nenhum horário futuro livre encontrado nos próximos dias.")


def detect_configured_platforms(env: dict[str, str] | None = None) -> list[str]:
    """Identifica quais redes possuem credenciais completas no ambiente atual."""
    e = env if env is not None else os.environ
    enabled: list[str] = []
    if all(e.get(k) for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")):
        enabled.append("youtube")
    if all(e.get(k) for k in ("IG_USER_ID", "IG_ACCESS_TOKEN", "IG_MEDIA_RELAY_REPO")):
        enabled.append("instagram")
    has_tt_refresh = all(e.get(k) for k in ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"))
    if e.get("TIKTOK_ACCESS_TOKEN") or has_tt_refresh:
        enabled.append("tiktok")
    return enabled


def run_cloud_publisher(
    repo: str,
    github_token: str,
    platforms: list[str] | None = None,
    max_videos: int = 1,
    min_run_number: int = 0,
    dry_run: bool = False,
    youtube_mode: str = "schedule",
    youtube_privacy: str = "public",
    youtube_slots: str = DEFAULT_YOUTUBE_SLOTS_BRT,
    youtube_channel_id: str | None = None,
    tiktok_mode: str = "inbox",
    tiktok_privacy: str = "SELF_ONLY",
    history_path: Path = PUBLISHED_HISTORY_PATH,
) -> dict[str, Any]:
    """Varre artefatos recentes ainda não publicados e executa o envio nas redes ativas."""
    active = platforms if platforms is not None else detect_configured_platforms()
    if not active:
        print("[AutoPublish] Nenhuma plataforma configurada nos Secrets; nada a fazer.")
        return {"processed": 0, "active_platforms": []}

    expected_yt_channel = (
        youtube_channel_id
        if youtube_channel_id is not None
        else os.environ.get("YOUTUBE_CHANNEL_ID", "")
    ).strip()
    verified_yt: dict[str, str] | None = None
    if dry_run and "youtube" in active and expected_yt_channel:
        access_token = _refresh_youtube_access_token(
            os.environ["YOUTUBE_CLIENT_ID"],
            os.environ["YOUTUBE_CLIENT_SECRET"],
            os.environ["YOUTUBE_REFRESH_TOKEN"],
        )
        ch_id, ch_title = verify_youtube_channel(access_token, expected_yt_channel)
        verified_yt = {"id": ch_id, "title": ch_title}
        print(f"[DRY-RUN] Canal YouTube verificado: {ch_title} ({ch_id})")

    history = load_published_history(history_path)
    recorded_slugs = set(history.get("slugs", []))
    artifacts_map = history.setdefault("artifacts", {})

    candidates = list_candidate_artifacts(
        repo=repo,
        github_token=github_token,
        min_run_number=min_run_number,
    )

    processed = 0
    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="cloud_pub_") as tmp:
        work_dir = Path(tmp)
        for art in candidates:
            if processed >= max_videos:
                break
            art_key = str(art["id"])
            art_state = dict(artifacts_map.get(art_key, {}))
            if all(p in art_state for p in active):
                continue

            pkg = download_and_extract_artifact(repo, art, github_token, work_dir)
            if pkg is None:
                continue
            if pkg.slug in recorded_slugs and not art_state:
                continue

            planned_yt_slot = (
                next_youtube_publish_at_iso(history, slots_csv=youtube_slots)
                if ("youtube" in active and "youtube" not in art_state and youtube_mode == "schedule")
                else None
            )

            if dry_run:
                print(
                    f"[DRY-RUN] Publicaria {pkg.artifact_name} ({pkg.slug}) em {active}"
                    + (f" | youtube publishAt={planned_yt_slot}" if planned_yt_slot else "")
                )
                processed += 1
                results.append(
                    {
                        "artifact": pkg.artifact_name,
                        "slug": pkg.slug,
                        "youtube_publish_at": planned_yt_slot,
                        "dry_run": True,
                    }
                )
                continue

            updated_any = False
            per_platform: dict[str, Any] = {}
            errors: dict[str, str] = {}
            try:
                for plat in active:
                    if plat in art_state:
                        continue
                    try:
                        if plat == "youtube":
                            vid_id = publish_youtube_short(
                                pkg=pkg,
                                client_id=os.environ["YOUTUBE_CLIENT_ID"],
                                client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
                                refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
                                privacy_status=youtube_privacy,
                                publish_at_iso=planned_yt_slot,
                                expected_channel_id=expected_yt_channel or None,
                            )
                            yt_record: dict[str, Any] = {
                                "id": vid_id,
                                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            }
                            if planned_yt_slot:
                                yt_record["publish_at"] = planned_yt_slot
                            art_state["youtube"] = yt_record
                            per_platform["youtube"] = (
                                {"id": vid_id, "publish_at": planned_yt_slot} if planned_yt_slot else vid_id
                            )
                            updated_any = True
                        elif plat == "instagram":
                            relay_token = os.environ.get("IG_MEDIA_RELAY_TOKEN") or github_token
                            ig_id = publish_instagram_reel(
                                pkg=pkg,
                                ig_user_id=os.environ["IG_USER_ID"],
                                ig_access_token=os.environ["IG_ACCESS_TOKEN"],
                                relay_repo=os.environ["IG_MEDIA_RELAY_REPO"],
                                relay_token=relay_token,
                                work_dir=work_dir,
                            )
                            art_state["instagram"] = {
                                "id": ig_id,
                                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            }
                            per_platform["instagram"] = ig_id
                            updated_any = True
                        elif plat == "tiktok":
                            if os.environ.get("TIKTOK_REFRESH_TOKEN"):
                                tt_token = _refresh_tiktok_access_token(
                                    os.environ["TIKTOK_CLIENT_KEY"],
                                    os.environ["TIKTOK_CLIENT_SECRET"],
                                    os.environ["TIKTOK_REFRESH_TOKEN"],
                                )
                            else:
                                tt_token = os.environ["TIKTOK_ACCESS_TOKEN"]
                            tt_id = publish_tiktok_video(
                                pkg=pkg,
                                access_token=tt_token,
                                mode=tiktok_mode,
                                privacy_level=tiktok_privacy,
                            )
                            art_state["tiktok"] = {
                                "id": tt_id,
                                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                            }
                            per_platform["tiktok"] = tt_id
                            updated_any = True
                    except Exception as exc:
                        errors[plat] = str(exc)
            finally:
                if updated_any:
                    artifacts_map[art_key] = art_state
                    if all(p in art_state for p in active):
                        history.setdefault("slugs", []).append(pkg.slug)
                        recorded_slugs.add(pkg.slug)
                    save_published_history(history, history_path)

            if updated_any or errors:
                processed += 1
                results.append(
                    {
                        "artifact": pkg.artifact_name,
                        "slug": pkg.slug,
                        "published": per_platform,
                        "errors": errors,
                    }
                )

    summary_out: dict[str, Any] = {"processed": processed, "active_platforms": active, "results": results}
    if verified_yt is not None:
        summary_out["youtube_channel"] = verified_yt
    return summary_out


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Processa argumentos CLI do publicador automático em nuvem."""
    parser = argparse.ArgumentParser(description="Publicador automático em nuvem (Caminho A)")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--max-videos", type=int, default=1)
    parser.add_argument("--min-run-number", type=int, default=1)
    parser.add_argument("--platforms", type=str, default="auto", help="auto ou youtube,instagram,tiktok")
    parser.add_argument("--youtube-mode", choices=["schedule", "immediate"], default="schedule")
    parser.add_argument("--youtube-slots", type=str, default=DEFAULT_YOUTUBE_SLOTS_BRT)
    parser.add_argument("--youtube-privacy", choices=["public", "unlisted", "private"], default="public")
    parser.add_argument("--youtube-channel-id", type=str, default=os.environ.get("YOUTUBE_CHANNEL_ID", ""))
    parser.add_argument("--tiktok-mode", choices=["inbox", "direct"], default="inbox")
    parser.add_argument("--tiktok-privacy", default="SELF_ONLY")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada CLI para publicação automática em nuvem."""
    args = parse_args(argv)
    if not args.repo:
        print("[AutoPublish] Defina --repo ou GITHUB_REPOSITORY.")
        return 1
    github_token = os.environ.get("GITHUB_TOKEN", "")
    if not github_token:
        print("[AutoPublish] GITHUB_TOKEN ausente no ambiente.")
        return 1

    requested_platforms: list[str] | None = None
    if args.platforms != "auto":
        requested_platforms = [p.strip().lower() for p in args.platforms.split(",") if p.strip()]

    summary = run_cloud_publisher(
        repo=args.repo,
        github_token=github_token,
        platforms=requested_platforms,
        max_videos=args.max_videos,
        min_run_number=args.min_run_number,
        dry_run=args.dry_run,
        youtube_mode=args.youtube_mode,
        youtube_privacy=args.youtube_privacy,
        youtube_slots=args.youtube_slots,
        youtube_channel_id=args.youtube_channel_id,
        tiktok_mode=args.tiktok_mode,
        tiktok_privacy=args.tiktok_privacy,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    has_errors = any(bool(item.get("errors")) for item in summary.get("results", []))
    return 1 if has_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
