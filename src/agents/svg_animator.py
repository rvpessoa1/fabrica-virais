"""Agente 5: Animador Criativo — elabora diagramas SVG arquitetônicos exclusivos para cada roteiro."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from src.llm import JsonLLMClient, LLMError, OllamaClient, OllamaError
from src.schemas import CustomSvgElement, DrawingSpec, ScriptPlan

SVG_ANIMATOR_SYSTEM_PROMPT = """Você é um desenhista técnico sênior de engenharia civil e arquitetura.
Elabore um DIAGRAMA VETORIAL EXCLUSIVO em `640x460` que desenhe literalmente a estrutura física e as forças descritas na cena (NÃO faça caixas genéricas!).

Guia de composição (área útil x=70..570, y=65..365; deixe y>375 livre para o título):
1. Use entre 6 e 14 primitivas (`path`, `rect`, `circle`, `line`, `text`).
2. **Base / Terreno / Apoio**: linha ou polígono discreto (`stroke: "#94A3B8"`, `strokeWidth: 3`, `fill: "rgba(148,163,184,0.16)"`).
3. **Estrutura Principal do Monumento/Edifício**: desenhe a silhueta/corte técnico real da obra citada (ex: no Cristo Redentor: pedestal escalonado + tronco vertical + braços horizontais abertos em T + cabeça; no MASP: 2 pórticos laterais vermelhos + bloco suspenso horizontal sem pilares no centro; numa ponte: torres + tabuleiro + cabos estaiados). Use `stroke: "#FFFFFF"`, `strokeWidth: 5` e `fill: "rgba(255,255,255,0.10)"`.
4. **Esqueleto Interno / Detalhe Técnico**: treliças, armações ou camadas internas com `stroke: "#38BDF8"`, `strokeWidth: 3`, `dashed: true`.
5. **Vetores de Força / Vento / Carga**: setas com `stroke: "#E53935"` ou `"#FACC15"`, `strokeWidth: 4`, `markerEnd: true` mostrando para onde vento/peso/tensão atua.
6. **Rótulos Curtos na Prancha**: adicione 1 a 3 elementos `tag: "text"` (`x`, `y`, `text` em CAIXA ALTA com até 18 caracteres, `stroke: "#FACC15"` ou `"#FFFFFF"`), posicionados fora das linhas principais.
7. Retorne apenas JSON válido no schema `_CustomSvgResult` com `label` curto (2-4 palavras em CAIXA ALTA)."""


class _CustomSvgResult(BaseModel):
    elements: list[CustomSvgElement]
    label: str


_HEX_OR_RGBA = re.compile(
    r"^(#[0-9A-Fa-f]{3,8}|rgba?\(\s*\d+\s*,\s*\d+\s*,\s*\d+(?:\s*,\s*[0-9.]+)?\s*\)|none)$"
)

_ELIGIBLE_TECH_SECTIONS = {
    "PROJETO",
    "RE-HOOK",
    "FACHADA",
    "ENGENHARIA",
    "COBERTURA",
    "CURIOSIDADE",
}

_TECH_VISUAL_CUES = (
    "concreto", "treliça", "aço", "ferro", "pilar", "viga", "laje", "fundação",
    "pedestal", "vento", "carga", "peso", "tensão", "cabo", "arco", "cúpula",
    "pedra", "revestimento", "montagem", "vão", "altura", "envergadura",
    "drenagem", "estaca", "rocha", "ancoragem", "braços", "aerodinâm", "fixação",
    "estrutura", "base",
)


def sanitize_svg_elements(elements: list[CustomSvgElement]) -> list[CustomSvgElement]:
    """Valida limites geométricos, textos e cores seguras para renderização determinística."""
    safe: list[CustomSvgElement] = []
    for el in elements[:16]:
        raw_stroke = el.stroke or "#FFFFFF"
        raw_fill = el.fill or "none"
        stroke = raw_stroke if _HEX_OR_RGBA.match(raw_stroke) else "#FFFFFF"
        fill = raw_fill if _HEX_OR_RGBA.match(raw_fill) else "none"
        sw = max(1.5, min(12.0, float(el.strokeWidth or 5.0)))

        if el.tag == "path" and el.d:
            clean_d = re.sub(r"[^MLHVCSQTAZmlhvcsqtaz0-9.,\-\s]", "", el.d).strip()
            if not clean_d:
                continue
            safe.append(
                CustomSvgElement(
                    tag="path",
                    d=clean_d[:450],
                    stroke=stroke,
                    fill=fill,
                    strokeWidth=sw,
                    dashed=bool(el.dashed),
                    markerEnd=bool(el.markerEnd),
                )
            )
        elif el.tag == "rect" and el.x is not None and el.y is not None and el.width and el.height:
            safe.append(
                CustomSvgElement(
                    tag="rect",
                    x=max(40.0, min(560.0, el.x)),
                    y=max(40.0, min(365.0, el.y)),
                    width=max(4.0, min(520.0, el.width)),
                    height=max(4.0, min(330.0, el.height)),
                    stroke=stroke,
                    fill=fill,
                    strokeWidth=sw,
                    dashed=bool(el.dashed),
                )
            )
        elif el.tag == "circle" and el.cx is not None and el.cy is not None and el.r:
            safe.append(
                CustomSvgElement(
                    tag="circle",
                    cx=max(60.0, min(580.0, el.cx)),
                    cy=max(60.0, min(365.0, el.cy)),
                    r=max(3.0, min(155.0, el.r)),
                    stroke=stroke,
                    fill=fill,
                    strokeWidth=sw,
                    dashed=bool(el.dashed),
                )
            )
        elif (
            el.tag == "line"
            and el.x1 is not None
            and el.y1 is not None
            and el.x2 is not None
            and el.y2 is not None
        ):
            safe.append(
                CustomSvgElement(
                    tag="line",
                    x1=max(40.0, min(600.0, el.x1)),
                    y1=max(45.0, min(375.0, el.y1)),
                    x2=max(40.0, min(600.0, el.x2)),
                    y2=max(45.0, min(375.0, el.y2)),
                    stroke=stroke,
                    fill="none",
                    strokeWidth=sw,
                    dashed=bool(el.dashed),
                    markerEnd=bool(el.markerEnd),
                )
            )
        elif el.tag == "text" and el.text and el.x is not None and el.y is not None:
            clean_txt = re.sub(r"[<>&\"']", "", el.text).strip().upper()[:22]
            if not clean_txt:
                continue
            safe.append(
                CustomSvgElement(
                    tag="text",
                    x=max(75.0, min(565.0, el.x)),
                    y=max(55.0, min(365.0, el.y)),
                    text=clean_txt,
                    stroke=stroke,
                    fill=stroke,
                    strokeWidth=sw,
                )
            )
    return safe


def generate_custom_svg_drawing(
    concept: str,
    llm: JsonLLMClient,
    fallback_label: str = "ESQUEMA ESTRUTURAL",
) -> DrawingSpec | None:
    """Solicita ao LLM diagrama técnico exclusivo para o roteiro e valida as primitivas."""
    active_llm: JsonLLMClient = llm
    if isinstance(llm, OllamaClient):
        fast_llm = OllamaClient(
            model="qwen2.5:3b" if llm.model == "qwen2.5:7b" else llm.model,
            base_url=llm.base_url,
            timeout_sec=75,
        )
        try:
            fast_llm.check_health()
            active_llm = fast_llm
        except OllamaError:
            active_llm = OllamaClient(model=llm.model, base_url=llm.base_url, timeout_sec=90)

    try:
        res = active_llm.generate_json(
            system_prompt=SVG_ANIMATOR_SYSTEM_PROMPT,
            user_prompt=(
                "Desenhe um corte/esquema arquitetônico específico (jamais caixas genéricas) "
                f"ilustrando exatamente esta cena:\n{concept}\n"
                f"DICA: Em `label`, escreva um subtítulo técnico curto (2-3 palavras em MAIÚSCULAS) diferente de '{fallback_label}'."
            ),
            schema=_CustomSvgResult,
            temperature=0.35,
            num_predict=1400,
        )
    except LLMError:
        return None

    safe_elements = sanitize_svg_elements(res.elements)
    non_text = [e for e in safe_elements if e.tag != "text"]
    if len(non_text) < 4:
        return None

    label = (res.label or fallback_label).strip().upper()[:26]
    return DrawingSpec(
        kind="custom_svg",
        labels=[label] if label else [],
        customElements=safe_elements,
    )


def run_svg_animator(
    script: ScriptPlan,
    llm: JsonLLMClient,
    topic: str = "",
    max_custom: int = 2,
    has_cutouts: bool = False,
) -> ScriptPlan:
    """Elabora até `max_custom` diagramas vetoriais exclusivos nas cenas de engenharia do roteiro."""
    del has_cutouts
    generated_count = 0
    topic_ctx = topic or script.topic_title

    for idx, beat in enumerate(script.beats):
        if idx == 0 or beat.visual_style == "ken_burns":
            continue
        if beat.drawing is not None and beat.drawing.kind != "custom_svg":
            # Cena já tem diagrama temático exato (ex: dome_layers para cúpula)
            continue

        explicit_custom = (
            beat.drawing is not None
            and beat.drawing.kind == "custom_svg"
            and not beat.drawing.customElements
        )
        narration_low = f"{beat.headline} {beat.narration}".lower()
        is_tech_beat = (
            beat.visual_style == "animated_blueprint"
            or (
                beat.section_label.upper() in _ELIGIBLE_TECH_SECTIONS
                and sum(1 for k in _TECH_VISUAL_CUES if k in narration_low) >= 2
            )
        )

        if not (explicit_custom or is_tech_beat):
            continue

        if generated_count < max_custom:
            concept = (
                f"Obra: {topic_ctx}\n"
                f"Seção: {beat.section_label} | Título: {beat.headline} ({beat.sublabel or ''})\n"
                f"Explicação falada: {beat.narration}"
            )
            spec = generate_custom_svg_drawing(
                concept=concept,
                llm=llm,
                fallback_label=beat.headline[:24],
            )
            if spec:
                beat.drawing = spec
                generated_count += 1
                continue

        # Se falhar ou exceder limite, remove drawing em vez de colocar desenho genérico
        beat.drawing = None

    return script
