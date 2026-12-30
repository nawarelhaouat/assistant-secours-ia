"""Protocol retrieval: question -> best matching protocol fiche (Sprint 2 RAG).

Two ideas, both motivated by what we observed on the real corpus:

1. **Filter by category.** BGE-M3 alone ranks passages poorly for darija written
   in Latin letters and for short questions. The Sprint 1 classifier already
   gives a validated emergency category, so the vector search only runs inside
   that category (Qdrant payload filter). Semantic search then picks the best
   passage *within* the right protocol instead of guessing the protocol.

2. **Return the whole fiche, not fragments.** The best chunk is often a side
   paragraph ("surveiller", "se laver les mains") rather than the core action
   ("comprimer l'endroit qui saigne"). A first aid answer must not skip steps,
   so the best hit is only used to *choose* the fiche; all chunks of that fiche
   are then fetched and stitched back together in document order.

3. **The fiche is a procedure.** The answer fiche is chosen among *procedure*
   fiches (``fiche_type == "PR"``, "conduite à tenir"). Technique fiches
   ("Garrot", "Insufflations") and guideline documents without fiches (ERC)
   stay available as supporting passages but never replace the procedure: on
   the first evaluation the 110 ERC chunks of the cardiac arrest category always
   outranked the PSC procedure, so no fiche was returned at all.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from app.retrieval.qdrant_client import ScoredPoint


class Embedder(Protocol):
    async def embed_one(self, text: str) -> list[float]: ...


class VectorStore(Protocol):
    async def search(
        self,
        name: str,
        vector: Sequence[float],
        *,
        limit: int = 5,
        filters: dict[str, Sequence[str]] | None = None,
        score_threshold: float | None = None,
    ) -> list[ScoredPoint]: ...

    async def scroll(
        self, name: str, *, filters: dict[str, Sequence[str]], limit: int = 100
    ) -> list[ScoredPoint]: ...


@dataclass(frozen=True)
class Passage:
    """One retrieved chunk, with what is needed to cite it."""

    source_id: str
    source_title: str
    section_code: str | None
    section_title: str | None
    category: str
    page_start: int
    page_end: int
    score: float
    text: str

    @classmethod
    def from_point(cls, point: ScoredPoint) -> Passage:
        p: dict[str, Any] = point.payload
        return cls(
            source_id=p["source_id"],
            source_title=p.get("source_title", p["source_id"]),
            section_code=p.get("section_code"),
            section_title=p.get("section_title"),
            category=p.get("category", "general"),
            page_start=int(p["page_start"]),
            page_end=int(p["page_end"]),
            score=point.score,
            text=p["text"],
        )


@dataclass(frozen=True)
class ProtocolFiche:
    """A complete protocol fiche rebuilt from its chunks."""

    source_id: str
    source_title: str
    section_code: str
    section_title: str
    category: str
    page_start: int
    page_end: int
    score: float  # score of the chunk that selected this fiche
    text: str


@dataclass(frozen=True)
class RetrievalResult:
    query: str
    category: str | None
    passages: tuple[Passage, ...]
    fiche: ProtocolFiche | None


class ProtocolRetriever:
    def __init__(
        self,
        embedder: Embedder,
        store: VectorStore,
        collection: str,
        *,
        top_k: int = 5,
        min_score: float | None = None,
    ) -> None:
        self._embedder = embedder
        self._store = store
        self._collection = collection
        self._top_k = top_k
        self._min_score = min_score

    async def retrieve(self, query: str, category: str | None = None) -> RetrievalResult:
        """Search ``query``, restricted to ``category`` when given."""
        vector = await self._embedder.embed_one(query)
        filters = {"category": [category]} if category else None
        hits = await self._store.search(
            self._collection,
            vector,
            limit=self._top_k,
            filters=filters,
            score_threshold=self._min_score,
        )
        passages = tuple(Passage.from_point(h) for h in hits)
        procedure_hits = await self._store.search(
            self._collection,
            vector,
            limit=1,
            filters={**(filters or {}), "fiche_type": ["PR"]},
            score_threshold=self._min_score,
        )
        fiche = await self._expand(Passage.from_point(procedure_hits[0])) if procedure_hits else None
        return RetrievalResult(query=query, category=category, passages=passages, fiche=fiche)

    async def side_passages(
        self, query: str, category: str, source_ids: Sequence[str], limit: int = 4
    ) -> list[Passage]:
        """Passages closest to a question, inside one category of the given documents."""
        vector = await self._embedder.embed_one(query)
        hits = await self._store.search(
            self._collection,
            vector,
            limit=limit,
            filters={"category": [category], "source_id": source_ids},
            score_threshold=self._min_score,
        )
        return [Passage.from_point(h) for h in hits]

    async def _expand(self, best: Passage) -> ProtocolFiche | None:
        if not best.section_code or not best.section_title:
            return None  # document without fiches (ERC guidelines): no fiche to rebuild
        points = await self._store.scroll(
            self._collection,
            filters={
                "source_id": [best.source_id],
                "section_code": [best.section_code],
                "section_title": [best.section_title],
            },
        )
        chunks = sorted((p.payload for p in points), key=lambda p: int(p["chunk_index"]))
        if not chunks:
            return None
        return ProtocolFiche(
            source_id=best.source_id,
            source_title=best.source_title,
            section_code=best.section_code,
            section_title=best.section_title,
            category=best.category,
            page_start=min(int(c["page_start"]) for c in chunks),
            page_end=max(int(c["page_end"]) for c in chunks),
            score=best.score,
            text=merge_chunk_texts([c["text"] for c in chunks]),
        )


def merge_chunk_texts(texts: Sequence[str]) -> str:
    """Stitch consecutive chunks of one fiche back into a single text.

    Each chunk starts with a header line ("PSC - Hémorragies"), kept once, and
    repeats the last lines of the previous chunk (overlap), removed here.
    """
    if not texts:
        return ""
    header, *first_body = texts[0].split("\n")
    merged: list[str] = list(first_body)
    for text in texts[1:]:
        body = text.split("\n")[1:]
        overlap = 0
        for k in range(min(len(merged), len(body)), 0, -1):
            if merged[-k:] == body[:k]:
                overlap = k
                break
        merged.extend(body[overlap:])
    return "\n".join([header, *merged])
