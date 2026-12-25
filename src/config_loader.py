from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


ROOT_DIR = Path(__file__).resolve().parent.parent


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def load_companies(config_path: Path | None = None) -> dict[str, list[dict[str, Any]]]:
    path = config_path or (ROOT_DIR / "config" / "companies.yaml")
    if not path.exists():
        return {}
    raw = load_yaml(path)
    return {k: v for k, v in raw.items() if isinstance(v, list)}


def load_profiles(profiles_dir: Path | None = None, only_id: str | None = None) -> list[dict[str, Any]]:
    directory = profiles_dir or (ROOT_DIR / "profiles")
    if not directory.exists():
        return []
    profiles: list[dict[str, Any]] = []
    for path in sorted(directory.glob("*.y*ml")):
        if path.name.startswith("_"):
            continue
        cfg = load_yaml(path)
        if not cfg or not cfg.get("enabled", True):
            continue
        cfg.setdefault("id", path.stem)
        cfg.setdefault("name", cfg["id"])
        cfg["_file"] = path.name
        if only_id and cfg["id"] != only_id:
            continue
        profiles.append(cfg)
    return profiles
