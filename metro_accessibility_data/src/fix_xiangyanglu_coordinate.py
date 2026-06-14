from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pandas as pd

from build_station_master import build_quality_report, station_norm, text_value
from utils import INTERIM_DIR, OUTPUT_DIR, RAW_AMAP_DIR, date_tag, get_amap_key, read_json, save_json, setup_logging
from amap_client import AmapClient


MASTER_PATH = INTERIM_DIR / "metro_stations_clean.csv"
MANUAL_PATH = OUTPUT_DIR / "need_manual_coordinate.xlsx"
TARGET_STATION = "向阳路"
TEXT_QUERIES = [
    "向阳路 杭州 地铁站",
    "杭州市萧山区 南阳街道 向阳路 地铁站",
    "杭州市萧山区南阳街道办事处 向阳路站",
]
GEOCODE_ADDRESS = "杭州市萧山区南阳街道向阳路地下，南阳街道办事处南侧"


def parse_location(value: Any) -> tuple[str, str]:
    raw = text_value(value)
    if "," not in raw:
        return "", ""
    lng, lat = [part.strip() for part in raw.split(",", 1)]
    return lng, lat


def exact_text_match(pois: list[dict[str, Any]]) -> dict[str, Any] | None:
    target_norm = station_norm(TARGET_STATION)
    candidates: list[tuple[int, dict[str, Any]]] = []
    for poi in pois:
        name = text_value(poi.get("name", ""))
        poi_norm = station_norm(name)
        poi_type = text_value(poi.get("type", ""))
        lng, lat = parse_location(poi.get("location", ""))
        if not lng or not lat:
            continue
        if poi_norm not in {target_norm, f"{target_norm}站"}:
            continue
        if "地铁" not in name and "地铁" not in poi_type:
            continue
        score = 100
        if "地铁站" in name:
            score -= 40
        if "交通设施" in poi_type:
            score -= 10
        candidates.append((score, poi))
    if not candidates:
        return None
    return sorted(candidates, key=lambda item: item[0])[0][1]


def geocode(address: str, key: str) -> tuple[dict[str, Any], Path]:
    path = RAW_AMAP_DIR / f"geocode_xiangyanglu_{date_tag()}.json"
    if path.exists():
        return read_json(path), path
    params = {
        "key": key,
        "address": address,
        "city": "杭州市",
    }
    url = "https://restapi.amap.com/v3/geocode/geo?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    data["_request_url_without_key"] = "https://restapi.amap.com/v3/geocode/geo?" + urllib.parse.urlencode(
        {k: v for k, v in params.items() if k != "key"}
    )
    save_json(path, data)
    return data, path


def update_master_with_coordinate(master: pd.DataFrame, lng: str, lat: str, district: str, address: str, raw_path: Path) -> None:
    mask = master["station_name"].astype(str) == TARGET_STATION
    master.loc[mask, "longitude"] = lng
    master.loc[mask, "latitude"] = lat
    master.loc[mask, "district"] = district
    master.loc[mask, "address"] = address
    master.loc[mask, "raw_json_path"] = str(raw_path)
    master.loc[mask, "need_manual_check"] = "0"
    master.loc[mask, "manual_check_note"] = ""


def write_manual_coordinate(master: pd.DataFrame, attempts: list[dict[str, Any]]) -> None:
    row = master[master["station_name"].astype(str) == TARGET_STATION].copy()
    with pd.ExcelWriter(MANUAL_PATH, engine="openpyxl") as writer:
        row.to_excel(writer, index=False, sheet_name="need_manual_coordinate")
        pd.DataFrame(attempts).to_excel(writer, index=False, sheet_name="attempts")


def fix_xiangyanglu() -> dict[str, Any]:
    master = pd.read_csv(MASTER_PATH, dtype=str).fillna("")
    target = master[master["station_name"].astype(str) == TARGET_STATION]
    if len(target) != 1:
        raise RuntimeError(f"Expected exactly one {TARGET_STATION} row, found {len(target)}")

    logger = setup_logging()
    key = get_amap_key()
    client = AmapClient(key, logger, sleep=1.0, refresh=False)
    attempts: list[dict[str, Any]] = []

    for query in TEXT_QUERIES:
        data, raw_path = client.place_text(query=query, city="杭州市", page=1, offset=25)
        pois = data.get("pois", []) if isinstance(data, dict) else []
        match = exact_text_match(pois if isinstance(pois, list) else [])
        attempts.append(
            {
                "method": "place_text",
                "query_or_address": query,
                "status": text_value(data.get("status", "")) if isinstance(data, dict) else "",
                "info": text_value(data.get("info", "")) if isinstance(data, dict) else "",
                "count": text_value(data.get("count", "")) if isinstance(data, dict) else "",
                "raw_json_path": str(raw_path),
                "matched": int(match is not None),
            }
        )
        if match:
            lng, lat = parse_location(match.get("location", ""))
            update_master_with_coordinate(
                master,
                lng,
                lat,
                text_value(match.get("adname", "")),
                text_value(match.get("address", "")) or "1号线",
                raw_path,
            )
            master.to_csv(MASTER_PATH, index=False, encoding="utf-8-sig")
            build_quality_report(master, seed_rows=308)
            return {"fixed": 1, "method": "place_text", "query": query, "longitude": lng, "latitude": lat}

    data, raw_path = geocode(GEOCODE_ADDRESS, key)
    geocodes = data.get("geocodes", []) if isinstance(data, dict) else []
    attempts.append(
        {
            "method": "geocode",
            "query_or_address": GEOCODE_ADDRESS,
            "status": text_value(data.get("status", "")) if isinstance(data, dict) else "",
            "info": text_value(data.get("info", "")) if isinstance(data, dict) else "",
            "count": text_value(data.get("count", "")) if isinstance(data, dict) else "",
            "raw_json_path": str(raw_path),
            "matched": int(bool(geocodes)),
        }
    )
    if geocodes:
        item = geocodes[0]
        lng, lat = parse_location(item.get("location", ""))
        if lng and lat:
            update_master_with_coordinate(
                master,
                lng,
                lat,
                text_value(item.get("district", "")),
                GEOCODE_ADDRESS,
                raw_path,
            )
            master.to_csv(MASTER_PATH, index=False, encoding="utf-8-sig")
            build_quality_report(master, seed_rows=308)
            return {"fixed": 1, "method": "geocode", "address": GEOCODE_ADDRESS, "longitude": lng, "latitude": lat}

    write_manual_coordinate(master, attempts)
    build_quality_report(master, seed_rows=308)
    return {"fixed": 0, "manual_file": str(MANUAL_PATH), "attempts": len(attempts)}


if __name__ == "__main__":
    print(fix_xiangyanglu())
