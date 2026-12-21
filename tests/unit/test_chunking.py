import re
from itertools import pairwise

import pytest

from app.retrieval.chunking import (
    GENERAL_CATEGORY,
    Page,
    Section,
    _Unit,
    chunk_document,
    clean_page,
    pack_units,
    resolve_category,
    split_sections,
    split_units,
)

PSC_PAGE = """15
[02PR01 / 07-2026] PSC
Hémorragies
Définition - Signes
Une hémorragie est une perte de sang qui provient d'une plaie et qui ne s'arrête pas
spontanément.
Conduite à tenir
• constater l'hémorragie ;
• arrêter immédiatement l'hémorragie.
"""


def test_clean_page_normalises_and_drops_noise():
    raw = "12\nRESUSCITATION 215 (2025) 110752\nLa ﬁbrillation est une compres-\nsion  rapide.  \n"
    cleaned = clean_page(raw, [re.compile(r"RESUSCITATION 215")])
    assert cleaned == "La fibrillation est une compression rapide."


def test_split_sections_detects_fiche_headers():
    pages = [Page(14, "Chapitre 02\nSecourir une personne"), Page(15, clean_page(PSC_PAGE))]
    sections = split_sections(pages)
    assert [s.code for s in sections] == [None, "02PR01"]
    assert sections[1].title == "Hémorragies"
    assert "[02PR01" not in sections[1].pages[0].text


def test_split_sections_joins_title_split_over_two_lines():
    text = "[02FT04 / 07-2026] PSC\nDésobstruction par\ndes compressions abdominales\nIndication\nTexte."
    page = Page(23, text)
    (section,) = split_sections([page])
    assert section.title == "Désobstruction par des compressions abdominales"
    assert section.pages[0].text.strip().startswith("Indication")


def test_resolve_category_by_code_then_title_then_default():
    by_code = Section("02PR01", "Hémorragies", ())
    by_title = Section("02FT99", "Garrot", ())
    unknown = Section("02PR08", "Traumatismes", ())
    mapping = {"02PR01": "external_bleeding", "garrot": "external_bleeding"}
    assert resolve_category(by_code, mapping) == "external_bleeding"
    assert resolve_category(by_title, mapping) == "external_bleeding"
    assert resolve_category(unknown, mapping) == GENERAL_CATEGORY
    assert resolve_category(unknown, mapping, "cardiac_arrest") == "cardiac_arrest"


def test_split_units_joins_wrapped_lines_and_separates_bullets():
    units = split_units([Page(15, clean_page(PSC_PAGE))])
    texts = [u.text for u in units]
    assert any(t.endswith("ne s'arrête pas spontanément.") for t in texts)
    assert "• constater l'hémorragie ;" in texts
    assert "Conduite à tenir" in texts


def test_pack_units_respects_size_and_overlap():
    units = [_Unit("x" * 90, 1) for _ in range(10)]
    groups = pack_units(units, max_chars=300, overlap_chars=100)
    assert all(sum(len(u.text) + 1 for u in g) <= 300 for g in groups)
    for previous, nxt in pairwise(groups):
        assert nxt[0] is previous[-1]  # one unit of overlap
    assert groups[-1][-1] is units[-1]


def test_pack_units_rejects_bad_parameters():
    with pytest.raises(ValueError):
        pack_units([], max_chars=100, overlap_chars=100)


def test_chunk_document_adds_header_metadata_and_stable_ids():
    kwargs = {
        "source_id": "psc",
        "source_title": "PSC",
        "short_name": "PSC",
        "language": "fr",
        "pages": [Page(15, PSC_PAGE)],
        "categories": {"02PR01": "external_bleeding"},
        "min_chars": 10,
    }
    chunks = chunk_document(**kwargs)
    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.text.startswith("PSC - Hémorragies\n")
    assert chunk.category == "external_bleeding"
    assert (chunk.page_start, chunk.page_end) == (15, 15)
    assert chunk_document(**kwargs)[0].chunk_id == chunk.chunk_id
