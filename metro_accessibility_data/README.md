# 杭州市地铁站适老化与无障碍出行连续性调查数据工程

本项目只负责数据准备，不直接撰写调研报告或方案正文。它使用高德地图 Web 服务 API 采集杭州市地铁站候选清单和站点周边 POI，生成后续抽样、实地核验和统计分析可用的抽样框。

## 1. 配置 AMAP_KEY

优先读取系统环境变量：

```powershell
$env:AMAP_KEY="你的高德Web服务Key"
```

如果没有环境变量，则读取项目根目录 `.env`：

```text
AMAP_KEY=你的高德Web服务Key
```

API Key 只放在环境变量或 `.env` 中，不写入源码。

## 2. 安装依赖

```powershell
pip install -r requirements.txt
```

当前代码的联网请求使用 Python 标准库实现；`pandas`、`numpy`、`openpyxl` 用于清洗和 Excel 输出。

## 3. 运行方式

```powershell
python src/main.py
```

运行后自动完成：

1. 检查 AMAP_KEY；
2. 建立目录；
3. 采集或读取地铁站点数据；
4. 采集或读取周边 POI；
5. 清洗、去重和质量标记；
6. 构建抽样框；
7. 生成 60、80 和备选样本建议；
8. 生成数据字典和日志。

如果 `data/interim/` 中已有清洗结果，默认直接读取已有文件，不重复请求 API。需要重新请求时，请在 `src/main.py` 的 `CONFIG["refresh"]` 改为 `True`。

## 4. 输出文件

- `data/output/hangzhou_metro_station_sampling_frame.xlsx`：核心抽样框 Excel。
- `data/output/hangzhou_metro_station_sampling_frame.csv`：核心抽样框 CSV。
- `data/output/station_type_summary.xlsx`：功能类型、区位、换乘属性汇总。
- `data/output/suggested_fieldwork_sample.xlsx`：建议 60 个、80 个和 20 个备选实地核验样本。
- `data/output/data_dictionary.xlsx`：字段含义、来源和规则说明。
- `logs/collect_data.log`：采集与处理日志。
- `data/raw/amap/`：每次高德 API 返回的原始 JSON。

## 5. 数据来源说明

站点、坐标、行政区和周边 POI 主要来自高德地图 API。每条记录保留 `source`、`source_detail`、`raw_json_path`、`collected_at` 等字段，便于追溯。若 API 无法稳定识别线路或信息疑似不完整，保留缺失并标记 `need_manual_check=1`，不人为补造。

## 6. 抽样框构建逻辑

抽样框以地铁站为单位，合并：

- 站点基础信息；
- 500 米、800 米周边 POI 统计；
- 最近关键设施距离；
- 功能标签；
- 线路、区位、换乘和功能分层字段；
- 实地核验优先级分数。

注意：POI 只能反映站外周边环境，不能替代现场对无障碍电梯、坡道、闸机、站厅通道、无障碍卫生间、标识清晰度等设施的核验。

## 7. 站点类型识别规则

代码中的标签规则包括：

- 医院周边型：500 米内有医院或社区卫生服务相关 POI。
- 养老服务周边型：800 米内有养老院、养老服务中心、老年食堂等 POI。
- 居住区型：500 米内居住生活 POI 数量大于等于 5。
- 商圈型：800 米内有商场、商业中心或购物中心。
- 交通枢纽型：800 米内公交接驳 POI 数量较多。
- 景区公园型：800 米内有公园、广场或景区。
- 普通通勤型：以上标签均不明显时使用。

一个站点可有多个标签；`main_station_type` 按医院、养老、枢纽、居住、商圈、景区、学校、普通通勤的优先级确定主类型。

## 8. priority_score 规则

基础分为 0，按下列规则加分：

- 换乘站：+2；
- 涉及 3 条及以上线路：+1；
- 500 米内有医院或社区卫生服务中心：+2；
- 800 米内有养老服务设施：+2；
- 500 米内公交接驳 POI 数量大于等于 5：+1；
- 500 米内居住生活 POI 数量大于等于 5：+1；
- 800 米内有商圈或景区公园类 POI：+1；
- 1 号线或 2 号线等早期开通线路：+1；
- 数据缺失但疑似重要，需人工核验：+1。

分数越高，越建议优先纳入实地核验；最终样本不会只按最高分选取，还会兼顾线路、区位、换乘属性和功能类型覆盖。

## 9. 数据缺失和人工核验

本项目严格不编造站点、POI、距离或设施数据。缺失数据保留为空值或 `NA`，并通过 `need_manual_check`、`manual_check_note` 说明原因。输出结果仅用于统计调查方案设计和实地核验准备，不作为官方地铁设施结论。

## 10. 站点主表重构说明

站点主表必须以“已运营地铁站点”为目标总体，不能直接用“杭州地铁站”“杭州地铁 1号线 站”等高德宽关键词结果替代官方站点清单。若无法自动获取官方完整站点清单，必须由用户或项目组人工补充：

`data/raw/manual/metro_station_master_seed.csv`

字段包括：

- `station_name_official`
- `line_name`
- `is_operational`
- `operation_status`
- `source`
- `source_url_or_note`
- `need_manual_check`
- `manual_check_note`

运行 `station_master_only` 时，只重建 `metro_stations_clean.csv`、`rejected_station_candidates.csv` 和站点主表质量报告，不爬取 POI。高德 API 只能用于坐标校验、行政区识别和后续 POI 搜索，不能作为站点清单的唯一来源。

## 11. 站点主表人工核验流程

在进入 POI 全量采集前，先使用：

```powershell
python src/station_master_manual_check.py
```

生成 `data/output/station_master_manual_check.xlsx`。该工作簿包含当前主表、剔除候选、线路汇总、区县汇总和可能缺失提示。项目组应在 `current_master_230` 中填写：

- `manual_keep`：1 表示保留，0 表示剔除；
- `manual_correct_name`：人工修正站名；
- `manual_correct_lines`：人工修正线路；
- `manual_note`：人工备注。

同时请根据杭州地铁官方线网图、运营方公开站点清单或其他可靠资料，补充 `data/raw/manual/metro_station_master_seed.csv`。如果没有可用的官方完整列表，项目只提供空模板 `data/raw/manual/metro_station_master_seed_template.csv`，不使用高德宽关键词结果冒充官方站点清单。

补充 seed 后，可运行：

```powershell
python src/compare_station_master_with_seed.py
```

生成 `data/output/station_master_seed_compare.xlsx`，检查 `missing_from_current`、`extra_in_current`、`line_mismatch` 和 `matched`。只有人工/官方 seed 与当前主表差异可解释，且质量报告不再提示严重问题后，才进入 POI 阶段。
