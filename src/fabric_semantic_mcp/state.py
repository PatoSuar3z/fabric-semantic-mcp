"""Session state and model-card cache, persisted under ~/.fabric-semantic-mcp."""
from __future__ import annotations

import json
from pathlib import Path

HOME = Path.home() / ".fabric-semantic-mcp"
CACHE = HOME / "models"
SESSION = HOME / "session.json"


def _ensure() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)


def load() -> dict:
    if SESSION.exists():
        try:
            return json.loads(SESSION.read_text())
        except json.JSONDecodeError:
            return {}
    return {}


def save(**kwargs) -> dict:
    _ensure()
    data = load()
    data.update(kwargs)
    SESSION.write_text(json.dumps(data, indent=2))
    return data


def reset() -> None:
    if SESSION.exists():
        SESSION.unlink()


def card_path(model_id: str) -> Path:
    _ensure()
    return CACHE / f"{model_id}.json"


def read_card(model_id: str) -> dict | None:
    p = card_path(model_id)
    if p.exists():
        try:
            return json.loads(p.read_text())
        except json.JSONDecodeError:
            return None
    return None


def write_card(model_id: str, card: dict) -> None:
    card_path(model_id).write_text(json.dumps(card, indent=2))
