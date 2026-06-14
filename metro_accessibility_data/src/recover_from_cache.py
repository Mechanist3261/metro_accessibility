from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd

from build_sampling_frame import build_sampling_frame
from data_dictionary import write_data_dictionary
from sampling_suggestion import write_suggestions
from utils import INTERIM_DIR, OUTPUT_DIR, PROJECT_ROOT, safe_float


RECOVER_COLUMNS = [
    "station_id",
    "station_name",
    "station_line",
    "station_lng",
    "station_lat",
    "poi_name",
    "poi_type",
    "poi_address",
    "poi_lng",
    "poi_lat",
    "distance",
    "search_radius",
    "category",
    "source_json_file",
]

LEGACY_POI_COLUMNS = [
    "station_id",
    "station_name",
    "radius_m",
    "poi_category",
    "keyword",
    "poi_id",
    "poi_name",
    "poi_type",
    "poi_address",
    "poi_longitude",
    "poi_latitude",
    "distance_m",
    "district",
    "source",
    "raw_json_path",
    "collected_at",
    "distance_warning",
    "station_line",
    "station_lng",
    "station_lat",
]

FAILED_COLUMNS = ["source_json_file", "status", "info", "infocode", "request_url_without_key"]

CATEGORY_KEYWORDS = {
    "医疗服务": ["医院", "综合医院", "社区卫生服务中心", "社区卫生服务站", "卫生院", "门诊部", "药店"],
    "养老服务": ["养老院", "养老服务中心", "居家养老服务照料中心", "老年食堂", "长者食堂", "助餐点", "老年活动中心", "社区养老", "护理院"],
    "公交接驳": ["公交站", "汽车站", "客运中心", "火车站", "机场大巴", "停车场", "公共自行车"],
    "居住生活": ["小区", "住宅区", "公寓", "人才公寓", "安置房", "农贸市场", "菜市场", "超市"],
    "公共服务": ["党群服务中心", "社区服务中心", "街道办事处", "便民服务中心", "政务服务中心", "派出所"],
    "儿童学校": ["幼儿园", "小学", "托育", "早教"],
    "休闲商业": ["公园", "广场", "景区", "商场", "商业中心", "购物中心"],
}


def parse_location(value: Any) -> tuple[float | None, float | None]:
    parts = str(value or "").split(",")
    if len(parts) != 2:
        return None, None
    return safe_float(parts[0]), safe_float(parts[1])


def text_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return ";".join(text_value(item) for item in value if text_value(item))
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def infer_category(text: str, file_name: str) -> str:
    combined = f"{text} {file_name}"
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(keyword in combined for keyword in keywords):
            return category
    return "未分类"


def parse_radius(file_name: str) -> int | None:
    match = re.search(r"_(500|800)_\d+_\d{8}\.json$", file_name)
    return int(match.group(1)) if match else None


def load_stations() -> pd.DataFrame:
    path = INTERIM_DIR / "metro_stations_clean.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def station_lookup(stations: pd.DataFrame) -> dict[str, dict[str, Any]]:
    if stations.empty or "station_id" not in stations.columns:
        return {}
    lookup = {}
    for _, row in stations.iterrows():
        lookup[str(row.get("station_id", ""))] = row.to_dict()
    return lookup


def recover() -> dict[str, int]:
    raw_files = sorted((PROJECT_ROOT / "data" / "raw").rglob("*.json"))
    stations = load_stations()
    station_by_id = station_lookup(stations)
    poi_rows: list[dict[str, Any]] = []
    legacy_rows: list[dict[str, Any]] = []
    failed_rows: list[dict[str, Any]] = []
    success_json = 0
    failed_json = 0
    processed = 0

    for path in raw_files:
        processed += 1
        if processed % 100 == 0:
            print(f"processed {processed} JSON files")
        rel_path = path.relative_to(PROJECT_ROOT)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            failed_json += 1
            failed_rows.append(
                {
                    "source_json_file": str(rel_path),
                    "status": "parse_error",
                    "info": str(exc),
                    "infocode": "",
                    "request_url_without_key": "",
                }
            )
            continue

        status = str(data.get("status", ""))
        info = str(data.get("info", ""))
        pois = data.get("pois") or []
        if status != "1" or info != "OK":
            failed_json += 1
            failed_rows.append(
                {
                    "source_json_file": str(rel_path),
                    "status": status,
                    "info": info,
                    "infocode": data.get("infocode", ""),
                    "request_url_without_key": data.get("_request_url_without_key", ""),
                }
            )
            continue
        success_json += 1

        if not path.name.startswith("poi_around_"):
            continue

        match = re.match(r"poi_around_(HZMETRO_\d{4})_", path.name)
        station_id = match.group(1) if match else ""
        station = station_by_id.get(station_id, {})
        radius = parse_radius(path.name)
        request_text = str(data.get("_request_url_without_key", ""))
        category = infer_category(request_text, path.name)
        station_name = station.get("station_name", data.get("_station_name", ""))
        station_lng = station.get("longitude", "")
        station_lat = station.get("latitude", "")
        station_line = station.get("line_names", "")

        for poi in pois:
            poi_lng, poi_lat = parse_location(poi.get("location", ""))
            distance = safe_float(poi.get("distance"))
            poi_name = text_value(poi.get("name", ""))
            poi_type = text_value(poi.get("type", ""))
            poi_address = text_value(poi.get("address", ""))
            row = {
                "station_id": station_id,
                "station_name": station_name,
                "station_line": station_line,
                "station_lng": station_lng,
                "station_lat": station_lat,
                "poi_name": poi_name,
                "poi_type": poi_type,
                "poi_address": poi_address,
                "poi_lng": poi_lng,
                "poi_lat": poi_lat,
                "distance": distance,
                "search_radius": radius,
                "category": category,
                "source_json_file": str(rel_path),
            }
            poi_rows.append(row)
            legacy_rows.append(
                {
                    "station_id": station_id,
                    "station_name": station_name,
                    "radius_m": radius,
                    "poi_category": category,
                    "keyword": request_text,
                    "poi_id": text_value(poi.get("id", "")),
                    "poi_name": poi_name,
                    "poi_type": poi_type,
                    "poi_address": poi_address,
                    "poi_longitude": poi_lng,
                    "poi_latitude": poi_lat,
                    "distance_m": distance,
                    "district": poi.get("adname", ""),
                    "source": "amap_api_cached_json",
                    "raw_json_path": str(rel_path),
                    "collected_at": "",
                    "distance_warning": 1 if radius and distance and distance > radius else 0,
                    "station_line": station_line,
                    "station_lng": station_lng,
                    "station_lat": station_lat,
                }
            )

    poi_df = pd.DataFrame(poi_rows, columns=RECOVER_COLUMNS)
    legacy_df = pd.DataFrame(legacy_rows, columns=LEGACY_POI_COLUMNS)
    failed_df = pd.DataFrame(failed_rows, columns=FAILED_COLUMNS)

    if not poi_df.empty:
        poi_df = poi_df.drop_duplicates(
            subset=["station_name", "search_radius", "category", "poi_name", "poi_address", "poi_lng", "poi_lat"]
        )
    if not legacy_df.empty:
        legacy_df = legacy_df.drop_duplicates(
            subset=["station_id", "radius_m", "poi_category", "poi_name", "poi_address", "poi_longitude", "poi_latitude"]
        )

    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    poi_df.to_csv(INTERIM_DIR / "station_poi_clean.csv", index=False, encoding="utf-8-sig")
    legacy_df.to_csv(INTERIM_DIR / "station_poi_clean_for_sampling.csv", index=False, encoding="utf-8-sig")
    failed_df.to_csv(INTERIM_DIR / "failed_requests.csv", index=False, encoding="utf-8-sig")

    frame_rows = 0
    if not stations.empty:
        frame = build_sampling_frame(stations, legacy_df)
        write_suggestions(frame)
        write_data_dictionary()
        frame_rows = len(frame)

    report = [
        "# Recover Report",
        "",
        f"- 读取 JSON 文件数：{len(raw_files)}",
        f"- 成功解析 status=1 / OK 文件数：{success_json}",
        f"- 失败文件数：{failed_json}",
        f"- 恢复 POI 行数：{len(poi_df)}",
        f"- station_poi_clean.csv 行数：{len(poi_df)}",
        f"- failed_requests.csv 行数：{len(failed_df)}",
        f"- 抽样框 Excel 行数：{frame_rows}",
        "",
        "说明：本次只读取本地缓存 JSON，没有发起任何网络请求；限流失败文件仅记录到 failed_requests.csv，未补爬。",
    ]
    (PROJECT_ROOT / "recover_report.md").write_text("\n".join(report), encoding="utf-8")
    return {
        "read_json": len(raw_files),
        "success_json": success_json,
        "failed_json": failed_json,
        "poi_rows": len(poi_df),
        "failed_rows": len(failed_df),
        "frame_rows": frame_rows,
    }


if __name__ == "__main__":
    stats = recover()
    print(stats)
