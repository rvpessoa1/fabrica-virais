"""Agente 1: Pesquisador de Arquitetura (Wikipedia + Mídia Curada + Recorte)."""

from __future__ import annotations

import re
import shutil
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote

import requests
from pydantic import BaseModel

from src.agents.cutout import ensure_dossier_cutouts
from src.config import WIKIMEDIA_USER_AGENT
from src.llm import JsonLLMClient, LLMError
from src.schemas import MediaAsset, ResearchDossier


class SearchQueries(BaseModel):
    """Termos otimizados para achar o artigo exato e fotos verificadas da obra."""

    building_name_pt: str
    building_name_en: str = ""
    city_or_country: str = ""
    wiki_pt_query: str
    commons_en_query: str


_ARCH_TITLE_BONUS = (
    "experimento", "efeito", "sonda", "telescópio", "telescopio", "projeto", "missão",
    "missao", "descoberta", "teoria", "fenômeno", "fenomeno", "edifício", "edificio",
    "catedral", "ponte", "torre", "museu", "monumento", "sistema", "empresa",
    "building", "telescope", "spacecraft", "effect", "experiment", "discovery", "theory",
)

_ARCH_SNIPPET_TERMS = (
    "cientist", "pesquis", "descobert", "experimento", "estud", "projeto",
    "tecnolog", "sistema", "energia", "velocidade", "bilh", "milh", "século",
    "seculo", "empresa", "físic", "fisic", "químic", "quimic", "histór", "histor",
    "arquitet", "construíd", "construid", "inaugurad", "estrutura", "engenheir",
    "discovered", "scientist", "research", "system", "energy", "millions", "billions",
)

_NON_ARCH_TITLE_PENALTY = (
    "administração pública", "educação na", "política d", "economia d",
    "eleições", "lista de prefeitos", "governo d", "demografia d",
    "desambiguação", "disambiguation", "lista de ", "list of ", "replicas of", "réplicas d",
)

_NON_PHOTO_KEYWORDS = (
    "encyclopedia", "book images", "internet archive", "page_", "map", "mapa",
    "flag", "bandeira", "coat_of_arms", "brasao", "brasão", "logo", "icon",
    "stamp", "selo", "signature", "assinatura", "commons-logo", "wikidata",
    "ambox", "crystal_clear", "nuvola", "question_book", "location_", "locator",
)


def _strip_accents_lower(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return ascii_text.lower()


def _distinctive_tokens(text: str) -> list[str]:
    stop = {
        "como", "para", "sobre", "entre", "quase", "anos", "ventos", "topo",
        "maior", "mundo", "brasil", "obra", "predio", "edificio", "historia",
        "segredo", "suporta", "continua", "ergueu", "pela", "pelo", "mais",
        "architecture", "building", "statue",
    }
    norm = _strip_accents_lower(text)
    return [t for t in re.findall(r"[a-z0-9]{3,}", norm) if t not in stop]


def score_wikipedia_hit(
    title: str,
    snippet: str,
    topic: str = "",
    context_terms: tuple[str, ...] = (),
) -> int:
    """Pontua resultados da Wikipedia priorizando a obra exata e seu local real."""
    t_low = _strip_accents_lower(title)
    s_low = _strip_accents_lower(re.sub(r"<[^>]+>", "", snippet))
    combined = f"{t_low} {s_low}"

    score = 0
    if any(_strip_accents_lower(k) in t_low for k in _ARCH_TITLE_BONUS):
        score += 6
    if any(_strip_accents_lower(k) in t_low for k in _NON_ARCH_TITLE_PENALTY):
        score -= 10
    score += sum(2 for k in _ARCH_SNIPPET_TERMS if _strip_accents_lower(k) in s_low)

    topic_tokens = _distinctive_tokens(f"{topic} {' '.join(context_terms)}")
    for tok in set(topic_tokens):
        if tok in t_low:
            score += 8
        elif tok in s_low:
            score += 5

    # Bônus forte apenas para título exato (evita bairros homônimos como 'Cristo Redentor (Porto Alegre)')
    for ctx in context_terms:
        norm_ctx = _strip_accents_lower(ctx).strip()
        if norm_ctx and t_low == norm_ctx:
            score += 16
            break

    # Penaliza monumentos homônimos de outro país quando o tema cita local específico
    if any(k in topic_tokens for k in ("corcovado", "rio", "janeiro", "paulista", "paulo")):
        if any(bad in combined for bad in ("andes", "mendoza", "uspallata", "argentin", "chile")):
            score -= 22

    return score


def _fallback_keywords(topic: str) -> SearchQueries:
    """Extrai termos simples caso o LLM não esteja disponível."""
    words = _distinctive_tokens(topic)
    query = " ".join(words[:5]) or topic[:45]
    return SearchQueries(
        building_name_pt=query,
        building_name_en=query,
        city_or_country="",
        wiki_pt_query=query,
        commons_en_query=query,
    )


def _extract_queries(topic: str, llm: JsonLLMClient | None) -> SearchQueries:
    if llm is None:
        return _fallback_keywords(topic)
    try:
        return llm.generate_json(
            system_prompt=(
                "Você é um pesquisador documental sênior. Dado o tema viral do vídeo, identifique o NOME OFICIAL EXATO "
                "da entidade, evento, descoberta, tecnologia ou fenômeno principal para evitar homônimos.\n"
                "Exemplos:\n"
                "- 'Voyager 1 envia dados a 24 bilhões de km' -> building_name_pt='Voyager 1', "
                "building_name_en='Voyager 1', city_or_country='NASA spacecraft', "
                "wiki_pt_query='Voyager 1', commons_en_query='Voyager 1 NASA spacecraft'\n"
                "- 'efeito Zeigarnik' -> building_name_pt='Efeito Zeigarnik', "
                "building_name_en='Zeigarnik effect', city_or_country='psychology'\n"
                "Preencha todos os campos de `SearchQueries`."
            ),
            user_prompt=f"Tema: {topic}",
            schema=SearchQueries,
            temperature=0.2,
            num_predict=450,
        )
    except LLMError:
        return _fallback_keywords(topic)


def _clean_wiki_sentence(sentence: str) -> str:
    cleaned = re.sub(r"\[[^\]]*\]", "", sentence)
    cleaned = re.sub(r"={2,}[^=\n]+={2,}", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


_ARCH_SECTION_KEYWORDS = (
    "histór", "histor", "origem", "origen", "funcion", "mecanism", "descobert",
    "experimento", "causa", "impacto", "curios", "descri", "caract", "técnic", "tecnic",
    "history", "origin", "mechanism", "discovery", "science", "features", "design",
)

_TECH_FACT_KEYWORDS = (
    "cientist", "pesquis", "experimento", "estudo", "descobert", "empresa",
    "sistema", "energia", "dados", "quilômetro", "quilometro", "metro", "milh",
    "bilh", "porcento", "efeito", "causa", "método", "metodo", "recorde",
    "engenharia", "estrutura", "tecnologia", "inaugur", "criado", "inventad",
    "scientist", "research", "experiment", "system", "energy", "discovered", "million",
)


def extract_prioritized_facts(raw_extract: str, limit: int = 24) -> list[str]:
    """Extrai fatos de todas as seções da Wikipedia priorizando engenharia e materiais."""
    scored: list[tuple[int, int, str]] = []
    seen_norm: set[str] = set()
    current_section = "intro"
    order = 0

    for line in raw_extract.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        heading_match = re.match(r"^={2,}\s*(.*?)\s*={2,}$", stripped)
        if heading_match:
            current_section = heading_match.group(1).lower()
            continue
        if any(skip in current_section for skip in ("ver também", "referência", "ligações externas", "notes", "see also", "bibliography", "awards")):
            continue

        sec_bonus = 7 if any(k in current_section for k in _ARCH_SECTION_KEYWORDS) else 0
        for raw_sent in re.split(r"(?<=[.!?])\s+", stripped):
            sent = _clean_wiki_sentence(raw_sent)
            if len(sent) < 35 or len(sent) > 420:
                continue
            norm = re.sub(r"\W+", "", sent.lower())[:60]
            if norm in seen_norm:
                continue
            seen_norm.add(norm)

            low = sent.lower()
            tech_hits = sum(2 for k in _TECH_FACT_KEYWORDS if k in low)
            has_number = 2 if re.search(r"\b\d{1,4}\b", sent) else 0
            intro_bonus = 2 if (current_section == "intro" and order < 4) else 0
            score = sec_bonus + tech_hits + has_number + intro_bonus
            scored.append((score, order, sent))
            order += 1

    top = sorted(scored, key=lambda item: (-item[0], item[1]))[:limit]
    top.sort(key=lambda item: item[1])
    return [item[2] for item in top]


def normalize_asset_title(title: str) -> str:
    """Normaliza título de arquivo Wikimedia para evitar fotos duplicadas por acentuação."""
    stem = re.sub(r"^File:", "", title, flags=re.IGNORECASE)
    stem = re.sub(r"\.(jpe?g|png|webp)$", "", stem, flags=re.IGNORECASE)
    ascii_stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", " ", ascii_stem.lower()).strip()


def is_usable_photo_title(title: str) -> bool:
    """Rejeita mapas, bandeiras, scans de livros e ícones que não mostram a obra."""
    low = _strip_accents_lower(title)
    if low.endswith(".svg") or low.endswith(".ogv") or low.endswith(".webm"):
        return False
    return not any(bad in low for bad in _NON_PHOTO_KEYWORDS)


def _wiki_get(url: str, params: dict, timeout: int = 15) -> requests.Response:
    """Executa GET na API da Wikimedia respeitando rate-limit (HTTP 429)."""
    headers = {"User-Agent": WIKIMEDIA_USER_AGENT}
    for attempt in range(2):
        resp = requests.get(url, params=params, headers=headers, timeout=timeout)
        if resp.status_code == 429 and attempt == 0:
            time.sleep(1.5)
            continue
        resp.raise_for_status()
        return resp
    return resp


def _fetch_wikipedia_extract(
    queries: list[str],
    lang: str = "pt",
    topic: str = "",
    context_terms: tuple[str, ...] = (),
) -> tuple[str, str, list[str], str | None]:
    """Busca o artigo mais aderente ao monumento na Wikipedia e extrai fatos técnicos."""
    api_url = f"https://{lang}.wikipedia.org/w/api.php"

    best_hit: dict | None = None
    best_score = -999

    for q in queries:
        if not q.strip():
            continue
        try:
            search_resp = _wiki_get(
                api_url,
                params={
                    "action": "query",
                    "list": "search",
                    "srsearch": q,
                    "srlimit": 8,
                    "format": "json",
                },
                timeout=15,
            )
            hits = search_resp.json().get("query", {}).get("search", [])
        except requests.RequestException:
            continue

        for rank, hit in enumerate(hits):
            sc = score_wikipedia_hit(
                hit.get("title", ""),
                hit.get("snippet", ""),
                topic=topic,
                context_terms=context_terms,
            ) - rank
            if sc > best_score:
                best_score = sc
                best_hit = hit
        if best_score >= 18:
            break

    if not best_hit or best_score < 0:
        return "", "", [], None

    title = best_hit["title"]
    try:
        extract_resp = _wiki_get(
            api_url,
            params={
                "action": "query",
                "prop": "extracts",
                "explaintext": True,
                "exintro": False,
                "exchars": 20000,
                "titles": title,
                "format": "json",
            },
            timeout=15,
        )
    except requests.RequestException:
        return title, "", [], None
    pages = extract_resp.json().get("query", {}).get("pages", {})
    page = next(iter(pages.values()), {})
    text = page.get("extract", "").strip()
    sentences = extract_prioritized_facts(text, limit=20)
    source_url = f"https://{lang}.wikipedia.org/wiki/{quote(title.replace(' ', '_'))}"
    return title, _clean_wiki_sentence(text[:2200]), sentences, source_url


def _save_verified_pages_assets(
    pages: dict,
    assets_dir: Path,
    downloaded: list[MediaAsset],
    seen_urls: set[str],
    seen_titles: set[str],
    limit: int,
    positive_tokens: list[str] | None = None,
) -> None:
    """Filtra e baixa imagens válidas de resposta `imageinfo` ordenadas por relevância."""
    candidates: list[tuple[int, dict, dict]] = []
    for page in pages.values():
        info_list = page.get("imageinfo", [])
        if not info_list:
            continue
        info = info_list[0]
        mime = info.get("mime", "")
        width = int(info.get("width", 0))
        height = int(info.get("height", 0))
        raw_title = page.get("title", "").replace("File:", "")
        if mime not in {"image/jpeg", "image/png", "image/webp"} or width < 700 or height < 450:
            continue
        if not is_usable_photo_title(raw_title):
            continue

        rel_score = 0
        if positive_tokens:
            norm_t = _strip_accents_lower(raw_title)
            rel_score = sum(3 for tok in positive_tokens if tok in norm_t)
        if width >= 1000:
            rel_score += 1
        candidates.append((rel_score, page, info))

    candidates.sort(key=lambda item: (-item[0], -int(item[2].get("width", 0))))

    for _, page, info in candidates:
        if len(downloaded) >= limit:
            break
        raw_title = page.get("title", "").replace("File:", "")
        norm_title = normalize_asset_title(raw_title)
        download_url = info.get("thumburl") or info.get("url")
        if not download_url or download_url in seen_urls or (norm_title and norm_title in seen_titles):
            continue
        seen_urls.add(download_url)
        if norm_title:
            seen_titles.add(norm_title)

        mime = info.get("mime", "")
        width = int(info.get("width", 0))
        height = int(info.get("height", 0))
        ext = ".png" if mime == "image/png" else ".jpg"
        filename = f"asset_{len(downloaded) + 1:02d}{ext}"
        target_path = assets_dir / filename

        try:
            img_resp = _wiki_get(download_url, params={}, timeout=25)
            target_path.write_bytes(img_resp.content)
            try:
                from PIL import Image

                with Image.open(target_path) as im:
                    if max(im.size) > 1440:
                        im.thumbnail((1440, 1440))
                        save_fmt = "PNG" if ext == ".png" else "JPEG"
                        out_im = im.convert("RGBA") if save_fmt == "PNG" else im.convert("RGB")
                        out_im.save(target_path, format=save_fmt, quality=90)
                        width, height = out_im.size
            except Exception:
                pass
        except requests.RequestException:
            continue

        meta = info.get("extmetadata", {})
        author = meta.get("Artist", {}).get("value", "Wikimedia Commons")
        license_name = meta.get("LicenseShortName", {}).get("value", "CC / Domínio Público")
        downloaded.append(
            MediaAsset(
                filename=filename,
                title=raw_title or filename,
                source_url=info.get("descriptionurl", download_url),
                author=author,
                license_name=license_name,
                width=width,
                height=height,
            )
        )


def _fetch_wikipedia_page_images(
    lang: str,
    article_title: str,
    assets_dir: Path,
    downloaded: list[MediaAsset],
    seen_urls: set[str],
    seen_titles: set[str],
    limit: int,
    positive_tokens: list[str],
) -> None:
    """Coleta fotos curadas que ilustram diretamente o artigo verificado na Wikipedia."""
    if not article_title or len(downloaded) >= limit:
        return
    try:
        resp = _wiki_get(
            f"https://{lang}.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "titles": article_title,
                "generator": "images",
                "gimlimit": 30,
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": 1280,
                "format": "json",
            },
            timeout=20,
        )
        pages = resp.json().get("query", {}).get("pages", {})
        _save_verified_pages_assets(
            pages=pages,
            assets_dir=assets_dir,
            downloaded=downloaded,
            seen_urls=seen_urls,
            seen_titles=seen_titles,
            limit=limit,
            positive_tokens=positive_tokens,
        )
    except requests.RequestException:
        return


def _fetch_commons_assets(
    queries: list[str],
    assets_dir: Path,
    limit: int = 5,
    wiki_articles: list[tuple[str, str]] | None = None,
    positive_tokens: list[str] | None = None,
) -> list[MediaAsset]:
    """Prioriza fotos do próprio artigo Wikipedia e só depois busca no Wikimedia Commons."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    downloaded: list[MediaAsset] = []
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    tokens = positive_tokens or []

    for lang, article_title in wiki_articles or []:
        if len(downloaded) >= limit:
            break
        _fetch_wikipedia_page_images(
            lang=lang,
            article_title=article_title,
            assets_dir=assets_dir,
            downloaded=downloaded,
            seen_urls=seen_urls,
            seen_titles=seen_titles,
            limit=limit,
            positive_tokens=tokens,
        )

    for query in queries:
        if len(downloaded) >= limit or not query.strip():
            break
        try:
            resp = _wiki_get(
                "https://commons.wikimedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": f"{query} filetype:bitmap",
                    "gsrnamespace": 6,
                    "gsrlimit": 15,
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|extmetadata",
                    "iiurlwidth": 1280,
                    "format": "json",
                },
                timeout=20,
            )
            pages = resp.json().get("query", {}).get("pages", {})
            _save_verified_pages_assets(
                pages=pages,
                assets_dir=assets_dir,
                downloaded=downloaded,
                seen_urls=seen_urls,
                seen_titles=seen_titles,
                limit=limit,
                positive_tokens=tokens,
            )
        except requests.RequestException:
            continue

    return downloaded


def run_researcher(
    topic: str,
    job_dir: Path,
    llm: JsonLLMClient | None = None,
    refresh: bool = False,
) -> ResearchDossier:
    """Executa pesquisa factual focada em arquitetura e coleta fotos verificadas da obra."""
    dossier_path = job_dir / "research_dossier.json"
    assets_dir = job_dir / "assets"

    if refresh:
        dossier_path.unlink(missing_ok=True)
        if assets_dir.exists():
            shutil.rmtree(assets_dir, ignore_errors=True)

    if dossier_path.exists():
        try:
            cached = ResearchDossier.model_validate_json(dossier_path.read_text(encoding="utf-8"))
            if cached.facts and cached.assets and all((assets_dir / a.filename).exists() for a in cached.assets):
                cached = ensure_dossier_cutouts(cached, assets_dir, max_cutouts=3)
                dossier_path.write_text(cached.model_dump_json(indent=2), encoding="utf-8")
                return cached
        except Exception:
            pass

    queries = _extract_queries(topic, llm)
    ctx_terms = tuple(t for t in (queries.building_name_pt, queries.building_name_en, queries.city_or_country) if t)
    sources: list[str] = []
    wiki_articles: list[tuple[str, str]] = []

    pt_candidates = [
        queries.wiki_pt_query,
        f"{queries.building_name_pt} {queries.city_or_country}".strip(),
        queries.building_name_pt,
        topic,
    ]
    pt_title, summary, pt_facts, pt_url = _fetch_wikipedia_extract(
        pt_candidates, lang="pt", topic=topic, context_terms=ctx_terms
    )
    if pt_url and pt_title:
        sources.append(pt_url)
        wiki_articles.append(("pt", pt_title))

    en_candidates = [
        f"{queries.building_name_en} {queries.city_or_country}".strip(),
        queries.building_name_en,
        queries.commons_en_query,
        queries.building_name_pt,
    ]
    en_title, en_summary, en_facts, en_url = _fetch_wikipedia_extract(
        en_candidates, lang="en", topic=topic, context_terms=ctx_terms
    )
    if en_url and en_title:
        sources.append(en_url)
        wiki_articles.append(("en", en_title))

    facts: list[str] = []
    seen_sig: set[str] = set()
    for f in [*pt_facts[:12], *en_facts[:14]]:
        sig = re.sub(r"\W+", "", f.lower())[:50]
        if sig not in seen_sig:
            facts.append(f)
            seen_sig.add(sig)
        if len(facts) >= 22:
            break

    resolved_title = pt_title or en_title
    if not summary:
        summary = en_summary

    pos_tokens = _distinctive_tokens(f"{resolved_title} {queries.building_name_pt} {queries.building_name_en} {queries.city_or_country}")
    commons_candidates = [
        f"{queries.building_name_en} {queries.city_or_country}".strip(),
        queries.commons_en_query,
        f"{resolved_title} {queries.city_or_country}".strip(),
    ]
    assets = _fetch_commons_assets(
        commons_candidates,
        assets_dir,
        limit=5,
        wiki_articles=wiki_articles,
        positive_tokens=pos_tokens,
    )

    dossier = ResearchDossier(
        topic=f"{topic} ({resolved_title})" if resolved_title and resolved_title.lower() not in topic.lower() else topic,
        summary=summary or f"Documentário factual sobre: {topic}",
        facts=facts,
        assets=assets,
        sources=sources,
    )
    dossier = ensure_dossier_cutouts(dossier, assets_dir, max_cutouts=3)
    dossier_path.write_text(
        dossier.model_dump_json(indent=2),
        encoding="utf-8",
    )
    return dossier
