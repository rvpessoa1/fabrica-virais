"""Agente 6: Minerador Viral em Tempo Real (Google Trends, Wikipedia Top, News, Reddit, YouTube)."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from pydantic import BaseModel, Field

from src.config import CURATED_TOPICS, JOBS_DIR, ROOT_DIR, WIKIMEDIA_USER_AGENT
from src.llm import JsonLLMClient, LLMError
from src.schemas import DrawingKind, slugify


class TopicIdea(BaseModel):
    """Pauta viral minerada com fonte de tendência e ângulo de curiosidade."""

    topic: str
    hook_angle: str
    why_viral: str
    trend_source: str = "google_trends"
    suggested_drawing: DrawingKind = "custom_svg"


class MinedTopicsResult(BaseModel):
    """Lista ranqueada de pautas em alta produzida pelo Minerador Viral."""

    ideas: list[TopicIdea] = Field(default_factory=list)


MINER_SYSTEM_PROMPT = """Você é o estrategista-chefe de um canal dark de VIRAIS E CURIOSIDADES EM ALTA (Shorts/Reels/TikTok).
Com base nos sinais REAIS que estão viralizando neste momento (Google Trends Brasil, artigos mais lidos na Wikipédia, Google News e Reddit), proponha exatamente 5 pautas inéditas em português do Brasil.

REGRAS OBRIGATÓRIAS:
1. Cada pauta deve conectar algo que está em alta / viralizando agora (ou despertando picos de busca) a uma ENTIDADE, FENÔMENO, EVENTO, INOVAÇÃO OU CASO REAL VERIFICÁVEL (com nome próprio específico para ter fatos e fotos reais na Wikipédia/Wikimedia).
2. Evite fofoca efêmera sem substância factual, política partidária tóxica ou tragédias sensíveis. Prefira: ciência viral, tecnologia/IA, casos históricos surpreendentes, comportamento humano, economia curiosa, espaço, recordes e fenômenos do momento.
3. Formato de `topic`: 1 frase magnética citando a entidade/assunto real (ex.: 'Por que todo mundo está falando da nova bateria de estado sólido da Toyota', 'O fenômeno espacial que fez o cometa brilhante bater recordes de buscas hoje').
4. `hook_angle` (até 10 palavras), `why_viral` (até 12 palavras), `trend_source` (origem do sinal), `suggested_drawing` ("custom_svg").
5. NUNCA repita slugs já produzidos. Retorne apenas JSON válido no schema `MinedTopicsResult`."""


def _fetch_google_trends_br(limit: int = 15) -> list[str]:
    """Lê buscas que estão explodindo nas últimas horas no Brasil via RSS oficial do Google Trends."""
    try:
        resp = requests.get(
            "https://trends.google.com/trending/rss?geo=BR",
            headers={"User-Agent": WIKIMEDIA_USER_AGENT},
            timeout=10,
        )
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        items: list[str] = []
        for item in root.findall(".//item")[:limit]:
            title_el = item.find("title")
            if title_el is not None and title_el.text:
                items.append(title_el.text.strip())
        return list(dict.fromkeys(items))
    except Exception:
        return []


def _fetch_wikipedia_top_views(limit: int = 15) -> list[str]:
    """Consulta os artigos com pico de acesso nas últimas 48h na Wikipédia em português."""
    ignored_prefixes = (
        "Especial:", "Wikipédia:", "Portal:", "Ficheiro:", "Ajuda:", "Categoria:", "Predefinição:",
    )
    ignored_titles = {"Wikipédia:Página_principal", "Página_principal", "Main_Page", "-"}
    for days_back in (1, 2):
        target_day = datetime.now(timezone.utc) - timedelta(days=days_back)
        url = (
            "https://wikimedia.org/api/rest_v1/metrics/pageviews/top/"
            f"pt.wikipedia/all-access/{target_day:%Y/%m/%d}"
        )
        try:
            resp = requests.get(url, headers={"User-Agent": WIKIMEDIA_USER_AGENT}, timeout=10)
            if resp.status_code != 200:
                continue
            articles = resp.json().get("items", [{}])[0].get("articles", [])
            cleaned: list[str] = []
            for art in articles:
                raw_title = str(art.get("article", "")).strip()
                if not raw_title or raw_title in ignored_titles:
                    continue
                if any(raw_title.startswith(p) for p in ignored_prefixes):
                    continue
                cleaned.append(raw_title.replace("_", " "))
                if len(cleaned) >= limit:
                    break
            if cleaned:
                return cleaned
        except Exception:
            continue
    return []


def _fetch_google_news_br(limit: int = 10) -> list[str]:
    """Lê manchetes recentes do Google News Brasil (ciência, tecnologia e curiosidades)."""
    feeds = [
        "https://news.google.com/rss/headlines/section/topic/SCIENCE?hl=pt-BR&gl=BR&ceid=BR:pt-419",
        "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=pt-BR&gl=BR&ceid=BR:pt-419",
    ]
    headlines: list[str] = []
    for feed_url in feeds:
        try:
            resp = requests.get(feed_url, headers={"User-Agent": WIKIMEDIA_USER_AGENT}, timeout=10)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            for item in root.findall(".//item")[: limit // 2 + 1]:
                title_el = item.find("title")
                if title_el is not None and title_el.text:
                    headlines.append(title_el.text.strip())
        except Exception:
            continue
    return list(dict.fromkeys(headlines))[:limit]


def _fetch_youtube_suggestions(seeds: list[str]) -> list[str]:
    """Consulta o autocomplete público do YouTube em português (custo zero)."""
    suggestions: list[str] = []
    for seed in seeds:
        try:
            resp = requests.get(
                "https://suggestqueries.google.com/complete/search",
                params={"client": "firefox", "ds": "yt", "hl": "pt", "q": seed},
                headers={"User-Agent": WIKIMEDIA_USER_AGENT},
                timeout=8,
            )
            resp.raise_for_status()
            payload = resp.json()
            if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list):
                suggestions.extend(str(item) for item in payload[1][:5])
        except Exception:
            continue
    return list(dict.fromkeys(suggestions))


def _fetch_viral_reddit_titles(limit: int = 8) -> list[str]:
    """Lê tópicos em alta do dia em comunidades virais globais (JSON público)."""
    titles: list[str] = []
    for sub in ("Damnthatsinteresting", "todayilearned"):
        try:
            resp = requests.get(
                f"https://www.reddit.com/r/{sub}/top.json",
                params={"t": "day", "limit": max(3, limit // 2)},
                headers={"User-Agent": WIKIMEDIA_USER_AGENT},
                timeout=10,
            )
            resp.raise_for_status()
            children = resp.json().get("data", {}).get("children", [])
            titles.extend(
                str(c.get("data", {}).get("title", "")).strip()
                for c in children
                if c.get("data", {}).get("title")
            )
        except Exception:
            continue
    return list(dict.fromkeys(titles))[:limit]


TOPIC_HISTORY_PATH = ROOT_DIR / "topic_history.json"


def load_topic_history(history_path: Path = TOPIC_HISTORY_PATH) -> list[str]:
    """Lê lista de slugs já produzidos registrada na raiz do repositório."""
    if not history_path.exists():
        return []
    try:
        data = json.loads(history_path.read_text(encoding="utf-8"))
        return [str(s) for s in data if isinstance(s, str) and s.strip()]
    except Exception:
        return []


def record_topic_history(topic: str, history_path: Path = TOPIC_HISTORY_PATH) -> None:
    """Registra o slug produzido em `topic_history.json` evitando repetição na nuvem."""
    slug = slugify(topic)
    current = load_topic_history(history_path)
    if slug not in current:
        current.append(slug)
        history_path.write_text(
            json.dumps(current, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )


def list_existing_job_slugs(
    jobs_dir: Path = JOBS_DIR,
    history_path: Path = TOPIC_HISTORY_PATH,
) -> set[str]:
    """Retorna slugs já existentes em `jobs/` e no histórico persistido."""
    slugs = set(load_topic_history(history_path))
    if jobs_dir.exists():
        slugs.update(p.name for p in jobs_dir.iterdir() if p.is_dir())
    return slugs


def run_miner(
    llm: JsonLLMClient | None = None,
    jobs_dir: Path = JOBS_DIR,
    count: int = 5,
) -> MinedTopicsResult:
    """Coleta tendências virais em tempo real e gera 5 pautas em `jobs/mined_topics.json`."""
    trends_br = _fetch_google_trends_br(limit=15)
    wiki_top = _fetch_wikipedia_top_views(limit=15)
    news_br = _fetch_google_news_br(limit=10)
    reddit_titles = _fetch_viral_reddit_titles(limit=8)
    yt_terms = _fetch_youtube_suggestions(
        [
            "por que esta todo mundo falando",
            "o que aconteceu com",
            "descoberta cientifica",
            "curiosidade bizarra",
        ]
    )
    existing_slugs = list_existing_job_slugs(jobs_dir)

    ideas: list[TopicIdea] = []
    has_signals = any([trends_br, wiki_top, news_br, reddit_titles, yt_terms])
    if llm is not None and has_signals:
        user_prompt = (
            f"Temas já produzidos (não repetir slugs): {sorted(existing_slugs)}\n\n"
            f"1) Google Trends Brasil (agora):\n"
            + ("\n".join(f"- {t}" for t in trends_br) or "Nenhum")
            + "\n\n2) Artigos mais lidos na Wikipédia PT (pico recente):\n"
            + ("\n".join(f"- {t}" for t in wiki_top) or "Nenhum")
            + "\n\n3) Google News Ciência & Tecnologia (BR):\n"
            + ("\n".join(f"- {t}" for t in news_br) or "Nenhum")
            + "\n\n4) Buscas YouTube PT & Reddit em alta:\n"
            + ("\n".join(f"- {t}" for t in (yt_terms[:10] + reddit_titles[:6])) or "Nenhum")
        )
        try:
            res = llm.generate_json(
                system_prompt=MINER_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                schema=MinedTopicsResult,
                temperature=0.6,
            )
            ideas = [
                idea for idea in res.ideas if slugify(idea.topic) not in existing_slugs
            ][:count]
        except LLMError:
            ideas = []

    if not ideas:
        for topic in CURATED_TOPICS:
            if slugify(topic) not in existing_slugs:
                ideas.append(
                    TopicIdea(
                        topic=topic,
                        hook_angle="Curiosidade viral documentada com prova visual",
                        why_viral="Gancho imediato de alto interesse com fatos verificáveis",
                        trend_source="curated_viral_pool",
                        suggested_drawing="custom_svg",
                    )
                )
            if len(ideas) >= count:
                break

    result = MinedTopicsResult(ideas=ideas)
    jobs_dir.mkdir(parents=True, exist_ok=True)
    (jobs_dir / "mined_topics.json").write_text(
        result.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return result
