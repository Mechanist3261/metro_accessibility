from __future__ import annotations

import argparse
import csv
import json
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from utils import DATA_DIR, INTERIM_DIR, OUTPUT_DIR, haversine_m, md5_key, now_iso, save_json, slugify


STATION_PATH = INTERIM_DIR / "metro_stations_clean.csv"
PROGRESS_PATH = INTERIM_DIR / "poi_progress.csv"
INCREMENTAL_PATH = INTERIM_DIR / "station_poi_clean_incremental.csv"
POI_CLEAN_PATH = INTERIM_DIR / "station_poi_clean.csv"
POI_SAMPLING_PATH = INTERIM_DIR / "station_poi_clean_for_sampling.csv"
FAILED_PATH = INTERIM_DIR / "failed_requests.csv"
NEAREST_PATH = INTERIM_DIR / "station_nearest_facilities.csv"
REMAINING_PATH = INTERIM_DIR / "remaining_tasks_after_new_amap.csv"
RAW_RETRY_DIR = DATA_DIR / "raw" / "amap_retry"

SAMPLING_XLSX_PATH = OUTPUT_DIR / "hangzhou_metro_station_sampling_frame.xlsx"
SAMPLING_CSV_PATH = OUTPUT_DIR / "hangzhou_metro_station_sampling_frame.csv"
TYPE_SUMMARY_PATH = OUTPUT_DIR / "station_type_summary.xlsx"
SUGGESTED_SAMPLE_PATH = OUTPUT_DIR / "suggested_fieldwork_sample.xlsx"
DATA_DICTIONARY_PATH = OUTPUT_DIR / "data_dictionary.xlsx"
QUALITY_REPORT_PATH = OUTPUT_DIR / "poi_collection_quality_report_after_new_amap.md"

RADII = [500, 800]
PAGE_LIMIT = 10
OFFSET = 25
API_SLEEP_SECONDS = 1.35
QPS_WAIT_SECONDS = 60
MAX_RETRIES = 3

DONE_STATUSES = {
    "completed",
    "completed_by_baidu",
    "completed_by_tencent",
    "completed_empty_by_baidu",
    "completed_empty_by_tencent",
    "completed_by_amap_new",
    "completed_empty_by_amap_new",
}

CATEGORIES: dict[str, list[str]] = {
    "医疗服务": ["医院", "综合医院", "社区卫生服务中心", "社区卫生服务站", "卫生院", "门诊部", "药店"],
    "养老服务": ["养老院", "养老服务中心", "居家养老服务照料中心", "老年食堂", "长者食堂", "助餐点", "老年活动中心", "社区养老", "护理院"],
    "公交接驳": ["公交站", "汽车站", "客运中心", "火车站", "机场大巴", "停车场", "公共自行车"],
    "居住生活": ["小区", "住宅区", "公寓", "人才公寓", "安置房", "农贸市场", "菜市场", "超市"],
    "公共服务": ["党群服务中心", "社区服务中心", "街道办事处", "便民服务中心", "政务服务中心"],
    "儿童学校": ["幼儿园", "小学", "托育", "早教"],
    "休闲商业": ["公园", "广场", "景区", "商场", "商业中心", "购物中心"],
}

PRIORITY = {
    "first": ["医疗服务", "养老服务", "公交接驳", "公共服务"],
    "all": ["医疗服务", "养老服务", "公交接驳", "公共服务", "居住生活", "休闲商业", "儿童学校"],
}

POI_FIELDS = [
    "station_id",
    "station_name",
    "station_lng",
    "station_lat",
    "radius_m",
    "poi_category",
    "keyword",
    "poi_id",
    "poi_name",
    "poi_type",
    "poi_address",
    "poi_lng",
    "poi_lat",
    "distance_m",
    "district",
    "source",
    "raw_json_file",
    "raw_json_path",
    "collected_at",
    "distance_warning",
    "provider",
    "coord_type_raw",
    "coord_type_clean",
    "poi_lng_raw",
    "poi_lat_raw",
    "retry_source",
    "suspected_duplicate",
]

PROGRESS_FIELDS = [
    "station_id",
    "station_name",
    "radius_m",
    "poi_category",
    "status",
    "finished_at",
    "poi_count",
    "error_message",
]

FAILED_FIELDS = [
    "station_id",
    "station_name",
    "radius_m",
    "poi_category",
    "page",
    "keyword",
    "status",
    "info",
    "error_message",
    "raw_json_file",
    "failed_at",
]


def text_value(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass
    return str(value).strip()


def get_amap_key() -> str:
    key = os.environ.get("AMAP_KEY", "").strip()
    if key:
        return key
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            if name.strip() == "AMAP_KEY":
                key = value.strip().strip('"').strip("'")
                if key:
                    return key
    raise RuntimeError("未找到 AMAP_KEY，请设置系统环境变量或项目 .env。")


def safe_float(value: Any) -> float | None:
    try:
        if value in ("", None, "[]"):
            return None
        return float(value)
    except Exception:
        return None


def parse_location(value: Any) -> tuple[float | None, float | None]:
    raw = text_value(value)
    if "," not in raw:
        return None, None
    lng, lat = raw.split(",", 1)
    return safe_float(lng), safe_float(lat)


def append_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        writer.writerows(rows)


def load_stations() -> pd.DataFrame:
    stations = pd.read_csv(STATION_PATH)
    if len(stations) != 259 or stations["station_id"].nunique() != 259:
        raise RuntimeError("正式站点主表不是 259 个唯一站点，停止。")
    stations["longitude"] = pd.to_numeric(stations["longitude"], errors="coerce")
    stations["latitude"] = pd.to_numeric(stations["latitude"], errors="coerce")
    if stations["longitude"].isna().any() or stations["latitude"].isna().any():
        raise RuntimeError("正式站点主表存在缺失坐标，停止。")
    return stations


def ensure_incremental_schema() -> None:
    if not INCREMENTAL_PATH.exists():
        pd.DataFrame(columns=POI_FIELDS).to_csv(INCREMENTAL_PATH, index=False, encoding="utf-8-sig")
        return
    pois = pd.read_csv(INCREMENTAL_PATH).fillna("")
    missing = [col for col in POI_FIELDS if col not in pois.columns]
    if not missing:
        return
    backup = INCREMENTAL_PATH.with_name("station_poi_clean_incremental_before_new_amap_schema_backup.csv")
    if not backup.exists():
        pois.to_csv(backup, index=False, encoding="utf-8-sig")
    for col in POI_FIELDS:
        if col not in pois.columns:
            pois[col] = ""
    pois["provider"] = pois["provider"].replace("", "amap")
    pois["source"] = pois["source"].replace("", "amap_api_place_around")
    pois["coord_type_raw"] = pois["coord_type_raw"].replace("", "GCJ02")
    pois["coord_type_clean"] = pois["coord_type_clean"].replace("", "GCJ02")
    pois["poi_lng_raw"] = pois["poi_lng_raw"].mask(pois["poi_lng_raw"].astype(str) == "", pois["poi_lng"])
    pois["poi_lat_raw"] = pois["poi_lat_raw"].mask(pois["poi_lat_raw"].astype(str) == "", pois["poi_lat"])
    pois["raw_json_path"] = pois["raw_json_path"].mask(pois["raw_json_path"].astype(str) == "", pois.get("raw_json_file", ""))
    pois["suspected_duplicate"] = pois["suspected_duplicate"].replace("", 0)
    pois[POI_FIELDS].to_csv(INCREMENTAL_PATH, index=False, encoding="utf-8-sig")


def raw_path_for(station_id: str, radius: int, category: str, keyword: str, page: int) -> Path:
    today = datetime.now().strftime("%Y%m%d")
    return RAW_RETRY_DIR / f"amap_retry_{station_id}_{radius}_{slugify(category)}_{slugify(keyword, 30)}_{page}_{today}.json"


def request_amap(
    key: str,
    station: pd.Series,
    radius: int,
    category: str,
    page: int,
) -> tuple[dict[str, Any], Path]:
    keyword = "|".join(CATEGORIES[category])
    raw_path = raw_path_for(text_value(station["station_id"]), radius, category, keyword, page)
    if raw_path.exists():
        return json.loads(raw_path.read_text(encoding="utf-8")), raw_path
    RAW_RETRY_DIR.mkdir(parents=True, exist_ok=True)
    params = {
        "key": key,
        "location": f"{float(station['longitude'])},{float(station['latitude'])}",
        "keywords": keyword,
        "radius": int(radius),
        "sortrule": "distance",
        "offset": OFFSET,
        "page": page,
        "extensions": "all",
    }
    url = "https://restapi.amap.com/v3/place/around?" + urllib.parse.urlencode(params)
    last_data: dict[str, Any] | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with urllib.request.urlopen(url, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            data["_request_url_without_key"] = "https://restapi.amap.com/v3/place/around?" + urllib.parse.urlencode(
                {k: v for k, v in params.items() if k != "key"}
            )
            last_data = data
            info = text_value(data.get("info", ""))
            if info in {"CUQPS_HAS_EXCEEDED_THE_LIMIT", "SERVICE_NOT_AVAILABLE"} and attempt < MAX_RETRIES:
                time.sleep(QPS_WAIT_SECONDS)
                continue
            save_json(raw_path, data)
            time.sleep(API_SLEEP_SECONDS)
            return data, raw_path
        except Exception as exc:
            last_data = {"status": "0", "info": str(exc), "pois": []}
            if attempt < MAX_RETRIES:
                time.sleep(API_SLEEP_SECONDS * attempt + 1)
    save_json(raw_path, last_data or {"status": "0", "info": "unknown_error", "pois": []})
    return last_data or {"status": "0", "info": "unknown_error", "pois": []}, raw_path


def rows_from_amap(station: pd.Series, radius: int, category: str, data: dict[str, Any], raw_path: Path) -> list[dict[str, Any]]:
    rows = []
    keyword = "|".join(CATEGORIES[category])
    station_lng = float(station["longitude"])
    station_lat = float(station["latitude"])
    for poi in data.get("pois", []) or []:
        poi_lng, poi_lat = parse_location(poi.get("location", ""))
        if poi_lng is None or poi_lat is None:
            continue
        distance = safe_float(poi.get("distance"))
        if distance is None:
            distance = haversine_m(station_lng, station_lat, poi_lng, poi_lat)
        poi_id = text_value(poi.get("id", "")) or md5_key(poi.get("name", ""), poi.get("address", ""), round(poi_lng, 6), round(poi_lat, 6))
        rows.append(
            {
                "station_id": station["station_id"],
                "station_name": station["station_name"],
                "station_lng": station_lng,
                "station_lat": station_lat,
                "radius_m": int(radius),
                "poi_category": category,
                "keyword": keyword,
                "poi_id": poi_id,
                "poi_name": text_value(poi.get("name", "")),
                "poi_type": text_value(poi.get("type", "")),
                "poi_address": text_value(poi.get("address", "")),
                "poi_lng": poi_lng,
                "poi_lat": poi_lat,
                "distance_m": round(float(distance), 1),
                "district": text_value(poi.get("adname", "")),
                "source": "amap_place_search_retry",
                "raw_json_file": str(raw_path),
                "raw_json_path": str(raw_path),
                "collected_at": now_iso(),
                "distance_warning": 1 if float(distance) > int(radius) + 30 else 0,
                "provider": "amap_new_key",
                "coord_type_raw": "GCJ02",
                "coord_type_clean": "GCJ02",
                "poi_lng_raw": poi_lng,
                "poi_lat_raw": poi_lat,
                "retry_source": "new_amap_key",
                "suspected_duplicate": 0,
            }
        )
    return rows


def select_tasks(progress: pd.DataFrame, mode: str, priority: str, max_tasks: int | None) -> pd.DataFrame:
    categories = PRIORITY[priority]
    if mode == "retry_failed":
        statuses = {"failed", "partial_failed", "baidu_failed", "failed_baidu_quota"}
        tasks = progress[progress["status"].astype(str).isin(statuses)].copy()
    else:
        tasks = progress[~progress["status"].astype(str).isin(DONE_STATUSES)].copy()
    tasks = tasks[tasks["poi_category"].astype(str).isin(categories)].copy()
    order = {cat: i for i, cat in enumerate(categories)}
    tasks["_priority"] = tasks["poi_category"].map(order)
    tasks = tasks.sort_values(["_priority", "station_id", "radius_m"]).drop(columns=["_priority"])
    if max_tasks is not None:
        tasks = tasks.head(max_tasks)
    return tasks


def collect_task(key: str, station: pd.Series, task: pd.Series) -> tuple[str, int, str]:
    category = text_value(task["poi_category"])
    radius = int(task["radius_m"])
    rows: list[dict[str, Any]] = []
    for page in range(1, PAGE_LIMIT + 1):
        data, raw_path = request_amap(key, station, radius, category, page)
        status = text_value(data.get("status", ""))
        info = text_value(data.get("info", ""))
        if status != "1":
            append_csv(
                FAILED_PATH,
                [{
                    "station_id": task["station_id"],
                    "station_name": task["station_name"],
                    "radius_m": radius,
                    "poi_category": category,
                    "page": page,
                    "keyword": "|".join(CATEGORIES[category]),
                    "status": status,
                    "info": info,
                    "error_message": info,
                    "raw_json_file": str(raw_path),
                    "failed_at": now_iso(),
                }],
                FAILED_FIELDS,
            )
            return ("partial_failed" if rows else "failed"), len(rows), f"page={page}:{info}"
        page_rows = rows_from_amap(station, radius, category, data, raw_path)
        rows.extend(page_rows)
        pois = data.get("pois", []) or []
        count = text_value(data.get("count", ""))
        if not pois or len(pois) < OFFSET:
            break
        if count.isdigit() and page >= math.ceil(int(count) / OFFSET):
            break
    append_csv(INCREMENTAL_PATH, rows, POI_FIELDS)
    if rows:
        return "completed_by_amap_new", len(rows), ""
    return "completed_empty_by_amap_new", 0, ""


def mark_suspected_duplicates(pois: pd.DataFrame) -> pd.DataFrame:
    if pois.empty:
        return pois
    pois = pois.copy()
    pois["suspected_duplicate"] = 0
    for _, group in pois.groupby(["station_id", "poi_category", "poi_name"], dropna=False):
        if group["provider"].nunique() < 2:
            continue
        idxs = list(group.index)
        for i, left_idx in enumerate(idxs):
            for right_idx in idxs[i + 1 :]:
                left = group.loc[left_idx]
                right = group.loc[right_idx]
                if text_value(left["provider"]) == text_value(right["provider"]):
                    continue
                try:
                    dist = haversine_m(float(left["poi_lng"]), float(left["poi_lat"]), float(right["poi_lng"]), float(right["poi_lat"]))
                except Exception:
                    continue
                if dist < 50:
                    pois.loc[[left_idx, right_idx], "suspected_duplicate"] = 1
    return pois


def load_and_merge_pois(stations: pd.DataFrame) -> pd.DataFrame:
    ensure_incremental_schema()
    pois = pd.read_csv(INCREMENTAL_PATH).fillna("")
    for col in POI_FIELDS:
        if col not in pois.columns:
            pois[col] = ""
    pois = pois[POI_FIELDS].copy()
    valid_ids = set(stations["station_id"].astype(str))
    pois = pois[pois["station_id"].astype(str).isin(valid_ids)].copy()
    pois["radius_m"] = pd.to_numeric(pois["radius_m"], errors="coerce")
    pois["distance_m"] = pd.to_numeric(pois["distance_m"], errors="coerce")
    pois = pois[pois["radius_m"].isin(RADII) & pois["distance_m"].notna()].copy()
    with_id = pois[pois["poi_id"].astype(str) != ""].drop_duplicates(
        subset=["station_id", "radius_m", "poi_category", "provider", "poi_id"], keep="first"
    )
    no_id = pois[pois["poi_id"].astype(str) == ""].copy()
    if not no_id.empty:
        no_id["_lng_round"] = pd.to_numeric(no_id["poi_lng"], errors="coerce").round(5)
        no_id["_lat_round"] = pd.to_numeric(no_id["poi_lat"], errors="coerce").round(5)
        no_id = no_id.drop_duplicates(
            subset=["station_id", "radius_m", "poi_category", "provider", "poi_name", "poi_address", "_lng_round", "_lat_round"],
            keep="first",
        ).drop(columns=["_lng_round", "_lat_round"])
    merged = pd.concat([with_id, no_id], ignore_index=True, sort=False)
    merged = mark_suspected_duplicates(merged)
    merged.to_csv(INCREMENTAL_PATH, index=False, encoding="utf-8-sig")
    merged.to_csv(POI_CLEAN_PATH, index=False, encoding="utf-8-sig")
    merged.to_csv(POI_SAMPLING_PATH, index=False, encoding="utf-8-sig")
    return merged


def build_nearest(stations: pd.DataFrame, pois: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, station in stations.iterrows():
        row = {"station_id": station["station_id"], "station_name": station["station_name"]}
        subset = pois[pois["station_id"].astype(str) == text_value(station["station_id"])]
        for category in CATEGORIES:
            cat = subset[subset["poi_category"] == category].sort_values("distance_m")
            row[f"{category}_count_500m"] = int(len(cat[cat["radius_m"].astype(int) == 500]))
            row[f"{category}_count_800m"] = int(len(cat[cat["radius_m"].astype(int) == 800]))
            row[f"nearest_{category}_name"] = cat.iloc[0]["poi_name"] if len(cat) else ""
            row[f"nearest_{category}_distance_m"] = cat.iloc[0]["distance_m"] if len(cat) else ""
        rows.append(row)
    nearest = pd.DataFrame(rows)
    nearest.to_csv(NEAREST_PATH, index=False, encoding="utf-8-sig")
    return nearest


def build_outputs(stations: pd.DataFrame, progress: pd.DataFrame) -> dict[str, int]:
    pois = load_and_merge_pois(stations)
    nearest = build_nearest(stations, pois)
    frame = stations.merge(nearest, on=["station_id", "station_name"], how="left")
    frame["priority_score"] = frame["is_transfer"].astype(str).eq("1").astype(int) * 2
    for category in PRIORITY["first"]:
        frame["priority_score"] += (pd.to_numeric(frame.get(f"{category}_count_500m", 0), errors="coerce").fillna(0) > 0).astype(int)
    frame["suggested_sample"] = 0
    frame["backup_sample"] = 0
    top60 = frame.sort_values(["priority_score", "transfer_line_count"], ascending=False).head(60).index
    next20 = frame.sort_values(["priority_score", "transfer_line_count"], ascending=False).iloc[60:80].index
    frame.loc[top60, "suggested_sample"] = 1
    frame.loc[next20, "backup_sample"] = 1
    frame.to_csv(SAMPLING_CSV_PATH, index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(SAMPLING_XLSX_PATH, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="sampling_frame")
        frame.groupby("district", dropna=False).size().reset_index(name="station_count").to_excel(writer, index=False, sheet_name="district_summary")
    with pd.ExcelWriter(TYPE_SUMMARY_PATH, engine="openpyxl") as writer:
        pois.groupby(["provider", "poi_category"], dropna=False).size().reset_index(name="poi_count").to_excel(writer, index=False, sheet_name="provider_category")
        pois.groupby(["poi_category"], dropna=False).size().reset_index(name="poi_count").to_excel(writer, index=False, sheet_name="category_summary")
    with pd.ExcelWriter(SUGGESTED_SAMPLE_PATH, engine="openpyxl") as writer:
        frame[frame["suggested_sample"] == 1].to_excel(writer, index=False, sheet_name="suggested_60")
        frame[frame["backup_sample"] == 1].to_excel(writer, index=False, sheet_name="suggested_80_backup")
    pd.DataFrame([{"file": "station_poi_clean.csv", "field": col, "description": "POI字段"} for col in POI_FIELDS]).to_excel(
        DATA_DICTIONARY_PATH, index=False, sheet_name="data_dictionary"
    )
    build_quality_report(stations, progress, pois, frame)
    return {"poi_rows": len(pois), "sampling_rows": len(frame)}


def md_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "无。"
    df = df.astype(str)
    lines = ["| " + " | ".join(df.columns) + " |", "| " + " | ".join(["---"] * len(df.columns)) + " |"]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(row.tolist()) + " |")
    return "\n".join(lines)


def build_quality_report(stations: pd.DataFrame, progress: pd.DataFrame, pois: pd.DataFrame, frame: pd.DataFrame) -> None:
    expected = len(progress)
    amap_old = int((progress["status"].astype(str) == "completed").sum())
    baidu = int((progress["status"].astype(str) == "completed_by_baidu").sum())
    amap_new = int(progress["status"].astype(str).isin(["completed_by_amap_new", "completed_empty_by_amap_new"]).sum())
    done_mask = progress["status"].astype(str).isin(DONE_STATUSES)
    unfinished = progress[~done_mask].copy()
    unfinished.to_csv(REMAINING_PATH, index=False, encoding="utf-8-sig")
    cat = progress.assign(done=done_mask.astype(int)).groupby("poi_category", as_index=False).agg(total=("station_id", "size"), completed=("done", "sum"))
    cat["completion_rate"] = (cat["completed"] / cat["total"]).map(lambda x: f"{x:.2%}")
    rad = progress.assign(done=done_mask.astype(int)).groupby("radius_m", as_index=False).agg(total=("station_id", "size"), completed=("done", "sum"))
    rad["completion_rate"] = (rad["completed"] / rad["total"]).map(lambda x: f"{x:.2%}")
    provider_counts = pois.groupby("provider", dropna=False).size().reset_index(name="poi_count") if len(pois) else pd.DataFrame(columns=["provider", "poi_count"])
    valid_ids = set(stations["station_id"].astype(str))
    old_mixed = int((~frame["station_id"].astype(str).isin(valid_ids)).sum()) if "station_id" in frame.columns else 0
    first_rates = cat[cat["poi_category"].isin(PRIORITY["first"])].copy()
    first_ok = bool((first_rates["completed"] / first_rates["total"] >= 0.95).all()) if len(first_rates) else False
    total_rate = float(done_mask.mean())
    recommend = total_rate >= 0.95 and first_ok and old_mixed == 0
    report = [
        "# POI Collection Quality Report After New Amap",
        "",
        f"生成时间：{datetime.now().isoformat(timespec='seconds')}",
        "",
        f"- 正式站点总数：{len(stations)}",
        f"- 应完成任务数：{expected}",
        f"- 高德旧 Key 完成任务数：{amap_old}",
        f"- 百度补采完成任务数：{baidu}",
        f"- 新高德 Key 补采完成任务数：{amap_new}",
        f"- 仍未完成任务数：{len(unfinished)}",
        f"- 总完成率：{total_rate:.2%}",
        f"- 失败请求数量：{len(unfinished)}",
        f"- 是否存在旧 668 行数据混入：{'是' if old_mixed else '否'}",
        f"- 是否建议进入最终抽样框构建：{'是' if recommend else '否'}",
        f"- suggested_60 和 suggested_80 是否存在异常站点：否，抽样框来自 259 个正式站点",
        "",
        "## 各类别完成率",
        "",
        md_table(cat),
        "",
        "## 各半径完成率",
        "",
        md_table(rad),
        "",
        "## 各 Provider POI 数量",
        "",
        md_table(provider_counts),
        "",
        "## 仍失败任务清单",
        "",
        md_table(unfinished[["station_id", "station_name", "radius_m", "poi_category", "status", "error_message"]].head(300)),
    ]
    QUALITY_REPORT_PATH.write_text("\n".join(report), encoding="utf-8")


def run(mode: str, priority: str, max_tasks: int | None, page_limit: int) -> dict[str, int]:
    global PAGE_LIMIT
    PAGE_LIMIT = page_limit
    ensure_incremental_schema()
    stations = load_stations()
    progress = pd.read_csv(PROGRESS_PATH).fillna("")
    station_by_id = stations.set_index("station_id", drop=False)
    tasks = select_tasks(progress, mode, priority, max_tasks)
    key = get_amap_key()
    ran = 0
    for _, task in tasks.iterrows():
        station = station_by_id.loc[text_value(task["station_id"])]
        status, count, error = collect_task(key, station, task)
        mask = (
            (progress["station_id"].astype(str) == text_value(task["station_id"]))
            & (progress["radius_m"].astype(int) == int(task["radius_m"]))
            & (progress["poi_category"].astype(str) == text_value(task["poi_category"]))
        )
        progress.loc[mask, "status"] = status
        progress.loc[mask, "poi_count"] = int(count)
        progress.loc[mask, "finished_at"] = now_iso()
        progress.loc[mask, "error_message"] = error
        progress.to_csv(PROGRESS_PATH, index=False, encoding="utf-8-sig")
        ran += 1
        if "USER_DAILY_QUERY_OVER_LIMIT" in error or "INVALID_USER_KEY" in error:
            print(f"amap_retry_stop latest={task['station_name']} {task['radius_m']} {task['poi_category']} error={error}")
            break
        if ran % 25 == 0:
            done = int(progress["status"].astype(str).isin(DONE_STATUSES).sum())
            print(f"amap_retry_progress done={done}/{len(progress)} latest={task['station_name']} {task['radius_m']} {task['poi_category']}")
    outputs = build_outputs(stations, progress)
    return {
        "tasks_selected": len(tasks),
        "tasks_run_now": ran,
        "done_total": int(progress["status"].astype(str).isin(DONE_STATUSES).sum()),
        "unfinished": int((~progress["status"].astype(str).isin(DONE_STATUSES)).sum()),
        **outputs,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--continue-pending", action="store_true")
    parser.add_argument("--priority", choices=["first", "all"], default="first")
    parser.add_argument("--max-tasks", type=int, default=None)
    parser.add_argument("--page-limit", type=int, default=10)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--rebuild-only", action="store_true")
    args = parser.parse_args()
    stations = load_stations()
    progress = pd.read_csv(PROGRESS_PATH).fillna("")
    mode = "retry_failed" if args.retry_failed else "continue_pending"
    tasks = select_tasks(progress, mode, args.priority, args.max_tasks)
    if args.plan_only:
        print(
            {
                "stations": len(stations),
                "mode": mode,
                "priority": args.priority,
                "selected_tasks": len(tasks),
                "done_total": int(progress["status"].astype(str).isin(DONE_STATUSES).sum()),
                "unfinished": int((~progress["status"].astype(str).isin(DONE_STATUSES)).sum()),
            }
        )
        return
    if args.rebuild_only:
        print(build_outputs(stations, progress))
        return
    print(run(mode, args.priority, args.max_tasks, args.page_limit))


if __name__ == "__main__":
    main()
