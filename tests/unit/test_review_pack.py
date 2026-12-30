"""The document given to the medical reviewer shows everything, as it is in the application."""

import copy
import importlib.util
from html import escape
from pathlib import Path

from app.domain.protocols.library import get_library
from app.domain.protocols.questions import QUESTIONS
from app.guardrails.guidance import NOTICES

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("review_pack", ROOT / "scripts" / "build_review_pack.py")
pack = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pack)


def test_everything_the_user_can_read_is_in_the_document():
    html = pack.render()
    for protocol in get_library():
        for step in protocol.steps:
            quotes = [*step.instructions, *(i for t in step.techniques for i in t.instructions)]
            for text in (*step.title.values(), *(q.removeprefix("o ").removeprefix("§ ") for q in quotes)):
                assert escape(text) in html
    for texts in (*(q.text for q in QUESTIONS.values()), *NOTICES.values()):
        for text in texts.values():
            assert escape(text) in html


def test_the_document_never_claims_a_validation():
    assert "NON VALIDÉ" in pack.render()


def test_the_committed_document_is_up_to_date():
    """After a change of the content, run: python scripts/build_review_pack.py"""
    assert pack.OUTPUT.read_text(encoding="utf-8") == pack.render()


def test_any_change_gives_another_fingerprint():
    before = pack.content()
    after = copy.deepcopy(before)
    after["protocols"][0]["steps"][0]["next"] = {}
    assert pack.fingerprint(before) != pack.fingerprint(after)


def test_the_sample_of_replies_is_up_to_date():
    """After a change of the checks, run: python scripts/build_reply_sample.py --page-only"""
    spec = importlib.util.spec_from_file_location("reply_sample", ROOT / "scripts" / "build_reply_sample.py")
    sample = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sample)
    records = {f.stem: sample.load(f) for f in sorted(sample.RECORDS.glob("*.jsonl"))}
    assert sample.PAGE.read_text(encoding="utf-8") == sample.render(records)
