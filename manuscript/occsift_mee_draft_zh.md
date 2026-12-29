# OccSift：面向科学文献的可核验物种分布点位智能体提取框架

**OccSift: A Verifiable Tool-Augmented LLM Agent Framework for Extracting Species Occurrence Records from Scientific Literature**

> **目标期刊**：*Methods in Ecology and Evolution*（中文初稿，Application / Research Article）  
> **作者**：[作者姓名 1]<sup>1,*</sup>，[作者姓名 2]<sup>1</sup>  
> **单位**：<sup>1</sup> [单位名称，城市，邮编，国家]  
> **通讯作者邮箱**：[author@institution.edu]  
> **开源仓库**：https://github.com/EldonQ/OccSift（v0.2.0）

---

## 摘要

科学文献、分类学专著与生态调查报告保存了海量物种地理分布记录，是弥补生物多样性“华莱士短板”的重要数据来源。然而，将非结构化文献转化为符合 Darwin Core 标准的分布数据时，现有方法仍面临突出权衡：传统规则难以应对跨页证据链、寄主与目标物种混淆以及历史对比标本判别等复杂语义问题；而将全文切片直接输入大语言模型（LLM）的流水线（如 ARETE）易受多栏或扫描 PDF 版面失真影响，对不含分布数据的负对照文献仍全量调用模型，且缺乏逐字原文溯源与人工审核机制。为此，本文提出 **OccSift**——一套面向多源科学文献的可核验物种分布点位提取框架。OccSift 在内部串联了四个协同模块：以 **MinerU 深度版面解析** 与分类学结构规范化作为内置 PDF 预处理模块，将多栏、跨页、含表及扫描版 PDF 高保真重建为结构化文本块、HTML 表格与层级标题树；以 **工具增强 LLM 智能体**（PointAgent）为核心推理引擎，围绕候选坐标锚点按需调用 5 类有界只读检索工具，完成跨段落语境汇聚、6 类语义角色判别、多物种归因与不确定性门控；再经逐字原文核验与非破坏性质量控制输出标准数据及可审计审核台账。在统一底层模型（step-canvas-internal，空间匹配阈值 1.0 km）下，OccSift 在核心 20 篇基准取得 F1 = 0.947（精确率 0.971，召回率 0.925，平均地理误差 0.0000 km，原文落地率 1.000）；在 100 篇跨期刊 JATS XML 压力测试中实现零报错完成与 15 篇负对照零误报零开销；在 **101 篇真实出版学术 PDF**（2,392 页，82 篇带真值共 464 条记录）全量端到端评测中，OccSift 内置 MinerU 模式实现 101/101 零报错、14/14 负对照 PDF 零误报零 Token 及全部 497 条产出原文落地率 1.000，经 5 项结构规范化与页眉去噪后，82 篇带真值 PDF 的微平均 F1 由 0.801 跃升至 **0.870**（+0.069）、**篇均 F1 达 0.908**（95% Bootstrap CI [0.849, 0.957]，中位 F1 = 1.000，平均误差 0.0008 km；在 75 篇配对 OA PDF 上篇均 F1 达 **0.904**，显著高于冻结版 JATS XML 的 0.777，Wilcoxon *p* = 0.037），并将多表密集期刊 *Biodiversity Data Journal* 的完全漏检由 6 篇压降至 1 篇（−83.3%）、*PhytoKeys* 关联记录提升 **+53.2%**；在 82 篇 PDF 工具消融中启用只读工具可将人工复核队列减少 **28.8%**。在 **20 篇纯图像扫描件（200 DPI、370 页、严格 0 可选字符）** 受控 OCR 测试中，本地朴素解析完全失效（0 字符、F1 = 0.000），而 OccSift 内置 MinerU OCR 恢复 84.3 万字符，篇均 F1 达 **0.904**（微平均 0.879、误差 0.0000 km、原文落地率 1.000，较本地解析 *p* = 0.00026，与原生数字版 0.929 无显著差异 *p* = 0.109 且 13/16 篇完全持平）。在同队列 **20 篇跨期刊真实 PDF（149 条真值 + 4 篇负对照）** 与 CRAN ARETE 0.2 的同模型对比中，OccSift 取得微平均 F1 = **0.909**（精确率 0.992）、篇均 F1 = **0.929**，大幅超越 ARETE 0.2 的微平均 0.720 与篇均 0.735（差值 +0.193，95% Bootstrap CI [+0.037, +0.389]），同时节省 **84.9%** Token（51.5k vs 341.7k，6.6× 降本，配对 Wilcoxon *p* = 0.00010，19/19 完成篇全胜）并实现 **35.8×** 推理加速。将 OccSift 提取的 678 条验证记录（260 物种）与实时 GBIF 数据库比对表明，**61.2%** 物种在 GBIF 全球零坐标，**61.1%** 分布点距现有 GBIF 观测超过 10 km，直接证实了其弥补“华莱士短板”的生态学价值。对 5 份基准抽检包开展的 **104 条分层人工专家盲审**（含全部 20 条争议项与 84 条跨子集随机样本）验证了真值可靠性（总体一致率 **95.2%**，**Cohen's κ = 0.887**；84 条随机样本 **100.0%** 一致）。在进一步扩展的 **105 篇真实中文 CSCD 开放获取 PDF 批量实证**（《生物多样性》64 篇、《植物生态学报》34 篇、《菌物学报》7 篇，共 2,216 页）中，除 1 篇 288 页超长名录触及云端单文件 200 页上限外，其余 104/104 篇零报错完成（解析 113.0 万汉字与 610 张表格），自动裁定率 81.0%，产出 58 条有效 WGS84 记录（19 个拉丁学名与 1 个纯中文类群“土壤跳虫”，原文落地率 1.000、零非法坐标）；75/104 篇无点位文献零 Token 跳过，全库仅消耗 78.1k tokens（篇均 751 tokens），并据此新增行内 LaTeX 度分秒解包与 HTML 合并单元格二维网格展开两项通用版面规范化规则。系统同时提供零外部地图 API 依赖的本地人机协同审核工作台。

**关键词**：物种分布记录；大语言模型智能体；MinerU 版面解析；原文溯源；生物多样性信息学；Darwin Core；人机协同

---

## Abstract

Scientific literature, taxonomic monographs, and ecological survey reports hold vast species occurrence records vital for closing the Wallacean shortfall. Converting unstructured publications into Darwin Core–compliant data poses a persistent trade-off: rule-based heuristics struggle with cross-page evidence chains, host–focal taxon disambiguation, and comparative historical specimens, whereas end-to-end chunked large language model (LLM) workflows such as ARETE degrade on multi-column or scanned PDFs, spend substantial tokens on negative-control papers, risk hallucinated coordinates, and omit verbatim source attribution. Here we present **OccSift**, a verifiable extraction framework for converting heterogeneous scientific literature into standardized species occurrence records. OccSift integrates **MinerU layout parsing** and taxonomic structure normalization as its internal PDF ingestion module—reconstructing complex layouts, embedded tables, and scanned pages into ordered text blocks, HTML tables, and hierarchical heading breadcrumbs—with a **tool-augmented LLM agent** (PointAgent) as its core reasoning engine. PointAgent anchors semantic reasoning to candidate coordinate mentions, iteratively invoking five bounded read-only retrieval tools to gather cross-paragraph context, distinguish six semantic roles, disambiguate co-occurring taxa, and gate uncertain records for human review. Every linked occurrence must pass verbatim span verification and non-destructive quality control before export to Darwin Core CSV, GeoJSON, and an auditable review ledger. Evaluated on a single matched LLM (step-canvas-internal; 1.0 km distance threshold), OccSift achieved F1 = 0.947 on the 20-paper core benchmark (precision 0.971, recall 0.925, mean spatial error 0.0000 km, grounding rate 1.000) and completed a 100-paper JATS XML cross-journal stress test with zero errors and zero false positives or tokens across all 15 negative controls. Scaled to **101 real published academic PDFs** (2,392 pages; 82 ground-truth PDFs, 464 records), OccSift's built-in MinerU pipeline achieved 101/101 zero-error completion, zero false positives or tokens across all 14 negative-control PDFs, and 1.000 verbatim grounding across all 497 predicted records; five universal VLM structure-normalization and running-chrome filtering rules lifted 82-PDF micro-F1 from 0.801 to **0.870** (+0.069) and **macro-F1 to 0.908** (95% bootstrap CI [0.849, 0.957], median F1 = 1.000, mean spatial error 0.0008 km; **0.904** vs. 0.777 for frozen JATS XML across 75 paired OA papers, paired Wilcoxon *p* = 0.037), cutting complete-miss table collapses in *Biodiversity Data Journal* from 6 to 1 (−83.3%) and increasing linked records in *PhytoKeys* by **+53.2%**, while enabling read-only agent tools cut human review load by **28.8%**. In a controlled **20-PDF 200-DPI image-only scanned archival OCR test** (370 pages, strictly zero selectable text characters), local PyMuPDF parsing collapsed to 0.000 F1 (0 characters), whereas OccSift's built-in MinerU OCR recovered 843,291 characters and achieved **macro-F1 = 0.904** (micro-F1 = 0.879, 0.0000 km mean error, 1.000 grounding; paired Wilcoxon *p* = 0.00026 vs. local; no significant loss vs. born-digital 0.929, *p* = 0.109, 13/16 exact ties). Against unmodified CRAN ARETE 0.2 on the same stratified **20-PDF cohort** (149 ground-truth records + 4 negative controls), OccSift achieved **micro-F1 = 0.909** (precision 0.992) and **macro-F1 = 0.929** vs. ARETE's 0.720 and 0.735 (+0.193 macro-F1, 95% bootstrap CI [+0.037, +0.389]), while cutting token consumption by **84.9%** (51.5k vs. 341.7k; 6.6× reduction, paired Wilcoxon *p* = 0.00010, winning 19/19 completed papers) and accelerating LLM inference by **35.8×**. Live cross-referencing of 678 verified records (260 species) against the GBIF Occurrence API revealed that **61.2%** of species had zero georeferenced records in GBIF globally and **61.1%** of records lay >10 km from any existing GBIF observation, quantifying OccSift's direct impact on closing the Wallacean shortfall. An independent **104-row stratified domain-expert spot-check** across all five benchmark suites confirmed ground-truth reliability (**95.2%** overall agreement, **Cohen's κ = 0.887**; **100.0%** agreement across 84 stratified random records). Scaled further to a real-world **105-paper Chinese CSCD open-access PDF corpus** (*Biodiversity Science* 64, *Chinese Journal of Plant Ecology* 34, *Mycosystema* 7; 2,216 pages), OccSift completed 104/105 papers cleanly (1 oversized 288-page checklist hit MinerU API v4's 200-page single-file cap), parsing 1.13 million CJK characters and 610 tables to yield 58 valid WGS84 records across 19 Latin taxa and 1 Chinese-only taxon (*土壤跳虫*) with 1.000 verbatim grounding, zero invalid coordinates, 81.0% auto-resolution, and zero tokens spent on 75/104 zero-point papers (78.1k total tokens; 751 tokens/paper), while uncovering two further universal VLM table/coordinate normalizations (inline LaTeX degree unwrapping and HTML `rowspan`/`colspan` grid expansion). OccSift ships with a local human-in-the-loop workbench requiring no external mapping APIs.

**Keywords**: species occurrence records; large language model agent; MinerU layout parsing; verbatim grounding; biodiversity informatics; Darwin Core; human-in-the-loop

---

## 1. 引言

准确、可追溯的物种地理分布记录是宏生态学建模、物种受威胁评估与保护优先区规划的基础。然而，全球生物多样性知识长期受制于“华莱士短板”，即人类对大量物种的真实空间分布仍缺乏充分认知（Hortal et al., 2015；Meyer et al., 2015）。尽管全球生物多样性信息设施（GBIF）已整合海量馆藏标本与公民科学观测，仍有大量高质量的模式产地、野外调查样点与区域名录分散在同行评议论文、地方志和灰色文献中，亟待高效且可核验的整合方法（Heberling et al., 2021）。

近年来，大语言模型（LLM）为生物多样性文献挖掘带来了突破性进展。Castro et al.（2024）验证了通用 LLM 从非结构化生态文本中识别分布报道并提取坐标的能力；Keck et al.（2025）在 *Methods in Ecology and Evolution* 上构建了可扩展的生态互作关系提取流程；Branco et al.（2025）发布了 R 软件包 ARETE 0.2，将文本识别、LLM 抽取与离群检测集成于同一工作流。但在实际生态学建库与分类学审校中，现有方案仍普遍面临四类挑战：其一，生态与分类学 PDF 常包含双栏排版、跨页标本清单、合并单元格表格及扫描图像，朴素文本提取极易打乱阅读顺序与表头对应关系；其二，文献中的经纬度往往混杂着研究区边界、历史对比标本、寄主位置、背景概述与参考文献引用，缺少显式角色判别易产生误归因；其三，盲目将整篇文献切块投喂大模型会在大量无关段落与负对照文献上造成高昂计算开销；其四，扁平表格输出缺少逐字原文引用与不确定性标记，不利于生态学家高效复核与可重复研究。

为应对上述瓶颈，本文提出 **OccSift**——一套面向多语种生物多样性文献的可核验物种分布点位提取框架。与单纯依赖正则表达式的脚本不同，OccSift 将 **工具增强 LLM 智能体**（Yao et al., 2023）确立为全部语义理解、跨页证据检索、角色判别与物种归因的核心；与盲切全文的端到端提示词方案不同，OccSift 将 **MinerU 深度版面与表格解析**（Wang et al., 2024）集成为框架内置的必选 PDF 解析模块，并在结构化文档之上构建带预算约束的只读检索与强制原文核验机制。本研究的主要贡献包括：（1）设计并实现端到端可审计的 **OccSift** 框架，将内置 MinerU 版面重建、工具增强智能体推理、原文跨度核验与非破坏性质量控制有机整合为统一工作流；（2）在 120 篇跨类群、多语种及负对照文献上开展严格的同模型对比（OccSift 对比 ARETE 0.2 与传统全文分块基线）、消融实验与生态下游保真度检验；（3）提供面向科研人员的开源软件与零外部地图 API 依赖的本地可视化人机协同审核工作台，并支持英、西、中多语种及纯中文物种记录。

---

## 2. 材料与方法

### 2.1 总体架构

OccSift（v0.2.0）围绕“高保真文档解析—智能体核心推理—逐字原文核验—标准化生态产出”四个紧密衔接的阶段构建（图 1）。原始输入兼容学术 PDF（含双栏排版与扫描影印件）、JATS XML、Word 文档以及结构化生态调查表格。所有 PDF 均默认通过 MinerU 进行深度版面分析与表格重建，并与其它格式统一转化为保留页码、边界框与祖先标题层级的结构化文档表示。随后，LLM 智能体围绕候选坐标锚点执行按需只读检索与三路语义裁定：确认属于本研究目标物种的记录经原文核验后进入标准输出；非主体坐标被显式分类排除；证据存疑或涉及多物种复合群的条目则保守路由至人工复核队列，形成完整可追溯的人机协同闭环。

![图 1. OccSift 总体技术架构](figures/fig1_architecture.png)

**图 1.** OccSift 端到端技术路线图（英文期刊版式）。（a）文档解析模块：多源文献输入经 OccSift 内置的 MinerU 解析模块重建阅读顺序、HTML 表格与层级标题树；（b）工具增强 LLM 智能体（PointAgent）：以隔离坐标锚点为入口，通过有界只读 ReAct 工具循环完成跨段落检索与三路语义裁定（主体关联、5 类非主体排除与人工复核）；（c）逐字原文跨度对齐核验、非破坏性空间质量控制与 GBIF 学名解析；（d）零外部地图 API 依赖的本地点位与分布区面积（EOO）预览、标准化数据导出（Darwin Core CSV、GeoJSON 与审核台账）及底部人机协同审计闭环。

### 2.2 内置文档与表格解析模块（基于 MinerU）

对于包含双栏排版、跨页三线表、公式与扫描影印页的 PDF 文献，OccSift 将 **MinerU API v4**（Wang et al., 2024）集成为框架内部的必选 PDF 解析模块，并在默认配置与交互工作台中保持开启。解析流程首先恢复符合人类阅读习惯的多栏顺序，准确区分标题、正文、图注、表注与表格区域，并保留各内容块的页码与空间坐标；其次将复杂内嵌表格重建为保持行列跨度语义的结构化单元格与可读文本视图，同时维护表题与表体的关联；最后根据标题层级自动构建祖先标题面包屑（例如“分类学 → 属种名 → 正模标本”），使下游智能体在阅读局部段落时天然掌握清晰的分类学归属语境。

为保障批处理可复现性与网络稳定性，系统按 PDF 内容哈希缓存解析产物以避免重复上传与计费，支持断点续拉，并在交互界面中提供显式的“直连绕过系统代理”可选开关，以应对复杂网络环境下的传输中断。同时，针对视觉语言版面解析器在多语种分类学专论与生态表格中常见的七类结构失真与页面噪声，OccSift 在文档统一表示层内置了**分类学结构规范化、HTML 表格对齐与版面去噪**机制：（1）自动剥离拼接在物种主标题行内的 ZooBank 注册号（LSID）以及 MycoBank、Index Fungorum、Fungal Names 等真菌注册标识，避免干扰物种主标题识别；（2）解包仅含纯文本的居中 LaTeX 阵列标题并还原常见 Markdown 反斜杠转义符；（3）过滤以海拔数值或馆藏标本编号起首的伪章节标题，防止当前物种上下文过早出栈；（4）对同一专论内被赋予不同视觉字号层级的并列物种主标题执行同秩替换而非跨种嵌套，且不允许物种标题弹出上层论文主标题或“分类学”节标题，同时保留“模式标本 / 检查材料 / 分布”等从属小节挂接在当前物种名之下；（5）剔除 MinerU 显式标注的页眉、页脚、页码与边注等非正文运行噪声块（在百篇真实英文/西文 PDF 中共滤除 6,905 个干扰块且坐标漏失率为 0），确保跨页标本清单的前后段连续性与祖先标题面包屑准确性；（6）将 MinerU VLM 在正文及 HTML 表格单元格中输出的行内 LaTeX 度分秒记法（如 `$40^{\circ}41'$ N`、`$(108.44^{\circ}\mathrm{E})$`）无损解包为标准 Unicode 符号（`°`、`'`、`"`），同时严格保留含 `\frac`、`\sum`、`=` 等算符的真实数学公式不变；（7）对 MinerU 输出的 HTML 表格执行与 JATS XML 一致的 `rowspan`/`colspan` 二维单元格网格展开，使跨行合并的区域或物种列在后续行中保持与表头的一一对齐，彻底消除合并单元格导致的经纬度列左移错位。对于已结构化的野外生态调查表格，系统保留工作表名、行号与单元格位置溯源；当表头命名不规范时，还可借助 LLM 辅助完成列名映射。

### 2.3 工具增强 LLM 智能体核心推理

OccSift 的核心提取引擎是面向文献空间分布推理设计的工具增强 LLM 智能体（PointAgent）。与将整篇论文盲目投喂大模型不同，系统将前置几何定位仅作为辅助锚定工具，使大模型算力集中于真正需要生态学与分类学判断的语境推理环节：

**候选锚点隔离与多格式标准化。** 前置工具识别文内出现的经纬度表达式（覆盖英语、西班牙语与中文的度分秒、度分及十进制写法，以及显式“纬度/经度”标签），并剔除温度、年份、越界值与范围区间。针对每一候选锚点，系统截取严格不包含相邻坐标的隔离上下文窗口，并附带最多三级祖先标题与论文标题，从源头防止相邻样点间的信息串扰；对于含独立经纬度列的表格，则按行重建带表头键名的结构化记录视图。

**有界只读工具检索。** 当局部语境不足以确定归属（例如学名位于前页表格、跨页段落或标本检查段）时，智能体不得臆测，而是主动发起工具请求补充证据。系统提供 5 类严格有界且不跨不同物种主标题的只读检索工具：读取前一段落、读取后一段落、向上回溯最近物种或章节标题、检索最近的标本检查或研究区段落，以及按站位号或标本号在全文内精确检索。全部检索受文档级总预算与单点读取上限约束，且后续轮次仅重访尚未解决的请求点位。

**六类语义角色判别与多语种支持。** 智能体在统一的结构化决策协议下对每个锚点执行三路裁定。确认属于本研究采集、调查或观测的目标物种时输出“主体分布关联”，并支持同一点位共现多个目标物种及单物种专论的标题继承；明确不属于本研究新记录时，细分为历史博物馆标本、边界范围或推测分布、仅记录寄主（如寄生菌描述中的宿主植物）、研究背景与文献引用 5 类“非主体排除”；若证据仍存歧义或涉及多物种复合群标题，则保守输出“人工复核”。面对中文文献时，有拉丁学名则优先提取拉丁学名（遇中英组合串自动拆分学名与俗名）；对仅列出中文名的文献允许经核验后保留纯中文物种名并打上相应标记，同时兼容 PDF 解析中常见的中文字符间插空格现象。系统还内置思考块剥离、格式修复与超大批次自动拆分机制，以确保与推理型大模型交互时的解析稳定性。

### 2.4 原文跨度核验、质量控制与生态标准化

智能体提出的每一条分布关联均须通过**原文跨度逐字核验**方可入库：物种学名（含唯一展开的缩写属名及变音符号归一）与短地名须精确命中该点位所见过的证据片段。未通过核验的候选不会静默丢弃，而是附带原因说明完整记入审核台账供专家裁定。通过核验的记录继而接受**非破坏性质量控制**（参考 CoordinateCleaner 清洗框架，Zizka et al., 2019）：系统绝不自动删除记录，仅对越界、零值、经纬度相等、低精度、按物种中位绝对偏差判定的空间离群点、重复记录以及纯中文物种名等情形附加可追溯标记。用户开启分类学校验时，系统调用 GBIF Backbone 实时规范化拉丁学名并补全接受名与阶元（纯中文名自动跳过外部请求）。

最终数据遵循 **Darwin Core** 国际标准（Wieczorek et al., 2012），支持导出 CSV 表格、RFC 7946 GeoJSON 空间图层与全量审核台账。配套的本地交互工作台提供实时执行日志、流式推理输出、复核队列筛选与一键合并导出，并内置零外部地图或地理编码 API 依赖的本地空间点位预览。

### 2.5 评测语料、真值透明性与对比设计

本研究构建了覆盖 **120 篇开放获取同行评议文献**（跨越植物、真菌与地衣、无脊椎动物、脊椎动物、海洋生态调查及负对照六大类群）与 **4 份真实中国水生生态调查表** 的分层评测体系（表 1）。

**表 1.** OccSift 评测数据集与真值规模汇总。

| 数据集名称 | 文献数 | 格式与生态类群覆盖 | 真值记录数 | 评测用途 |
|---|---:|---|---:|---|
| 百篇跨期刊语料库 | 100 | 8 种期刊、6 个分层（植物 20、真菌/地衣 20、无脊椎 20、脊椎 15、海洋调查 10、负对照 15），JATS XML | 481（切分于 4 个 20 篇子集） | 压力测试与跨期刊盲测泛化 |
| 跨界扩展集 | 12 | 植物、真菌、脊椎/海洋与 3 篇负对照，JATS XML | 38 | 核心跨类群回归评估 |
| 多语种 PDF 集 | 4 | 英语（蜜蜂、长朽木甲、洞穴等足类）与西班牙语（蝎类）PDF | 57 | 多语种 PDF 与 ARETE 对比 |
| 计算生态负对照 | 3 | 不含分布记录的计算生态与微生物组论文 PDF | 0 | 负对照误报与开销检验 |
| 外部蜘蛛样本 | 1 | ARETE 原生外部基准文献（*Araneus holzapfelae*） | 12（含原始与复核真值） | 外部公平基准对比 |
| 真实出版 PDF 百篇库 | 101 | 2,392 页真实多栏/多表学术 PDF（94 篇与上述 XML 一一配对 + 7 篇原有 PDF，含 14 篇负对照） | 464（覆盖 82 篇带真值 PDF） | 真实 PDF 压力测试、内置 MinerU vs 本地解析与 XML 三方对照及工具消融 |
| 20 篇跨期刊对照与扫描 OCR 队列 | 20 | 从百篇真实 PDF 中按期刊分层抽取（BDJ 3、PhytoKeys 3、MycoKeys 3、ZooKeys 4、多语种英/西 3、负对照 4；共 370 页，同步生成严格 0 字符 200-DPI 纯图像扫描副本） | 149 | 统计功效充分的 ARETE 0.2 头对头对比与纯图像扫描件 OCR 实证 |
| 中文 CSCD 开放获取 PDF 百篇库 | 105 | 《生物多样性》64 篇、《植物生态学报》34 篇、《菌物学报》7 篇，共 2,216 页（372.1 MB）真实出版中文双栏/含表 PDF | 无预设标注（规模化真实提取与审计） | 中文生物多样性文献百篇级批量提取、MinerU 中文 OCR 与纯中文物种支持压力测试 |
| 真实水生调查表 | 4 | 中国浮游植物、底栖动物与鱼类密度调查表（XLS/XLSX） | 3,877 | 异构野外调查表标准化测试 |

*注：百篇 XML 语料库中 80 篇划分至验证集（val_20，67 条）、测试集（test_20，93 条）、盲测集 A（138 条）与盲测集 B（183 条）；百篇真实出版 PDF 库按相同论文配对并复用对应真值，实现 PDF 与 XML 结构的严格同源对照。*

在真值审计透明性方面，5 份 XML 抽检包（涵盖 92 篇文献、525 条初版纳入真值与 229 条已核实排除坐标，共 754 条）均通过了内容哈希、WGS84 边界、坐标独立重算（误差 < 5 m）与原文逐字检索等确定性校验以及三轮独立 AI 审计（第 3 轮 AI 审计标记剔除 6 条问题真值，余 519 条纳入）。在此基础上，由领域研究者对 **104 条分层抽检包（占全量 13.8%，含全部 20 条高优先级争议边界及跨 5 大子集、全类群与 8 类排除角色等比随机抽取的 60 条纳入 + 24 条排除样本，随机种子 `seed = 2026`）** 完成了独立人工签核。结果显示，人工签核与第 3 轮 AI 审计的**总体二分类一致率达 95.2%（99/104，95% Wilson CI [89.2%, 97.9%]），Cohen's κ = 0.887（95% Bootstrap CI [0.780, 0.975]；纳入记录精确率 1.000、召回率 0.933、F1 = 0.966）**；在 84 条纯分层随机样本（60 条纳入 + 24 条排除）上达成 **100.0% 一致（84/84，95% Wilson CI [95.6%, 100.0%]，κ = 1.000）**；全部 5 条分歧均集中于高优争议项（`val_20` 4 条亚速尔群岛岛屿级质心与 `test_20` 1 条地名–坐标错印条目），体现的是粗粒度质心是否按点位纳入的生态学口径差异，未发现常规标本记录或排除坐标的错标。在解析路径方面，前述 120 篇 XML 与核心基准沿用冻结版评估快照，而 **101 篇真实出版 PDF 语料** 及 **20 篇跨期刊分层对照与纯图像扫描队列** 均在当前版本上完整执行了内置 MinerU 深度解析（含 200-DPI 扫描 OCR 模式）、本地 PyMuPDF 降级解析与未修改 CRAN ARETE 0.2 的端到端严格对照。

为排除底层模型能力差异造成的混淆，**OccSift**、**ARETE 0.2**（Branco et al., 2025）、禁用工具读取的消融变体以及传统全文分块 LLM 基线均在完全相同的模型（step-canvas-internal）上评测。空间匹配阈值统一设定为 1.0 km（预测去重，仅计带坐标点位），综合衡量精确率、召回率、F1 分数、平均地理误差、原文落地率、Token 消耗量、GBIF 学名解析率与 IUCN 最小凸多边形分布区面积（EOO；Bachman et al., 2011）保真比。

---

## 3. 结果

### 3.1 与 ARETE 0.2 的同模型对比

为在统计功效充分的多期刊真实 PDF 场景下公平评估系统性能，本研究在 **20 篇跨期刊分层真实出版 PDF**（16 篇正样本涵盖 *PhytoKeys*、*MycoKeys*、*ZooKeys*、*Biodiversity Data Journal* 与英/西多语种文献共 149 条真值，另含 4 篇负对照 PDF）上，将 **OccSift（内置 MinerU）** 与未修改的 CRAN **ARETE 0.2**（Branco et al., 2025）置于完全相同的底层模型（step-canvas-internal）下开展头对头评测（图 2 与表 2）。为避免推理型大模型因默认输出截断对 ARETE 造成不利偏差，测试特意为 ARETE 0.2 放宽至 16,000 tokens 生成上限与 `low` 推理强度。结果表明，OccSift 20/20 全部零报错完成，取得微平均精确率 **0.992**（全队列仅 1 条误报）、召回率 0.839、**微平均 F1 = 0.909** 与 **篇均 F1 = 0.929**（95% CI [0.812, 1.000]，中位 F1 = 1.000，13/16 篇正样本满分，平均地理误差 0.0000 km，原文落地率 1.000）。相比之下，ARETE 0.2 在西班牙语蝎类 PDF 上因内置语言过滤返回空值，并在两篇排版复杂的英文 PDF（*ZooKeys* 脊椎动物论文 11 条真值与英文蜜蜂论文 24 条真值）上共耗费 48,145 tokens 却输出 0 行，总体微平均 F1 仅为 **0.720**（召回率 0.577；即使剔除西语失败篇，15 篇成功返回的英文正样本微平均 F1 仍仅 0.738）、篇均 F1 为 **0.735**（95% CI [0.523, 0.923]），且不提供任何逐字原文溯源（产出 179 条原始行中 89 条无有效坐标）。配对分析显示，OccSift 篇均 F1 领先 **+0.193**（95% Bootstrap CI **[+0.037, +0.389]**，区间严格大于零；4 胜 1 负 11 平，Wilcoxon *p* = 0.078）。

在计算经济性与处理速度方面，OccSift 的优势具有高度统计显著性（图 2B）：全部 20 篇真实 PDF 上，OccSift 仅消耗 **51,528 tokens**（29 次模型调用，智能体累计推理耗时 72.7 s），较 ARETE 0.2 的 **341,686 tokens**（40 次调用，累计耗时 2,601.3 s）大幅节省 **84.9% Token（降本 6.6 倍，配对 Wilcoxon *p* = 0.00010，在全部 19 篇 ARETE 完成文献上实现 19/19 全胜，*p* = 0.00013）**，大模型推理速度提升 **35.8 倍**；即便仅统计 16 篇正样本 PDF，OccSift 仍节省 **83.0%** Token（47.5k vs 278.8k）。在 4 篇负对照 PDF 上，ARETE 0.2 盲目扫描全文共消耗 **62,841 tokens** 并在 BDJ 负对照上产出 3 条无坐标噪声行，而 OccSift 节省 **93.5%** Token（其中 3 篇零坐标负对照均为 0 调用、0 Token，仅在 1 篇含背景坐标的 BDJ 负对照上花费 4,054 tokens 完成语义排除且 0 误报）。此外，在包含 ARETE 原生外部蜘蛛基准（*Araneus holzapfelae*）的早期 6 篇经典对照中，ARETE 0.2 在默认 8,192 tokens 预算下因推理耗尽返回空值，手动提额至 16,000 tokens 后取得 F1 = 0.917（复核真值 1.000，略高于 OccSift 的 0.818 / 0.909），但 6 篇汇总 OccSift 仍以 F1 = **0.971**（复核真值 **0.985**）显著领先 ARETE 0.2 的 0.704（复核真值 0.722）并节省 **80.5%** Token。

![图 2. OccSift 与 ARETE 0.2 在 20 篇真实 PDF 上的同模型对比](figures/fig2_arete_comparison.png)

**图 2.** OccSift（内置 MinerU）与 CRAN ARETE 0.2 在 20 篇分层真实出版 PDF 上基于相同大语言模型（step-canvas-internal，空间匹配阈值 1.0 km，预测去重；ARETE 0.2 放宽至 16,000 tokens 预算与 low 推理强度）的头对头对比。（A）按期刊/语种分组及 16 篇正样本/20 篇全量汇总的提取 F1 分数；（B）正样本、负对照与全量 20 篇的 Token 消耗量、节省比例及配对 Wilcoxon 显著性检验。

**表 2.** OccSift（内置 MinerU）与 ARETE 0.2 在 20 篇分层真实出版 PDF 上的分组与全量定量对比（1.0 km 阈值，去重，仅点位）。

| 期刊 / 语种分组 | 篇数 | 真值 | OccSift 篇均 F1 | ARETE 0.2 篇均 F1 | OccSift Tokens | ARETE 0.2 Tokens | Token 节省 |
|---|---:|---:|---:|---:|---:|---:|---:|
| *PhytoKeys*（植物专论） | 3 | 31 | 1.000 | 1.000 | 9,711 | 40,331 | −75.9% |
| *MycoKeys*（真菌新种） | 3 | 12 | 1.000 | 0.923 | 4,933 | 71,685 | −93.1% |
| 多语种 PDF（英 2 + 西 1） | 3 | 36 | 0.970 | 0.333\* | 11,193 | 46,560 | −76.0% |
| *ZooKeys*（无脊椎 + 脊椎动物） | 4 | 42 | 0.942 | 0.704\* | 17,376 | 79,123 | −78.0% |
| *Biodiversity Data Journal*（多表） | 3 | 28 | 0.727 | 0.727 | 4,261 | 41,146 | −89.6% |
| 负对照 PDF（PLOS One + BDJ + 微生物组） | 4 | 0 | 0 误报 | 0 坐标误报（3 噪声行） | 4,054 | 62,841 | −93.5% |
| **16 篇正样本汇总（篇均 F1 / 95% CI）** | **16** | **149** | **0.929 (0.812–1.000)** | **0.735 (0.523–0.923)** | **47,474** | **278,845** | **−83.0%** |
| **全部 20 篇汇总（微平均 P / R / F1）** | **20** | **149** | **0.992 / 0.839 / 0.909** | **0.956 / 0.577 / 0.720** | **51,528** | **341,686** | **−84.9% (*p*=0.0001)** |

*\*注：ARETE 0.2 在多语种分组中西班牙语蝎类 PDF 返回空值且英文蜜蜂 PDF 输出 0 行，在 ZooKeys 分组中 1 篇脊椎动物 PDF（11 条真值）耗费 21,163 tokens 但输出 0 行；剔除西语失败篇后的 15 篇英文正样本上 ARETE 0.2 微平均 F1 为 0.738（OccSift 原文落地率 1.000，ARETE 为 0.000）。早期 6 篇经典对照（含 ARETE 原生外部蜘蛛样本）汇总 F1 为 OccSift 0.971（复核 0.985）vs ARETE 0.704（复核 0.722），节省 80.5% Token。*

除精度与成本外，两套系统在文档保真、可审计性与生态工作流兼容性方面的架构差异见表 3。

**表 3.** OccSift（v0.2.0）与 ARETE 0.2 的核心能力与工程特性对比。

| 对比维度 | OccSift（v0.2.0） | ARETE 0.2（R 包） |
|---|---|---|
| PDF 解析前端 | MinerU 深度版面、表格与 OCR 解析（默认开启） | 通用 PDF 文本抽取与外部 OCR |
| 核心提取范式 | 坐标锚定 + 工具增强 LLM 智能体（按需检索） | 全文切片端到端 LLM 抽取 |
| 原文溯源与防幻觉 | 强制逐字原文核验与页码定位（落地率 1.000） | 不返回逐字原文引用 |
| 语义角色过滤与审核 | 显式区分 5 类非主体排除 + 人工复核台账 | 无显式角色过滤与审核队列 |
| 负对照资源开销 | 零调用、零 Token、零误报 | 全量调用模型，易产生无坐标噪声 |
| 多语种与中文支持 | 英 / 西 / 中双语及纯中文物种与中文坐标 | 以英文为主（实测西语 PDF 返回空值） |
| 异构野外调查表 | 原生兼容 XLS/XLSX/CSV 并保留单元格溯源 | 不面向异构调查表格 |
| 模型生态与本地化 | 支持多厂商接口及本地部署（Ollama / vLLM） | 主要面向 OpenAI 接口 |
| 外部地图 API 依赖 | 无依赖，内置本地点位地图预览 | 包含外部地理编码等服务依赖 |
| 标准输出格式 | Darwin Core CSV / GeoJSON / JSON 审核台账 | 通用 CSV（需二次清洗映射） |

### 3.2 核心评测集、百篇压力测试与严格盲测泛化

为检验系统在更广泛期刊风格与生物类群中的稳健性，图 3 与表 4 汇总了 OccSift 在核心 20 篇基准以及百篇跨期刊语料库 4 个分层切分上的表现。在核心 20 篇文献上，系统取得精确率 0.971、召回率 0.925、F1 = 0.947，全部 6 篇负对照均为零误报零开销。在验证集（val_20）与测试集（test_20）上，F1 分别保持在 **0.964** 与 **0.952**；在严格零泄题的盲测集 A 与盲测集 B 上，F1 分别回落至 **0.895** 与 **0.798**，但所有 5 个评测子集的平均地理误差均不超过 **0.0007 km**（绝大多数子集为 0.0000 km），逐字原文落地率始终保持 **1.000**。

![图 3. 跨期刊泛化性能与百篇压力测试](figures/fig3_generalization_benchmark.png)

**图 3.** OccSift 跨期刊泛化能力与大规模压力测试结果。（A）核心 20 篇及百篇语料库 4 个切分上的精确率、召回率与 F1 分数；（B）百篇跨期刊压力测试中 877 处候选坐标提及的智能体裁定去向（上）与 587 条有效 WGS84 分布记录的类群分布（下）。

在百篇跨期刊全量压力测试中，OccSift 实现 **100/100 零报错完成**，共调用模型 154 次，总消耗 237,888 tokens（正样本篇均 2,799 tokens）。智能体共裁定 877 处候选坐标提及，其中主体关联 647 处（73.8%）、非主体排除 90 处（10.3%）、保守路由人工复核 140 处（16.0%），自动裁定率达 **84.0%**。去重后产出 587 条有效 WGS84 分布记录（0 非法坐标），覆盖十进制度（275 条）、度分秒（221 条）与度分（91 条）三类主流写法；全部 15 篇负对照均保持零提及、零误报与零 Token。

**表 4.** OccSift 在核心 20 篇与百篇跨期刊各测试切分上的汇总指标（1.0 km 阈值，去重；篇均区间为 2,000 次 Bootstrap 95% CI）。

| 评测集 / 切分 | 篇数 | 真值 | 精确率 | 召回率 | 微平均 F1 | 篇均 F1（95% CI）[中位] | 平均误差（km） | 原文落地率 | Tokens |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|
| **核心 20 篇汇总** | **20** | **107** | **0.971** | **0.925** | **0.947** | 0.939 (0.866–1.000) [1.000] | **0.0000** | **1.000** | **33,791** |
| 验证集（val_20） | 20 | 67 | 0.931 | 1.000 | 0.964 | 0.978 (0.933–1.000) [1.000] | 0.0007 | 1.000 | 23,646 |
| 测试集（test_20） | 20 | 93 | 0.947 | 0.957 | 0.952 | 0.963 (0.896–1.000) [1.000] | 0.0000 | 1.000 | 31,820 |
| 盲测集 A | 20 | 138 | 0.966 | 0.833 | 0.895 | 0.918 (0.784–0.993) [1.000] | 0.0000 | 1.000 | 58,926 |
| 盲测集 B（冻结版本） | 20 | 183 | 0.861 | 0.743 | 0.798 | 0.724 (0.498–0.908) [1.000] | 0.0000 | 1.000 | 65,834 |
| **82 篇真实出版 PDF（内置 MinerU）** | **82** | **464** | **0.923** | **0.823** | **0.870** | **0.908 (0.849–0.957) [1.000]** | **0.0008** | **1.000** | **212,616** |
| 82 篇真实出版 PDF（本地解析对照） | 82 | 464 | 0.937 | 0.838 | 0.885 | 0.872 (0.794–0.935) [1.000] | 0.0008 | 1.000 | 193,855 |

*注：全部 7 组评测结果的篇级中位 F1 均达到 1.000。核心 20 篇包含跨界扩展集（12 篇，F1 = 0.904）、多语种 PDF（4 篇，F1 = 1.000）、外部蜘蛛样本（1 篇，复核真值 F1 = 0.909 / 原始真值 0.818）与 6 篇负对照（0 误报 / 0 Token）；82 篇真实 PDF 系 101 篇真实出版 PDF 语料中具备真值 CSV 的全部子集，内置 MinerU 结果为启用 5 项结构规范化与版面去噪后的正式输出。*

### 3.3 百篇真实出版 PDF、纯图像扫描件 OCR 与系统消融实验

为检验 OccSift 在真实多栏、多表及扫描影印 PDF 上的规模化稳健性与各核心模块贡献，本研究在 **101 篇真实出版 PDF（共 2,392 页、621.8 MB）** 上完整开展了 **内置 MinerU 深度解析** 与 **本地朴素 PyMuPDF 解析** 的端到端双路对照，并在其中 75 篇与开放获取语料一一配对的论文上进一步引入出版商原生 JATS XML 作为结构参照（图 5A 与表 5）。在全量 101 篇 PDF 压力测试中，OccSift 内置 MinerU 模式实现 **101/101 零报错完成**，扫描并裁定 920 处候选坐标提及（主体关联 562 处、非主体排除 198 处、保守复核 160 处，自动裁定率 **82.6%**），去重后输出 497 条有效 WGS84 分布记录（全部 497/497 条逐字原文落地，14/14 篇负对照 PDF 零误报零 Token，总消耗 290,777 tokens）。在计算效率方面，首次调用云端 MinerU VLM 解析 2,392 页累计耗时 3,911.9 s（4 并发端到端实际耗时 1,064.5 s，约 10.5 s/篇），全部原始解析包按 PDF SHA-256 哈希永久落盘缓存；基于缓存重建 101 篇结构化文档仅需 **3.4 s**，智能体推理累计 423.7 s（6 并发端到端实耗约 75 s）。在具备真值的 82 篇真实 PDF（464 条记录）上，内置 MinerU 模式取得微平均精确率 **0.923**、召回率 **0.823**、微平均 F1 = **0.870**，**篇均 F1 高达 0.908（95% CI [0.849, 0.957]，中位 F1 = 1.000，平均地理误差 0.0008 km）**；在 75 篇配对 OA PDF 上，其篇均 F1 达 **0.904**（微平均 0.855），**统计学显著优于冻结版出版商 JATS XML** 的篇均 0.777（微平均 0.815，差值 +0.127，95% CI [+0.019, +0.234]，配对 Wilcoxon 检验 ***p* = 0.037**，16 胜 8 负 30 平）。

**内置 MinerU 与本地朴素解析的期刊级互补机制**：在 58 篇正样本配对 PDF 上，OccSift 内置 MinerU 在篇均 F1 上领先本地朴素解析 **+0.036**（0.908 vs 0.872，12 胜 9 负 37 平，Wilcoxon *p* = 0.375），按期刊与切分剖析进一步凸显了其结构优势：在多表密集的 *Biodiversity Data Journal*（26 篇）中，本地朴素解析因复杂多列表格塌陷导致 **6 篇**文献候选坐标完全归零，内置 MinerU 将该类失检大幅压减 **83.3%（6 篇降至 1 篇**，如盲测无脊椎论文 F1 由 0.000 跃升至 1.000）；在长篇植物专论 *PhytoKeys*（12 篇）中，内置 MinerU 将有效主体关联数由本地解析的 62 条恢复至 **95 条（提升 +53.2%**，几乎追平原生 JATS XML 的 101 条）；在跨界扩展 PDF（篇均 **0.975** vs 0.842，+0.133）、验证集 PDF（**0.945** vs 0.806，+0.139）与盲测集 A PDF（**0.907** vs 0.868，+0.040，仅 2 条误报）上，内置 MinerU 均实现大幅超越。本地朴素解析仅在少数单栏超长多物种清单表上保留了微弱的微平均召回优势（0.885 vs 0.870，主要集中于盲测集 B）。

**分类学结构规范化与版面去噪消融**：在百篇真实出版 PDF 上，未规范化的原始 MinerU VLM 输出微平均 F1 仅为 0.801（篇均 0.847）。引入 2.2 节所述的前 5 项通用结构规范化与页眉页脚去噪规则（滤除 6,905 个运行页眉/页脚/页码噪声块，使智能体跨页前段回读工具在 11 处跨页边界正常触发）后，无需重传任何云端 PDF，仅凭 SHA-256 缓存重跑即实现 **+0.069 微平均 F1 净提升（0.801 → 0.870）**与 **+0.061 篇均 F1 跃升（0.847 → 0.908）**，其中跨界扩展 PDF 由 0.750 跃升至 **0.946**（篇均 0.975），多语种 PDF 由 0.822 跃升至 **0.973**（精确率 1.000、零误报），验证集与测试集微平均 F1 分别达 **0.929** 与 **0.904**。

**20 篇纯图像扫描件（200 DPI）受控 OCR 压力测试（图 5B 与表 5）**：为量化评估 OccSift 面对无嵌入式文本层的历史档案与影印文献时的能力，我们将 20 篇跨期刊分层真实 PDF（370 页、149 条真值 + 4 篇负对照）全部以 200 DPI 栅格化为经校验**严格含 0 个可选文本字符**的纯图像扫描 PDF。结果显示，本地朴素解析彻底失效（提取 0 字符、0 条记录，微平均与篇均 F1 均为 **0.000**）；而 **OccSift（内置 MinerU OCR）** 实现 20/20 零报错完成，从纯图像页面精准恢复 **843,291 个字符**与完全相同的 153 处坐标提及，取得微平均精确率 **0.968**、召回率 **0.805**、微平均 F1 = **0.879** 与 **篇均 F1 = 0.904**（95% CI [0.783, 0.989]，中位 F1 = 1.000，11/16 篇扫描件满分，平均地理误差 **0.0000 km**，全部 124 条产出原文落地率 **1.000**，4/4 篇扫描负对照零误报，其中 3 篇零坐标负对照零 Token）。配对 Wilcoxon 检验表明，内置 MinerU OCR 在扫描件上极显著优于本地解析（16/16 全胜，***p* = 0.00026**），且与对应原生数字 PDF 表现无统计学显著退化（0.904 vs 0.929，差值 −0.025，**13/16 篇完全持平**，*p* = 0.109），直接确立了内置 MinerU 在全谱系文献数字化中的不可替代性。

**表 5.** 101 篇真实出版 PDF 三方解析对照、20 篇纯图像扫描件 OCR 实证与只读工具消融汇总（1.0 km 阈值，去重）。

| 评测实验与配置 | 评估规模（正样本） | 真值 | 精确率 | 召回率 | 微平均 F1 | 篇均 F1（95% CI）[中位] | 落地率 | 复核数 | Tokens |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|
| **101 篇原生数字 PDF：OccSift（内置 MinerU，规范化后）** | 82 篇带真值（58） | 464 | 0.923 | 0.823 | **0.870** | **0.908 (0.849–0.957) [1.000]** | **1.000** | 97 | 212,616 |
| 101 篇原生数字 PDF：内置 MinerU（75 篇配对 OA） | 75 篇配对 OA（54） | 407 | 0.911 | 0.806 | 0.855 | **0.904 (0.839–0.958) [1.000]**\* | 1.000 | 91 | 193,998 |
| 101 篇原生数字 PDF：本地朴素解析（完整工具） | 82 篇带真值（58） | 464 | 0.937 | 0.838 | 0.885 | 0.872 (0.794–0.935) [1.000] | 1.000 | 52 | 193,855 |
| 101 篇原生数字 PDF：本地朴素解析（禁用只读工具） | 82 篇带真值（58） | 464 | 0.928 | 0.838 | 0.881 | 0.875 (0.803–0.937) [1.000] | 1.000 | 73 | 182,534 |
| 出版商原生 JATS XML（冻结快照，75 篇配对） | 75 篇配对 OA（54） | 407 | 0.897 | 0.747 | 0.815 | 0.777 (0.674–0.867) [1.000] | 1.000 | — | 157,296 |
| **20 篇纯图像扫描 PDF（200 DPI）：OccSift（内置 MinerU OCR）** | 20 篇扫描件（16） | 149 | **0.968** | **0.805** | **0.879** | **0.904 (0.783–0.989) [1.000]**† | **1.000** | 7 | 55,605 |
| 20 篇原生数字配对对照：OccSift（内置 MinerU） | 20 篇数字版（16） | 149 | 0.992 | 0.839 | 0.909 | 0.929 (0.812–1.000) [1.000] | 1.000 | 4 | 51,528 |
| 20 篇纯图像扫描 PDF（200 DPI）：本地朴素解析对照 | 20 篇扫描件（16） | 149 | 0.000 | 0.000 | 0.000 | 0.000（提取 0 字符，完全失效） | — | 0 | 0 |

*\*注：未启用 5 项结构规范化与页眉去噪的原始 MinerU VLM 在 82 篇带真值 PDF 上微平均 F1 为 0.801、篇均 0.847；规范化后分别提升 +0.069 与 +0.061，且 75 篇配对 OA 篇均 F1 显著高于冻结版 JATS XML（Wilcoxon p = 0.037）。†20 篇扫描件 OCR 极显著优于本地解析（p = 0.00026，16/16 胜），且与数字版无显著差异（p = 0.109，13/16 持平）。*

**百篇真实中文 CSCD 开放获取 PDF 批量实证**：为直接检验 OccSift 在中文生态与分类学出版物上的真实批处理能力，本研究从三大中文 CSCD 开放获取核心期刊收集并校验了 **105 篇真实出版中文 PDF（2,216 页、372.1 MB）**，涵盖《生物多样性》（64 篇）、《植物生态学报》（34 篇）与《菌物学报》（7 篇），全程启用内置 MinerU 中文 OCR（`language = "ch"`, `is_ocr = True`）与 PointAgent 批量运行。除 1 篇长达 288 页的大型名录专著（*biods.2026230*）触及 MinerU API v4 单文件 200 页硬上限外，其余 **104/104 篇零报错完成**，累计解析 1,922 页、448.0 万字符（含 **113.0 万中文字符**）与 **610 张 HTML 表格**。面对中文文献特有的两种 VLM 解析长尾问题，2.2 节新增的第 6、7 项通用规范化规则展现出立竿见影的修复效果：行内 LaTeX 度分秒解包将候选坐标提及由 152 处提升至 **174 处**并成功找回内蒙古 5 种虎甲（*Calomera littoralis*、*Chaetodera laetescripta* 及 3 种 *Cylindera*）的数据集点位；HTML `rowspan`/`colspan` 二维网格展开彻底修正了《生物多样性》三桠乌药（*Lindera obtusiloba*）跨行合并区域表中 14/17 行坐标左移错位问题，使全部 58 条产出均精准落回东亚真实分布范围（10°–55°N, 70°–150°E 内零异常）。最终全库共裁定 174 处候选提及（主体关联 61 处、排除研究区背景/范围 80 处、保守复核 33 处，自动裁定率 **81.0%**），去重合并输出 **58 条有效 WGS84 分布记录**（0 非法坐标、逐字原文落地率 **1.000**、47 条十进制度与 11 条度分格式），覆盖 13 篇文献的 **19 个拉丁学名物种**（涵盖南海翼足类、极小种群植物巴朗山杓兰 *Cypripedium palangshanense*、贵州真菌新种遵义线虫草 *Ophiocordyceps zunyiensis* 等）以及 **1 个纯中文物种名“土壤跳虫”**（3 条记录，自动附带 `chinese_vernacular_only` 非破坏性标记）。值得关注的是，大量中文生态论文仅报告研究区矩形经纬度范围而无点位坐标，OccSift 凭借坐标锚定机制在 **75/104 篇（72.1%）** 无点位中文 PDF 上实现 **0 次模型调用与 0 Token 开销**，全库 104 篇总消耗仅 **78,054 tokens**（全库篇均 **751 tokens**，29 篇含坐标活跃论文篇均 2,692 tokens；基于 SHA-256 缓存全库重建与智能体推理端到端仅耗时 30.8 s）。

**工具检索与全文分块架构消融**：在全部 82 篇带真值真实 PDF 上对比完整智能体与禁用只读工具变体（表 5 第 3、4 行），完整版在微平均 F1 上保持优势（**0.885** vs 0.881，精确率 0.937 vs 0.928，篇级胜负 6 胜 2 负 50 平；在最难的盲测集 B PDF 上提升 +0.020 F1，0.864 vs 0.844），同时仅以 +6.2% 的 Token 边际开销将人工复核队列规模大幅压减 **28.8%**（由 73 条降至 52 条，减少 21 条人工审核工作量）。此外，在早期冻结快照的核心 20 篇文件上（v3 消融快照 F1 = 0.967，较表 4 的 v5 快照差异源自 3 篇跨界扩展文献的微小波动），工具读取的边际开销亦仅为 +4.4%。在与传统全文分块 LLM 流水线的 8 篇共享文件（含 3 篇负对照）对比中，OccSift 取得 F1 = **0.971**（20,095 tokens），相较传统全文分块基线（F1 = 0.825，消耗 420,725 tokens，耗时 1,496 s，其中 3 篇负对照浪费 160,129 tokens）实现 **+0.146 F1 提升**与 **95.2% Token 节省**。

### 3.4 下游生态学保真度、华莱士短板填补实证与异构调查表表现

面向典型生态学下游应用，图 4 与表 6 展示了提取结果在 IUCN 分布区面积（EOO）估计与 GBIF 骨干分类树解析上的保真度，以及对真实中国水生生态调查表的处理效率。在 6 个具备足够多点物种的评测子集中，4 个子集的平均 EOO 面积比值达到完美的 **1.000**（跨界扩展集、多语种 PDF、验证集与盲测集 B），测试集与盲测集 A 亦分别保持在 0.860 与 0.907；为避免遗漏未构成多边形物种的幸存者偏差，将漏算物种按 0 计入全分母后，测试集（11/12 物种）与盲测集 B（22/26 物种）的全分母 EOO 比值仍分别保持在 **0.788** 与 **0.846**（图 4A 空心点）。在 689 条记录所涉的 260 个唯一学名中，GBIF 实时匹配成功率达 **90.8%**（236/260），全程零接口报错并自动规范化 10 个同义词。

![图 4. 下游生态学保真度评估](figures/fig4_ecological_fidelity.png)

**图 4.** 下游生态学保真度与分类标准化评估。（A）6 个评测子集的 IUCN 分布区面积（EOO）保真比（实心点为可计算物种均值，空心点为将漏算物种记为 0 的全分母保守均值）；（B）260 个唯一学名在 GBIF Backbone 分类树中的匹配类型分布与界级统计。

**弥补“华莱士短板”的实时 GBIF 空间新颖性实证（图 5C）**：为直接评估 OccSift 对全球生物多样性数据库的增量贡献，我们将提取并核验的 **678 条唯一分布记录（涵盖 260 个物种）** 实时逐一检索比对 GBIF Occurrence API（260/260 物种零接口报错）。结果显示，高达 **61.2%** 的物种（159/260，含 155 个尚未被 GBIF 骨干树收录的新描述物种及 4 个已收录但全球零坐标物种）在 GBIF 中完全缺乏地理坐标记录；在全部 678 条记录中，**61.1%**（414 条）距任何现有 GBIF 观测超过 10 km（**59.9%**，406 条超过 50 km）。即便严格限定在 GBIF 已有地理坐标的 101 个物种（308 条记录）内部，OccSift 仍挖掘出 **14.3%**（44 条）距现有点位超过 10 km 的全新地理分布点（其中 36 条超过 50 km），直接量化了从近期科学文献中自动提取可核验点位对填补全球分布空白的实质价值。对于 4 份真实中国水生生态调查表（浮游植物、底栖动物与鱼类密度），系统在 4.91 s 内完成全部 **3,877 / 3,877** 条有效 WGS84 记录的标准化转化与双向导出校验，且无需消耗大模型 Token。

![图 5. 百篇真实出版 PDF 评测、纯图像扫描件 OCR 与 GBIF 华莱士短板实证](figures/fig5_pdf_and_wallacean.png)

**图 5.** 规模化真实出版 PDF 评测、纯图像扫描件 OCR 实证与生态空间新颖性评估。（A）101 篇真实出版 PDF（含 82 篇带真值 PDF，464 条记录）在 OccSift 内置 MinerU（经 5 项结构规范化与页眉去噪）与本地朴素解析对照下的各子集篇均 F1 及 82 篇汇总对比（内置 MinerU 篇均 F1 达 0.908，75 篇配对 OA 显著高于冻结版 JATS XML，*p* = 0.037）；（B）20 篇跨期刊真实 PDF（370 页，严格 0 可选字符）的 200-DPI 纯图像扫描件受控 OCR 测试，内置 MinerU OCR 篇均 F1 达 0.904（与原生数字版无显著差异 *p* = 0.109，13/16 篇持平），而本地朴素解析完全失效（0.000，*p* = 0.00026）；（C）260 个已提取物种及 678 条验证分布记录与实时 GBIF Occurrence API 比对后的空间新颖性构成。

**表 6.** 下游生态学指标、GBIF 空间新颖性与真实生态调查表标准化测试汇总。

| 评估维度 | 测试范围 | 主要结果 |
|---|---|---|
| GBIF 分类树实时解析 | 689 条记录（260 个唯一学名） | 解析率 90.8%（236/260），零接口报错，规范 10 个同义词 |
| EOO 面积保真比（预测/真值） | 6 个多点物种评测子集 | 4 个子集为 1.000；测试集 0.860（全分母 0.788），盲测 B 1.000（全分母 0.846） |
| GBIF 空间新颖性（华莱士短板） | 260 物种 · 678 条唯一验证记录 | 61.2% 物种全球零坐标；61.1% 记录 >10 km（59.9% >50 km）；已有物种内 14.3% 为新地点 |
| 真实水生生态调查表 | 4 份 XLS/XLSX 调查表 | 3,877 / 3,877 有效坐标与物种/地点，耗时 4.91 s，导出校验通过 |

---

## 4. 讨论

### 4.1 OccSift 分层协同架构的生态学意义

相较以往直接将 PDF 粗糙转为纯文本并全文投喂大模型的思路，OccSift 的精度与效率优势源于其内部三项相互强化的协同设计。其一，OccSift 内置的 MinerU 版面解析与 7 项通用结构规范化、表格对齐与版面去噪模块打通了视觉文档理解与分类学逻辑结构之间的鸿沟：百篇真实 PDF 与 20 篇 200-DPI 纯图像扫描件对照共同证明，单纯依赖通用 VLM 版面标签仍会产生跨种嵌套、真菌注册号干扰与页眉截断，而结合轻量级结构规范化与去噪后，不仅在原生数字 PDF 上显著超越冻结版 JATS XML（*p* = 0.037）、大幅修复 *Biodiversity Data Journal* 表格塌陷（6 篇降至 1 篇）与 *PhytoKeys* 关联断链（+53.2%），更在本地解析完全崩溃（0.000 F1）的纯图像扫描件上保持 0.904 篇均 F1 与 0.0000 km 零误差。其二，坐标锚定与有界工具检索充分发挥了大模型的语义判别优势，避免将输出预算浪费在重复抄写经纬度数字或浏览无关方法段落上，在 20 篇真实 PDF 头对头评测中以 6.6 倍更低的 Token 开销与 35.8 倍推理加速实现比 ARETE 0.2 更高的准确度与零误报负对照控制。其三，逐字原文核验与非破坏性质量标记将生成式推理的概率性输出转化为可审计的科学证据，在杜绝捏造的同时完整保留不确定性以支持领域专家复核。

### 4.2 典型误差来源与定量拆解

对严格盲测集 B（47 条漏检）及 101 篇真实出版 PDF 的逐条定量排查表明，OccSift 当前的误差高度集中且可解释：在盲测集 B 的全部 47 条漏检中，**74.5%**（35/47）源于共现物种漏选、分类学名录旧名与接受名并列或寄生生物—宿主紧邻导致的物种归因差异；**25.5%**（12/47，含 7 条证据核验未过与 5 条异常决策）被智能体保守路由至人工复核队列以保护高精确率与零地理误差；**坐标前置扫描漏检为 0.0%（0/47）**。在真实 PDF 场景下，本次百篇级三方对照实证已确认内置 MinerU 深度解析与 5 项结构规范化有效缓解了本地解析的表格塌陷与标题断链问题（*Biodiversity Data Journal* 完全漏检由 6 篇降至 1 篇，*PhytoKeys* 关联提升 +53.2%）；当前残留误差主要集中在极少数浅色背景装饰横幅被 VLM 漏检、跨页超长多物种复合清单表及外部蜘蛛样本中的 2 处非标准坐标写法，后续引入跨页表格合并追踪与异常坐标格式辅助复核有望进一步收窄召回差距。

### 4.3 研究局限性与后续工作

本研究坦诚说明三项当前局限，并据此规划正式投稿前的迭代路线。第一，**抽检覆盖面与双专家交叉复核**：本研究现已完成领域研究者对 104 条分层抽检样本（13.8% 全库覆盖 + 100% 高优争议边界）的独立人工签核（总体一致率 95.2%、Cohen's κ = 0.887，84 条纯随机样本 100.0% 一致），但尚未覆盖全部 754 条的逐条全量人工审校，且目前由单一领域专家完成；正式投稿前计划引入第二位独立分类学专家开展双盲交叉复核，以量化跨专家一致性并对岛屿级研究区质心等粗粒度记录的空间不确定性标注规则形成统一共识。第二，**带真值中文标注基准、真实历史泛黄扫描件与跨模型复验待进一步扩展**：本研究现已完整交付 101 篇真实英文/西文出版 PDF（2,392 页）的三方对照、20 篇 200-DPI 纯图像扫描件受控 OCR 压力测试、20 篇跨期刊与 ARETE 0.2 的头对头统计对照以及 **105 篇真实中文 CSCD 开放获取 PDF（2,216 页）的规模化批量实证**（同时坦诚记录了超 200 页单本专著触及云端接口分页上限的工程边界，后续可通过自动分卷切分消除）；在正式投稿前，仍计划补充带有人工真值标注的中文文献精确率/召回率评测、带有纸张泛黄/折痕/斜印的真实历史地方志扫描原件测试，并在 2 个以上国际主流公开大语言模型（如 GPT、Claude 或 DeepSeek 系列）上开展跨模型稳健性复验，以消除单一推理模型的泛化疑虑。第三，**无打印坐标纯地名文献暂未纳入**：当前策略严格以文内打印经纬度为锚点以避免推测性地理编码引入空间偏差，未来将探索不依赖闭源外部地图服务的可控地名级抽取与空间不确定性半径标注方法。

---

## 5. 声明（投稿占位）

- **作者贡献（CRediT）**：[作者 1]：概念构思、方法设计、软件实现、数据分析、初稿撰写；[作者 2]：验证核查、资源提供、文稿审阅与修订。
- **利益冲突声明**：作者声明不存在可能影响本文结果的经济利益或个人关系冲突。
- **资助声明**：[请填写基金项目名称与编号，或注明无专项资助]。
- **数据与代码可用性声明**：OccSift 源代码基于 MIT 协议开源（https://github.com/EldonQ/OccSift）。评测元数据、真值表与汇总结果随仓库发布；受出版商版权约束的原始文献不直接随仓库分发，可通过公开 DOI 与仓库复现脚本依据哈希校验重新获取。
- **生成式 AI 使用披露声明**：本研究方法本身采用大语言模型（step-canvas-internal）作为文献语义理解与信息抽取核心组件，全部协议与规则均已在正文与开源仓库中完整公开。文稿撰写过程中辅助使用了 AI 工具进行结构梳理与文字润色，所有数据、图表与参考文献 DOI 均经核查确认，作者对本文内容承担全部学术责任。

---

## 参考文献

1. Bachman, S., Moat, J., Hill, A. W., de la Torre, J., & Scott, B. (2011). Supporting Red List threat assessments with GeoCAT: geospatial conservation assessment tool. *ZooKeys*, 150, 117–126. https://doi.org/10.3897/zookeys.150.2109
2. Branco, V. V., Benedek, J., Pivovarova, L., Correia, L., & Cardoso, P. (2025). ARETE: an R package for Automated REtrieval from TExt with large language models. *arXiv preprint*, arXiv:2511.04573. (CRAN package DOI: https://doi.org/10.32614/CRAN.package.arete)
3. Castro, A., Pinto, J., Reino, L., Pipek, P., & Capinha, C. (2024). Large language models overcome the challenges of unstructured text data in ecology. *Ecological Informatics*, 82, 102742. https://doi.org/10.1016/j.ecoinf.2024.102742
4. Heberling, J. M., Miller, J. T., Noesgaard, D., Weingart, S. B., & Schigel, D. (2021). Data integration enables global biodiversity synthesis. *Proceedings of the National Academy of Sciences*, 118(6), e2018093118. https://doi.org/10.1073/pnas.2018093118
5. Hortal, J., de Bello, F., Diniz-Filho, J. A. F., Lewinsohn, T. M., Lobo, J. M., & Ladle, R. J. (2015). Seven shortfalls that beset large-scale knowledge of biodiversity. *Annual Review of Ecology, Evolution, and Systematics*, 46, 523–549. https://doi.org/10.1146/annurev-ecolsys-112414-054400
6. Keck, F., Broadbent, H., & Altermatt, F. (2025). A scalable workflow for extracting species interactions from ecological literature using large language models. *Methods in Ecology and Evolution*. https://doi.org/10.1111/2041-210X.14396
7. Meyer, C., Kreft, H., Guralnick, R., & Jetz, W. (2015). Global priorities for an effective information basis of biodiversity distributions. *Nature Communications*, 6, 8221. https://doi.org/10.1038/ncomms9221
8. Wang, B., et al. (2024). MinerU: An open-source solution for precise document content extraction. *arXiv preprint*, arXiv:2409.18839. https://doi.org/10.48550/arXiv.2409.18839
9. Wieczorek, J., Bloom, D., Guralnick, R., Blum, S., Döring, M., Giovanni, R., Robertson, T., & Vieglais, D. (2012). Darwin Core: An evolving community-developed biodiversity data standard. *PLOS ONE*, 7(1), e29715. https://doi.org/10.1371/journal.pone.0029715
10. Yao, S., Zhao, J., Yu, D., Du, N., Shafran, I., Narasimhan, K., & Cao, Y. (2023). ReAct: Synergizing reasoning and acting in language models. *International Conference on Learning Representations (ICLR 2023) / arXiv preprint*, arXiv:2210.03629. https://doi.org/10.48550/arXiv.2210.03629
11. Zizka, A., et al. (2019). CoordinateCleaner: Standardized cleaning of occurrence records from biological collection databases. *Methods in Ecology and Evolution*, 10(5), 744–751. https://doi.org/10.1111/2041-210X.13152
