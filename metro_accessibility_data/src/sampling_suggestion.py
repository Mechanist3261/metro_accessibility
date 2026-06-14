from __future__ import annotations

import pandas as pd

from utils import OUTPUT_DIR


def balanced_pick(df: pd.DataFrame, n: int, exclude: set[str] | None = None) -> pd.DataFrame:
    exclude = exclude or set()
    pool = df[~df["station_id"].isin(exclude)].copy()
    pool = pool.sort_values(["priority_score", "is_transfer"], ascending=[False, False])
    selected: list[pd.Series] = []
    keys = ["sampling_stratum_function", "sampling_stratum_area", "sampling_stratum_line"]
    for key in keys:
        for _, group in pool.groupby(key, dropna=False):
            if len(selected) >= n:
                break
            candidate = group[~group["station_id"].isin([s["station_id"] for s in selected])].head(1)
            if len(candidate):
                selected.append(candidate.iloc[0])
    remaining = pool[~pool["station_id"].isin([s["station_id"] for s in selected])].head(max(0, n - len(selected)))
    if len(remaining):
        selected.extend([row for _, row in remaining.iterrows()])
    out = pd.DataFrame(selected).head(n).copy()
    out["suggested_sample"] = 1
    out["sample_reason"] = out["sample_reason"].fillna("分层覆盖需要") + "；兼顾线路、区位、换乘和功能分层"
    return out


def create_suggestions(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    suggested_60 = balanced_pick(frame, 60)
    suggested_80 = balanced_pick(frame, 80)
    used_80 = set(suggested_80["station_id"])
    backup = balanced_pick(frame, 20, exclude=used_80)
    backup["backup_sample"] = 1
    backup["sample_reason"] = backup["sample_reason"].fillna("备选样本") + "；作为同类分层不足时的备选"
    return {"suggested_60": suggested_60, "suggested_80": suggested_80, "backup": backup}


def write_suggestions(frame: pd.DataFrame) -> None:
    sheets = create_suggestions(frame)
    with pd.ExcelWriter(OUTPUT_DIR / "suggested_fieldwork_sample.xlsx", engine="openpyxl") as writer:
        for name, data in sheets.items():
            data.to_excel(writer, index=False, sheet_name=name)

