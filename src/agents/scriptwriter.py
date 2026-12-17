"""Agente 2: Roteirista & Revisor com arco de retenção e prosódia natural (>= 1 minuto)."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from src.config import MIN_NARRATION_WORDS
from src.llm import JsonLLMClient, LLMError
from src.schemas import (
    CameraMotion,
    CharacterCue,
    CharacterExpression,
    CharacterPose,
    CharacterRole,
    DrawingKind,
    DrawingSpec,
    MediaAsset,
    ResearchDossier,
    SceneBeat,
    ScriptPlan,
    StageEnvironment,
    VisualStyle,
)


SectionLabel = Literal[
    "HOOK",
    "ORIGEM",
    "PROJETO",
    "RE-HOOK",
    "FACHADA",
    "HISTÓRIA",
    "ENGENHARIA",
    "COBERTURA",
    "CURIOSIDADE",
    "PATRIMÔNIO",
    "LIÇÃO",
]


class _BeatOutline(BaseModel):
    """Escaleta enxuta garantindo arco narrativo de retenção antes da escrita final."""

    section_label: SectionLabel
    narrative_goal: str
    fact_anchor: str
    headline: str
    sublabel: str | None = None
    visual_style: VisualStyle = "stick_scene"
    drawing_kind: DrawingKind | None = None
    asset_index: int | None = None


class _RetentionOutline(BaseModel):
    topic_title: str
    hook_tension: str
    rehook_twist: str
    beats: list[_BeatOutline]


class _FlatBeat(BaseModel):
    """Schema plano enxuto para maximizar riqueza narrativa e velocidade no LLM local."""

    section_label: SectionLabel
    headline: str
    sublabel: str | None = None
    narration: str
    visual_style: VisualStyle = "stick_scene"
    character_role: CharacterRole = "construtor"
    character_expression: CharacterExpression = "focused"
    character_pose: CharacterPose = "point_board"
    character_position: str = "left"
    drawing_kind: DrawingKind | None = None
    drawing_count: int | None = None
    drawing_label: str | None = None
    highlight_stat: str | None = None
    compare_left: str | None = None
    compare_right: str | None = None
    asset_index: int | None = None


class _FlatScriptPlan(BaseModel):
    topic_title: str
    beats: list[_FlatBeat]
    cta_text: str = "SALVA E SEGUE PARA MAIS"
    seo_title: str
    seo_description: str
    hashtags: list[str] = Field(default_factory=list)


OUTLINE_SYSTEM_PROMPT = """Você é o diretor criativo de um canal DOCUMENTÁRIO VIRAL (Reels/Shorts/TikTok), com estética cinematográfica limpa (sem apresentador cartoon).
Monte uma ESCALETA ENXUTA (`_RetentionOutline`, textos curtos <= 14 palavras por campo!) com 10 a 11 cenas para 65-85s:
1. Cena 1 (`HOOK`): Paradoxo, número chocante ou pergunta impossível que prende nos 3 segundos iniciais. Proibido começar com "Você sabia" ou saudações.
2. Cenas 2-3 (`ORIGEM`, `PROJETO`): Contexto real do evento/fenômeno/invenção, protagonistas e problema concreto da época.
3. Cena 4 (`RE-HOOK`): Virada no meio do vídeo (~25s) revelando o detalhe oculto ou consequência inesperada.
4. Cenas 5-8 (`FACHADA`, `ENGENHARIA`, `COBERTURA`, `CURIOSIDADE`): Explicação densa com fatos reais do dossiê (datas, números, causas físicas/psicológicas/históricas, mecanismos concretos). NUNCA use frases vagas ("história fascinante", "incrível e curioso").
5. Cenas 9-10 (`PATRIMÔNIO`, `LIÇÃO`): Impacto real no mundo de hoje e fechamento memorável.
Preencha `headline` (2-4 palavras) e `sublabel` (2-3 palavras) em CAIXA ALTA. Prefira `drawing_kind: null` nas cenas com foto real."""


WRITER_SYSTEM_PROMPT = """Você é o roteirista documentário de um canal dark de VIRAIS E CURIOSIDADES EM ALTA.
Transforme a escaleta e o dossiê em uma narração DENSA, ENVOLVENTE E CINEMATOGRÁFICA de `70 a 85 segundos` (`195 a 235` palavras no total em `narration`, distribuídas em `10` cenas):
1. REGRA DE PROFUNDIDADE E CONCISÃO: Cada cena DEVE explicar um fato concreto, número real, nome verificável ou mecanismo causal do dossiê em 2 frases diretas (`19 a 23` palavras por cena, não passe de `240` palavras totais). PROIBIDO enchimento vazio ("história fascinante", "muito importante", "visite e descubra")!
2. Escreva PORTUGUÊS BRASILEIRO FALADO E VIVO em ritmo de minidocumentário ("Só que existe um detalhe...", "Na prática, o que causou isso foi...", "E o resultado mudou tudo:"). Use apenas fatos verificados do dossiê.
3. Pontue para respiração natural: vírgulas leves, travessão, interrogações diretas e exclamações pontuais.
4. Cena 1 (`HOOK`) abre direto na tensão ou fato impossível (`drawing_kind: null`) com foto real `ken_burns` / destaque visual.
5. NÃO USE DESENHOS GENÉRICOS (`construction_blocks`, `arch_load`, `floor_plan`) e limite ilustrações a `custom_svg` sob demanda apenas quando explicar um conceito visual.
6. Escreva TODO texto em português e números por extenso (zero siglas `S.A.` ou símbolos `m²`, `%`).
7. Preencha `headline` (2-4 palavras) e `sublabel` (2-3 palavras) em CAIXA ALTA na maioria das cenas.
Retorne apenas JSON válido no schema `_FlatScriptPlan`."""


REFINER_SYSTEM_PROMPT = """Você é o editor-chefe de retenção de um canal documentário viral.
Reescreva este `_FlatScriptPlan` mantendo 100% de fidelidade aos fatos do dossiê e eliminando QUALQUER superficialidade:
1. Consolide ou expanda para `10 a 12` cenas ÚNICAS (NUNCA duplique nem clone cenas!) somando `205 a 250` palavras em `narration`.
2. Troque frases genéricas ("história fascinante", "símbolo cultural", "muito importante") por detalhes concretos do dossiê: datas, números, mecanismos, pesquisas e o PORQUÊ real.
3. Cena 1 (`HOOK`): abertura impactante sem "Você sabia".
4. Preencha `headline` (2-4 palavras) e `sublabel` (2-3 palavras) em CAIXA ALTA, tudo em português e números por extenso.
5. Zero desenhos genéricos ou repetidos.
Retorne apenas JSON válido no schema `_FlatScriptPlan`."""


_CLICHE_OPENINGS = (
    "você sabia",
    "voce sabia",
    "hoje vamos",
    "neste vídeo",
    "neste video",
    "olá pessoal",
    "ola pessoal",
    "fala galera",
    "seja bem-vindo",
)

_SHALLOW_FILLER_PHRASES = (
    "história fascinante",
    "historia fascinante",
    "inovador e útil",
    "inovador e util",
    "obra-prima da engenharia",
    "obra-prima arquitetônica",
    "visite o",
    "visite e descubra",
    "símbolo de nossa herança",
    "experiência cultural inesquecível",
    "sempre em uso",
)

_ENGINEERING_DEPTH_TERMS = (
    "concreto", "aço", "ferro", "pedra", "energia", "dados", "pesquisa", "estudo",
    "experimento", "efeito", "sistema", "método", "mecanismo", "pressão", "velocidade",
    "quilômetros", "metros", "toneladas", "milhões", "bilhões", "século", "ano",
    "cientista", "engenheiro", "médico", "tecnologia", "causa", "motivo", "sinal",
    "registro", "descoberta", "resultado", "teste", "teste", "controle", "limite",
)


def count_narration_words(script: ScriptPlan) -> int:
    """Conta o total de palavras faladas somando todas as cenas do roteiro."""
    return sum(len(b.narration.split()) for b in script.beats)


def _int_to_pt(n: int) -> str:
    """Converte inteiros simples (0 a 9999) em português por extenso para locução natural."""
    if n < 0 or n > 9999:
        return str(n)
    units = (
        "zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito", "nove",
        "dez", "onze", "doze", "treze", "quatorze", "quinze", "dezesseis", "dezessete",
        "dezoito", "dezenove",
    )
    tens = ("", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta", "oitenta", "noventa")
    hundreds = (
        "", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos",
        "seiscentos", "setecentos", "oitocentos", "novecentos",
    )
    if n < 20:
        return units[n]
    if n < 100:
        t, u = divmod(n, 10)
        return tens[t] if u == 0 else f"{tens[t]} e {units[u]}"
    if n == 100:
        return "cem"
    if n < 1000:
        h, rem = divmod(n, 100)
        return hundreds[h] if rem == 0 else f"{hundreds[h]} e {_int_to_pt(rem)}"
    th, rem = divmod(n, 1000)
    prefix = "mil" if th == 1 else f"{units[th]} mil"
    if rem == 0:
        return prefix
    sep = " e " if rem < 100 or rem % 100 == 0 else " "
    return f"{prefix}{sep}{_int_to_pt(rem)}"


def _clamp_short_label(text: str | None, max_words: int = 4, fallback: str = "ARQUITETURA") -> str:
    """Garante títulos/rótulos curtos em caixa alta para nunca invadir o vídeo."""
    if not text or not text.strip():
        return fallback
    clean = re.sub(r"[.!?:;]+$", "", text.strip())
    words = clean.split()
    if len(words) <= max_words:
        return clean.upper()
    stop = {"de", "da", "do", "das", "dos", "e", "em", "na", "no", "para", "por", "com", "um", "uma", "o", "a", "que"}
    keywords = [w for w in words if w.lower() not in stop]
    chosen = (keywords or words)[:max_words]
    return " ".join(chosen).upper()


def sanitize_narration(text: str) -> str:
    """Remove metadados vazados e expande abreviações/unidades para prosódia natural no TTS."""
    cleaned = re.sub(r"\[[^\]]*\]", "", text)
    replacements = (
        (r"\bd\.C\.", "depois de Cristo"),
        (r"\ba\.C\.", "antes de Cristo"),
        (r"\bkm²", "quilômetros quadrados"),
        (r"\bm²", "metros quadrados"),
        (r"\bm³", "metros cúbicos"),
        (r"\bkm\b", "quilômetros"),
        (r"\bcm\b", "centímetros"),
        (r"\bkg\b", "quilos"),
        (r"(\d+)\s*%", r"\1 por cento"),
        (r"(\d+)\s*h\b", r"\1 horas"),
        (r"\bS\.A\.|\bS/A\b", ""),
        (r"\s+&\s+", " e "),
        (r"\b[Nn]º\s*", "número "),
        (r"\bMatarazzo Building\b", "Edifício Matarazzo"),
    )
    for pattern, repl in replacements:
        cleaned = re.sub(pattern, repl, cleaned)
    cleaned = re.sub(r"\s+([,.;!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def expand_spoken_numbers(text: str) -> str:
    """Converte numerais isolados (ex: 25, 2004) em português por extenso na locução."""
    return re.sub(
        r"\b(\d{1,4})\b",
        lambda m: _int_to_pt(int(m.group(1))),
        text,
    )


def has_excessive_repetition(script: ScriptPlan) -> bool:
    """Detecta se há cenas clonadas ou loop repetindo falas idênticas."""
    normalized = [re.sub(r"\W+", " ", b.narration.lower()).strip() for b in script.beats]
    if not normalized:
        return True
    unique_count = len(set(normalized))
    if len(normalized) >= 3 and unique_count < len(normalized):
        return True
    return unique_count < max(3, len(normalized) // 2 + 1)


def diagnose_script_issues(
    script: ScriptPlan,
    dossier: ResearchDossier,
    min_words: int = MIN_NARRATION_WORDS,
) -> list[str]:
    """Audita extensão, ritmo oral, clichês e aderência factual do roteiro."""
    issues: list[str] = []
    total_words = count_narration_words(script)
    if total_words < min_words:
        issues.append(f"Curto demais: {total_words} palavras (mínimo {min_words}).")
    if len(script.beats) < 10:
        issues.append(f"Poucas cenas: {len(script.beats)} (gere 10 ou 11 cenas com 20-25 palavras cada).")
    elif len(script.beats) > 13:
        issues.append(f"Muitas cenas: {len(script.beats)} (consolide em 10 a 12 cenas únicas sem repetir).")
    if has_excessive_repetition(script):
        issues.append("Há cenas repetidas ou clonadas — cada cena precisa trazer um fato novo único.")

    if script.beats:
        hook = script.beats[0]
        if hook.section_label.upper() != "HOOK":
            issues.append("Cena 1 precisa ser `section_label: 'HOOK'` com abertura de impacto.")
        hook_low = hook.narration.strip().lower()
        if any(c in hook_low for c in _CLICHE_OPENINGS):
            issues.append("Gancho inicial clichê ('Você sabia' / saudação).")

    bad_headlines = [b.headline for b in script.beats if len(b.headline.split()) > 5]
    if bad_headlines:
        issues.append(f"{len(bad_headlines)} `headline`(s) longas demais (use no máximo 4 palavras em caixa alta).")

    if any("building" in b.narration.lower() or "rooftop" in b.narration.lower() for b in script.beats):
        issues.append("Termo em inglês vazou para `narration` (traduza para português).")

    long_clauses = 0
    for beat in script.beats:
        for sentence in re.split(r"[.!?]+", beat.narration):
            words = sentence.split()
            if len(words) > 26:
                long_clauses += 1
    if long_clauses >= 2:
        issues.append(f"{long_clauses} frases muito longas (>26 palavras) sem pausa de respiro.")

    narration_blob = " ".join(b.narration.lower() for b in script.beats)
    filler_hits = [p for p in _SHALLOW_FILLER_PHRASES if p in narration_blob]
    if filler_hits:
        issues.append(f"Frases genéricas/rasas detectadas ({', '.join(filler_hits[:3])}) — substitua por engenharia real.")

    eng_hits = sum(1 for term in _ENGINEERING_DEPTH_TERMS if term in narration_blob)
    if len(script.beats) >= 6 and eng_hits < 4:
        issues.append("Roteiro raso: inclua números, datas, mecanismos concretos e dados verificáveis do dossiê.")

    fact_tokens = {
        tok
        for fact in dossier.facts
        for tok in re.findall(r"[A-Za-zÀ-ÿ]{5,}|\b\d{4}\b", fact.lower())
    }
    grounded = sum(1 for tok in fact_tokens if tok in narration_blob)
    if fact_tokens and grounded < min(4, len(fact_tokens)):
        issues.append("Baixa densidade de termos/nomes reais do dossiê nas falas.")

    return issues


def _infer_drawing_from_narration(narration: str, headline: str = "") -> DrawingSpec | None:
    """Mantém desenhos sob demanda apenas para `custom_svg` gerado pelo Animador."""
    return None


def _norm_words(text: str) -> set[str]:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return {w for w in re.findall(r"[a-z0-9]{3,}", ascii_text.lower())}


def _pick_semantic_asset_index(
    beat: SceneBeat,
    idx: int,
    assets: list[MediaAsset],
    prev_asset_index: int | None,
) -> int:
    """Seleciona a foto mais aderente à cena evitando repetir a imagem anterior."""
    if not assets:
        return 0
    beat_words = _norm_words(f"{beat.headline} {beat.sublabel or ''} {beat.narration}")
    best_idx = idx % len(assets)
    best_score = -999.0

    for a_idx, asset in enumerate(assets):
        title_words = _norm_words(asset.title)
        overlap = float(len(beat_words & title_words)) * 3.0
        hint_bonus = 1.5 if beat.asset_index == a_idx else 0.0
        repeat_penalty = -4.5 if prev_asset_index == a_idx and len(assets) > 1 else 0.0
        cycle_tiebreak = 0.25 if a_idx == (idx % len(assets)) else 0.0
        score = overlap + hint_bonus + repeat_penalty + cycle_tiebreak
        if score > best_score:
            best_score = score
            best_idx = a_idx

    return best_idx


def _infer_stage(beat: SceneBeat, idx: int) -> StageEnvironment:
    low = f"{beat.section_label} {beat.headline} {beat.narration}".lower()
    if any(k in low for k in ("canteiro", "obra", "concreto", "laje", "heliponto", "pilar", "drenagem", "engenharia", "cobertura")):
        return "construction_site"
    if any(k in low for k in ("gótic", "catedral", "arcobotante", "vitral")):
        return "gothic_cathedral"
    if any(k in low for k in ("romano", "mármore", "travertino", "fachada", "clássic", "panteão", "art déco")):
        return "roman_site"
    if idx % 3 == 1:
        return "construction_site"
    return "blueprint_studio"


def _infer_camera_motion(beat: SceneBeat, idx: int) -> CameraMotion:
    sec = beat.section_label.upper()
    if sec in {"HOOK", "RE-HOOK", "VIRADA", "LIÇÃO"}:
        return "crash_zoom"
    if beat.visual_style == "ken_burns" or sec in {"FACHADA", "ENGENHARIA", "COBERTURA"}:
        return "pan_left" if idx % 2 == 1 else "pan_right"
    return "push_in"


def _flat_to_script_plan(flat: _FlatScriptPlan) -> ScriptPlan:
    beats: list[SceneBeat] = []
    for idx, fb in enumerate(flat.beats):
        drawing = (
            DrawingSpec(
                kind=fb.drawing_kind,
                count=fb.drawing_count,
                labels=[fb.drawing_label] if fb.drawing_label else [],
            )
            if fb.drawing_kind
            else None
        )
        pos = fb.character_position if fb.character_position in {"left", "right", "center"} else (
            "left" if idx % 2 == 0 else "right"
        )
        character = CharacterCue(
            role="construtor",
            expression=fb.character_expression,
            pose=fb.character_pose,
            position=pos,  # type: ignore[arg-type]
        )
        beats.append(
            SceneBeat(
                id=f"beat-{idx + 1}",
                section_label=fb.section_label.upper(),
                visual_style=fb.visual_style,
                headline=_clamp_short_label(fb.headline, max_words=4, fallback=fb.section_label),
                sublabel=_clamp_short_label(fb.sublabel, max_words=4, fallback="") or None,
                highlight_stat=fb.highlight_stat,
                compare_left=fb.compare_left,
                compare_right=fb.compare_right,
                narration=fb.narration,
                asset_index=fb.asset_index if fb.asset_index is not None else idx,
                character=character,
                drawing=drawing,
            )
        )
    return ScriptPlan(
        topic_title=flat.topic_title,
        beats=beats,
        cta_text=flat.cta_text,
        seo_title=flat.seo_title,
        seo_description=flat.seo_description,
        hashtags=flat.hashtags,
    )


def enrich_visual_beats(
    script: ScriptPlan,
    num_assets: int,
    assets: list[MediaAsset] | None = None,
) -> ScriptPlan:
    """Garante Construtor como apresentador fixo, mídia coerente com a fala e zero desenhos genéricos."""
    presenter_poses: list[tuple[CharacterExpression, CharacterPose]] = [
        ("shocked", "point_board"),
        ("happy_open", "point_board"),
        ("focused", "thinking"),
        ("happy_open", "point_board"),
        ("focused", "point_board"),
        ("thinking", "thinking"),
        ("happy_open", "point_board"),
        ("focused", "lift_pillar"),
        ("happy_closed", "point_board"),
        ("happy_ecstatic", "celebrate"),
    ]
    fallback_positions = ["left", "right", "left", "right", "center"]

    if num_assets >= 2 and not any(b.visual_style == "ken_burns" for b in script.beats):
        for photo_idx in (2, min(len(script.beats) - 2, 8)):
            if 0 < photo_idx < len(script.beats):
                script.beats[photo_idx].visual_style = "ken_burns"

    generic_kinds = {"construction_blocks", "arch_load"}
    used_drawings: set[str] = set()
    prev_asset: int | None = None
    prev_pos: str | None = None
    prev_pose: CharacterPose | None = None
    prev_expr: CharacterExpression | None = None

    for idx, beat in enumerate(script.beats):
        beat.narration = sanitize_narration(beat.narration)
        if assets is not None:
            beat.narration = expand_spoken_numbers(beat.narration)
        beat.headline = _clamp_short_label(beat.headline, max_words=4, fallback=beat.section_label)
        if beat.sublabel:
            beat.sublabel = _clamp_short_label(beat.sublabel, max_words=4, fallback="") or None

        if beat.compare_left and beat.compare_left.lower().endswith((".jpg", ".png", ".jpeg", ".webp")):
            beat.compare_left = beat.headline
        if beat.compare_right and beat.compare_right.lower().endswith((".jpg", ".png", ".jpeg", ".webp")):
            beat.compare_right = beat.sublabel or "DETALHE"

        beat.camera_motion = _infer_camera_motion(beat, idx)
        beat.stage = _infer_stage(beat, idx)

        specific = _infer_drawing_from_narration(beat.narration, beat.headline)
        if beat.visual_style == "ken_burns" or (idx == 0 and num_assets > 0):
            beat.drawing = None
        elif specific is not None and specific.kind not in used_drawings:
            beat.drawing = specific
            used_drawings.add(specific.kind)
        elif beat.drawing is not None and beat.drawing.kind == "custom_svg" and beat.drawing.customElements:
            used_drawings.add(beat.drawing.kind)
        elif num_assets > 0:
            # Sem fotos reais ou sem diagrama temático exato: evita desenhar aqueduto/cúpula onde não existe
            beat.drawing = None
        elif beat.drawing is not None and (
            beat.drawing.kind in generic_kinds or beat.drawing.kind in used_drawings
        ):
            beat.drawing = None
        elif beat.drawing is not None:
            used_drawings.add(beat.drawing.kind)

        default_expr, default_pose = presenter_poses[idx % len(presenter_poses)]
        expr = default_expr
        pose = default_pose
        pos = fallback_positions[idx % len(fallback_positions)]
        if beat.character is not None:
            expr = beat.character.expression
            pose = beat.character.pose
            if beat.character.position in {"left", "right", "center"} and beat.character.position != prev_pos:
                pos = beat.character.position
        if pos == prev_pos:
            pos = "right" if prev_pos == "left" else "left"
        if pose == prev_pose:
            pose = default_pose if default_pose != prev_pose else "thinking"
        if expr == prev_expr:
            expr = default_expr if default_expr != prev_expr else "happy_open"
        prev_pos = pos
        prev_pose = pose
        prev_expr = expr

        beat.character = CharacterCue(
            role="construtor",
            expression=expr,
            pose=pose,
            position=pos,  # type: ignore[arg-type]
        )

        if num_assets <= 0:
            beat.asset_index = None
        elif assets:
            chosen = _pick_semantic_asset_index(beat, idx, assets, prev_asset)
            beat.asset_index = chosen
            prev_asset = chosen
        else:
            beat.asset_index = (
                beat.asset_index
                if beat.asset_index is not None and 0 <= beat.asset_index < num_assets
                else (idx % num_assets)
            )

    return script


def run_scriptwriter(
    dossier: ResearchDossier,
    job_dir: Path,
    llm: JsonLLMClient,
    min_words: int = MIN_NARRATION_WORDS,
) -> ScriptPlan:
    """Gera roteiro em 2 estágios (Escaleta de Retenção -> Locução Oral) com auditoria automática."""
    facts_block = "\n".join(f"- {f}" for f in dossier.facts) or dossier.summary
    assets_info = (
        "\n".join(f"[{idx}] {a.title}" for idx, a in enumerate(dossier.assets))
        or "Nenhuma imagem disponível."
    )

    outline = llm.generate_json(
        system_prompt=OUTLINE_SYSTEM_PROMPT,
        user_prompt=(
            f"Tema: {dossier.topic}\n"
            f"Fotos disponíveis:\n{assets_info}\n\n"
            f"Resumo:\n{dossier.summary}\n\n"
            f"Fatos arquitetônicos verificados:\n{facts_block}\n"
        ),
        schema=_RetentionOutline,
        temperature=0.45,
        num_predict=1800,
    )

    draft_flat = llm.generate_json(
        system_prompt=WRITER_SYSTEM_PROMPT,
        user_prompt=(
            f"Dossiê factual:\n{facts_block}\n\n"
            f"Escaleta de retenção aprovada (escreva 10-11 cenas com 20-25 palavras cada, >= {min_words} palavras totais):\n"
            f"{outline.model_dump_json(indent=2)}"
        ),
        schema=_FlatScriptPlan,
        temperature=0.55,
        num_predict=2600,
    )

    best_plan = _flat_to_script_plan(draft_flat)
    best_issues = diagnose_script_issues(best_plan, dossier, min_words=min_words)

    for attempt in range(2):
        if not best_issues:
            break
        issues_bullet = "\n".join(f"- {iss}" for iss in best_issues)
        refined_flat = llm.generate_json(
            system_prompt=REFINER_SYSTEM_PROMPT,
            user_prompt=(
                f"Fatos arquitetônicos reais:\n{facts_block}\n\n"
                f"PROBLEMAS ENCONTRADOS (corrija todos):\n{issues_bullet}\n\n"
                f"Roteiro atual ({count_narration_words(best_plan)} palavras em {len(best_plan.beats)} cenas):\n"
                f"{draft_flat.model_dump_json(indent=2)}"
            ),
            schema=_FlatScriptPlan,
            temperature=0.4 + (attempt * 0.1),
            num_predict=2600,
        )
        candidate = _flat_to_script_plan(refined_flat)
        cand_issues = diagnose_script_issues(candidate, dossier, min_words=min_words)
        if len(cand_issues) <= len(best_issues) or count_narration_words(candidate) > count_narration_words(best_plan):
            best_plan = candidate
            best_issues = cand_issues
            draft_flat = refined_flat

    if not best_plan.beats:
        raise LLMError("Roteirista não gerou cenas válidas.")

    final_plan = enrich_visual_beats(
        best_plan,
        num_assets=len(dossier.assets),
        assets=dossier.assets,
    )
    (job_dir / "script_plan.json").write_text(
        final_plan.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return final_plan
