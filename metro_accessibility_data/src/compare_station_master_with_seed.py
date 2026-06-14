from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from utils import INTERIM_DIR, OUTPUT_DIR, PROJECT_ROOT


SEED_PATH = PROJECT_ROOT / "data" / "raw" / "manual" / "metro_station_master_seed.csv"
MASTER_PATH = INTERIM_DIR / "metro_stations_clean.csv"
OUTPUT_PATH = OUTPUT_DIR / "station_master_seed_compare.xlsx"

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
    return str(value).strip()


def canonical_station_name(name: Any) -> str:
    value = text_value(name)
    value = re.sub(r"\(.*?\)|（.*?）", "", value).strip()
    return NAME_FIXES.get(value, value)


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


def line_set(value: Any) -> set[str]:
    return {part.strip() for part in re.split(r"[;；,，、/]+", text_value(value)) if part.strip()}


def line_join(lines: set[str]) -> str:
    return ";".join(sorted(lines, key=line_sort_key))


def is_operational_row(row: pd.Series) -> bool:
    flag = text_value(row.get("is_operational", ""))
    status = text_value(row.get("operation_status", ""))
    return flag in {"1", "1.0", "True", "true", "是"} and status == "运营中"


def load_seed_grouped() -> pd.DataFrame:
    if not SEED_PATH.exists():
        return pd.DataFrame()
    seed = pd.read_csv(SEED_PATH, dtype=str).fillna("")
    if "station_name_official" not in seed.columns or "line_name" not in seed.columns:
        return pd.DataFrame()
    seed = seed[seed.apply(is_operational_row, axis=1)].copy()
    seed["station_name_official"] = seed["station_name_official"].apply(canonical_station_name)
    seed["station_name_norm"] = seed["station_name_official"].apply(station_norm)
    seed = seed[seed["station_name_norm"] != ""].copy()
    if seed.empty:
        return seed
    grouped = (
        seed.groupby("station_name_norm", as_index=False)
        .agg(
            station_name_official=("station_name_official", "first"),
            seed_line_names=("line_name", lambda s: line_join({line for value in s for line in line_set(value)})),
            seed_station_line_rows=("line_name", "size"),
        )
        .sort_values("station_name_norm")
        .reset_index(drop=True)
    )
    return grouped


def load_master() -> pd.DataFrame:
    if not MASTER_PATH.exists():
        return pd.DataFrame()
    master = pd.read_csv(MASTER_PATH, dtype=str).fillna("")
    if "station_name_norm" not in master.columns:
        master["station_name_norm"] = master["station_name"].apply(station_norm)
    master["station_name_norm"] = master.apply(
        lambda row: station_norm(row.get("station_name", "")) if not text_value(row.get("station_name_norm", "")) else text_value(row.get("station_name_norm", "")),
        axis=1,
    )
    if "line_names" not in master.columns:
        master["line_names"] = ""
    return master


def compare() -> dict[str, int]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    seed = load_seed_grouped()
    master = load_master()

    if seed.empty:
        status = pd.DataFrame([{"status": "no_usable_seed", "detail": "未发现可用 seed。"}])
        with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl") as writer:
            status.to_excel(writer, index=False, sheet_name="status")
            pd.DataFrame().to_excel(writer, index=False, sheet_name="missing_from_current")
            master.to_excel(writer, index=False, sheet_name="extra_in_current")
            pd.DataFrame().to_excel(writer, index=False, sheet_name="line_mismatch")
            pd.DataFrame().to_excel(writer, index=False, sheet_name="matched")
        return {"seed_rows": 0, "missing": 0, "extra": len(master), "line_mismatch": 0, "matched": 0}

    current_norms = set(master["station_name_norm"])
    seed_norms = set(seed["station_name_norm"])
    missing = seed[~seed["station_name_norm"].isin(current_norms)].copy()
    extra = master[~master["station_name_norm"].isin(seed_norms)].copy()

    joined = seed.merge(master, on="station_name_norm", how="inner", suffixes=("_seed", "_current"))
    mismatch_rows: list[dict[str, Any]] = []
    matched_rows: list[dict[str, Any]] = []
    for _, row in joined.iterrows():
        seed_lines = line_set(row.get("seed_line_names", ""))
        current_lines = line_set(row.get("line_names", ""))
        record = row.to_dict()
        record["seed_line_set"] = line_join(seed_lines)
        record["current_line_set"] = line_join(current_lines)
        if seed_lines != current_lines:
            mismatch_rows.append(record)
        else:
            matched_rows.append(record)

    line_mismatch = pd.DataFrame(mismatch_rows)
    matched = pd.DataFrame(matched_rows)
    status = pd.DataFrame(
        [
            {
                "status": "ok",
                "seed_unique_stations": len(seed),
                "current_rows": len(master),
                "missing_from_current": len(missing),
                "extra_in_current": len(extra),
                "line_mismatch": len(line_mismatch),
                "matched": len(matched),
            }
        ]
    )

    with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl") as writer:
        status.to_excel(writer, index=False, sheet_name="status")
        missing.to_excel(writer, index=False, sheet_name="missing_from_current")
        extra.to_excel(writer, index=False, sheet_name="extra_in_current")
        line_mismatch.to_excel(writer, index=False, sheet_name="line_mismatch")
        matched.to_excel(writer, index=False, sheet_name="matched")

    missing.to_csv(OUTPUT_DIR / "missing_from_current.csv", index=False, encoding="utf-8-sig")
    extra.to_csv(OUTPUT_DIR / "extra_in_current.csv", index=False, encoding="utf-8-sig")
    line_mismatch.to_csv(OUTPUT_DIR / "line_mismatch.csv", index=False, encoding="utf-8-sig")

    return {
        "seed_rows": len(seed),
        "missing": len(missing),
        "extra": len(extra),
        "line_mismatch": len(line_mismatch),
        "matched": len(matched),
    }


if __name__ == "__main__":
    print(compare())
