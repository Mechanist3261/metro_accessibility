## 2026-06-13 seed 重建正式站点主表记录

### 步骤 13：新增正式主表 POI 增量采集流水线
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 bundled Python 的 `-m py_compile metro_accessibility_data\src\collect_poi_incremental.py`，通过。
- 计划检查：执行 `collect_poi_incremental.py --plan-only`，确认正式站点数 259、应完成任务数 3626、进度表 `poi_progress.csv` 为 3626 行、已完成 0。
- 已完成：新增 `collect_poi_incremental.py`，支持增量写入 `station_poi_clean_incremental.csv`、断点续跑 `poi_progress.csv`、失败请求 `failed_requests.csv`、失败补采模式 `--retry-failed`，并在最终生成抽样框和质量报告。
- 失败原因：无；仅 `git diff` 因非仓库不可用。
- 下一步：先跑 1 个真实 POI 任务做最小联网复现。

### 步骤 14：POI 最小真实任务复现与报告依赖修复
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小复现：执行 `collect_poi_incremental.py --max-tasks 1`，成功完成 `HZMETRO_0001 丁桥 500m 医疗服务`，增量写入 6 条 POI，`poi_progress.csv` 标记完成 1 个任务。
- 失败原因：输出质量报告时 pandas `to_markdown()` 依赖缺失的 `tabulate` 包，流程在最终报告阶段失败；已采集数据和进度未丢失。
- 修复检查：改为脚本内置 Markdown 表格函数，重新编译通过；执行 `collect_poi_incremental.py --max-tasks 0` 只重建输出，成功生成当前阶段输出，`sampling_frame_rows=259`。
- 当前状态：`tasks_completed=1/3626`，`poi_rows=6`，失败任务 0。
- 下一步：按块继续全量采集，先运行 300 个任务，避免长时间中断后难以定位。

### 步骤 15：POI 第一块采集完成
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 `-m py_compile collect_poi_incremental.py`，通过。
- 块运行：执行 `collect_poi_incremental.py --max-tasks 300`，成功；脚本跳过已完成任务并新增完成 300 个任务。
- 已完成：累计 `tasks_completed=301/3626`，失败任务 0，`station_poi_clean.csv` 为 3011 条，已覆盖 22 个站，抽样框输出仍为 259 行。
- 类别核验：7 个 POI 类别均有数据，医疗服务 383、养老服务 100、公交接驳 558、居住生活 547、公共服务 397、儿童学校 174、休闲商业 852。
- 失败原因：无；仅 `git diff` 因非仓库不可用。
- 下一步：继续第二块采集。

### 步骤 16：POI 第二块采集完成
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 `-m py_compile collect_poi_incremental.py`，通过。
- 块运行：执行 `collect_poi_incremental.py --max-tasks 600`，成功新增完成 600 个任务。
- 已完成：累计 `tasks_completed=901/3626`，失败任务 0，`station_poi_clean.csv` 为 7713 条，已覆盖 65 个站，抽样框输出仍为 259 行。
- 半径核验：500m POI 2826 条，800m POI 4887 条。
- 失败原因：无；仅 `git diff` 因非仓库不可用。
- 下一步：继续第三块采集。

### 步骤 17：POI 第三块采集完成
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 `-m py_compile collect_poi_incremental.py`，通过。
- 块运行：执行 `collect_poi_incremental.py --max-tasks 900`，成功新增完成 900 个任务。
- 已完成：累计 `tasks_completed=1801/3626`，失败任务 0，`station_poi_clean.csv` 为 16362 条，已覆盖 129 个站，抽样框输出仍为 259 行。
- 类别核验：医疗服务 2775、养老服务 540、公交接驳 3084、居住生活 3157、公共服务 2120、儿童学校 851、休闲商业 3835。
- 失败原因：无；仅 `git diff` 因非仓库不可用。
- 下一步：继续第四块采集。

### 步骤 18：POI 第四块采集遇到高德日额度上限
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 `-m py_compile collect_poi_incremental.py`，通过。
- 块运行：执行 `collect_poi_incremental.py --max-tasks 900`，前段继续采集，随后高德返回 `USER_DAILY_QUERY_OVER_LIMIT`。
- 当前成果：累计 `tasks_completed=2245/3626`，`pending=925`，`failed=455`，`partial_failed=1`，`station_poi_clean.csv` 为 20519 条，抽样框输出仍为 259 行。
- 失败原因：高德返回 `USER_DAILY_QUERY_OVER_LIMIT`，属于当天 API 额度上限，不是普通 `CUQPS_HAS_EXCEEDED_THE_LIMIT` QPS 限流；继续请求只会扩大失败记录。
- 失败表修复：原 `failed_requests.csv` 混有 20260612 旧 5 列格式与本轮 11 列格式，已保留为 `failed_requests_legacy_mixed_20260613_220501.csv`，并重建本轮 11 列 `failed_requests.csv`，共 456 条，均为 `USER_DAILY_QUERY_OVER_LIMIT`。
- 代码修复：`collect_poi_incremental.py` 已改为遇到 `USER_DAILY_QUERY_OVER_LIMIT` 后停止当前批次，避免把后续任务继续刷成失败；支持后续使用 `--retry-failed` 补采失败任务。
- 质量报告：已不联网重建当前阶段输出，`poi_collection_quality_report.md` 显示完成率 61.91%，failed_requests 需要补采，暂不建议进入最终抽样框构建。
- 下一步：等待高德日额度恢复后，运行 `collect_poi_incremental.py --retry-failed` 先补采 456 个失败任务，再继续 pending 任务。

### 步骤 12：POI 采集前正式主表核验与旧脚本检查
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：读取 `data/interim/metro_stations_clean.csv`，确认正式主表 259 行、259 个唯一 `station_id`、缺失坐标 0、`need_manual_check=1` 为 0。
- 已完成：检查现有 `collect_poi_around_stations.py` 和 `build_sampling_frame.py`，发现历史脚本存在旧字段/乱码标签风险，不适合作为本轮正式 259 站采集主流程。
- 失败原因：无；仅 `git diff` 因非仓库不可用。
- 下一步：新增正式主表专用的增量 POI 采集与输出流水线。

### 步骤 9：新增“向阳路”坐标专项修复脚本
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 bundled Python 的 `-m py_compile metro_accessibility_data\src\fix_xiangyanglu_coordinate.py`，通过。
- 已完成：新增 `fix_xiangyanglu_coordinate.py`，只处理 `station_name=向阳路`；依次尝试 3 个高德 POI 精确关键词，失败后再调用高德地理编码地址。
- 失败原因：无；仅 `git diff` 因非仓库不可用。
- 下一步：运行专项修复脚本，更新 `metro_stations_clean.csv` 和质量报告。

### 步骤 10：第一次运行专项修复并修正写回类型
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小复现：执行 `fix_xiangyanglu_coordinate.py`，已访问高德专项关键词并命中可用结果，但写回 `need_manual_check` 时报错。
- 失败原因：`metro_stations_clean.csv` 读入后 `need_manual_check` 是字符串列，脚本写入整数 `0`，pandas 报 `Invalid value '0' for dtype 'str'`。
- 修复检查：已把写回值改为字符串 `"0"`，并重新执行 `-m py_compile fix_xiangyanglu_coordinate.py`，通过。
- 下一步：复用已缓存的专项高德 JSON，重新运行写回。

### 步骤 11：向阳路坐标修复完成
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小复现：重新执行 `fix_xiangyanglu_coordinate.py`，成功用关键词 `杭州市萧山区 南阳街道 向阳路 地铁站` 匹配并写回坐标。
- 已完成：`向阳路` 坐标写入 `longitude=120.442496`、`latitude=30.260143`、`district=萧山区`，`need_manual_check=0`。
- 质量检查：重新运行 `compare_station_master_with_seed.py`，结果 `missing=0`、`extra=0`、`line_mismatch=0`、`matched=259`。
- 构建检查：逐文件编译 `metro_accessibility_data/src/*.py` 共 16 个脚本，全部通过。
- 报告检查：修正质量报告中字符串型 `is_transfer` 的统计，重新生成 `station_master_quality_report.md` 和 `station_master_quality_report.xlsx`；缺失坐标数为 0，need_manual_check 数为 0，换乘站数为 43。
- 失败原因：无；`need_manual_coordinate.xlsx` 未生成，因为专项修复成功。
- 下一步：按用户要求停止，不继续 POI 采集。

### 步骤 1：替换主表重建逻辑
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 bundled Python 的 `-m py_compile metro_accessibility_data\src\build_station_master.py`，通过。
- 已完成：`build_station_master.py` 已改为只读取 `data/raw/manual/metro_station_master_seed.csv`，过滤 `is_operational=1` 且 `operation_status=运营中`，按站名聚合线路，并仅用高德文本检索补充坐标。
- 失败原因：普通 `python` 和 `py` 命令在当前 PowerShell 不可用，已切换到 Codex bundled Python。
- 下一步：重写 seed 对比脚本，避免沿用旧的高德主表和旧乱码规范化逻辑。

### 步骤 2：替换 seed 对比逻辑
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 bundled Python 的 `-m py_compile metro_accessibility_data\src\build_station_master.py metro_accessibility_data\src\compare_station_master_with_seed.py`，通过。
- 已完成：`compare_station_master_with_seed.py` 已改为按 seed 的运营中站点聚合后对比当前主表，并输出 `station_master_seed_compare.xlsx`、`missing_from_current.csv`、`extra_in_current.csv`、`line_mismatch.csv`。
- 失败原因：无；仅 `git diff` 因非仓库不可用。
- 下一步：离线验证 seed 聚合数量，再运行主表重建。

### 步骤 3：离线验证 seed 聚合
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 bundled Python 只读取 seed 并调用 `load_seed()`、`group_seed()`，通过。
- 已完成：确认 seed 运营中“站名—线路”记录数为 308，聚合后唯一站点数为 259。
- 失败原因：无；本步骤未联网。
- 下一步：运行主表重建，只用高德文本检索补充站点坐标，不做 POI 周边采集。

### 步骤 4：第一次主表重建与问题定位
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小复现：执行 `build_station_master.py`，完成 259 个站点处理，未运行 POI 周边采集。
- 已完成：输出了 `data/interim/metro_stations_clean.csv`、`station_master_quality_report.md`、`station_master_quality_report.xlsx`。
- 失败原因：高德文本检索第一页返回的是全市地铁站列表，许多目标站不在第一页，导致 237 个站点缺失坐标并被标记 `need_manual_check=1`。
- 下一步：改为优先扫描既有高德 JSON 缓存建立精确站点坐标索引，缓存没有时再检索。

### 步骤 5：增加缓存坐标索引
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 bundled Python 的 `-m py_compile metro_accessibility_data\src\build_station_master.py`，通过。
- 已完成：`build_station_master.py` 已增加本地 `data/raw/amap/*.json` 精确站点坐标索引，优先从缓存恢复坐标。
- 失败原因：无；仅 `git diff` 因非仓库不可用。
- 下一步：重新运行主表重建，尽量离线恢复坐标。

### 步骤 6：缓存优先重建主表
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小复现：执行 `build_station_master.py`，优先扫描 2711 个本地高德 JSON 缓存，生成正式主表。
- 已完成：缓存索引先恢复 234 个坐标，随后放宽精确同名站坐标规则后恢复到 258 个坐标；正式主表保持 259 行。
- 失败原因：第一次缓存规则过严，把含“在建”或“绍兴”的精确同名站坐标排除；已修正为只用 seed 写正式线路，坐标可来自精确同名高德站点。
- 下一步：重新运行 seed 对比和全脚本编译。

### 步骤 7：最终对比与编译检查
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 `compare_station_master_with_seed.py`，结果 `missing=0`、`extra=0`、`line_mismatch=0`、`matched=259`。
- 构建检查：执行 bundled Python 编译 `metro_accessibility_data/src/*.py` 共 15 个脚本，全部通过。
- 已完成：`城` 已规范为 `城站`，`火车东` 已规范为 `火车东站`；`芳泉`、`衙前` 未进入正式主表；`姑娘桥` 为 `5号线`；`杭州大会展中心` 为 `1号线`。
- 失败原因：`向阳路` 在现有高德缓存和文本检索第一页中没有精确地铁站对象，已保留站点并标记 `need_manual_check=1`。
- 下一步：停止，不继续 POI 全量采集。

### 步骤 8：最终文件核验
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：尝试执行 `python -m py_compile src/*.py` 的等价 bundled Python 命令；Windows 下 `src/*.py` 未展开，字面量版本失败，已用逐文件枚举方式完成 15 个脚本编译检查并通过。
- 已完成：确认 `metro_stations_clean.csv` 为 259 行、259 个唯一站名；`station_master_seed_compare.xlsx` 中 `missing_from_current=0`、`extra_in_current=0`、`line_mismatch=0`、`matched=259`。
- 输出文件：`data/interim/metro_stations_clean.csv`、`data/output/station_master_quality_report.md`、`data/output/station_master_quality_report.xlsx`、`data/output/station_master_seed_compare.xlsx` 均存在。
- 失败原因：无新的数据失败；仅 `git diff` 因非仓库不可用，通配符编译命令因 Windows 不展开而失败。
- 下一步：已按要求停止，不继续 POI 全量采集。

# STATUS

## 2026-06-12 当前小步骤记录

### 已完成

- 已根据 tips 创建 `metro_accessibility_data` 数据工程目录。
- 已创建 README、requirements、配置文件、采集脚本、清洗脚本、抽样框生成脚本、样本建议脚本和数据字典脚本。
- 已实际发起高德 API 网络请求，并缓存原始 JSON。
- 已生成站点候选清洗 CSV：`metro_accessibility_data/data/interim/metro_stations_clean.csv`，668 行。
- 已停止疑似残留采集进程，避免继续爬取。
- 已运行最小构建/测试命令：`python -m py_compile`，通过。

### 失败或未完成原因

- 第一次运行网络未开启，出现 `WinError 10013`。
- 第二次联网运行超过 900 秒工具超时。
- 已遇到 18 个高德 `CUQPS_HAS_EXCEEDED_THE_LIMIT` QPS 限流响应。
- 当前 POI 清洗表仍为 0 行，因为原流程在全部 POI 采集结束后才统一写入，超时中断导致未落清洗结果。
- 当前目录不是 git 仓库，`git diff --stat` 无法展示差异摘要，只能用新增文件清单替代。

### 最近执行的差异摘要动作

- 执行 `git diff --stat`。
- 结果：失败，提示 `Not a git repository`。
- 替代摘要：新增 `metro_accessibility_data/` 数据工程目录；新增根目录状态文件 `STATUS.md`、`crawl_status.md`。

### 下一步

- 先不继续爬取。
- 优先从已缓存的原始 JSON 离线恢复 POI 清洗表和抽样框 Excel。
- 改为增量落盘，避免再次长时间运行后丢失中间成果。
- 降低请求频率后，再由用户确认是否继续联网补采。

## 2026-06-12 离线恢复步骤记录

### 步骤 1：本地盘点

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小检查：执行 `python -m py_compile` 检查既有脚本，通过。
- 完成：确认项目内共有 2452 个缓存 JSON。
- 失败原因：无联网操作；仅 `git diff` 因目录非仓库失败。
- 下一步：新增离线恢复脚本。

### 步骤 2：新增离线恢复脚本

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小检查：执行 `python -m py_compile src/recover_from_cache.py`，通过。
- 完成：新增 `src/recover_from_cache.py`，用于扫描缓存 JSON、恢复 POI、输出 failed_requests.csv、recover_report.md，并生成抽样框 Excel。
- 失败原因：无。
- 下一步：运行离线恢复脚本，不发起网络请求。

### 步骤 3：第一次离线恢复尝试

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小复现：执行 `python src/recover_from_cache.py`，每 100 个 JSON 打印进度，处理到 2400 个后失败。
- 失败原因：高德部分 `address` 字段是 list，`pandas.drop_duplicates` 去重时报 `TypeError: unhashable type: 'list'`。
- 下一步：把 POI 名称、类型、地址、ID 等字段统一规范化为文本后重跑。

### 步骤 4：修复字段规范化

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小检查：执行 `python -m py_compile src/recover_from_cache.py`，通过。
- 完成：新增 `text_value()`，把 list/dict/None 等值安全转成文本。
- 失败原因：无。
- 下一步：重新运行离线恢复脚本。

### 步骤 5：第二次离线恢复尝试

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小复现：执行 `python src/recover_from_cache.py`，每 100 个 JSON 打印进度，处理到 2400 个后在抽样框生成阶段失败。
- 已完成：已写出 `station_poi_clean.csv` 和 `station_poi_clean_for_sampling.csv`；抽样用表本地核查为 18442 行。
- 失败原因：`build_sampling_frame.py` 对空分类子集做关键词筛选时，空 mask 未保持 bool 类型，导致空 DataFrame 丢列，随后 `sort_values("distance_m")` 报 `KeyError: 'distance_m'`。
- 下一步：修复空 mask 类型后重跑。

### 步骤 6：修复抽样框空子集筛选

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小检查：执行 `python -m py_compile src/recover_from_cache.py src/build_sampling_frame.py`，通过。
- 完成：`_match_keywords()` 现在显式返回 bool 类型 Series。
- 失败原因：无。
- 下一步：重新运行离线恢复脚本。

### 步骤 7：离线恢复成功

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小复现/构建：执行 `python src/recover_from_cache.py`，成功；每 100 个 JSON 打印一次进度。
- 完成：读取 2452 个 JSON；成功解析 2434 个；失败 18 个；恢复 POI 18442 行；生成抽样框 668 行。
- 输出：`data/interim/station_poi_clean.csv`、`data/interim/failed_requests.csv`、`recover_report.md`、`data/output/hangzhou_metro_station_sampling_frame.xlsx` 等。
- 失败原因：无；本步骤没有发起网络请求，也没有删除缓存。
- 下一步：如需提高质量，应离线过滤站点候选中的出入口/非站点项，或在用户确认后再低频补采限流失败请求。

### 步骤 8：最终核验

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小检查：执行 `python -m py_compile src/*.py` 的等价显式文件列表版本，通过。
- 数据核验：打印 `station_poi_clean.csv` 字段名、前 5 行和总行数，总行数为 18442。
- 文件核验：`failed_requests.csv` 为 18 行；`hangzhou_metro_station_sampling_frame.xlsx` 的 `sampling_frame` 为 668 行。
- 失败原因：无。
- 下一步：等待用户确认是否进行离线站点候选清理或抽样框字段精修。

## 2026-06-12 tip2 station_master_only 记录

### 步骤 1：读取新需求与备份旧结果

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小检查：确认备份目录中存在 `data/interim/metro_stations_clean.csv` 和 `data/output/hangzhou_metro_station_sampling_frame.xlsx`。
- 完成：已将 10 个旧结果文件复制到 `metro_accessibility_data/databackup_bad_run_20260612_1954`。
- 失败原因：`git diff` 不可用，原因是当前目录不是 git 仓库；备份步骤无失败。
- 下一步：新增站点主表清洗与质量报告脚本，只运行 `station_master_only`。

### 步骤 2：新增站点主表脚本与 README 说明

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小检查：执行 `python -m py_compile src/clean_station_master.py src/build_station_master.py`，通过。
- 完成：新增 `src/clean_station_master.py`、`src/build_station_master.py`，并在 README 增加“站点主表重构说明”。
- 失败原因：无；但当前没有人工/官方 `metro_station_master_seed.csv` 数据，后续结果将标记为需人工核验。
- 下一步：运行 `station_master_only`，不爬取 POI。

### 步骤 3：运行 station_master_only

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小复现/构建：执行 `python src/build_station_master.py`，成功。
- 完成：生成 `data/interim/metro_stations_clean.csv` 230 行、`data/interim/rejected_station_candidates.csv` 438 行、`data/output/station_master_quality_report.xlsx` 和 `data/output/station_master_quality_report.md`。
- 质量检查：执行完整脚本编译检查，通过；检查主表禁用词，`bad_terms_in_master=0`。
- 失败原因：无；但由于未提供人工/官方 seed，质量报告中 `recommend_continue_poi=0`，不建议继续 POI。
- 下一步：把主表、剔除候选和质量报告交给用户确认。

## 2026-06-12 tip3 人工核验包记录

### 步骤 1：读取 tip3 并新增核验脚本

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小检查：执行 `python -m py_compile src/station_master_manual_check.py src/compare_station_master_with_seed.py`，通过。
- 完成：新增人工核验工作簿生成脚本、seed 对比脚本，并在 README 增加“站点主表人工核验流程”。
- 外部核对：已尝试搜索杭州地铁官方/公开站点清单入口，但未获得可稳定自动解析的官方完整清单，因此不生成 seed draft。
- 失败原因：无；`git diff` 仍因非仓库不可用。
- 下一步：生成 `station_master_manual_check.xlsx`、seed 模板和 seed 对比文件。

### 步骤 2：生成 tip3 交付文件

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小复现/构建：执行 `python src/station_master_manual_check.py`，成功，输出当前主表 230 行、剔除候选 438 行。
- seed 对比：执行 `python src/compare_station_master_with_seed.py`，成功；当前无可用 seed，输出状态为 `no_usable_seed`。
- 最终检查：执行全脚本 `python -m py_compile`，通过；检查 `station_master_manual_check.xlsx` 包含 `current_master_230`、`rejected_438`、`line_summary`、`district_summary`、`possible_missing_warning`。
- 完成：生成 `data/output/station_master_manual_check.xlsx`、`data/raw/manual/metro_station_master_seed_template.csv`、`data/output/station_master_seed_compare.xlsx`，并保留既有 `station_master_quality_report.md`。
- 失败原因：无；没有运行 POI 采集，也没有运行 `full_refresh_after_master_ok`。
- 下一步：等待用户人工填写/确认 `metro_station_master_seed.csv` 和核验工作簿。

## 2026-06-13 官方/公开站点 seed 整理记录

### 步骤 1：公开资料读取与 seed 构建脚本

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小检查：执行 `python -m py_compile src/build_seed_from_public_tables.py`，通过。
- 完成：新增 `src/build_seed_from_public_tables.py`，用于从公开线路站点表整理 `metro_station_master_seed.csv`。
- 失败与修复：首次联网解析线路页时遇到 HTML `rowspan` 属性异常，已在脚本中做预清洗后通过编译。
- 来源策略：按 1、2、3、4、5、6、7、8、9、10、16、19 号线整理；不纳入在建/规划/暂未开通站点，不使用高德宽关键词。
- 下一步：联网读取公开线路站点表并生成 seed。

### 步骤 2：生成 seed 并修正对比逻辑

- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库。
- 最小复现/构建：执行 `python src/build_seed_from_public_tables.py`，成功读取公开运营线路总表。
- 质量修正：公开运营线路总表中 3 号线含 `汤家村`、`创明路`，但线路车站表显示未开通，已加入排除规则。
- 输出：`data/raw/manual/metro_station_master_seed.csv`，308 条“站名-线路”记录，259 个唯一站名；另存 `metro_station_master_seed_draft.csv`。
- 对比修正：`compare_station_master_with_seed.py` 已改为先按站名聚合 seed 线路集合，避免换乘站被误判。
- 最小检查：执行全脚本 `python -m py_compile`，通过。
- 对比结果：`missing_from_current=33`，`extra_in_current=4`，`line_mismatch=2`，`matched=224`。
- 已导出：`missing_from_current.csv`、`extra_in_current.csv`、`line_mismatch.csv` 和 `station_master_seed_compare.xlsx`。
- 失败原因：`git diff` 因非 git 仓库不可用；一次只读核验命令用错列名失败，随后已用实际列名重新核验。
- 下一步：人工查看 33 个缺失站、4 个额外站和 2 个线路不一致站，再决定是否用 seed 重建主表。
## 2026-06-13 百度地图多源补采记录

### 步骤 19：新增百度地图多源补采模块
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 bundled Python 的 `-m py_compile metro_accessibility_data\src\collect_poi_baidu_fallback.py`，通过。
- 计划检查：执行 `collect_poi_baidu_fallback.py --plan-only --priority first`，确认正式站点 259 个，高德已完成 2245 个任务，第一优先级待补 787 个任务，全部未完成任务 1381 个。
- 已完成：新增 `collect_poi_baidu_fallback.py`，只筛选未完成任务，读取 `BAIDU_MAP_AK` 环境变量，执行 GCJ02/BD09 双向坐标转换，新增 provider/坐标类型字段，成功任务标记为 `completed_by_baidu`，失败写入 `failed_requests_baidu.csv`。
- 保护措施：不删除既有 `station_poi_clean.csv`、`station_poi_clean_incremental.csv`、`poi_progress.csv`；只在首次百度补采前给增量表扩展字段并保留备份。
- 下一步：跑 1 个百度真实补采任务做最小复现。
### 步骤 20：百度补采最小真实任务复现
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小复现：通过环境变量 `BAIDU_MAP_AK` 传入 AK，执行 `collect_poi_baidu_fallback.py --priority first --max-tasks 1`，成功完成 1 个百度补采任务。
- 已完成：`amap_completed=2245`，`baidu_completed=1`，未完成任务 1380，`station_poi_clean.csv` 由 20519 条增至 20527 条，抽样框仍为 259 行。
- 字段核验：`provider`、`source`、`coord_type_raw`、`coord_type_clean`、`poi_lng_raw`、`poi_lat_raw`、`poi_lng`、`poi_lat`、`suspected_duplicate` 均存在；百度行 `provider=baidu`，原始坐标 `BD09`，清洗坐标 `GCJ02`。
- 备份核验：已生成 `station_poi_clean_incremental_before_baidu_schema_backup.csv`，没有删除原有增量成果。
- 下一步：继续补采第一优先级任务。
### 步骤 21：百度第一优先级补采遇到日配额上限
- 差异摘要：执行 `git diff --stat`，失败；当前目录不是 git 仓库，提示 `Not a git repository`。
- 最小检查：执行 bundled Python 的 `-m py_compile metro_accessibility_data\src\collect_poi_baidu_fallback.py`，通过。
- 块运行：执行 `collect_poi_baidu_fallback.py --priority first --max-tasks 300`，实际运行 140 个任务后停止。
- 已完成：高德完成任务 2245，百度完成任务 140，未完成任务 1241；`station_poi_clean.csv` 增至 21368 条，其中 `amap=20519`、`baidu=849`；抽样框仍为 259 行。
- 失败原因：百度返回 `天配额超限，限制访问`，`failed_requests_baidu.csv` 记录 1 条，状态码 302；脚本已停止，未继续请求。
- 输出检查：已重新生成 `station_poi_clean.csv`、`station_nearest_facilities.csv`、`hangzhou_metro_station_sampling_frame.xlsx`、`station_type_summary.xlsx`、`suggested_fieldwork_sample.xlsx`、`data_dictionary.xlsx`、`poi_collection_quality_report_after_baidu.md`。
- 未完成处理：已输出 `remaining_tasks_for_manual_or_tencent.csv`，后续可用于腾讯位置服务或人工公开数据补采。
- 下一步：等待百度/高德额度恢复，或切换腾讯位置服务/人工数据；当前停止，不伪造缺失数据。
## Step 22 - 新高德续采脚本检查（2026-06-13）

- 已完成：
  - 根据 `指令.txt` 的要求改造 `metro_accessibility_data/src/collect_poi_incremental.py`，增加 `--retry-failed`、`--continue-pending`、`--max-tasks`、`--priority`、`--plan-only`、`--rebuild-only` 等续跑模式。
  - 已确认脚本只从环境变量或本地 `.env` 读取 `AMAP_KEY`，不把新 Key 写入代码、日志、报告或输出数据。
  - 已新增 `.gitignore`，避免 `.env`、key、token、secret 类文件误入版本控制。
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - 计划模式命令 `collect_poi_incremental.py --retry-failed --priority first --max-tasks 300 --plan-only` 通过，结果：stations=259，selected_tasks=197，done_total=2385，unfinished=1241。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - 已运行编译检查。
  - 已运行 plan-only，不触发联网。
- 失败原因：
  - 无脚本级失败；git diff 不可用是目录状态问题。
- 下一步：
  - 使用 `指令.txt` 中提供的新高德 Key 通过环境变量做 `--retry-failed --priority first --max-tasks 1` 最小联网补采验证；不输出、不记录 Key。
## Step 23 - 新高德 Key 最小联网补采验证（2026-06-13）

- 已完成：
  - 使用 `指令.txt` 中的新高德 Key，仅通过当前进程环境变量传入，未写入代码、日志、报告或输出文件。
  - 已运行 `collect_poi_incremental.py --retry-failed --priority first --max-tasks 1`。
  - 结果：tasks_run_now=1，done_total=2386，unfinished=1240，station_poi_clean.csv=21371 行，抽样框=259 行。
  - provider 统计：amap=20519，baidu=849，amap_new_key=3。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - Python 读取 `poi_progress.csv`、`station_poi_clean.csv`、`hangzhou_metro_station_sampling_frame.csv` 并打印计数通过。
- 失败原因：
  - 无补采失败；git diff 不可用是目录状态问题。
- 下一步：
  - 批量执行第一优先级失败任务补采：`--retry-failed --priority first --max-tasks 300`；如遇每日限额或 Key 异常，停止并保留剩余任务。
## Step 24 - 新高德第一优先级失败任务小批量补采 20 个（2026-06-13）

- 已完成：
  - 已运行 `collect_poi_incremental.py --retry-failed --priority first --max-tasks 20`。
  - 结果：tasks_run_now=20，done_total=2406，unfinished=1220，station_poi_clean.csv=21405 行，抽样框=259 行。
  - 当前进度状态：completed=2245，completed_by_baidu=140，completed_by_amap_new=18，completed_empty_by_amap_new=3，failed=372，pending=847，partial_failed=1。
  - provider 统计：amap=20519，baidu=849，amap_new_key=37。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - Python 读取并打印 `poi_progress.csv`、`station_poi_clean.csv`、provider 统计、剩余任务文件存在性，通过。
- 失败原因：
  - 无新增接口级失败；有 3 个任务为空返回，已标记为 `completed_empty_by_amap_new`。
- 下一步：
  - 继续第一优先级失败任务补采，按小批量推进，避免长时间无反馈。
## Step 25 - 新高德第一优先级失败任务补采 50 个（2026-06-13）

- 已完成：
  - 已运行 `collect_poi_incremental.py --retry-failed --priority first --max-tasks 50`。
  - 结果：tasks_run_now=50，done_total=2456，unfinished=1170，station_poi_clean.csv=21608 行，抽样框=259 行。
  - 当前进度状态：completed=2245，completed_by_baidu=140，completed_by_amap_new=54，completed_empty_by_amap_new=17，failed=322，pending=847，partial_failed=1。
  - provider 统计：amap=20519，baidu=849，amap_new_key=240。
  - 各类别已完成任务数：休闲商业=318，儿童学校=319，公交接驳=327，公共服务=319，养老服务=386，医疗服务=464，居住生活=323。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - Python 读取并打印进度状态、POI 行数、provider 统计、类别完成数，通过。
- 失败原因：
  - 无新增接口级失败；部分任务为空返回并按 `completed_empty_by_amap_new` 记录。
- 下一步：
  - 先运行 plan-only 查看第一优先级失败任务剩余数量，再继续分批补采。
## Step 26 - 第一优先级失败任务剩余计划检查（2026-06-13）

- 已完成：
  - 已运行 `collect_poi_incremental.py --retry-failed --priority first --max-tasks 300 --plan-only`。
  - 结果：stations=259，selected_tasks=126，done_total=2456，unfinished=1170。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - plan-only 检查通过，未联网、未写入新数据。
- 失败原因：
  - 无脚本级失败；git diff 不可用是目录状态问题。
- 下一步：
  - 继续运行 `--retry-failed --priority first --max-tasks 100`，优先补完第一优先级失败任务。
## Step 27 - 新高德第一优先级失败任务补采 100 个（2026-06-13）

- 已完成：
  - 已运行 `collect_poi_incremental.py --retry-failed --priority first --max-tasks 100`。
  - 结果：tasks_run_now=100，done_total=2556，unfinished=1070，station_poi_clean.csv=22552 行，抽样框=259 行。
  - 当前进度状态：completed=2245，completed_by_amap_new=152，completed_by_baidu=140，completed_empty_by_amap_new=19，failed=222，pending=847，partial_failed=1。
  - provider 统计：amap=20519，amap_new_key=1184，baidu=849。
  - 第一优先级类别完成率：公交接驳=74.52%，公共服务=69.50%，养老服务=74.52%，医疗服务=89.58%。
  - plan-only 检查显示第一优先级失败任务剩余 26 个。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - Python 读取并打印进度状态、POI 行数、provider 统计、第一优先级完成率，通过。
  - `--retry-failed --priority first --max-tasks 300 --plan-only` 通过。
- 失败原因：
  - 无新增接口级失败；git diff 不可用是目录状态问题。
- 下一步：
  - 补完剩余 26 个第一优先级失败任务。
## Step 28 - 第一优先级失败队列清空（2026-06-13）

- 已完成：
  - 已运行 `collect_poi_incremental.py --retry-failed --priority first --max-tasks 26`。
  - 结果：tasks_run_now=26，done_total=2582，unfinished=1044，station_poi_clean.csv=22664 行，抽样框=259 行。
  - 当前进度状态：completed=2245，completed_by_amap_new=177，completed_by_baidu=140，completed_empty_by_amap_new=20，failed=196，pending=847，partial_failed=1。
  - provider 统计：amap=20519，amap_new_key=1296，baidu=849。
  - 第一优先级失败队列 plan-only 结果：selected_tasks=0。
  - 第一优先级剩余未完成任务=450，全部为 pending。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - Python 读取并打印进度状态、第一优先级未完成状态、POI 行数、provider 统计，通过。
  - `--retry-failed --priority first --max-tasks 300 --plan-only` 通过，确认失败队列清空。
- 失败原因：
  - 无新增接口级失败；仍有 450 个第一优先级 pending 任务未采。
- 下一步：
  - 转入 `--continue-pending --priority first`，优先补采第一优先级 pending 任务。
## Step 29 - 第一优先级 pending 补采 100 个（2026-06-13）

- 已完成：
  - 已运行 `collect_poi_incremental.py --continue-pending --priority first --max-tasks 100`。
  - 结果：tasks_run_now=100，done_total=2682，unfinished=944，station_poi_clean.csv=23318 行，抽样框=259 行。
  - 当前进度状态：completed=2245，completed_by_amap_new=264，completed_by_baidu=140，completed_empty_by_amap_new=33，failed=196，pending=747，partial_failed=1。
  - provider 统计：amap=20519，amap_new_key=1950，baidu=849。
  - 第一优先级完成率：医疗服务=100.00%，养老服务=83.40%，公交接驳=74.52%，公共服务=74.52%。
  - 第一优先级未完成任务=350；plan-only 显示可继续补采 350 个。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - Python 读取并打印进度状态、POI 行数、provider 统计、第一优先级完成率，通过。
  - `--continue-pending --priority first --max-tasks 500 --plan-only` 通过。
- 失败原因：
  - 无新增接口级失败；git diff 不可用是目录状态问题。
- 下一步：
  - 继续第一优先级 pending 补采，下一批 150 个任务。
## Step 30 - 第一优先级 pending 补采 150 个（2026-06-13）

- 已完成：
  - 已运行 `collect_poi_incremental.py --continue-pending --priority first --max-tasks 150`。
  - 结果：tasks_run_now=150，done_total=2832，unfinished=794，station_poi_clean.csv=24361 行，抽样框=259 行。
  - 当前进度状态：completed=2245，completed_by_amap_new=396，completed_by_baidu=140，completed_empty_by_amap_new=51，failed=196，pending=597，partial_failed=1。
  - provider 统计：amap=20519，amap_new_key=2993，baidu=849。
  - 总完成率=78.10%。
  - 第一优先级完成率：医疗服务=100.00%，养老服务=100.00%，公交接驳=86.87%，公共服务=74.52%。
  - 第一优先级未完成任务=200；plan-only 显示可继续补采 200 个。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - Python 读取并打印进度状态、POI 行数、provider 统计、总完成率、第一优先级完成率，通过。
  - `--continue-pending --priority first --max-tasks 500 --plan-only` 通过。
- 失败原因：
  - 无新增接口级失败；git diff 不可用是目录状态问题。
- 下一步：
  - 跑完剩余 200 个第一优先级 pending 任务。
## Step 31 - 第一优先级 pending 收尾 200 个（2026-06-13）

- 已完成：
  - 已运行 `collect_poi_incremental.py --continue-pending --priority first --max-tasks 200`。
  - 结果：tasks_run_now=200，done_total=3032，unfinished=594，station_poi_clean.csv=26139 行，抽样框=259 行。
  - 当前进度状态：completed=2245，completed_by_amap_new=590，completed_by_baidu=140，completed_empty_by_amap_new=57，failed=196，pending=397，partial_failed=1。
  - provider 统计：amap=20519，amap_new_key=4771，baidu=849。
  - 总完成率=83.62%。
  - 第一优先级完成率：医疗服务=100.00%，养老服务=100.00%，公交接驳=100.00%，公共服务=100.00%。
  - 各类别完成率：休闲商业=61.39%，儿童学校=61.58%，公交接驳=100.00%，公共服务=100.00%，养老服务=100.00%，医疗服务=100.00%，居住生活=62.36%。
  - `--continue-pending --priority first --max-tasks 500 --plan-only` 显示 selected_tasks=0，确认第一优先级 pending 清空。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - Python 读取并打印进度状态、POI 行数、provider 统计、总完成率、各类别完成率，通过。
  - plan-only 检查通过。
- 失败原因：
  - 无新增接口级失败；仍有第二/第三优先级 pending=397、failed=196、partial_failed=1。
- 下一步：
  - 转入 `--continue-pending --priority all`，补采剩余 pending 任务，争取总完成率接近或达到 95%。
## Step 32 - 全类别 pending/未完成补采 397 个（2026-06-13）

- 已完成：
  - 已运行 `collect_poi_incremental.py --continue-pending --priority all --max-tasks 397`。
  - 结果：tasks_run_now=397，done_total=3429，unfinished=197，station_poi_clean.csv=32006 行，抽样框=259 行。
  - 当前进度状态：completed=2245，completed_by_amap_new=984，completed_by_baidu=140，completed_empty_by_amap_new=60，pending=132，failed=65。
  - provider 统计：amap=20519，amap_new_key=10638，baidu=849。
  - 总完成率=94.57%。
  - 各类别完成率：医疗服务=100.00%，养老服务=100.00%，公交接驳=100.00%，公共服务=100.00%，居住生活=100.00%，休闲商业=100.00%，儿童学校=61.97%。
  - `--retry-failed --priority all --max-tasks 300 --plan-only` 显示 failed 可补任务=65。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\collect_poi_incremental.py` 通过。
  - Python 读取并打印进度状态、POI 行数、provider 统计、总完成率、各类别完成率，通过。
  - failed 补采 plan-only 通过。
- 失败原因：
  - 未触发限额；剩余 197 个任务主要集中在儿童学校，其中 pending=132、failed=65。
- 下一步：
  - 运行 `--continue-pending --priority all --max-tasks 197`，争取完成剩余任务并达到 95% 以上。
## Step 33 - 新高德补采最终收尾与质量验证（2026-06-14）

- 已完成：
  - 首次运行最后 197 个任务时，联网权限审批超时，未实际发起请求、未新增数据；随后只重试一次并成功。
  - 已运行 `collect_poi_incremental.py --continue-pending --priority all --max-tasks 197`。
  - 结果：tasks_run_now=197，done_total=3626，unfinished=0，station_poi_clean.csv=32597 行，抽样框=259 行。
  - 当前进度状态：completed=2245，completed_by_amap_new=1150，completed_by_baidu=140，completed_empty_by_amap_new=91。
  - provider 统计：amap=20519，amap_new_key=11229，baidu=849。
  - 总完成率=100.00%；7 个 poi_category 完成率均为 100.00%。
  - 已生成/更新输出文件：
    - `data/interim/station_poi_clean.csv`
    - `data/interim/station_poi_clean_for_sampling.csv`
    - `data/interim/station_nearest_facilities.csv`
    - `data/output/hangzhou_metro_station_sampling_frame.xlsx`
    - `data/output/hangzhou_metro_station_sampling_frame.csv`
    - `data/output/station_type_summary.xlsx`
    - `data/output/suggested_fieldwork_sample.xlsx`
    - `data/output/data_dictionary.xlsx`
    - `data/output/poi_collection_quality_report_after_new_amap.md`
  - `data/raw/amap_retry/` 当前保存原始重试 JSON 文件 1349 个。
  - 抽样框校验：259 行，station_id 唯一数 259。
  - 质量报告文件本身为 UTF-8 中文；PowerShell `Get-Content` 控制台显示乱码，但 Python 读取正常。
  - 敏感信息检查：在 `src`、`data/output`、`.gitignore`、`STATUS.md` 中只发现环境变量名 `AMAP_KEY`/`BAIDU_MAP_AK`，未发现硬编码 Key。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - 已运行 `python -m py_compile metro_accessibility_data\src\*.py` 等价检查，所有 `src` 下 Python 文件编译通过。
  - Python 读取 `poi_progress.csv`、`station_poi_clean.csv`、抽样框 CSV，打印完成率、provider、类别完成率、行数，通过。
  - 输出文件存在性检查通过。
  - 质量报告 UTF-8 读取检查通过。
- 失败原因：
  - 仅有一次联网权限审批超时；重试后完成。没有遇到新的 403、429、验证码、登录、robots 限制或日额度停止。
- 下一步：
  - 可以停止 POI 采集，进入抽样框审阅、样本解释和方案设计正文阶段。
## Step 34 - 最终输出重建前检查（2026-06-14）

- 已完成：
  - 已读取 `C:\Users\Cypress\Desktop\指令2.txt`，确认要求：停止所有 API 请求，不重爬 POI；只基于新版正式站点和 POI 结果重建最终 Excel。
  - 已检查新版输入文件：`metro_stations_clean.csv` 为 259 行且 station_id 唯一数 259；`station_poi_clean.csv` 为 32597 行且覆盖 259 个 station_id；`station_nearest_facilities.csv` 为 259 行；当前 `hangzhou_metro_station_sampling_frame.csv` 为 259 行。
  - 已发现当前 `hangzhou_metro_station_sampling_frame.csv` 虽然行数正确，但因保留最近 POI 名称等字段，仍命中禁用词：出入口、项目部、蜜雪冰城、鸡公煲、绍兴、规划。因此最终输出需要连 CSV 一起重建为干净版，再生成 Excel。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - Python 读取 5 个新版输入文件并打印行数、station_id 覆盖数，通过。
  - Python 对当前抽样框 CSV 和正式站点主表做禁用词扫描，通过并暴露问题：正式主表 0 命中，当前抽样框 CSV 有禁用词命中。
- 失败原因：
  - 无脚本失败；当前输出版本存在一致性问题，需要完全重建。
- 下一步：
  - 新增 `src/rebuild_final_outputs.py`，只从新版正式站点和 POI 结果派生最终抽样框、建议样本、数据字典和一致性报告，不请求任何地图 API。
## Step 35 - 最终输出重建与一致性校验完成（2026-06-14）

- 已完成：
  - 新增 `metro_accessibility_data/src/rebuild_final_outputs.py`。
  - 未请求任何地图 API，未重爬 POI，未读取旧 668 行 Excel 或旧 suggested Excel 作为基础。
  - 已从新版正式站点主表和新版 POI 结果完全重建：
    - `data/output/hangzhou_metro_station_sampling_frame.csv`
    - `data/output/hangzhou_metro_station_sampling_frame.xlsx`
    - `data/output/station_type_summary.xlsx`
    - `data/output/suggested_fieldwork_sample.xlsx`
    - `data/output/data_dictionary.xlsx`
    - `data/output/final_output_consistency_report.md`
  - 重建结果：
    - sampling_frame.csv 行数=259，station_id 唯一数=259。
    - sampling_frame.xlsx 的 `sampling_frame` sheet 行数=259。
    - CSV 与 XLSX 的 station_id 完全一致。
    - `suggested_fieldwork_sample.xlsx` 包含 `suggested_60`、`suggested_80`、`backup_20` 三个 sheet。
    - suggested_60=60 行，suggested_80=80 行，backup_20=20 行。
    - 必需字段完整：station_id、station_name、line_names、is_transfer、transfer_line_count、district、longitude、latitude、station_function_tags、main_station_type、priority_score、suggested_sample、backup_sample、sample_reason。
    - `sample_reason` 空值数=0。
    - 禁用词命中数=0。
    - station_poi_clean.csv 行数=32597，覆盖 station_id 数=259。
    - POI 进度：3626/3626，失败请求数=0。
    - `final_output_consistency_report.md` 最终结论：通过。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\rebuild_final_outputs.py` 通过。
  - `python -m py_compile metro_accessibility_data\src\*.py` 通过。
  - 已运行 `python metro_accessibility_data\src\rebuild_final_outputs.py`，输出行数与禁用词检查通过。
  - Python 重新读取最终 CSV/XLSX、suggested sheets、poi_progress、station_poi_clean 并打印关键计数，通过。
  - Python 检查最终 Excel sheet 名、必需字段、sample_reason 空值，通过。
- 失败原因：
  - 无重建失败；`git diff` 不可用是目录状态问题。
- 下一步：
  - 可以使用最终 Excel 进入方案设计和实地核验样本说明阶段。
## Step 36 - 省赛版类型与样本重构前检查（2026-06-14）

- 已完成：
  - 确认本轮任务不再请求任何地图 API，不重爬 POI，只基于当前 259 行 sampling_frame 和 32597 行 POI。
  - 已读取当前最终抽样框与 POI 数据：sampling_frame=259 行，station_poi_clean=32597 行，POI 覆盖 259 个 station_id。
  - 已确认现有 `main_station_type` 分布过度集中：医院周边型=234/259，其余类型占比很低。
  - 已确认当前正式站点换乘分布：非换乘=216，换乘=43。
  - 已确认区县覆盖：上城49、萧山41、西湖35、拱墅35、余杭34、钱塘20、滨江18、临平12、富阳9、临安6。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - Python 读取 `hangzhou_metro_station_sampling_frame.csv` 和 `station_poi_clean.csv`，打印行数、现有类型分布、换乘分布、区县分布、POI 类别分布，通过。
- 失败原因：
  - 无命令失败；现有类型规则确实存在“医院周边型”过度集中问题。
- 下一步：
  - 新增省赛版脚本，基于分位数阈值生成 `station_main_type_v2`、`suggested_60_v2`、`suggested_80_v2`、`backup_20_v2` 和质量报告。
## Step 37 - 省赛版 station_main_type_v2 与实地核验样本生成（2026-06-14）

- 已完成：
  - 新增 `metro_accessibility_data/src/build_sampling_design_v2.py`。
  - 未请求任何地图 API，未重爬 POI；仅使用当前 259 行 `hangzhou_metro_station_sampling_frame.csv` 和 32597 行 `station_poi_clean.csv`。
  - 构造 `station_main_type_v2`，采用 POI 数量分位数、最近距离分位数、换乘属性、枢纽站名和线路属性综合判定，不再使用“有医疗服务就优先判医院周边型”的旧规则。
  - 已生成：
    - `data/output/station_type_summary_v2.xlsx`
    - `data/output/suggested_fieldwork_sample_v2.xlsx`
    - `data/output/sampling_design_quality_report_v2.md`
  - v2 类型分布：养老服务型=70，学校儿童照护型=53，医疗就医型=31，居住生活型=29，普通通勤型=28，交通枢纽型=21，商圈活动型=19，景区公园型=8；最大类占比 27.03%，未超过 40%，无 warning。
  - suggested_60_v2=60，suggested_80_v2=80，backup_20_v2=20。
  - suggested_60_v2 三层结构：A 重点风险站=30，B 类型代表站=20，C 普通对照站=10。
  - suggested_60_v2 换乘/非换乘：换乘站=30，非换乘站=30。
  - suggested_60_v2 覆盖全部 12 条主要线路：1、2、3、4、5、6、7、8、9、10、16、19 号线。
  - suggested_60_v2 覆盖全部区县：上城、拱墅、西湖、滨江、萧山、余杭、钱塘、临平、富阳、临安。
  - suggested_60_v2 覆盖四类区位：主城核心区、滨江钱塘、萧山余杭临平、富阳临安。
  - suggested_60_v2 覆盖全部 8 个 station_main_type_v2。
  - `sample_reason_v2` 无空值，且包含样本层、出行场景、统计意义和现场核验重点路线。
  - `sampling_design_quality_report_v2.md` 写明建议进入省赛方案正文：是。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - 首次运行 `build_sampling_design_v2.py` 失败，原因：`pandas.DataFrame.to_markdown()` 依赖缺失的 `tabulate` 包。
  - 已修复为脚本内置 Markdown 表格渲染，未安装新依赖。
  - `python -m py_compile metro_accessibility_data\src\build_sampling_design_v2.py` 通过。
  - `python -m py_compile metro_accessibility_data\src\*.py` 通过。
  - 已运行 `python metro_accessibility_data\src\build_sampling_design_v2.py`，输出计数通过。
  - Python 读取 v2 Excel，检查行数、分层、换乘比例、类型覆盖、区县覆盖、区位覆盖、线路覆盖、字段完整性和 sample_reason_v2 示例，通过。
- 失败原因：
  - 唯一失败为缺少 `tabulate` 导致报告 Markdown 表格输出失败；已通过移除该依赖修复。
- 下一步：
  - 可基于 v2 样本和质量报告进入省赛方案正文撰写与答辩口径整理。
## Step 38 - 工作目录清理与最终成果保留（2026-06-14）

- 已完成：
  - 按用户要求整理工作目录，删除旧版无用数据和临时缓存。
  - 删除前确认所有删除路径均位于 `C:\Users\Cypress\Documents\统计调查方案设计大赛` 工作目录内。
  - 已删除：
    - 根目录旧 `outputs/` 文件夹（旧 PPT/无关输出）。
    - `metro_accessibility_data/databackup_bad_run_20260612_1954/` 坏运行备份。
    - `metro_accessibility_data/logs/` 旧日志。
    - `metro_accessibility_data/src/__pycache__/` 编译缓存。
    - `data/raw/amap/`、`data/raw/amap_retry/`、`data/raw/baidu/` 原始 API JSON 缓存。
    - `.env`，避免 API Key 留在工作目录。
    - 旧失败请求、剩余任务、增量备份、旧 raw/interim 文件。
    - 旧对比表、旧 POI 质量报告、旧站点质量报告、旧 v1 样本 Excel。
  - 已保留：
    - 正式站点主表 `data/interim/metro_stations_clean.csv`。
    - 最终 POI 数据 `data/interim/station_poi_clean.csv`。
    - POI 抽样用数据 `data/interim/station_poi_clean_for_sampling.csv`。
    - 最近设施统计 `data/interim/station_nearest_facilities.csv`。
    - 进度表 `data/interim/poi_progress.csv`。
    - 最终抽样框和 v2 省赛样本输出。
    - `data/raw/manual/` 下人工 seed 表。
    - `src/` 下脚本源码。
  - 当前工作目录清理后文件数=43，总大小约 49 MB。
- git diff 摘要：
  - `git diff --stat` 失败，原因：当前目录不是 git 仓库（Not a git repository）。
- 测试/最小复现：
  - `python -m py_compile metro_accessibility_data\src\*.py` 通过。
  - Python 读取保留后的核心文件并检查：
    - `metro_stations_clean.csv` = 259 行；
    - `station_poi_clean.csv` = 32597 行；
    - `hangzhou_metro_station_sampling_frame.csv` = 259 行；
    - `suggested_fieldwork_sample_v2.xlsx` 包含 `suggested_60_v2`、`suggested_80_v2`、`backup_20_v2`；
    - suggested_60_v2=60，suggested_80_v2=80，backup_20_v2=20。
  - 已确认 `outputs/`、`.env`、`data/raw/amap/`、`src/__pycache__/` 均不存在。
- 失败原因：
  - 无清理失败；`git diff` 不可用是目录状态问题。
- 下一步：
  - 后续可直接使用保留的最终成果进入省赛正文、答辩材料和现场核验表设计。
