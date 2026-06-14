from __future__ import annotations

import pandas as pd

from utils import OUTPUT_DIR


DICTIONARY_ROWS = [
    ("station_id", "地铁站唯一编号，如 HZMETRO_0001", "清洗生成", "抽样框主键"),
    ("station_name", "清洗后的站点名称", "高德 POI 名称清洗", "需与官方线网核验"),
    ("line_names", "所属线路，多个线路用英文分号分隔", "高德关键词和返回字段推断", "无法识别时留空并标记人工核对"),
    ("is_transfer", "是否换乘站，1 是，0 否", "line_names 计数", "需官方核验"),
    ("longitude", "经度", "高德 POI location", "不得为空"),
    ("latitude", "纬度", "高德 POI location", "不得为空"),
    ("district", "行政区", "高德 adname", "用于区位分层"),
    ("station_function_tags", "站点功能标签，可多选", "周边 POI 规则", "不代表现场无障碍结论"),
    ("main_station_type", "主功能类型", "按医院、养老、枢纽、居住等优先级确定", "用于功能分层"),
    ("priority_score", "适老化与无障碍实地核验优先级分数", "规则加总", "分数越高越建议优先核验"),
    ("hospital_count_500m", "500米内医疗服务 POI 数", "高德周边搜索", "去重后统计"),
    ("elderly_service_count_800m", "800米内养老服务 POI 数", "高德周边搜索", "去重后统计"),
    ("bus_stop_count_500m", "500米内公交接驳 POI 数", "高德周边搜索", "去重后统计"),
    ("residential_area_count_500m", "500米内居住生活 POI 数", "高德周边搜索", "去重后统计"),
    ("nearest_hospital_distance_m", "最近医院类设施距离", "高德 distance 或 haversine", "缺失为 NA"),
    ("sampling_stratum_line", "线路分层", "line_names 第一条线路", "线路缺失时为待核对"),
    ("sampling_stratum_area", "区位分层", "district 映射", "主城、滨江钱塘、萧山余杭临平等"),
    ("sampling_stratum_transfer", "换乘属性分层", "is_transfer", "换乘站/非换乘站"),
    ("sampling_stratum_function", "功能类型分层", "main_station_type", "用于平衡抽样"),
    ("suggested_sample", "是否建议进入实地核验样本", "抽样建议脚本", "1 是，0 否"),
    ("backup_sample", "是否备选样本", "抽样建议脚本", "1 是，0 否"),
    ("raw_json_path", "原始高德 JSON 相对路径", "采集脚本", "保证可追溯"),
    ("collected_at", "采集时间", "系统时间", "ISO 格式"),
    ("need_manual_check", "是否需要人工核验", "质量控制规则", "1 是，0 否"),
    ("manual_check_note", "人工核验原因", "质量控制规则", "不得编造缺失信息"),
]


def write_data_dictionary() -> None:
    df = pd.DataFrame(DICTIONARY_ROWS, columns=["field_name", "definition", "source_or_rule", "notes"])
    with pd.ExcelWriter(OUTPUT_DIR / "data_dictionary.xlsx", engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="data_dictionary")

