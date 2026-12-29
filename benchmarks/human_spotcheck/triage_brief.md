# OccSift 基准真值专家极速签核简报（Triage Brief）

- **抽检包文件**：`benchmarks/human_spotcheck/expert_spotcheck_104.xlsx`
- **总抽检规模**：**104 条**（占全量 754 条的 **13.79%**），固定随机种子 `seed=2026`
  - `1_Priority_Disputed_Review`：**20 条**（全量 6 条 AI 第 3 轮否决项 + 2 条单引号秒符坐标 + 8 条实质裁定边界 + 4 条争议排除坐标）
  - `2_Stratified_Included_Sample`：**60 条**（按 5 子集 × 生态类群等比随机抽取）
  - `3_Stratified_Excluded_Sample`：**24 条**（按 5 子集 × 排除角色等比随机抽取）
- **预计人工耗时**：约 **10–15 分钟**（所有签核列均已配置 Excel 下拉单选 `accept / edit / reject` 与顶部实时进度统计）。

## 签核速查规则

- **Sheet 1（高优先争议 20 条）**：
  - **P01–P06（红底，AI 第 3 轮否决项）**：这些条目目前仍在初版真值表里但被 AI 第 3 轮建议剔除。若你也认为该条**不应纳入真值**（如研究区岛屿质心、历史标本、矛盾坐标），请选 **`reject`**；若你认为该条**其实应保留**，请选 **`accept`**。
  - **P07–P16（格式/边界有效点）**：核对引文与坐标无误选 **`accept`**，需修正选 **`edit`**，认为不该纳入选 **`reject`**。
  - **P17–P20（争议排除坐标）**：赞同排除选 **`accept`**，认为被误删实为有效分布点选 **`reject`**。
- **Sheet 2（60 条纳入抽样）**：物种 + 坐标 + 原文引文吻合选 **`accept`**；微调选 **`edit`**；非有效分布点选 **`reject`**。
- **Sheet 3（24 条排除抽样）**：排除理由合理选 **`accept`**；误删了真实目标种分布点选 **`reject`**。

## 20 条高优先级条目速览

| 编号 | 子集 | 风险类别 | 论文 ID | 核查要点 |
|---|---|---|---|---|
| P01 | `val_20` | AI第3轮否决·研究区岛屿质心 | `05_marine_ecological_surveys_pmc13202218_2026` | Graciosa 岛研究区概述坐标而非具体繁殖群/巢位点；请确认应选 reject（赞同剔除）还是 accept（保留）。 |
| P02 | `val_20` | AI第3轮否决·研究区岛屿质心 | `05_marine_ecological_surveys_pmc13202218_2026` | Terceira 岛研究区概述坐标而非具体繁殖群/巢位点；请确认应选 reject（赞同剔除）还是 accept（保留）。 |
| P03 | `val_20` | AI第3轮否决·研究区岛屿质心 | `05_marine_ecological_surveys_pmc13202218_2026` | Pico 岛研究区概述坐标而非具体繁殖群/巢位点；请确认应选 reject（赞同剔除）还是 accept（保留）。 |
| P04 | `val_20` | AI第3轮否决·研究区岛屿质心 | `05_marine_ecological_surveys_pmc13202218_2026` | Faial 岛研究区概述坐标而非具体繁殖群/巢位点；请确认应选 reject（赞同剔除）还是 accept（保留）。 |
| P05 | `test_20` | AI第3轮否决·原文地名坐标矛盾 | `02_fungi_lichens_pmc13514841_2026` | 原文地名与 120.34°E, 36.06°N 存在自相矛盾（疑为作者印刷错位）；请核对引文确认 reject 或 edit。 |
| P06 | `blind_b_20` | AI第3轮否决·1993历史正模标本 | `01_plants_pmc13782979_2026` | Poa akmanii 系引自 1997 年旧文献的 1993 年历史正模（本文仅测序地模标本）；请确认应 reject。 |
| P07 | `blind_b_20` | 坐标格式边界·单引号代秒符 | `02_fungi_lichens_pmc13839291_2026` | 原文写为 28°48'31'N, 110°15'43'E（秒用单引号），真值按度分秒折算为 28.808611, 110.261944；请确认折算正确选 accept。 |
| P08 | `blind_b_20` | 坐标格式边界·单引号代秒符 | `02_fungi_lichens_pmc13839291_2026` | 原文写为 28°39'43'N, 110°4'26''E，真值按度分秒折算为 28.661944, 110.073889；请确认折算正确选 accept。 |
| P09 | `blind_a_20` | 实质裁定·畸形DMS筛除后有效点 | `04_vertebrates_pmc13601919_2026` | 该文含 3 处物理非法 DMS（分/秒≥60）已排除，本条为同种有效正/副模坐标；请确认 accept。 |
| P10 | `blind_a_20` | 实质裁定·畸形DMS筛除后有效点 | `04_vertebrates_pmc13601919_2026` | 同文另一条有效副模坐标，用于交叉确认有效记录与非法 DMS 拆分边界无误。 |
| P11 | `blind_b_20` | 实质裁定·野生模式/变种归属 | `01_plants_pmc13782979_2026` | Poa 论文中经原文核查纳入的野生标本点位；请确认属于本文有效观测选 accept。 |
| P12 | `blind_b_20` | 实质裁定·野生模式/变种归属 | `01_plants_pmc13782979_2026` | Poa 论文另一处野生采集点位，核查其与前述历史正模（行 4）的区隔是否合理。 |
| P13 | `blind_b_20` | 实质裁定·害虫寄主同步实地记录 | `03_invertebrates_pmc13778582_2026` | Hyblaea puera 在野外调查样点被明确记录为实测寄主害虫而非泛泛提及；请确认纳入目标物种是否合理。 |
| P14 | `blind_b_20` | 实质裁定·害虫寄主同步实地记录 | `03_invertebrates_pmc13778582_2026` | 同文另一调查样点，交叉确认寄主害虫作为野外实测记录纳入规则的一致性。 |
| P15 | `blind_b_20` | 实质裁定·同物异名归并判定 | `04_vertebrates_pmc13650591_2026` | 原文 Remarks 明确将 Gobio multipunctatus 视为 Gobio acutipinnatus 次异名；请核对本条学名归属是否准确。 |
| P16 | `blind_b_20` | 实质裁定·同物异名归并判定 | `04_vertebrates_pmc13650591_2026` | 同鱼类分类修订文献另一有效采样点，确认同物异名处理规则在全篇保持一致。 |
| P17 | `blind_a_20` | 排除核查·物理非法DMS(127°93') | `04_vertebrates_pmc13601919_2026` | 纬度/经度出现 127°93'49.8"E（分≥60 物理不可能）；请确认排除合理选 accept。 |
| P18 | `test_20` | 排除核查·1942遗失馆藏标本 | `05_marine_ecological_surveys_pmc13749067_2026` | 1942 年遗失馆藏标本 CAS-SU(ICH)-40091（初标 A=historical, B=reference）；请确认应排除选 accept。 |
| P19 | `oa_expanded` | 排除核查·仅寄主无目标种 | `fungi_pmc13839318_2026` | 未定种蜚蠊寄主坐标（host_association，初标 A/B 仅单侧标注）；请确认排除合理选 accept。 |
| P20 | `blind_b_20` | 排除核查·无目标物种陷阱站位 | `01_plants_pmc13613079_2026` | 节肢动物 SLAM 诱捕站位坐标，原文未关联植物/具体目标种；请确认按背景样点排除选 accept。 |

## 签核完成后一步计分

保存 `expert_spotcheck_104.xlsx` 后，运行：

```powershell
f:\OccSift\.venv\Scripts\python.exe scripts/score_human_spotcheck.py --reviewer-name "<你的姓名或缩写>"
```

脚本会自动计算真实 **Human-vs-AI 一致率（95% Wilson CI）、精确率/召回率/F1/Jaccard 及二分类 Cohen's κ**，输出 `benchmarks/results/human_spotcheck_iaa.json` 与可直接粘贴进 *MEE* 论文 2.5 节和 4.3 节的严谨表述。
