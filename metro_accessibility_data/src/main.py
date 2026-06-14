from __future__ import annotations

import sys
import os
from pathlib import Path

import pandas as pd

sys.path.append(str(Path(__file__).resolve().parent))

from amap_client import AmapClient
from build_sampling_frame import build_sampling_frame
from clean_data import validate_poi_data, validate_station_data
from collect_metro_stations import collect_metro_stations
from collect_poi_around_stations import collect_poi_around_stations
from data_dictionary import write_data_dictionary
from sampling_suggestion import write_suggestions
from utils import INTERIM_DIR, OUTPUT_DIR, ensure_dirs, get_amap_key, setup_logging


CONFIG = {
    "city": "杭州市",
    "refresh": os.environ.get("REFRESH", "false").lower() in {"1", "true", "yes"},
    "station_page_limit": 20,
    "poi_page_limit": 1,
    "api_sleep_seconds": 0.18,
    "radii_m": [500, 800],
    "station_queries": [
        "杭州地铁站",
        "杭州市 地铁站",
        "杭州地铁 1号线 站",
        "杭州地铁 2号线 站",
        "杭州地铁 3号线 站",
        "杭州地铁 4号线 站",
        "杭州地铁 5号线 站",
        "杭州地铁 6号线 站",
        "杭州地铁 7号线 站",
        "杭州地铁 8号线 站",
        "杭州地铁 9号线 站",
        "杭州地铁 10号线 站",
        "杭州地铁 16号线 站",
        "杭州地铁 19号线 站",
    ],
    "poi_keywords": {
        "医疗服务": ["医院", "综合医院", "社区卫生服务中心", "社区卫生服务站", "卫生院", "门诊部", "药店"],
        "养老服务": ["养老院", "养老服务中心", "居家养老服务照料中心", "老年食堂", "长者食堂", "助餐点", "老年活动中心", "社区养老", "护理院"],
        "公交接驳": ["公交站", "汽车站", "客运中心", "火车站", "机场大巴", "停车场", "公共自行车"],
        "居住生活": ["小区", "住宅区", "公寓", "人才公寓", "安置房", "农贸市场", "菜市场", "超市"],
        "公共服务": ["党群服务中心", "社区服务中心", "街道办事处", "便民服务中心", "政务服务中心", "派出所"],
        "儿童学校": ["幼儿园", "小学", "托育", "早教"],
        "休闲商业": ["公园", "广场", "景区", "商场", "商业中心", "购物中心"],
    },
}


def read_or_collect_stations(client: AmapClient, logger) -> pd.DataFrame:
    path = INTERIM_DIR / "metro_stations_clean.csv"
    if path.exists() and not CONFIG["refresh"]:
        logger.info("读取已有地铁站清单：%s", path)
        return pd.read_csv(path)
    return collect_metro_stations(
        client,
        city=CONFIG["city"],
        queries=CONFIG["station_queries"],
        page_limit=CONFIG["station_page_limit"],
        logger=logger,
    )


def read_or_collect_pois(client: AmapClient, stations: pd.DataFrame, logger) -> pd.DataFrame:
    path = INTERIM_DIR / "station_poi_clean.csv"
    if path.exists() and not CONFIG["refresh"]:
        logger.info("读取已有周边 POI 清单：%s", path)
        return pd.read_csv(path)
    return collect_poi_around_stations(
        client,
        stations=stations,
        keywords=CONFIG["poi_keywords"],
        radii=CONFIG["radii_m"],
        page_limit=CONFIG["poi_page_limit"],
        logger=logger,
    )


def write_type_summary(frame: pd.DataFrame) -> None:
    summary = (
        frame.groupby(["main_station_type", "sampling_stratum_area", "sampling_stratum_transfer"], dropna=False)
        .agg(station_count=("station_id", "count"), avg_priority_score=("priority_score", "mean"))
        .reset_index()
        .sort_values(["main_station_type", "sampling_stratum_area"])
    )
    with pd.ExcelWriter(OUTPUT_DIR / "station_type_summary.xlsx", engine="openpyxl") as writer:
        summary.to_excel(writer, index=False, sheet_name="type_summary")


def main() -> None:
    ensure_dirs()
    logger = setup_logging()
    logger.info("开始杭州市地铁站适老化与无障碍出行连续性调查数据准备")
    key = get_amap_key()
    client = AmapClient(key=key, logger=logger, sleep=CONFIG["api_sleep_seconds"], refresh=CONFIG["refresh"])
    stations = validate_station_data(read_or_collect_stations(client, logger))
    pois = validate_poi_data(read_or_collect_pois(client, stations, logger))
    frame = build_sampling_frame(stations, pois)
    write_type_summary(frame)
    write_suggestions(frame)
    write_data_dictionary()
    logger.info("完成。核心抽样框：%s", OUTPUT_DIR / "hangzhou_metro_station_sampling_frame.xlsx")


if __name__ == "__main__":
    main()
