from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from .models import MapDocument, TaskDocument


ROOT = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)
DATA_DIR = ROOT / "data"
MAP_DIR = DATA_DIR / "maps"
TASK_DIR = DATA_DIR / "tasks"
RUN_DIR = DATA_DIR / "runs"


def ensure_data_dirs() -> None:
    for directory in (MAP_DIR, TASK_DIR, RUN_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def atomic_json_write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp_path, path)


def save_map(document: MapDocument) -> Path:
    document.seal()
    errors = document.validate()
    if errors:
        raise ValueError("；".join(errors))
    path = MAP_DIR / f"{document.map_id}.json"
    atomic_json_write(path, {**document.payload(), "checksum": document.checksum})
    return path


def load_map(path: Path) -> MapDocument:
    data = json.loads(path.read_text(encoding="utf-8"))
    document = MapDocument(**data)
    errors = document.validate()
    if errors:
        raise ValueError("；".join(errors))
    return document


def save_task(document: TaskDocument) -> Path:
    path = TASK_DIR / f"{document.task_id}.json"
    atomic_json_write(path, document.as_dict())
    return path


def load_task(path: Path) -> TaskDocument:
    return TaskDocument.from_dict(json.loads(path.read_text(encoding="utf-8")))


def list_documents(directory: Path) -> list[Path]:
    return sorted(directory.glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)


def append_run_event(run_id: str, event: dict[str, Any]) -> None:
    path = RUN_DIR / f"{run_id}.jsonl"
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(event, ensure_ascii=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
