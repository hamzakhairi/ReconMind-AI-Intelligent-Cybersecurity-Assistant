"""Model configuration."""

from dataclasses import dataclass, field
import json
import os
from urllib.parse import urlsplit

from dotenv import dotenv_values


GROQ_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "openai/gpt-oss-120b"
DEFAULT_APPROVAL_MODEL = "openai/gpt-oss-20b"

@dataclass(frozen=True)
class Model:
    model: str
    api_key: str = field(repr=False)
    base_url: str = GROQ_URL

    @property
    def provider(self):
        return "Groq" if self.base_url == GROQ_URL else urlsplit(self.base_url).hostname


def load_approval_model(directory, models):
    settings = dotenv_values(directory / ".env", interpolate=False)
    name = os.getenv("AI_AGENT_APPROVAL_MODEL", settings.get("AI_AGENT_APPROVAL_MODEL", DEFAULT_APPROVAL_MODEL))
    return models.get(name)


def load_models(directory):
    config = directory / "config"
    path = config / "setting-model.local.json"
    if not path.exists():
        path = config / "setting-model.json"

    env = {**dotenv_values(directory / ".env", interpolate=False), **os.environ}
    default = env.get("AI_AGENT_MODEL") or DEFAULT_MODEL
    models = {default: Model(default, env.get("GROQ_API_KEY") or "")}
    if not path.exists():
        return models

    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise ValueError(f"{path.name} must contain a valid JSON list.") from None
    if not isinstance(entries, list):
        raise ValueError(f"{path.name} must contain a JSON list.")

    seen = set()
    for index, entry in enumerate(entries, 1):
        if entry == {}:  # The original configuration used [{}] as a placeholder.
            continue
        if not isinstance(entry, dict):
            raise ValueError(f"Model entry {index} must be an object.")
        name = entry.get("model")
        url = entry.get("base_url", GROQ_URL)
        if not isinstance(name, str) or not name.strip() or not isinstance(url, str):
            raise ValueError(f"Model entry {index} needs a model ID and a valid base URL.")
        name = name.strip()
        url = url.rstrip("/")
        try:
            endpoint = urlsplit(url)
            valid_port = endpoint.port is None or endpoint.port > 0
        except ValueError:
            raise ValueError(f"Model entry {index} has an invalid base URL.") from None
        if (endpoint.scheme != "https" or not endpoint.hostname or endpoint.username is not None
                or endpoint.query or endpoint.fragment or not valid_port):
            raise ValueError(f"Model entry {index} needs an HTTPS base URL.")
        if name in seen:
            raise ValueError(f"Model entry {index} duplicates a model ID.")
        seen.add(name)
        key_var = entry.get("api_key_env", "GROQ_API_KEY" if url == GROQ_URL else "")
        key = entry.get("api_key")
        if not isinstance(key_var, str) or (key is not None and not isinstance(key, str)):
            raise ValueError(f"Model entry {index} needs a string API key or variable name.")
        models[name] = Model(name, key or env.get(key_var) or "", url)
    return models
