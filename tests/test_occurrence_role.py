from __future__ import annotations

from occsift.postprocess.qc import classify_occurrence_roles
from occsift.schemas import OccurrenceRecord


def _record(quote: str, name: str = "Ginkgo biloba", section: str = "") -> OccurrenceRecord:
    return OccurrenceRecord(
        record_id="r1",
        doc_id="doc",
        source_file="doc.pdf",
        scientific_name=name,
        verbatim_locality="Site A",
        verbatim_quote=quote,
        section_header=section,
    )


def test_occurrence_role_identifies_non_occurrence_contexts() -> None:
    records = [
        _record("Collected on Ginkgo biloba at Site A.", name="Ginkgo biloba"),
        _record("Distribution. Argentina: Corrientes province."),
        _record("Additional comparative material. BMNH 1885.12.1.330."),
        _record("Association with Actinauge abyssorum at PAP-SO.", name="Actinauge abyssorum"),
        _record("Hilbig B (2005) A new species from the Angola Basin.", section="Data availability"),
        _record("The genus was erected for Melinnopsis atlantica."),
        _record("Holotype. Site A, 30.0N, 120.0E."),
        _record("Collected in 2020 from Site A, 30.0N, 120.0E."),
        _record("Recorded at 2020 near Site A."),
        _record("Found in 2020 at Site A."),
        _record("Ginkgo biloba collected at Site A in 2020, 30.0N, 120.0E.", section="Distribution"),
        _record("Seen at Site A in 2020, 30.0N, 120.0E."),
        _record("Photographed at Site A in 2020, 30.0N, 120.0E."),
        _record("Captured in 2020 at Site A, 30.0N, 120.0E."),
        _record("Recorded in 2020 at Site A, 30.0N, 120.0E.", section="Distribution"),
        _record("Found in 2020 at Site A, 30.0N, 120.0E.", section="Distribution"),
        _record("Collected at Site A, the first record to date, 30.0N, 120.0E."),
    ]
    classify_occurrence_roles(records)
    roles = [record.occurrence_role for record in records]
    assert roles[:6] == [
        "host_association",
        "distribution",
        "comparative_material",
        "associated_taxon",
        "bibliography",
        "background",
    ]
    assert all(role == "candidate_occurrence" for role in roles[6:])
