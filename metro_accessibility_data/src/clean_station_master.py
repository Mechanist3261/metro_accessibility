from __future__ import annotations

import re
from typing import Any

import pandas as pd


REJECT_TERMS = [
    "出入口",
    "入口",
    "地铁入口",
    "项目",
    "经理部",
    "施工",
    "工程",
    "标段",
    "工区",
    "车辆段",
    "停车场",
    "商业空间",
    "商铺",
    "酒店",
    "餐饮",
    "蜜雪冰城",
    "鸡公煲",
    "办公室",
    "征收",
    "物业",
    "公司",
    "集团",
    "在建",
    "规划",
    "暂未开通",
]

PORT_PATTERN = re.compile(r"(^|地铁站|站)?[A-Z]\d*口|[A-Z]\d*出入口|[A-Z]\d*入口|地铁[A-Z]\d*出入口")
PROTECTED_TRAILING_STATION = {"火车东站", "火车西站", "城站"}


def text_value(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, list):
        return ";".join(text_value(item) for item in value if text_value(item))
    return str(value).strip()


def normalize_station_name(name: Any) -> str:
    value = text_value(name)
    value = re.sub(r"\(.*?\)|（.*?）", "", value)
    value = re.sub(r"(地铁站)?[A-Z]\d*口.*$", "", value)
    value = re.sub(r"(地铁站)?[A-Z]\d*出入口.*$", "", value)
    value = re.sub(r"地铁入口.*$", "", value)
    value = value.replace("地铁站", "")
    if value.endswith("站") and value not in PROTECTED_TRAILING_STATION:
        value = value[:-1]
    value = re.sub(r"[\s\-_—、,，;；:：]+", "", value)
    return value.strip()


def reject_reason(row: pd.Series, seed_mode: bool = False) -> str:
    fields = [
        text_value(row.get("station_name_raw", "")),
        text_value(row.get("station_name", "")),
        text_value(row.get("station_name_official", "")),
        text_value(row.get("address", "")),
        text_value(row.get("poi_type", "")),
        text_value(row.get("operation_status", "")),
    ]
    combined = " ".join(fields)
    if seed_mode:
        if str(row.get("is_operational", "1")) not in {"1", "1.0", "True", "true"}:
            return "非运营站点"
        if text_value(row.get("operation_status", "")) not in {"运营中", ""}:
            return "operation_status非运营中"
    else:
        raw_name = text_value(row.get("station_name_raw", ""))
        if "(地铁站)" not in raw_name and "（地铁站）" not in raw_name:
            return "非标准地铁站POI候选"
    for term in REJECT_TERMS:
        if term in combined:
            return f"命中排除词：{term}"
    if PORT_PATTERN.search(combined):
        return "命中出入口编号规则"
    return ""


def build_clean_master(candidates: pd.DataFrame, seed_mode: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    accepted_rows: list[dict[str, Any]] = []
    rejected_rows: list[dict[str, Any]] = []

    for _, row in candidates.iterrows():
        reason = reject_reason(row, seed_mode=seed_mode)
        official_name = text_value(row.get("station_name_official", row.get("station_name", "")))
        if not official_name:
            official_name = text_value(row.get("station_name", ""))
        station_name_norm = normalize_station_name(official_name or row.get("station_name_raw", ""))
        if not station_name_norm:
            reason = reason or "站名规范化为空"

        base = row.to_dict()
        base["station_name_norm"] = station_name_norm
        if reason:
            base["reject_reason"] = reason
            rejected_rows.append(base)
            continue
        accepted_rows.append(base)

    accepted = pd.DataFrame(accepted_rows)
    rejected = pd.DataFrame(rejected_rows)
    if accepted.empty:
        return accepted, rejected

    accepted["_rank"] = accepted.apply(_candidate_rank, axis=1)
    accepted = accepted.sort_values(["station_name_norm", "_rank"])
    dup_mask = accepted.duplicated(subset=["station_name_norm"], keep="first")
    duplicate_rejects = accepted[dup_mask].copy()
    if not duplicate_rejects.empty:
        duplicate_rejects["reject_reason"] = "station_name_norm重复，保留更优候选"
        rejected = pd.concat([rejected, duplicate_rejects], ignore_index=True, sort=False)
    accepted = accepted[~dup_mask].copy()
    accepted = accepted.drop(columns=["_rank"], errors="ignore")
    return accepted, rejected


def _candidate_rank(row: pd.Series) -> int:
    score = 100
    raw_name = text_value(row.get("station_name_raw", ""))
    address = text_value(row.get("address", ""))
    if "(地铁站)" in raw_name or "（地铁站）" in raw_name:
        score -= 30
    if "地铁站" in raw_name:
        score -= 5
    if "在建" in address:
        score += 50
    if text_value(row.get("longitude", "")) and text_value(row.get("latitude", "")):
        score -= 10
    return score

