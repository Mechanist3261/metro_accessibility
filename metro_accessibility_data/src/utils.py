from __future__ import annotations

import csv
import hashlib
import json
import logging
import math
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
RAW_AMAP_DIR = DATA_DIR / "raw" / "amap"
INTERIM_DIR = DATA_DIR / "interim"
OUTPUT_DIR = DATA_DIR / "output"
LOG_DIR = PROJECT_ROOT / "logs"


def ensure_dirs() -> None:
    for path in [
        RAW_AMAP_DIR,
        DATA_DIR / "raw" / "web",
        DATA_DIR / "raw" / "manual",
        INTERIM_DIR,
        OUTPUT_DIR,
        LOG_DIR,
    ]:
        path.mkdir(parents=True, exist_ok=True)


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def date_tag() -> str:
    return datetime.now().strftime("%Y%m%d")


def setup_logging() -> logging.Logger:
    ensure_dirs()
    logger = logging.getLogger("metro_accessibility")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    file_handler = logging.FileHandler(LOG_DIR / "collect_data.log", encoding="utf-8")
    file_handler.setFormatter(fmt)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger


def load_env_file() -> None:
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def get_amap_key() -> str:
    load_env_file()
    key = os.environ.get("AMAP_KEY", "").strip()
    if not key:
        raise RuntimeError("未找到 AMAP_KEY。请设置环境变量或在 .env 中配置。")
    return key


def slugify(text: str, max_len: int = 60) -> str:
    text = re.sub(r"[\\/:*?\"<>|\s]+", "_", text.strip())
    return text[:max_len] or "blank"


def save_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def md5_key(*parts: Any) -> str:
    raw = "|".join("" if p is None else str(p) for p in parts)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()


def haversine_m(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    r = 6371008.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def sleep_seconds(seconds: float) -> None:
    if seconds > 0:
        time.sleep(seconds)


def clean_station_name(name: str) -> str:
    value = re.sub(r"\(.*?\)|（.*?）", "", str(name or ""))
    value = re.sub(r"(地铁站|站)$", "", value)
    value = re.sub(r"[-－]?[A-Z0-9一二三四五六七八九十]+口.*$", "", value)
    return value.strip()


def safe_float(value: Any) -> float | None:
    try:
        if value in (None, "", "[]"):
            return None
        return float(value)
    except Exception:
        return None

