"""Testes de contrato dos agentes e geração de manifesto para o Remotion."""

from __future__ import annotations

from pathlib import Path

from src.agents.cutout import BIREFNET_MODEL_NAME, CLOUD_LIGHT_MODEL_NAME, resolve_cutout_model
from src.agents.editor import build_render_props
from src.agents.miner import (
    list_existing_job_slugs,
    record_topic_history,
    run_miner,
)
from src.llm import GeminiClient, GeminiError, OllamaClient, create_llm_client
from src.pipeline import parse_args
from src.agents.narrator import (
    align_beats_to_captions,
    compute_mouth_levels,
    reconcile_caption_orthography,
)
from src.agents.publisher import run_publisher
from src.agents.researcher import (
    extract_prioritized_facts,
    is_usable_photo_title,
    normalize_asset_title,
    score_wikipedia_hit,
)
from src.agents.scriptwriter import (
    count_narration_words,
    diagnose_script_issues,
    enrich_visual_beats,
    expand_spoken_numbers,
    has_excessive_repetition,
    sanitize_narration,
)
from src.agents.sfx import ensure_sfx_pack
from src.agents.svg_animator import run_svg_animator, sanitize_svg_elements
from src.maestro import enqueue_topic, load_queue, write_morning_report
from src.schemas import (
    CaptionWord,
    CustomSvgElement,
    DrawingSpec,
    MediaAsset,
    ResearchDossier,
    SceneBeat,
    ScriptPlan,
    slugify,
)


def test_slugify_normalizes_accents() -> None:
    assert slugify("O Segredo do Panteão de Roma!") == "o-segredo-do-panteao-de-roma"


def test_media_asset_attribution_strips_html() -> None:
    asset = MediaAsset(
        filename="asset_01.jpg",
        title="Pantheon.jpg",
        source_url="https://commons.wikimedia.org/wiki/File:Pantheon.jpg",
        author='<a href="#">João Silva</a>',
        license_name="CC BY-SA 4.0",
    )
    assert asset.attribution_text == "Wikimedia: João Silva (CC BY-SA 4.0)"


def test_build_render_props_maps_assets_and_duration(tmp_path: Path) -> None:
    job_dir = tmp_path / "job"
    assets_dir = job_dir / "assets"
    assets_dir.mkdir(parents=True)
    (assets_dir / "asset_01.jpg").write_bytes(b"fake-jpg")
    voice_path = job_dir / "voiceover.wav"
    voice_path.write_bytes(b"fake-wav")

    dossier = ResearchDossier(
        topic="Panteão",
        summary="Resumo",
        facts=["Fato 1"],
        assets=[
            MediaAsset(
                filename="asset_01.jpg",
                title="Pantheon",
                source_url="https://example.com",
                author="Autor Teste",
                license_name="CC0",
            )
        ],
    )
    script = ScriptPlan(
        topic_title="Panteão de Roma",
        beats=[
            SceneBeat(
                id="beat-1",
                section_label="HOOK",
                visual_style="blueprint_card",
                headline="2.000 ANOS DE PÉ",
                narration="Como continua de pé?",
                asset_index=0,
            )
        ],
        seo_title="Panteão",
        seo_description="Descrição",
        hashtags=["#arquitetura"],
    )
    captions = [CaptionWord(text="Como", startMs=0, endMs=300)]

    stage_dir = tmp_path / "public" / "jobs" / "panteao"
    props = build_render_props(
        slug="panteao",
        dossier=dossier,
        script=script,
        beat_ranges=[(0, 3200)],
        captions=captions,
        voiceover_path=voice_path,
        stage_dir=stage_dir,
    )

    assert props.audioFile == "jobs/panteao/voiceover.wav"
    assert props.beats[0].imageFile == "jobs/panteao/asset_01.jpg"
    assert props.beats[0].attribution == "Wikimedia: Autor Teste (CC0)"
    assert props.totalDurationMs == 4100
    assert (stage_dir / "asset_01.jpg").exists()
    assert (stage_dir / "voiceover.wav").exists()


def test_sanitize_narration_removes_stage_tags_and_expands_eras() -> None:
    raw = "Construído em 126 d.C. sem aço.\n\n[Visual Style: ken_burns]"
    assert sanitize_narration(raw) == "Construído em 126 depois de Cristo sem aço."


def test_enrich_visual_beats_infers_floor_plan_and_character() -> None:
    plan = ScriptPlan(
        topic_title="Planta Estrutural",
        beats=[
            SceneBeat(
                id="beat-1",
                section_label="TÉCNICA",
                visual_style="animated_blueprint",
                headline="DOIS PILARES",
                narration="A planta do edifício possui dois pilares centrais.",
            )
        ],
        seo_title="Pilares",
        seo_description="Desc",
    )
    enriched = enrich_visual_beats(plan, num_assets=0)
    beat = enriched.beats[0]
    assert beat.drawing is None
    assert beat.headline == "DOIS PILARES"


def test_has_excessive_repetition_detects_looped_beats() -> None:
    repeated = [
        SceneBeat(
            id=f"beat-{i}",
            section_label="HOOK",
            visual_style="stick_scene",
            headline="PANTEÃO",
            narration="Mesma frase repetida sempre.",
        )
        for i in range(6)
    ]
    plan = ScriptPlan(
        topic_title="Teste",
        beats=repeated,
        seo_title="T",
        seo_description="D",
    )
    assert has_excessive_repetition(plan) is True


def test_ensure_sfx_pack_and_mouth_levels(tmp_path: Path) -> None:
    sfx_dir = tmp_path / "sfx"
    paths = ensure_sfx_pack(sfx_dir)
    assert set(paths.keys()) == {
        "whoosh.wav",
        "pop.wav",
        "hammer.wav",
        "pencil.wav",
        "ambient_bed.wav",
    }
    for wav_path in paths.values():
        assert wav_path.exists()
        assert wav_path.stat().st_size > 44

    levels = compute_mouth_levels(paths["pop.wav"], fps=30)
    assert len(levels) >= 3
    assert max(levels) > 0.0
    assert all(0.0 <= v <= 1.0 for v in levels)


def test_align_beats_to_captions_monotonic() -> None:
    beats = [
        SceneBeat(
            id="beat-1",
            section_label="HOOK",
            visual_style="stick_scene",
            headline="TOPO VERDE",
            narration="Olha só esse prédio histórico no centro.",
        ),
        SceneBeat(
            id="beat-2",
            section_label="ORIGEM",
            visual_style="ken_burns",
            headline="MATARAZZO",
            narration="Ele nasceu nos anos trinta para comandar fábricas.",
        ),
        SceneBeat(
            id="beat-3",
            section_label="LIÇÃO",
            visual_style="stick_scene",
            headline="REUSO",
            narration="Hoje abriga um jardim suspenso incrível.",
        ),
    ]
    words = [
        ("Olha", 0, 240),
        ("só", 240, 420),
        ("esse", 420, 650),
        ("prédio", 650, 1020),
        ("histórico", 1020, 1500),
        ("no", 1500, 1650),
        ("centro.", 1650, 2100),
        ("Ele", 2350, 2580),
        ("nasceu", 2580, 2980),
        ("nos", 2980, 3150),
        ("anos", 3150, 3450),
        ("trinta", 3450, 3850),
        ("para", 3850, 4080),
        ("comandar", 4080, 4550),
        ("fábricas.", 4550, 5100),
        ("Hoje", 5380, 5680),
        ("abriga", 5680, 6080),
        ("um", 6080, 6220),
        ("jardim", 6220, 6650),
        ("suspenso", 6650, 7150),
        ("incrível.", 7150, 7700),
    ]
    captions = [CaptionWord(text=w, startMs=s, endMs=e) for w, s, e in words]
    ranges = align_beats_to_captions(beats, captions, total_duration_ms=7800)
    assert len(ranges) == 3
    assert ranges[0] == (0, 2350)
    assert ranges[1] == (2350, 5380)
    assert ranges[2] == (5380, 7800)


def test_reconcile_caption_orthography_fixes_homophones() -> None:
    script_text = "Existe um heliponto colado ao Viaduto do Chá."
    raw = [
        CaptionWord(text="Existe", startMs=0, endMs=300),
        CaptionWord(text="um", startMs=300, endMs=450),
        CaptionWord(text="eliponto", startMs=450, endMs=900),
        CaptionWord(text="colado", startMs=900, endMs=1300),
        CaptionWord(text="ao", startMs=1300, endMs=1450),
        CaptionWord(text="viaduto", startMs=1450, endMs=1850),
        CaptionWord(text="do", startMs=1850, endMs=2000),
        CaptionWord(text="Xá.", startMs=2000, endMs=2400),
    ]
    fixed = reconcile_caption_orthography(script_text, raw)
    assert [c.text for c in fixed] == [
        "Existe",
        "um",
        "heliponto",
        "colado",
        "ao",
        "Viaduto",
        "do",
        "Chá.",
    ]


def test_sanitize_svg_elements_filters_unsafe_colors_and_clamps_bounds() -> None:
    raw = [
        CustomSvgElement(
            tag="path",
            d="M 100 100 L 300 200; alert(1)",
            stroke="javascript:evil",
            strokeWidth=25.0,
        ),
        CustomSvgElement(tag="rect", x=10.0, y=20.0, width=100.0, height=80.0, stroke="#E53935"),
        CustomSvgElement(tag="text", x=10.0, y=500.0, text="Vento <250> km/h", stroke="#FACC15"),
    ]
    safe = sanitize_svg_elements(raw)
    assert len(safe) == 3
    assert safe[0].stroke == "#FFFFFF"
    assert safe[0].strokeWidth == 12.0
    assert "alert" not in (safe[0].d or "")
    assert safe[1].x == 40.0
    assert safe[2].x == 75.0
    assert safe[2].y == 365.0
    assert safe[2].text == "VENTO 250 KM/H"


def test_run_svg_animator_generates_bespoke_svg_without_generic_fallback() -> None:
    class _FakeSvgLLM:
        model = "gemini-3.5-flash-lite"

        def check_health(self) -> None:
            return None

        def generate_json(self, system_prompt, user_prompt, schema, temperature=0.4, num_predict=1800):
            return schema.model_validate(
                {
                    "label": "TRELIÇA E VENTO",
                    "elements": [
                        {"tag": "line", "x1": 90, "y1": 340, "x2": 550, "y2": 340, "stroke": "#94A3B8", "strokeWidth": 4},
                        {"tag": "rect", "x": 275, "y": 240, "width": 90, "height": 100, "stroke": "#FFFFFF", "strokeWidth": 5},
                        {"tag": "rect", "x": 300, "y": 110, "width": 40, "height": 130, "stroke": "#FFFFFF", "strokeWidth": 5},
                        {"tag": "rect", "x": 180, "y": 130, "width": 280, "height": 26, "stroke": "#FFFFFF", "strokeWidth": 5},
                        {"tag": "line", "x1": 95, "y1": 143, "x2": 170, "y2": 143, "stroke": "#E53935", "strokeWidth": 4, "markerEnd": True},
                        {"tag": "text", "x": 135, "y": 115, "text": "VENTO 250 KM/H", "stroke": "#FACC15"},
                    ],
                }
            )

    plan = ScriptPlan(
        topic_title="Cristo Redentor",
        beats=[
            SceneBeat(
                id="beat-1",
                section_label="HOOK",
                visual_style="stick_scene",
                headline="VENTOS EXTREMOS",
                narration="No topo do Corcovado os ventos testam o pedestal de concreto.",
            ),
            SceneBeat(
                id="beat-2",
                section_label="ENGENHARIA",
                visual_style="stick_scene",
                headline="TRELIÇA DE CONCRETO",
                narration="A estrutura de concreto armado e o pedestal suportam vento e peso na rocha.",
            ),
        ],
        seo_title="Cristo",
        seo_description="Desc",
    )
    animated = run_svg_animator(plan, llm=_FakeSvgLLM(), topic="Cristo Redentor", max_custom=2)
    assert animated.beats[0].drawing is None  # Hook mantém foto real
    assert animated.beats[1].drawing is not None
    assert animated.beats[1].drawing.kind == "custom_svg"
    assert len(animated.beats[1].drawing.customElements) == 6


def test_maestro_queue_publisher_and_miner_offline(tmp_path: Path) -> None:
    jobs_dir = tmp_path / "jobs"
    queue_path = jobs_dir / "queue.json"
    item = enqueue_topic("Ponte Estaiada", queue_path, voice_engine="edge")
    assert item.slug == "ponte-estaiada"
    loaded = load_queue(queue_path)
    assert len(loaded) == 1
    assert loaded[0].voice_engine == "edge"

    job_dir = jobs_dir / item.slug
    video = job_dir / "output" / "reel.mp4"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"fake-mp4")

    dossier = ResearchDossier(topic="Ponte Estaiada", summary="Resumo")
    script = ScriptPlan(
        topic_title="Ponte Estaiada",
        beats=[
            SceneBeat(
                id="beat-1",
                section_label="HOOK",
                visual_style="stick_scene",
                headline="CABOS DE AÇO",
                narration="Como os cabos sustentam o tabuleiro?",
            )
        ],
        seo_title="Segredo da Ponte Estaiada",
        seo_description="Entenda como os cabos distribuem o peso.",
        hashtags=["#arquitetura", "#engenharia"],
    )
    record = run_publisher(item.slug, job_dir, dossier, script, video, jobs_root=jobs_dir)
    assert (Path(record.package_dir) / "youtube_shorts.txt").exists()
    assert (Path(record.package_dir) / "instagram_reels.txt").exists()
    assert (Path(record.package_dir) / "tiktok.txt").exists()
    assert (jobs_dir / "publish_queue.json").exists()

    report_path = jobs_dir / "morning_report.txt"
    loaded[0].status = "completed"
    loaded[0].output_mp4 = str(video)
    write_morning_report(loaded, report_path)
    assert "Ponte Estaiada" in report_path.read_text(encoding="utf-8")

    mined = run_miner(llm=None, jobs_dir=jobs_dir, count=3)
    assert len(mined.ideas) == 3
    assert (jobs_dir / "mined_topics.json").exists()


def test_score_wikipedia_hit_prefers_building_over_politics() -> None:
    arch = score_wikipedia_hit("Edifício Matarazzo", "Edifício histórico projetado e inaugurado em 1939")
    pol = score_wikipedia_hit("Administração pública do município de São Paulo", "Partidos e prefeitos")
    assert arch > pol
    assert arch >= 6
    assert pol < 0

    rio = score_wikipedia_hit(
        "Cristo Redentor",
        "Estátua Art Déco no alto do Morro do Corcovado, Rio de Janeiro.",
        topic="Como o Cristo Redentor suporta ventos no Corcovado",
    )
    andes = score_wikipedia_hit(
        "Cristo Redentor dos Andes",
        "Monumento na fronteira entre Argentina e Chile em Mendoza.",
        topic="Como o Cristo Redentor suporta ventos no Corcovado",
    )
    assert rio > andes
    assert is_usable_photo_title("Collier's new encyclopedia (1921).jpg") is False
    assert is_usable_photo_title("Map_of_Rio.svg") is False
    assert is_usable_photo_title("Christ_the_Redeemer_Corcovado_Rio.jpg") is True


def test_extract_prioritized_facts_and_asset_dedup() -> None:
    wiki_text = (
        "Texto introdutório curto sobre administração.\n"
        "== Arquitetura e engenharia ==\n"
        "A fachada em mármore travertino sustenta um telhado verde de 400 metros quadrados e heliponto em laje reforçada.\n"
        "== Ligações externas ==\n"
        "Página oficial na internet do município de São Paulo."
    )
    facts = extract_prioritized_facts(wiki_text, limit=5)
    assert any("travertino" in f.lower() for f in facts)
    assert all("página oficial" not in f.lower() for f in facts)
    assert normalize_asset_title("File:Edifício_Conde_Matarazzo_-_1.jpg") == normalize_asset_title(
        "Edificio Conde Matarazzo - 1.jpg"
    )


def test_script_prosody_diagnostics_and_semantic_asset_matching() -> None:
    assert sanitize_narration("A empresa cresceu 40% em 12 km² de obras da Matriz S.A.!") == (
        "A empresa cresceu 40 por cento em 12 quilômetros quadrados de obras da Matriz!"
    )
    assert sanitize_narration("O reservatório tem 500 m³ a 2 km do centro.") == (
        "O reservatório tem 500 metros cúbicos a 2 quilômetros do centro."
    )
    assert expand_spoken_numbers("Em 25 de janeiro de 2004, mudou.") == (
        "Em vinte e cinco de janeiro de dois mil e quatro, mudou."
    )
    assert expand_spoken_numbers("Inaugurado em 1939.") == "Inaugurado em mil novecentos e trinta e nove."

    dossier = ResearchDossier(
        topic="Edifício Matarazzo",
        summary="Prédio Art Déco com travertino e telhado verde.",
        facts=[
            "Projetado pelo arquiteto Marcello Piacentini em estilo Art Déco com mármore travertino.",
            "Possui telhado verde e heliponto operacional na cobertura.",
        ],
        assets=[
            MediaAsset(filename="a1.jpg", title="Viaduto do Cha.jpg", source_url="https://x"),
            MediaAsset(filename="a2.jpg", title="Telhado verde jardim suspenso.jpg", source_url="https://y"),
        ],
    )
    bad_script = ScriptPlan(
        topic_title="Teste",
        beats=[
            SceneBeat(
                id="beat-1",
                section_label="HOOK",
                visual_style="stick_scene",
                headline="INÍCIO",
                narration="Você sabia que este edifício fica no centro da cidade antiga?",
            )
        ],
        seo_title="T",
        seo_description="D",
    )
    issues = diagnose_script_issues(bad_script, dossier, min_words=50)
    assert any("clichê" in i.lower() for i in issues)
    assert any("curto demais" in i.lower() for i in issues)

    enriched = enrich_visual_beats(
        ScriptPlan(
            topic_title="Teste",
            beats=[
                SceneBeat(
                    id="beat-1",
                    section_label="COBERTURA",
                    visual_style="stick_scene",
                    headline="TELHADO VERDE",
                    narration="No terraço existe um jardim suspenso com árvores reais.",
                ),
                SceneBeat(
                    id="beat-2",
                    section_label="ENGENHARIA",
                    visual_style="stick_scene",
                    headline="PEDRA-SABÃO",
                    narration="A estátua de concreto armado no Corcovado resiste ao vento.",
                    drawing=DrawingSpec(kind="aqueduct_slope", labels=["AQUEDUTO"]),
                ),
            ],
            seo_title="T",
            seo_description="D",
        ),
        num_assets=2,
        assets=dossier.assets,
    )
    assert enriched.beats[0].asset_index == 1
    assert enriched.beats[0].stage == "construction_site"
    assert enriched.beats[0].camera_motion == "pan_right"
    assert enriched.beats[1].drawing is None


def test_llm_factory_and_gemini_client_contracts(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    auto_local = create_llm_client(provider="auto")
    assert isinstance(auto_local, OllamaClient)

    monkeypatch.setenv("GEMINI_API_KEY", "test-key-123")
    auto_cloud = create_llm_client(provider="auto")
    assert isinstance(auto_cloud, GeminiClient)
    assert auto_cloud.model == "gemini-3.5-flash-lite"

    explicit_ollama = create_llm_client(provider="ollama")
    assert isinstance(explicit_ollama, OllamaClient)

    missing_key_client = GeminiClient(api_key="")
    try:
        missing_key_client.check_health()
        raise AssertionError("Era esperado GeminiError sem API key")
    except GeminiError:
        pass

    captured: dict = {}

    class _FakeInteractions:
        def create(self, **kwargs):
            captured.update(kwargs)

            class _Resp:
                output_text = '{"text": "Panteão Romano", "startMs": 0, "endMs": 500}'

            return _Resp()

    class _FakeGenaiClient:
        def __init__(self, api_key: str) -> None:
            captured["api_key"] = api_key
            self.interactions = _FakeInteractions()

    gemini = GeminiClient(model="gemini-4-hydrogen", api_key="secret-key")
    gemini._client = _FakeGenaiClient("secret-key")
    result = gemini.generate_json(
        system_prompt="Sistema",
        user_prompt="Prompt",
        schema=CaptionWord,
        num_predict=1500,
    )
    assert result == CaptionWord(text="Panteão Romano", startMs=0, endMs=500)
    assert captured["model"] == "gemini-4-hydrogen"
    assert captured["system_instruction"] == "Sistema"
    assert captured["store"] is False
    assert captured["response_format"]["mime_type"] == "application/json"

    args = parse_args(["--llm", "gemini", "--model", "gemini-4-hydrogen", "--auto", "--pick-index", "4"])
    assert args.llm == "gemini"
    assert args.model == "gemini-4-hydrogen"
    assert args.auto is True
    assert args.pick_index == 4

    monkeypatch.delenv("CUTOUT_MODEL", raising=False)
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert resolve_cutout_model() == BIREFNET_MODEL_NAME

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert resolve_cutout_model() == CLOUD_LIGHT_MODEL_NAME


def test_topic_history_avoids_repeats(tmp_path: Path) -> None:
    hist = tmp_path / "topic_history.json"
    record_topic_history("Panteão de Roma", history_path=hist)
    existing = list_existing_job_slugs(jobs_dir=tmp_path / "jobs", history_path=hist)
    assert "panteao-de-roma" in existing
