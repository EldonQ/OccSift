"""Taxon-agnostic, bilingual prompt templates for species occurrence extraction."""

from __future__ import annotations

import re

from occsift.schemas import TextChunk

SYSTEM_PROMPT = """You are a rigorous biodiversity informatics extraction assistant.
Your task is to extract all explicit species occurrence records (any biological taxon: plants, animals, fungi, microbes, marine or terrestrial organisms) from the provided scientific text chunk.

Strict Rules:
1. Extract ONLY records supported by the provided text. NEVER invent or guess coordinates, dates, or species names.
2. If the text mentions only a locality name without coordinates, leave `verbatim_coordinates`, `decimal_latitude`, and `decimal_longitude` as `null`.
3. If a genus name is abbreviated (e.g., "P. pardus" or "A. thaliana") and the full genus is unambiguous from the Document Title, Section Header, or earlier sentences in the chunk, expand it to the full binomial scientific name.
4. For every extracted record, you MUST provide `verbatim_quote`: 1-2 verbatim sentences copied directly from the chunk text that prove the species occurred at that place.
5. Do NOT extract purely theoretical/global range mentions (e.g. "distributed worldwide") unless a concrete specimen, observation, or survey locality is stated.
6. Only link study-site or station coordinates to a species when the text explicitly states that the species was recorded at that site or station. Never infer a species-to-station link from proximity in the document.
7. Context Header is background evidence only. NEVER extract a new occurrence record from the Context Header itself. Use it only to resolve abbreviations or document-level site context for records explicitly present in the Text, and do not create a species-to-station link unless the Text explicitly references that site or station.
8. `scientific_name` must always be a non-empty string. If a record lacks a reliable scientific name, skip that record instead of returning null.
9. Output strictly valid JSON matching this schema, with no extra commentary:
{
  "records": [
    {
      "scientific_name": "Genus species",
      "vernacular_name": "optional common name or null",
      "verbatim_locality": "locality phrase from text or null",
      "country": "country name or null",
      "state_province": "province/state/region or null",
      "verbatim_coordinates": "exact coordinate string from text or null",
      "decimal_latitude": null,
      "decimal_longitude": null,
      "event_date": "date/year string from text or null",
      "elevation_m": null,
      "depth_m": null,
      "verbatim_quote": "exact 1-2 sentences copied from the chunk",
      "notes": "optional brief context or null"
    }
  ]
}
If no concrete occurrence records exist in the chunk, return {"records": []}."""


def _table_guidance(text: str) -> str:
    has_table_label = bool(re.search(r"\b(?:table|表)\s*\d+", text, re.IGNORECASE))
    has_header = bool(
        re.search(
            r"物种|学名|拉丁名|产地|地点|坐标|采样点|优势种|species|locality|coordinates|station|sampling site",
            text,
            re.IGNORECASE,
        )
    )
    has_pipe_rows = len(re.findall(r"^\|.*\|\s*$", text, flags=re.MULTILINE)) >= 2
    if not (has_pipe_rows or (has_table_label and has_header)):
        return ""
    return (
        "\n\nTable extraction rules:\n"
        "- Treat each data row as one or more occurrence records.\n"
        "- Use the scientific-name column for `scientific_name`.\n"
        "- For presence/absence tables, each marked cell is a separate occurrence and the column header is the locality.\n"
        "- Do not create records for empty or unmarked cells.\n"
        "- Copy the row evidence and relevant column header into `verbatim_quote`.\n"
        "- Only link coordinates from a separate station table when the row explicitly references that station."
    )


def build_user_prompt(chunk: TextChunk) -> str:
    """Build the user prompt including document and section metadata context."""
    return (
        f"Document Title: {chunk.doc_title}\n"
        f"Section Header: {chunk.section_header or 'N/A'}\n"
        f"Context Header: {chunk.context_header or 'N/A'}\n"
        f"Pages: {chunk.page_start}-{chunk.page_end}\n\n"
        f"Text:\n\"\"\"\n{chunk.text}\n\"\"\"\n\n"
        "Extract all concrete species occurrence records as JSON."
        f"{_table_guidance(chunk.text)}"
    )
