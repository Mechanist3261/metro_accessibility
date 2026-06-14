from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
INTERIM_DIR = ROOT / "data" / "interim"
OUTPUT_DIR = ROOT / "data" / "output"

FRAME_PATH = OUTPUT_DIR / "hangzhou_metro_station_sampling_frame.csv"
POI_PATH = INTERIM_DIR / "station_poi_clean.csv"
PROGRESS_PATH = INTERIM_DIR / "poi_progress.csv"

TYPE_SUMMARY_V2_PATH = OUTPUT_DIR / "station_type_summary_v2.xlsx"
SUGGESTED_V2_PATH = OUTPUT_DIR / "suggested_fieldwork_sample_v2.xlsx"
REPORT_V2_PATH = OUTPUT_DIR / "sampling_design_quality_report_v2.md"

TYPE_NAMES = [
    "医疗就医型",
    "养老服务型",
    "交通枢纽型",
    "居住生活型",
    "商圈活动型",
    "景区公园型",
    "学校儿童照护型",
    "普通通勤型",
]
TYPE_TO_CATEGORY = {
    "医疗就医型": "医疗服务",
    "养老服务型": "养老服务",
    "交通枢纽型": "公交接驳",
    "居住生活型": "居住生活",
    "商圈活动型": "休闲商业",
    "景区公园型": "休闲商业",
    "学校儿童照护型": "儿童学校",
}
AREA_ORDER = ["主城核心区", "滨江钱塘", "萧山余杭临平", "富阳临安", "其他区位"]
DONE_STATUSES = {
    "completed",
    "completed_by_baidu",
    "completed_by_tencent",
    "completed_empty_by_baidu",
    "completed_empty_by_tencent",
    "completed_by_amap_new",
    "completed_empty_by_amap_new",
}


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


def split_lines(text: str) -> list[str]:
    return [item.strip() for item in str(text or "").split(";") if item.strip()]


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


def percentile_rank(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce").fillna(0)
    return numeric.rank(pct=True, method="average")


def near_score(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    valid = numeric.dropna()
    if valid.empty:
        return pd.Series(0.0, index=series.index)
    filled = numeric.fillna(valid.max() + 1)
    return 1 - filled.rank(pct=True, method="average")


def q75(series: pd.Series) -> float:
    return float(pd.to_numeric(series, errors="coerce").fillna(0).quantile(0.75))


def q25_positive(series: pd.Series) -> float:
    numeric = pd.to_numeric(series, errors="coerce")
    positive = numeric[numeric.notna()]
    if positive.empty:
        return float("inf")
    return float(positive.quantile(0.25))


def add_v2_types(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str], pd.DataFrame]:
    df = frame.copy()
    for category in ["医疗服务", "养老服务", "公交接驳", "居住生活", "公共服务", "儿童学校", "休闲商业"]:
        for radius in [500, 800]:
            col = f"{category}_count_{radius}m"
            if col not in df.columns:
                df[col] = 0
        dist_col = f"nearest_{category}_distance_m"
        if dist_col not in df.columns:
            df[dist_col] = pd.NA

    thresholds = []
    for category in ["医疗服务", "养老服务", "公交接驳", "居住生活", "儿童学校", "休闲商业"]:
        thresholds.append(
            {
                "category": category,
                "count_500_q75": q75(df[f"{category}_count_500m"]),
                "count_800_q75": q75(df[f"{category}_count_800m"]),
                "nearest_q25": q25_positive(df[f"nearest_{category}_distance_m"]),
            }
        )
    threshold_df = pd.DataFrame(thresholds)

    scores = pd.DataFrame(index=df.index)
    scores["医疗就医型"] = (
        0.95 * percentile_rank(df["医疗服务_count_500m"])
        + 0.55 * percentile_rank(df["医疗服务_count_800m"])
        + 0.80 * near_score(df["nearest_医疗服务_distance_m"])
    )
    scores["养老服务型"] = (
        1.00 * percentile_rank(df["养老服务_count_500m"])
        + 0.80 * percentile_rank(df["养老服务_count_800m"])
        + 0.75 * near_score(df["nearest_养老服务_distance_m"])
    )
    station_name = df["station_name"].fillna("").astype(str)
    hub_name = station_name.str.contains("火车|机场|客运|城站|东站|西站|南站", regex=True).astype(float)
    scores["交通枢纽型"] = (
        1.15 * df["is_transfer"].astype(float)
        + 1.20 * hub_name
        + 0.80 * percentile_rank(df["公交接驳_count_500m"])
        + 0.45 * percentile_rank(df["公交接驳_count_800m"])
    )
    scores["居住生活型"] = (
        1.15 * percentile_rank(df["居住生活_count_500m"])
        + 0.60 * percentile_rank(df["居住生活_count_800m"])
        + 0.35 * near_score(df["nearest_居住生活_distance_m"])
    )
    scores["商圈活动型"] = (
        0.95 * percentile_rank(df["休闲商业_count_500m"])
        + 0.65 * percentile_rank(df["休闲商业_count_800m"])
        + 0.45 * near_score(df["nearest_休闲商业_distance_m"])
    )
    park_bonus = station_name.str.contains("公园|湿地|西湖|湘湖|动物园|文化广场", regex=True).astype(float)
    scores["景区公园型"] = (
        0.75 * percentile_rank(df["休闲商业_count_800m"])
        + 0.60 * near_score(df["nearest_休闲商业_distance_m"])
        + 1.10 * park_bonus
    )
    scores["学校儿童照护型"] = (
        1.00 * percentile_rank(df["儿童学校_count_500m"])
        + 0.85 * percentile_rank(df["儿童学校_count_800m"])
        + 0.55 * near_score(df["nearest_儿童学校_distance_m"])
    )

    prominent_flags: dict[str, pd.Series] = {}
    for type_name, category in TYPE_TO_CATEGORY.items():
        if type_name == "景区公园型":
            prominent_flags[type_name] = (
                (df["休闲商业_count_800m"] >= q75(df["休闲商业_count_800m"]))
                | (df["nearest_休闲商业_distance_m"] <= q25_positive(df["nearest_休闲商业_distance_m"]))
                | (park_bonus > 0)
            )
        elif type_name == "交通枢纽型":
            prominent_flags[type_name] = (
                (df["is_transfer"].astype(int) == 1)
                | (hub_name > 0)
                | (df["公交接驳_count_500m"] >= q75(df["公交接驳_count_500m"]))
            )
        else:
            prominent_flags[type_name] = (
                (df[f"{category}_count_500m"] >= q75(df[f"{category}_count_500m"]))
                | (df[f"{category}_count_800m"] >= q75(df[f"{category}_count_800m"]))
                | (df[f"nearest_{category}_distance_m"] <= q25_positive(df[f"nearest_{category}_distance_m"]))
            )

    assigned = []
    second_choice = []
    tags = []
    max_scores = []
    for idx in df.index:
        candidates = [t for t in scores.columns if bool(prominent_flags[t].loc[idx])]
        if not candidates:
            assigned.append("普通通勤型")
            second_choice.append("普通通勤型")
            tags.append("普通通勤型")
            max_scores.append(0.0)
            continue
        ranked = sorted(candidates, key=lambda t: float(scores.loc[idx, t]), reverse=True)
        assigned.append(ranked[0])
        second_choice.append(ranked[1] if len(ranked) > 1 else "普通通勤型")
        tags.append(";".join(ranked))
        max_scores.append(float(scores.loc[idx, ranked[0]]))

    df["station_function_tags_v2"] = tags
    df["station_main_type_v2"] = assigned
    df["_second_type_v2"] = second_choice
    df["type_signal_score_v2"] = max_scores

    warnings: list[str] = []
    cap = int(len(df) * 0.40)
    for _ in range(8):
        counts = df["station_main_type_v2"].value_counts()
        over = counts[counts > cap]
        if over.empty:
            break
        dominant = over.index[0]
        warnings.append(f"{dominant} 初始占比超过 40%，已将边界站点调整到第二突出类型。")
        candidates = df[(df["station_main_type_v2"] == dominant) & (df["_second_type_v2"] != dominant)].copy()
        if candidates.empty:
            break
        candidates = candidates.sort_values(["type_signal_score_v2", "priority_score"], ascending=[True, True])
        need = int(counts[dominant] - cap)
        for idx in candidates.head(need).index:
            df.loc[idx, "station_main_type_v2"] = df.loc[idx, "_second_type_v2"]

    df["sampling_stratum_area_v2"] = df["district"].apply(area_group)
    df["sampling_stratum_line_v2"] = df["line_names"].apply(lambda x: split_lines(x)[0] if split_lines(x) else "线路待核验")
    df["sampling_stratum_transfer_v2"] = df["is_transfer"].apply(lambda x: "换乘站" if int(x) == 1 else "非换乘站")
    df = df.drop(columns=["_second_type_v2"], errors="ignore")
    return df, warnings, threshold_df


def type_scene(type_name: str) -> str:
    return {
        "医疗就医型": "就医与陪护出行",
        "养老服务型": "老年服务和社区照护出行",
        "交通枢纽型": "多方式换乘和大客流接驳",
        "居住生活型": "社区生活与日常通勤",
        "商圈活动型": "购物休闲与高峰客流活动",
        "景区公园型": "公园景区游憩和慢行接驳",
        "学校儿童照护型": "接送儿童、托育和学校周边出行",
        "普通通勤型": "一般工作日通勤对照",
    }.get(type_name, "综合出行")


def route_focus(row: pd.Series) -> str:
    focuses = ["出入口到站厅", "站厅到站台"]
    if int(row.get("is_transfer", 0)) == 1:
        focuses.append("换乘路径")
    type_name = row.get("station_main_type_v2", "")
    if type_name == "交通枢纽型":
        focuses.append("出口到公交站或枢纽接驳点")
    elif type_name == "医疗就医型":
        focuses.append("出口到医院或社区卫生服务点")
    elif type_name == "养老服务型":
        focuses.append("出口到养老服务点或社区服务点")
    elif type_name == "居住生活型":
        focuses.append("出口到居住区和生活服务设施")
    elif type_name == "商圈活动型":
        focuses.append("出口到商圈和商业综合体")
    elif type_name == "景区公园型":
        focuses.append("出口到公园景区或广场")
    elif type_name == "学校儿童照护型":
        focuses.append("出口到学校、幼儿园或托育点")
    else:
        focuses.append("出口到周边主要步行通道")
    return "、".join(dict.fromkeys(focuses))


def base_reason(row: pd.Series, layer: str) -> str:
    layer_name = {"A": "重点风险站", "B": "类型代表站", "C": "普通对照站"}.get(layer, "扩展样本")
    type_name = str(row.get("station_main_type_v2", ""))
    scene = type_scene(type_name)
    area = row.get("sampling_stratum_area_v2", "")
    district = row.get("district", "")
    line_names = row.get("line_names", "")
    transfer = "换乘站" if int(row.get("is_transfer", 0)) == 1 else "非换乘站"
    stats = []
    for category in ["医疗服务", "养老服务", "公交接驳", "居住生活", "儿童学校", "休闲商业"]:
        count = int(row.get(f"{category}_count_800m", 0) or 0)
        if count > 0:
            stats.append(f"{category}800米{count}处")
    stat_text = "、".join(stats[:3]) if stats else "周边POI强度适中"
    return (
        f"{layer_name}：{row['station_name']}位于{district}（{area}），线路为{line_names}，属于{transfer}，"
        f"主类型为{type_name}，代表{scene}场景；统计上用于补足{area}、{type_name}和{transfer}样本层，"
        f"周边特征为{stat_text}；现场重点核验{route_focus(row)}。"
    )


def risk_score(row: pd.Series) -> float:
    score = float(row.get("priority_score", 0) or 0)
    if int(row.get("is_transfer", 0)) == 1:
        score += 3
    if int(row.get("transfer_line_count", 0) or 0) >= 3:
        score += 2
    if row.get("station_main_type_v2") in {"医疗就医型", "养老服务型", "交通枢纽型"}:
        score += 2
    score += min(int(row.get("公交接驳_count_500m", 0) or 0), 20) / 10
    return score


def add_station(selected: list[str], layers: dict[str, str], station_id: str | None, layer: str, max_n: int) -> None:
    if station_id and station_id not in layers and len(selected) < max_n:
        selected.append(station_id)
        layers[station_id] = layer


def best_candidate(pool: pd.DataFrame, selected: set[str], mask: pd.Series, prefer_nontransfer: bool = False) -> str | None:
    candidates = pool[mask & (~pool["station_id"].isin(selected))].copy()
    if candidates.empty:
        return None
    if prefer_nontransfer:
        candidates["_nontransfer"] = 1 - candidates["is_transfer"].astype(int)
    else:
        candidates["_nontransfer"] = 0
    candidates["_risk"] = candidates.apply(risk_score, axis=1)
    candidates = candidates.sort_values(
        ["_nontransfer", "_risk", "type_signal_score_v2", "station_id"],
        ascending=[False, False, False, True],
    )
    return str(candidates.iloc[0]["station_id"])


def build_samples(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, str]]:
    pool = frame.copy()
    selected: list[str] = []
    layers: dict[str, str] = {}

    ordinary = pool[
        (pool["is_transfer"].astype(int) == 0)
        & (
            (pool["station_main_type_v2"] == "普通通勤型")
            | (pool["type_signal_score_v2"] <= pool["type_signal_score_v2"].quantile(0.45))
        )
    ].copy()
    ordinary = ordinary.sort_values(["type_signal_score_v2", "priority_score", "station_id"], ascending=[True, True, True])
    for station_id in ordinary["station_id"].head(10):
        add_station(selected, layers, str(station_id), "C", 60)

    for type_name in TYPE_NAMES:
        add_station(
            selected,
            layers,
            best_candidate(pool, set(selected), pool["station_main_type_v2"] == type_name, prefer_nontransfer=type_name not in {"交通枢纽型"}),
            "B",
            60,
        )

    for district in sorted(pool["district"].dropna().unique()):
        if not any(pool.set_index("station_id").loc[sid, "district"] == district for sid in selected):
            add_station(selected, layers, best_candidate(pool, set(selected), pool["district"] == district, prefer_nontransfer=True), "B", 60)

    for area in AREA_ORDER:
        if not any(pool.set_index("station_id").loc[sid, "sampling_stratum_area_v2"] == area for sid in selected):
            add_station(selected, layers, best_candidate(pool, set(selected), pool["sampling_stratum_area_v2"] == area, prefer_nontransfer=True), "B", 60)

    all_lines = sorted({line for lines in pool["line_names"] for line in split_lines(lines)})
    for line in all_lines:
        if not any(line in split_lines(pool.set_index("station_id").loc[sid, "line_names"]) for sid in selected):
            add_station(selected, layers, best_candidate(pool, set(selected), pool["line_names"].str.contains(line, regex=False), prefer_nontransfer=True), "B", 60)

    risk_pool = pool.copy()
    risk_pool["_risk"] = risk_pool.apply(risk_score, axis=1)
    risk_mask = (
        (risk_pool["is_transfer"].astype(int) == 1)
        | (risk_pool["station_main_type_v2"].isin(["医疗就医型", "养老服务型", "交通枢纽型"]))
        | (risk_pool["公交接驳_count_500m"] >= risk_pool["公交接驳_count_500m"].quantile(0.75))
    )
    risk_pool = risk_pool[risk_mask].sort_values(["_risk", "type_signal_score_v2", "station_id"], ascending=[False, False, True])
    for _, row in risk_pool.iterrows():
        if sum(1 for sid in selected if layers[sid] == "A") >= 34:
            break
        if row["station_id"] in layers:
            continue
        if int(row["is_transfer"]) == 1 and sum(int(pool.set_index("station_id").loc[sid, "is_transfer"]) for sid in selected) >= 30:
            continue
        add_station(selected, layers, str(row["station_id"]), "A", 60)

    while len(selected) < 60:
        remaining = pool[~pool["station_id"].isin(selected)].copy()
        if remaining.empty:
            break
        remaining["_risk"] = remaining.apply(risk_score, axis=1)
        remaining["_nontransfer"] = 1 - remaining["is_transfer"].astype(int)
        remaining = remaining.sort_values(["_nontransfer", "_risk", "type_signal_score_v2", "station_id"], ascending=[False, False, False, True])
        add_station(selected, layers, str(remaining.iloc[0]["station_id"]), "B", 60)

    if sum(1 for layer in layers.values() if layer == "B") < 20:
        selected_pool = pool[pool["station_id"].isin(selected)].copy()
        selected_pool["_risk"] = selected_pool.apply(risk_score, axis=1)
        adjustable = selected_pool[selected_pool["station_id"].map(layers) == "A"].sort_values(
            ["_risk", "type_signal_score_v2", "station_id"], ascending=[True, True, True]
        )
        for station_id in adjustable["station_id"]:
            if sum(1 for layer in layers.values() if layer == "B") >= 20:
                break
            if sum(1 for layer in layers.values() if layer == "A") <= 30:
                break
            layers[str(station_id)] = "B"

    selected_set = set(selected)
    extension = pool[~pool["station_id"].isin(selected_set)].copy()
    extension["_peripheral"] = extension["district"].isin(["临安区", "富阳区", "钱塘区", "临平区"]).astype(int)
    extension["_nontransfer"] = 1 - extension["is_transfer"].astype(int)
    extension["_risk"] = extension.apply(risk_score, axis=1)
    extension = extension.sort_values(["_peripheral", "_nontransfer", "_risk", "station_id"], ascending=[False, False, False, True])
    suggested_80_ids = selected + extension["station_id"].head(20).astype(str).tolist()

    backup_rows = []
    selected_60 = pool[pool["station_id"].isin(selected)].copy()
    backup_pool = pool[~pool["station_id"].isin(suggested_80_ids)].copy()
    for _, row in selected_60.sort_values(["station_main_type_v2", "district", "station_id"]).iterrows():
        if len(backup_rows) >= 20:
            break
        candidates = backup_pool[
            (backup_pool["station_main_type_v2"] == row["station_main_type_v2"])
            & (backup_pool["district"] == row["district"])
            & (~backup_pool["station_id"].isin(backup_rows))
        ]
        if candidates.empty:
            candidates = backup_pool[
                (backup_pool["station_main_type_v2"] == row["station_main_type_v2"])
                & (backup_pool["sampling_stratum_area_v2"] == row["sampling_stratum_area_v2"])
                & (~backup_pool["station_id"].isin(backup_rows))
            ]
        if candidates.empty:
            candidates = backup_pool[
                (backup_pool["station_main_type_v2"] == row["station_main_type_v2"])
                & (~backup_pool["station_id"].isin(backup_rows))
            ]
        if not candidates.empty:
            candidates = candidates.sort_values(["type_signal_score_v2", "priority_score", "station_id"], ascending=[False, False, True])
            backup_rows.append(str(candidates.iloc[0]["station_id"]))
    if len(backup_rows) < 20:
        rest = backup_pool[~backup_pool["station_id"].isin(backup_rows)].sort_values(
            ["type_signal_score_v2", "priority_score", "station_id"], ascending=[False, False, True]
        )
        backup_rows.extend(rest["station_id"].head(20 - len(backup_rows)).astype(str).tolist())

    indexed = pool.set_index("station_id", drop=False)
    suggested_60 = indexed.loc[selected].reset_index(drop=True)
    suggested_80 = indexed.loc[suggested_80_ids].reset_index(drop=True)
    backup_20 = indexed.loc[backup_rows[:20]].reset_index(drop=True)

    for df, sample_name in [(suggested_60, "suggested_60_v2"), (suggested_80, "suggested_80_v2"), (backup_20, "backup_20_v2")]:
        df["sample_set_v2"] = sample_name
        df["sample_layer_v2"] = df["station_id"].map(layers).fillna("扩展")
        df["sample_reason_v2"] = [base_reason(row, str(row.get("sample_layer_v2", "扩展"))) for _, row in df.iterrows()]
    return suggested_60, suggested_80, backup_20, layers


def write_excel(path: Path, sheets: dict[str, pd.DataFrame]) -> None:
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, df in sheets.items():
            df.to_excel(writer, index=False, sheet_name=sheet_name)
            ws = writer.book[sheet_name]
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for column_cells in ws.columns:
                max_len = min(max(len(str(cell.value or "")) for cell in column_cells[:200]), 48)
                ws.column_dimensions[column_cells[0].column_letter].width = max(10, max_len + 2)


def line_coverage(sample: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for _, row in sample.iterrows():
        for line in split_lines(row["line_names"]):
            rows.append({"line_name": line, "station_id": row["station_id"]})
    return pd.DataFrame(rows).groupby("line_name").size().reset_index(name="sample_station_count").sort_values("line_name")


def progress_completion() -> tuple[int, int, int]:
    if not PROGRESS_PATH.exists():
        return 0, 0, 0
    progress = read_csv(PROGRESS_PATH)
    done = int(progress["status"].isin(DONE_STATUSES).sum())
    failed = int((~progress["status"].isin(DONE_STATUSES)).sum())
    return done, len(progress), failed


def write_report(frame: pd.DataFrame, s60: pd.DataFrame, s80: pd.DataFrame, b20: pd.DataFrame, warnings: list[str]) -> None:
    type_dist = frame["station_main_type_v2"].value_counts().rename_axis("station_main_type_v2").reset_index(name="station_count")
    s60_line = line_coverage(s60)
    s60_district = s60.groupby("district").size().reset_index(name="sample_count").sort_values("district")
    s60_area = s60.groupby("sampling_stratum_area_v2").size().reset_index(name="sample_count")
    s60_transfer = s60["sampling_stratum_transfer_v2"].value_counts().rename_axis("transfer_type").reset_index(name="sample_count")
    s60_type = s60["station_main_type_v2"].value_counts().rename_axis("station_main_type_v2").reset_index(name="sample_count")
    layer_counts = s60["sample_layer_v2"].map({"A": "重点风险站", "B": "类型代表站", "C": "普通对照站"}).value_counts()
    max_type_share = float(s60_type["sample_count"].max() / len(s60)) if len(s60_type) else 0
    concentration = max_type_share > 0.40
    done, total, failed = progress_completion()
    recommend = (
        len(s60) == 60
        and len(s80) == 80
        and len(b20) == 20
        and set(TYPE_NAMES).issubset(set(s60["station_main_type_v2"]))
        and s60["is_transfer"].astype(int).sum() <= 30
        and failed == 0
        and done == total
        and not concentration
    )

    def table(df: pd.DataFrame) -> list[str]:
        if df.empty:
            return ["无"]
        cols = list(df.columns)
        lines = [
            "| " + " | ".join(cols) + " |",
            "| " + " | ".join(["---"] * len(cols)) + " |",
        ]
        for _, row in df.iterrows():
            values = [str(row.get(col, "")).replace("\n", " ") for col in cols]
            lines.append("| " + " | ".join(values) + " |")
        return lines

    lines = [
        "# 省赛版站点类型与实地核验样本质量报告 v2",
        "",
        f"生成时间：{datetime.now().isoformat(timespec='seconds')}",
        "",
        "## 1. station_main_type_v2 分布",
        "",
        *table(type_dist),
        "",
        "## 2. suggested_60_v2 线路覆盖",
        "",
        *table(s60_line),
        "",
        "## 3. suggested_60_v2 区县覆盖",
        "",
        *table(s60_district),
        "",
        "## 4. suggested_60_v2 区位覆盖",
        "",
        *table(s60_area),
        "",
        "## 5. suggested_60_v2 换乘/非换乘比例",
        "",
        *table(s60_transfer),
        "",
        f"- 换乘站数量：{int(s60['is_transfer'].astype(int).sum())}",
        f"- 非换乘站数量：{int((1 - s60['is_transfer'].astype(int)).sum())}",
        "",
        "## 6. suggested_60_v2 类型覆盖",
        "",
        *table(s60_type),
        "",
        "## 7. A/B/C 三层样本数量",
        "",
        *table(layer_counts.rename_axis("sample_layer").reset_index(name="sample_count")),
        "",
        "## 8. 集中度检查",
        "",
        f"- suggested_60_v2 最大类型占比：{max_type_share:.2%}",
        f"- 是否存在某类样本过度集中：{'是' if concentration else '否'}",
        f"- station_main_type_v2 全量分布 warning：{'；'.join(warnings) if warnings else '无'}",
        "",
        "## 9. POI 任务状态",
        "",
        f"- 已完成任务数：{done}",
        f"- 应完成任务数：{total}",
        f"- 失败请求数：{failed}",
        "",
        f"## 10. 是否建议进入省赛方案正文：{'是' if recommend else '否'}",
    ]
    REPORT_V2_PATH.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    frame = read_csv(FRAME_PATH)
    poi = read_csv(POI_PATH)
    if len(frame) != 259 or frame["station_id"].nunique() != 259:
        raise RuntimeError("sampling_frame 必须是 259 个唯一站点。")
    if len(poi) != 32597 or poi["station_id"].nunique() != 259:
        raise RuntimeError("POI 数据必须为当前 32597 行并覆盖 259 个站点。")

    typed, warnings, thresholds = add_v2_types(frame)
    suggested_60, suggested_80, backup_20, _layers = build_samples(typed)

    summary_sheets = {
        "type_distribution_v2": typed["station_main_type_v2"].value_counts().rename_axis("station_main_type_v2").reset_index(name="station_count"),
        "type_by_area_v2": typed.groupby(["station_main_type_v2", "sampling_stratum_area_v2"]).size().reset_index(name="station_count"),
        "type_by_district_v2": typed.groupby(["station_main_type_v2", "district"]).size().reset_index(name="station_count"),
        "thresholds": thresholds,
        "warnings": pd.DataFrame({"warning": warnings or ["无"]}),
    }
    write_excel(TYPE_SUMMARY_V2_PATH, summary_sheets)
    write_excel(
        SUGGESTED_V2_PATH,
        {
            "suggested_60_v2": suggested_60,
            "suggested_80_v2": suggested_80,
            "backup_20_v2": backup_20,
        },
    )
    write_report(typed, suggested_60, suggested_80, backup_20, warnings)

    print(
        {
            "type_distribution": typed["station_main_type_v2"].value_counts().to_dict(),
            "suggested_60_rows": len(suggested_60),
            "suggested_80_rows": len(suggested_80),
            "backup_20_rows": len(backup_20),
            "suggested_60_transfer": int(suggested_60["is_transfer"].astype(int).sum()),
            "suggested_60_nontransfer": int((1 - suggested_60["is_transfer"].astype(int)).sum()),
            "sample_layers": suggested_60["sample_layer_v2"].value_counts().to_dict(),
            "warnings": warnings,
        }
    )


if __name__ == "__main__":
    main()
