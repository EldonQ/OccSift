# 原始数据与批量提取工作区 (`data/`)

此目录用于存放接下来下载的论文、文本材料、生态调查表格以及批量提取结果。**所有原始文件与输出文件均已通过 `.gitignore` 忽略，不会被提交到 Git 仓库。**

## 目录说明

```text
data/
├── raw/
│   ├── papers/     # 下载的论文文件（.pdf / .xml / .jats / .docx）
│   ├── texts/      # 纯文本或 Markdown 材料（.txt / .md）
│   └── tables/     # 生态调查表格（.xlsx / .xls / .csv）
└── outputs/        # 批量提取输出（DwC CSV、GeoJSON、JSON、points.json 台账）
```

## 常用批量提取命令

```bash
# 1. 零成本本地坐标扫描（不调用 LLM、不花 Token）
occsift points data/raw --scan-only -o data/outputs/scan_preview

# 2. 使用默认 Step (air-outer / step-canvas-internal) 批量在线提取
occsift points data/raw -o data/outputs/batch_run_01

# 3. 启用 GBIF 学名规范化（仅对拉丁学名发起在线校验，纯中文自动跳过）
occsift points data/raw --resolve-taxonomy -o data/outputs/batch_run_01

# 4. 扫描件 PDF 使用 MinerU 云端 OCR（若代理触发 SSL EOF，可附加 --mineru-bypass-proxy）
occsift points data/raw/papers --mineru --mineru-bypass-proxy -o data/outputs/ocr_run_01

# 5. 启动 Streamlit 可视化提取与人工审核工作台
occsift ui
```

## 注意事项

- 请勿将含版权限制的论文原文、个人数据集或 `.env` 密钥移出忽略范围。
- 如需按批次管理，可在 `data/raw/papers/` 下继续建子目录（`occsift points` 会递归发现全部支持格式）。
