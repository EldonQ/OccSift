# 空间可信度核查

`occsift spatial` 读取一次提取产生的 `occurrences.json`，并在同目录有 `points.json` 时读取复核队列。整个过程无需大模型。原文件、标注和批准状态保持不变。

## 使用与复现

在项目根目录、已激活的 Python 环境中运行下面的命令。

```sh
python -m pip install -e ".[spatial]"
occsift spatial benchmarks/runs/oa_corpus_100_step_v4 data/outputs/zh_oa_batch/per_paper --download --relief -o output/spatial
python scripts/eval/spatial.py benchmarks/runs/oa_corpus_100_step_v4 data/outputs/zh_oa_batch/per_paper
```

可以把两批路径换成自己的提取目录或单个 `occurrences.json`。目录会递归查找。同一篇文章的不同解析版本请分开跑，程序会拒绝重复的文档 ID。不同 ID 下的同篇文章仍需自行去重。

首次加 `--download` 缓存 Natural Earth 的 [陆地](https://www.naturalearthdata.com/downloads/10m-physical-vectors/10m-land/) 和 [省级区划](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-1-states-provinces/) 两层数据，合计约 18 MB。`--relief` 另加约 105 MB 的 [地形晕渲](https://www.naturalearthdata.com/downloads/50m-cross-blend-hypso/50m-cross-blended-hypso-with-shaded-relief-and-water/) 和 [城市标注](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-populated-places/)，只改变显示效果。默认缓存位于 `.cache/spatial`，可用 `--reference-dir` 指定。缓存齐全后去掉 `--download` 即可离线复跑。下载只请求公共图层，档案须通过校验，文献和坐标不会发送给地图服务。

| 文件 | 用途 |
|---|---|
| `map.html` | 本地交互地图，可切换记录与候选、筛选、搜索、定位、查看原文摘录并导出当前结果 |
| `spatial.csv` | 一行对应一条已提取记录或一个未决候选，含触发原因及对照点编号 |
| `spatial.geojson` | 同一批明细，坐标按经度、纬度排列，无法定位的记录使用空几何 |
| `summary.json` | 按来源分开的记录数、核查覆盖、疑点计数和参数 |
| `perturbations.json` | 单独运行评估脚本后产生的坐标变换对照结果 |

地图内嵌原文摘录与精确位置。对外分享前须检查文献许可和敏感物种位置。地图缩放使用简化海岸线，核查使用原始矢量。

## 如何判断

- **记录口径**。先按 `kind` 区分已提取记录（`occurrence`）和未决候选（`review`）。一处坐标可能对应多个物种，多个坐标提及也可能合并为一条记录。已排除候选只进入账本计数。复核队列中被拒绝的地名与物种只供查看，不能据此确认分布。
- **坐标**。检查缺失、越界、零点、两轴相等、明确的非 WGS 84 基准和能重新解析的原始坐标。基准空缺时暂按 WGS 84。若地名与落点不符，尝试轴序互换或单轴反号是否落入目标区，最多提示一种可能，绝不改写。
- **地名与环境**。仅匹配明确的国家、省级地名和海陆环境用语。地名取自结构化字段、已提取地名及坐标前的同一段文字。海岸和边界的基础容差为 5 km，若已报告不确定半径或最粗角步长乘以 112 km/度更大，则用更大的值。角步长仅用于保守筛查，不能充当实测定位误差。海上点不按陆地行政区判错。区划沿用 Natural Earth 1:1000 万 v5.1.1，历史边界、争议地区和小岛需查地方资料。未校验海拔、水深、生境适宜性和独立物种记录。
- **孤立点**。仅比较同一文档内学名大小写归一后相同的记录，完全重复的坐标只算一次。至少 4 个位置才筛查。当最近邻距离达到 100 km 且超过组内最近邻距离中位数的 10 倍时，提示复核。距离用 WGS 84 椭球计算。
- **文内对照**。同一原文块中坐标前紧接“同上”或 `ibid.`，与前一坐标相距至少 100 km 时提示复核。地名冲突时可显示同篇另一条明确写有同名城市和区划的坐标。对照点只提供背景，不能替代原始坐标。
- **结论**。`status=review` 表示命中疑点。`consistent` 表示至少一个地名或环境线索吻合且未触发疑点。`limited` 表示线索不足。未达孤立点阈值本身不产生佐证。阈值为初筛默认值，尚未经独立人工样本校准。

## 本地存档的首轮结果

100 份开放文献 XML 和中文批次中 104 份已完成提取的文档，共 645 条已提取记录，涉及 597 个不同坐标。294 条有空间佐证，328 条证据不足，23 条有疑点。区划冲突 7 条，同种孤立 16 条。另有 173 个未决候选，其中 1 个触发“同上”距离提示。以上计数没有使用参考标注来决定结果。

地图导览的三条记录说明了不同的复核目的。

1. [福建漳州与云南落点](https://pmc.ncbi.nlm.nih.gov/articles/PMC13778582/) 的冲突已经存在于论文正文。对照的是同文标注漳州的另一条记录，二者相距约 1,868 km，无法仅凭距离更正坐标。
2. [青岛附近的 WL06131](https://www.mdpi.com/2309-608X/12/8/623) 仍在复核队列。同段前一坐标相距约 505.5 km。
3. [巴朗山杓兰](https://doi.org/10.17521/cjpe.2026.0050) 的重庆城口记录距同文最近同种点约 498.5 km。原文将其描述为东界，需区分分布边缘和实际样地。

受控测试只选取区划吻合的 271 条记录（247 个不同坐标），每次在副本中变换一轴符号或交换两轴，跳过越界与无变化的情形。只统计准确提示了所施变换的记录，普通区划冲突或原始坐标不符均不计。经度反号和纬度反号各检出 260/271，合法轴序互换检出 50/51。筛选样本与检测共用底图，这些数字不能推断真实错误率或总体准确率。
