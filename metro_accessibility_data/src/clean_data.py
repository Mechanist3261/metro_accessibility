from __future__ import annotations

import pandas as pd


def validate_station_data(stations: pd.DataFrame) -> pd.DataFrame:
    df = stations.copy()
    missing_geo = df["longitude"].isna() | df["latitude"].isna()
    df.loc[missing_geo, "need_manual_check"] = 1
    df.loc[missing_geo, "manual_check_note"] = (
        df.loc[missing_geo, "manual_check_note"].fillna("").astype(str) + ";经纬度缺失"
    ).str.strip(";")
    return df


def validate_poi_data(pois: pd.DataFrame) -> pd.DataFrame:
    df = pois.copy()
    if len(df):
        df = df.drop_duplicates(subset=["station_id", "radius_m", "poi_id"])
    return df

