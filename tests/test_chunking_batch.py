"""Tests for whole-doc chunking, section_header fix, directory discovery, checkpoint resume, and error isolation."""

from __future__ import annotations

from pathlib import Path

from occsift.pipeline.chunking import chunk_document
from occsift.config import ChunkingConfig, LLMConfig, OccSiftConfig
from occsift.llm.clients import MockLLMClient
from occsift.pipeline.runner import ExtractionPipeline, discover_input_files
from occsift.schemas import PageContent, ParsedDocument


class _CountingMockLLM(MockLLMClient):
    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        return super().complete_json(system_prompt, user_prompt)


def test_whole_doc_auto_and_chunked_header_fix() -> None:
    doc = ParsedDocument(
        doc_id="d1",
        source_path="d1.txt",
        title="Test Paper",
        pages=[
            PageContent(
                page_number=1,
                text="## 1. Study Area\n\nPanthera pardus observed at 30.325, 119.445.\n\n## References\n\nSmith 2020.",
            )
        ],
    )

    # Auto mode keeps short documents as a single page-anchored chunk
    auto_chunks = chunk_document(doc, ChunkingConfig(strategy="auto", whole_doc_max_chars=5000))
    assert len(auto_chunks) == 1
    assert "[Page 1]" in auto_chunks[0].text
    assert auto_chunks[0].section_header == "1. Study Area"

    # Chunked mode preserves the opening header rather than overwriting with trailing 'References'
    chunked = chunk_document(doc, ChunkingConfig(strategy="chunked", max_chars=400, overlap_chars=0))
    assert len(chunked) == 1
    assert chunked[0].section_header == "1. Study Area"


def test_directory_discovery_resume_and_error_isolation(tmp_path: Path) -> None:
    sub = tmp_path / "docs"
    sub.mkdir()
    good1 = sub / "a.txt"
    good1.write_text("Ginkgo biloba observed at Mount Tianmu (30.325, 119.445).", encoding="utf-8")
    good2 = sub / "b.md"
    good2.write_text("Tragopan caboti recorded at Baishanzu (27.756, 119.193).", encoding="utf-8")
    bad_pdf = sub / "broken.pdf"
    bad_pdf.write_bytes(b"not a valid pdf")
    ignored = sub / "ignore.rtf"
    ignored.write_text("ignored", encoding="utf-8")

    discovered = discover_input_files([sub])
    assert [p.name for p in discovered] == ["a.txt", "b.md", "broken.pdf"]

    llm = _CountingMockLLM()
    pipeline = ExtractionPipeline(
        config=OccSiftConfig(llm=LLMConfig(provider="mock")),
        llm_client=llm,
    )
    ckpt_dir = tmp_path / "ckpts"

    recs1, summary1 = pipeline.extract_batch([sub], checkpoint_dir=ckpt_dir, resume=True)
    assert summary1.total_files == 3
    assert summary1.succeeded_files == 2
    assert summary1.cached_files == 0
    assert len(summary1.failed_files) == 1
    assert summary1.failed_files[0].source_file.endswith("broken.pdf")
    assert len(recs1) == 2
    assert llm.calls == 2

    # Second run with resume=True skips good1 and good2 without calling LLM again
    recs2, summary2 = pipeline.extract_batch([good1, good2], checkpoint_dir=ckpt_dir, resume=True)
    assert summary2.succeeded_files == 2
    assert summary2.cached_files == 2
    assert len(recs2) == 2
    assert llm.calls == 2


def test_checkpoint_fingerprint_invalidates_on_config_change(tmp_path: Path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text("Ginkgo biloba observed at Mount Tianmu (30.325, 119.445).", encoding="utf-8")
    checkpoint_dir = tmp_path / "checkpoints"
    first = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    _, summary1 = first.extract_batch([source], checkpoint_dir=checkpoint_dir)
    assert summary1.cached_files == 0

    resumed = ExtractionPipeline(OccSiftConfig(llm=LLMConfig(provider="mock")))
    _, summary2 = resumed.extract_batch([source], checkpoint_dir=checkpoint_dir, resume=True)
    assert summary2.cached_files == 1
    assert resumed.last_evidence_graph is not None

    changed_config = OccSiftConfig(llm=LLMConfig(provider="mock"))
    changed_config.qc.min_grounding_score = 0.8
    changed = ExtractionPipeline(changed_config)
    _, summary3 = changed.extract_batch([source], checkpoint_dir=checkpoint_dir, resume=True)
    assert summary3.cached_files == 0
    assert summary3.run_fingerprint != summary2.run_fingerprint
