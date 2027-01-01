"""Persistent user configuration stored in CONFIG_DIR/config.json."""

import json
from pathlib import Path

from .core import CONFIG_DIR, save_json

CONFIG_FILE = CONFIG_DIR / "config.json"

DEFAULTS = {
    "download_dir": "",
    "lang": "tr",
    "max_workers": 1,
    "max_retries": 3,
    "hwdec": "auto-safe",
    "anime4k": "balanced",
    "auto_update": False,
    "anilist_enrich": False,
}

HWDEC_MODES = ("auto-safe", "vaapi", "nvdec", "no")
ANIME4K_LEVELS = ("off", "light", "balanced", "high")
VALID_LANGS = ("tr", "en", "es", "ru", "zh")


def sanitize(raw):
    cfg = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return cfg
    if isinstance(raw.get("download_dir"), str):
        cfg["download_dir"] = raw["download_dir"].strip()
    if raw.get("lang") in VALID_LANGS:
        cfg["lang"] = raw["lang"]
    try:
        workers = int(raw.get("max_workers", DEFAULTS["max_workers"]))
        cfg["max_workers"] = max(1, min(3, workers))
    except (TypeError, ValueError):
        pass
    try:
        retries = int(raw.get("max_retries", DEFAULTS["max_retries"]))
        cfg["max_retries"] = max(0, min(5, retries))
    except (TypeError, ValueError):
        pass
    if raw.get("hwdec") in HWDEC_MODES:
        cfg["hwdec"] = raw["hwdec"]
    if raw.get("anime4k") in ANIME4K_LEVELS:
        cfg["anime4k"] = raw["anime4k"]
    if isinstance(raw.get("auto_update"), bool):
        cfg["auto_update"] = raw["auto_update"]
    if isinstance(raw.get("anilist_enrich"), bool):
        cfg["anilist_enrich"] = raw["anilist_enrich"]
    return cfg


def load(path=None):
    target = Path(path) if path is not None else CONFIG_FILE
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return sanitize(data)
    except (OSError, ValueError, TypeError):
        return dict(DEFAULTS)


def save(cfg, path=None):
    target = Path(path) if path is not None else CONFIG_FILE
    clean_cfg = sanitize(cfg)
    save_json(target, clean_cfg)
    return clean_cfg
