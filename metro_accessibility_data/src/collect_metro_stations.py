from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from amap_client import AmapClient
from utils import INTERIM_DIR, clean_station_name, now_iso, safe_float, write_csv


STATION_FIELDS = [
    "station_id",
    "station_name",
    "station_name_raw",
    "line_names",
    "is_transfer",
    "transfer_line_count",
    "longitude",
    "latitude",
    "district",
    "address",
    "source",
    "source_detail",
    "raw_json_path",
    "collected_at",
    "need_manual_check",
    "manual_check_note",
]


def infer_line(query: str, poi: dict[str, Any]) -> str:
    text = f"{query} {poi.get('name', '')} {poi.get('address', '')} {poi.get('type', '')}"
    hits = sorted(set(re.findall(r"(\d+号线)", text)), key=lambda x: int(x.replace("号线", "")))
    return ";".join(hits)


def parse_location(location: str) -> tuple[float | None, float | None]:
    parts = str(location or "").split(",")
    if len(parts) != 2:
        return None, None
    return safe_float(parts[0]), safe_float(parts[1])


def looks_like_station(poi: dict[str, Any]) -> bool:
    name = str(poi.get("name", ""))
    ptype = str(poi.get("type", ""))
    if "地铁" in name or "地铁" in ptype:
        return True
    if name.endswith("站") and any(token in ptype for token in ["交通", "地铁", "火车"]):
        return True
    return False


def collect_metro_stations(
    client: AmapClient,
    city: str,
    queries: list[str],
    page_limit: int,
    logger,
) -> pd.DataFrame:
    manual_seed = INTERIM_DIR.parent / "raw" / "manual" / "metro_station_manual_seed.csv"
    rows: list[dict[str, Any]] = []
    collected_at = now_iso()
    seen: dict[str, dict[str, Any]] = {}

    for query in queries:
        logger.info("采集地铁站候选：%s", query)
        for page in range(1, page_limit + 1):
            data, raw_path = client.place_text(query=query, city=city, page=page)
            pois = data.get("pois") or []
            if not pois:
                break
            for poi in pois:
                if not looks_like_station(poi):
                    continue
                lon, lat = parse_location(poi.get("location", ""))
                station_name = clean_station_name(poi.get("name", ""))
                if not station_name or lon is None or lat is None:
                    continue
                line = infer_line(query, poi)
                key = station_name
                current = seen.get(key)
                if current:
                    lines = sorted(set(filter(None, (current["line_names"] + ";" + line).split(";"))))
                    current["line_names"] = ";".join(lines)
                    current["transfer_line_count"] = max(1, len(lines)) if lines else current["transfer_line_count"]
                    current["is_transfer"] = 1 if current["transfer_line_count"] > 1 else 0
                    continue
                seen[key] = {
                    "station_name": station_name,
                    "station_name_raw": poi.get("name", ""),
                    "line_names": line or "",
                    "is_transfer": 0,
                    "transfer_line_count": 1 if line else 0,
                    "longitude": lon,
                    "latitude": lat,
                    "district": poi.get("adname", ""),
                    "address": poi.get("address", ""),
                    "source": "amap_api",
                    "source_detail": f"place/text query={query}",
                    "raw_json_path": str(raw_path.relative_to(INTERIM_DIR.parents[0])),
                    "collected_at": collected_at,
                    "need_manual_check": 0 if line else 1,
                    "manual_check_note": "" if line else "高德候选未能稳定识别所属线路，需核对官方线网",
                }
            if len(pois) < 25:
                break

    rows = list(seen.values())
    rows.sort(key=lambda x: (x.get("line_names", ""), x["station_name"]))
    for idx, row in enumerate(rows, 1):
        row["station_id"] = f"HZMETRO_{idx:04d}"
        if row["transfer_line_count"] > 1:
            row["is_transfer"] = 1

    df = pd.DataFrame(rows, columns=STATION_FIELDS)
    if manual_seed.exists():
        logger.info("检测到人工种子文件：%s；当前版本仅记录提示，不覆盖 API 结果。", manual_seed)
    write_csv(INTERIM_DIR / "metro_stations_clean.csv", df.to_dict("records"), STATION_FIELDS)
    write_csv(INTERIM_DIR / "metro_stations_raw.csv", df.to_dict("records"), STATION_FIELDS)
    logger.info("地铁站候选清单完成：%s 个站点", len(df))
    return df

