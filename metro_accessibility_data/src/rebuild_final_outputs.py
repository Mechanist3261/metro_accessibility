from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
INTERIM_DIR = DATA_DIR / "interim"
OUTPUT_DIR = DATA_DIR / "output"

STATIONS_PATH = INTERIM_DIR / "metro_stations_clean.csv"
POI_PATH = INTERIM_DIR / "station_poi_clean.csv"
POI_FOR_SAMPLING_PATH = INTERIM_DIR / "station_poi_clean_for_sampling.csv"
NEAREST_PATH = INTERIM_DIR / "station_nearest_facilities.csv"
PROGRESS_PATH = INTERIM_DIR / "poi_progress.csv"

SAMPLING_CSV_PATH = OUTPUT_DIR / "hangzhou_metro_station_sampling_frame.csv"
SAMPLING_XLSX_PATH = OUTPUT_DIR / "hangzhou_metro_station_sampling_frame.xlsx"
TYPE_SUMMARY_PATH = OUTPUT_DIR / "station_type_summary.xlsx"
SUGGESTED_SAMPLE_PATH = OUTPUT_DIR / "suggested_fieldwork_sample.xlsx"
DATA_DICTIONARY_PATH = OUTPUT_DIR / "data_dictionary.xlsx"
CONSISTENCY_REPORT_PATH = OUTPUT_DIR / "final_output_consistency_report.md"

CATEGORIES = ["医疗服务", "养老服务", "公交接驳", "居住生活", "公共服务", "儿童学校", "休闲商业"]
RADII = [500, 800]
DONE_STATUSES = {
    "completed",
    "completed_by_baidu",
    "completed_by_tencent",
    "completed_empty_by_baidu",
    "completed_empty_by_tencent",
    "completed_by_amap_new",
    "completed_empty_by_amap_new",
}
FORBIDDEN_TERMS = [
    "出入口",
    "地铁入口",
    "车辆段",
    "项目经理部",
    "项目部",
    "施工",
    "标段",
    "商铺",
    "蜜雪冰城",
    "鸡公煲",
    "绍兴",
    "在建",
    "规划",
    "暂未开通",
]

FRAME_COLUMNS = [
    "station_id",
    "station_name",
    "station_name_official",
    "line_names",
    "is_transfer",
    "transfer_line_count",
    "district",
    "longitude",
    "latitude",
    "station_function_tags",
    "main_station_type",
    "priority_score",
    "suggested_sample",
    "backup_sample",
    "sample_reason",
    "sampling_stratum_line",
    "sampling_stratum_area",
    "sampling_stratum_transfer",
    "医疗服务_count_500m",
    "医疗服务_count_800m",
    "nearest_医疗服务_distance_m",
    "养老服务_count_500m",
    "养老服务_count_800m",
    "nearest_养老服务_distance_m",
    "公交接驳_count_500m",
    "公交接驳_count_800m",
    "nearest_公交接驳_distance_m",
    "居住生活_count_500m",
    "居住生活_count_800m",
    "nearest_居住生活_distance_m",
    "公共服务_count_500m",
    "公共服务_count_800m",
    "nearest_公共服务_distance_m",
    "儿童学校_count_500m",
    "儿童学校_count_800m",
    "nearest_儿童学校_distance_m",
    "休闲商业_count_500m",
    "休闲商业_count_800m",
    "nearest_休闲商业_distance_m",
]


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


def validate_inputs(stations: pd.DataFrame, poi: pd.DataFrame) -> None:
    if len(stations) != 259 or stations["station_id"].nunique() != 259:
        raise RuntimeError("正式站点主表必须为 259 个唯一 station_id。")
    if stations["station_id"].isna().any() or stations["station_name"].isna().any():
        raise RuntimeError("正式站点主表存在空 station_id 或 station_name。")
    missing_coords = stations["longitude"].isna().sum() + stations["latitude"].isna().sum()
    if missing_coords:
        raise RuntimeError("正式站点主表存在缺失坐标。")
    unknown_poi_ids = set(poi["station_id"].dropna()) - set(stations["station_id"])
    if unknown_poi_ids:
        raise RuntimeError(f"POI 中存在非正式主表 station_id：{sorted(unknown_poi_ids)[:5]}")


def area_group(district: str) -> str:
    district = str(district or "")
    if district in {"上城区", "拱墅区", "西湖区"}:
        return "主城核心区"
    if district in {"滨江区", "钱塘区"}:
        return "滨江钱塘"
    if district in {"萧山区", "余杭区", "临平区"}:
        return "萧山余杭临平"
    if district in {"富阳区", "临安区"}:
        return "富阳临安"
    return "其他区位"


def first_line(line_names: str) -> str:
    text = str(line_names or "").strip()
    return text.split(";")[0] if text else "线路待核验"


def text_contains(series: pd.Series, words: list[str]) -> pd.Series:
    text = series.fillna("").astype(str)
    mask = pd.Series(False, index=series.index)
    for word in words:
        mask = mask | text.str.contains(word, regex=False)
    return mask


def build_poi_features(stations: pd.DataFrame, poi: pd.DataFrame) -> pd.DataFrame:
    base = stations[[
        "station_id",
        "station_name",
        "station_name_official",
        "line_names",
        "is_transfer",
        "transfer_line_count",
        "district",
        "longitude",
        "latitude",
    ]].copy()

    for category in CATEGORIES:
        for radius in RADII:
            col = f"{category}_count_{radius}m"
            counts = (
                poi[(poi["poi_category"] == category) & (poi["radius_m"] == radius)]
                .groupby("station_id")
                .size()
            )
            base[col] = base["station_id"].map(counts).fillna(0).astype(int)

        dist_col = f"nearest_{category}_distance_m"
        distances = (
            poi[poi["poi_category"] == category]
            .assign(distance_m=lambda x: pd.to_numeric(x["distance_m"], errors="coerce"))
            .groupby("station_id")["distance_m"]
            .min()
        )
        base[dist_col] = base["station_id"].map(distances)

    leisure = poi[poi["poi_category"] == "休闲商业"].copy()
    leisure_text = leisure.get("poi_name", pd.Series(index=leisure.index, dtype=str)).fillna("") + " " + leisure.get(
        "poi_type", pd.Series(index=leisure.index, dtype=str)
    ).fillna("")
    park_ids = set(leisure[text_contains(leisure_text, ["公园", "景区", "广场", "湿地"])]["station_id"])
    commerce_ids = set(leisure[text_contains(leisure_text, ["商场", "购物中心", "商业中心", "银泰", "万象城", "综合体"])]["station_id"])
    base["_has_park_scene"] = base["station_id"].isin(park_ids)
    base["_has_commerce_scene"] = base["station_id"].isin(commerce_ids)
    return base


def add_station_types(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    priority_order = [
        "医院周边型",
        "养老服务周边型",
        "交通枢纽型",
        "居住区型",
        "商圈型",
        "景区公园型",
        "学校儿童照护型",
        "普通通勤型",
    ]
    for _, row in frame.iterrows():
        tags: list[str] = []
        reasons: list[str] = []
        score = 0

        transfer_count = int(row.get("transfer_line_count", 0) or 0)
        is_transfer = int(row.get("is_transfer", 0) or 0)
        if is_transfer:
            score += 2
            reasons.append("换乘站")
        if transfer_count >= 3:
            score += 1
            reasons.append("涉及3条及以上线路")
        if int(row.get("医疗服务_count_500m", 0)) > 0:
            tags.append("医院周边型")
            score += 2
            reasons.append("500米内有医疗服务")
        if int(row.get("养老服务_count_800m", 0)) > 0:
            tags.append("养老服务周边型")
            score += 2
            reasons.append("800米内有养老服务")
        if int(row.get("公交接驳_count_500m", 0)) >= 5:
            tags.append("交通枢纽型")
            score += 1
            reasons.append("500米内公交接驳较多")
        if int(row.get("居住生活_count_500m", 0)) >= 5:
            tags.append("居住区型")
            score += 1
            reasons.append("500米内居住生活设施较多")
        if bool(row.get("_has_commerce_scene", False)):
            tags.append("商圈型")
            score += 1
            reasons.append("周边有商场或商业中心")
        if bool(row.get("_has_park_scene", False)):
            tags.append("景区公园型")
            score += 1
            reasons.append("周边有公园、广场、景区或湿地")
        if int(row.get("儿童学校_count_800m", 0)) > 0:
            tags.append("学校儿童照护型")
            score += 1
            reasons.append("800米内有儿童学校或托育资源")

        if not tags:
            tags.append("普通通勤型")
        main_type = next((item for item in priority_order if item in tags), "普通通勤型")
        reason = "；".join(reasons) if reasons else "普通通勤站点，纳入分层覆盖"

        new_row = row.copy()
        new_row["station_function_tags"] = ";".join(dict.fromkeys(tags))
        new_row["main_station_type"] = main_type
        new_row["priority_score"] = int(score)
        new_row["sample_reason"] = reason
        new_row["sampling_stratum_line"] = first_line(row.get("line_names", ""))
        new_row["sampling_stratum_area"] = area_group(row.get("district", ""))
        new_row["sampling_stratum_transfer"] = "换乘站" if is_transfer else "非换乘站"
        rows.append(new_row)

    result = pd.DataFrame(rows)
    result = result.drop(columns=["_has_park_scene", "_has_commerce_scene"], errors="ignore")
    return result


def split_lines(line_names: str) -> list[str]:
    return [item.strip() for item in str(line_names or "").split(";") if item.strip()]


def pick_one(pool: pd.DataFrame, selected: set[str], mask: pd.Series | None = None) -> str | None:
    candidates = pool if mask is None else pool[mask]
    candidates = candidates[~candidates["station_id"].isin(selected)]
    if candidates.empty:
        return None
    candidates = candidates.sort_values(
        ["priority_score", "transfer_line_count", "station_id"],
        ascending=[False, False, True],
    )
    return str(candidates.iloc[0]["station_id"])


def balanced_select(frame: pd.DataFrame, n: int, exclude: set[str] | None = None) -> list[str]:
    selected: list[str] = []
    selected_set: set[str] = set(exclude or set())
    pool = frame[~frame["station_id"].isin(selected_set)].copy()

    def add(station_id: str | None) -> None:
        if station_id and station_id not in selected_set and len(selected) < n:
            selected.append(station_id)
            selected_set.add(station_id)

    all_lines = sorted({line for lines in pool["line_names"] for line in split_lines(lines)})
    for line in all_lines:
        add(pick_one(pool, selected_set, pool["line_names"].fillna("").str.contains(line, regex=False)))
    for district in sorted(pool["district"].dropna().unique()):
        add(pick_one(pool, selected_set, pool["district"] == district))
    for area in ["主城核心区", "滨江钱塘", "萧山余杭临平", "富阳临安", "其他区位"]:
        add(pick_one(pool, selected_set, pool["sampling_stratum_area"] == area))
    for transfer_label in ["换乘站", "非换乘站"]:
        add(pick_one(pool, selected_set, pool["sampling_stratum_transfer"] == transfer_label))
    for station_type in [
        "医院周边型",
        "养老服务周边型",
        "交通枢纽型",
        "居住区型",
        "商圈型",
        "景区公园型",
        "学校儿童照护型",
        "普通通勤型",
    ]:
        add(pick_one(pool, selected_set, pool["station_function_tags"].fillna("").str.contains(station_type, regex=False)))

    remaining = pool[~pool["station_id"].isin(selected_set)].sort_values(
        ["priority_score", "transfer_line_count", "station_id"],
        ascending=[False, False, True],
    )
    for station_id in remaining["station_id"]:
        add(str(station_id))
        if len(selected) >= n:
            break
    return selected[:n]


def apply_sample_flags(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    suggested_60_ids = balanced_select(frame, 60)
    suggested_80_extra = balanced_select(frame, 20, exclude=set(suggested_60_ids))
    suggested_80_ids = suggested_60_ids + suggested_80_extra
    backup_20_ids = balanced_select(frame, 20, exclude=set(suggested_80_ids))

    out = frame.copy()
    out["suggested_sample"] = out["station_id"].isin(suggested_60_ids).astype(int)
    out["backup_sample"] = out["station_id"].isin(backup_20_ids).astype(int)
    out.loc[out["station_id"].isin(suggested_60_ids), "sample_reason"] = (
        out["sample_reason"].astype(str) + "；建议纳入60站核心样本，兼顾线路、区位、换乘和功能分层"
    )
    out.loc[out["station_id"].isin(suggested_80_extra), "sample_reason"] = (
        out["sample_reason"].astype(str) + "；建议纳入80站扩展样本，补充分层覆盖"
    )
    out.loc[out["station_id"].isin(backup_20_ids), "sample_reason"] = (
        out["sample_reason"].astype(str) + "；作为同类分层不足或现场不可达时的备选样本"
    )

    ordered = out.set_index("station_id", drop=False)
    suggested_60 = ordered.loc[suggested_60_ids].reset_index(drop=True)
    suggested_80 = ordered.loc[suggested_80_ids].reset_index(drop=True)
    backup_20 = ordered.loc[backup_20_ids].reset_index(drop=True)
    return out, suggested_60, suggested_80, backup_20


def clean_frame_for_output(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    for col in FRAME_COLUMNS:
        if col not in out.columns:
            out[col] = pd.NA
    out = out[FRAME_COLUMNS].copy()
    int_cols = [
        "is_transfer",
        "transfer_line_count",
        "priority_score",
        "suggested_sample",
        "backup_sample",
    ] + [f"{category}_count_{radius}m" for category in CATEGORIES for radius in RADII]
    for col in int_cols:
        out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0).astype(int)
    for col in ["longitude", "latitude"] + [f"nearest_{category}_distance_m" for category in CATEGORIES]:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out.sort_values("station_id").reset_index(drop=True)


def write_excel(path: Path, sheets: dict[str, pd.DataFrame]) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, df in sheets.items():
            df.to_excel(writer, index=False, sheet_name=sheet_name)
            ws = writer.book[sheet_name]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for idx, column_cells in enumerate(ws.columns, start=1):
                header = str(column_cells[0].value or "")
                max_len = min(max([len(str(cell.value or "")) for cell in column_cells[:200]] + [len(header)]), 42)
                ws.column_dimensions[column_cells[0].column_letter].width = max(10, max_len + 2)


def build_type_summary(frame: pd.DataFrame, suggested_60: pd.DataFrame, suggested_80: pd.DataFrame, backup_20: pd.DataFrame) -> dict[str, pd.DataFrame]:
    type_area = (
        frame.groupby(["main_station_type", "sampling_stratum_area"], dropna=False)
        .agg(station_count=("station_id", "count"), avg_priority_score=("priority_score", "mean"))
        .reset_index()
        .sort_values(["main_station_type", "sampling_stratum_area"])
    )
    district = frame.groupby("district", dropna=False).size().reset_index(name="station_count").sort_values("district")
    line_rows = []
    for _, row in frame.iterrows():
        for line in split_lines(row["line_names"]):
            line_rows.append({"line_name": line, "station_id": row["station_id"]})
    line_summary = (
        pd.DataFrame(line_rows).groupby("line_name").size().reset_index(name="station_count").sort_values("line_name")
        if line_rows
        else pd.DataFrame(columns=["line_name", "station_count"])
    )
    coverage = pd.DataFrame(
        [
            {"sample_set": "suggested_60", "row_count": len(suggested_60), "unique_station_id": suggested_60["station_id"].nunique()},
            {"sample_set": "suggested_80", "row_count": len(suggested_80), "unique_station_id": suggested_80["station_id"].nunique()},
            {"sample_set": "backup_20", "row_count": len(backup_20), "unique_station_id": backup_20["station_id"].nunique()},
        ]
    )
    return {
        "type_area_summary": type_area,
        "district_summary": district,
        "line_summary": line_summary,
        "sample_coverage": coverage,
    }


def data_dictionary() -> pd.DataFrame:
    rows = [
        ("station_id", "正式地铁站唯一编号", "metro_stations_clean.csv", "最终抽样框主键"),
        ("station_name", "正式站点名称", "metro_stations_clean.csv", "仅保留已运营站点"),
        ("line_names", "所属线路，多条线路用分号合并", "metro_stations_clean.csv", "用于线路分层"),
        ("is_transfer", "是否换乘站，1 是，0 否", "line_names 自动计算", "用于样本平衡"),
        ("transfer_line_count", "站点涉及线路数量", "line_names 自动计算", "用于换乘强度判断"),
        ("district", "行政区", "metro_stations_clean.csv", "用于区位分层"),
        ("longitude", "经度 GCJ-02", "metro_stations_clean.csv", "不用于替代现场核验"),
        ("latitude", "纬度 GCJ-02", "metro_stations_clean.csv", "不用于替代现场核验"),
        ("station_function_tags", "站点功能标签", "station_poi_clean.csv 统计派生", "可多标签"),
        ("main_station_type", "主功能类型", "功能标签优先级派生", "用于功能分层"),
        ("priority_score", "实地核验优先级分数", "换乘、POI 数量和功能标签规则加总", "分数越高越优先"),
        ("suggested_sample", "是否进入60站核心样本", "平衡抽样脚本", "1 是，0 否"),
        ("backup_sample", "是否进入20站备选样本", "平衡抽样脚本", "1 是，0 否"),
        ("sample_reason", "样本推荐原因", "规则自动生成", "每个样本站必须非空"),
    ]
    for category in CATEGORIES:
        for radius in RADII:
            rows.append((f"{category}_count_{radius}m", f"{radius}米范围内{category}POI数量", "station_poi_clean.csv", "用于站点功能识别"))
        rows.append((f"nearest_{category}_distance_m", f"最近{category}POI距离", "station_poi_clean.csv", "单位：米"))
    return pd.DataFrame(rows, columns=["field_name", "definition", "source_or_rule", "notes"])


def forbidden_hits(dfs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for source_name, df in dfs.items():
        text_df = df.fillna("").astype(str)
        for term in FORBIDDEN_TERMS:
            mask = text_df.apply(lambda col: col.str.contains(term, regex=False)).any(axis=1)
            for _, row in df[mask].iterrows():
                rows.append(
                    {
                        "source": source_name,
                        "forbidden_term": term,
                        "station_id": row.get("station_id", ""),
                        "station_name": row.get("station_name", ""),
                    }
                )
    return pd.DataFrame(rows, columns=["source", "forbidden_term", "station_id", "station_name"]).drop_duplicates()


def progress_metrics(station_count: int) -> tuple[int, int, int, float]:
    expected = station_count * len(RADII) * len(CATEGORIES)
    if not PROGRESS_PATH.exists():
        return expected, 0, expected, 0.0
    progress = read_csv(PROGRESS_PATH)
    done = int(progress["status"].isin(DONE_STATUSES).sum())
    failed = int((~progress["status"].isin(DONE_STATUSES)).sum())
    return expected, done, failed, done / expected if expected else 0.0


def write_consistency_report(
    stations: pd.DataFrame,
    poi: pd.DataFrame,
    frame: pd.DataFrame,
    xlsx_frame: pd.DataFrame,
    suggested_60: pd.DataFrame,
    suggested_80: pd.DataFrame,
    backup_20: pd.DataFrame,
    hits: pd.DataFrame,
) -> None:
    official_ids = set(stations["station_id"])
    csv_ids = set(frame["station_id"])
    xlsx_ids = set(xlsx_frame["station_id"])
    suggested_60_ok = set(suggested_60["station_id"]).issubset(official_ids)
    suggested_80_ok = set(suggested_80["station_id"]).issubset(official_ids)
    backup_20_ok = set(backup_20["station_id"]).issubset(official_ids)
    abnormal_suggested_count = (
        len(set(suggested_60["station_id"]) - official_ids)
        + len(set(suggested_80["station_id"]) - official_ids)
        + len(set(backup_20["station_id"]) - official_ids)
    )
    expected_tasks, done_tasks, failed_tasks, completion_rate = progress_metrics(len(stations))
    old_668_mixed = len(frame) != 259 or len(xlsx_frame) != 259 or csv_ids != official_ids or xlsx_ids != official_ids
    pass_all = all(
        [
            len(frame) == 259,
            len(xlsx_frame) == 259,
            csv_ids == xlsx_ids,
            len(suggested_60) == 60,
            len(suggested_80) == 80,
            len(backup_20) == 20,
            len(hits) == 0,
            abnormal_suggested_count == 0,
            abs(completion_rate - 1.0) < 1e-9,
            failed_tasks == 0,
        ]
    )

    lines = [
        "# 最终输出一致性校验报告",
        "",
        f"生成时间：{datetime.now().isoformat(timespec='seconds')}",
        "",
        f"- station_poi_clean.csv 行数：{len(poi)}",
        f"- station_poi_clean.csv 覆盖 station_id 数：{poi['station_id'].nunique()}",
        f"- sampling_frame.csv 行数：{len(frame)}",
        f"- sampling_frame.xlsx 行数：{len(xlsx_frame)}",
        f"- sampling_frame.csv 与 sampling_frame.xlsx 的 station_id 是否一致：{'是' if csv_ids == xlsx_ids else '否'}",
        f"- suggested_60 行数：{len(suggested_60)}",
        f"- suggested_80 行数：{len(suggested_80)}",
        f"- backup_20 行数：{len(backup_20)}",
        f"- suggested_60 是否全部来自 259 行主表：{'是' if suggested_60_ok else '否'}",
        f"- suggested_80 是否全部来自 259 行主表：{'是' if suggested_80_ok else '否'}",
        f"- backup_20 是否全部来自 259 行主表：{'是' if backup_20_ok else '否'}",
        f"- 是否存在禁用词命中：{'是' if len(hits) else '否'}",
        f"- 禁用词命中数：{len(hits)}",
        f"- 是否存在旧 668 行数据混入：{'是' if old_668_mixed else '否'}",
        f"- POI 应完成任务数：{expected_tasks}",
        f"- POI 已完成任务数：{done_tasks}",
        f"- POI 任务完成率：{completion_rate:.2%}",
        f"- 失败请求数：{failed_tasks}",
        f"- suggested 样本中异常站点数：{abnormal_suggested_count}",
        f"- 是否建议进入方案设计和实地核验阶段：{'是' if pass_all else '否'}",
        "",
        f"## 最终结论：{'通过' if pass_all else '不通过'}",
        "",
    ]
    if len(hits):
        lines.extend(["## 禁用词命中明细", "", "| source | forbidden_term | station_id | station_name |", "| --- | --- | --- | --- |"])
        for _, row in hits.iterrows():
            lines.append(f"| {row['source']} | {row['forbidden_term']} | {row['station_id']} | {row['station_name']} |")
        lines.append("")
    CONSISTENCY_REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stations = read_csv(STATIONS_PATH)
    poi = read_csv(POI_PATH)
    read_csv(POI_FOR_SAMPLING_PATH)
    read_csv(NEAREST_PATH)
    validate_inputs(stations, poi)

    frame = build_poi_features(stations, poi)
    frame = add_station_types(frame)
    frame, suggested_60, suggested_80, backup_20 = apply_sample_flags(frame)

    frame = clean_frame_for_output(frame)
    suggested_60 = clean_frame_for_output(suggested_60)
    suggested_80 = clean_frame_for_output(suggested_80)
    backup_20 = clean_frame_for_output(backup_20)

    frame.to_csv(SAMPLING_CSV_PATH, index=False, encoding="utf-8-sig")
    write_excel(SAMPLING_XLSX_PATH, {"sampling_frame": frame})
    write_excel(SUGGESTED_SAMPLE_PATH, {"suggested_60": suggested_60, "suggested_80": suggested_80, "backup_20": backup_20})
    write_excel(TYPE_SUMMARY_PATH, build_type_summary(frame, suggested_60, suggested_80, backup_20))
    write_excel(DATA_DICTIONARY_PATH, {"data_dictionary": data_dictionary()})

    xlsx_frame = pd.read_excel(SAMPLING_XLSX_PATH, sheet_name="sampling_frame")
    xlsx_s60 = pd.read_excel(SUGGESTED_SAMPLE_PATH, sheet_name="suggested_60")
    xlsx_s80 = pd.read_excel(SUGGESTED_SAMPLE_PATH, sheet_name="suggested_80")
    xlsx_b20 = pd.read_excel(SUGGESTED_SAMPLE_PATH, sheet_name="backup_20")
    hits = forbidden_hits(
        {
            "sampling_frame_csv": frame,
            "sampling_frame_xlsx": xlsx_frame,
            "suggested_60": xlsx_s60,
            "suggested_80": xlsx_s80,
            "backup_20": xlsx_b20,
        }
    )
    write_consistency_report(stations, poi, frame, xlsx_frame, xlsx_s60, xlsx_s80, xlsx_b20, hits)

    print(
        {
            "sampling_frame_csv_rows": len(frame),
            "sampling_frame_xlsx_rows": len(xlsx_frame),
            "suggested_60_rows": len(xlsx_s60),
            "suggested_80_rows": len(xlsx_s80),
            "backup_20_rows": len(xlsx_b20),
            "forbidden_hits": len(hits),
            "poi_rows": len(poi),
            "poi_station_ids": poi["station_id"].nunique(),
        }
    )


if __name__ == "__main__":
    main()
