from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from clean_station_master import normalize_station_name, text_value
from utils import INTERIM_DIR, OUTPUT_DIR, PROJECT_ROOT


CHECK_COLUMNS = [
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
    "need_manual_check",
    "manual_check_note",
    "manual_keep",
    "manual_correct_name",
    "manual_correct_lines",
    "manual_note",
]

SEED_COLUMNS = [
    "station_name_official",
    "line_name",
    "is_operational",
    "operation_status",
    "source",
    "source_url_or_note",
    "need_manual_check",
    "manual_check_note",
]


def split_lines(value: Any) -> list[str]:
    return [x.strip() for x in text_value(value).split(";") if x.strip()]


def line_summary(master: pd.DataFrame) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for _, row in master.iterrows():
        lines = split_lines(row.get("line_names", ""))
        if not lines:
            rows.append({"line_name": "线路缺失", "station_count": 1})
        for line in lines:
            rows.append({"line_name": line, "station_count": 1})
    if not rows:
        return pd.DataFrame(columns=["line_name", "station_count"])
    return (
        pd.DataFrame(rows)
        .groupby("line_name", as_index=False)["station_count"]
        .sum()
        .sort_values("line_name")
    )


def district_summary(master: pd.DataFrame) -> pd.DataFrame:
    if master.empty:
        return pd.DataFrame(columns=["district", "station_count"])
    return (
        master.groupby("district", dropna=False)
        .size()
        .reset_index(name="station_count")
        .sort_values("station_count", ascending=False)
    )


def possible_missing_warning(master: pd.DataFrame, rejected: pd.DataFrame) -> pd.DataFrame:
    warnings: list[dict[str, Any]] = []
    line_counts = line_summary(master)
    if len(master) < 260:
        warnings.append(
            {
                "warning_type": "station_total_low",
                "item": "当前主表总数",
                "detail": f"当前仅 {len(master)} 行，低于 tip3 中期望的杭州已运营站点量级，建议人工补充官方/人工 seed。",
                "action": "人工核对官方线网图或运营站点清单",
            }
        )
    if not line_counts.empty:
        for _, row in line_counts.iterrows():
            count = int(row["station_count"])
            if row["line_name"] != "线路缺失" and count < 5:
                warnings.append(
                    {
                        "warning_type": "line_count_low",
                        "item": row["line_name"],
                        "detail": f"当前仅保留 {count} 个站点，可能存在漏收或线路识别不足。",
                        "action": "对照官方/人工站点清单核对该线路",
                    }
                )
    station_like_rejected = rejected[
        rejected.get("station_name_raw", pd.Series(dtype=str)).fillna("").astype(str).str.contains("地铁站", regex=False)
    ].copy()
    if len(station_like_rejected):
        for _, row in station_like_rejected.head(80).iterrows():
            warnings.append(
                {
                    "warning_type": "rejected_station_like",
                    "item": text_value(row.get("station_name_raw", row.get("station_name", ""))),
                    "detail": f"剔除原因：{text_value(row.get('reject_reason', ''))}",
                    "action": "人工判断是否误删真实运营站点",
                }
            )
    if not warnings:
        warnings.append(
            {
                "warning_type": "none",
                "item": "",
                "detail": "未发现明显缺失线索，但仍需以官方/人工 seed 为准。",
                "action": "人工确认后再进入 POI 阶段",
            }
        )
    return pd.DataFrame(warnings)


def create_seed_template() -> Path:
    template_path = PROJECT_ROOT / "data" / "raw" / "manual" / "metro_station_master_seed_template.csv"
    template_path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(columns=SEED_COLUMNS).to_csv(template_path, index=False, encoding="utf-8-sig")
    return template_path


def create_manual_check_workbook() -> dict[str, int]:
    master = pd.read_csv(INTERIM_DIR / "metro_stations_clean.csv")
    rejected_path = INTERIM_DIR / "rejected_station_candidates.csv"
    rejected = pd.read_csv(rejected_path) if rejected_path.exists() else pd.DataFrame()

    current = master.reindex(columns=[c for c in CHECK_COLUMNS if not c.startswith("manual_")]).copy()
    current["manual_keep"] = ""
    current["manual_correct_name"] = ""
    current["manual_correct_lines"] = ""
    current["manual_note"] = ""
    current = current.reindex(columns=CHECK_COLUMNS)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / "station_master_manual_check.xlsx"
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        current.to_excel(writer, index=False, sheet_name="current_master_230")
        rejected.to_excel(writer, index=False, sheet_name="rejected_438")
        line_summary(master).to_excel(writer, index=False, sheet_name="line_summary")
        district_summary(master).to_excel(writer, index=False, sheet_name="district_summary")
        possible_missing_warning(master, rejected).to_excel(writer, index=False, sheet_name="possible_missing_warning")
    create_seed_template()
    return {"master_rows": len(master), "rejected_rows": len(rejected)}


if __name__ == "__main__":
    print(create_manual_check_workbook())

