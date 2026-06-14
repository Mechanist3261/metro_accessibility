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
NEAREST_PATH = INTERIM_DIR / "station_nearest_facilities.csv"
FAILED_BAIDU_PATH = INTERIM_DIR / "failed_requests_baidu.csv"
REMAINING_PATH = INTERIM_DIR / "remaining_tasks_for_manual_or_tencent.csv"
BAIDU_RAW_DIR = DATA_DIR / "raw" / "baidu"
REPORT_PATH = OUTPUT_DIR / "poi_collection_quality_report_after_baidu.md"
SAMPLING_XLSX_PATH = OUTPUT_DIR / "hangzhou_metro_station_sampling_frame.xlsx"
TYPE_SUMMARY_PATH = OUTPUT_DIR / "station_type_summary.xlsx"
SUGGESTED_SAMPLE_PATH = OUTPUT_DIR / "suggested_fieldwork_sample.xlsx"
DATA_DICTIONARY_PATH = OUTPUT_DIR / "data_dictionary.xlsx"

RADII = [500, 800]
PAGE_SIZE = 20
PAGE_LIMIT = 10
API_SLEEP_SECONDS = 1.0

CATEGORIES: dict[str, list[str]] = {
    "医疗服务": ["医院", "综合医院", "社区卫生服务中心", "社区卫生服务站", "卫生院", "门诊部", "药店"],
    "养老服务": ["养老院", "养老服务中心", "居家养老服务照料中心", "老年食堂", "长者食堂", "助餐点", "老年活动中心", "社区养老", "护理院"],
    "公交接驳": ["公交站", "汽车站", "客运中心", "火车站", "机场大巴", "停车场", "公共自行车"],
    "居住生活": ["小区", "住宅区", "公寓", "人才公寓", "安置房", "农贸市场", "菜市场", "超市"],
    "公共服务": ["党群服务中心", "社区服务中心", "街道办事处", "便民服务中心", "政务服务中心"],
    "儿童学校": ["幼儿园", "小学", "托育", "早教"],
    "休闲商业": ["公园", "广场", "景区", "商场", "商业中心", "购物中心"],
}

PRIORITY_GROUPS = {
    "first": ["医疗服务", "公交接驳", "公共服务", "养老服务"],
    "second": ["居住生活", "休闲商业"],
    "third": ["儿童学校"],
    "all": ["医疗服务", "公交接驳", "公共服务", "养老服务", "居住生活", "休闲商业", "儿童学校"],
}

BASE_POI_FIELDS = [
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
    "collected_at",
    "distance_warning",
]

EXTRA_POI_FIELDS = [
    "provider",
    "coord_type_raw",
    "coord_type_clean",
    "poi_lng_raw",
    "poi_lat_raw",
    "suspected_duplicate",
]

POI_FIELDS = BASE_POI_FIELDS + EXTRA_POI_FIELDS

FAILED_BAIDU_FIELDS = [
    "station_id",
    "station_name",
    "radius_m",
    "poi_category",
    "page_num",
    "keyword",
    "status",
    "message",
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


def get_baidu_ak() -> str:
    ak = os.environ.get("BAIDU_MAP_AK", "").strip()
    if not ak:
        raise RuntimeError("未发现 BAIDU_MAP_AK 环境变量。请先设置百度地图 AK。")
    return ak


def gcj02_to_bd09(lng: float, lat: float) -> tuple[float, float]:
    z = math.sqrt(lng * lng + lat * lat) + 0.00002 * math.sin(lat * math.pi * 3000.0 / 180.0)
    theta = math.atan2(lat, lng) + 0.000003 * math.cos(lng * math.pi * 3000.0 / 180.0)
    return z * math.cos(theta) + 0.0065, z * math.sin(theta) + 0.006


def bd09_to_gcj02(lng: float, lat: float) -> tuple[float, float]:
    x = lng - 0.0065
    y = lat - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * math.pi * 3000.0 / 180.0)
    theta = math.atan2(y, x) - 0.000003 * math.cos(x * math.pi * 3000.0 / 180.0)
    return z * math.cos(theta), z * math.sin(theta)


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
        raise RuntimeError("正式站点主表不是 259 个唯一站点，停止百度补采。")
    stations["longitude"] = pd.to_numeric(stations["longitude"], errors="coerce")
    stations["latitude"] = pd.to_numeric(stations["latitude"], errors="coerce")
    if stations["longitude"].isna().any() or stations["latitude"].isna().any():
        raise RuntimeError("正式站点主表存在缺失坐标，停止百度补采。")
    return stations


def migrate_incremental_schema() -> None:
    if not INCREMENTAL_PATH.exists():
        pd.DataFrame(columns=POI_FIELDS).to_csv(INCREMENTAL_PATH, index=False, encoding="utf-8-sig")
        return
    pois = pd.read_csv(INCREMENTAL_PATH).fillna("")
    if all(col in pois.columns for col in EXTRA_POI_FIELDS):
        return
    backup = INCREMENTAL_PATH.with_name("station_poi_clean_incremental_before_baidu_schema_backup.csv")
    if not backup.exists():
        pois.to_csv(backup, index=False, encoding="utf-8-sig")
    for col in POI_FIELDS:
        if col not in pois.columns:
            pois[col] = ""
    pois["provider"] = pois["provider"].replace("", "amap")
    pois["coord_type_raw"] = pois["coord_type_raw"].replace("", "GCJ02")
    pois["coord_type_clean"] = pois["coord_type_clean"].replace("", "GCJ02")
    pois["poi_lng_raw"] = pois["poi_lng_raw"].mask(pois["poi_lng_raw"].astype(str) == "", pois["poi_lng"])
    pois["poi_lat_raw"] = pois["poi_lat_raw"].mask(pois["poi_lat_raw"].astype(str) == "", pois["poi_lat"])
    pois["suspected_duplicate"] = pois["suspected_duplicate"].replace("", 0)
    pois[POI_FIELDS].to_csv(INCREMENTAL_PATH, index=False, encoding="utf-8-sig")


def raw_path_for(station_id: str, radius: int, category: str, page_num: int) -> Path:
    return BAIDU_RAW_DIR / f"baidu_place_{station_id}_{radius}_{slugify(category)}_{page_num}_{datetime.now().strftime('%Y%m%d')}.json"


def baidu_place_search(
    ak: str,
    station: pd.Series,
    radius: int,
    category: str,
    page_num: int,
) -> tuple[dict[str, Any], Path]:
    BAIDU_RAW_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = raw_path_for(text_value(station["station_id"]), radius, category, page_num)
    if raw_path.exists():
        return json.loads(raw_path.read_text(encoding="utf-8")), raw_path
    bd_lng, bd_lat = gcj02_to_bd09(float(station["longitude"]), float(station["latitude"]))
    params = {
        "query": "$".join(CATEGORIES[category]),
        "location": f"{bd_lat},{bd_lng}",
        "radius": int(radius),
        "output": "json",
        "scope": 2,
        "page_size": PAGE_SIZE,
        "page_num": page_num,
        "ak": ak,
    }
    url = "https://api.map.baidu.com/place/v2/search?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    data["_request_url_without_ak"] = "https://api.map.baidu.com/place/v2/search?" + urllib.parse.urlencode(
        {k: v for k, v in params.items() if k != "ak"}
    )
    data["_coord_type_request"] = "BD09"
    save_json(raw_path, data)
    time.sleep(API_SLEEP_SECONDS)
    return data, raw_path


def poi_rows_from_baidu(station: pd.Series, radius: int, category: str, data: dict[str, Any], raw_path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    station_lng = float(station["longitude"])
    station_lat = float(station["latitude"])
    keyword = "|".join(CATEGORIES[category])
    for item in data.get("results", []) or []:
        loc = item.get("location") or {}
        bd_lat = loc.get("lat")
        bd_lng = loc.get("lng")
        if bd_lng is None or bd_lat is None:
            continue
        gcj_lng, gcj_lat = bd09_to_gcj02(float(bd_lng), float(bd_lat))
        distance = haversine_m(station_lng, station_lat, gcj_lng, gcj_lat)
        poi_id = text_value(item.get("uid", "")) or md5_key(item.get("name", ""), gcj_lng, gcj_lat)
        rows.append(
            {
                "station_id": station["station_id"],
                "station_name": station["station_name"],
                "station_lng": station_lng,
                "station_lat": station_lat,
                "radius_m": int(radius),
                "poi_category": category,
                "keyword": keyword,
                "poi_id": f"baidu_{poi_id}",
                "poi_name": text_value(item.get("name", "")),
                "poi_type": text_value(item.get("tag", "")),
                "poi_address": text_value(item.get("address", "")),
                "poi_lng": round(gcj_lng, 6),
                "poi_lat": round(gcj_lat, 6),
                "distance_m": round(distance, 1),
                "district": text_value(item.get("area", "")),
                "source": "baidu_place_search",
                "raw_json_file": str(raw_path),
                "collected_at": now_iso(),
                "distance_warning": 1 if distance > int(radius) + 30 else 0,
                "provider": "baidu",
                "coord_type_raw": "BD09",
                "coord_type_clean": "GCJ02",
                "poi_lng_raw": bd_lng,
                "poi_lat_raw": bd_lat,
                "suspected_duplicate": 0,
            }
        )
    return rows


def select_tasks(progress: pd.DataFrame, priority: str, max_tasks: int | None) -> pd.DataFrame:
    done = {"completed", "completed_by_baidu"}
    tasks = progress[~progress["status"].astype(str).isin(done)].copy()
    categories = PRIORITY_GROUPS[priority]
    tasks = tasks[tasks["poi_category"].astype(str).isin(categories)].copy()
    order = {cat: i for i, cat in enumerate(categories)}
    tasks["_priority"] = tasks["poi_category"].map(order)
    tasks = tasks.sort_values(["_priority", "station_id", "radius_m"]).drop(columns=["_priority"])
    if max_tasks is not None:
        tasks = tasks.head(max_tasks)
    return tasks


def collect_task(ak: str, station: pd.Series, task: pd.Series) -> tuple[str, int, str]:
    rows: list[dict[str, Any]] = []
    category = text_value(task["poi_category"])
    radius = int(task["radius_m"])
    for page_num in range(PAGE_LIMIT):
        try:
            data, raw_path = baidu_place_search(ak, station, radius, category, page_num)
        except Exception as exc:
            message = str(exc)
            append_csv(
                FAILED_BAIDU_PATH,
                [{
                    "station_id": task["station_id"],
                    "station_name": task["station_name"],
                    "radius_m": radius,
                    "poi_category": category,
                    "page_num": page_num,
                    "keyword": "|".join(CATEGORIES[category]),
                    "status": "exception",
                    "message": message,
                    "raw_json_file": "",
                    "failed_at": now_iso(),
                }],
                FAILED_BAIDU_FIELDS,
            )
            return "baidu_failed", len(rows), message
        status = data.get("status")
        message = text_value(data.get("message", ""))
        if status != 0:
            append_csv(
                FAILED_BAIDU_PATH,
                [{
                    "station_id": task["station_id"],
                    "station_name": task["station_name"],
                    "radius_m": radius,
                    "poi_category": category,
                    "page_num": page_num,
                    "keyword": "|".join(CATEGORIES[category]),
                    "status": status,
                    "message": message,
                    "raw_json_file": str(raw_path),
                    "failed_at": now_iso(),
                }],
                FAILED_BAIDU_FIELDS,
            )
            return "baidu_failed", len(rows), message or f"baidu_status_{status}"
        page_rows = poi_rows_from_baidu(station, radius, category, data, raw_path)
        rows.extend(page_rows)
        total = int(data.get("total") or 0)
        if not data.get("results") or (page_num + 1) * PAGE_SIZE >= total:
            break
    append_csv(INCREMENTAL_PATH, rows, POI_FIELDS)
    return "completed_by_baidu", len(rows), ""


def mark_suspected_duplicates(pois: pd.DataFrame) -> pd.DataFrame:
    if pois.empty:
        return pois
    pois = pois.copy()
    pois["suspected_duplicate"] = 0
    grouped = pois.groupby(["station_id", "poi_category", "poi_name"], dropna=False)
    for _, group in grouped:
        if group["provider"].nunique() < 2:
            continue
        idxs = list(group.index)
        for i, left_idx in enumerate(idxs):
            for right_idx in idxs[i + 1 :]:
                left = group.loc[left_idx]
                right = group.loc[right_idx]
                if text_value(left["provider"]) == text_value(right["provider"]):
                    continue
                dist = haversine_m(float(left["poi_lng"]), float(left["poi_lat"]), float(right["poi_lng"]), float(right["poi_lat"]))
                if dist < 50:
                    pois.loc[[left_idx, right_idx], "suspected_duplicate"] = 1
    return pois


def load_all_pois(stations: pd.DataFrame) -> pd.DataFrame:
    migrate_incremental_schema()
    pois = pd.read_csv(INCREMENTAL_PATH).fillna("")
    for col in POI_FIELDS:
        if col not in pois.columns:
            pois[col] = ""
    pois = pois[POI_FIELDS].copy()
    valid_station_ids = set(stations["station_id"].astype(str))
    pois = pois[pois["station_id"].astype(str).isin(valid_station_ids)].copy()
    pois["distance_m"] = pd.to_numeric(pois["distance_m"], errors="coerce")
    pois = pois[pois["distance_m"].notna()].copy()
    pois = mark_suspected_duplicates(pois)
    pois.to_csv(INCREMENTAL_PATH, index=False, encoding="utf-8-sig")
    pois.to_csv(POI_CLEAN_PATH, index=False, encoding="utf-8-sig")
    return pois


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


def build_sampling_outputs(stations: pd.DataFrame, pois: pd.DataFrame, nearest: pd.DataFrame) -> pd.DataFrame:
    frame = stations.merge(nearest, on=["station_id", "station_name"], how="left")
    frame["priority_score"] = frame["is_transfer"].astype(str).eq("1").astype(int) * 2
    for category in ["医疗服务", "养老服务", "公交接驳", "公共服务"]:
        frame["priority_score"] += (pd.to_numeric(frame.get(f"{category}_count_500m", 0), errors="coerce").fillna(0) > 0).astype(int)
    frame["suggested_sample"] = 0
    frame["backup_sample"] = 0
    top = frame.sort_values(["priority_score", "transfer_line_count"], ascending=False).head(60).index
    backup = frame.sort_values(["priority_score", "transfer_line_count"], ascending=False).iloc[60:90].index
    frame.loc[top, "suggested_sample"] = 1
    frame.loc[backup, "backup_sample"] = 1
    with pd.ExcelWriter(SAMPLING_XLSX_PATH, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="sampling_frame")
        frame.groupby("district", dropna=False).size().reset_index(name="station_count").to_excel(writer, index=False, sheet_name="district_summary")
    with pd.ExcelWriter(TYPE_SUMMARY_PATH, engine="openpyxl") as writer:
        pois.groupby(["provider", "poi_category"], dropna=False).size().reset_index(name="poi_count").to_excel(writer, index=False, sheet_name="provider_category")
        pois.groupby("poi_category", dropna=False).size().reset_index(name="poi_count").to_excel(writer, index=False, sheet_name="category_summary")
    with pd.ExcelWriter(SUGGESTED_SAMPLE_PATH, engine="openpyxl") as writer:
        frame[frame["suggested_sample"] == 1].to_excel(writer, index=False, sheet_name="suggested_sample")
        frame[frame["backup_sample"] == 1].to_excel(writer, index=False, sheet_name="backup_sample")
    dict_rows = [{"file": "station_poi_clean.csv", "field": col, "description": "POI 字段"} for col in POI_FIELDS]
    pd.DataFrame(dict_rows).to_excel(DATA_DICTIONARY_PATH, index=False, sheet_name="data_dictionary")
    return frame


def md_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "无。"
    df = df.astype(str)
    lines = ["| " + " | ".join(df.columns) + " |", "| " + " | ".join(["---"] * len(df.columns)) + " |"]
    for _, row in df.iterrows():
        lines.append("| " + " | ".join(row.tolist()) + " |")
    return "\n".join(lines)


def build_report(stations: pd.DataFrame, progress: pd.DataFrame, pois: pd.DataFrame) -> None:
    amap_done = int((progress["status"].astype(str) == "completed").sum())
    baidu_done = int((progress["status"].astype(str) == "completed_by_baidu").sum())
    unfinished = progress[~progress["status"].astype(str).isin(["completed", "completed_by_baidu"])].copy()
    expected = len(progress)
    cat_done = (
        progress.assign(done=progress["status"].astype(str).isin(["completed", "completed_by_baidu"]).astype(int))
        .groupby("poi_category", as_index=False)
        .agg(total=("station_id", "size"), completed=("done", "sum"))
    )
    cat_done["completion_rate"] = (cat_done["completed"] / cat_done["total"]).map(lambda x: f"{x:.2%}")
    by_cat = pois.groupby("poi_category", dropna=False).size().reset_index(name="poi_count")
    by_provider = pois.groupby("provider", dropna=False).size().reset_index(name="poi_count")
    if len(unfinished):
        unfinished.to_csv(REMAINING_PATH, index=False, encoding="utf-8-sig")
    elif REMAINING_PATH.exists():
        REMAINING_PATH.unlink()
    report = [
        "# POI Collection Quality Report After Baidu",
        "",
        f"生成时间：{datetime.now().isoformat(timespec='seconds')}",
        "",
        f"- 高德已完成任务数：{amap_done}",
        f"- 百度补采完成任务数：{baidu_done}",
        f"- 仍未完成任务数：{len(unfinished)}",
        f"- 总完成率：{(amap_done + baidu_done) / expected:.2%}",
        f"- 是否建议进入抽样框构建：{'是，可进入初步抽样' if len(unfinished) == 0 or cat_done[cat_done['poi_category'].isin(PRIORITY_GROUPS['first'])]['completed'].sum() == cat_done[cat_done['poi_category'].isin(PRIORITY_GROUPS['first'])]['total'].sum() else '否，第一优先级仍未补完'}",
        "",
        "## 各类别完成率",
        "",
        md_table(cat_done),
        "",
        "## 各类别 POI 数量",
        "",
        md_table(by_cat),
        "",
        "## 各 Provider POI 数量",
        "",
        md_table(by_provider),
        "",
        "## 仍失败或未完成任务清单",
        "",
        md_table(unfinished[["station_id", "station_name", "radius_m", "poi_category", "status", "error_message"]].head(200)),
    ]
    REPORT_PATH.write_text("\n".join(report), encoding="utf-8")


def rebuild_outputs() -> dict[str, Any]:
    stations = load_stations()
    progress = pd.read_csv(PROGRESS_PATH).fillna("")
    pois = load_all_pois(stations)
    nearest = build_nearest(stations, pois)
    frame = build_sampling_outputs(stations, pois, nearest)
    build_report(stations, progress, pois)
    return {"poi_rows": len(pois), "sampling_rows": len(frame)}


def run_baidu(priority: str, max_tasks: int | None) -> dict[str, Any]:
    stations = load_stations()
    progress = pd.read_csv(PROGRESS_PATH).fillna("")
    migrate_incremental_schema()
    if not FAILED_BAIDU_PATH.exists():
        pd.DataFrame(columns=FAILED_BAIDU_FIELDS).to_csv(FAILED_BAIDU_PATH, index=False, encoding="utf-8-sig")
    tasks = select_tasks(progress, priority, max_tasks)
    ak = get_baidu_ak()
    station_by_id = stations.set_index("station_id", drop=False)
    ran = 0
    for _, task in tasks.iterrows():
        station = station_by_id.loc[text_value(task["station_id"])]
        status, count, error = collect_task(ak, station, task)
        mask = (
            (progress["station_id"].astype(str) == text_value(task["station_id"]))
            & (progress["radius_m"].astype(int) == int(task["radius_m"]))
            & (progress["poi_category"].astype(str) == text_value(task["poi_category"]))
        )
        progress.loc[mask, "status"] = status
        progress.loc[mask, "poi_count"] = count
        progress.loc[mask, "finished_at"] = now_iso()
        progress.loc[mask, "error_message"] = error
        progress.to_csv(PROGRESS_PATH, index=False, encoding="utf-8-sig")
        ran += 1
        if status == "baidu_failed" and any(word in error.lower() for word in ["quota", "limit", "配额", "并发", "权限"]):
            print(f"baidu_limit_or_auth_stop latest={task['station_name']} {task['radius_m']} {task['poi_category']} error={error}")
            break
        if ran % 25 == 0:
            done = int(progress["status"].astype(str).isin(["completed", "completed_by_baidu"]).sum())
            print(f"baidu_progress done={done}/{len(progress)} latest={task['station_name']} {task['radius_m']} {task['poi_category']}")
    outputs = rebuild_outputs()
    return {
        "tasks_selected": len(tasks),
        "tasks_run_now": ran,
        "amap_completed": int((progress["status"].astype(str) == "completed").sum()),
        "baidu_completed": int((progress["status"].astype(str) == "completed_by_baidu").sum()),
        "unfinished": int((~progress["status"].astype(str).isin(["completed", "completed_by_baidu"])).sum()),
        **outputs,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--priority", choices=sorted(PRIORITY_GROUPS), default="first")
    parser.add_argument("--max-tasks", type=int, default=None)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--rebuild-only", action="store_true")
    args = parser.parse_args()
    stations = load_stations()
    progress = pd.read_csv(PROGRESS_PATH).fillna("")
    tasks = select_tasks(progress, args.priority, args.max_tasks)
    if args.plan_only:
        print(
            {
                "stations": len(stations),
                "priority": args.priority,
                "selected_tasks": len(tasks),
                "amap_completed": int((progress["status"].astype(str) == "completed").sum()),
                "baidu_completed": int((progress["status"].astype(str) == "completed_by_baidu").sum()),
                "unfinished_all": int((~progress["status"].astype(str).isin(["completed", "completed_by_baidu"])).sum()),
            }
        )
        return
    if args.rebuild_only:
        print(rebuild_outputs())
        return
    print(run_baidu(args.priority, args.max_tasks))


if __name__ == "__main__":
    main()
