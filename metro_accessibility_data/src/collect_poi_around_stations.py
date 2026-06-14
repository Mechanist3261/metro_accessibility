from __future__ import annotations

from typing import Any

import pandas as pd

from amap_client import AmapClient
from utils import INTERIM_DIR, haversine_m, md5_key, now_iso, safe_float, write_csv


POI_FIELDS = [
    "station_id",
    "station_name",
    "radius_m",
    "poi_category",
    "keyword",
    "poi_id",
    "poi_name",
    "poi_type",
    "poi_address",
    "poi_longitude",
    "poi_latitude",
    "distance_m",
    "district",
    "source",
    "raw_json_path",
    "collected_at",
    "distance_warning",
]


def parse_location(location: str) -> tuple[float | None, float | None]:
    parts = str(location or "").split(",")
    if len(parts) != 2:
        return None, None
    return safe_float(parts[0]), safe_float(parts[1])


def collect_poi_around_stations(
    client: AmapClient,
    stations: pd.DataFrame,
    keywords: dict[str, list[str]],
    radii: list[int],
    page_limit: int,
    logger,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    collected_at = now_iso()
    seen: set[tuple[str, int, str]] = set()

    for _, station in stations.iterrows():
        if pd.isna(station["longitude"]) or pd.isna(station["latitude"]):
            continue
        lon = float(station["longitude"])
        lat = float(station["latitude"])
        logger.info("采集周边 POI：%s", station["station_name"])
        for radius in radii:
            for category, terms in keywords.items():
                keyword = "|".join(terms)
                for page in range(1, page_limit + 1):
                    data, raw_path = client.place_around(
                        station_id=station["station_id"],
                        station_name=station["station_name"],
                        longitude=lon,
                        latitude=lat,
                        keyword=keyword,
                        radius=int(radius),
                        page=page,
                    )
                    pois = data.get("pois") or []
                    if not pois:
                        break
                    for poi in pois:
                        poi_lon, poi_lat = parse_location(poi.get("location", ""))
                        if poi_lon is None or poi_lat is None:
                            continue
                        distance = safe_float(poi.get("distance"))
                        if distance is None:
                            distance = round(haversine_m(lon, lat, poi_lon, poi_lat), 1)
                        poi_id = str(poi.get("id") or "")
                        dedupe_key = poi_id or md5_key(poi.get("name"), poi.get("address"), round(poi_lon, 5), round(poi_lat, 5))
                        station_key = (station["station_id"], int(radius), dedupe_key)
                        if station_key in seen:
                            continue
                        seen.add(station_key)
                        rows.append(
                            {
                                "station_id": station["station_id"],
                                "station_name": station["station_name"],
                                "radius_m": int(radius),
                                "poi_category": category,
                                "keyword": keyword,
                                "poi_id": poi_id or dedupe_key,
                                "poi_name": poi.get("name", ""),
                                "poi_type": poi.get("type", ""),
                                "poi_address": poi.get("address", ""),
                                "poi_longitude": poi_lon,
                                "poi_latitude": poi_lat,
                                "distance_m": round(float(distance), 1),
                                "district": poi.get("adname", ""),
                                "source": "amap_api",
                                "raw_json_path": str(raw_path.relative_to(INTERIM_DIR.parents[0])),
                                "collected_at": collected_at,
                                "distance_warning": 1 if float(distance) > int(radius) else 0,
                            }
                        )
                    if len(pois) < 25:
                        break

    df = pd.DataFrame(rows, columns=POI_FIELDS)
    write_csv(INTERIM_DIR / "station_poi_raw.csv", df.to_dict("records"), POI_FIELDS)
    write_csv(INTERIM_DIR / "station_poi_clean.csv", df.to_dict("records"), POI_FIELDS)
    logger.info("周边 POI 清单完成：%s 条", len(df))
    return df

