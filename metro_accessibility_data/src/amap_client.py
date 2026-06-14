from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from utils import RAW_AMAP_DIR, date_tag, read_json, save_json, sleep_seconds, slugify


class AmapClient:
    def __init__(self, key: str, logger: logging.Logger, sleep: float = 0.18, refresh: bool = False):
        self.key = key
        self.logger = logger
        self.sleep = sleep
        self.refresh = refresh

    def _request(self, url: str, params: dict[str, Any], raw_path: Path) -> dict[str, Any]:
        if raw_path.exists() and not self.refresh:
            return read_json(raw_path)
        params = {k: v for k, v in params.items() if v not in (None, "")}
        params["key"] = self.key
        full_url = f"{url}?{urllib.parse.urlencode(params)}"
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                with urllib.request.urlopen(full_url, timeout=25) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                data["_request_url_without_key"] = f"{url}?{urllib.parse.urlencode({k: v for k, v in params.items() if k != 'key'})}"
                save_json(raw_path, data)
                sleep_seconds(self.sleep)
                return data
            except Exception as exc:
                last_error = exc
                self.logger.warning("高德请求失败，第 %s 次：%s", attempt, exc)
                sleep_seconds(self.sleep * attempt + 0.5)
        failure = {"status": "0", "info": str(last_error), "pois": [], "count": "0"}
        save_json(raw_path, failure)
        return failure

    def place_text(self, query: str, city: str, page: int, offset: int = 25) -> tuple[dict[str, Any], Path]:
        path = RAW_AMAP_DIR / f"metro_station_search_{slugify(query)}_{page}_{date_tag()}.json"
        data = self._request(
            "https://restapi.amap.com/v3/place/text",
            {
                "keywords": query,
                "city": city,
                "citylimit": "true",
                "children": "1",
                "offset": offset,
                "page": page,
                "extensions": "all",
            },
            path,
        )
        return data, path

    def place_around(
        self,
        station_id: str,
        station_name: str,
        longitude: float,
        latitude: float,
        keyword: str,
        radius: int,
        page: int,
        offset: int = 25,
    ) -> tuple[dict[str, Any], Path]:
        path = RAW_AMAP_DIR / (
            f"poi_around_{station_id}_{slugify(keyword)}_{radius}_{page}_{date_tag()}.json"
        )
        data = self._request(
            "https://restapi.amap.com/v3/place/around",
            {
                "location": f"{longitude},{latitude}",
                "keywords": keyword,
                "radius": radius,
                "sortrule": "distance",
                "offset": offset,
                "page": page,
                "extensions": "all",
            },
            path,
        )
        data["_station_name"] = station_name
        return data, path

