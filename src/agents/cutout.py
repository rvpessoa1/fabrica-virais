"""Agente auxiliar de recorte de fundo (BiRefNet local / u2netp leve na nuvem)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from src.schemas import ResearchDossier

BIREFNET_MODEL_NAME = "birefnet-general-lite"
CLOUD_LIGHT_MODEL_NAME = "u2netp"


def resolve_cutout_model() -> str:
    """Usa `u2netp` (~476 MB RAM) em CI/nuvem e `birefnet-general-lite` localmente."""
    override = os.getenv("CUTOUT_MODEL", "").strip()
    if override:
        return override
    if os.getenv("CI", "").lower() == "true" or os.getenv("GITHUB_ACTIONS", "").lower() == "true":
        return CLOUD_LIGHT_MODEL_NAME
    return BIREFNET_MODEL_NAME


def _create_birefnet_session(model_name: str | None = None) -> Any | None:
    """Inicializa sessão ONNX com arena de memória controlada para não estourar RAM."""
    chosen = model_name or resolve_cutout_model()
    try:
        from rembg import new_session

        sess_opts = None
        try:
            import onnxruntime as ort

            sess_opts = ort.SessionOptions()
            sess_opts.enable_cpu_mem_arena = False
            sess_opts.intra_op_num_threads = 2
        except Exception:
            sess_opts = None

        return new_session(chosen, sess_options=sess_opts) if sess_opts else new_session(chosen)
    except Exception:
        return None


def generate_cutout(
    input_path: Path,
    output_png: Path,
    session: Any | None = None,
) -> Path | None:
    """Remove o fundo de uma imagem e salva PNG transparente validando área útil."""
    if output_png.exists() and output_png.stat().st_size > 1000:
        return output_png
    if not input_path.exists():
        return None

    active_session = session or _create_birefnet_session()
    if active_session is None:
        return None

    try:
        from PIL import Image
        from rembg import remove

        with Image.open(input_path) as img:
            work = img.convert("RGBA")
            work.thumbnail((1024, 1024))
            rgba = remove(work, session=active_session)
            alpha = rgba.getchannel("A")
            opaque_pixels = sum(1 for a in alpha.getdata() if a > 180)
            coverage = opaque_pixels / float(max(1, rgba.width * rgba.height))
            if coverage < 0.15 or coverage > 0.94:
                return None
            output_png.parent.mkdir(parents=True, exist_ok=True)
            rgba.save(output_png, format="PNG")
        return output_png if output_png.exists() else None
    except Exception:
        return None


def ensure_dossier_cutouts(
    dossier: ResearchDossier,
    assets_dir: Path,
    max_cutouts: int = 3,
) -> ResearchDossier:
    """Gera recortes transparentes para as imagens principais do dossiê."""
    if not dossier.assets:
        return dossier

    session = _create_birefnet_session()
    if session is None:
        return dossier

    processed = 0
    for asset in dossier.assets:
        if processed >= max_cutouts:
            break
        src = assets_dir / asset.filename
        cutout_name = f"{Path(asset.filename).stem}_cutout.png"
        dst = assets_dir / cutout_name
        if generate_cutout(src, dst, session=session):
            asset.cutout_filename = cutout_name
            processed += 1

    return dossier
