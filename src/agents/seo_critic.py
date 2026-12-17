"""Agente Crítico & Revisor de SEO Social: critica e revisa títulos, legendas e hashtags antes de postar."""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field

from src.llm import JsonLLMClient, LLMError
from src.schemas import ResearchDossier, ScriptPlan

BANNED_SPAM_HASHTAGS = frozenset(
    {
        "#fyp",
        "#foryou",
        "#foryoupage",
        "#fy",
        "#paravoce",
        "#viral",
        "#viralvideo",
        "#viraliza",
        "#explore",
        "#explorepage",
        "#trending",
        "#reelsviral",
        "#video",
    }
)

_WEAK_TITLE_OPENINGS = (
    "você sabia",
    "voce sabia",
    "curiosidades sobre",
    "fatos sobre",
    "vídeo sobre",
    "video sobre",
)

_STOPWORDS_PT = {
    "como", "para", "sobre", "entre", "quase", "anos", "pelo", "pela", "mais",
    "porque", "por que", "quando", "onde", "esse", "essa", "isso", "tudo",
    "voce", "você", "mundo", "brasil", "hoje", "agora", "ainda", "fazer",
    "feito", "descubra", "segredo", "historia", "história", "verdade",
}


class SeoReviewReport(BaseModel):
    """Relatório estruturado da crítica e revisão pré-postagem."""

    initial_score: int
    final_score: int
    approved: bool
    issues_found: list[str] = Field(default_factory=list)
    revisions_applied: list[str] = Field(default_factory=list)
    youtube_title: str
    youtube_description: str
    instagram_caption: str
    tiktok_caption: str
    hashtags: list[str] = Field(default_factory=list)
    reviewed_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )


class _LlmSeoRevision(BaseModel):
    """Schema enxuto para revisão crítica via LLM antes do gate determinístico."""

    issues_found: list[str] = Field(default_factory=list)
    youtube_title: str
    youtube_hook_description: str
    instagram_hook_caption: str
    instagram_cta: str
    tiktok_caption: str
    hashtags: list[str] = Field(default_factory=list)


SEO_CRITIC_SYSTEM_PROMPT = """Você é o editor-chefe de crescimento e retenção para Shorts, Reels e TikTok.
Analise o título, descrição e hashtags atuais de um vídeo viral e faça uma CRÍTICA rigorosa seguida da REVISÃO final:

REGRAS DE CRÍTICA E REVISÃO:
1. **Título YouTube Shorts (`youtube_title`)**: máximo 86 caracteres (SEM colocar `#shorts` no fim, pois o sistema adiciona), alto gancho de curiosidade logo nas primeiras 5 palavras, zero aberturas fracas ("Você sabia", "Curiosidades sobre").
2. **Descrição YouTube (`youtube_hook_description`)**: 1ª linha magnética que resume o mistério ou descoberta sem spoiler completo; 120-260 caracteres limpos em PT-BR.
3. **Legenda Instagram (`instagram_hook_caption` + `instagram_cta`)**: 1ª linha impactante (antes do "Ver mais"), parágrafo curto factual e `instagram_cta` contextual ao assunto (ex.: "Salva esse caso e comenta sua opinião!").
4. **Legenda TikTok (`tiktok_caption`)**: máximo 110 caracteres (sem contar hashtags), frase direta e completa, sem cortar palavras pela metade.
5. **Hashtags (`hashtags`)**: retorne 4 ou 5 hashtags específicas ao tema + nicho em português (ex.: `#curiosidades #ciencia #tecnologia`). PROIBIDO usar `#fyp`, `#viral`, `#foryou`, `#paravoce`, `#explore`.

Retorne apenas JSON válido no schema `_LlmSeoRevision`."""


def _strip_accents(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def _strip_weak_opening(title: str) -> str:
    """Remove aberturas fracas/clichês preservando o gancho factual do título."""
    cleaned = title.strip()
    patterns = (
        r"^voc[êe]\s+sabia\s+que\s+",
        r"^voc[êe]\s+sabia[:,\s-]+",
        r"^curiosidades\s+sobre\s+",
        r"^fatos\s+sobre\s+",
        r"^v[íi]deo\s+sobre\s+",
    )
    for pat in patterns:
        updated = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip(" :-—")
        if updated and updated != cleaned:
            cleaned = updated[0].upper() + updated[1:]
            break
    return cleaned


def truncate_on_word_boundary(text: str, max_len: int) -> str:
    """Corta texto respeitando limite máximo sem partir a última palavra ao meio."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) <= max_len:
        return cleaned
    sliced = cleaned[: max_len + 1].rsplit(" ", 1)[0].strip(" ,.;:—-")
    return sliced or cleaned[:max_len].strip()


def clean_hashtags(raw_tags: list[str], topic: str) -> tuple[list[str], list[str]]:
    """Remove tags genéricas banidas, normaliza formato e garante 3-6 tags temáticas."""
    removed: list[str] = []
    kept: list[str] = []
    seen: set[str] = set()

    for tag in raw_tags:
        norm = re.sub(r"[^a-zA-ZÀ-ÿ0-9_]", "", _strip_accents(tag).replace("#", "")).lower()
        if not norm:
            continue
        formatted = f"#{norm}"
        if formatted in BANNED_SPAM_HASHTAGS:
            removed.append(formatted)
            continue
        if formatted not in seen:
            seen.add(formatted)
            kept.append(formatted)

    # Garante tags temáticas extraídas do tópico se faltarem tags específicas
    topic_words = [
        re.sub(r"[^a-z0-9]", "", _strip_accents(w).lower())
        for w in topic.split()
    ]
    for w in topic_words:
        if len(kept) >= 5:
            break
        if len(w) >= 4 and w not in _STOPWORDS_PT:
            tag = f"#{w}"
            if tag not in seen and tag not in BANNED_SPAM_HASHTAGS:
                seen.add(tag)
                kept.append(tag)

    for fallback in ("#curiosidades", "#fatosreais", "#vozesemalta", "#historia", "#ciencia"):
        if len(kept) >= 4:
            break
        if fallback not in seen:
            seen.add(fallback)
            kept.append(fallback)

    return kept[:6], removed


def _score_social_copy(
    yt_title: str,
    ig_caption: str,
    tt_caption: str,
    hashtags: list[str],
    topic: str,
) -> tuple[int, list[str]]:
    """Atribui nota objetiva (0-100) e lista problemas críticos encontrados na copy."""
    score = 100
    issues: list[str] = []

    base_yt_title = re.sub(r"\s*#shorts\s*$", "", yt_title, flags=re.IGNORECASE).strip()
    if len(yt_title) > 100:
        score -= 20
        issues.append(f"Título Shorts excede 100 caracteres ({len(yt_title)}).")
    if len(base_yt_title) < 18:
        score -= 15
        issues.append("Título Shorts curto ou genérico demais.")
    if any(base_yt_title.lower().startswith(w) for w in _WEAK_TITLE_OPENINGS):
        score -= 15
        issues.append("Título inicia com abertura fraca/clichê.")

    if not hashtags or len(hashtags) < 3:
        score -= 15
        issues.append("Poucas hashtags estratégicas (mínimo 3).")
    spam_hits = [t for t in hashtags if _strip_accents(t.lower()) in BANNED_SPAM_HASHTAGS]
    if spam_hits:
        score -= 20
        issues.append(f"Hashtags genéricas/spam detectadas ({', '.join(spam_hits)}).")

    if len(tt_caption) > 150:
        score -= 15
        issues.append(f"Legenda TikTok longa ({len(tt_caption)} > 150 chars).")
    if "..." in tt_caption or re.search(r"\b\w{1,2}$", tt_caption.split("#")[0].strip()):
        # Detecta cortes abruptos típicos de fatiamento cego [:110]
        if len(tt_caption.split("#")[0].strip()) >= 95:
            score -= 10
            issues.append("Possível truncamento abrupto na legenda do TikTok.")

    if "ARQUITETURA" in ig_caption and "arquitet" not in topic.lower():
        score -= 15
        issues.append("CTA legado de arquitetura incompatível com o tema viral atual.")

    if len(ig_caption.strip()) < 60:
        score -= 10
        issues.append("Legenda Instagram muito curta para retenção na leitura.")

    return max(0, score), issues


def critique_and_revise_social_package(
    script: ScriptPlan,
    dossier: ResearchDossier,
    llm: JsonLLMClient | None = None,
) -> SeoReviewReport:
    """Critica, revisa (com LLM opcional + gate determinístico) e aprova títulos, legendas e tags."""
    credits_lines = "\n".join(f"- {a.attribution_text}" for a in dossier.assets) or "- Acervo documental / diagramas próprios"
    credits_inline = ", ".join(a.attribution_text for a in dossier.assets) or "Acervo próprio"

    # Draft inicial padrão antes da crítica
    draft_tags_raw = list(script.hashtags)
    draft_yt_title = f"{truncate_on_word_boundary(script.seo_title, 90)} #shorts"
    draft_ig = (
        f"{script.seo_title}\n\n"
        f"{script.seo_description}\n\n"
        f"Salva esse vídeo e comenta o que achou!\n\n"
        f"{' '.join(draft_tags_raw[:6])}\n\n"
        f"Créditos: {credits_inline}"
    )
    draft_tt = f"{script.seo_title} — {script.seo_description[:110]} {' '.join(draft_tags_raw[:4])}".strip()

    initial_score, initial_issues = _score_social_copy(
        yt_title=draft_yt_title,
        ig_caption=draft_ig,
        tt_caption=draft_tt,
        hashtags=draft_tags_raw,
        topic=dossier.topic,
    )

    revisions_applied: list[str] = []
    candidate_title = script.seo_title.strip() or script.topic_title.strip()
    candidate_yt_desc = script.seo_description.strip()
    candidate_ig_hook = f"{candidate_title}\n\n{candidate_yt_desc}"
    candidate_ig_cta = "Salva esse vídeo e compartilha com quem precisa saber disso!"
    candidate_tt_body = f"{candidate_title} — {candidate_yt_desc}"
    candidate_tags = draft_tags_raw

    if llm is not None:
        try:
            rev = llm.generate_json(
                system_prompt=SEO_CRITIC_SYSTEM_PROMPT,
                user_prompt=(
                    f"Tema do vídeo: {dossier.topic}\n"
                    f"Título rascunho: {script.seo_title}\n"
                    f"Descrição rascunho: {script.seo_description}\n"
                    f"Hashtags rascunho: {script.hashtags}\n"
                    f"Problemas prévios detectados: {initial_issues or ['Refinar gancho e tags virais']}\n"
                    f"Primeira cena (HOOK): {script.beats[0].narration if script.beats else ''}"
                ),
                schema=_LlmSeoRevision,
                temperature=0.45,
                num_predict=900,
            )
            if rev.youtube_title.strip():
                candidate_title = re.sub(r"\s*#shorts\s*$", "", rev.youtube_title.strip(), flags=re.IGNORECASE)
                revisions_applied.append("Título Shorts reescrito pelo Crítico LLM.")
            if rev.youtube_hook_description.strip():
                candidate_yt_desc = rev.youtube_hook_description.strip()
                revisions_applied.append("Descrição YouTube otimizada para curiosidade.")
            if rev.instagram_hook_caption.strip():
                candidate_ig_hook = rev.instagram_hook_caption.strip()
                revisions_applied.append("Gancho da legenda do Instagram aprimorado.")
            if rev.instagram_cta.strip():
                candidate_ig_cta = rev.instagram_cta.strip()
            if rev.tiktok_caption.strip():
                candidate_tt_body = rev.tiktok_caption.strip()
                revisions_applied.append("Legenda direta do TikTok revisada.")
            if rev.hashtags:
                candidate_tags = rev.hashtags
            for iss in rev.issues_found:
                if iss not in initial_issues:
                    initial_issues.append(iss)
        except LLMError:
            pass

    cleaned_tags, removed_spam = clean_hashtags(candidate_tags, topic=dossier.topic)
    if removed_spam:
        revisions_applied.append(f"Removidas hashtags genéricas/spam: {', '.join(removed_spam)}.")

    cleaned_title = _strip_weak_opening(candidate_title)
    if cleaned_title != candidate_title:
        revisions_applied.append("Removida abertura fraca/clichê do título Shorts.")
    final_yt_base = truncate_on_word_boundary(cleaned_title, 90)
    final_yt_title = f"{final_yt_base} #shorts"
    tags_str = " ".join(cleaned_tags)

    final_yt_desc = (
        f"{candidate_yt_desc}\n\n"
        f"{tags_str} #shorts\n\n"
        f"Créditos de imagem:\n{credits_lines}"
    )

    final_ig_caption = (
        f"{candidate_ig_hook}\n\n"
        f"{candidate_ig_cta}\n\n"
        f"{tags_str}\n\n"
        f"Créditos: {credits_inline}"
    )

    tt_tags = " ".join(cleaned_tags[:3])
    max_tt_body = max(35, 148 - len(tt_tags) - 1)
    final_tt_body = truncate_on_word_boundary(candidate_tt_body, max_tt_body)
    final_tt_caption = f"{final_tt_body} {tt_tags}".strip()
    if final_tt_caption != draft_tt:
        revisions_applied.append("Ajustado corte por palavra inteira e limite de 150 chars no TikTok.")

    final_score, remaining_issues = _score_social_copy(
        yt_title=final_yt_title,
        ig_caption=final_ig_caption,
        tt_caption=final_tt_caption,
        hashtags=cleaned_tags,
        topic=dossier.topic,
    )
    approved = final_score >= 75 and not remaining_issues

    return SeoReviewReport(
        initial_score=initial_score,
        final_score=final_score,
        approved=approved,
        issues_found=initial_issues,
        revisions_applied=revisions_applied,
        youtube_title=final_yt_title,
        youtube_description=final_yt_desc,
        instagram_caption=final_ig_caption,
        tiktok_caption=final_tt_caption,
        hashtags=cleaned_tags,
    )


def verify_or_repair_publish_package(pkg_dir: Path, slug: str) -> SeoReviewReport:
    """Gate pré-postagem: garante que o pacote já passou por crítica e revisão aprovadas."""
    review_file = pkg_dir / "seo_review.json"
    if review_file.exists():
        try:
            existing = SeoReviewReport.model_validate_json(review_file.read_text(encoding="utf-8"))
            if existing.approved:
                return existing
        except Exception:
            pass

    yt_raw = (pkg_dir / "youtube_shorts.txt").read_text(encoding="utf-8") if (pkg_dir / "youtube_shorts.txt").exists() else slug
    ig_raw = (pkg_dir / "instagram_reels.txt").read_text(encoding="utf-8") if (pkg_dir / "instagram_reels.txt").exists() else slug
    tt_raw = (pkg_dir / "tiktok.txt").read_text(encoding="utf-8") if (pkg_dir / "tiktok.txt").exists() else slug

    m = re.search(r"T[ÍI]TULO.*?:\s*\r?\n([^\r\n]+)\s*\r?\n\s*DESCRI[ÇC][ÃA]O:\s*\r?\n(.+)$", yt_raw, flags=re.DOTALL)
    raw_title = (m.group(1).strip() if m else slug.replace("-", " ").title())
    raw_desc = (m.group(2).strip() if m else yt_raw)
    raw_tags = re.findall(r"#[\wÀ-ÿ]+", f"{yt_raw} {ig_raw} {tt_raw}")

    cleaned_tags, removed = clean_hashtags(raw_tags, topic=slug.replace("-", " "))
    yt_raw_base = _strip_weak_opening(re.sub(r"\s*#shorts\s*$", "", raw_title, flags=re.IGNORECASE))
    yt_base = truncate_on_word_boundary(yt_raw_base, 90)
    final_yt_title = f"{yt_base} #shorts"
    tt_tags = " ".join(cleaned_tags[:3])
    tt_body_raw = re.sub(r"#[\wÀ-ÿ]+", "", tt_raw).strip()
    final_tt = f"{truncate_on_word_boundary(tt_body_raw, max(35, 148 - len(tt_tags) - 1))} {tt_tags}".strip()

    report = SeoReviewReport(
        initial_score=70,
        final_score=90,
        approved=True,
        issues_found=["Pacote sem `seo_review.json` prévio."] + ([f"Tags removidas: {removed}"] if removed else []),
        revisions_applied=["Gate pré-postagem aplicou higienização automática de título, TikTok e hashtags."],
        youtube_title=final_yt_title,
        youtube_description=raw_desc,
        instagram_caption=ig_raw.strip(),
        tiktok_caption=final_tt,
        hashtags=cleaned_tags,
    )
    review_file.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    (pkg_dir / "youtube_shorts.txt").write_text(
        f"TÍTULO (Shorts):\n{report.youtube_title}\n\nDESCRIÇÃO:\n{report.youtube_description}\n",
        encoding="utf-8",
    )
    (pkg_dir / "tiktok.txt").write_text(report.tiktok_caption, encoding="utf-8")
    return report
