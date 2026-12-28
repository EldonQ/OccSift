"""Paper-level evidence audit. Never turn inherited metadata into printed points."""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from occsift.schemas import ParsedDocument


_START = re.compile(r"^(?:material examined|type material|additional material|holotype)\b", re.I)
_PARATYPES = re.compile(r"^paratypes?\b", re.I)
_STOP = re.compile(r"^(?:fig(?:ure)?s?\.?\s+\d|references|diagnosis|remarks|description|distribution|etymology)\b", re.I)
_REFERENCE = re.compile(
    r"\bsame\s+(collection\s+data|locality)\s+as\s+(?:for\s+)?(?:the\s+)?(holotype|preceding)\b", re.I
)
_VOUCHER = re.compile(r"\b[A-Z]{2,10}\s+\d{4,}\b(?=\s*(?:[•.;]|$))")
_BOUNDARY = re.compile("•")


def _trace_vouchers(doc: ParsedDocument, points: list[dict]) -> list[dict]:
    """Trace trailing collection codes within one material section, in source order."""
    by_block = defaultdict(list)
    for p in points:
        by_block[p["block"]].append(p)
    rows = []
    active = False
    previous = holotype = None
    pending = []
    last_evidence = -1
    primary = False
    for i, block in enumerate(doc.blocks):
        text = block.text.lstrip("# \n\t")
        if _START.match(text) or i - last_evidence > 3:
            previous = holotype = None
            pending = []
            active = False
            primary = False
        if _START.match(text) or _PARATYPES.match(text):
            active = True
            last_evidence = i
            primary = bool(re.search(r"\bholotype\b", text.split("•")[0], re.I)) and not _PARATYPES.match(text)
            pending = []
        elif block.block_type != "text" or _STOP.match(text):
            active = False
            previous = holotype = None
        if not active:
            continue

        # A voucher before a coordinate on a continuation page belongs to the
        # preceding clause. Block-level or nearest-coordinate joins lose this.
        tokens = [(p["start"], "point", p) for p in by_block[block.block_id]]
        for regex, kind in ((_REFERENCE, "ref"), (_VOUCHER, "voucher"), (_BOUNDARY, "boundary")):
            tokens.extend((m.start(), kind, m) for m in regex.finditer(block.text))
        for _, kind, item in sorted(tokens, key=lambda entry: entry[0]):
            last_evidence = i
            if kind == "boundary":
                pending = []
                continue
            if kind != "voucher":
                pending.append((kind, item, block.block_id))
                continue
            code = " ".join(item.group().split())
            row = dict(voucher=code, block=block.block_id, page=block.page_start,
                       start=item.start(), relation="review", event=None, point=None)
            if len(pending) == 1:
                evidence, value, origin = pending[0]
                row["evidence_block"] = origin
                if evidence == "point":
                    row.update(relation="printed", event=code, point=value["id"])
                else:
                    target = holotype if value[2].lower() == "holotype" else previous
                    row["reference"] = value.group()
                    if target is not None and target["event"]:
                        row["refers_to"] = target["voucher"]
                        if value[1].lower() == "locality":
                            # Same site does not entail same date, event or exact GPS fix.
                            row.update(relation="same_locality", event=code)
                        else:
                            row.update(relation="same_collection", event=target["event"], point=target["point"])
            if primary:
                holotype = row
                primary = False
            rows.append(row)
            previous = row
            pending = []
    return rows


def audit_document(doc: ParsedDocument, points: list[dict]) -> dict:
    """Choose local checks from observed evidence and return gaps for the next read."""
    actions = []
    gaps = []
    rows = []
    if any(_START.match(b.text.lstrip("# \n\t")) or _PARATYPES.match(b.text.lstrip("# \n\t")) for b in doc.blocks):
        actions.append("trace_material_references")
        rows = _trace_vouchers(doc, points)
        for row in rows:
            if row["event"] is None:
                gaps.append(dict(reason="unresolved_voucher", block=row["block"], voucher=row["voucher"]))
            elif row["relation"] == "same_locality":
                gaps.append(dict(reason="locality_without_independent_coordinates",
                                 block=row["block"], event=row["event"]))
    tables = [b for b in doc.blocks if b.block_type == "table"]
    if tables:
        actions.append("check_table_coverage")
        covered = {p["block"] for p in points}
        for table in tables:
            if table.block_id not in covered and re.search(
                r"\b(?:lat(?:itude)?|lon(?:gitude)?|station|site)\b|纬度|经度|样点", table.text, re.I
            ):
                gaps.append(dict(reason="inspect_station_table", block=table.block_id, page=table.page_start))
    if not any(p.text.strip() for p in doc.pages) and not any(b.text.strip() for b in doc.blocks):
        gaps.append(dict(reason="no_text_layer", suggested_tool="ocr"))
    return {
        "actions": actions,
        "tables": len(tables),
        "voucher_relations": dict(Counter(r["relation"] for r in rows)),
        "candidate_event_count": len({r["event"] for r in rows if r["event"]}),
        "vouchers": rows,
        "gaps": gaps,
    }
