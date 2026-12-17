"""Configurações centrais do pipeline de curiosidades e vídeos virais."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
JOBS_DIR = ROOT_DIR / "jobs"
MODELS_DIR = ROOT_DIR / "models"
VIDEO_ENGINE_DIR = ROOT_DIR / "video-engine"
VIDEO_PUBLIC_JOBS_DIR = VIDEO_ENGINE_DIR / "public" / "jobs"

OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "qwen2.5:7b"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

KOKORO_MODEL_PATH = MODELS_DIR / "kokoro" / "kokoro-v1.0.onnx"
KOKORO_VOICES_PATH = MODELS_DIR / "kokoro" / "voices-v1.0.bin"
DEFAULT_KOKORO_VOICE = "pm_alex"

DEFAULT_EDGE_VOICE = "en-US-BrianMultilingualNeural"
PIPER_MODEL_PATH = MODELS_DIR / "piper" / "pt_BR-faber-medium.onnx"
PIPER_CONFIG_PATH = MODELS_DIR / "piper" / "pt_BR-faber-medium.onnx.json"

DEFAULT_VOICE_ENGINE = "edge"
WHISPER_MODEL_SIZE = "small"
VIDEO_FPS = 30
MIN_VIDEO_DURATION_SEC = 60.0
MIN_NARRATION_WORDS = 205
CHANNEL_NAME = "RADAR VIRAL"
ACCENT_COLOR = "#F59E0B"
DEFAULT_CTA = "SALVA E SEGUE PARA MAIS"

WIKIMEDIA_USER_AGENT = "FabricaVirais/1.0 (trend documentary pipeline)"

CURATED_TOPICS = [
    "Como a sonda Voyager 1 ainda envia dados a 24 bilhões de km com energia de uma geladeira",
    "Por que as janelas dos aviões passaram a ter cantos arredondados após os acidentes dos anos 1950",
    "O experimento de 1962 no elevador que revelou como o grupo molda sua decisão",
    "Por que na Alemanha de 1923 famílias queimavam dinheiro para aquecer a casa",
    "Como o código de barras de 1952 nasceu inspirado nos traços da areia da praia",
    "Como o médico Ignaz Semmelweis descobriu em 1847 que lavar as mãos salvava vidas",
    "Como o computador da Apollo 11 pousou na Lua com menos memória que um carregador moderno",
    "Por que as caixas-pretas dos aviões são pintadas de laranja fluorescente",
    "O caso de 1893 em que a Suprema Corte dos EUA decidiu se o tomate é fruta ou legume",
    "Como o submarino Trieste aguentou a pressão de 11 mil metros na Fossa das Marianas",
    "O efeito Zeigarnik descoberto em um restaurante que explica por que tarefas inacabadas ficam na mente",
    "Como a penicilina nasceu por acidente em uma placa esquecida perto da janela em 1928",
    "A bolha das tulipas de 1637 que fez uma única flor valer o preço de uma mansão",
    "Por que o furo na tampa da caneta esferográfica passou a ser obrigatório desde 1991",
    "Como o Telescópio James Webb usa espelhos banhados a ouro para enxergar o início do universo",
    "Por que a Biblioteca de Alexandria não desapareceu em um único incêndio",
    "Como a Grande Muralha da China usou arroz glutinoso na argamassa para resistir séculos",
    "Por que o Canal do Panamá precisa de eclusas gigantes em vez de ligar os oceanos direto",
]
