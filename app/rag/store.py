"""索引文件的读写。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def resolve_path(path: str | Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else PROJECT_ROOT / p


def save_chunks(chunks: list[dict[str, Any]], index_dir: str = "data/index") -> Path:
    directory = resolve_path(index_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "chunks.json"
    path.write_text(json.dumps(chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_chunks(index_dir: str = "data/index") -> list[dict[str, Any]]:
    path = resolve_path(index_dir) / "chunks.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(name: str, payload: Any, index_dir: str = "data/index") -> Path:
    directory = resolve_path(index_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
