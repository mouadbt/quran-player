"""Saved settings: folders plus the last used options."""

import json
import os
from pathlib import Path

DEFAULTS = {
    "folders": [],
    "sort": "date",
    "descending": True,
    "shuffle": False,
    "repeat": "off",
    "view": "cover",
    "queue": True,
}
CHOICES = {
    "sort": ("date", "name", "length"),
    "repeat": ("off", "all", "one"),
    "view": ("cover", "bars", "off"),
}
# The usual direction: newest first, A to Z, longest first.
DESCENDING = {"date": True, "name": False, "length": True}


def _dir(env, fallback):
    return Path(os.environ.get(env) or Path.home() / fallback) / "quran_player"


def config_file():
    return _dir("XDG_CONFIG_HOME", ".config") / "config.json"


def lengths_file():
    return _dir("XDG_CACHE_HOME", ".cache") / "lengths.json"


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def load():
    """Defaults, overridden by every saved value that is still valid."""
    saved = {}
    for key, value in read_json(config_file()).items():
        if key not in DEFAULTS or type(value) is not type(DEFAULTS[key]):
            continue
        if key in CHOICES and value not in CHOICES[key]:
            continue
        saved[key] = value
    cfg = {**DEFAULTS, **saved}
    cfg["folders"] = [f for f in cfg["folders"] if isinstance(f, str)]
    if "descending" not in saved:
        cfg["descending"] = DESCENDING[cfg["sort"]]
    return cfg


def save(cfg):
    write_json(config_file(), {key: cfg[key] for key in DEFAULTS})
