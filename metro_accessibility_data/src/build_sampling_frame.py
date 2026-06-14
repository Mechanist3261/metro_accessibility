from __future__ import annotations

import pandas as pd

from utils import INTERIM_DIR, OUTPUT_DIR


FACILITY_MAP = {
    "hospital": ("医疗服务", ["医院", "综合医院"]),
    "community_health": ("医疗服务", ["社区卫生服务中心", "社区卫生服务站", "卫生院"]),
    "elderly_service": ("养老服务", []),
    "bus_stop": ("公交接驳", ["公交站"]),
    "community_service": ("公共服务", []),
    "residential_area": ("居住生活", ["小区", "住宅区", "公寓", "安置房"]),
    "park_or_square": ("休闲商业", ["公园", "广场", "景区"]),
    "shopping_center": ("休闲商业", ["商场", "商业中心", "购物中心"]),
}


def _match_keywords(series: pd.Series, words: list[str]) -> pd.Series:
    if not words:
        return pd.Series([True] * len(series), index=series.index, dtype=bool)
    text = series.fillna("").astype(str)
    mask = pd.Series([False] * len(series), index=series.index, dtype=bool)
    for word in words:
        mask = mask | text.str.contains(word, regex=False)
    return mask


def build_nearest_facilities(stations: pd.DataFrame, pois: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, st in stations.iterrows():
        row = {"station_id": st["station_id"], "station_name": st["station_name"]}
        station_pois = pois[pois["station_id"] == st["station_id"]].copy()
        for key, (category, words) in FACILITY_MAP.items():
            subset = station_pois[station_pois["poi_category"] == category].copy()
            subset = subset[_match_keywords(subset["poi_name"] + subset["poi_type"], words)]
            subset = subset.sort_values("distance_m")
            row[f"nearest_{key}_name"] = subset.iloc[0]["poi_name"] if len(subset) else pd.NA
            row[f"nearest_{key}_distance_m"] = subset.iloc[0]["distance_m"] if len(subset) else pd.NA
            row[f"{key}_count_500m"] = int(len(subset[subset["radius_m"] == 500]))
            row[f"{key}_count_800m"] = int(len(subset[subset["radius_m"] == 800]))
        rows.append(row)
    base_cols = ["station_id", "station_name"]
    facility_cols = []
    for key in FACILITY_MAP:
        facility_cols.extend(
            [
                f"nearest_{key}_name",
                f"nearest_{key}_distance_m",
                f"{key}_count_500m",
                f"{key}_count_800m",
            ]
        )
    nearest = pd.DataFrame(rows, columns=base_cols + facility_cols)
    nearest.to_csv(INTERIM_DIR / "station_nearest_facilities.csv", index=False, encoding="utf-8-sig")
    return nearest


def district_area(district: str) -> str:
    district = str(district or "")
    if district in ["上城区", "拱墅区", "西湖区"]:
        return "主城核心"
    if district in ["滨江区", "钱塘区"]:
        return "滨江钱塘"
    if district in ["萧山区", "余杭区", "临平区"]:
        return "萧山余杭临平"
    if district in ["富阳区", "临安区"]:
        return "富阳临安"
    return "其他或待核对"


def add_tags_and_scores(frame: pd.DataFrame) -> pd.DataFrame:
    df = frame.copy()
    tags_list = []
    main_types = []
    scores = []
    reasons = []
    priority = [
        "医院周边型",
        "养老服务周边型",
        "交通枢纽型",
        "居住区型",
        "商圈型",
        "景区公园型",
        "学校儿童照护型",
        "普通通勤型",
    ]
    for _, r in df.iterrows():
        tags: list[str] = []
        reason: list[str] = []
        score = 0
        if int(r.get("is_transfer", 0) or 0) == 1:
            score += 2
            reason.append("换乘站")
        if int(r.get("transfer_line_count", 0) or 0) >= 3:
            score += 1
            reason.append("涉及3条及以上线路")
        if (r.get("hospital_count_500m", 0) or 0) > 0 or (r.get("community_health_count_500m", 0) or 0) > 0:
            tags.append("医院周边型")
            score += 2
            reason.append("500米内有医疗或社区卫生服务 POI")
        if (r.get("elderly_service_count_800m", 0) or 0) > 0:
            tags.append("养老服务周边型")
            score += 2
            reason.append("800米内有养老服务 POI")
        if (r.get("residential_area_count_500m", 0) or 0) >= 5:
            tags.append("居住区型")
            score += 1
            reason.append("500米内居住生活 POI 较多")
        if (r.get("shopping_center_count_800m", 0) or 0) > 0:
            tags.append("商圈型")
            score += 1
            reason.append("800米内有商场或商业中心")
        if (r.get("bus_stop_count_500m", 0) or 0) >= 5:
            score += 1
            reason.append("500米内公交接驳 POI 较多")
        if (r.get("park_or_square_count_800m", 0) or 0) > 0:
            tags.append("景区公园型")
            score += 1
            reason.append("800米内有公园、广场或景区")
        if (r.get("bus_stop_count_800m", 0) or 0) >= 12:
            tags.append("交通枢纽型")
        line_names = str(r.get("line_names", ""))
        if "1号线" in line_names or "2号线" in line_names:
            score += 1
            reason.append("早期开通线路站点")
        if str(r.get("need_manual_check", "0")) in ["1", "True", "true"]:
            score += 1
            reason.append("数据需人工核对")
        if not tags:
            tags.append("普通通勤型")
        main = next((p for p in priority if p in tags), "普通通勤型")
        tags_list.append(";".join(tags))
        main_types.append(main)
        scores.append(score)
        reasons.append(";".join(reason) if reason else "分层覆盖需要")
    df["station_function_tags"] = tags_list
    df["main_station_type"] = main_types
    df["priority_score"] = scores
    df["sample_reason_base"] = reasons
    df["sampling_stratum_line"] = df["line_names"].fillna("").astype(str).str.split(";").str[0].replace("", "线路待核对")
    df["sampling_stratum_area"] = df["district"].apply(district_area)
    df["sampling_stratum_transfer"] = df["is_transfer"].apply(lambda x: "换乘站" if int(x or 0) == 1 else "非换乘站")
    df["sampling_stratum_function"] = df["main_station_type"]
    return df


def build_sampling_frame(stations: pd.DataFrame, pois: pd.DataFrame) -> pd.DataFrame:
    nearest = build_nearest_facilities(stations, pois)
    df = stations.merge(nearest, on=["station_id", "station_name"], how="left")
    df = add_tags_and_scores(df)
    df["suggested_sample"] = 0
    df["backup_sample"] = 0
    df["sample_reason"] = df["sample_reason_base"]
    output_cols = [
        "station_id",
        "station_name",
        "line_names",
        "is_transfer",
        "transfer_line_count",
        "district",
        "longitude",
        "latitude",
        "station_function_tags",
        "main_station_type",
        "priority_score",
        "hospital_count_500m",
        "elderly_service_count_800m",
        "bus_stop_count_500m",
        "residential_area_count_500m",
        "community_service_count_500m",
        "park_or_square_count_800m",
        "shopping_center_count_800m",
        "nearest_hospital_distance_m",
        "nearest_elderly_service_distance_m",
        "nearest_bus_stop_distance_m",
        "nearest_community_service_distance_m",
        "sampling_stratum_line",
        "sampling_stratum_area",
        "sampling_stratum_transfer",
        "sampling_stratum_function",
        "suggested_sample",
        "sample_reason",
        "backup_sample",
        "manual_check_note",
        "need_manual_check",
        "raw_json_path",
        "collected_at",
    ]
    df = df.reindex(columns=output_cols)
    df.to_csv(OUTPUT_DIR / "hangzhou_metro_station_sampling_frame.csv", index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(OUTPUT_DIR / "hangzhou_metro_station_sampling_frame.xlsx", engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="sampling_frame")
        type_summary = (
            df.groupby(["main_station_type", "sampling_stratum_area"], dropna=False)
            .size()
            .reset_index(name="station_count")
            .sort_values(["main_station_type", "sampling_stratum_area"])
        )
        type_summary.to_excel(writer, index=False, sheet_name="type_area_summary")
    return df
