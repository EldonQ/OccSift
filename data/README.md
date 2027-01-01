# 本地数据工作区

将原始资料和提取结果分开放置。`raw/` 和 `outputs/` 内的实际数据由 Git 忽略，迁移项目时请单独备份。

| 位置 | 用途 |
| --- | --- |
| `raw/papers/` | PDF、XML、JATS、DOCX 等原始文献 |
| `raw/texts/` | 纯文本或 Markdown |
| `raw/tables/` | 含采样记录的 XLS、XLSX、CSV |
| `outputs/` | 按批次保存的记录、证据、复核队列和中间结果 |

## 新建批次

例如，把本次文献放进 `data/raw/papers/batch_01/`。只把待处理文件放进批次目录，每个文件使用不同的主文件名。CLI 会递归扫描子目录，清单 `manifest.csv` 也可能被当成调查表读取。

```sh
occsift points data/raw/papers/batch_01 --scan-only -o data/outputs/batch_01_scan
occsift points data/raw/papers/batch_01 -o data/outputs/batch_01
```

第一条命令用本地解析器生成 `scan.json`。第二条会使用已配置的模型做物种归属。扫描件可按需添加 `--mineru`，缓存未命中时会将 PDF 上传至云端。`--resolve-taxonomy` 会请求 GBIF 学名匹配服务。

## 已有资料

- `raw/papers/oa_pdf_corpus/` 和 `raw/papers/zh_oa_corpus/` 是两套独立的 PDF 批次。复算时按各自的 `manifest.csv` 选取文献，保留清单外的原件。
- `outputs/pdf_corpus_eval/`、`scanned_ocr_eval/`、`arete_20_eval/` 和 `zh_oa_batch/` 保存了已有预测和解析结果。新实验请另选输出目录。
- [基准数据](../benchmarks/README.md)保留来源、划分、标注和审核记录。[脚本说明](../scripts/README.md)列出了校验与复算命令。
