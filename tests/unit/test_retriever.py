from app.retrieval.qdrant_client import ScoredPoint
from app.retrieval.retriever import ProtocolRetriever, merge_chunk_texts


def _payload(index: int, text: str, code: str | None = "02PR01", title: str | None = "Hémorragies") -> dict:
    return {
        "source_id": "psc",
        "source_title": "PSC",
        "section_code": code,
        "section_title": title,
        "fiche_type": code[2:4] if code else None,
        "category": "external_bleeding",
        "page_start": 15 + index,
        "page_end": 15 + index,
        "chunk_index": index,
        "text": text,
    }


class FakeEmbedder:
    async def embed_one(self, text: str) -> list[float]:
        return [1.0, 0.0]


class FakeStore:
    def __init__(self, hits: list[ScoredPoint], section: list[ScoredPoint]) -> None:
        self.hits = hits
        self.section = section
        self.search_filters = []
        self.scroll_filters = None

    async def search(self, name, vector, *, limit=5, filters=None, score_threshold=None):
        self.search_filters.append(filters)
        if filters and filters.get("fiche_type") == ["PR"]:
            return [
                h
                for h in self.hits
                if h.payload.get("section_code", "") and "PR" in h.payload["section_code"]
            ]
        return self.hits

    async def scroll(self, name, *, filters, limit=100):
        self.scroll_filters = filters
        return self.section


def test_merge_removes_headers_and_overlap():
    texts = ["PSC - X\na\nb\nc", "PSC - X\nb\nc\nd", "PSC - X\nd\ne"]
    assert merge_chunk_texts(texts) == "PSC - X\na\nb\nc\nd\ne"


async def test_retrieve_filters_by_category_and_rebuilds_fiche_in_order():
    hit = ScoredPoint("2", 0.7, _payload(1, "PSC - Hémorragies\nb\nc"))
    section = [
        ScoredPoint("2", 0.0, _payload(1, "PSC - Hémorragies\nb\nc")),
        ScoredPoint("1", 0.0, _payload(0, "PSC - Hémorragies\na\nb")),
    ]
    store = FakeStore([hit], section)
    result = await ProtocolRetriever(FakeEmbedder(), store, "protocols").retrieve("q", "external_bleeding")

    assert store.search_filters == [
        {"category": ["external_bleeding"]},
        {"category": ["external_bleeding"], "fiche_type": ["PR"]},
    ]
    assert store.scroll_filters == {
        "source_id": ["psc"],
        "section_code": ["02PR01"],
        "section_title": ["Hémorragies"],
    }
    assert result.passages[0].score == 0.7
    assert result.fiche is not None
    assert result.fiche.text == "PSC - Hémorragies\na\nb\nc"
    assert (result.fiche.page_start, result.fiche.page_end) == (15, 16)


async def test_fiche_is_the_best_procedure_even_when_a_guideline_ranks_first():
    guideline = ScoredPoint("9", 0.9, _payload(0, "ERC\ntext", code=None, title=None))
    technique = ScoredPoint("8", 0.8, _payload(0, "PSC - Garrot\nx", code="02FT02", title="Garrot"))
    procedure = ScoredPoint("1", 0.6, _payload(0, "PSC - Hémorragies\na"))
    store = FakeStore([guideline, technique, procedure], [procedure])
    result = await ProtocolRetriever(FakeEmbedder(), store, "protocols").retrieve("q")
    assert store.search_filters[0] is None
    assert [p.score for p in result.passages] == [0.9, 0.8, 0.6]
    assert result.fiche is not None
    assert result.fiche.section_code == "02PR01"
    assert result.fiche.score == 0.6


async def test_no_hit_gives_empty_result():
    result = await ProtocolRetriever(FakeEmbedder(), FakeStore([], []), "protocols").retrieve("q", "burn")
    assert result.passages == ()
    assert result.fiche is None
