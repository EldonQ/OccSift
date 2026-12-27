from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from compare_arete import _decode_unicode_escapes, _expand_species, _normalize_arete_coordinates
from occsift.config import LLMConfig, OccSiftConfig
from occsift.evidence_graph import build_evidence_graph
from occsift.geo.coords import parse_coordinate_pair
from occsift.ingest import parse_document
from occsift.llm.clients import _post_with_retry
from occsift.pipeline import ExtractionPipeline
from occsift.provenance import attach_provenance
from occsift.qc import run_qc
from occsift.schemas import RawExtractedRecord, TextChunk


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AreteTableParseError(ValueError):
    pass


def parse_arete_table(text: str) -> list[RawExtractedRecord]:
    lines = text.splitlines()
    header_index = None
    separator = "|"
    for index, line in enumerate(lines):
        lowered = line.lower()
        if "species" in lowered and "location" in lowered and "coordinates" in lowered:
            header_index = index
            separator = "\t" if "\t" in line else "|"
            break
    if header_index is None:
        raise AreteTableParseError("No Species/Location/Coordinates header found")
    records = []
    for line in lines[header_index + 1:]:
        if not line.strip():
            continue
        parts = [part.strip() for part in line.strip().strip("|").split(separator)]
        if all(re.fullmatch(r":?-{2,}:?", part or "") for part in parts[:3]):
            continue
        if len(parts) != 3:
            raise AreteTableParseError(f"Expected three cells, found {len(parts)}: {line[:160]}")
        name = _expand_species(_decode_unicode_escapes(parts[0]).strip("*_` "))
        locality = _decode_unicode_escapes(parts[1]).strip()
        coordinates = _normalize_arete_coordinates(_decode_unicode_escapes(parts[2]).strip())
        if not name or name.lower() == "species":
            continue
        if not locality and not coordinates:
            continue
        records.append(
            RawExtractedRecord(
                scientific_name=name,
                verbatim_locality=locality or None,
                verbatim_coordinates=coordinates or None,
            )
        )
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Run OccSift post-processing with arete's exact system prompts.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--model", default="step-5")
    parser.add_argument("--base-url", default="https://co.air-outer.com/v1")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--max-tokens", type=int, default=16000)
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--replay-journal", type=Path)
    args = parser.parse_args()

    with args.manifest.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    journal_dir = out_dir / "raw_responses"
    journal_dir.mkdir(exist_ok=True)
    key_config = LLMConfig(provider="custom", model=args.model, base_url=args.base_url)
    api_key = None if args.replay_journal else key_config.resolve_api_key()
    if not args.replay_journal and not api_key:
        raise RuntimeError("OCCSIFT_API_KEY is required for the custom provider")
    replay_entries = {}
    if args.replay_journal:
        for line in args.replay_journal.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                key = (item["paper_id"], item["repeat"], item["prompt_file"])
                if key in replay_entries:
                    raise ValueError(f"Duplicate replay journal entry: {key}")
                replay_entries[key] = item
    summary = []
    for row in rows:
        paper_id = row["paper_id"]
        pdf = Path(row["pdf"]).resolve()
        prompt_dir = Path(row["prompt_dir"]).resolve()
        prompt_files = sorted(prompt_dir.glob(f"{paper_id}_txt_*.txt"))
        if not prompt_files:
            raise FileNotFoundError(f"No arete prompt files for {paper_id} in {prompt_dir}")
        doc = parse_document(pdf)
        full_text = "\n\n".join(f"[Page {page.page_number}]\n{page.text}" for page in doc.pages)
        chunk = TextChunk(
            chunk_id=f"{doc.doc_id}_arete_prompt",
            doc_id=doc.doc_id,
            doc_title=doc.title,
            page_start=1,
            page_end=len(doc.pages),
            block_ids=[block.block_id for block in doc.blocks],
            source_blocks=list(doc.blocks),
            text=full_text,
        )
        for repeat in range(1, args.repeats + 1):
            repeat_dir = out_dir / paper_id / f"repeat_{repeat:02d}"
            repeat_dir.mkdir(parents=True, exist_ok=True)
            if any((repeat_dir / name).exists() for name in ("predictions.json", "graph.json", "run_metadata.json")):
                raise FileExistsError(f"Refusing to overwrite an existing OccSift run: {repeat_dir}")
            raw_records = []
            call_outcomes = []
            usage_totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
            prompt_hashes = []
            for prompt_path in prompt_files:
                prompt = prompt_path.read_bytes().decode("utf-8")
                prompt_hashes.append({"file": prompt_path.name, "sha256": sha256(prompt_path)})
                payload = {
                    "model": args.model,
                    "temperature": args.temperature,
                    "max_tokens": args.max_tokens,
                    "messages": [{"role": "system", "content": prompt}],
                    "reasoning_effort": args.reasoning_effort,
                }
                if args.replay_journal:
                    replayed = replay_entries[(paper_id, repeat, prompt_path.name)]
                    if replayed["prompt_sha256"] != sha256(prompt_path):
                        raise ValueError(f"Replay prompt hash mismatch: {paper_id} {repeat} {prompt_path.name}")
                    if (
                        replayed["model"] != args.model
                        or replayed["max_tokens"] != args.max_tokens
                        or replayed["temperature"] != args.temperature
                        or replayed["reasoning_effort"] != args.reasoning_effort
                        or replayed["base_url"] != args.base_url
                    ):
                        raise ValueError(f"Replay configuration mismatch: {paper_id} {repeat} {prompt_path.name}")
                    content = replayed["raw_response"]
                    status = replayed["status"]
                    error = replayed["error"]
                    response_id = replayed["response_id"]
                    response_model = replayed["response_model"]
                    finish_reason = replayed["finish_reason"]
                    usage = replayed["usage"]
                else:
                    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
                    try:
                        with httpx.Client(timeout=240.0) as client:
                            response = _post_with_retry(client, f"{args.base_url.rstrip('/')}/chat/completions", headers, payload, 2)
                            response.raise_for_status()
                            data = response.json()
                        content = data["choices"][0]["message"]["content"]
                        usage = data.get("usage") or {}
                        status = "ok"
                        error = None
                        response_id = data.get("id")
                        response_model = data.get("model")
                        finish_reason = data["choices"][0].get("finish_reason")
                    except Exception as exc:
                        content = ""
                        status = "error"
                        error = f"{type(exc).__name__}: {exc}"
                        response_id = None
                        response_model = None
                        finish_reason = None
                        usage = None
                parse_status = "not_attempted"
                parse_error = None
                parsed_records = []
                if status == "ok":
                    for key in usage_totals:
                        usage_totals[key] += int((usage or {}).get(key, 0) or 0)
                    try:
                        parsed_records = parse_arete_table(content)
                        parse_status = "ok"
                        raw_records.extend(parsed_records)
                    except AreteTableParseError as exc:
                        parse_status = "error"
                        parse_error = str(exc)
                call_outcomes.append(
                    {
                        "prompt_file": prompt_path.name,
                        "status": status,
                        "response_model": response_model,
                        "finish_reason": finish_reason,
                        "parse_status": parse_status,
                        "parsed_records": len(parsed_records),
                        "error": error or parse_error,
                    }
                )
                entry = {
                    "timestamp": time.time(),
                    "paper_id": paper_id,
                    "repeat": repeat,
                    "prompt_file": prompt_path.name,
                    "prompt_sha256": sha256(prompt_path),
                    "model": args.model,
                    "temperature": args.temperature,
                    "max_tokens": args.max_tokens,
                    "reasoning_effort": args.reasoning_effort,
                    "base_url": args.base_url,
                    "status": status,
                    "error": error,
                    "response_id": response_id,
                    "response_model": response_model,
                    "finish_reason": finish_reason,
                    "parse_status": parse_status,
                    "parse_error": parse_error,
                    "parsed_records": len(parsed_records),
                    "raw_response": content,
                    "response_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                    "usage": usage,
                }
                if not args.replay_journal:
                    with (journal_dir / "responses.jsonl").open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            pipeline = ExtractionPipeline(
                OccSiftConfig(
                    llm=LLMConfig(
                        provider="custom",
                        model=args.model,
                        base_url=args.base_url,
                        temperature=args.temperature,
                        reasoning_effort=args.reasoning_effort,
                        max_tokens=args.max_tokens,
                    )
                )
            )
            mismatch_ids: set[str] = set()
            records = [
                pipeline._raw_to_record(raw, doc, chunk, raw.record_id or f"{paper_id}_r{index:04d}", mismatch_ids)
                for index, raw in enumerate(raw_records, start=1)
            ]
            attach_provenance(doc, records)
            graph = build_evidence_graph(doc, records)
            records = run_qc(records, chunk_map={chunk.chunk_id: full_text}, config=pipeline.config.qc, existing_mismatch_ids=mismatch_ids)
            (repeat_dir / "predictions.json").write_text(json.dumps([record.model_dump(mode="json") for record in records], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            (repeat_dir / "graph.json").write_text(json.dumps(graph.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            failed_calls = sum(
                1
                for call in call_outcomes
                if call["status"] != "ok" or call["finish_reason"] != "stop" or call["parse_status"] != "ok"
            )
            metadata = {
                "system": "occsift_prompt_matched",
                "paper_id": paper_id,
                "repeat": repeat,
                "status": "failed" if failed_calls else "ok",
                "model": args.model,
                "base_url": args.base_url,
                "temperature": args.temperature,
                "max_tokens": args.max_tokens,
                "reasoning_effort": args.reasoning_effort,
                "input_pdf": str(pdf),
                "input_pdf_sha256": sha256(pdf),
                "prompt_files": prompt_hashes,
                "call_outcomes": call_outcomes,
                "successful_calls": len(call_outcomes) - failed_calls,
                "failed_calls": failed_calls,
                "output_records": len(records),
                "token_usage": usage_totals,
                "run_fingerprint": pipeline._run_fingerprint(),
                "postprocessing_tool_sha256": sha256(Path(__file__)),
                "comparison_helper_sha256": sha256(ROOT / "tools" / "compare_arete.py"),
                "replay_journal": str(args.replay_journal.resolve()) if args.replay_journal else None,
                "replay_journal_sha256": sha256(args.replay_journal) if args.replay_journal else None,
            }
            (repeat_dir / "run_metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            summary.append(metadata)
            print(json.dumps({"paper_id": paper_id, "repeat": repeat, "status": metadata["status"], "records": len(records), "tokens": usage_totals["total_tokens"]}), flush=True)
    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if any(item["status"] != "ok" for item in summary):
        sys.exit(1)


if __name__ == "__main__":
    main()
