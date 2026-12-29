"""Build a concise, publication-grade 104-row stratified human-expert spot-check packet.

Combines:
  - 100% of high-risk / disputed rows across all 5 XML benchmark packets (20 rows:
    all 6 ai_3rd_pass==reject rows, 2 DMS punctuation anomalies, 8 representative
    substantive-adjudication rows, and 4 borderline excluded-coordinate rows).
  - 60 proportional stratified random clean Included rows (seed=2026) across all
    5 suites and taxonomic strata.
  - 24 proportional stratified random Excluded Coordinate rows (seed=2026) across
    all 5 suites and exclusion roles.

Produces:
  - benchmarks/human_spotcheck/expert_spotcheck_104.xlsx (with Excel dropdowns,
    live COUNTIF progress dashboard, frozen panes, wrapped quotes, and zero
    pre-filled human_signoff cells so provenance remains 100% authentic).
  - benchmarks/human_spotcheck/triage_brief.md (2-minute Chinese forensic brief
    explaining each of the 20 priority rows for rapid domain-expert review).
"""

from __future__ import annotations

import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "benchmarks" / "human_spotcheck"
XLSX_OUT = OUT_DIR / "expert_spotcheck_104.xlsx"
BRIEF_OUT = OUT_DIR / "triage_brief.md"
META_OUT = OUT_DIR / "sampling_manifest.json"

SEED = 2026
N_CLEAN_INC = 60
N_CLEAN_EXC = 24

SUITES: list[tuple[str, Path]] = [
    ("val_20", ROOT / "benchmarks/datasets/oa_corpus_100/splits/val_20/spotcheck_packet.xlsx"),
    ("test_20", ROOT / "benchmarks/datasets/oa_corpus_100/splits/test_20/spotcheck_packet.xlsx"),
    ("blind_a_20", ROOT / "benchmarks/datasets/oa_corpus_100/splits/blind_a_20/spotcheck_packet.xlsx"),
    ("blind_b_20", ROOT / "benchmarks/datasets/oa_corpus_100/splits/blind_b_20/spotcheck_packet.xlsx"),
    ("oa_expanded", ROOT / "benchmarks/datasets/oa_expanded/spotcheck_packet.xlsx"),
]

# Explicit 20 high-priority rows identified by full 754-row forensic scan
# Tuple: (suite, sheet, excel_row, risk_category, expert_focus_zh)
PRIORITY_SPECS: list[tuple[str, str, int, str, str]] = [
    # --- 1. All 6 ai_3rd_pass == reject rows ---
    ("val_20", "Included_Records_Review", 69, "AI第3轮否决·研究区岛屿质心",
     "Graciosa 岛研究区概述坐标而非具体繁殖群/巢位点；请确认应选 reject（赞同剔除）还是 accept（保留）。"),
    ("val_20", "Included_Records_Review", 70, "AI第3轮否决·研究区岛屿质心",
     "Terceira 岛研究区概述坐标而非具体繁殖群/巢位点；请确认应选 reject（赞同剔除）还是 accept（保留）。"),
    ("val_20", "Included_Records_Review", 71, "AI第3轮否决·研究区岛屿质心",
     "Pico 岛研究区概述坐标而非具体繁殖群/巢位点；请确认应选 reject（赞同剔除）还是 accept（保留）。"),
    ("val_20", "Included_Records_Review", 72, "AI第3轮否决·研究区岛屿质心",
     "Faial 岛研究区概述坐标而非具体繁殖群/巢位点；请确认应选 reject（赞同剔除）还是 accept（保留）。"),
    ("test_20", "Included_Records_Review", 18, "AI第3轮否决·原文地名坐标矛盾",
     "原文地名与 120.34°E, 36.06°N 存在自相矛盾（疑为作者印刷错位）；请核对引文确认 reject 或 edit。"),
    ("blind_b_20", "Included_Records_Review", 4, "AI第3轮否决·1993历史正模标本",
     "Poa akmanii 系引自 1997 年旧文献的 1993 年历史正模（本文仅测序地模标本）；请确认应 reject。"),
    # --- 2. 2 DMS punctuation anomalies (single-quote seconds) ---
    ("blind_b_20", "Included_Records_Review", 25, "坐标格式边界·单引号代秒符",
     "原文写为 28°48'31'N, 110°15'43'E（秒用单引号），真值按度分秒折算为 28.808611, 110.261944；请确认折算正确选 accept。"),
    ("blind_b_20", "Included_Records_Review", 28, "坐标格式边界·单引号代秒符",
     "原文写为 28°39'43'N, 110°4'26''E，真值按度分秒折算为 28.661944, 110.073889；请确认折算正确选 accept。"),
    # --- 3. 8 Representative rows from all 4 substantive adjudication clusters ---
    ("blind_a_20", "Included_Records_Review", 125, "实质裁定·畸形DMS筛除后有效点",
     "该文含 3 处物理非法 DMS（分/秒≥60）已排除，本条为同种有效正/副模坐标；请确认 accept。"),
    ("blind_a_20", "Included_Records_Review", 126, "实质裁定·畸形DMS筛除后有效点",
     "同文另一条有效副模坐标，用于交叉确认有效记录与非法 DMS 拆分边界无误。"),
    ("blind_b_20", "Included_Records_Review", 5, "实质裁定·野生模式/变种归属",
     "Poa 论文中经原文核查纳入的野生标本点位；请确认属于本文有效观测选 accept。"),
    ("blind_b_20", "Included_Records_Review", 6, "实质裁定·野生模式/变种归属",
     "Poa 论文另一处野生采集点位，核查其与前述历史正模（行 4）的区隔是否合理。"),
    ("blind_b_20", "Included_Records_Review", 59, "实质裁定·害虫寄主同步实地记录",
     "Hyblaea puera 在野外调查样点被明确记录为实测寄主害虫而非泛泛提及；请确认纳入目标物种是否合理。"),
    ("blind_b_20", "Included_Records_Review", 60, "实质裁定·害虫寄主同步实地记录",
     "同文另一调查样点，交叉确认寄主害虫作为野外实测记录纳入规则的一致性。"),
    ("blind_b_20", "Included_Records_Review", 115, "实质裁定·同物异名归并判定",
     "原文 Remarks 明确将 Gobio multipunctatus 视为 Gobio acutipinnatus 次异名；请核对本条学名归属是否准确。"),
    ("blind_b_20", "Included_Records_Review", 116, "实质裁定·同物异名归并判定",
     "同鱼类分类修订文献另一有效采样点，确认同物异名处理规则在全篇保持一致。"),
    # --- 4. 4 Borderline Excluded-Coordinate Audit rows ---
    ("blind_a_20", "Excluded_Coordinates_Audit", 31, "排除核查·物理非法DMS(127°93')",
     "纬度/经度出现 127°93'49.8\"E（分≥60 物理不可能）；请确认排除合理选 accept。"),
    ("test_20", "Excluded_Coordinates_Audit", 13, "排除核查·1942遗失馆藏标本",
     "1942 年遗失馆藏标本 CAS-SU(ICH)-40091（初标 A=historical, B=reference）；请确认应排除选 accept。"),
    ("oa_expanded", "Excluded_Coordinates_Audit", 16, "排除核查·仅寄主无目标种",
     "未定种蜚蠊寄主坐标（host_association，初标 A/B 仅单侧标注）；请确认排除合理选 accept。"),
    ("blind_b_20", "Excluded_Coordinates_Audit", 3, "排除核查·无目标物种陷阱站位",
     "节肢动物 SLAM 诱捕站位坐标，原文未关联植物/具体目标种；请确认按背景样点排除选 accept。"),
]


def load_packet_rows(suite: str, path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    wb = openpyxl.load_workbook(path, data_only=True)
    inc_out: list[dict[str, Any]] = []
    exc_out: list[dict[str, Any]] = []

    ws_i = wb["Included_Records_Review"]
    rows_i = list(ws_i.iter_rows(values_only=True))
    hdr_i = [str(x or "").strip() for x in rows_i[0]]
    for rnum, r in enumerate(rows_i[1:], 2):
        if not r or all(x is None or str(x).strip() == "" for x in r):
            continue
        d = {hdr_i[i]: (r[i] if i < len(r) else None) for i in range(len(hdr_i))}
        d["_suite"] = suite
        d["_sheet"] = "Included_Records_Review"
        d["_excel_row"] = rnum
        d["_stratum"] = str(d.get("stratum") or d.get("group") or "unknown").strip()
        inc_out.append(d)

    ws_e = wb["Excluded_Coordinates_Audit"]
    rows_e = list(ws_e.iter_rows(values_only=True))
    hdr_e = [str(x or "").strip() for x in rows_e[0]]
    for rnum, r in enumerate(rows_e[1:], 2):
        if not r or all(x is None or str(x).strip() == "" for x in r):
            continue
        d = {hdr_e[i]: (r[i] if i < len(r) else None) for i in range(len(hdr_e))}
        d["_suite"] = suite
        d["_sheet"] = "Excluded_Coordinates_Audit"
        d["_excel_row"] = rnum
        d["_stratum"] = str(d.get("stratum") or d.get("group") or "unknown").strip()
        exc_out.append(d)

    wb.close()
    return inc_out, exc_out


def stratified_sample(
    items: list[dict[str, Any]],
    n_target: int,
    key_fn,
    rng: random.Random,
) -> list[dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        groups[key_fn(it)].append(it)
    total = len(items)
    if total <= n_target:
        return list(items)

    # Largest-remainder proportional allocation with minimum 1 per non-empty group if possible
    exact = {k: len(v) * n_target / total for k, v in groups.items()}
    alloc = {k: int(math.floor(exact[k])) for k in groups}
    for k in sorted(groups):
        if alloc[k] == 0 and len(groups[k]) > 0 and sum(alloc.values()) < n_target:
            alloc[k] = 1
    rem = n_target - sum(alloc.values())
    if rem > 0:
        order = sorted(groups.keys(), key=lambda k: (exact[k] - alloc[k], len(groups[k])), reverse=True)
        for k in order:
            if rem <= 0:
                break
            if alloc[k] < len(groups[k]):
                alloc[k] += 1
                rem -= 1
    elif rem < 0:
        order = sorted(groups.keys(), key=lambda k: (alloc[k], exact[k] - alloc[k]), reverse=True)
        for k in order:
            if rem >= 0:
                break
            if alloc[k] > 1:
                alloc[k] -= 1
                rem += 1

    chosen: list[dict[str, Any]] = []
    for k in sorted(groups.keys()):
        pool = list(groups[k])
        rng.shuffle(pool)
        chosen.extend(pool[: alloc[k]])
    return chosen


def style_header(ws, n_cols: int, fill_hex: str = "2E5175") -> None:
    fill = PatternFill("solid", fgColor=fill_hex)
    font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
    align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws.row_dimensions[1].height = 28
    for c in range(1, n_cols + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = fill
        cell.font = font
        cell.alignment = align
        cell.border = border
    ws.freeze_panes = "A2"


def add_signoff_validation(ws, col_idx: int, start_row: int, end_row: int) -> None:
    col_letter = get_column_letter(col_idx)
    dv = DataValidation(type="list", formula1='"accept,edit,reject"', allow_blank=True)
    dv.promptTitle = "领域专家人工签核"
    dv.prompt = "请选择：accept（赞同当前判定）/ edit（需修改，请在备注列写明或填JSON）/ reject（否决当前判定）"
    dv.errorTitle = "无效选项"
    dv.error = "仅允许填写 accept、edit 或 reject"
    ws.add_data_validation(dv)
    dv.add(f"{col_letter}{start_row}:{col_letter}{end_row}")


def build_workbook() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    all_inc: list[dict[str, Any]] = []
    all_exc: list[dict[str, Any]] = []
    lookup: dict[tuple[str, str, int], dict[str, Any]] = {}

    for suite, path in SUITES:
        inc, exc = load_packet_rows(suite, path)
        all_inc.extend(inc)
        all_exc.extend(exc)
        for it in inc + exc:
            lookup[(it["_suite"], it["_sheet"], it["_excel_row"])] = it

    priority_keys: set[tuple[str, str, int]] = set()
    priority_rows: list[tuple[dict[str, Any], str, str]] = []
    for suite, sheet, rnum, cat, focus_zh in PRIORITY_SPECS:
        key = (suite, sheet, rnum)
        if key not in lookup:
            raise KeyError(f"Priority row not found: {key}")
        priority_keys.add(key)
        priority_rows.append((lookup[key], cat, focus_zh))

    clean_inc_pool = [
        it for it in all_inc
        if (it["_suite"], it["_sheet"], it["_excel_row"]) not in priority_keys
        and str(it.get("ai_3rd_pass_audit") or "").strip().lower() == "accept"
    ]
    clean_exc_pool = [
        it for it in all_exc
        if (it["_suite"], it["_sheet"], it["_excel_row"]) not in priority_keys
    ]

    rng = random.Random(SEED)
    sampled_inc = stratified_sample(
        clean_inc_pool,
        N_CLEAN_INC,
        key_fn=lambda x: f"{x['_suite']}|{x['_stratum']}",
        rng=rng,
    )
    sampled_exc = stratified_sample(
        clean_exc_pool,
        N_CLEAN_EXC,
        key_fn=lambda x: f"{x['_suite']}",
        rng=rng,
    )

    wb = openpyxl.Workbook()
    thin = Side(style="thin", color="D1D5DB")
    cell_border = Border(left=thin, right=thin, top=thin, bottom=thin)
    body_font = Font(name="Microsoft YaHei", size=9.5, color="1F2937")
    bold_font = Font(name="Microsoft YaHei", size=9.5, bold=True, color="1F2937")
    sign_fill = PatternFill("solid", fgColor="FFF8EB")
    reject_fill = PatternFill("solid", fgColor="FDF0EC")
    alt_fill = PatternFill("solid", fgColor="F8FAFC")

    # =====================================================================
    # Sheet 0: 0_Protocol_and_Progress
    # =====================================================================
    ws0 = wb.active
    ws0.title = "0_Protocol_and_Progress"
    ws0.column_dimensions["A"].width = 30
    ws0.column_dimensions["B"].width = 22
    ws0.column_dimensions["C"].width = 18
    ws0.column_dimensions["D"].width = 18
    ws0.column_dimensions["E"].width = 48

    ws0["A1"] = "OccSift 基准真值领域专家分层抽检签核包（104 条）"
    ws0["A1"].font = Font(name="Microsoft YaHei", size=14, bold=True, color="2E5175")
    ws0.merge_cells("A1:E1")
    ws0.row_dimensions[1].height = 30

    ws0["A2"] = "设计目标：以 10–15 分钟真实人工盲审覆盖全部 6 条 AI 第 3 轮否决项、4 类实质裁定边界项及 5 大基准子集的 ~14% 跨类群分层随机样本，用于计算符合 MEE 审稿规范的真实 Human-vs-AI IAA 与 Cohen's κ。"
    ws0["A2"].font = Font(name="Microsoft YaHei", size=9.5, color="4B5563")
    ws0["A2"].alignment = Alignment(wrap_text=True, vertical="center")
    ws0.merge_cells("A2:E2")
    ws0.row_dimensions[2].height = 34

    headers0 = ["工作表", "总条目数", "已签核（自动统计）", "待签核", "签核说明"]
    for c, h in enumerate(headers0, 1):
        cell = ws0.cell(row=4, column=c, value=h)
        cell.fill = PatternFill("solid", fgColor="2E5175")
        cell.font = Font(name="Microsoft YaHei", size=10, bold=True, color="FFFFFF")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = cell_border
    ws0.row_dimensions[4].height = 24

    n_p = len(priority_rows)
    n_i = len(sampled_inc)
    n_e = len(sampled_exc)
    dash_rows = [
        ("1_Priority_Disputed_Review", n_p, f'=COUNTA(\'1_Priority_Disputed_Review\'!M2:M{n_p+1})', f"=B5-C5",
         "最高优先级（20 条）：含全部 6 条 AI 否决项 + 2 条单引号秒符 + 8 条实质裁定边界 + 4 条争议排除坐标"),
        ("2_Stratified_Included_Sample", n_i, f'=COUNTA(\'2_Stratified_Included_Sample\'!L2:L{n_i+1})', f"=B6-C6",
         "分层随机纳入样本（60 条，seed=2026）：按 5 子集 × 生态类群等比抽取，检验假阳性与归属准确性"),
        ("3_Stratified_Excluded_Sample", n_e, f'=COUNTA(\'3_Stratified_Excluded_Sample\'!J2:J{n_e+1})', f"=B7-C7",
         "分层随机排除样本（24 条，seed=2026）：按 5 子集 × 排除角色等比抽取，检验是否误删真实分布点"),
        ("总计（全部抽检条目）", n_p + n_i + n_e, "=SUM(C5:C7)", "=SUM(D5:D7)",
         "全部完成后保存文件，运行 python scripts/score_human_spotcheck.py --reviewer-name <你的姓名>"),
    ]
    for r_off, row_vals in enumerate(dash_rows, 5):
        ws0.row_dimensions[r_off].height = 26
        is_tot = r_off == 8
        for c, val in enumerate(row_vals, 1):
            cell = ws0.cell(row=r_off, column=c, value=val)
            cell.font = bold_font if is_tot else body_font
            cell.border = cell_border
            if is_tot:
                cell.fill = PatternFill("solid", fgColor="EDF2F7")
            cell.alignment = Alignment(horizontal="center" if c in (2, 3, 4) else "left", vertical="center", wrap_text=True)

    guide_lines = [
        ("签核选项含义（Excel 下拉单选）", ""),
        ("accept", "赞同该条记录当前所处的判定状态（对于纳入记录=赞同保留；对于排除坐标=赞同排除；对于红底标记的 6 条 AI 第 3 轮否决项，若赞同剔除请填 reject，若认为其实应保留请填 accept！）"),
        ("edit", "该条为有效分布记录，但物种名、坐标或地名需微调；请在 human_comment 写简短说明（或 JSON 如 {\"scientificName\": \"...\"}）"),
        ("reject", "否决该条当前纳入记录（即认为应从真值剔除，如研究区质心、历史标本、坐标矛盾）；在排除表中选 reject 表示“不该排除，实为有效分布点”"),
        ("重要提醒", "所有签核须由人类研究者独立判断并填写；完成后系统仅据真实填写结果计算 Human-vs-AI 一致性与 Cohen's κ。"),
    ]
    for idx_g, (k, v) in enumerate(guide_lines, 10):
        ws0.row_dimensions[idx_g].height = 30 if idx_g > 10 else 22
        c1 = ws0.cell(row=idx_g, column=1, value=k)
        c2 = ws0.cell(row=idx_g, column=2, value=v)
        ws0.merge_cells(start_row=idx_g, start_column=2, end_row=idx_g, end_column=5)
        if idx_g == 10:
            c1.font = Font(name="Microsoft YaHei", size=10.5, bold=True, color="2E5175")
            ws0.merge_cells(start_row=idx_g, start_column=1, end_row=idx_g, end_column=5)
        else:
            c1.font = bold_font
            c2.font = body_font
            c1.alignment = Alignment(horizontal="center", vertical="center")
            c2.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
            c1.fill = sign_fill if k in ("accept", "edit", "reject") else PatternFill("solid", fgColor="F3F4F6")
            c1.border = cell_border
            for col_b in range(2, 6):
                ws0.cell(row=idx_g, column=col_b).border = cell_border

    # =====================================================================
    # Sheet 1: 1_Priority_Disputed_Review (20 rows)
    # =====================================================================
    ws1 = wb.create_sheet("1_Priority_Disputed_Review")
    hdr1 = [
        "sample_id", "suite", "source_sheet", "source_row", "risk_category",
        "paper_id", "scientificName / excluded_role", "verbatimCoordinates",
        "lat_lon", "verbatimQuote / detail", "ai_3rd_pass_verdict",
        "expert_focus_zh", "human_signoff", "human_comment",
    ]
    ws1.append(hdr1)
    style_header(ws1, len(hdr1), fill_hex="B85A3A")

    for i, (rec, cat, focus_zh) in enumerate(priority_rows, 1):
        is_inc = rec["_sheet"] == "Included_Records_Review"
        taxon_or_role = (
            str(rec.get("scientificName") or "")
            if is_inc
            else f"[已排除] {rec.get('adjudicated_reason') or ''}"
        )
        lat_lon = (
            f"{float(rec['decimalLatitude']):.5f}, {float(rec['decimalLongitude']):.5f}"
            if is_inc and rec.get("decimalLatitude") is not None
            else "—"
        )
        quote_or_det = str(rec.get("verbatimQuote") or rec.get("detail") or "").strip()
        ai_verdict = f"{rec.get('ai_3rd_pass_audit', '')}: {str(rec.get('ai_3rd_pass_comment') or '')[:120]}"
        row_vals = [
            f"P{i:02d}", rec["_suite"], rec["_sheet"], rec["_excel_row"], cat,
            rec.get("paper_id"), taxon_or_role, rec.get("verbatimCoordinates"),
            lat_lon, quote_or_det, ai_verdict, focus_zh, None, None,
        ]
        ws1.append(row_vals)
        r_idx = i + 1
        ws1.row_dimensions[r_idx].height = 56
        is_ai_rej = str(rec.get("ai_3rd_pass_audit") or "").strip().lower() != "accept"
        for c in range(1, len(hdr1) + 1):
            cell = ws1.cell(row=r_idx, column=c)
            cell.font = bold_font if c in (1, 5, 13) else body_font
            cell.border = cell_border
            cell.alignment = Alignment(
                horizontal="center" if c in (1, 2, 4, 9, 13) else "left",
                vertical="center",
                wrap_text=True,
            )
            if c in (13, 14):
                cell.fill = sign_fill
            elif is_ai_rej:
                cell.fill = reject_fill
            elif i % 2 == 0:
                cell.fill = alt_fill

    widths1 = [10, 12, 24, 10, 24, 30, 26, 22, 18, 44, 34, 42, 15, 28]
    for c, w in enumerate(widths1, 1):
        ws1.column_dimensions[get_column_letter(c)].width = w
    add_signoff_validation(ws1, 13, 2, len(priority_rows) + 1)

    # =====================================================================
    # Sheet 2: 2_Stratified_Included_Sample (60 rows)
    # =====================================================================
    ws2 = wb.create_sheet("2_Stratified_Included_Sample")
    hdr2 = [
        "sample_id", "suite", "stratum", "source_row", "paper_id",
        "scientificName", "verbatimLocality", "verbatimCoordinates",
        "decimalLatitude", "decimalLongitude", "verbatimQuote",
        "human_signoff", "human_comment",
    ]
    ws2.append(hdr2)
    style_header(ws2, len(hdr2), fill_hex="2E5175")

    for i, rec in enumerate(sampled_inc, 1):
        ws2.append([
            f"I{i:02d}", rec["_suite"], rec["_stratum"], rec["_excel_row"], rec.get("paper_id"),
            rec.get("scientificName"), rec.get("verbatimLocality"), rec.get("verbatimCoordinates"),
            rec.get("decimalLatitude"), rec.get("decimalLongitude"), rec.get("verbatimQuote"),
            None, None,
        ])
        r_idx = i + 1
        ws2.row_dimensions[r_idx].height = 46
        for c in range(1, len(hdr2) + 1):
            cell = ws2.cell(row=r_idx, column=c)
            cell.font = bold_font if c in (1, 12) else body_font
            cell.border = cell_border
            cell.alignment = Alignment(
                horizontal="center" if c in (1, 2, 4, 9, 10, 12) else "left",
                vertical="center",
                wrap_text=True,
            )
            if c in (12, 13):
                cell.fill = sign_fill
            elif i % 2 == 0:
                cell.fill = alt_fill

    widths2 = [10, 12, 18, 10, 30, 26, 26, 22, 13, 13, 52, 15, 28]
    for c, w in enumerate(widths2, 1):
        ws2.column_dimensions[get_column_letter(c)].width = w
    add_signoff_validation(ws2, 12, 2, len(sampled_inc) + 1)

    # =====================================================================
    # Sheet 3: 3_Stratified_Excluded_Sample (24 rows)
    # =====================================================================
    ws3 = wb.create_sheet("3_Stratified_Excluded_Sample")
    hdr3 = [
        "sample_id", "suite", "stratum", "source_row", "paper_id",
        "verbatimCoordinates", "adjudicated_reason", "detail",
        "ai_3rd_pass_comment", "human_signoff", "human_comment",
    ]
    ws3.append(hdr3)
    style_header(ws3, len(hdr3), fill_hex="475569")

    for i, rec in enumerate(sampled_exc, 1):
        ws3.append([
            f"E{i:02d}", rec["_suite"], rec["_stratum"], rec["_excel_row"], rec.get("paper_id"),
            rec.get("verbatimCoordinates"), rec.get("adjudicated_reason"), rec.get("detail"),
            rec.get("ai_3rd_pass_comment"), None, None,
        ])
        r_idx = i + 1
        ws3.row_dimensions[r_idx].height = 44
        for c in range(1, len(hdr3) + 1):
            cell = ws3.cell(row=r_idx, column=c)
            cell.font = bold_font if c in (1, 10) else body_font
            cell.border = cell_border
            cell.alignment = Alignment(
                horizontal="center" if c in (1, 2, 4, 7, 10) else "left",
                vertical="center",
                wrap_text=True,
            )
            if c in (10, 11):
                cell.fill = sign_fill
            elif i % 2 == 0:
                cell.fill = alt_fill

    widths3 = [10, 12, 18, 10, 30, 24, 18, 48, 36, 15, 28]
    for c, w in enumerate(widths3, 1):
        ws3.column_dimensions[get_column_letter(c)].width = w
    add_signoff_validation(ws3, 10, 2, len(sampled_exc) + 1)

    wb.save(XLSX_OUT)

    # Save reproducible sampling manifest
    manifest = {
        "seed": SEED,
        "total_benchmark_rows": len(all_inc) + len(all_exc),
        "benchmark_included_total": len(all_inc),
        "benchmark_excluded_total": len(all_exc),
        "spotcheck_total": len(priority_rows) + len(sampled_inc) + len(sampled_exc),
        "coverage_pct": round((len(priority_rows) + len(sampled_inc) + len(sampled_exc)) / (len(all_inc) + len(all_exc)) * 100, 2),
        "breakdown": {
            "priority_disputed": len(priority_rows),
            "stratified_included": len(sampled_inc),
            "stratified_excluded": len(sampled_exc),
        },
        "by_suite": {
            s: {
                "priority": sum(1 for rec, _, _ in priority_rows if rec["_suite"] == s),
                "stratified_included": sum(1 for rec in sampled_inc if rec["_suite"] == s),
                "stratified_excluded": sum(1 for rec in sampled_exc if rec["_suite"] == s),
            }
            for s, _ in SUITES
        },
        "by_stratum_included": dict(Counter(rec["_stratum"] for rec in sampled_inc)),
        "by_role_excluded": dict(Counter(str(rec.get("adjudicated_reason") or "") for rec in sampled_exc)),
    }
    META_OUT.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write concise Chinese forensic triage brief
    lines = [
        "# OccSift 基准真值专家极速签核简报（Triage Brief）",
        "",
        f"- **抽检包文件**：`benchmarks/human_spotcheck/expert_spotcheck_104.xlsx`",
        f"- **总抽检规模**：**{manifest['spotcheck_total']} 条**（占全量 {manifest['total_benchmark_rows']} 条的 **{manifest['coverage_pct']}%**），固定随机种子 `seed={SEED}`",
        "  - `1_Priority_Disputed_Review`：**20 条**（全量 6 条 AI 第 3 轮否决项 + 2 条单引号秒符坐标 + 8 条实质裁定边界 + 4 条争议排除坐标）",
        "  - `2_Stratified_Included_Sample`：**60 条**（按 5 子集 × 生态类群等比随机抽取）",
        "  - `3_Stratified_Excluded_Sample`：**24 条**（按 5 子集 × 排除角色等比随机抽取）",
        "- **预计人工耗时**：约 **10–15 分钟**（所有签核列均已配置 Excel 下拉单选 `accept / edit / reject` 与顶部实时进度统计）。",
        "",
        "## 签核速查规则",
        "",
        "- **Sheet 1（高优先争议 20 条）**：",
        "  - **P01–P06（红底，AI 第 3 轮否决项）**：这些条目目前仍在初版真值表里但被 AI 第 3 轮建议剔除。若你也认为该条**不应纳入真值**（如研究区岛屿质心、历史标本、矛盾坐标），请选 **`reject`**；若你认为该条**其实应保留**，请选 **`accept`**。",
        "  - **P07–P16（格式/边界有效点）**：核对引文与坐标无误选 **`accept`**，需修正选 **`edit`**，认为不该纳入选 **`reject`**。",
        "  - **P17–P20（争议排除坐标）**：赞同排除选 **`accept`**，认为被误删实为有效分布点选 **`reject`**。",
        "- **Sheet 2（60 条纳入抽样）**：物种 + 坐标 + 原文引文吻合选 **`accept`**；微调选 **`edit`**；非有效分布点选 **`reject`**。",
        "- **Sheet 3（24 条排除抽样）**：排除理由合理选 **`accept`**；误删了真实目标种分布点选 **`reject`**。",
        "",
        "## 20 条高优先级条目速览",
        "",
        "| 编号 | 子集 | 风险类别 | 论文 ID | 核查要点 |",
        "|---|---|---|---|---|",
    ]
    for i, (rec, cat, focus_zh) in enumerate(priority_rows, 1):
        lines.append(f"| P{i:02d} | `{rec['_suite']}` | {cat} | `{rec.get('paper_id')}` | {focus_zh} |")
    lines.extend([
        "",
        "## 签核完成后一步计分",
        "",
        "保存 `expert_spotcheck_104.xlsx` 后，运行：",
        "",
        "```powershell",
        "f:\\OccSift\\.venv\\Scripts\\python.exe scripts/score_human_spotcheck.py --reviewer-name \"<你的姓名或缩写>\"",
        "```",
        "",
        "脚本会自动计算真实 **Human-vs-AI 一致率（95% Wilson CI）、精确率/召回率/F1/Jaccard 及二分类 Cohen's κ**，输出 `benchmarks/results/human_spotcheck_iaa.json` 与可直接粘贴进 *MEE* 论文 2.5 节和 4.3 节的严谨表述。",
    ])
    BRIEF_OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Built {XLSX_OUT} ({manifest['spotcheck_total']} rows) and {BRIEF_OUT}")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    build_workbook()
