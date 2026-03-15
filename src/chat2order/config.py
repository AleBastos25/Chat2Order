import os


def _get_env(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value


OLLAMA_BASE_URL = _get_env("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = _get_env("OLLAMA_MODEL", "llama3:8b")
OLLAMA_TIMEOUT = _get_env("OLLAMA_TIMEOUT", "10.0")
CATALOG_PATH = _get_env("CATALOG_PATH", "data/catalog/catalog.json")
ALIASES_PATH = _get_env("ALIASES_PATH", "data/memory/aliases.json")


ALIAS_MIN_COUNT = 10


def _get_env_bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None or v.strip() == "":
        return default
    return v.strip().lower() in ("1", "true", "yes")

ALLOW_UNVERIFIED_MENTIONS = _get_env_bool("ALLOW_UNVERIFIED_MENTIONS", True)

