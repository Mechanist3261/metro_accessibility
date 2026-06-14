from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from amap_client import AmapClient
from utils import INTERIM_DIR, OUTPUT_DIR, PROJECT_ROOT, RAW_AMAP_DIR, get_amap_key, now_iso, safe_float, setup_logging


SEED_PATH = PROJECT_ROOT / "data" / "raw" / "manual" / "metro_station_master_seed.csv"
MASTER_PATH = INTERIM_DIR / "metro_stations_clean.csv"
REJECTED_PATH = INTERIM_DIR / "rejected_station_candidates.csv"
REPORT_MD_PATH = OUTPUT_DIR / "station_master_quality_report.md"
REPORT_XLSX_PATH = OUTPUT_DIR / "station_master_quality_report.xlsx"

MASTER_COLUMNS = [
    "station_id",
    "station_name",
    "station_name_norm",
    "station_name_official",
    "line_names",
    "is_transfer",
    "transfer_line_count",
    "longitude",
    "latitude",
    "district",
    "address",
    "operation_status",
    "source",
    "source_detail",
    "raw_json_path",
    "collected_at",
    "need_manual_check",
    "manual_check_note",
]

FORBIDDEN_TERMS = [
    "出入口",
    "入口",
    "地铁入口",
    "项目部",
    "项目",
    "施工",
    "工程",
    "标段",
    "工区",
    "车辆段",
    "停车场",
    "商业",
    "商铺",
    "酒店",
    "餐饮",
    "办公",
    "物业",
    "公司",
    "集团",
    "在建",
    "规划",
    "暂未开通",
    "绍兴",
]

POI_OBJECT_FORBIDDEN_TERMS = [
    term for term in FORBIDDEN_TERMS if term not in {"在建", "规划", "暂未开通", "绍兴"}
]

NAME_FIXES = {
    "城": "城站",
    "火车东": "火车东站",
}


def text_value(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass
    if isinstance(value, list):
        return ";".join(text_value(item) for item in value if text_value(item))
    if isinstance(value, dict):
        return ";".join(text_value(v) for v in value.values() if text_value(v))
    return str(value).strip()


def canonical_station_name(name: Any) -> str:
    value = text_value(name)
    value = re.sub(r"\(.*?\)|（.*?）", "", value).strip()
    value = NAME_FIXES.get(value, value)
    return value


def station_norm(name: Any) -> str:
    value = canonical_station_name(name)
    value = value.replace("地铁站", "").replace("地铁入口", "")
    value = re.sub(r"[A-Z]\d*号?出入口$", "", value)
    value = re.sub(r"[A-Z]\d*口$", "", value)
    if value.endswith("站") and value not in {"城站", "火车东站", "火车西站"}:
        value = value[:-1]
    value = re.sub(r"[\s_\-·•、，,；;:：]+", "", value)
    return value.strip()


def line_sort_key(line_name: str) -> tuple[int, str]:
    match = re.search(r"(\d+)", line_name)
    if match:
        return int(match.group(1)), line_name
    return 999, line_name


def split_lines(value: Any) -> list[str]:
    lines = []
    for part in re.split(r"[;；,，、/]+", text_value(value)):
        part = part.strip()
        if part:
            lines.append(part)
    return sorted(set(lines), key=line_sort_key)


def is_operational_row(row: pd.Series) -> bool:
    flag = text_value(row.get("is_operational", ""))
    status = text_value(row.get("operation_status", ""))
    return flag in {"1", "1.0", "True", "true", "是"} and status == "运营中"


def load_seed() -> pd.DataFrame:
    if not SEED_PATH.exists():
        raise FileNotFoundError(f"Missing seed file: {SEED_PATH}")
    seed = pd.read_csv(SEED_PATH, dtype=str).fillna("")
    required = {"station_name_official", "line_name", "is_operational", "operation_status"}
    missing = required - set(seed.columns)
    if missing:
        raise ValueError(f"Seed file missing required columns: {sorted(missing)}")
    seed = seed[seed.apply(is_operational_row, axis=1)].copy()
    seed["station_name_official"] = seed["station_name_official"].apply(canonical_station_name)
    seed["station_name_norm"] = seed["station_name_official"].apply(station_norm)
    seed = seed[seed["station_name_norm"] != ""].copy()
    return seed


def group_seed(seed: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for norm, group in seed.groupby("station_name_norm", sort=True):
        official = sorted(set(group["station_name_official"]), key=lambda x: (len(x), x))[0]
        all_lines = []
        for value in group["line_name"]:
            all_lines.extend(split_lines(value))
        line_names = ";".join(sorted(set(all_lines), key=line_sort_key))
        rows.append(
            {
                "station_name": official,
                "station_name_norm": norm,
                "station_name_official": official,
                "line_names": line_names,
                "source": "metro_station_master_seed",
                "source_detail": ";".join(sorted(set(group.get("source_url_or_note", pd.Series([""]))))),
            }
        )
    return pd.DataFrame(rows).sort_values(["station_name_norm"]).reset_index(drop=True)


def candidate_forbidden(poi: dict[str, Any]) -> bool:
    combined = " ".join(
        [
            text_value(poi.get("name", "")),
            text_value(poi.get("type", "")),
            text_value(poi.get("address", "")),
            text_value(poi.get("business", "")),
        ]
    )
    return any(term in combined for term in POI_OBJECT_FORBIDDEN_TERMS)


def parse_location(location: Any) -> tuple[str, str]:
    value = text_value(location)
    if "," not in value:
        return "", ""
    lng, lat = value.split(",", 1)
    if safe_float(lng) is None or safe_float(lat) is None:
        return "", ""
    return lng.strip(), lat.strip()


def choose_exact_poi(station_name: str, pois: list[dict[str, Any]]) -> dict[str, Any] | None:
    target = station_norm(station_name)
    scored: list[tuple[int, dict[str, Any]]] = []
    for poi in pois:
        name = text_value(poi.get("name", ""))
        poi_norm = station_norm(name)
        if poi_norm != target:
            continue
        if candidate_forbidden(poi):
            continue
        lng, lat = parse_location(poi.get("location", ""))
        if not lng or not lat:
            continue
        score = 100
        poi_type = text_value(poi.get("type", ""))
        if "地铁站" in name or "地铁站" in poi_type:
            score -= 35
        if "交通设施" in poi_type:
            score -= 10
        if "杭州" in text_value(poi.get("cityname", "")):
            score -= 5
        scored.append((score, poi))
    if not scored:
        return None
    return sorted(scored, key=lambda item: item[0])[0][1]


def poi_to_geo_record(poi: dict[str, Any], raw_path: Path) -> dict[str, Any]:
    lng, lat = parse_location(poi.get("location", ""))
    return {
        "longitude": lng,
        "latitude": lat,
        "district": text_value(poi.get("adname", "")),
        "address": text_value(poi.get("address", "")),
        "raw_json_path": str(raw_path),
    }


def build_cached_geo_index(target_norms: set[str]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    if not RAW_AMAP_DIR.exists():
        return index
    files = sorted(RAW_AMAP_DIR.glob("*.json"))
    for n, path in enumerate(files, start=1):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict) or text_value(data.get("status", "")) != "1":
            continue
        pois = data.get("pois", [])
        if not isinstance(pois, list):
            continue
        for poi in pois:
            if not isinstance(poi, dict) or candidate_forbidden(poi):
                continue
            norm = station_norm(poi.get("name", ""))
            if norm not in target_norms or norm in index:
                continue
            lng, lat = parse_location(poi.get("location", ""))
            if lng and lat:
                index[norm] = poi_to_geo_record(poi, path)
        if n % 500 == 0:
            print(f"cache_scan_progress {n}/{len(files)} matched={len(index)}")
    print(f"cache_scan_progress {len(files)}/{len(files)} matched={len(index)}")
    return index


def enrich_with_amap(grouped: pd.DataFrame) -> pd.DataFrame:
    logger = setup_logging()
    client = AmapClient(get_amap_key(), logger, sleep=1.0, refresh=False)
    cached_geo = build_cached_geo_index(set(grouped["station_name_norm"]))
    enriched_rows: list[dict[str, Any]] = []
    total = len(grouped)
    for idx, row in grouped.iterrows():
        station_name = text_value(row["station_name_official"])
        norm = text_value(row["station_name_norm"])
        record = row.to_dict()
        if norm in cached_geo:
            record.update(cached_geo[norm])
            record["need_manual_check"] = 0
            record["manual_check_note"] = ""
            enriched_rows.append(record)
            if (idx + 1) % 25 == 0 or idx + 1 == total:
                print(f"station_master_enrich_progress {idx + 1}/{total}")
            continue
        query = f"{station_name} 杭州 地铁站"
        data, raw_path = client.place_text(query=query, city="杭州市", page=1, offset=10)
        pois = data.get("pois", []) if isinstance(data, dict) else []
        exact = choose_exact_poi(station_name, pois if isinstance(pois, list) else [])
        record["raw_json_path"] = str(raw_path)
        if exact:
            lng, lat = parse_location(exact.get("location", ""))
            record.update(
                {
                    "longitude": lng,
                    "latitude": lat,
                    "district": text_value(exact.get("adname", "")),
                    "address": text_value(exact.get("address", "")),
                    "need_manual_check": 0,
                    "manual_check_note": "",
                }
            )
        else:
            info = text_value(data.get("info", "")) if isinstance(data, dict) else ""
            record.update(
                {
                    "longitude": "",
                    "latitude": "",
                    "district": "",
                    "address": "",
                    "need_manual_check": 1,
                    "manual_check_note": f"高德精确检索未匹配；query={query}; info={info}".strip("; "),
                }
            )
        enriched_rows.append(record)
        if (idx + 1) % 25 == 0 or idx + 1 == total:
            print(f"station_master_enrich_progress {idx + 1}/{total}")
    return pd.DataFrame(enriched_rows)


def build_master(enriched: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for idx, (_, row) in enumerate(enriched.iterrows(), start=1):
        lines = split_lines(row.get("line_names", ""))
        address = text_value(row.get("address", ""))
        if "号线" in address:
            address = ";".join(lines)
        rows.append(
            {
                "station_id": f"HZMETRO_{idx:04d}",
                "station_name": text_value(row.get("station_name_official", "")),
                "station_name_norm": text_value(row.get("station_name_norm", "")),
                "station_name_official": text_value(row.get("station_name_official", "")),
                "line_names": ";".join(lines),
                "is_transfer": 1 if len(lines) > 1 else 0,
                "transfer_line_count": len(lines),
                "longitude": text_value(row.get("longitude", "")),
                "latitude": text_value(row.get("latitude", "")),
                "district": text_value(row.get("district", "")),
                "address": address,
                "operation_status": "运营中",
                "source": "metro_station_master_seed",
                "source_detail": text_value(row.get("source_detail", "")),
                "raw_json_path": text_value(row.get("raw_json_path", "")),
                "collected_at": now_iso(),
                "need_manual_check": int(row.get("need_manual_check", 1) or 0),
                "manual_check_note": text_value(row.get("manual_check_note", "")),
            }
        )
    return pd.DataFrame(rows, columns=MASTER_COLUMNS)


def forbidden_hits(master: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, row in master.iterrows():
        combined = " ".join(text_value(row.get(col, "")) for col in ["station_name", "address", "line_names"])
        terms = [term for term in FORBIDDEN_TERMS if term in combined]
        if terms:
            item = row.to_dict()
            item["forbidden_terms"] = ";".join(terms)
            rows.append(item)
    return pd.DataFrame(rows)


def build_quality_report(master: pd.DataFrame, seed_rows: int) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    lines = []
    for _, row in master.iterrows():
        for line in split_lines(row.get("line_names", "")):
            lines.append({"line_name": line, "station_count": 1})
    line_counts = (
        pd.DataFrame(lines).groupby("line_name", as_index=False)["station_count"].sum()
        if lines
        else pd.DataFrame(columns=["line_name", "station_count"])
    )
    district_counts = (
        master.groupby("district", dropna=False).size().reset_index(name="station_count")
        if not master.empty
        else pd.DataFrame(columns=["district", "station_count"])
    )
    missing_coordinates = master[(master["longitude"].astype(str) == "") | (master["latitude"].astype(str) == "")]
    manual_check = master[master["need_manual_check"] == 1].copy()
    duplicates = master[master.duplicated("station_name_norm", keep=False)].copy()
    bad_terms = forbidden_hits(master)

    summary = pd.DataFrame(
        [
            {"metric": "seed_station_line_rows_operational", "value": seed_rows},
            {"metric": "unique_station_count", "value": len(master)},
            {"metric": "transfer_station_count", "value": int((master["is_transfer"].astype(str) == "1").sum())},
            {"metric": "missing_coordinate_count", "value": len(missing_coordinates)},
            {"metric": "need_manual_check_count", "value": len(manual_check)},
            {"metric": "duplicate_norm_count", "value": len(duplicates)},
            {"metric": "forbidden_hit_count", "value": len(bad_terms)},
            {"metric": "poi_collection_ran", "value": 0},
        ]
    )

    with pd.ExcelWriter(REPORT_XLSX_PATH, engine="openpyxl") as writer:
        summary.to_excel(writer, index=False, sheet_name="summary")
        line_counts.to_excel(writer, index=False, sheet_name="line_counts")
        district_counts.to_excel(writer, index=False, sheet_name="district_counts")
        missing_coordinates.to_excel(writer, index=False, sheet_name="missing_coordinates")
        manual_check.to_excel(writer, index=False, sheet_name="manual_check")
        duplicates.to_excel(writer, index=False, sheet_name="duplicate_norm")
        bad_terms.to_excel(writer, index=False, sheet_name="forbidden_hits")

    warning_lines = []
    if len(missing_coordinates):
        warning_lines.append(f"- {len(missing_coordinates)} 个站点未获得高德精确匹配坐标，已保留并标记 need_manual_check=1。")
    if len(bad_terms):
        warning_lines.append(f"- {len(bad_terms)} 个站点命中禁用词，请人工复核。")
    if not warning_lines:
        warning_lines.append("- 暂无严重警告。")

    md = f"""# Station Master Quality Report

生成时间：{datetime.now().isoformat(timespec="seconds")}

## 核心结果

- 数据来源：data/raw/manual/metro_station_master_seed.csv
- 已过滤条件：is_operational=1 且 operation_status=运营中
- seed 运营中“站名—线路”记录数：{seed_rows}
- 正式主表唯一站点数：{len(master)}
- 换乘站数量：{int((master["is_transfer"].astype(str) == "1").sum())}
- 缺失坐标站点数：{len(missing_coordinates)}
- need_manual_check=1 站点数：{len(manual_check)}
- 重复规范站名数：{len(duplicates)}
- 禁用词命中数：{len(bad_terms)}
- 本轮是否运行 POI 全量采集：否

## 规则说明

- 正式站点清单以 seed 为准，不再以旧高德过滤主表为准。
- 同一站点多条线路已合并到 line_names，并自动计算 is_transfer 与 transfer_line_count。
- 高德仅用于“站名 + 杭州 地铁站”精确检索补充经纬度、区县和地址。
- 高德未精确匹配的 seed 站点没有删除，已保留并标记 need_manual_check=1。
- 已按 seed 修正姑娘桥、杭州大会展中心线路集合；芳泉、衙前未进入本轮正式主表。

## 警告

{chr(10).join(warning_lines)}
"""
    REPORT_MD_PATH.write_text(md, encoding="utf-8")


def build_station_master_only() -> dict[str, int]:
    seed = load_seed()
    grouped = group_seed(seed)
    enriched = enrich_with_amap(grouped)
    master = build_master(enriched)
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    master.to_csv(MASTER_PATH, index=False, encoding="utf-8-sig")
    pd.DataFrame(columns=["reject_reason", *MASTER_COLUMNS]).to_csv(REJECTED_PATH, index=False, encoding="utf-8-sig")
    build_quality_report(master, seed_rows=len(seed))
    return {
        "seed_operational_rows": len(seed),
        "master_rows": len(master),
        "missing_coordinates": int(((master["longitude"].astype(str) == "") | (master["latitude"].astype(str) == "")).sum()),
        "need_manual_check": int((master["need_manual_check"] == 1).sum()),
        "poi_collection_ran": 0,
    }


if __name__ == "__main__":
    print(build_station_master_only())
