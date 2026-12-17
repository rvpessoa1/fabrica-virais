"""Agente 4: Editor Programático (monta manifesto Remotion e renderiza MP4)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from src.agents.narrator import compute_mouth_levels
from src.agents.sfx import ensure_sfx_pack
from src.config import (
    ACCENT_COLOR,
    CHANNEL_NAME,
    VIDEO_ENGINE_DIR,
    VIDEO_FPS,
    VIDEO_PUBLIC_JOBS_DIR,
)
from src.schemas import (
    CaptionWord,
    RenderProps,
    ResearchDossier,
    ScriptPlan,
    TimelineBeat,
)


class EditorError(RuntimeError):
    """Erro durante preparação de arquivos ou renderização Remotion."""


def build_render_props(
    slug: str,
    dossier: ResearchDossier,
    script: ScriptPlan,
    beat_ranges: list[tuple[int, int]],
    captions: list[CaptionWord],
    voiceover_path: Path | None,
    stage_dir: Path,
) -> RenderProps:
    """Prepara arquivos estáticos em `public/jobs/<slug>` e constrói `RenderProps`."""
    stage_dir.mkdir(parents=True, exist_ok=True)

    audio_rel: str | None = None
    if voiceover_path and voiceover_path.exists():
        shutil.copy2(voiceover_path, stage_dir / "voiceover.wav")
        audio_rel = f"jobs/{slug}/voiceover.wav"

    staged_assets: dict[int, tuple[str, str | None, str]] = {}
    assets_src_dir = voiceover_path.parent / "assets" if voiceover_path else stage_dir
    for idx, asset in enumerate(dossier.assets):
        src_img = assets_src_dir / asset.filename
        if src_img.exists():
            shutil.copy2(src_img, stage_dir / asset.filename)
            cutout_rel: str | None = None
            if asset.cutout_filename:
                src_cutout = assets_src_dir / asset.cutout_filename
                if src_cutout.exists():
                    shutil.copy2(src_cutout, stage_dir / asset.cutout_filename)
                    cutout_rel = f"jobs/{slug}/{asset.cutout_filename}"
            staged_assets[idx] = (
                f"jobs/{slug}/{asset.filename}",
                cutout_rel,
                asset.attribution_text,
            )

    ordered_images = [v[0] for _, v in sorted(staged_assets.items())]

    timeline_beats: list[TimelineBeat] = []
    for idx, beat in enumerate(script.beats):
        start_ms, end_ms = beat_ranges[idx]
        image_rel, cutout_rel, attribution = (None, None, None)
        if beat.asset_index is not None and beat.asset_index in staged_assets:
            image_rel, cutout_rel, attribution = staged_assets[beat.asset_index]

        gallery: list[str] = []
        if ordered_images:
            base = beat.asset_index if (beat.asset_index is not None and beat.asset_index < len(ordered_images)) else idx
            for offset in range(min(3, len(ordered_images))):
                candidate_img = ordered_images[(base + offset) % len(ordered_images)]
                if candidate_img not in gallery:
                    gallery.append(candidate_img)

        timeline_beats.append(
            TimelineBeat(
                id=beat.id,
                sectionLabel=beat.section_label,
                visualStyle=beat.visual_style,
                stage=beat.stage,
                cameraMotion=beat.camera_motion,
                headline=beat.headline,
                sublabel=beat.sublabel,
                highlightStat=beat.highlight_stat,
                compareLeft=beat.compare_left,
                compareRight=beat.compare_right,
                imageFile=image_rel,
                cutoutFile=cutout_rel,
                galleryFiles=gallery,
                attribution=attribution,
                character=beat.character,
                companionCharacter=beat.companion_character,
                drawing=beat.drawing,
                startMs=start_ms,
                endMs=end_ms,
            )
        )

    mouth_levels = (
        compute_mouth_levels(voiceover_path, fps=VIDEO_FPS)
        if voiceover_path and voiceover_path.exists()
        else []
    )
    music_rel = "sfx/ambient_bed.wav" if audio_rel else None
    total_ms = (timeline_beats[-1].endMs if timeline_beats else 15000) + 900
    return RenderProps(
        channelName=CHANNEL_NAME,
        topicTitle=script.topic_title,
        accentColor=ACCENT_COLOR,
        audioFile=audio_rel,
        musicFile=music_rel,
        totalDurationMs=total_ms,
        beats=timeline_beats,
        captions=captions,
        mouthLevels=mouth_levels,
        ctaText=script.cta_text,
    )


def _write_seo_and_credits(
    out_dir: Path,
    dossier: ResearchDossier,
    script: ScriptPlan,
) -> None:
    """Salva metadados prontos para publicação e atribuições de imagem."""
    credits_lines = [
        f"- {a.title}: {a.attribution_text} ({a.source_url})"
        for a in dossier.assets
    ]
    sources_lines = [f"- {s}" for s in dossier.sources]
    content = (
        f"TÍTULO:\n{script.seo_title}\n\n"
        f"DESCRIÇÃO:\n{script.seo_description}\n\n"
        f"HASHTAGS:\n{' '.join(script.hashtags)}\n\n"
        f"CRÉDITOS DE MÍDIA (WIKIMEDIA):\n" + ("\n".join(credits_lines) or "Nenhum") + "\n\n"
        f"FONTES DE PESQUISA:\n" + ("\n".join(sources_lines) or "Nenhuma") + "\n"
    )
    (out_dir / "seo_e_creditos.txt").write_text(content, encoding="utf-8")


def run_editor(
    slug: str,
    job_dir: Path,
    dossier: ResearchDossier,
    script: ScriptPlan,
    beat_ranges: list[tuple[int, int]],
    captions: list[CaptionWord],
    voiceover_path: Path | None,
    skip_render: bool = False,
) -> Path:
    """Gera `render_props.json`, arquivos SEO e dispara renderização via Remotion."""
    ensure_sfx_pack(VIDEO_ENGINE_DIR / "public" / "sfx")
    stage_dir = VIDEO_PUBLIC_JOBS_DIR / slug
    props = build_render_props(
        slug=slug,
        dossier=dossier,
        script=script,
        beat_ranges=beat_ranges,
        captions=captions,
        voiceover_path=voiceover_path,
        stage_dir=stage_dir,
    )

    props_path = job_dir / "render_props.json"
    props_path.write_text(props.model_dump_json(indent=2), encoding="utf-8")

    out_dir = job_dir / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    _write_seo_and_credits(out_dir, dossier, script)

    output_mp4 = out_dir / "reel.mp4"
    if skip_render:
        return output_mp4

    npx_bin = shutil.which("npx")
    if not npx_bin:
        raise EditorError(
            "Node.js / `npx` não encontrado no PATH. Execute `scripts\\setup.ps1` antes de renderizar."
        )

    cmd = [
        npx_bin,
        "remotion",
        "render",
        "ArchitectureReel",
        str(output_mp4),
        f"--props={props_path}",
    ]
    if os.getenv("CI", "").lower() == "true" or os.getenv("GITHUB_ACTIONS", "").lower() == "true":
        cmd.append("--concurrency=2")
    proc = subprocess.run(cmd, cwd=str(VIDEO_ENGINE_DIR), check=False)
    if proc.returncode != 0:
        raise EditorError(f"Remotion falhou ao renderizar (código {proc.returncode}).")

    return output_mp4
