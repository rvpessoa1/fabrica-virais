"""Contratos de dados compartilhados entre os agentes e o motor Remotion."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, Field

VisualStyle = Literal[
    "animated_blueprint",
    "stick_scene",
    "blueprint_card",
    "ken_burns",
    "quote_fact",
    "split_compare",
]

StageEnvironment = Literal[
    "blueprint_studio",
    "construction_site",
    "roman_site",
    "gothic_cathedral",
]

CameraMotion = Literal[
    "static",
    "push_in",
    "pan_left",
    "pan_right",
    "crash_zoom",
]

CharacterRole = Literal["arquiteto", "engenheiro", "construtor", "chefe"]

CharacterExpression = Literal[
    "neutral",
    "happy_open",
    "happy_closed",
    "happy_ecstatic",
    "shocked",
    "angry_shout",
    "angry_wince",
    "nervous_sweat",
    "focused",
    "cool_shades",
    "thinking",
    "blink",
    "worried",
]

CharacterPose = Literal[
    "idle",
    "walk",
    "point_board",
    "build_hammer",
    "lift_pillar",
    "shocked_jump",
    "thinking",
    "celebrate",
    "sip_coffee",
]

DrawingKind = Literal[
    "floor_plan",
    "dome_layers",
    "arch_load",
    "flying_buttress",
    "skyscraper_damper",
    "aqueduct_slope",
    "construction_blocks",
    "rooftop_garden",
    "helipad_structure",
    "custom_svg",
]


class CustomSvgElement(BaseModel):
    """Primitiva vetorial segura gerada pelo Agente Animador Criativo."""

    tag: Literal["path", "rect", "circle", "line", "text"]
    d: str | None = None
    x: float | None = None
    y: float | None = None
    width: float | None = None
    height: float | None = None
    cx: float | None = None
    cy: float | None = None
    r: float | None = None
    x1: float | None = None
    y1: float | None = None
    x2: float | None = None
    y2: float | None = None
    text: str | None = None
    stroke: str | None = "#FFFFFF"
    fill: str | None = "none"
    strokeWidth: float | None = 5.0
    dashed: bool = False
    markerEnd: bool = False


def slugify(text: str, max_len: int = 48) -> str:
    """Converte um texto em identificador seguro para pastas e URLs."""
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", normalized.lower()).strip("-")
    return cleaned[:max_len] or "projeto-arquitetura"


class CharacterCue(BaseModel):
    """Configuração de bonequinho animado em cena."""

    role: CharacterRole = "engenheiro"
    expression: CharacterExpression = "neutral"
    pose: CharacterPose = "idle"
    position: Literal["left", "right", "center"] = "left"


class DrawingSpec(BaseModel):
    """Desenho arquitetônico paramétrico ou SVG customizado traçado ao vivo."""

    kind: DrawingKind
    count: int | None = None
    labels: list[str] = Field(default_factory=list)
    accentColor: str | None = None
    customElements: list[CustomSvgElement] = Field(default_factory=list)


class MediaAsset(BaseModel):
    """Mídia baixada com metadados de autoria e licença."""

    filename: str
    cutout_filename: str | None = None
    title: str
    source_url: str
    author: str = "Desconhecido"
    license_name: str = "Domínio Público / CC"
    width: int = 0
    height: int = 0

    @property
    def attribution_text(self) -> str:
        """Retorna crédito compacto para exibição segura na tela."""
        clean_author = re.sub(r"<[^>]+>", "", self.author).strip()
        short_author = clean_author[:32] + ("..." if len(clean_author) > 32 else "")
        return f"Wikimedia: {short_author} ({self.license_name})"


class ResearchDossier(BaseModel):
    """Saída estruturada do Agente Pesquisador."""

    topic: str
    summary: str
    facts: list[str] = Field(default_factory=list)
    assets: list[MediaAsset] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class SceneBeat(BaseModel):
    """Unidade de cena gerada pelo Agente Roteirista."""

    id: str
    section_label: str
    visual_style: VisualStyle
    stage: StageEnvironment = "blueprint_studio"
    camera_motion: CameraMotion = "push_in"
    headline: str
    sublabel: str | None = None
    highlight_stat: str | None = None
    compare_left: str | None = None
    compare_right: str | None = None
    narration: str
    asset_index: int | None = None
    character: CharacterCue | None = None
    companion_character: CharacterCue | None = None
    drawing: DrawingSpec | None = None


class ScriptPlan(BaseModel):
    """Saída revisada do Agente Roteirista & Revisor."""

    topic_title: str
    beats: list[SceneBeat]
    cta_text: str = "SEGUE PARA MAIS ARQUITETURA"
    seo_title: str
    seo_description: str
    hashtags: list[str] = Field(default_factory=list)


class CaptionWord(BaseModel):
    """Palavra individual alinhada para legenda estilo Karaoke/Pílula."""

    text: str
    startMs: int
    endMs: int


class TimelineBeat(BaseModel):
    """Cena pronta para consumo pelo componente Remotion."""

    id: str
    sectionLabel: str
    visualStyle: VisualStyle
    stage: StageEnvironment = "blueprint_studio"
    cameraMotion: CameraMotion = "push_in"
    headline: str
    sublabel: str | None = None
    highlightStat: str | None = None
    compareLeft: str | None = None
    compareRight: str | None = None
    imageFile: str | None = None
    cutoutFile: str | None = None
    galleryFiles: list[str] = Field(default_factory=list)
    attribution: str | None = None
    character: CharacterCue | None = None
    companionCharacter: CharacterCue | None = None
    drawing: DrawingSpec | None = None
    startMs: int
    endMs: int


class RenderProps(BaseModel):
    """Payload JSON final enviado para o Remotion."""

    channelName: str
    topicTitle: str
    accentColor: str
    audioFile: str | None = None
    musicFile: str | None = None
    totalDurationMs: int
    beats: list[TimelineBeat]
    captions: list[CaptionWord]
    mouthLevels: list[float] = Field(default_factory=list)
    ctaText: str
