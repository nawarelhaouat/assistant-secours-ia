"""/api/assist with mocked inference and retriever (no LLM, no Qdrant)."""

from app.core.exceptions import VectorStoreError
from app.retrieval.retriever import Passage, ProtocolFiche, RetrievalResult
from app.schemas.responses import AssistanceResponse
from tests.conftest import finding, model_output

URL = "/api/assist"
BLEEDING = model_output(
    emergency_type="external_bleeding",
    consciousness=finding("conscious", "il est conscient"),
    external_bleeding=finding("present", "Il saigne beaucoup du bras"),
)
MESSAGE = "Il saigne beaucoup du bras, il est conscient et me parle."

FICHE = ProtocolFiche(
    source_id="psc-rtn-2026",
    source_title="PSC",
    section_code="02PR01",
    section_title="Hémorragies",
    category="external_bleeding",
    page_start=15,
    page_end=16,
    score=0.53,
    text="PSC - Hémorragies\n• comprimer immédiatement l'endroit qui saigne ;",
)
PASSAGE = Passage("psc-rtn-2026", "PSC", "02PR01", "Hémorragies", "external_bleeding", 15, 15, 0.53, "x")


class FakeRetriever:
    def __init__(self, result=None, error=None) -> None:
        self.result = result
        self.error = error
        self.calls = []

    async def retrieve(self, query, category=None):
        self.calls.append((query, category))
        if self.error:
            raise self.error
        return self.result


def test_classified_message_returns_verbatim_protocol_and_sources(make_client):
    retriever = FakeRetriever(RetrievalResult(MESSAGE, "external_bleeding", (PASSAGE,), FICHE))
    r = make_client(BLEEDING, retriever=retriever).post(URL, json={"message": MESSAGE})
    assert r.status_code == 200
    body = r.json()
    AssistanceResponse.model_validate(body)
    assert body["status"] == "classified"
    assert body["protocol_status"] == "found"
    assert body["protocol"]["section_code"] == "02PR01"
    assert body["protocol"]["text"] == FICHE.text
    assert body["protocol"]["notice"]
    assert body["sources"][0]["page_start"] == 15
    assert retriever.calls == [(MESSAGE, "external_bleeding")]


def test_no_retrieval_when_clarification_is_required(make_client):
    retriever = FakeRetriever(RetrievalResult(MESSAGE, None, (), None))
    client = make_client(
        model_output(
            emergency_type="unconsciousness", consciousness=finding("unconscious", "ne répond plus")
        ),
        retriever=retriever,
    )
    body = client.post(URL, json={"message": "Une personne est tombée et ne répond plus."}).json()
    assert body["status"] == "clarification_required"
    assert body["protocol_status"] == "not_applicable"
    assert body["protocol"] is None
    assert retriever.calls == []


def test_vector_store_failure_keeps_classification(make_client):
    retriever = FakeRetriever(error=VectorStoreError("down"))
    r = make_client(BLEEDING, retriever=retriever).post(URL, json={"message": MESSAGE})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "classified"
    assert body["protocol_status"] == "unavailable"
    assert body["protocol"] is None


def test_missing_procedure_is_not_found(make_client):
    retriever = FakeRetriever(RetrievalResult(MESSAGE, "external_bleeding", (PASSAGE,), None))
    body = make_client(BLEEDING, retriever=retriever).post(URL, json={"message": MESSAGE}).json()
    assert body["protocol_status"] == "not_found"
    assert len(body["sources"]) == 1


def test_classify_endpoint_is_unchanged(make_client):
    body = make_client(BLEEDING).post("/api/classify", json={"message": MESSAGE}).json()
    assert "protocol" not in body
