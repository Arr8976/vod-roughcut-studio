from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "vod-roughcut-studio"
SAMPLE_RATE = 16_000
WINDOW_SEC = 1.0
HOP_SEC = 0.25
CHUNK_SEC = 300.0
CHUNK_OVERLAP_SEC = 5.0

BANDS = {
    "bass": (40.0, 250.0),
    "vocal": (300.0, 3400.0),
    "presence": (3400.0, 7500.0),
}
BAND_WEIGHTS = {
    "vocal": 0.50,
    "presence": 0.25,
    "bass": 0.10,
    "onset": 0.15,
}

MIN_MARKER_SEC = 2.0
LEAD_IN_SEC = 0.15
LEAD_OUT_BASE_SEC = 0.28
FRAME_ENERGY_SEC = 0.04


def user_data_dir() -> Path:
    root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    path = root / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return user_data_dir() / "profiles.db"


def models_dir() -> Path:
    path = user_data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path
