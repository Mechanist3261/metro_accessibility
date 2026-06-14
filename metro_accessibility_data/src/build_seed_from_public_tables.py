from __future__ import annotations

import io
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import pandas as pd

from clean_station_master import normalize_station_name, text_value
from utils import PROJECT_ROOT


LINE_URLS = {
    "1号线": "https://zh.wikipedia.org/wiki/杭州地铁1号线",
    "2号线": "https://zh.wikipedia.org/wiki/杭州地铁2号线",
    "3号线": "https://zh.wikipedia.org/wiki/杭州地铁3号线",
    "4号线": "https://zh.wikipedia.org/wiki/杭州地铁4号线",
    "5号线": "https://zh.wikipedia.org/wiki/杭州地铁5号线",
    "6号线": "https://zh.wikipedia.org/wiki/杭州地铁6号线",
    "7号线": "https://zh.wikipedia.org/wiki/杭州地铁7号线",
    "8号线": "https://zh.wikipedia.org/wiki/杭州地铁8号线",
    "9号线": "https://zh.wikipedia.org/wiki/杭州地铁9号线",
    "10号线": "https://zh.wikipedia.org/wiki/杭州地铁10号线",
    "16号线": "https://zh.wikipedia.org/wiki/杭州地铁16号线",
    "19号线": "https://zh.wikipedia.org/wiki/杭州地铁19号线",
}
OPERATIONAL_LINES_URL = "https://zh.wikipedia.org/wiki/杭州地铁5号线"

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

EXCLUDE_STATUS_PATTERN = re.compile(r"未开通|预计|规划|在建")
KNOWN_NOT_OPERATIONAL = {
    "3号线": {"汤家村", "创明路"},
}


def fetch_tables(url: str) -> list[pd.DataFrame]:
    encoded_url = urllib.parse.quote(url, safe=":/")
    req = urllib.request.Request(encoded_url, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", errors="ignore")
    html = html.replace('data-sort-value=""', "")
    html = re.sub(r'rowspan="(\d+)data-sort-value=&quot;&quot;"', r'rowspan="\1"', html)
    html = re.sub(r'rowspan="(\d+)data-sort-value=""', r'rowspan="\1" data-sort-value=""', html)
    return pd.read_html(io.StringIO(html))


def clean_station_name(value: Any) -> str:
    text = text_value(value)
    text = re.sub(r"\[[^\]]+\]", "", text)
    text = re.sub(r"\s+", "", text)
    text = text.replace("（暂未开通）", "").replace("(暂未开通)", "")
    return normalize_station_name(text)


def find_station_tables(tables: list[pd.DataFrame]) -> list[pd.DataFrame]:
    found = []
    for table in tables:
        cols = [text_value(c) for c in table.columns]
        if "站名" in cols and "启用日期" in cols:
            found.append(table.copy())
    return found


def find_operational_lines_table(tables: list[pd.DataFrame]) -> pd.DataFrame:
    for table in tables:
        cols = [text_value(c) for c in table.columns]
        if cols == ["运营线路", "运营线路.1"] and len(table) >= 10:
            return table.copy()
    raise RuntimeError("未找到公开页面中的运营线路总表")


def split_station_list(value: Any) -> list[str]:
    text = text_value(value)
    text = text.replace("—", "–").replace("－", "–").replace("-", "–")
    parts = re.split(r"\s*[–>]\s*|\s+", text)
    stations: list[str] = []
    for part in parts:
        station = clean_station_name(part)
        if station and station not in {"nan", "N/A", "—", "-"}:
            stations.append(station)
    return stations


def build_seed_from_operational_table() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    tables = fetch_tables(OPERATIONAL_LINES_URL)
    operational = find_operational_lines_table(tables)
    rows: list[dict[str, Any]] = []
    rejects: list[dict[str, Any]] = []
    for _, row in operational.iterrows():
        line_name = text_value(row.get("运营线路", ""))
        stations_text = text_value(row.get("运营线路.1", ""))
        if not line_name.endswith("号线"):
            continue
        for station in split_station_list(stations_text):
            if EXCLUDE_STATUS_PATTERN.search(station) or station in KNOWN_NOT_OPERATIONAL.get(line_name, set()):
                rejects.append(
                    {
                        "line_name": line_name,
                        "station_name": station,
                        "reason": "未开通/预计/规划/在建或线路车站表明确标注未开通",
                        "source_url": OPERATIONAL_LINES_URL,
                    }
                )
                continue
            rows.append(
                {
                    "station_name_official": station,
                    "line_name": line_name,
                    "is_operational": 1,
                    "operation_status": "运营中",
                    "source": "reliable_public_operational_lines_table",
                    "source_url_or_note": f"{OPERATIONAL_LINES_URL}; 杭州地铁车站模板-运营线路总表",
                    "need_manual_check": 1,
                    "manual_check_note": "来自可靠公开运营线路总表，仍需人工对照杭州地铁官方线网图/官网确认",
                }
            )
    deduped: list[dict[str, Any]] = []
    seen = set()
    for row in rows:
        key = (row["station_name_official"], row["line_name"])
        if key not in seen:
            seen.add(key)
            deduped.append(row)
    return deduped, rejects


def extract_line_rows(line_name: str, url: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    rejects: list[dict[str, Any]] = []
    tables = fetch_tables(url)
    station_tables = find_station_tables(tables)
    for table_index, table in enumerate(station_tables):
        for _, row in table.iterrows():
            station_name = clean_station_name(row.get("站名", ""))
            started = text_value(row.get("启用日期", ""))
            row_text = " ".join(text_value(x) for x in row.to_list())
            if not station_name or station_name in {"nan", "—", "-", "N/A"}:
                continue
            if EXCLUDE_STATUS_PATTERN.search(row_text):
                rejects.append(
                    {
                        "line_name": line_name,
                        "station_name": station_name,
                        "reason": "启用日期或行内容显示未开通/预计/规划/在建",
                        "source_url": url,
                    }
                )
                continue
            rows.append(
                {
                    "station_name_official": station_name,
                    "line_name": line_name,
                    "is_operational": 1,
                    "operation_status": "运营中",
                    "source": "reliable_public_station_table",
                    "source_url_or_note": f"{url} table_index={table_index}; 启用日期={started}",
                    "need_manual_check": 1,
                    "manual_check_note": "来自可靠公开站点表，仍需人工对照杭州地铁官方线网图/官网确认",
                }
            )
    deduped = []
    seen = set()
    for row in rows:
        key = (row["station_name_official"], row["line_name"])
        if key not in seen:
            seen.add(key)
            deduped.append(row)
    return deduped, rejects


def build_seed() -> dict[str, int]:
    all_rows, all_rejects = build_seed_from_operational_table()
    counts = pd.DataFrame(all_rows).groupby("line_name").size().reset_index(name="station_line_rows")
    for _, row in counts.iterrows():
        print(f"{row['line_name']}: kept={int(row['station_line_rows'])}")

    manual_dir = PROJECT_ROOT / "data" / "raw" / "manual"
    manual_dir.mkdir(parents=True, exist_ok=True)
    seed_path = manual_dir / "metro_station_master_seed.csv"
    seed_df = pd.DataFrame(all_rows, columns=SEED_COLUMNS)
    seed_df = seed_df.sort_values(["line_name", "station_name_official"])
    seed_df.to_csv(seed_path, index=False, encoding="utf-8-sig")

    draft_path = manual_dir / "metro_station_master_seed_draft.csv"
    seed_df.to_csv(draft_path, index=False, encoding="utf-8-sig")
    pd.DataFrame(all_rejects).to_csv(manual_dir / "metro_station_master_public_table_rejected.csv", index=False, encoding="utf-8-sig")
    return {
        "seed_rows": len(seed_df),
        "unique_stations": seed_df["station_name_official"].nunique(),
        "rejected_rows": len(all_rejects),
    }


if __name__ == "__main__":
    print(build_seed())
